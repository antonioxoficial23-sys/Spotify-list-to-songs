// Datos comunes del torneo de la pestaña «2. Discos». Todos usan estos datos y textos.
window.DISCOS = {
  lista: "Viaje a la playa 2026",
  resumen: "15 canciones, 2 h 47 min, en 3 CD de audio.",
  grabadora: "E: ASUS SDRW-08U9M-U",
  tipos: [
    {id:"audio", nombre:"CD de audio", ayuda:"Calidad CD. Suena en cualquier radio con CD. Unas 18 canciones por disco.", elegido:true},
    {id:"mp3", nombre:"CD MP3", ayuda:"MP3 a 320 kbps, unas 70 canciones por disco. Solo si tu radio pone «MP3» en el frontal."}],
  volumen: {texto:"Igualar el volumen entre canciones", ayuda:"Solo ajusta el volumen de cada canción; no cambia el sonido.", activo:true},
  // Preparando: [n.º, título, artista, estado, motivo]
  progreso: {hechas:9, total:15, quedan:"Quedan unos 2 min.", canciones:[
    [1,"Bohemian Rhapsody","Queen","Lista"],[2,"Hotel California","Eagles","Lista"],[3,"Sweet Child O' Mine","Guns N' Roses","Lista"],
    [4,"Billie Jean","Michael Jackson","Falló","YouTube bloqueó la descarga (error 403). Se volverá a intentar al final."],
    [5,"Despechá","ROSALÍA","Lista"],[6,"Tití Me Preguntó","Bad Bunny","Lista"],[7,"Cuando zarpa el amor","Camela","Lista"],
    [8,"Wonderwall","Oasis","Lista"],[9,"Mediterráneo","Joan Manuel Serrat","Lista"],[10,"Zombie","The Cranberries","Convirtiendo"],
    [11,"La Flaca","Jarabe de Palo","Descargando"],[12,"Cuando zarpa el amor","Camela, Rubén Martín","Buscando"],
    [13,"Hallelujah","Jeff Buckley","En espera"],[14,"Hallelujah","Leonard Cohen","En espera"],[16,"Corazón espinado","Santana, Maná","En espera"]]},
  // Grabar: estado de cada disco
  discos: [
    {n:1, canciones:8, min:79, estado:"grabado"},
    {n:2, canciones:6, min:68, estado:"grabando", pista:4, pistas:6, porcentaje:62},
    {n:3, canciones:1, min:4, estado:"pendiente"}],
  faltan: {n:1, texto:"Falta 1 canción: «Billie Jean» (YouTube bloqueó la descarga)."},
};
