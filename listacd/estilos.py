"""Portadas generadas en local para listas propias (sin internet), en varios estilos.

Cada estilo dibuja la delantera (120 × 120 mm a 300 ppp) con el título de la lista. Los colores salen
de las portadas de sus canciones (colores dominantes); sin portadas, del propio título, así cada lista
tiene siempre los mismos. Se dibuja al doble de tamaño y se reduce: bordes suaves al imprimir. Los
degradados llevan un poco de grano para que la impresora no haga escalones.
"""

from __future__ import annotations

import colorsys
import datetime as _dt
import hashlib
import math
import random
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from .inlay import FRONT_PX

K = 2  # se dibuja al doble y se reduce (antialiasing de formas)
W, H = FRONT_PX[0] * K, FRONT_PX[1] * K

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]


@dataclass(frozen=True)
class Estilo:
    clave: str
    nombre: str
    nota: str


ESTILOS = [
    Estilo("mosaico", "Mosaico", "Las portadas de sus canciones, con el nombre de la lista."),
    Estilo("degradado", "Degradado", "Degradado con los colores de sus portadas."),
    Estilo("casete", "Casete", "Cinta de casete de las de antes, escrita a mano."),
    Estilo("rotulador", "Rotulador", "Un CD plateado escrito con rotulador."),
    Estilo("carretera", "Carretera", "Para viajes: carretera al atardecer y cartel con el nombre."),
]
POR_CLAVE = {e.clave: e for e in ESTILOS}

# ------------------------------------------------------------------ fuentes
_FAMILIAS = {
    "negrita": ["segoeuib.ttf", "arialbd.ttf", "Inter-Bold.otf", "DejaVuSans-Bold.ttf"],
    "fina": ["segoeui.ttf", "arial.ttf", "Inter-Regular.otf", "DejaVuSans.ttf"],
    "mano": ["Inkfree.ttf", "segoepr.ttf", "comic.ttf", "FreeSerifItalic.ttf", "DejaVuSerif-Italic.ttf",
             "DejaVuSans-Oblique.ttf"],
    "senal": ["bahnschrift.ttf", "arialbd.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"],
    "maquina": ["consolab.ttf", "courbd.ttf", "DejaVuSansMono-Bold.ttf", "LiberationMono-Bold.ttf"],
}


@lru_cache(maxsize=128)
def fuente(familia: str, size: int) -> ImageFont.FreeTypeFont:
    for name in _FAMILIAS.get(familia, _FAMILIAS["negrita"]):
        try:
            f = ImageFont.truetype(name, size)
        except OSError:
            continue
        if name == "bahnschrift.ttf":  # fuente variable: la de los carteles de carretera, en negrita
            try:
                f.set_variation_by_name("Bold")
            except Exception:
                pass
        return f
    return ImageFont.load_default(size)


def _ancho(d: ImageDraw.ImageDraw, t: str, f) -> int:
    return int(d.textlength(t, font=f))


def _recortar(d, t: str, f, max_w: int) -> str:
    if _ancho(d, t, f) <= max_w:
        return t
    while t and _ancho(d, t + "…", f) > max_w:
        t = t[:-1]
    return t.rstrip() + "…"


