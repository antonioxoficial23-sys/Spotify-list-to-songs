"""Ronda 2 (agente H): discos grabados fijos, falsos bloqueos, espera coherente, búsquedas en turnos,
historial agrupado, yt-dlp que se actualiza solo y «ocupado» en todas las acciones."""

import hashlib
import io
import json
import threading
import time
import zipfile
from pathlib import Path

import pytest

from listacd import cd, core, downloader, history
from listacd.matcher import Match
from tests.test_basic import _fake_original, config_tmp, fake_env  # noqa: F401  (fixtures)


@pytest.fixture(autouse=True)
def sin_pausa(monkeypatch):
    monkeypatch.setattr(core, "RETRY_PAUSE", 0)


def _esperar(api, kind, timeout=10):
    fin = time.time() + timeout
    while time.time() < fin:
        for e in api.poll():
            if e["type"] == kind:
                return e
        time.sleep(0.02)
    raise AssertionError(f"no llegó {kind}")


def _api(fake_env, monkeypatch):
    from listacd import webapp
    col, s, _ = fake_env
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    monkeypatch.setattr(type(s), "save", lambda self: None)
    return webapp.Api()


def _todas(FakeMatcher):
    class Todas(FakeMatcher):
        def find(self, t):
            return Match(f"vid{t.spotify_id}", t.title, t.artists, 2, 1.0)
    return Todas


# ------------------------------------------------------------- #1 discos grabados fijos
def test_reintentar_no_toca_un_cd_grabado(fake_env):
    col, s, FakeMatcher = fake_env
    res = core.run_job(col, s, matcher=FakeMatcher())
    d1 = res.discs[0]
    assert [it.index for it in d1.items] == [1, 2] and len(res.failed) == 1
    antes = {p.name: p.stat().st_mtime_ns for p in d1.folder.iterdir()}
    res2 = core.run_job(col, s, matcher=_todas(FakeMatcher)(), include={3}, frozen=[d1])
    assert [(d.number, [it.index for it in d.items]) for d in res2.discs] == [(1, [1, 2]), (2, [3])]
    assert {p.name: p.stat().st_mtime_ns for p in (res.folder / "Disco 1").iterdir()} == antes
    manifest = json.loads((res.folder / core.MANIFEST).read_text(encoding="utf-8"))
    assert any(v.startswith("Disco 1/") for v in manifest.values())
    assert any(v.startswith("Disco 2/") for v in manifest.values())


def test_numeros_de_disco_libres():
    assert core.numeros_libres({1}, 2) == [2, 3]
    assert core.numeros_libres({2}, 3) == [1, 3, 4]
    assert core.numeros_libres(set(), 1) == [1]


def test_api_start_congela_los_grabados(fake_env, monkeypatch):
    col, s, FakeMatcher = fake_env
    api = _api(fake_env, monkeypatch)
    monkeypatch.setattr(core, "Matcher", FakeMatcher)
    api._col = col
    assert api.start([])
    _esperar(api, "job_done")
    api._burned.add(1)
    monkeypatch.setattr(core, "Matcher", _todas(FakeMatcher))
    assert api.start([], burned=[1])
    ev = _esperar(api, "job_done")
    assert [(d["number"], d["items"], d["burned"]) for d in ev["discs"]] == [(1, [1, 2], True), (2, [3], False)]
    assert api._burned == {1} and "CD 1" in ev["aviso"] and "CD 2" in ev["aviso"]
    assert api.start([])  # sin pedir que se conserven (la lista cambió): se rehace todo
    ev = _esperar(api, "job_done")
    assert [d["burned"] for d in ev["discs"]] == [False] and api._burned == set()


def test_cambiar_el_tipo_olvida_lo_grabado(fake_env, monkeypatch):
    api = _api(fake_env, monkeypatch)
    api._burned = {1, 2}
    assert api.set_options("mp3", True) and api._burned == set()


# ------------------------------------------------------------- #3 edad / privado ≠ bloqueo
EDAD = "ERROR: [youtube] abc: Sign in to confirm your age. This video may be inappropriate for some users."
PRIVADO = "ERROR: [youtube] abc: Private video. Sign in if you've been granted access to this video"
NO_DISP = "ERROR: [youtube] abc: Video unavailable. This video is not available"
ROBOT = "ERROR: [youtube] abc: Sign in to confirm you’re not a bot. Use --cookies-from-browser"


@pytest.mark.parametrize("texto", [EDAD, PRIVADO, NO_DISP])
def test_edad_privado_no_disponible_no_son_bloqueo(texto):
    assert not downloader.es_bloqueo(texto)


