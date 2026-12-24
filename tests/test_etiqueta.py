"""Etiqueta redonda para el propio CD (pegatina A4 de 2 por hoja) y guía para escribir a rotulador."""

import re

import pytest
from PIL import Image

from listacd import etiqueta, inlay

TRACKS = [(f"Canción número {k}", 200.0 + k) for k in range(1, 19)]


def fondo(color=(200, 40, 40)):
    return Image.new("RGB", (1417, 1417), color)


def test_measures():
    assert etiqueta.DIAMETRO_MM == 117
    assert etiqueta.LABEL_PX == inlay.mm_to_px(117 + 2 * etiqueta.SANGRADO_MM)
    assert set(etiqueta.AGUJEROS_MM) == {41, 17}
    # centros de las dos etiquetas de una hoja A4 estándar (tipo Avery L7676 / Apli)
    assert etiqueta.CENTROS_MM == [(105, 80), (105, 217)]


@pytest.mark.parametrize("texto", ["arco", "centrado"])
@pytest.mark.parametrize("agujero", [41, 17])
def test_label_is_round_with_a_hole(texto, agujero):
    im = etiqueta.etiqueta(fondo(), "Viaje a la playa", TRACKS, "Disco 1 de 2", texto=texto, agujero=agujero)
    n = etiqueta.LABEL_PX
    assert im.size == (n, n) and im.mode == "RGBA"
    c = n // 2
    assert im.getpixel((2, 2))[3] == 0              # fuera del círculo: transparente
    assert im.getpixel((c, c))[3] == 0              # agujero
    assert im.getpixel((c, c - inlay.mm_to_px(agujero / 2 + 4)))[3] == 255  # justo fuera del agujero: etiqueta
    # el agujero pequeño deja más etiqueta
    assert im.getpixel((c, c - inlay.mm_to_px(17 / 2 + 3)))[3] == (0 if agujero == 41 else 255)


def test_label_without_background_and_with_many_or_no_tracks():
    n = etiqueta.LABEL_PX
    assert etiqueta.etiqueta(None, "X", [], "").size == (n, n)
    muchas = [("Una canción con un nombre larguísimo de verdad " * 2, 100.0)] * 150
    for texto in ("arco", "centrado"):
        assert etiqueta.etiqueta(fondo(), "Lista " * 20, muchas, "x" * 200, texto=texto).size == (n, n)


def test_text_changes_the_label():
    a = etiqueta.etiqueta(fondo(), "Verano", TRACKS, "")
    b = etiqueta.etiqueta(fondo(), "Invierno", TRACKS, "")
    assert a.tobytes() != b.tobytes()


def test_marker_guide_on_white():
    g = etiqueta.guia_rotulador("Viaje a la playa", TRACKS, "Disco 1", agujero=41)
    n = etiqueta.LABEL_PX
    assert g.size == (n, n)
    # casi todo blanco (para papel normal), con algo de trazo
    gris = g.convert("L")
    assert gris.getpixel((n // 2, n // 2 - inlay.mm_to_px(30))) > 200
    assert gris.getextrema()[0] < 120


def test_sheet_two_labels_with_cut_marks_and_pdf(tmp_path):
    lab = etiqueta.etiqueta(fondo(), "L", TRACKS, "")
    hoja = etiqueta.hoja([lab, lab])
    assert hoja.size == inlay.A4_PX
    for cx, cy in etiqueta.CENTROS_MM:
        x, y = inlay.mm_to_px(cx), inlay.mm_to_px(cy)
        # marca de corte por fuera del círculo, arriba
        marca = y - inlay.mm_to_px(117 / 2 + etiqueta.SANGRADO_MM + 3)
        assert hoja.getpixel((x, marca)) == (0, 0, 0)
    pdf = etiqueta.guardar_pdf(hoja, tmp_path / "Etiqueta.pdf").read_bytes()
    w, h = map(float, re.search(rb"/MediaBox \[\s*0 0 ([\d.]+) ([\d.]+)", pdf).groups())
    assert abs(w - 595) <= 2 and abs(h - 842) <= 2


def test_sheet_with_one_label_repeats_it():
    lab = etiqueta.etiqueta(fondo((10, 200, 10)), "L", TRACKS, "")
    hoja = etiqueta.hoja([lab])
    x = inlay.mm_to_px(105)
    for _, cy in etiqueta.CENTROS_MM:
        assert hoja.getpixel((x - inlay.mm_to_px(28), inlay.mm_to_px(cy)))[1] > 100
