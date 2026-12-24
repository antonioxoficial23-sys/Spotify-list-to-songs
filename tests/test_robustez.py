"""Preparación robusta: cola de descargas educada, pausas cuando YouTube frena, archivos propios,
búsqueda sin conexión, carpetas que no se pisan, sesión del navegador, rutas largas y reparto sin restos."""

import json
import threading
import time
from pathlib import Path

import pytest

from listacd import core, downloader, spotify
from listacd.matcher import Match, Matcher, SearchFailed
from listacd.spotify import Track
from tests.test_basic import _fake_original, fake_env  # noqa: F401  (fixture)


@pytest.fixture(autouse=True)
def sin_pausa(monkeypatch):
    monkeypatch.setattr(core, "RETRY_PAUSE", 0)


def _muchas(col, n=6):
    col.tracks = [Track(title=f"Tema {k}", artists=["Grupo"], duration_ms=2000, spotify_id=f"s{k}")
                  for k in range(1, n + 1)]
    return col


# ------------------------------------------------------------- cola de descargas
def test_como_mucho_dos_descargas_a_la_vez(fake_env, monkeypatch):
    col, s, FakeMatcher = fake_env
    _muchas(col, 6)
    s.workers = 6
    a_la_vez, maximo, lock = [0], [0], threading.Lock()

    def lenta(m, cache, cookies):
        with lock:
            a_la_vez[0] += 1
            maximo[0] = max(maximo[0], a_la_vez[0])
        time.sleep(0.05)
        with lock:
            a_la_vez[0] -= 1
        return _fake_original(cache, m.video_id, 440)
    monkeypatch.setattr(core, "download_original", lenta)
    res = core.run_job(col, s, matcher=FakeMatcher())
    assert not res.failed and maximo[0] <= core.DOWNLOAD_SLOTS == 2


def test_pausa_al_azar_entre_descargas(monkeypatch):
    monkeypatch.setattr(core, "DOWNLOAD_GAP", (0.05, 0.05))
    f = core.Freno(threading.Event(), lambda e: None)
    t0 = time.monotonic()
    for _ in range(3):
        f.turno()
    assert time.monotonic() - t0 >= 0.09  # la primera sin pausa, las otras dos con 0,05 s


def test_bloqueo_para_todo_espera_y_sigue(fake_env, monkeypatch):
    """YouTube frena dos veces: se para todo, se avisa con la cuenta atrás y luego se descargan todas."""
    col, s, FakeMatcher = fake_env
    _muchas(col, 4)
    monkeypatch.setattr(core, "BLOCK_WAITS", [0.05, 0.1, 0.2])
    fallos = [0]

    def frenada(m, cache, cookies):
        if fallos[0] < 2:
            fallos[0] += 1
            raise downloader.DownloadFailed("YouTube ha frenado las descargas.", detail="HTTP Error 429", bloqueo=True)
        return _fake_original(cache, m.video_id, 440)
    monkeypatch.setattr(core, "download_original", frenada)
    events = []
    res = core.run_job(col, s, events.append, matcher=FakeMatcher())
    waits = [e.seconds for e in events if e.kind == "wait"]
    assert not res.failed and len(res.discs) == 1
    assert waits and waits[0] == 0.05 and waits[-1] == 0  # empieza la espera … y se reanuda
    assert all(w in (0, 0.05, 0.1) for w in waits)


def test_bloqueo_que_no_cesa_no_insiste_y_queda_para_el_final(fake_env, monkeypatch):
    col, s, FakeMatcher = fake_env
    _muchas(col, 4)
    monkeypatch.setattr(core, "BLOCK_WAITS", [0.01, 0.01, 0.01])
    llamadas = [0]

    def siempre(m, cache, cookies):
        llamadas[0] += 1
        raise downloader.DownloadFailed("YouTube ha frenado las descargas.", detail="HTTP Error 429", bloqueo=True)
    monkeypatch.setattr(core, "download_original", siempre)
    events = []
    res = core.run_job(col, s, events.append, matcher=FakeMatcher())
    assert res.blocked == {1, 2, 3, 4}
    # 1.ª pasada: una por espera (+1) y las demás ya no se piden; 2.º intento: igual. Nada de 4×7 clientes.
    assert llamadas[0] <= 2 * (len(core.BLOCK_WAITS) + 1) + 2
    # las esperas son de todas a la vez (no una por canción): 3 en la 1.ª pasada y 3 en el segundo intento
    assert sum(1 for e in events if e.kind == "wait" and e.seconds) == 2 * len(core.BLOCK_WAITS)


