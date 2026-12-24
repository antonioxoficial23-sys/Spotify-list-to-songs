"""Puente de la interfaz para el sonido: Ajustes de sonido, ▶ escuchar, «Otra versión…» y «revisa esta»."""

import base64
import json
import time

import pytest

from listacd import core, webapp
from listacd.matcher import Match
from tests.test_basic import fake_env  # noqa: F401  (fixture)


def _esperar(api, tipo="job_done"):
    ev = []
    for _ in range(300):
        ev += api.poll()
        if any(e["type"] == tipo for e in ev):
            return ev
        time.sleep(0.03)
    raise AssertionError(f"no llegó {tipo}: {ev}")


@pytest.fixture
def api(fake_env, monkeypatch):  # noqa: F811
    col, s, FakeMatcher = fake_env
    s.mode = "audio"
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    monkeypatch.setattr(type(s), "save", lambda self: None)

    class M(FakeMatcher):
        def find(self, t):
            m = super().find(t)
            if m:
                m.score = 0.6 if t.spotify_id == "a2" else 1.0
            return m

        def ranked(self, t, limit=4):
            return [Match(f"vid{t.spotify_id}", t.title, t.artists, 2, 0.6),
                    Match(f"alt{t.spotify_id}", t.title + " (Official Video)", ["Canal Oficial"], 75, 0.7)]

    monkeypatch.setattr(core, "Matcher", M)
    a = webapp.Api()
    a._col = col
    return a


def test_ajustes_de_sonido(api):
    info = api.sonido()
    assert info["volumen"] == "normal" and info["sinSilencios"] and info["quitarIntros"] and not info["fundido"]
    assert [n["name"] for n in info["niveles"]] == ["Suave", "Normal", "Fuerte para coche ruidoso"]
    r = api.guardar_sonido({"volumen": "fuerte", "respetarAlbum": True, "sinSilencios": False, "fundido": True,
                            "quitarIntros": False})
    s = api._settings
    assert r["volumen"] == "fuerte" and (s.volumen, s.respetar_album, s.sin_silencios, s.fundido, s.quitar_intros) \
        == ("fuerte", True, False, True, False)
    api.guardar_sonido({"volumen": "atronador"})
    assert s.volumen == "fuerte"  # valor desconocido: no se cambia


def test_eventos_match_llegan_a_la_interfaz_con_revisar(api):
    assert api.start([3])
    ev = _esperar(api)
    info = {e["index"]: e for e in ev if e["type"] == "match"}
    assert set(info) == {1, 2}
    assert info[2]["revisar"] and not info[1]["revisar"] and info[2]["score"] == 0.6


def test_escuchar_devuelve_20_segundos_del_archivo_convertido(api):
    api.start([3])
    _esperar(api)
    r = api.preview(1)
    assert r["ok"] and r["url"].startswith("data:audio/mpeg;base64,")
    datos = base64.b64decode(r["url"].split(",", 1)[1])
    assert len(datos) > 1000 and r["seconds"] <= 20
    assert api.preview(3)["ok"] is False  # no está preparada
    assert api.preview(99)["ok"] is False


def test_otra_version_lista_alternativas_y_reconvierte_solo_esa(api, monkeypatch):
    api.start([3])
    _esperar(api)
    alts = api.alternatives(2)
    assert alts["ok"] and [o["video_id"] for o in alts["options"]] == ["vida2", "alta2"]
    assert alts["options"][0]["current"] and not alts["options"][1]["current"]
    assert alts["options"][1]["channel"] == "Canal Oficial" and alts["options"][1]["duration"] == 75
    assert "dura" in alts["options"][1]["aviso"]  # 75 s frente a 2 s de la canción
    descargas = []
    real = core.download_original
    monkeypatch.setattr(core, "download_original", lambda m, c, k: descargas.append(m.video_id) or real(m, c, k))
    r = api.choose_version(2, "alta2")
    assert r["ok"]
    ev = _esperar(api)
    done = next(e for e in ev if e["type"] == "job_done")
    assert done["discs"][0]["items"] == [1, 2] and not done["failed"]
    assert descargas == ["alta2"]  # solo esa canción: la otra se reutiliza
    guardada = json.loads((core.cache_dir() / "coincidencias.json").read_text(encoding="utf-8"))["a2"]
    assert guardada["video_id"] == "alta2" and guardada["manual"] is True
    info = {e["index"]: e for e in ev if e["type"] == "match"}
    assert info[2]["manual"] and info[2]["revisar"] is False  # la ha elegido el usuario: no se le insiste
    assert api.choose_version(2, "inventado")["ok"] is False


def test_borrar_cache_desde_la_interfaz_olvida_las_coincidencias(api):
    api.start([3])
    _esperar(api)
    assert (core.cache_dir() / "coincidencias.json").exists()
    assert api.clear_cache()["ok"]
    assert not (core.cache_dir() / "coincidencias.json").exists()


def test_forma_de_onda_del_archivo_convertido(api):
    """Api.waveform: ~200 picos normalizados del archivo ya convertido (animación de «Preparando»)."""
    assert api.waveform(1) == {"ok": False, "picos": []}  # aún no hay nada preparado
    api.start([3])
    ev = _esperar(api)
    listas = [e for e in ev if e["type"] == "track" and e["status"] == "Lista"]
    assert listas and all("path" not in e for e in listas)  # la ruta no viaja a la interfaz
    r = api.waveform(1)
    assert r["ok"] and len(r["picos"]) == 200
    assert all(0 <= v <= 1 for v in r["picos"]) and max(r["picos"]) == 1.0
    assert len(api.waveform(1, 64)["picos"]) == 64
    assert api.waveform(3)["ok"] is False and api.waveform("x")["ok"] is False
    # Mientras prepara (antes de terminar) también vale: la ruta del archivo de trabajo llega con el evento
    # «Lista» (al terminar se mueve a la carpeta del disco, por eso aquí se simula con la definitiva)
    assert set(api._rutas_onda) == {1, 2}
    final = str(api._item(1).path)
    api._result, api._rutas_onda = None, {1: final}
    assert api.waveform(1)["ok"]
