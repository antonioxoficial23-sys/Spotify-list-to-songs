"""yt-dlp que se actualiza solo (solo en el .exe de Windows).

YouTube cambia a menudo y un yt-dlp de hace unos meses deja de poder descargar. En el .exe, yt-dlp va
congelado dentro del programa; por eso, en segundo plano y sin bloquear el arranque, se mira en PyPI si hay
una versión nueva, se descarga su wheel (comprobando su sha256), se descomprime en
%LOCALAPPDATA%\\ListaCD\\yt-dlp\\<versión> y, en el siguiente arranque, `preparar()` la pone delante en
sys.path antes de que nada importe yt_dlp. Si algo falla, se sigue con el yt-dlp incluido.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import sys
import threading
import zipfile
from pathlib import Path

import requests

from . import __version__
from .config import APP_NAME, _base_cache_dir

PYPI_JSON = "https://pypi.org/pypi/yt-dlp/json"
_estado = {"texto": ""}  # resultado de la última comprobación (para Ajustes)
_cargada: dict[str, str] = {"origen": "incluido"}


def activo() -> bool:
    """Solo en el programa congelado de Windows (en desarrollo se usa el yt-dlp instalado con pip)."""
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def carpeta_por_defecto() -> Path:
    return _base_cache_dir() / APP_NAME / "yt-dlp"


def _tupla(v: str) -> tuple[int, ...] | None:
    if not re.fullmatch(r"\d+(\.\d+)*", v or ""):
        return None
    return tuple(int(x) for x in v.split("."))


def mas_nueva(a: str, b: str) -> bool:
    """¿La versión `a` es más nueva que `b`? (las de yt-dlp son fechas: 2025.11.12)"""
    ta, tb = _tupla(a), _tupla(b)
    return bool(ta and tb and ta > tb)


def _leer(carpeta: Path) -> dict:
    try:
        info = json.loads((carpeta / "actual.json").read_text(encoding="utf-8"))
        return info if isinstance(info, dict) else {}
    except (OSError, ValueError):
        return {}


def preparar(carpeta: Path | None = None, forzar: bool = False) -> Path | None:
    """Al arrancar, antes de importar yt_dlp: antepone en sys.path el yt-dlp descargado (si es válido)."""
    if not (forzar or activo()):
        return None
    carpeta = carpeta or carpeta_por_defecto()
    info = _leer(carpeta)
    # Descargado con otra versión de ListaCD: puede que la nueva traiga un yt-dlp más reciente; se usa el
    # incluido hasta que la próxima comprobación decida
    if not info or info.get("app") != __version__:
        return None
    ruta = carpeta / str(info.get("ruta", ""))
    if not info.get("ruta") or not (ruta / "yt_dlp" / "__init__.py").is_file():
        return None
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))
    _cargada.update(origen="actualizado", version=str(info.get("version", "")))
    return ruta


def version_cargada() -> str:
    try:
        from yt_dlp.version import __version__ as v

        return v
    except Exception:
        return ""


def descripcion(carpeta: Path | None = None, cargada: str | None = None) -> str:
    """«yt-dlp 2025.12.08 (actualizado solo)» para Ajustes y la comprobación interna."""
    v = cargada if cargada is not None else version_cargada()
    origen = "actualizado solo" if _cargada.get("origen") == "actualizado" else "incluido con ListaCD"
    txt = f"yt-dlp {v or '¿?'} ({origen})"
    if _estado["texto"]:
        txt += f". {_estado['texto']}"
    return txt


def comprobar(carpeta: Path | None = None, actual: str | None = None, timeout: float = 20) -> dict:
    """Mira en PyPI si hay un yt-dlp más nuevo que `actual` y, si lo hay, lo deja listo para el próximo
    arranque. Devuelve {ok, nueva, version, message}. Nunca lanza excepciones."""
    carpeta = carpeta or carpeta_por_defecto()
    actual = actual if actual is not None else version_cargada()
    try:
        data = requests.get(PYPI_JSON, timeout=timeout).json()
        version = str(data["info"]["version"])
        if not mas_nueva(version, actual):
            return {"ok": True, "nueva": False, "version": version, "message": "Está al día."}
        whl = next(u for u in data.get("urls", []) if u.get("packagetype") == "bdist_wheel"
                   and str(u.get("filename", "")).endswith("py3-none-any.whl"))
        esperado = str(whl["digests"]["sha256"]).lower()
        r = requests.get(whl["url"], timeout=timeout * 6)
        r.raise_for_status()
        contenido = r.content
        if hashlib.sha256(contenido).hexdigest() != esperado:
            raise ValueError("el archivo descargado no coincide con su sha256")
        carpeta.mkdir(parents=True, exist_ok=True)
        destino, tmp = carpeta / version, carpeta / f"{version}.tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        with zipfile.ZipFile(io.BytesIO(contenido)) as z:
            for nombre in z.namelist():  # nada fuera de la carpeta
                if nombre.startswith(("/", "\\")) or ".." in Path(nombre).parts:
                    raise ValueError(f"ruta no válida en el wheel: {nombre}")
            z.extractall(tmp)
        if not (tmp / "yt_dlp" / "__init__.py").is_file():
            raise ValueError("el wheel no trae yt_dlp")
        shutil.rmtree(destino, ignore_errors=True)
        tmp.rename(destino)
        nuevo = {"version": version, "ruta": version, "sha256": esperado, "app": __version__}
        (carpeta / "actual.json.tmp").write_text(json.dumps(nuevo), encoding="utf-8")
        (carpeta / "actual.json.tmp").replace(carpeta / "actual.json")
        for viejo in carpeta.iterdir():  # versiones anteriores
            if viejo.is_dir() and viejo.name != version:
                shutil.rmtree(viejo, ignore_errors=True)
        return {"ok": True, "nueva": True, "version": version,
                "message": f"Descargada la versión {version}; se usará la próxima vez que abras ListaCD."}
    except Exception as exc:
        return {"ok": False, "nueva": False, "version": "", "message": f"No se pudo comprobar si hay otra versión ({exc})."}


def comprobar_en_segundo_plano() -> None:
    """Sin bloquear el arranque. Solo en el .exe de Windows."""
    if not activo():
        return

    def job():
        r = comprobar()
        if r.get("nueva"):
            _estado["texto"] = r["message"]

    threading.Thread(target=job, daemon=True, name="actualizar-yt-dlp").start()
