"""Busca la portada y la contraportada originales de un disco.

Fuentes, por orden:
1. MusicBrainz + Cover Art Archive (sin clave): por código de barras (UPC) o por artista + título.
2. Discogs (solo con clave en Ajustes): su imagen principal como portada y las demás como posibles
   contraportadas (Discogs no dice cuál es la trasera).
3. Apple Music (iTunes) y Deezer, sin clave: solo portadas, a 1200 y 1000 px.
4. Búsqueda de imágenes en internet (DuckDuckGo y, si falla, Bing), sin clave y opcional (`web=True`):
   «artista disco contraportada» y, si hay pocas portadas, «… portada». Fuente «Internet».
5. La portada de Spotify como último recurso.

Ninguna función lanza excepciones por fallos de red: se convierten en avisos.
"""

from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from urllib.parse import quote, urlencode

import requests

from . import __version__
from .config import cache_dir

MB_INTERVAL = 1.0  # MusicBrainz pide como mucho 1 petición por segundo
RETRY_WAIT = 2.0   # espera antes de reintentar cuando MusicBrainz responde «ocupado» (503)
TIMEOUT = 15
USER_AGENT = f"ListaCD/{__version__} ( https://github.com/antonioxoficial23-sys/spotify-list-to-songs )"
MB_SEARCH = "https://musicbrainz.org/ws/2/release/"
CAA = "https://coverartarchive.org/release/"
DISCOGS = "https://api.discogs.com"
ITUNES = "https://itunes.apple.com/search"
DEEZER = "https://api.deezer.com/search/album"
DDG = "https://duckduckgo.com/"
DDG_IMAGES = "https://duckduckgo.com/i.js"
BING_IMAGES = "https://www.bing.com/images/async"
# Los buscadores no responden a programas que no parecen un navegador
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0 Safari/537.36")
WEB_MIN_PX = 300  # las miniaturas no sirven para imprimir
MB_EDICIONES_TRASERA = 10  # ediciones en las que se busca la contraportada
NO_BACK = "No se encontró contraportada original: se generará una."
_EDICIONES = re.compile(r"deluxe|edicion especial|special edition|remaster|live|en directo|expanded|anniversary")

_mb_lock = threading.Lock()
_mb_last = 0.0


@dataclass
class Art:
    url: str
    source: str  # "Cover Art Archive" | "Discogs" | "Spotify"
    width: int = 0
    height: int = 0
    note: str = ""


@dataclass
class CoverSearch:
    fronts: list[Art] = field(default_factory=list)
    backs: list[Art] = field(default_factory=list)
    artist: str = ""
    title: str = ""
    warnings: list[str] = field(default_factory=list)


class _NetError(Exception):
    pass


