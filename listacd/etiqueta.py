"""Etiqueta redonda para pegar en el propio CD y guía para escribirlo a rotulador.

Medidas de las hojas de pegatinas para CD que venden en papelerías (2 por A4, tipo Avery L7676 o Apli):
etiqueta de 117 mm con agujero de 41 mm (las normales) o de 17 mm («cubre todo»), centros a 105 mm del
borde izquierdo y a 80 y 217 mm del borde de arriba. La imagen lleva 1,5 mm de sangrado por fuera y por
dentro: si la impresora se desplaza un poco, no queda borde blanco. Marcas de corte por fuera del círculo
para quien la recorta a mano en papel adhesivo.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from . import estilos
from .inlay import A4_PX, DPI, _fmt, mm_to_px

DIAMETRO_MM = 117
SANGRADO_MM = 1.5
AGUJEROS_MM = {41: "Grande (41 mm, el de casi todas las hojas)", 17: "Pequeño (17 mm, etiqueta «cubre todo»)"}
CENTROS_MM = [(105, 80), (105, 217)]
LABEL_PX = mm_to_px(DIAMETRO_MM + 2 * SANGRADO_MM)
TEXTOS = ("arco", "centrado")

BLANCO = (255, 255, 255)
TINTA = (24, 26, 32)
GUIA = (150, 156, 166)


def _r() -> tuple[float, float]:
    """Centro y radio de corte en píxeles dentro de la imagen de la etiqueta."""
    return LABEL_PX / 2, mm_to_px(DIAMETRO_MM) / 2


def _mascara(agujero: int) -> Image.Image:
    """Círculo con sangrado y agujero (también con sangrado hacia dentro)."""
    m = Image.new("L", (LABEL_PX * 2, LABEL_PX * 2), 0)
    d = ImageDraw.Draw(m)
    d.ellipse([0, 0, LABEL_PX * 2 - 1, LABEL_PX * 2 - 1], fill=255)
    h = mm_to_px(agujero / 2 - SANGRADO_MM) * 2
    c = LABEL_PX
    d.ellipse([c - h, c - h, c + h, c + h], fill=0)
    return m.resize((LABEL_PX, LABEL_PX), Image.LANCZOS)


def _fondo(img: Image.Image | None, titulo: str, difuminar: bool = False) -> Image.Image:
    if img is not None:
        im = ImageOps.fit(img.convert("RGB"), (LABEL_PX, LABEL_PX), Image.LANCZOS)
        if difuminar:  # portadas generadas: ya llevan el título; de fondo, solo sus colores
            im = im.resize((LABEL_PX // 8, LABEL_PX // 8), Image.BOX).filter(ImageFilter.GaussianBlur(6))
            im = im.resize((LABEL_PX, LABEL_PX), Image.BICUBIC)
        return im
    pal = estilos.colores([], 3, semilla=titulo)
    return estilos._lineal((LABEL_PX, LABEL_PX), estilos.mezclar(pal[0], (0, 0, 0), 0.2), pal[1], 35)


def _oscurecer(im: Image.Image, cuanto: float) -> Image.Image:
    return Image.blend(im, Image.new("RGB", im.size, (8, 10, 14)), cuanto)


def _texto(d, xy, t, f, color=BLANCO, anchor="ms", trazo=True):
    if trazo:
        d.text(xy, t, font=f, fill=color, anchor=anchor, stroke_width=max(2, f.size // 14), stroke_fill=(10, 12, 16))
    else:
        d.text(xy, t, font=f, fill=color, anchor=anchor)


def _cuerda(radio: float, dy: float) -> float:
    return 2 * math.sqrt(max(0.0, radio * radio - dy * dy))


def _titulo_arriba(d, titulo: str, radio_libre: float, agujero_px: float, color=BLANCO, trazo=True,
                   familia="negrita", hueco=None) -> None:
    """Título centrado entre el agujero y el borde (o la banda de canciones), arriba."""
    c, _ = _r()
    y_bajo = c - agujero_px - mm_to_px(4)
    y_alto = c - radio_libre * 0.88
    alto = max(40, y_bajo - y_alto)
    ancho = _cuerda(radio_libre, c - y_alto - alto * 0.25) * 0.9
    lineas, f, paso = estilos.ajustar(d, titulo, familia, int(ancho), int(alto), mm_to_px(9), 3, 1.02)
    asc, desc = f.getmetrics()
    total = asc + desc + paso * (len(lineas) - 1)
    y = y_alto + (alto - total) / 2 + asc
    for ln in lineas:
        w = _cuerda(radio_libre, c - y) * 0.92
        ln = estilos._recortar(d, ln, f, int(w)) if w > 20 else ln
        if hueco:
            d.text((c, y), ln, font=f, fill=BLANCO, anchor="ms", stroke_width=max(2, f.size // 22), stroke_fill=hueco)
        else:
            _texto(d, (c, y), ln, f, color, trazo=trazo)
        y += paso


def _letra_en_arco(base: Image.Image, cx, cy, radio, angulo, ch, f, color, trazo):
    s = int(f.size * 2.2)
    capa = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    dc = ImageDraw.Draw(capa)
    kw = {"stroke_width": max(1, f.size // 14), "stroke_fill": (10, 12, 16, 255)} if trazo else {}
    dc.text((s / 2, s / 2), ch, font=f, fill=(*color, 255), anchor="ms", **kw)
    capa = capa.rotate(-math.degrees(angulo), resample=Image.BICUBIC)
    x = cx + radio * math.sin(angulo) - s / 2
    y = cy - radio * math.cos(angulo) - s / 2
    base.alpha_composite(capa, (int(round(x)), int(round(y))))


def texto_en_arco(base: Image.Image, cx, cy, radio, texto, f, color=BLANCO, centro=0.0, trazo=True) -> None:
    """Escribe el texto sobre la circunferencia (en el sentido de las agujas del reloj), centrado en
    el ángulo `centro` (0 = arriba). Las letras miran hacia fuera."""
    total = sum(f.getlength(ch) for ch in texto) / radio
    # corto: centrado arriba; largo (casi toda la vuelta): empieza arriba y sigue como un reloj
    a = centro - total / 2 if total < math.pi * 1.2 else centro - 0.12
    for ch in texto:
        w = f.getlength(ch) / radio
        if ch.strip():
            _letra_en_arco(base, cx, cy, radio, a + w / 2, ch, f, color, trazo)
        a += w


def _filas_arco(d, entradas: list[str], radio0: float, max_filas: int):
    """Reparte «1. Canción · 2. Canción…» en filas circulares (de fuera adentro) con la mayor letra posible."""
    for size in range(mm_to_px(3.2), mm_to_px(1.7) - 1, -2):
        f = estilos.fuente("negrita", size)
        asc, desc = f.getmetrics()
        paso = int((asc + desc) * 1.15)
        filas, actual, k = [], "", 0
        sep = "  ·  "
        for e in entradas:
            radio = radio0 - asc - len(filas) * paso
            cap = 2 * math.pi * radio * 0.93
            prueba = f"{actual}{sep}{e}" if actual else e
            if d.textlength(prueba, font=f) <= cap:
                actual = prueba
                k += 1
            elif actual:
                filas.append(actual)
                if len(filas) == max_filas:
                    break
                actual = e
                k += 1
            else:
                break
        else:
            if actual:
                filas.append(actual)
        if k == len(entradas) and len(filas) <= max_filas:
            return filas, f, paso, 0
    # no caben: las que quepan a la letra más pequeña y «y N más»
    return filas, f, paso, len(entradas) - k


def etiqueta(fondo: Image.Image | None, titulo: str, tracks: list[tuple[str, float]], subtitulo: str = "",
             texto: str = "arco", agujero: int = 41, difuminar: bool = False) -> Image.Image:
    """Etiqueta redonda (RGBA, transparente fuera y en el agujero) con la carátula de fondo."""
    agujero = agujero if agujero in AGUJEROS_MM else 41
    titulo = " ".join((titulo or "").split()) or "ListaCD"
    c, R = _r()
    hueco = mm_to_px(agujero / 2)
    entradas = [f"{k}. {' '.join(n.split())}" for k, (n, _) in enumerate(tracks, 1)]
    total = sum(s for _, s in tracks)
    pie = " · ".join(x for x in (subtitulo, f"{len(tracks)} canciones · {_fmt(total)}" if tracks else "",
                                 estilos.fecha_corta()) if x)
    im = _fondo(fondo, titulo, difuminar)
    if texto == "centrado":
        im = _oscurecer(im, 0.5).convert("RGBA")
        d = ImageDraw.Draw(im)
        libre = R - mm_to_px(4)
        _titulo_arriba(d, titulo, libre, hueco)
        _lista_centrada(d, entradas, pie, c, libre, hueco)
    else:
        im = _oscurecer(im, 0.25).convert("RGBA")
        d = ImageDraw.Draw(im)
        radio0 = R - mm_to_px(3.2)
        filas, f, paso, faltan = _filas_arco(d, entradas, radio0, 3)
        if faltan and filas:
            filas[-1] = filas[-1] + f"  ·  y {faltan} más"
        asc, desc = f.getmetrics()
        interior = radio0 - asc - (len(filas) - 1) * paso - asc - mm_to_px(2.5) if filas else R - mm_to_px(3)
        banda = Image.new("L", im.size, 0)
        db = ImageDraw.Draw(banda)
        db.ellipse([0, 0, LABEL_PX, LABEL_PX], fill=150)
        db.ellipse([c - interior, c - interior, c + interior, c + interior], fill=0)
        im.paste(Image.new("RGBA", im.size, (8, 10, 14, 255)), (0, 0), banda)
        for k, fila in enumerate(filas):
            texto_en_arco(im, c, c, radio0 - asc - k * paso, fila, f)
        d = ImageDraw.Draw(im)
        libre = interior - mm_to_px(1.5)
        _titulo_arriba(d, titulo, libre, hueco)
        fp = estilos.fuente("fina", mm_to_px(2.6))
        y = c + hueco + mm_to_px(6)
        corto = " · ".join(x for x in (subtitulo, estilos.fecha_corta()) if x)
        _texto(d, (c, y), estilos._recortar(d, corto, fp, int(_cuerda(libre, y - c) * 0.9)), fp)
    # anillo fino alrededor del agujero (queda bonito y ayuda a centrar)
    d = ImageDraw.Draw(im)
    r = hueco + mm_to_px(1.2)
    d.ellipse([c - r, c - r, c + r, c + r], outline=(255, 255, 255, 140), width=3)
    im.putalpha(_mascara(agujero))
    return im


def _lista_centrada(d, entradas, pie, c, libre, hueco) -> None:
    """Debajo del agujero: el pie y las canciones centradas, una por línea si caben, si no seguidas."""
    fp = estilos.fuente("fina", mm_to_px(2.6))
    y0 = c + hueco + mm_to_px(5)
    _texto(d, (c, y0), estilos._recortar(d, pie, fp, int(_cuerda(libre, y0 - c) * 0.9)), fp)
    y0 += mm_to_px(2.5)
    fondo_y = c + libre - mm_to_px(2)

    def huecos(paso, asc):
        ys, y = [], y0 + asc
        while y + paso * 0.2 < fondo_y:
            ys.append(y)
            y += paso
        return ys

    for size in range(mm_to_px(3.4), mm_to_px(2.0) - 1, -2):  # una por línea
        f = estilos.fuente("fina", size)
        asc, desc = f.getmetrics()
        ys = huecos(int((asc + desc) * 1.05), asc)
        if len(ys) >= len(entradas):
            for y, e in zip(ys, entradas):
                _texto(d, (c, y), estilos._recortar(d, e, f, int(_cuerda(libre, y - c) * 0.88)), f)
            return
    for size in range(mm_to_px(2.8), mm_to_px(1.7) - 1, -2):  # seguidas, separadas por «·»
        f = estilos.fuente("fina", size)
        asc, desc = f.getmetrics()
        ys = huecos(int((asc + desc) * 1.08), asc)
        lineas, k, actual = [], 0, ""
        for y in ys:
            ancho = _cuerda(libre, y - c) * 0.88
            actual = ""
            while k < len(entradas):
                prueba = f"{actual}  ·  {entradas[k]}" if actual else entradas[k]
                if d.textlength(prueba, font=f) > ancho and actual:
                    break
                actual, k = prueba, k + 1
            lineas.append((y, actual))
        if k == len(entradas) or size <= mm_to_px(1.7) + 1:
            if k < len(entradas) and lineas:
                y, t = lineas[-1]
                lineas[-1] = (y, f"{t}  ·  y {len(entradas) - k} más")
            for y, t in lineas:
                _texto(d, (c, y), estilos._recortar(d, t, f, int(_cuerda(libre, y - c) * 0.9)), f)
            return


def guia_rotulador(titulo: str, tracks: list[tuple[str, float]], subtitulo: str = "", agujero: int = 41) -> Image.Image:
    """Plantilla en papel normal: el círculo del disco, el título en letras huecas para copiarlo y
    renglones con los nombres en gris claro."""
    agujero = agujero if agujero in AGUJEROS_MM else 41
    titulo = " ".join((titulo or "").split()) or "ListaCD"
    c, R = _r()
    hueco = mm_to_px(agujero / 2)
    im = Image.new("RGBA", (LABEL_PX, LABEL_PX), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)
    d.ellipse([c - R, c - R, c + R, c + R], outline=(60, 60, 66, 255), width=4)
    d.ellipse([c - hueco, c - hueco, c + hueco, c + hueco], outline=(60, 60, 66, 255), width=4)
    libre = R - mm_to_px(5)
    _titulo_arriba(d, titulo, libre, hueco, familia="mano", hueco=(70, 74, 84))
    # renglones debajo del agujero, con el nombre de cada canción en gris claro para copiarlo
    f = estilos.fuente("mano", mm_to_px(3.4))
    asc, desc = f.getmetrics()
    paso = int((asc + desc) * 1.25)
    y = c + hueco + mm_to_px(4) + asc
    if subtitulo:
        d.text((c, y), estilos._recortar(d, subtitulo, f, int(_cuerda(libre, y - c) * 0.85)), font=f,
               fill=(190, 194, 202), anchor="ms")
        y += paso
    k = 0
    while y < c + libre - mm_to_px(2):
        ancho = _cuerda(libre, y - c) * 0.86
        x0 = c - ancho / 2
        for x in range(int(x0), int(x0 + ancho), 18):
            d.line([(x, y + 6), (min(x + 9, x0 + ancho), y + 6)], fill=(*GUIA, 255), width=2)
        if k < len(tracks):
            t = f"{k + 1}. {tracks[k][0]}"
            d.text((c, y), estilos._recortar(d, t, f, int(ancho)), font=f, fill=(196, 200, 208), anchor="ms")
        k += 1
        y += paso
    im.putalpha(_mascara(agujero))
    # la mascara corta el círculo dibujado por fuera: se vuelve a dibujar dentro del sangrado
    d = ImageDraw.Draw(im)
    d.ellipse([c - R, c - R, c + R, c + R], outline=(60, 60, 66, 255), width=4)
    return im


# ------------------------------------------------------------------ hoja A4
def _marcas(d: ImageDraw.ImageDraw, cx: int, cy: int) -> None:
    """Marcas de corte por fuera del círculo (arriba, abajo, izquierda y derecha)."""
    r0 = mm_to_px(DIAMETRO_MM / 2 + SANGRADO_MM + 1.5)
    r1 = r0 + mm_to_px(5)
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        d.line([(cx + dx * r0, cy + dy * r0), (cx + dx * r1, cy + dy * r1)], fill=(0, 0, 0), width=3)


AVISO_RANURA = ("Ojo en el coche: en las radios de ranura y con calor, una pegatina de papel puede despegarse "
                "y atascar el lector. Si dudas, escribe el título con rotulador.")


def pie(guia: bool = False) -> list[str]:
    """Texto del margen de la hoja de etiquetas."""
    if guia:
        return ["Guía para escribir el CD a mano · Imprime a «Tamaño real / 100 %» en papel normal.",
                "Copia el texto en el disco con un rotulador permanente de punta fina (el bolígrafo raya el CD)."]
    return ["Etiqueta para CD de 117 mm · hojas de 2 etiquetas por A4 (tipo Avery L7676 o Apli) · "
            "Imprime a «Tamaño real / 100 %».",
            "Prueba antes en papel normal y ponla a contraluz sobre la hoja de pegatinas: los círculos deben coincidir.",
            AVISO_RANURA]


def hoja(etiquetas: list[Image.Image], guia: bool = False) -> Image.Image:
    """A4 con las dos etiquetas (si llega una, se repite: dos discos iguales o una de reserva)."""
    sheet = Image.new("RGB", A4_PX, BLANCO)
    d = ImageDraw.Draw(sheet)
    ets = (list(etiquetas) * 2)[:2] if etiquetas else []
    for et, (cx, cy) in zip(ets, CENTROS_MM):
        x, y = mm_to_px(cx), mm_to_px(cy)
        sheet.paste(et, (x - et.width // 2, y - et.height // 2), et)
        if not guia:
            _marcas(d, x, y)
        # cruz pequeña en el centro del agujero, para centrar al recortar
        d.line([(x - 18, y), (x + 18, y)], fill=(150, 150, 150), width=2)
        d.line([(x, y - 18), (x, y + 18)], fill=(150, 150, 150), width=2)
    lineas = pie(guia)
    # en el margen izquierdo, de abajo arriba (arriba y abajo no hay sitio con las dos etiquetas)
    f = estilos.fuente("fina", 30)
    tira = Image.new("RGB", (A4_PX[1] - mm_to_px(30), 4 + 44 * len(lineas)), BLANCO)
    dt = ImageDraw.Draw(tira)
    for k, ln in enumerate(lineas):
        dt.text((0, 4 + k * 44), estilos._recortar(dt, ln, f, tira.width), font=f, fill=(90, 90, 90))
    tira = tira.rotate(90, expand=True)
    sheet.paste(tira, (mm_to_px(12), mm_to_px(15)))
    return sheet


def guardar_pdf(sheet: Image.Image, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, "PDF", resolution=DPI)
    return path
