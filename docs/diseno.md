# Plan de diseño de ListaCD (skill `frontend-design`)

## El tema
Quien usa ListaCD está **haciendo un CD grabado para el coche**: el CD-R plateado con el título
escrito a rotulador y la carátula con la lista de canciones. Ese objeto es lo más reconocible
de este mundo, y de ahí sale el diseño. No es una app de streaming ni un panel de control.

## Primera versión del plan (descartada)
Fondo casi negro (#121212), un solo acento ámbar y tarjetas redondeadas iguales, con metadatos
unidos con puntos («antonio · 45 canciones · 3:18:33»).
**Revisión:** cae de lleno en los clichés 2 (casi negro + un acento vivo), 4 (kit de tarjetas
SaaS) y 5 (cadenas con puntos medios) de la skill. Sirve para cualquier app, no para esta.

## Plan revisado

### Color (escritorio a la luz del día, no salpicadero de noche)
| Nombre | Hex | Uso |
|---|---|---|
| Mesa | `#DADFE3` | Fondo: gris aluminio frío, como la bandeja de la grabadora |
| Papel | `#FCFCFA` | La carátula con la lista (el único «papel») |
| Tinta | `#1F2733` | Texto |
| Lápiz | `#68717D` | Texto secundario |
| Rotulador | `#1E43C8` | Acento: el azul del rotulador permanente. Botones y selección |
| Grabado | `#3B2F5C` | La zona ya grabada de un CD-R (más oscura, violeta tinta) |

Correcto `#2F7A4A`, error `#B83A2E`, aviso `#9A6A00`, siempre acompañados de texto.

### Tipografía
- **Permanent Marker**: solo el título escrito en el disco y el número de cada disco.
  Es el único gesto llamativo; nunca en botones ni en textos.
- **Atkinson Hyperlegible Next**: todo lo demás. Pensada para leerse muy bien. Cifras
  tabulares para las duraciones, sin recurrir a una fuente monoespaciada.
- Escala (Elements of Typographic Style, 1,25): 13 · 15 · 18 · 22 · 28 px.

### Disposición
```
┌──────────────────────────────────────────────────────────────┐
│ ListaCD                                            Ajustes   │
│ ┌──────────────────────────────────────┐ [Pegar] [Cargar]    │
│ │ enlace de Spotify                    │                     │
│ └──────────────────────────────────────┘                     │
├─────────────────────────────┬────────────────────────────────┤
│        ╭──────────╮         │ ┌ carátula de papel ─────────┐ │
│      ╱  Viaje en   ╲        │ │ Disco 1          74 min    │ │
│     │   coche  (o)  │       │ │ ☑ 1 Bohemian Rhapsody 5:54 │ │
│      ╲  ~~~~~~~~   ╱        │ │ ☑ 2 Hotel California  6:31 │ │
│        ╰──────────╯         │ │ Disco 2          78 min    │ │
│   (1)  (2)  (3)  discos     │ │ ...                        │ │
│                             │ └────────────────────────────┘ │
│  Tipo de CD [Audio | MP3]   │                                │
│  [x] Igualar volumen        │                                │
│  [  Preparar 3 discos  ]    │                                │
│  progreso / grabar          │                                │
└─────────────────────────────┴────────────────────────────────┘
```
- A la izquierda, el **disco**: un CD-R dibujado (plata con un leve iris), con el nombre de la
  lista a rotulador. La zona grabada se oscurece del centro hacia fuera según el progreso,
  igual que un CD-R de verdad. Debajo, un disco pequeño por cada CD necesario.
- A la derecha, la **carátula**: una hoja de papel con la lista agrupada por discos, como el
  interior de una caja de CD. Texto alineado a la izquierda y duraciones a la derecha.
- Los pasos 1-2-3 no se numeran con marcadores: el orden lo da la propia disposición.

### Principios
1. Lo memorable es el disco. Todo lo demás es sobrio: sin sombras genéricas ni degradados decorativos.
2. Movimiento solo como respuesta: el disco gira mientras se prepara o se graba; nada se anima al cargar.
3. Textos desde el punto de vista del usuario: «Preparar 3 discos», «Grabar disco 2»,
   «Mete un CD-R virgen». Los errores dicen qué hacer.
4. Mínimos de calidad: foco visible con teclado, `prefers-reduced-motion`, contraste AA
   y la ventana usable desde 1024×700.

---

# Rediseño de diciembre de 2026 (aprobado por el usuario)

El usuario pidió **colores normales, nada de formas raras** (fuera la letra de rotulador, los textos
girados y el dibujo del CD) y una pestaña previa donde cargar la lista y **quitar las repetidas**.
El diseño salió de 4 rondas de crítica (skills `design-critique` e Impeccable: 23 → 29/40) y de un
torneo (skill `torneo-diseno`) que ganó la versión «carácter sobrio», fusionada con lo mejor de
«ergonomía». Boceto aprobado: `docs/bocetos/lista/` (abre `index.html`).

## Decisiones que resolvió el torneo
- **Estilo**: aplicación de escritorio de Windows sobria. Letra Segoe UI. Fondo `#EEF1F4`, superficies
  blancas, texto `#1B222A`, secundario `#4D5763`, un solo acento **verde petróleo `#0E6470`** y ámbar
  apagado (`#7A5200` sobre `#FBF4E4`) solo para avisos y dudas. Esquinas de 4–8 px.
- **Estructura**: pestañas «1. Lista» → «2. Discos»; «Leer un CD» y «Ajustes» a la derecha, con icono.
  Enlace de Spotify en una banda; debajo, lista a la izquierda y panel lateral a la derecha; pie fijo con
  el estado y el botón principal.
- **Identidad**: las barras de cada CD a escala de 80 min, partidas en un tramo por canción; el CD casi
  vacío en ámbar con el aviso «Desmarcando unos N min… todo cabe en N CD» y «Ver cuáles».
- **Repetidas**:
  - mismo título y mismos artistas → se quitan solas (desplegable «N repetidas quitadas automáticamente»,
    cada una con «Recuperar»; el resumen enlaza ahí);
  - mismo título y distinto artista (versión, dueto, otro cantante) → **nunca se quitan solas**: tarjeta
    «¿Son la misma canción?» con borde de acento, las dos versiones (CD, n.º, duración, la diferencia
    resaltada) y tres opciones grandes: «Grabar las dos», «Solo la de X», «Solo la de X y Y». Ninguna
    marcada al empezar; si no se decide, se graban las dos (lo dice el pie). La fila de la tabla lleva la
    etiqueta «Duda» además del color.
- **Ventana mínima 960×600**: el panel lateral se desplaza solo, empieza por el aviso compacto y la duda,
  y las tres opciones se ven sin desplazar.

## Pestaña «2. Discos» (torneo de diseño, pendiente de aprobar)
Boceto: `docs/bocetos/discos/` (abre `index.html?estado=elegir|preparando|grabar`).
Torneo: «Asistente» 25, «Panel» 23, «Semilla» 23, trampa 6 (detectada). La primera fusión perdió
3–4 contra «Asistente»; la segunda (base «Asistente» + coherencia y vistas de la primera) ganó 5–1.
- **Estructura**: la misma que «1. Lista» (zona blanca a lo ancho, panel lateral gris, pie fijo) más
  una línea fina de pasos «Elegir → Preparar → Grabar» que se resumen al completarse
  («Elegir: CD de audio, volumen igualado»).
- **Pie**: siempre dice el siguiente paso («Después:» / «Siguiente:») con la acción a la derecha.
- **Elegir**: dos tarjetas de tipo de CD («Recomendado» en audio), volumen, y «Así quedarán tus CD»
  con las barras de cada CD; el panel dice lo que hace falta (N CD-R vírgenes) y la grabadora.
- **Preparando**: progreso grande «Preparando las canciones: 9 de 15. Quedan unos 2 min.»; arriba lo que
  falla (con motivo) y lo que está en curso, luego en espera, y «8 canciones ya preparadas» plegado.
  Tipo de CD y volumen bloqueados con candado (con poco ancho, el panel se oculta).
- **Grabar**: tres filas (grabado / grabando con % y «No cierres ListaCD mientras graba.» dentro /
  pendiente con su motivo); botones desactivados con el motivo al lado; aviso de la canción que falta con
  «Reintentar»; casilla «Expulsar el disco al terminar».
