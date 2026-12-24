"""Sonido para el coche: intros de videoclip (SponsorBlock), silencios, fundido, niveles de volumen y álbum."""

import hashlib
import json
import subprocess
import wave
from pathlib import Path

import pytest

from listacd import config, core, downloader, sonido
from listacd.config import Settings
from listacd.matcher import Match, aviso_duracion, revisar
from listacd.spotify import Collection, Track

SB_REAL = sonido.segmentos_sponsorblock  # conftest la sustituye (sin red); aquí se prueba la de verdad


def _audio(path: Path, partes: list[tuple[str, float]]) -> Path:
    """Crea un audio con tramos de silencio ("sil") y tono ("tono")."""
    ins, n = [], 0
    for tipo, d in partes:
        src = f"anullsrc=r=48000:cl=stereo:d={d}" if tipo == "sil" else f"sine=frequency=440:duration={d}:sample_rate=48000"
        ins += ["-f", "lavfi", "-i", src]
        n += 1
    fc = "".join(f"[{i}]aformat=channel_layouts=stereo:sample_rates=48000[a{i}];" for i in range(n))
    fc += "".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *ins, "-filter_complex", fc, "-c:a", "libopus", str(path)],
                   check=True)
    return path


# ------------------------------------------------------------------ niveles
def test_niveles_con_nombre_y_objetivo():
    assert [n for n, _ in sonido.NIVELES.values()] == ["Suave", "Normal", "Fuerte para coche ruidoso"]
    assert sonido.objetivo("suave") == -16.0 and sonido.objetivo("normal") == -12.0
    assert sonido.objetivo("fuerte") == -9.0 and sonido.objetivo("raro") == -12.0


def test_gain_for_admite_objetivo_y_respeta_el_pico():
    assert downloader.gain_for((-20.0, -10.0)) == 8.0  # por defecto -12
    assert downloader.gain_for((-20.0, -10.0), -16.0) == 4.0
    assert downloader.gain_for((-20.0, -3.0), -9.0) == 2.0  # el pico manda: nunca más de -1 dBTP


def test_ganancia_de_album_es_una_sola_y_no_satura():
    # Dos canciones: una balada baja y un éxito alto. Misma ganancia para las dos.
    g = sonido.ganancia_album([(-20.0, -6.0, 200), (-10.0, -1.5, 200)], -12.0)
    lufs_album = sonido.sonoridad_album([(-20.0, -6.0, 200), (-10.0, -1.5, 200)])
    assert -13.0 < lufs_album < -12.5  # media de energía, no media aritmética (-15)
    assert g == pytest.approx(0.5)  # limitada por el pico más alto (-1.5 → -1)
    assert sonido.ganancia_album([], -12.0) == 0.0


def test_grupos_de_album_solo_con_dos_o_mas():
    ts = [Track("A", ["X"], album="Disco"), Track("B", ["X"], album="disco "), Track("C", ["Y"], album="Otro"),
          Track("D", ["Z"])]
    g = sonido.grupos_album(ts, {1, 2, 3, 4})
    assert g == {1: "disco", 2: "disco"}
    assert sonido.grupos_album(ts, {1, 3}) == {}


# --------------------------------------------------------------- SponsorBlock
class _Resp:
    def __init__(self, status, data=None):
        self.status_code, self._data = status, data

    def json(self):
        return self._data


def test_sponsorblock_pide_por_prefijo_y_filtra_el_video():
    vid = "abcdefghijk"
    pedido = {}

    def get(url, params=None, timeout=None, headers=None):
        pedido.update(url=url, params=params, timeout=timeout)
        return _Resp(200, [
            {"videoID": "otroVideo00", "segments": [{"segment": [0, 50], "category": "music_offtopic"}]},
            {"videoID": vid, "segments": [{"segment": [0.0, 31.5], "category": "music_offtopic", "actionType": "skip"},
                                          {"segment": [200, 230.25], "category": "music_offtopic", "actionType": "skip"}]},
        ])

    segs = SB_REAL(vid, get=get)
    prefijo = hashlib.sha256(vid.encode()).hexdigest()[:4]
    assert pedido["url"].endswith("/" + prefijo) and vid not in pedido["url"]  # privacidad: no se manda el vídeo
    assert json.loads(pedido["params"]["categories"]) == ["music_offtopic"]
    assert segs == [(0.0, 31.5), (200.0, 230.25)]


def test_sponsorblock_sin_datos_o_sin_red():
    assert SB_REAL("abcdefghijk", get=lambda *a, **k: _Resp(404)) == []

    def caida(*a, **k):
        raise OSError("sin red")

    assert SB_REAL("abcdefghijk", get=caida) is None
    assert SB_REAL("abcdefghijk", get=lambda *a, **k: _Resp(500)) is None
    assert SB_REAL("local-123456", get=caida) == []  # archivos propios: nada que pedir


