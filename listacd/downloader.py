"""Descarga del audio original, medición de volumen, conversión y etiquetas.

Para no perder calidad:
  * Se descarga y guarda en caché el audio ORIGINAL de YouTube Music, sin recodificar.
  * Desde ese original se genera directamente el formato final (WAV de CD o MP3),
    de modo que solo hay una conversión con pérdida como mucho (nunca MP3 -> WAV).
  * El remuestreo a 44,1 kHz usa SoX (soxr, precisión 28 bits) y dither triangular al pasar a 16 bits.
  * "Igualar volumen" solo aplica una ganancia fija por canción (sin compresión ni limitador),
    y nunca sube tanto como para que un pico supere -1 dBTP.
"""

from __future__ import annotations

import io
import os
import re
from pathlib import Path

import requests

from .config import find_binary, run
from .matcher import Match
from .spotify import Track

INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
TARGET_LUFS = -12.0
MAX_TRUE_PEAK = -1.0


class FFmpegMissing(RuntimeError):
    pass


def ffmpeg() -> str:
    path = find_binary("ffmpeg")
    if not path:
        raise FFmpegMissing("No se encontró ffmpeg (debería venir incluido con ListaCD).")
    return path


def safe_name(name: str, max_len: int = 150, ascii_cd: bool = False) -> str:
    """Nombre válido en Windows/macOS/Linux.

    ascii_cd=True deja solo caracteres representables en Windows-1252, para que la hoja
    .cue (que usan los programas de grabación) siempre encuentre el archivo.
    """
    name = INVALID_CHARS.sub("_", name)
    if ascii_cd:
        name = name.encode("cp1252", "replace").decode("cp1252").replace("?", "_")
    name = re.sub(r"\s+", " ", name).strip().rstrip(".")
    if name.upper() in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(r"(?i)(com|lpt)\d", name):
        name = f"_{name}"
    return name[:max_len].rstrip(" .") or "sin_nombre"


# ----------------------------------------------------------------------- descarga


class DownloadFailed(RuntimeError):
    """YouTube no dejó descargar el audio con ningún cliente.

    `detail` guarda el error original de yt-dlp (para registro.txt) y `bloqueo` dice si YouTube
    frenó la descarga (403 o «no eres un robot»), que suele arreglarse esperando o con la sesión del navegador.
    """

    def __init__(self, message: str, detail: str = "", bloqueo: bool = False):
        super().__init__(message)
        self.detail, self.bloqueo = detail, bloqueo


def _no_es_bloqueo(t: str) -> bool:
    """Problemas del propio vídeo (edad, privado, retirado): esperar o cambiar de cliente no los arregla."""
    return (("confirm your age" in t or "age-restricted" in t or "age restricted" in t or "inappropriate" in t)
            or "private video" in t or "unavailable" in t or "not available" in t or "removed" in t)


def es_bloqueo(text: str) -> bool:
    """YouTube frena las descargas en general (403/429/«no eres un robot»), no un vídeo concreto."""
    t = text.lower().replace("’", "'")
    if _no_es_bloqueo(t):
        return False
    return any(x in t for x in ("403", "forbidden", "not a bot", "confirm you're", "429", "too many requests"))


def motivo_bloqueo(text: str) -> str:
    """Código corto del motivo de una espera para la interfaz: rate (429), bot o forbidden (403)."""
    t = text.lower().replace("’", "'")
    if "429" in t or "too many requests" in t:
        return "rate"
    if "not a bot" in t or "confirm you're" in t or "sign in" in t:
        return "bot"
    return "forbidden"


