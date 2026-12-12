"""Carátulas para la caja de un CD (exterior de una caja «jewel case» normal) y hoja A4 para imprimir.

Medidas: delantera 120 × 120 mm; trasera 150 × 118 mm = lomo 6,5 + 137 + lomo 6,5 mm.
Todo a 300 ppp; la hoja es un A4 vertical con marcas de corte y de doblez por fuera de las piezas.
"""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

DPI = 300


def mm_to_px(mm: float) -> int:
    return round(mm / 25.4 * DPI)


FRONT_PX = (mm_to_px(120), mm_to_px(120))   # 1417 × 1417
BACK_PX = (mm_to_px(150), mm_to_px(118))    # 1772 × 1394
SPINE_PX = mm_to_px(6.5)                    # 77
A4_PX = (mm_to_px(210), mm_to_px(297))      # 2480 × 3508
BACK_RATIO = BACK_PX[0] / BACK_PX[1]
RATIO_TOLERANCE = 0.08

FONDO = (27, 34, 42)        # mismo tono oscuro que la interfaz (--texto)
ACENTO = (14, 100, 112)     # verde petróleo de la interfaz (--acento)
BLANCO = (255, 255, 255)
SUAVE = (220, 226, 232)

_FUENTES = {False: ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"],
            True: ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"]}


@lru_cache(maxsize=64)
def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for name in _FUENTES[bold]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def open_image(data: bytes | None) -> Image.Image | None:
    """Abre una imagen descargada en RGB. None si no hay datos o están dañados."""
    if not data:
        return None
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        return im.convert("RGB")
    except Exception:
        return None


def low_res_warning(img: Image.Image, target: tuple[int, int]) -> str | None:
    if min(img.size) < 0.6 * min(target):
        return f"La imagen es pequeña ({img.width}×{img.height} px) y puede salir algo borrosa."
    return None


# ------------------------------------------------------------------ textos


def _ancho(draw: ImageDraw.ImageDraw, text: str, font) -> int:
    return int(draw.textlength(text, font=font))


def _recortar(draw, text: str, font, max_w: int) -> str:
    """Recorta el texto con «…» para que no pase de max_w píxeles."""
    if _ancho(draw, text, font) <= max_w:
        return text
    while text and _ancho(draw, text + "…", font) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


def _fmt(sec: float) -> str:
    sec = int(round(sec))
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _texto_vertical(text: str, alto: int, ancho: int, color, fondo, angulo: int) -> Image.Image:
    """Tira de lomo (ancho × alto) con el texto girado."""
    tira = Image.new("RGB", (alto, ancho), fondo)
    d = ImageDraw.Draw(tira)
    font = load_font(max(12, int(ancho * 0.42)), bold=True)
    t = _recortar(d, text, font, alto - 2 * ancho)
    w = _ancho(d, t, font)
    box = d.textbbox((0, 0), t, font=font)
    d.text(((alto - w) // 2, (ancho - (box[3] - box[1])) // 2 - box[1]), t, font=font, fill=color)
    return tira.rotate(angulo, expand=True)


def _lomos(back: Image.Image, artist: str, title: str, fondo) -> None:
    texto = " · ".join(x for x in (artist.upper(), title.upper()) if x)
    w, h = back.size
    izq = _texto_vertical(texto, h, SPINE_PX, BLANCO, fondo, 90)    # se lee de abajo arriba
    der = _texto_vertical(texto, h, SPINE_PX, BLANCO, fondo, 270)   # se lee de arriba abajo
    back.paste(izq, (0, 0))
    back.paste(der, (w - SPINE_PX, 0))


def _tono_medio(img: Image.Image | None):
    if img is None:
        return FONDO
    r, g, b = ImageStat.Stat(img.resize((32, 32))).mean
    return (int(r * 0.45), int(g * 0.45), int(b * 0.45))  # oscurecido para que el texto blanco se lea


# ------------------------------------------------------------- delantera


def fit_front(img: Image.Image) -> Image.Image:
    return ImageOps.fit(img.convert("RGB"), FRONT_PX, Image.LANCZOS)


def generate_front(title: str, artist: str, covers: list[Image.Image] | None = None) -> Image.Image:
    """Delantera generada: mosaico de portadas (listas) o título y artista sobre fondo liso."""
    w, h = FRONT_PX
    covers = [c for c in (covers or []) if c is not None]
    if covers:
        n = 2 if len(covers) <= 4 else 3
        celda = w // n
        im = Image.new("RGB", FRONT_PX, FONDO)
        for k in range(n * n):
            c = ImageOps.fit(covers[k % len(covers)], (celda, celda), Image.LANCZOS)
            im.paste(c, ((k % n) * celda, (k // n) * celda))
        im = im.resize(FRONT_PX)
        # Franja con el nombre de la lista
        franja = Image.new("RGBA", (w, 260), (*FONDO, 215))
        im.paste(franja, (0, h - 260), franja)
        d = ImageDraw.Draw(im)
        ft, fa = load_font(84, True), load_font(52)
        d.text((80, h - 230), _recortar(d, title, ft, w - 160), font=ft, fill=BLANCO)
        if artist:
            d.text((80, h - 120), _recortar(d, artist, fa, w - 160), font=fa, fill=SUAVE)
        return im
    im = Image.new("RGB", FRONT_PX, ACENTO)
    d = ImageDraw.Draw(im)
    lineas, size = _repartir(d, title or "ListaCD", w - 240, 140, 3)
    font = load_font(size, True)
    alto = len(lineas) * int(size * 1.15)
    y = (h - alto) // 2 - 60
    for ln in lineas:
        d.text(((w - _ancho(d, ln, font)) // 2, y), ln, font=font, fill=BLANCO)
        y += int(size * 1.15)
    if artist:
        fa = load_font(60)
        a = _recortar(d, artist, fa, w - 240)
        d.text(((w - _ancho(d, a, fa)) // 2, y + 40), a, font=fa, fill=SUAVE)
    return im


def _repartir(draw, text: str, max_w: int, size: int, max_lineas: int) -> tuple[list[str], int]:
    """Parte el texto en líneas; baja el tamaño de letra hasta que quepa en max_lineas."""
    while size > 40:
        font = load_font(size, True)
        lineas, actual = [], ""
        for palabra in text.split():
            prueba = f"{actual} {palabra}".strip()
            if _ancho(draw, prueba, font) <= max_w:
                actual = prueba
            else:
                if actual:
                    lineas.append(actual)
                actual = palabra
        lineas.append(actual)
        if len(lineas) <= max_lineas and all(_ancho(draw, ln, font) <= max_w for ln in lineas):
            return lineas, size
        size -= 8
    font = load_font(size, True)
    return [_recortar(draw, text, font, max_w)], size


# ---------------------------------------------------------------- trasera


def fit_back(img: Image.Image, artist: str, title: str) -> Image.Image:
    """Contraportada original. Si ya tiene la forma de una trasera con lomos (±8 %), ocupa toda la
    pieza; si no (p. ej. cuadrada de digipak), va en la parte central y se dibujan los lomos."""
    img = img.convert("RGB")
    if abs(img.width / img.height / BACK_RATIO - 1) <= RATIO_TOLERANCE:
        return ImageOps.fit(img, BACK_PX, Image.LANCZOS)
    back = Image.new("RGB", BACK_PX, FONDO)
    centro = (BACK_PX[0] - 2 * SPINE_PX, BACK_PX[1])
    back.paste(ImageOps.fit(img, centro, Image.LANCZOS), (SPINE_PX, 0))
    _lomos(back, artist, title, _tono_medio(img))
    return back


def generate_back(cover: Image.Image | None, artist: str, title: str, tracks: list[tuple[str, float]],
                  subtitle: str = "") -> Image.Image:
    """Trasera generada: portada difuminada de fondo, título, lista de canciones y lomos."""
    w, h = BACK_PX
    if cover is not None:
        fondo = ImageOps.fit(cover.convert("RGB"), BACK_PX, Image.LANCZOS).filter(ImageFilter.GaussianBlur(45))
        back = Image.blend(fondo, Image.new("RGB", BACK_PX, (0, 0, 0)), 0.62)
    else:
        back = Image.new("RGB", BACK_PX, FONDO)
    d = ImageDraw.Draw(back)
    x0, x1 = SPINE_PX + 90, w - SPINE_PX - 90
    y = 80
    ft = load_font(64, True)
    d.text((x0, y), _recortar(d, title or "ListaCD", ft, x1 - x0), font=ft, fill=BLANCO)
    y += 86
    linea2 = " · ".join(x for x in (artist, subtitle) if x)
    if linea2:
        fa = load_font(40)
        d.text((x0, y), _recortar(d, linea2, fa, x1 - x0), font=fa, fill=SUAVE)
        y += 58
    y += 22
    d.line([(x0, y), (x1, y)], fill=(255, 255, 255), width=2)
    y += 36

    pie_h = 70
    disponible = h - y - pie_h - 40
    cols = 1 if len(tracks) <= 14 else 2
    filas = max(1, -(-len(tracks) // cols))
    size = 40
    while size > 16 and filas * int(size * 1.45) > disponible:
        size -= 1
    font, num_font = load_font(size), load_font(size, True)
    paso = int(size * 1.45)
    hueco = 70
    col_w = (x1 - x0 - hueco * (cols - 1)) // cols
    num_w = _ancho(d, f"{len(tracks)}.", num_font) + 18
    for k, (nombre, segundos) in enumerate(tracks):
        c, f = divmod(k, filas)
        cx, cy = x0 + c * (col_w + hueco), y + f * paso
        dur = _fmt(segundos)
        dur_w = _ancho(d, dur, font)
        d.text((cx, cy), f"{k + 1}.", font=num_font, fill=SUAVE)
        d.text((cx + num_w, cy), _recortar(d, nombre, font, col_w - num_w - dur_w - 24), font=font, fill=BLANCO)
        d.text((cx + col_w - dur_w, cy), dur, font=font, fill=SUAVE)

    total = sum(s for _, s in tracks)
    fp = load_font(30)
    pie = f"{len(tracks)} {'canción' if len(tracks) == 1 else 'canciones'} · {_fmt(total)}"
    d.text((x0, h - pie_h - 20), pie, font=fp, fill=SUAVE)
    _lomos(back, artist, title, _tono_medio(cover) if cover is not None else (18, 23, 29))
    return back


# ------------------------------------------------------------------- hoja A4


def compose_sheet(front: Image.Image, back: Image.Image) -> Image.Image:
    """A4 vertical con la delantera arriba y la trasera abajo, marcas de corte y de doblez."""
    sheet = Image.new("RGB", A4_PX, BLANCO)
    d = ImageDraw.Draw(sheet)
    fx, fy = (A4_PX[0] - FRONT_PX[0]) // 2, mm_to_px(15)
    bx, by = (A4_PX[0] - BACK_PX[0]) // 2, mm_to_px(150)
    sheet.paste(front.resize(FRONT_PX), (fx, fy))
    sheet.paste(back.resize(BACK_PX), (bx, by))
    _marcas_corte(d, fx, fy, *FRONT_PX)
    _marcas_corte(d, bx, by, *BACK_PX)
    # Doblez de los lomos: rayas discontinuas por fuera, arriba y abajo de la trasera
    sep, largo = mm_to_px(2), mm_to_px(5)
    for x in (bx + SPINE_PX, bx + BACK_PX[0] - SPINE_PX):
        for y0, y1 in ((by - sep - largo, by - sep), (by + BACK_PX[1] + sep, by + BACK_PX[1] + sep + largo)):
            for y in range(y0, y1, 16):
                d.line([(x, y), (x, min(y + 8, y1))], fill=(0, 0, 0), width=2)
    f = load_font(34)
    d.text((fx, fy + FRONT_PX[1] + mm_to_px(8)), "Delantera · 12 × 12 cm", font=f, fill=(90, 90, 90))
    d.text((bx, by + BACK_PX[1] + mm_to_px(9)),
           "Trasera · 15 × 11,8 cm (dobla por las rayas de los lomos) · Imprime a «Tamaño real / 100 %»",
           font=f, fill=(90, 90, 90))
    return sheet


def _marcas_corte(d: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int) -> None:
    sep, largo, grosor = mm_to_px(2), mm_to_px(5), 3
    for cx, sx in ((x, -1), (x + w, 1)):
        for cy, sy in ((y, -1), (y + h, 1)):
            # horizontal, por fuera de la esquina, a la altura del borde
            d.line([(cx + sx * sep, cy), (cx + sx * (sep + largo), cy)], fill=(0, 0, 0), width=grosor)
            # vertical
            d.line([(cx, cy + sy * sep), (cx, cy + sy * (sep + largo))], fill=(0, 0, 0), width=grosor)


def save_pdf(sheet: Image.Image, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, "PDF", resolution=DPI)
    return path
