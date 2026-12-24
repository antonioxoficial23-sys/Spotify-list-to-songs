"""Rutas, binarios incluidos y ajustes guardados del usuario."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

APP_NAME = "ListaCD"


def _base_config_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def _base_cache_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")


def config_dir() -> Path:
    d = _base_config_dir() / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def cache_dir() -> Path:
    d = Path(os.environ.get("LISTACD_CACHE") or _base_cache_dir() / APP_NAME / "originales")
    d.mkdir(parents=True, exist_ok=True)
    return d


def cache_size() -> int:
    return sum(p.stat().st_size for p in cache_dir().glob("*") if p.is_file())


# Se borran con la caché: qué vídeo es cada canción (si YouTube dio uno equivocado, «Vaciar» lo arregla)
# y los tramos de SponsorBlock (la comunidad los va mejorando). El volumen medido y los archivos propios
# que eligió el usuario se conservan.
BORRAR_CON_CACHE = {"coincidencias.json", "sponsorblock.json"}


def clear_cache() -> None:
    """Borra los audios originales y las coincidencias (no el volumen medido ni los archivos propios)."""
    for p in cache_dir().glob("*"):
        if p.is_file() and (p.suffix != ".json" or p.name in BORRAR_CON_CACHE):
            try:
                p.unlink()
            except OSError:
                pass


def default_output_dir() -> str:
    music = Path.home() / "Music"
    return str((music if music.exists() else Path.home()) / APP_NAME)


def resource_dir() -> Path:
    """Carpeta con los recursos del programa (dentro del .exe o del código fuente)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def find_binary(name: str) -> str | None:
    """Busca primero el binario incluido con la app (bin/) y luego en el PATH."""
    exe = f"{name}.exe" if sys.platform == "win32" else name
    for d in (resource_dir() / "bin", Path(sys.executable).parent / "bin"):
        if (d / exe).exists():
            return str(d / exe)
    return shutil.which(name)


def open_path(path: Path) -> None:
    """Abre una carpeta en el explorador del sistema."""
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


# En Windows evita que se abra una ventana negra por cada llamada a ffmpeg
NO_WINDOW = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **NO_WINDOW, **kw
    )


@dataclass
class Settings:
    client_id: str = ""
    client_secret: str = ""
    output_dir: str = ""
    mode: str = "audio"  # "audio" (CD de audio) | "mp3" (CD de MP3)
    normalize: bool = True
    cookies_browser: str = ""  # "", "firefox", "chrome", "edge"…
    discogs_token: str = ""  # opcional: más carátulas (https://www.discogs.com/settings/developers)
    cover_web: bool = True  # carátulas: buscar también imágenes en internet (DuckDuckGo/Bing)
    burn_speed: int = 0  # velocidad de grabación en sectores/s (CD: 1x = 75); 0 = la que elija la grabadora
    ia_provider: str = "openai"  # portada con IA (solo listas propias): servicio y clave del usuario
    ia_key: str = ""
    workers: int = 6  # «Conversiones a la vez» (las descargas y búsquedas van en turnos fijos: core.DOWNLOAD_SLOTS/SEARCH_SLOTS)
    volumen: str = "normal"  # nivel al igualar: "suave" | "normal" | "fuerte" (listacd.sonido.NIVELES)
    respetar_album: bool = False  # misma ganancia para las canciones del mismo álbum
    sin_silencios: bool = True  # recortar silencios largos al principio y al final de cada canción
    fundido: bool = False  # fundido de salida corto al final de cada canción
    quitar_intros: bool = True  # cortar intros/finales de videoclip (SponsorBlock «music_offtopic»)
    version: int = 0  # formato del archivo de ajustes

    @classmethod
    def path(cls) -> Path:
        return config_dir() / "ajustes.json"

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        try:
            data = json.loads(cls.path().read_text(encoding="utf-8"))
            for f in fields(cls):
                if f.name in data:
                    setattr(s, f.name, data[f.name])
        except (OSError, ValueError):
            pass
        s.client_id = s.client_id or os.environ.get("SPOTIFY_CLIENT_ID", "")
        s.client_secret = s.client_secret or os.environ.get("SPOTIFY_CLIENT_SECRET", "")
        s.output_dir = s.output_dir or default_output_dir()
        if s.version < 2:  # ajustes de versiones antiguas: 4 era el valor por defecto
            if s.workers == 4:
                s.workers = 6
            s.version = 2
        return s

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
