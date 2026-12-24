// Pruebas de comportamiento de la interfaz web con el puente simulado (tools/web_demo.js).
// Uso: node tools/probar_ui.js   → imprime OK/FALLO por caso y sale con código 1 si algo falla.
const { chromium } = require("playwright");
const path = require("path");
const { pathToFileURL } = require("url");

const root = path.resolve(__dirname, "..");
const casos = [];
const caso = (nombre, estado, fn) => casos.push({ nombre, estado, fn });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// Espera a que la demo llegue a su estado final (en vez de mirar en un instante fijo)
const esperarA = (p, fn, ms = 3000) => p.waitForFunction(fn, null, { timeout: ms });

caso("Recuperar una repetida sobrevive a «Añadir otra lista»", "lista", async (p) => {
  await p.evaluate(() => { document.getElementById("rep").open = true; });
  await p.click('[data-recuperar="9"]'); await sleep(100);
  await p.evaluate(() => { S.cargando = "add"; onEvent({ type: "loaded", collection: { ...S.col } }); });
  await sleep(100);
  return p.evaluate(() => !S.quitadas.has(9) && !excluidas().includes(9));
});
caso("Dos versiones del mismo artista tienen opciones distintas", "lista", async (p) => {
  await p.evaluate(() => { S.col.tracks[12].artist = "Camela"; render(); });
  await sleep(100);
  const ops = await p.$$eval("#duda .op", (ls) => ls.map((l) => l.textContent.trim()));
  return new Set(ops).size === ops.length && ops.length === 3;
});
caso("El pie no promete grabar una versión desmarcada", "lista", async (p) => {
  await p.click('#filas input[data-i="13"]'); await sleep(150);
  const pie = await p.textContent("#pie-l");
  return !/se grabarán las dos/.test(pie);
});
caso("Las flechas en una duda no pierden el foco", "lista", async (p) => {
  await p.focus('#duda input[value="todas"]');
  await p.keyboard.press("ArrowDown"); await sleep(150);
  return p.evaluate(() => !!document.activeElement.closest("#sec-dudas"));
});
caso("Mientras carga otra lista no se puede ir a Discos ni preparar", "lista", async (p) => {
  await p.evaluate(() => { S.cargando = "load"; render(); });
  return p.evaluate(() => document.getElementById("tab-discos").disabled && document.getElementById("prepare").disabled);
});

caso("Carátula: con un álbum cargado se rellena y busca sola", "caratula", async (p) => {
  await sleep(500);
  return p.evaluate(() => document.getElementById("cov-artist").value === "Queen" && S.cov.estado === "lista"
    && !document.getElementById("cov-pdf").disabled && document.getElementById("cov-avisos").children.length === 1);
});
caso("Carátula: la delantera se elige solo en la galería (sin carrusel doble), con flechas y sin perder el foco", "caratula", async (p) => {
  await sleep(500);
  const sinCarrusel = await p.evaluate(() => !document.querySelector("#cov-front .flechas").checkVisibility({ visibilityProperty: true }));
  await p.focus('#cov-estilos [data-fi="0"]'); await p.keyboard.press("ArrowRight"); await sleep(100);
  return sinCarrusel && (await p.evaluate(() => S.cov.fi === 1 && document.getElementById("cov-front-n").textContent.startsWith("2 de 2")
    && document.activeElement.dataset.fi === "1" && /borrosa/.test(document.getElementById("cov-front-src").textContent)));
});
caso("Carátula: sin lista no busca vacío y deja buscar a mano", "caratula-vacia", async (p) => {
  await sleep(200);
  const vacia = await p.evaluate(() => document.getElementById("v-caratula").dataset.estado === "vacia" && document.getElementById("cov-pdf").disabled);
  await p.click("#cov-search"); await sleep(100);
  const sigue = await p.evaluate(() => S.cov.estado === "vacia" && document.activeElement.id === "cov-artist");
  await p.fill("#cov-artist", "C. Tangana"); await p.fill("#cov-title", "El Madrileño"); await p.click("#cov-search");
  await sleep(500);
  return vacia && sigue && (await p.evaluate(() => S.cov.estado === "lista"));
});
caso("Carátula: un fallo de red se ve y se puede reintentar", "caratula-error", async (p) => {
  await sleep(500);
  return p.evaluate(() => document.getElementById("v-caratula").dataset.estado === "error"
    && !document.getElementById("cov-retry").hidden && document.getElementById("cov-pdf").disabled);
});
caso("Carátula: «Leer un CD» (arriba) se queda en la pestaña y busca la carátula del disco", "caratula-vacia", async (p) => {
  await sleep(200);
  await p.click("#read-disc"); await sleep(100);
  const leyendo = await p.evaluate(() => document.getElementById("read-disc").textContent === "Leyendo el CD…");
  await p.evaluate(() => { S.api.plan = async () => [{ number: 1, items: [1], seconds: 223, size: 0 }]; });  // el reparto simulado no conoce este CD
  await p.evaluate(() => onEvent({ type: "loaded", collection: { name: "CD leído 12-12-2026 18.00", owner: "", kind: "disc",
    album: "A Night at the Opera", albumArtist: "Queen", cover: "", warning: "", note: "", duplicados: { quitadas: [], dudas: [] },
    tracks: [{ title: "Death on Two Legs", artist: "Queen", seconds: 223, unknown: false }] } }));
  await sleep(600);
  return leyendo && (await p.evaluate(() => S.pestaña === "caratula" && S.cov.estado === "lista"
    && document.getElementById("cov-title").value === "A Night at the Opera" && document.getElementById("cov-artist").value === "Queen"));
});
caso("Carátula: elegir un archivo lo pone como primera trasera", "caratula", async (p) => {
  await sleep(500);
  const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
  await p.setInputFiles("#cov-back-file", { name: "trasera.png", mimeType: "image/png", buffer: png });
  await sleep(300);
  return p.evaluate(() => S.cov.bi === 0 && S.cov.backs[0].label === "Tu imagen"
    && document.getElementById("cov-back-n").textContent.startsWith("1 de 2: Tu imagen") && S.cov.fi === 0);
});
caso("Carátula: «Pegar imagen» sin nada copiado explica qué hacer", "caratula", async (p) => {
  await sleep(500);
  await p.click('[data-pegar="back"]'); await sleep(200);
  return p.evaluate(() => document.getElementById("dlg-msg").open && /copiada/.test(document.getElementById("m-text").textContent));
});
caso("Si YouTube frena las descargas, se ve el motivo y se ofrece la sesión del navegador", "grabar", async (p) => {
  await sleep(300);
  const motivo = "YouTube pide verificar que no eres un robot.";
  await p.evaluate((m) => onEvent({ type: "job_done", cancelled: false, folder: "", discs: S.discos,
    failed: [2, 3, 4].map((index) => ({ index, reason: m, blocked: true })) }), motivo);
  await sleep(150);
  const ok = await p.evaluate(() => !document.getElementById("sesion").hidden && /Todas: YouTube pide/.test(document.getElementById("faltan").textContent)
    && document.getElementById("nav").options.length === 2);
  let pidio = null;
  await p.evaluate(() => { window.__start = S.api.start; S.api.start = async () => { window.__reint = true; return true; }; });
  await p.selectOption("#nav", "operagx"); await p.click("#usar-nav"); await sleep(150);
  pidio = await p.evaluate(() => window.__reint === true && S.cookies === "operagx");
  return ok && pidio;
});
caso("Si YouTube frena, se ve la cuenta atrás y se quita al reanudar", "preparando", async (p) => {
  await sleep(200);
  await p.evaluate(() => onEvent({ type: "wait", seconds: 80, text: "YouTube ha frenado las descargas." }));
  await sleep(100);
  const visible = await p.evaluate(() => !document.getElementById("espera").hidden
    && /Esperando a YouTube \((1:20|1:19)\)/.test(document.getElementById("espera-t").textContent)
    && /no hace falta que hagas nada/.test(document.getElementById("espera-t").textContent)
    && !document.getElementById("espera-yt"));  // una sola cuenta atrás
  await sleep(1100);
  const baja = await p.evaluate(() => /\((1:19|1:18)\)/.test(document.getElementById("espera-t").textContent));
  await p.evaluate(() => onEvent({ type: "wait", seconds: 0 }));
  await sleep(100);
  return visible && baja && (await p.evaluate(() => document.getElementById("espera").hidden));
});
caso("Un aviso de la sesión del navegador se ve mientras prepara", "esperando", async (p) => {
  await sleep(200);
  return p.evaluate(() => !document.getElementById("aviso-prep").hidden && /Cierra Opera GX/.test(document.getElementById("aviso-prep").textContent)
    && !document.getElementById("espera").hidden && document.getElementById("aviso-prep").offsetParent !== null);
});
caso("«Usar un archivo mío…» en una canción que falta", "grabar", async (p) => {
  await esperarA(p, () => S.prepared && S.failed.length === 1);
  const i = await p.evaluate(() => S.failed[0]);
  const hay = await p.isVisible(`#propios [data-propio="${i}"]`);
  await p.click(`#propios [data-propio="${i}"]`); await sleep(150);
  return hay && p.evaluate((i) => S.propios[i] === "Mi copia.mp3" && /usará «Mi copia\.mp3»/.test(document.getElementById("propios").textContent)
    && document.querySelector(`#propios [data-propio="${i}"]`).textContent === "Cambiar archivo…", i);
});
caso("«Usar un archivo mío…» también si no se preparó ninguna canción", "nada", async (p) => {
  await sleep(300);
  // con más de 5 canciones la lista está plegada: se abre con un clic
  const plegada = await p.evaluate(() => !document.getElementById("propios-det").open);
  await p.click("#propios-sum"); await sleep(100);
  const hay = plegada && await p.isVisible('#propios [data-propio="4"]');
  await p.click('#propios [data-propio="4"]'); await sleep(150);
  return hay && p.evaluate(() => S.propios[4] === "Mi copia.mp3" && document.getElementById("propios").offsetParent !== null);
});
caso("Los archivos propios no se ven en la pantalla de éxito", "hecho", async (p) => {
  await sleep(400);
  return p.evaluate(() => S.failed.length > 0 && !document.getElementById("propios-caja").offsetParent);
});
caso("Ajustes: «Buscar carátulas en internet» se guarda", "ajustes", async (p) => {
  await sleep(300);
  await p.evaluate(() => { window.__aj = null; const g = S.api.save_settings; S.api.save_settings = async (d) => { window.__aj = d; return g(d); }; });
  await p.click("#aj-t-caratula");
  const marcada = await p.isChecked("#s-cover-web");
  await p.click("#s-cover-web"); await p.click('#dlg-settings button[value="save"]'); await sleep(150);
  return marcada && p.evaluate(() => window.__aj && window.__aj.coverWeb === false);
});
caso("Comprobar la sesión dice qué hacer si el navegador está abierto", "ajustes", async (p) => {
  await sleep(300);
  await p.evaluate(() => { window.SESION_ABIERTA = true; });
  await p.selectOption("#s-cookies", "operagx"); await p.click("#s-cookies-check"); await sleep(150);
  const mal = await p.evaluate(() => /Cierra Opera GX/.test(document.getElementById("s-cookies-r").textContent)
    && document.getElementById("s-cookies-r").classList.contains("mal"));
  await p.selectOption("#s-cookies", "firefox"); await p.click("#s-cookies-check"); await sleep(150);
  return mal && p.evaluate(() => /funciona/.test(document.getElementById("s-cookies-r").textContent));
});
caso("Si la sesión elegida no se puede leer, se explica y no se reintenta", "grabar", async (p) => {
  await sleep(300);
  await p.evaluate(() => onEvent({ type: "job_done", cancelled: false, folder: "", discs: S.discos,
    failed: [2, 3].map((index) => ({ index, reason: "YouTube pide verificar que no eres un robot.", blocked: true })) }));
  await sleep(150);
  await p.evaluate(() => { window.SESION_ABIERTA = true; window.__reint = false; S.api.start = async () => { window.__reint = true; return true; }; });
  await p.selectOption("#nav", "operagx"); await p.click("#usar-nav"); await sleep(150);
  return p.evaluate(() => !window.__reint && document.getElementById("dlg-msg").open && /Cierra Opera GX/.test(document.getElementById("m-text").textContent));
});
caso("Carátula: tras volver a preparar se busca otra vez con las canciones del CD nuevo", "grabar", async (p) => {
  await sleep(300);
  await p.evaluate(() => { window.__cov = []; S.api.cover_search = async (...a) => { window.__cov.push(a); return { ok: true }; }; });
  await p.evaluate(() => { S.cov.estado = "vacia"; return entrarCaratula(); }); await sleep(150);
  await p.evaluate(() => { S.cov.estado = "lista"; onEvent({ type: "job_done", cancelled: false, folder: "", discs: S.discos, failed: [], prep: 7 }); });
  await p.evaluate(() => entrarCaratula()); await sleep(150);
  await p.evaluate(() => entrarCaratula()); await sleep(150);  // sin cambios: no repite
  return p.evaluate(() => window.__cov.length === 2 && Array.isArray(window.__cov[0][3]) && S.prepN === 7);
});
caso("Las flechas del teclado recorren las tres pestañas", "lista", async (p) => {
  await p.focus("#tab-lista"); await p.keyboard.press("ArrowLeft"); await sleep(150);
  const a = await p.evaluate(() => S.pestaña);
  await p.keyboard.press("ArrowRight"); await sleep(150);
  return a === "caratula" && (await p.evaluate(() => S.pestaña)) === "lista";
});

