"""Composición de carátulas (delantera, trasera con lomos, hoja A4) y PDF."""

import io
import re

from PIL import Image

from listacd import inlay


def img(w, h, color=(200, 30, 30)):
    return Image.new("RGB", (w, h), color)


def test_sizes():
    assert inlay.mm_to_px(120) == 1417 and inlay.mm_to_px(150) == 1772
    assert inlay.mm_to_px(118) == 1394 and inlay.mm_to_px(6.5) == 77
    assert inlay.FRONT_PX == (1417, 1417) and inlay.BACK_PX == (1772, 1394) and inlay.A4_PX == (2480, 3508)


def test_fit_front_size():
    assert inlay.fit_front(img(800, 600)).size == inlay.FRONT_PX


def test_fit_back_full_bleed_vs_centered():
    # Proporción de trasera con lomos (150/118): ocupa toda la pieza, sin lomos dibujados
    full = inlay.fit_back(img(1500, 1180), "Artista", "Disco")
    assert full.size == inlay.BACK_PX
    assert full.getpixel((inlay.SPINE_PX // 2, inlay.BACK_PX[1] // 2)) == (200, 30, 30)
    # Cuadrada (digipak): va en el centro y se dibujan los lomos
    sq = inlay.fit_back(img(1000, 1000), "Artista", "Disco")
    assert sq.size == inlay.BACK_PX
    assert sq.getpixel((inlay.SPINE_PX // 2, inlay.BACK_PX[1] // 2)) != (200, 30, 30)


def test_generate_back_long_list():
    tracks = [("Canción " + "muy larga " * 20, 245.0)] * 40
    back = inlay.generate_back(img(640, 640), "Artista con nombre largo", "Disco", tracks)
    assert back.size == inlay.BACK_PX


def test_generate_without_cover():
    assert inlay.generate_back(None, "Yo", "Lista", [("Una", 200.0)]).size == inlay.BACK_PX
    assert inlay.generate_front("Lista", "Yo").size == inlay.FRONT_PX
    assert inlay.generate_front("Lista", "Yo", [img(300, 300), img(300, 300, (0, 0, 200))]).size == inlay.FRONT_PX


def test_open_image_corrupt():
    assert inlay.open_image(b"basura") is None and inlay.open_image(None) is None
    buf = io.BytesIO()
    img(10, 10).convert("P").save(buf, "PNG")
    assert inlay.open_image(buf.getvalue()).mode == "RGB"


def test_low_res_warning():
    assert inlay.low_res_warning(img(640, 640), inlay.FRONT_PX) == "La imagen es pequeña (640×640 px) y puede salir algo borrosa."
    assert inlay.low_res_warning(img(1200, 1200), inlay.FRONT_PX) is None


def test_pdf_is_a4(tmp_path):
    sheet = inlay.compose_sheet(inlay.generate_front("L", "Y"), inlay.generate_back(None, "Y", "L", [("a", 60.0)]))
    assert sheet.size == inlay.A4_PX
    pdf = inlay.save_pdf(sheet, tmp_path / "c.pdf").read_bytes()
    w, h = map(float, re.search(rb"/MediaBox \[\s*0 0 ([\d.]+) ([\d.]+)", pdf).groups())
    assert abs(w - 595) <= 2 and abs(h - 842) <= 2
