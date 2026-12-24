"""Proceso completo: buscar → descargar original → convertir → repartir en discos."""

from __future__ import annotations

import hashlib
import json
import os
import random
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import cd, downloader, sonido, spotify
from .config import Settings, cache_dir
from .downloader import (
    DownloadFailed, car_friendly_cover, download_original, ffmpeg, fetch_image, gain_for, measure_loudness,
    safe_name, tag_mp3, tag_wav, to_cd_wav, to_mp3, wav_duration,
)
from .matcher import Match, Matcher, SearchFailed, aviso_duracion, revisar

# Estados que se envían a la interfaz para cada canción
SEARCHING, DOWNLOADING, CONVERTING, DONE, FAILED, WAITING = (
    "Buscando", "Descargando", "Convirtiendo", "Lista", "Error", "Esperando")
# Antes del segundo intento de las descargas que YouTube frenó (segundos)
RETRY_PAUSE = 20
# Cola de descargas «educada»: buscar y convertir van en paralelo, pero a YouTube se le piden como mucho
# DOWNLOAD_SLOTS descargas a la vez, separadas por una pausa al azar (segundos). Muchas descargas seguidas
# desde la misma casa es justo lo que hace que YouTube las frene.
DOWNLOAD_SLOTS = 2
DOWNLOAD_GAP = (1.5, 4.0)
# Si YouTube frena (403/429/«no eres un robot»), se paran TODAS las descargas y se espera cada vez más
BLOCK_WAITS = [30, 120, 300]
# Búsquedas en YouTube Music: también por turnos (como mucho SEARCH_SLOTS a la vez, con una pausa suave)
SEARCH_SLOTS = 2
SEARCH_GAP = (0.3, 1.0)
# Ruta completa más larga que se crea (Windows falla por encima de 260 sin «rutas largas» activadas)
MAX_PATH = 240
# Archivos propios que se aceptan con «Usar un archivo mío…»
LOCAL_EXTS = {".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".aiff", ".aif", ".webm"}


def _ruta(item) -> dict:
    """Ruta del archivo ya convertido (la interfaz dibuja su forma de onda con Api.waveform)."""
    p = getattr(item, "path", None)
    return {"path": str(p)} if p else {}


@dataclass
class Event:
    kind: str  # "track" | "log" | "progress" | "wait" (pausa por YouTube; seconds=0 al reanudar) | "notice"
    #           | "match" (qué vídeo se usa para la canción: data con puntuación, aviso y «revisar»)
    # en "wait": rate (muchas seguidas) | forbidden (403) | bot («no eres un robot») | retry (segundo intento)
    index: int = 0
    status: str = ""
    text: str = ""
    done: int = 0
    total: int = 0
    seconds: float = 0
    data: dict = field(default_factory=dict)
    motivo: str = ""


@dataclass
class JobResult:
    folder: Path
    mode: str
    discs: list[cd.Disc] = field(default_factory=list)
    failed: list[tuple[int, str, str]] = field(default_factory=list)
    blocked: set[int] = field(default_factory=set)  # fallidas porque YouTube frenó la descarga
    cancelled: bool = False


class Cancelled(Exception):
    pass


class FolderBusy(RuntimeError):
    """Una carpeta de disco anterior no se puede sustituir porque hay archivos abiertos."""


class JsonCache:
    """Pequeña caché persistente en JSON, segura entre hilos."""

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, key: str):
        return self.data.get(key)

    def delete(self, key: str) -> None:
        with self.lock:
            if self.data.pop(key, None) is not None:
                self._save()

    def put(self, key: str, value) -> None:
        with self.lock:
            self.data[key] = value
            self._save()

    def _save(self) -> None:
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass  # p. ej. el antivirus tiene el archivo abierto: se sigue sin guardar la caché


def track_key(t: spotify.Track) -> str:
    return t.spotify_id or f"{t.artist}|{t.title}|{int(t.duration_s)}".lower()


MANIFEST = ".convertidas.json"


def _out_key(video_id: str, mode: str, gain: float, recorte: str = "") -> str:
    """Identifica un archivo ya convertido: misma fuente, mismo formato, mismo volumen y mismo recorte.

    `recorte` = firma de los cortes/fundidos (listacd.sonido.firma); sin recorte, la clave de siempre.
    """
    return f"{video_id}|{mode}|{gain:.2f}" + (f"|{recorte}" if recorte else "")


def _load_reusable(folder: Path) -> dict[str, Path]:
    try:
        data = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    for key, rel in data.items():
        p = folder / rel
        if p.is_file() and p.stat().st_size > 0:
            out[key] = p
    return out


MARCA = ".lista.json"  # en la carpeta de cada lista: de qué lista es (para no pisar otra con el mismo nombre)