const COPIADAS = "https://open.spotify.com/track/4u7EnebtmKWzUH433cf5Qv?si=a\nhttps://open.spotify.com/track/7tFiyTwD0nx5a1eklYtX2J?si=b\n";
const espiarCarga = (p) => p.evaluate((txt) => {
  window.__cargas = [];
  S.api.paste = async () => txt;
  S.api.load = async (u, append) => { window.__cargas.push([u, append]); return { ok: true }; };
}, COPIADAS);
caso("«Pegar» con canciones copiadas carga sin lista previa", "vacia", async (p) => {
  await espiarCarga(p); await p.click("#paste"); await sleep(200);
  return p.evaluate(() => window.__cargas.length === 1 && /4u7EnebtmKWzUH433cf5Qv[\s\S]*7tFiyTwD0nx5a1eklYtX2J/.test(window.__cargas[0][0]));
});
caso("«Pegar» con una lista ya cargada ofrece añadir las canciones", "lista", async (p) => {
  await espiarCarga(p); await p.click("#paste"); await sleep(200);
  await p.click("#m-ok"); await sleep(200);
  return p.evaluate(() => window.__cargas.length === 1 && window.__cargas[0][1] === true);
});
caso("Ctrl+V de canciones en el campo las carga", "vacia", async (p) => {
  await espiarCarga(p);
  await p.evaluate((txt) => {
    const dt = new DataTransfer(); dt.setData("text/plain", txt);
    document.getElementById("url").dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
  }, COPIADAS);
  await sleep(200);
  return p.evaluate(() => window.__cargas.length === 1 && window.__cargas[0][1] === false);
});
caso("«Empezar una nueva» no vuelve a preguntar", "lista", async (p) => {
  await espiarCarga(p); await p.click("#paste"); await sleep(200);
  await p.click("#m-cancel"); await sleep(200);
  return p.evaluate(() => window.__cargas.length === 1 && window.__cargas[0][1] === false && !document.getElementById("dlg-msg").open);
});
caso("La velocidad elegida se usa al grabar y el CD se comprueba solo", "grabar", async (p) => {
  await p.evaluate(() => { window.__vel = []; S.api.burn = async (...a) => { window.__vel.push(a[4]); return true; }; });
  await sleep(200);
  const estado = await p.textContent("#disco-estado");
  await p.selectOption("#velocidad", "1200"); await sleep(100);
  await p.click("#discos [data-grabar='2']"); await sleep(200);
  const txt = await p.textContent("#m-text");
  await p.click("#m-ok"); await sleep(200);
  const vel = await p.evaluate(() => window.__vel[0]);
  return /Se puede grabar/.test(estado) && /16x/.test(txt) && vel === 1200;
});
caso("En «Grabar» un solo control cambia el tipo, y pregunta antes de descartar lo grabado", "grabar", async (p) => {
  await esperarA(p, () => S.prepared && S.burned.has(1));
  const unico = await p.evaluate(() => !document.getElementById("otro-tipo") && !document.querySelector(".paso.volver")
    && !document.getElementById("cambiar").hidden);
  await p.click("#cambiar"); await sleep(150);
  const pregunta = await p.evaluate(() => document.getElementById("dlg-msg").open && /CD grabado/.test(document.getElementById("m-text").textContent));
  await p.click("#m-cancel"); await sleep(150);
  const sigue = await p.evaluate(() => S.prepared && S.burned.has(1));
  await p.click("#cambiar"); await sleep(150); await p.click("#m-ok"); await sleep(150);
  return unico && pregunta && sigue && (await p.evaluate(() => document.getElementById("v-discos").dataset.estado === "elegir" && !S.burned.size));
});
caso("«Reintentar» con el CD 1 grabado lo conserva y explica dónde van las recuperadas", "grabar", async (p) => {
  await esperarA(p, () => S.prepared && S.burned.has(1));
  const explica = await p.evaluate(() => /CD 1 ya está grabado y no se tocará/.test(document.getElementById("faltan").textContent));
  await p.evaluate(() => { window.__st = null; S.api.start = async (ex, orden, fijas, b) => { window.__st = b; return true; }; });
  await p.click("#reintentar"); await sleep(150);
  const prep = await p.evaluate(() => JSON.stringify(window.__st) === "[1]" && S.burned.has(1)
    && S.discos[0].items.every((i) => S.status[i] === "Lista") && S.total === S.discos[1].items.length + 1);
  await p.evaluate(() => onEvent({ type: "job_done", cancelled: false, folder: "", failed: [],
    discs: [{ ...S.discos[0], burned: true }, { number: 2, items: [...S.discos[1].items, S.failed[0] || 25], seconds: 1500, size: 0, burned: false }],
    aviso: "El CD 1 ya está grabado y no se ha tocado. Las canciones recuperadas van en el CD 2." }));
  await sleep(150);
  return explica && prep && (await p.evaluate(() => S.burned.has(1) && !S.burned.has(2)
    && /recuperadas van en el CD 2/.test(document.getElementById("aviso-grab").textContent) && !document.getElementById("aviso-grab").hidden
    && document.getElementById("grabar-sig").textContent === "Grabar CD 2"));
});
caso("La espera dice un único motivo coherente (robot) y el segundo intento tiene cuenta atrás", "preparando", async (p) => {
  await sleep(200);
  await p.evaluate(() => onEvent({ type: "wait", seconds: 120, motivo: "bot", text: "x" }));
  await sleep(100);
  const t1 = await p.textContent("#espera-t");
  await p.evaluate(() => onEvent({ type: "wait", seconds: 20, motivo: "retry" }));
  await sleep(100);
  const t2 = await p.textContent("#espera-t");
  const q = await p.textContent("#prog-q");
  return /no eres un robot/.test(t1) && !/muy seguidas|Reintentar/.test(t1) && /dentro de 0:(20|19)/.test(t2) && /Quedan unos/.test(q);
});
caso("Aviso de la sesión: «Comprobar otra vez» lo quita si ya se puede leer", "esperando", async (p) => {
  await sleep(200);
  await p.evaluate(() => { S.cookies = "firefox"; renderEspera(); });
  await p.click("#aviso-prep-b"); await sleep(200);
  return p.evaluate(() => document.getElementById("aviso-prep").hidden && document.getElementById("dlg-msg").open);
});
caso("Al grabar, «pista n de m» casa con las canciones del disco", "grabando", async (p) => {
  await esperarA(p, () => S.burning && S.burnText);
  return p.evaluate(() => { const m = /de (\d+)/.exec(S.burnText); return m && +m[1] === S.discos.find((d) => d.number === S.burnDisc).items.length; });
});

