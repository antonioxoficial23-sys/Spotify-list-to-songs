"""Ronda 3 (agente I): CD fijos + pasadas a mano, yt-dlp actualizado con red de seguridad, «Preparar más
tarde» atado a su lista, IA sin dobles cobros, ganancia de álbum en reintentos y detalles menores."""

import pytest

from listacd import core
from listacd.matcher import Match
from tests.test_basic import _fake_original, config_tmp, fake_env  # noqa: F401  (fixtures)


@pytest.fixture(autouse=True)
def sin_pausa(monkeypatch):
    monkeypatch.setattr(core, "RETRY_PAUSE", 0)


def _todas(FakeMatcher):
    class Todas(FakeMatcher):
        def find(self, t):
            return Match(f"vid{t.spotify_id}", t.title, t.artists, 2, 1.0)
    return Todas


# ------------------------------------------------------------- 1. fijas + discos grabados
def test_fijas_al_plan_traduce_numeros_y_quita_los_grabados():
    assert core.fijas_al_plan({5: 2, 6: 3}, {1}) == {5: 1, 6: 2}
    assert core.fijas_al_plan({5: 1, 6: 2}, {1}) == {6: 1}  # el CD 1 está grabado: no se puede meter nada
    assert core.fijas_al_plan({5: 3}, {2}) == {5: 2}
    assert core.fijas_al_plan({5: 2}, set()) == {5: 2}
    assert core.fijas_al_plan(None, {1}) == {}


def test_pasar_al_cd_2_con_el_cd_1_grabado(fake_env):
    col, s, FakeMatcher = fake_env
    res = core.run_job(col, s, matcher=FakeMatcher(), include={1})
    d1 = res.discs[0]
    assert d1.number == 1 and [it.index for it in d1.items] == [1]
    res2 = core.run_job(col, s, matcher=_todas(FakeMatcher)(), include={2, 3}, fijas={3: 2}, frozen=[d1])
    donde = {it.index: d.number for d in res2.discs for it in d.items}
    assert donde == {1: 1, 2: 2, 3: 2}


# ------------------------------------------------------------- 2. yt-dlp actualizado con red de seguridad
import hashlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import zipfile  # noqa: E402


