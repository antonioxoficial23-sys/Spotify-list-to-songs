"""Pestaña «3. Carátula»: estilos generados, portada con IA (solo listas propias) y etiqueta del disco."""

import base64
import io
import time
from pathlib import Path

from PIL import Image

from listacd import caratula, covers, estilos, etiqueta, ia, inlay
from listacd.spotify import Collection, Track


def jpeg(w, h, color=(10, 120, 200)):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, "JPEG")
    return buf.getvalue()


def falsas_descargas(monkeypatch, datos):
    monkeypatch.setattr(covers, "download", lambda art, session=None: datos.get(art.url))


TRACKS = [Track("Uno", ["Queen"], 200000, cover_url="http://t/1.jpg"),
          Track("Dos", ["ROSALÍA"], 180000, cover_url="http://t/2.jpg")]
NOMBRES_ESTILOS = [e.nombre for e in estilos.ESTILOS if e.clave != "mosaico"]


def _lista(monkeypatch, datos=None):
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    falsas_descargas(monkeypatch, datos if datos is not None else {"http://t/1.jpg": jpeg(300, 300)})
    return caratula.buscar("Antonio", "Viaje", TRACKS, kind="playlist")


def test_playlist_offers_every_style(monkeypatch):
    o = _lista(monkeypatch)
    assert [f.label for f in o.fronts] == ["Mosaico de la lista"] + NOMBRES_ESTILOS
    assert [f.estilo for f in o.fronts] == [e.clave for e in estilos.ESTILOS]
    assert o.oficial is False
    for i in range(len(o.fronts)):
        assert caratula.delantera(o, i).size == inlay.FRONT_PX


def test_playlist_without_covers_still_has_styles(monkeypatch):
    o = _lista(monkeypatch, {})
    assert [f.label for f in o.fronts] == NOMBRES_ESTILOS
    assert caratula.delantera(o, 0).size == inlay.FRONT_PX


def test_official_album_keeps_original_and_no_styles(monkeypatch):
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: covers.CoverSearch(
        fronts=[covers.Art("http://caa/f.jpg", "Cover Art Archive")]))
    falsas_descargas(monkeypatch, {"http://caa/f.jpg": jpeg(1400, 1400)})
    o = caratula.buscar("Queen", "A Night at the Opera", TRACKS, kind="album")
    assert o.oficial is True and [f.label for f in o.fronts] == ["Cover Art Archive"]


def test_front_render_is_cached(monkeypatch):
    o = _lista(monkeypatch)
    llamadas = []
    real = estilos.portada
    monkeypatch.setattr(estilos, "portada", lambda *a, **k: llamadas.append(1) or real(*a, **k))
    a, b = caratula.delantera(o, 1), caratula.delantera(o, 1)
    assert len(llamadas) == 1 and a.tobytes() == b.tobytes()


def test_ai_front_gets_the_title_over_it(monkeypatch):
    o = _lista(monkeypatch)
    caratula.anadir_ia(o, Image.new("RGB", (1024, 1024), (0, 160, 0)), "OpenAI")
    assert o.fronts[0].label == "Con IA" and o.fronts[0].ia
    im = caratula.delantera(o, 0)
    assert im.size == inlay.FRONT_PX
    assert im.getpixel((700, 100))[1] > 120                 # arriba, la imagen
    assert im.getpixel((700, 1380))[1] < 100                # abajo, velo oscuro con el título


def test_label_uses_chosen_front_and_tracks(monkeypatch, tmp_path):
    o = _lista(monkeypatch)
    lab = caratula.etiqueta(o, 1, "centrado", 17)
    assert lab.size == (etiqueta.LABEL_PX, etiqueta.LABEL_PX)
    p = caratula.guardar_etiqueta_pdf(o, 1, "arco", 41, False, tmp_path / "Etiqueta.pdf")
    assert p.read_bytes()[:4] == b"%PDF"
    p2 = caratula.guardar_etiqueta_pdf(o, 0, "arco", 41, True, tmp_path / "Guía.pdf")
    assert p2.exists()


# ---------------------------------------------------------------- puente (webapp)
def _api(monkeypatch, tmp_path):
    from listacd import webapp
    from listacd.config import Settings
    s = Settings(output_dir=str(tmp_path))
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    monkeypatch.setattr(Settings, "save", lambda self: None)
    monkeypatch.setattr(webapp, "open_path", lambda p: None)
    return webapp.Api()


def _esperar(api, tipos):
    for _ in range(400):
        for e in api.poll():
            if e["type"] in tipos:
                return e
        time.sleep(0.02)
    raise AssertionError("sin evento")


