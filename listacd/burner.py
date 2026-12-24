"""Grabación de CDs en Windows con IMAPI2 (el motor de grabación integrado en Windows).

* CD de audio: Track-At-Once, una pista por canción, PCM 16 bits / 44,1 kHz.
* CD de MP3: disco de datos ISO 9660 + Joliet (lo que leen las radios de coche).

Todas las funciones deben llamarse desde un mismo hilo; cada una inicializa COM.
"""

from __future__ import annotations

import math
import sys
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

SECTOR_AUDIO = 2352
FS_ISO9660, FS_JOLIET = 1, 2

# IMAPI_MEDIA_PHYSICAL_TYPE
MEDIA_NAMES = {
    0: "Desconocido", 1: "CD-ROM", 2: "CD-R", 3: "CD-RW", 4: "DVD-ROM", 5: "DVD-RAM",
    6: "DVD+R", 7: "DVD+RW", 8: "DVD+R DL", 9: "DVD-R", 10: "DVD-RW", 11: "DVD-R DL",
    12: "Disco", 13: "DVD+RW DL", 14: "HD DVD-ROM", 15: "HD DVD-R", 16: "HD DVD-RAM",
    17: "BD-ROM", 18: "BD-R", 19: "BD-RE",
}
CD_WRITABLE = {2, 3}
REWRITABLE = {3, 5, 7, 10, 13, 19}  # CD-RW, DVD-RAM, DVD+RW, DVD-RW, DVD+RW DL, BD-RE


class BurnError(RuntimeError):
    pass


@dataclass
class Drive:
    unique_id: str
    letter: str
    name: str

    def __str__(self) -> str:
        return f"{self.letter} {self.name}".strip()


@dataclass
class MediaInfo:
    present: bool
    kind: str = ""
    blank: bool = False
    writable_cd: bool = False
    free_seconds: float = 0.0
    free_bytes: int = 0
    message: str = ""
    rewritable: bool = False  # CD-RW: se puede borrar y volver a grabar
    contenido: str = ""  # si no está vacío: "audio", "mp3", "datos" o "" (no se sabe)


_AUDIO_EXT = {".mp3", ".wma", ".m4a", ".aac", ".flac", ".ogg", ".wav"}


def contenido_disco(raiz: Path, limite: int = 300) -> str:
    """Qué hay grabado en el disco montado en `raiz`: "audio" (pistas .cda), "mp3", "datos" o ""."""
    try:
        if not raiz.exists():
            return ""
        visto = ""
        for n, p in enumerate(raiz.rglob("*")):
            if n >= limite:
                break
            if not p.is_file():
                continue
            ext = p.suffix.lower()
            if ext == ".cda":
                return "audio"
            if ext in _AUDIO_EXT:
                visto = "mp3"
            elif not visto:
                visto = "datos"
        return visto
    except OSError:
        return ""


def que_tiene(kind: str, contenido: str) -> str:
    """«El CD-RW ya tiene música.» / «… tiene datos grabados (archivos).»"""
    return f"El {kind} " + {"audio": "ya tiene música", "mp3": "tiene canciones MP3",
                            "datos": "tiene datos grabados (archivos)"}.get(contenido, "ya tiene algo grabado") + "."


def available() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import pythoncom  # noqa: F401
        import win32com.client  # noqa: F401

        return True
    except ImportError:
        return False


def _com():
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    return pythoncom, win32com.client


def _recorder(client, unique_id: str):
    rec = client.Dispatch("IMAPI2.MsftDiscRecorder2")
    rec.InitializeDiscRecorder(unique_id)
    return rec


def list_drives() -> list[Drive]:
    if not available():
        return []
    _, client = _com()
    master = client.Dispatch("IMAPI2.MsftDiscMaster2")
    drives = []
    for i in range(master.Count):
        uid = master.Item(i)
        try:
            rec = _recorder(client, uid)
            paths = list(rec.VolumePathNames or [])
            letter = paths[0].rstrip("\\") if paths else ""
            name = f"{(rec.VendorId or '').strip()} {(rec.ProductId or '').strip()}".strip()
            drives.append(Drive(uid, letter, name or "Grabadora"))
        except Exception:
            continue
    return drives