def _whl(archivos: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, c in archivos.items():
            z.writestr(n, c)
    return buf.getvalue()


def _ytdlp(version, init="class YoutubeDL:\n    pass\n"):
    return _whl({"yt_dlp/__init__.py": init, "yt_dlp/version.py": f"__version__ = '{version}'\n"})


class _R:
    def __init__(self, data=None, content=b"", status=200):
        self._d, self.content, self.status_code = data, content, status

    def json(self):
        return self._d

    def raise_for_status(self):
        if self.status_code >= 400:
            raise OSError(f"HTTP {self.status_code}")


def _pypi_json(nombre, version, wheel, requires=None, solo_binarios=False):
    fn = f"{nombre.replace('-', '_')}-{version}-" + ("cp312-cp312-win_amd64.whl" if solo_binarios else "py3-none-any.whl")
    return {"info": {"version": version, "requires_dist": requires},
            "urls": [{"packagetype": "bdist_wheel", "filename": fn, "url": f"https://files/{fn}",
                      "digests": {"sha256": hashlib.sha256(wheel).hexdigest()}}]}


def _red(monkeypatch, actualizar, paginas: dict[str, dict], wheels: dict[str, bytes]):
    pedidas = []

    def get(url, timeout=None, **kw):
        pedidas.append(url)
        if url in paginas:
            return _R(paginas[url])
        for fn, w in wheels.items():
            if url.endswith(fn):
                return _R(content=w)
        return _R(status=404)
    monkeypatch.setattr(actualizar.requests, "get", get)
    return pedidas


@pytest.fixture
def act(monkeypatch):
    from listacd import actualizar
    monkeypatch.setitem(actualizar._cargada, "origen", "incluido")
    monkeypatch.setattr(actualizar, "_estado", {"texto": ""})
    yield actualizar
    for m in [m for m in sys.modules if m == "yt_dlp_falso" or m.startswith("yt_dlp_ejs_falso")]:
        sys.modules.pop(m)


def test_instala_tambien_las_dependencias_puras_que_pide(tmp_path, monkeypatch, act):
    ejs = _whl({"yt_dlp_ejs_falso/__init__.py": "__version__ = '9.9.9'\n"})
    yt = _ytdlp("2099.1.2")
    paginas = {act.PYPI_JSON: _pypi_json("yt-dlp", "2099.1.2", yt, [
        "yt-dlp-ejs-falso==9.9.9; extra == 'default'", "algo-raro>=1; extra == 'otra'",
        "brotlicffi; (implementation_name != 'cpython') and extra == 'default'"]),
        "https://pypi.org/pypi/yt-dlp-ejs-falso/9.9.9/json": _pypi_json("yt-dlp-ejs-falso", "9.9.9", ejs)}
    _red(monkeypatch, act, paginas, {"yt_dlp-2099.1.2-py3-none-any.whl": yt,
                                     "yt_dlp_ejs_falso-9.9.9-py3-none-any.whl": ejs})
    r = act.comprobar(carpeta=tmp_path, actual="2025.11.12")
    assert r["ok"] and r["nueva"], r
    assert (tmp_path / "2099.1.2" / "yt_dlp_ejs_falso" / "__init__.py").is_file()
    assert act.preparar(carpeta=tmp_path, forzar=True) == tmp_path / "2099.1.2"
    sys.path.remove(str(tmp_path / "2099.1.2"))


def test_no_actualiza_si_falta_algo_que_no_se_puede_anadir(tmp_path, monkeypatch, act):
    yt = _ytdlp("2099.1.2")
    nat = b"binario"
    paginas = {act.PYPI_JSON: _pypi_json("yt-dlp", "2099.1.2", yt, ["pieza-nativa-falsa>=3; extra == 'default'"]),
               "https://pypi.org/pypi/pieza-nativa-falsa/json": _pypi_json("pieza-nativa-falsa", "3.0", nat,
                                                                          solo_binarios=True)}
    _red(monkeypatch, act, paginas, {"yt_dlp-2099.1.2-py3-none-any.whl": yt})
    r = act.comprobar(carpeta=tmp_path, actual="2025.11.12")
    assert not r["nueva"] and "(" not in r["message"] and "ListaCD" in r["message"]
    assert not (tmp_path / "actual.json").exists() and not (tmp_path / "2099.1.2").exists()


def test_prueba_de_arranque_en_otro_proceso_antes_de_activarla(tmp_path, monkeypatch, act):
    roto = _ytdlp("2099.1.2", init="raise ImportError('falta yt_dlp_ejs')\n")
    paginas = {act.PYPI_JSON: _pypi_json("yt-dlp", "2099.1.2", roto, [])}
    pedidas = _red(monkeypatch, act, paginas, {"yt_dlp-2099.1.2-py3-none-any.whl": roto})
    r = act.comprobar(carpeta=tmp_path, actual="2025.11.12")
    assert not r["nueva"] and "(" not in r["message"] and "no arranca" in r["message"]
    assert not (tmp_path / "actual.json").exists()
    # apuntada como mala: no se vuelve a descargar
    n = len(pedidas)
    r2 = act.comprobar(carpeta=tmp_path, actual="2025.11.12")
    assert not r2["nueva"] and len(pedidas) == n + 1  # solo la consulta a PyPI


def test_prueba_de_arranque_real_acepta_una_buena(tmp_path, act):
    ruta = tmp_path / "v"
    with zipfile.ZipFile(io.BytesIO(_ytdlp("2099.1.2"))) as z:
        z.extractall(ruta)
    assert act.probar_en_otro_proceso(ruta, "2099.1.2")
    assert not act.probar_en_otro_proceso(ruta, "2000.1.1")  # no es la versión esperada


def _instalada(tmp_path, act, version="2099.1.2", init="class YoutubeDL:\n    pass\n"):
    from listacd import __version__
    ruta = tmp_path / version
    with zipfile.ZipFile(io.BytesIO(_ytdlp(version, init))) as z:
        z.extractall(ruta)
    (tmp_path / "actual.json").write_text(json.dumps({"version": version, "ruta": version, "app": __version__}))
    return ruta


def test_vuelve_a_la_incluida_tras_fallar_las_primeras_descargas(tmp_path, monkeypatch, act):
    _instalada(tmp_path, act)
    monkeypatch.setattr(act, "carpeta_por_defecto", lambda: tmp_path)
    monkeypatch.setitem(act._cargada, "origen", "actualizado")
    monkeypatch.setitem(act._cargada, "version", "2099.1.2")
    for _ in range(act.FALLOS_PARA_VOLVER):
        act.anotar_descarga(False)
    assert "2099.1.2" in act.malas(tmp_path)
    assert "incluida" in act._estado["texto"]
    assert act.preparar(carpeta=tmp_path, forzar=True) is None


def test_un_acierto_la_da_por_buena(tmp_path, monkeypatch, act):
    _instalada(tmp_path, act)
    monkeypatch.setattr(act, "carpeta_por_defecto", lambda: tmp_path)
    monkeypatch.setitem(act._cargada, "origen", "actualizado")
    monkeypatch.setitem(act._cargada, "version", "2099.1.2")
    act.anotar_descarga(True)
    for _ in range(act.FALLOS_PARA_VOLVER + 2):
        act.anotar_descarga(False)
    assert act.malas(tmp_path) == []


def test_con_la_incluida_no_se_apunta_nada(tmp_path, monkeypatch, act):
    monkeypatch.setattr(act, "carpeta_por_defecto", lambda: tmp_path)
    for _ in range(10):
        act.anotar_descarga(False)
    assert act.malas(tmp_path) == []


def test_mensaje_sin_red_en_espanol(tmp_path, monkeypatch, act):
    monkeypatch.setattr(act.requests, "get", lambda *a, **k: (_ for _ in ()).throw(OSError("Connection refused")))
    r = act.comprobar(carpeta=tmp_path, actual="2025.11.12")
    assert not r["ok"] and "Connection" not in r["message"] and "(" not in r["message"]


def test_descarga_fallida_se_anota(monkeypatch, tmp_path):
    from listacd import actualizar, downloader
    anotadas = []
    monkeypatch.setattr(actualizar, "anotar_descarga", anotadas.append)

    class Roto:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, *a, **k):
            raise RuntimeError("Unable to extract player response")
    import yt_dlp
    monkeypatch.setattr(yt_dlp, "YoutubeDL", Roto)
    m = Match("abcdefghijk", "t", ["a"], 1, 1.0)
    with pytest.raises(downloader.DownloadFailed):
        downloader.download_original(m, tmp_path)
    assert anotadas == [False]


