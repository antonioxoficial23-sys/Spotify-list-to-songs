"""Sonido para el coche: niveles de volumen con nombre, «Respetar el álbum», intros de videoclip y silencios.

Todo se aplica en la MISMA conversión desde el original en caché (una sola codificación con pérdida):
aquí solo se decide la cadena de filtros de ffmpeg que va delante del remuestreo, y su firma para la
clave de `.convertidas.json` (si cambia el resultado, cambia la clave; si no cambia nada, la clave es
la de siempre y se reutiliza lo ya convertido).

- Intros de videoclip: la base de datos comunitaria de SponsorBlock marca en muchos vídeos musicales los
  tramos «music_offtopic» (la peliculita antes de la canción, los créditos…). Es la misma API que usa
  la opción `--sponsorblock-remove` de yt-dlp, con su misma consulta anónima: solo se mandan los 4
  primeros caracteres del hash del vídeo. Si no hay red o no responde, se sigue sin cortar nada.
- «Sin silencios entre canciones»: se miden los silencios del principio y del final (silencedetect)
  y se recortan; opcionalmente, un fundido de salida corto.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

# valor guardado → (nombre para el usuario, objetivo en LUFS)
NIVELES = {
    "suave": ("Suave", -16.0),
    "normal": ("Normal", -12.0),
    "fuerte": ("Fuerte para coche ruidoso", -9.0),
}

SB_API = "https://sponsor.ajay.app/api/skipSegments/"
SB_TIMEOUT = 4

SILENCIO_DB = -50  # por debajo de esto se considera silencio
SILENCIO_MIN = 0.4  # silencios más cortos no se tocan
DEJAR_INICIO = 0.05  # lo que se deja de silencio al principio y al final (para que no suene cortado)
DEJAR_FINAL = 0.3
FUNDIDO = 2.5  # fundido de salida opcional (s)
FUNDIDO_CORTE = 0.6  # fundido corto cuando se corta en mitad del vídeo (evita un «clic»)
MIN_QUEDA = 0.5  # si tras los cortes queda menos de esta fracción (o de MIN_SEGUNDOS), no se corta nada
MIN_SEGUNDOS = 30.0


def objetivo(nivel: str) -> float:
    return NIVELES.get(nivel, NIVELES["normal"])[1]


def nombre_nivel(nivel: str) -> str:
    return NIVELES.get(nivel, NIVELES["normal"])[0]


# ------------------------------------------------------------------ álbum
def sonoridad_album(medidas: list[tuple[float, float, float]]) -> float:
    """Sonoridad conjunta (LUFS) de varias canciones (lufs, pico, segundos): media de energía por duración."""
    tot = sum(max(1.0, s) for _l, _p, s in medidas)
    energia = sum(max(1.0, s) * 10 ** (lufs / 10) for lufs, _p, s in medidas) / tot
    return 10 * math.log10(energia)


def ganancia_album(medidas: list[tuple[float, float, float]], objetivo_lufs: float) -> float:
    """Una sola ganancia para todo el álbum (como ReplayGain de álbum): no aplasta la balada frente al éxito."""
    if not medidas:
        return 0.0
    from .downloader import gain_for

    return gain_for((sonoridad_album(medidas), max(p for _l, p, _s in medidas)), objetivo_lufs)


def grupos_album(tracks, incluidas: set[int]) -> dict[int, str]:
    """Posición (1..N) → álbum, solo para álbumes con 2 o más canciones entre las incluidas."""
    por: dict[str, list[int]] = {}
    for i, t in enumerate(tracks, 1):
        alb = " ".join((getattr(t, "album", "") or "").lower().split())
        if i in incluidas and alb and not getattr(t, "unknown", False):
            por.setdefault(alb, []).append(i)
    return {i: alb for alb, idx in por.items() if len(idx) >= 2 for i in idx}


# --------------------------------------------------------------- SponsorBlock
def segmentos_sponsorblock(video_id: str, get=None) -> list[tuple[float, float]] | None:
    """Tramos «music_offtopic» del vídeo. [] = no hay; None = no se pudo preguntar (se ignora)."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id or ""):
        return []  # archivo propio u otra fuente: no es un vídeo de YouTube
    if get is None:
        import requests

        get = requests.get
    prefijo = hashlib.sha256(video_id.encode()).hexdigest()[:4]
    try:
        r = get(SB_API + prefijo, params={"categories": json.dumps(["music_offtopic"]),
                                          "actionTypes": json.dumps(["skip"])},
                timeout=SB_TIMEOUT, headers={"User-Agent": "ListaCD"})
        if r.status_code == 404:
            return []
        if r.status_code != 200:
            return None
        data = r.json()
    except Exception:
        return None
    out = []
    for v in data if isinstance(data, list) else []:
        if not isinstance(v, dict) or v.get("videoID") != video_id:
            continue
        for s in v.get("segments") or []:
            try:
                a, b = (float(x) for x in s["segment"][:2])
            except (KeyError, TypeError, ValueError):
                continue
            if s.get("category", "music_offtopic") == "music_offtopic" and b > a:
                out.append((a, b))
    return sorted(out)