# Navegadores cuya sesión de YouTube puede usar yt-dlp. Firefox primero: Chrome y Edge cifran sus cookies
# de una forma que yt-dlp a veces no puede leer. (valor, nombre, carpeta base, ruta dentro)
_NAVEGADORES = [
    ("firefox", "Firefox", "APPDATA", ("Mozilla", "Firefox", "Profiles")),
    ("operagx", "Opera GX", "APPDATA", ("Opera Software", "Opera GX Stable")),
    ("opera", "Opera", "APPDATA", ("Opera Software", "Opera Stable")),
    ("edge", "Microsoft Edge", "LOCALAPPDATA", ("Microsoft", "Edge", "User Data")),
    ("chrome", "Google Chrome", "LOCALAPPDATA", ("Google", "Chrome", "User Data")),
    ("brave", "Brave", "LOCALAPPDATA", ("BraveSoftware", "Brave-Browser", "User Data")),
]


def _carpeta_navegador(base: str, partes) -> Path | None:
    raiz = os.environ.get(base)
    return Path(raiz, *partes) if raiz else None


def navegadores() -> list[tuple[str, str]]:
    """Navegadores instalados en este PC (valor para Ajustes, nombre para el usuario)."""
    out = []
    for valor, nombre, base, partes in _NAVEGADORES:
        carpeta = _carpeta_navegador(base, partes)
        if carpeta and carpeta.is_dir():
            out.append((valor, nombre))
    return out


def cookie_spec(valor: str) -> tuple | None:
    """Lo que yt-dlp espera en `cookiesfrombrowser`. Opera GX es Opera con otra carpeta."""
    if not valor:
        return None
    if valor == "operagx":
        carpeta = _carpeta_navegador("APPDATA", ("Opera Software", "Opera GX Stable"))
        return ("opera", str(carpeta)) if carpeta else ("opera",)
    return (valor,)


# Si YouTube responde 403 con un cliente, a menudo funciona con otro. None = los de yt-dlp.
BLOQUEOS_MAX = 3
CLIENT_ATTEMPTS: list[list[str] | None] = [
    None, ["tv"], ["web_safari"], ["android_vr"], ["mweb"], ["tv_simply"], ["ios"],
]


def _clean_partial(cache: Path, video_id: str) -> None:
    for p in cache.glob(f"{video_id}.*"):
        if p.suffix in (".part", ".ytdl") or p.name.endswith((".part", ".ytdl")) or p.stat().st_size == 0:
            p.unlink(missing_ok=True)


def explain_download_error(text: str) -> str:
    """Traduce los errores de yt-dlp a algo que el usuario pueda entender y resolver."""
    t = text.lower().replace("’", "'")
    if "confirm your age" in t or "age-restricted" in t or "age restricted" in t or ("age" in t and "restrict" in t):
        return "El vídeo tiene restricción de edad. En Ajustes elige el navegador con el que entras en YouTube."
    if "private video" in t:
        return "El vídeo es privado y no se puede descargar. Usa un archivo tuyo o quita la canción."
    if "unavailable" in t or "not available" in t or "removed" in t:
        return "El vídeo ya no está disponible en YouTube."
    if "429" in t or "too many requests" in t:
        return ("YouTube ha frenado las descargas por hacer muchas seguidas. Espera unos minutos y pulsa "
                "«Reintentar», o usa la sesión de tu navegador.")
    if "403" in t or "forbidden" in t:
        return ("YouTube bloqueó la descarga (error 403). Pulsa «Reintentar»; si sigue fallando, "
                "en Ajustes elige el navegador con el que entras en YouTube.")
    if "sign in" in t or "bot" in t or "confirm" in t:
        return "YouTube pide verificar que no eres un robot. En Ajustes elige el navegador con el que entras en YouTube."
    if "timed out" in t or "connection" in t or "network" in t or "resolve" in t:
        return "Se cortó la conexión a internet. Pulsa «Reintentar»."
    return "No se pudo descargar de YouTube. Pulsa «Reintentar»."


# Pausas de yt-dlp entre peticiones y antes de cada descarga (segundos). Moderadas: lo justo para no parecer
# un robot sin alargar mucho la preparación. Las pruebas las ponen a 0.
YTDLP_PAUSAS = {"sleep_interval_requests": 0.75, "sleep_interval": 1.0, "max_sleep_interval": 3.0}

