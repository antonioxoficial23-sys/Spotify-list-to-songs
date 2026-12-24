"""Portada con IA (clave del usuario, sin red: servicio simulado)."""

import base64
import io

import pytest
import requests
from PIL import Image

from listacd import ia

CLAVE = "sk-secreta-1234567890"


def png(color=(10, 120, 200), size=64):
    buf = io.BytesIO()
    Image.new("RGB", (size, size), color).save(buf, "PNG")
    return buf.getvalue()


class Resp:
    def __init__(self, status=200, data=None, content=b""):
        self.status_code, self._data, self.content = status, data, content
        self.text = str(data)

    def json(self):
        if self._data is None:
            raise ValueError("no json")
        return self._data


class Sesion:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.llamadas = resp, exc, []

    def post(self, url, **kw):
        self.llamadas.append(("post", url, kw))
        if self.exc:
            raise self.exc
        return self.resp

    def get(self, url, **kw):
        self.llamadas.append(("get", url, kw))
        return Resp(200, content=png((200, 0, 0)))


def test_prompt_has_title_and_artists_and_no_text_rule():
    p = ia.construir_prompt("Viaje a la playa", ["Queen", "ROSALÍA", "Queen", "Bad Bunny"])
    assert "Viaje a la playa" in p and "Queen" in p and "ROSALÍA" in p and "Bad Bunny" in p
    assert p.count("Queen") == 1  # sin repetir
    assert "no text" in p.lower()


def test_prompt_limits_artists():
    p = ia.construir_prompt("L", [f"Artista {k}" for k in range(40)])
    assert "Artista 0" in p and "Artista 39" not in p


def test_artists_from_tracks_most_frequent_first():
    from listacd.spotify import Track
    ts = [Track("a", ["B"]), Track("b", ["A", "B"]), Track("c", ["C"]), Track("d", ["B"])]
    assert ia.artistas(ts)[0] == "B" and set(ia.artistas(ts)) == {"A", "B", "C"}


def test_openai_request_and_b64_answer():
    s = Sesion(Resp(200, {"data": [{"b64_json": base64.b64encode(png()).decode()}]}))
    img = ia.generar("openai", CLAVE, "un prompt", session=s)
    assert img.size == (64, 64)
    _, url, kw = s.llamadas[0]
    assert url == "https://api.openai.com/v1/images/generations"
    assert kw["headers"]["Authorization"] == f"Bearer {CLAVE}"
    assert kw["json"]["model"] == "gpt-image-1" and kw["json"]["prompt"] == "un prompt"
    assert kw["json"]["size"] == "1024x1024" and kw["timeout"] >= 60


def test_openai_answer_with_url():
    s = Sesion(Resp(200, {"data": [{"url": "https://img/x.png"}]}))
    assert ia.generar("openai", CLAVE, "p", session=s).getpixel((0, 0)) == (200, 0, 0)


@pytest.mark.parametrize("status,data,texto", [
    (401, {"error": {"code": "invalid_api_key"}}, "clave"),
    (429, {"error": {"code": "insufficient_quota"}}, "saldo"),
    (429, {"error": {"code": "rate_limit_exceeded"}}, "minuto"),
    (400, {"error": {"code": "moderation_blocked"}}, "otro nombre"),
    (403, {"error": {"message": "Your organization must be verified to use the model `gpt-image-1`"}}, "verific"),
    (500, None, "500"),
])
def test_openai_errors_are_explained_without_the_key(status, data, texto):
    s = Sesion(Resp(status, data))
    with pytest.raises(ia.ErrorIA) as e:
        ia.generar("openai", CLAVE, "p", session=s)
    assert texto in str(e.value) and CLAVE not in str(e.value)


def test_network_error_never_leaks_the_key():
    s = Sesion(exc=requests.ConnectionError(f"fallo con Bearer {CLAVE}"))
    with pytest.raises(ia.ErrorIA) as e:
        ia.generar("openai", CLAVE, "p", session=s)
    assert CLAVE not in str(e.value) and "conexión" in str(e.value)


def test_bad_image_and_missing_key():
    s = Sesion(Resp(200, {"data": [{"b64_json": base64.b64encode(b"basura").decode()}]}))
    with pytest.raises(ia.ErrorIA):
        ia.generar("openai", CLAVE, "p", session=s)
    with pytest.raises(ia.ErrorIA):
        ia.generar("openai", "", "p", session=Sesion())


def test_providers_catalog_is_extensible():
    assert "openai" in ia.PROVEEDORES
    p = ia.PROVEEDORES["openai"]
    assert p.nombre and p.web_clave.startswith("https://") and p.ayuda

    class Falso(ia.Proveedor):
        clave, nombre, web_clave, ayuda = "falso", "Falso", "https://x", "y"

        def pedir(self, api_key, prompt, session):
            return png((0, 200, 0))
    ia.registrar(Falso())
    try:
        assert ia.generar("falso", "k", "p").getpixel((0, 0)) == (0, 200, 0)
    finally:
        ia.PROVEEDORES.pop("falso")
