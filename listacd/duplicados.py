"""Canciones repetidas en una lista.

Reglas (decididas con el usuario):
- Mismo identificador de Spotify, o mismo título y mismos artistas → repetida: se quita la segunda.
  Si la duración difiere más de 30 s, no se quita: puede ser una versión larga o en directo (duda).
- Mismo título y distintos artistas (otra versión, un dueto, otro cantante) → nunca se quita sola:
  es una duda que decide el usuario.
Los añadidos que no cambian la canción («Remastered», «feat. …», «Radio Edit»…) no cuentan para
el título; los que sí la cambian («Live», «Remix», «Acústica»…) se conservan.
"""

from __future__ import annotations

import re

from .matcher import normalize
from .spotify import Track

MAX_DIFERENCIA_S = 30
_ADORNOS = re.compile(
    r"remaster|remasterizad|version|versión|edit\b|mono\b|stereo|feat|ft\.|\bwith\b|\bcon\b", re.I)
_PARENTESIS = re.compile(r"\s*[\(\[]([^\)\]]*)[\)\]]")
_GUION = re.compile(r"\s+-\s+(.*)$")


def clave_titulo(title: str) -> str:
    """Título comparable: sin acentos ni signos, y sin los añadidos que no cambian la canción."""
    t = _PARENTESIS.sub(lambda m: "" if _ADORNOS.search(m.group(1)) else m.group(0), title or "")
    t = _GUION.sub(lambda m: "" if _ADORNOS.search(m.group(1)) else m.group(0), t)
    return normalize(t)


def clave_artistas(artists: list[str]) -> frozenset[str]:
    return frozenset(a for a in (normalize(x) for x in artists or []) if a)


def analizar(tracks: list[Track]) -> dict:
    """Devuelve {"quitadas": [...], "dudas": [...]} con posiciones 1..N de la lista."""
    quitadas: list[dict] = []
    dudas: dict[str, dict] = {}
    grupos: dict[str, list[int]] = {}  # clave de título → posiciones que se quedan
    por_id: dict[str, int] = {}

    def quitar(i: int, igual_a: int) -> None:
        quitadas.append({"index": i, "igual_a": igual_a, "motivo": f"Ya está en la lista (n.º {igual_a})."})

    for i, t in enumerate(tracks, 1):
        if t.unknown:
            continue
        if t.spotify_id and t.spotify_id in por_id:
            quitar(i, por_id[t.spotify_id])
            continue
        clave = clave_titulo(t.title)
        if not clave:
            continue
        artistas = clave_artistas(t.artists)
        quedan = grupos.setdefault(clave, [])
        igual = next((j for j in quedan
                      if clave_artistas(tracks[j - 1].artists) == artistas
                      and abs(tracks[j - 1].duration_s - t.duration_s) <= MAX_DIFERENCIA_S), None)
        if igual is not None:
            quitar(i, igual)
            continue
        if t.spotify_id:
            por_id[t.spotify_id] = i
        if quedan:
            duda = dudas.setdefault(clave, {"id": f"d{quedan[0]}", "titulo": tracks[quedan[0] - 1].title,
                                            "versiones": [quedan[0]]})
            duda["versiones"].append(i)
        quedan.append(i)
    return {"quitadas": quitadas, "dudas": list(dudas.values())}