# ------------------------------------------------------------- 3. «Preparar más tarde» atado a su lista
from tests.test_extras import api, datos, _t  # noqa: E402,F401  (fixtures)


def test_programa_no_se_dispara_sobre_otra_lista(api, monkeypatch):
    from listacd import spotify, webapp
    api._col = spotify.Collection(name="L", kind="playlist", tracks=[_t("A", "X")])
    llamadas = []
    monkeypatch.setattr(webapp.Api, "start", lambda self, ex, order=None, fijas=None: llamadas.append(ex) or True)
    assert api.programar("03:00", [1])["ok"]
    api._col = spotify.Collection(name="Otra", kind="playlist", tracks=[_t("B", "Y")])  # cambiada sin avisar
    api._programa_disparar()
    assert llamadas == []
    ev = [e for e in api.poll() if e["type"] == "programa"]
    assert ev and ev[-1]["estado"] == "anulado"


def test_cargar_otra_cosa_anula_lo_programado(api, monkeypatch):
    from listacd import history, spotify, webapp
    api._col = spotify.Collection(name="L", kind="playlist", tracks=[_t("A", "X")])
    monkeypatch.setattr(webapp.Api, "start", lambda self, *a, **k: True)
    assert api.programar("03:00", [])["ok"]
    monkeypatch.setattr(history, "grupo", lambda i: {"name": "Viejo", "mode": "audio", "discos": {
        1: {"tracks": [{"title": "Z", "artists": ["W"], "duration_ms": 1000}]}}})
    assert api.history_open("x")["ok"]
    assert not api.programa_info()["activo"]