def test_cancelar_durante_la_espera(fake_env, monkeypatch):
    col, s, FakeMatcher = fake_env
    _muchas(col, 2)
    monkeypatch.setattr(core, "BLOCK_WAITS", [30, 30, 30])
    cancel = threading.Event()

    def frenada(m, cache, cookies):
        raise downloader.DownloadFailed("frenado", detail="429", bloqueo=True)
    monkeypatch.setattr(core, "download_original", frenada)

    def on(e):
        if e.kind == "wait" and e.seconds:
            cancel.set()
    t0 = time.monotonic()
    res = core.run_job(col, s, on, cancel=cancel, matcher=FakeMatcher())
    assert res.cancelled and time.monotonic() - t0 < 5


class _YDL:
    """Doble de yt_dlp.YoutubeDL configurable desde las pruebas."""
    calls: list = []
    error = None
    cookies: list = []

    def __init__(self, opts):
        self.opts = opts
        _YDL.calls.append(opts)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    @property
    def cookiejar(self):
        if isinstance(_YDL.error, Exception) and "cookie" in str(_YDL.error).lower():
            raise _YDL.error
        return _YDL.cookies

    def extract_info(self, url, download):
        if _YDL.error is not None:
            raise _YDL.error
        return {"id": "x"}


@pytest.fixture
def ydl(monkeypatch):
    import yt_dlp
    _YDL.calls, _YDL.error, _YDL.cookies = [], None, []
    monkeypatch.setattr(yt_dlp, "YoutubeDL", _YDL)
    return _YDL


def test_429_no_recorre_los_siete_clientes(ydl, tmp_path, monkeypatch):
    import yt_dlp
    monkeypatch.setattr(downloader, "YTDLP_PAUSAS", {"sleep_interval_requests": 0.75, "sleep_interval": 1.0,
                                                     "max_sleep_interval": 3.0})
    ydl.error = yt_dlp.utils.DownloadError("ERROR: unable to download video data: HTTP Error 429: Too Many Requests")
    with pytest.raises(downloader.DownloadFailed) as e:
        downloader.download_original(Match("zzz", "T", ["A"], 1, 1), tmp_path)
    assert len(ydl.calls) == 1 and e.value.bloqueo
    assert ydl.calls[0]["sleep_interval_requests"] == 0.75 and ydl.calls[0]["max_sleep_interval"] == 3.0


def test_403_si_prueba_otros_clientes(ydl, tmp_path):
    import yt_dlp
    ydl.error = yt_dlp.utils.DownloadError("ERROR: HTTP Error 403: Forbidden")
    with pytest.raises(downloader.DownloadFailed):
        downloader.download_original(Match("zzz", "T", ["A"], 1, 1), tmp_path)
    # se prueban otros clientes, pero no los 7: tres 403 seguidos es un bloqueo general
    assert len(ydl.calls) == downloader.BLOQUEOS_MAX < len(downloader.CLIENT_ATTEMPTS)


def test_original_a_medias_no_cuenta(tmp_path):
    (tmp_path / "vid.temp.m4a").write_bytes(b"x" * 10)
    (tmp_path / "vid.m4a.part").write_bytes(b"x" * 10)
    assert downloader.cached_original("vid", tmp_path) is None
    (tmp_path / "vid.webm").write_bytes(b"x" * 10)
    assert downloader.cached_original("vid", tmp_path) == tmp_path / "vid.webm"


