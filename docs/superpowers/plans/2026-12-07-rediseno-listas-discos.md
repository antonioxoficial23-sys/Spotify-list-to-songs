# Rediseño «Lista» + «Discos» y repetidas: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sustituir la interfaz web de ListaCD por el diseño aprobado de dos pestañas («1. Lista» y «2. Discos») y detectar canciones repetidas sin quitar nunca una versión distinta.

**Architecture:** Un módulo puro `listacd/duplicados.py` analiza la lista al cargarla. `webapp.Api` envía ese análisis con el evento `loaded`. La página lleva todo el estado de la lista: marcadas, quitadas, recuperadas y decisiones. Lo convierte en la lista `excluded` que ya aceptan `plan()` y `start()`. Así el núcleo no cambia.

**Tech Stack:** Python 3.12, pywebview, HTML/CSS/JS sin librerías, pytest, Playwright (Node) para capturas.

**Spec:** `docs/superpowers/specs/2026-12-07-rediseno-listas-discos-design.md`. Bocetos de referencia: `docs/bocetos/lista/index.html` y `docs/bocetos/discos/index.html` (datos en `docs/bocetos/datos*.js`).

## Global Constraints
- Estilo copiado de los bocetos:
  - Letra `"Segoe UI Variable Text","Segoe UI",system-ui,sans-serif`.
  - Colores: fondo `#EEF1F4`, superficie `#FFFFFF`, texto `#1B222A`, secundario `#4D5763`.
  - Acento `#0E6470`; ámbar `#7A5200` sobre `#FBF4E4` solo para avisos y dudas.
- Prohibido:
  - letra manuscrita, textos girados, dibujos de CD, cajas discontinuas, pegatinas y colores chillones;
  - incluir las fuentes Permanent Marker y Atkinson (se borran de `listacd/web/fonts/`).
- Textos en español, sin jerga. Mismos textos que los bocetos.
- Accesibilidad: AA, foco visible, objetivos ≥ 24 px.
- Debe funcionar a 1200×760 y en la ventana mínima 960×600.
- Nunca se quita sin preguntar una canción con distinto conjunto de artistas.
- `webapp.Api`: atributos internos con `_`; «ocupado» con `_claim()`.

## Review Focus
1. «Canción (feat. B)» con artistas [A, B] frente a «Canción» con [A]: los conjuntos de artistas difieren, así que debe salir como **duda**, no quitarse. Test en la tarea 1.
2. Pistas de un CD sin identificar («Pista 3», `unknown=True`): nunca entran en el análisis de repetidas. Test en la tarea 1.
3. Tras «Añadir otra lista», el análisis se recalcula sobre la lista combinada. Test en la tarea 2.
4. Listas de 0 o 1 canción y títulos vacíos: no fallan y no generan dudas. Test en la tarea 1.
5. Una duda con tres versiones (A, B y C con el mismo título): opciones «Grabar todas» y «Solo la de X» para cada una. Test en la tarea 1; se pinta en la tarea 3.

---

### Task 1: Detector de repetidas

**Files:**
- Create: `listacd/duplicados.py`
- Test: `tests/test_duplicados.py`

**Interfaces:**
- Consumes: `spotify.Track` (`title`, `artists`, `duration_s`, `spotify_id`, `unknown`), `matcher.normalize(text) -> str`.
- Produces:
  - `analizar(tracks: list[Track]) -> dict` con la forma `{"quitadas": [{"index": int, "igual_a": int, "motivo": str}], "dudas": [{"id": str, "titulo": str, "versiones": [int, ...]}]}`.
  - Los índices empiezan en 1, en el orden de la lista.
  - `motivo` es exactamente `"Ya está en la lista (n.º {igual_a})."`.
  - `id` es `"d{primer índice}"`.

