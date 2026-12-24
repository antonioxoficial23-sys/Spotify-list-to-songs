"""Carátulas más fáciles de encontrar: MusicBrainz más amplio y búsqueda de imágenes en internet (sin red)."""

import pytest
import requests

from listacd import covers

from test_covers import CAA_FRONT, CAA_FRONT_BACK, REL, FakeSession, Resp


@pytest.fixture(autouse=True)
def sin_espera(monkeypatch):
    monkeypatch.setattr(covers, "MB_INTERVAL", 0)
    monkeypatch.setattr(covers, "RETRY_WAIT", 0)


def test_mb_consulta_sin_comillas_si_la_exacta_no_encuentra():
    s = FakeSession({'release:"': Resp(data={"releases": []}),
                     "release:(El Madrileno) AND artist:(C. Tangana)": Resp(data={"releases": [REL]}),
                     "coverartarchive.org/release/mbid-1": Resp(data=CAA_FRONT)})
    r = covers.find_covers("C. Tangana", "El Madrileño", session=s, use_cache=False)
    assert r.fronts and r.fronts[0].source == "Cover Art Archive"


def test_mb_escapa_signos_en_la_consulta_sin_comillas():
    assert covers._lucene_libre('AC/DC: Back (in) "Black"!') == 'AC DC Back in Black'


def test_trasera_se_busca_hasta_en_10_ediciones():
    rels = [dict(REL, id=f"ed{n:02d}", country="XX") for n in range(1, 11)]
    rutas = {f"coverartarchive.org/release/ed{n:02d}": Resp(data=CAA_FRONT) for n in range(1, 10)}
    rutas["coverartarchive.org/release/ed10"] = Resp(data=CAA_FRONT_BACK)
    s = FakeSession({"musicbrainz.org/ws/2/release": Resp(data={"releases": rels}), **rutas})
    r = covers.find_covers("C. Tangana", "El Madrileño", session=s, use_cache=False)
    assert [b.url for b in r.backs] == ["http://caa/b.jpg"]
    # de las ediciones 4 a 10 solo se toman traseras (no se llenan las portadas de repetidas)
    assert [a.url for a in r.fronts] == ["http://caa/f-1200.jpg"]
    assert sum("coverartarchive" in u for u in s.urls) == 10


DDG_HTML = b'<html><script>vqd="4-1234567890123456789",l="es-es"</script></html>'
DDG_JSON = {"results": [
    {"image": "https://blog.example/contra.jpg", "width": 1400, "height": 1200, "url": "https://blog.example/post"},
    {"image": "https://tienda.example/back.png", "width": 900, "height": 700, "url": "https://tienda.example/x"},
    {"image": "https://mini.example/t.jpg", "width": 120, "height": 100, "url": "https://mini.example/"},
    {"image": "x-no-es-url", "width": 1000, "height": 1000}]}


def test_imagenes_web_duckduckgo():
    s = FakeSession({"duckduckgo.com/i.js": Resp(data=DDG_JSON), "duckduckgo.com": Resp(content=DDG_HTML)})
    arts = covers.web_images("C. Tangana El Madrileño contraportada", 6, session=s)
    assert [a.url for a in arts] == ["https://blog.example/contra.jpg", "https://tienda.example/back.png"]
    assert all(a.source == "Internet" for a in arts) and "blog.example" in arts[0].note
    assert any("4-1234567890123456789" in u for u in s.urls if "i.js" in u)


BING_HTML = ('<a class="iusc" m="{&quot;murl&quot;:&quot;https://web.example/trasera.jpg&quot;,'
             '&quot;purl&quot;:&quot;https://web.example/disco&quot;}" href="#"></a>'
             '<a class="iusc" m="{&quot;murl&quot;:&quot;https://otra.example/b.jpg&quot;}"></a>').encode()


def test_imagenes_web_bing_si_duckduckgo_falla():
    s = FakeSession({"duckduckgo.com": Resp(403), "bing.com/images/async": Resp(content=BING_HTML)})
    arts = covers.web_images("x contraportada", 6, session=s)
    assert [a.url for a in arts] == ["https://web.example/trasera.jpg", "https://otra.example/b.jpg"]
    assert "web.example" in arts[0].note


def test_imagenes_web_sin_red_no_lanza():
    s = FakeSession({}, error=requests.ConnectionError("sin red"))
    with pytest.raises(covers._NetError):
        covers.web_images("x", 6, session=s)


def test_find_covers_con_web_trae_traseras_de_internet():
    s = FakeSession({"musicbrainz.org/ws/2/release": Resp(data={"releases": [REL]}),
                     "coverartarchive.org/release/mbid-1": Resp(data=CAA_FRONT),
                     "duckduckgo.com/i.js": Resp(data=DDG_JSON), "duckduckgo.com": Resp(content=DDG_HTML)})
    r = covers.find_covers("C. Tangana", "El Madrileño", session=s, use_cache=False, web=True)
    assert [b.source for b in r.backs] == ["Internet", "Internet"]
    assert covers.NO_BACK not in r.warnings  # hay contraportadas para elegir
    consultas = [u for u in s.urls if "i.js" in u]
    assert any("contraportada" in u for u in consultas)
    assert any("portada" in u and "contraportada" not in u for u in consultas)  # solo 1 portada original
    assert [a.source for a in r.fronts][:1] == ["Cover Art Archive"]


def test_find_covers_web_falla_en_silencio_con_aviso():
    class SinWeb(FakeSession):
        def get(self, url, params=None, headers=None, timeout=None):
            if "duckduckgo" in url or "bing" in url:
                raise requests.ConnectionError("bloqueado")
            return super().get(url, params, headers, timeout)
    s = SinWeb({"musicbrainz.org/ws/2/release": Resp(data={"releases": [REL]}),
                "coverartarchive.org/release/mbid-1": Resp(data=CAA_FRONT_BACK)})
    r = covers.find_covers("C. Tangana", "El Madrileño", session=s, use_cache=False, web=True)
    assert r.fronts and r.backs  # lo de MusicBrainz sigue
    assert any("internet" in w.lower() for w in r.warnings)


def test_find_covers_sin_web_no_consulta_buscadores():
    s = FakeSession({"musicbrainz.org/ws/2/release": Resp(data={"releases": [REL]}),
                     "coverartarchive.org/release/mbid-1": Resp(data=CAA_FRONT)})
    covers.find_covers("C. Tangana", "El Madrileño", session=s, use_cache=False)
    assert not any("duckduckgo" in u or "bing" in u for u in s.urls)


def test_caratula_buscar_pide_web(monkeypatch):
    from listacd import caratula
    visto = {}
    monkeypatch.setattr(covers, "find_covers", lambda a, t, **k: visto.update(k) or covers.CoverSearch())
    caratula.buscar("A", "B", [], kind="album")
    assert visto["web"] is True
    caratula.buscar("A", "B", [], kind="album", web=False)
    assert visto["web"] is False


def test_webapp_respeta_el_ajuste_de_internet(monkeypatch, tmp_path):
    from listacd import caratula
    from test_caratula import _api, _esperar
    visto = []
    monkeypatch.setattr(caratula, "buscar", lambda *a, **k: visto.append(k.get("web")) or caratula.Opciones("A", "B", []))
    api = _api(monkeypatch, tmp_path)
    assert api.init()["settings"]["coverWeb"] is True
    api.cover_search("A", "B", 0); _esperar(api)
    api.save_settings({"coverWeb": False})
    assert api.init()["settings"]["coverWeb"] is False
    api.cover_search("A", "B", 0); _esperar(api)
    assert visto == [True, False]
