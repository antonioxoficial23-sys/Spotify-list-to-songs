# Carátulas para imprimir — diseño

## Para qué

Cuando grabas un disco con ListaCD, quieres que la caja del CD-R quede igual que la del CD
original de tienda: la portada delante y la contraportada (con la lista de canciones y los
dos lomos) detrás. Solo el exterior de la caja; nada de libreto.

## Objetivos

- Botón **«Carátula»** en ListaCD que, con un álbum cargado, encuentra sin escribir nada la
  portada y la contraportada originales y las deja listas para imprimir a tamaño real.
- Búsqueda a mano (artista + disco) para CDs que no salen de ListaCD.
- Funciona sin configurar nada; Discogs es un extra opcional con clave gratuita.

## No objetivos

- Libreto interior, galleta (etiqueta del disco), cajas slim.
- Editar la carátula (textos, colores) dentro de la app.

## Anti-objetivos (sería un fracaso aunque funcione)

- Imprimir a un tamaño que no encaja en la caja.
- Una portada de otro disco o de otra versión sin avisar (p. ej. la edición de lujo con otra lista).
- Que el botón se quede colgado o rompa la grabación si internet o una web fallan.

## Medidas (caja de CD estándar, «jewel case»)

- Delantera: **12,0 × 12,0 cm**.
- Trasera: **15,0 × 11,8 cm** = lomo 0,65 cm + 13,7 cm + lomo 0,65 cm.
- Hoja A4 vertical a 300 ppp (2480 × 3508 px), las dos piezas en la misma hoja, con marcas de
  corte en las esquinas y líneas de doblez discontinuas en los lomos.

## Enfoques considerados

1. **Dentro de ListaCD (elegido).** La app ya sabe qué disco es (artista, título, canciones,
   portada y, con claves de Spotify, el código de barras/UPC), así que acierta con la edición
   exacta y el usuario no escribe nada.
2. App aparte en el repositorio `Caratulas-discos`: sirve para cualquier CD, pero obliga a
   buscar a mano cada vez y no aprovecha los datos de Spotify.
3. Ambas (librería compartida): más trabajo y dos cosas que mantener, para un uso que cubre la
   búsqueda a mano dentro de ListaCD.

El usuario pidió «lo que mejor funcione»; se eligió el 1 con búsqueda a mano incluida.

## Cómo funciona

### Fuentes, por orden

1. **MusicBrainz + Cover Art Archive** (sin clave). Se busca el lanzamiento por código de barras
   (UPC de Spotify) si lo hay; si no, por artista + título. Se puntúan los candidatos (título
   y artista iguales, número de canciones parecido, oficial, país ES, tiene imágenes). De
   Cover Art Archive se toma la imagen marcada `Front` y la marcada `Back`, en la mayor
   resolución disponible.
2. **Discogs** (solo si hay clave en Ajustes). Por código de barras o artista + título. Sus
   imágenes no dicen cuál es la trasera: la principal se ofrece como portada y las
   secundarias como posibles contraportadas.
3. **Spotify**: la portada de 640 px como último recurso para la delantera.

Comprobado el 12/12/2026: para Demarco Flamenco y C. Tangana, MusicBrainz encuentra los discos y
la portada a 1200 px, pero no hay contraportada. **La trasera generada será el caso habitual**
y tiene que quedar bien.

### Trasera generada (si no hay original)

Fondo con la portada difuminada y oscurecida; título y artista arriba; lista de canciones
numerada con duraciones (a dos columnas si no caben); en los lomos, el texto
«ARTISTA · DISCO» en vertical, como en un CD real.

### Contraportada original que no tiene la forma de 15 × 11,8

Si la imagen tiene la proporción de una trasera con lomos (±8 %), ocupa toda la pieza. Si no
(p. ej. una trasera cuadrada de digipak), va en la parte central de 13,7 cm y se generan los
lomos.

### Ventana «Carátula»

- Arriba: campos Artista y Disco (rellenos si hay un álbum cargado) y botón Buscar.
- En medio: vista previa de la delantera y la trasera. Flechas ◀ ▶ bajo cada una para cambiar
  entre las opciones encontradas (otras ediciones, imágenes de Discogs, «Generada»).
- Debajo: de dónde sale cada imagen y avisos (imagen pequeña que puede salir borrosa,
  «es la edición de lujo», «no se encontró contraportada original: se ha generado una»).
- Botón **Imprimir / Guardar PDF**: guarda `Carátula.pdf` en la carpeta del disco (o en la carpeta
  de destino si no hay disco preparado) y lo abre para imprimir, con el recordatorio de
  imprimir a «Tamaño real / 100 %».

### Listas mezcladas (no álbumes)

No hay carátula original: se genera una delantera con un mosaico de las portadas de las
canciones y el nombre de la lista, y una trasera con sus canciones. Si la lista ocupa
varios discos, se elige el disco en la ventana y cada uno lleva sus canciones y «Disco N».

### Detalles

- Todo en segundo plano; la ventana muestra «Buscando…» y nunca bloquea la app.
- MusicBrainz: 1 petición/segundo, User-Agent propio, reintentos si responde «ocupado».
- Lo encontrado se guarda en caché para no volver a buscar.
- Sin dependencias nuevas: Pillow compone las imágenes y genera el PDF; `requests` para la red.
- Ajustes: nuevo campo opcional «Clave de Discogs», con enlace a la página donde se crea.

## Lo que queda en manos de quien lo construya

Nombres de módulos y funciones, tipografías concretas (con alternativa si no están en el
sistema), estética exacta de la trasera generada y la puntuación detallada de candidatos.
