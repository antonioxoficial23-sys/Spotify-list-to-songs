"""Listas inteligentes: mezclar, ordenar para conducir, intercalar listas y el «modo viaje».

Todo trabaja con posiciones de la lista (1..N) y devuelve un orden o una selección; no toca la red.
"""

from __future__ import annotations

import math
import random
import re
import unicodedata
from dataclasses import dataclass

from . import cd

DURACION_DESCONOCIDA = 210  # 3:30: para estimar los CD de canciones sin duración (texto libre sin buscar)


@dataclass
class Pista:
    index: int
    artist: str
    seconds: float
    popularity: int = 0
    lufs: float | None = None  # sonoridad medida al preparar (si ya se preparó alguna vez)
    origen: str = ""


def _clave_artista(a: str) -> str:
    a = (a or "").split(",")[0].strip().lower()
    a = unicodedata.normalize("NFKD", a)
    return "".join(c for c in a if not unicodedata.combining(c))


# ------------------------------------------------------------------- mezclar
def mezclar(pistas: list[Pista], rng: random.Random | None = None) -> list[int]:
    """Orden aleatorio sin dos canciones seguidas del mismo artista (si se puede)."""
    rng = rng or random.Random()
    resto = list(pistas)
    rng.shuffle(resto)
    out: list[Pista] = []
    ultimo = None
    while resto:
        cuenta: dict[str, int] = {}
        for p in resto:
            k = _clave_artista(p.artist)
            cuenta[k] = cuenta.get(k, 0) + 1
        # Si un artista tiene más de la mitad de lo que queda, hay que ponerlo ya o no habrá hueco
        k_max = max(cuenta, key=cuenta.get)
        if cuenta[k_max] > (len(resto) + 1) // 2 and k_max != ultimo:
            cand = [p for p in resto if _clave_artista(p.artist) == k_max]
        else:
            cand = [p for p in resto if _clave_artista(p.artist) != ultimo or not p.artist] or resto
        elegida = cand[0]  # resto ya está barajado
        resto.remove(elegida)
        out.append(elegida)
        ultimo = _clave_artista(elegida.artist) if elegida.artist else None
    return [p.index for p in _separar_artistas(out)]  # por si al final no quedó más remedio


def _separar_artistas(orden: list[Pista]) -> list[Pista]:
    """Deshace parejas seguidas del mismo artista cambiando con la canción más cercana que encaje."""
    o = list(orden)
    k = [_clave_artista(p.artist) for p in o]

    def choca(i: int) -> bool:  # la canción i y su vecina anterior son del mismo artista
        return 0 < i < len(o) and bool(k[i]) and k[i] == k[i - 1]

    for i in range(1, len(o)):
        if not choca(i):
            continue
        for j in list(range(i + 1, len(o))) + list(range(i - 2, -1, -1)):
            o[i], o[j], k[i], k[j] = o[j], o[i], k[j], k[i]
            if not any(choca(x) for x in {i, i + 1, j, j + 1}):
                break
            o[i], o[j], k[i], k[j] = o[j], o[i], k[j], k[i]
    return o


# ------------------------------------------------------- orden para conducir
def energia(pistas: list[Pista]) -> tuple[dict[int, float], str]:
    """Una «energía» de 0 a 1 por canción y de dónde sale: 'volumen', 'popularidad' o 'duracion'.

    Sin descargar no se sabe el ritmo de una canción. Si ya se preparó, se usa lo fuerte que suena
    (las animadas suelen estar más «masterizadas»); si no, su popularidad en Spotify; y si tampoco,
    su duración (las de 2:30 a 4:30, formato radio, suelen ser las movidas; las muy largas, lentas).
    """
    n = len(pistas) or 1
    con_lufs = [p for p in pistas if p.lufs is not None]
    con_pop = [p for p in pistas if p.popularity > 0]
    if len(con_lufs) >= 0.6 * n:
        fuente, valor = "volumen", {p.index: p.lufs for p in con_lufs}
    elif len(con_pop) >= 0.6 * n:
        fuente, valor = "popularidad", {p.index: float(p.popularity) for p in con_pop}
    else:
        def radio(s: float) -> float:
            if not s:
                return 0.5
            if 150 <= s <= 270:
                return 1.0 - abs(s - 210) / 600
            return max(0.0, 0.9 - abs(s - 210) / 300)
        return {p.index: radio(p.seconds) for p in pistas}, "duracion"
    # Por puesto (rango) para que no importe la escala; las que no tienen dato, en medio
    orden = sorted(valor, key=valor.get)
    rango = {i: (k / (len(orden) - 1) if len(orden) > 1 else 0.5) for k, i in enumerate(orden)}
    return {p.index: rango.get(p.index, 0.5) for p in pistas}, fuente