def normalize(s: str) -> str:
    """Minúsculas, sin acentos ni signos, con espacios simples."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


_COLA_EDICION = re.compile(
    r"\s*(?:[(\[][^()\[\]]*[)\]]|-\s+[^-]*?(?:edition|edicion|deluxe|remaster\w*|version|anniversary|live|en directo)[^-]*)\s*$",
    re.I)


def titulo_base(title: str) -> str:
    """El título sin lo que indica la edición: «Uno (Edición especial)» → «Uno»."""
    t = (title or "").strip()
    while True:
        m = _COLA_EDICION.search(t)
        if not m or m.start() == 0:
            return t
        t = t[:m.start()].strip()


def _mismo_disco(artist_q: str, title_q: str, artist: str, title: str) -> bool:
    """¿El resultado de una tienda es este disco? Mismo artista y mismo título base."""
    a, aq = normalize(artist), normalize(artist_q)
    if aq and not (a == aq or aq in a or a in aq):
        return False
    return normalize(titulo_base(title)) == normalize(titulo_base(title_q))


def score_release(rel: dict, artist: str, title: str, n_tracks: int = 0) -> float:
    """Puntúa un lanzamiento de la búsqueda de MusicBrainz frente a lo que se busca."""
    t, want = normalize(rel.get("title", "")), normalize(title)
    score = 0.0
    if t and t == want:
        score += 50
    elif t and want and (t in want or want in t):
        score += 20
    credits = rel.get("artist-credit") or []
    if credits and normalize(credits[0].get("name", "")) == normalize(artist):
        score += 30
    if _EDICIONES.search(t) and not _EDICIONES.search(want):
        score -= 25
    if rel.get("status") == "Official":
        score += 10
    if rel.get("country") == "ES":
        score += 5
    if n_tracks and rel.get("track-count"):
        score -= min(20, 2 * abs(int(rel["track-count"]) - n_tracks))
    return score


# ----------------------------------------------------------------------- red


def _session(session):
    return session or requests.Session()


def _get_json(session, url: str, *, params=None, headers=None, mb: bool = False):
    """GET que devuelve el JSON o None si no existe (404). Lanza _NetError si la red falla."""
    global _mb_last
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})}
    for intento in range(4):  # la primera vez + hasta 3 reintentos ante 503
        if mb:
            with _mb_lock:
                espera = _mb_last + MB_INTERVAL - time.monotonic()
                if espera > 0:
                    time.sleep(espera)
                _mb_last = time.monotonic()
        try:
            r = session.get(url, params=params, headers=hdrs, timeout=TIMEOUT)
        except requests.RequestException as exc:
            raise _NetError(str(exc)) from exc
        if r.status_code == 503 and intento < 3:
            time.sleep(RETRY_WAIT * (intento + 1))
            continue
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise _NetError(f"respuesta {r.status_code}")
        try:
            return r.json()
        except ValueError as exc:
            raise _NetError("respuesta no válida") from exc
    raise _NetError("el servidor está ocupado")


def download(art: Art, session=None) -> bytes | None:
    """Descarga una imagen. None si falla (nunca lanza)."""
    try:
        r = _session(session).get(art.url, headers={"User-Agent": USER_AGENT}, timeout=30)
        if r.status_code == 200 and r.content:
            return r.content
    except Exception:
        pass
    return None


# -------------------------------------------------------------------- fuentes


def _mb_releases(session, artist: str, title: str, upc: str) -> list[dict]:
    consultas = []
    if upc:
        consultas.append(f"barcode:{upc}")
    titulos = list(dict.fromkeys(x for x in (title, titulo_base(title)) if x))
    for t in titulos:  # si no, sin «(Edición especial)»
        consultas.append(f'release:"{t}"' + (f' AND artist:"{artist}"' if artist else ""))
    # Sin comillas ni acentos: encuentra variantes («El Madrileño» / «El Madrileno», «Vol. 1» / «Vol 1»)
    libre_a = _lucene_libre(artist)
    for t in dict.fromkeys(_lucene_libre(x) for x in titulos):
        if t:
            consultas.append(f"release:({t})" + (f" AND artist:({libre_a})" if libre_a else ""))
    for q in consultas:
        url = MB_SEARCH + "?" + urlencode({"query": q, "fmt": "json", "limit": 10}, quote_via=quote)
        data = _get_json(session, url, mb=True) or {}
        rels = data.get("releases") or []
        if rels:
            return rels
    return []


_LUCENE = re.compile(r'[+\-&|!(){}\[\]^"~*?:\\/]')


def _lucene_libre(s: str) -> str:
    """Texto para una consulta de MusicBrainz sin comillas: sin acentos ni signos especiales."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(_LUCENE.sub(" ", s).split())