def _dueño(folder: Path) -> str | None:
    """None = la carpeta no existe; "" = existe sin marca (versión antigua o carpeta del usuario)."""
    if not folder.is_dir():
        return None
    try:
        return str(json.loads((folder / MARCA).read_text(encoding="utf-8")).get("id") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def list_folder(col: spotify.Collection, settings: Settings, claim: bool = False) -> Path:
    """Carpeta de la lista: «Nombre», o «Nombre (2)»… si ya hay otra lista distinta con ese nombre.

    Con claim=True se crea y se marca como suya.
    """
    out = Path(settings.output_dir).expanduser()
    name = safe_name(col.name, 80)
    sid = getattr(col, "source_id", "") or ""
    chosen = None
    for n in range(1, 1000):
        cand = out / (name if n == 1 else f"{name} ({n})")
        dueño = _dueño(cand)
        # Sin marca: carpeta de una versión anterior de ListaCD; se adopta para reutilizar lo convertido
        if dueño is None or dueño == sid or dueño == "":
            chosen = cand
            break
    chosen = chosen or out / f"{name} ({uuid_corto()})"
    if claim and sid and _dueño(chosen) != sid:
        chosen.mkdir(parents=True, exist_ok=True)
        try:
            (chosen / MARCA).write_text(json.dumps({"id": sid, "nombre": col.name}, ensure_ascii=False),
                                        encoding="utf-8")
        except OSError:
            pass
    return chosen


def uuid_corto() -> str:
    return hashlib.sha1(str(time.time()).encode()).hexdigest()[:6]


def output_folder(col: spotify.Collection, settings: Settings, claim: bool = False) -> Path:
    sub = "CD Audio" if settings.mode == "audio" else "CD MP3"
    return list_folder(col, settings, claim) / sub


def _file_stem(n: int, t: spotify.Track, mode: str, max_len: int = 120) -> str:
    """Nombre del archivo de una pista. `max_len` lo acorta para que la ruta completa no pase de MAX_PATH."""
    stem = f"{n:02d} - {t.artist} - {t.title}"
    if mode == "audio":
        return safe_name(stem, max(20, min(120, max_len)), ascii_cd=True)
    # Joliet (el sistema de archivos de los CD de datos) admite 64 caracteres por nombre
    return safe_name(stem, max(20, min(59, max_len)))


def stem_budget(disc_dir: Path, ext: str = ".wav") -> int:
    """Caracteres que le quedan al nombre de un archivo dentro de `disc_dir` sin pasar de MAX_PATH."""
    return MAX_PATH - len(str(disc_dir)) - 1 - len(ext)


# ------------------------------------------------------------- archivos propios
PROPIOS = "propios.json"  # en la caché: canción (track_key) → archivo de audio que eligió el usuario


def local_original(t: spotify.Track, propios: "JsonCache | None" = None) -> Path | None:
    """El archivo propio que el usuario eligió para esta canción, si sigue existiendo."""
    for cand in (t.local_path, propios.get(track_key(t)) if propios else ""):
        if cand and Path(cand).is_file() and Path(cand).stat().st_size > 0:
            return Path(cand)
    return None


def local_id(path: Path) -> str:
    """Identificador estable de un archivo propio (cambia si se cambia el archivo)."""
    st = path.stat()
    h = hashlib.sha1(f"{path.resolve()}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8", "replace"))
    return "local-" + h.hexdigest()[:16]


# --------------------------------------------------------- cola de descargas
def numeros_libres(ocupados: set[int], cuantos: int) -> list[int]:
    """Números para `cuantos` discos nuevos sin repetir los de los discos ya grabados (1, 2, 3… saltándolos)."""
    out, n = [], 1
    while len(out) < cuantos:
        if n not in ocupados:
            out.append(n)
        n += 1
    return out


def fijas_al_plan(fijas: dict | None, ocupados: set[int]) -> dict[int, int]:
    """Pasa las «Pasar al CD N» del usuario (números de CD de verdad) a la numeración del reparto.

    `cd.plan()` numera 1, 2, 3… sin saber que hay discos ya grabados, y luego `numeros_libres()` los
    renumbera saltándose los grabados. Así que el CD N del usuario es la posición de N entre los números
    libres. Las que apuntan a un CD ya grabado se descartan (ese disco no se toca).
    """
    out: dict[int, int] = {}
    for i, n in (fijas or {}).items():
        try:
            i, n = int(i), int(n)
        except (TypeError, ValueError):
            continue
        if n < 1 or n in ocupados:
            continue
        out[i] = n - sum(1 for o in ocupados if o < n)
    return out


def conversiones(settings: Settings) -> int:
    """Ajustes › «Conversiones a la vez»: cuántas canciones se preparan (convierten) a la vez."""
    try:
        return max(1, int(settings.workers))
    except (TypeError, ValueError):
        return 1