def test_explicaciones_y_motivos():
    assert downloader.es_bloqueo(ROBOT) and downloader.es_bloqueo("HTTP Error 403: Forbidden")
    assert "edad" in downloader.explain_download_error(EDAD) and "robot" not in downloader.explain_download_error(EDAD)
    assert "privado" in downloader.explain_download_error(PRIVADO)
    assert "no está disponible" in downloader.explain_download_error(NO_DISP)
    assert "robot" in downloader.explain_download_error(ROBOT)
    assert downloader.motivo_bloqueo("HTTP Error 429: Too Many Requests") == "rate"
    assert downloader.motivo_bloqueo("HTTP Error 403: Forbidden") == "forbidden"
    assert downloader.motivo_bloqueo(ROBOT) == "bot"


class _YDL:
    llamadas, error = [], ""

    def __init__(self, opts): self.opts = opts
    def __enter__(self): return self
    def __exit__(self, *a): return False

    def extract_info(self, url, download):
        import yt_dlp
        _YDL.llamadas.append(1)
        raise yt_dlp.utils.DownloadError(_YDL.error)


@pytest.mark.parametrize("error,maximo", [("HTTP Error 403: Forbidden", 3), (ROBOT, 3), (EDAD, 1)])
def test_bloqueo_general_no_recorre_todos_los_clientes(tmp_path, monkeypatch, error, maximo):
    import yt_dlp
    _YDL.llamadas, _YDL.error = [], error
    monkeypatch.setattr(yt_dlp, "YoutubeDL", _YDL)
    with pytest.raises(downloader.DownloadFailed):
        downloader.download_original(Match("abc", "T", ["A"], 1, 1), tmp_path)
    assert len(_YDL.llamadas) <= maximo


# ------------------------------------------------------------- #4 y #5 espera coherente
def test_espera_lleva_motivo_y_filas_esperando(fake_env, monkeypatch):
    col, s, FakeMatcher = fake_env
    monkeypatch.setattr(core, "BLOCK_WAITS", [0.3, 0.3, 0.3])
    eventos, veces, lock = [], [0], threading.Lock()

    def frena_una_vez(m, cache, cookies):
        with lock:
            veces[0] += 1
            primera = veces[0] == 1
        if primera:
            raise downloader.DownloadFailed("frenado", detail="HTTP Error 429: Too Many Requests", bloqueo=True)
        return _fake_original(cache, m.video_id, 440)
    monkeypatch.setattr(core, "download_original", frena_una_vez)
    core.run_job(col, s, eventos.append, matcher=FakeMatcher(), include={1, 2})
    waits = [e for e in eventos if e.kind == "wait" and e.seconds]
    assert waits and waits[0].motivo == "rate" and "Reintentar" not in waits[0].text
    k = max(n for n, e in enumerate(eventos) if e.kind == "track" and e.status == core.WAITING)
    assert any(e.kind == "track" and e.status == core.DOWNLOADING for e in eventos[k:])


def test_segundo_intento_avisa_con_cuenta_atras(fake_env, monkeypatch):
    col, s, FakeMatcher = fake_env
    monkeypatch.setattr(core, "RETRY_PAUSE", 0.05)
    eventos, intentos = [], {}

    def a_veces(m, cache, cookies):
        intentos[m.video_id] = intentos.get(m.video_id, 0) + 1
        if m.video_id == "vida2" and intentos[m.video_id] <= 4:
            raise downloader.DownloadFailed("frenado", detail="HTTP Error 403", bloqueo=True)
        return _fake_original(cache, m.video_id, 440)
    monkeypatch.setattr(core, "download_original", a_veces)
    core.run_job(col, s, eventos.append, matcher=FakeMatcher(), include={1, 2})
    assert [e.seconds for e in eventos if e.kind == "wait" and e.motivo == "retry"] == [0.05]


# ------------------------------------------------------------- #6 búsquedas en turnos
def test_busquedas_en_turnos(fake_env):
    import listacd.spotify as sp
    col, s, FakeMatcher = fake_env
    s.workers = 8
    activos, maximo, lock = [0], [0], threading.Lock()

    class Lento(FakeMatcher):
        def find(self, t):
            with lock:
                activos[0] += 1
                maximo[0] = max(maximo[0], activos[0])
            time.sleep(0.05)
            with lock:
                activos[0] -= 1
            return super().find(t)
    col.tracks = [sp.Track(title=f"T{n}", artists=["A"], duration_ms=2000, spotify_id=f"x{n}") for n in range(8)]
    core.run_job(col, s, matcher=Lento())
    assert maximo[0] <= core.SEARCH_SLOTS


