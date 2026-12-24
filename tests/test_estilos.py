"""Portadas generadas en local (sin red) para listas propias: varios estilos con el título de la lista."""

import colorsys

import pytest
from PIL import Image, ImageChops

from listacd import estilos, inlay


def img(color, size=300):
    return Image.new("RGB", (size, size), color)


COVERS = [img((200, 30, 30)), img((20, 60, 200)), img((240, 200, 40)), img((20, 150, 80))]


def test_catalog_has_the_five_styles():
    claves = [e.clave for e in estilos.ESTILOS]
    assert claves == ["mosaico", "degradado", "casete", "rotulador", "carretera"]
    assert all(e.nombre and e.nota for e in estilos.ESTILOS)


@pytest.mark.parametrize("clave", [e.clave for e in estilos.ESTILOS])
def test_each_style_makes_a_printable_front(clave):
    im = estilos.portada(clave, "Viaje a la playa 2026", "Antonio · 18 canciones", COVERS, minutos=74)
    assert im.size == inlay.FRONT_PX and im.mode == "RGB"
    # no es un fondo liso: hay dibujo
    lo, hi = im.convert("L").getextrema()
    assert hi - lo > 120


@pytest.mark.parametrize("clave", [e.clave for e in estilos.ESTILOS])
def test_the_title_is_drawn(clave):
    a = estilos.portada(clave, "Verano", "", COVERS)
    b = estilos.portada(clave, "Invierno en la sierra", "", COVERS)
    assert ImageChops.difference(a, b).getbbox() is not None


@pytest.mark.parametrize("clave", [e.clave for e in estilos.ESTILOS])
def test_long_or_empty_titles_do_not_break(clave):
    assert estilos.portada(clave, "Una lista " * 30, "x" * 300, []).size == inlay.FRONT_PX
    assert estilos.portada(clave, "", "", None).size == inlay.FRONT_PX


def test_same_input_same_image():
    a = estilos.portada("degradado", "Lista", "", COVERS)
    b = estilos.portada("degradado", "Lista", "", COVERS)
    assert ImageChops.difference(a, b).getbbox() is None


def test_unknown_style_falls_back():
    assert estilos.portada("nada", "Lista", "", COVERS).size == inlay.FRONT_PX


def _tono(c):
    return colorsys.rgb_to_hsv(*(x / 255 for x in c))[0] * 360


def test_dominant_colours_come_from_the_covers():
    pal = estilos.colores([img((210, 20, 20)), img((210, 20, 20)), img((20, 40, 210))], n=3)
    assert len(pal) == 3
    tonos = [_tono(c) for c in pal]
    assert any(t < 20 or t > 340 for t in tonos)       # rojo
    assert any(200 < t < 250 for t in tonos)           # azul


def test_colours_without_covers_depend_on_title():
    a, b = estilos.colores([], n=4, semilla="Viaje"), estilos.colores([], n=4, semilla="Boda")
    assert len(a) == 4 and a == estilos.colores([], n=4, semilla="Viaje") and a != b


def test_text_colour_contrasts_with_background():
    assert estilos.color_texto((10, 10, 30)) == (255, 255, 255)
    assert estilos.color_texto((250, 240, 200)) != (255, 255, 255)
