"""Interfaz HTML (pywebview + WebView2) y su puente con Python.

La página (listacd/web) llama a los métodos de `Api` y recoge los eventos con `poll()`,
así ningún hilo de trabajo toca la ventana directamente.
"""

from __future__ import annotations

import sys
import threading
import uuid
import webbrowser
from collections import deque
from pathlib import Path

from . import __version__, actualizar, burner, caratula, ia, cd, downloader, disc_reader, duplicados, fuentes, history, listas, spotify
from .extras_api import ExtrasMixin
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


def _fijas(fijas) -> dict[int, int]:
    """{posición: CD} que llega de JavaScript (claves en texto) a enteros; lo raro se ignora."""
    out = {}
    for k, v in (fijas or {}).items():
        try:
            out[int(k)] = int(v)
        except (TypeError, ValueError):
            pass
    return out


def _ytmusic():
    """Cliente de YouTube Music (sin cuenta). Aparte para poder cambiarlo por un doble en las pruebas."""
    from ytmusicapi import YTMusic

    return YTMusic()


def _disc_dict(d: cd.Disc, burned: bool = False) -> dict:
    return {"number": d.number, "items": [it.index for it in d.items], "seconds": round(d.seconds),
            "size": d.size, "burned": burned}


def _aviso_grabados(burned: set[int], discs: list[cd.Disc]) -> str:
    """Qué ha pasado con los discos ya grabados al volver a preparar."""
    if not burned:
        return ""
    fijos = sorted(burned)
    nuevos = [d.number for d in discs if d.number not in burned]
    lista = lambda ns: " y ".join(", ".join(f"CD {n}" for n in ns).rsplit(", ", 1))
    txt = (f"El {lista(fijos)} ya está grabado y no se ha tocado." if len(fijos) == 1
           else f"Los {lista(fijos)} ya están grabados y no se han tocado.")
    if nuevos:
        txt += (f" Las canciones recuperadas van en el {lista(nuevos)}." if len(nuevos) == 1
                else f" Las canciones recuperadas van en los {lista(nuevos)}.")
    return txt