// ---------------------------------------------------------------- ronda 2 (diseño)
const visible = (p, sel) => p.evaluate((s) => { const e = document.querySelector(s); return !!e && e.getClientRects().length > 0; }, sel);
caso("CD leído: la ayuda del estado vacío no tapa la lista", "cd-leido", async (p) => {
  await sleep(200);
  return !(await visible(p, "#l-vacia")) && (await visible(p, "#filas tr"));
});
caso("Sin grabadora: el pie dice qué hacer y el botón dice «Sin grabadora»", "sin-grabadora", async (p) => {
  await sleep(300);
  return p.evaluate(() => /Sin grabadora/.test(document.getElementById("pie-grab").textContent)
    && /Buscar de nuevo/.test(document.getElementById("pie-grab").textContent)
    && document.getElementById("grabar-sig").disabled && document.getElementById("grabar-sig").textContent === "Sin grabadora"
    && !/mete un CD-R/.test(document.getElementById("pie-grab").textContent));
});
caso("Si no se prepara ninguna canción no dice «todos grabados» y deja reintentar", "nada", async (p) => {
  await sleep(300);
  const ok = await p.evaluate(() => document.getElementById("v-discos").dataset.estado === "nada"
    && !/todos los CD están grabados|listos para el coche/i.test(document.body.innerText)
    && /ninguna canción/.test(document.getElementById("h-nada").textContent));
  await p.evaluate(() => { window.__reint = 0; S.api.start = async () => { window.__reint++; return true; }; });
  // la acción principal está en el pie, como en los demás pasos
  const pie = await p.evaluate(() => document.getElementById("reintentar-pie").offsetParent !== null
    && document.getElementById("reintentar-pie").classList.contains("primario") && document.getElementById("reintentar").hidden);
  await p.click("#reintentar-pie"); await sleep(150);
  return ok && pie && (await p.evaluate(() => window.__reint === 1 && document.getElementById("v-discos").dataset.estado === "preparando"));
});
caso("YouTube pide esperar: cuenta atrás y «Esperando a YouTube» en vez de «Falló»", "preparando", async (p) => {
  await sleep(200);
  const t1 = await p.textContent("#espera-t");
  const fila = await p.evaluate(() => [...document.querySelectorAll("#canc li")].find((li) => /Billie Jean/.test(li.textContent)).textContent);
  await sleep(1300);
  const t2 = await p.textContent("#espera-t");
  await p.evaluate(() => onEvent({ type: "wait", seconds: 0 })); await sleep(100);
  const fin = await p.evaluate(() => document.getElementById("espera").hidden);
  return /Esperando a YouTube \(1:[12]\d\)/.test(t1) && t1 !== t2 && /Esperando a YouTube/.test(fila) && !/Falló|error 429/.test(fila) && fin;
});
caso("Al grabar: barra con valor accesible y hora de fin; el título de la ventana lleva el %", "grabando", async (p) => {
  await sleep(300);
  return p.evaluate(() => document.getElementById("grab-barra").getAttribute("aria-valuenow") === "62"
    && /Termina hacia las \d{1,2}:\d{2}/.test(document.getElementById("grab-fin").textContent)
    && /^62 %/.test(document.title) && document.querySelector("#grab-cdr.vivo") !== null);
});
caso("Al terminar todos los CD: pantalla de éxito con «Imprimir la carátula»", "hecho", async (p) => {
  await sleep(400);
  const ok = await p.evaluate(() => document.getElementById("v-discos").dataset.estado === "hecho"
    && /Tus 2 CD están listos para el coche/.test(document.getElementById("h-hecho").textContent)
    && !document.getElementById("dlg-msg").open);
  await p.click("#exito-caratula"); await sleep(400);
  return ok && (await p.evaluate(() => S.pestaña === "caratula"));
});
caso("«Grabar CD n» del pie graba el siguiente disco", "grabar", async (p) => {
  await sleep(300);
  await p.evaluate(() => { window.__b = []; S.api.burn = async (n) => { window.__b.push(n); return true; }; });
  const txt = await p.textContent("#grabar-sig");
  await p.click("#grabar-sig"); await sleep(150); await p.click("#m-ok"); await sleep(150);
  return txt === "Grabar CD 2" && (await p.evaluate(() => window.__b[0] === 2 && S.burning));
});
caso("Los códigos de error no se ven; el detalle está plegado", "grabar", async (p) => {
  await sleep(300);
  return p.evaluate(() => !/403/.test(document.getElementById("faltan").textContent)
    && /no deja descargar/.test(document.getElementById("faltan").textContent)
    && !document.getElementById("faltan-det").hidden && !document.getElementById("faltan-det").open
    && /403/.test(document.getElementById("faltan-det").textContent));
});
caso("«Tus últimos CD»: los discos de un trabajo van juntos, con copias, y «Abrir» carga el trabajo", "vacia", async (p) => {
  await sleep(200);
  const n = await p.$$eval("#hist li", (l) => l.length);
  const txt = await p.textContent("#hist li");
  await p.click('#hist [data-hist="a1b2c3d4e5f6"]');
  await esperarA(p, () => S.col && S.col.name === "Verano 2024");
  return n === 3 && /2 CD de audio, 25 canciones/.test(txt) && /Grabado 2 veces/.test(txt)
    && (await p.evaluate(() => S.col.tracks.length === 25 && document.getElementById("v-lista").dataset.estado === "lista"));
});
caso("Sin CD grabados, «Tus últimos CD» explica para qué sirve (y se queda así)", "primera-vez", async (p) => {
  await sleep(1500);  // el estado final, no un instante del principio
  return p.evaluate(() => !S.col && S.pestaña === "lista" && !document.querySelector("#hist li")
    && /Aquí aparecerán/.test(document.getElementById("hist-ayuda").textContent));
});
caso("Ctrl+V en cualquier sitio de la pestaña vacía carga el enlace", "vacia", async (p) => {
  await espiarCarga(p);
  await p.evaluate((txt) => {
    const dt = new DataTransfer(); dt.setData("text/plain", txt);
    document.body.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
  }, COPIADAS);
  await sleep(200);
  return p.evaluate(() => window.__cargas.length === 1);
});
caso("Ctrl+P en «3. Carátula» la imprime", "caratula", async (p) => {
  await sleep(500);
  await p.evaluate(() => { window.__pdf = 0; S.api.cover_pdf = async () => { window.__pdf++; return { ok: true, message: "Guardado." }; }; });
  await p.keyboard.press("Control+p"); await sleep(200);
  return p.evaluate(() => window.__pdf === 1);
});
caso("Ctrl+2 lleva a Discos (si se puede) y «?» enseña los atajos", "lista", async (p) => {
  await p.keyboard.press("Control+2"); await sleep(150);
  const ok = await p.evaluate(() => S.pestaña === "discos");
  await p.evaluate(() => document.activeElement.blur());
  await p.keyboard.press("Shift+?"); await sleep(150);
  return ok && (await p.evaluate(() => document.getElementById("dlg-atajos").open));
});
caso("La pestaña «2. Discos» desactivada dice por qué", "vacia", async (p) => {
  await sleep(100);
  return p.evaluate(() => document.getElementById("tab-discos").disabled
    && /Carga una lista primero/.test(document.getElementById("tab-discos").title)
    && /carga una lista primero/.test(document.getElementById("tab-discos").textContent));
});
caso("Ajustes: lo técnico está plegado en «Avanzado» y los botones se ven", "ajustes", async (p) => {
  await sleep(500);
  const antes = await p.evaluate(() => !document.getElementById("s-avanzado").open && !document.getElementById("s-id").checkVisibility());
  return antes && (await visible(p, "#s-save")) && (await visible(p, "#s-out"));
});
caso("Mapa de discos: cada tramo dice canción y duración, y «Casi vacío» igual en las dos pestañas", "lista", async (p) => {
  await sleep(200);
  const tit = await p.getAttribute("#cds .pistas i", "title");
  const lista = await p.$$eval("#cds .cd.corto", (l) => l.length);
  await p.evaluate(() => irA("discos")); await sleep(150);
  const discos = await p.$$eval("#d-cds .cd.corto", (l) => l.length);
  return /Bohemian Rhapsody, Queen \(5:54\)/.test(tit) && lista === 1 && discos === 1;
});