- [ ] **Step 1: Write the failing tests** in `tests/test_duplicados.py`, with `Track(title, artists, duration_ms, spotify_id)`:
  - `test_same_spotify_id_removed`: dos con el mismo id → `quitadas == [{"index": 2, "igual_a": 1, "motivo": "Ya está en la lista (n.º 1)."}]` y sin dudas.
  - `test_remastered_same_artists_removed`: «Despechá» y «Despechá - Remastered» de ROSALÍA (157 s y 159 s) → la 2 quitada.
  - `test_feat_in_parentheses_same_artists_removed`: «Tusa (feat. Nicki Minaj)» [KAROL G, Nicki Minaj] frente a «Tusa» [KAROL G, Nicki Minaj] → quitada.
  - `test_camela_featuring_is_doubt`: «Cuando zarpa el amor» [Camela] y [Camela, Rubén Martín] → `dudas == [{"id": "d1", "titulo": "Cuando zarpa el amor", "versiones": [1, 2]}]` y nada quitado.
  - `test_cover_is_doubt`: «Hallelujah» [Jeff Buckley] y [Leonard Cohen] → duda.
  - `test_same_artists_long_duration_gap_is_doubt`: misma canción y artistas, 240 s frente a 300 s → duda (no se quita).
  - `test_three_versions_one_doubt`: tres «Hallelujah» de artistas distintos → una duda con `versiones == [1, 2, 3]`.
  - `test_unknown_tracks_ignored`: dos «Pista 3» con `unknown=True` → ni quitadas ni dudas.
  - `test_empty_and_single`: `analizar([])` y una sola canción → `{"quitadas": [], "dudas": []}`.
  - `test_live_is_distinct`: «Zombie» frente a «Zombie (Live)» del mismo artista → ni quitada ni duda (son títulos distintos).

- [ ] **Step 2: Run** `python -m pytest -q tests/test_duplicados.py`. Expected: FAIL (`ModuleNotFoundError: listacd.duplicados`).

- [ ] **Step 3: Implement `analizar(tracks)` in `listacd/duplicados.py`**:
  - `clave_titulo(title) -> str`: aplica `normalize` (ya quita acentos, signos y lo que va tras feat./ft.).
    - Antes, quita los paréntesis y corchetes y los sufijos « - …» cuyo texto contenga `remaster`, `remasterizado`, `version`, `versión`, `edit`, `mono`, `stereo`, `feat`, `ft.`, `with` o `con `.
    - No quita `live`, `en directo`, `acustic`, `remix`.
  - `clave_artistas(artists) -> frozenset[str]` con `normalize` de cada nombre.
  - Recorrido en orden, agrupando por `clave_titulo` las pistas no `unknown` y con título no vacío. Para cada pista:
    1. Si su id coincide con una anterior, va a quitadas (contra la primera).
    2. Si no, y hay una anterior del grupo con el mismo conjunto de artistas y menos de 30 s de diferencia, va a quitadas.
    3. En otro caso, si el grupo ya tiene otra pista no quitada, la añade a la duda del grupo (creada con la primera).

- [ ] **Step 4: Run** `python -m pytest -q tests/test_duplicados.py`. Expected: 10 passed.

- [ ] **Step 5: Commit** `git add listacd/duplicados.py tests/test_duplicados.py && git commit -m "Detect duplicate songs without removing different versions"`

### Task 2: El puente envía el análisis

**Files:**
- Modify: `listacd/webapp.py` (`_send_collection`, `load`, `read_disc`)
- Test: `tests/test_basic.py` (añadir al final)

**Interfaces:**
- Consumes: `duplicados.analizar` (tarea 1).
- Produces: el evento `loaded` lleva `collection.duplicados` con la forma de la tarea 1, calculada sobre `col.tracks`. `plan(excluded)` y `start(excluded)` no cambian.

- [ ] **Step 1: Write the failing tests**:
  - `test_loaded_event_includes_duplicates`: `Api` con `spotify.fetch` simulado que devuelve [Despechá, Despechá - Remastered, Camela, Camela + Rubén Martín]. Tras `load(url)` y `poll()`, `collection["duplicados"]["quitadas"][0]["index"] == 2` y `collection["duplicados"]["dudas"][0]["versiones"] == [3, 4]`.
  - `test_append_recomputes_duplicates`: tras `load(url2, append=True)` con una lista que añade «Hallelujah» de dos artistas, el segundo `loaded` tiene una duda con esas dos posiciones.

- [ ] **Step 2: Run** `python -m pytest -q tests/test_basic.py -k duplicates`. Expected: FAIL (`KeyError: 'duplicados'`).

