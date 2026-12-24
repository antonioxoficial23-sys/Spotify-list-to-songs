"""Genera listacd/web/app.css a partir de los bocetos aprobados (docs/bocetos/*/index.html).

Las reglas comunes (variables, cuerpo, barra superior, pestañas) quedan globales; el resto de cada
boceto se encierra en su vista (#v-lista, #v-discos) para que los nombres de clase no choquen.
Uso: python tools/fusionar_css.py  (después se añaden listacd/web/extra.css y, la última, marca.css).
"""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# Lo que ya define extra.css para toda la app (un solo sistema de botón y un solo mapa de discos):
# esas reglas de los bocetos se descartan para que no haya dos versiones del mismo componente.
DESCARTAR = re.compile(r"\.btn(?![-\w])|\.primario|\.cd-cab|\.pistas|\.cd\.corto")
# Colores sueltos de los bocetos → tokens (prueba: tools/comprobar_css.py)
HEX_A_TOKEN = [
    (re.compile(r"(?<![-\w])color:#fff\b", re.I), "color:var(--sobre-acento)"),
    (re.compile(r"#fff\b", re.I), "var(--superficie)"),
    (re.compile(r"#FDF9F0\b", re.I), "var(--aviso-suave)"),
    (re.compile(r"#B88A2E\b", re.I), "var(--aviso-marca)"),
    (re.compile(r"#9C7A2E\b", re.I), "var(--aviso-marca)"),
    (re.compile(r"#4A3500\b", re.I), "var(--aviso-hondo)"),
    (re.compile(r"#F7F9FA\b", re.I), "var(--lateral)"),
]
COMUNES = re.compile(r"^(:root|\*|html|body|\.barra|\.marca|\.tab|\.btn-q|\.sep|:focus-visible|\.num|button|\.sr)\b")


def css_de(html: str) -> str:
    return html[html.index("<style>") + 7:html.index("</style>")]


def bloques(css: str):
    """Divide en (cabecera, cuerpo) de primer nivel, respetando llaves anidadas."""
    i, out = 0, []
    while True:
        a = css.find("{", i)
        if a < 0:
            break
        cab = css[i:a].strip()
        nivel, j = 1, a + 1
        while nivel:
            nivel += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        out.append((cab, css[a + 1:j - 1]))
        i = j
    return out


def quitar_comentarios(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def ambito(css: str, vista: str, comunes: bool) -> str:
    """comunes=True: solo las reglas comunes, sin prefijo. False: solo las de la vista, con prefijo."""
    res = []
    for cab, cuerpo in bloques(quitar_comentarios(css)):
        if cab.startswith("@media") or cab.startswith("@supports"):
            dentro = ambito(cuerpo, vista, comunes)
            if dentro.strip():
                res.append(f"{cab}{{\n{dentro}}}")
            continue
        if cab.startswith("@"):
            if comunes:
                res.append(f"{cab}{{{cuerpo}}}")
            continue
        sels = []
        for s in (x.strip() for x in cab.split(",")):
            if s.startswith("body[data-estado"):
                if not comunes:
                    sels.append(s.replace("body[data-estado", f"{vista}[data-estado", 1))
            elif s.startswith("body") or s.startswith("html") or s.startswith(":root"):
                continue  # el cuerpo y las variables los define extra.css / la raíz
            elif COMUNES.match(s):
                if comunes:
                    sels.append(s)
            elif not comunes and not DESCARTAR.search(s):
                sels.append(f"{vista} {s}")
        if sels:
            cuerpo = cuerpo.strip()
            for patron, token in HEX_A_TOKEN:
                cuerpo = patron.sub(token, cuerpo)
            res.append(f"{', '.join(sels)}{{{cuerpo}}}")
    return "\n".join(res) + "\n"


def main():
    lista = css_de((RAIZ / "docs/bocetos/lista/index.html").read_text(encoding="utf-8"))
    discos = css_de((RAIZ / "docs/bocetos/discos/index.html").read_text(encoding="utf-8"))
    raiz = re.search(r":root\{.*?\}", discos, re.S).group(0)  # la de Discos incluye --lateral
    partes = [
        "/* Generado por tools/fusionar_css.py desde docs/bocetos. No editar a mano: usa extra.css. */",
        raiz,
        "/* ---- Común ---- */", ambito(lista, "", True),
        "/* ---- Pestaña «1. Lista» ---- */", ambito(lista, "#v-lista", False),
        "/* ---- Pestaña «2. Discos» ---- */", ambito(discos, "#v-discos", False),
    ]
    extra = RAIZ / "listacd/web/extra.css"
    if extra.exists():
        partes += ["/* ---- extra.css ---- */", extra.read_text(encoding="utf-8")]
    marca = RAIZ / "listacd/web/marca.css"  # capa de identidad (docs/marca.md): siempre la última
    if marca.exists():
        partes += ["/* ---- marca.css ---- */", marca.read_text(encoding="utf-8")]
    (RAIZ / "listacd/web/app.css").write_text("\n".join(partes), encoding="utf-8")
    print("app.css:", sum(len(p.splitlines()) for p in partes), "líneas")


if __name__ == "__main__":
    sys.exit(main())