def test_conversiones_a_la_vez_es_el_ajuste():
    from listacd.config import Settings
    assert core.conversiones(Settings(workers=3)) == 3 and core.conversiones(Settings(workers=0)) == 1


# ------------------------------------------------------------- #10 historial agrupado
def test_historial_agrupa_discos_y_cuenta_copias(fake_env, monkeypatch, config_tmp):
    col, _, _ = fake_env
    api = _api(fake_env, monkeypatch)
    history.record("Verano", "audio", 1, col.tracks[:2], [200.0, 180.0], trabajo="t1")
    history.record("Verano", "audio", 2, col.tracks[2:], [120.0], trabajo="t1")
    history.record("Verano", "audio", 1, col.tracks[:2], [200.0, 180.0], trabajo="t1")  # otra copia
    history.record("Coche", "mp3", 1, col.tracks, [60.0, 60.0, 60.0], trabajo="t2")
    assert len(history.load()) == 3
    lista = api.history_list()
    assert [e["name"] for e in lista] == ["Coche", "Verano"]
    v = lista[1]
    assert (v["discos"], v["tracks"], v["copias"], v["seconds"]) == (2, 3, 2, 500) and isinstance(v["id"], str)
    assert api.history_open(v["id"])["ok"]
    assert len(_esperar(api, "loaded")["collection"]["tracks"]) == 3


def test_historial_abre_el_correcto_aunque_se_recorte(fake_env, monkeypatch, config_tmp):
    col, _, _ = fake_env
    api = _api(fake_env, monkeypatch)
    monkeypatch.setattr(history, "MAX_ENTRIES", 3)
    for n in range(3):
        history.record(f"Lista {n}", "audio", 1, col.tracks[n:n + 1], [100.0], trabajo=f"t{n}")
    ident = next(e["id"] for e in api.history_list() if e["name"] == "Lista 1")
    history.record("Lista 3", "audio", 1, col.tracks[:1], [101.0], trabajo="t3")
    assert api.history_open(ident)["ok"]
    assert _esperar(api, "loaded")["collection"]["name"] == "Lista 1"
    assert not api.history_open("no-existe")["ok"]


def test_historial_antiguo_sin_id(fake_env, monkeypatch, config_tmp):
    api = _api(fake_env, monkeypatch)
    viejas = [{"fecha": "2026-01-01T10:00:00", "name": "Viejo", "mode": "audio", "seconds": [100.0],
               "tracks": [{"title": "A", "artists": ["x"], "duration_ms": 100000}]},
              {"fecha": "2026-01-01T10:20:00", "name": "Viejo (Disco 2)", "mode": "audio", "seconds": [90.0],
               "tracks": [{"title": "B", "artists": ["y"], "duration_ms": 90000}]}]
    (config_tmp / "discos_grabados.json").write_text(json.dumps(viejas), encoding="utf-8")
    lista = api.history_list()
    assert len(lista) == 1 and lista[0]["name"] == "Viejo" and lista[0]["discos"] == 2
    assert api.history_open(lista[0]["id"])["ok"]
    assert [t["title"] for t in _esperar(api, "loaded")["collection"]["tracks"]] == ["A", "B"]


# ------------------------------------------------------------- menores: ocupado
def test_ajustes_y_sesion_respetan_ocupado(fake_env, monkeypatch):
    _, s, _ = fake_env
    api = _api(fake_env, monkeypatch)
    api._busy = True
    assert api.save_settings({"outputDir": "/otra"})["ok"] is False and s.output_dir != "/otra"
    assert api.use_browser("firefox")["ok"] is False and s.cookies_browser == ""


def test_load_marca_ocupado(fake_env, monkeypatch):
    from listacd import webapp
    col, _, _ = fake_env
    api = _api(fake_env, monkeypatch)
    puerta = threading.Event()
    monkeypatch.setattr(webapp.spotify, "fetch", lambda url, a, b, progress=None: (puerta.wait(5), col)[1])
    url = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"
    assert api.load(url)["ok"]
    assert api._busy and not api.start([]) and not api.load(url)["ok"]
    puerta.set()
    _esperar(api, "loaded")
    for _ in range(100):
        if not api._busy:
            break
        time.sleep(0.01)
    assert not api._busy
    assert api.load("no es un enlace")["ok"] is False and not api._busy


def test_sin_imgburn_en_los_mensajes():
    raiz = Path(__file__).resolve().parent.parent / "listacd"
    for f in ("webapp.py", "gui.py"):
        assert "ImgBurn" not in (raiz / f).read_text(encoding="utf-8"), f


