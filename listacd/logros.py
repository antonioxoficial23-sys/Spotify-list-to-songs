"""Logros, resumen del año («Tu año en CD») y ajustes de los extras.

Los logros se calculan a partir del historial de discos grabados (`history.py`) y de unos pocos
contadores de eventos (carátulas impresas, archivos propios usados…). Todo se guarda en
`logros.json`, en la carpeta de datos de la app. Nada de esto debe impedir preparar o grabar:
cualquier fallo de lectura o escritura se ignora.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime

from . import history
from .config import config_dir

_LOCK = threading.Lock()
AJUSTES = {"sonidos": True, "logros": True, "bandeja": True, "animaciones": True}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
DIAS = ["los lunes", "los martes", "los miércoles", "los jueves", "los viernes", "los sábados", "los domingos"]
_DISCO = re.compile(r"\s*\(Disco (\d+)\)$")


@dataclass(frozen=True)
class Logro:
    id: str
    titulo: str
    texto: str
    sello: str  # lo que se lee en la pegatina (1–4 caracteres)
    clave: str = ""  # estadística que se compara con `meta`
    meta: int = 1


CATALOGO = [
    Logro("primer-cd", "Primer CD", "Grabaste tu primer CD con ListaCD.", "1", "discos", 1),
    Logro("diez-cd", "10 CD grabados", "Ya tienes la guantera bien surtida.", "10", "discos", 10),
    Logro("cincuenta-cd", "50 CD grabados", "Tu coche tiene más música que la radio.", "50", "discos", 50),
    Logro("cien-canciones", "100 canciones", "Has grabado 100 canciones en total.", "100", "canciones", 100),
    Logro("mil-canciones", "1000 canciones", "Mil canciones grabadas. Eso son muchos kilómetros.", "1000", "canciones", 1000),
    Logro("maraton", "Maratón", "Una lista con más de 5 horas de música grabada en CD.", "5 h", "maraton", 1),
    Logro("saga", "Trilogía", "Una lista repartida en 3 CD o más.", "3+", "saga", 3),
    Logro("al-limite", "Hasta el borde", "Un CD de audio de más de 78 minutos: aprovechado al segundo.", "79′", "al_limite", 1),
    Logro("mp3-cien", "Todo en uno", "Un CD MP3 con más de 100 canciones.", "MP3", "mp3_cien", 1),
    Logro("sin-repetidas", "Sin repetidas", "Preparaste una lista y te quitamos las canciones repetidas.", "2→1", "sin_repetidas", 1),
    Logro("rescatador", "Rescatador", "Usaste un archivo tuyo para una canción que faltaba.", "SOS", "rescate", 1),
    Logro("primera-caratula", "Hecho a mano", "Imprimiste tu primera carátula.", "A4", "caratula", 1),
    Logro("coleccionista", "Coleccionista de carátulas", "Cinco carátulas impresas para tus cajas.", "×5", "caratula", 5),
    Logro("otra-copia", "Otra copia, por favor", "Grabaste dos veces el mismo CD.", "×2", "copia", 1),
    Logro("eclectico", "Oído ecléctico", "Canciones de 50 artistas distintos en tus CD.", "ABC", "artistas", 50),
    Logro("buho", "Búho", "Grabaste un CD entre las 0:00 y las 6:00.", "☾", "buho", 1),
    Logro("navidad", "Villancicos en la guantera", "Grabaste un CD en Navidad (del 24 de diciembre al 6 de enero).", "★", "navidad", 1),
    Logro("constante", "Siempre con música", "CD grabados en 3 meses distintos.", "3 m", "meses", 3),
    Logro("noche", "Turno de noche", "Programaste una preparación con «Preparar más tarde».", "zZ", "programa", 1),
    Logro("wrapped", "Mirada atrás", "Viste el resumen de tu año en CD.", "año", "resumen", 1),
]
EVENTOS = {"rescate", "caratula", "sin_repetidas", "programa", "resumen"}


# ------------------------------------------------------------------ archivo
def _path():
    return config_dir() / "logros.json"


def _leer() -> dict:
    try:
        d = json.loads(_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _escribir(d: dict) -> None:
    try:
        _path().write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def ajustes() -> dict:
    guardado = _leer().get("ajustes") or {}
    return {k: bool(guardado.get(k, v)) for k, v in AJUSTES.items()}


def guardar_ajustes(nuevos: dict) -> dict:
    with _LOCK:
        d = _leer()
        a = {k: bool(nuevos[k]) if k in nuevos else v for k, v in ajustes().items()}
        d["ajustes"] = a
        _escribir(d)
    return a


# ---------------------------------------------------------- estadísticas
def _fecha(e: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(e.get("fecha", ""))
    except (TypeError, ValueError):
        return None


def _base(name: str) -> tuple[str, int]:
    m = _DISCO.search(name or "")
    return ((name or "")[:m.start()] if m else (name or "")), (int(m.group(1)) if m else 1)


def _artistas(t: dict) -> list[str]:
    a = t.get("artists")
    return [x for x in a if x] if isinstance(a, list) else []


def estadisticas(entries: list[dict]) -> dict:
    entries = [e for e in entries if isinstance(e, dict) and e.get("tracks")]
    por_lista: dict[str, dict[int, float]] = defaultdict(dict)
    nombres = Counter()
    artistas, meses = set(), set()
    st = Counter()
    for e in entries:
        seg = sum(e.get("seconds") or [])
        base, n = _base(e.get("name", ""))
        por_lista[base][n] = max(por_lista[base].get(n, 0), seg)  # las copias no suman
        copias = max(1, int(e.get("copias") or 1))  # history junta las copias del mismo disco en una entrada
        nombres[e.get("name", "")] += copias
        st["discos"] += copias
        st["canciones"] += len(e["tracks"]) * copias
        st["saga"] = max(st["saga"], n)
        if e.get("mode") == "audio" and seg > 78 * 60:
            st["al_limite"] = 1
        if e.get("mode") == "mp3" and len(e["tracks"]) > 100:
            st["mp3_cien"] = 1
        for t in e["tracks"]:
            artistas.update(a.lower() for a in _artistas(t))
            if t.get("local_path"):
                st["rescate_hist"] = 1
        f = _fecha(e)
        if f:
            meses.add((f.year, f.month))
            if f.hour < 6:
                st["buho"] = 1
            if (f.month == 12 and f.day >= 24) or (f.month == 1 and f.day <= 6):
                st["navidad"] = 1
    st["maraton"] = int(any(sum(d.values()) > 5 * 3600 for d in por_lista.values()))
    st["copia"] = int(any(v >= 2 for v in nombres.values()))
    st["artistas"] = len(artistas)
    st["meses"] = len(meses)
    return dict(st)


def _valores(contadores: dict, entries: list[dict] | None = None) -> dict:
    v = estadisticas(history.load() if entries is None else entries)
    for k in EVENTOS:
        v[k] = int(contadores.get(k, 0))
    v["rescate"] = max(v["rescate"], v.pop("rescate_hist", 0))
    return v


def _info(lg: Logro, valores: dict, hechos: dict) -> dict:
    valor = int(valores.get(lg.clave, 0))
    return {"id": lg.id, "titulo": lg.titulo, "texto": lg.texto, "sello": lg.sello,
            "desbloqueado": lg.id in hechos, "fecha": hechos.get(lg.id, ""),
            "progreso": [min(valor, lg.meta), lg.meta]}


def comprobar(entries: list[dict] | None = None) -> list[dict]:
    """Logros recién conseguidos (y los apunta). Llamar tras grabar o tras un evento."""
    with _LOCK:
        d = _leer()
        hechos = d.get("desbloqueados") if isinstance(d.get("desbloqueados"), dict) else {}
        valores = _valores(d.get("contadores") or {}, entries)
        ahora = datetime.now().isoformat(timespec="seconds")
        nuevos = []
        for lg in CATALOGO:
            if lg.id not in hechos and valores.get(lg.clave, 0) >= lg.meta:
                hechos[lg.id] = ahora
                nuevos.append(_info(lg, valores, hechos))
        if nuevos:
            d["desbloqueados"] = hechos
            _escribir(d)
        return nuevos


def registrar(evento: str, clave: str | None = None) -> list[dict]:
    """Suma un evento (p. ej. «caratula») y devuelve los logros recién conseguidos.

    `clave` = qué cosa es (p. ej. el PDF de la carátula): la misma solo cuenta una vez.
    """
    if evento not in EVENTOS:
        return []
    with _LOCK:
        d = _leer()
        if clave:
            vistos = d.get("vistos") if isinstance(d.get("vistos"), dict) else {}
            lista = vistos.get(evento) if isinstance(vistos.get(evento), list) else []
            h = hashlib.sha1(clave.encode("utf-8", "replace")).hexdigest()[:16]
            if h in lista:
                return []
            vistos[evento] = (lista + [h])[-500:]
            d["vistos"] = vistos
        c = d.get("contadores") if isinstance(d.get("contadores"), dict) else {}
        c[evento] = int(c.get(evento, 0)) + 1
        d["contadores"] = c
        _escribir(d)
    return comprobar()


def vitrina() -> list[dict]:
    d = _leer()
    hechos = d.get("desbloqueados") if isinstance(d.get("desbloqueados"), dict) else {}
    valores = _valores(d.get("contadores") or {})
    return [_info(lg, valores, hechos) for lg in CATALOGO]


# ------------------------------------------------------- resumen del año
def años() -> list[int]:
    return sorted({f.year for f in map(_fecha, history.load()) if f}, reverse=True)


def resumen_anual(año: int, entries: list[dict] | None = None) -> dict:
    """«Tu año en CD»: lo grabado en `año` contado de forma que se pueda enseñar en tarjetas."""
    todos = history.load() if entries is None else entries
    es = [(e, f) for e in todos if isinstance(e, dict) and e.get("tracks") and (f := _fecha(e)) and f.year == año]
    out = {"año": año, "discos": sum(max(1, int(e.get("copias") or 1)) for e, _ in es), "canciones": 0, "segundos": 0, "artistas": 0, "listas": 0,
           "artista": None, "cancion": None, "mes": None, "modo": {"audio": 0, "mp3": 0},
           "mas_largo": None, "franja": "", "dia": "", "primero": None, "logros": 0}
    if not es:
        return out
    artistas, canciones, nombres = Counter(), Counter(), {}
    meses, horas, dias = Counter(), Counter(), Counter()
    listas: dict[str, float] = defaultdict(float)
    for e, f in es:
        seg = sum(e.get("seconds") or [])
        out["canciones"] += len(e["tracks"])
        out["segundos"] += round(seg)
        out["modo"]["mp3" if e.get("mode") == "mp3" else "audio"] += max(1, int(e.get("copias") or 1))
        base, _ = _base(e.get("name", ""))
        listas[base] += seg
        meses[f.month] += 1
        horas[f.hour] += 1
        dias[f.weekday()] += 1
        for t in e["tracks"]:
            arts = _artistas(t)
            for a in arts:
                artistas[a] += 1
            clave = ((t.get("title") or "").strip().lower(), (arts[0] if arts else "").lower())
            canciones[clave] += 1
            nombres.setdefault(clave, (t.get("title") or "", ", ".join(arts)))
    out["artistas"], out["listas"] = len(artistas), len(listas)
    if artistas:
        nombre, n = max(artistas.items(), key=lambda kv: (kv[1], kv[0]))
        out["artista"] = {"nombre": nombre, "canciones": n}
    clave, veces = max(canciones.items(), key=lambda kv: kv[1])
    out["cancion"] = {"titulo": nombres[clave][0], "artista": nombres[clave][1], "veces": veces}
    mes, n = max(meses.items(), key=lambda kv: (kv[1], -kv[0]))
    out["mes"] = {"nombre": MESES[mes - 1], "discos": n}
    nombre, seg = max(listas.items(), key=lambda kv: kv[1])
    out["mas_largo"] = {"name": nombre, "seconds": round(seg)}
    franjas = Counter()
    for h, n in horas.items():
        franjas["de madrugada" if h < 6 else "por la mañana" if h < 14 else "por la tarde" if h < 21 else "por la noche"] += n
    out["franja"] = franjas.most_common(1)[0][0]
    out["dia"] = DIAS[dias.most_common(1)[0][0]]
    e0, f0 = min(es, key=lambda x: x[1])
    out["primero"] = {"name": e0.get("name", ""), "fecha": f0.isoformat(timespec="seconds")}
    hechos = _leer().get("desbloqueados") or {}
    out["logros"] = sum(1 for v in hechos.values() if str(v).startswith(str(año)))
    return out