def _api_lista(monkeypatch, tmp_path, kind="playlist"):
    monkeypatch.setattr(covers, "find_covers", lambda *a, **k: covers.CoverSearch())
    falsas_descargas(monkeypatch, {"http://t/1.jpg": jpeg(300, 300)})
    api = _api(monkeypatch, tmp_path)
    api._col = Collection(name="Viaje", kind=kind, owner="Antonio", tracks=TRACKS)
    api.cover_search("", "", 0)
    return api, _esperar(api, ("cover_ready", "cover_error"))


def test_cover_ready_says_if_official(monkeypatch, tmp_path):
    _, e = _api_lista(monkeypatch, tmp_path)
    assert e["oficial"] is False and len(e["fronts"]) == 5
    assert e["fronts"][1]["estilo"] == "degradado"
    _, e = _api_lista(monkeypatch, tmp_path, "album")
    assert e["oficial"] is True


def test_settings_ai_key_is_secret(monkeypatch, tmp_path):
    api = _api(monkeypatch, tmp_path)
    out = api.save_settings({"iaKey": " sk-abc ", "iaProvider": "openai"})
    assert api._settings.ia_key == "sk-abc" and out["settings"]["hasIaKey"] is True
    assert "sk-abc" not in str(out) and "sk-abc" not in str(api.init())
    assert out["settings"]["iaProvider"] == "openai"
    assert any(p["value"] == "openai" and p["web"].startswith("https://") for p in out["iaProviders"])
    api.save_settings({})
    assert api._settings.ia_key == "sk-abc"
    api.save_settings({"iaClear": True})
    assert api._settings.ia_key == ""


def test_cover_ai_without_key_explains_how(monkeypatch, tmp_path):
    api, _ = _api_lista(monkeypatch, tmp_path)
    r = api.cover_ai()
    assert r["ok"] is False and r["sinClave"] and "platform.openai.com" in r["message"] and r["web"]


def test_cover_ai_never_for_official_albums(monkeypatch, tmp_path):
    api, _ = _api_lista(monkeypatch, tmp_path, "album")
    api._settings.ia_key = "sk-x"
    monkeypatch.setattr(ia, "generar", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no")))
    r = api.cover_ai()
    assert r["ok"] is False and r.get("oficial") and "original" in r["message"]


def test_cover_ai_generates_and_sends_only_title_and_artists(monkeypatch, tmp_path):
    api, _ = _api_lista(monkeypatch, tmp_path)
    api._settings.ia_key = "sk-secreta"
    visto = {}

    def generar(prov, clave, prompt, session=None):
        visto.update(prov=prov, clave=clave, prompt=prompt)
        return Image.new("RGB", (1024, 1024), (0, 160, 0))
    monkeypatch.setattr(ia, "generar", generar)
    assert api.cover_ai()["ok"]
    e = _esperar(api, ("cover_ai_ready", "cover_ai_error"))
    assert e["type"] == "cover_ai_ready" and e["fronts"][0]["label"] == "Con IA"
    assert visto["prov"] == "openai" and visto["clave"] == "sk-secreta"
    assert "Viaje" in visto["prompt"] and "Queen" in visto["prompt"] and "ROSALÍA" in visto["prompt"]
    assert "Uno" not in visto["prompt"]  # los títulos de las canciones no se envían


def test_cover_ai_error_is_reported_without_key(monkeypatch, tmp_path):
    api, _ = _api_lista(monkeypatch, tmp_path)
    api._settings.ia_key = "sk-secreta"
    monkeypatch.setattr(ia, "generar", lambda *a, **k: (_ for _ in ()).throw(ia.ErrorIA("Tu cuenta no tiene saldo.")))
    api.cover_ai()
    e = _esperar(api, ("cover_ai_ready", "cover_ai_error"))
    assert e["type"] == "cover_ai_error" and "saldo" in e["message"] and "sk-secreta" not in str(e)


def test_cover_label_preview_and_pdf(monkeypatch, tmp_path):
    api, _ = _api_lista(monkeypatch, tmp_path)
    v = api.cover_label(1, "arco", 41, False, True)
    assert v["ok"] and v["img"].startswith("data:image/png;base64,")
    r = api.cover_label(1, "centrado", 17, False, False)
    assert r["ok"] and Path(r["path"]).name == "Etiqueta del disco.pdf" and "100 %" in r["message"]
    assert Path(r["path"]).read_bytes()[:4] == b"%PDF"
    g = api.cover_label(0, "arco", 41, True, False)
    assert g["ok"] and Path(g["path"]).name == "Guía para escribir el disco.pdf"


def test_cover_label_needs_a_cover_first(monkeypatch, tmp_path):
    api = _api(monkeypatch, tmp_path)
    assert api.cover_label(0, "arco", 41, False, True)["ok"] is False