// ------------------------------------------------------------ ronda 3: pulido y «Hazme los CD»
caso("Orden: grupo segmentado, el activo con aria-pressed y relleno", "lista", async (p) => {
  await sleep(200);
  const antes = await p.$$eval("#orden-barra [data-orden]:not([hidden])", (b) => b.map((x) => x.getAttribute("aria-pressed")).join());
  await p.click('[data-orden="conducir"]'); await sleep(250);
  return p.evaluate((antes) => {
    const on = [...document.querySelectorAll("#orden-barra [aria-pressed=true]")].map((b) => b.dataset.orden);
    const fondo = getComputedStyle(document.querySelector('[data-orden="conducir"]')).backgroundColor;
    const off = getComputedStyle(document.querySelector('[data-orden="mezclar"]')).backgroundColor;
    // el pulsado va relleno de tinta (marca «Mixtape de guantera»): se compara con el token, no con un color fijo
    const t = document.createElement("i"); t.style.background = "var(--texto)"; document.body.append(t);
    const tinta = getComputedStyle(t).backgroundColor; t.remove();
    return antes === "false,false,true" && on.join() === "conducir" && fondo !== off && fondo === tinta;
  }, antes);
});
caso("Orden: mover una canción a mano deja el grupo sin ninguno pulsado", "lista", async (p) => {
  await p.focus('#filas input[data-i="2"]'); await p.keyboard.press("Alt+ArrowDown"); await sleep(250);
  return p.evaluate(() => document.querySelectorAll("#orden-barra [aria-pressed=true]").length === 0);
});
caso("Modo viaje: etiqueta visible junto al título y «Quitar» lo deshace", "viaje", async (p) => {
  await sleep(300);
  const ver = await p.evaluate(() => !document.getElementById("etq-viaje").hidden && document.getElementById("etq-viaje-t").textContent === "Modo viaje: 1 h 30 min"
    && !/·/.test(document.getElementById("etq-viaje").textContent));
  await p.click("#etq-viaje-x"); await sleep(250);
  return ver && (await p.evaluate(() => document.getElementById("etq-viaje").hidden && !LISTAS.viaje && excluidas().length === 3));
});
caso("Último CD casi vacío: una sola sugerencia con «Quitar n min» y «Rellenar»", "viaje", async (p) => {
  await sleep(300);
  const r = await p.evaluate(() => ({ cajas: document.querySelectorAll("#v-lista .panel .aviso").length + (document.getElementById("sec-rellenar").hidden ? 0 : 1),
    t: document.getElementById("rell-t").textContent, q: document.getElementById("rell-quitar").textContent, rq: !document.getElementById("rell-quitar").hidden,
    rb: !document.getElementById("rell-buscar").hidden }));
  await p.click("#rell-quitar"); await sleep(250);
  const tras = await p.evaluate(() => S.discos.length === 1 && document.getElementById("sec-rellenar").hidden
    && /cabe en 1 CD/.test(document.getElementById("orden-nota").textContent));
  return r.cajas === 1 && r.t === "El CD 2 solo lleva 13 min." && r.q === "Quitar 13 min" && r.rq && r.rb && tras;
});
caso("«Casi vacío» igual en las dos pestañas (estilos calculados)", "viaje", async (p) => {
  await sleep(300);
  const mira = (sel) => p.evaluate((sel) => {
    const c = document.querySelector(`${sel} .cd.corto`); if (!c) return null;
    const bar = [...c.querySelectorAll(".pistas i")].map((i) => getComputedStyle(i).backgroundColor);
    const et = getComputedStyle(c.querySelector(".casi"));
    const t = document.createElement("i"); t.style.color = "var(--aviso)"; document.body.append(t);
    const aviso = getComputedStyle(t).color; t.remove();
    return JSON.stringify({ bar, color: et.color, peso: et.fontWeight, aviso });
  }, sel);
  const lista = await mira("#cds");
  await p.evaluate(() => irA("discos")); await sleep(200);
  const discos = await mira("#d-cds");
  return !!lista && lista === discos && JSON.parse(lista).color === JSON.parse(lista).aviso;
});
caso("«Hazme los CD» es la acción principal y se para si hay una duda", "lista", async (p) => {
  await sleep(200);
  const prim = await p.evaluate(() => document.getElementById("hazme").classList.contains("primario") && !document.getElementById("siguiente").classList.contains("primario"));
  await p.evaluate(() => { window.__start = 0; S.api.start = async () => { window.__start++; return true; }; });
  await p.click("#hazme"); await sleep(250);
  return prim && (await p.evaluate(() => window.__start === 0 && S.pestaña === "lista" && document.activeElement.closest("#duda") !== null
    && /Antes de hacerlos/.test(document.getElementById("orden-nota").textContent)));
});
caso("«Hazme los CD»: orden para conducir, volumen igualado, sin CD casi vacío y a preparar", "lista", async (p) => {
  await sleep(200);
  await p.evaluate(() => { window.__start = null; S.normalize = false;
    S.api.start = async (ex, order, fijas) => { window.__start = { order, fijas }; return true; }; });
  await p.click('#duda input[value="todas"]'); await sleep(200);
  await p.click("#hazme"); await sleep(500);
  return p.evaluate(() => !!window.__start && S.pestaña === "discos" && S.busy && S.normalize && LISTAS.ordenActivo === "conducir"
    && !S.discos.some((d) => discoCorto(d)) && Object.keys(window.__start.fijas).length > 0
    && Math.abs(S.discos[0].seconds - S.discos[S.discos.length - 1].seconds) < 8 * 60);
});

caso("Éxito con una canción que falta: dice cuál y deja buscarla otra vez sin tocar los grabados", "hecho", async (p) => {
  await sleep(400);
  await p.evaluate(() => { window.__start = null; S.api.start = async (ex, o, f, burned) => { window.__start = burned; return true; }; });
  const r = await p.evaluate(() => ({ ver: !document.getElementById("exito-falta").hidden, t: document.getElementById("exito-falta-t").textContent,
    pie: document.querySelector('#v-discos .pie[data-paso="hecho"]').offsetParent !== null }));
  await p.click("#exito-reintentar"); await sleep(200);
  return r.ver && /^Falta «.+», que no se pudo preparar\.$/.test(r.t) && r.pie && (await p.evaluate(() => Array.isArray(window.__start) && window.__start.length === 2));
});

caso("Ajustes por secciones: Básico, Sonido, Carátula e IA y Extras, con flechas", "ajustes", async (p) => {
  await sleep(400);
  const nombres = await p.$$eval(".aj-nav [role=tab]", (l) => l.map((t) => t.textContent));
  const basico = await p.evaluate(() => !document.getElementById("aj-basico").hidden && document.getElementById("aj-sonido").hidden
    && document.getElementById("s-out").checkVisibility());
  await p.focus("#aj-t-basico"); await p.keyboard.press("ArrowDown"); await sleep(80);
  const sonido = await p.evaluate(() => document.activeElement.id === "aj-t-sonido" && document.getElementById("s-volumen").checkVisibility());
  await p.keyboard.press("End"); await sleep(80);
  const extras = await p.evaluate(() => document.getElementById("ex-s-sonidos").checkVisibility() && document.getElementById("aj-t-extras").getAttribute("aria-selected") === "true");
  return nombres.join() === "Básico,Sonido,Carátula e IA,Extras" && basico && sonido && extras;
});
caso("«Cambiar el sonido» abre Ajustes en la sección Sonido", "elegir", async (p) => {
  await sleep(300);
  await p.click("#sonido-cambiar"); await sleep(300);
  return p.evaluate(() => document.getElementById("dlg-settings").open && !document.getElementById("aj-sonido").hidden && document.activeElement.id === "s-volumen");
});