# ------------------------------------------------------------------ bordes
def medir_bordes(src: Path) -> dict | None:
    """Duración real y silencios de los extremos: {dur, ini (fin del silencio inicial), fin (empieza el final)}."""
    from .config import run
    from .downloader import ffmpeg

    r = run([ffmpeg(), "-hide_banner", "-i", str(src), "-vn",
             "-af", f"silencedetect=noise={SILENCIO_DB}dB:d={SILENCIO_MIN}", "-f", "null", "-"])
    err = r.stderr.replace("\r", "\n")
    tiempos = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    dur = max([int(h) * 3600 + int(m) * 60 + float(s) for h, m, s in tiempos] or [0.0])
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", err)]
    dur = max([dur] + ends)
    if dur <= 0:
        return None
    ini, fin = 0.0, dur
    if starts and starts[0] <= 0.05 and ends:
        ini = ends[0]
    if starts and (len(ends) < len(starts) or ends[-1] >= dur - 0.05) and starts[-1] > ini:
        fin = starts[-1]
    if fin - ini < 1.0:  # todo silencio (o casi): no se toca
        ini, fin = 0.0, dur
    return {"dur": round(dur, 3), "ini": round(ini, 3), "fin": round(fin, 3)}


# ------------------------------------------------------------------ tramos
def _restar(rangos, cortes):
    for a, b in sorted(cortes):
        nuevo = []
        for x, y in rangos:
            if b <= x or a >= y:
                nuevo.append((x, y))
                continue
            if a > x:
                nuevo.append((x, a))
            if b < y:
                nuevo.append((b, y))
        rangos = nuevo
    return [(x, y) for x, y in rangos if y - x >= 0.5]


def tramos(dur: float, cortes=(), ini: float = 0.0, fin: float | None = None) -> list[tuple[float, float]]:
    """Trozos del original que se quedan (en segundos)."""
    fin = dur if fin is None else fin
    base = [(ini, fin)]
    out = _restar(base, cortes)
    if sum(y - x for x, y in out) < max(MIN_SEGUNDOS, MIN_QUEDA * (fin - ini)) and cortes:
        out = base  # los cortes se comerían la canción: datos raros, mejor no cortar
    return out


@dataclass
class Opciones:
    sin_silencios: bool = True
    fundido: bool = False
    quitar_intros: bool = True


def opciones(settings) -> Opciones:
    return Opciones(sin_silencios=bool(getattr(settings, "sin_silencios", True)),
                    fundido=bool(getattr(settings, "fundido", False)),
                    quitar_intros=bool(getattr(settings, "quitar_intros", True)))


def _n(x: float) -> str:
    return f"{x:.3f}".rstrip("0").rstrip(".")


UNION = 0.01  # fundido de cada lado en las uniones de un corte en mitad de la canción (evita chasquidos)


def _recorte(rangos: list[tuple[float, float]]) -> str:
    """Se queda con los tramos y los une. Robusto en cualquier ffmpeg ≥ 4.4.

    Primero se rehacen las marcas de tiempo a partir de las muestras (`asetpts=N/SR/TB`), así no
    importa si el original empieza en t≠0 o trae marcas raras. Cada tramo sale con `atrim` y vuelve
    a empezar en 0; varios tramos se unen con `concat`, con un fundido de pocos milisegundos a cada
    lado de la unión para que no se oiga un «clic». (Antes se usaba `aselect`, que en algunas
    versiones de ffmpeg no llegaba a cortar nada.)
    """
    base = "asetpts=N/SR/TB"
    if len(rangos) == 1:
        a, b = rangos[0]
        return f"{base},atrim=start={_n(a)}:end={_n(b)},asetpts=PTS-STARTPTS"
    n = len(rangos)
    trozos = [f"{base},asplit={n}" + "".join(f"[s{i}]" for i in range(n))]
    for i, (a, b) in enumerate(rangos):
        f = f"[s{i}]atrim=start={_n(a)}:end={_n(b)},asetpts=PTS-STARTPTS"
        if i > 0:
            f += f",afade=t=in:d={_n(UNION)}"
        if i < n - 1:
            f += f",afade=t=out:st={_n(max(0.0, b - a - UNION))}:d={_n(UNION)}"
        trozos.append(f + f"[p{i}]")
    trozos.append("".join(f"[p{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1")
    return ";".join(trozos)


def plan_filtro(bordes: dict, segmentos, op: Opciones) -> tuple[str, float]:
    """Filtros de ffmpeg (antes del remuestreo) y duración resultante. "" = no hay nada que hacer."""
    dur = float(bordes["dur"])
    ini, fin = 0.0, dur
    if op.sin_silencios:
        if bordes["ini"] >= SILENCIO_MIN:
            ini = max(0.0, bordes["ini"] - DEJAR_INICIO)
        if dur - bordes["fin"] >= SILENCIO_MIN:
            fin = min(dur, bordes["fin"] + DEJAR_FINAL)
    cortes = list(segmentos) if op.quitar_intros else []
    rangos = tramos(dur, cortes, ini, fin)
    total = sum(y - x for x, y in rangos)
    entero = len(rangos) == 1 and rangos[0][0] <= 0.01 and rangos[0][1] >= dur - 0.01
    corte_ini = not entero and any(a < rangos[0][0] + 0.01 and abs(b - rangos[0][0]) < 0.01 for a, b in cortes)
    corte_fin = not entero and any(abs(a - rangos[-1][1]) < 0.01 for a, b in cortes)
    partes = []
    if not entero:
        partes.append(_recorte(rangos))
    if corte_ini:
        partes.append("afade=t=in:d=0.3")
    fade = FUNDIDO if op.fundido else FUNDIDO_CORTE if corte_fin else 0
    if fade and total > 3 * fade:
        partes.append(f"afade=t=out:st={_n(total - fade)}:d={_n(fade)}")
    return ",".join(partes), round(total, 3)


def firma(filtro: str) -> str:
    """Parte de la clave de `.convertidas.json` que identifica el recorte (vacía si no hay)."""
    return hashlib.sha1(filtro.encode()).hexdigest()[:10] if filtro else ""
