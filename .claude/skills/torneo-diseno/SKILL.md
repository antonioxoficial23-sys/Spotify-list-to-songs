---
name: torneo-diseno
description: Torneo de diseño con subagentes que compiten. Varios diseñadores con especialidades distintas proponen la misma pantalla, un juez ciego los compara (con un concursante trampa para comprobar al juez), y se fusiona lo mejor de cada uno en una versión final. Úsala para rediseñar una pantalla de ListaCD o cuando pidan «varias propuestas», «que compitan» o «coge lo mejor de cada una».
license: Apache-2.0 (adaptado de luci-go design-tournament) y MIT (ideas de marcusgoll/deep-loop-plugin design-tournament). Ver NOTICE.txt.
---

# Torneo de diseño

Un solo diseñador acaba en un callejón con su propio gusto. Aquí compiten varios con enfoques
distintos, un juez que no sabe quién es quién los compara, y la versión final injerta lo mejor de
cada uno. Todo el trabajo intermedio va a una carpeta temporal (el scratchpad de la sesión), nunca
al repositorio, hasta que el usuario apruebe el resultado.

## Fase 0: el encargo (con el usuario, no se automatiza)
1. Qué pantalla y para qué. Restricciones que el usuario ya decidió (p. ej. «colores normales»,
   «nada de formas raras», reglas de duplicados). Esas restricciones las cumplen todos.
2. Ejes abiertos: lo que el usuario no ha decidido (densidad, dónde van las dudas, etc.). Si hay
   más de 4, pregunta más antes de seguir: es más barato decidir hablando que con capturas.
3. Escribe `brief.md` con: producto, usuario, restricciones, **todos los textos ya escritos**
   (todos los concursantes usan las mismas palabras, para juzgar diseño y no redacción), datos de
   ejemplo comunes (`datos.js`), tamaño (ventana 1200×760 y mínimo 960×600) y entrega (un
   `index.html` estático con CSS propio, sin red).

## Fase 1: concursantes (en paralelo, un subagente por concursante, todos en un solo mensaje)
De 3 a 5. Cada uno con una especialidad distinta y estas reglas:
- Lee `brief.md` y las skills de diseño del proyecto que se le indiquen (`diseno-listacd`,
  `frontend-design`) antes de empezar.
- Trabaja solo en su carpeta. No mira las de los demás.
- Devuelve en ≤ 5 líneas la dirección que eligió y qué no pudo hacer.

Concursantes recomendados para ListaCD:
- **Nativo de Windows 11**: Fluent, jerarquía de superficies, controles estándar.
- **Semilla real**: basado en un programa que ya existe y se usa para lo mismo (p. ej. el panel
  «Grabar» del Reproductor de Windows Media o la grabación de listas de iTunes). Es el único que
  puede demostrar que todo lo demás es mediocre.
- **Ergonomía y accesibilidad**: usuario no técnico, poca carga mental, objetivos grandes, AA.
- **Producto con carácter sobrio**: identidad propia sin estridencias (sin las formas que el usuario rechazó).
- **Campeón actual**: la mejor versión que ya existía, sin cambios, como control.

## Fase 2: juez ciego
1. Captura cada concursante (1200×760 y 960×600) con nombres anónimos (A, B, C…), barajados.
2. Añade un **concursante trampa**: el campeón actual estropeado a propósito (ritmo vertical roto,
   contraste bajo, jerarquía plana). Debe perder contra todos: si el juez lo pone por delante de
   alguno, el juicio no mide calidad y se descarta la clasificación.
3. Un subagente juez (sin saber qué letra es cuál ni cuál es la trampa) puntúa cada uno con la
   skill `design-critique` y los 10 criterios de Nielsen (0–4), y declara **ganador por dimensión**:
   primera impresión, jerarquía, claridad de la tarea clave, consistencia, accesibilidad, adecuación
   al brief, especificidad. Clasifica por número de dimensiones ganadas, no por puntos sueltos.
4. Si dos concursantes no se pueden separar (empatan en casi todo), vuelve a la fase 0 y concreta
   el eje que los distingue en vez de coronar a uno al azar.

## Fase 3: fusión
- Lee los ganadores por dimensión, no solo el ganador general, e injerta: estructura del que ganó
  en jerarquía, la tarea clave del que ganó en claridad, etc.
- Construye la versión fusionada y enfréntala, a ciegas y en pareja, contra el mejor concursante.
  Si no gana, vuelve a injertar o quédate con el ganador.

## Fase 4: resultado
- Enseña al usuario la versión final (y, si ayuda, las de los concursantes) y qué se tomó de cada uno.
- Apunta en `docs/diseno.md` las decisiones que resolvió el torneo: valen para pantallas futuras,
  más que el propio HTML.
- No se toca el código de la app hasta que el usuario apruebe el diseño.
