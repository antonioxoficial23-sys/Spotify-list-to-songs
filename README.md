# ListaCD

**Pasa listas de Spotify a CDs para el coche, con la mejor calidad posible.**

Pegas el enlace de una lista, ListaCD quita las canciones repetidas (y te pregunta si duda),
eliges el tipo de CD y la app descarga las canciones, las prepara y graba los discos con tu
grabadora. Si la lista no cabe en un CD, la reparte sola en varios.

![ListaCD en acción: se carga una lista, se preparan las canciones y se graba el primer disco](docs/capturas/demo.gif)

<sub>Demostración con datos de ejemplo. [Descarga la última versión](https://github.com/antonioxoficial23-sys/Spotify-list-to-songs/releases/latest).</sub>

## Instalar (Windows)

1. Ve a la pestaña **Actions** del repositorio → la última ejecución verde de
   *Compilar ListaCD para Windows* → descarga **ListaCD-Windows** (abajo, en *Artifacts*).
   Si hay una versión publicada, también está en **Releases**.
2. Descomprime y ejecuta **`ListaCD-Setup-x.y.z.exe`**. No necesita permisos de administrador.
   (Hay también una versión portable en `.zip` que no se instala.)
3. Windows puede avisar con «Windows protegió su PC» porque el programa no está firmado:
   pulsa **Más información → Ejecutar de todas formas**.

Todo va incluido (ffmpeg, etc.); no hay que instalar nada más.

## Cómo se usa

1. En Spotify: **⋯** en la lista → **Compartir** → **Copiar enlace**.
2. En ListaCD, pestaña **1. Lista**, pulsa **Pegar** (o pega el enlace y pulsa *Cargar lista*).
   - Las **repetidas exactas** (misma canción, mismo artista) se quitan solas; si quieres alguna,
     pulsa **Recuperar**.
   - Si dos canciones tienen el **mismo título y distinto artista** (otra versión, o en solitario
     y con otro cantante), no se quita nada: te pregunta si grabar las dos o solo una.
   - Puedes desmarcar canciones y ver cómo quedan repartidas en los CD.
   Pulsa **Siguiente: preparar los CD**.
3. En **2. Discos**, elige el **tipo de CD**:

   | | **CD de audio** (recomendado) | **CD MP3** |
   |---|---|---|
   | Calidad | Máxima: calidad CD, sin pasar por MP3 | MP3 320 kbps |
   | Canciones por disco | ~18–20 (80 min) | ~60–80 (700 MB) |
   | ¿Funciona en mi coche? | En **cualquier** radio con CD | Solo si la radio lee MP3 |
   | Títulos en la pantalla | Si la radio tiene CD-Text y grabas con ImgBurn | Sí (etiquetas ID3) |

4. Pulsa **Preparar los CD**. La app te dice cuántos CD-R vas a necesitar.
5. Mete un **CD-R virgen** (mejor que CD-RW: muchas radios no leen los regrabables) y pulsa
   **Grabar CD 1**. Al acabar, lo expulsa y te pide el siguiente.

Los archivos quedan en `Música\ListaCD\<nombre de la lista>\CD Audio\Disco N\` (o `CD MP3`),
por si quieres volver a grabarlos o copiarlos a un USB.

### Ver qué tiene un CD y añadirle canciones

1. Mete el CD en la grabadora y pulsa **Leer un CD**.
   - **CD de MP3**: se leen las canciones de sus archivos.
   - **CD de audio**: estos discos no guardan los nombres de las canciones. Si lo grabó ListaCD, lo
     reconoce por su historial; si no, lo busca en MusicBrainz (base de datos libre de CDs) por la
     duración de sus pistas. Las pistas que no se identifiquen salen como «Sin identificar».
2. Para añadir canciones, pega otro enlace (o canciones copiadas) y pulsa **Añadir**: se suman a las
   del CD sin repetir las que ya estaban.
3. Prepara y graba como siempre. **En un CD-R ya grabado no se puede añadir nada** (ListaCD cierra los
   discos para que las radios los lean), así que se graba todo junto en un **CD-R nuevo**. Si el disco es
   un **CD-RW**, ListaCD ofrece borrarlo y grabarlo de nuevo con todo.

Las pistas «Sin identificar» no se pueden volver a grabar porque no se sabe qué canciones son.

### Listas de más de 100 canciones

Con el enlace de una lista, Spotify solo deja leer **las primeras 100 canciones**. Para pasarla
entera, sin claves ni registros:

1. Abre la lista en **Spotify para ordenador** (o en open.spotify.com).
2. Pulsa en cualquier canción de la lista y después **Ctrl+A** (las selecciona todas) y **Ctrl+C**.
3. En ListaCD pulsa **Pegar**. Se lee cada canción por separado; con listas grandes tarda
   un poco (lo verás en el botón).
4. Pulsa en el título de la lista para ponerle nombre: es el que se escribe en el disco y en la carpeta.

Si además pones tus claves de Spotify en **Ajustes** (gratis, en
<https://developer.spotify.com/dashboard> → *Create app* → marca *Web API*), los enlaces de lista
se leen enteros y las canciones llevan también álbum y año en sus etiquetas.

### Carátulas para la caja

En la pestaña **3. Carátula** se prepara el exterior de una caja de CD normal para imprimir:
la delantera (12 × 12 cm) y la trasera (15 × 11,8 cm) con sus dos lomos.

- Con un **álbum** cargado, busca sola la portada y la contraportada originales: primero en
  MusicBrainz y Cover Art Archive (sin clave, por el código de barras del álbum si se conoce o por
  artista y título, y si no aparece, sin «(Edición especial)», «(Deluxe)»…), luego en Discogs si pones su
  clave en Ajustes, después en Apple Music y Deezer (portadas grandes, sin clave) y como último recurso la
  portada de Spotify. Sin nada cargado, escribe el artista y el disco y pulsa «Buscar».
- Si no hay contraportada original, se genera una con la portada difuminada, la lista de canciones
  con sus duraciones y «ARTISTA · DISCO» en los lomos.
- ¿Ya tienes el CD grabado? Mételo en la grabadora y pulsa **Leer un CD** en esa misma pestaña: se
  reconocen sus canciones (por el historial de ListaCD, MusicBrainz o las etiquetas de los MP3) y se busca
  su carátula. Si es de un solo álbum, la del álbum; si es una lista mezclada, el mosaico.
- ¿La contraportada no sale pero tú la encuentras en internet? Pulsa **Buscar en Google** bajo la pieza; en
  el navegador, botón derecho sobre la imagen y «Copiar imagen»; vuelve y pulsa **Pegar imagen** (o Ctrl+V,
  o arrástrala, o **Elegir archivo**). Queda como «Tu imagen» y se imprime a su tamaño.
- Con las flechas ◀ ▶ eliges entre las versiones encontradas; avisa si una imagen es pequeña.
- Para **listas mezcladas**, la delantera es un mosaico con las portadas de las canciones. Si la lista
  ocupa varios CD, eliges el CD y cada uno lleva sus canciones.
- **Imprimir / Guardar PDF** crea un A4 a 300 ppp con marcas de corte, lo guarda como `Carátula.pdf`
  en la carpeta del disco y lo abre. Al imprimir, elige **«Tamaño real» o «100 %»** (no «Ajustar a la página»).

## Calidad: qué hace exactamente

Spotify cifra su audio, así que no se puede copiar directamente. ListaCD busca cada canción en
**YouTube Music** y descarga la versión oficial del artista:

- **Búsqueda precisa**: primero por código ISRC (identifica la grabación exacta); después por título,
  artista y duración, descartando directos, karaokes, remixes, versiones aceleradas, etc.
- **Sin pérdidas extra**: guarda el audio original (Opus ~160 kbps, o AAC 256 kbps si tienes
  YouTube Premium y activas las cookies en Ajustes) y lo convierte **una sola vez** al formato final.
  Para el CD de audio no pasa por MP3.
- **Conversión de calidad de estudio**: remuestreo a 44,1 kHz con SoX (precisión de 28 bits)
  y dither triangular al pasar a 16 bits.
- **Igualar volumen** (activado por defecto): ajusta solo la ganancia de cada canción para que
  no tengas que tocar el volumen entre una y otra. No comprime el sonido y nunca lo sube tanto
  como para saturar (pico máximo de −1 dBTP).
- **Pensado para el coche**: discos cerrados, MP3 en CBR con etiquetas ID3v2.3 + ID3v1 y carátula de
  500 px (lo que mejor leen las radios), nombres numerados para que suenen en orden y
  como mucho 99 pistas (CD audio) o 255 archivos (CD MP3) por disco.

Es la mejor calidad que se puede obtener sin acceso al audio original de Spotify.

## Si algo falla

- **«No se encontró en YouTube Music»**: la canción queda anotada en `canciones_no_encontradas.txt`.
- **YouTube frena las descargas** (pasa al bajar muchas seguidas): ListaCD vuelve a intentar las que
  fallan al final, de una en una. Si aun así faltan, el aviso «Faltan…» ofrece **Usar su sesión y
  reintentar** con un navegador de tu PC donde entres en YouTube (Firefox es el que mejor funciona;
  también Opera GX, Edge, Chrome…). Se puede cambiar en Ajustes.
- **Para pedir ayuda**: en la carpeta del disco, `registro.txt` guarda el error exacto de cada canción.
- **Error al grabar**: prueba otra marca de CD-R (Verbatim suele ir muy bien). Para CD de audio,
  también puedes grabar el archivo `Disco N.cue` con [ImgBurn](https://www.imgburn.com/) (gratis,
  «Write image file to disc»), que además graba los títulos como CD-Text.
- **Tras un tiempo deja de descargar**: YouTube cambia a menudo; instala la última versión de ListaCD.

## Para desarrolladores

```bash
pip install -r requirements.txt     # y ffmpeg en el PATH
python ListaCD.py                   # interfaz gráfica
python ListaCD.py <enlace> --modo mp3 -o ./salida   # terminal
python -m pytest                    # pruebas
```

- `listacd/spotify.py`: lectura de la lista (API oficial o página pública).
- `listacd/matcher.py`: búsqueda y puntuación de coincidencias en YouTube Music.
- `listacd/downloader.py`: descarga (yt-dlp), volumen, conversión (ffmpeg) y etiquetas.
- `listacd/cd.py`: reparto en discos y hojas `.cue` con CD-Text.
- `listacd/burner.py`: grabación con IMAPI2 de Windows.
- `listacd/gui.py`: interfaz (CustomTkinter).

### Diseño

La interfaz es HTML/CSS dentro de una ventana nativa (pywebview + WebView2, que ya viene en
Windows 10/11). Si WebView2 faltase, se abre automáticamente la ventana clásica.
El concepto es el CD grabado de toda la vida: un CD-R plateado con el título a rotulador que se
oscurece al prepararse y grabarse, y la lista de canciones como la carátula de papel de la caja.
Plan completo en `docs/diseno.md`. Tipografías incluidas: Atkinson Hyperlegible Next (OFL) y
Permanent Marker (Apache 2.0).

### Skills de Claude Code incluidas

- `CLAUDE.md`: mapa corto del proyecto para que Claude no gaste tokens explorando.
- `/probar-listacd`: pruebas + comprobación interna + capturas de la interfaz sin pantalla.
- `/diseno-listacd`: el sistema de diseño de ListaCD (colores, tipografía, estados de cada control,
  accesibilidad WCAG 2.2 AA y lista de control), con el formato de
  [awesome-design-skills](https://github.com/bergside/awesome-design-skills) (MIT). No se incluyen
  sus 67 estilos: comparten plantilla genérica y cargarían el contexto de cada sesión; si quieres
  probar uno, `npx typeui.sh pull <nombre>`.
- `/bug-prospector` y `/bug-echo` (Apache 2.0, de Terryc21): auditoría de fallos ocultos con 7 «lentes»
  y, tras cada arreglo, búsqueda de otras apariciones del mismo patrón. Primer informe en
  `.agents/research/2026-11-23-bug-prospector-listacd.md`.
- `/prompter` y `/tutorial-creator` (Apache 2.0, de Terryc21): reescribe tus peticiones a Claude si
  son ambiguas (pide confirmación antes de seguir) y crea tutoriales comentados del propio código.
- `/frontend-design`: la skill oficial de diseño de Anthropic (Apache 2.0) para evitar el aspecto
  genérico de interfaz hecha con IA.
- `/critica-listacd`: crítica estructurada (diseño, usabilidad, audio, coche, robustez, recursos)
  con tabla de hallazgos por gravedad. Flujo recomendado: `/critica-listacd` → aplicar mejoras →
  `/probar-listacd`. La primera crítica y su resolución están en `docs/critica-1.md`.

El `.exe` y el instalador se generan en GitHub Actions (`.github/workflows/build-windows.yml`) con
PyInstaller e Inno Setup; para publicar una versión, crea una etiqueta `vX.Y.Z`.

## Aviso legal

Solo para uso personal con música a la que tengas derecho de acceso. Descargar contenido protegido
puede ir contra las condiciones de Spotify y YouTube y contra las leyes de tu país.