caso("Logros: la portada y la vitrina dan la misma cifra, sin número inventado al arrancar", "vacia", async (p) => {
  const t0 = await p.evaluate(() => document.getElementById("ex-hist-logros-t").textContent);
  await sleep(400);
  const t = await p.evaluate(() => document.getElementById("ex-hist-logros-t").textContent);
  await p.click("#ex-hist-logros"); await sleep(300);
  const m = t.match(/(\d+) de (\d+)/);
  const vitrina = await p.evaluate(() => document.querySelector("dialog[open]").textContent);
  return !/de 20\b/.test(t0 + t) && !!m && new RegExp(`${m[1]} de ${m[2]}`).test(vitrina);
});

caso("Entrar en «3. Carátula» desde otro botón no deja caja de foco en la pestaña", "hecho", async (p) => {
  await sleep(400);
  await p.click("#exito-caratula"); await sleep(400);
  return p.evaluate(() => {
    const a = document.activeElement;
    return S.pestaña === "caratula" && a.id !== "tab-caratula" && a.closest("#v-caratula") !== null && getComputedStyle(a).outlineStyle === "none";
  });
});

// ------------------------------------------------------------ listas inteligentes
caso("Portapapeles: ofrece cargar la lista copiada sin cargarla sola", "portapapeles", async (p) => {
  await sleep(200);
  const ofrece = await p.evaluate(() => !document.getElementById("l-porta").hidden && /Verano 2026/.test(document.getElementById("l-porta-t").textContent) && !S.cargando);
  await p.click("#l-porta-si"); await sleep(100);
  return ofrece && (await p.evaluate(() => S.cargando === "load" && document.getElementById("l-porta").hidden));
});
caso("Portapapeles: «Ahora no» no vuelve a preguntar por el mismo enlace", "portapapeles", async (p) => {
  await sleep(200);
  await p.click("#l-porta-no");
  await p.evaluate(() => window.dispatchEvent(new Event("focus"))); await sleep(150);
  return p.evaluate(() => document.getElementById("l-porta").hidden);
});
caso("Reordenar: Alt+↓ baja la canción, el reparto y lo que se prepara siguen ese orden", "lista", async (p) => {
  let pedido = null;
  await p.exposeFunction("apuntar", (o) => { pedido = o; });
  await p.evaluate(() => { const st = S.api.start; S.api.start = async (ex, o, f) => { window.apuntar(o); return st(ex, o, f); }; });
  await p.focus('#filas input[data-i="1"]'); await p.keyboard.press("Alt+ArrowDown"); await sleep(200);
  const filas = await p.$$eval("#filas tr[data-i]", (r) => r.slice(0, 2).map((x) => +x.dataset.i));
  const foco = await p.evaluate(() => document.activeElement.dataset.i === "1" && /puesto 2/.test(document.getElementById("orden-nota").textContent));
  await p.evaluate(() => prepare()); await sleep(100);
  return filas.join() === "2,1" && foco && pedido && pedido[0] === 2 && pedido[1] === 1;
});
caso("Reordenar: arrastrar una fila la cambia de sitio", "lista", async (p) => {
  await p.dragAndDrop("#t5", "#t1", { targetPosition: { x: 50, y: 4 } }); await sleep(200);
  return p.evaluate(() => LISTAS.orden[0] === 5 && document.querySelector("#filas tr[data-i]").dataset.i === "5");
});
caso("«Para conducir» reordena y explica en qué se basa", "lista", async (p) => {
  await p.click('[data-orden="conducir"]'); await sleep(200);
  const nota = await p.textContent("#orden-nota");
  const orig = await p.evaluate(() => LISTAS.orden.join() !== Array.from({ length: S.col.tracks.length }, (_, k) => k + 1).join());
  await p.click('[data-orden="original"]'); await sleep(200);
  return /duración/.test(nota) && orig && (await p.evaluate(() => LISTAS.orden[0] === 1));
});
caso("Varias listas: «Intercalar» y origen de cada canción con color y texto", "mezcla", async (p) => {
  await sleep(300);
  const r = await p.evaluate(() => ({ dos: document.querySelectorAll("#origenes li").length, inter: !document.querySelector('[data-orden="intercalar"]').hidden,
    filas: [...document.querySelectorAll("#filas tr[data-i]")].slice(0, 2).map((x) => x.querySelector(".origen .sr").textContent) }));
  return r.dos === 2 && r.inter && /Viaje/.test(r.filas[0]) && /Rock/.test(r.filas[1]);
});
caso("Modo viaje: elige canciones y «Deshacer» vuelve a como estaba", "viaje", async (p) => {
  await sleep(300);
  const r = await p.evaluate(() => ({ txt: document.getElementById("viaje-r").textContent, fuera: S.desmarcadas.size }));
  await p.click("#viaje-deshacer"); await sleep(200);
  const despues = await p.evaluate(() => S.desmarcadas.size);
  return /Para 1 h 30 min/.test(r.txt) && r.fuera > 1 && despues === 1;
});
caso("Modo viaje: una duración rara se explica", "lista", async (p) => {
  await p.evaluate(() => { document.getElementById("viaje").open = true; });
  await p.fill("#viaje-t", "mucho"); await p.click("#viaje-ir"); await sleep(150);
  return /No se entiende/.test(await p.textContent("#viaje-r"));
});
caso("Rellenar el último CD: marca las que caben y las añade al final", "rellenar", async (p) => {
  await sleep(300);
  const marcadas = await p.$$eval("#rell-lista input:checked", (l) => l.length);
  const n0 = await p.evaluate(() => S.col.tracks.length);
  await p.click("#rell-add"); await sleep(250);
  return marcadas > 0 && (await p.evaluate((n0) => S.col.tracks.length > n0 && LISTAS.orden.length === S.col.tracks.length
    && document.getElementById("rell-lista").hidden, n0));
});
caso("Rellenar: sin conexión se explica y deja volver a buscar", "lista", async (p) => {
  await p.evaluate(() => { window.SUG_ERROR = true; }); await p.click("#rell-buscar"); await sleep(150);
  return p.evaluate(() => /conexión/.test(document.getElementById("rell-estado").textContent) && document.getElementById("rell-buscar").textContent === "Volver a buscar");
});
caso("Pasar una canción al CD 2 (y avisar si no cabe)", "mover", async (p) => {
  await sleep(200);
  const i = await p.evaluate(() => S.discos[0].items[0]);
  await p.selectOption(`[data-mover="${i}"]`, "2"); await sleep(200);
  const ok = await p.evaluate((i) => S.discos[1].items.includes(i) && /CD 2/.test(document.getElementById("d-mover-nota").textContent)
    && !document.getElementById("d-mover-auto").hidden, i);
  const grande = await p.evaluate(() => S.discos[1].items.find((x) => pista(x).seconds > 300) || S.discos[1].items[0]);
  await p.evaluate(() => { const d = S.discos[0]; });
  // Llenar el CD 1 a tope y pasarle otra: no cabe
  await p.evaluate(() => { S.api.move_to_disc = async () => ({ ok: false, message: "«X» no cabe en el CD 1: le quedan 0:40 libres." }); });
  await p.selectOption(`[data-mover="${grande}"]`, "1"); await sleep(200);
  const aviso = await p.evaluate(() => document.getElementById("dlg-msg").open && /no cabe/.test(document.getElementById("m-text").textContent));
  return ok && aviso;
});
caso("Texto libre pegado con saltos de línea se carga entero", "vacia", async (p) => {
  let pedido = "";
  await p.exposeFunction("apuntar", (u) => { pedido = u; });
  await p.evaluate(() => { const l = S.api.load; S.api.load = async (u, a) => { window.apuntar(u); return l(u, a); }; });
  await p.focus("#url");
  await p.evaluate(() => { const dt = new DataTransfer(); dt.setData("text", "Queen - Bohemian Rhapsody\nEagles - Hotel California");
    document.getElementById("url").dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true })); });
  await sleep(150);
  return pedido === "Queen - Bohemian Rhapsody\nEagles - Hotel California";
});
// ---- Sonido: escuchar antes de grabar, «Revisa esta», «Otra versión…» y Ajustes de sonido
caso("Escuchar: «Revisa esta» en ámbar en las dudosas y la caja se abre sola", "grabar", async (p) => {
  await sleep(200);
  return p.evaluate(() => document.getElementById("oir-caja").open
    && document.querySelectorAll("#oir-l .oir-f.revisa").length === 2
    && /Revisa 2 canciones/.test(document.getElementById("oir-t").textContent)
    && /dura 1:10 más/.test(document.querySelector("#oir-l .oir-f.revisa").textContent));
});
caso("Escuchar: ▶ pide el trozo de esa canción y se puede parar", "escuchar", async (p) => {
  await sleep(200);
  await p.click('[data-oir="1"]'); await sleep(250);
  const sonando = await p.evaluate(() => window.DEMO_PREVIEW === 1 && S.oyendo === 1
    && document.querySelector('[data-oir="1"]').getAttribute("aria-pressed") === "true"
    && document.getElementById("oir-audio").src.startsWith("data:audio/"));
  await p.click('[data-oir="1"]'); await sleep(150);
  return sonando && (await p.evaluate(() => S.oyendo === 0 && document.activeElement.dataset.oir === "1"));
});
caso("Otra versión: muestra duración, canal y parecido, y prepara solo con otra elegida", "versiones", async (p) => {
  await sleep(300);
  const antes = await p.evaluate(() => document.getElementById("dlg-versiones").open && document.getElementById("v-ok").disabled
    && document.querySelectorAll("#v-lista-op .ver").length === 3
    && /La que se usa ahora/.test(document.querySelector("#v-lista-op .ver.actual").textContent)
    && /1:12 más larga/.test(document.querySelector("#v-lista-op .ver.actual").textContent));
  await p.click('#v-lista-op input[value="vid2"]'); await sleep(50);
  const activo = await p.evaluate(() => !document.getElementById("v-ok").disabled);
  await p.click("#v-ok"); await sleep(200);
  return antes && activo && (await p.evaluate(() => JSON.stringify(window.DEMO_ELEGIDA) === '[2,"vid2"]'
    && S.busy && estadoDiscos() === "preparando" && !document.getElementById("dlg-versiones").open));
});
caso("Otra versión: «Cancelar» no cambia nada", "versiones", async (p) => {
  await sleep(300);
  await p.click('#v-lista-op input[value="vid3"]');
  await p.keyboard.press("Escape"); await sleep(150);
  return p.evaluate(() => window.DEMO_ELEGIDA === undefined && estadoDiscos() === "grabar");
});
caso("Ajustes de sonido: nivel con nombre, álbum y resumen en «Elegir»", "elegir", async (p) => {
  await sleep(200);
  const antes = await p.textContent("#sonido-res-t");
  await p.click("#sonido-cambiar"); await sleep(300);
  const enfocado = await p.evaluate(() => document.activeElement.id === "s-volumen" && document.getElementById("s-silencios").checked);
  await p.selectOption("#s-volumen", "fuerte");
  const ayuda = await p.textContent("#s-volumen-a");
  await p.check("#s-album"); await p.check("#s-fundido");
  await p.click("#s-save"); await sleep(200);
  const despues = await p.textContent("#sonido-res-t");
  return /Volumen normal/.test(antes) && enfocado && /ruido de carretera/.test(ayuda)
    && /Volumen fuerte para coche ruidoso, respetando cada álbum/.test(despues) && /final suave/.test(despues);
});
caso("Escuchar: no aparece mientras se prepara", "preparando", async (p) => {
  await sleep(200);
  return p.evaluate(() => !document.getElementById("oir-caja").checkVisibility());
});

