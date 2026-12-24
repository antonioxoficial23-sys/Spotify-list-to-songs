"""Une la búsqueda (covers) y la composición (inlay) para la pestaña «3. Carátula».

Álbum: portadas y contraportadas originales encontradas + «Generada» siempre al final de las traseras.
Lista mezclada: no hay carátula original; delantera en mosaico con las portadas de sus canciones.
"""

from __future__ import annotations

import base64
import io
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from . import covers, inlay
from .spotify import Track


@dataclass
class Opcion:
    label: str
    img: Image.Image | None = None  # None en la trasera «Generada»
    nota: str = ""
    aviso: str = ""


@dataclass
class Opciones:
    artist: str
    title: str
    tracks: list[tuple[str, float]]
    portada: Image.Image | None = None  # fondo difuminado de la trasera generada
    subtitulo: str = ""
    fronts: list[Opcion] = field(default_factory=list)
    backs: list[Opcion] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _descargar(arts: list[covers.Art], session=None) -> list[tuple[covers.Art, Image.Image]]:
    if not arts:
        return []
    with ThreadPoolExecutor(max_workers=6) as pool:
        datos = list(pool.map(lambda a: covers.download(a, session=session), arts))
    out = []
    for art, d in zip(arts, datos):
        img = inlay.open_image(d)  # las dañadas o que no se descargan se descartan
        if img is not None:
            out.append((art, img))
    return out


def buscar(artist: str, title: str, tracks: list[Track], *, kind: str = "album", upc: str = "",
           spotify_cover: str = "", discogs_token: str = "", subtitulo: str = "", session=None,
           web: bool = True) -> Opciones:
    """Prepara todas las opciones de delantera y trasera. Nunca lanza por fallos de red."""
    o = Opciones(artist=artist, title=title, subtitulo=subtitulo,
                 tracks=[(t.title, t.duration_s) for t in tracks])
    if kind == "album" or not tracks:
        # sin portada de la colección (canciones pegadas, CD leído): la que trae cada canción
        spotify_cover = spotify_cover or next((t.cover_url for t in tracks if t.cover_url), "")
        res = covers.find_covers(artist, title, n_tracks=len(tracks), upc=upc, spotify_cover=spotify_cover,
                                 discogs_token=discogs_token, session=session, web=web)
        o.warnings += res.warnings
        for art, img in _descargar(res.fronts, session):
            o.fronts.append(Opcion(art.source, img, art.note, inlay.low_res_warning(img, inlay.FRONT_PX) or ""))
        for art, img in _descargar(res.backs, session):
            o.backs.append(Opcion(art.source, img, art.note, inlay.low_res_warning(img, inlay.BACK_PX) or ""))
        if o.fronts:
            o.portada = o.fronts[0].img
        else:
            o.fronts.append(Opcion("Generada", None, "No se encontró la portada: se ha generado una."))
    else:
        urls = list(dict.fromkeys(t.cover_url for t in tracks if t.cover_url))[:9]
        imgs = [img for _, img in _descargar([covers.Art(u, "Spotify") for u in urls], session)]
        if imgs:
            o.fronts.append(Opcion("Mosaico de la lista", None, "Con las portadas de sus canciones."))
            o.portada = imgs[0]
            o._mosaico = imgs  # type: ignore[attr-defined]
        else:
            o.warnings.append("No se pudieron descargar las portadas de las canciones.")
        o.fronts.append(Opcion("Generada", None, "Nombre de la lista sobre fondo liso."))
    if not o.tracks:
        o.warnings.append("Sin lista de canciones: la trasera generada solo lleva el título.")
    o.backs.append(Opcion("Generada", None, "Portada difuminada, lista de canciones y lomos."))
    return o


def delantera(o: Opciones, i: int) -> Image.Image:
    op = o.fronts[max(0, min(i, len(o.fronts) - 1))]
    if op.img is not None:
        return inlay.fit_front(op.img)
    if op.label == "Mosaico de la lista":
        return inlay.generate_front(o.title, o.subtitulo or o.artist, getattr(o, "_mosaico", None))
    return inlay.generate_front(o.title, o.artist)


def trasera(o: Opciones, i: int) -> Image.Image:
    op = o.backs[max(0, min(i, len(o.backs) - 1))]
    if op.img is not None:
        return inlay.fit_back(op.img, o.artist, o.title)
    return inlay.generate_back(o.portada, o.artist, o.title, o.tracks, o.subtitulo)


def vista(img: Image.Image, ancho: int = 560) -> str:
    """Miniatura JPEG como data URL para la vista previa."""
    im = img.copy()
    im.thumbnail((ancho, ancho))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def guardar_pdf(o: Opciones, fi: int, bi: int, path: Path) -> Path:
    return inlay.save_pdf(inlay.compose_sheet(delantera(o, fi), trasera(o, bi)), path)
