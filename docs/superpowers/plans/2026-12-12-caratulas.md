# Carátulas para imprimir — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Botón «Carátula» en ListaCD que busca la portada y contraportada originales (o genera la trasera) y produce un PDF A4 a tamaño real para la caja del CD.

**Architecture:** `listacd/covers.py` busca imágenes (MusicBrainz + Cover Art Archive, Discogs opcional, Spotify de reserva) y devuelve candidatos; `listacd/inlay.py` compone delantera, trasera, lomos y hoja A4 con Pillow y guarda el PDF; `listacd/cover_window.py` es la ventana CustomTkinter que une ambas cosas. `gui.py` añade el botón y el campo de Ajustes.

**Tech Stack:** Python 3.11+, Pillow, requests, CustomTkinter, pytest. Sin dependencias nuevas.

**Spec:** `docs/superpowers/specs/2026-12-12-caratulas-design.md`

## Global Constraints

- Delantera 120 × 120 mm; trasera 150 × 118 mm = lomo 6,5 + 137 + lomo 6,5 mm; A4 vertical 210 × 297 mm a 300 ppp (2480 × 3508 px).
- Sin dependencias nuevas en `requirements.txt`.
- MusicBrainz: como mucho 1 petición/s, User-Agent `ListaCD/<versión> ( https://github.com/antonioxoficial23-sys/spotify-list-to-songs )`, hasta 3 reintentos ante 503.
- Ninguna función de red lanza excepciones hacia la interfaz: los fallos se convierten en avisos.
- Textos de la interfaz en español, mismo estilo y colores que `gui.py` (`ACCENT`, `CARD`, `CARD_2`, `MUTED`…).
- Proporción de trasera original aceptada a toda página: 150/118 ± 8 %.

## Review Focus

1. Sin internet o MusicBrainz «ocupado» → se devuelve la portada de Spotify y un aviso, sin excepción (test en Tarea 2).
2. Títulos con acentos, mayúsculas o «(Deluxe)» → la edición exacta puntúa más que la de lujo (test en Tarea 2).
3. Álbum de 40 canciones con títulos muy largos → la trasera generada no se sale (dos columnas y «…») (test en Tarea 3).
4. Nada encontrado y sin portada de Spotify → delantera y trasera generadas igualmente (test en Tarea 3).
5. Bytes de imagen corruptos de una fuente → se descartan sin romper (test en Tarea 3).

---

### Task 1: UPC del álbum y clave de Discogs

**Files:**
- Modify: `listacd/spotify.py`, `listacd/config.py`
- Test: `tests/test_basic.py`

**Interfaces:**
- Produces: `Collection.upc: str = ""` (se rellena en `_fetch_api` para `kind == "album"` desde `alb["external_ids"]["upc"]`); `Settings.discogs_token: str = ""`.

- [ ] **Step 1: Test** `test_settings_has_discogs_token`: `Settings().discogs_token == ""`; y `test_collection_upc_default`: `spotify.Collection(name="x", kind="album").upc == ""`.
- [ ] **Step 2:** `pytest tests/test_basic.py -k "discogs or upc" -v` → FAIL.
- [ ] **Step 3:** Añadir los campos; en `_fetch_api` (rama álbum) `upc=(alb.get("external_ids") or {}).get("upc", "")`.
- [ ] **Step 4:** Mismo comando → PASS; `pytest -q` entero → PASS.
- [ ] **Step 5:** Commit «UPC del álbum y ajuste de clave de Discogs».

### Task 2: Búsqueda de carátulas (`covers.py`)

**Files:**
- Create: `listacd/covers.py`
- Test: `tests/test_covers.py`

**Interfaces:**
- Consumes: `config.cache_dir()`, `__version__`.
- Produces:
  - `@dataclass Art: url: str; source: str; width: int = 0; height: int = 0; note: str = ""` (`source` ∈ `"Cover Art Archive"`, `"Discogs"`, `"Spotify"`).
  - `@dataclass CoverSearch: fronts: list[Art]; backs: list[Art]; artist: str = ""; title: str = ""; warnings: list[str] = field(default_factory=list)`.
  - `normalize(s: str) -> str` — minúsculas, sin acentos, sin signos, espacios simples.
  - `score_release(rel: dict, artist: str, title: str, n_tracks: int = 0) -> float` — `rel` es un elemento de `releases` de la búsqueda de MusicBrainz.
  - `find_covers(artist: str, title: str, *, n_tracks: int = 0, upc: str = "", spotify_cover: str = "", discogs_token: str = "", session=None, use_cache: bool = True) -> CoverSearch`.
  - `download(art: Art, session=None) -> bytes | None`.
  - Constante de módulo `MB_INTERVAL = 1.0` (los tests la ponen a 0).

Puntuación (`score_release`): +50 título normalizado igual (+20 si uno contiene al otro); +30 artista igual (`artist-credit[0].name` normalizado); −25 si el título tiene «deluxe», «edición especial», «remaster», «live», «en directo» y el buscado no; +10 `status == "Official"`; +5 `country == "ES"`; −2 por cada canción de diferencia en `track-count` (si `n_tracks`), máximo −20.