# Navegadores cuya sesión no se pudo leer en esta ejecución: valor → error. Se deja de intentar (cada intento
# fallido es lento) y la interfaz avisa con sesion_ilegible(). Se limpia al comprobar la sesión con éxito.
SESION_ILEGIBLE: dict[str, str] = {}
_NOMBRES = {v: n for v, n, _b, _p in _NAVEGADORES}
_CHROMIUM = {"operagx", "opera", "edge", "chrome", "brave"}
AUDIO_EXTS = {".m4a", ".webm", ".opus", ".mp3", ".mp4", ".ogg", ".aac", ".flac", ".wav", ".mka"}


def nombre_navegador(valor: str) -> str:
    return _NOMBRES.get(valor, valor or "el navegador")


def mensaje_sesion(valor: str, error: str = "") -> str:
    """Qué hacer cuando no se puede leer la sesión de un navegador (lo más habitual: está abierto)."""
    nombre, e = nombre_navegador(valor), (error or "").lower()
    if "could not find" in e or "no such" in e or "not found" in e or "profile" in e and "not" in e:
        return (f"No se encuentra la sesión de {nombre} en este PC. Abre {nombre}, entra en youtube.com "
                "y vuelve a probar, o elige otro navegador.")
    if valor in _CHROMIUM:
        return (f"No se puede leer la sesión de {nombre} mientras está abierto. Cierra {nombre} del todo "
                "y vuelve a probar, o usa Firefox (es el que mejor funciona).")
    return f"No se pudo leer la sesión de {nombre}. Ciérralo del todo y vuelve a probar."


def sesion_ilegible(valor: str) -> str:
    """Mensaje para el usuario si la sesión de `valor` no se pudo leer en esta ejecución ("" si va bien)."""
    return mensaje_sesion(valor, SESION_ILEGIBLE[valor]) if valor and valor in SESION_ILEGIBLE else ""


def _error_completo(exc: BaseException) -> str:
    txt = str(exc) or type(exc).__name__
    ctx = exc.__cause__ or exc.__context__
    if ctx is not None and str(ctx) and str(ctx) not in txt:
        txt += f" ({type(ctx).__name__}: {ctx})"
    return txt


def _es_error_sesion(exc: BaseException, text: str) -> bool:
    import yt_dlp

    try:
        from yt_dlp.cookies import CookieLoadError
    except ImportError:  # yt-dlp antiguo
        CookieLoadError = ()
    if CookieLoadError and isinstance(exc, CookieLoadError):
        return True
    return "cookie" in text.lower() and not isinstance(exc, yt_dlp.utils.DownloadError)


def es_demasiadas(text: str) -> bool:
    t = text.lower()
    return "429" in t or "too many requests" in t


def cached_original(video_id: str, cache: Path) -> Path | None:
    """El original ya descargado (sin restos a medias ni temporales de yt-dlp)."""
    for p in cache.glob(f"{video_id}.*"):
        if p.suffix.lower() in AUDIO_EXTS and ".temp" not in p.suffixes and ".part" not in p.suffixes \
                and p.stat().st_size > 0:
            return p
    return None


