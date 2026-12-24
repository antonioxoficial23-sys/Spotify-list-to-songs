"""Reparto de canciones en discos y preparación de las carpetas para grabar."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

# CD-R de 80 minutos: 79:57 reales. Se deja margen y se cuentan los 2 s de pausa entre pistas.
AUDIO_CD_SECONDS = 79 * 60 + 30
TRACK_GAP_SECONDS = 2
MAX_AUDIO_TRACKS = 99
# CD-R de 700 MB: 359.849 sectores de 2048 bytes. Margen para la tabla de archivos.
DATA_CD_BYTES = 350_000 * 2048
SECTOR = 2048
# Algunas radios de coche no leen más de ~255 archivos por carpeta
MAX_MP3_FILES = 255


@dataclass
class Item:
    index: int  # posición en la lista original (1..N)
    seconds: float
    size: int = 0
    path: Path | None = None
    title: str = ""
    artist: str = ""


@dataclass
class Disc:
    number: int
    items: list[Item] = field(default_factory=list)
    folder: Path | None = None
    cue: Path | None = None

    @property
    def seconds(self) -> float:
        return sum(i.seconds for i in self.items)

    @property
    def size(self) -> int:
        return sum(i.size for i in self.items)


def _audio_cost(item: Item, first: bool) -> float:
    return item.seconds + (0 if first else TRACK_GAP_SECONDS)


def _data_cost(item: Item) -> int:
    return math.ceil(item.size / SECTOR) * SECTOR + SECTOR


def plan(items: list[Item], mode: str, fijas: dict[int, int] | None = None) -> list[Disc]:
    """Reparte en orden. mode = 'audio' (por duración) o 'mp3' (por tamaño).

    fijas = {posición: número de CD} para las canciones que el usuario ha pasado a mano a un CD
    («Pasar al CD 2»). Esas van en su CD (si caben; si no, se reparten como las demás) y el resto
    llena los huecos en orden, sin volver atrás. Los CD que se quedan vacíos desaparecen.
    """
    fijas = {int(k): int(v) for k, v in (fijas or {}).items() if int(v) >= 1}
    if not fijas:
        return _plan_seguido(items, mode)
    present = {it.index for it in items}
    fijas = {i: n for i, n in fijas.items() if i in present}
    if not fijas:
        return _plan_seguido(items, mode)
    orden = {it.index: k for k, it in enumerate(items)}
    discs = [Disc(n) for n in range(1, max(fijas.values()) + 1)]
    used = [0.0] * len(discs)
    sueltas: list[Item] = []
    for it in items:
        n = fijas.get(it.index)
        if n is None:
            continue
        k = n - 1
        cost = _cost(it, mode, not discs[k].items)
        if _cabe(discs[k], used[k], cost, mode):
            discs[k].items.append(it)
            used[k] += cost
        else:
            sueltas.append(it)
    sueltas_ids = {it.index for it in sueltas}
    ptr = 0
    for it in items:
        if it.index in fijas and it.index not in sueltas_ids:
            continue
        while True:
            if ptr >= len(discs):
                discs.append(Disc(len(discs) + 1))
                used.append(0.0)
            cost = _cost(it, mode, not discs[ptr].items)
            if _cabe(discs[ptr], used[ptr], cost, mode) or (not discs[ptr].items):
                discs[ptr].items.append(it)
                used[ptr] += cost
                break
            ptr += 1
    out = []
    for d in discs:
        if d.items:
            d.items.sort(key=lambda it: orden[it.index])
            d.number = len(out) + 1
            out.append(d)
    return out


def _cost(it: Item, mode: str, first: bool) -> float:
    return _audio_cost(it, first) if mode == "audio" else _data_cost(it)


def _cabe(disc: Disc, used: float, cost: float, mode: str) -> bool:
    if mode == "audio":
        return used + cost <= AUDIO_CD_SECONDS and len(disc.items) < MAX_AUDIO_TRACKS
    return used + cost <= DATA_CD_BYTES and len(disc.items) < MAX_MP3_FILES


def libre(disc: Disc, mode: str) -> float:
    """Lo que le queda libre a un CD: segundos (audio) o bytes (MP3)."""
    if mode == "audio":
        return AUDIO_CD_SECONDS - sum(_audio_cost(it, k == 0) for k, it in enumerate(disc.items))
    return DATA_CD_BYTES - sum(_data_cost(it) for it in disc.items)


def capacidad_segundos(mode: str) -> float:
    """Cuánta música cabe en un CD (MP3: estimado a 320 kbps)."""
    return AUDIO_CD_SECONDS if mode == "audio" else DATA_CD_BYTES / 40_000


def _plan_seguido(items: list[Item], mode: str) -> list[Disc]:
    discs: list[Disc] = []
    cur = Disc(1)
    used = 0.0
    for it in items:
        if mode == "audio":
            cost = _audio_cost(it, not cur.items)
            full = used + cost > AUDIO_CD_SECONDS or len(cur.items) >= MAX_AUDIO_TRACKS
        else:
            cost = _data_cost(it)
            full = used + cost > DATA_CD_BYTES or len(cur.items) >= MAX_MP3_FILES
        if full and cur.items:
            discs.append(cur)
            cur = Disc(len(discs) + 1)
            used = 0.0
            cost = _audio_cost(it, True) if mode == "audio" else cost
        cur.items.append(it)
        used += cost
    if cur.items:
        discs.append(cur)
    return discs


def estimate(durations_s: list[float] | list[tuple[int, float]], mode: str,
             fijas: dict[int, int] | None = None) -> list[Disc]:
    """Estimación antes de descargar (MP3 320 kbps = 40.000 bytes/s).

    Acepta duraciones o pares (posición, duración) si se han quitado canciones.
    """
    pairs = [d if isinstance(d, tuple) else (i, d) for i, d in enumerate(durations_s, 1)]
    items = [Item(i, d, size=int(d * 40_000) + 60_000) for i, d in pairs]
    return plan(items, mode, fijas)


def fmt_time(seconds: float) -> str:
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _cue_text(s: str) -> str:
    """Texto para el .cue (CD-Text): Windows-1252, sin comillas ni saltos, máx. 80 caracteres.

    Las letras que Windows-1252 no tiene se cambian por la más parecida (Ć → C) en vez de «?».
    """
    import unicodedata

    s = s.replace('"', "'").replace("\n", " ").replace("\r", " ").strip()
    out = []
    for ch in s:
        try:
            ch.encode("cp1252")
            out.append(ch)
        except UnicodeEncodeError:
            plano = unicodedata.normalize("NFKD", ch)
            base = "".join(c for c in plano if not unicodedata.combining(c))
            base = {"Ł": "L", "ł": "l", "Đ": "D", "đ": "d", "ı": "i"}.get(ch, base)
            try:
                base.encode("cp1252")
                out.append(base)
            except UnicodeEncodeError:
                out.append("")
    return " ".join("".join(out).split())[:80]


def write_cue(disc: Disc, album: str, path: Path) -> Path:
    """Hoja .cue con CD-Text (títulos y artistas del disco y de cada pista) para ImgBurn u otros.

    IMAPI2 (el grabador de Windows que usa ListaCD) no puede grabar CD-Text: TAO no lo admite y
    en IDiscFormat2RawCD / IRawCDImageCreator el generador de subcanal R-W no está implementado.
    Quien quiera los títulos en la radio puede grabar este .cue con ImgBurn (Escribir imagen).
    """
    artistas = {it.artist for it in disc.items if it.artist}
    interprete = artistas.pop() if len(artistas) == 1 else "Varios artistas"
    lines = [
        'REM Generado por ListaCD',
        f'PERFORMER "{_cue_text(interprete)}"',
        f'TITLE "{_cue_text(album)}"',
    ]
    for n, it in enumerate(disc.items, 1):
        lines += [
            f'FILE "{it.path.name}" WAVE',
            f"  TRACK {n:02d} AUDIO",
            f'    TITLE "{_cue_text(it.title)}"',
            f'    PERFORMER "{_cue_text(it.artist)}"',
        ]
        if n > 1:
            lines.append("    PREGAP 00:02:00")
        lines.append("    INDEX 01 00:00:00")
    path.write_text("\r\n".join(lines) + "\r\n", encoding="cp1252", errors="replace")
    return path