def _caa_images(session, rel: dict, artist: str, title: str) -> tuple[list[Art], list[Art]]:
    data = _get_json(session, CAA + rel["id"]) or {}
    fronts, backs = [], []
    nota = ""
    if normalize(rel.get("title", "")) != normalize(title):
        nota = f"Es la edición «{rel.get('title', '')}»."
    elif rel.get("country") or rel.get("date"):
        nota = "Edición " + ", ".join(x for x in (rel.get("country"), (rel.get("date") or "")[:4]) if x) + "."
    for img in data.get("images") or []:
        url = (img.get("thumbnails") or {}).get("1200") or img.get("image")
        if not url:
            continue
        tipos = img.get("types") or []
        art = Art(url, "Cover Art Archive", note=nota)
        if img.get("front") or "Front" in tipos:
            fronts.append(art)
        elif img.get("back") or "Back" in tipos:
            backs.append(art)
    return fronts, backs


def _discogs(session, token: str, artist: str, title: str, upc: str) -> tuple[list[Art], list[Art]]:
    hdrs = {"Authorization": f"Discogs token={token}"}
    params = {"type": "release", "per_page": 5}
    params.update({"barcode": upc} if upc else {"artist": artist, "release_title": title})
    found = (_get_json(session, f"{DISCOGS}/database/search", params=params, headers=hdrs) or {}).get("results") or []
    if not found and upc:
        params = {"type": "release", "per_page": 5, "artist": artist, "release_title": title}
        found = (_get_json(session, f"{DISCOGS}/database/search", params=params, headers=hdrs) or {}).get("results") or []
    if not found:
        return [], []
    rel = _get_json(session, f"{DISCOGS}/releases/{found[0]['id']}", headers=hdrs) or {}
    fronts, backs = [], []
    for img in rel.get("images") or []:
        art = Art(img.get("uri") or "", "Discogs", int(img.get("width") or 0), int(img.get("height") or 0))
        if not art.url:
            continue
        if img.get("type") == "primary":
            fronts.append(art)
        else:
            art.note = "Discogs (posible trasera)"
            backs.append(art)
    return fronts, backs


def _itunes(session, artist: str, title: str) -> list[Art]:
    data = _get_json(session, ITUNES, params={"term": f"{artist} {titulo_base(title)}".strip(), "entity": "album",
                                              "limit": 10, "country": "ES"}) or {}
    out = []
    for r in data.get("results") or []:
        url = r.get("artworkUrl100") or ""
        if url and _mismo_disco(artist, title, r.get("artistName", ""), r.get("collectionName", "")):
            out.append(Art(url.replace("100x100bb", "1200x1200bb"), "Apple Music", 1200, 1200,
                           note=f"«{r.get('collectionName', '')}» en Apple Music."))
    return _exacta_primero(out, title)[:2]


def _exacta_primero(arts: list[Art], title: str) -> list[Art]:
    """La misma edición que se busca, antes que las otras («Uno (Edición especial)» antes que «Uno»)."""
    quiero = normalize(title)
    return sorted(arts, key=lambda a: normalize(a.note.split("»")[0].lstrip("«")) != quiero)


def _deezer(session, artist: str, title: str) -> list[Art]:
    # búsqueda normal: la avanzada (artist:"…" album:"…") no encuentra muchos discos
    q = f"{artist} {titulo_base(title)}".strip()
    data = _get_json(session, DEEZER, params={"q": q, "limit": 10}) or {}
    out = []
    for r in data.get("data") or []:
        url = r.get("cover_xl") or r.get("cover_big") or ""
        if url and _mismo_disco(artist, title, (r.get("artist") or {}).get("name", ""), r.get("title", "")):
            out.append(Art(url, "Deezer", 1000, 1000, note=f"«{r.get('title', '')}» en Deezer."))
    return _exacta_primero(out, title)[:2]


# ------------------------------------------------------ imágenes de internet


def _texto(r) -> str:
    t = getattr(r, "text", None)
    if isinstance(t, str):
        return t
    return (r.content or b"").decode("utf-8", "ignore")


