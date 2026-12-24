"""Grabación con IMAPI2 imitado con objetos COM falsos (no hace falta Windows ni grabadora)."""

import types
import wave

import pytest

from listacd import burner


class ComError(Exception):
    pass


def wav(path, frames=44100, canales=2, bits=2, hz=44100):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(canales); w.setsampwidth(bits); w.setframerate(hz)
        w.writeframes(b"\0" * canales * bits * frames)
    return path


class FalsoTAO:
    def __init__(self, log):
        object.__setattr__(self, "log", log)
        object.__setattr__(self, "preparado", False)

    def __setattr__(self, k, v):
        object.__setattr__(self, k, v)

    def IsRecorderSupported(self, rec): return True
    def PrepareMedia(self): self.log.append("PrepareMedia"); object.__setattr__(self, "preparado", True)
    def SetWriteSpeed(self, v, cav): pass
    def AddAudioTrack(self, stream): self.log.append("AddAudioTrack")
    def ReleaseMedia(self): self.log.append("ReleaseMedia")


class FalsoStream:
    def __init__(self): self.n = 0
    def Write(self, b): self.n += len(b)
    def Seek(self, *a): pass


def falso_com(monkeypatch, objetos: dict, con_eventos=None):
    """objetos: progid → objeto. con_eventos(progid, clase) imita DispatchWithEvents."""
    pc = types.SimpleNamespace(com_error=ComError, CreateStreamOnHGlobal=lambda *a: FalsoStream())

    def dispatch(x):
        return objetos[x] if isinstance(x, str) else x
    cliente = types.SimpleNamespace(Dispatch=dispatch)
    if con_eventos:
        cliente.DispatchWithEvents = con_eventos
    monkeypatch.setattr(burner, "_com", lambda: (pc, cliente))
    monkeypatch.setattr(burner, "_recorder", lambda c, uid: types.SimpleNamespace(EjectMedia=lambda: None))
    return cliente


DRIVE = burner.Drive("id", "E:", "x")


# ------------------------------------------------------- 1. WAV antes de tocar el disco
def test_validar_wavs_ok_devuelve_duracion(tmp_path):
    ws = [wav(tmp_path / "1.wav"), wav(tmp_path / "2.wav", frames=44100 * 2)]
    assert burner.validar_wavs(ws) == pytest.approx(3.0)


@pytest.mark.parametrize("estropear, texto", [
    (lambda p: p.unlink(), "Falta la canción 2"),
    (lambda p: p.write_bytes(b""), "canción 2 está vacía"),
    (lambda p: p.write_bytes(b"esto no es un wav"), "canción 2 está dañada"),
    (lambda p: wav(p, hz=48000), "canción 2 no es audio de CD"),
    (lambda p: wav(p, canales=1), "canción 2 no es audio de CD"),
    (lambda p: wav(p, frames=0), "canción 2 no tiene sonido"),
])
def test_burn_audio_wav_malo_no_toca_el_disco(monkeypatch, tmp_path, estropear, texto):
    log = []
    falso_com(monkeypatch, {"IMAPI2.MsftDiscFormat2TrackAtOnce": FalsoTAO(log)})
    ws = [wav(tmp_path / "01 - A - Uno.wav"), wav(tmp_path / "02 - B - Dos.wav")]
    estropear(ws[1])
    with pytest.raises(burner.BurnError) as e:
        burner.burn_audio(DRIVE, ws, eject=False)
    assert texto in str(e.value) and "02 - B - Dos.wav" in str(e.value)
    assert "Vuelve a preparar" in str(e.value) or "vuelve a preparar" in str(e.value)
    assert log == []  # ni PrepareMedia ni ReleaseMedia: el CD-R sigue virgen


def test_burn_audio_sin_pistas(monkeypatch):
    log = []
    falso_com(monkeypatch, {"IMAPI2.MsftDiscFormat2TrackAtOnce": FalsoTAO(log)})
    with pytest.raises(burner.BurnError):
        burner.burn_audio(DRIVE, [], eject=False)
    assert log == []


