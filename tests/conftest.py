"""Ajustes comunes de las pruebas: sin esperas reales en la cola de descargas."""

import pytest


@pytest.fixture(autouse=True)
def _descargas_sin_esperas(monkeypatch):
    from listacd import core, downloader, sonido

    monkeypatch.setattr(core, "DOWNLOAD_GAP", (0, 0))
    monkeypatch.setattr(core, "SEARCH_GAP", (0, 0))
    monkeypatch.setattr(core, "BLOCK_WAITS", [0, 0, 0])
    monkeypatch.setattr(downloader, "YTDLP_PAUSAS", {k: 0 for k in downloader.YTDLP_PAUSAS})
    downloader.SESION_ILEGIBLE.clear()
    # Sin red a SponsorBlock en las pruebas (se comporta como cuando no hay internet: no se corta nada)
    monkeypatch.setattr(sonido, "segmentos_sponsorblock", lambda video_id, get=None: None)
    yield
    downloader.SESION_ILEGIBLE.clear()


@pytest.fixture(autouse=True)
def _logros_aparte(tmp_path, monkeypatch):
    """Los logros (extras) se guardan en una carpeta temporal, no en la del usuario."""
    from listacd import logros

    monkeypatch.setattr(logros, "config_dir", lambda: tmp_path)
