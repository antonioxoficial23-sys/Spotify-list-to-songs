"""Listas inteligentes: orden, mover entre CD, modo viaje, intercalar, rellenar, portapapeles y texto libre."""

import random
import time

import pytest

from listacd import cd, core, fuentes, listas, spotify, webapp
from listacd.config import Settings
from listacd.matcher import Match
from listacd.spotify import Track


def P(i, artist, seconds=200, pop=0, lufs=None, origen=""):
    return listas.Pista(i, artist, seconds, pop, lufs, origen)


# ------------------------------------------------------------------- cd.plan
def test_plan_sin_fijas_igual_que_antes():
    items = [cd.Item(i, 1500) for i in range(1, 6)]
    assert [[it.index for it in d.items] for d in cd.plan(items, "audio")] == [[1, 2, 3], [4, 5]]


def test_plan_con_fijas_respeta_el_cd_elegido_y_el_orden():
    items = [cd.Item(i, 1500) for i in (5, 1, 2, 3, 4)]  # orden elegido: la 5 primero
    discs = cd.plan(items, "audio", {1: 2, 2: 1, 3: 1, 5: 1, 4: 2})
    assert [[it.index for it in d.items] for d in discs] == [[5, 2, 3], [1, 4]]


def test_plan_con_fijas_que_no_caben_y_cd_vacios():
    items = [cd.Item(i, 1500) for i in range(1, 6)]
    # cuatro al CD 1 no caben (3 × 25 min): la cuarta se reparte con las demás
    discs = cd.plan(items, "audio", {1: 1, 2: 1, 3: 1, 4: 1})
    assert [[it.index for it in d.items] for d in discs] == [[1, 2, 3], [4, 5]]
    # todo al CD 3: los CD 1 y 2 vacíos desaparecen y se renumera
    discs = cd.plan(items[:2], "audio", {1: 3, 2: 3})
    assert [d.number for d in discs] == [1] and [it.index for it in discs[0].items] == [1, 2]


def test_core_respeta_orden_y_fijas(tmp_path, monkeypatch):
    from tests.test_basic import _fake_original

    monkeypatch.setenv("LISTACD_CACHE", str(tmp_path / "cache"))
    col = spotify.Collection(name="Orden", kind="playlist", tracks=[
        Track(title=f"Canción {n}", artists=[f"Artista {n}"], duration_ms=2000, spotify_id=f"s{n}") for n in (1, 2, 3)])

    class M:
        def find(self, t):
            return Match(f"v{t.spotify_id}", t.title, t.artists, 2, 1.0)

    monkeypatch.setattr(core, "download_original", lambda m, cache, cookies: _fake_original(cache, m.video_id, 440))
    s = Settings(output_dir=str(tmp_path / "out"), workers=1, mode="audio")
    res = core.run_job(col, s, matcher=M(), order=[3, 1, 2], fijas={1: 2})
    assert [[it.index for it in d.items] for d in res.discs] == [[3, 2], [1]]
    nombres = sorted(p.name for p in res.discs[0].folder.glob("*.wav"))
    assert nombres == ["01 - Artista 3 - Canción 3.wav", "02 - Artista 2 - Canción 2.wav"]


# ------------------------------------------------------------------ ordenar
def test_mezclar_no_pone_mismo_artista_seguido():
    pistas = [P(i, a) for i, a in enumerate(["A", "A", "A", "B", "B", "C", "D", "A", "C", "B"], 1)]
    for semilla in range(30):
        orden = listas.mezclar(pistas, random.Random(semilla))
        assert sorted(orden) == list(range(1, 11))
        arts = [pistas[i - 1].artist for i in orden]
        assert all(a != b for a, b in zip(arts, arts[1:])), arts


def test_orden_conducir_curva_y_explicacion():
    # Sin popularidad ni volumen: por duración, y lo explica
    pistas = [P(i, f"Art{i}", s) for i, s in enumerate([600, 210, 230, 480, 200, 190, 220, 540], 1)]
    orden, texto = listas.orden_conducir(pistas)
    assert sorted(orden) == list(range(1, 9))
    assert "duración" in texto and "antes de descargarla" in texto
    assert orden[-1] in (1, 4, 8) or orden[-2] in (1, 4, 8)  # las largas y lentas, hacia el final
    assert orden[0] not in (1, 8)  # no arranca con la más larga
    # Con el volumen medido (ya preparadas), lo dice
    pistas = [P(i, f"Art{i}", 200, lufs=-14 + i * 0.5) for i in range(1, 9)]
    _, texto = listas.orden_conducir(pistas)
    assert "fuerte que suena" in texto
    # Con popularidad
    pistas = [P(i, f"Art{i}", 200, pop=10 * i) for i in range(1, 9)]
    _, texto = listas.orden_conducir(pistas)
    assert "popularidad" in texto


