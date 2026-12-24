"""La hoja de estilos sigue un solo sistema: colores por tokens, sin reglas repetidas, un solo botón."""
import importlib.util
from pathlib import Path


def _modulo():
    ruta = Path(__file__).resolve().parent.parent / "tools" / "comprobar_css.py"
    spec = importlib.util.spec_from_file_location("comprobar_css", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_css_sin_colores_sueltos_ni_duplicados():
    assert _modulo().problemas() == []


def test_detecta_un_color_suelto():
    m = _modulo()
    reglas = list(m.reglas(":root{--a:#fff}.x{color:#123456}@media (x){.y{color:var(--a)}}"))
    assert [(s, "#123456" in c) for _, s, c in reglas] == [(":root", False), (".x", True), (".y", False)]
