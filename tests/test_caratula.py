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