# ------------------------------------------------------------- 4. portada con IA: un solo cobro a la vez
def test_cover_ai_con_cerrojo(api, monkeypatch):
    import threading
    import types
    from listacd import ia
    api._cover = types.SimpleNamespace(oficial=False, title="Mi mezcla")
    api._settings.ia_key = "k"
    fin = threading.Event()
    llamadas = []
    monkeypatch.setattr(ia, "generar", lambda *a: llamadas.append(a) or fin.wait(5) or (_ for _ in ()).throw(ia.ErrorIA("x")))
    monkeypatch.setattr(type(api), "cover_info", lambda self: {"title": "Mi mezcla"})
    barrera = threading.Barrier(8)
    res = []

    def pulsar():
        barrera.wait()
        res.append(api.cover_ai()["ok"])
    hilos = [threading.Thread(target=pulsar) for _ in range(8)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert res.count(True) == 1
    fin.set()
    assert isinstance(api._ia_lock, type(threading.Lock()))


# ------------------------------------------------------------- 5. «Respetar el álbum» en reintentos
def _album(fake_env, monkeypatch):
    from pathlib import Path
    from listacd import downloader
    col, s, FakeMatcher = fake_env
    for t in col.tracks:
        t.album = "Álbum"
    s.normalize, s.respetar_album, s.quitar_intros, s.sin_silencios = True, True, False, False
    vol = {"vida1": (-20.0, -10.0), "vida2": (-10.0, -4.0), "vida3": (-14.0, -8.0)}
    monkeypatch.setattr(core, "measure_loudness", lambda p: vol[Path(p).stem])
    ganancias, bajadas = {}, []
    real = downloader.to_cd_wav
    monkeypatch.setattr(core, "to_cd_wav", lambda src, dst, gain=0.0, **k: ganancias.__setitem__(Path(src).stem, gain)
                        or real(src, dst, gain, **k))
    real_dl = core.download_original
    monkeypatch.setattr(core, "download_original", lambda m, c, k: bajadas.append(m.video_id) or real_dl(m, c, k))
    return col, s, FakeMatcher, ganancias, bajadas


def test_cancion_recuperada_lleva_la_ganancia_del_album_grabado(fake_env, monkeypatch):
    col, s, FakeMatcher, ganancias, _ = _album(fake_env, monkeypatch)
    res = core.run_job(col, s, matcher=FakeMatcher())
    g = ganancias["vida1"]
    assert ganancias["vida2"] == g and len(res.failed) == 1
    ganancias.clear()
    core.run_job(col, s, matcher=_todas(FakeMatcher)(), include={3}, frozen=[res.discs[0]])
    assert ganancias == {"vida3": g}


def test_canciones_del_album_se_reutilizan_sin_descargar(fake_env, monkeypatch):
    col, s, FakeMatcher, ganancias, bajadas = _album(fake_env, monkeypatch)
    core.run_job(col, s, matcher=_todas(FakeMatcher)())
    assert len(ganancias) == 3 and len(set(ganancias.values())) == 1
    ganancias.clear()
    bajadas.clear()
    res = core.run_job(col, s, matcher=_todas(FakeMatcher)())
    assert ganancias == {} and bajadas == [] and len(res.discs[0].items) == 3


# ------------------------------------------------------------- 6. etiquetas de papel y radios de ranura
def test_aviso_de_ranura_en_la_hoja_de_etiquetas():
    from listacd import etiqueta
    assert "ranura" in etiqueta.AVISO_RANURA and "rotulador" in etiqueta.AVISO_RANURA
    assert etiqueta.AVISO_RANURA in etiqueta.pie(guia=False)
    assert etiqueta.AVISO_RANURA not in etiqueta.pie(guia=True)
    hoja = etiqueta.hoja([etiqueta.guia_rotulador("T", [("a", 60.0)])])
    assert hoja.size == etiqueta.A4_PX


# ------------------------------------------------------------- menores
def test_viaje_entiende_media_hora_y_parecidas():
    from listacd import listas
    assert listas.parse_duracion("media hora") == 1800
    assert listas.parse_duracion("Media hora") == 1800
    assert listas.parse_duracion("hora y media") == 5400
    assert listas.parse_duracion("una hora y media") == 5400
    assert listas.parse_duracion("una hora") == 3600
    assert listas.parse_duracion("1 hora y cuarto") == 4500
    assert listas.parse_duracion("2 horas y media") == 9000  # lo de antes sigue igual
    assert listas.parse_duracion("3 h 40") == 13200


def test_viaje_prioriza_por_la_lista_y_cuenta_cd_con_el_orden_activo():
    from listacd import cd, listas
    # 10 canciones de 10 min; el orden activo (p. ej. «Para conducir») va al revés
    pistas = [listas.Pista(i, f"Art{i}", 600) for i in range(10, 0, -1)]
    r = listas.elegir_viaje(pistas, 3600, "audio")
    assert sorted(r["incluidas"]) == [1, 2, 3, 4, 5]  # «las primeras de tu lista», no las primeras del orden activo
    assert r["incluidas"] == [5, 4, 3, 2, 1]  # en el orden en que irán
    assert r["discos"] == len(cd.estimate([(i, 600) for i in r["incluidas"]], "audio"))


def test_coleccionista_no_cuenta_dos_veces_la_misma_caratula(datos):
    from listacd import logros
    for _ in range(6):
        logros.registrar("caratula", clave="/x/Carátula.pdf")
    v = {x["id"]: x for x in logros.vitrina()}
    assert v["primera-caratula"]["desbloqueado"] and not v["coleccionista"]["desbloqueado"]
    nuevos = []
    for k in range(4):
        nuevos += logros.registrar("caratula", clave=f"/x/{k}.pdf")
    assert "coleccionista" in {n["id"] for n in nuevos}