// ------------------------------------------------------------ extras (extras.js)
caso("Extras: un logro se ve con su pegatina y abre la vitrina", "logro", async (p) => {
  await sleep(700);
  const t = await p.textContent(".ex-toast");
  await p.click(".ex-toast [data-ver-logros]"); await sleep(250);
  const n = await p.$$eval("#ex-pegatinas li", (l) => l.length);
  return /2 logros nuevos/.test(t) && /Primer CD, Maratón/.test(t) && n >= 10
    && (await p.evaluate(() => document.getElementById("dlg-logros").open && document.activeElement.textContent === "Cerrar"));
});
caso("Extras: suena al grabar y se calla al apagar «Sonidos» en Ajustes", "hecho", async (p) => {
  await sleep(300);
  await p.evaluate(() => { EXTRAS.X.sonidos.length = 0; onEvent({ type: "burn_done", disc: 2, more: false }); });
  const antes = await p.evaluate(() => EXTRAS.X.sonidos.slice());
  await p.evaluate(() => { S.burned.clear(); });
  await p.click("#open-settings"); await sleep(400);
  await p.click("#aj-t-extras");
  const marcado = await p.isChecked("#ex-s-sonidos");
  await p.uncheck("#ex-s-sonidos"); await p.click("#s-save"); await sleep(250);
  await p.evaluate(() => { EXTRAS.X.sonidos.length = 0; onEvent({ type: "burn_done", disc: 1, more: true }); onEvent({ type: "load_error", message: "x" }); });
  const despues = await p.evaluate(() => EXTRAS.X.sonidos.length);
  return antes.includes("final") && marcado && despues === 0 && (await p.evaluate(() => window.__ex.ajustes.sonidos === false));
});
caso("Extras: «Tu año» se recorre con el teclado y guarda la imagen", "vacia", async (p) => {
  await sleep(300);
  await p.click("#ex-año-btn"); await sleep(250);
  const n = await p.evaluate(() => EXTRAS.cartas(EXTRAS.X.resumen).length);
  for (let k = 0; k < n + 2; k++) { await p.keyboard.press("ArrowRight"); await sleep(60); }
  const final = await p.evaluate(() => document.getElementById("ex-carta").classList.contains("final")
    && document.getElementById("ex-sig").hidden && document.activeElement.id === "ex-guardar");
  await p.keyboard.press("Enter"); await sleep(300);
  const ok = await p.evaluate(() => /^data:image\/png;base64,/.test(window.__ex.guardado || "")
    && /Guardada en/.test(document.getElementById("ex-guardado").textContent) && !document.getElementById("ex-carpeta").hidden);
  await p.keyboard.press("Escape"); await sleep(100);
  return final && ok && (await p.evaluate(() => !document.getElementById("dlg-año").open));
});
caso("Extras: sin CD grabados no hay «Tu año» arriba y el resumen dice qué hacer", "año-vacio", async (p) => {
  await sleep(700);
  return p.evaluate(() => document.getElementById("ex-año-btn").hidden && document.getElementById("ex-hist-año").hidden
    && /Aún no has grabado/.test(document.getElementById("ex-carta").textContent) && !!document.querySelector("[data-año-cerrar]"));
});
caso("Extras: cerrar mientras graba ofrece seguir en segundo plano", "cerrar", async (p) => {
  await sleep(700);
  const txt = await p.evaluate(() => document.getElementById("dlg-cerrar").open && document.getElementById("ex-c-t").textContent);
  const peligro = await p.textContent("#ex-c-cerrar");
  await p.click("#ex-c-fondo"); await sleep(150);
  return /inservible/.test(txt) && /estropear/.test(peligro) && (await p.evaluate(() => window.__ex.segundoPlano === 1 && window.__ex.cerrar === 0));
});
caso("Extras: «Preparar más tarde» programa, se ve arriba y empieza solo", "elegir", async (p) => {
  await sleep(300);
  await p.click("#ex-luego"); await sleep(100);
  await p.fill("#ex-l-hora", "02:30"); await p.uncheck("#ex-l-bandeja"); await p.click("#ex-l-ok"); await sleep(150);
  await p.click("#m-ok"); await sleep(100);
  const chip = await p.evaluate(() => !document.getElementById("ex-prog-chip").hidden && document.getElementById("ex-prog-chip").textContent);
  const fuera = await p.evaluate(() => JSON.stringify(window.__ex.programa.excluded) === JSON.stringify(excluidas()));
  await p.evaluate(() => onEvent({ type: "programa", estado: "empezado", excluded: excluidas() })); await sleep(100);
  return /02:30/.test(chip) && fuera && (await p.evaluate(() => S.busy && estadoDiscos() === "preparando" && document.getElementById("ex-prog-chip").hidden));
});
caso("Extras: «Preparar más tarde» con otra lista se anula", "programado", async (p) => {
  await sleep(800);
  const activo = await p.evaluate(() => document.getElementById("dlg-luego").open && !document.getElementById("ex-l-activo").hidden);
  await p.click("#ex-l-acc-activo .btn.primario"); await sleep(100);
  await p.evaluate(() => onEvent({ type: "loaded", collection: { ...S.col } })); await sleep(150);
  return activo && (await p.evaluate(() => !window.__ex.programa.activo && document.getElementById("ex-prog-chip").hidden));
});
caso("Extras: el título con el progreso de preparar llega a la ventana de Windows", "preparando", async (p) => {
  await sleep(400);
  const t = await p.evaluate(() => window.__ex.titulos[window.__ex.titulos.length - 1] || "");
  return /^\d+ % preparando \(11 de \d+\), ListaCD$/.test(t);
});
caso("Extras: sin confeti si se pide menos movimiento", "hecho", async (p) => {
  await p.emulateMedia({ reducedMotion: "reduce" });
  await p.evaluate(() => onEvent({ type: "logros", nuevos: [{ id: "buho", titulo: "Búho", texto: "x", sello: "☾" }] })); await sleep(80);
  return p.evaluate(() => !EXTRAS.X.confeti && /Búho/.test(document.querySelector(".ex-toast").textContent));
});

