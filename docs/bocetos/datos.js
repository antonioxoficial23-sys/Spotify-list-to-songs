// Datos comunes del torneo. Todos los concursantes usan estos mismos datos y textos.
window.LISTA = {
  nombre: "Viaje a la playa 2026",
  propietario: "Antonio",
  enlace: "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
  resumen: "15 de 16 canciones marcadas, 2 h 47 min, en 3 CD. Se han quitado 2 repetidas.",
  // [n.º, título, artista, duración, cd, marcada, dudosa]
  canciones: [
    [1,"Bohemian Rhapsody","Queen","5:54",1,true,false],[2,"Hotel California","Eagles","6:31",1,true,false],
    [3,"Sweet Child O' Mine","Guns N' Roses","5:56",1,true,false],[4,"Billie Jean","Michael Jackson","4:54",1,true,false],
    [5,"Despechá","ROSALÍA","2:37",1,true,false],[6,"Tití Me Preguntó","Bad Bunny","4:03",1,true,false],
    [7,"Cuando zarpa el amor","Camela","3:52",1,true,true],[8,"Wonderwall","Oasis","4:18",1,true,false],
    [9,"Mediterráneo","Joan Manuel Serrat","3:23",2,true,false],[10,"Zombie","The Cranberries","5:06",2,true,false],
    [11,"La Flaca","Jarabe de Palo","4:00",2,true,false],[12,"Cuando zarpa el amor","Camela, Rubén Martín","3:58",2,true,true],
    [13,"Hallelujah","Jeff Buckley","6:53",2,true,false],[14,"Hallelujah","Leonard Cohen","4:39",2,true,false],
    [15,"Rosas","La Oreja de Van Gogh","3:52",2,false,false],[16,"Corazón espinado","Santana, Maná","4:35",3,true,false]],
  cds: [{n:1,min:79,canciones:8},{n:2,min:78,canciones:7},{n:3,min:10,canciones:1}],
  avisoCd: "El CD 3 solo lleva 10 min. Desmarcando unos 7 min de canciones, todo cabe en 2 CD.",
  dudas: [
    {titulo:"Cuando zarpa el amor", estado:"pendiente", versiones:[{n:7,artista:"Camela",dif:"",cd:1,dur:"3:52"},{n:12,artista:"Camela, ",dif:"Rubén Martín",cd:2,dur:"3:58"}],
     opciones:["Grabar las dos","Solo la de Camela","Solo la de Camela y Rubén Martín"]},
    {titulo:"Hallelujah", estado:"decidida", decision:"las dos versiones"}],
  quitadas: [{titulo:"Despechá (Remastered)",artista:"ROSALÍA",motivo:"Ya está en la lista (n.º 5)."},
             {titulo:"Bohemian Rhapsody",artista:"Queen",motivo:"Ya está en la lista (n.º 1)."}],
};
