"""Otras formas de traer canciones: texto libre «Artista - Canción», listas y álbumes de YouTube Music
y canciones parecidas (la «radio» de YouTube Music) para rellenar el último CD.

Lo que habla con YouTube Music recibe el cliente (`ytmusicapi.YTMusic` o un doble en las pruebas).
"""

from __future__ import annotations

import re

from . import spotify
from .matcher import Match, normalize
from .spotify import Track

# «1. Queen - Bohemian Rhapsody (5:55)», «Queen – Bohemian Rhapsody», «Queen — Bohemian Rhapsody»
_SEP = re.compile(r"\s+[-–—]\s+")
_NUM = re.compile(r"^\s*(?:\d{1,3}\s*[.)\-:]\s+|[•*·\-]\s+)")
_DUR = re.compile(r"\s*[\[(]?\s*(\d{1,2}):([0-5]\d)\s*[\])]?\s*$")

YTM_RE = re.compile(
    r"(?:music\.youtube\.com|(?:www\.|m\.)?youtube\.com)/"
    r"(?:playlist\?(?:[^#\s]*&)?list=(?P<list>[\w-]+)|browse/(?P<browse>MPREb_[\w-]+))")


def parse_texto_libre(texto: str) -> list[Track]:
    """Una canción por línea («Artista - Canción»; también con «;» entre canciones). Sin enlaces."""
    if not texto or spotify.URL_RE.search(texto) or "http" in texto.lower():
        return []
    out = []
    for linea in re.split(r"[\r\n;]+", texto):
        linea = _NUM.sub("", linea.strip())
        if not linea:
            continue
        ms = 0
        d = _DUR.search(linea)
        if d:
            ms = (int(d.group(1)) * 60 + int(d.group(2))) * 1000
            linea = linea[:d.start()].strip()
        partes = _SEP.split(linea, maxsplit=1)
        if len(partes) != 2 or not partes[0].strip() or not partes[1].strip():
            continue
        artista, titulo = partes[0].strip(), partes[1].strip().strip('"«»')
        artistas = [a.strip() for a in re.split(r",|\s+(?:feat\.?|ft\.?)\s+", artista) if a.strip()]
        out.append(Track(title=titulo, artists=artistas or [artista], duration_ms=ms))
    return out


def completar(tracks: list[Track], matcher, progress=None) -> tuple[int, dict[str, dict]]:
    """Busca en YouTube Music cada canción escrita a mano para saber su duración y su portada.

    Devuelve (encontradas, coincidencias) con las coincidencias por clave de canción, para guardarlas
    en la caché y no volver a buscarlas al preparar.
    """
    from .core import track_key

    hallas, cache = 0, {}
    for k, t in enumerate(tracks, 1):
        try:
            m = matcher.find(t)
        except Exception:
            m = None
        if m is not None:
            hallas += 1
            if not t.duration_ms and m.duration_s:
                t.duration_ms = int(m.duration_s * 1000)
            t.cover_url = t.cover_url or m.thumbnail
            cache[track_key(t)] = m.__dict__
        if progress:
            progress(k, len(tracks))
    return hallas, cache


# ------------------------------------------------------------- YouTube Music
def parse_ytm(texto: str) -> tuple[str, str] | None:
    """('album', id) o ('playlist', id) de un enlace de YouTube Music, o None."""
    m = YTM_RE.search(texto or "")
    if not m:
        return None
    if m.group("browse"):
        return "album", m.group("browse")
    lid = m.group("list")
    return ("album" if lid.startswith("OLAK5uy_") else "playlist"), lid


def _dur(item: dict) -> int:
    if item.get("duration_seconds"):
        return int(item["duration_seconds"])
    txt = item.get("duration") or item.get("length") or ""
    seg = 0
    for parte in str(txt).split(":"):
        if not parte.isdigit():
            return 0
        seg = seg * 60 + int(parte)
    return seg


def _thumb(item: dict) -> str:
    th = item.get("thumbnails") or item.get("thumbnail") or []
    if isinstance(th, dict):
        th = th.get("thumbnails") or []
    return max(th, key=lambda x: x.get("width") or 0).get("url", "") if th else ""


def _artistas(item: dict) -> list[str]:
    return [a["name"] for a in (item.get("artists") or []) if a.get("name")]


def fetch_ytm(kind: str, ident: str, yt) -> tuple[spotify.Collection, dict[str, dict]]:
    """Lee un álbum o una lista de YouTube Music. Devuelve (colección, coincidencias para la caché):
    los vídeos ya son los de YouTube, así que al preparar no hay que buscarlos."""
    from .core import track_key

    if kind == "album":
        browse = ident if ident.startswith("MPREb_") else yt.get_album_browse_id(ident)
        data = yt.get_album(browse)
        artista = ", ".join(_artistas(data))
        col = spotify.Collection(name=data.get("title") or "Álbum", kind="album", owner=artista,
                                 cover_url=_thumb(data))
        anio = str(data.get("year") or "")
    else:
        data = yt.get_playlist(ident, limit=None)
        autor = data.get("author") or {}
        col = spotify.Collection(name=data.get("title") or "Lista de YouTube Music", kind="playlist",
                                 owner=autor.get("name", "") if isinstance(autor, dict) else str(autor),
                                 cover_url=_thumb(data))
        anio = ""
    col.source_id = f"ytm:{kind}:{ident}"
    cache = {}
    for n, item in enumerate(data.get("tracks") or [], 1):
        vid = item.get("videoId")
        if not vid:
            continue  # canciones no disponibles
        artistas = _artistas(item) or ([col.owner] if col.owner else [])
        t = Track(title=item.get("title") or "", artists=artistas, duration_ms=_dur(item) * 1000,
                  album=col.name if kind == "album" else ((item.get("album") or {}).get("name") or ""),
                  album_artist=col.owner if kind == "album" else "", track_number=n if kind == "album" else 0,
                  release_date=anio, cover_url=col.cover_url if kind == "album" else _thumb(item))
        col.tracks.append(t)
        cache[track_key(t)] = Match(vid, t.title, t.artists, t.duration_s, 1.0, _thumb(item)).__dict__
    if not col.tracks:
        raise RuntimeError("No se ha podido leer ninguna canción de ese enlace de YouTube Music.")
    return col, cache


# ------------------------------------------------- canciones parecidas (radio)
def _clave(titulo: str, artista: str) -> str:
    return f"{normalize(titulo)}|{normalize((artista or '').split(',')[0])}"


def parecidas(semillas: list[str], yt, ya: list[Track], limite: int = 20) -> list[dict]:
    """Canciones parecidas a las semillas (ids de vídeo) con la radio de YouTube Music.

    Quita las que ya están en la lista y las repetidas. Cada una: {id, title, artist, seconds, thumb}.
    """
    vistas = {_clave(t.title, t.artist) for t in ya}
    vistas_id = set(semillas)
    out: list[dict] = []
    for vid in semillas:
        try:
            data = yt.get_watch_playlist(videoId=vid, limit=25, radio=True)
        except Exception:
            continue
        for item in data.get("tracks") or []:
            v = item.get("videoId")
            artistas = _artistas(item)
            titulo = item.get("title") or ""
            k = _clave(titulo, ", ".join(artistas))
            seg = _dur(item)
            if not v or v in vistas_id or k in vistas or not titulo or not seg:
                continue
            vistas.add(k)
            vistas_id.add(v)
            out.append({"id": v, "title": titulo, "artist": ", ".join(artistas), "seconds": seg,
                        "thumb": _thumb(item)})
            if len(out) >= limite:
                return out
    return out
