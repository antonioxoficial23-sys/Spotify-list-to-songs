"""Descargas bloqueadas por YouTube: segundo intento, registro del error y sesión del navegador."""

import pytest

from listacd import core, downloader
from listacd.matcher import Match
from tests.test_basic import fake_env, _fake_original  # noqa: F401  (fixture)


@pytest.fixture(autouse=True)
def sin_pausa(monkeypatch):
    monkeypatch.setattr(core, "RETRY_PAUSE", 0)


def test_blocked_downloads_get_a_second_pass(fake_env, monkeypatch):
    """YouTube corta tras varias descargas seguidas: al final se reintentan solas, de una en una."""
    col, s, FakeMatcher = fake_env
    intentos = {}

    def a_veces(m, cache, cookies):
        intentos[m.video_id] = intentos.get(m.video_id, 0) + 1
        if m.video_id in ("vida2", "alta2") and intentos[m.video_id] == 1:
            raise downloader.DownloadFailed("YouTube bloqueó la descarga (error 403).", detail="HTTP Error 403", bloqueo=True)
        return _fake_original(cache, m.video_id, 440)
    monkeypatch.setattr(core, "download_original", a_veces)
    FakeMatcher.calls = 0
    res = core.run_job(col, s, matcher=FakeMatcher())
    assert [name for _, name, _ in res.failed] == ["Nadie - No Existe"]  # la que no está en YouTube no se repite
    assert FakeMatcher.calls == 3 and not res.blocked


def test_blocked_reason_and_raw_error_are_kept(fake_env, monkeypatch, tmp_path):
    col, s, FakeMatcher = fake_env

    def bloqueada(m, cache, cookies):
        raise downloader.DownloadFailed("YouTube pide verificar que no eres un robot.",
                                        detail="ERROR: [youtube] vid: Sign in to confirm you're not a bot", bloqueo=True)
    monkeypatch.setattr(core, "download_original", bloqueada)
    res = core.run_job(col, s, matcher=FakeMatcher(), include={1, 2})
    assert res.blocked == {1, 2} and len(res.failed) == 2
    registro = (res.folder / "registro.txt").read_text(encoding="utf-8")
    assert "Sign in to confirm you're not a bot" in registro and "Canción Uno" in registro


def test_download_failed_keeps_raw_error(tmp_path, monkeypatch):
    import yt_dlp

    class Robot:
        def __init__(self, opts): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def extract_info(self, url, download):
            raise yt_dlp.utils.DownloadError("ERROR: [youtube] zzz: Sign in to confirm you're not a bot")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", Robot)
    with pytest.raises(downloader.DownloadFailed) as e:
        downloader.download_original(Match("zzz", "T", ["A"], 1, 1), tmp_path)
    assert e.value.bloqueo and "not a bot" in e.value.detail and "robot" in str(e.value)


def test_browsers_found_on_windows(tmp_path, monkeypatch):
    roaming, local = tmp_path / "Roaming", tmp_path / "Local"
    (roaming / "Mozilla" / "Firefox" / "Profiles").mkdir(parents=True)
    (roaming / "Opera Software" / "Opera GX Stable").mkdir(parents=True)
    (local / "Microsoft" / "Edge" / "User Data").mkdir(parents=True)
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    assert downloader.navegadores() == [("firefox", "Firefox"), ("operagx", "Opera GX"), ("edge", "Microsoft Edge")]
    assert downloader.cookie_spec("operagx") == ("opera", str(roaming / "Opera Software" / "Opera GX Stable"))
    assert downloader.cookie_spec("firefox") == ("firefox",)
    assert downloader.cookie_spec("") is None


def test_api_reports_blocked_and_offers_browser(fake_env, monkeypatch, tmp_path):
    import time
    from listacd import webapp
    col, s, FakeMatcher = fake_env
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    monkeypatch.setattr(type(s), "save", lambda self: None)
    monkeypatch.setattr(core, "Matcher", FakeMatcher)
    monkeypatch.setattr(webapp.downloader, "navegadores", lambda: [("firefox", "Firefox")])
    monkeypatch.setattr(core, "download_original", lambda m, c, k: (_ for _ in ()).throw(
        downloader.DownloadFailed("YouTube pide verificar que no eres un robot.", detail="not a bot", bloqueo=True)))
    api = webapp.Api()
    api._col = col
    assert api.init()["browsers"] == [{"value": "firefox", "name": "Firefox"}]
    api.start([3])
    ev = None
    for _ in range(300):
        ev = next((e for e in api.poll() if e["type"] == "job_done"), ev)
        if ev:
            break
        time.sleep(0.02)
    assert [f["blocked"] for f in ev["failed"]] == [True, True]
    assert api.use_browser("firefox")["ok"] and s.cookies_browser == "firefox"
    assert api.use_browser("netscape")["ok"] is False


def test_settings_none_clears_browser_session(monkeypatch, tmp_path):
    from listacd import webapp
    from listacd.config import Settings
    s = Settings(output_dir=str(tmp_path), cookies_browser="firefox")
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: s))
    monkeypatch.setattr(Settings, "save", lambda self: None)
    api = webapp.Api()
    api.save_settings({"cookies": ""})
    assert s.cookies_browser == ""
