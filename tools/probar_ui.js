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
caso("Carátula: las flechas cambian de versión sin perder el foco", "caratula", async (p) => {
  await sleep(500);
  await p.focus("#cov-front-next"); await p.keyboard.press("Enter"); await sleep(100);
  return p.evaluate(() => S.cov.fi === 1 && document.getElementById("cov-front-n").textContent.startsWith("2 de 2")
    && document.activeElement.id === "cov-front-prev" && /borrosa/.test(document.getElementById("cov-front-src").textContent));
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
  const hay = await p.isVisible('#propios [data-propio="4"]');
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
  await p.evaluate(() => { window.__st = null; S.api.start = async (ex, b) => { window.__st = b; return true; }; });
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
  await p.click("#reintentar"); await sleep(150);
  return ok && (await p.evaluate(() => window.__reint === 1 && document.getElementById("v-discos").dataset.estado === "preparando"));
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

(async () => {
  const browser = await chromium.launch();
  let fallos = 0;
  for (const c of casos) {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    const errores = [];
    page.on("pageerror", (e) => errores.push(e.message));
    await page.addInitScript({ path: path.join(root, "tools", "web_demo.js") });
    await page.goto(pathToFileURL(path.join(root, "listacd", "web", "index.html")).href + `?estado=${c.estado}`);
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
