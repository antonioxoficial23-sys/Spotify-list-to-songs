"""Unión de búsqueda y composición para la pestaña «3. Carátula» (sin red)."""

import io

from PIL import Image

from listacd import caratula, covers, inlay
from listacd.spotify import Track


def jpeg(w, h, color=(10, 120, 200)):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, "JPEG")
    return buf.getvalue()


def falsas_descargas(monkeypatch, datos):
    monkeypatch.setattr(covers, "download", lambda art, session=None: datos.get(art.url))


TRACKS = [Track("Uno", ["A"], 200000, cover_url="http://t/1.jpg"), Track("Dos", ["A"], 180000, cover_url="http://t/2.jpg")]


def test_album_with_original_front_and_back(monkeypatch):
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: covers.CoverSearch(
        fronts=[covers.Art("http://caa/f.jpg", "Cover Art Archive")],
        backs=[covers.Art("http://caa/b.jpg", "Cover Art Archive")]))
    falsas_descargas(monkeypatch, {"http://caa/f.jpg": jpeg(1400, 1400), "http://caa/b.jpg": jpeg(1500, 1180)})
    o = caratula.buscar("A", "Disco", TRACKS, kind="album")
    assert [f.label for f in o.fronts] == ["Cover Art Archive"]
    assert [b.label for b in o.backs] == ["Cover Art Archive", "Generada"]
    assert caratula.delantera(o, 0).size == inlay.FRONT_PX and caratula.trasera(o, 1).size == inlay.BACK_PX


def test_corrupt_and_small_images(monkeypatch):
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: covers.CoverSearch(
        fronts=[covers.Art("http://x/roto.jpg", "Discogs"), covers.Art("http://spotify/c.jpg", "Spotify")],
        warnings=[covers.NO_BACK]))
    falsas_descargas(monkeypatch, {"http://x/roto.jpg": b"basura", "http://spotify/c.jpg": jpeg(640, 640)})
    o = caratula.buscar("A", "Disco", TRACKS, kind="album")
    assert [f.label for f in o.fronts] == ["Spotify"]          # la dañada se descarta sin romper
    assert "borrosa" in o.fronts[0].aviso
    assert [b.label for b in o.backs] == ["Generada"] and covers.NO_BACK in o.warnings


def test_nothing_found_still_generates(monkeypatch):
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: covers.CoverSearch(warnings=["sin red"]))
    falsas_descargas(monkeypatch, {})
    o = caratula.buscar("A", "Disco", TRACKS, kind="album")
    assert [f.label for f in o.fronts] == ["Generada"] and [b.label for b in o.backs] == ["Generada"]
    assert caratula.delantera(o, 0).size == inlay.FRONT_PX


def test_playlist_mosaic_without_search(monkeypatch):
    def no_buscar(*a, **k):
        raise AssertionError("una lista mezclada no se busca en MusicBrainz")
    monkeypatch.setattr(covers, "find_covers", no_buscar)
    falsas_descargas(monkeypatch, {"http://t/1.jpg": jpeg(300, 300), "http://t/2.jpg": jpeg(300, 300, (200, 0, 0))})
    o = caratula.buscar("Antonio", "Viaje", TRACKS, kind="playlist", subtitulo="Disco 2")
    assert o.fronts[0].label == "Mosaico de la lista" and o.backs[-1].label == "Generada"
    assert o.subtitulo == "Disco 2"


def test_save_pdf(monkeypatch, tmp_path):
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: covers.CoverSearch())
    falsas_descargas(monkeypatch, {})
    o = caratula.buscar("A", "Disco", TRACKS, kind="album")
    p = caratula.guardar_pdf(o, 0, 0, tmp_path / "Carátula.pdf")
    assert p.exists() and p.read_bytes()[:4] == b"%PDF"


def test_preview_is_data_url(monkeypatch):
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: covers.CoverSearch())
    falsas_descargas(monkeypatch, {})
    o = caratula.buscar("A", "Disco", TRACKS, kind="album")
    assert caratula.vista(caratula.delantera(o, 0)).startswith("data:image/jpeg;base64,")


# ------------------------------------------------------------ puente de la interfaz web
def _api(monkeypatch, tmp_path):
    from listacd import webapp
    from listacd.config import Settings
    s = Settings(output_dir=str(tmp_path))
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    monkeypatch.setattr(Settings, "save", lambda self: None)
    monkeypatch.setattr(webapp, "open_path", lambda p: None)
    return webapp.Api()


def _esperar(api, tipos=("cover_ready", "cover_error")):
    import time
    for _ in range(200):
        for e in api.poll():
            if e["type"] in tipos:
                return e
        time.sleep(0.02)
    raise AssertionError("sin evento")