class Api(ExtrasMixin):
    def __init__(self):
        self._settings = Settings.load()
        self._col: spotify.Collection | None = None
        self._result: JobResult | None = None
        self._events: deque = deque()
        self._lock = threading.Lock()
        self._ia_lock = threading.Lock()  # portada con IA: una sola petición de pago a la vez
        self._busy_lock = threading.Lock()  # pywebview atiende cada llamada en su propio hilo
        self._cancel = threading.Event()
        self._busy = False
        self._burning = False
        self._burned: set[int] = set()
        self._trabajo = ""  # id del trabajo de preparación (agrupa sus discos en «Tus últimos CD»)
        self._drives: list[burner.Drive] = []
        self._window = None
        self._cover: caratula.Opciones | None = None
        self._cover_disc = 0
        self._cover_busy = False
        self._cover_prep = 0
        self._prep_n = 0  # sube cada vez que se preparan los discos (la carátula usa sus canciones)
        self._peek: dict[str, str] = {}  # nombre de las listas copiadas (para no volver a pedirlo)
        self._extras_init()  # logros, bandeja, «Preparar más tarde» (extras_api.py)

    # ---------------------------------------------------------------- utilidades
    def _emit(self, kind: str, **data):
        with self._lock:
            self._events.append({"type": kind, **data})
        self._extras_visto(kind, data)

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
            "version": __version__, "canBurn": burner.available(), "ytdlp": actualizar.descripcion(),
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
        self._burned = set()  # otro tipo u otro volumen: los discos grabados ya no casan con lo preparado
        return True

    def save_settings(self, data: dict):
        if self._busy:  # el trabajo en curso usa estos ajustes (carpeta, sesión…)
            return {**self.init(), "ok": False,
                    "message": "Espera a que termine lo que se está haciendo para cambiar los ajustes."}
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
        return {**self.init(), "ok": True}

    def use_browser(self, valor: str):
        """«Usar la sesión de Firefox y reintentar»: YouTube deja descargar a quien ya tiene sesión."""
        if valor not in {n[0] for n in downloader._NAVEGADORES}:
            return {"ok": False}
        if self._busy:
            return {"ok": False, "message": "Espera a que termine lo que se está haciendo."}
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
        self._extras_evento("rescate")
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
                        "unknown": t.unknown, "local": Path(t.local_path).name if t.local_path else "",
                        "origen": t.origen, "cover": t.cover_url}
                       for t in col.tracks],
            "origenes": list(dict.fromkeys(t.origen for t in col.tracks if t.origen))})

    def load(self, url: str, append: bool = False):
        url = (url or "").strip()
        if append and not self._col:
            return {"ok": False, "error": "Primero carga una lista o lee un CD."}
        fuente = self._fuente(url)
        if fuente is None:
            return {"ok": False, "error": "Ese enlace no es de Spotify. En Spotify, pulsa ⋯ en la lista, "
                                          "después Compartir y Copiar enlace. También puedes escribir "
                                          "las canciones, una por línea: «Artista - Canción»."}
        if not self._claim():  # ocupado mientras se lee: así no se puede preparar a la vez
            return {"ok": False, "error": "Espera: no se puede cargar otra lista mientras se preparan o graban los discos."}
        s = self._settings

        def job():
            try:
                col = self._leer_fuente(url, fuente)
                warn = col.warning
                if col.truncated:
                    warn = ("Spotify solo deja leer las primeras 100 canciones con el enlace de la lista. "
                            "Para pasarla entera: en Spotify para ordenador abre la lista, pulsa en una "
                            "canción, después Ctrl+A y Ctrl+C, y vuelve aquí y pulsa Pegar.")
                note = ""
                if append and self._col:
                    for t in self._col.tracks:  # de qué lista viene cada canción (para intercalar)
                        t.origen = t.origen or self._col.name
                    for t in col.tracks:
                        t.origen = t.origen or col.name
                    merged, added = merge_tracks(self._col.tracks, col.tracks)
                    skipped = len(col.tracks) - added
                    col = spotify.Collection(name=self._col.name, kind=self._col.kind, owner=self._col.owner,
                                             cover_url=self._col.cover_url or col.cover_url, tracks=merged,
                                             source_id=self._col.source_id)  # misma lista: misma carpeta
                    note = f"Se han añadido {added} canciones" + (
                        f" ({skipped} ya estaban)." if skipped else ".")
                self._col, self._result = col, None
                self._lista_cambiada()
                self._burned.clear()
                self._send_collection(col, warn, note)
            except Exception as exc:
                self._emit("load_error", message=f"No se pudo leer la lista: {exc}. "
                                                 "Comprueba que es pública y que tienes internet.")
            finally:
                self._busy = False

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

    def plan(self, excluded: list[int], order: list[int] | None = None, fijas: dict | None = None):
        """Cómo quedarían los CD. order = orden elegido (posiciones); fijas = {posición: CD} a mano."""
        if not self._col:
            return []
        return [_disc_dict(d) for d in self._estimar(excluded, order, fijas)]

    # ------------------------------------------------------ listas inteligentes
    def _fuente(self, texto: str):
        """Qué se ha pegado: ('spotify', None), ('ytm', (tipo, id)), ('texto', [canciones]) o None."""
        try:
            spotify.parse_input(texto)
            return "spotify", None
        except ValueError:
            pass
        ytm = fuentes.parse_ytm(texto)
        if ytm:
            return "ytm", ytm
        tracks = fuentes.parse_texto_libre(texto)
        return ("texto", tracks) if tracks else None

    def _leer_fuente(self, texto: str, fuente) -> spotify.Collection:
        from . import core

        tipo, dato = fuente
        prog = lambda d, t: self._emit("load_progress", done=d, total=t)  # noqa: E731
        if tipo == "spotify":
            s = self._settings
            return spotify.fetch(texto, s.client_id, s.client_secret, progress=prog)
        cache = core.JsonCache(core.cache_dir() / "coincidencias.json")
        if tipo == "ytm":
            col, coinc = fuentes.fetch_ytm(dato[0], dato[1], _ytmusic())
        else:
            col = spotify.Collection(name=spotify.pasted_name(), kind="tracks", tracks=dato)
            try:
                hallas, coinc = fuentes.completar(col.tracks, core.Matcher(), prog)
            except Exception:
                hallas, coinc = 0, {}
            faltan = len(col.tracks) - hallas
            if faltan:
                col.warning = (f"{faltan} {'canción no se ha encontrado' if faltan == 1 else 'canciones no se han encontrado'}"
                               " en YouTube Music por ahora: su duración es aproximada y se volverán a buscar al preparar.")
            covers = [t.cover_url for t in col.tracks if t.cover_url]
            col.cover_url = covers[0] if covers else ""
        for k, v in coinc.items():
            cache.put(k, v)
        return col

    def _orden(self, order) -> list[int]:
        """El orden pedido, sin posiciones raras ni repetidas, con las que falten al final."""
        n = len(self._col.tracks) if self._col else 0
        out, vistos = [], set()
        for i in order or []:
            try:
                i = int(i)
            except (TypeError, ValueError):
                continue
            if 1 <= i <= n and i not in vistos:
                out.append(i)
                vistos.add(i)
        return out + [i for i in range(1, n + 1) if i not in vistos]

    def _estimar(self, excluded, order=None, fijas=None) -> list[cd.Disc]:
        ex = {int(i) for i in excluded or []}
        tracks = self._col.tracks
        pairs = [(i, tracks[i - 1].duration_s or listas.DURACION_DESCONOCIDA)
                 for i in self._orden(order) if i not in ex]
        return cd.estimate(pairs, self._settings.mode, _fijas(fijas))

    def _pistas(self, indices) -> list[listas.Pista]:
        """Datos de cada canción para ordenar: también lo fuerte que suena si ya se preparó."""
        from . import core

        lufs: dict[int, float] = {}
        try:
            coinc = core.JsonCache(core.cache_dir() / "coincidencias.json")
            vol = core.JsonCache(core.cache_dir() / "volumen.json")
            for i in indices:
                m = coinc.get(core.track_key(self._col.tracks[i - 1]))
                v = vol.get(m.get("video_id")) if isinstance(m, dict) else None
                if v:
                    lufs[i] = float(v[0])
        except Exception:
            lufs = {}
        out = []
        for i in indices:
            t = self._col.tracks[i - 1]
            out.append(listas.Pista(i, t.artist, t.duration_s, t.popularity, lufs.get(i), t.origen))
        return out

    def reorder(self, kind: str, excluded: list[int] | None = None, order: list[int] | None = None):
        """«Mezclar», «Orden para conducir», «Intercalar» u «Orden original». {order, texto}

        Solo se reordenan las canciones que se van a grabar; las demás quedan al final.
        """
        if not self._col:
            return {"order": [], "texto": ""}
        ex = {int(i) for i in excluded or []}
        actual = self._orden(order)
        van = [i for i in actual if i not in ex]
        texto = ""
        if kind == "mezclar":
            nuevo = listas.mezclar(self._pistas(van))
            texto = "Mezcladas al azar, sin dos seguidas del mismo artista."
        elif kind == "conducir":
            nuevo, texto = listas.orden_conducir(self._pistas(van))
        elif kind == "intercalar":
            nuevo = listas.intercalar(self._pistas(sorted(van)))
            texto = "Intercaladas: una canción de cada lista por turnos."
        else:
            nuevo = sorted(van)
        return {"order": nuevo + [i for i in actual if i in ex], "texto": texto}

    def move_to_disc(self, index: int, disc: int, excluded: list[int] | None = None,
                     order: list[int] | None = None, fijas: dict | None = None):
        """«Pasar al CD 2»: deja el reparto como está y pasa esa canción a otro CD (0 = uno nuevo).

        Devuelve {ok, message, fijas, discs}. Si no cabe, no cambia nada y dice cuánto sobra.
        """
        if not self._col:
            return {"ok": False, "message": "Primero carga una lista."}
        index, disc = int(index), int(disc)
        actuales = self._estimar(excluded, order, fijas)
        nuevas = {it.index: d.number for d in actuales for it in d.items}
        if index not in nuevas:
            return {"ok": False, "message": "Esa canción no se va a grabar."}
        if disc <= 0 or disc > len(actuales):
            disc = len(actuales) + 1
        t = self._col.tracks[index - 1]
        if disc <= len(actuales) and disc != nuevas[index]:
            destino = actuales[disc - 1]
            mode = self._settings.mode
            prueba = cd.Disc(disc, list(destino.items) + [cd.Item(index, t.duration_s or listas.DURACION_DESCONOCIDA,
                                                               size=int((t.duration_s or 210) * 40_000) + 60_000)])
            if cd.libre(prueba, mode) < 0 or len(prueba.items) > (cd.MAX_AUDIO_TRACKS if mode == "audio" else cd.MAX_MP3_FILES):
                queda = cd.libre(destino, mode)
                cuanto = (f"le quedan {cd.fmt_time(max(0, queda))} libres" if mode == "audio"
                          else f"le quedan {max(0, round(queda / 1e6))} MB libres")
                return {"ok": False, "message": f"«{t.title}» no cabe en el CD {disc}: {cuanto} y la canción dura "
                                                f"{cd.fmt_time(t.duration_s)}. Pasa antes alguna canción del CD {disc} a otro CD.",
                        "fijas": {str(k): v for k, v in _fijas(fijas).items()}, "discs": [_disc_dict(d) for d in actuales]}
        nuevas[index] = disc
        discos = self._estimar(excluded, order, nuevas)
        normal = {it.index: d.number for d in discos for it in d.items}
        return {"ok": True, "message": "", "fijas": {str(k): v for k, v in normal.items()},
                "discs": [_disc_dict(d) for d in discos]}

    def trip(self, texto, excluded: list[int] | None = None, order: list[int] | None = None):
        """Modo viaje: «3 h 40» (o segundos) → qué canciones grabar. {ok, incluidas, discos, texto…}

        «1cd» = solo un CD: las mejores que quepan en 80 min (o en un CD MP3).
        """
        if not self._col:
            return {"ok": False, "message": "Primero carga una lista."}
        mode = self._settings.mode
        if str(texto).strip().lower() == "1cd":
            objetivo = cd.capacidad_segundos(mode)
        elif isinstance(texto, (int, float)):
            objetivo = int(texto)
        else:
            objetivo = listas.parse_duracion(str(texto))
        if not objetivo:
            return {"ok": False, "message": "No se entiende cuánto dura el viaje. Escríbelo así: «3 h 40» o «2:15»."}
        ex = {int(i) for i in excluded or []}
        van = [i for i in self._orden(order) if i not in ex]
        if not van:
            return {"ok": False, "message": "No hay ninguna canción marcada."}
        r = listas.elegir_viaje(self._pistas(van), objetivo, mode)
        return {"ok": True, **r}

    def suggestions(self, excluded: list[int] | None = None, order: list[int] | None = None,
                    fijas: dict | None = None):
        """Canciones parecidas para el hueco del último CD (radio de YouTube Music).

        {ok, message, libre, disco, items: [{id, title, artist, seconds, thumb}]}
        """
        from . import core

        if not self._col:
            return {"ok": False, "message": "Primero carga una lista."}
        discos = self._estimar(excluded, order, fijas)
        if not discos:
            return {"ok": False, "message": "No hay ninguna canción marcada."}
        ult = discos[-1]
        libre = cd.libre(ult, self._settings.mode)
        libre_s = libre if self._settings.mode == "audio" else libre / 40_000
        if libre_s < 8 * 60:
            return {"ok": False, "message": f"Al CD {ult.number} ya casi no le cabe nada.", "libre": round(libre_s)}
        semillas = []
        try:
            coinc = core.JsonCache(core.cache_dir() / "coincidencias.json")
            buscador = None
            for it in reversed(ult.items[-3:]):
                t = self._col.tracks[it.index - 1]
                m = coinc.get(core.track_key(t))
                vid = m.get("video_id") if isinstance(m, dict) else None
                if not vid:
                    buscador = buscador or core.Matcher()
                    found = buscador.find(t)
                    if found is not None:
                        coinc.put(core.track_key(t), found.__dict__)
                        vid = found.video_id
                if vid:
                    semillas.append(vid)
            items = fuentes.parecidas(semillas, _ytmusic(), self._col.tracks) if semillas else []
        except Exception as exc:
            return {"ok": False, "message": f"No se pudieron buscar canciones parecidas ({exc}). "
                                            "Comprueba la conexión a internet."}
        if not items:
            return {"ok": False, "message": "No se han encontrado canciones parecidas. Comprueba la conexión a internet."}
        return {"ok": True, "message": "", "libre": round(libre_s), "disco": ult.number, "items": items}

    def add_suggestions(self, items: list[dict]):
        """Añade a la lista las canciones parecidas elegidas (con su vídeo ya encontrado)."""
        from . import core
        from .matcher import Match

        if not self._col or self._busy:
            return {"ok": False, "message": "Espera a que termine lo que se está haciendo."}
        cache = core.JsonCache(core.cache_dir() / "coincidencias.json")
        nuevas = []
        for it in items or []:
            try:
                titulo, seg, vid = str(it["title"]), int(it["seconds"]), str(it["id"])
            except (KeyError, TypeError, ValueError):
                continue
            artistas = [a.strip() for a in str(it.get("artist") or "").split(",") if a.strip()]
            t = spotify.Track(title=titulo, artists=artistas, duration_ms=seg * 1000,
                              cover_url=str(it.get("thumb") or ""), origen="Parecidas")
            cache.put(core.track_key(t), Match(vid, titulo, artistas, seg, 1.0, t.cover_url).__dict__)
            nuevas.append(t)
        if not nuevas:
            return {"ok": False, "message": "No has elegido ninguna canción."}
        self._col.tracks.extend(nuevas)
        self._result = None
        self._send_collection(self._col, self._col.warning,
                              f"Se han añadido {len(nuevas)} canciones parecidas al final.")
        return {"ok": True, "added": len(nuevas)}

    def clipboard_check(self):
        """¿Hay un enlace de Spotify (o de YouTube Music) copiado? {found, url, label, count}

        Solo mira si el texto copiado parece un enlace de música; no guarda ni manda nada más.
        """
        texto = (self.paste() or "").strip()
        if not texto or len(texto) > 200_000:
            return {"found": False}
        try:
            kind, sid = spotify.parse_input(texto)
        except ValueError:
            ytm = fuentes.parse_ytm(texto)
            if not ytm:
                return {"found": False}
            url = fuentes.YTM_RE.search(texto).group(0)
            return {"found": True, "url": "https://" + url, "label": "", "count": 0,
                    "kind": "Álbum de YouTube Music" if ytm[0] == "album" else "Lista de YouTube Music"}
        if kind == "tracks":
            return {"found": True, "url": "\n".join(f"https://open.spotify.com/track/{i}" for i in sid),
                    "label": "", "count": len(sid), "kind": "canciones"}
        url = f"https://open.spotify.com/{kind}/{sid}"
        nombre = self._peek.get(url)
        if nombre is None:
            try:
                nombre = spotify.peek_name(kind, sid)
            except Exception:
                nombre = ""
            self._peek[url] = nombre
        return {"found": True, "url": url, "label": nombre, "count": 0,
                "kind": {"playlist": "lista", "album": "álbum", "track": "canción"}[kind]}

    # ---------------------------------------------------------------- preparar
    def _claim(self) -> bool:
        """Marca la app como ocupada si no lo estaba. Evita que un doble clic lance dos trabajos."""
        with self._busy_lock:
            if self._busy:
                return False
            self._busy = True
            return True

    def start(self, excluded: list[int], order: list[int] | None = None, fijas: dict | None = None,
              burned: list[int] | None = None):
        """Prepara los discos. `order`/`fijas` = orden y canciones pasadas a mano a un CD (listas inteligentes);
        `burned` = discos ya grabados que la interfaz pide conservar («Reintentar»): no se tocan y lo que se
        recupere va a los demás o a un CD nuevo."""
        if not self._col or not self._claim():
            return False
        self._cancel.clear()
        col, s = self._col, self._settings
        self._excluded = list(excluded or [])  # para volver a preparar al elegir «Otra versión…»
        self._pedido = (order, fijas)  # ídem: mismo orden y mismas canciones pasadas a mano
        prev, pedir = self._result, {int(n) for n in burned or []}
        frozen = ([d for d in prev.discs if d.number in pedir & self._burned]
                  if prev and prev.mode == s.mode else [])
        self._result = None
        self._burned = {d.number for d in frozen}
        if not frozen:
            self._trabajo = uuid.uuid4().hex[:12]  # agrupa en el historial los discos de este trabajo
        self._rutas_onda = {}
        include = {i for i in range(1, len(col.tracks) + 1) if i not in set(excluded or [])}
        orden, fijas = self._orden(order), _fijas(fijas)

        def on_event(e):
            if e.kind == "track":
                if e.data.get("path"):
                    self._rutas_onda[e.index] = e.data["path"]
                self._emit("track", index=e.index, status=e.status, text=e.text)
            elif e.kind == "progress":
                self._emit("progress", done=e.done, total=e.total)
            elif e.kind == "wait":  # YouTube frena: cuenta atrás hasta que se reanudan las descargas
                self._emit("wait", seconds=round(e.seconds), text=e.text, motivo=e.motivo)
            elif e.kind == "notice":
                self._emit("notice", text=e.text)
            elif e.kind == "match":  # qué vídeo se usa (▶, «Otra versión…», «Revisa esta»)
                self._emit("match", index=e.index, **e.data)

        def job():
            try:
                res = run_job(col, s, on_event, cancel=self._cancel, include=include, order=orden, fijas=fijas,
                              frozen=frozen or None)
                self._result = None if res.cancelled else res
                if res.cancelled:
                    self._result, self._burned = (prev, self._burned) if frozen else (None, set())
                else:
                    self._prep_n += 1
                self._emit("job_done", cancelled=res.cancelled, folder=str(res.folder), prep=self._prep_n,
                           discs=[_disc_dict(d, d.number in self._burned) for d in res.discs],
                           aviso=_aviso_grabados(self._burned, res.discs) if not res.cancelled else "",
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
        if not self._claim():
            return {"ok": False, "error": "Espera a que termine lo que se está haciendo."}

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
                self._lista_cambiada()
                self._burned.clear()
                self._send_collection(col, "", note)
            except Exception as exc:
                self._emit("load_error", message=f"No se pudo leer el CD: {exc}")
            finally:
                self._busy = False

        self._thread(job)
        return {"ok": True}

    # ------------------------------------------------------ tus últimos CD
    def history_list(self, limit: int = 8):
        """Los últimos CD grabados (el más reciente primero) para «Tus últimos CD». Los discos de un mismo
        trabajo van juntos y las copias se cuentan («grabado 3 veces»)."""
        out = []
        for g in history.grupos()[:limit]:
            discos = [g["discos"][n] for n in sorted(g["discos"])]
            out.append({"id": g["id"], "name": g["name"], "fecha": g["fecha"], "mode": g["mode"],
                        "discos": len(discos), "copias": g["copias"],
                        "tracks": sum(len(e["tracks"]) for e in discos),
                        "seconds": round(sum(sum(e.get("seconds") or []) for e in discos))})
        return out

    def history_open(self, entry_id):
        """Carga un trabajo del historial (todos sus discos) como lista, para grabar otra copia o añadirle canciones."""
        if self._busy:
            return {"ok": False, "error": "Espera a que termine lo que se está haciendo."}
        g = history.grupo(str(entry_id))
        try:
            tracks = [history.track_from_dict(t) for n in sorted(g["discos"]) for t in g["discos"][n]["tracks"]]
        except (KeyError, TypeError, ValueError):
            return {"ok": False, "error": "Ese disco ya no está en el historial."}
        col = spotify.Collection(name=g["name"], kind="playlist", tracks=tracks)
        self._col, self._result = col, None
        self._lista_cambiada()
        self._burned.clear()
        self._send_collection(col, "", "")
        return {"ok": True, "mode": g["mode"]}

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
                                   [it.seconds for it in disc.items], trabajo=self._trabajo)
                self._emit("burn_done", disc=number, more=number < len(self._result.discs))
            except Exception as exc:
                hint = (" También puedes grabar el archivo «.cue» de la carpeta del disco con otro programa de "
                        "grabación (así la radio muestra los títulos)."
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
        """«Buscar en internet»: abre DuckDuckGo Imágenes para buscar a mano la portada o la contraportada."""
        from urllib.parse import quote_plus

        que = "contraportada" if lado == "back" else "portada"
        q = quote_plus(f"{artist} {title} {que} CD".strip())
        self.open_url(f"https://duckduckgo.com/?q={q}&iax=images&ia=images")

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
        self._extras_evento("caratula", str(path))  # la misma carátula impresa otra vez no cuenta
        return {"ok": True, "path": str(path),
                "message": f"Guardado en {path}. Al imprimir, elige «Tamaño real» o «100 %» "
                           "(no «Ajustar a la página»)."}

    # ------------------------------------------------------------- sonido
    def sonido(self):
        """Ajustes de sonido: nivel de volumen con nombre, álbum, silencios, fundido e intros de videoclip."""
        from . import sonido as so

        s = self._settings
        return {"volumen": s.volumen if s.volumen in so.NIVELES else "normal",
                "niveles": [{"value": k, "name": n, "lufs": v} for k, (n, v) in so.NIVELES.items()],
                "respetarAlbum": bool(s.respetar_album), "sinSilencios": bool(s.sin_silencios),
                "fundido": bool(s.fundido), "quitarIntros": bool(s.quitar_intros), "normalize": bool(s.normalize)}

    def guardar_sonido(self, data: dict):
        """Se aplica la próxima vez que se preparen los discos (lo ya preparado no cambia)."""
        from . import sonido as so

        s, data = self._settings, data or {}
        if data.get("volumen") in so.NIVELES:
            s.volumen = data["volumen"]
        for clave, attr in (("respetarAlbum", "respetar_album"), ("sinSilencios", "sin_silencios"),
                            ("fundido", "fundido"), ("quitarIntros", "quitar_intros")):
            if clave in data:
                setattr(s, attr, bool(data[clave]))
        s.save()
        return self.sonido()

    def _item(self, index) -> "cd.Item | None":
        try:
            index = int(index)
        except (TypeError, ValueError):
            return None
        for d in (self._result.discs if self._result else []):
            for it in d.items:
                if it.index == index and Path(it.path).is_file():
                    return it
        return None

    def waveform(self, index, picos=200):
        """Forma de onda del archivo YA convertido para la animación de «Preparando»: ~200 picos (0–1).

        Decodifica con ffmpeg a 8 kHz mono (rápido) y toma el máximo de cada tramo. Sin archivo: lista vacía
        (la interfaz dibuja entonces una onda inventada, siempre la misma para cada canción).
        """
        import array
        import subprocess

        from .config import NO_WINDOW

        try:
            index, picos = int(index), max(16, min(1000, int(picos or 200)))
        except (TypeError, ValueError):
            return {"ok": False, "picos": []}
        it = self._item(index)
        ruta = Path(it.path) if it else Path(getattr(self, "_rutas_onda", {}).get(index, "") or ".")
        if not ruta.is_file():
            return {"ok": False, "picos": []}
        try:
            r = subprocess.run([downloader.ffmpeg(), "-hide_banner", "-loglevel", "error", "-i", str(ruta),
                                "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1"],
                               capture_output=True, timeout=60, **NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            return {"ok": False, "picos": []}
        muestras = array.array("h")
        muestras.frombytes(r.stdout[: len(r.stdout) // 2 * 2])
        if r.returncode != 0 or len(muestras) < picos:
            return {"ok": False, "picos": []}
        paso = len(muestras) / picos
        out = []
        for k in range(picos):
            tramo = muestras[int(k * paso): max(int(k * paso) + 1, int((k + 1) * paso))]
            out.append(max(abs(min(tramo)), abs(max(tramo))) / 32768)
        tope = max(out) or 1.0
        return {"ok": True, "picos": [round(v / tope, 3) for v in out]}

    def preview(self, index, start=0, seconds=20):
        """▶ Escuchar: un trozo del archivo YA convertido (lo que irá al CD) como data URL de MP3 ligero.

        Es solo para oírlo en la app: no se guarda ni se graba (el archivo del disco no se toca).
        """
        import base64
        import subprocess

        from .config import NO_WINDOW

        it = self._item(index)
        if it is None:
            return {"ok": False, "message": "Esa canción todavía no está preparada."}
        try:
            start, seconds = max(0.0, float(start or 0)), max(1.0, min(30.0, float(seconds or 20)))
        except (TypeError, ValueError):
            start, seconds = 0.0, 20.0
        if it.seconds and start >= it.seconds - 1:
            start = max(0.0, it.seconds - seconds)
        try:
            r = subprocess.run([downloader.ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{start:.2f}",
                                "-t", f"{seconds:.2f}", "-i", str(it.path), "-vn", "-ac", "2", "-c:a", "libmp3lame",
                                "-b:a", "128k", "-f", "mp3", "pipe:1"], capture_output=True, timeout=60, **NO_WINDOW)
        except (OSError, subprocess.SubprocessError) as exc:
            return {"ok": False, "message": f"No se pudo preparar el trozo para escucharlo: {exc}"}
        if r.returncode != 0 or len(r.stdout) < 500:
            return {"ok": False, "message": "No se pudo preparar el trozo para escucharlo."}
        return {"ok": True, "url": "data:audio/mpeg;base64," + base64.b64encode(r.stdout).decode("ascii"),
                "start": start, "seconds": min(seconds, max(1.0, (it.seconds or seconds) - start))}

    def _matcher(self):
        from . import core

        if getattr(self, "_matcher_obj", None) is None:
            self._matcher_obj = core.Matcher()
        return self._matcher_obj

    def alternatives(self, index):
        """«Otra versión…»: versiones de YouTube Music para esa canción (duración, canal y puntuación)."""
        from . import core
        from .matcher import aviso_duracion, revisar

        if not self._col:
            return {"ok": False, "message": "Primero carga una lista."}
        try:
            index = int(index)
            t = self._col.tracks[index - 1]
        except (TypeError, ValueError, IndexError):
            return {"ok": False, "message": "Esa canción no está en la lista."}
        if index < 1 or t.unknown:
            return {"ok": False, "message": "Esa canción no se puede buscar."}
        actual = (core.JsonCache(core.cache_dir() / "coincidencias.json").get(core.track_key(t)) or {})
        try:
            opciones = list(self._matcher().ranked(t, limit=8))
        except Exception as exc:
            return {"ok": False, "message": f"No se pudo buscar en YouTube Music: {exc}"}
        if actual.get("video_id") and all(o.video_id != actual["video_id"] for o in opciones):
            try:
                opciones.insert(0, core.Match(**actual))
            except TypeError:
                pass
        if not hasattr(self, "_alts") or self._alts is None:
            self._alts = {}
        self._alts[index] = {o.video_id: o for o in opciones}
        return {"ok": True, "index": index, "title": t.title, "artist": t.artist, "seconds": round(t.duration_s),
                "local": bool(t.local_path),
                "options": [{"video_id": o.video_id, "title": o.title, "channel": ", ".join(o.artists),
                             "duration": round(o.duration_s), "score": round(o.score, 3),
                             "current": o.video_id == actual.get("video_id"),
                             "aviso": aviso_duracion(t.duration_s, o.duration_s),
                             "revisar": revisar(o), "thumbnail": o.thumbnail} for o in opciones]}

    def choose_version(self, index, video_id: str):
        """Usa otra versión para esa canción (se recuerda) y vuelve a preparar: solo esa se descarga y convierte."""
        from dataclasses import replace

        from . import core

        if self._busy:
            return {"ok": False, "message": "Espera a que termine lo que se está haciendo."}
        try:
            index = int(index)
            elegida = (getattr(self, "_alts", None) or {}).get(index, {}).get(video_id)
            t = self._col.tracks[index - 1] if self._col else None
        except (TypeError, ValueError, IndexError):
            elegida, t = None, None
        if elegida is None or t is None:
            return {"ok": False, "message": "Esa versión ya no está en la lista: vuelve a abrir «Otra versión…»."}
        core.JsonCache(core.cache_dir() / "coincidencias.json").put(core.track_key(t),
                                                                     replace(elegida, manual=True).__dict__)
        if t.local_path:  # tenía un archivo propio: al elegir una versión de YouTube se deja de usar
            t.local_path = ""
            core.JsonCache(core.cache_dir() / core.PROPIOS).delete(core.track_key(t))
        ok = self.start(list(getattr(self, "_excluded", None) or []), *(getattr(self, "_pedido", None) or (None, None)))
        return {"ok": bool(ok), "index": index,
                "message": "" if ok else "No se pudo volver a preparar ahora. Pulsa «Reintentar»."}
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
        if not self._ia_lock.acquire(blocking=False):  # doble clic: no se paga dos veces
            return {"ok": False, "message": "Ya se está haciendo una portada con IA."}
        try:
            col = self._col
            tracks = list(col.tracks) if col and o.title == self.cover_info().get("title") else []
            prompt = ia.construir_prompt(o.title, ia.artistas(tracks))
            clave, proveedor = s.ia_key, s.ia_provider
        except Exception:
            self._ia_lock.release()
            raise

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
                self._ia_lock.release()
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
        r = self._extras_cerrar()  # con trabajo: «Seguir en segundo plano» (bandeja)
        if r is not None:
            return r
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
    actualizar.comprobar_en_segundo_plano()  # yt-dlp nuevo para el próximo arranque (solo en el .exe)
    width, height = window_size()
    window = webview.create_window(
        APP_NAME, str(WEB_DIR / "index.html"), js_api=api, width=width, height=height,
        min_size=(960, 600), background_color="#DADFE3", text_select=False)
    api._window = window
    window.events.closing += api._on_closing
    icon = resource_dir() / "assets" / "listacd.ico"
    webview.start(gui="edgechromium" if sys.platform == "win32" else None,
                  icon=str(icon) if icon.exists() else None, debug=False)