# ------------------------------------------------------------- #15 yt-dlp actualizable
def _wheel(version):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("yt_dlp/__init__.py", "class YoutubeDL:\n    pass\n")  # la prueba de arranque lo exige
        z.writestr("yt_dlp/version.py", f"__version__ = '{version}'\n")
    return buf.getvalue()


class _Resp:
    def __init__(self, data=None, content=b""):
        self._data, self.content = data, content
    def json(self): return self._data
    def raise_for_status(self): pass


def _pypi(version, wheel, sha=None):
    return {"info": {"version": version}, "urls": [
        {"packagetype": "sdist", "filename": f"yt_dlp-{version}.tar.gz", "url": "https://x/s", "digests": {"sha256": "0"}},
        {"packagetype": "bdist_wheel", "filename": f"yt_dlp-{version}-py3-none-any.whl",
         "url": "https://files.pythonhosted.org/w.whl", "digests": {"sha256": sha or hashlib.sha256(wheel).hexdigest()}}]}


def _red(monkeypatch, actualizar, wheel, sha=None):
    pedidas = []

    def get(url, timeout=None, **kw):
        pedidas.append(url)
        return _Resp(_pypi("2099.1.2", wheel, sha)) if url == actualizar.PYPI_JSON else _Resp(content=wheel)
    monkeypatch.setattr(actualizar.requests, "get", get)
    return pedidas


def test_actualizar_descarga_verifica_y_se_usa_al_arrancar(tmp_path, monkeypatch):
    import sys
    from listacd import actualizar
    pedidas = _red(monkeypatch, actualizar, _wheel("2099.1.2"))
    r = actualizar.comprobar(carpeta=tmp_path, actual="2025.11.12")
    assert r["ok"] and r["nueva"] and r["version"] == "2099.1.2"
    assert pedidas[0] == "https://pypi.org/pypi/yt-dlp/json"
    monkeypatch.setattr(sys, "path", list(sys.path))
    ruta = actualizar.preparar(carpeta=tmp_path, forzar=True)
    assert ruta and sys.path[0] == str(ruta) and (ruta / "yt_dlp" / "version.py").is_file()
    pedidas.clear()
    assert not actualizar.comprobar(carpeta=tmp_path, actual="2099.1.2")["nueva"] and len(pedidas) == 1


def test_actualizar_rechaza_un_wheel_alterado(tmp_path, monkeypatch):
    from listacd import actualizar
    _red(monkeypatch, actualizar, _wheel("2099.1.2"), sha="f" * 64)
    assert not actualizar.comprobar(carpeta=tmp_path, actual="2025.11.12")["ok"]
    assert actualizar.preparar(carpeta=tmp_path, forzar=True) is None


def test_actualizar_sin_red_no_rompe(tmp_path, monkeypatch):
    from listacd import actualizar
    monkeypatch.setattr(actualizar.requests, "get", lambda *a, **k: (_ for _ in ()).throw(OSError("sin red")))
    assert actualizar.comprobar(carpeta=tmp_path, actual="2025.11.12")["ok"] is False


def test_actualizar_solo_en_el_exe_de_windows(monkeypatch):
    import sys
    from listacd import actualizar
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert not actualizar.activo()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    assert actualizar.activo()


def test_actualizar_se_ignora_tras_cambiar_de_version_de_listacd(tmp_path, monkeypatch):
    from listacd import actualizar
    (tmp_path / "2099.1.2" / "yt_dlp").mkdir(parents=True)
    (tmp_path / "2099.1.2" / "yt_dlp" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "actual.json").write_text(json.dumps({"version": "2099.1.2", "ruta": "2099.1.2", "app": "0.0.1"}))
    assert actualizar.preparar(carpeta=tmp_path, forzar=True) is None


def test_comparar_versiones():
    from listacd import actualizar
    assert actualizar.mas_nueva("2025.12.8", "2025.11.12") and actualizar.mas_nueva("2025.11.12.1", "2025.11.12")
    assert not actualizar.mas_nueva("2025.11.12", "2025.11.12") and not actualizar.mas_nueva("raro", "2025.11.12")


def test_selftest_y_ajustes_muestran_yt_dlp(tmp_path, fake_env, monkeypatch):
    from listacd import cli
    out = tmp_path / "s.txt"
    cli.selftest(str(out))
    linea = next(l for l in out.read_text(encoding="utf-8").splitlines() if "yt-dlp:" in l)
    assert "[OK]" in linea and ("incluido" in linea or "actualizado" in linea)
    assert "yt-dlp" in _api(fake_env, monkeypatch).init()["ytdlp"]