# ------------------------------------------------------------------ tramos
def test_tramos_quitan_cortes_y_silencios():
    assert sonido.tramos(200, [(0, 30)]) == [(30, 200)]
    assert sonido.tramos(200, [(0, 30), (180, 200)]) == [(30, 180)]
    assert sonido.tramos(200, [(100, 110)], ini=2, fin=190) == [(2, 100), (110, 190)]
    # Si los cortes se comerían casi todo (datos raros), no se corta nada
    assert sonido.tramos(200, [(0, 190)]) == [(0, 200)]


def test_medir_bordes(tmp_path):
    src = _audio(tmp_path / "a.opus", [("sil", 1.5), ("tono", 3), ("sil", 4)])
    b = sonido.medir_bordes(src)
    assert abs(b["dur"] - 8.5) < 0.1
    assert abs(b["ini"] - 1.5) < 0.1
    assert abs(b["fin"] - 4.5) < 0.1


def test_plan_sin_nada_que_hacer_no_cambia_el_filtro():
    op = sonido.Opciones(sin_silencios=True, fundido=False, quitar_intros=True)
    f, dur = sonido.plan_filtro({"dur": 180.0, "ini": 0.0, "fin": 180.0}, [], op)
    assert f == "" and dur == 180.0


def test_plan_con_silencios_intro_y_fundido():
    op = sonido.Opciones(sin_silencios=True, fundido=True, quitar_intros=True)
    f, dur = sonido.plan_filtro({"dur": 240.0, "ini": 2.0, "fin": 220.0}, [(0, 30)], op)
    assert "aselect" in f or "atrim" in f
    assert "afade=t=out" in f and "afade=t=in" in f  # entra suave tras cortar la intro
    assert 189 < dur < 191  # 30 → 220.3 aprox.
    # Sin «Sin silencios», los silencios se quedan; la intro se quita igual
    op2 = sonido.Opciones(sin_silencios=False, fundido=False, quitar_intros=True)
    f2, dur2 = sonido.plan_filtro({"dur": 240.0, "ini": 2.0, "fin": 220.0}, [(0, 30)], op2)
    assert dur2 == pytest.approx(210.0) and "afade=t=out" not in f2


def test_conversion_unica_recorta_silencios_y_funde(tmp_path):
    src = _audio(tmp_path / "a.opus", [("sil", 2), ("tono", 4), ("sil", 5)])
    op = sonido.Opciones(sin_silencios=True, fundido=True, quitar_intros=False)
    f, dur = sonido.plan_filtro(sonido.medir_bordes(src), [], op)
    out = downloader.to_cd_wav(src, tmp_path / "o.wav", 0.0, pre=f)
    with wave.open(str(out)) as w:
        secs = w.getnframes() / w.getframerate()
    assert abs(secs - dur) < 0.15 and 4.0 < secs < 5.0


# ---------------------------------------------------------------- matcher
def test_aviso_si_el_video_dura_bastante_mas():
    assert aviso_duracion(200, 270) .startswith("Este vídeo dura 1:10 más que la canción")
    assert aviso_duracion(200, 205) == ""
    assert aviso_duracion(0, 300) == ""  # sin duración de Spotify no se puede saber
    assert revisar(Match("v", "t", [], 200, 0.6)) and not revisar(Match("v", "t", [], 200, 0.95))
    assert not revisar(Match("v", "t", [], 200, 0.6, manual=True))  # la ha elegido el usuario


# --------------------------------------------------------------- de punta a punta
@pytest.fixture
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("LISTACD_CACHE", str(tmp_path / "cache"))
    col = Collection(name="Sonido", kind="playlist", tracks=[
        Track(title="Uno", artists=["A"], duration_ms=4000, spotify_id="s1", album="Disco"),
        Track(title="Dos", artists=["A"], duration_ms=4000, spotify_id="s2", album="Disco"),
    ])

    class M:
        def find(self, t):
            return Match(f"vid{t.spotify_id}", t.title, t.artists, 11, 0.95)

        def ranked(self, t, limit=4):
            return []

    def original(m, cache, cookies):
        p = cache / f"{m.video_id}.opus"
        if not p.exists():
            # 3 s de «intro de videoclip», 4 s de canción y 4 s de silencio
            _audio(p, [("tono", 3), ("tono", 4), ("sil", 4)])
        return p

    monkeypatch.setattr(core, "download_original", original)
    monkeypatch.setattr(core, "fetch_image", lambda url: None)
    s = Settings(output_dir=str(tmp_path / "out"), workers=2, normalize=False)
    return col, s, M