def _curva(k: int, n: int) -> float:
    """Arranque animado, sube hasta el 60 % del viaje y baja suave al final; con un vaivén para
    que no vayan dos tranquilas seguidas."""
    x = k / max(1, n - 1)
    base = 0.7 + 0.3 * (x / 0.6) if x <= 0.6 else 1.0 - 0.65 * ((x - 0.6) / 0.4)
    return base + (0.12 if k % 2 == 0 else -0.12)


EXPLICA_ORDEN = {
    "volumen": "Ordenadas para conducir: empiezan animadas, suben hacia la mitad y acaban más tranquilas, "
               "alternando para que no vayan dos lentas seguidas y sin repetir artista seguido. La energía "
               "sale de lo fuerte que suena cada canción (ya la habías preparado).",
    "popularidad": "Ordenadas para conducir: no se puede saber el ritmo de una canción antes de descargarla, "
                   "así que se usa su popularidad en Spotify. Las más conocidas van hacia la mitad del viaje, "
                   "alternando con otras, y sin repetir artista seguido.",
    "duracion": "Ordenadas para conducir: no se puede saber el ritmo de una canción antes de descargarla, "
                "así que se usa su duración. Las de 3 a 4 minutos (las de radio, que suelen ser las movidas) "
                "van hacia la mitad; las más largas y lentas, al final. Sin repetir artista seguido. "
                "Cuando prepares los CD una vez, este orden usará lo fuerte que suena cada una.",
}


def orden_conducir(pistas: list[Pista]) -> tuple[list[int], str]:
    """Orden con «curva de energía» para el coche. Devuelve (orden, explicación)."""
    if len(pistas) < 3:
        return [p.index for p in pistas], EXPLICA_ORDEN["duracion"]
    e, fuente = energia(pistas)
    n = len(pistas)
    puestos = sorted(range(n), key=lambda k: _curva(k, n))
    por_energia = sorted(pistas, key=lambda p: (e[p.index], -p.index))
    out: list[Pista | None] = [None] * n
    for puesto, p in zip(puestos, por_energia):
        out[puesto] = p
    return [p.index for p in _separar_artistas(out)], EXPLICA_ORDEN[fuente]


# --------------------------------------------------------------- intercalar
def intercalar(pistas: list[Pista]) -> list[int]:
    """Una de cada lista por turnos (como «Blend» de Spotify), respetando el orden de cada una."""
    grupos: dict[str, list[int]] = {}
    for p in pistas:
        grupos.setdefault(p.origen, []).append(p.index)
    colas = list(grupos.values())
    out: list[int] = []
    while any(colas):
        for c in colas:
            if c:
                out.append(c.pop(0))
    return out


