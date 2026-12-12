"""Búsqueda de portada y contraportada (MusicBrainz + Cover Art Archive, Discogs, Spotify), sin red."""

from urllib.parse import unquote

import pytest
import requests

from listacd import covers


class Resp:
    def __init__(self, status=200, data=None, content=b""):
        self.status_code, self._data, self.content = status, data, content

    def json(self):
        if self._data is None:
            raise ValueError("sin JSON")
        return self._data


class FakeSession:
    """get(url) devuelve la primera respuesta cuya clave aparece en la URL (decodificada).
    Si la respuesta es una lista, se van sacando en orden (para simular reintentos)."""

    def __init__(self, routes, error=None):
        self.routes, self.error, self.urls = routes, error, []

    def get(self, url, params=None, headers=None, timeout=None):
        full = unquote(url) + (" " + str(params) if params else "")
        self.urls.append(full)
        if self.error:
            raise self.error
        for key, resp in self.routes.items():
            if key in full:
                if isinstance(resp, list):
                    return resp.pop(0) if len(resp) > 1 else resp[0]
                return resp
        return Resp(404, {})


@pytest.fixture(autouse=True)
def sin_espera(monkeypatch):
    monkeypatch.setattr(covers, "MB_INTERVAL", 0)
    monkeypatch.setattr(covers, "RETRY_WAIT", 0)


REL = {"id": "mbid-1", "title": "El Madrileño", "status": "Official", "country": "ES", "track-count": 14,
       "artist-credit": [{"name": "C. Tangana"}]}
CAA_FRONT_BACK = {"images": [
    {"front": True, "back": False, "types": ["Front"], "image": "http://caa/f.jpg", "thumbnails": {"1200": "http://caa/f-1200.jpg"}},
    {"front": False, "back": True, "types": ["Back"], "image": "http://caa/b.jpg", "thumbnails": {}}]}
CAA_FRONT = {"images": [CAA_FRONT_BACK["images"][0]]}


def test_normalize():
    assert covers.normalize("El Madrileño!") == "el madrileno"


def test_score_prefers_exact_edition():
    deluxe = dict(REL, title="El Madrileño (Deluxe)", **{"track-count": 20})
    assert covers.score_release(REL, "C. Tangana", "El Madrileño", 14) > covers.score_release(deluxe, "C. Tangana", "El Madrileño", 14)


def test_find_covers_caa_front_and_back():
    s = FakeSession({"musicbrainz.org/ws/2/release": Resp(data={"releases": [REL]}),
                     "coverartarchive.org/release/mbid-1": Resp(data=CAA_FRONT_BACK)})
    r = covers.find_covers("C. Tangana", "El Madrileño", n_tracks=14, session=s, use_cache=False)
    assert r.fronts[0].source == "Cover Art Archive" and r.fronts[0].url == "http://caa/f-1200.jpg"
    assert len(r.backs) == 1 and r.backs[0].url == "http://caa/b.jpg"
    assert r.warnings == []


def test_find_covers_no_back_warns():
    s = FakeSession({"musicbrainz.org/ws/2/release": Resp(data={"releases": [REL]}),
                     "coverartarchive.org/release/mbid-1": Resp(data=CAA_FRONT)})
    r = covers.find_covers("C. Tangana", "El Madrileño", session=s, use_cache=False)
    assert r.backs == [] and "No se encontró contraportada original: se generará una." in r.warnings


def test_find_covers_network_down():
    s = FakeSession({}, error=requests.ConnectionError("sin red"))
    r = covers.find_covers("C. Tangana", "El Madrileño", spotify_cover="http://spotify/c.jpg", session=s, use_cache=False)
    assert r.fronts[-1].source == "Spotify" and r.warnings


def test_find_covers_retries_503():
    s = FakeSession({"musicbrainz.org/ws/2/release": [Resp(503), Resp(data={"releases": [REL]})],
                     "coverartarchive.org/release/mbid-1": Resp(data=CAA_FRONT)})
    r = covers.find_covers("C. Tangana", "El Madrileño", session=s, use_cache=False)
    assert r.fronts and r.fronts[0].source == "Cover Art Archive"


def test_find_covers_uses_upc_first():
    s = FakeSession({"musicbrainz.org/ws/2/release": Resp(data={"releases": [REL]}),
                     "coverartarchive.org/release/mbid-1": Resp(data=CAA_FRONT)})
    covers.find_covers("C. Tangana", "El Madrileño", upc="123", session=s, use_cache=False)
    assert "barcode:123" in s.urls[0]


def test_find_covers_discogs_images(monkeypatch):
    s = FakeSession({"musicbrainz.org/ws/2/release": Resp(data={"releases": []}),
                     "api.discogs.com/database/search": Resp(data={"results": [{"id": 77}]}),
                     "api.discogs.com/releases/77": Resp(data={"images": [
                         {"type": "primary", "uri": "http://d/p.jpg", "width": 600, "height": 600},
                         {"type": "secondary", "uri": "http://d/s.jpg", "width": 600, "height": 480}]})})
    r = covers.find_covers("A", "B", discogs_token="tok", session=s, use_cache=False)
    assert r.fronts[0].source == "Discogs" and r.backs[0].note == "Discogs (posible trasera)"