def media_info(drive: Drive) -> MediaInfo:
    pythoncom, client = _com()
    rec = _recorder(client, drive.unique_id)
    data = client.Dispatch("IMAPI2.MsftDiscFormat2Data")
    try:
        if not data.IsRecorderSupported(rec):
            return MediaInfo(False, message="Esta unidad no puede grabar.")
        data.Recorder = rec
        if not data.IsCurrentMediaSupported(rec):
            # Un regrabable ya grabado y cerrado no admite más datos, pero sí borrarse.
            # El tipo se pregunta (puede ser un DVD-RW) y se mira qué tiene: música o archivos.
            try:
                er = client.Dispatch("IMAPI2.MsftDiscFormat2Erase")
                er.Recorder = rec
                if er.IsCurrentMediaSupported(rec):
                    try:
                        tipo = int(er.CurrentPhysicalMediaType)
                    except Exception:
                        tipo = 0
                    nombre = MEDIA_NAMES.get(tipo, "Disco") if tipo else "disco regrabable"
                    contenido = contenido_disco(Path(drive.letter + "\\")) if drive.letter else ""
                    return MediaInfo(True, kind=nombre, blank=False, writable_cd=tipo in CD_WRITABLE,
                                     rewritable=True, contenido=contenido, message=que_tiene(nombre, contenido))
            except pythoncom.com_error:
                pass
            return MediaInfo(False, message="No hay disco, o el que hay ya está grabado y cerrado. "
                                            "Mete un CD-R virgen.")
        kind = int(data.CurrentPhysicalMediaType)
        blank = bool(data.MediaHeuristicallyBlank)
        free_sectors = int(data.FreeSectorsOnMedia)
    except pythoncom.com_error:
        return MediaInfo(False, message="Introduce un CD-R virgen.")
    info = MediaInfo(
        present=True, kind=MEDIA_NAMES.get(kind, "Disco"), blank=blank,
        writable_cd=kind in CD_WRITABLE, free_bytes=free_sectors * 2048,
        free_seconds=free_sectors / 75.0, rewritable=kind in REWRITABLE,
    )
    if not blank:
        if info.rewritable:
            info.contenido = contenido_disco(Path(drive.letter + "\\")) if drive.letter else ""
            info.message = que_tiene(info.kind, info.contenido)
        else:
            info.message = "El disco no está vacío."
    elif kind not in CD_WRITABLE:
        info.message = f"Hay un {info.kind}; para el coche usa un CD-R."
    return info


SECTORES_1X = 75  # CD: 1x = 75 sectores por segundo


def speed_options(sectors: list[int]) -> list[dict]:
    """Velocidades de la grabadora como opciones «16x», de menor a mayor y sin repetir."""
    out: dict[str, int] = {}
    for v in sorted(int(x) for x in sectors or [] if int(x) > 0):
        out.setdefault(f"{max(1, round(v / SECTORES_1X))}x", v)
    return [{"value": v, "label": k} for k, v in out.items()]


def write_speeds(drive: Drive) -> list[int]:
    """Velocidades que admite la grabadora con el disco que tiene metido (sectores/s). [] si no se sabe."""
    pythoncom, client = _com()
    try:
        rec = _recorder(client, drive.unique_id)
        data = client.Dispatch("IMAPI2.MsftDiscFormat2Data")
        data.Recorder = rec
        return [int(v) for v in (data.SupportedWriteSpeeds or [])]
    except Exception:
        return []


def _set_speed(fmt, speed: int | None, progress) -> None:
    """Fija la velocidad pedida; si la grabadora no la acepta, sigue con la suya y lo dice."""
    if not speed:
        return
    try:
        fmt.SetWriteSpeed(int(speed), False)
    except Exception:
        progress(f"La grabadora no admite {round(speed / SECTORES_1X)}x; usa su velocidad.", 0.01)


def erase(drive: Drive, progress: Callable[[str, float], None] = lambda text, frac: None) -> None:
    """Borrado rápido de un CD-RW (deja el disco virgen para volver a grabarlo)."""
    pythoncom, client = _com()
    rec = _recorder(client, drive.unique_id)
    er = client.Dispatch("IMAPI2.MsftDiscFormat2Erase")
    er.Recorder = rec
    er.ClientName = "ListaCD"
    er.FullErase = False
    progress("Borrando el CD-RW…", 0.02)
    try:
        er.EraseMedia()
    except pythoncom.com_error as exc:
        raise BurnError(f"No se pudo borrar el CD-RW: {_com_msg(exc)}") from exc