def test_burn_audio_error_no_com_a_mitad_es_burnerror(monkeypatch, tmp_path):
    """Si un WAV desaparece justo durante la grabación, el error se explica (no un OSError suelto)."""
    log = []
    tao = FalsoTAO(log)
    ws = [wav(tmp_path / "1.wav"), wav(tmp_path / "2.wav")]

    def add(stream):
        log.append("AddAudioTrack")
        ws[1].unlink(missing_ok=True)
    tao.AddAudioTrack = add
    falso_com(monkeypatch, {"IMAPI2.MsftDiscFormat2TrackAtOnce": tao})
    with pytest.raises(burner.BurnError):
        burner.burn_audio(DRIVE, ws, eject=False)
    assert log[-1] == "ReleaseMedia"


def test_burn_audio_bueno_graba_todas(monkeypatch, tmp_path):
    log = []
    falso_com(monkeypatch, {"IMAPI2.MsftDiscFormat2TrackAtOnce": FalsoTAO(log)})
    burner.burn_audio(DRIVE, [wav(tmp_path / "1.wav"), wav(tmp_path / "2.wav")], eject=False)
    assert log == ["PrepareMedia", "AddAudioTrack", "AddAudioTrack", "ReleaseMedia"]


def test_validar_carpeta_mp3(tmp_path):
    d = tmp_path / "Disco 1"
    with pytest.raises(burner.BurnError, match="No se encuentra la carpeta"):
        burner.validar_carpeta_mp3(d)
    d.mkdir()
    with pytest.raises(burner.BurnError, match="no hay ninguna canción"):
        burner.validar_carpeta_mp3(d)
    (d / "01 - A - Uno.mp3").write_bytes(b"ID3" + b"\0" * 100)
    (d / "02 - B - Dos.mp3").write_bytes(b"")
    with pytest.raises(burner.BurnError, match="02 - B - Dos.mp3.*vacía"):
        burner.validar_carpeta_mp3(d)
    (d / "02 - B - Dos.mp3").write_bytes(b"ID3" + b"\0" * 50)
    assert burner.validar_carpeta_mp3(d) == 2 * 3 + 150


# ------------------------------------------------ 2. tipo real del disco regrabable
class FalsoFormato:
    def __init__(self, soportado=True, tipo=2, vacio=True, libres=359_000):
        self.soportado, self.CurrentPhysicalMediaType = soportado, tipo
        self.MediaHeuristicallyBlank, self.FreeSectorsOnMedia = vacio, libres

    def IsRecorderSupported(self, rec): return True
    def IsCurrentMediaSupported(self, rec): return self.soportado


def test_media_info_regrabable_cerrado_usa_tipo_real(monkeypatch, tmp_path):
    falso_com(monkeypatch, {"IMAPI2.MsftDiscFormat2Data": FalsoFormato(soportado=False),
                            "IMAPI2.MsftDiscFormat2Erase": FalsoFormato(soportado=True, tipo=10)})
    monkeypatch.setattr(burner, "contenido_disco", lambda d: "")
    info = burner.media_info(DRIVE)
    assert info.present and info.rewritable and not info.blank
    assert info.kind == "DVD-RW" and not info.writable_cd and "música" not in info.message


def test_media_info_cdrw_dice_lo_que_tiene(monkeypatch, tmp_path):
    falso_com(monkeypatch, {"IMAPI2.MsftDiscFormat2Data": FalsoFormato(soportado=False),
                            "IMAPI2.MsftDiscFormat2Erase": FalsoFormato(soportado=True, tipo=3)})
    for contenido, texto in (("audio", "música"), ("mp3", "canciones MP3"), ("datos", "datos grabados"),
                             ("", "algo grabado")):
        monkeypatch.setattr(burner, "contenido_disco", lambda d, c=contenido: c)
        info = burner.media_info(DRIVE)
        assert info.kind == "CD-RW" and info.writable_cd and texto in info.message, (contenido, info.message)
        assert info.contenido == contenido


def test_contenido_disco(tmp_path):
    assert burner.contenido_disco(tmp_path / "no") == ""
    (tmp_path / "Track01.cda").write_bytes(b"x")
    assert burner.contenido_disco(tmp_path) == "audio"
    (tmp_path / "Track01.cda").unlink()
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "a.MP3").write_bytes(b"x")
    assert burner.contenido_disco(tmp_path) == "mp3"
    (tmp_path / "x" / "a.MP3").unlink()
    (tmp_path / "copia.docx").write_bytes(b"x")
    assert burner.contenido_disco(tmp_path) == "datos"