# ------------------------------------------------------------- sesión del navegador
def test_sesion_ilegible_se_apunta_y_se_avisa(ydl, tmp_path):
    ydl.error = PermissionError("Could not copy Chrome cookie database. See https://github.com/yt-dlp/yt-dlp/issues/7271")
    with pytest.raises(downloader.DownloadFailed):
        downloader.download_original(Match("zzz", "T", ["A"], 1, 1), tmp_path, "operagx")
    assert "operagx" in downloader.SESION_ILEGIBLE
    # el segundo intento ya no lleva la sesión
    assert "cookiesfrombrowser" in ydl.calls[0] and "cookiesfrombrowser" not in ydl.calls[1]
    msg = downloader.sesion_ilegible("operagx")
    assert "Cierra Opera GX" in msg and "Firefox" in msg


def test_core_avisa_una_vez_si_no_se_puede_usar_la_sesion(fake_env, monkeypatch):
    col, s, FakeMatcher = fake_env
    s.cookies_browser = "operagx"

    def sin_sesion(m, cache, cookies):
        downloader.SESION_ILEGIBLE["operagx"] = "Could not copy Chrome cookie database"
        return _fake_original(cache, m.video_id, 440)
    monkeypatch.setattr(core, "download_original", sin_sesion)
    events = []
    res = core.run_job(col, s, events.append, matcher=FakeMatcher())
    avisos = [e for e in events if e.kind == "notice"]
    assert len(avisos) == 1 and "Cierra Opera GX" in avisos[0].text
    assert "Sesión del navegador" in (res.folder / "registro.txt").read_text(encoding="utf-8")


def test_comprobar_sesion(ydl):
    class Cookie:
        def __init__(self, domain):
            self.domain = domain
    ydl.cookies = [Cookie(".youtube.com"), Cookie(".google.com")]
    r = downloader.probar_sesion("firefox")
    assert r["ok"] and r["cookies"] == 1 and "funciona" in r["message"]
    ydl.cookies = [Cookie(".google.com")]
    r = downloader.probar_sesion("firefox")
    assert not r["ok"] and "Entra en youtube.com" in r["message"]
    ydl.error = PermissionError("Could not copy Chrome cookie database")
    r = downloader.probar_sesion("operagx")
    assert not r["ok"] and "Cierra Opera GX" in r["message"] and "operagx" in downloader.SESION_ILEGIBLE


def test_api_check_browser(ydl, monkeypatch, tmp_path):
    from listacd import webapp
    from listacd.config import Settings
    s = Settings(output_dir=str(tmp_path))
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    monkeypatch.setattr(Settings, "save", lambda self: None)
    api = webapp.Api()
    ydl.error = PermissionError("Could not copy Chrome cookie database")
    r = api.check_browser("operagx")
    assert r["ok"] is False and "Cierra Opera GX" in r["message"]
    assert api.check_browser("netscape")["ok"] is False


# ------------------------------------------------------------- búsqueda sin conexión
def _matcher(search):
    m = Matcher.__new__(Matcher)
    m._local = threading.local()

    class YT:
        pass
    m.yt = YT()
    m.yt.search = search
    return m


def test_sin_conexion_no_es_no_esta():
    def caida(*a, **k):
        raise ConnectionError("Failed to establish a new connection")
    with pytest.raises(SearchFailed) as e:
        _matcher(caida).find(Track(title="Tema", artists=["Grupo"], duration_ms=1000, isrc="ES123"))
    assert "conexión" in str(e.value) and "Failed to establish" in e.value.detail
    assert _matcher(lambda *a, **k: []).find(Track(title="Tema", artists=["Grupo"])) is None


def test_core_reintenta_las_busquedas_fallidas(fake_env, monkeypatch):
    col, s, FakeMatcher = fake_env
    vez = {}

    class Inestable(FakeMatcher):
        def find(self, t):
            vez[t.title] = vez.get(t.title, 0) + 1
            if t.title == "Canción Dos" and vez[t.title] == 1:
                raise SearchFailed("No se pudo buscar en YouTube Music: se cortó la conexión.")
            if t.title == "No Existe":
                raise SearchFailed("No se pudo buscar en YouTube Music: se cortó la conexión.")
            return super().find(t)
    events = []
    res = core.run_job(col, s, events.append, matcher=Inestable())
    assert [n for _, n, _ in res.failed] == ["Nadie - No Existe"]
    why = res.failed[0][2]
    assert "conexión" in why and "No está en YouTube Music" not in why and not res.blocked
    assert vez["Canción Dos"] == 2


