"""Comprueba que la hoja de estilos siga un solo sistema (lo usan tests/test_css.py y la skill diseno-listacd).

- Ningún color hexadecimal fuera de un bloque `:root` (todos los colores son tokens).
- Ninguna regla repetida con el mismo selector exacto en el mismo ámbito (sin capas duplicadas).
- Ni rastro de los sistemas de botón antiguos (.b, .b.p, .ex-b, .primario-sm): solo `.btn`.
Uso: python tools/comprobar_css.py  → imprime los problemas y sale con 1 si hay alguno.
"""
import re
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "listacd" / "web"
HOJAS = ["app.css", "extras.css", "anim/anim.css"]
HEX = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
BOTON_VIEJO = re.compile(r"(?<![-\w])\.(b|ex-b|primario-sm)(?![-\w])")
CLASE_VIEJA = re.compile(r'class="(?:[^"]* )?(b|ex-b|primario-sm)(?: [^"]*)?"')


def _sin_comentarios(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def reglas(css: str, ambito: str = ""):
    """(ámbito, selector, cuerpo) de cada regla, entrando en @media/@supports."""
    i = 0
    while True:
        a = css.find("{", i)
        if a < 0:
            return
        cab = css[i:a].strip()
        nivel, j = 1, a + 1
        while nivel:
            nivel += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        cuerpo = css[a + 1:j - 1]
        if cab.startswith(("@media", "@supports")):
            yield from reglas(cuerpo, cab)
        elif not cab.startswith("@"):
            yield ambito, re.sub(r"\s+", " ", cab), cuerpo
        i = j


def problemas() -> list[str]:
    out = []
    for nombre in HOJAS:
        css = _sin_comentarios((WEB / nombre).read_text(encoding="utf-8"))
        rs = list(reglas(css))
        for amb, sel, cuerpo in rs:
            if sel == ":root":
                continue
            for h in HEX.findall(cuerpo):
                out.append(f"{nombre}: color suelto {h} en «{sel}» (usa un token de :root)")
            if BOTON_VIEJO.search(sel):
                out.append(f"{nombre}: sistema de botón antiguo en «{sel}» (usa .btn)")
        if nombre == "app.css":  # extra.css y marca.css (lo escrito a mano encima de los bocetos): sin reglas repetidas
            for capa in ("extra.css", "marca.css"):
                if not (WEB / capa).exists():
                    continue
                txt = _sin_comentarios((WEB / capa).read_text(encoding="utf-8"))
                cuenta = Counter((amb, sel) for amb, sel, _ in reglas(txt) if sel != ":root")
                out += [f"{capa}: «{sel}» definido {n} veces{' en ' + amb if amb else ''}" for (amb, sel), n in cuenta.items() if n > 1]
    for nombre in ["index.html", "app.js", "listas.js", "extras.js"]:
        txt = (WEB / nombre).read_text(encoding="utf-8")
        for m in CLASE_VIEJA.finditer(txt):
            out.append(f"{nombre}: clase de botón antigua «{m.group(1)}» (usa btn)")
        for m in re.finditer(r'style="([^"]*)"', txt):
            if HEX.search(m.group(1)):
                out.append(f"{nombre}: color suelto en style=\"{m.group(1)[:40]}\"")
    return out


def main() -> int:
    ps = problemas()
    for p in ps:
        print(p)
    print("CSS: OK" if not ps else f"CSS: {len(ps)} problemas")
    return 1 if ps else 0


if __name__ == "__main__":
    sys.exit(main())