- [ ] **Step 3: In `Api._send_collection` add `"duplicados": duplicados.analizar(col.tracks)` to the collection dict.** `load` y `read_disc` ya pasan por ahí.

- [ ] **Step 4: Run** `python -m pytest -q`. Expected: todo pasa.

- [ ] **Step 5: Commit** `git commit -am "Send duplicate analysis with the loaded list"`

### Task 3: Pestaña «1. Lista» nueva

**Files:**
- Rewrite: `listacd/web/index.html`, `listacd/web/app.css`, `listacd/web/app.js`
- Delete: `listacd/web/fonts/` (las cuatro fuentes y licencias)
- Modify: `tools/web_demo.js` (datos y estados: `vacia`, `cargando`, `error`, `lista`, `sin-repetidas`), `tools/captura_web.js` (sin cambios de interfaz)

**Interfaces:**
- Consumes:
  - `Api.init/load(url, append)/plan(excluded)/rename/paste/read_disc/poll`;
  - evento `loaded` (tarea 2), con `collection.tracks[i] = {title, artist, seconds, unknown}`, `collection.duplicados`, `note` y `warning`;
  - eventos `load_progress` y `load_error`.
- Produces: en `app.js`, el estado de la lista que usa la tarea 4.
  - `S.col`.
  - `S.marcadas: Set<int>`: casillas.
  - `S.quitadas: Map<int, {igual_a, motivo}>`, sin las recuperadas.
  - `S.decision: Map<dudaId, "todas" | index>`.
  - `excluidas(): int[]`: no marcadas, quitadas y las versiones descartadas por una decisión.
  - `S.discos`: resultado de `plan(excluidas())`.
  - `irA(pestaña)`.

- [ ] **Step 1: Build the static markup and CSS from `docs/bocetos/lista/index.html`.**
  - Barra superior con pestañas «1. Lista» y «2. Discos», y «Leer un CD» y «Ajustes» con icono.
  - Banda del enlace con «Pegar», «Cargar otra lista» y «Añadir otra lista» (secundario).
  - Cabecera con título editable (`rename`), resumen con enlace a las repetidas, barras de CD por tramos y aviso del CD casi vacío con «Ver cuáles».
  - Tabla agrupada por CD, con casillas y la etiqueta «Duda».
  - Panel con:
    - las dudas («Grabar las dos», o «Grabar todas» si hay tres o más, y «Solo la de {artistas}»);
    - las dudas decididas, con «Cambiar»;
    - el desplegable de quitadas con «Recuperar».
  - Pie con el estado y «Siguiente: preparar los CD».
  - Estados `vacia` (pasos para copiar el enlace), `cargando` (progreso de `load_progress`) y `error` (barra de error con los pasos).
  - Sin repetidas: el panel dice «No hay canciones repetidas.».

- [ ] **Step 2: Wire `app.js`.**
  - Cada cambio de casilla, decisión o recuperación recalcula `excluidas()`, llama a `plan()` y repinta las barras, la tabla, el aviso y el pie.
  - «Ver cuáles» marca en la tabla las canciones del último CD, hasta los minutos indicados.
  - «Ver las dos en la lista» desplaza la tabla y resalta las filas.
  - «Cargar otra lista» con decisiones tomadas pide confirmación: «¿Cambiar de lista? Se perderán los cambios en «{nombre}».»

- [ ] **Step 3: Update `tools/web_demo.js`** to mock `window.pywebview.api` with the bocetos' data (16 canciones, 2 quitadas, 2 dudas) for each state. Run:
  ```bash
  for s in vacia cargando error lista sin-repetidas; do node tools/captura_web.js $s /tmp/l_$s.png; done
  node tools/captura_web.js lista /tmp/l_960.png 960 600
  ```
  Expected: ningún «ERROR JS». Las capturas coinciden con `docs/bocetos/lista/lista-1200.png` y `lista-960.png` (míralas con Read).

- [ ] **Step 4: Run** `python -m pytest -q` and `python -m listacd --selftest /tmp/st.txt`. Expected: todo pasa; «interfaz web: archivos OK».