# ------------------------------------------------------------- archivos propios
def test_archivo_propio_sustituye_a_youtube(fake_env, monkeypatch, tmp_path):
    col, s, FakeMatcher = fake_env
    mio = _fake_original(tmp_path, "mio", 660)
    col.tracks[2].local_path = str(mio)  # «No Existe» no está en YouTube Music, pero el usuario la tiene
    pedidas = []
    orig = core.download_original

    def espia(m, cache, cookies):
        pedidas.append(m.video_id)
        return orig(m, cache, cookies)
    monkeypatch.setattr(core, "download_original", espia)
    res = core.run_job(col, s, matcher=FakeMatcher())
    assert not res.failed and sum(len(d.items) for d in res.discs) == 3
    assert "vida3" not in pedidas and FakeMatcher.calls >= 2
    # «Reintentar» reutiliza lo convertido desde el archivo propio
    res2 = core.run_job(col, s, matcher=FakeMatcher())
    assert not res2.failed and len(res2.discs[0].items) == 3


def test_archivo_propio_se_recuerda_entre_sesiones(fake_env, tmp_path):
    col, s, FakeMatcher = fake_env
    mio = _fake_original(tmp_path, "mio", 660)
    propios = core.JsonCache(core.cache_dir() / core.PROPIOS)
    propios.put(core.track_key(col.tracks[2]), str(mio))
    res = core.run_job(col, s, matcher=FakeMatcher())
    assert not res.failed


def test_api_use_file(fake_env, monkeypatch, tmp_path):
    from listacd import webapp
    col, s, FakeMatcher = fake_env
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    monkeypatch.setattr(type(s), "save", lambda self: None)
    api = webapp.Api()
    api._col = col
    mio = _fake_original(tmp_path, "mio", 660)
    txt = tmp_path / "nota.txt"
    txt.write_text("hola")
    assert api.use_file(3, str(txt))["ok"] is False
    assert api.use_file(9, str(mio))["ok"] is False
    assert api.use_file(3, str(tmp_path / "no.mp3"))["ok"] is False
    r = api.use_file(3, str(mio))
    assert r["ok"] and r["name"] == "mio.opus" and col.tracks[2].local_path == str(mio)
    assert core.JsonCache(core.cache_dir() / core.PROPIOS).get(core.track_key(col.tracks[2])) == str(mio)
    assert api.use_file(3, "")["ok"] and col.tracks[2].local_path == ""  # quitarlo
    assert core.JsonCache(core.cache_dir() / core.PROPIOS).get(core.track_key(col.tracks[2])) is None


def test_api_choose_file_usa_el_dialogo(fake_env, monkeypatch, tmp_path):
    import sys
    import types
    from listacd import webapp
    col, s, FakeMatcher = fake_env
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    monkeypatch.setattr(type(s), "save", lambda self: None)
    mio = _fake_original(tmp_path, "mio", 660)
    fake = types.SimpleNamespace(FileDialog=types.SimpleNamespace(OPEN="open", FOLDER="folder"))
    monkeypatch.setitem(sys.modules, "webview", fake)

    class Win:
        def create_file_dialog(self, kind, **kw):
            assert kind == "open" and "file_types" in kw
            return (str(mio),)
    api = webapp.Api()
    api._col, api._window = col, Win()
    r = api.choose_file(3)
    assert r["ok"] and col.tracks[2].local_path == str(mio)


# ------------------------------------------------------------- carpetas
def test_dos_listas_con_el_mismo_nombre_no_se_pisan(fake_env):
    col, s, FakeMatcher = fake_env
    res1 = core.run_job(col, s, matcher=FakeMatcher())
    otra = spotify.Collection(name=col.name, kind="playlist", tracks=[col.tracks[0]])
    res2 = core.run_job(otra, s, matcher=FakeMatcher())
    assert res1.folder != res2.folder and res2.folder.parent.name.endswith("(2)")
    assert len(list((res1.folder / "Disco 1").glob("*.wav"))) == 2  # la primera sigue intacta
    # la misma lista vuelve a su carpeta
    assert core.run_job(col, s, matcher=FakeMatcher()).folder == res1.folder
    marca = json.loads((res1.folder.parent / core.MARCA).read_text(encoding="utf-8"))
    assert marca["id"] == col.source_id


