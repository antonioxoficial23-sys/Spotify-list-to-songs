---
name: diseno-listacd
description: Sistema de diseño de ListaCD (tokens, estados de componentes, accesibilidad WCAG 2.2 AA y lista de control). Úsala para cualquier cambio visual en listacd/web/ y al revisar el diseño.
license: MIT
metadata:
  formato: "Estructura de typeui.sh / bergside/awesome-design-skills (MIT), con los tokens propios de ListaCD"
---

# Sistema de diseño de ListaCD

## Intención
Marca vigente: **«Mixtape de guantera»** (dirección A). Guía completa en `docs/marca.md`; tokens en
`DESIGN.md` (esta carpeta), copia de `:root` en `listacd/web/marca.css`. Grabar un CD debe sentirse como
hacer el CD de los de antes para el coche: CD-R plateado con contorno de tinta, rotulado a mano, un trozo
de cinta de carrocero y la caja de cartón. Para ideas nuevas, combínala con `frontend-design`.

## Dónde vive
- `listacd/web/marca.css`: capa de marca, la última de `app.css` (regenera con `python3 tools/fusionar_css.py`
  tras tocar `marca.css` o `extra.css`). Fuentes en `listacd/web/fuentes/` (OFL; nada de internet).
- `listacd/web/anim/anim.css`: animaciones, solo con variables `--anim-*` derivadas de los tokens de marca.
- `logo.svg`, `icono-marca.svg/png`; rotulado de discos con `cdr(…, rotulo, num)` en `app.js`.

## Tokens (variables CSS, nunca valores sueltos: lo vigila `tools/comprobar_css.py`)
| Token | Valor | Uso |
|---|---|---|
| `--fondo` / `--superficie` / `--hundido` / `--lateral` | #F3ECDF / #FFFCF5 / #F8F1E4 / #EFE6D6 | Cartón, papel, hover, paneles laterales |
| `--texto` / `--texto-2` / `--texto-3` | #1E1915 / #554A40 / #6A5D51 | Tinta y lápiz (14,8 / 7,3 / 5,4 :1 sobre cartón) |
| `--acento` (+ `-hover`, `-pulsado`, `-suave`) / `--sobre-acento` | #C22E1A / #FFFCF5 | Rojo señal: acción principal y cartel de inicio (5,5:1) |
| `--cinta` / `--cinta-sombra` | #EBDDB0 / #D9C68F | Cinta de carrocero (gesto de marca), hover de botones |
| `--rotulador` / `--foco` | #1F3A93 / #1F45B5 | Lo escrito en los discos / foco de 3 px |
| `--amarillo` | #F4B400 | Dudas, «revisa», displays ámbar (siempre con texto en tinta) |
| `--grabado` | #3E2A4F | Zona grabada del CD-R |
| `--bien` / `--mal` | #2C6B2F / #A4262C | Comprobado / error, siempre con texto |
| `--sombra-dura` / `--sombra-suave` | #1E1915 / #1E191524 | Sombra de imprenta desplazada, sin difuminar |
| `--corte` / `--corte-g` | 7px / 16px | Esquinas recortadas (`corner-shape: bevel`) |

- Tipografía: **Barlow Condensed** 700/800 (`--f-titulo`: títulos, botones, pestañas, cifras grandes),
  **Figtree** 400/600/700 (`--f`: todo el texto), **Caveat Brush** (`--f-mano`: solo lo escrito a mano en
  discos y «¡pégalo aquí!»; nunca en botones ni avisos). Cifras tabulares con `.num`.
- Formas: botones y campos con cortes de 7 px; tarjetas `3px 16px 3px 16px` + tira de cinta; sombra dura
  (`3px 3px 0` en la acción principal); pies separados con raya discontinua (línea de corte).
- Sello: al pulsar, el botón baja lo mismo que su sombra y esta desaparece; «✓ Grabado» como sello −4°.
- Disco: `.cdr` con `--lleno` y `--grab`; decorativo (`aria-hidden`), el dato siempre va en texto.
- Lista vacía: cartel rojo a lo ancho (CD-R con cinta + título 56 px + flecha-pegatina que se sale del
  cartel hacia el campo del enlace), debajo «Cómo copiar el enlace» y a la derecha «Tus últimos CD».

## Reglas
- **Debe**: cada control tiene estados normal, hover, foco visible (contorno de 3 px `--rotulador`),
  pulsado, desactivado y, si procede, cargando y error.
  **No**: un botón desactivado que parezca activo (ej.: azul con texto apagado).
- **Debe**: contraste ≥ 4,5:1 en texto y ≥ 3:1 en bordes e iconos de controles (WCAG 2.2 AA).
  **No**: texto `--texto-3` sobre fondos más oscuros que `--lateral`.
- **Debe**: objetivos táctiles de al menos 24×24 px (WCAG 2.2, 2.5.8).
  **No**: casillas o enlaces de menos de 24 px de alto.
- **Debe**: el estado se comunica con texto, no solo con color («Falló», «Lista»).
- **Debe**: movimiento solo como respuesta (el disco gira al preparar o grabar) y respetar
  `prefers-reduced-motion`. **No**: animaciones de entrada en cada sección.
- **Debe**: textos en español, en segunda persona y con el verbo de la acción («Grabar disco 2»).
  Los errores dicen qué hacer. **No**: mensajes técnicos en inglés a la vista del usuario.
- **No**: Inter/Roboto, píldoras o esquinas redondas genéricas, degradados violeta, sombras grises difusas,
  la letra a mano en botones o avisos, rojo para «todo bien», mayúsculas en etiquetas ni cadenas con puntos medios.

## Lista de control antes de terminar
1. `node tools/captura_web.js <estado> /tmp/x.png` en vacia, preparando, lista, grabando,
   sin-grabadora y ajustes, y a 1024×700. Ningún «ERROR JS».
2. Recorre la pantalla solo con el teclado (Tab/Mayús+Tab/Espacio): todo se alcanza y el foco se ve.
3. Comprueba contraste de cualquier color nuevo (script en `tools/contraste.py`).
4. Textos largos (nombres de canción de 80 caracteres, lista de 300 canciones): sin desbordes.
5. Estados vacío, cargando, error y éxito presentes en lo que hayas tocado.
6. `python3 tools/fusionar_css.py` y `python3 tools/comprobar_css.py` (ningún color fuera de `:root`);
   repasa lo nuevo contra «Qué NO hacer» de `docs/marca.md`.