def _ydl_base(cache: Path, cookies_browser: str) -> dict:
    base = {
        "outtmpl": str(cache / "%(id)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "retries": 5,
        "fragment_retries": 5,
        # Pedir el audio en trozos evita que YouTube frene la descarga a velocidad de reproducción
        "http_chunk_size": 10 * 1024 * 1024,
        "ffmpeg_location": ffmpeg(),
        **{k: v for k, v in YTDLP_PAUSAS.items() if v},
    }
    deno = find_binary("deno")
    if deno:
        base["js_runtimes"] = {"deno": {"path": deno}}
    if cookies_browser and cookies_browser not in SESION_ILEGIBLE:
        base["cookiesfrombrowser"] = cookie_spec(cookies_browser)
    return base


def download_original(match: Match, cache: Path, cookies_browser: str = "") -> Path:
    """Descarga el mejor audio disponible tal cual (sin recodificar) a la caché.

    Si YouTube rechaza la descarga (403), lo vuelve a intentar con otros clientes de YouTube. Si dice que
    van demasiadas seguidas (429), no: cambiar de cliente no lo arregla y solo empeora el bloqueo; quien
    llama (core) espera y vuelve a probar.
    """
    found = cached_original(match.video_id, cache)
    if found:
        return found

    import yt_dlp

    base = _ydl_base(cache, cookies_browser)
    last = ""
    # 403/«robot» seguidos: con BLOQUEOS_MAX es un bloqueo general (de toda la conexión) y seguir probando
    # clientes solo alarga la espera y empeora el bloqueo; core espera y vuelve a probar más tarde
    bloqueos = 0
    for n, clients in enumerate(CLIENT_ATTEMPTS):
        opts = dict(base)
        # 141 = AAC 256 kbps (solo con YouTube Premium y cookies). Si no, el mejor audio
        # (normalmente Opus ~160 kbps) evitando las versiones "drc" comprimidas.
        opts["format"] = ("141/bestaudio[format_id!*=drc]/bestaudio/best" if n == 0
                          else "bestaudio[format_id!*=drc]/bestaudio/best")
        if clients:
            opts["extractor_args"] = {"youtube": {"player_client": clients}}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(match.url, download=True)
                path = Path(ydl.prepare_filename(info))
            if path.exists() and path.stat().st_size > 0:
                _anotar(True)
                return path
            found = cached_original(match.video_id, cache)
            if found:
                _anotar(True)
                return found
            last = "yt-dlp no generó ningún archivo de audio"
        except Exception as exc:  # DownloadError, o no se pudo leer la sesión del navegador
            last = _error_completo(exc)
            if "cookiesfrombrowser" in base and _es_error_sesion(exc, last):
                # Sesión ilegible (navegador abierto…): se apunta, se avisa y se sigue sin ella
                SESION_ILEGIBLE[cookies_browser] = last
                base.pop("cookiesfrombrowser", None)
                last = f"No se pudo leer la sesión del navegador: {last}"
                _clean_partial(cache, match.video_id)
                continue
            if _no_es_bloqueo(last.lower().replace("’", "'")):
                break  # edad, privado o retirado: no se arregla cambiando de cliente
            if es_demasiadas(last):
                break  # 429: hay que esperar, no insistir
            bloqueos = bloqueos + 1 if es_bloqueo(last) else 0
            if bloqueos >= BLOQUEOS_MAX:
                break
        _clean_partial(cache, match.video_id)
    if not (_no_es_bloqueo(last.lower().replace("’", "'")) or es_demasiadas(last)):
        _anotar(False)  # edad/privado/429 no dicen nada de si el yt-dlp actualizado funciona
    raise DownloadFailed(explain_download_error(last), detail=last, bloqueo=es_bloqueo(last))


def _anotar(ok: bool) -> None:
    try:
        from . import actualizar

        actualizar.anotar_descarga(ok)
    except Exception:
        pass


# Vídeo corto y estable para comprobar que la sesión del navegador sirve («Me at the zoo»)
TEST_VIDEO = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


def probar_sesion(valor: str) -> dict:
    """Comprueba que yt-dlp puede leer la sesión de YouTube de `valor` y hace una consulta de prueba.

    Devuelve {ok, message, cookies}. No descarga nada.
    """
    if not valor:
        return {"ok": True, "message": "Sin sesión del navegador: se descarga como invitado.", "cookies": 0}
    import yt_dlp

    nombre = nombre_navegador(valor)
    opts = {"quiet": True, "no_warnings": True, "noprogress": True, "skip_download": True,
            "cookiesfrombrowser": cookie_spec(valor)}
    deno = find_binary("deno")
    if deno:
        opts["js_runtimes"] = {"deno": {"path": deno}}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            jar = ydl.cookiejar
            yt = [c for c in jar if "youtube.com" in (getattr(c, "domain", "") or "")]
            if not yt:
                SESION_ILEGIBLE.pop(valor, None)
                return {"ok": False, "cookies": 0,
                        "message": f"{nombre} no tiene abierta la sesión de YouTube. Entra en youtube.com con "
                                   f"{nombre} (con tu cuenta), ciérralo y vuelve a probar."}
            try:
                ydl.extract_info(TEST_VIDEO, download=False)
            except Exception as exc:
                text = _error_completo(exc)
                if _es_error_sesion(exc, text):
                    raise
                SESION_ILEGIBLE.pop(valor, None)
                return {"ok": True, "cookies": len(yt),
                        "message": f"La sesión de {nombre} se lee bien, pero ahora YouTube no responde: "
                                   f"{explain_download_error(text)}"}
    except Exception as exc:
        text = _error_completo(exc)
        SESION_ILEGIBLE[valor] = text
        return {"ok": False, "cookies": 0, "message": mensaje_sesion(valor, text)}
    SESION_ILEGIBLE.pop(valor, None)
    return {"ok": True, "cookies": len(yt), "message": f"La sesión de {nombre} funciona. Se usará para descargar."}


# --------------------------------------------------------------------------- audio


def measure_loudness(src: Path) -> tuple[float, float] | None:
    """Devuelve (sonoridad integrada en LUFS, pico real en dBTP) o None si falla."""
    r = run([ffmpeg(), "-hide_banner", "-nostats", "-i", str(src), "-vn",
             "-af", "ebur128=peak=true", "-f", "null", "-"])
    summary = r.stderr[r.stderr.rfind("Summary:"):]
    i = re.search(r"I:\s*(-?[\d.]+|-inf) LUFS", summary)
    pk = re.search(r"Peak:\s*(-?[\d.]+|-inf) dBFS", summary)
    if not i or not pk or "inf" in i.group(1):
        return None
    return float(i.group(1)), float(pk.group(1)) if "inf" not in pk.group(1) else -99.0


def gain_for(loudness: tuple[float, float] | None, target: float = TARGET_LUFS) -> float:
    """Ganancia (dB) para llevar la canción a `target` LUFS sin que el pico pase de MAX_TRUE_PEAK."""
    if loudness is None:
        return 0.0
    lufs, peak = loudness
    gain = target - lufs
    gain = min(gain, MAX_TRUE_PEAK - peak)  # no provocar saturación
    return round(gain, 2)


_SOXR_OK: bool | None = None
LAST_FILTER = ""  # cadena de filtros que funcionó (para la comprobación interna)


def _soxr() -> bool:
    global _SOXR_OK
    if _SOXR_OK is None:
        r = run([ffmpeg(), "-hide_banner", "-h", "filter=aresample"])
        _SOXR_OK = "soxr" in r.stdout
    return _SOXR_OK


def _filter_chains(gain_db: float, sample_fmt: str, dither: bool, pre: str = "") -> list[str]:
    """Cadenas de filtros de mejor a peor; se usa la primera que acepte este ffmpeg.

    `pre` = recortes y fundidos (listacd.sonido), en la misma pasada: una sola conversión.
    """
    vol = (f"{pre}," if pre else "") + (f"volume={gain_db}dB," if abs(gain_db) >= 0.05 else "")
    fmt = f"aformat=sample_fmts={sample_fmt}:channel_layouts=stereo"
    dith = ":dither_method=triangular" if dither else ""
    chains = []
    if _soxr():
        chains.append(f"{vol}aresample=44100:resampler=soxr:precision=28{dith},{fmt}")
    chains.append(f"{vol}aresample=44100{dith},{fmt}")
    chains.append(f"{vol}aresample=44100,{fmt}")
    return chains


def _convert(src: Path, dst: Path, gain_db: float, codec_args: list[str],
             sample_fmt: str, dither: bool, pre: str = "") -> Path:
    global LAST_FILTER
    tmp = dst.with_name(dst.stem + ".tmp" + dst.suffix)
    err = ""
    for chain in _filter_chains(gain_db, sample_fmt, dither, pre):
        cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
               "-map", "0:a:0", "-vn", "-sn", "-map_metadata", "-1",
               "-af", chain, *codec_args, str(tmp)]
        r = run(cmd)
        if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 1000:
            LAST_FILTER = chain
            tmp.replace(dst)
            return dst
        err = r.stderr.strip()
        tmp.unlink(missing_ok=True)
    raise RuntimeError(f"ffmpeg falló: {err[-600:]}")