def test_download_bad_status_is_none():
    s = FakeSession({"http://x": Resp(500)})
    assert covers.download(covers.Art("http://x/a.jpg", "Spotify"), session=s) is None
    assert covers.download(covers.Art("http://x/a.jpg", "Spotify"), session=FakeSession({}, error=requests.Timeout())) is None


def test_caa_failure_in_one_edition_keeps_the_others():
    """Si Cover Art Archive falla con una edición, las imágenes de las demás no se pierden."""
    import requests
    otra = dict(REL, id="mbid-2", country="MX")

    class Mixta(FakeSession):
        def get(self, url, params=None, headers=None, timeout=None):
            if "coverartarchive.org/release/mbid-2" in unquote(url):
                raise requests.ConnectionError("archive.org no responde")
            return super().get(url, params, headers, timeout)
    s = Mixta({"musicbrainz.org/ws/2/release": Resp(data={"releases": [otra, REL]}),
               "coverartarchive.org/release/mbid-1": Resp(data=CAA_FRONT_BACK)})
    r = covers.find_covers("C. Tangana", "El Madrileño", n_tracks=14, session=s, use_cache=False)
    assert [a.url for a in r.fronts] == ["http://caa/f-1200.jpg"] and len(r.backs) == 1
    assert any("Cover Art Archive" in w for w in r.warnings)


def test_titulo_base_quita_la_edicion():
    assert covers.titulo_base("Uno (Edición especial)") == "Uno"
    assert covers.titulo_base("El Madrileño (Deluxe) [Remastered 2021]") == "El Madrileño"
    assert covers.titulo_base("Hybrid Theory - 20th Anniversary Edition") == "Hybrid Theory"
    assert covers.titulo_base("(What's the Story) Morning Glory?") == "(What's the Story) Morning Glory?"


def test_mb_retries_without_edition_in_title():
    s = FakeSession({'release:"Uno" AND': Resp(data={"releases": [dict(REL, id="mbid-1", title="Uno")]}),
                     "musicbrainz.org/ws/2/release": Resp(data={"releases": []}),
                     "coverartarchive.org/release/mbid-1": Resp(data=CAA_FRONT)})
    r = covers.find_covers("Demarco Flamenco", "Uno (Edición especial)", session=s, use_cache=False)
    assert r.fronts and r.fronts[0].source == "Cover Art Archive"


ITUNES = {"results": [
    {"artistName": "Otro", "collectionName": "Uno", "artworkUrl100": "https://is1.mzstatic.com/x/100x100bb.jpg"},
    {"artistName": "Demarco Flamenco", "collectionName": "Uno (Edición Especial)",
     "artworkUrl100": "https://is1-ssl.mzstatic.com/image/thumb/a/100x100bb.jpg"}]}
DEEZER = {"data": [{"title": "Uno", "artist": {"name": "Demarco Flamenco"}, "cover_xl": "https://dz/uno.jpg"},
                   {"title": "Uno (Edición especial)", "artist": {"name": "Demarco Flamenco"},
                    "cover_xl": "https://e-cdns-images.dzcdn.net/images/cover/abc/1000x1000-000000-80-0-0.jpg"}]}


def test_itunes_and_deezer_give_big_fronts_when_musicbrainz_has_nothing():
    s = FakeSession({"musicbrainz.org": Resp(data={"releases": []}),
                     "itunes.apple.com/search": Resp(data=ITUNES), "api.deezer.com/search/album": Resp(data=DEEZER)})
    r = covers.find_covers("Demarco Flamenco", "Uno (Edición especial)", spotify_cover="https://i.scdn.co/c",
                           session=s, use_cache=False)
    assert [a.source for a in r.fronts] == ["Apple Music", "Deezer", "Deezer", "Spotify"]  # la de otro artista no
    assert r.fronts[0].url == "https://is1-ssl.mzstatic.com/image/thumb/a/1200x1200bb.jpg"
    assert r.fronts[1].url.endswith("1000x1000-000000-80-0-0.jpg")  # la edición exacta antes que «Uno»


def test_itunes_down_is_only_a_warning():
    import requests

    class Caida(FakeSession):
        def get(self, url, params=None, headers=None, timeout=None):
            if "itunes" in url:
                raise requests.ConnectionError("x")
            return super().get(url, params, headers, timeout)
    s = Caida({"musicbrainz.org": Resp(data={"releases": []}), "api.deezer.com/search/album": Resp(data=DEEZER)})
    r = covers.find_covers("Demarco Flamenco", "Uno (Edición especial)", session=s, use_cache=False)
    assert [a.source for a in r.fronts] == ["Deezer", "Deezer"]