def test_orden_conducir_separa_artistas():
    pistas = [P(i, "Mismo" if i % 2 else f"Otro{i}", 200, pop=i) for i in range(1, 11)]
    orden, _ = listas.orden_conducir(pistas)
    arts = [pistas[i - 1].artist for i in orden]
    assert all(not (a == b == "Mismo") for a, b in zip(arts, arts[1:])), arts


def test_intercalar_una_de_cada_lista():
    pistas = [P(1, "a", origen="Papá"), P(2, "b", origen="Papá"), P(3, "c", origen="Papá"),
              P(4, "d", origen="Niños"), P(5, "e", origen="Niños")]
    assert listas.intercalar(pistas) == [1, 4, 2, 5, 3]


# --------------------------------------------------------------- modo viaje
@pytest.mark.parametrize("texto,seg", [("3 h 40", 13200), ("3h40", 13200), ("3:40", 13200), ("220 min", 13200),
                                       ("2,5 h", 9000), ("2 horas y media", 9000), ("90", 5400), ("1 hora", 3600)])
def test_parse_duracion(texto, seg):
    assert listas.parse_duracion(texto) == seg


@pytest.mark.parametrize("texto", ["", "mucho", "y media", "99 h"])
def test_parse_duracion_mal(texto):
    assert listas.parse_duracion(texto) is None


def test_elegir_viaje_llena_sin_pasarse():
    pistas = [P(i, f"Art{i % 7}", 200 + (i % 5) * 20) for i in range(1, 80)]
    r = listas.elegir_viaje(pistas, 13200, "audio")  # 3 h 40
    secs = {p.index: p.seconds for p in pistas}
    total = sum(secs[i] for i in r["incluidas"]) + 2 * (len(r["incluidas"]) - 1)
    assert total <= 13200 and total > 13200 - 600  # casi lleno
    assert r["discos"] == 3 and "3 CD" in r["texto"]
    assert len(cd.estimate([(i, secs[i]) for i in r["incluidas"]], "audio")) == 3


def test_elegir_viaje_un_cd_y_lista_corta():
    pistas = [P(i, f"Art{i}", 240, pop=100 - i) for i in range(1, 40)]
    r = listas.elegir_viaje(pistas, cd.capacidad_segundos("audio"), "audio")
    assert r["discos"] == 1 and "más escuchadas" in r["texto"]
    assert r["incluidas"] == list(range(1, len(r["incluidas"]) + 1))  # las más populares (las primeras)
    corta = listas.elegir_viaje(pistas[:5], 13200, "audio")
    assert len(corta["incluidas"]) == 5 and "no llega" in corta["texto"]


# --------------------------------------------------------------- el puente
@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("LISTACD_CACHE", str(tmp_path / "cache"))
    s = Settings(output_dir=str(tmp_path / "out"), mode="audio")
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    a = webapp.Api()
    a._col = spotify.Collection(name="Viaje", kind="playlist", tracks=[
        Track(title=f"Canción {n}", artists=[f"Artista {n % 4}"], duration_ms=1500_000, spotify_id=f"id{n:02d}")
        for n in range(1, 7)])
    return a


def _esperar(api, tipo, veces=150):
    for _ in range(veces):
        for e in api.poll():
            if e["type"] == tipo:
                return e
        time.sleep(0.02)
    raise AssertionError(f"no llegó {tipo}")


def test_api_plan_con_orden(api):
    discs = api.plan([2], [6, 5, 4, 3, 2, 1])
    assert [d["items"] for d in discs] == [[6, 5, 4], [3, 1]]
    assert [d["items"] for d in api.plan([], None)] == [[1, 2, 3], [4, 5, 6]]
    assert [d["items"] for d in api.plan([], [99, "x", 2, 2])] == [[2, 1, 3], [4, 5, 6]]  # lo raro se ignora


def test_api_reorder(api):
    r = api.reorder("conducir", [3], [1, 2, 3, 4, 5, 6])
    assert sorted(r["order"]) == [1, 2, 3, 4, 5, 6] and r["order"][-1] == 3 and r["texto"]
    assert api.reorder("original", [], [6, 5, 4, 3, 2, 1])["order"] == [1, 2, 3, 4, 5, 6]
    r = api.reorder("mezclar", [], None)
    arts = [api._col.tracks[i - 1].artist for i in r["order"]]
    assert all(a != b for a, b in zip(arts, arts[1:]))