def _api_con(monkeypatch, config_tmp_path, info, mode="audio"):
    from listacd import cd, webapp
    from listacd.core import JobResult
    from listacd.config import Settings
    monkeypatch.setattr(webapp.Settings, "load", classmethod(lambda cls: Settings(output_dir=str(config_tmp_path))))
    api = webapp.Api()
    api._drives = [DRIVE]
    api._result = JobResult(folder=config_tmp_path, mode=mode,
                            discs=[cd.Disc(1, [cd.Item(1, 200, size=1000)], folder=config_tmp_path)])
    monkeypatch.setattr(burner, "media_info", lambda d: info)
    monkeypatch.setattr(burner, "write_speeds", lambda d: [])
    return api


def test_check_disc_dvdrw_en_audio_no_ofrece_borrar(monkeypatch, tmp_path):
    info = burner.MediaInfo(True, kind="DVD-RW", blank=False, writable_cd=False, rewritable=True,
                            message="El DVD-RW tiene datos grabados.", contenido="datos")
    api = _api_con(monkeypatch, tmp_path, info)
    r = api.check_disc(1, "id")
    assert not r["ok"] and not r.get("erasable") and "DVD-RW" in r["message"] and "CD-R" in r["message"]
    assert "DVD-RW" in api.drive_status("id")["message"] and "música" not in api.drive_status("id")["message"]


def test_check_disc_cdrw_con_datos_avisa_que_se_pierden(monkeypatch, tmp_path):
    info = burner.MediaInfo(True, kind="CD-RW", blank=False, writable_cd=True, rewritable=True,
                            contenido="datos")
    api = _api_con(monkeypatch, tmp_path, info)
    r = api.check_disc(1, "id")
    assert r["erasable"] and "datos grabados" in r["message"] and "se perderán" in r["message"]
    assert "música" not in r["message"]
    info.contenido = "audio"
    assert "música" in api.check_disc(1, "id")["message"]
    assert "con música" in api.drive_status("id")["message"]


def test_burn_con_borrado_comprueba_otra_vez_el_tipo(monkeypatch, tmp_path):
    """Si al grabar resulta que no es un CD-RW (lo cambiaron), no se borra nada."""
    info = burner.MediaInfo(True, kind="DVD-RW", blank=False, writable_cd=False, rewritable=True)
    api = _api_con(monkeypatch, tmp_path, info)
    borrados = []
    monkeypatch.setattr(burner, "erase", lambda *a, **k: borrados.append(1))
    monkeypatch.setattr(burner, "burn_audio", lambda *a, **k: None)
    assert api.burn(1, "id", erase=True)
    e = _esperar(api, "burn_error")
    assert borrados == [] and "DVD-RW" in e["message"]


def _esperar(api, tipo):
    import time
    for _ in range(300):
        for e in api.poll():
            if e["type"] in (tipo, "burn_done", "burn_error"):
                return e
        time.sleep(0.01)
    raise AssertionError("sin evento")


# --------------------------------------------------------- 3. progreso del CD MP3
class FalsaImagen:
    TotalBlocks, BlockSize = 300_000, 2048
    ImageStream = object()


class FalsoFSI:
    def __init__(self):
        self.Root = types.SimpleNamespace(AddTree=lambda *a: None)

    def ChooseImageDefaults(self, rec): pass
    def CreateResultImage(self): return FalsaImagen()


class FalsoData:
    def __init__(self, al_escribir=None):
        self.al_escribir = al_escribir
        self.escrito = False

    def SetWriteSpeed(self, v, cav): pass

    def Write(self, stream):
        if self.al_escribir:
            self.al_escribir(self)
        self.escrito = True


def _carpeta(tmp_path):
    d = tmp_path / "Disco 1"
    d.mkdir()
    (d / "01 - A - Uno.mp3").write_bytes(b"ID3" + b"\0" * 1000)
    return d


def test_burn_data_progreso_con_eventos_de_imapi(monkeypatch, tmp_path):
    vistos = []

    def con_eventos(progid, clase):
        assert progid == "IMAPI2.MsftDiscFormat2Data"
        data = FalsoData()
        manejador = clase()

        def escribir(d):
            for accion, hecho in ((2, 0), (4, 75_000), (4, 150_000), (5, 300_000)):
                args = types.SimpleNamespace(CurrentAction=accion, StartLba=0, SectorCount=300_000,
                                             LastWrittenLba=hecho, ElapsedTime=60, RemainingTime=120)
                manejador.OnUpdate(d, args)
        data.al_escribir = escribir
        return data
    falso_com(monkeypatch, {"IMAPI2FS.MsftFileSystemImage": FalsoFSI()}, con_eventos)
    burner.burn_data(DRIVE, _carpeta(tmp_path), "Lista", lambda t, f: vistos.append((t, f)), eject=False)
    fracs = [f for _, f in vistos]
    assert fracs == sorted(fracs) and fracs[-1] == 1.0
    textos = " | ".join(t for t, _ in vistos)
    assert "25 %" in textos or "Grabando… 25" in textos
    assert "quedan unos 2 min" in textos and "Cerrando el disco" in textos
    assert any(0.2 < f < 0.6 for f in fracs)


