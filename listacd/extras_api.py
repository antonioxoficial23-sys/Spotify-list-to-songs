"""Puente de los extras (logros, «Tu año en CD», bandeja, «Preparar más tarde», título de la ventana).

`webapp.Api` hereda de `ExtrasMixin`. Lo público lo puede llamar la página (pywebview expone
todo lo que no empieza por «_»); los ganchos internos llevan «_».
"""

from __future__ import annotations

import base64
import threading
from datetime import datetime
from pathlib import Path

from . import bandeja, duplicados, logros
from .config import default_output_dir


def _cuanto(seg: float) -> str:
    m = max(1, round(seg / 60))
    h, m = divmod(m, 60)
    return f"{h} h {m} min" if h else f"{m} min"


class ExtrasMixin:
    # ------------------------------------------------------------- estado
    def _extras_init(self):
        self._extras = logros.ajustes()
        self._bandeja = bandeja.Bandeja(self._bandeja_abrir, self._bandeja_salir)
        self._despierto = bandeja.Despierto()
        self._segundo_plano = False
        self._cerrar_ya = False
        self._programa: dict | None = None
        self._titulo = ""

    def _ex(self, clave: str) -> bool:
        if not hasattr(self, "_extras"):
            self._extras_init()
        return bool(self._extras.get(clave, True))

    def extras_info(self):
        if not hasattr(self, "_extras"):
            self._extras_init()
        v = logros.vitrina()
        return {"ajustes": dict(self._extras), "bandeja": bandeja.disponible(), "años": logros.años(),
                "logros": {"hechos": sum(x["desbloqueado"] for x in v), "total": len(v)},
                "programa": self.programa_info()}

    def extras_guardar(self, data: dict):
        self._ex("sonidos")
        self._extras = logros.guardar_ajustes(data or {})
        return self.extras_info()

    # ------------------------------------------------------------- logros
    def _extras_logros(self, nuevos: list[dict]):
        if nuevos and self._ex("logros"):
            self._emit("logros", nuevos=nuevos)

    def _extras_evento(self, evento: str, clave: str | None = None):
        """Gancho para los eventos que cuentan para un logro (no debe romper nunca)."""
        try:
            self._extras_logros(logros.registrar(evento, clave))
        except Exception:
            pass

    def logros_vitrina(self):
        return logros.vitrina()

    def logros_comprobar(self):
        """Al abrir: logros que ya merecías por lo grabado antes (la página los enseña juntos)."""
        try:
            nuevos = logros.comprobar()
        except Exception:
            return []
        return nuevos if self._ex("logros") else []

    def resumen_anual(self, año=None):
        año = int(año or datetime.now().year)
        r = logros.resumen_anual(año)
        if r["discos"]:
            self._extras_evento("resumen")
        return r

    def resumen_guardar(self, data_url: str, año=None):
        """Guarda la tarjeta del resumen (PNG hecho con un canvas) en la carpeta de los discos."""
        cab, _, datos = (data_url or "").partition(",")
        if cab != "data:image/png;base64" or not datos:
            return {"ok": False, "message": "No se pudo crear la imagen."}
        try:
            png = base64.b64decode(datos, validate=True)
        except ValueError:
            return {"ok": False, "message": "No se pudo crear la imagen."}
        carpeta = Path(self._settings.output_dir or default_output_dir()).expanduser()
        path = carpeta / f"Tu {int(año or datetime.now().year)} en CD.png"
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            path.write_bytes(png)
        except OSError as exc:
            return {"ok": False, "message": f"No se pudo guardar la imagen en {carpeta}: {exc.strerror or exc}."}
        return {"ok": True, "path": str(path), "message": f"Guardada en {path}."}

    def resumen_abrir_carpeta(self):
        from .config import open_path

        carpeta = Path(self._settings.output_dir or default_output_dir()).expanduser()
        if carpeta.exists():
            open_path(carpeta)

    # ----------------------------------------------------- título y avisos
    def set_window_title(self, titulo: str):
        """El título de la ventana (barra de tareas): pywebview no copia el de la página."""
        titulo = str(titulo or "ListaCD")[:120]
        if titulo == getattr(self, "_titulo", "") or not self._window:
            return
        self._titulo = titulo
        try:
            self._window.set_title(titulo)
        except Exception:
            pass

    def _extras_visto(self, kind: str, data: dict):
        """Ve pasar cada evento de la página: logros, avisos de Windows y texto del icono."""
        if kind == "logros":
            return
        try:
            self._ex("logros")
            b = self._bandeja
            if kind == "progress":
                b.tooltip(f"ListaCD: {data.get('done', 0)} de {data.get('total', 0)} preparadas")
            elif kind == "burn_progress":
                b.tooltip(f"ListaCD: {round(100 * (data.get('frac') or 0))} % grabando el CD {data.get('disc')}")
            elif kind == "job_done" and not data.get("cancelled"):
                n = len(data.get("discs") or [])
                if self._col and duplicados.analizar(self._col.tracks).get("quitadas"):
                    self._extras_evento("sin_repetidas")
                self._aviso(("Tu CD está listo" if n == 1 else f"Tus {n} CD están listos") if n else
                            "No se pudo preparar ninguna canción",
                            "Abre ListaCD para grabarlos." if n else "Abre ListaCD para ver qué ha pasado.")
                self._despierto.activar(bool(self._programa))
            elif kind == "job_error":
                self._aviso("No se pudo preparar", "Abre ListaCD para ver qué ha pasado.")
                self._despierto.activar(bool(self._programa))
            elif kind == "burn_done":
                self._extras_logros(logros.comprobar())
                self._aviso(f"CD {data.get('disc')} grabado",
                            "Mete otro CD-R virgen para el siguiente." if data.get("more") else "Ya puedes llevártelo al coche.")
            elif kind == "burn_error":
                self._aviso(f"No se pudo grabar el CD {data.get('disc')}", "Abre ListaCD para ver qué ha pasado.")
        except Exception:
            pass

    def _aviso(self, titulo: str, texto: str):
        if self._segundo_plano:
            self._bandeja.avisar(titulo, texto)
            self._bandeja.tooltip(f"ListaCD: {titulo}")

    # ------------------------------------------------- bandeja del sistema
    def _extras_cerrar(self):
        """Al cerrar con trabajo: la página ofrece «Seguir en segundo plano». None = como siempre."""
        if getattr(self, "_cerrar_ya", False):
            return True
        if (self._busy or self._programa_activo()) and self._ex("bandeja") and bandeja.disponible():
            self._emit("cerrar", grabando=bool(self._burning), programa=self._programa_activo())
            return False
        return None

    def segundo_plano(self):
        """Esconde la ventana y deja el icono en la bandeja; avisa al terminar."""
        self._ex("bandeja")
        if not self._bandeja.mostrar("ListaCD sigue trabajando"):
            return {"ok": False, "message": "No se puede usar la bandeja del sistema en este ordenador."}
        self._segundo_plano = True
        self._despierto.activar(True)
        if self._window:
            try:
                self._window.hide()
            except Exception:
                pass
        quien = "La grabación" if self._burning else "La preparación" if self._busy else "ListaCD"
        self._bandeja.avisar("ListaCD sigue en segundo plano", f"{quien} continúa. Te avisaremos al terminar.")
        return {"ok": True}

    def _bandeja_abrir(self):
        self._segundo_plano = False
        if not (self._busy or self._programa_activo()):
            self._despierto.activar(False)
        self._bandeja.quitar()
        if self._window:
            try:
                self._window.show()
                self._window.restore()
            except Exception:
                pass

    def _bandeja_salir(self):
        if self._busy:  # que lo decida la página, con la ventana a la vista
            self._bandeja_abrir()
            self._emit("cerrar", grabando=bool(self._burning), programa=self._programa_activo())
            return
        self.cerrar_ya()

    def cerrar_ya(self):
        """«Cancelar y cerrar» (o «Salir» desde la bandeja)."""
        self._cerrar_ya = True
        self.programa_cancelar()
        self._cancel.set()
        self._despierto.activar(False)
        self._bandeja.quitar()
        if self._window:
            try:
                self._window.destroy()
            except Exception:
                pass

    # ----------------------------------------------- preparar más tarde
    def _programa_activo(self) -> bool:
        return bool(getattr(self, "_programa", None))

    def programa_info(self):
        p = getattr(self, "_programa", None)
        if not p:
            return {"activo": False}
        falta = (p["cuando"] - datetime.now()).total_seconds()
        return {"activo": True, "hora": p["hora"], "cuando": p["cuando"].isoformat(timespec="seconds"),
                "texto": f"Se preparará a las {p['hora']} (dentro de {_cuanto(falta)}). Deja el ordenador encendido."}

    def programar(self, hora: str, excluded=None, order=None, fijas=None):
        """«Preparar más tarde»: empieza a preparar sola a la hora dada, con la app abierta."""
        self._ex("bandeja")
        if not self._col:
            return {"ok": False, "message": "Primero carga una lista."}
        if self._busy:
            return {"ok": False, "message": "Espera a que termine lo que se está haciendo."}
        cuando = bandeja.proxima(hora)
        if not cuando:
            return {"ok": False, "message": "Escribe la hora así: 02:30."}
        self.programa_cancelar()
        t = threading.Timer(max(0.0, (cuando - datetime.now()).total_seconds()), self._programa_disparar)
        t.daemon = True
        self._programa = {"hora": cuando.strftime("%H:%M"), "cuando": cuando, "excluded": list(excluded or []), "order": order, "fijas": fijas, "timer": t,
                         "col": self._col}  # atado a ESTA lista: si cambia, se anula
        t.start()
        self._despierto.activar(True)
        self._extras_evento("programa")
        return {"ok": True, **self.programa_info()}

    def programa_cancelar(self):
        p, self._programa = getattr(self, "_programa", None), None
        if p:
            p["timer"].cancel()
            if not (self._busy or self._segundo_plano):
                self._despierto.activar(False)
        return {"ok": True}

    def _lista_cambiada(self):
        """Lo llaman los sitios que cambian `self._col`: lo programado era para la lista anterior."""
        if getattr(self, "_programa", None):
            self.programa_cancelar()

    def _programa_disparar(self):
        p, self._programa = self._programa, None
        if not p:
            return
        if p.get("col") is not None and p["col"] is not self._col:
            self._despierto.activar(self._busy or self._segundo_plano)
            self._emit("programa", estado="anulado", excluded=p["excluded"])
            return
        ok = bool(self.start(p["excluded"], p.get("order"), p.get("fijas")))
        self._emit("programa", estado="empezado" if ok else "fallo", excluded=p["excluded"])
        if ok:
            self._bandeja.tooltip("ListaCD: preparando los CD")
        else:
            self._despierto.activar(self._segundo_plano)
            self._aviso("No se pudo empezar a preparar", "Abre ListaCD para ver qué ha pasado.")