def ajustar(d, texto: str, familia: str, max_w: int, max_h: int, size: int, max_lineas: int = 3,
            interlinea: float = 1.08) -> tuple[list[str], ImageFont.FreeTypeFont, int]:
    """Parte el texto en líneas y baja la letra hasta que quepa en max_w × max_h."""
    texto = " ".join((texto or "").split())
    minimo = max(14, size // 5)
    while size > minimo:
        f = fuente(familia, size)
        lineas, actual = [], ""
        for palabra in texto.split():
            prueba = f"{actual} {palabra}".strip()
            if _ancho(d, prueba, f) <= max_w or not actual:
                actual = prueba
            else:
                lineas.append(actual)
                actual = palabra
        lineas.append(actual)
        paso = int(size * interlinea)
        if len(lineas) <= max_lineas and paso * len(lineas) <= max_h and all(_ancho(d, x, f) <= max_w for x in lineas):
            return lineas, f, paso
        size -= max(2, size // 14)
    f = fuente(familia, minimo)
    lineas = []
    resto = texto
    while resto and len(lineas) < max_lineas:  # muy largo: líneas recortadas con «…»
        corte = _recortar(d, resto, f, max_w)
        lineas.append(corte)
        resto = resto[len(corte.rstrip("…")):].strip() if corte.endswith("…") else ""
    if resto and lineas:
        lineas[-1] = _recortar(d, lineas[-1] + "…" * 2, f, max_w)
    return lineas, f, int(minimo * interlinea)


# ------------------------------------------------------------------ colores
def luminancia(c) -> float:
    def lin(x):
        x /= 255
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = c[:3]
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def color_texto(fondo) -> tuple[int, int, int]:
    """Blanco sobre fondos oscuros; casi negro sobre claros (el que más contraste dé)."""
    lum = luminancia(fondo)
    blanco, negro = 1.05 / (lum + 0.05), (lum + 0.05) / (luminancia((22, 24, 28)) + 0.05)
    return (255, 255, 255) if blanco >= negro else (22, 24, 28)


def _hsv(c):
    return colorsys.rgb_to_hsv(*(x / 255 for x in c))


def _rgb(h, s, v):
    return tuple(int(round(x * 255)) for x in colorsys.hsv_to_rgb(h % 1, max(0, min(1, s)), max(0, min(1, v))))


def mezclar(a, b, t: float):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def _dist(a, b) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _semilla(texto: str) -> int:
    return int(hashlib.md5((texto or "ListaCD").encode("utf-8")).hexdigest()[:8], 16)


def colores(imgs, n: int = 5, semilla: str = "") -> list[tuple[int, int, int]]:
    """Colores dominantes de las portadas (los más presentes y vivos, distintos entre sí).

    Sin portadas, una paleta armoniosa que depende solo del texto `semilla` (el título)."""
    imgs = [i for i in (imgs or []) if i is not None]
    out: list[tuple[int, int, int]] = []
    if imgs:
        tira = Image.new("RGB", (48 * len(imgs), 48))
        for k, im in enumerate(imgs):
            tira.paste(im.convert("RGB").resize((48, 48)), (48 * k, 0))
        q = tira.quantize(colors=16, method=Image.Quantize.MEDIANCUT)
        pal = q.getpalette() or []
        cand = []
        for cuenta, idx in q.getcolors() or []:
            c = tuple(pal[idx * 3: idx * 3 + 3])
            _, s, v = _hsv(c)
            cand.append((cuenta * (0.35 + s) * (0.35 + min(v, 0.85)), c))
        cand.sort(reverse=True)
        for _, c in cand:
            if all(_dist(c, o) > 70 for o in out):
                out.append(c)
            if len(out) == n:
                break
    if not out:
        h = (_semilla(semilla) % 360) / 360
        out = [_rgb(h, 0.62, 0.62)]
    base_h, base_s, base_v = _hsv(out[0])
    k = 1
    while len(out) < n:  # completa con tonos vecinos del principal
        paso = (0.09, -0.11, 0.5, 0.2, -0.24)[(k - 1) % 5]
        out.append(_rgb(base_h + paso, 0.45 + 0.1 * (k % 3), 0.45 + 0.15 * (k % 3)))
        k += 1
    return out[:n]


# ------------------------------------------------------------------ ayudas de dibujo
def _u(x: float) -> int:
    return int(round(x * K))


@lru_cache(maxsize=4)
def _tesela_ruido(sigma: float) -> Image.Image:
    """Ruido fijo (siempre el mismo: misma lista, misma imagen) de 256 × 256 alrededor de gris medio."""
    rnd = random.Random(7)
    datos = bytes(max(0, min(255, int(round(rnd.gauss(128, sigma))))) for _ in range(256 * 256))
    return Image.frombytes("L", (256, 256), datos)


def _grano(im: Image.Image, sigma: float = 7) -> Image.Image:
    t = _tesela_ruido(sigma)
    ruido = Image.new("L", im.size)
    for x in range(0, im.width, 256):
        for y in range(0, im.height, 256):
            ruido.paste(t, (x, y))
    return ImageChops.overlay(im, Image.merge("RGB", [ruido] * 3))


def _lineal(size, c1, c2, angulo: float = 0) -> Image.Image:
    """Degradado de c1 a c2 (ángulo en grados; 0 = de arriba abajo)."""
    g = Image.linear_gradient("L").resize((512, 512))
    if angulo:
        g = g.rotate(angulo, resample=Image.BICUBIC, expand=True)
        w, h = g.size
        g = g.crop(((w - 362) // 2, (h - 362) // 2, (w + 362) // 2, (h + 362) // 2))
    g = g.resize(size, Image.BICUBIC)
    return Image.composite(Image.new("RGB", size, c2), Image.new("RGB", size, c1), g)


def _reducir(im: Image.Image) -> Image.Image:
    return _grano(im.resize(FRONT_PX, Image.LANCZOS), 5)


def _texto_girado(base: Image.Image, xy, texto: str, f, color, angulo: float) -> None:
    """Pega un texto girado con el centro en xy."""
    d0 = ImageDraw.Draw(base)
    box = d0.textbbox((0, 0), texto, font=f)
    w, h = box[2] - box[0] + 40, box[3] - box[1] + 40
    capa = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(capa).text((20 - box[0], 20 - box[1]), texto, font=f, fill=(*color, 255))
    capa = capa.rotate(angulo, resample=Image.BICUBIC, expand=True)
    base.alpha_composite(capa, (int(xy[0] - capa.width / 2), int(xy[1] - capa.height / 2)))


def _sombra_texto(d, xy, texto, f, color, sombra=(0, 0, 0), off=3):
    d.text((xy[0] + _u(off), xy[1] + _u(off)), texto, font=f, fill=sombra)
    d.text(xy, texto, font=f, fill=color)


def alto_bloque(lineas, f, paso) -> int:
    asc, desc = f.getmetrics()
    return asc + desc + paso * (len(lineas) - 1)


def bloque(d, x, y, lineas, f, paso, color, sombra=None, anchor="ls") -> int:
    """Dibuja las líneas con la parte de arriba en y; devuelve la y de abajo (sin solapes)."""
    asc, desc = f.getmetrics()
    base = y + asc
    for ln in lineas:
        if sombra:
            d.text((x + _u(3), base + _u(3)), ln, font=f, fill=sombra, anchor=anchor)
        d.text((x, base), ln, font=f, fill=color, anchor=anchor)
        base += paso
    return base - paso + desc


def fecha_corta(hoy: _dt.date | None = None) -> str:
    hoy = hoy or _dt.date.today()
    return f"{MESES[hoy.month - 1]} {hoy.year}"


# ------------------------------------------------------------------ estilos
def _mosaico(titulo, sub, covers, pal, minutos):
    im = Image.new("RGB", (W, H), pal[0])
    if covers:
        n = 2 if len(covers) <= 4 else 3
        celda = math.ceil(W / n)
        for k in range(n * n):
            c = ImageOps.fit(covers[k % len(covers)], (celda, celda), Image.LANCZOS)
            im.paste(c, ((k % n) * celda, (k // n) * celda))
    else:
        im = _lineal((W, H), pal[0], pal[1], 30)
    return _velo_titulo(im, titulo, sub, pal)


def _velo_titulo(im, titulo, sub, pal):
    # velo oscuro abajo para que el título se lea siempre
    velo = Image.linear_gradient("L").resize((W, int(H * 0.55)))
    velo = velo.point(lambda v: int(232 * (v / 255) ** 0.7))
    negro = Image.new("RGB", velo.size, (8, 10, 14))
    zona = im.crop((0, H - velo.height, W, H))
    im.paste(Image.composite(negro, zona, velo), (0, H - velo.height))
    d = ImageDraw.Draw(im)
    x0, ancho = _u(96), W - _u(192)
    lineas, f, paso = ajustar(d, titulo, "negrita", ancho, _u(400), _u(150), 3)
    fs = fuente("fina", _u(50))
    y = H - _u(100) - alto_bloque(lineas, f, paso) - (_u(80) if sub else 0)
    y = bloque(d, x0, y, lineas, f, paso, (255, 255, 255), (0, 0, 0))
    if sub:
        d.text((x0, y + _u(20)), _recortar(d, sub, fs, ancho), font=fs, fill=(225, 230, 236))
    return im


def _degradado(titulo, sub, covers, pal, minutos):
    rnd = random.Random(_semilla(titulo))
    small = (300, 300)
    base = _lineal(small, mezclar(pal[0], (0, 0, 0), 0.15), pal[1], rnd.choice([25, 35, 145]))
    capa = Image.new("RGBA", small, (0, 0, 0, 0))
    dc = ImageDraw.Draw(capa)
    for c in (pal[2], pal[3], pal[0], pal[4]):
        r = rnd.randint(70, 140)
        cx, cy = rnd.randint(0, 300), rnd.randint(0, 300)
        dc.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*c, 190))
    capa = capa.filter(ImageFilter.GaussianBlur(48))
    base = base.convert("RGBA")
    base.alpha_composite(capa)
    im = base.convert("RGB").resize((W, H), Image.BICUBIC)
    d = ImageDraw.Draw(im)
    x0, ancho = _u(110), W - _u(220)
    zona = im.crop((0, H // 2, W, H)).resize((1, 1), Image.BOX).getpixel((0, 0))
    tinta = color_texto(zona)
    suave = mezclar(tinta, zona, 0.25)
    fp = fuente("negrita", _u(34))
    d.text((x0, _u(100)), "LISTACD" + (f"  ·  {minutos} MIN" if minutos else ""), font=fp, fill=suave)
    lineas, f, paso = ajustar(d, titulo, "negrita", ancho, _u(700), _u(210), 4, 1.02)
    fs = fuente("fina", _u(52))
    y = H - _u(110) - alto_bloque(lineas, f, paso) - (_u(86) if sub else 0)
    y = bloque(d, x0 - _u(4), y, lineas, f, paso, tinta)
    if sub:
        d.text((x0, y + _u(24)), _recortar(d, sub, fs, ancho), font=fs, fill=suave)
    return im


def _casete(titulo, sub, covers, pal, minutos):
    papel = mezclar(pal[0], (246, 238, 222), 0.86)
    im = _lineal((W, H), papel, mezclar(papel, (120, 100, 80), 0.18), 160)
    d = ImageDraw.Draw(im)
    cuerpo = (36, 36, 40) if luminancia(pal[0]) > 0.25 else mezclar(pal[0], (20, 20, 24), 0.55)
    bx0, by0, bx1, by1 = _u(88), _u(190), W - _u(88), _u(190 + 790)
    # sombra
    sombra = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sombra).rounded_rectangle([bx0 + _u(14), by0 + _u(22), bx1 + _u(14), by1 + _u(22)], _u(46), fill=120)
    sombra = sombra.filter(ImageFilter.GaussianBlur(_u(18)))
    im.paste(Image.new("RGB", (W, H), (60, 50, 40)), (0, 0), sombra)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([bx0, by0, bx1, by1], _u(46), fill=cuerpo)
    d.rounded_rectangle([bx0 + _u(10), by0 + _u(10), bx1 - _u(10), by1 - _u(10)], _u(40),
                        outline=mezclar(cuerpo, (255, 255, 255), 0.12), width=_u(3))
    for sx, sy in ((bx0 + _u(40), by0 + _u(40)), (bx1 - _u(40), by0 + _u(40)),
                   (bx0 + _u(40), by1 - _u(40)), (bx1 - _u(40), by1 - _u(40)), ((bx0 + bx1) // 2, by1 - _u(34))):
        r = _u(14)
        d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(150, 150, 156))
        d.line([sx - r + _u(4), sy, sx + r - _u(4), sy], fill=(80, 80, 86), width=_u(4))
        d.line([sx, sy - r + _u(4), sx, sy + r - _u(4)], fill=(80, 80, 86), width=_u(4))
    # etiqueta de papel
    lx0, ly0, lx1, ly1 = bx0 + _u(70), by0 + _u(64), bx1 - _u(70), by0 + _u(560)
    d.rounded_rectangle([lx0, ly0, lx1, ly1], _u(22), fill=(250, 246, 236))
    # rayas de color (las de las cintas de los 80)
    ry = ly0 + _u(230)
    for k, c in enumerate(pal[:3]):
        d.rectangle([lx0, ry + k * _u(34), lx1, ry + (k + 1) * _u(34) - _u(4)], fill=c)
    # renglones y título a mano
    for k in range(2):
        yy = ly0 + _u(110) + k * _u(70)
        d.line([lx0 + _u(130), yy, lx1 - _u(40), yy], fill=(170, 190, 220), width=_u(2))
    d.rounded_rectangle([lx0 + _u(26), ly0 + _u(26), lx0 + _u(100), ly0 + _u(100)], _u(10),
                        outline=(40, 40, 40), width=_u(4))
    fa = fuente("negrita", _u(56))
    d.text((lx0 + _u(63), ly0 + _u(63)), "A", font=fa, fill=(40, 40, 40), anchor="mm")
    tinta = (28, 40, 110)
    lineas, f, paso = ajustar(d, titulo, "mano", lx1 - lx0 - _u(180), _u(170), _u(110), 2, 0.95)
    y = ly0 + _u(108) - paso * len(lineas) + (_u(70) if len(lineas) > 1 else 0) + _u(8)
    for ln in lineas:
        d.text((lx0 + _u(132), y + paso - _u(6)), ln, font=f, fill=tinta, anchor="ls")
        y += paso
    fm = fuente("maquina", _u(30))
    rotulo = (f"C-{minutos}  ·  " if minutos else "") + "NORMAL POSITION  ·  TYPE I"
    d.text(((bx0 + bx1) // 2, by0 + _u(36)), rotulo, font=fm, fill=mezclar(cuerpo, (255, 255, 255), 0.55), anchor="mm")
    # ventana con las dos bobinas
    vx0, vy0, vx1, vy1 = (lx0 + lx1) // 2 - _u(330), ry + _u(130), (lx0 + lx1) // 2 + _u(330), ly1 - _u(30)
    d.rounded_rectangle([vx0, vy0 - _u(40), vx1, vy1 + _u(10)], _u(60), fill=(44, 44, 48))
    d.rounded_rectangle([vx0 + _u(150), vy0 - _u(14), vx1 - _u(150), vy1 - _u(16)], _u(10), fill=(92, 62, 44))
    for cx in (vx0 + _u(140), vx1 - _u(140)):
        cy = (vy0 + vy1) // 2 - _u(14)
        for r, c in ((_u(92), (88, 58, 40)), (_u(52), (236, 236, 236)), (_u(30), (44, 44, 48))):
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
        for k in range(6):
            a = k * math.pi / 3
            d.line([cx, cy, cx + math.cos(a) * _u(28), cy + math.sin(a) * _u(28)], fill=(236, 236, 236), width=_u(8))
    # trapecio de abajo
    tx = (bx0 + bx1) // 2
    d.polygon([(tx - _u(380), by1), (tx - _u(320), by1 - _u(150)), (tx + _u(320), by1 - _u(150)), (tx + _u(380), by1)],
              fill=mezclar(cuerpo, (255, 255, 255), 0.1))
    for k in (-1, 1):
        for r, x in ((_u(20), tx + k * _u(230)), (_u(14), tx + k * _u(90))):
            d.ellipse([x - r, by1 - _u(80) - r, x + r, by1 - _u(80) + r], fill=(18, 18, 20))
    # pie mecanografiado
    pie = sub or "Mezcla para el coche"
    fm = fuente("maquina", _u(46))
    d.text((W // 2, by1 + _u(150)), _recortar(d, pie.upper(), fm, W - _u(200)), font=fm, fill=(70, 60, 52), anchor="mm")
    lineas, fb, pb = ajustar(d, titulo, "mano", W - _u(220), _u(120), _u(96), 1)
    d.text((W // 2, by1 + _u(250)), lineas[0], font=fb, fill=tinta, anchor="mm")
    return im


def _plateado(diam: int, fondo) -> Image.Image:
    """CD plateado visto desde arriba (RGBA), con los reflejos de arcoíris."""
    disco = Image.new("RGB", (diam, diam), (190, 192, 198))
    d = ImageDraw.Draw(disco)
    for a in range(0, 360, 2):
        v = 176 + 52 * math.cos(math.radians(a * 2 - 30)) ** 2 - 10 * math.sin(math.radians(a))
        d.pieslice([0, 0, diam, diam], a, a + 2.5, fill=(int(v), int(v + 2), int(v + 6)))
    arco = Image.new("RGB", (diam, diam), (0, 0, 0))
    da = ImageDraw.Draw(arco)
    for a in range(0, 360, 3):
        h = (a % 90) / 90
        peso = max(0.0, math.cos(math.radians(a * 2 - 120))) ** 6
        da.pieslice([0, 0, diam, diam], a, a + 3.5, fill=_rgb(h, 0.7, peso))
    arco = arco.filter(ImageFilter.GaussianBlur(diam // 120))
    disco = ImageChops.add(disco, ImageChops.multiply(arco, Image.new("RGB", arco.size, (110, 110, 110))))
    mask = Image.new("L", (diam, diam), 0)
    dm = ImageDraw.Draw(mask)
    dm.ellipse([0, 0, diam - 1, diam - 1], fill=255)
    r = diam / 2
    out = disco.convert("RGBA")
    do = ImageDraw.Draw(out)
    # anillo transparente del centro y agujero
    for rr, c in ((r * 0.383, None), (r * 0.275, (214, 218, 224, 255)), (r * 0.18, (236, 238, 242, 255))):
        if c:
            do.ellipse([r - rr, r - rr, r + rr, r + rr], fill=c)
    do.ellipse([r - r * 0.383, r - r * 0.383, r + r * 0.383, r + r * 0.383], outline=(150, 152, 160, 255), width=max(2, diam // 400))
    do.ellipse([2, 2, diam - 3, diam - 3], outline=(140, 142, 150, 255), width=max(3, diam // 300))
    hueco = r * 0.125
    dm.ellipse([r - hueco, r - hueco, r + hueco, r + hueco], fill=0)
    out.putalpha(mask)
    return out


def _rotulador(titulo, sub, covers, pal, minutos):
    fondo = mezclar(pal[0], (18, 20, 26), 0.55)
    im = _lineal((W, H), mezclar(fondo, (255, 255, 255), 0.06), mezclar(fondo, (0, 0, 0), 0.35), 20).convert("RGBA")
    diam = _u(1190)
    x0, y0 = (W - diam) // 2, (H - diam) // 2
    sombra = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sombra).ellipse([x0 + _u(10), y0 + _u(26), x0 + diam + _u(10), y0 + diam + _u(26)], fill=150)
    im.paste(Image.new("RGBA", (W, H), (0, 0, 0, 255)), (0, 0), sombra.filter(ImageFilter.GaussianBlur(_u(22))))
    im.alpha_composite(_plateado(diam, fondo), (x0, y0))
    tinta = (20, 22, 30)
    d = ImageDraw.Draw(im)
    lineas, f, paso = ajustar(d, titulo, "mano", _u(880), _u(330), _u(150), 2, 0.98)
    cy = H // 2 - _u(300) - (paso // 2 if len(lineas) > 1 else 0)
    for k, ln in enumerate(lineas):
        _texto_girado(im, (W // 2, cy + k * paso), ln, f, tinta, 4)
    # subrayado ondulado de rotulador
    d = ImageDraw.Draw(im)
    ys = cy + paso * (len(lineas) - 1) + paso * 0.62
    pts = [(W // 2 - _u(330) + t * _u(6.6), ys + math.sin(t / 7) * _u(8) - t * _u(0.6)) for t in range(101)]
    d.line(pts, fill=tinta, width=_u(8), joint="curve")
    fs = fuente("mano", _u(62))
    abajo = [x for x in (sub, fecha_corta()) if x]
    for k, t in enumerate(abajo):
        _texto_girado(im, (W // 2, H // 2 + _u(290) + k * _u(84)), _recortar(d, t, fs, _u(760)), fs, tinta, 2)
    return im.convert("RGB")


def _carretera(titulo, sub, covers, pal, minutos):
    rnd = random.Random(_semilla(titulo))
    horizonte = int(H * 0.66)
    alto = mezclar((34, 36, 92), pal[0], 0.25)
    cielo = Image.new("RGB", (W, horizonte))
    medio = horizonte * 55 // 100
    cielo.paste(_lineal((W, medio), alto, (226, 110, 104)), (0, 0))
    cielo.paste(_lineal((W, horizonte - medio), (226, 110, 104), (255, 196, 120)), (0, medio))
    im = Image.new("RGB", (W, H), (38, 34, 44))
    im.paste(cielo, (0, 0))
    d = ImageDraw.Draw(im)
    # sol retro con franjas
    r, sx, sy = _u(270), W // 2, horizonte - _u(70)
    d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 214, 128))
    for k in range(6):
        yy = sy - _u(10) + k * _u(34)
        d.rectangle([sx - r, yy, sx + r, yy + _u(6 + 3 * k)], fill=mezclar((226, 110, 104), (255, 196, 120), 0.55 + k * 0.07))
    # montañas en dos capas
    for capa, (color, alt) in enumerate((((96, 62, 112), 0.13), ((58, 40, 78), 0.075))):
        pts, x = [(0, horizonte)], 0
        while x < W:
            pts.append((x, horizonte - int(H * alt * rnd.uniform(0.35, 1.0))))
            x += rnd.randint(_u(110), _u(260))
        pts += [(W, horizonte - int(H * alt * 0.5)), (W, horizonte)]
        d.polygon(pts, fill=color)
    # carretera en perspectiva
    vx = W // 2
    d.rectangle([0, horizonte, W, H], fill=(46, 40, 52))
    d.polygon([(vx - _u(14), horizonte), (vx + _u(14), horizonte), (W + _u(260), H), (-_u(260), H)], fill=(70, 68, 76))
    for lado in (-1, 1):
        d.line([(vx + lado * _u(12), horizonte), (W // 2 + lado * (W // 2 + _u(180)), H)], fill=(236, 236, 236), width=_u(10))
    t = 0.02
    while t < 1:
        t2 = min(1, t + 0.06 + t * 0.12)
        y1, y2 = horizonte + (H - horizonte) * t, horizonte + (H - horizonte) * (t2 - (t2 - t) * 0.45)
        w1, w2 = _u(2 + 14 * t), _u(2 + 14 * t2)
        d.polygon([(vx - w1, y1), (vx + w1, y1), (vx + w2, y2), (vx - w2, y2)], fill=(250, 250, 250))
        t = t2 + (t2 - t) * 0.6
    # cartel azul de autovía con el título
    cx0, cy0, cx1 = _u(110), _u(120), W - _u(110)
    lineas, f, paso = ajustar(d, titulo, "senal", cx1 - cx0 - _u(140), _u(330), _u(150), 2, 1.0)
    fs = fuente("senal", _u(46))
    cy1 = cy0 + _u(150) + alto_bloque(lineas, f, paso) + (_u(76) if sub else 0) + _u(50)
    for px in (cx0 + _u(170), cx1 - _u(170)):
        d.rectangle([px - _u(14), cy1, px + _u(14), horizonte - _u(60)], fill=(120, 124, 132))
    d.rounded_rectangle([cx0 + _u(8), cy0 + _u(12), cx1 + _u(8), cy1 + _u(12)], _u(30), fill=(20, 20, 40))
    d.rounded_rectangle([cx0, cy0, cx1, cy1], _u(30), fill=(0, 82, 147))
    d.rounded_rectangle([cx0 + _u(14), cy0 + _u(14), cx1 - _u(14), cy1 - _u(14)], _u(22), outline=(255, 255, 255), width=_u(7))
    # flecha y matrícula de la carretera
    ax, ay = cx0 + _u(80), cy0 + _u(82)
    d.polygon([(ax - _u(30), ay + _u(14)), (ax, ay - _u(24)), (ax + _u(30), ay + _u(14))], fill=(255, 255, 255))
    d.rectangle([ax - _u(10), ay + _u(10), ax + _u(10), ay + _u(44)], fill=(255, 255, 255))
    placa = f"CD-{minutos}" if minutos else "CD-1"
    fp = fuente("senal", _u(46))
    pw = _ancho(d, placa, fp) + _u(36)
    d.rounded_rectangle([cx1 - _u(50) - pw, cy0 + _u(48), cx1 - _u(50), cy0 + _u(118)], _u(10), fill=(200, 30, 40),
                        outline=(255, 255, 255), width=_u(4))
    d.text((cx1 - _u(50) - pw // 2, cy0 + _u(84)), placa, font=fp, fill=(255, 255, 255), anchor="mm")
    y = bloque(d, cx0 + _u(70), cy0 + _u(150), lineas, f, paso, (255, 255, 255))
    if sub:
        d.text((cx0 + _u(72), y + _u(22)), _recortar(d, sub, fs, cx1 - cx0 - _u(140)), font=fs, fill=(214, 228, 240))
    return im


_DIBUJOS = {"mosaico": _mosaico, "degradado": _degradado, "casete": _casete, "rotulador": _rotulador,
            "carretera": _carretera}


def portada(estilo: str, titulo: str, subtitulo: str = "", covers=None, *, minutos: int = 0) -> Image.Image:
    """Delantera del estilo pedido (120 × 120 mm a 300 ppp) con el título de la lista."""
    covers = [c.convert("RGB") for c in (covers or []) if c is not None]
    titulo = " ".join((titulo or "").split()) or "ListaCD"
    pal = colores(covers, 5, semilla=titulo)
    dibujo = _DIBUJOS.get(estilo, _degradado)
    return _reducir(dibujo(titulo, " ".join((subtitulo or "").split()), covers, pal, int(minutos or 0)))


def con_titulo(img: Image.Image, titulo: str, subtitulo: str = "") -> Image.Image:
    """Una imagen cualquiera (p. ej. la de la IA) como delantera, con el título encima sobre un velo."""
    titulo = " ".join((titulo or "").split()) or "ListaCD"
    base = ImageOps.fit(img.convert("RGB"), (W, H), Image.LANCZOS)
    pal = colores([img], 2, semilla=titulo)
    return _reducir(_velo_titulo(base, titulo, " ".join((subtitulo or "").split()), pal))
