"""Seguir en segundo plano: icono en la bandeja del sistema, avisos de Windows y no suspender el PC.

pystray es opcional: si no está (Linux sin escritorio, pruebas) todo esto no hace nada y
la app se comporta como siempre.
"""

from __future__ import annotations

import re
import sys
import threading
from datetime import datetime, timedelta

from .config import resource_dir

APP = "ListaCD"


def _pystray():
    try:
        import pystray  # noqa: F401

        return pystray
    except Exception:  # sin pystray o sin escritorio (DISPLAY)
        return None


def disponible() -> bool:
    return _pystray() is not None


def proxima(hhmm: str, ahora: datetime | None = None) -> datetime | None:
    """La próxima vez que el reloj marque «HH:MM» (hoy si aún no ha pasado, si no mañana)."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", hhmm or "")
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    ahora = ahora or datetime.now()
    t = ahora.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
    return t if t > ahora else t + timedelta(days=1)


def _imagen():
    from PIL import Image, ImageDraw

    ico = resource_dir() / "assets" / "listacd.ico"
    try:
        return Image.open(ico)
    except Exception:  # un CD-R sencillo
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        g = ImageDraw.Draw(img)
        g.ellipse((2, 2, 62, 62), fill="#DCE1E6", outline="#0E6470", width=4)
        g.ellipse((24, 24, 40, 40), fill="#0E6470")
        return img


class Bandeja:
    """Icono de ListaCD en la bandeja, con «Abrir ListaCD» y «Salir»."""

    def __init__(self, al_abrir, al_salir):
        self._abrir, self._salir = al_abrir, al_salir
        self._icon = None

    @property
    def activa(self) -> bool:
        return self._icon is not None

    def mostrar(self, texto: str = APP) -> bool:
        if self._icon:
            return True
        pystray = _pystray()
        if not pystray:
            return False
        try:
            menu = pystray.Menu(pystray.MenuItem("Abrir ListaCD", lambda *_: self._abrir(), default=True),
                                pystray.MenuItem("Salir", lambda *_: self._salir()))
            self._icon = pystray.Icon(APP, _imagen(), texto[:120], menu)
            threading.Thread(target=self._icon.run, daemon=True).start()
            return True
        except Exception:
            self._icon = None
            return False

    def tooltip(self, texto: str) -> None:
        if self._icon:
            try:
                self._icon.title = texto[:120]
            except Exception:
                pass

    def avisar(self, titulo: str, mensaje: str) -> None:
        """Notificación de Windows (sale del icono de la bandeja)."""
        if self._icon:
            try:
                self._icon.notify(mensaje, titulo)
            except Exception:
                pass

    def quitar(self) -> None:
        icon, self._icon = self._icon, None
        if icon:
            try:
                icon.stop()
            except Exception:
                pass


class Despierto:
    """Evita que Windows se suspenda mientras hay algo pendiente (SetThreadExecutionState).

    El estado vale mientras viva el hilo que lo pide, así que hay un hilo propio que espera.
    """

    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001

    def __init__(self):
        self._fin: threading.Event | None = None

    def activar(self, si: bool) -> None:
        if si and self._fin is None:
            self._fin = threading.Event()
            threading.Thread(target=self._mantener, args=(self._fin,), daemon=True).start()
        elif not si and self._fin is not None:
            self._fin.set()
            self._fin = None

    def _mantener(self, fin: threading.Event) -> None:
        f = None
        if sys.platform == "win32":
            try:
                import ctypes

                f = ctypes.windll.kernel32.SetThreadExecutionState
                f(self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED)
            except Exception:
                f = None
        fin.wait()
        if f:
            try:
                f(self.ES_CONTINUOUS)
            except Exception:
                pass
