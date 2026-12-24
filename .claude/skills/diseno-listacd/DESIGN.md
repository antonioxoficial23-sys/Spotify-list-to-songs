---
name: ListaCD
colors:            # tokens reales de listacd/web/app.css (docs/bocetos + extra.css)
  fondo: "#EEF1F4"
  superficie: "#FFFFFF"
  hundido: "#F6F8FA"
  lateral: "#F3F5F7"
  linea: "#DCE1E6"
  texto: "#1B222A"
  texto-2: "#4D5763"
  texto-3: "#5E6874"
  acento: "#0E6470"
  acento-suave: "#E2EFF0"
  grabado: "#3B2F5C"
  aviso: "#7A5200"
  aviso-fondo: "#FBF4E4"
  borde: "#78828D"
  tab-off: "#5E6874"
typography:
  body: { fontFamily: "Segoe UI Variable Text", sourceScale: "13/14/15/16" }
  titulo: { fontFamily: "Segoe UI Variable Display", sourceScale: "28/32/36/40", weight: 700 }
rounded: { s: 4px, m: 6px, l: 8px, disco: 50% }
spacing: { sourceScale: "4/8/12/16/24/32/56" }
components:
  cdr: "Disco CD-R (.cdr, --lleno y --grab 0..1; tamaños mini 40, medio 88, grande 180-300 px)"
---

## Resumen
Un escritorio gris aluminio donde descansan un CD-R y la carátula de papel con la lista.
Lo memorable es el disco (componente `.cdr`): plateado, con un anillo teal que marca hasta dónde llega la música, y se oscurece del centro hacia
fuera al prepararse y grabarse, como un CD-R de verdad. Todo lo demás es sobrio.

## Por qué estos colores
- El teal `acento` marca la acción principal, la selección, el foco (3 px) y el borde de la música en el disco.
- `grabado` imita el tono violeta oscuro de la zona ya grabada de un CD-R.
- Fondo claro y frío en lugar del habitual casi negro de las apps de música: es una herramienta de
  escritorio a la luz del día, no un reproductor.

## Créditos
Formato de skill (SKILL.md + DESIGN.md, estados, puertas de calidad) tomado de
[bergside/awesome-design-skills](https://github.com/bergside/awesome-design-skills) (MIT, © 2026 Bergside).
