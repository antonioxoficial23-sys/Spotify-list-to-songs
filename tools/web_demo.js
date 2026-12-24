// Simula el puente de Python para ver la interfaz en un navegador (tools/captura_web.js, tools/grabar_demo.js).
// Estados: vacia, primera-vez (sin CD grabados), cargando, error, lista, sin-repetidas, cd-leido, ajustes,
//          elegir, preparando (con YouTube pidiendo esperar), grabar, grabando, sin-grabadora, hecho (todos grabados),
//          nada (no se preparó ninguna canción), pelicula,
//          caratula (álbum cargado), caratula-vacia (búsqueda a mano), caratula-error,
//          esperando (preparando con YouTube frenando: cuenta atrás y aviso de la sesión del navegador)
// Extras (extras.js): logro (aviso con confeti), logros (vitrina), año (resumen; &carta=N), año-vacio,
//          cerrar (cerrar mientras graba), luego (diálogo «Preparar más tarde»), programado
// Con window.COV_IMGS = {fronts:[...], backs:[...]} (data URLs) se ven carátulas reales en vez de muestras.
(() => {
  const params = new URLSearchParams(location.search);
  const pedido = params.get("estado") || "vacia";
  const EXTRA = { logro: "hecho", logros: "vacia", "año": "vacia", "año-vacio": "primera-vez", cerrar: "grabando", luego: "elegir", programado: "elegir" };
  const state = EXTRA[pedido] || pedido;
  // Lo que la página pide a los extras queda apuntado aquí (tools/probar_ui.js)
  const ex = window.__ex = { guardado: null, ajustes: { sonidos: true, logros: true, bandeja: true }, titulos: [], segundoPlano: 0, cerrar: 0, programa: { activo: false } };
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
  const plan = (ex) => {
    const discs = []; let cur = null, used = 0;
    tracks.forEach((t, k) => {
      const i = k + 1; if (ex.includes(i)) return;
      const cost = t.seconds + (cur && cur.items.length ? 2 : 0);
      const capOk = mode === "audio" ? used + cost <= 4770 : used + t.seconds * 40000 <= 716800000;
      if (!cur || !capOk) { cur = { number: discs.length + 1, items: [], seconds: 0, size: 0 }; discs.push(cur); used = 0; }
      cur.items.push(i); cur.seconds += t.seconds; cur.size += t.seconds * 40000; used += mode === "audio" ? t.seconds + 2 : t.seconds * 40000;
    });
    return discs;
  };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let emitir = () => {}, demoCol = null;
  const muestra = (w, h, color, texto) => {
    const c = document.createElement("canvas"); c.width = w; c.height = h;
    const g = c.getContext("2d"); g.fillStyle = color; g.fillRect(0, 0, w, h);
    g.fillStyle = "#fff"; g.font = "bold 28px sans-serif"; g.textAlign = "center"; g.fillText(texto, w / 2, h / 2);
    return c.toDataURL("image/jpeg");
  };
  const coverReady = () => {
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
    init: async () => ({ version: "demo", canBurn: true, browsers: [{ value: "firefox", name: "Firefox" }, { value: "operagx", name: "Opera GX" }], settings: { mode, normalize: true, outputDir: "C:\\Users\\Antonio\\Music\\ListaCD", clientId: "", hasSecret: false, cookies: "", workers: 4, burnSpeed: 0, coverWeb: true } }),
    poll: async () => [], plan: async (ex) => plan(ex), set_options: async (m) => { mode = m; return true; },
    load: async () => (state === "error" ? { ok: false, error: "Esa lista es privada o ya no existe. En Spotify, ábrela y comprueba que es pública (⋯, Hacer pública)." } : { ok: true }),
    history_list: async () => (state === "primera-vez" ? [] : [
      { id: 4, name: "Verano 2024", fecha: new Date(Date.now() - 2 * 864e5).toISOString(), mode: "audio", tracks: 17, seconds: 4690 },
      { id: 3, name: "Verano 2024 (Disco 2)", fecha: new Date(Date.now() - 2 * 864e5).toISOString(), mode: "audio", tracks: 6, seconds: 1420 },
      { id: 2, name: "Clásicos del rock para el coche de papá", fecha: "2026-11-02T18:20:00", mode: "mp3", tracks: 84, seconds: 20100 },
      { id: 1, name: "Boda de Lucía y Marcos", fecha: "2026-09-14T11:05:00", mode: "audio", tracks: 18, seconds: 4510 }]),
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
    cover_google: async () => {},
    cover_pdf: async () => ({ ok: true, path: "C:\\Users\\Antonio\\Music\\ListaCD\\A Night at the Opera\\Carátulas\\Carátula.pdf",
      message: "Guardado en C:\\Users\\Antonio\\Music\\ListaCD\\A Night at the Opera\\Carátulas\\Carátula.pdf. Al imprimir, elige «Tamaño real» o «100 %» (no «Ajustar a la página»)." }),
    paste: async () => "", open_url: async () => {}, open_folder: async () => {}, choose_folder: async () => null,
    // extras (listacd/extras_api.py)
    extras_info: async () => ({ ajustes: { ...ex.ajustes }, bandeja: true, años: state === "primera-vez" ? [] : [RESUMEN.año, RESUMEN.año - 1],
      logros: { hechos: LOGROS.filter((l) => l.desbloqueado).length, total: 20 }, programa: ex.programa }),
    extras_guardar: async (d) => { Object.assign(ex.ajustes, d); return { ajustes: { ...ex.ajustes }, bandeja: true, años: [RESUMEN.año], logros: { hechos: 5, total: 20 }, programa: ex.programa }; },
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
  window.EXTRAS_DEMO = async (emit, S) => {  // lo propio de cada estado de los extras, sobre su estado base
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
  const pulsar = (sel) => document.querySelector(sel).click();
  window.LISTACD_DEMO = async (emit, S, render) => {
    emitir = emit;
    if (EXTRA[pedido]) setTimeout(() => window.EXTRAS_DEMO(emit, S), 380);
    const url = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M";
    if (state === "vacia") return;
    if (state.startsWith("caratula")) {
      if (state !== "caratula-vacia") {
        tracks = tracks.slice(0, 12);
        demoCol = col({ name: window.COV_IMGS ? "El Madrileño" : "A Night at the Opera", owner: window.COV_IMGS ? "C. Tangana" : "Queen", kind: "album", duplicados: SIN_DUP });
        emit({ type: "loaded", collection: demoCol });
        await sleep(80);
      }
      pulsar("#tab-caratula");
      return;
    }
    if (state === "ajustes") { setTimeout(() => pulsar("#open-settings"), 100); return; }
    if (state === "cargando" || state === "error") {
      document.getElementById("url").value = url; pulsar("#load");
      if (state === "cargando") { await sleep(50); emit({ type: "load_progress", done: 37, total: 112 }); }
      return;
    }
    if (state === "cd-leido") {
      tracks = [...tracks.slice(0, 8), ...[10, 11, 12].map((n) => ({ title: `Pista ${n}`, artist: "", seconds: 214 + n, unknown: true }))];
      emit({ type: "loaded", collection: { ...col(), name: "Verano 2024", owner: "", kind: "disc", duplicados: SIN_DUP,
        note: "CD de audio con 11 pistas. Lo grabó ListaCD: las canciones salen de su historial. 3 pistas no se pudieron identificar: no se pueden volver a grabar, pero sí puedes añadir canciones nuevas." } });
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
    S.pestaña = "discos"; render();
    if (state === "elegir") return;
    const ex = [9, 16, 17];
    if (state === "preparando" || state === "esperando") {
      await window.prepare(); S.t0 = Date.now() - 70000;
      const items = plan(ex).flatMap((d) => d.items);
      items.slice(0, 12).forEach((i) => emit({ type: "track", index: i, status: "Lista" }));
      emit({ type: "track", index: 4, status: "Esperando", text: "YouTube está frenando las descargas (error 429)." });
      emit({ type: "wait", seconds: 80 });
      emit({ type: "track", index: items[12], status: "Convirtiendo" }); emit({ type: "track", index: items[13], status: "Descargando" });
      emit({ type: "track", index: items[14], status: "Buscando" });
      emit({ type: "progress", done: 11, total: items.length });
      if (state === "esperando") {
        emit({ type: "wait", seconds: 80, text: "YouTube ha frenado las descargas." });
        emit({ type: "notice", text: "No se puede leer la sesión de Opera GX mientras está abierto. Cierra Opera GX del todo y vuelve a probar, o usa Firefox. Mientras tanto se descarga sin tu sesión." });
      }
      return;
    }
    if (state === "nada") {
      emit({ type: "job_done", cancelled: false, folder: "", discs: [],
        failed: plan(ex).flatMap((d) => d.items).map((index) => ({ index, reason: "YouTube bloqueó la descarga (error 403).", blocked: true })) });
      return;
    }
    // grabar, grabando, sin-grabadora, hecho
    const discs = plan([...ex, 4]);
    emit({ type: "job_done", cancelled: false, folder: "", discs, failed: [{ index: 4, reason: "YouTube bloqueó la descarga (error 403)." }] });
    await sleep(80);
    S.burned.add(1); render();
    if (state === "hecho") { await sleep(80); emit({ type: "burn_done", disc: 2, more: false }); }
    if (state === "grabando") { S.busy = S.burning = true; S.burnDisc = 2; S.burnT0 = Date.now() - 190000; render(); emit({ type: "burn_progress", disc: 2, text: "Grabando la pista 4 de 6…", frac: 0.62 }); }
  };
})();
