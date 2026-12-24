"""Extras divertidos: logros, resumen del año, bandeja del sistema y «Preparar más tarde»."""

from __future__ import annotations

import base64
import io
from datetime import datetime, timedelta

import pytest

from listacd import history, logros
from listacd.spotify import Track


@pytest.fixture
def datos(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(logros, "config_dir", lambda: tmp_path)
    return tmp_path


def _t(title, artist, seg=200, local=""):
    return Track(title=title, artists=[artist], duration_ms=seg * 1000, local_path=local)


def _grabar(name, tracks, disc=1, mode="audio", fecha=None, monkeypatch=None):
    history.record(name, mode, disc, tracks, [t.duration_s for t in tracks])
    if fecha:  # cambia la fecha del último apunte
        items = history.load()
        items[-1]["fecha"] = fecha
        history._path().write_text(__import__("json").dumps(items), encoding="utf-8")


# ------------------------------------------------------------------- logros
def test_sin_historial_no_hay_logros(datos):
    assert logros.comprobar() == []
    v = logros.vitrina()
    assert len(v) >= 15 and not any(x["desbloqueado"] for x in v)
    assert all(x["titulo"] and x["texto"] and x["sello"] for x in v)
    assert len({x["id"] for x in v}) == len(v)


def test_primer_cd_se_desbloquea_una_sola_vez(datos):
    _grabar("Verano", [_t("A", "X")])
    nuevos = logros.comprobar()
    assert [n["id"] for n in nuevos if n["id"] == "primer-cd"] == ["primer-cd"]
    assert logros.comprobar() == []  # ya estaba
    v = {x["id"]: x for x in logros.vitrina()}
    assert v["primer-cd"]["desbloqueado"] and v["primer-cd"]["fecha"]
    assert not v["diez-cd"]["desbloqueado"] and v["diez-cd"]["progreso"] == [1, 10]


def test_maraton_suma_los_discos_de_una_lista_sin_contar_copias(datos):
    hora = [_t(f"C{k}", f"A{k}", 1200) for k in range(3)]  # 1 h por disco
    for n in range(1, 5):
        _grabar("Viaje largo", hora, disc=n)
    _grabar("Viaje largo", hora, disc=1)  # otra copia del disco 1: no suma
    ids = {n["id"] for n in logros.comprobar()}
    assert "maraton" not in ids and "saga" in ids and "otra-copia" in ids
    _grabar("Viaje largo", [_t("D", "B", 3700)], disc=5)
    assert "maraton" in {n["id"] for n in logros.comprobar()}


def test_logros_por_fecha_y_por_disco(datos):
    _grabar("Noche", [_t("A", "X", 4700)], fecha="2026-12-24T02:30:00")
    ids = {n["id"] for n in logros.comprobar()}
    assert {"buho", "navidad", "al-limite"} <= ids


def test_rescatador_desde_el_historial_o_el_evento(datos):
    _grabar("Mía", [_t("A", "X", local="C:/m/a.mp3")])
    assert "rescatador" in {n["id"] for n in logros.comprobar()}


def test_eventos_cuentan(datos):
    assert [n["id"] for n in logros.registrar("rescate")] == ["rescatador"]
    for _ in range(4):
        out = logros.registrar("caratula")
    assert "coleccionista" not in {n["id"] for n in out}
    assert "coleccionista" in {n["id"] for n in logros.registrar("caratula")}
    v = {x["id"]: x for x in logros.vitrina()}
    assert v["primera-caratula"]["desbloqueado"] and v["coleccionista"]["progreso"] == [5, 5]
    assert logros.registrar("desconocido") == []


def test_archivo_roto_no_rompe(datos):
    (datos / "logros.json").write_text("{esto no es json", encoding="utf-8")
    assert logros.ajustes()["sonidos"] is True
    assert logros.registrar("rescate")


def test_ajustes_por_defecto_activados_y_se_guardan(datos):
    a = logros.ajustes()
    assert a == {"sonidos": True, "logros": True, "bandeja": True, "animaciones": True}
    logros.guardar_ajustes({"sonidos": False, "otra": 1})
    assert logros.ajustes() == {"sonidos": False, "logros": True, "bandeja": True, "animaciones": True}


# ----------------------------------------------------------- resumen del año
def test_resumen_del_año(datos):
    queen, rosalia = _t("Bohemian Rhapsody", "Queen", 354), _t("Despechá", "ROSALÍA", 157)
    _grabar("Verano", [queen, rosalia, _t("Mr. Brightside", "The Killers")], fecha="2026-07-03T18:00:00")
    _grabar("Verano", [queen, _t("Another One Bites the Dust", "Queen")], disc=2, fecha="2026-07-03T18:30:00")
    _grabar("Boda", [queen, rosalia], mode="mp3", fecha="2026-09-14T23:10:00")
    _grabar("Viejo", [queen], fecha="2025-05-01T10:00:00")  # otro año
    r = logros.resumen_anual(2026)
    assert r["año"] == 2026 and r["discos"] == 3 and r["canciones"] == 7
    assert r["segundos"] == 354 * 3 + 157 * 2 + 200 * 2
    assert r["artista"] == {"nombre": "Queen", "canciones": 4}
    assert r["cancion"]["titulo"] == "Bohemian Rhapsody" and r["cancion"]["veces"] == 3
    assert r["mes"] == {"nombre": "julio", "discos": 2}
    assert r["modo"] == {"audio": 2, "mp3": 1}
    assert r["artistas"] == 3 and r["listas"] == 2
    assert r["mas_largo"]["name"] == "Verano"
    assert r["franja"] in {"por la tarde", "por la noche"}
    assert logros.resumen_anual(2024)["discos"] == 0
    assert logros.años() == [2026, 2025]


# ------------------------------------------------------------- puente (Api)
@pytest.fixture
def api(datos, monkeypatch, tmp_path):
    from listacd import webapp
    from listacd.config import Settings

    s = Settings(output_dir=str(tmp_path / "salida"))
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    a = webapp.Api()
    return a


def test_api_emite_logro_al_grabar(api):
    _grabar("Verano", [_t("A", "X")])
    api._emit("burn_done", disc=1, more=False)
    ev = api.poll()
    assert [e["type"] for e in ev] == ["burn_done", "logros"]
    assert ev[1]["nuevos"][0]["id"] == "primer-cd"


def test_api_sin_logros_si_estan_apagados(api):
    api.extras_guardar({"logros": False})
    _grabar("Verano", [_t("A", "X")])
    api._emit("burn_done", disc=1, more=False)
    assert [e["type"] for e in api.poll()] == ["burn_done"]
    assert api.extras_info()["ajustes"]["logros"] is False


def test_api_resumen_y_guardar_imagen(api, tmp_path):
    _grabar("Verano", [_t("A", "X")], fecha=f"{datetime.now().year}-03-01T12:00:00")
    r = api.resumen_anual()
    assert r["discos"] == 1 and r["año"] == datetime.now().year
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(buf, "PNG")
    url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    out = api.resumen_guardar(url, r["año"])
    assert out["ok"] and out["path"].endswith(".png")
    assert (tmp_path / "salida").exists() and Image.open(out["path"]).size == (10, 10)
    assert not api.resumen_guardar("data:text/plain;base64,aGk=", 2026)["ok"]
    assert "wrapped" in {x["id"] for x in api.logros_vitrina() if x["desbloqueado"]}


def test_api_titulo_de_la_ventana(api):
    titulos = []

    class Ventana:
        def set_title(self, t):
            titulos.append(t)

    api.set_window_title("50 % grabando el CD 1, ListaCD")
    api._window = Ventana()
    api.set_window_title("50 % grabando el CD 1, ListaCD")
    api.set_window_title("50 % grabando el CD 1, ListaCD")  # igual: no se repite
    api.set_window_title("x" * 500)
    assert titulos[0] == "50 % grabando el CD 1, ListaCD" and len(titulos) == 2 and len(titulos[1]) <= 120


# ------------------------------------------------------- preparar más tarde
def test_programar_calcula_la_hora_siguiente():
    from listacd import bandeja

    ahora = datetime(2026, 12, 24, 22, 0)
    assert bandeja.proxima("02:30", ahora) == datetime(2026, 12, 25, 2, 30)
    assert bandeja.proxima("23:15", ahora) == datetime(2026, 12, 24, 23, 15)
    assert bandeja.proxima("22:00", ahora) == datetime(2026, 12, 25, 22, 0)
    for mal in ("", "25:00", "aa", "7"):
        assert bandeja.proxima(mal, ahora) is None


def test_programar_empieza_solo(api, monkeypatch):
    from listacd import spotify, webapp

    api._col = spotify.Collection(name="L", kind="playlist", tracks=[_t("A", "X")])
    llamadas = []
    monkeypatch.setattr(webapp.Api, "start", lambda self, ex, order=None, fijas=None: llamadas.append(ex) or True)
    r = api.programar("03:00", [2])
    assert r["ok"] and r["hora"] == "03:00" and r["cuando"]
    assert api.programa_info()["activo"]
    api._programa_disparar()
    assert llamadas == [[2]]
    ev = [e for e in api.poll() if e["type"] == "programa"]
    assert ev and ev[-1]["estado"] == "empezado"
    assert not api.programa_info()["activo"]


def test_programar_conserva_orden_y_fijas(api, monkeypatch):
    """«Preparar más tarde» respeta el orden y las canciones fijas de las listas inteligentes."""
    from listacd import spotify, webapp

    api._col = spotify.Collection(name="L", kind="playlist", tracks=[_t("A", "X"), _t("B", "Y")])
    llamadas = []
    monkeypatch.setattr(webapp.Api, "start", lambda self, ex, order=None, fijas=None: llamadas.append((ex, order, fijas)) or True)
    assert api.programar("03:00", [], [2, 1], {"1": 2})["ok"]
    api._programa_disparar()
    assert llamadas == [([], [2, 1], {"1": 2})]


def test_programar_se_anula_y_no_sin_lista(api):
    from listacd import spotify

    assert not api.programar("03:00", [])["ok"]  # sin lista
    api._col = spotify.Collection(name="L", kind="playlist", tracks=[_t("A", "X")])
    assert not api.programar("99:00", [])["ok"]
    assert api.programar("03:00", [])["ok"]
    assert api.programa_cancelar()["ok"] and not api.programa_info()["activo"]


def test_cerrar_ofrece_segundo_plano_si_hay_trabajo(api, monkeypatch):
    from listacd import bandeja

    monkeypatch.setattr(bandeja, "disponible", lambda: True)
    preguntas = []

    class Ventana:
        def create_confirmation_dialog(self, *a):
            preguntas.append(a)
            return True

    api._window = Ventana()
    assert api._on_closing() is True  # sin trabajo: se cierra sin preguntar
    api._busy = True
    assert api._on_closing() is False  # pregunta la página (3 opciones)
    assert [e for e in api.poll() if e["type"] == "cerrar"]
    assert not preguntas
    api.extras_guardar({"bandeja": False})
    assert api._on_closing() is True and preguntas  # como antes: diálogo de Windows


def test_bandeja_sin_pystray_no_rompe(monkeypatch):
    from listacd import bandeja

    monkeypatch.setattr(bandeja, "_pystray", lambda: None)
    assert bandeja.disponible() is False
    b = bandeja.Bandeja(lambda: None, lambda: None)
    assert b.mostrar() is False
    b.avisar("t", "m")
    b.tooltip("x")
    b.quitar()


def test_mantener_despierto_no_rompe_fuera_de_windows():
    from listacd import bandeja

    d = bandeja.Despierto()
    d.activar(True)
    d.activar(False)