caso("«Usar un archivo mío…» con 5 o menos no se pliega", "grabar", async (p) => {
  await sleep(300);
  return p.evaluate(() => document.getElementById("propios-det").open && document.getElementById("propios-sum").hidden);
});
caso("Carátula de una lista: galería de estilos, se elige con un clic y con flechas", "caratula-lista", async (p) => {
  await sleep(600);
  const n = await p.$$eval("#cov-estilos [data-fi]", (l) => l.length);
  await p.click('#cov-estilos [data-fi="2"]'); await sleep(150);
  const ok = await p.evaluate(() => S.cov.fi === 2 && document.querySelector('#cov-estilos [data-fi="2"]').getAttribute("aria-checked") === "true"
    && /Casete/.test(document.getElementById("cov-front-n").textContent));
  await p.keyboard.press("ArrowRight"); await sleep(150);
  return n === 5 && ok && (await p.evaluate(() => S.cov.fi === 3 && document.activeElement.dataset.fi === "3"));
});
caso("Carátula: un álbum oficial no ofrece IA; una lista sí", "caratula", async (p) => {
  await sleep(600);
  const album = await p.evaluate(() => document.getElementById("cov-ia").hidden);
  await p.evaluate(() => onEvent({ type: "cover_ready", fronts: S.cov.fronts, backs: S.cov.backs, warnings: [], oficial: false }));
  await sleep(100);
  return album && (await p.evaluate(() => !document.getElementById("cov-ia").hidden));
});
caso("Etiqueta del disco: avisa de las radios de ranura y ofrece el rotulador", "caratula-lista", async (p) => {
  await sleep(600);
  const t = await p.evaluate(() => { const a = document.getElementById("cov-et-ranura"); return a && a.offsetParent ? a.textContent : ""; });
  await p.click("#cov-et-ranura-guia"); await sleep(150);
  return /ranura/.test(t) && /rotulador/.test(t) && (await p.evaluate(() => document.getElementById("cov-et-guia").checked));
});
caso("Carátula: «Generar con IA» sin clave explica cómo conseguirla", "caratula-lista", async (p) => {
  await sleep(600);
  await p.evaluate(() => { window.__abierta = null; S.api.open_url = async (u) => { window.__abierta = u; }; });
  await p.click("#cov-ia-btn"); await sleep(200);
  const txt = await p.textContent("#m-text");
  await p.click("#m-ok"); await sleep(100);
  return /clave/.test(txt) && (await p.evaluate(() => /platform\.openai\.com/.test(window.__abierta || "")));
});
caso("Carátula: con clave, la portada con IA llega como primera opción", "caratula-lista", async (p) => {
  await sleep(600);
  await p.evaluate(() => { window.IA_CLAVE = true; });
  await p.click("#cov-ia-btn"); await sleep(80);
  const ocupada = await p.evaluate(() => document.getElementById("cov-ia-btn").disabled);
  await sleep(500);
  return ocupada && (await p.evaluate(() => S.cov.fi === 0 && S.cov.fronts[0].label === "Con IA"
    && !document.getElementById("cov-ia-btn").disabled && document.querySelectorAll("#cov-estilos [data-fi]").length === 6));
});
caso("Etiqueta del disco: vista previa, opciones y PDF", "caratula-lista", async (p) => {
  await sleep(800);
  await p.evaluate(() => { window.__et = []; const g = S.api.cover_label; S.api.cover_label = async (...a) => { window.__et.push(a); return g(...a); }; });
  const img = await p.evaluate(() => document.getElementById("cov-label-img").src.startsWith("data:image"));
  await p.selectOption("#cov-et-agujero", "17"); await p.check('input[name="cov-et-texto"][value="centrado"]'); await sleep(400);
  await p.click("#cov-label-pdf"); await sleep(200);
  const msg = await p.textContent("#m-text");
  const ult = await p.evaluate(() => window.__et[window.__et.length - 1]);
  return img && ult[1] === "centrado" && ult[2] === 17 && ult[4] === false && /100 %/.test(msg)
    && (await visible(p, "#cov-label-pdf"));
});
caso("Etiqueta: la guía a rotulador desactiva las opciones de texto", "caratula-lista", async (p) => {
  await sleep(600);
  await p.check("#cov-et-guia"); await sleep(300);
  return p.evaluate(() => document.querySelector('input[name="cov-et-texto"]').disabled);
});
caso("Ajustes: la clave de la IA se guarda y avisa de lo que se envía", "ajustes", async (p) => {
  await sleep(300);
  await p.evaluate(() => { window.__aj = null; const g = S.api.save_settings; S.api.save_settings = async (d) => { window.__aj = d; return g(d); }; });
  await p.click("#aj-t-caratula");
  const aviso = await p.evaluate(() => /nombre de la lista y los nombres de sus artistas/.test(document.querySelector(".dlg-ajustes").textContent)
    && document.getElementById("s-ia-prov").options.length >= 1 && document.getElementById("s-ia").type === "password");
  await p.fill("#s-ia", "sk-prueba"); await p.click('#dlg-settings button[value="save"]'); await sleep(150);
  return aviso && (await p.evaluate(() => window.__aj && window.__aj.iaKey === "sk-prueba" && window.__aj.iaProvider === "openai"));
});