def test_api_cover_search_uses_loaded_album_and_saves_pdf(monkeypatch, tmp_path):
    from listacd.spotify import Collection
    visto = {}

    def find(artist, title, **k):
        visto.update(artist=artist, title=title, **k)
        return covers.CoverSearch(fronts=[covers.Art("http://caa/f.jpg", "Cover Art Archive")])
    monkeypatch.setattr(covers, "find_covers", find)
    falsas_descargas(monkeypatch, {"http://caa/f.jpg": jpeg(1400, 1400)})
    api = _api(monkeypatch, tmp_path)
    api._settings.discogs_token = "tok"
    api._col = Collection(name="Disco", kind="album", owner="A", tracks=TRACKS, upc="123", cover_url="http://s/c")
    assert api.cover_info()["artist"] == "A" and api.cover_info()["title"] == "Disco"
    assert api.cover_search("", "", 0)["ok"]
    e = _esperar(api)
    assert e["type"] == "cover_ready"
    assert visto["upc"] == "123" and visto["discogs_token"] == "tok" and visto["n_tracks"] == 2
    assert e["fronts"][0]["label"] == "Cover Art Archive" and e["fronts"][0]["img"].startswith("data:image/jpeg")
    assert e["backs"][-1]["label"] == "Generada"
    r = api.cover_pdf(0, 0)
    assert r["ok"] and r["path"].endswith("Carátula.pdf") and "100 %" in r["message"]
    from pathlib import Path
    assert Path(r["path"]).read_bytes()[:4] == b"%PDF"


def test_api_cover_manual_search_without_list(monkeypatch, tmp_path):
    visto = {}
    monkeypatch.setattr(covers, "find_covers", lambda a, t, **k: visto.update(a=a, t=t) or covers.CoverSearch())
    falsas_descargas(monkeypatch, {})
    api = _api(monkeypatch, tmp_path)
    assert api.cover_search("", "", 0)["ok"] is False  # sin lista y sin texto
    assert api.cover_search("C. Tangana", "El Madrileño", 0)["ok"]
    e = _esperar(api)
    assert visto == {"a": "C. Tangana", "t": "El Madrileño"}
    assert [f["label"] for f in e["fronts"]] == ["Generada"]
    assert "Carátula" in api.cover_pdf(0, 0)["path"]


