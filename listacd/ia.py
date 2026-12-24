"""Portada con IA, con la clave del propio usuario (opcional, en Ajustes).

Solo para listas propias y mezclas: un álbum que ya existe lleva siempre su carátula original (lo
decide `caratula.Opciones.oficial`). Al servicio se envían solo el nombre de la lista y los nombres de
sus artistas. La clave nunca se escribe en mensajes, avisos ni registros.

Para añadir otro servicio: una subclase de `Proveedor` con `pedir()` que devuelva los bytes de la
imagen y `registrar(MiProveedor())`.
"""

from __future__ import annotations

import base64
import io
from collections import Counter

import requests
from PIL import Image

TIMEOUT = 180  # generar una imagen tarda de 20 s a un minuto largo
MAX_ARTISTAS = 8


class ErrorIA(Exception):
    """Fallo explicado para el usuario (sin la clave)."""


def artistas(tracks) -> list[str]:
    """Artistas de las canciones, los más repetidos primero."""
    c = Counter(a.strip() for t in tracks for a in (getattr(t, "artists", None) or []) if a and a.strip())
    return [a for a, _ in c.most_common()]


def construir_prompt(titulo: str, nombres: list[str], generos: list[str] | None = None) -> str:
    vistos: list[str] = []
    for n in nombres:
        if n and n not in vistos:
            vistos.append(n)
    vistos = vistos[:MAX_ARTISTAS]
    musica = f" Mood and visual style inspired by the music of {', '.join(vistos)}." if vistos else ""
    if generos:
        musica += f" Genres: {', '.join(dict.fromkeys(generos))}."
    return (f'Square album cover artwork for a personal music mix called "{titulo}".{musica} '
            "Bold, striking, original illustration or photography with rich colours, sharp and suitable "
            "for printing at 12 x 12 cm. No text, no letters, no numbers, no logos, no watermarks and no "
            "recognisable faces of real people. Keep the lower third of the image calm and simple, "
            "because the title will be printed over it.")


class Proveedor:
    clave = ""
    nombre = ""
    web_clave = ""   # dónde se consigue la clave
    ayuda = ""       # cómo conseguirla, en una frase

    def pedir(self, api_key: str, prompt: str, session) -> bytes:  # pragma: no cover - abstracto
        raise NotImplementedError


class OpenAIImages(Proveedor):
    clave = "openai"
    nombre = "OpenAI (gpt-image-1)"
    web_clave = "https://platform.openai.com/api-keys"
    ayuda = ("Entra en platform.openai.com, «API keys», «Create new secret key», y copia la clave "
             "(empieza por «sk-»). Es de pago: cada portada cuesta unos céntimos.")
    URL = "https://api.openai.com/v1/images/generations"
    MODELO = "gpt-image-1"

    def pedir(self, api_key: str, prompt: str, session) -> bytes:
        try:
            r = session.post(self.URL, timeout=TIMEOUT,
                             headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                             json={"model": self.MODELO, "prompt": prompt, "size": "1024x1024", "n": 1,
                                   "quality": "high"})
        except requests.Timeout:
            raise ErrorIA("OpenAI ha tardado demasiado en responder. Vuelve a probar en un rato.") from None
        except requests.RequestException:
            raise ErrorIA("No se pudo conectar con OpenAI. Comprueba la conexión a internet y vuelve a probar.") from None
        if r.status_code != 200:
            raise ErrorIA(self._explicar(r))
        try:
            dato = r.json()["data"][0]
        except (ValueError, KeyError, IndexError, TypeError):
            raise ErrorIA("OpenAI respondió algo inesperado. Vuelve a probar.") from None
        if dato.get("b64_json"):
            try:
                return base64.b64decode(dato["b64_json"])
            except ValueError:
                raise ErrorIA("OpenAI devolvió una imagen dañada. Vuelve a probar.") from None
        if dato.get("url"):
            try:
                return session.get(dato["url"], timeout=60).content
            except requests.RequestException:
                raise ErrorIA("No se pudo descargar la imagen de OpenAI. Vuelve a probar.") from None
        raise ErrorIA("OpenAI no devolvió ninguna imagen. Vuelve a probar.")

    @staticmethod
    def _explicar(r) -> str:
        try:
            err = (r.json() or {}).get("error") or {}
        except (ValueError, AttributeError):
            err = {}
        code, msg = str(err.get("code") or ""), str(err.get("message") or "").lower()
        if r.status_code == 401:
            return "OpenAI no acepta la clave. Revísala en Ajustes, «Avanzado», «Portada con IA» (empieza por «sk-»)."
        if r.status_code == 429 and ("quota" in code or "billing" in code or "quota" in msg):
            return ("Tu cuenta de OpenAI no tiene saldo. Añade saldo en platform.openai.com («Billing») "
                    "y vuelve a probar.")
        if r.status_code == 429:
            return "OpenAI recibe demasiadas peticiones ahora mismo. Espera un minuto y vuelve a probar."
        if "verif" in msg:
            return ("OpenAI pide verificar tu organización para usar este modelo: en platform.openai.com, "
                    "«Settings», «Organization», «Verify». Después vuelve a probar.")
        if r.status_code == 400 and ("moderation" in code or "safety" in msg or "moderation" in msg):
            return ("OpenAI no ha querido dibujar esta portada (su filtro de contenido). Prueba a cambiar "
                    "el nombre de la lista o elige otro estilo; puedes ponerle otro nombre y volver a probar.")
        return f"OpenAI respondió con un error ({r.status_code}). Vuelve a probar en un rato."


PROVEEDORES: dict[str, Proveedor] = {}


def registrar(p: Proveedor) -> None:
    PROVEEDORES[p.clave] = p


registrar(OpenAIImages())


def generar(proveedor: str, api_key: str, prompt: str, session=None) -> Image.Image:
    """Pide la imagen al servicio. Lanza ErrorIA con un mensaje para el usuario."""
    api_key = (api_key or "").strip()
    p = PROVEEDORES.get(proveedor) or PROVEEDORES["openai"]
    if not api_key:
        raise ErrorIA(f"Falta la clave de {p.nombre}. {p.ayuda} Pégala en Ajustes, «Avanzado», «Portada con IA».")
    datos = p.pedir(api_key, prompt, session or requests.Session())
    try:
        im = Image.open(io.BytesIO(datos))
        im.load()
        return im.convert("RGB")
    except Exception:
        raise ErrorIA(f"{p.nombre} devolvió una imagen que no se puede abrir. Vuelve a probar.") from None