// ---- Animaciones K (anim/grabar.js, final.js, confeti.js): 8 láser, 9 bandeja, 10 radio, 11 caja, 12 confeti
const grabarCon = async (p, n) => {  // pulsa «Grabar CD n» por el camino de verdad (comprobar + confirmar)
  await p.evaluate((k) => { window.burn(k); }, n); await sleep(150);
  await p.click("#m-ok"); await sleep(100);
};
caso("Animaciones: al grabar entra la bandeja y luego el láser sigue el % real", "grabar&anim=1", async (p) => {
  await sleep(300);
  await grabarCon(p, 2);
  const bandeja = await p.evaluate(() => !!document.querySelector("#v-discos .anim-k-band") && ANIM._k.bandeja.includes("entra"));
  await p.evaluate(() => onEvent({ type: "burn_progress", disc: 2, text: "Grabando la pista 2 de 5…", frac: 0.4 }));
  await sleep(1900);
  return bandeja && (await p.evaluate(() => !!document.querySelector("#v-discos .anim-k-lienzo") && ANIM._k.laserCuadros > 10
    && !document.querySelector("#v-discos .anim-k-band") && getComputedStyle(document.getElementById("grab-cdr")).visibility === "hidden"));
});
caso("Animaciones: al acabar un CD la bandeja sale expulsada y el aviso llega después", "grabando&anim=1", async (p) => {
  await sleep(300);
  await p.evaluate(() => { S.burned.clear(); onEvent({ type: "burn_done", disc: 2, more: true }); });
  await sleep(100);
  const antes = await p.evaluate(() => ANIM._k.bandeja.includes("sale") && !!document.querySelector(".anim-k-band") && !document.getElementById("dlg-msg").open
    && !document.querySelector(".anim-k-lienzo"));
  await sleep(1300);
  return antes && (await p.evaluate(() => document.getElementById("dlg-msg").open && /CD 2 grabado/.test(document.getElementById("m-title").textContent)));
});
caso("Animaciones: el último CD entra en la radio, que enseña la 1.ª canción; Esc la deja quieta", "hecho&anim=1", async (p) => {
  await sleep(300);
  const radio = await p.evaluate(() => { const r = document.querySelector("#v-discos .anim-k-radio"), t = pista(S.discos[0].items[0]).title;
    return !!r && r.getAttribute("aria-hidden") === "true" && r.textContent.includes(t) && document.getElementById("exito-discos").offsetParent === null; });
  await sleep(1500);
  const on = await p.evaluate(() => document.querySelector(".anim-k-radio").classList.contains("on") && ANIM._k.confeti >= 1);
  await p.evaluate(() => { render(); render(); });
  const una = await p.evaluate(() => document.querySelectorAll(".anim-k-radio").length === 1 && ANIM._k.radio === 1);
  await p.keyboard.press("Escape");
  const fin = await p.evaluate(() => document.querySelector(".anim-k-radio").classList.contains("fin"));
  return radio && on && una && fin;
});
caso("Animaciones: la carátula nueva se monta en su caja y un clic la salta", "caratula&anim=1", async (p) => {
  await sleep(700);
  const hay = await p.evaluate(() => ANIM._k.caja === 1 && !!document.querySelector(".anim-k-caja")
    && document.querySelector(".anim-k-caja .akc-del").style.backgroundImage.startsWith("url("));
  await p.mouse.click(300, 400); await sleep(400);
  return hay && (await p.evaluate(() => !document.querySelector(".anim-k-caja")));
});
caso("Animaciones: los logros sueltan confeti de mini-CD", "vacia&anim=1", async (p) => {
  await sleep(300);
  await p.evaluate(() => onEvent({ type: "logros", nuevos: [{ id: "buho", titulo: "Búho", texto: "x", sello: "☾" }] })); await sleep(120);
  return p.evaluate(() => ANIM._k.confeti === 1 && EXTRAS.X.confeti && !document.querySelector(".anim-k-confeti").hidden);
});
caso("Animaciones: con menos movimiento no hay bandeja, láser, caja ni confeti; la radio sale quieta", "grabar", async (p) => {
  await p.emulateMedia({ reducedMotion: "reduce" });
  await sleep(300);
  await grabarCon(p, 2);
  await p.evaluate(() => onEvent({ type: "burn_progress", disc: 2, text: "x", frac: 0.5 })); await sleep(200);
  const nada = await p.evaluate(() => !document.querySelector(".anim-k-band,.anim-k-lienzo") && ANIM._k.laserCuadros === 0);
  await p.evaluate(() => { S.burned.clear(); onEvent({ type: "burn_done", disc: 2, more: true }); }); await sleep(80);
  const aviso = await p.evaluate(() => document.getElementById("dlg-msg").open);
  await p.click("#m-ok");
  await p.evaluate(() => { S.burned.add(1); S.burned.add(2); render(); }); await sleep(100);
  const radio = await p.evaluate(() => document.querySelector(".anim-k-radio").classList.contains("fin"));
  await p.evaluate(() => { ANIM.confeti(); onEvent({ type: "logros", nuevos: [{ id: "buho", titulo: "Búho", texto: "x", sello: "☾" }] }); });
  return nada && aviso && radio && (await p.evaluate(() => ANIM._k.confeti === 0 && ANIM._k.bandeja.length === 0 && ANIM.caja({ version: 9 }) === false));
});
caso("Animaciones: con el ajuste «Animaciones» apagado no se crea ninguna", "grabando", async (p) => {
  await sleep(300);
  await p.evaluate(() => { document.documentElement.dataset.animaciones = "no"; renderGrabar(); });
  return p.evaluate(() => !document.querySelector(".anim-k-lienzo") && ANIM.bandejaEntra() === false && ANIM.confeti() === false);
});
// ---------------------------------------------------------------- animaciones (listacd/web/anim, L)
const hechas = (p) => p.evaluate(() => (window.ANIM && window.ANIM.hechas) || []);
caso("Animaciones: apagadas en la demo normal (capturas y pruebas no dependen de ellas)", "lista", async (p) => {
  return p.evaluate(() => !!window.ANIM && !window.ANIM.activas() && document.documentElement.dataset.anim === "no" && !document.querySelector(".anim-capa"));
});
caso("Animaciones: al cargar, portadas en espiral, rotulador, dial de radio y tetris", "anim-cargar", async (p) => {
  await esperarA(p, () => document.querySelectorAll(".anim-carga .anim-portada").length >= 10, 4000);
  const conPortada = await p.evaluate(() => document.querySelectorAll(".anim-carga .anim-portada img").length > 0
    && document.querySelector(".anim-carga").getAttribute("aria-hidden") === "true");
  await esperarA(p, () => document.querySelector(".anim-carga.escribe"), 4000);
  await esperarA(p, () => document.querySelector(".anim-dial"), 4000);
  await esperarA(p, () => !document.querySelector(".anim-carga") && !document.querySelector(".anim-dial"), 5000);
  const h = await hechas(p);
  return conPortada && ["cargar", "sintonizar", "tetris"].every((x) => h.includes(x))
    && (await p.evaluate(() => document.getElementById("titulo").textContent === "Viaje a la playa 2026" && !document.getElementById("titulo").classList.contains("anim-sintoniza")));
});
caso("Animaciones: Esc salta la de carga al momento y no bloquea los botones", "anim-cargar", async (p) => {
  await esperarA(p, () => document.querySelector(".anim-carga"), 4000);
  await p.keyboard.press("Escape"); await sleep(60);
  const fuera = await p.evaluate(() => !document.querySelector(".anim-carga"));
  await p.click("#siguiente", { timeout: 1200 });
  return fuera && (await p.evaluate(() => S.pestaña === "discos"));
});
caso("Animaciones: con «reducir movimiento» solo hay fundidos", "anim-cargar:reducido", async (p) => {
  let capa = false;
  for (let k = 0; k < 20; k++) { capa = capa || (await p.evaluate(() => !!document.querySelector(".anim-capa, .anim-dial, .anim-cabe"))); await sleep(150); }
  const h = await hechas(p);
  return !capa && h.includes("cargar:fundido") && h.every((x) => x.endsWith(":fundido"))
    && (await p.evaluate(() => document.documentElement.dataset.anim === "fundido" && !ANIM.activas()));
});
caso("Animaciones: cambio de pestaña como cambio de pista y CD que salen de su caja", "anim-discos", async (p) => {
  await esperarA(p, () => ANIM.hechas.includes("pestaña") && ANIM.hechas.includes("cajas"), 4000);
  const durante = await p.evaluate(() => !!document.querySelector("#v-lista.anim-pista-sale") && document.getElementById("v-lista").inert
    && !!document.querySelector(".anim-rotulo-pista") && !!document.querySelector("#d-cds .anim-estuche"));
  await sleep(1600);
  return durante && (await p.evaluate(() => document.getElementById("v-lista").hidden && !document.getElementById("v-lista").inert
    && !document.querySelector(".anim-pista-sale, .anim-estuche") && !document.getElementById("v-lista").style.position));
});
caso("Animaciones: cada canción enrolla su onda en el disco, la carretera avanza y el coche llega a meta", "anim-preparar&paso=70", async (p) => {
  await esperarA(p, () => ANIM.hechas.filter((x) => x === "onda").length >= 5, 5000);
  const vivo = await p.evaluate(() => { const t = ANIM.taller; return !!t.caja && t.caja.getAttribute("aria-hidden") === "true" && t.carteles.length >= 5; });
  await esperarA(p, () => ANIM.hechas.includes("meta"), 6000);
  const real = await p.evaluate(() => { const c = Object.entries(ANIM.taller.cache); return c.some(([i, v]) => i % 2 && v.real) && c.some(([i, v]) => !(i % 2) && !v.real); });
  const estable = await p.evaluate(() => JSON.stringify(ANIM.ondaSintetica(4)) === JSON.stringify(ANIM.ondaSintetica(4)));
  return vivo && real && estable && (await p.evaluate(() => !!document.querySelector(".anim-meta")));
});
caso("Animaciones: el cursor-disco gira más deprisa mientras trabaja", "anim-preparar&paso=400", async (p) => {
  await esperarA(p, () => S.busy, 4000);
  const cuenta = async () => { const v = new Set(); for (let k = 0; k < 10; k++) { await p.mouse.move(300 + k * 7, 300); v.add(await p.evaluate(() => ANIM.cursor.fotograma())); await sleep(60); } return v.size; };
  const rapido = await cuenta();
  const cursor = await p.evaluate(() => document.documentElement.classList.contains("anim-cursor") && getComputedStyle(document.body).cursor.includes("svg"));
  const enCampo = await p.evaluate(() => { const i = document.createElement("input"); document.body.append(i); const c = getComputedStyle(i).cursor; i.remove(); return c; });
  return rapido >= 4 && cursor && enCampo === "text";
});
caso("Animaciones: los botones se hunden al pulsar y rebotan al soltar", "lista&anim=1", async (p) => {
  const b = await p.$("#siguiente"), r = await b.boundingBox();
  await p.mouse.move(r.x + 20, r.y + 10); await p.mouse.down(); await sleep(120);
  const hundido = await p.evaluate(() => getComputedStyle(document.getElementById("siguiente")).transform !== "none");
  await p.mouse.up();
  return hundido && (await p.evaluate(() => document.getElementById("siguiente").classList.contains("anim-suelta")));
});
caso("Animaciones: el ajuste «Animaciones» las apaga y se guarda", "ajustes&anim=1", async (p) => {
  await sleep(300);
  await p.click("#aj-t-extras");
  const marcado = await p.evaluate(() => document.getElementById("anim-s").checked);
  await p.click("#anim-s"); await p.click('#dlg-settings button[value="save"]'); await sleep(150);
  return marcado && (await p.evaluate(() => !ANIM.activas() && document.documentElement.dataset.anim === "no" && window.__ex.ajustes.animaciones === false
    && localStorage.getItem("listacd.animaciones") === "0"));
});

(async () => {
  const browser = await chromium.launch();
  let fallos = 0;
  const solo = process.env.SOLO ? new RegExp(process.env.SOLO) : null;  // SOLO="texto" corre solo esos casos
  for (const c of casos.filter((x) => !solo || solo.test(x.nombre))) {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    const errores = [];
    page.on("pageerror", (e) => errores.push(e.message));
    await page.addInitScript({ path: path.join(root, "tools", "web_demo.js") });
    const [estado, modo] = c.estado.split(":");  // «estado:reducido» = con «reducir movimiento»
    if (modo === "reducido") await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(pathToFileURL(path.join(root, "listacd", "web", "index.html")).href + `?estado=${estado}`);
    await sleep(500);
    let ok = false;
    try { ok = await c.fn(page); } catch (e) { errores.push(e.message); }
    ok = ok && !errores.length;
    if (!ok) fallos++;
    console.log(`${ok ? "OK   " : "FALLO"} ${c.nombre}${errores.length ? ` (${errores.join("; ")})` : ""}`);
    await page.close();
  }
  await browser.close();
  process.exit(fallos ? 1 : 0);
})();
