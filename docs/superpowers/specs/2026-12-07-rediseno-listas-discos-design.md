# Rediseño de ListaCD: pestañas «Lista» y «Discos», y repetidas

Aprobado por el usuario el 2026-12-07 a partir de los bocetos de `docs/bocetos/lista/` y
`docs/bocetos/discos/` (salidos de dos torneos de diseño; decisiones en `docs/diseno.md`).

## Intención
El usuario quiere pasar primero su lista de Spotify, ver las canciones y **no tener un CD con la misma
canción varias veces**, pero sin perder versiones distintas (la misma canción de otro intérprete, o
«Camela» frente a «Camela con Rubén Martín»). Y quiere una app con **colores normales y formas normales**,
bonita pero no genérica: fuera el estilo «CD de papel» con letra de rotulador.

## Objetivos
- Pestaña **«1. Lista»**: cargar la lista, quitar solas las repetidas exactas (recuperables), preguntar las
  dudosas, marcar o desmarcar canciones, ver el reparto en CD y el aviso del CD casi vacío.
- Pestaña **«2. Discos»**: elegir tipo de CD y volumen, preparar con progreso claro, grabar los CD uno a uno.
- Estilo nuevo en toda la interfaz (Ajustes y diálogos incluidos), fiel a los bocetos.
- Mantener todo lo que ya funciona: canciones pegadas sin límite, Leer un CD, Añadir otra lista, CD-RW,
  historial, reintentos, reutilización de lo convertido, ventana clásica de reserva.

## No objetivos
- No se cambia cómo se descarga, convierte ni graba (núcleo intacto salvo lo necesario).
- La ventana clásica de reserva (Tk) no se rediseña; solo debe seguir funcionando.

## Anti-objetivos (sería un fracaso aunque funcione)
- Quitar sin preguntar una versión distinta de una canción.
- Volver a formas o estilos raros (manuscrita, girados, pegatinas, colores chillones).

## Reglas de repetidas (decididas)
Normalizar título: minúsculas, sin acentos, sin lo que va entre paréntesis o tras « - » cuando es
«Remaster(ed)», «Remasterizado», «Versión del álbum», «Single Version», «Radio Edit», «feat./ft./con …».
Artistas: conjunto normalizado de nombres.
1. **Mismo identificador de Spotify** → repetida exacta (se quita la segunda).
2. **Mismo título normalizado y mismo conjunto de artistas** → repetida exacta (se quita la segunda).
   La duración no se exige igual (un remaster puede variar unos segundos), salvo que difiera > 30 s:
   entonces es duda (puede ser una versión larga o en directo).
3. **Mismo título normalizado y distintos artistas** (aunque compartan alguno, p. ej. «Camela» y «Camela,
   Rubén Martín») → **duda**: «¿Son la misma canción?» con «Grabar las dos» / «Solo la de A» / «Solo la de B».
   Sin decidir, se graban las dos.
4. Todo lo demás, canciones distintas.
Las quitadas se listan con su motivo («Ya está en la lista (n.º 5)») y «Recuperar».

## Enfoques considerados
- **A. Reescribir la interfaz web con dos pestañas** sobre el puente `webapp.Api` existente, ampliándolo
  (elegido): reutiliza todo el núcleo y el empaquetado; solo cambian `listacd/web/*`, `webapp.py` y un
  módulo nuevo de repetidas.
- B. Interfaz nueva desde cero con un framework (React…): más dependencias y riesgo de empaquetado, sin
  ventaja para dos pantallas.
- C. Adaptar la interfaz actual por partes: más barato al principio, pero el estilo y la estructura son
  otros; acabaría siendo una reescritura igualmente.

## Diseño técnico
- `listacd/duplicados.py` (nuevo): `analizar(tracks) -> {quitadas: [...], dudas: [...]}` con las reglas de
  arriba, sin red, probado con casos reales (Camela, Hallelujah, Remastered, feat.).
- `webapp.Api`: al cargar, envía canciones + análisis de repetidas. Nuevos métodos para el estado de la
  lista: `recover(index)`, `decide(duda_id, opcion)`; la exclusión por casilla sigue siendo `excluded`.
  `plan()` y `start()` ignoran las quitadas y aplican las decisiones.
- `listacd/web/`: `index.html`, `app.css`, `app.js` nuevos, con dos pestañas y los estados del boceto
  (vacía, cargando, error, lista; elegir, preparando, grabar). Ajustes como diálogo en el mismo estilo.
  Letra del sistema (Segoe UI): se quitan las fuentes incluidas de rotulador y Atkinson.
- `tools/web_demo.js` y `tools/captura_web.js`: actualizados a los estados nuevos.
- Pruebas: reglas de repetidas, puente (recuperar, decidir, plan), y capturas sin errores JS.

## Lo que queda a criterio de quien construye
- Textos de estados no dibujados (p. ej. sin repetidas: «No hay canciones repetidas»).
- Dónde va «Añadir otra lista» (botón secundario junto a «Cargar otra lista»).