def to_cd_wav(src: Path, dst: Path, gain_db: float = 0.0, pre: str = "") -> Path:
    """WAV PCM 16 bits / 44,1 kHz / estéreo: exactamente el formato de un CD de audio."""
    return _convert(src, dst, gain_db, ["-c:a", "pcm_s16le", "-f", "wav"], "s16", dither=True, pre=pre)


def to_mp3(src: Path, dst: Path, gain_db: float = 0.0, pre: str = "") -> Path:
    """MP3 320 kbps CBR a 44,1 kHz con el codificador LAME en su modo más preciso.

    CBR en lugar de VBR porque algunas radios de coche antiguas no llevan bien el VBR.
    """
    return _convert(src, dst, gain_db,
                    ["-c:a", "libmp3lame", "-b:a", "320k", "-compression_level", "0",
                     "-id3v2_version", "0", "-f", "mp3"],
                    "s16p|fltp|s16", dither=False, pre=pre)


def wav_duration(path: Path) -> float:
    from mutagen.wave import WAVE

    return WAVE(path).info.length


# ------------------------------------------------------------------------ etiquetas


def fetch_image(url: str) -> bytes | None:
    if not url:
        return None
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        return r.content
    except Exception:
        return None


def car_friendly_cover(data: bytes | None, size: int = 500) -> bytes | None:
    """Carátula JPEG de 500x500 como máximo: algunas radios no leen imágenes grandes o PNG."""
    if not data:
        return None
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((size, size))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=90, optimize=True)
        return out.getvalue()
    except Exception:
        return data if data[:3] == b"\xff\xd8\xff" else None