Orden en `find_covers`: con `upc`, `release/?query=barcode:<upc>`; si no hay resultados, `release/?query=release:"<title>" AND artist:"<artist>"` (limit 10). Por los 3 mejores candidatos, Cover Art Archive `https://coverartarchive.org/release/<mbid>` → `Front` y `Back` (miniatura `"1200"` si existe, si no `image`). Con `discogs_token`: `https://api.discogs.com/database/search` (`barcode` o `artist`+`release_title`, `type=release`, cabecera `Authorization: Discogs token=<token>`), luego `/releases/<id>` → imagen `type == "primary"` a `fronts`, `"secondary"` a `backs` con `note="Discogs (posible trasera)"`. `spotify_cover` siempre al final de `fronts`. Sin `backs` → aviso `"No se encontró contraportada original: se generará una."`. Cada error de red → aviso, nunca excepción. Caché en `cache_dir() / "caratulas.json"`, clave `upc` o `normalize(artist)|normalize(title)`; solo se guardan búsquedas sin errores de red.

Tests con un `FakeSession` cuyo `get(url, params=None, headers=None, timeout=None)` devuelve respuestas de un diccionario (`status_code`, `json()`, `content`):

- [ ] **Step 1: Tests:**
  - `test_normalize`: `normalize("El Madrileño!") == "el madrileno"`.
  - `test_score_prefers_exact_edition`: release exacto «El Madrileño» / «C. Tangana» puntúa más que «El Madrileño (Deluxe)».
  - `test_find_covers_caa_front_and_back`: MB devuelve 1 release; CAA devuelve imágenes Front y Back → `fronts[0].source == "Cover Art Archive"`, `len(backs) == 1`, `warnings == []`.
  - `test_find_covers_no_back_warns`: CAA solo Front → `backs == []` y el aviso exacto de arriba en `warnings`.
  - `test_find_covers_network_down`: la sesión lanza `requests.ConnectionError` → no hay excepción; `fronts[-1].source == "Spotify"`; `warnings` no vacío.
  - `test_find_covers_retries_503`: primera respuesta MB 503 y la segunda 200 → encuentra el release.
  - `test_find_covers_uses_upc_first`: con `upc="123"` la primera URL pedida contiene `barcode:123`.
- [ ] **Step 2:** `pytest tests/test_covers.py -v` → FAIL (no existe el módulo).
- [ ] **Step 3:** Implementar `listacd/covers.py` según lo de arriba (`use_cache=False` en los tests).
- [ ] **Step 4:** `pytest tests/test_covers.py -v` → PASS.
- [ ] **Step 5:** Commit «Búsqueda de portada y contraportada».

### Task 3: Composición e impresión (`inlay.py`)

**Files:**
- Create: `listacd/inlay.py`
- Test: `tests/test_inlay.py`

**Interfaces:**
- Produces:
  - `DPI = 300`; `mm_to_px(mm: float) -> int` = `round(mm / 25.4 * DPI)`.
  - `FRONT_PX = (1417, 1417)`, `BACK_PX = (1772, 1394)`, `SPINE_PX = 77`, `A4_PX = (2480, 3508)`.
  - `open_image(data: bytes | None) -> Image.Image | None` (RGB; `None` si no se puede abrir).
  - `fit_front(img: Image.Image) -> Image.Image` (recorte centrado a `FRONT_PX`).
  - `fit_back(img: Image.Image, artist: str, title: str) -> Image.Image` (regla de proporción ±8 %; si no encaja, imagen en el centro de 137 mm y lomos dibujados).
  - `generate_front(title: str, artist: str, covers: list[Image.Image] | None = None) -> Image.Image` (mosaico 2×2 o 3×3 si hay portadas; si no, título y artista sobre fondo liso).
  - `generate_back(cover: Image.Image | None, artist: str, title: str, tracks: list[tuple[str, float]], subtitle: str = "") -> Image.Image` (tamaño `BACK_PX`, lomos con «ARTISTA · DISCO» en vertical; dos columnas a partir de 15 canciones; títulos recortados con «…» al ancho de columna; tamaño de letra reducido hasta que quepa).
  - `low_res_warning(img: Image.Image, target: tuple[int, int]) -> str | None` → aviso `"La imagen es pequeña (<w>×<h> px) y puede salir algo borrosa."` si el lado menor < 60 % del objetivo.
  - `compose_sheet(front: Image.Image, back: Image.Image) -> Image.Image` (A4: delantera centrada con su borde superior a 15 mm; trasera centrada con su borde superior a 150 mm; marcas de corte de 5 mm a 2 mm de cada esquina, por fuera; marcas de doblez de los lomos por fuera, arriba y abajo de la trasera).
  - `save_pdf(sheet: Image.Image, path: Path) -> Path` (`sheet.save(path, "PDF", resolution=300)`).
  - `load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont` (segoeui/segoeuib, arial/arialbd, DejaVuSans/-Bold y, si no, `ImageFont.load_default(size)`).