def test_api_move_to_disc(api):
    # CD 1 = 1,2,3 (75 min + pausas): la 4 no cabe
    r = api.move_to_disc(4, 1, [], None, {})
    assert not r["ok"] and "no cabe en el CD 1" in r["message"] and "le quedan" in r["message"]
    # Quitando una del CD 1, sí; el resto no se mueve
    r = api.move_to_disc(4, 1, [2], None, {})
    assert r["ok"] and [d["items"] for d in r["discs"]] == [[1, 3, 4], [5, 6]]
    fijas = r["fijas"]
    # Al CD nuevo (0): aparece un tercer CD
    r = api.move_to_disc(1, 0, [2], None, fijas)
    assert r["ok"] and [d["items"] for d in r["discs"]] == [[3, 4], [5, 6], [1]]
    assert [d["items"] for d in api.plan([2], None, r["fijas"])] == [[3, 4], [5, 6], [1]]


def test_api_trip(api):
    r = api.trip("1 h", [], None)
    assert r["ok"] and len(r["incluidas"]) == 2 and r["discos"] == 1
    assert api.trip("1cd", [], None)["discos"] == 1
    assert not api.trip("mucho", [], None)["ok"]


def test_append_marca_origen_e_intercala(api, monkeypatch):
    extra = spotify.Collection(name="Rock de papá", kind="playlist", tracks=[
        Track(title="Back In Black", artists=["AC/DC"], duration_ms=255000, spotify_id="r1"),
        Track(title="Africa", artists=["TOTO"], duration_ms=295000, spotify_id="r2")])
    monkeypatch.setattr(webapp.spotify, "fetch", lambda *a, **k: extra)
    assert api.load("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", append=True)["ok"]
    col = _esperar(api, "loaded")["collection"]
    assert col["origenes"] == ["Viaje", "Rock de papá"]
    assert col["tracks"][0]["origen"] == "Viaje" and col["tracks"][-1]["origen"] == "Rock de papá"
    assert api.reorder("intercalar", [], None)["order"][:4] == [1, 7, 2, 8]


class FakeYT:
    def __init__(self):
        self.pedidas = []

    def get_watch_playlist(self, videoId, limit=25, radio=False):
        self.pedidas.append(videoId)
        return {"tracks": [
            {"videoId": videoId, "title": "La misma", "artists": [{"name": "X"}], "length": "3:00"},
            {"videoId": "n1", "title": "Nueva Uno", "artists": [{"name": "Grupo"}], "length": "3:30",
             "thumbnail": [{"url": "http://t/1", "width": 60}]},
            {"videoId": "n2", "title": "Canción 1", "artists": [{"name": "Artista 1"}], "length": "4:00"},  # ya está
            {"videoId": "n3", "title": "Nueva Dos", "artists": [{"name": "Otro"}], "length": "2:50"},
            {"videoId": "n1", "title": "Nueva Uno", "artists": [{"name": "Grupo"}], "length": "3:30"}]}

    def get_album_browse_id(self, lid):
        return "MPREb_abc"

    def get_album(self, browse):
        return {"title": "El Madrileño", "artists": [{"name": "C. Tangana"}], "year": "2021",
                "thumbnails": [{"url": "http://c/big", "width": 544}],
                "tracks": [{"videoId": "y1", "title": "Comerte Entera", "artists": [{"name": "C. Tangana"}],
                            "duration_seconds": 213},
                           {"videoId": None, "title": "No disponible"},
                           {"videoId": "y2", "title": "Tú Me Dejaste De Querer", "artists": [{"name": "C. Tangana"}],
                            "duration": "3:43"}]}


def test_suggestions_y_add(api, monkeypatch):
    yt = FakeYT()
    monkeypatch.setattr(webapp, "_ytmusic", lambda: yt)
    cache = core.JsonCache(core.cache_dir() / "coincidencias.json")
    for t in api._col.tracks:
        cache.put(core.track_key(t), Match("v" + t.spotify_id, t.title, t.artists, 1500, 1.0).__dict__)
    # Con 6 canciones de 25 min, el CD 2 va lleno: no hay hueco
    assert not api.suggestions([], None, {})["ok"]
    r = api.suggestions([6], None, {})  # el CD 2 lleva 2 (50 min): sobran ~29 min
    assert r["ok"] and r["disco"] == 2 and r["libre"] > 8 * 60
    assert [x["id"] for x in r["items"]] == ["n1", "n3"] and r["items"][0]["seconds"] == 210
    assert yt.pedidas[0] == "vid05"
    assert api.add_suggestions(r["items"][:1])["ok"]
    col = _esperar(api, "loaded")["collection"]
    assert col["tracks"][-1]["title"] == "Nueva Uno" and col["tracks"][-1]["origen"] == "Parecidas"
    # Al preparar no hay que buscarla: el vídeo ya está en la caché
    cache = core.JsonCache(core.cache_dir() / "coincidencias.json")
    assert cache.get(core.track_key(api._col.tracks[-1]))["video_id"] == "n1"