class Turnos:
    """Como mucho `slots` peticiones a la vez, separadas por una pausa al azar."""

    def __init__(self, cancel: threading.Event, slots: int, gap: tuple[float, float]):
        self.cancel, self.gap = cancel, gap
        self.sem = threading.Semaphore(max(1, slots))
        self.lock = threading.Lock()
        self.last = 0.0

    def __enter__(self):
        self.sem.acquire()
        lo, hi = self.gap
        with self.lock:
            now = time.monotonic()
            start = max(now, self.last + random.uniform(lo, hi)) if self.last else now
            self.last = start
        if start > now and self.cancel.wait(start - now):
            self.sem.release()
            raise Cancelled()
        return self

    def __exit__(self, *a):
        self.sem.release()
        return False


class Freno:
    """Turnos para pedirle descargas a YouTube y pausa general cuando frena.

    Cuando una descarga falla por bloqueo se paran todas, se espera BLOCK_WAITS[nivel] (cada vez más) y se
    vuelve a probar. Si se agotan las esperas, las descargas pendientes fallan sin molestar más a YouTube
    y quedan para el segundo intento final.
    """

    def __init__(self, cancel: threading.Event, on_event: Callable[[Event], None]):
        self.cancel, self.on_event = cancel, on_event
        self.lock = threading.Lock()
        self.slots = threading.Semaphore(max(1, DOWNLOAD_SLOTS))
        self.until = 0.0
        self.level = 0
        self.epoch = 0
        self.last_start = 0.0
        self.anunciada = False
        self.agotado: DownloadFailed | None = None

    def reiniciar(self):
        with self.lock:
            self.level, self.agotado = 0, None

    def en_pausa(self) -> bool:
        with self.lock:
            return self.until > time.monotonic()

    def esperar(self):
        """Espera mientras haya una pausa general. Lanza Cancelled si se cancela."""
        while True:
            with self.lock:
                rest = self.until - time.monotonic()
                if rest <= 0:
                    fin, self.anunciada = self.anunciada, False
                    break
            if self.cancel.wait(rest):
                raise Cancelled()
        if fin:
            self.on_event(Event("wait", seconds=0, text="Se reanudan las descargas."))

    def turno(self):
        """Deja una pausa al azar entre el comienzo de una descarga y el de la siguiente."""
        lo, hi = DOWNLOAD_GAP
        with self.lock:
            now = time.monotonic()
            start = max(now, self.last_start + random.uniform(lo, hi)) if self.last_start else now
            self.last_start = start
        if start > now and self.cancel.wait(start - now):
            raise Cancelled()

    def bloqueo(self, epoch: int, exc: DownloadFailed) -> bool:
        """YouTube ha frenado. True = esperar y volver a probar; False = no insistir más."""
        with self.lock:
            if self.epoch != epoch:
                return True  # otra descarga ya ha parado todo después de empezar esta
            if self.level >= len(BLOCK_WAITS):
                self.agotado = exc
                return False
            secs = BLOCK_WAITS[self.level]
            self.level += 1
            self.epoch += 1
            self.until = time.monotonic() + secs
            self.anunciada = True
        # Solo el motivo (código): el texto para el usuario lo pone la interfaz, sin repetir instrucciones
        self.on_event(Event("wait", seconds=secs, motivo=downloader.motivo_bloqueo(getattr(exc, "detail", "") or str(exc)),
                            text="YouTube ha frenado las descargas; se reanudan solas."))
        return True

    def ok(self):
        with self.lock:
            if time.monotonic() >= self.until:
                self.level = 0


def _check_not_busy(folder: Path, skip: set[str] = frozenset()) -> None:
    """Comprueba antes de empezar que las carpetas «Disco N» se pueden sustituir (en Windows, renombrar
    una carpeta falla si hay un archivo suyo abierto). Así se avisa sin haber descargado nada."""
    for d in sorted(p for p in folder.glob("Disco *") if p.is_dir() and p.name not in skip):
        probe = d.with_name(d.name + ".comprobando")
        try:
            d.rename(probe)
        except OSError:
            raise FolderBusy(f"No se puede actualizar «{d.name}» porque hay un archivo suyo abierto "
                             "(¿en un reproductor o en el Explorador?). Ciérralo y pulsa «Reintentar».") from None
        try:
            probe.rename(d)
        except OSError:
            pass


def _deshacer_reparto(folder: Path, old_dir: Path, moves: list[tuple[Path, Path]],
                      placed: list[tuple[Path, Path]], fijas: set[str] = frozenset()) -> None:
    for staged, final in reversed(placed):
        try:
            final.rename(staged)
        except OSError:
            pass
    for src, dst in reversed(moves):
        try:
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), src)
        except OSError:
            pass
    for old in sorted(old_dir.glob("Disco *")):
        if not (folder / old.name).exists():
            try:
                old.rename(folder / old.name)
            except OSError:
                pass


def _mp3_seconds(path: Path) -> float:
    try:
        from mutagen import File

        return float(File(path).info.length)
    except Exception:
        return 0.0