def test_burn_data_sin_eventos_estima_por_tiempo(monkeypatch, tmp_path):
    import time
    vistos = []
    monkeypatch.setattr(burner, "TICK_ESTIMADO", 0.01)
    data = FalsoData(lambda d: time.sleep(0.15))
    falso_com(monkeypatch, {"IMAPI2.MsftDiscFormat2Data": data, "IMAPI2FS.MsftFileSystemImage": FalsoFSI()})
    burner.burn_data(DRIVE, _carpeta(tmp_path), "Lista", lambda t, f: vistos.append((t, f)), eject=False)
    durante = [(t, f) for t, f in vistos if "unos" in t]
    assert durante, vistos  # nunca se queda parado en «Grabando…»
    assert all(0.05 <= f <= 0.95 for _, f in durante)
    assert "no se ha colgado" in durante[0][0]
    assert vistos[-1][1] == 1.0


def test_burn_data_carpeta_vacia_no_graba(monkeypatch, tmp_path):
    data = FalsoData()
    falso_com(monkeypatch, {"IMAPI2.MsftDiscFormat2Data": data, "IMAPI2FS.MsftFileSystemImage": FalsoFSI()})
    (tmp_path / "Disco 1").mkdir()
    with pytest.raises(burner.BurnError):
        burner.burn_data(DRIVE, tmp_path / "Disco 1", "Lista", eject=False)
    assert not data.escrito


def test_texto_estimado():
    assert burner.texto_estimado(0, 300) == ("Grabando… quedan unos 5 min (no se ha colgado).", pytest.approx(0.05))
    t, f = burner.texto_estimado(150, 300)
    assert "unos 3 min" in t and 0.4 < f < 0.6
    t, f = burner.texto_estimado(1000, 300)
    assert "Terminando" in t and f <= 0.95


# ------------------------------------------------------------- 6. CD-Text en el .cue
def _disco_cue(tmp_path, pistas):
    from listacd import cd
    items = [cd.Item(n, 200, path=tmp_path / f"{n:02d}.wav", title=t, artist=a) for n, (t, a) in enumerate(pistas, 1)]
    return cd.Disc(1, items)


def test_cue_cd_text_por_pista_y_del_disco(tmp_path):
    from listacd import cd
    disco = _disco_cue(tmp_path, [("Uno", "Rosalía"), ('Dos "en vivo"', "Bad Bunny")])
    texto = cd.write_cue(disco, "Verano", tmp_path / "d.cue").read_text(encoding="cp1252")
    lineas = texto.splitlines()
    assert lineas[1:3] == ['PERFORMER "Varios artistas"', 'TITLE "Verano"']
    assert 'TITLE "Uno"' in texto and 'PERFORMER "Rosalía"' in texto and "TITLE \"Dos 'en vivo'\"" in texto
    assert texto.count("TRACK ") == 2 and b"\r\n" in (tmp_path / "d.cue").read_bytes()


def test_cue_un_solo_artista_es_el_del_disco(tmp_path):
    from listacd import cd
    disco = _disco_cue(tmp_path, [("Uno", "Queen"), ("Dos", "Queen")])
    texto = cd.write_cue(disco, "Lo mejor", tmp_path / "d.cue").read_text(encoding="cp1252")
    assert texto.splitlines()[1] == 'PERFORMER "Queen"'


def test_cue_letras_fuera_de_windows_1252_no_salen_como_interrogaciones(tmp_path):
    from listacd import cd
    disco = _disco_cue(tmp_path, [("Ćevapi ŁÓDŹ", "Dvořák")])
    texto = cd.write_cue(disco, "Mezcla", tmp_path / "d.cue").read_text(encoding="cp1252")
    assert 'TITLE "Cevapi LÓDZ"' in texto and 'PERFORMER "Dvorák"' in texto and "?" not in texto