def test_clipboard_check(api, monkeypatch):
    monkeypatch.setattr(webapp.Api, "paste", lambda self: "mira https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=x")
    pedidas = []
    monkeypatch.setattr(webapp.spotify, "peek_name", lambda k, i: pedidas.append(i) or "Verano 2026")
    r = api.clipboard_check()
    assert r == {"found": True, "url": "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
                 "label": "Verano 2026", "count": 0, "kind": "lista"}
    api.clipboard_check()
    assert len(pedidas) == 1  # el nombre se recuerda
    monkeypatch.setattr(webapp.Api, "paste", lambda self: "la contraseña de mi banco")
    assert api.clipboard_check() == {"found": False}
    monkeypatch.setattr(webapp.Api, "paste", lambda self: "https://open.spotify.com/track/" + "a" * 22
                        + "\nhttps://open.spotify.com/track/" + "b" * 22)
    r = api.clipboard_check()
    assert r["count"] == 2 and r["kind"] == "canciones"


# --------------------------------------------------- texto libre y YouTube Music
def test_parse_texto_libre():
    tr = fuentes.parse_texto_libre("1. Queen - Bohemian Rhapsody (5:55)\nEagles – Hotel California\n\n"
                                   "sin guion\n• Santana, Maná — Corazón espinado; Oasis - Wonderwall")
    assert [(t.artists, t.title, t.duration_ms) for t in tr] == [
        (["Queen"], "Bohemian Rhapsody", 355000), (["Eagles"], "Hotel California", 0),
        (["Santana", "Maná"], "Corazón espinado", 0), (["Oasis"], "Wonderwall", 0)]
    assert fuentes.parse_texto_libre("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M") == []
    assert fuentes.parse_texto_libre("hola") == []


def test_load_texto_libre_busca_duracion(api, monkeypatch):
    class M:
        def find(self, t):
            return Match("q1", t.title, t.artists, 355, 0.9, "http://th") if t.title == "Bohemian Rhapsody" else None

    monkeypatch.setattr(core, "Matcher", M)
    assert api.load("Queen - Bohemian Rhapsody\nNadie - No Existe")["ok"]
    col = _esperar(api, "loaded")["collection"]
    assert col["kind"] == "tracks" and [t["seconds"] for t in col["tracks"]] == [355, 0]
    assert "1 canción no se ha encontrado" in col["warning"]
    assert core.JsonCache(core.cache_dir() / "coincidencias.json").get(core.track_key(api._col.tracks[0]))["video_id"] == "q1"
    assert [d["seconds"] for d in api.plan([], None)] == [355 + 210]  # sin duración: se estima


def test_parse_ytm():
    assert fuentes.parse_ytm("https://music.youtube.com/playlist?list=OLAK5uy_abcDEF123") == ("album", "OLAK5uy_abcDEF123")
    assert fuentes.parse_ytm("https://music.youtube.com/browse/MPREb_xyz") == ("album", "MPREb_xyz")
    assert fuentes.parse_ytm("https://www.youtube.com/playlist?list=PL123abc&si=x") == ("playlist", "PL123abc")
    assert fuentes.parse_ytm("https://youtube.com/watch?v=abc") is None


def test_load_album_ytm(api, monkeypatch):
    monkeypatch.setattr(webapp, "_ytmusic", lambda: FakeYT())
    assert api.load("https://music.youtube.com/playlist?list=OLAK5uy_abc")["ok"]
    col = _esperar(api, "loaded")["collection"]
    assert col["kind"] == "album" and col["owner"] == "C. Tangana" and col["name"] == "El Madrileño"
    assert [t["seconds"] for t in col["tracks"]] == [213, 223]
    assert api._col.source_id == "ytm:album:OLAK5uy_abc" and api._col.tracks[1].album == "El Madrileño"
    assert core.JsonCache(core.cache_dir() / "coincidencias.json").get(core.track_key(api._col.tracks[1]))["video_id"] == "y2"
