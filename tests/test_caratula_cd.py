"""La carátula lleva las canciones exactas del CD y se guarda fuera de «Disco N» (sin red)."""

from pathlib import Path

from listacd import caratula, cd
from listacd.core import JobResult
from listacd.spotify import Collection, Track

from test_basic import fake_env  # noqa: F401  (fixture)
from test_caratula import _api, _esperar

TRACKS = [Track(f"T{n}", ["A"], 200000) for n in range(1, 6)]
TRACKS[3] = Track("Sin identificar", ["?"], 200000, unknown=True)


def _capturar(monkeypatch):
    visto = {}

    def buscar(artist, title, tracks, **k):
        visto["titulos"] = [t.title for t in tracks]
        visto["sub"] = k.get("subtitulo", "")
        return caratula.Opciones(artist=artist, title=title, tracks=[(t.title, t.duration_s) for t in tracks],
                                 fronts=[caratula.Opcion("Generada")], backs=[caratula.Opcion("Generada")])
    monkeypatch.setattr(caratula, "buscar", buscar)
    return visto


def _res(tmp_path, *discos):
    base = tmp_path / "Mezcla" / "CD Audio"
    out = []
    for n, idx in enumerate(discos, 1):
        f = base / f"Disco {n}"
        f.mkdir(parents=True)
        out.append(cd.Disc(n, [cd.Item(i, 200, path=f / f"{i}.wav") for i in idx], folder=f))
    return JobResult(folder=base, mode="audio", discs=out)


def test_un_solo_cd_usa_las_canciones_del_reparto(monkeypatch, tmp_path):
    visto = _capturar(monkeypatch)
    api = _api(monkeypatch, tmp_path)
    api._col = Collection(name="Mezcla", kind="playlist", tracks=TRACKS)
    api._result = _res(tmp_path, [3, 1])  # solo 2 canciones prepararon, en este orden
    assert api.cover_search("", "", 0)["ok"]
    assert _esperar(api)["type"] == "cover_ready"
    assert visto["titulos"] == ["T3", "T1"] and visto["sub"] == ""


def test_sin_preparar_quita_las_excluidas_y_sin_identificar(monkeypatch, tmp_path):
    visto = _capturar(monkeypatch)
    api = _api(monkeypatch, tmp_path)
    api._col = Collection(name="Mezcla", kind="playlist", tracks=TRACKS)
    assert api.cover_search("", "", 0, [2])["ok"]
    _esperar(api)
    assert visto["titulos"] == ["T1", "T3", "T5"]


def test_job_done_lleva_numero_de_preparacion(monkeypatch, tmp_path):
    from listacd import webapp
    api = _api(monkeypatch, tmp_path)
    api._col = Collection(name="Mezcla", kind="playlist", tracks=TRACKS)
    monkeypatch.setattr(webapp, "run_job", lambda *a, **k: _res(tmp_path / str(api._prep_n), [1]))
    preps = []
    for _ in range(2):
        assert api.start([])
        e = _esperar(api, ("job_done", "job_error"))
        preps.append(e["prep"])
    assert preps[1] > preps[0]


def test_pdf_tras_volver_a_preparar_usa_las_canciones_nuevas(monkeypatch, tmp_path):
    from listacd import webapp
    _capturar(monkeypatch)
    api = _api(monkeypatch, tmp_path)
    api._col = Collection(name="Mezcla", kind="playlist", tracks=TRACKS)
    api._result = _res(tmp_path, [1, 2])
    api.cover_search("", "", 0)
    _esperar(api)
    # se vuelve a preparar (otro reparto) sin volver a buscar la carátula
    monkeypatch.setattr(webapp, "run_job", lambda *a, **k: _res(tmp_path / "b", [5, 3]))
    api.start([])
    _esperar(api, ("job_done",))
    guardadas = []
    monkeypatch.setattr(caratula, "guardar_pdf", lambda o, fi, bi, p: guardadas.append([t for t, _ in o.tracks]) or p)
    assert api.cover_pdf(0, 0)["ok"]
    assert guardadas == [["T5", "T3"]]


def test_pdf_en_caratulas_fuera_de_disco(monkeypatch, tmp_path):
    _capturar(monkeypatch)
    api = _api(monkeypatch, tmp_path)
    api._col = Collection(name="Mezcla", kind="playlist", tracks=TRACKS)
    api._result = _res(tmp_path, [1], [2])
    api.cover_search("", "", 2)
    _esperar(api)
    monkeypatch.setattr(caratula, "guardar_pdf", lambda o, fi, bi, p: p.write_bytes(b"%PDF") or p)
    p = Path(api.cover_pdf(0, 0)["path"])
    assert p == tmp_path / "Mezcla" / "Carátulas" / "Carátula - Disco 2.pdf" and p.exists()
    assert not any(x.suffix == ".pdf" for x in (tmp_path / "Mezcla" / "CD Audio").rglob("*"))


def test_pdf_sin_preparar_tambien_en_caratulas(monkeypatch, tmp_path):
    _capturar(monkeypatch)
    api = _api(monkeypatch, tmp_path)
    api._col = Collection(name="Mezcla", kind="playlist", tracks=TRACKS)
    api.cover_search("", "", 0)
    _esperar(api)
    monkeypatch.setattr(caratula, "guardar_pdf", lambda o, fi, bi, p: p)
    assert api.cover_pdf(0, 0)["path"] == str(tmp_path / "Mezcla" / "Carátulas" / "Carátula.pdf")


def test_pdf_sobrevive_a_reintentar(fake_env, monkeypatch, tmp_path):
    """La carátula guardada sigue ahí tras «Reintentar» (antes se borraba con «Disco N»)."""
    from listacd import core
    col, s, FakeMatcher = fake_env
    res = core.run_job(col, s, matcher=FakeMatcher(), include={1, 2})
    caratulas = res.folder.parent / "Carátulas"
    caratulas.mkdir()
    (caratulas / "Carátula.pdf").write_bytes(b"%PDF")
    core.run_job(col, s, matcher=FakeMatcher(), include={1})
    assert (caratulas / "Carátula.pdf").exists()
