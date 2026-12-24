// Simula el puente de Python para ver la interfaz en un navegador (tools/captura_web.js, tools/grabar_demo.js).
// Estados: vacia, primera-vez (sin CD grabados), cargando, error, lista, sin-repetidas, cd-leido, ajustes,
//          elegir, preparando (con YouTube pidiendo esperar), grabar, grabando, sin-grabadora, hecho (todos grabados),
//          nada (no se preparó ninguna canción), pelicula,
//          caratula (álbum cargado), caratula-lista (lista propia: estilos, IA y etiqueta), caratula-vacia (búsqueda a mano), caratula-error,
//          esperando (preparando con YouTube frenando: cuenta atrás y aviso de la sesión del navegador),
//          portapapeles (vacía con un enlace copiado), mezcla (dos listas mezcladas, con su origen),
//          viaje (modo viaje de 1 h 30 aplicado), rellenar (canciones parecidas para el último CD),
//          mover (2. Discos con «Cambiar canciones de CD» abierto)
//          escuchar (grabar con «Escucha antes de grabar» abierto y canciones para revisar),
//          versiones (diálogo «Otra versión…»), ajustes-sonido (Ajustes con la parte de sonido a la vista)
// Animaciones K (anim/grabar.js, final.js, confeti.js): anim-grabar (bandeja, láser y expulsión), anim-laser (láser
//          quieto al 62 %), anim-final (último CD → radio del coche), anim-caja (montaje de la caja), anim-confeti
// Extras (extras.js): logro (aviso con confeti), logros (vitrina), año (resumen; &carta=N), año-vacio,
//          cerrar (cerrar mientras graba), luego (diálogo «Preparar más tarde»), programado
// Con window.COV_IMGS = {fronts:[...], backs:[...]} (data URLs) se ven carátulas reales en vez de muestras.
(() => {
  const params = new URLSearchParams(location.search);
  const pedido = params.get("estado") || "vacia";
  const EXTRA = { logro: "hecho", logros: "vacia", "año": "vacia", "año-vacio": "primera-vez", cerrar: "grabando", luego: "elegir", programado: "elegir" };
  const ANIM_K = { "anim-grabar": "grabar", "anim-laser": "grabar", "anim-final": "grabar", "anim-caja": "caratula", "anim-confeti": "hecho" };
  // Animaciones (listacd/web/anim): apagadas en la demo salvo con &anim=1 o en los estados anim-*
  //   anim-cargar (portadas en espiral, rotulador, dial y tetris), anim-discos (cambio de pista y CD que salen
  //   de su caja), anim-preparar (ondas enrolladas en el disco, carretera y meta)
  const ANIMS = { "anim-cargar": "vacia", "anim-discos": "lista", "anim-preparar": "elegir" };
  window.ANIM_DEMO_APAGADAS = !params.has("anim") && !ANIMS[pedido] && !ANIM_K[pedido];
  Object.assign(EXTRA, ANIMS, ANIM_K);
  const state = EXTRA[pedido] || pedido;
  // Lo que la página pide a los extras queda apuntado aquí (tools/probar_ui.js)
  const ex = window.__ex = { guardado: null, ajustes: { sonidos: true, logros: true, bandeja: true, animaciones: true }, titulos: [], segundoPlano: 0, cerrar: 0, programa: { activo: false } };
  const LOGROS = [
    ["primer-cd", "Primer CD", "Grabaste tu primer CD con ListaCD.", "1", 1, 1, "2026-03-02T19:10:00"],
    ["diez-cd", "10 CD grabados", "Ya tienes la guantera bien surtida.", "10", 4, 10, ""],
    ["cien-canciones", "100 canciones", "Has grabado 100 canciones en total.", "100", 100, 100, "2026-11-02T18:20:00"],
    ["maraton", "Maratón", "Una lista con más de 5 horas de música grabada en CD.", "5 h", 1, 1, "2026-11-02T18:20:00"],
    ["saga", "Trilogía", "Una lista repartida en 3 CD o más.", "3+", 2, 3, ""],
    ["al-limite", "Hasta el borde", "Un CD de audio de más de 78 minutos: aprovechado al segundo.", "79′", 0, 1, ""],
    ["sin-repetidas", "Sin repetidas", "Preparaste una lista y te quitamos las canciones repetidas.", "2→1", 1, 1, "2026-09-14T11:05:00"],
    ["rescatador", "Rescatador", "Usaste un archivo tuyo para una canción que faltaba.", "SOS", 0, 1, ""],
    ["primera-caratula", "Hecho a mano", "Imprimiste tu primera carátula.", "A4", 0, 1, ""],
    ["coleccionista", "Coleccionista de carátulas", "Cinco carátulas impresas para tus cajas.", "×5", 0, 5, ""],
    ["buho", "Búho", "Grabaste un CD entre las 0:00 y las 6:00.", "☾", 0, 1, ""],
    ["navidad", "Villancicos en la guantera", "Grabaste un CD en Navidad (del 24 de diciembre al 6 de enero).", "★", 0, 1, ""],
  ].map(([id, titulo, texto, sello, a, b, fecha]) => ({ id, titulo, texto, sello, desbloqueado: !!fecha, fecha, progreso: [a, b] }));
  const RESUMEN = { año: new Date().getFullYear(), discos: 14, canciones: 263, segundos: 66120, artistas: 118, listas: 6,
    artista: { nombre: "Queen", canciones: 17 }, cancion: { titulo: "Bohemian Rhapsody", artista: "Queen", veces: 4 },
    mes: { nombre: "julio", discos: 5 }, modo: { audio: 11, mp3: 3 }, mas_largo: { name: "Clásicos del rock para el coche de papá", seconds: 20100 },
    franja: "por la tarde", dia: "los domingos", primero: { name: "Primavera en la sierra", fecha: `${new Date().getFullYear()}-03-02T19:10:00` }, logros: 5 };
  const SONGS = [["Bohemian Rhapsody","Queen",354],["Hotel California","Eagles",391],["Sweet Child O' Mine","Guns N' Roses",356],
    ["Billie Jean","Michael Jackson",294],["Despechá","ROSALÍA",157],["Tití Me Preguntó","Bad Bunny",243],
    ["Cuando zarpa el amor","Camela",232],["Wonderwall","Oasis",258],["Despechá (Remastered)","ROSALÍA",158],
    ["Mediterráneo","Joan Manuel Serrat",203],["Zombie","The Cranberries",306],["La Flaca","Jarabe de Palo",240],
    ["Cuando zarpa el amor","Camela, Rubén Martín",238],["Hallelujah","Jeff Buckley",413],["Hallelujah","Leonard Cohen",279],
    ["Bohemian Rhapsody","Queen",354],["Rosas","La Oreja de Van Gogh",232],["Smells Like Teen Spirit","Nirvana",301],
    ["Mr. Brightside","The Killers",222],["Africa","TOTO",295],["Take On Me","a-ha",225],["Livin' On A Prayer","Bon Jovi",249],
    ["Back In Black","AC/DC",255],["La Bachata","Manuel Turizo",162],["Corazón espinado","Santana, Maná",275]];
  const DUP = {
    quitadas: [{ index: 9, igual_a: 5, motivo: "Ya está en la lista (n.º 5)." }, { index: 16, igual_a: 1, motivo: "Ya está en la lista (n.º 1)." }],
    dudas: [{ id: "d7", titulo: "Cuando zarpa el amor", versiones: [7, 13] }, { id: "d14", titulo: "Hallelujah", versiones: [14, 15] }],
  };
  const SIN_DUP = { quitadas: [], dudas: [] };
  let tracks = SONGS.map(([title, artist, seconds]) => ({ title, artist, seconds, unknown: false }));
  let mode = "audio";
  const cabe = (d, t) => (mode === "audio" ? d.seconds + 2 * d.items.length + t.seconds <= 4770 : d.size + t.seconds * 40000 <= 716800000);
  const ordenDe = (order) => { const o = (order || []).filter((i) => i >= 1 && i <= tracks.length); return [...o, ...tracks.map((_, k) => k + 1).filter((i) => !o.includes(i))]; };
  const plan = (ex, order, fijas) => {
    const o = ordenDe(order).filter((i) => !ex.includes(i));
    if (fijas && Object.keys(fijas).length) {  // como cd.plan con fijas (simplificado)
      const discs = []; const nuevo = (n) => { while (discs.length < n) discs.push({ number: discs.length + 1, items: [], seconds: 0, size: 0 }); return discs[n - 1]; };
      const poner = (d, i) => { d.items.push(i); d.seconds += tracks[i - 1].seconds; d.size += tracks[i - 1].seconds * 40000; };
      o.forEach((i) => { if (fijas[i]) poner(nuevo(fijas[i]), i); });
      let ptr = 1;
      o.forEach((i) => { if (fijas[i]) return; while (!cabe(nuevo(ptr), tracks[i - 1]) && nuevo(ptr).items.length) ptr++; poner(nuevo(ptr), i); });
      const out = discs.filter((d) => d.items.length);
      out.forEach((d, k) => { d.number = k + 1; d.items.sort((a, b) => o.indexOf(a) - o.indexOf(b)); });
      return out;
    }
    const discs = []; let cur = null, used = 0;
    o.forEach((i) => {
      const t = tracks[i - 1];
      const cost = t.seconds + (cur && cur.items.length ? 2 : 0);
      const capOk = mode === "audio" ? used + cost <= 4770 : used + t.seconds * 40000 <= 716800000;
      if (!cur || !capOk) { cur = { number: discs.length + 1, items: [], seconds: 0, size: 0 }; discs.push(cur); used = 0; }
      cur.items.push(i); cur.seconds += t.seconds; cur.size += t.seconds * 40000; used += mode === "audio" ? t.seconds + 2 : t.seconds * 40000;
    });
    return discs;
  };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const sonido = { volumen: "normal", respetarAlbum: false, sinSilencios: true, fundido: false, quitarIntros: true, normalize: true };
  // 0,2 s de silencio en WAV (el ▶ de la demo no necesita sonar)
  const wavCorto = () => {
    const n = 88200, b = new DataView(new ArrayBuffer(44 + n * 2));
    const w = (o, t) => [...t].forEach((c, k) => b.setUint8(o + k, c.charCodeAt(0)));
    w(0, "RIFF"); b.setUint32(4, 36 + n * 2, true); w(8, "WAVEfmt "); b.setUint32(16, 16, true); b.setUint16(20, 1, true);
    b.setUint16(22, 1, true); b.setUint32(24, 44100, true); b.setUint32(28, 88200, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true);
    w(36, "data"); b.setUint32(40, n * 2, true);
    let bin = ""; new Uint8Array(b.buffer).forEach((x) => { bin += String.fromCharCode(x); });
    return "data:audio/wav;base64," + btoa(bin);
  };
  let emitir = () => {}, demoCol = null;
  const muestra = (w, h, color, texto) => {
    const c = document.createElement("canvas"); c.width = w; c.height = h;
    const g = c.getContext("2d"); g.fillStyle = color; g.fillRect(0, 0, w, h);
    g.fillStyle = "#fff"; g.font = "bold 28px sans-serif"; g.textAlign = "center"; g.fillText(texto, w / 2, h / 2);
    return c.toDataURL("image/jpeg");
  };
  const ESTILOS = [["Mosaico de la lista", "#B03050"], ["Degradado", "#7A3C8C"], ["Casete", "#E8DCC4"], ["Rotulador", "#5B4636"], ["Carretera", "#00528F"]];
  const coverLista = () => {
    const real = window.COV_IMGS || {};
    const f = real.estilos || ESTILOS.map(([l, c]) => muestra(400, 400, c, l));
    return { type: "cover_ready", artist: "Antonio", title: demoCol ? demoCol.name : "", subtitulo: "", oficial: false, warnings: [],
      fronts: f.map((img, i) => ({ img, label: ESTILOS[i][0], estilo: ["mosaico", "degradado", "casete", "rotulador", "carretera"][i], nota: "", aviso: "" })),
      backs: [{ img: real.traseraLista || muestra(500, 393, "#3D4A57", "Trasera generada"), label: "Generada", nota: "Portada difuminada, lista de canciones y lomos.", aviso: "" }] };
  };
  let iaFronts = null;
  const coverReady = () => {
    if (state === "caratula-lista") return coverLista();
    const real = window.COV_IMGS || {};
    const f = real.fronts || [muestra(400, 400, "#0E6470", "Portada"), muestra(400, 400, "#7A5200", "Otra edición")];
    const b = real.backs || [muestra(500, 393, "#3D4A57", "Trasera generada")];
    const labF = real.labelsF || ["Cover Art Archive", "Spotify"], labB = real.labelsB || ["Generada"];
    return { type: "cover_ready", artist: demoCol ? demoCol.owner : "", title: demoCol ? demoCol.name : "", subtitulo: "",
      warnings: real.warnings || ["No se encontró contraportada original: se generará una."],
      fronts: f.map((img, i) => ({ img, label: labF[i] || "Imagen", nota: (real.notasF || [])[i] || "", aviso: i === 1 ? "La imagen es pequeña (640×640 px) y puede salir algo borrosa." : "" })),
      backs: b.map((img, i) => ({ img, label: labB[i] || "Generada", nota: (real.notasB || [])[i] || "Portada difuminada, lista de canciones y lomos.", aviso: "" })) };
  };
  const col = (extra = {}) => ({ name: "Viaje a la playa 2026", owner: "Antonio", kind: "playlist", cover: "", warning: "", note: "", tracks, duplicados: DUP, ...extra });
  window.pywebview = { api: {
    use_browser: async () => ({ ok: true }),
    // Con window.SESION_ABIERTA = true, Opera GX simula estar abierto (no se puede leer su sesión)
    check_browser: async (v) => (v === "operagx" && window.SESION_ABIERTA
      ? { ok: false, message: "No se puede leer la sesión de Opera GX mientras está abierto. Cierra Opera GX del todo y vuelve a probar, o usa Firefox (es el que mejor funciona)." }
      : { ok: true, message: "La sesión de Firefox funciona. Se usará para descargar." }),
    choose_file: async (i) => ({ ok: true, index: i, name: "Mi copia.mp3" }),
    use_file: async (i, p) => ({ ok: true, index: i, name: p ? p.split(/[\\/]/).pop() : "" }),
    poll: async () => [], plan: async (ex, order, fijas) => plan(ex, order, fijas), set_options: async (m) => { mode = m; return true; },
    init: async () => ({ version: "demo", canBurn: true, browsers: [{ value: "firefox", name: "Firefox" }, { value: "operagx", name: "Opera GX" }], settings: { mode, normalize: true, outputDir: "C:\\Users\\Antonio\\Music\\ListaCD", clientId: "", hasSecret: false, cookies: "", workers: 4, burnSpeed: 0, coverWeb: true, hasIaKey: !!window.IA_CLAVE, iaProvider: "openai" },
      iaProviders: [{ value: "openai", name: "OpenAI (gpt-image-1)", web: "https://platform.openai.com/api-keys", ayuda: "" }] }),
    load: async () => (state === "error" ? { ok: false, error: "Esa lista es privada o ya no existe. En Spotify, ábrela y comprueba que es pública (⋯, Hacer pública)." } : { ok: true }),
    // Agrupado por trabajo como history_list(): «Verano 2024» son sus 2 CD (las 25 canciones que abre history_open)
    history_list: async () => (state === "primera-vez" ? [] : [
      { id: "a1b2c3d4e5f6", name: "Verano 2024", fecha: new Date(Date.now() - 2 * 864e5).toISOString(), mode: "audio",
        discos: 2, copias: 2, tracks: SONGS.length, seconds: SONGS.reduce((a, x) => a + x[2], 0) },
      { id: "b2c3d4e5f6a1", name: "Clásicos del rock para el coche de papá", fecha: "2026-11-02T18:20:00", mode: "mp3", discos: 1, copias: 1, tracks: 84, seconds: 20100 },
      { id: "c3d4e5f6a1b2", name: "Boda de Lucía y Marcos", fecha: "2026-09-14T11:05:00", mode: "audio", discos: 1, copias: 1, tracks: 18, seconds: 4510 }]),
    history_open: async () => { setTimeout(() => emitir({ type: "loaded", collection: col({ name: "Verano 2024", duplicados: SIN_DUP }) }), 50); return { ok: true, mode: "audio" }; },
    start: async () => true, cancel: async () => {},
    drives: async () => (state === "sin-grabadora" ? [] : [{ id: "1", name: "E: ASUS SDRW-08U9M-U" }]),
    check_disc: async () => ({ ok: true, message: "CD-R virgen en E:." }), burn: async () => true,
    drive_status: async () => ({ ok: true, message: "CD-R virgen de 80 min (703 MB). Se puede grabar.",
      speeds: [4, 8, 16, 24, 32, 48].map((x) => ({ value: x * 75, label: `${x}x` })) }),
    set_burn_speed: async (v) => v,
    cache_info: async () => ({ bytes: 812e6 }), clear_cache: async () => ({ ok: true, bytes: 0 }),
    save_settings: async () => ({}), read_disc: async () => ({ ok: true }), rename: async (n) => ({ name: n.trim(), changed: true }),
    cover_info: async () => {
      const c = demoCol || (typeof S !== "undefined" && S.col);  // S: estado de app.js
      if (!c) return { loaded: false, artist: "", title: "", kind: "", discs: 0 };
      const album = c.kind === "album" || (c.kind === "disc" && c.album);
      return { loaded: true, artist: album ? c.owner || c.albumArtist : "", title: c.album || c.name, kind: album ? "album" : "playlist", discs: 0 };
    },
    cover_search: async (a, t) => {
      if (!demoCol && !(typeof S !== "undefined" && S.col) && !a && !t) return { ok: false, message: "Escribe el artista y el disco que quieres buscar." };
      setTimeout(() => emitir(state === "caratula-error" ? { type: "cover_error", message: "No hay conexión a internet. Comprueba la conexión y vuelve a probar." } : coverReady()), 250);
      return { ok: true };
    },
    cover_add_image: async (lado, datos) => {
      const r = coverReady(), tuya = { img: datos, label: "Tu imagen", nota: "La has añadido tú.", aviso: "" };
      (lado === "back" ? r.backs : r.fronts).unshift(tuya);
      return { ok: true, fronts: r.fronts, backs: r.backs };
    },
    cover_paste: async () => ({ ok: false, message: "No hay ninguna imagen copiada." }),
    // Con window.IA_CLAVE = true hay clave guardada: la portada con IA llega a los 300 ms
    cover_ai: async () => {
      if (!window.IA_CLAVE) return { ok: false, sinClave: true, web: "https://platform.openai.com/api-keys",
        message: "Para hacer una portada con IA hace falta una clave de OpenAI (gpt-image-1). Entra en platform.openai.com, «API keys», «Create new secret key», y copia la clave (empieza por «sk-»). Es de pago: cada portada cuesta unos céntimos. Después pégala en Ajustes, «Avanzado», «Portada con IA»." };
      const base = iaFronts || coverReady().fronts;
      iaFronts = [{ img: (window.COV_IMGS || {}).ia || muestra(400, 400, "#1B6B5A", "Con IA"), label: "Con IA", ia: true, estilo: "", nota: "Hecha con IA (OpenAI) con el nombre de la lista y sus artistas.", aviso: "" }, ...base];
      setTimeout(() => emitir({ type: "cover_ai_ready", fronts: iaFronts }), 300);
      return { ok: true };
    },
    cover_label: async (fi, texto, agujero, guia, preview) => (preview
      ? { ok: true, img: (window.COV_IMGS || {}).etiqueta || muestra(200, 200, guia ? "#FFFFFF" : "#333A44", guia ? "Guía" : `${texto} ${agujero}`) }
      : { ok: true, path: "C:\\Users\\Antonio\\Music\\ListaCD\\Viaje\\Carátulas\\Etiqueta del disco.pdf",
          message: "Guardada en C:\\Users\\Antonio\\Music\\ListaCD\\Viaje\\Carátulas\\Etiqueta del disco.pdf. Imprímela en una hoja de pegatinas para CD (2 por hoja). Prueba antes en papel normal, a «Tamaño real» o «100 %» (no «Ajustar a la página»)." }),
    cover_google: async () => {},
    cover_pdf: async () => ({ ok: true, path: "C:\\Users\\Antonio\\Music\\ListaCD\\A Night at the Opera\\Carátulas\\Carátula.pdf",
      message: "Guardado en C:\\Users\\Antonio\\Music\\ListaCD\\A Night at the Opera\\Carátulas\\Carátula.pdf. Al imprimir, elige «Tamaño real» o «100 %» (no «Ajustar a la página»)." }),
    // Listas inteligentes (simplificadas; el de verdad está en listacd/listas.py)
    reorder: async (kind, ex, order) => {
      const o = ordenDe(order), van = o.filter((i) => !ex.includes(i)), fuera = o.filter((i) => ex.includes(i));
      let nuevo = [...van].sort((a, b) => a - b), texto = "";
      if (kind === "mezclar") { nuevo = [...van].sort((a, b) => ((a * 7919) % 31) - ((b * 7919) % 31)); texto = "Mezcladas al azar, sin dos seguidas del mismo artista."; }
      if (kind === "conducir") { nuevo = [...van].sort((a, b) => Math.abs(tracks[a - 1].seconds - 230) - Math.abs(tracks[b - 1].seconds - 230));
        texto = "Ordenadas para conducir: no se puede saber el ritmo de una canción antes de descargarla, así que se usa su duración. Las de 3 a 4 minutos van hacia la mitad; las más largas y lentas, al final. Sin repetir artista seguido."; }
      if (kind === "intercalar") {
        const g = {}; nuevo.forEach((i) => (g[tracks[i - 1].origen || ""] = g[tracks[i - 1].origen || ""] || []).push(i));
        const colas = Object.values(g); nuevo = []; while (colas.some((c) => c.length)) colas.forEach((c) => c.length && nuevo.push(c.shift()));
        texto = "Intercaladas: una canción de cada lista por turnos.";
      }
      return { order: [...nuevo, ...fuera], texto };
    },
    move_to_disc: async (i, disc, ex, order, fijas) => {
      const actuales = plan(ex, order, fijas), f = {};
      actuales.forEach((d) => d.items.forEach((x) => { f[x] = d.number; }));
      if (disc <= 0 || disc > actuales.length) disc = actuales.length + 1;
      else if (!cabe(actuales[disc - 1], tracks[i - 1]) && f[i] !== disc) {
        const d = actuales[disc - 1], queda = Math.max(0, 4770 - d.seconds - 2 * (d.items.length - 1));
        return { ok: false, message: `«${tracks[i - 1].title}» no cabe en el CD ${disc}: le quedan ${Math.floor(queda / 60)}:${String(queda % 60).padStart(2, "0")} libres y la canción dura ${Math.floor(tracks[i - 1].seconds / 60)}:${String(tracks[i - 1].seconds % 60).padStart(2, "0")}. Pasa antes alguna canción del CD ${disc} a otro CD.`, fijas, discs: actuales };
      }
      f[i] = disc;
      const discs = plan(ex, order, f), n = {};
      discs.forEach((d) => d.items.forEach((x) => { n[x] = d.number; }));
      return { ok: true, message: "", fijas: n, discs };
    },
    trip: async (texto, ex, order) => {
      const m = String(texto).match(/(\d+)\s*h(?:\s*(\d+))?|^(\d+)$/), objetivo = texto === "1cd" ? 4770 : m ? (m[3] ? +m[3] * 60 : +m[1] * 3600 + (+m[2] || 0) * 60) : 0;
      if (!objetivo) return { ok: false, message: "No se entiende cuánto dura el viaje. Escríbelo así: «3 h 40» o «2:15»." };
      const incl = []; let usado = 0;
      ordenDe(order).filter((i) => !ex.includes(i)).forEach((i) => { const s = tracks[i - 1].seconds; if (usado + s + 2 <= objetivo) { incl.push(i); usado += s + 2; } });
      const nd = plan(ordenDe(order).filter((i) => !incl.includes(i)), order).length;
      return { ok: true, incluidas: incl, segundos: usado, discos: nd, objetivo,
        texto: `Para ${Math.floor(objetivo / 3600) ? `${Math.floor(objetivo / 3600)} h ` : ""}${Math.round((objetivo % 3600) / 60)} min: ${incl.length} canciones en ${nd} CD (${Math.round(usado / 60)} min). Se han elegido las primeras de tu lista, sin repetir mucho los mismos artistas.` };
    },
    suggestions: async (ex, order, fijas) => {
      await sleep(window.SUG_LENTO ? 400 : 30);
      if (window.SUG_ERROR) return { ok: false, message: "No se pudieron buscar canciones parecidas. Comprueba la conexión a internet." };
      const d = plan(ex, order, fijas).pop();
      return { ok: true, message: "", disco: d.number, libre: Math.round(4770 - d.seconds - 2 * (d.items.length - 1)), items: [
        ["Insurrección", "El Último de la Fila", 254], ["Lucha de gigantes", "Nacha Pop", 231], ["Devuélveme a mi chica", "Hombres G", 202],
        ["La chica de ayer", "Nacha Pop", 236], ["Entre dos tierras", "Héroes del Silencio", 365], ["Maldito duende", "Héroes del Silencio", 270],
        ["Cadillac solitario", "Loquillo", 290], ["Sin documentos", "Los Rodríguez", 263]].map(([title, artist, seconds], k) => ({ id: `s${k}`, title, artist, seconds, thumb: "" })) };
    },
    add_suggestions: async (items) => {
      items.forEach((s) => tracks.push({ title: s.title, artist: s.artist, seconds: s.seconds, unknown: false, origen: "Parecidas" }));
      setTimeout(() => emitir({ type: "loaded", collection: col({ note: `Se han añadido ${items.length} canciones parecidas al final.`,
        origenes: [...new Set(tracks.map((t) => t.origen).filter(Boolean))] }) }), 30);
      return { ok: true, added: items.length };
    },
    clipboard_check: async () => (state === "portapapeles" || window.PORTAPAPELES
      ? { found: true, url: "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", label: "Verano 2026", count: 0, kind: "lista" } : { found: false }),
    paste: async () => "", open_url: async () => {}, open_folder: async () => {}, choose_folder: async () => null,
    // ---- sonido (listacd/sonido.py y webapp.Api.sonido/preview/alternatives/choose_version)
    sonido: async () => ({ ...sonido, niveles: [{ value: "suave", name: "Suave" }, { value: "normal", name: "Normal" }, { value: "fuerte", name: "Fuerte para coche ruidoso" }] }),
    guardar_sonido: async (d) => { Object.assign(sonido, d); return window.pywebview.api.sonido(); },
    preview: async (i) => { window.DEMO_PREVIEW = i; return { ok: true, url: wavCorto(), start: 0, seconds: 20 }; },
    alternatives: async (i) => {
      const t = tracks[i - 1];
      return { ok: true, index: i, title: t.title, artist: t.artist, seconds: t.seconds, local: false, options: [
        { video_id: "vid1", title: `${t.title} (Official Music Video)`, channel: `${t.artist}VEVO`, duration: t.seconds + 72, score: 0.71, current: true,
          aviso: "Este vídeo dura 1:12 más que la canción: puede tener intro o final de videoclip.", revisar: true },
        { video_id: "vid2", title: t.title, channel: t.artist, duration: t.seconds + 1, score: 0.96, current: false, aviso: "", revisar: false },
        { video_id: "vid3", title: `${t.title} (Live at Wembley)`, channel: t.artist, duration: t.seconds + 40, score: 0.58, current: false,
          aviso: "Este vídeo dura 0:40 más que la canción: puede tener intro o final de videoclip.", revisar: true }] };
    },
    // Forma de onda (Api.waveform): real para las impares, «sin archivo» para las pares (onda inventada)
    waveform: async (i, n = 200) => (i % 2 ? { ok: true, picos: Array.from({ length: n }, (_, k) => +(0.25 + 0.75 * Math.abs(Math.sin(k * 0.37 + i) * Math.sin(k * 0.05))).toFixed(3)) }
      : { ok: false, picos: [] }),
    choose_version: async (i, v) => { window.DEMO_ELEGIDA = [i, v]; return { ok: true, index: i, message: "" }; },
    // extras (listacd/extras_api.py)
    extras_info: async () => ({ ajustes: { ...ex.ajustes }, bandeja: true, años: state === "primera-vez" ? [] : [RESUMEN.año, RESUMEN.año - 1],
      logros: { hechos: LOGROS.filter((l) => l.desbloqueado).length, total: LOGROS.length }, programa: ex.programa }),
    extras_guardar: async (d) => { Object.assign(ex.ajustes, d); return { ajustes: { ...ex.ajustes }, bandeja: true, años: [RESUMEN.año], logros: { hechos: LOGROS.filter((l) => l.desbloqueado).length, total: LOGROS.length }, programa: ex.programa }; },
    logros_vitrina: async () => (state === "primera-vez" ? LOGROS.map((l) => ({ ...l, desbloqueado: false, fecha: "", progreso: [0, l.progreso[1]] })) : LOGROS),
    logros_comprobar: async () => [],
    resumen_anual: async (año) => (state === "primera-vez" ? { año: año || RESUMEN.año, discos: 0 } : { ...RESUMEN, año: año || RESUMEN.año }),
    resumen_guardar: async (url, año) => { ex.guardado = url; return { ok: true, path: `C:\\Users\\Antonio\\Music\\ListaCD\\Tu ${año} en CD.png`, message: `Guardada en C:\\Users\\Antonio\\Music\\ListaCD\\Tu ${año} en CD.png.` }; },
    resumen_abrir_carpeta: async () => {},
    set_window_title: async (t) => { ex.titulos.push(t); },
    segundo_plano: async () => { ex.segundoPlano++; return { ok: true }; },
    cerrar_ya: async () => { ex.cerrar++; },
    programar: async (hora, fuera) => {
      if (!/^\d{2}:\d{2}$/.test(hora || "")) return { ok: false, message: "Escribe la hora así: 02:30." };
      ex.programa = { activo: true, hora, excluded: fuera, cuando: "", texto: `Se preparará a las ${hora} (dentro de 3 h 10 min). Deja el ordenador encendido.` };
      return { ok: true, ...ex.programa };
    },
    programa_info: async () => ex.programa,
    programa_cancelar: async () => { ex.programa = { activo: false }; return { ok: true }; },
  } };
  // Portadas de muestra para las animaciones (degradado con formas, sin derechos de nadie)
  const portadaDemo = (k) => {
    const c = document.createElement("canvas"); c.width = c.height = 120;
    const g = c.getContext("2d"), h = (k * 47) % 360, gr = g.createLinearGradient(0, 0, 120, 120);
    gr.addColorStop(0, `hsl(${h} 70% 55%)`); gr.addColorStop(1, `hsl(${(h + 60) % 360} 65% 30%)`);
    g.fillStyle = gr; g.fillRect(0, 0, 120, 120);
    g.fillStyle = `hsla(${(h + 180) % 360} 80% 70% / .7)`;
    if (k % 3 === 0) { g.beginPath(); g.arc(60 + (k % 5) * 6, 56, 30, 0, 7); g.fill(); }
    else if (k % 3 === 1) { for (let y = 10; y < 120; y += 22) g.fillRect(0, y, 120, 9); }
    else { g.beginPath(); g.moveTo(10, 110); g.lineTo(60, 14); g.lineTo(110, 110); g.fill(); }
    return c.toDataURL("image/jpeg", 0.8);
  };
  window.ANIM_DEMO = async (emit, S) => {
    const sigue = (sel) => document.querySelector(sel).click();
    if (pedido === "anim-cargar") {
      const url = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M";
      await sleep(500);
      for (let k = 0; k <= url.length; k += 4) { document.getElementById("url").value = url.slice(0, k); await sleep(18); }
      await sleep(250);
      tracks = tracks.map((t, k) => ({ ...t, cover: k % 4 === 3 ? "" : portadaDemo(k) }));
      emit({ type: "loaded", collection: col() });
    }
    if (pedido === "anim-discos") { await sleep(700); sigue("#tab-discos"); }
    if (pedido === "anim-preparar") {
      await sleep(600);
      await window.prepare();
      const items = plan([9, 16, 17]).flatMap((d) => d.items);
      for (let k = 0; k < items.length; k++) {
        emit({ type: "track", index: items[k], status: "Lista" });
        emit({ type: "progress", done: k + 1, total: items.length });
        await sleep(+(params.get("paso") || 230));
      }
      await sleep(600);
      emit({ type: "job_done", cancelled: false, folder: "", discs: plan([9, 16, 17]), failed: [] });
    }
  };
  window.EXTRAS_DEMO = async (emit, S) => {  // lo propio de cada estado de los extras, sobre su estado base
    if (ANIMS[pedido]) return window.ANIM_DEMO(emit, S);
    const ir = (sel) => document.querySelector(sel).click();
    if (pedido === "logro") emit({ type: "logros", nuevos: [LOGROS[0], LOGROS[3]].map((l) => ({ ...l, desbloqueado: true })) });
    if (pedido === "logros") ir("#ex-hist-logros");
    if (pedido === "año" || pedido === "año-vacio") {
      await window.EXTRAS.abrirAño();
      for (let k = 0; k < +(params.get("carta") || 0); k++) ir("#ex-sig");
    }
    if (pedido === "cerrar") emit({ type: "cerrar", grabando: true, programa: false });
    if (pedido === "luego") ir("#ex-luego");
    if (pedido === "programado") { ir("#ex-luego"); await sleep(50); ir("#ex-l-ok"); await sleep(50); ir("#ex-prog-chip"); }
  };
  // Lucimiento de las animaciones 8-12 sobre su estado base (tools/probar_ui.js y los vídeos de muestra)
  window.ANIM_DEMO_K = async (emit, S, render) => {
    const grabarDisco = async (n, ms, more) => {
      S.busy = S.burning = true; S.burnDisc = n; S.burnFrac = 0; S.burnT0 = Date.now(); S.burnText = "Preparando la grabación…"; render();
      if (window.ANIM) window.ANIM.bandejaEntra();
      const m = S.discos[n - 1].items.length, pasos = Math.round(ms / 100);
      await sleep(1300);
      for (let f = 0; f <= pasos; f++) {
        emit({ type: "burn_progress", disc: n, text: `Grabando la pista ${Math.max(1, Math.ceil(m * f / pasos))} de ${m}…`, frac: f / pasos });
        await sleep(100);
      }
      await sleep(500);
      emit({ type: "burn_done", disc: n, more });
    };
    if (pedido === "anim-grabar") { S.burned.clear(); render(); await sleep(300); await grabarDisco(1, 5200, true); }
    if (pedido === "anim-laser") { S.busy = S.burning = true; S.burnDisc = 2; S.burnT0 = Date.now() - 190000; render();
      emit({ type: "burn_progress", disc: 2, text: "Grabando la pista 7 de 11…", frac: 0.62 }); }
    if (pedido === "anim-final") { await sleep(200); await grabarDisco(2, 1600, false); }
    if (pedido === "anim-caja") {
      await sleep(300);
      const c = S.cov; S.cov = { ...c, version: (c.version || 0) + 1 };
      window.montarCaja();
    }
    if (pedido === "anim-confeti") { if (window.ANIM && window.ANIM.saltarFinal) window.ANIM.saltarFinal(); await sleep(200); window.ANIM.confeti(document.getElementById("h-hecho")); }
  };
  const pulsar = (sel) => document.querySelector(sel).click();
  window.LISTACD_DEMO = async (emit, S, render) => {
    emitir = emit;
    if (EXTRA[pedido]) setTimeout(() => window.EXTRAS_DEMO(emit, S), 380);
    if (ANIM_K[pedido]) setTimeout(() => window.ANIM_DEMO_K(emit, S, render), 700);
    const url = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M";
    if (state === "vacia" || state === "primera-vez") return;
    if (state.startsWith("caratula")) {
      if (state !== "caratula-vacia") {
        tracks = tracks.slice(0, 12);
        demoCol = state === "caratula-lista" ? col({ duplicados: SIN_DUP })
          : col({ name: window.COV_IMGS ? "El Madrileño" : "A Night at the Opera", owner: window.COV_IMGS ? "C. Tangana" : "Queen", kind: "album", duplicados: SIN_DUP });
        emit({ type: "loaded", collection: demoCol });
        await sleep(80);
      }
      pulsar("#tab-caratula");
      return;
    }
    if (state === "ajustes") { setTimeout(() => pulsar("#open-settings"), 100); return; }
    if (state === "ajustes-sonido") {
      setTimeout(() => { pulsar("#open-settings"); setTimeout(() => ajustesIr("sonido"), 150); }, 100);
      return;
    }
    if (state === "cargando" || state === "error") {
      document.getElementById("url").value = url; pulsar("#load");
      if (state === "cargando") { await sleep(50); emit({ type: "load_progress", done: 37, total: 112 }); }
      return;
    }
    if (state === "cd-leido") {
      tracks = [...tracks.slice(0, 8), ...[10, 11, 12].map((n) => ({ title: `Pista ${n}`, artist: "", seconds: 214 + n, unknown: true }))];
      emit({ type: "loaded", collection: { ...col(), name: "CD leído 12-12-2026 18.00", owner: "", kind: "disc", duplicados: SIN_DUP,
        note: "CD de audio con 11 pistas: 8 reconocidas por internet. Las otras 3 no se pudieron identificar: no se pueden volver a grabar, pero sí puedes añadir canciones nuevas." } });
      return;
    }
    if (state === "pelicula") {  // secuencia para el GIF de demostración (tools/grabar_demo.js)
      await sleep(700);
      for (let k = 0; k <= url.length; k += 3) { document.getElementById("url").value = url.slice(0, k); await sleep(25); }
      await sleep(400);
      emit({ type: "loaded", collection: col() });
      await sleep(1800);
      document.querySelector('#duda input[value="7"]').click();
      await sleep(1000);
      document.querySelector('#duda [data-listo]').click();
      await sleep(800);
      document.querySelector('#duda input[value="todas"]').click();
      await sleep(1200);
      pulsar("#siguiente"); await sleep(1500);
      await window.prepare();
      const order = plan(Array.from(new Set([9, 16, 13]))).flatMap((d) => d.items);
      for (let k = 0; k < order.length; k++) {
        emit({ type: "track", index: order[k], status: "Descargando" });
        if (k > 0) emit({ type: "track", index: order[k - 1], status: "Lista" });
        emit({ type: "progress", done: k, total: order.length });
        await sleep(110);
      }
      emit({ type: "track", index: order[order.length - 1], status: "Lista" });
      emit({ type: "job_done", cancelled: false, folder: "", discs: plan(Array.from(new Set([9, 16, 13]))), failed: [] });
      await sleep(1800);
      S.busy = S.burning = true; S.burnDisc = 1; render();
      for (let f = 0; f <= 20; f++) {
        emit({ type: "burn_progress", disc: 1, text: `Grabando la pista ${Math.min(17, 1 + Math.floor(f * 17 / 20))} de 17…`, frac: f / 20 });
        await sleep(140);
      }
      emit({ type: "burn_done", disc: 1, more: true });
      return;
    }
    if (state === "portapapeles") return;
    if (state === "mezcla") {
      tracks = tracks.filter((_, k) => ![8, 12, 14, 15].includes(k)).map((t, k) => ({ ...t, origen: k < 12 ? "Viaje a la playa 2026" : "Rock de papá" }));
      emit({ type: "loaded", collection: col({ duplicados: SIN_DUP, origenes: ["Viaje a la playa 2026", "Rock de papá"],
        note: "Se han añadido 9 canciones." }) });
      await sleep(80);
      document.querySelector('[data-orden="intercalar"]').click();
      return;
    }
    if (state === "sin-repetidas") {
      tracks = tracks.filter((_, k) => ![8, 12, 14, 15].includes(k));
      emit({ type: "loaded", collection: col({ duplicados: SIN_DUP }) });
      return;
    }
    document.getElementById("url").value = url;
    emit({ type: "loaded", collection: col() });
    await sleep(80);
    S.decision.set("d14", "todas"); S.desmarcadas.add(17); S.discos = plan([9, 16, 17]); render();
    if (state === "lista") return;
    if (state === "viaje") { document.getElementById("viaje").open = true; document.getElementById("viaje-t").value = "1 h 30";
      document.getElementById("viaje-ir").click(); return; }
    if (state === "rellenar") { await sleep(50); document.getElementById("rell-buscar").click(); return; }
    S.pestaña = "discos"; render();
    if (state === "elegir") return;
    if (state === "mover") { const d = document.getElementById("d-mover"); d.open = true; d.scrollIntoView(); return; }
    const ex = [9, 16, 17];
    if (state === "preparando" || state === "esperando") {
      await window.prepare(); S.t0 = Date.now() - 70000;
      const items = plan(ex).flatMap((d) => d.items);
      items.slice(0, 12).forEach((i) => emit({ type: "track", index: i, status: "Lista" }));
      emit({ type: "track", index: 4, status: "Esperando", text: "YouTube está frenando las descargas (error 429)." });
      emit({ type: "wait", seconds: 80, motivo: "rate" });
      emit({ type: "track", index: items[12], status: "Convirtiendo" }); emit({ type: "track", index: items[13], status: "Descargando" });
      emit({ type: "track", index: items[14], status: "Buscando" });
      emit({ type: "progress", done: 11, total: items.length });
      if (state === "esperando") {
        emit({ type: "wait", seconds: 80, motivo: "bot", text: "YouTube ha frenado las descargas; se reanudan solas." });
        emit({ type: "notice", text: "No se puede leer la sesión de Opera GX mientras está abierto. Cierra Opera GX del todo y vuelve a probar, o usa Firefox. Mientras tanto se descarga sin tu sesión." });
      }
      return;
    }
    if (state === "nada") {
      emit({ type: "job_done", cancelled: false, folder: "", discs: [],
        failed: plan(ex).flatMap((d) => d.items).map((index) => ({ index, reason: "YouTube bloqueó la descarga (error 403).", blocked: true })) });
      return;
    }
    // grabar, grabando, sin-grabadora, hecho, escuchar, versiones. Falla la última canción del plan: así el
    // resultado es el mismo reparto que se vio al elegir (core reparte solo las preparadas) con una canción menos
    const plano = plan(ex), FALLA = plano[plano.length - 1].items.slice(-1)[0];
    const discs = plan([...ex, FALLA]);
    // Qué vídeo se usa para cada canción: dos dudosas («Revisa esta»)
    discs.flatMap((d) => d.items).forEach((i) => {
      const t = tracks[i - 1], larga = i === 2, dudosa = i === 11;
      emit({ type: "match", index: i, video_id: `v${i}`, title: t.title, artists: [t.artist], duration: t.seconds + (larga ? 70 : 0),
        final: t.seconds - (i % 3), score: dudosa ? 0.62 : 0.95, manual: false,
        aviso: larga ? "Este vídeo dura 1:10 más que la canción: puede tener intro o final de videoclip." : "", revisar: larga || dudosa });
    });
    emit({ type: "job_done", cancelled: false, folder: "", discs, failed: [{ index: FALLA, reason: "YouTube bloqueó la descarga (error 403)." }] });
    await sleep(80);
    if (state === "escuchar" || state === "versiones") {
      const caja = document.getElementById("oir-caja"); caja.open = true; caja.scrollIntoView();
      if (state === "versiones") { await window.otraVersion(2); }
      return;
    }
    S.burned.add(1); render();
    if (state === "hecho") { await sleep(80); emit({ type: "burn_done", disc: 2, more: false }); }
    if (state === "grabando") { S.busy = S.burning = true; S.burnDisc = 2; S.burnT0 = Date.now() - 190000; render(); const m = discs[1].items.length;
      emit({ type: "burn_progress", disc: 2, text: `Grabando la pista ${Math.max(1, Math.round(m * 0.62))} de ${m}…`, frac: 0.62 }); }
  };
})();