def _hglobal_stream(pythoncom, wav_path: Path):
    """Crea un IStream con el PCM del WAV, rellenado hasta un múltiplo de 2352 bytes."""
    with wave.open(str(wav_path), "rb") as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (2, 2, 44100):
            raise BurnError(f"{wav_path.name} no es audio de CD (16 bits, 44,1 kHz, estéreo).")
        stream = pythoncom.CreateStreamOnHGlobal(None, True)
        written = 0
        while chunk := w.readframes(44100 * 10):
            stream.Write(chunk)
            written += len(chunk)
    pad = (-written) % SECTOR_AUDIO
    if pad:
        stream.Write(b"\x00" * pad)
    stream.Seek(0, 0)
    return stream


_REPREPARAR = "Vuelve a preparar los discos (pestaña «2. Discos», «Preparar») y graba otra vez."


def validar_wavs(wavs: list[Path]) -> float:
    """Comprueba TODOS los WAV antes de tocar el disco. Devuelve la duración total (s).

    Un archivo que falte, esté bloqueado o no sea audio de CD a mitad de la grabación dejaría
    el CD-R cerrado con medio disco; así se avisa antes y el CD sigue virgen.
    """
    if not wavs:
        raise BurnError("No hay canciones que grabar. " + _REPREPARAR)
    total = 0.0
    for n, path in enumerate(wavs, 1):
        path = Path(path)
        def mal(problema: str, final: str = _REPREPARAR) -> BurnError:
            return BurnError(f"La canción {n} {problema} («{path.name}»). {final}")
        if not path.is_file():
            raise BurnError(f"Falta la canción {n} en la carpeta del disco («{path.name}»). {_REPREPARAR}")
        try:
            if path.stat().st_size == 0:
                raise mal("está vacía")
            with wave.open(str(path), "rb") as w:
                formato = (w.getnchannels(), w.getsampwidth(), w.getframerate())
                frames = w.getnframes()
        except BurnError:
            raise
        except PermissionError as exc:
            raise mal("está abierta en otro programa (¿un reproductor o el antivirus?)",
                      "Ciérralo y vuelve a pulsar «Grabar».") from exc
        except (OSError, EOFError, wave.Error) as exc:
            raise mal("está dañada y no se puede leer") from exc
        if formato != (2, 2, 44100):
            raise mal("no es audio de CD (16 bits, 44,1 kHz, estéreo)")
        if frames <= 0:
            raise mal("no tiene sonido")
        total += frames / 44100
    return total


def validar_carpeta_mp3(folder: Path) -> int:
    """Comprueba la carpeta de un CD MP3 antes de grabar. Devuelve los bytes de sus canciones."""
    folder = Path(folder)
    if not folder.is_dir():
        raise BurnError(f"No se encuentra la carpeta «{folder.name}». {_REPREPARAR}")
    mp3s = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".mp3")
    if not mp3s:
        raise BurnError(f"En la carpeta «{folder.name}» no hay ninguna canción. {_REPREPARAR}")
    total = 0
    for p in mp3s:
        try:
            size = p.stat().st_size
            if size == 0:
                raise BurnError(f"La canción «{p.name}» está vacía. {_REPREPARAR}")
            with open(p, "rb") as f:
                f.read(1)
        except PermissionError as exc:
            raise BurnError(f"La canción «{p.name}» está abierta en otro programa. "
                            "Ciérralo y vuelve a pulsar «Grabar».") from exc
        except OSError as exc:
            raise BurnError(f"No se puede leer «{p.name}». {_REPREPARAR}") from exc
        total += size
    return total


