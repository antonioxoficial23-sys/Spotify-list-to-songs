---
name: ListaCD — «Mixtape de guantera» (marca A)
fuente: docs/marca.md   # la guía de marca manda; estos valores son copia de :root en listacd/web/marca.css
colors:
  fondo: "#F3ECDF"        # cartón claro de la guantera
  superficie: "#FFFCF5"   # papel de etiqueta
  hundido: "#F8F1E4"
  lateral: "#EFE6D6"
  linea: "#E2D6C2"
  linea-fuerte: "#CDBDA4"
  borde: "#8A7A66"
  borde-fuerte: "#3D342D"
  texto: "#1E1915"        # tinta (14,8:1 sobre cartón)
  texto-2: "#554A40"      # lápiz (7,3:1)
  texto-3: "#6A5D51"      # lápiz claro (5,4:1)
  acento: "#C22E1A"       # rojo señal: la acción (crema encima 5,5:1)
  acento-hover: "#A32513"
  acento-pulsado: "#831D0E"
  acento-suave: "#FADFD6"
  sobre-acento: "#FFFCF5"
  cinta: "#EBDDB0"        # cinta de carrocero (gesto de marca, hover de botones)
  cinta-sombra: "#D9C68F"
  rotulador: "#1F3A93"    # lo escrito en los discos
  foco: "#1F45B5"         # contorno de foco 3 px
  amarillo: "#F4B400"     # obras: dudas, «revisa», ámbar de displays (siempre con texto en tinta)
  grabado: "#3E2A4F"      # zona ya grabada del CD-R
  bien: "#2C6B2F"
  mal: "#A4262C"
  barra: "#1E1915"        # barra superior de tinta
  sombra-dura: "#1E1915"
typography:
  texto: { token: "--f", fontFamily: "Figtree", weights: "400/600/700", sourceScale: "13.5/14.5/15/16.5" }
  titulo: { token: "--f-titulo", fontFamily: "Barlow Condensed", weights: "700/800", sourceScale: "19/21/24/42/46/56" }
  mano: { token: "--f-mano", fontFamily: "Caveat Brush", weights: "400", uso: "solo lo escrito a mano (discos, «¡pégalo aquí!»)" }
shapes:
  corte: 7px              # esquinas recortadas pequeñas (botones, campos) con corner-shape: bevel
  corte-g: 16px           # tarjetas: 3px 16px 3px 16px (dos cortes en diagonal)
  sombra: "3px 3px 0 var(--sombra-dura) en la acción principal; 4px 4px 0 var(--sombra-suave) en tarjetas"
  disco: 50%
spacing: { sourceScale: "4/8/12/16/24/32/56" }
components:
  cdr: "CD-R (.cdr, --lleno y --grab 0..1, contorno de tinta, .rot/.rot-n a rotulador; mini 40, medio 88, grande 180-300 px)"
  heroe: "Cartel rojo de señal a lo ancho (lista vacía): CD-R con cinta, título 56 px crema, raya de troquel, flecha-pegatina hacia el campo"
  cinta: "Tira beige con extremos rasgados (clip-path), torcida −4..+38°; una por bloque"
  sello: "Al pulsar, el botón baja lo mismo que su sombra dura; «✓ Grabado» como sello de goma −4°"
animaciones: "listacd/web/anim/anim.css: solo --anim-* derivadas de estos tokens (láser señal+obras, displays ámbar, plástico de tinta)"
---

## Resumen
El CD que grababas para el coche y escribías a rotulador: un CD-R plateado con contorno de tinta, un
trozo de cinta de carrocero y la caja de cartón en la guantera. Tacto de hecho a mano y de carretera
española (rojo señal, amarillo de obras, tinta y papel), con la claridad de una señal de tráfico.
Lo memorable: el cartel rojo de la pantalla de inicio, el disco rotulado y el sello.

## Por qué estos colores
- `acento` (rojo señal) es la acción y el cartel que dice qué hacer; nunca «todo bien» (eso es `bien`).
- `cinta` es el gesto de marca: pestaña activa, tarjetas, disco del héroe, logotipo.
- `rotulador` azul para lo escrito en los discos; `amarillo` para dudas y para los displays (radio).
- Fondo de cartón cálido y barra de tinta: una guantera a la luz del día, no un reproductor oscuro.

## Créditos
Formato de skill (SKILL.md + DESIGN.md, estados, puertas de calidad) tomado de
[bergside/awesome-design-skills](https://github.com/bergside/awesome-design-skills) (MIT, © 2026 Bergside).