def _get_web(session, url: str, params: dict, headers: dict | None = None):
    hdrs = {"User-Agent": BROWSER_UA, "Accept-Language": "es-ES,es;q=0.9", **(headers or {})}
    try:
        r = session.get(url, params=params, headers=hdrs, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise _NetError(str(exc)) from exc
    if r.status_code != 200:
        raise _NetError(f"respuesta {r.status_code}")
    return r


def _dominio(url: str) -> str:
    from urllib.parse import urlsplit

    host = urlsplit(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def _art_web(url: str, pagina: str = "", w: int = 0, h: int = 0) -> Art | None:
    if not url.startswith(("http://", "https://")):
        return None
    if (w and w < WEB_MIN_PX) or (h and h < WEB_MIN_PX):
        return None
    sitio = _dominio(pagina or url)
    return Art(url, "Internet", w, h, note=f"Encontrada en internet ({sitio}): comprueba que es la buena.")


def _duckduckgo(session, query: str) -> list[Art]:
    html = _texto(_get_web(session, DDG, {"q": query, "iax": "images", "ia": "images"}))
    m = re.search(r"vqd=[\"']?([0-9A-Za-z_-]+)", html)
    if not m:
        raise _NetError("DuckDuckGo no dio la clave de búsqueda")
    r = _get_web(session, DDG_IMAGES, {"l": "es-es", "o": "json", "q": query, "vqd": m.group(1),
                                       "f": ",,,,,,", "p": "1"}, {"Referer": DDG})
    try:
        datos = r.json()
    except ValueError as exc:
        raise _NetError("respuesta no válida") from exc
    out = []
    for it in (datos or {}).get("results") or []:
        art = _art_web(str(it.get("image") or ""), str(it.get("url") or ""),
                       int(it.get("width") or 0), int(it.get("height") or 0))
        if art:
            out.append(art)
    return out


def _bing(session, query: str) -> list[Art]:
    import html as html_mod

    html = _texto(_get_web(session, BING_IMAGES, {"q": query, "first": "0", "count": "35", "mmasync": "1"}))
    out = []
    for m in re.finditer(r'\bm="(\{[^"]*\})"', html):
        try:
            d = json.loads(html_mod.unescape(m.group(1)))
        except ValueError:
            continue
        art = _art_web(str(d.get("murl") or ""), str(d.get("purl") or ""))
        if art:
            out.append(art)
    return out


def web_images(query: str, n: int = 6, session=None) -> list[Art]:
    """Imágenes de un buscador web (como «Imágenes» de Google), sin clave: DuckDuckGo y, si falla, Bing.

    Lanza _NetError solo si no responde ninguno; sin resultados devuelve [].
    """
    s = _session(session)
    error = None
    for fuente in (_duckduckgo, _bing):
        try:
            arts = _sin_repetir(fuente(s, query))
        except _NetError as exc:
            error = exc
            continue
        except Exception as exc:  # respuesta con forma inesperada
            error = _NetError(str(exc))
            continue
        if arts:
            return arts[:n]
    if error:
        raise error
    return []


# ---------------------------------------------------------------------- caché


def _cache_path():
    return cache_dir() / "caratulas.json"


def _cache_key(artist: str, title: str, upc: str) -> str:
    return upc or f"{normalize(artist)}|{normalize(title)}"


def _cache_get(key: str) -> CoverSearch | None:
    try:
        d = json.loads(_cache_path().read_text(encoding="utf-8")).get(key)
    except (OSError, ValueError):
        return None
    if not d:
        return None
    return CoverSearch(fronts=[Art(**a) for a in d["fronts"]], backs=[Art(**a) for a in d["backs"]],
                       artist=d.get("artist", ""), title=d.get("title", ""), warnings=list(d.get("warnings", [])))


def _cache_put(key: str, res: CoverSearch) -> None:
    try:
        p = _cache_path()
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data[key] = asdict(res)
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


# ---------------------------------------------------------------- búsqueda


def find_covers(artist: str, title: str, *, n_tracks: int = 0, upc: str = "", spotify_cover: str = "",
                discogs_token: str = "", session=None, use_cache: bool = True, web: bool = False) -> CoverSearch:
    """Busca portadas y contraportadas. Nunca lanza: los problemas van a `warnings`.

    web=True añade imágenes de un buscador de internet (fuente «Internet»).
    """
    artist, title, upc = (artist or "").strip(), (title or "").strip(), (upc or "").strip()
    key = _cache_key(artist, title, upc) + ("|web" if web else "")
    if use_cache and (hit := _cache_get(key)):
        return _con_spotify(hit, spotify_cover)
    res = CoverSearch(artist=artist, title=title)
    s = _session(session)
    fallo_red = False

    if artist or title or upc:
        try:
            rels = _mb_releases(s, artist, title, upc)
            rels.sort(key=lambda r: score_release(r, artist, title, n_tracks), reverse=True)
            caa_falla = False
            for k, rel in enumerate(rels[:MB_EDICIONES_TRASERA]):
                if k >= 3 and res.backs:
                    break  # las 3 mejores ediciones dan las portadas; las demás solo se miran por la trasera
                try:  # un fallo con una edición no tira las imágenes de las otras
                    f, b = _caa_images(s, rel, artist, title)
                except _NetError:
                    caa_falla = fallo_red = True
                    continue
                if k < 3:
                    res.fronts += f
                res.backs += b
            if caa_falla:
                res.warnings.append("Cover Art Archive no respondió con alguna edición: puede que falten imágenes.")
        except _NetError:
            fallo_red = True
            res.warnings.append("No se pudo consultar MusicBrainz (sin conexión o no responde).")
        except Exception:  # respuesta con forma inesperada
            res.warnings.append("MusicBrainz devolvió datos que no se entienden.")

        if discogs_token:
            try:
                f, b = _discogs(s, discogs_token, artist, title, upc)
                res.fronts += f
                res.backs += b
            except _NetError:
                fallo_red = True
                res.warnings.append("No se pudo consultar Discogs (revisa la clave en Ajustes o la conexión).")
            except Exception:
                res.warnings.append("Discogs devolvió datos que no se entienden.")

        # Tiendas: casi siempre tienen la portada (en grande), aunque nunca la trasera
        for nombre, fuente in (("Apple Music", _itunes), ("Deezer", _deezer)):
            if not (artist or title):
                break
            try:
                res.fronts += fuente(s, artist, title)
            except _NetError:
                fallo_red = True
            except Exception:
                pass
        if not res.fronts and fallo_red and not res.warnings:
            res.warnings.append("No se pudo buscar la portada en internet (sin conexión o no responde).")

        if web and (artist or title):
            nombre = " ".join(x for x in (artist, titulo_base(title) or title) if x)
            pedidos = [("contraportada", "backs", 3 if _sin_repetir(res.backs) else 6)]
            if len(_sin_repetir(res.fronts)) < 2:
                pedidos.append(("portada", "fronts", 4))
            web_falla = False
            for palabra, lado, n in pedidos:
                try:
                    getattr(res, lado).extend(web_images(f"{nombre} {palabra} CD", n, session=s))
                except _NetError:
                    web_falla = fallo_red = True
            if web_falla:
                res.warnings.append("No se pudieron buscar imágenes en internet (el buscador no responde); "
                                    "prueba «Buscar en Google» o pega tu imagen.")

    res.fronts = _sin_repetir(res.fronts)
    res.backs = _sin_repetir(res.backs)
    if not res.backs:
        res.warnings.append(NO_BACK)
    if use_cache and not fallo_red and (res.fronts or res.backs):
        _cache_put(key, res)
    return _con_spotify(res, spotify_cover)


def _sin_repetir(arts: list[Art]) -> list[Art]:
    vistos, out = set(), []
    for a in arts:
        if a.url not in vistos:
            vistos.add(a.url)
            out.append(a)
    return out


def _con_spotify(res: CoverSearch, spotify_cover: str) -> CoverSearch:
    if spotify_cover and all(a.url != spotify_cover for a in res.fronts):
        res.fronts.append(Art(spotify_cover, "Spotify", 640, 640))
    return res