def run_job(
    col: spotify.Collection,
    settings: Settings,
    on_event: Callable[[Event], None] = lambda e: None,
    cancel: threading.Event | None = None,
    matcher: Matcher | None = None,
    include: set[int] | None = None,
    order: list[int] | None = None,
    fijas: dict[int, int] | None = None,
    frozen: list[cd.Disc] | None = None,
) -> JobResult:
    """Procesa la lista. `include` = posiciones (1..N) a incluir; None = todas.

    `order` = orden en el que van las canciones en los CD (posiciones; por defecto el de la lista) y
    `fijas` = {posición: CD} de las que el usuario ha pasado a mano a otro CD.
    `frozen` = discos ya grabados: su carpeta «Disco N» no se toca y siguen en el resultado tal cual; lo
    nuevo se reparte en los otros números (rellena los no grabados o va a un CD nuevo).
    """
    fijos = {d.number: d for d in frozen or []}
    carpetas_fijas = {f"Disco {n}" for n in fijos}
    en_fijos = {it.index for d in fijos.values() for it in d.items}
    cancel = cancel or threading.Event()
    mode = settings.mode
    ffmpeg()  # falla pronto si no está

    def log(text: str):
        on_event(Event("log", text=text))

    folder = output_folder(col, settings, claim=True)
    folder.mkdir(parents=True, exist_ok=True)
    _check_not_busy(folder, carpetas_fijas)  # antes de descargar nada: si hay un archivo abierto, se avisa ya
    work = folder / ".trabajo"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(exist_ok=True)

    cache = cache_dir()
    matches = JsonCache(cache / "coincidencias.json")
    loudness = JsonCache(cache / "volumen.json")
    propios = JsonCache(cache / PROPIOS)
    matcher = matcher or Matcher()
    covers: dict[int, bytes | None] = {}
    keys: dict[int, str] = {}
    reusable = {k: p for k, p in _load_reusable(folder).items()
                if not (p.relative_to(folder).parts[0] in carpetas_fijas)}  # lo del CD grabado no se mueve
    try:
        manifest_fijo = {k: v for k, v in json.loads((folder / MANIFEST).read_text(encoding="utf-8")).items()
                         if v.split("/", 1)[0] in carpetas_fijas}
    except (OSError, ValueError, AttributeError):
        manifest_fijo = {}
    claimed: set[str] = set()
    claim_lock = threading.Lock()
    # La red admite muchas descargas a la vez; ffmpeg usa un núcleo por conversión
    cpu = threading.Semaphore(conversiones(settings))
    video_locks: dict[str, threading.Lock] = {}

    def video_lock(video_id: str) -> threading.Lock:
        with claim_lock:
            return video_locks.setdefault(video_id, threading.Lock())

    freno = Freno(cancel, on_event)
    buscas = Turnos(cancel, SEARCH_SLOTS, SEARCH_GAP)
    aviso_sesion = threading.Event()
    registro: list[str] = []  # error exacto de cada fallo (registro.txt)

    def avisar_sesion():
        msg = downloader.sesion_ilegible(settings.cookies_browser)
        if msg and not aviso_sesion.is_set():
            aviso_sesion.set()
            detalle = downloader.SESION_ILEGIBLE.get(settings.cookies_browser, "")
            registro.append(f"Sesión del navegador ({settings.cookies_browser}) no usada: {msg}\n   {detalle}")
            log(f"⚠ {msg} Se sigue sin la sesión.")
            on_event(Event("notice", text=msg + " Mientras tanto se descarga sin tu sesión."))

    def pausa(idx: int):
        """Espera la pausa general; mientras tanto la fila se ve «Esperando» (y vuelve a «Descargando»)."""
        if idx and freno.en_pausa():
            on_event(Event("track", index=idx, status=WAITING, text="Esperando a que YouTube deje seguir."))
            freno.esperar()
            on_event(Event("track", index=idx, status=DOWNLOADING))
        else:
            freno.esperar()

    def download(match: Match, idx: int = 0) -> Path:
        # Dos canciones de la lista pueden apuntar al mismo vídeo: se descarga una sola vez
        with video_lock(match.video_id):
            hit = downloader.cached_original(match.video_id, cache)
            if hit:
                return hit
            tries = 0
            while True:
                pausa(idx)
                if freno.agotado is not None:
                    raise freno.agotado  # YouTube sigue frenando: no se le pide más hasta el segundo intento
                with freno.slots:
                    pausa(idx)
                    freno.turno()
                    epoch = freno.epoch
                    try:
                        path = download_original(match, cache, settings.cookies_browser)
                    except DownloadFailed as exc:
                        avisar_sesion()
                        tries += 1
                        if not exc.bloqueo or tries > len(BLOCK_WAITS) or not freno.bloqueo(epoch, exc):
                            raise
                        continue
                freno.ok()
                avisar_sesion()
                return path
    items: dict[int, cd.Item] = {}
    result = JobResult(folder=folder, mode=mode)
    selected = [(i, t) for i, t in enumerate(col.tracks, 1)
                if (include is None or i in include) and i not in en_fijos]
    puesto = {int(i): k for k, i in enumerate(order or [])}
    selected.sort(key=lambda p: (puesto.get(p[0], len(puesto)), p[0]))  # se prepara en el orden de los CD
    total = len(selected)

    # ---- Sonido (listacd.sonido): nivel, álbum, intros de videoclip y silencios. Todo va en la única
    # conversión desde el original; lo que cambie el resultado entra en la clave de .convertidas.json.
    op = sonido.opciones(settings)
    objetivo = sonido.objetivo(getattr(settings, "volumen", "normal"))
    sb_cache = JsonCache(cache / "sponsorblock.json")
    bordes_cache = JsonCache(cache / "bordes.json")
    # Los álbumes se cuentan con las canciones de los CD ya grabados: una canción recuperada en un reintento
    # sigue siendo de su álbum aunque sea la única que se prepara ahora
    respetar = settings.normalize and getattr(settings, "respetar_album", False)
    todos_alb = sonido.grupos_album(col.tracks, {i for i, _ in selected} | en_fijos) if respetar else {}
    albumes = {i: a for i, a in todos_alb.items() if i not in en_fijos}
    con_grabadas = {a for i, a in todos_alb.items() if i in en_fijos}
    lista_id = col.source_id or col.name

    def clave_album(alb: str) -> str:
        return f"album|{lista_id}|{alb}|{objetivo:g}"

    def ganancia_guardada(alb: str, miembros: set[str]) -> float | None:
        """Ganancia de álbum ya usada (volumen.json). Vale si cubre a todas sus canciones de ahora, o si
        el álbum tiene canciones en un CD ya grabado (tienen que sonar igual que esas)."""
        g = loudness.get(clave_album(alb))
        if not isinstance(g, dict) or not isinstance(g.get("gain"), (int, float)):
            return None
        if alb in con_grabadas or miembros <= set(g.get("miembros") or []):
            return float(g["gain"])
        return None

    def miembros_de(alb: str) -> set[str]:
        return {track_key(col.tracks[i - 1]) for i, a in todos_alb.items() if a == alb}
    pendientes: dict[int, dict] = {}  # canciones de un álbum: se convierten al final con la ganancia del álbum

    def segmentos_de(src_id: str) -> list:
        if not op.quitar_intros or src_id.startswith("local-"):
            return []
        segs = sb_cache.get(src_id)
        if segs is None:
            segs = sonido.segmentos_sponsorblock(src_id)
            if segs is None:
                return []  # sin red a SponsorBlock: se ignora en silencio (se volverá a preguntar otro día)
            sb_cache.put(src_id, [list(s) for s in segs])
        return [tuple(s) for s in segs]

    def filtro_de(src_id: str, original: Path | None) -> tuple[str, float] | None:
        """(filtros previos, duración resultante o 0). None = hace falta el original para medirlo."""
        segs = segmentos_de(src_id)
        if not (segs or op.sin_silencios or op.fundido):
            return "", 0.0
        b = bordes_cache.get(src_id)
        if b is None:
            if original is None:
                return None
            b = sonido.medir_bordes(original)
            if not b:
                return "", 0.0
            bordes_cache.put(src_id, b)
        return sonido.plan_filtro(b, segs, op)

    def avisar_coincidencia(idx: int, t: spotify.Track, m: Match | None, dur_final: float):
        if m is None:
            return
        aviso = aviso_duracion(t.duration_s, dur_final or m.duration_s)
        on_event(Event("match", index=idx, data={
            "video_id": m.video_id, "title": m.title, "artists": list(m.artists), "duration": m.duration_s,
            "final": round(dur_final or 0, 1), "score": round(m.score, 3), "manual": bool(m.manual),
            "aviso": aviso, "revisar": revisar(m) or (bool(aviso) and not m.manual)}))

    def gain_of(loud) -> float:
        return gain_for(tuple(loud) if loud else None, objetivo) if settings.normalize else 0.0

    def reutilizar(key: str) -> Path | None:
        with claim_lock:
            old = reusable.get(key) if key not in claimed else None
            if old is not None:
                claimed.add(key)
        return old

    def item_de(idx: int, t: spotify.Track, m: Match | None, out: Path, convertido: bool) -> cd.Item:
        if mode == "audio":
            seconds = wav_duration(out)
            if convertido and seconds > cd.AUDIO_CD_SECONDS:
                out.unlink(missing_ok=True)
                raise ValueError(f"La versión de YouTube dura {cd.fmt_time(seconds)} y no cabe en un CD "
                                 "de audio. Quítala o usa el modo CD MP3.")
        else:
            covers[idx] = car_friendly_cover(fetch_image(t.cover_url or (m.thumbnail if m else "")))
            seconds = t.duration_s or (m.duration_s if m else 0) or _mp3_seconds(out)
        return cd.Item(idx, seconds, out.stat().st_size, out, t.title, t.artist)

    def convertir(idx: int, t: spotify.Track, m: Match | None, original: Path, src_id: str,
                  gain: float, pre: str) -> cd.Item:
        key = _out_key(src_id, mode, gain, sonido.firma(pre))
        keys[idx] = key
        old = reutilizar(key)  # p. ej. ya convertida antes de «Reintentar» o de elegir otra versión de otra
        if old is not None:
            return item_de(idx, t, m, old, False)
        dst = work / f"{idx:04d}.{'wav' if mode == 'audio' else 'mp3'}"
        out = (to_cd_wav if mode == "audio" else to_mp3)(original, dst, gain, pre=pre)
        return item_de(idx, t, m, out, True)

    def process(idx: int, t: spotify.Track) -> cd.Item | None:
        def step(status: str):
            if cancel.is_set():
                raise Cancelled()
            on_event(Event("track", index=idx, status=status))

        if t.unknown:
            raise LookupError("Pista de un CD sin identificar: no se sabe qué canción es.")
        if mode == "audio" and t.duration_s > cd.AUDIO_CD_SECONDS:
            raise ValueError(f"Dura {cd.fmt_time(t.duration_s)} y no cabe en un CD de audio (80 min). "
                             "Quítala o usa el modo CD MP3.")
        local = local_original(t, propios)
        m: Match | None = None
        if local is not None:
            src_id = local_id(local)
        else:
            step(SEARCHING)
            cached = matches.get(track_key(t))
            try:
                m = Match(**cached) if cached else None
            except TypeError:  # coincidencia guardada por otra versión de ListaCD
                m = None
            if m is None:
                with buscas:
                    m = matcher.find(t)  # SearchFailed si no hay conexión: se reintenta al final
                if m is None:
                    raise LookupError("No está en YouTube Music. Quítala, busca otra versión en Spotify "
                                      "o usa un archivo tuyo.")
                matches.put(track_key(t), m.__dict__)
            src_id = m.video_id

        # ¿Ya se convirtió en una ejecución anterior (p. ej. antes de «Reintentar»)? Se reutiliza sin descargar.
        known = loudness.get(src_id)
        g_alb = ganancia_guardada(albumes[idx], miembros_de(albumes[idx])) if idx in albumes else None
        if (idx not in albumes or g_alb is not None) and (not settings.normalize or known is not None):
            plan = filtro_de(src_id, None)
            if plan is not None:
                g = g_alb if g_alb is not None else gain_of(known)
                key = _out_key(src_id, mode, g, sonido.firma(plan[0]))
                old = reutilizar(key)
                if old is not None:
                    keys[idx] = key
                    avisar_coincidencia(idx, t, m, plan[1])
                    return item_de(idx, t, m, old, False)

        if local is not None:
            original = local  # el archivo del usuario hace de original: una sola conversión, sin YouTube
        else:
            step(DOWNLOADING)
            try:
                original = download(m, idx)
            except DownloadFailed as first:
                if first.bloqueo:
                    raise  # con YouTube frenando, probar otras versiones solo empeora el bloqueo
                # Otra versión de la misma canción (p. ej. la del vídeo oficial) suele descargarse bien
                with buscas:
                    otras = matcher.ranked(t)
                for alt in [c for c in otras if c.video_id != m.video_id][:3]:
                    if cancel.is_set():
                        raise Cancelled()
                    try:
                        original = download(alt, idx)
                        m = alt
                        matches.put(track_key(t), m.__dict__)
                        break
                    except DownloadFailed:
                        continue
                else:
                    raise first
            src_id = m.video_id

        step(CONVERTING)
        with cpu:
            if cancel.is_set():
                raise Cancelled()
            loud = loudness.get(src_id) if settings.normalize else None
            if settings.normalize and loud is None:
                loud = measure_loudness(original)
                if loud is not None:
                    loudness.put(src_id, list(loud))
            pre, dur_final = filtro_de(src_id, original) or ("", 0.0)
            avisar_coincidencia(idx, t, m, dur_final)
            if idx in albumes and loud is not None:
                # Se convierte al final, cuando se conozca el volumen de todo el álbum
                pendientes[idx] = {"t": t, "m": m, "original": original, "src_id": src_id, "pre": pre,
                                   "loud": (float(loud[0]), float(loud[1]), dur_final or t.duration_s
                                            or (m.duration_s if m else 0))}
                return None
            return convertir(idx, t, m, original, src_id, gain_of(loud), pre)

    def convertir_albumes():
        """«Respetar el álbum»: misma ganancia para todas las canciones preparadas de cada álbum."""
        grupos: dict[str, list[int]] = {}
        for i in pendientes:
            grupos.setdefault(albumes[i], []).append(i)
        ganancia = {}
        for alb, idx in grupos.items():
            miembros = miembros_de(alb)
            g = ganancia_guardada(alb, miembros)
            if g is None:
                g = sonido.ganancia_album([pendientes[i]["loud"] for i in idx], objetivo)
                loudness.put(clave_album(alb), {"gain": g, "miembros": sorted(miembros)})
            ganancia[alb] = g

        def uno(i: int):
            p = pendientes[i]
            with cpu:
                if cancel.is_set():
                    raise Cancelled()
                return convertir(i, p["t"], p["m"], p["original"], p["src_id"], ganancia[albumes[i]], p["pre"])

        with ThreadPoolExecutor(max_workers=max(2, os.cpu_count() or 2)) as conv:
            futs = {conv.submit(uno, i): i for i in sorted(pendientes)}
            for fut in as_completed(futs):
                i = futs[fut]
                t = col.tracks[i - 1]
                try:
                    items[i] = fut.result()
                    on_event(Event("track", index=i, status=DONE, data=_ruta(items.get(i))))
                except Cancelled:
                    pass
                except Exception as exc:
                    fallo(i, t, exc)

    log(f"Preparando «{col.name}» ({total} canciones) en {folder}")
    done = 0
    otra_vez: list[tuple[int, spotify.Track]] = []

    def fallo(i: int, t: spotify.Track, exc: Exception):
        msg = str(exc).strip().splitlines()[0][:200] if str(exc).strip() else type(exc).__name__
        result.failed.append((i, f"{t.artist} - {t.title}", msg))
        if getattr(exc, "bloqueo", False):
            result.blocked.add(i)
        registro.append(f"{i}. {t.artist} - {t.title}\n   {msg}\n   {getattr(exc, 'detail', '') or repr(exc)}")
        on_event(Event("track", index=i, status=FAILED, text=msg))
        log(f"✗ {t.artist} - {t.title}: {msg}")

    # Los turnos de búsqueda/descarga limitan lo que se le pide a YouTube; el resto espera su turno en cola
    with ThreadPoolExecutor(max_workers=max(conversiones(settings), DOWNLOAD_SLOTS + SEARCH_SLOTS)) as pool:
        futures = {pool.submit(process, i, t): (i, t) for i, t in selected}
        try:
            for fut in as_completed(futures):
                i, t = futures[fut]
                try:
                    hecho = fut.result()
                    if hecho is not None:  # None = de un álbum: se convierte al final
                        items[i] = hecho
                        on_event(Event("track", index=i, status=DONE, data=_ruta(items.get(i))))
                except Cancelled:
                    pass
                except (DownloadFailed, SearchFailed) as exc:
                    # YouTube suele frenar tras muchas descargas seguidas (o se cortó internet un momento):
                    # se reintenta al final, sin prisas
                    otra_vez.append((i, t))
                    texto = ("Se cortó la conexión al buscarla. Se volverá a intentar al final."
                             if isinstance(exc, SearchFailed) else
                             "YouTube ha frenado la descarga. Se volverá a intentar al final.")
                    on_event(Event("track", index=i, status=WAITING, text=texto))
                    continue
                except Exception as exc:
                    fallo(i, t, exc)
                done += 1
                on_event(Event("progress", done=done, total=total))
        finally:
            if cancel.is_set():
                pool.shutdown(cancel_futures=True)

    if otra_vez and not cancel.is_set():
        log(f"Reintentando {len(otra_vez)} canciones que no se pudieron descargar, de una en una…")
        on_event(Event("wait", seconds=RETRY_PAUSE, motivo="retry",
                       text="Se volverán a intentar las que YouTube frenó."))
        cancel.wait(RETRY_PAUSE)
        on_event(Event("wait", seconds=0, text="Se reanudan las descargas."))
        freno.reiniciar()
        for i, t in sorted(otra_vez):
            if cancel.is_set():
                break
            try:
                hecho = process(i, t)
                if hecho is not None:
                    items[i] = hecho
                    on_event(Event("track", index=i, status=DONE, data=_ruta(items.get(i))))
            except Cancelled:
                break
            except Exception as exc:
                fallo(i, t, exc)
            done += 1
            on_event(Event("progress", done=done, total=total))

    if pendientes and not cancel.is_set():
        convertir_albumes()

    if cancel.is_set():
        result.cancelled = True
        shutil.rmtree(work, ignore_errors=True)
        log("Cancelado.")
        return result

    # ---- Reparto en discos.
    # 1) Se apartan las carpetas «Disco N» anteriores a .viejo. En Windows renombrar falla si hay
    #    algún archivo abierto: en ese caso se deshace y se avisa sin haber tocado nada.
    # Nombres nuevos en cada ejecución: si quedaron restos bloqueados de otra, no estorban.
    for stale in list(folder.glob(".viejo-*")) + list(folder.glob(".nuevo-*")):
        shutil.rmtree(stale, ignore_errors=True)
    # Corto a propósito: forma parte de la ruta de cada archivo mientras se monta el disco (rutas de Windows)
    run_id = f"{int(time.time() * 1000) % 10**9:x}{os.getpid() % 256:02x}"
    old_dir = folder / f".viejo-{run_id}"
    old_dir.mkdir()
    moved: list[str] = []
    for old in sorted(p for p in folder.glob("Disco *") if p.is_dir() and p.name not in carpetas_fijas):
        try:
            old.rename(old_dir / old.name)
            moved.append(old.name)
        except OSError:
            for name in moved:
                try:
                    (old_dir / name).rename(folder / name)
                except OSError:
                    pass
            raise FolderBusy(f"No se puede actualizar «{old.name}» porque hay un archivo suyo abierto "
                             "(¿en un reproductor o en el Explorador?). Ciérralo y pulsa «Reintentar».")
    for it in items.values():  # los reutilizados ahora están dentro de .viejo
        try:
            rel = it.path.relative_to(folder)
        except ValueError:
            continue
        if rel.parts and rel.parts[0].startswith("Disco "):
            it.path = old_dir / rel

    # 2) Se montan los discos nuevos en .nuevo y se ponen en su sitio. Si algo falla a mitad, se deshace
    #    todo y los discos anteriores vuelven a su sitio (nada a medias).
    staging = folder / f".nuevo-{run_id}"
    staging.mkdir()
    moves: list[tuple[Path, Path]] = []  # (de dónde, a dónde) de cada archivo, para deshacer
    placed: list[tuple[Path, Path]] = []  # carpetas «Disco N» ya puestas en su sitio
    manifest: dict[str, str] = dict(manifest_fijo)
    try:
        ordered = [items[i] for i in sorted(items, key=lambda i: (puesto.get(i, len(puesto)), i))]
        result.discs = [d for d in cd.plan(ordered, mode, fijas_al_plan(fijas, set(fijos))) if d.items]
        for disc, n in zip(result.discs, numeros_libres(set(fijos), len(result.discs))):
            disc.number = n
        n_discos = len(result.discs) + len(fijos)
        for disc in result.discs:
            disc.folder = staging / f"Disco {disc.number}"
            disc.folder.mkdir()
            album = col.name if n_discos == 1 else f"{col.name} (Disco {disc.number})"
            for n, it in enumerate(disc.items, 1):
                t = col.tracks[it.index - 1]
                stem = _file_stem(n, t, mode, stem_budget(disc.folder, it.path.suffix))
                dst = disc.folder / (stem + it.path.suffix)
                shutil.move(str(it.path), dst)
                moves.append((it.path, dst))
                it.path = dst
                if it.index in keys:
                    manifest[keys[it.index]] = f"Disco {disc.number}/{dst.name}"
                if mode == "audio":
                    tag_wav(dst, t, n, album)
                else:
                    tag_mp3(dst, t, covers.get(it.index), n, t.album or col.name)
                    it.size = dst.stat().st_size
            if mode == "audio":
                disc.cue = cd.write_cue(disc, album, disc.folder / f"Disco {disc.number}.cue")

        for disc in result.discs:
            final = folder / f"Disco {disc.number}"
            disc.folder.rename(final)
            placed.append((disc.folder, final))
            disc.folder = final
            for it in disc.items:
                it.path = final / it.path.name
            if disc.cue:
                disc.cue = final / disc.cue.name
    except Exception as exc:
        _deshacer_reparto(folder, old_dir, moves, placed, carpetas_fijas)
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(old_dir, ignore_errors=True)
        result.discs = []
        raise RuntimeError(f"No se pudieron montar los discos ({exc}). Los discos que ya había siguen como "
                           "estaban; pulsa «Reintentar».") from exc
    result.discs = sorted(result.discs + list(fijos.values()), key=lambda d: d.number)
    (folder / "canciones_no_encontradas.txt").unlink(missing_ok=True)
    shutil.rmtree(staging, ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(old_dir, ignore_errors=True)  # lo que no se reutilizó
    (folder / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    (folder / "registro.txt").unlink(missing_ok=True)
    if registro:
        (folder / "registro.txt").write_text(
            "Canciones que no se pudieron preparar y el error exacto (para pedir ayuda):\n\n"
            + "\n\n".join(registro) + "\n", encoding="utf-8")
    if result.failed:
        (folder / "canciones_no_encontradas.txt").write_text(
            "\n".join(f"{i}. {name}  →  {why}" for i, name, why in sorted(result.failed)) + "\n",
            encoding="utf-8",
        )

    unit = "de audio" if mode == "audio" else "MP3"
    log(f"Listo: {len(items)} canciones en {len(result.discs)} CD {unit}. "
        f"{len(result.failed)} no se pudieron conseguir.")
    return result