def test_carpeta_antigua_sin_marca_se_adopta(fake_env, tmp_path):
    col, s, FakeMatcher = fake_env
    vieja = Path(s.output_dir) / downloader.safe_name(col.name, 80)
    (vieja / "CD Audio").mkdir(parents=True)
    assert core.output_folder(col, s, claim=True) == vieja / "CD Audio"


def test_lista_de_spotify_tiene_id_estable(monkeypatch):
    monkeypatch.setattr(spotify, "_fetch_embed", lambda kind, sid: spotify.Collection(name="X", kind=kind))
    a = spotify.fetch("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
    b = spotify.fetch("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
    assert a.source_id == b.source_id == "spotify:playlist:37i9dQZF1DXcBWIGoYBM5M"
    assert spotify.Collection(name="Y", kind="tracks").source_id != spotify.Collection(name="Y", kind="tracks").source_id


def test_nombres_por_defecto_con_segundos():
    import re
    from listacd.disc_reader import default_name
    assert re.search(r"\d\d\.\d\d\.\d\d$", spotify.pasted_name())
    assert re.search(r"\d\d\.\d\d\.\d\d$", default_name())


def test_anadir_canciones_conserva_la_carpeta(monkeypatch, tmp_path):
    from listacd import webapp
    from listacd.config import Settings
    s = Settings(output_dir=str(tmp_path))
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    monkeypatch.setattr(Settings, "save", lambda self: None)
    base = spotify.Collection(name="Base", kind="playlist", source_id="spotify:playlist:base",
                              tracks=[Track(title="A", artists=["X"], spotify_id="a")])
    extra = spotify.Collection(name="Otra", kind="playlist", tracks=[Track(title="B", artists=["Y"], spotify_id="b")])
    monkeypatch.setattr(webapp.spotify, "fetch", lambda *a, **k: extra)
    api = webapp.Api()
    api._col = base
    api._thread = lambda fn: fn()
    assert api.load("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", append=True)["ok"]
    assert api._col.source_id == "spotify:playlist:base" and len(api._col.tracks) == 2


# ------------------------------------------------------------- rutas largas y reparto
def test_rutas_largas_se_acortan(fake_env, tmp_path):
    col, s, FakeMatcher = fake_env
    s.output_dir = str(tmp_path / ("C" * 30))
    col.name = "Un nombre de lista larguísimo que ocupa casi ochenta caracteres para probar"
    col.tracks[0].title = "Título interminable " * 8
    res = core.run_job(col, s, matcher=FakeMatcher())
    rutas = [str(it.path) for d in res.discs for it in d.items]
    assert len(str(res.folder / "Disco 1")) > 160  # sin acortar, la canción larga pasaría de 240
    assert rutas and all(len(r) <= core.MAX_PATH for r in rutas)
    assert any("01 - Artista A - T" in r for r in rutas)


def test_fallo_al_montar_los_discos_deja_los_anteriores(fake_env, monkeypatch):
    col, s, FakeMatcher = fake_env
    res = core.run_job(col, s, matcher=FakeMatcher())
    antes = sorted(p.name for p in (res.folder / "Disco 1").iterdir())
    n = [0]
    real = core.tag_wav

    def rota(*a, **k):
        n[0] += 1
        if n[0] == 2:
            raise OSError("El antivirus tiene el archivo abierto")
        return real(*a, **k)
    monkeypatch.setattr(core, "tag_wav", rota)
    with pytest.raises(RuntimeError) as e:
        core.run_job(col, s, matcher=FakeMatcher())
    assert "siguen como estaban" in str(e.value)
    assert sorted(p.name for p in (res.folder / "Disco 1").iterdir()) == antes
    assert not list(res.folder.glob(".nuevo-*"))
    # y la siguiente vez se reutiliza lo que había
    monkeypatch.setattr(core, "tag_wav", real)
    assert len(core.run_job(col, s, matcher=FakeMatcher()).discs) == 1
