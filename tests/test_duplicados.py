"""Detector de canciones repetidas: quita solo lo que es claramente igual y pregunta lo dudoso."""

from listacd.duplicados import analizar
from listacd.spotify import Track


def T(title, artists, seg=200, sid="", unknown=False):
    return Track(title=title, artists=artists, duration_ms=seg * 1000, spotify_id=sid, unknown=unknown)


VACIO = {"quitadas": [], "dudas": []}


def test_same_spotify_id_removed():
    r = analizar([T("Despechá", ["ROSALÍA"], sid="x1"), T("Despechá", ["ROSALÍA"], sid="x1")])
    assert r == {"quitadas": [{"index": 2, "igual_a": 1, "motivo": "Ya está en la lista (n.º 1)."}], "dudas": []}


def test_remastered_same_artists_removed():
    r = analizar([T("Despechá", ["ROSALÍA"], 157), T("Despechá - Remastered", ["ROSALÍA"], 159)])
    assert [q["index"] for q in r["quitadas"]] == [2] and r["dudas"] == []


def test_feat_in_parentheses_same_artists_removed():
    r = analizar([T("Tusa (feat. Nicki Minaj)", ["KAROL G", "Nicki Minaj"]), T("Tusa", ["KAROL G", "Nicki Minaj"])])
    assert [q["index"] for q in r["quitadas"]] == [2]


def test_camela_featuring_is_doubt():
    r = analizar([T("Cuando zarpa el amor", ["Camela"]), T("Cuando zarpa el amor", ["Camela", "Rubén Martín"])])
    assert r == {"quitadas": [], "dudas": [{"id": "d1", "titulo": "Cuando zarpa el amor", "versiones": [1, 2]}]}


def test_cover_is_doubt():
    r = analizar([T("Hallelujah", ["Jeff Buckley"], 413), T("Hallelujah", ["Leonard Cohen"], 279)])
    assert r["quitadas"] == [] and r["dudas"][0]["versiones"] == [1, 2]


def test_same_artists_long_duration_gap_is_doubt():
    r = analizar([T("Zombie", ["The Cranberries"], 240), T("Zombie", ["The Cranberries"], 300)])
    assert r["quitadas"] == [] and r["dudas"][0]["versiones"] == [1, 2]


def test_three_versions_one_doubt():
    r = analizar([T("Hallelujah", ["Jeff Buckley"]), T("Hallelujah", ["Leonard Cohen"]), T("Hallelujah", ["Pentatonix"])])
    assert r["dudas"] == [{"id": "d1", "titulo": "Hallelujah", "versiones": [1, 2, 3]}]


def test_unknown_tracks_ignored():
    assert analizar([T("Pista 3", [], unknown=True), T("Pista 3", [], unknown=True)]) == VACIO


def test_empty_and_single():
    assert analizar([]) == VACIO
    assert analizar([T("Wonderwall", ["Oasis"])]) == VACIO


def test_live_is_distinct():
    assert analizar([T("Zombie", ["The Cranberries"]), T("Zombie (Live)", ["The Cranberries"])]) == VACIO


def test_feat_title_with_different_artist_set_is_doubt():
    """Review focus 1: «Canción (feat. B)» [A, B] frente a «Canción» [A] no se quita sola."""
    r = analizar([T("Canción (feat. B)", ["A", "B"]), T("Canción", ["A"])])
    assert r["quitadas"] == [] and r["dudas"][0]["versiones"] == [1, 2]


def test_empty_title_ignored():
    assert analizar([T("", ["A"]), T("", ["A"])]) == VACIO


def test_live_and_acoustic_versions_are_not_removed():
    for otra in ["Hey Jude - Live Version", "Hey Jude (Live Version)", "Hey Jude (Versión Acústica)",
                 "Hey Jude (Spanish Version)", "Hey Jude - Remix Version", "Hey Jude (con la Orquesta)"]:
        r = analizar([T("Hey Jude", ["The Beatles"], 420), T(otra, ["The Beatles"], 430)])
        assert r["quitadas"] == [], otra


def test_radio_edit_and_remaster_still_removed():
    for igual in ["Hey Jude - Remastered 2015", "Hey Jude (Remastered Version)", "Hey Jude (Mono Version)",
                  "Hey Jude - Radio Edit"]:
        r = analizar([T("Hey Jude", ["The Beatles"], 420), T(igual, ["The Beatles"], 410)])
        assert [q["index"] for q in r["quitadas"]] == [2], igual
