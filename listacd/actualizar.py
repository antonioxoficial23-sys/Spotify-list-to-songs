"""yt-dlp que se actualiza solo (solo en el .exe de Windows).

YouTube cambia a menudo y un yt-dlp de hace unos meses deja de poder descargar. En el .exe, yt-dlp va
congelado dentro del programa; por eso, en segundo plano y sin bloquear el arranque, se mira en PyPI si hay
una versión nueva, se descarga su wheel (comprobando su sha256), se descomprime en
%LOCALAPPDATA%\\ListaCD\\yt-dlp\\<versión> y, en el siguiente arranque, `preparar()` la pone delante en
sys.path antes de que nada importe yt_dlp. Si algo falla, se sigue con el yt-dlp incluido.

Red de seguridad (una versión nueva no puede dejar la app sin descargas):
- Se respetan sus dependencias (`requires_dist`, con el extra «default»): las que falten y sean Python
  puro (py3-none-any, como yt-dlp-ejs) se descargan con ella; si falta algo que no lo es, no se actualiza.
- Antes de activarla se arranca en otro proceso (`--probar-ytdlp`): si no importa bien, no se activa.
- Si con ella fallan las primeras descargas (sin ningún acierto), se apunta como mala y en el próximo
  arranque se vuelve al yt-dlp incluido. Las versiones malas no se vuelven a descargar.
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
PYPI_PROYECTO = "https://pypi.org/pypi/{nombre}/json"
PYPI_VERSION = "https://pypi.org/pypi/{nombre}/{version}/json"
FALLOS_PARA_VOLVER = 3  # descargas fallidas seguidas, sin ningún acierto, para volver a la incluida
# Extras de yt-dlp que trae ListaCD (requirements.txt)
EXTRAS = ("default", "curl-cffi") if sys.platform == "win32" else ("default",)
MODULO = {"pycryptodomex": "Cryptodome", "brotli": "brotli", "curl-cffi": "curl_cffi"}
_descargas = {"ok": 0, "fallos": 0}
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


def malas(carpeta: Path | None = None) -> list[str]:
    """Versiones que fallaron (al probarlas o en las primeras descargas): no se usan ni se descargan."""
    try:
        v = json.loads(((carpeta or carpeta_por_defecto()) / "malas.json").read_text(encoding="utf-8"))
        return [str(x) for x in v] if isinstance(v, list) else []
    except (OSError, ValueError):
        return []


def _marcar_mala(carpeta: Path, version: str) -> None:
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        lista = malas(carpeta)
        if version and version not in lista:
            lista.append(version)
        (carpeta / "malas.json.tmp").write_text(json.dumps(lista[-20:]), encoding="utf-8")
        (carpeta / "malas.json.tmp").replace(carpeta / "malas.json")
        info = _leer(carpeta)
        if info.get("version") == version:
            (carpeta / "actual.json").unlink(missing_ok=True)
    except OSError:
        pass


def preparar(carpeta: Path | None = None, forzar: bool = False, probar: bool | None = None) -> Path | None:
    """Al arrancar, antes de importar yt_dlp: antepone en sys.path el yt-dlp descargado (si es válido).

    `probar` (por defecto, en el .exe): lo importa ya; si no arranca, se quita, se apunta como mala y
    se sigue con el incluido.
    """
    if not (forzar or activo()):
        return None
    probar = activo() if probar is None else probar
    carpeta = carpeta or carpeta_por_defecto()
    info = _leer(carpeta)
    if info and str(info.get("version", "")) in malas(carpeta):
        return None
    # Descargado con otra versión de ListaCD: puede que la nueva traiga un yt-dlp más reciente; se usa el
    # incluido hasta que la próxima comprobación decida
    if not info or info.get("app") != __version__:
        return None
    ruta = carpeta / str(info.get("ruta", ""))
    if not info.get("ruta") or not (ruta / "yt_dlp" / "__init__.py").is_file():
        return None
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))
    if probar:
        try:
            import yt_dlp  # noqa: F401

            assert hasattr(yt_dlp, "YoutubeDL")
        except Exception:
            sys.path.remove(str(ruta))
            for m in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.")]:
                sys.modules.pop(m, None)
            _marcar_mala(carpeta, str(info.get("version", "")))
            _estado["texto"] = "La versión nueva de yt-dlp no arrancaba; se usa la incluida con ListaCD."
            return None
    _cargada.update(origen="actualizado", version=str(info.get("version", "")))
    return ruta


def anotar_descarga(ok: bool) -> None:
    """Lo llama cada descarga. Si con el yt-dlp actualizado fallan las primeras sin ningún acierto,
    se apunta como malo: el próximo arranque usa el incluido."""
    if _cargada.get("origen") != "actualizado" or _descargas["ok"]:
        return
    if ok:
        _descargas["ok"] += 1
        return
    _descargas["fallos"] += 1
    if _descargas["fallos"] == FALLOS_PARA_VOLVER:
        _marcar_mala(carpeta_por_defecto(), str(_cargada.get("version", "")))
        _estado["texto"] = ("La versión nueva de yt-dlp está fallando; la próxima vez que abras ListaCD "
                            "se usará la incluida.")


def _modulo(nombre: str) -> str:
    return MODULO.get(nombre.lower(), nombre.lower().replace("-", "_").replace(".", "_"))


def version_instalada(nombre: str) -> str | None:
    """Versión de una dependencia que ya trae ListaCD; "" = está pero no se sabe cuál; None = no está."""
    import importlib
    import importlib.metadata as md

    try:
        return md.version(nombre)
    except Exception:
        pass
    try:
        mod = importlib.import_module(_modulo(nombre))
    except Exception:
        return None
    v = getattr(mod, "__version__", "") or getattr(getattr(mod, "version", None), "version", "")
    return str(v) if isinstance(v, str) else ""


def _faltan(requires: list[str] | None) -> list:
    """Dependencias (packaging.Requirement) que pide la versión nueva y no trae ListaCD."""
    from packaging.requirements import Requirement

    out = []
    for texto in requires or []:
        req = Requirement(texto)
        if req.marker and not any(req.marker.evaluate({"extra": e}) for e in EXTRAS):
            continue
        v = version_instalada(req.name)
        if v is None:
            out.append(req)
        elif v == "":
            if str(req.specifier):
                out.append(req)
        elif str(req.specifier) and not req.specifier.contains(v, prereleases=True):
            out.append(req)
    return out


def _wheel_puro(data: dict) -> dict | None:
    return next((u for u in data.get("urls", []) if u.get("packagetype") == "bdist_wheel"
                 and re.search(r"-py(2\.)?py3-none-any\.whl$|-py3-none-any\.whl$", str(u.get("filename", "")))),
                None)


def _bajar_wheel(whl: dict, timeout: float) -> bytes:
    esperado = str(whl["digests"]["sha256"]).lower()
    r = requests.get(whl["url"], timeout=timeout * 6)
    r.raise_for_status()
    if hashlib.sha256(r.content).hexdigest() != esperado:
        raise _NoSePuede("el archivo descargado no coincide con su huella (sha256)")
    return r.content


def _extraer(contenido: bytes, destino: Path) -> None:
    with zipfile.ZipFile(io.BytesIO(contenido)) as z:
        for nombre in z.namelist():  # nada fuera de la carpeta
            if nombre.startswith(("/", "\\")) or ".." in Path(nombre).parts:
                raise _NoSePuede("el paquete descargado trae rutas no válidas")
        z.extractall(destino)


class _NoSePuede(Exception):
    """Motivo (en español) por el que no se actualiza."""


def _dependencia(req, timeout: float) -> tuple[bytes, str]:
    """Wheel puro de una dependencia que falta. Lanza _NoSePuede si no lo hay."""
    pins = [s.version for s in req.specifier if s.operator in ("==", "===") and "*" not in s.version]
    url = (PYPI_VERSION.format(nombre=req.name, version=pins[0]) if pins
           else PYPI_PROYECTO.format(nombre=req.name))
    r = requests.get(url, timeout=timeout)
    if getattr(r, "status_code", 200) >= 400:
        raise _NoSePuede(f"necesita {req.name}, que no se encuentra")
    data = r.json()
    version = str(data["info"]["version"])
    whl = _wheel_puro(data)
    if not whl or (str(req.specifier) and not req.specifier.contains(version, prereleases=True)):
        raise _NoSePuede(f"necesita {req.name}, que no se puede añadir sin reinstalar ListaCD")
    return _bajar_wheel(whl, timeout), req.name


def comando_prueba(ruta: Path, version: str, modulos: list[str]) -> list[str]:
    extra = [str(ruta), version, *modulos]
    if getattr(sys, "frozen", False):
        return [sys.executable, "--probar-ytdlp", *extra]
    return [sys.executable, "-m", "listacd", "--probar-ytdlp", *extra]


def probar_en_otro_proceso(ruta: Path, version: str, modulos: list[str] = (), timeout: float = 90) -> bool:
    """Arranca el yt-dlp de `ruta` en un proceso aparte (sin tocar el de esta app)."""
    from .config import run

    try:
        r = run(comando_prueba(ruta, version, list(modulos)), timeout=timeout,
                cwd=str(Path(__file__).resolve().parent.parent))
    except Exception:
        return False
    return r.returncode == 0 and f"OK {version}" in (r.stdout or "")


def probar_aqui(ruta: str, version: str, modulos: list[str]) -> int:
    """Lo que hace el proceso de prueba (`ListaCD --probar-ytdlp RUTA VERSIÓN [MÓDULOS…]`)."""
    import importlib

    sys.path.insert(0, ruta)
    try:
        import yt_dlp
        from yt_dlp.version import __version__ as v

        assert Path(yt_dlp.__file__).resolve().is_relative_to(Path(ruta).resolve()), "no es la descargada"
        assert hasattr(yt_dlp, "YoutubeDL"), "no trae YoutubeDL"
        assert v == version, f"versión {v}"
        for m in modulos:
            importlib.import_module(m)
    except BaseException as exc:  # noqa: BLE001  (cualquier cosa = no vale)
        print(f"MAL {exc!r}")
        return 1
    print(f"OK {v}")
    return 0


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
    sigue = "Se sigue con la que trae ListaCD."
    tmp = None
    version = ""
    try:
        data = requests.get(PYPI_JSON, timeout=timeout).json()
        version = str(data["info"]["version"])
        if not mas_nueva(version, actual):
            return {"ok": True, "nueva": False, "version": version, "message": "Está al día."}
        if version in malas(carpeta):
            return {"ok": True, "nueva": False, "version": version,
                    "message": f"La versión {version} de yt-dlp falló aquí; {sigue[0].lower() + sigue[1:]}"}
        whl = _wheel_puro(data)
        if not whl:
            raise _NoSePuede("no hay un paquete que se pueda añadir")
        try:
            faltan = _faltan(data["info"].get("requires_dist"))
        except ImportError:
            raise _NoSePuede("no se pueden comprobar las piezas que necesita") from None
        contenido = _bajar_wheel(whl, timeout)
        extras = [_dependencia(req, timeout) for req in faltan]
        carpeta.mkdir(parents=True, exist_ok=True)
        destino, tmp = carpeta / version, carpeta / f"{version}.tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        _extraer(contenido, tmp)
        for dep, _nombre in extras:
            _extraer(dep, tmp)
        if not (tmp / "yt_dlp" / "__init__.py").is_file():
            raise _NoSePuede("el paquete no trae yt-dlp")
        if not probar_en_otro_proceso(tmp, version, [_modulo(n) for _d, n in extras]):
            _marcar_mala(carpeta, version)
            shutil.rmtree(tmp, ignore_errors=True)
            return {"ok": False, "nueva": False, "version": version,
                    "message": f"La versión {version} de yt-dlp no arranca bien. {sigue}"}
        shutil.rmtree(destino, ignore_errors=True)
        tmp.rename(destino)
        nuevo = {"version": version, "ruta": version, "sha256": str(whl["digests"]["sha256"]).lower(),
                 "app": __version__}
        (carpeta / "actual.json.tmp").write_text(json.dumps(nuevo), encoding="utf-8")
        (carpeta / "actual.json.tmp").replace(carpeta / "actual.json")
        for viejo in carpeta.iterdir():  # versiones anteriores
            if viejo.is_dir() and viejo.name != version:
                shutil.rmtree(viejo, ignore_errors=True)
        return {"ok": True, "nueva": True, "version": version,
                "message": f"Descargada la versión {version}; se usará la próxima vez que abras ListaCD."}
    except _NoSePuede as exc:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
        return {"ok": False, "nueva": False, "version": version,
                "message": f"No se ha actualizado yt-dlp: {exc}. {sigue}"}
    except Exception:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
        return {"ok": False, "nueva": False, "version": "",
                "message": f"No se pudo comprobar si hay otra versión de yt-dlp. {sigue}"}


def comprobar_en_segundo_plano() -> None:
    """Sin bloquear el arranque. Solo en el .exe de Windows."""
    if not activo():
        return

    def job():
        r = comprobar()
        if r.get("nueva"):
            _estado["texto"] = r["message"]

    threading.Thread(target=job, daemon=True, name="actualizar-yt-dlp").start()