def burn_audio(
    drive: Drive,
    wavs: list[Path],
    progress: Callable[[str, float], None] = lambda text, frac: None,
    eject: bool = True,
    speed: int | None = None,
) -> None:
    validar_wavs(wavs)  # antes de nada: si algo falla, el disco no se toca
    pythoncom, client = _com()
    rec = _recorder(client, drive.unique_id)
    tao = client.Dispatch("IMAPI2.MsftDiscFormat2TrackAtOnce")
    if not tao.IsRecorderSupported(rec):
        raise BurnError("Esta grabadora no admite CD de audio.")
    tao.Recorder = rec
    tao.ClientName = "ListaCD"
    try:
        tao.PrepareMedia()
    except pythoncom.com_error as exc:
        raise BurnError(f"No se pudo preparar el disco: {_com_msg(exc)}") from exc
    # IMAPI2 solo deja cambiar estas opciones con el disco ya preparado
    try:
        tao.DoNotFinalizeMedia = False  # cerrar el disco: imprescindible para el coche
    except pythoncom.com_error:
        pass  # es el valor por defecto
    _set_speed(tao, speed, progress)
    try:
        for n, wav in enumerate(wavs, 1):
            progress(f"Grabando pista {n} de {len(wavs)}…", (n - 1) / len(wavs))
            stream = _hglobal_stream(pythoncom, wav)
            tao.AddAudioTrack(stream)
            del stream
        progress("Cerrando el disco…", 0.99)
    except pythoncom.com_error as exc:
        raise BurnError(f"Error al grabar: {_com_msg(exc)}") from exc
    except BurnError:
        raise
    except (OSError, EOFError, wave.Error) as exc:  # un archivo que desaparece justo ahora
        raise BurnError(f"No se pudo leer una canción mientras se grababa ({exc}). {_REPREPARAR}") from exc
    finally:
        try:
            tao.ReleaseMedia()
        except Exception:
            pass
    progress("¡Disco grabado!", 1.0)
    if eject:
        _eject(rec)


def iso_volume_name(name: str) -> str:
    """Nombre de volumen válido para IMAPI2: máx. 15 caracteres; en ISO 9660 solo A–Z, 0–9 y _."""
    import re
    import unicodedata

    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().upper()
    plain = re.sub(r"[^A-Z0-9]+", "_", plain).strip("_")
    return plain[:15].rstrip("_") or "LISTACD"


def build_data_image(client, folder: Path, volume_name: str, rec=None):
    fsi = client.Dispatch("IMAPI2FS.MsftFileSystemImage")
    if rec is not None:
        fsi.ChooseImageDefaults(rec)
    else:
        fsi.ChooseImageDefaultsForMediaType(2)  # CD-R
    fsi.FileSystemsToCreate = FS_ISO9660 | FS_JOLIET
    fsi.VolumeName = iso_volume_name(volume_name)
    fsi.Root.AddTree(str(folder), False)
    return fsi.CreateResultImage()


TICK_ESTIMADO = 2.0      # cada cuánto se actualiza la estimación por tiempo (s)
VELOCIDAD_SUPUESTA = 1200  # 16x en sectores/s, si no se sabe la de la grabadora
ARRANQUE_S = 30.0        # calibrar, preparar y cerrar el disco
_ACCION_ESCRIBIENDO, _ACCION_CERRANDO, _ACCION_HECHO = 4, 5, 6


def _minutos(segundos: float) -> int:
    return max(1, math.ceil(segundos / 60))


def texto_estimado(transcurrido: float, total: float) -> tuple[str, float]:
    """Progreso estimado por tiempo cuando la grabadora no informa (nunca pasa del 95 %)."""
    quedan = total - transcurrido
    if quedan <= 0:
        return "Terminando de grabar… (no se ha colgado).", 0.95
    frac = 0.05 + 0.9 * min(1.0, transcurrido / total) if total > 0 else 0.05
    return f"Grabando… quedan unos {_minutos(quedan)} min (no se ha colgado).", min(0.95, frac)


def _texto_evento(args) -> tuple[str, float] | None:
    """Texto y fracción a partir del evento Update de IMAPI2 (IDiscFormat2DataEventArgs)."""
    accion = int(args.CurrentAction)
    if accion == _ACCION_ESCRIBIENDO:
        total = max(1, int(args.SectorCount))
        hecho = min(1.0, max(0.0, (int(args.LastWrittenLba) - int(args.StartLba)) / total))
        quedan = int(args.RemainingTime or 0)
        resto = f" (quedan unos {_minutos(quedan)} min)" if quedan > 0 else ""
        return f"Grabando… {round(hecho * 100)} %{resto}", 0.05 + 0.9 * hecho
    if accion == _ACCION_CERRANDO:
        return "Cerrando el disco… (puede tardar un par de minutos)", 0.97
    if accion == _ACCION_HECHO:
        return None
    return "Preparando la grabadora…", 0.05