def _duraciones(res):
    out = []
    for d in res.discs:
        for it in d.items:
            with wave.open(str(it.path)) as w:
                out.append(w.getnframes() / w.getframerate())
    return out


def test_intro_de_sponsorblock_se_corta_al_convertir(entorno, monkeypatch):
    col, s, M = entorno
    s.sin_silencios, s.quitar_intros = False, True
    monkeypatch.setattr(sonido, "segmentos_sponsorblock", lambda vid, **k: [(0.0, 3.0)])
    monkeypatch.setattr(sonido, "MIN_SEGUNDOS", 1.0)  # canciones de prueba de 11 s
    res = core.run_job(col, s, matcher=M())
    assert all(abs(x - 8.0) < 0.15 for x in _duraciones(res))
    claves = json.loads((res.folder / core.MANIFEST).read_text(encoding="utf-8"))
    assert all(k.count("|") == 3 for k in claves)  # la clave incluye el recorte


def test_sin_red_a_sponsorblock_se_ignora(entorno, monkeypatch):
    col, s, M = entorno
    s.sin_silencios, s.quitar_intros = False, True
    monkeypatch.setattr(sonido, "segmentos_sponsorblock", lambda vid, **k: None)
    res = core.run_job(col, s, matcher=M())
    assert all(abs(x - 11.0) < 0.15 for x in _duraciones(res)) and not res.failed
    claves = json.loads((res.folder / core.MANIFEST).read_text(encoding="utf-8"))
    assert all(k.count("|") == 2 for k in claves)  # misma clave de siempre: se reutiliza lo de antes


def test_cambiar_una_opcion_reconvierte_y_volver_reutiliza(entorno, monkeypatch):
    col, s, M = entorno
    s.quitar_intros = False
    s.sin_silencios = False
    convertidas = []
    real = downloader.to_cd_wav
    monkeypatch.setattr(core, "to_cd_wav", lambda *a, **k: convertidas.append(1) or real(*a, **k))
    core.run_job(col, s, matcher=M())
    assert len(convertidas) == 2
    s.sin_silencios = True
    res = core.run_job(col, s, matcher=M())
    assert len(convertidas) == 4  # cambia el resultado: hay que convertir otra vez (desde el original)
    assert all(abs(x - 7.3) < 0.2 for x in _duraciones(res))
    core.run_job(col, s, matcher=M())
    assert len(convertidas) == 4  # lo mismo otra vez: se reutiliza


def test_eventos_de_coincidencia_avisan_de_videos_largos(entorno, monkeypatch):
    col, s, M = entorno
    s.quitar_intros = s.sin_silencios = False

    class Larga(M):
        def find(self, t):
            return Match(f"vid{t.spotify_id}", t.title, t.artists, 40, 0.95)  # YouTube dice 40 s

    ev = []
    core.run_job(col, s, ev.append, matcher=Larga())
    info = [e for e in ev if e.kind == "match"]
    assert sorted(e.index for e in info) == [1, 2]
    assert all("dura" in e.data["aviso"] and e.data["revisar"] for e in info)  # 40 s frente a 4 s


def test_respetar_el_album_misma_ganancia(entorno, monkeypatch):
    col, s, M = entorno
    s.normalize, s.respetar_album, s.quitar_intros, s.sin_silencios = True, True, False, False
    vol = {"vids1": (-20.0, -10.0), "vids2": (-10.0, -4.0)}
    monkeypatch.setattr(core, "measure_loudness", lambda p: vol[Path(p).stem])
    ganancias = []
    real = downloader.to_cd_wav
    monkeypatch.setattr(core, "to_cd_wav", lambda src, dst, gain=0.0, **k: ganancias.append(gain) or real(src, dst, gain, **k))
    res = core.run_job(col, s, matcher=M())
    assert len(ganancias) == 2 and ganancias[0] == ganancias[1] and len(res.discs[0].items) == 2
    s.respetar_album = False
    ganancias.clear()
    core.run_job(col, s, matcher=M())
    assert sorted(ganancias) == [-2.0, 8.0]


def test_nivel_fuerte_sube_mas(entorno, monkeypatch):
    col, s, M = entorno
    s.normalize, s.volumen, s.quitar_intros, s.sin_silencios = True, "fuerte", False, False
    monkeypatch.setattr(core, "measure_loudness", lambda p: (-20.0, -15.0))
    ganancias = []
    real = downloader.to_cd_wav
    monkeypatch.setattr(core, "to_cd_wav", lambda src, dst, gain=0.0, **k: ganancias.append(gain) or real(src, dst, gain, **k))
    core.run_job(col, s, matcher=M())
    assert ganancias == [11.0, 11.0]


