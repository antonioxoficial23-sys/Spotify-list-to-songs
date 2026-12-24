# Marca ListaCD: «Mixtape de guantera»

## Concepto (en 3 frases)
ListaCD es el CD que grababas para el coche y escribías a rotulador: un CD-R plateado, un trozo
de cinta de carrocero con el título y la caja llena de cartón y papel en la guantera.
La interfaz tiene ese tacto de hecho a mano y de carretera española (rojo de señal, amarillo de
obras, tinta y papel), pero se lee con la claridad de una señal de tráfico.
Alegre y cercana sin ser infantil: la letra a mano solo aparece donde de verdad escribirías tú.

## Logotipo
- `listacd/web/logo.svg`: «Lista» en Barlow Condensed 800 (tinta) y «CD» escrito a rotulador
  (Caveat Brush, rojo señal) sobre una tira de cinta torcida −6°. Trazados, no depende de fuentes.
- En la barra superior va en línea dentro de `index.html` con `fill="currentColor"` (crema sobre tinta).
- Icono: `listacd/web/icono-marca.svg` y `icono-marca.png` (256 px): placa roja con dos esquinas
  recortadas, CD-R con trazo de tinta y la tira de cinta con «CD». Se sigue leyendo a 16 px.
- No: recolorear la cinta, enderezarla, poner «CD» en otra letra o separar las dos palabras.

## Tipos (OFL, empaquetadas en `listacd/web/fuentes/`, licencias en `OFL.txt` y `CaveatBrush-OFL.txt`)
| Familia | Pesos | Uso |
|---|---|---|
| **Barlow Condensed** | 700, 800 | Títulos (`h1`, `h2`), botones, pestañas, cifras grandes (62 %), cabeceras de tabla. Nace de las señales de carretera. |
| **Figtree** | 400, 600, 700 | Todo el texto: frases, listas, ayudas, campos. Muy legible y cálida; cifras sin cero tachado. |
| **Caveat Brush** | 400 | Solo lo escrito a mano: lo rotulado en los discos, «¡pégalo aquí!», el lema. Nunca en botones ni en textos que haya que leer para usar la app. |

Tokens: `--f` (texto), `--f-titulo` (Barlow), `--f-mano` (Caveat). Cifras tabulares con `.num`.

## Colores (tokens en `:root` de `listacd/web/marca.css`)
| Nombre | Token | Hex | Uso |
|---|---|---|---|
| Cartón | `--fondo` | #F3ECDF | Fondo de la ventana |
| Papel | `--superficie` | #FFFCF5 | Tarjetas, tablas, campos |
| Tinta | `--texto` | #1E1915 | Texto, barra superior, casillas marcadas (14,8:1) |
| Lápiz | `--texto-2` / `--texto-3` | #554A40 / #6A5D51 | Texto secundario (7,3:1 y 5,4:1 sobre cartón) |
| Señal | `--acento` | #C22E1A | La acción principal y lo escrito en rojo (crema encima: 5,5:1) |
| Cinta | `--cinta` | #EBDDB0 | El gesto de marca, hover de botones |
| Rotulador | `--rotulador` / `--foco` | #1F3A93 / #1F45B5 | Lo rotulado en los discos y el foco (3 px) |
| Obras | `--amarillo` | #F4B400 | Dudas y «revisa» (siempre con texto en tinta), foco dentro de la barra |
| Grabado | `--grabado` | #3E2A4F | Zona ya grabada del CD-R |
| Bien / Mal | `--bien` / `--mal` | #2C6B2F / #A4262C | Comprobado / error, siempre con texto |

## Formas
- **Esquinas recortadas** (`corner-shape: bevel`): botones y campos con cortes pequeños
  (`--corte` 7 px), tarjetas y cajas con dos cortes grandes en diagonal (`3px 16px 3px 16px`), como
  una etiqueta troquelada. El foco sigue la misma forma. Sin soporte, quedan esquinas apenas redondas.
- **Sombra dura de imprenta**: desplazada, sin difuminar (`3px 3px 0 var(--sombra-dura)` en la
  acción principal, `--sombra-suave` en el resto). Nada de sombras grises difusas.
- **Trazo de tinta**: el CD-R lleva contorno de tinta; los iconos, trazo de 2,1 px con puntas redondas.
- **Línea de corte**: los pies de cada pestaña y de los diálogos se separan con una raya discontinua.
- **Mapa de discos**: rayas de etiqueta alternando tinta y señal (ámbar si el disco va casi vacío).

## Gesto de marca: la tira de cinta de carrocero
Una tira beige con los extremos rasgados y un poco torcida. Marca la **pestaña activa**, sujeta las
**tarjetas** (esquina superior), el **disco del héroe**, y lleva «CD» en el logotipo.
Una sola por bloque; nunca encima de texto que haya que leer (salvo la pestaña, en tinta 12,9:1).

## Pantalla de inicio: el cartel
La lista vacía abre con un **cartel de señal roja a lo ancho** (`.heroe`): borde de tinta, dos esquinas
recortadas, sombra dura de 7 px y una raya de troquel crema por dentro. A la izquierda el CD-R rotulado
con su cinta (el hueco deja ver el rojo), en medio el título en Barlow 56 px crema y el subtítulo; a la
derecha «¡pégalo aquí!» a rotulador y una **flecha-pegatina** (cuerpo crema, borde de tinta) que se sale
del cartel y señala el campo del enlace, justo debajo. Con «Animaciones» la flecha se dibuja una vez al
abrir. Debajo, «Cómo copiar el enlace»; a la derecha, «Tus últimos CD».

## Animaciones (`listacd/web/anim/`)
Solo variables `--anim-*` derivadas de la marca: láser en rojo señal encendido con obras, displays de radio
en ámbar (`--amarillo`) sobre tinta con letra Barlow, grabadora, radio y caja en plástico de tinta, CD con
contorno de tinta y lo rotulado girando, sellos («¡Cabe!», meta) como goma roja girada, confeti de mini-CD
con trozos de cinta. El rotulador es el mismo Caveat Brush de `fuentes/` (`--f-mano`).

## Microinteracción firma: el sello
- Al pulsar cualquier botón baja lo mismo que su sombra y la sombra desaparece: se «estampa».
- Al grabar un disco aparece «✓ Grabado» como sello de goma rojo, girado −4°, que cae desde grande.
  En el éxito, la placa del ✓ se estampa sobre los CD.
- Los discos rotulados giran con lo escrito mientras graban. Con `prefers-reduced-motion` nada se
  mueve: los sellos ya aparecen estampados y los botones no se desplazan.

## Qué NO hacer
- Píldoras, esquinas redondas genéricas, degradados violeta o sombras grises difusas.
- La letra a mano en botones, avisos o cualquier texto que haya que leer para decidir.
- Rojo para decir «todo bien» (eso es `--bien`) o para estados normales; el rojo es la acción.
- Mayúsculas en etiquetas o cadenas con puntos medios («A · B · C»).
- Fuentes de internet en tiempo de ejecución: todo va en `web/fuentes/`.
- Colores sueltos fuera de `:root` (lo comprueba `tools/comprobar_css.py`).

## Dónde vive
`listacd/web/marca.css` (capa de marca, la última de `app.css`: `python3 tools/fusionar_css.py`),
`listacd/web/fuentes/`, `logo.svg`, `icono-marca.svg/png`; rotulado de discos con `cdr(…, rotulo, num)`
en `app.js`; colores de «Tu año» y logros en `extras.js`.
