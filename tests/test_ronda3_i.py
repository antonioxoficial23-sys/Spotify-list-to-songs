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