# --------------------------------------------------------------- modo viaje
def parse_duracion(texto: str) -> int | None:
    """«3 h 40», «3h40», «3:40», «220 min», «2,5 h», «2 horas y media», «media hora», «hora y cuarto»,
    «90» (min) → segundos."""
    t = (texto or "").strip().lower().replace(",", ".")
    if not t:
        return None
    t = " ".join(t.split())
    t = re.sub(r"\bmedia hora\b", "30 min", t)  # «media hora», «hora y media», «una hora y cuarto»
    t = re.sub(r"^(una|un)\s+", "1 ", t)
    t = t.replace("horas", "h").replace("hora", "h").replace("minutos", "min").replace("mins", "min")
    if re.match(r"^h\b", t):
        t = "1 " + t
    media = " y media" in t or "y media" in t
    cuarto = 900 if "y cuarto" in t else -900 if "menos cuarto" in t else 0
    t = t.replace("y media", "").replace("y cuarto", "").replace("menos cuarto", "").replace(" y ", " ")
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", t)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60
    m = re.fullmatch(r"\s*(?:(\d+(?:\.\d+)?)\s*h)?\s*(?:(\d+)\s*(?:min|m|')?)?\s*", t)
    if not m or not (m.group(1) or m.group(2)):
        return None
    h = float(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    if not m.group(1) and (media or cuarto):
        return None
    seg = int(round(h * 3600)) + mins * 60 + (1800 if media else 0) + cuarto
    return seg if 0 < seg <= 48 * 3600 else None


def _largo(sec: float) -> str:
    sec = int(round(sec))
    h, m = sec // 3600, round((sec % 3600) / 60)
    if m == 60:
        h, m = h + 1, 0
    return f"{h} h {m} min" if h and m else f"{h} h" if h else f"{m} min"


def elegir_viaje(pistas: list[Pista], objetivo_s: float, mode: str) -> dict:
    """Elige canciones para llenar el viaje sin pasarse, en los menos CD posibles.

    Prioridad: popularidad en Spotify si se conoce; si no, el orden de la lista (las primeras, que
    suelen ser las favoritas), aunque se haya cambiado el orden. `pistas` llega en el orden activo
    («Para conducir», «Mezclar»…): con ese orden se reparten en CD y se cuentan los discos.
    Cada canción más del mismo artista cuenta un poco menos, para variar.
    Devuelve {incluidas, segundos, discos, objetivo, texto}.
    """
    objetivo_s = float(objetivo_s)
    cap = cd.capacidad_segundos(mode)
    n_cd = max(1, math.ceil(objetivo_s / cap - 1e-9))
    secs = {p.index: (p.seconds or DURACION_DESCONOCIDA) for p in pistas}
    total_lista = sum(secs.values())
    N = len(pistas) or 1
    usar_pop = sum(1 for p in pistas if p.popularity > 0) >= 0.6 * N
    en_lista = {p.index: k for k, p in enumerate(sorted(pistas, key=lambda p: p.index))}
    base = {p.index: (p.popularity / 100 if usar_pop else 1 - en_lista[p.index] / N) for p in pistas}
    posicion = {p.index: k for k, p in enumerate(pistas)}

    def discos(sel: set[int]) -> int:
        pares = [(p.index, secs[p.index]) for p in pistas if p.index in sel]
        return len(cd.estimate(pares, mode))

    def coste(sel_secs: float, n: int) -> float:  # con las pausas de 2 s entre pistas
        return sel_secs + (cd.TRACK_GAP_SECONDS * max(0, n - 1) if mode == "audio" else 0)

    elegidas: set[int] = set()
    usado = 0.0
    por_artista: dict[str, int] = {}
    restantes = list(pistas)
    while restantes:
        def valor(p: Pista) -> float:
            return base[p.index] * (0.8 ** por_artista.get(_clave_artista(p.artist), 0))
        restantes.sort(key=lambda p: (-valor(p), posicion[p.index]))
        puesta = False
        for p in restantes:
            if coste(usado + secs[p.index], len(elegidas) + 1) <= objetivo_s:
                elegidas.add(p.index)
                usado += secs[p.index]
                k = _clave_artista(p.artist)
                por_artista[k] = por_artista.get(k, 0) + 1
                restantes.remove(p)
                puesta = True
                break
        if not puesta:
            break
    # El reparto en CD va en orden y puede necesitar uno más: se quitan las de menos prioridad
    while elegidas and discos(elegidas) > n_cd:
        peor = min(elegidas, key=lambda i: (base[i], -posicion[i]))
        elegidas.discard(peor)
        usado -= secs[peor]
    # …y se vuelven a meter las que quepan
    for p in sorted(pistas, key=lambda p: (-base[p.index], posicion[p.index])):
        if p.index in elegidas:
            continue
        if coste(usado + secs[p.index], len(elegidas) + 1) <= objetivo_s and discos(elegidas | {p.index}) <= n_cd:
            elegidas.add(p.index)
            usado += secs[p.index]
    nd = discos(elegidas) if elegidas else 0
    cds = f"{nd} CD" if nd != 1 else "1 CD"
    if coste(total_lista, len(pistas)) <= objetivo_s:
        texto = (f"Tu lista entera dura {_largo(total_lista)}: no llega a las {_largo(objetivo_s)} del viaje. "
                 f"Van todas en {cds}. Puedes rellenar el último CD con canciones parecidas.")
    else:
        sobra = objetivo_s - coste(usado, len(elegidas))
        criterio = "las más escuchadas en Spotify" if usar_pop else "las primeras de tu lista"
        texto = (f"Para {_largo(objetivo_s)}: {len(elegidas)} canciones en {cds} ({_largo(usado)}). "
                 f"Se han elegido {criterio}, sin repetir mucho los mismos artistas"
                 + (f"; sobran {_largo(sobra)}." if sobra >= 60 else "."))
    return {"incluidas": sorted(elegidas, key=lambda i: posicion[i]), "segundos": round(usado),
            "discos": nd, "objetivo": round(objetivo_s), "texto": texto}