def burn_data(
    drive: Drive,
    folder: Path,
    volume_name: str,
    progress: Callable[[str, float], None] = lambda text, frac: None,
    eject: bool = True,
    speed: int | None = None,
) -> None:
    validar_carpeta_mp3(folder)  # antes de tocar el disco
    pythoncom, client = _com()
    rec = _recorder(client, drive.unique_id)

    # El progreso nunca retrocede: llegan a la vez los eventos de IMAPI2 y la estimación por tiempo
    cerrojo, ultimo = threading.Lock(), {"frac": 0.0, "evento": 0.0}

    def avisar(texto: str, frac: float, evento: bool = False) -> None:
        with cerrojo:
            if evento:
                ultimo["evento"] = time.monotonic()
            frac = max(frac, ultimo["frac"])
            ultimo["frac"] = frac
        progress(texto, frac)

    class Eventos:  # DDiscFormat2DataEvents: win32com llama a OnUpdate durante Write()
        def OnUpdate(self, objeto, args):
            try:
                if not hasattr(args, "CurrentAction"):
                    args = client.Dispatch(args)
                res = _texto_evento(args)
                if res:
                    avisar(*res, evento=True)
            except Exception:
                pass

    try:
        data = client.DispatchWithEvents("IMAPI2.MsftDiscFormat2Data", Eventos)
    except Exception:  # sin eventos (p. ej. falta la biblioteca de tipos): queda la estimación
        data = client.Dispatch("IMAPI2.MsftDiscFormat2Data")
    data.Recorder = rec
    data.ClientName = "ListaCD"
    data.ForceMediaToBeClosed = True  # disco cerrado: lo lee cualquier radio
    _set_speed(data, speed, progress)
    avisar("Preparando la imagen del disco…", 0.02)
    try:
        image = build_data_image(client, folder, volume_name, rec)
        try:
            sectores = int(image.TotalBlocks)
        except Exception:
            sectores = 0
        por_segundo = int(speed or 0) or VELOCIDAD_SUPUESTA
        total_s = sectores / por_segundo + ARRANQUE_S
        avisar(f"Grabando… tarda unos {_minutos(total_s)} min (no se ha colgado).", 0.05)
        parar = threading.Event()
        inicio = time.monotonic()

        def estimar():  # solo calcula y avisa: no toca COM (eso es del hilo que graba)
            while not parar.wait(TICK_ESTIMADO):
                if time.monotonic() - ultimo["evento"] < 10:
                    continue  # la grabadora ya informa de verdad
                avisar(*texto_estimado(time.monotonic() - inicio, total_s))

        hilo = threading.Thread(target=estimar, daemon=True)
        hilo.start()
        try:
            data.Write(image.ImageStream)
        finally:
            parar.set()
            hilo.join(timeout=1)
    except pythoncom.com_error as exc:
        raise BurnError(f"Error al grabar: {_com_msg(exc)}") from exc
    progress("¡Disco grabado!", 1.0)
    if eject:
        _eject(rec)


def _eject(rec) -> None:
    try:
        time.sleep(1)
        rec.EjectMedia()
    except Exception:
        pass


def _com_msg(exc) -> str:
    try:
        hr, msg, details, _ = exc.args
        if details and details[2]:
            return str(details[2]).strip()
        return f"{msg} (0x{hr & 0xFFFFFFFF:08X})"
    except Exception:
        return str(exc)


def self_test() -> str:
    """Comprobación sin grabadora (usada en la compilación automática en Windows)."""
    import tempfile

    pythoncom, client = _com()
    master = client.Dispatch("IMAPI2.MsftDiscMaster2")
    out = [f"IMAPI2 OK, grabadoras: {master.Count}"]
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "datos").mkdir()
        (d / "datos" / "01 - Prueba - Canción.mp3").write_bytes(b"\x00" * 5000)
        img = build_data_image(client, d / "datos", "Viaje a la playa (Disco 1) ñ")
        out.append(f"Imagen ISO/Joliet OK: {img.TotalBlocks} bloques")
        wav = d / "t.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2), w.setsampwidth(2), w.setframerate(44100)
            w.writeframes(b"\x01\x00" * 2 * 44100)
        stream = _hglobal_stream(pythoncom, wav)
        size = stream.Stat()[2]
        assert size % SECTOR_AUDIO == 0, size
        out.append(f"Stream de audio OK: {size} bytes")
    client.Dispatch("IMAPI2.MsftDiscFormat2Erase")
    out.append("Borrado de CD-RW disponible")
    return "\n".join(out)