def test_api_cover_error_never_raises(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise RuntimeError("sin red")
    monkeypatch.setattr(caratula, "buscar", boom)
    api = _api(monkeypatch, tmp_path)
    assert api.cover_pdf(0, 0)["ok"] is False  # nada buscado aún
    api.cover_search("A", "B", 0)
    assert _esperar(api)["type"] == "cover_error"


def test_api_cover_playlist_per_disc(monkeypatch, tmp_path):
    from listacd import cd
    from listacd.core import JobResult
    from listacd.spotify import Collection
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    falsas_descargas(monkeypatch, {"http://t/2.jpg": jpeg(300, 300)})
    api = _api(monkeypatch, tmp_path)
    api._col = Collection(name="Mezcla", kind="playlist", owner="yo", tracks=TRACKS)
    d1, d2 = tmp_path / "Disco 1", tmp_path / "Disco 2"
    api._result = JobResult(folder=tmp_path, mode="mp3", discs=[
        cd.Disc(1, [cd.Item(1, 200, path=d1 / "a.mp3")], folder=d1),
        cd.Disc(2, [cd.Item(2, 180, path=d2 / "b.mp3")], folder=d2)])
    assert api.cover_info()["discs"] == 2
    api.cover_search("", "", 2)
    e = _esperar(api)
    assert e["type"] == "cover_ready" and e["subtitulo"] == "Disco 2 de 2"
    assert e["fronts"][0]["label"] == "Mosaico de la lista"
    r = api.cover_pdf(0, 0)
    # fuera de «Disco N»: así «Reintentar» no la borra ni se graba en el CD MP3
    assert r["path"] == str(tmp_path.parent / "Carátulas" / "Carátula - Disco 2.pdf")


def test_save_settings_keeps_discogs_token_secret(monkeypatch, tmp_path):
    api = _api(monkeypatch, tmp_path)
    out = api.save_settings({"discogsToken": " abc "})
    assert api._settings.discogs_token == "abc" and out["settings"]["hasDiscogs"] is True
    assert "abc" not in str(out)
    api.save_settings({})
    assert api._settings.discogs_token == "abc"  # vacío = no cambiar
    api.save_settings({"discogsClear": True})
    assert api._settings.discogs_token == ""


# ------------------------------------------------------------------ CD leído
def _cd_leido(tracks, name="CD leído 12-12-2026 18.00"):
    from listacd.spotify import Collection
    return Collection(name=name, kind="disc", tracks=tracks)


def test_cover_info_read_disc_of_one_album_searches_the_album(monkeypatch, tmp_path):
    """Un CD comprado (MusicBrainz) o grabado de un álbum: se busca el álbum, no el nombre del CD."""
    visto = {}
    monkeypatch.setattr(covers, "find_covers", lambda a, t, **k: visto.update(a=a, t=t, n=k["n_tracks"]) or covers.CoverSearch())
    falsas_descargas(monkeypatch, {})
    api = _api(monkeypatch, tmp_path)
    api._col = _cd_leido([Track(f"T{n}", ["Queen", "David Bowie"] if n == 2 else ["Queen"], 200000,
                                album="A Night at the Opera", album_artist="Queen") for n in range(1, 4)])
    info = api.cover_info()
    assert (info["artist"], info["title"], info["kind"]) == ("Queen", "A Night at the Opera", "album")
    api.cover_search(info["artist"], info["title"], 0)
    e = _esperar(api)
    assert visto == {"a": "Queen", "t": "A Night at the Opera", "n": 3} and e["type"] == "cover_ready"


def test_cover_info_read_disc_of_a_mixed_list_makes_a_mosaic(monkeypatch, tmp_path):
    """Un CD grabado de una lista mezclada: mosaico con las portadas guardadas en el historial."""
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    falsas_descargas(monkeypatch, {"http://t/1.jpg": jpeg(300, 300)})
    api = _api(monkeypatch, tmp_path)
    api._col = _cd_leido([Track("Uno", ["A"], 200000, album="X", cover_url="http://t/1.jpg"),
                          Track("Dos", ["B"], 180000, album="Y")], name="Viaje (Disco 2)")
    info = api.cover_info()
    assert info["kind"] == "playlist" and info["title"] == "Viaje (Disco 2)"
    api.cover_search("", "", 0)
    assert _esperar(api)["fronts"][0]["label"] == "Mosaico de la lista"


def test_mp3_disc_reads_album_tags(tmp_path):
    from listacd import disc_reader
    from mutagen.easyid3 import EasyID3
    import subprocess
    p = tmp_path / "01 - Queen - Uno.mp3"
    subprocess.run(["ffmpeg", "-v", "quiet", "-f", "lavfi", "-i", "anullsrc=r=44100", "-t", "1", str(p)], check=True)
    tags = EasyID3()
    tags.update({"title": "Uno", "artist": "Queen", "album": "A Night at the Opera", "albumartist": "Queen"})
    tags.save(p)
    t = disc_reader._track_from_file(p)
    assert (t.album, t.album_artist) == ("A Night at the Opera", "Queen")


def test_album_without_collection_cover_uses_track_cover_as_last_resort(monkeypatch):
    """Álbum cargado pegando sus canciones: la portada de Spotify viene en cada canción."""
    visto = {}
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: visto.update(k) or covers.CoverSearch())
    falsas_descargas(monkeypatch, {})
    caratula.buscar("A", "Disco", TRACKS, kind="album")
    assert visto["spotify_cover"] == "http://t/1.jpg"


def test_api_user_image_for_the_back(monkeypatch, tmp_path):
    """La contraportada encontrada a mano en internet: se pega y se usa como una opción más."""
    import base64
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: covers.CoverSearch())
    falsas_descargas(monkeypatch, {})
    api = _api(monkeypatch, tmp_path)
    assert api.cover_add_image("back", "data:image/jpeg;base64,xx")["ok"] is False  # nada buscado aún
    api.cover_search("Demarco Flamenco", "Uno", 0)
    _esperar(api)
    url = "data:image/jpeg;base64," + base64.b64encode(jpeg(1500, 1180)).decode()
    r = api.cover_add_image("back", url)
    assert r["ok"] and r["backs"][0]["label"] == "Tu imagen" and r["backs"][0]["img"].startswith("data:image/jpeg")
    assert [f["label"] for f in r["fronts"]] == ["Generada"]
    assert [b.label for b in api._cover.backs] == ["Tu imagen", "Generada"]
    assert caratula.trasera(api._cover, 0).size == inlay.BACK_PX
    roto = api.cover_add_image("front", "data:image/png;base64," + base64.b64encode(b"basura").decode())
    assert roto["ok"] is False and "imagen" in roto["message"]


def test_api_busqueda_web_abre_imagenes_de_duckduckgo(monkeypatch, tmp_path):
    api = _api(monkeypatch, tmp_path)
    abiertas = []
    monkeypatch.setattr(api, "open_url", abiertas.append)
    api.cover_google("back", "Demarco Flamenco", "Uno (Edición especial)")
    # «Buscar en internet»: el mismo buscador que Ajustes promete (DuckDuckGo), en imágenes
    assert abiertas[0].startswith("https://duckduckgo.com/?") and "iax=images" in abiertas[0] and "contraportada" in abiertas[0] and "Demarco" in abiertas[0]