def tag_mp3(path: Path, t: Track, cover: bytes | None, track_no: int = 0, album: str = ""):
    from mutagen.id3 import APIC, ID3, TALB, TDRC, TIT2, TPE1, TPE2, TRCK, TSRC, ID3NoHeaderError

    try:
        ID3(path).delete(path)
    except ID3NoHeaderError:
        pass
    tags = ID3()
    tags.add(TIT2(encoding=3, text=t.title))
    tags.add(TPE1(encoding=3, text=t.artist))
    if album or t.album:
        tags.add(TALB(encoding=3, text=album or t.album))
    if t.album_artist:
        tags.add(TPE2(encoding=3, text=t.album_artist))
    if track_no:
        tags.add(TRCK(encoding=3, text=str(track_no)))
    if t.release_date:
        tags.add(TDRC(encoding=3, text=t.release_date[:4]))
    if t.isrc:
        tags.add(TSRC(encoding=3, text=t.isrc))
    if cover:
        tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=cover))
    # ID3v2.3 + ID3v1: lo que mejor leen las radios de coche
    tags.save(path, v2_version=3, v1=2)


def tag_wav(path: Path, t: Track, track_no: int = 0, album: str = ""):
    """Etiquetas informativas en el WAV (no se graban en el CD, pero ayudan a identificarlo)."""
    from mutagen.id3 import TALB, TIT2, TPE1, TRCK
    from mutagen.wave import WAVE

    f = WAVE(path)
    if f.tags is None:
        f.add_tags()
    f.tags.add(TIT2(encoding=3, text=t.title))
    f.tags.add(TPE1(encoding=3, text=t.artist))
    if album:
        f.tags.add(TALB(encoding=3, text=album))
    if track_no:
        f.tags.add(TRCK(encoding=3, text=str(track_no)))
    f.save()