# --------------------------------------------------------------- borrar caché
def test_borrar_cache_borra_tambien_las_coincidencias(tmp_path, monkeypatch):
    monkeypatch.setenv("LISTACD_CACHE", str(tmp_path / "c"))
    c = config.cache_dir()
    for n in ("vid.opus", "coincidencias.json", "sponsorblock.json", "volumen.json", "propios.json"):
        (c / n).write_text("{}")
    config.clear_cache()
    assert sorted(p.name for p in c.iterdir()) == ["propios.json", "volumen.json"]


def test_conversion_con_varios_cortes_y_mp3(tmp_path, monkeypatch):
    monkeypatch.setattr(sonido, "MIN_SEGUNDOS", 1.0)
    src = _audio(tmp_path / "a.opus", [("tono", 10)])
    op = sonido.Opciones(sin_silencios=True, fundido=False, quitar_intros=True)
    f, dur = sonido.plan_filtro(sonido.medir_bordes(src), [(0, 1), (4, 5)], op)
    assert "aselect" not in f and "concat=n=2" in f and dur == pytest.approx(8.0, abs=0.05) and "afade=t=in" in f
    out = downloader.to_cd_wav(src, tmp_path / "o.wav", 1.0, pre=f)
    with wave.open(str(out)) as w:
        assert abs(w.getnframes() / w.getframerate() - 8.0) < 0.1
    mp3 = downloader.to_mp3(src, tmp_path / "o.mp3", 0.0, pre=f)
    from mutagen.mp3 import MP3
    assert abs(MP3(mp3).info.length - 8.0) < 0.2


def _silencios(path: Path) -> list[float]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "silencedetect=noise=-50dB:d=0.15",
                        "-f", "null", "-"], capture_output=True, text=True)
    import re as _re
    return [float(x) for x in _re.findall(r"silence_start: (-?[\d.]+)", r.stderr)]


def test_cortes_en_mitad_quitan_justo_esos_tramos(tmp_path, monkeypatch):
    """Los tramos cortados (aquí, silencios) desaparecen y no quedan huecos: no depende de `aselect`."""
    monkeypatch.setattr(sonido, "MIN_SEGUNDOS", 1.0)
    src = _audio(tmp_path / "a.opus", [("tono", 2), ("sil", 2), ("tono", 2), ("sil", 2), ("tono", 2)])
    op = sonido.Opciones(sin_silencios=False, fundido=False, quitar_intros=True)
    f, dur = sonido.plan_filtro(sonido.medir_bordes(src), [(2, 4), (6, 8)], op)
    assert "aselect" not in f and "concat=n=3" in f and dur == pytest.approx(6.0, abs=0.05)
    out = downloader.to_cd_wav(src, tmp_path / "o.wav", 0.0, pre=f)
    with wave.open(str(out)) as w:
        assert abs(w.getnframes() / w.getframerate() - 6.0) < 0.1
    assert _silencios(out) == []


def test_cortes_con_marcas_de_tiempo_que_no_empiezan_en_cero(tmp_path, monkeypatch):
    """Algunos originales (y algunos ffmpeg) no empiezan en t=0: el corte se hace por muestras."""
    monkeypatch.setattr(sonido, "MIN_SEGUNDOS", 1.0)
    base = _audio(tmp_path / "a.opus", [("tono", 2), ("sil", 2), ("tono", 6)])
    src = tmp_path / "b.mka"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(base), "-c", "copy",
                    "-output_ts_offset", "3", str(src)], check=True)
    op = sonido.Opciones(sin_silencios=False, fundido=False, quitar_intros=True)
    f, dur = sonido.plan_filtro({"dur": 10.0, "ini": 0.0, "fin": 10.0}, [(2, 4)], op)
    out = downloader.to_cd_wav(src, tmp_path / "o.wav", 0.0, pre=f)
    with wave.open(str(out)) as w:
        assert abs(w.getnframes() / w.getframerate() - 8.0) < 0.1
    assert _silencios(out) == []


def test_uniones_con_fundido_corto_sin_chasquidos():
    op = sonido.Opciones(sin_silencios=False, fundido=False, quitar_intros=True)
    f, dur = sonido.plan_filtro({"dur": 240.0, "ini": 0.0, "fin": 240.0}, [(60, 90), (120, 130)], op)
    assert f.count("atrim=") == 3 and "concat=n=3:v=0:a=1" in f
    # cada unión lleva un fundido muy corto a ambos lados (unos milisegundos)
    assert f.count("afade=t=out") >= 2 and f.count("afade=t=in") >= 2
    assert dur == pytest.approx(200.0, abs=0.01)