- [ ] **Step 1: Tests:**
  - `test_sizes`: `mm_to_px(120) == 1417`, `mm_to_px(150) == 1772`, `mm_to_px(118) == 1394`, `mm_to_px(6.5) == 77`.
  - `test_fit_front_size`: una imagen de 800×600 → `FRONT_PX`.
  - `test_fit_back_full_bleed_vs_centered`: imagen de 1500×1180 → sin lomos generados (el píxel central del lomo izquierdo coincide con la imagen redimensionada); imagen cuadrada de 1000×1000 → lomos dibujados (el píxel del lomo no coincide). Las dos de tamaño `BACK_PX`.
  - `test_generate_back_long_list`: 40 canciones con títulos de 200 caracteres → tamaño `BACK_PX`, sin excepción.
  - `test_generate_without_cover`: `generate_back(None, …)` y `generate_front("Lista", "Yo")` → tamaños correctos.
  - `test_open_image_corrupt`: `open_image(b"basura") is None`.
  - `test_low_res_warning`: 640×640 frente a `FRONT_PX` → aviso; 1200×1200 → `None`.
  - `test_pdf_is_a4`: `save_pdf(compose_sheet(...), tmp_path / "c.pdf")` y el PDF contiene `/MediaBox [ 0 0 595.2 842.4 ]` o equivalente: comprobar con regex que ancho ≈ 595 y alto ≈ 842 puntos (±2).
- [ ] **Step 2:** `pytest tests/test_inlay.py -v` → FAIL.
- [ ] **Step 3:** Implementar `listacd/inlay.py`.
- [ ] **Step 4:** `pytest tests/test_inlay.py -v` → PASS. Además, generar a mano una hoja de ejemplo (portada real de MusicBrainz + trasera generada con 12 canciones) y revisarla visualmente.
- [ ] **Step 5:** Commit «Composición de carátulas y PDF A4».

### Task 4: Ventana «Carátula» y botón en la app

**Files:**
- Create: `listacd/cover_window.py`
- Modify: `listacd/gui.py`, `README.md`, `listacd/__init__.py` (versión `2.1.0`)
- Test: `tests/test_cover_window.py` (humo con Xvfb; se salta si no hay pantalla)

**Interfaces:**
- Consumes: `covers.find_covers`, `covers.download`, `inlay.*`, `Settings.discogs_token`, `Collection.upc`.
- Produces: `class CoverWindow(ctk.CTkToplevel)` con `__init__(self, master, *, artist: str = "", title: str = "", discs: list[list[Track]] | None = None, kind: str = "album", upc: str = "", spotify_cover: str = "", out_dir: Path | None = None)`.

Comportamiento (copiado de la spec): campos Artista y Disco + «Buscar»; vista previa de delantera y trasera con ◀ ▶ (las opciones de la trasera terminan siempre en «Generada»); línea de origen y avisos debajo; selector «Disco N» si `kind == "playlist"` y hay más de un disco (delantera = mosaico de las portadas de ese disco, trasera = sus canciones con subtítulo «Disco N»); botón «🖨  Imprimir / Guardar PDF» que guarda `Carátula.pdf` (`Carátula - Disco N.pdf` en listas de varios discos) en `out_dir` y lo abre con `open_path`, con el mensaje «Al imprimir, elige "Tamaño real" o "100 %" (no "Ajustar a la página")». La búsqueda y las descargas se hacen en un hilo y vuelven por `self.after`.

En `gui.py`: sección «4. Carátula» bajo «3. Grabar» con el botón «🖼  Carátula» (siempre activo; sin lista abre la búsqueda a mano vacía). Con álbum cargado: artista `col.owner`, título `col.name`, `upc=col.upc`, `spotify_cover=col.cover_url`. `discs` = `[[col.tracks[i.index-1] for i in d.items] for d in self.result.discs]` si hay resultado; si no, `[col.tracks]` para álbumes y el reparto de `cd.estimate` para listas. `out_dir` = carpeta del disco o `Settings.output_dir`. En `SettingsDialog`: campo «Clave de Discogs (opcional)» y botón que abre `https://www.discogs.com/settings/developers`; aumentar la altura del diálogo.

- [ ] **Step 1: Test** `test_cover_window_builds`: con `pytest.importorskip("tkinter")` y saltando si no hay `DISPLAY`, crear `ctk.CTk()`, `CoverWindow(root, artist="A", title="B", discs=[[Track("x", ["A"], 60000)]])` con `covers.find_covers` parcheado a un `CoverSearch` vacío; `root.update()`; destruir. Sin excepción.
- [ ] **Step 2:** `xvfb-run -a pytest tests/test_cover_window.py -v` → FAIL.
- [ ] **Step 3:** Implementar `CoverWindow` y los cambios en `gui.py`; añadir al README una sección «Carátulas para la caja».
- [ ] **Step 4:** `xvfb-run -a pytest -q` → todo PASS. Arrancar la app con Xvfb, abrir la ventana con un álbum real y hacer una captura para revisarla.
- [ ] **Step 5:** Commit «Ventana de carátulas y botón en ListaCD».
