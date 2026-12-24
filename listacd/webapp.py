"""Interfaz HTML (pywebview + WebView2) y su puente con Python.

La página (listacd/web) llama a los métodos de `Api` y recoge los eventos con `poll()`,
así ningún hilo de trabajo toca la ventana directamente.
"""

from __future__ import annotations

import sys
import threading
import webbrowser
from collections import deque
from pathlib import Path

from . import __version__, burner, caratula, ia, cd, downloader, disc_reader, duplicados, history, spotify
from .config import APP_NAME, Settings, cache_size, clear_cache, open_path, resource_dir
from .core import JobResult, output_folder, run_job
from .downloader import safe_name

WEB_DIR = Path(__file__).resolve().parent / "web"


def merge_tracks(base: list[spotify.Track], extra: list[spotify.Track]) -> tuple[list[spotify.Track], int]:
    """Añade a `base` las canciones de `extra`. Devuelve (lista, añadidas).

    Solo se descarta la misma pista de Spotify (mismo identificador). Versiones, repetidas con otro
    identificador y canciones de un CD leído las decide después duplicados.analizar, que las quita
    (recuperables) o pregunta.
    """
    ids = {t.spotify_id for t in base if t.spotify_id}
    out, added = list(base), 0
    for t in extra:
        if t.spotify_id and t.spotify_id in ids:
            continue
        if t.spotify_id:
            ids.add(t.spotify_id)
        out.append(t)
        added += 1
    return out, added


def _disc_dict(d: cd.Disc, burned: bool = False) -> dict:
    return {"number": d.number, "items": [it.index for it in d.items], "seconds": round(d.seconds),
            "size": d.size, "burned": burned}


