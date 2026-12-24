"""Historial de discos grabados con ListaCD.

Un CD de audio no guarda los nombres de las canciones. Guardando aquí qué se grabó en cada
disco (y cuánto dura cada pista), ListaCD puede reconocer sus propios CDs al leerlos.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import uuid
from dataclasses import asdict
from datetime import datetime

from .config import config_dir
from .spotify import Track

_LOCK = threading.Lock()
MAX_ENTRIES = 500
# En un CD grabado pista a pista, la duración que ve Windows incluye los 2 s de pausa
# que hay antes de la pista siguiente, y se redondea a sectores.
TOLERANCE_S = 4.0


def _path():
    return config_dir() / "discos_grabados.json"


def load() -> list[dict]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _firma(mode: str, tracks: list[dict]) -> str:
    """Mismo modo y mismas canciones en el mismo orden = el mismo disco (otra copia)."""
    claves = [t.get("spotify_id") or f"{t.get('title')}|{t.get('duration_ms')}" for t in tracks]
    return hashlib.sha1(json.dumps([mode, claves], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def record(name: str, mode: str, disc_number: int, tracks: list[Track], seconds: list[float],
           trabajo: str = "") -> None:
    """Apunta un disco recién grabado. `seconds` = duración real de cada pista en el disco.

    `trabajo` agrupa los discos de una misma preparación. Grabar otra copia del mismo disco no añade otra
    entrada: suma una copia (y pasa a ser el más reciente).
    """
    pistas = [{k: v for k, v in asdict(t).items() if k != "unknown"} for t in tracks]
    entry = {
        "id": uuid.uuid4().hex[:12],
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "name": name if disc_number == 1 else f"{name} (Disco {disc_number})",
        "lista": name,
        "disco": disc_number,
        "trabajo": trabajo,
        "copias": 1,
        "mode": mode,
        "seconds": [round(s, 2) for s in seconds],
        "tracks": pistas,
    }
    firma = _firma(mode, pistas)
    with _LOCK:
        items = load()
        previa = next((e for e in reversed(items) if isinstance(e, dict) and e.get("tracks")
                       and _firma(e.get("mode", ""), e["tracks"]) == firma and e.get("name") == entry["name"]), None)
        if previa is not None:
            items.remove(previa)
            previa.setdefault("id", entry_id(previa))
            previa.update(fecha=entry["fecha"], seconds=entry["seconds"], copias=int(previa.get("copias") or 1) + 1)
            entry = previa
        items.append(entry)
        try:
            _path().write_text(json.dumps(items[-MAX_ENTRIES:], ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass  # el historial es una ayuda, no debe impedir grabar


def entry_id(e: dict) -> str:
    """Identificador estable de una entrada (las de versiones antiguas no lo traen: se deriva de su contenido)."""
    return str(e.get("id") or hashlib.sha1(f"{e.get('fecha')}|{e.get('name')}".encode("utf-8")).hexdigest()[:12])


_DISCO = re.compile(r"^(.*) \(Disco (\d+)\)$")


def nombre_y_disco(e: dict) -> tuple[str, int]:
    if e.get("lista"):
        return e["lista"], int(e.get("disco") or 1)
    m = _DISCO.match(e.get("name") or "")
    return (m.group(1), int(m.group(2))) if m else (e.get("name") or "", 1)


def grupos() -> list[dict]:
    """Los discos agrupados por trabajo (el más reciente primero): {id, name, mode, fecha, copias, discos}.

    Entradas antiguas sin trabajo: se agrupan las del mismo nombre y modo grabadas el mismo día.
    """
    por: dict[str, dict] = {}
    for pos, e in enumerate(load()):
        if not isinstance(e, dict) or not e.get("tracks"):
            continue
        nombre, n = nombre_y_disco(e)
        mode = "mp3" if e.get("mode") == "mp3" else "audio"
        clave = e.get("trabajo") or f"{nombre}|{mode}|{str(e.get('fecha', ''))[:10]}"
        g = por.get(clave)
        if g is None:
            g = por[clave] = {"id": entry_id(e), "name": nombre or "CD sin nombre", "mode": mode, "fecha": "",
                              "copias": 1, "discos": {}, "pos": 0}
        g["discos"][n] = e
        g["fecha"] = max(g["fecha"], str(e.get("fecha", "")))
        g["pos"] = pos  # el archivo va en orden de grabación: desempata grabaciones del mismo segundo
        g["copias"] = max(g["copias"], int(e.get("copias") or 1))
    return sorted(por.values(), key=lambda g: (g["fecha"], g["pos"]), reverse=True)


def grupo(ident: str) -> dict | None:
    """El grupo que contiene la entrada `ident` (sigue valiendo aunque se recorten entradas antiguas)."""
    ident = str(ident)
    return next((g for g in grupos() if g["id"] == ident
                 or any(entry_id(e) == ident for e in g["discos"].values())), None)


def match_audio(disc_seconds: list[float]) -> dict | None:
    """El disco grabado más reciente con las mismas pistas y duraciones (o None)."""
    if not disc_seconds:
        return None
    for entry in reversed(load()):
        burned = entry.get("seconds") or []
        if entry.get("mode") != "audio" or len(burned) != len(disc_seconds):
            continue
        if all(abs(d - b) <= TOLERANCE_S for d, b in zip(disc_seconds, burned)):
            return entry
    return None


def track_from_dict(d: dict) -> Track:
    fields = Track.__dataclass_fields__
    return Track(**{k: v for k, v in d.items() if k in fields})