- [ ] **Step 5: Commit** `git add -A listacd/web tools && git commit -m "New 'Lista' tab with duplicate review"`

### Task 4: Pestaña «2. Discos» nueva

**Files:**
- Modify: `listacd/web/index.html`, `listacd/web/app.css`, `listacd/web/app.js`, `tools/web_demo.js` (estados `elegir`, `preparando`, `grabar`, `sin-grabadora`)

**Interfaces:**
- Consumes:
  - de la tarea 3: `excluidas()`, `S.discos`, `irA()`;
  - de `Api`: `set_options`, `start(excluded)`, `cancel`, `drives`, `check_disc`, `burn(n, drive, erase)`, `open_folder`;
  - eventos `track`, `progress`, `job_done`, `job_error`, `burn_progress`, `burn_done` y `burn_error`.
- Produces: nada para otras tareas.

- [ ] **Step 1: Build from `docs/bocetos/discos/index.html`.**
  - Línea de pasos «Elegir → Preparar → Grabar», con el resumen de cada paso completado.
  - Estado elegir:
    - tarjetas de tipo de CD («Recomendado» en audio) y volumen;
    - «Así quedarán tus CD» con las barras;
    - panel con lo que hace falta y la grabadora.
  - Estado preparando:
    - «Preparando las canciones: N de M. Quedan unos X min.» con barra;
    - arriba los fallos con su motivo y lo que está en curso, luego en espera;
    - «N canciones ya preparadas» plegado;
    - panel bloqueado con candado, o sin panel por debajo de 1100 px.
  - Estado grabar:
    - una fila por disco: grabado, grabando (con % y «No cierres ListaCD mientras graba.») o pendiente con su motivo;
    - los botones desactivados llevan el motivo al lado;
    - «Reintentar» para las que faltan y «Expulsar el disco al terminar».
  - Pie con «Después:» / «Siguiente:».

- [ ] **Step 2: Wire it.**
  - «Preparar los N CD» llama a `start(excluidas())`.
  - Los eventos rellenan el progreso y el estado de cada canción.
  - Al recibir `job_done` se pasa a grabar.
  - Grabar sigue el flujo actual: `check_disc`; si el CD-RW se puede borrar, se ofrece «Borrar y grabar»; después `burn`.
  - Sin grabadora: «No se encuentra ninguna grabadora. Conéctala y pulsa Buscar de nuevo.».
  - La pestaña «2. Discos» está desactivada hasta que haya lista.

- [ ] **Step 3: Run** captures of `elegir`, `preparando`, `grabar` and `sin-grabadora` at 1200×760, plus `grabar` and `preparando` at 960×600. Expected: sin «ERROR JS»; coinciden con `docs/bocetos/discos/*.png`.

- [ ] **Step 4: Run** `python -m pytest -q`. Expected: todo pasa.

- [ ] **Step 5: Commit** `git commit -am "New 'Discos' tab: choose, prepare and burn"`

### Task 5: Ajustes, documentación y compilación

**Files:**
- Modify: `listacd/web/*` (diálogo de Ajustes y mensajes en el nuevo estilo), `README.md` (capturas y uso), `CLAUDE.md` (mapa: `duplicados.py`), `docs/capturas/` (regenerar), `tools/grabar_demo.js` y el estado `pelicula` de `web_demo.js` (recorrer las dos pestañas)
- Modify: `listacd/__init__.py` (versión `4.0.0`)

- [ ] **Step 1: Restyle the Settings dialog and the message dialog** with the same tokens and controls. Capture state `ajustes`. Expected: sin errores; mismos campos que ahora.
- [ ] **Step 2: Regenerate `docs/capturas/*.png` and `docs/capturas/demo.gif`** with `ESCALA=2 node tools/captura_web.js …` and `node tools/grabar_demo.js docs/capturas/demo.gif`.
- [ ] **Step 3: Run** `python -m pytest -q`, `python -m listacd --selftest /tmp/st.txt`, and push. Check that the GitHub Actions job `windows` passes (selftest del .exe).
- [ ] **Step 4: Commit and push** `git commit -am "ListaCD 4.0: new design, duplicate review" && git push`