class Api:
    def __init__(self):
        self._settings = Settings.load()
        self._col: spotify.Collection | None = None
        self._result: JobResult | None = None
        self._events: deque = deque()
        self._lock = threading.Lock()
        self._busy_lock = threading.Lock()  # pywebview atiende cada llamada en su propio hilo
        self._cancel = threading.Event()
        self._busy = False
        self._burning = False
        self._burned: set[int] = set()
        self._drives: list[burner.Drive] = []
        self._window = None
        self._cover: caratula.Opciones | None = None
        self._cover_disc = 0
        self._cover_busy = False
        self._cover_prep = 0
        self._prep_n = 0  # sube cada vez que se preparan los discos (la carátula usa sus canciones)

    # ---------------------------------------------------------------- utilidades
    def _emit(self, kind: str, **data):
        with self._lock:
            self._events.append({"type": kind, **data})

    def _thread(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    def poll(self):
        with self._lock:
            out = list(self._events)
            self._events.clear()
        return out

    # ------------------------------------------------------------------- estado
    def init(self):
        s = self._settings
        return {
            "version": __version__, "canBurn": burner.available(),
            "browsers": [{"value": v, "name": n} for v, n in downloader.navegadores()],
            "settings": {"mode": s.mode, "normalize": s.normalize, "outputDir": s.output_dir,
                         "clientId": s.client_id, "hasSecret": bool(s.client_secret),
                         "cookies": s.cookies_browser, "workers": s.workers,
                         "burnSpeed": s.burn_speed, "hasDiscogs": bool(s.discogs_token),
                         "coverWeb": bool(s.cover_web),
                         "hasIaKey": bool(s.ia_key), "iaProvider": s.ia_provider},
            "iaProviders": [{"value": p.clave, "name": p.nombre, "web": p.web_clave, "ayuda": p.ayuda}
                            for p in ia.PROVEEDORES.values()],
        }

    def set_options(self, mode: str, normalize: bool):
        if self._busy:
            return False
        self._settings.mode = "mp3" if mode == "mp3" else "audio"
        self._settings.normalize = bool(normalize)
        self._settings.save()
        self._result = None
        return True

    def save_settings(self, data: dict):
        s = self._settings
        s.output_dir = (data.get("outputDir") or s.output_dir).strip()
        s.client_id = (data.get("clientId") or "").strip()
        if data.get("clientSecret"):
            s.client_secret = data["clientSecret"].strip()
        elif not s.client_id:
            s.client_secret = ""
        if data.get("discogsClear"):
            s.discogs_token = ""
        elif (data.get("discogsToken") or "").strip():
            s.discogs_token = data["discogsToken"].strip()
        if "cookies" in data:
            s.cookies_browser = data.get("cookies") or ""
        s.workers = int(data.get("workers") or s.workers)
        if "coverWeb" in data:
            s.cover_web = bool(data["coverWeb"])
        self._save_ia_settings(data)
        s.save()
        return self.init()

    def use_browser(self, valor: str):
        """«Usar la sesión de Firefox y reintentar»: YouTube deja descargar a quien ya tiene sesión."""
        if valor not in {n[0] for n in downloader._NAVEGADORES}:
            return {"ok": False}
        self._settings.cookies_browser = valor
        self._settings.save()
        return {"ok": True}

    def check_browser(self, valor: str):
        """«Comprobar»: lee la sesión de YouTube del navegador y hace una consulta de prueba. {ok, message}"""
        if valor and valor not in {n[0] for n in downloader._NAVEGADORES}:
            return {"ok": False, "message": "Ese navegador no se puede usar."}
        try:
            r = downloader.probar_sesion(valor or "")
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo comprobar la sesión: {exc}"}
        return {"ok": bool(r.get("ok")), "message": r.get("message", "")}

    # ------------------------------------------------------- archivos propios
    def use_file(self, index: int, path: str):
        """«Usar un archivo mío…»: esta canción sale de un archivo de audio del usuario, no de YouTube.

        path vacío = volver a buscarla en YouTube. Se recuerda (también al volver a abrir la lista).
        """
        from . import core

        if not self._col:
            return {"ok": False, "message": "Primero carga una lista."}
        if self._busy:
            return {"ok": False, "message": "Espera a que termine lo que se está haciendo."}
        try:
            index = int(index)
        except (TypeError, ValueError):
            index = 0
        if not 1 <= index <= len(self._col.tracks):
            return {"ok": False, "message": "Esa canción no está en la lista."}
        t = self._col.tracks[index - 1]
        propios = core.JsonCache(core.cache_dir() / core.PROPIOS)
        key = core.track_key(t)
        if not path:
            t.local_path = ""
            propios.delete(key)
            return {"ok": True, "index": index, "name": ""}
        p = Path(path)
        if p.suffix.lower() not in core.LOCAL_EXTS:
            return {"ok": False, "message": "Ese archivo no es de música. Elige un MP3, FLAC, WAV o M4A."}
        if not p.is_file() or p.stat().st_size == 0:
            return {"ok": False, "message": "No se encuentra ese archivo (o está vacío)."}
        t.local_path = str(p)
        propios.put(key, str(p))  # lo preparado sigue valiendo; se usará al pulsar «Reintentar»
        return {"ok": True, "index": index, "name": p.name}

    def choose_file(self, index: int):
        """Abre el diálogo para elegir el archivo de audio de una canción y lo usa."""
        import webview

        tipos = ("Música (*.mp3;*.flac;*.wav;*.m4a;*.aac;*.ogg;*.opus;*.wma)", "Todos los archivos (*.*)")
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False, file_types=tipos)
        if not res:
            return {"ok": False, "cancelled": True, "message": ""}
        return self.use_file(index, res[0] if isinstance(res, (list, tuple)) else res)

    def cache_info(self):
        return {"bytes": cache_size()}

    def clear_cache(self):
        if self._busy:
            return {"ok": False}
        clear_cache()
        return {"ok": True, "bytes": cache_size()}

    # -------------------------------------------------------------------- lista
    def _apply_propios(self, col: spotify.Collection) -> None:
        """Los archivos propios elegidos otro día para estas canciones se vuelven a usar."""
        from . import core

        propios = core.JsonCache(core.cache_dir() / core.PROPIOS)
        for t in col.tracks:
            if not t.local_path:
                p = core.local_original(t, propios)
                t.local_path = str(p) if p else ""

    def _send_collection(self, col: spotify.Collection, warning: str = "", note: str = ""):
        self._apply_propios(col)
        self._emit("loaded", collection={
            "name": col.name, "owner": col.owner, "kind": col.kind, "cover": col.cover_url,
            "warning": warning, "note": note, "duplicados": duplicados.analizar(col.tracks),
            "tracks": [{"title": t.title, "artist": t.artist, "seconds": round(t.duration_s),
                        "unknown": t.unknown, "local": Path(t.local_path).name if t.local_path else ""}
                       for t in col.tracks]})

    def load(self, url: str, append: bool = False):
        url = (url or "").strip()
        if self._busy:
            return {"ok": False, "error": "Espera: no se puede cargar otra lista mientras se preparan o graban los discos."}
        if append and not self._col:
            return {"ok": False, "error": "Primero carga una lista o lee un CD."}
        try:
            spotify.parse_input(url)
        except ValueError:
            return {"ok": False, "error": "Ese enlace no es de Spotify. En Spotify, pulsa ⋯ en la lista, "
                                          "después Compartir y Copiar enlace."}
        s = self._settings

        def job():
            try:
                col = spotify.fetch(url, s.client_id, s.client_secret,
                                    progress=lambda d, t: self._emit("load_progress", done=d, total=t))
                warn = col.warning
                if col.truncated:
                    warn = ("Spotify solo deja leer las primeras 100 canciones con el enlace de la lista. "
                            "Para pasarla entera: en Spotify para ordenador abre la lista, pulsa en una "
                            "canción, después Ctrl+A y Ctrl+C, y vuelve aquí y pulsa Pegar.")
                note = ""
                if append and self._col:
                    merged, added = merge_tracks(self._col.tracks, col.tracks)
                    skipped = len(col.tracks) - added
                    col = spotify.Collection(name=self._col.name, kind=self._col.kind, owner=self._col.owner,
                                             cover_url=self._col.cover_url or col.cover_url, tracks=merged,
                                             source_id=self._col.source_id)  # misma lista: misma carpeta
                    note = f"Se han añadido {added} canciones" + (
                        f" ({skipped} ya estaban)." if skipped else ".")
                self._col, self._result = col, None
                self._burned.clear()
                self._send_collection(col, warn, note)
            except Exception as exc:
                self._emit("load_error", message=f"No se pudo leer la lista: {exc}. "
                                                 "Comprueba que es pública y que tienes internet.")

        self._thread(job)
        return {"ok": True}

    def rename(self, name: str):
        """Cambia el nombre de la lista. Devuelve {name, changed}; solo descarta lo preparado si cambia."""
        if not self._col:
            return {"name": "", "changed": False}
        name = " ".join((name or "").split())[:80]
        if not name or name == self._col.name or self._busy:
            return {"name": self._col.name, "changed": False}
        self._col.name = name
        self._result = None
        return {"name": name, "changed": True}

    def plan(self, excluded: list[int]):
        if not self._col:
            return []
        ex = set(excluded or [])
        pairs = [(i, t.duration_s) for i, t in enumerate(self._col.tracks, 1) if i not in ex]
        return [_disc_dict(d) for d in cd.estimate(pairs, self._settings.mode)]

    # ---------------------------------------------------------------- preparar
    def _claim(self) -> bool:
        """Marca la app como ocupada si no lo estaba. Evita que un doble clic lance dos trabajos."""
        with self._busy_lock:
            if self._busy:
                return False
            self._busy = True
            return True

    def start(self, excluded: list[int]):
        if not self._col or not self._claim():
            return False
        self._cancel.clear()
        self._result = None
        self._burned.clear()
        col, s = self._col, self._settings
        include = {i for i in range(1, len(col.tracks) + 1) if i not in set(excluded or [])}

        def on_event(e):
            if e.kind == "track":
                self._emit("track", index=e.index, status=e.status, text=e.text)
            elif e.kind == "progress":
                self._emit("progress", done=e.done, total=e.total)
            elif e.kind == "wait":  # YouTube frena: cuenta atrás hasta que se reanudan las descargas
                self._emit("wait", seconds=round(e.seconds), text=e.text)
            elif e.kind == "notice":
                self._emit("notice", text=e.text)

        def job():
            try:
                res = run_job(col, s, on_event, cancel=self._cancel, include=include)
                self._result = None if res.cancelled else res
                if not res.cancelled:
                    self._prep_n += 1
                self._emit("job_done", cancelled=res.cancelled, folder=str(res.folder), prep=self._prep_n,
                           discs=[_disc_dict(d) for d in res.discs],
                           failed=[{"index": i, "reason": why, "blocked": i in res.blocked} for i, _, why in res.failed])
            except Exception as exc:
                self._emit("job_error", message=str(exc))
            finally:
                self._busy = False

        self._thread(job)
        return True

    def cancel(self):
        self._cancel.set()

    # ------------------------------------------------------------- leer un CD
    def read_disc(self, drive_id: str = ""):
        """Lee el CD de la grabadora para ver qué música tiene."""
        if not burner.available():
            return {"ok": False, "error": "Leer CDs solo está disponible en Windows."}
        if self._busy:
            return {"ok": False, "error": "Espera a que termine lo que se está haciendo."}
        if not self._drives:
            self.drives()
        drive = self._drive(drive_id) or (self._drives[0] if self._drives else None)
        if not drive or not drive.letter:
            return {"ok": False, "error": "No se encuentra ninguna unidad de CD. Conéctala y vuelve a probar."}

        def job():
            try:
                disc = disc_reader.read_disc(Path(drive.letter + "\\"))
                if disc.kind == "vacio":
                    self._emit("load_error", message="No hay música en el disco (o no hay disco). "
                                                     "Mete el CD y vuelve a pulsar «Leer un CD».")
                    return
                col = spotify.Collection(name=disc.name, kind="disc", tracks=disc.tracks)
                note = disc.summary
                if disc.unknown:
                    note += (" Esas pistas no se pueden volver a grabar porque no se sabe qué canciones son; "
                             "sí puedes añadirles canciones nuevas en otro disco.")
                else:
                    note += (" Para añadir canciones, pulsa «Añadir» con otra lista. Se grabará todo junto "
                             "en un CD nuevo (o en este mismo, si es un CD-RW).")
                self._col, self._result = col, None
                self._burned.clear()
                self._send_collection(col, "", note)
            except Exception as exc:
                self._emit("load_error", message=f"No se pudo leer el CD: {exc}")

        self._thread(job)
        return {"ok": True}

    # ------------------------------------------------------ tus últimos CD
    def history_list(self, limit: int = 8):
        """Los últimos discos grabados (el más reciente primero) para «Tus últimos CD»."""
        items = history.load()
        out = []
        for k in range(len(items) - 1, -1, -1):
            e = items[k]
            if not isinstance(e, dict) or not e.get("tracks"):
                continue
            out.append({"id": k, "name": e.get("name") or "CD sin nombre", "fecha": e.get("fecha", ""),
                        "mode": "mp3" if e.get("mode") == "mp3" else "audio", "tracks": len(e["tracks"]),
                        "seconds": round(sum(e.get("seconds") or []))})
            if len(out) >= limit:
                break
        return out

    def history_open(self, entry_id: int):
        """Carga un disco del historial como lista, para volver a grabarlo o añadirle canciones."""
        if self._busy:
            return {"ok": False, "error": "Espera a que termine lo que se está haciendo."}
        items = history.load()
        try:
            e = items[int(entry_id)]
            tracks = [history.track_from_dict(t) for t in e["tracks"]]
        except (IndexError, KeyError, TypeError, ValueError):
            return {"ok": False, "error": "Ese disco ya no está en el historial."}
        col = spotify.Collection(name=e.get("name") or "CD sin nombre", kind="playlist", tracks=tracks)
        self._col, self._result = col, None
        self._burned.clear()
        self._send_collection(col, "", "")
        return {"ok": True, "mode": "mp3" if e.get("mode") == "mp3" else "audio"}

    # ---------------------------------------------------------------- grabar
    def drives(self):
        if not burner.available():
            return []
        try:
            self._drives = burner.list_drives()
        except Exception:
            self._drives = []
        return [{"id": d.unique_id, "name": str(d)} for d in self._drives]

    def _disc(self, number: int) -> cd.Disc | None:
        if not self._result:
            return None
        return next((d for d in self._result.discs if d.number == number), None)

    def set_burn_speed(self, value):
        """Velocidad de grabación en sectores/s (0 = la que elija la grabadora). Se recuerda."""
        try:
            self._settings.burn_speed = max(0, int(value or 0))
        except (TypeError, ValueError):
            self._settings.burn_speed = 0
        self._settings.save()
        return self._settings.burn_speed

    def drive_status(self, drive_id: str):
        """Qué disco hay en la grabadora y a qué velocidades se puede grabar. {ok, message, speeds}"""
        drive = self._drive(drive_id)
        if not drive:
            return {"ok": False, "message": "No se encuentra la grabadora.", "speeds": []}
        try:
            info = burner.media_info(drive)
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo leer la grabadora: {exc}", "speeds": []}
        if not info.present:
            return {"ok": False, "message": info.message or "No hay disco. Mete un CD-R virgen.", "speeds": []}
        speeds = burner.speed_options(burner.write_speeds(drive))
        audio = (self._result.mode if self._result else self._settings.mode) == "audio"
        if info.rewritable and not info.blank and audio and not info.writable_cd:
            msg, ok = f"Hay un {info.kind} grabado; para un CD de audio usa un CD-R (o un CD-RW).", False
        elif info.rewritable and not info.blank:
            con = {"audio": "con música", "mp3": "con canciones MP3",
                   "datos": "con datos grabados (archivos)"}.get(info.contenido, "ya grabado")
            msg, ok = f"{info.kind} {con}. Se puede borrar y volver a grabar.", True
        elif not info.blank:
            msg, ok = "El disco ya tiene algo grabado. Mete un CD-R virgen.", False
        elif not info.writable_cd:
            msg, ok = f"Hay un {info.kind}; para el coche usa un CD-R.", False
        else:
            mins = round(info.free_seconds / 60)
            msg, ok = f"{info.kind} virgen de {mins} min ({round(info.free_bytes / 1e6)} MB). Se puede grabar.", True
        return {"ok": ok, "message": msg, "speeds": speeds}

    def _drive(self, drive_id: str) -> burner.Drive | None:
        return next((d for d in self._drives if d.unique_id == drive_id), None)

    def check_disc(self, number: int, drive_id: str):
        """Comprueba el CD-R de la grabadora. Devuelve {ok, message}."""
        disc, drive = self._disc(number), self._drive(drive_id)
        if not disc or not drive:
            return {"ok": False, "message": "Elige una grabadora."}
        try:
            info = burner.media_info(drive)
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo leer la grabadora: {exc}"}
        audio = self._result.mode == "audio"
        if not info.present:
            return {"ok": False, "message": info.message or "Mete un CD-R virgen en la grabadora."}
        if not info.blank and info.rewritable:
            if audio and not info.writable_cd:  # p. ej. un DVD-RW: tras borrarlo tampoco serviría
                return {"ok": False, "message": f"Hay un {info.kind}. Los CD de audio necesitan un CD-R "
                                                "(o un CD-RW); no se ha borrado nada."}
            aviso = (" Si lo borras, se perderán los archivos que tiene." if info.contenido in ("datos", "")
                     else "")
            if not info.writable_cd:
                aviso += " Ojo: muchas radios de coche no leen DVD."
            return {"ok": False, "erasable": True,
                    "message": f"{burner.que_tiene(info.kind, info.contenido)} Se puede borrar y grabar "
                               f"este disco en su lugar.{aviso}"}
        if not info.blank:
            return {"ok": False, "message": "El disco ya está grabado y no se puede añadir nada más "
                                            "(si no, la radio no podría leerlo). Mete un CD-R virgen."}
        if audio and not info.writable_cd:
            return {"ok": False, "message": f"Hay un {info.kind}. Los CD de audio necesitan un CD-R."}
        if audio and info.free_seconds and disc.seconds + 2 * len(disc.items) > info.free_seconds:
            return {"ok": False, "message": f"Al disco le caben {cd.fmt_time(info.free_seconds)} y este CD "
                                            f"dura {cd.fmt_time(disc.seconds)}. Usa un CD-R de 80 minutos."}
        if not audio and disc.size > info.free_bytes:
            return {"ok": False, "message": "Las canciones no caben en este disco."}
        return {"ok": True, "message": f"{info.kind} virgen en {drive}."}

    def burn(self, number: int, drive_id: str, erase: bool = False, eject: bool = True, speed=None):
        disc, drive = self._disc(number), self._drive(drive_id)
        if not disc or not drive or not self._claim():
            return False
        self._burning = True
        audio = self._result.mode == "audio"
        name = self._col.name if self._col else APP_NAME
        vel = int(speed if speed is not None else self._settings.burn_speed or 0) or None

        def prog(text, frac):
            self._emit("burn_progress", disc=number, text=text, frac=frac)

        def job():
            try:
                if erase:
                    # se vuelve a mirar justo antes de borrar: pueden haber cambiado el disco
                    info = burner.media_info(drive)
                    if not info.rewritable:
                        raise burner.BurnError("El disco no es regrabable y no se puede borrar; no se ha tocado")
                    if audio and not info.writable_cd:
                        raise burner.BurnError(f"Hay un {info.kind}: los CD de audio necesitan un CD-R o un "
                                               "CD-RW. No se ha borrado nada")
                    burner.erase(drive, prog)
                if audio:
                    burner.burn_audio(drive, [it.path for it in disc.items], prog, eject=bool(eject), speed=vel)
                else:
                    burner.burn_data(drive, disc.folder, name, prog, eject=bool(eject), speed=vel)
                self._burned.add(number)
                col = self._col
                if col:  # para reconocer el disco cuando se lea más adelante
                    history.record(name, self._result.mode, number,
                                   [col.tracks[it.index - 1] for it in disc.items],
                                   [it.seconds for it in disc.items])
                self._emit("burn_done", disc=number, more=number < len(self._result.discs))
            except Exception as exc:
                hint = (" También puedes grabar el archivo «.cue» de la carpeta del disco con ImgBurn (así la radio muestra los títulos)."
                        if audio else "")
                self._emit("burn_error", disc=number, message=f"{exc}.{hint}")
            finally:
                self._busy = self._burning = False

        self._thread(job)
        return True

    # ---------------------------------------------------------------- carátula
    def cover_info(self):
        """Lo que la pestaña «3. Carátula» rellena sola con la lista cargada."""
        col = self._col
        discs = len(self._result.discs) if self._result else 0
        if not col:
            return {"loaded": False, "artist": "", "title": "", "kind": "", "discs": 0}
        artist, title, kind = (col.owner, col.name, "album") if col.kind == "album" else ("", col.name, "playlist")
        if col.kind == "disc" and col.tracks:
            # CD leído: si todas sus canciones son del mismo álbum, se busca ese álbum (no el nombre del CD)
            conocidas = [t for t in col.tracks if not t.unknown]
            albums = {t.album for t in conocidas}
            if conocidas and len(albums) == 1 and "" not in albums:
                artistas = {t.album_artist or t.artist for t in conocidas}
                artist = artistas.pop() if len(artistas) == 1 else ""
                title, kind = albums.pop(), "album"
        return {"loaded": True, "artist": artist, "title": title, "kind": kind, "discs": discs}

    def _cover_tracks(self, disc_n: int, excluded=None):
        """Las canciones exactas del CD: (canciones, subtítulo, número de disco o 0 si no está preparado).

        Preparado: las del reparto real (también con un solo CD). Sin preparar: las que se grabarían
        (sin las excluidas ni las pistas sin identificar).
        """
        col, res = self._col, self._result
        if res and res.discs:
            n = disc_n if 0 < disc_n <= len(res.discs) else 1
            disc = res.discs[n - 1]
            sub = f"Disco {n} de {len(res.discs)}" if len(res.discs) > 1 else ""
            return [col.tracks[it.index - 1] for it in disc.items], sub, n
        fuera = {int(i) for i in excluded or []}
        return [t for i, t in enumerate(col.tracks, 1) if i not in fuera and not t.unknown], "", 0

    def _carpeta_caratulas(self) -> Path:
        """<carpeta de la lista>/Carátulas: fuera de «Disco N», así no se borra al volver a preparar
        ni se graba en el CD MP3."""
        base = self._result.folder if self._result else output_folder(self._col, self._settings)
        return base.parent / "Carátulas"

    def cover_search(self, artist: str = "", title: str = "", disc_n: int = 0, excluded=None):
        """Busca las carátulas en segundo plano. Responde con el evento cover_ready o cover_error."""
        artist, title = (artist or "").strip(), (title or "").strip()
        col, info = self._col, self.cover_info()
        usar_lista = bool(col) and (not title or title == info["title"])  # mismo disco: con sus canciones
        artist = artist or info["artist"]
        if not usar_lista and not (artist or title):
            return {"ok": False, "message": "Escribe el artista y el disco que quieres buscar."}
        if self._cover_busy:
            return {"ok": False, "message": "Ya se está buscando."}
        self._cover_busy = True
        s = self._settings

        def job():
            try:
                if usar_lista:
                    tracks, sub, n_disco = self._cover_tracks(int(disc_n or 0), excluded)
                    kind = "album" if info["kind"] == "album" else "playlist"
                    o = caratula.buscar(artist or col.owner, info["title"], tracks, kind=kind,
                                        upc=col.upc, spotify_cover=col.cover_url,
                                        discogs_token=s.discogs_token, subtitulo=sub, web=bool(s.cover_web))
                else:
                    o = caratula.buscar(artist, title, [], kind="album", discogs_token=s.discogs_token,
                                        web=bool(s.cover_web))
                self._cover, self._cover_disc = o, n_disco if usar_lista else 0
                self._cover_prep = self._prep_n if usar_lista and self._result else -1

                self._emit("cover_ready", artist=o.artist, title=o.title, subtitulo=o.subtitulo,
                           warnings=o.warnings, oficial=o.oficial, **self._cover_vistas(o))
            except Exception as exc:
                self._emit("cover_error", message=f"Algo falló al preparar las imágenes ({exc}). Vuelve a probar.")
            finally:
                self._cover_busy = False
        self._cover_prep = 0
        self._prep_n = 0  # sube cada vez que se preparan los discos (la carátula usa sus canciones)

        self._thread(job)
        return {"ok": True}

    @staticmethod
    def _cover_vistas(o) -> dict:
        def lista(ops, pieza):
            return [{"label": op.label, "nota": op.nota, "aviso": op.aviso, "estilo": op.estilo, "ia": op.ia,
                     "img": caratula.vista(pieza(o, i))} for i, op in enumerate(ops)]
        return {"fronts": lista(o.fronts, caratula.delantera), "backs": lista(o.backs, caratula.trasera)}

    def cover_add_image(self, lado: str, data_url: str):
        """Una imagen del usuario (pegada, arrastrada o elegida) como primera opción de esa pieza."""
        import base64

        o = self._cover
        if not o:
            return {"ok": False, "message": "Primero busca la carátula."}
        try:
            datos = base64.b64decode((data_url or "").split(",", 1)[-1], validate=False)
        except ValueError:
            datos = b""
        img = caratula.inlay.open_image(datos)
        if img is None:
            return {"ok": False, "message": "Eso no parece una imagen. En el navegador, pulsa con el botón derecho "
                                            "sobre la imagen, «Copiar imagen», y pégala aquí con Ctrl+V."}
        trasera = lado == "back"
        aviso = caratula.inlay.low_res_warning(img, caratula.inlay.BACK_PX if trasera else caratula.inlay.FRONT_PX) or ""
        op = caratula.Opcion("Tu imagen", img, "La has añadido tú.", aviso)
        (o.backs if trasera else o.fronts).insert(0, op)
        if not trasera:
            o.portada = img  # también para el fondo de la trasera generada
        return {"ok": True, **self._cover_vistas(o)}  # todo de nuevo: la trasera generada usa la portada

    def cover_paste(self, lado: str):
        """«Pegar imagen»: la imagen copiada en el navegador («Copiar imagen»), leída del portapapeles."""
        import base64
        import io

        try:
            from PIL import ImageGrab

            img = ImageGrab.grabclipboard()
            if isinstance(img, list) and img:  # archivos copiados en el Explorador
                img = caratula.inlay.Image.open(img[0])
        except Exception:
            img = None
        if img is None or not hasattr(img, "save"):
            return {"ok": False, "message": "No hay ninguna imagen copiada. En el navegador, pulsa con el botón "
                                            "derecho sobre la imagen y elige «Copiar imagen»; después vuelve a pulsar «Pegar imagen»."}
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "PNG")
        return self.cover_add_image(lado, "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode())

    def cover_google(self, lado: str, artist: str = "", title: str = ""):
        """Abre Google Imágenes para buscar a mano la portada o la contraportada."""
        from urllib.parse import quote_plus

        que = "contraportada" if lado == "back" else "portada"
        self.open_url("https://www.google.com/search?tbm=isch&q=" + quote_plus(f"{artist} {title} {que} CD".strip()))

    def cover_pdf(self, front_i: int = 0, back_i: int = 0):
        o = self._cover
        if not o:
            return {"ok": False, "message": "Primero busca la carátula."}
        n = self._cover_disc
        if self._col and o.title == self.cover_info()["title"] and (n or self._cover_prep == -1):
            if n and self._result and self._cover_prep != self._prep_n:
                # se ha vuelto a preparar desde la búsqueda: la trasera con las canciones de ahora
                tracks, o.subtitulo, _ = self._cover_tracks(n)
                o.tracks = [(t.title, t.duration_s) for t in tracks]
                self._cover_prep = self._prep_n
            varios = bool(self._result) and len(self._result.discs) > 1
            path = self._carpeta_caratulas() / (f"Carátula - Disco {n}.pdf" if n and varios else "Carátula.pdf")
        else:
            nombre = " - ".join(x for x in (o.artist, o.title) if x)
            path = Path(self._settings.output_dir).expanduser() / f"Carátula - {safe_name(nombre, 80)}.pdf"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            caratula.guardar_pdf(o, int(front_i), int(back_i), path)
        except PermissionError:
            return {"ok": False, "message": f"No se pudo guardar {path.name}: ¿está abierto en otro programa? "
                                            "Ciérralo y vuelve a probar."}
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo guardar el PDF: {exc}"}
        open_path(path)
        return {"ok": True, "path": str(path),
                "message": f"Guardado en {path}. Al imprimir, elige «Tamaño real» o «100 %» "
                           "(no «Ajustar a la página»)."}

    # ------------------------------------------------- portada con IA y etiqueta del disco
    def _save_ia_settings(self, data: dict) -> None:
        """Clave del servicio de IA: como las de Spotify y Discogs (vacía = no cambiar; nunca se devuelve)."""
        s = self._settings
        if data.get("iaProvider") in ia.PROVEEDORES:
            s.ia_provider = data["iaProvider"]
        if data.get("iaClear"):
            s.ia_key = ""
        elif (data.get("iaKey") or "").strip():
            s.ia_key = data["iaKey"].strip()

    def cover_ai(self):
        """«Generar con IA»: solo para listas propias o mezclas, nunca para un álbum que ya existe.
        Responde con el evento cover_ai_ready (todas las delanteras) o cover_ai_error."""
        o, s = self._cover, self._settings
        prov = ia.PROVEEDORES.get(s.ia_provider) or ia.PROVEEDORES["openai"]
        if not o:
            return {"ok": False, "message": "Primero busca la carátula."}
        if o.oficial:
            return {"ok": False, "oficial": True,
                    "message": "Es un álbum que ya existe: se usa siempre su carátula original."}
        if not s.ia_key:
            return {"ok": False, "sinClave": True, "web": prov.web_clave,
                    "message": f"Para hacer una portada con IA hace falta una clave de {prov.nombre}. {prov.ayuda} "
                               "Después pégala en Ajustes, «Avanzado», «Portada con IA»."}
        if getattr(self, "_ia_busy", False):
            return {"ok": False, "message": "Ya se está haciendo una portada con IA."}
        self._ia_busy = True
        col = self._col
        tracks = list(col.tracks) if col and o.title == self.cover_info().get("title") else []
        prompt = ia.construir_prompt(o.title, ia.artistas(tracks))
        clave, proveedor = s.ia_key, s.ia_provider

        def job():
            try:
                img = ia.generar(proveedor, clave, prompt)
                caratula.anadir_ia(o, img, prov.nombre.split(" (")[0])
                self._emit("cover_ai_ready", fronts=self._cover_vistas(o)["fronts"])
            except ia.ErrorIA as exc:
                self._emit("cover_ai_error", message=str(exc).replace(clave, "…"))
            except Exception as exc:  # nunca con la clave
                self._emit("cover_ai_error", message=f"No se pudo hacer la portada ({type(exc).__name__}). Vuelve a probar.")
            finally:
                self._ia_busy = False
        self._thread(job)
        return {"ok": True}

    def _cover_destino(self, nombre: str) -> Path:
        """Dónde se guarda un PDF de la carátula: junto a «Carátula.pdf» (misma regla que cover_pdf)."""
        o, n = self._cover, self._cover_disc
        if self._col and o.title == self.cover_info()["title"] and (n or self._cover_prep == -1):
            if n and self._result and self._cover_prep != self._prep_n:
                tracks, o.subtitulo, _ = self._cover_tracks(n)
                o.tracks = [(t.title, t.duration_s) for t in tracks]
                self._cover_prep = self._prep_n
            varios = bool(self._result) and len(self._result.discs) > 1
            return self._carpeta_caratulas() / (f"{nombre} - Disco {n}.pdf" if n and varios else f"{nombre}.pdf")
        titulo = " - ".join(x for x in (o.artist, o.title) if x)
        return Path(self._settings.output_dir).expanduser() / f"{nombre} - {safe_name(titulo, 80)}.pdf"

    def cover_label(self, front_i: int = 0, texto: str = "arco", agujero: int = 41, guia: bool = False,
                    preview: bool = False):
        """Etiqueta redonda del CD (o guía para rotulador): vista previa o PDF A4 de 2 etiquetas."""
        o = self._cover
        if not o:
            return {"ok": False, "message": "Primero busca la carátula."}
        texto = texto if texto in ("arco", "centrado") else "arco"
        try:
            agujero = int(agujero)
        except (TypeError, ValueError):
            agujero = 41
        try:
            if preview:
                pieza = (caratula._etiqueta.guia_rotulador(o.title, o.tracks, o.subtitulo, agujero) if guia
                         else caratula.etiqueta(o, int(front_i), texto, agujero))
                return {"ok": True, "img": caratula.vista_png(pieza)}
            path = self._cover_destino("Guía para escribir el disco" if guia else "Etiqueta del disco")
            caratula.guardar_etiqueta_pdf(o, int(front_i), texto, agujero, bool(guia), path)
        except PermissionError:
            return {"ok": False, "message": "No se pudo guardar el PDF: ¿está abierto en otro programa? "
                                            "Ciérralo y vuelve a probar."}
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo preparar la etiqueta: {exc}"}
        open_path(path)
        papel = ("en papel normal" if guia else
                 "en una hoja de pegatinas para CD (2 por hoja). Prueba antes en papel normal")
        return {"ok": True, "path": str(path),
                "message": f"Guardada en {path}. Imprímela {papel}, a «Tamaño real» o «100 %» "
                           "(no «Ajustar a la página»)."}

    # ------------------------------------------------------------ escritorio
    def open_folder(self):
        target = self._result.folder if self._result else Path(self._settings.output_dir)
        target.mkdir(parents=True, exist_ok=True)
        open_path(target)

    def choose_folder(self):
        import webview

        res = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=self._settings.output_dir)
        return res[0] if res else None

    def paste(self):
        try:
            if sys.platform == "win32":
                import win32clipboard

                win32clipboard.OpenClipboard()
                try:
                    return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                finally:
                    win32clipboard.CloseClipboard()
        except Exception:
            pass
        return None

    def open_url(self, url: str):
        if url.startswith("https://"):
            webbrowser.open(url)

    def _on_closing(self):
        if self._burning:
            ok = self._window.create_confirmation_dialog(
                "Se está grabando un disco",
                "Si cierras ahora, el CD quedará inservible. ¿Cerrar de todas formas?")
            if not ok:
                return False
        elif self._busy:
            ok = self._window.create_confirmation_dialog(
                "Preparando canciones", "Se cancelará la preparación. ¿Cerrar?")
            if not ok:
                return False
        self._cancel.set()
        return True


def window_size(screens=None) -> tuple[int, int]:
    """1200×800, o menos si la pantalla es pequeña (p. ej. 1920×1080 al 150 % ≈ 1280×720)."""
    try:
        if screens is None:
            import webview

            screens = webview.screens
        scr = screens[0]
        sw, sh = int(scr.width), int(scr.height)
    except Exception:
        return 1200, 800
    return max(960, min(1200, sw - 40)), max(600, min(800, sh - 80))  # margen para la barra de tareas


def run_web() -> None:
    import webview

    api = Api()
    width, height = window_size()
    window = webview.create_window(
        APP_NAME, str(WEB_DIR / "index.html"), js_api=api, width=width, height=height,
        min_size=(960, 600), background_color="#DADFE3", text_select=False)
    api._window = window
    window.events.closing += api._on_closing
    icon = resource_dir() / "assets" / "listacd.ico"
    webview.start(gui="edgechromium" if sys.platform == "win32" else None,
                  icon=str(icon) if icon.exists() else None, debug=False)
