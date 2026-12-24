"use strict";
// Interfaz de ListaCD. Habla con Python a través de window.pywebview.api.
// Tres pestañas: «1. Lista» (cargar, quitar repetidas, decidir dudas), «2. Discos» (tipo, preparar, grabar)
// y «3. Carátula» (portada y contraportada para imprimir).

const $ = (id) => document.getElementById(id);
const S = {
  api: null, mode: "audio", normalize: true, canBurn: false, drives: [], drivesLeidas: false,
  col: null, pestaña: "lista", cargando: null, // null | "load" | "add" | "read"
  desmarcadas: new Set(), // canciones que el usuario ha desmarcado
  quitadas: new Map(),    // repetidas quitadas solas: índice → {igual_a, motivo}
  recuperadas: new Set(), // repetidas que el usuario ha vuelto a poner (se respetan al añadir otra lista)
  decision: new Map(),    // id de duda → "todas" | índice de la versión elegida
  dudaAbierta: null,      // id de la duda decidida que se está cambiando
  discos: [], prepared: false, busy: false, burning: false, burned: new Set(),
  browsers: [], cookies: "", blocked: new Set(),
  burnSpeed: 0, velocidades: [], discoEstado: null, comprobando: false,
  // carátula: estado vacia | buscando | error | lista; auto = lista y disco ya buscados solos
  cov: { estado: "vacia", fronts: [], backs: [], fi: 0, bi: 0, warnings: [], auto: null, rellenada: null, error: "" },
  status: {}, errors: {}, failed: [], burnDisc: 0, burnFrac: 0, burnText: "", burnT0: 0, t0: 0, done: 0, total: 0,
  esperaHasta: 0,  // YouTube ha pedido esperar: hora (ms) a la que se reintenta (0 = no hay espera)
  esperaMotivo: "", esperaDesde: 0, pausado: 0, avisoPrep: "", avisoGrab: "",  // código de la espera (rate/forbidden/bot/retry) y aviso durante la preparación (p. ej. la sesión del navegador)
  propios: {},     // índice → nombre del archivo del usuario («Usar un archivo mío…»)
  historial: [],   // «Tus últimos CD»
};
const TIPOS = {
  audio: { nombre: "CD de audio", ayuda: "Calidad CD. Suena en cualquier radio con CD. Unas 18 canciones por disco.", corto: "Suena en cualquier radio con CD." },
  mp3: { nombre: "CD MP3", ayuda: "MP3 a 320 kbps, unas 70 canciones por disco. Solo si tu radio pone «MP3» en el frontal.", corto: "Solo para radios con «MP3» en el frontal." },
};
const CAP_AUDIO = 79.5 * 60, CAP_MP3 = 716800000;
const TICK = '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M3 7.5l2.5 2.5L11 4.5"/></svg>';
const TICK16 = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3 3 7-7"/></svg>';

// --------------------------------------------------------------- utilidades
function fmt(sec) {
  sec = Math.round(sec);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}
const minutos = (sec) => Math.round(sec / 60);
function largo(sec) {
  const h = Math.floor(sec / 3600), m = Math.round((sec % 3600) / 60);
  return h ? `${h} h ${m} min` : `${m} min`;
}
const canc = (n) => `${n} ${n === 1 ? "canción" : "canciones"}`;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const pista = (i) => S.col.tracks[i - 1];
const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const reloj = (sec) => `${Math.floor(sec / 60)}:${String(Math.max(0, Math.round(sec % 60))).padStart(2, "0")}`;
const hora = (ms) => new Date(ms).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });

// Un CD-R visto por la cara grabable: --lleno marca hasta dónde llegará la música y
// --grab la zona ya grabada (se oscurece del centro hacia fuera). Es decorativo: el dato va en texto.
// rotulo/num: lo escrito a rotulador en el disco (marca «Mixtape de guantera», docs/marca.md).
function cdr(lleno, grab = 0, clase = "", rotulo = "", num = "") {
  const rot = (rotulo ? `<span class="rot">${esc(rotulo)}</span>` : "") + (num !== "" ? `<span class="rot-n">${esc(num)}</span>` : "");
  return `<span class="cdr ${clase}" style="--lleno:${Math.min(1, lleno).toFixed(3)};--grab:${Math.min(1, grab).toFixed(3)}" aria-hidden="true">${rot}</span>`;
}
const llenoDe = (d) => (S.mode === "audio" ? d.seconds / CAP_AUDIO : d.size / CAP_MP3);
// Mensajes de error sin códigos técnicos a la vista (el detalle exacto queda en «Ver el detalle» y en registro.txt)
function motivoAmable(t) {
  t = String(t || "");
  if (/\b403\b|forbidden/i.test(t)) return "YouTube no deja descargar ahora.";
  return t.replace(/\s*\((?:error|http error)?\s*\d{3}[^)]*\)/gi, "").replace(/\s+\./g, ".").trim();
}

// ------------------------------------------------------------------ diálogos
function ask(title, text, okText = "Aceptar", cancelText = "Cancelar") {
  $("m-title").textContent = title; $("m-text").textContent = text;
  $("m-ok").textContent = okText;
  $("m-cancel").hidden = !cancelText; $("m-cancel").textContent = cancelText || "";
  const d = $("dlg-msg"); d.returnValue = ""; d.showModal();
  return new Promise((res) => d.addEventListener("close", () => res(d.returnValue === "ok"), { once: true }));
}
const tell = (title, text) => ask(title, text, "Entendido", null);

// ------------------------------------------------------- qué se va a grabar
function dudas() { return (S.col && S.col.duplicados && S.col.duplicados.dudas) || []; }
// «la de Camela»; si dos versiones son del mismo artista, se distinguen por número y duración
function nombreVersion(d, i) {
  const a = pista(i).artist, repetido = d.versiones.filter((j) => pista(j).artist === a).length > 1;
  return repetido || !a ? `la n.º ${i} (${fmt(pista(i).seconds)})` : `la de ${a}`;
}
function opcionesDuda(d) {
  const ops = [["todas", d.versiones.length === 2 ? "Grabar las dos" : "Grabar todas"]];
  for (const i of d.versiones) ops.push([i, `Solo ${nombreVersion(d, i)}`]);
  return ops;
}
function textoDecision(d) {
  const v = S.decision.get(d.id);
  return v === "todas" ? (d.versiones.length === 2 ? "las dos versiones" : "todas las versiones") : `solo ${nombreVersion(d, v)}`;
}
// Posiciones (1..N) que no se graban: desmarcadas, repetidas, sin identificar y versiones descartadas
function excluidas() {
  if (!S.col) return [];
  const fuera = new Set([...S.desmarcadas, ...S.quitadas.keys()]);
  S.col.tracks.forEach((t, k) => { if (t.unknown) fuera.add(k + 1); });
  for (const d of dudas()) {
    const v = S.decision.get(d.id);
    if (v != null && v !== "todas") for (const i of d.versiones) if (i !== v) fuera.add(i);
  }
  return [...fuera].sort((a, b) => a - b);
}
const enDuda = (i) => dudas().find((d) => d.versiones.includes(i));
const pendientes = () => dudas().filter((d) => !S.decision.has(d.id));

async function replan() {
  S.discos = S.col ? await S.api.plan(excluidas(), LISTAS.orden, LISTAS.fijas) : [];
  listasNormaliza();
  render();
}
// Cualquier cambio en la lista deshace lo preparado
function cambiaLista() { S.prepared = false; S.burned.clear(); S.failed = []; return replan(); }

// --------------------------------------------------------------- pestañas
const puedeDiscos = () => !!S.col && !S.cargando && (S.discos.length > 0 || S.prepared || S.busy);
const PESTAÑAS = ["lista", "discos", "caratula"];
// teclado = se llegó con las flechas o Ctrl+1/2/3: el foco va a la pestaña. Con el ratón la pestaña ya lo
// tiene; desde otro botón («Imprimir la carátula», «Personalizar») va al título de la vista, sin caja de foco.
function irA(p, teclado = false) {
  if (p === "discos" && !puedeDiscos()) return;
  if (window.ANIM && window.ANIM.pestaña) window.ANIM.pestaña(S.pestaña, p);  // cambio de pista (anim/detalles.js)
  S.pestaña = p;
  if (p === "caratula") entrarCaratula();
  render();
  if (teclado) $(`tab-${p}`).focus();
  else if (document.activeElement !== $(`tab-${p}`)) enfocarVista(p);
}
function enfocarVista(p) {
  const v = $(`v-${p}`), h = [...v.querySelectorAll("h1")].find((x) => x.offsetParent !== null && !x.isContentEditable);
  // La carátula cambia de estado sola (buscando → lista): su zona principal es un destino estable
  const destino = p === "caratula" ? v.querySelector(".cov-cuerpo") : h || v;
  if (!destino.hasAttribute("tabindex")) destino.tabIndex = -1;
  destino.focus({ preventScroll: true });
}

// ============================================================== 1. LISTA
function estadoLista() {
  if (S.cargando && !S.col) return "cargando";
  if (!S.col) return $("l-error").hidden ? "vacia" : "error";
  return "lista";
}
function pistasDeDisco(d) {
  const cap = S.mode === "audio" ? CAP_AUDIO : CAP_MP3;
  return d.items.map((i) => {
    const t = pista(i), w = S.mode === "audio" ? t.seconds / cap : (t.seconds * 40000) / cap;
    const quien = t.artist ? `, ${t.artist}` : "";
    return `<i style="width:${(Math.min(1, w) * 100).toFixed(2)}%" title="${esc(`${t.title}${quien} (${fmt(t.seconds)})`)}"></i>`;
  }).join("");
}
function cabDisco(d) {
  return S.mode === "audio" ? `CD ${d.number}: ${minutos(d.seconds)} de 80 min`
    : `CD ${d.number}: ${Math.round(d.size / 1e6)} de 700 MB`;
}
// El último CD casi vacío se marca igual en «1. Lista» y en «2. Discos»
const discoCorto = (d) => S.mode === "audio" && S.discos.length > 1 && d.number === S.discos.length && d.seconds < 40 * 60;
function tarjetaCD(d) {
  const corto = discoCorto(d);
  const cifra = S.mode === "audio" ? `${minutos(d.seconds)} de 80 min` : `${Math.round(d.size / 1e6)} de 700 MB`;
  return `<div class="cd${corto ? " corto" : ""}">${cdr(llenoDe(d), 0, "mini", "", d.number)}
    <div class="cd-txt"><div class="cd-cab num"><strong>CD ${d.number}</strong><span>${cifra}, ${canc(d.items.length)}</span>${corto ? '<span class="casi">Casi vacío</span>' : ""}</div>
    <div class="pistas" role="img" aria-label="${cabDisco(d)}, ${canc(d.items.length)}">${pistasDeDisco(d)}</div></div></div>`;
}
function renderLista() {
  const est = estadoLista();
  $("v-lista").dataset.estado = est;
  $("l-vacia").hidden = est !== "vacia" && est !== "error";
  renderHistorial();
  $("l-cargando").hidden = est !== "cargando";
  $("l-leer").hidden = !S.canBurn;
  if (!(S.col && S.cargando)) {
    $("load").textContent = S.cargando === "load" ? "Cargando…" : S.col ? "Cargar otra lista" : "Cargar lista";
    $("add").textContent = "Añadir otra lista";
  }
  $("load").className = S.col ? "btn" : "btn primario";
  $("add").hidden = !S.col;
  for (const id of ["load", "add", "paste"]) $(id).disabled = S.busy || !!S.cargando;
  $("read-disc").hidden = !S.canBurn; $("read-disc").disabled = S.busy || !!S.cargando;
  $("read-disc").lastChild.textContent = S.cargando === "read" ? "Leyendo el CD…" : "Leer un CD";
  renderPortapapeles();
  if (est !== "lista") return;
  renderListas();

  const fuera = new Set(excluidas()), col = S.col;
  const marcadas = col.tracks.map((_, k) => k + 1).filter((i) => !fuera.has(i));
  const seg = marcadas.reduce((a, i) => a + pista(i).seconds, 0);
  const nq = S.quitadas.size, n = S.discos.length;
  if (document.activeElement !== $("titulo")) $("titulo").textContent = col.name;
  $("titulo").contentEditable = S.busy ? "false" : "plaintext-only";
  const tipo = S.mode === "audio" ? "CD" : "CD MP3";
  const resumen = esc(`${marcadas.length} de ${col.tracks.length - nq} canciones marcadas, ${largo(seg)}, en ${n} ${tipo}.`)
    + (nq ? ` <a href="#rep" id="ir-rep">Se ${nq === 1 ? "ha quitado 1 repetida" : `han quitado ${nq} repetidas`}</a>.` : "");
  if ($("resumen")._html !== resumen) { $("resumen").innerHTML = resumen; $("resumen")._html = resumen; }  // sin perder el foco del enlace
  const nota = [col.note, col.warning].filter(Boolean).join(" ");
  $("nota").hidden = !nota; $("nota").textContent = nota;

  // Mapa de los CD: cada tramo es una canción, a escala del disco
  $("cds").innerHTML = S.discos.map(tarjetaCD).join("");

  // El último CD casi vacío tiene una sola sugerencia (listas.js, «Quitar» o «Rellenar»)

  renderFilas(fuera);
  renderDudas();
  renderQuitadas();

  const pend = pendientes().length;
  const todasVan = pendientes().every((d) => d.versiones.every((i) => !fuera.has(i)));
  const queda = pend === 1 ? "Queda 1 duda." : `Quedan ${pend} dudas.`;
  const siSigues = !todasVan ? "Si sigues, se grabarán las versiones marcadas."
    : pend === 1 && pendientes()[0].versiones.length === 2 ? "Si sigues, se grabarán las dos versiones." : "Si sigues, se grabarán todas las versiones.";
  $("pie-l").innerHTML = pend ? `<i aria-hidden="true"></i>${queda} ${siSigues}`
    : !marcadas.length ? "No hay ninguna canción marcada." : esc(`${canc(marcadas.length)} en ${n} ${tipo}.`) + textoCoche();
  $("siguiente").disabled = !marcadas.length && !S.prepared;
  renderCoche(marcadas.length);
}
function renderFilas(fuera) {
  const asignada = new Set(S.discos.flatMap((d) => d.items));
  const grupos = S.discos.map((d) => ({ cab: `CD ${d.number} (${minutos(d.seconds)} min, ${canc(d.items.length)})`, items: d.items, id: `g${d.number}` }));
  const noVan = S.col.tracks.map((_, k) => k + 1).filter((i) => !asignada.has(i) && !S.quitadas.has(i));
  if (noVan.length) grupos.push({ cab: `No se grabarán (${canc(noVan.length)})`, items: noVan, id: "gfuera" });
  let html = "";
  for (const g of grupos) {
    html += `<tr class="grupo" id="${g.id}"><td colspan="5" class="num">${esc(g.cab)}</td></tr>`;
    for (const i of g.items) {
      const t = pista(i), on = !fuera.has(i), d = enDuda(i);
      const fija = t.unknown || (d && S.decision.has(d.id) && S.decision.get(d.id) !== "todas");
      const x = filaExtra(i);
      html += `<tr class="${on ? "" : "off"} ${d ? "duda" : ""}" id="t${i}" ${x.attrs}>
        <td class="c-chk"><input class="chk" type="checkbox" data-i="${i}" ${on ? "checked" : ""} ${S.busy || fija ? "disabled" : ""}
          aria-label="Grabar ${esc(t.title)}"></td>
        <td class="c-n num">${i}</td>
        <td class="c-tit">${x.origen}<span>${esc(t.title)}</span>${d ? '<span class="et">Duda</span>' : ""}${t.unknown ? '<span class="unk">Sin identificar</span>' : ""}</td>
        <td>${esc(t.artist)}</td>
        <td class="c-dur num">${fmt(t.seconds)}</td></tr>`;
    }
  }
  $("filas").innerHTML = html;
}
function htmlDuda(d) {
  const v = S.decision.get(d.id);
  return `<div class="duda-tit">${esc(d.titulo)}</div>
    <ul class="versiones num">${d.versiones.map((i) => `<li><span class="a">${esc(pista(i).artist)}</span><span class="d">n.º ${i}, ${fmt(pista(i).seconds)}</span></li>`).join("")}</ul>
    <div class="opciones" role="radiogroup" aria-label="${esc(d.titulo)}">${opcionesDuda(d).map(([val, txt]) =>
      `<label class="op"><input type="radio" name="${d.id}" value="${val}" data-duda="${d.id}" ${v === val ? "checked" : ""} ${S.busy ? "disabled" : ""}>${esc(txt)}</label>`).join("")}</div>
    <div class="duda-pie"><button type="button" class="enl" data-ver="${d.id}">${d.versiones.length === 2 ? "Ver las dos en la lista" : "Verlas en la lista"}</button>
      ${v != null ? '<button type="button" class="btn sm" data-listo="1">Listo</button>' : ""}</div>`;
}
function renderDudas() {
  const ds = dudas(), pend = pendientes();
  $("sec-dudas").hidden = !ds.length;
  if (!ds.length) return;
  $("n-dudas").textContent = pend.length ? `${pend.length} por decidir` : "Decididas";
  const abierta = ds.find((d) => d.id === S.dudaAbierta) || pend[0];
  $("duda").hidden = !abierta;
  $("duda").innerHTML = abierta ? htmlDuda(abierta) : "";
  $("decididas").innerHTML = ds.filter((d) => S.decision.has(d.id) && d !== abierta).map((d) =>
    `<div class="decidida"><span>${TICK16}${esc(d.titulo)}: ${esc(textoDecision(d))}</span>
      <button type="button" class="btn sm" data-cambiar="${d.id}" ${S.busy ? "disabled" : ""}>Cambiar</button></div>`).join("");
}
function renderQuitadas() {
  const q = [...S.quitadas.entries()];
  $("rep").hidden = !q.length; $("sin-rep").hidden = !!q.length;
  $("rep-t").textContent = q.length === 1 ? "1 repetida quitada automáticamente" : `${q.length} repetidas quitadas automáticamente`;
  $("quitadas").innerHTML = q.map(([i, r]) => `<li><div><div class="t">${esc(pista(i).title)}</div>
    <div class="m">${esc(pista(i).artist)}. ${esc(r.motivo)}</div></div>
    <button type="button" class="btn sm" data-recuperar="${i}" ${S.busy ? "disabled" : ""}>Recuperar</button></li>`).join("");
}
// «Tus últimos CD»: los discos grabados, para hacer otra copia con un clic
async function cargarHistorial() {
  if (!S.api.history_list) return;
  try { S.historial = await S.api.history_list(); } catch (_) { S.historial = []; }
  renderHistorial();
}
function fechaCorta(iso) {
  const f = new Date(iso); if (isNaN(f)) return "";
  const dias = Math.floor((new Date().setHours(0, 0, 0, 0) - new Date(f).setHours(0, 0, 0, 0)) / 864e5);
  return dias === 0 ? `hoy a las ${hora(f)}` : dias === 1 ? "ayer" : dias < 7 ? `hace ${dias} días`
    : f.toLocaleDateString("es-ES", { day: "numeric", month: "long" });
}
function renderHistorial() {
  const h = S.historial || [];
  $("hist-ayuda").textContent = h.length ? "Ábrelos para grabar otra copia o añadirles canciones."
    : "Aquí aparecerán los CD que grabes, para hacer otra copia con un clic.";
  $("hist").innerHTML = h.map((e) => `<li>${cdr(1, 1, "mini")}<div class="h-t"><b>${esc(e.name)}</b>
      <span class="num">${(e.discos || 1) > 1 ? `${e.discos} ${e.mode === "mp3" ? "CD MP3" : "CD de audio"}, ` : ""}${canc(e.tracks)}, ${largo(e.seconds)}${(e.discos || 1) > 1 ? "" : `. ${e.mode === "mp3" ? "CD MP3" : "CD de audio"}`}${e.fecha ? `, ${esc(fechaCorta(e.fecha))}` : ""}${(e.copias || 1) > 1 ? `. Grabado ${e.copias} veces` : ""}.</span></div>
      <button type="button" class="btn sm" data-hist="${esc(e.id)}" ${S.busy || S.cargando ? "disabled" : ""} aria-label="Abrir ${esc(e.name)}">Abrir</button></li>`).join("");
}
async function abrirHistorial(id) {
  if (S.busy || S.cargando) return;
  if (S.col && !(await ask("¿Abrir este CD?", `Se perderán los cambios en «${S.col.name}».`, "Abrir el CD"))) return;
  S.cargando = "load"; $("l-cargando-t").textContent = "Abriendo el CD…"; render();
  const r = await S.api.history_open(id);
  if (!r.ok) return errorCarga(r.error);
  if (r.mode && r.mode !== S.mode) { S.mode = r.mode; await S.api.set_options(S.mode, S.normalize); }
}

function resaltar(ids) {
  document.querySelectorAll("#filas tr.resaltada").forEach((r) => r.classList.remove("resaltada"));
  const filas = ids.map((i) => $(`t${i}`)).filter(Boolean);
  filas.forEach((r) => r.classList.add("resaltada"));
  if (filas[0]) filas[0].scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "center" });
  setTimeout(() => filas.forEach((r) => r.classList.remove("resaltada")), 2500);
}

// Eventos de la pestaña Lista (delegados: el contenido se repinta entero)
function enlazarLista() {
  $("filas").addEventListener("change", (ev) => {
    const i = +ev.target.dataset.i; if (!i || S.busy) return;
    ev.target.checked ? S.desmarcadas.delete(i) : S.desmarcadas.add(i);
    cambiaLista();
  });
  $("sec-dudas").addEventListener("change", (ev) => {
    const id = ev.target.dataset.duda; if (!id || S.busy) return;
    S.decision.set(id, ev.target.value === "todas" ? "todas" : +ev.target.value);
    const d = dudas().find((x) => x.id === id);
    for (const i of d.versiones) S.desmarcadas.delete(i); // la decisión manda sobre las casillas
    S.dudaAbierta = id; // sigue abierta (las flechas cambian la opción) hasta pulsar «Listo»
    cambiaLista();
  });
  $("sec-dudas").addEventListener("click", (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    if (b.dataset.ver) resaltar(dudas().find((d) => d.id === b.dataset.ver).versiones);
    if (b.dataset.cambiar) { S.dudaAbierta = b.dataset.cambiar; renderLista(); }
    if (b.dataset.listo) { S.dudaAbierta = null; renderLista(); const r = document.querySelector("#duda input, #decididas button"); if (r) r.focus(); }
  });
  $("quitadas").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-recuperar]"); if (!b || S.busy) return;
    const i = +b.dataset.recuperar;
    S.quitadas.delete(i); S.recuperadas.add(i); cambiaLista().then(() => resaltar([i]));
  });
  $("resumen").addEventListener("click", (ev) => {
    if (ev.target.id !== "ir-rep") return;
    ev.preventDefault(); $("rep").open = true; $("rep").scrollIntoView({ block: "nearest" }); $("rep").querySelector("summary").focus();
  });
  $("hist").addEventListener("click", (ev) => { const b = ev.target.closest("[data-hist]"); if (b) abrirHistorial(b.dataset.hist); });
  $("siguiente").addEventListener("click", () => irA("discos"));
  const nombre = $("titulo");
  nombre.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); nombre.blur(); } });
  nombre.addEventListener("blur", async () => {
    if (!S.col) return;
    const r = await S.api.rename(nombre.textContent);
    nombre.textContent = r.name || S.col.name;
    if (r.changed) { S.col.name = r.name; S.prepared = false; S.burned.clear(); render(); }
  });
}

// =============================================================== 2. DISCOS
const todosGrabados = () => S.canBurn && !S.burning && S.discos.length > 0 && S.discos.every((d) => S.burned.has(d.number));
function estadoDiscos() {
  if (S.prepared) return !S.discos.length ? "nada" : todosGrabados() ? "hecho" : "grabar";
  return S.busy && !S.burning ? "preparando" : "elegir";
}
function renderDiscos() {
  const est = estadoDiscos();
  $("v-discos").dataset.estado = est;
  if (!S.col) return;
  const n = S.discos.length, tipo = TIPOS[S.mode];
  const nCanc = S.col.tracks.length - excluidas().length;
  const idx = { elegir: 0, preparando: 1, nada: 1, grabar: 2, hecho: 3 }[est];
  const pasos = [["Elegir", idx > 0 ? `${tipo.nombre}${S.normalize ? ", volumen igualado" : ""}` : ""],
    ["Preparar", idx > 1 ? `${nCanc - S.failed.length} de ${nCanc} preparadas` : est === "nada" ? "ninguna preparada" : ""],
    ["Grabar", idx > 2 ? (n === 1 ? "grabado" : `los ${n} grabados`) : ""]];
  $("pasos").innerHTML = pasos.map(([t, d], i) => {
    const cls = i < idx ? "hecho" : i === idx ? "actual" : "";
    const e = i < idx ? "hecho" : i === idx ? "paso actual" : "pendiente";
    return (i ? `<li class="raya ${i <= idx ? "hecha" : ""}" aria-hidden="true"></li>` : "")
      + `<li class="paso ${cls}" ${i === idx ? 'aria-current="step"' : ""}><span class="c">${i < idx ? TICK : i + 1}</span><span>${t}${d ? ` <span class="d num">(${esc(d)})</span>` : ""}<span class="sr"> (${e})</span></span></li>`;
  }).join("");

  // Lateral
  $("tipo-fijo").textContent = tipo.nombre; $("tipo-fijo-a").textContent = tipo.corto;
  $("vol-fijo").textContent = S.normalize ? "Igualado entre canciones" : "Sin igualar";
  $("vol-fijo-a").textContent = S.normalize ? "No cambia el sonido." : "Cada canción con su volumen original.";
  $("bloqueo").hidden = est !== "preparando" && !S.burning;
  $("bloqueo-t").textContent = est === "preparando" ? "No se puede cambiar mientras prepara. Para cambiarlo, pulsa «Cancelar»."
    : "No se puede cambiar mientras graba.";
  $("cambiar").hidden = !(est === "grabar" || est === "nada") || S.burning;
  const kind = S.mode === "audio" ? "de 80 min" : "de 700 MB";
  $("necesitas").innerHTML = `<b>${n} CD-R ${n === 1 ? "virgen" : "vírgenes"} ${kind}</b><span>Uno por disco. Los regrabables (CD-RW) no suenan en muchas radios.</span>`;
  renderGrabadora();

  // 1. Elegir
  $("lista1").textContent = `${S.col.name}. Elige uno; puedes cambiarlo hasta pulsar «Preparar».`;
  $("tipos").innerHTML = Object.entries(TIPOS).map(([id, t]) => `<label class="tipo"><input type="radio" name="tipo" value="${id}" ${id === S.mode ? "checked" : ""} ${S.busy ? "disabled" : ""}>
    <span><b>${t.nombre}${id === "audio" ? '<span class="rec">Recomendado</span>' : ""}</b><span>${t.ayuda}</span></span></label>`).join("");
  $("normalize").checked = S.normalize; $("normalize").disabled = S.busy; $("vol-e").textContent = S.normalize ? "Sí" : "No"; renderSonidoRes();
  $("d-cds").innerHTML = S.discos.map(tarjetaCD).join("");
  renderMover();
  const seg = S.discos.reduce((a, d) => a + d.seconds, 0);
  $("total").textContent = `${canc(nCanc)}, ${largo(seg)}, en ${n} ${S.mode === "mp3" ? "CD MP3" : "CD de audio"}.`;
  $("pie-elegir").innerHTML = `<strong>Después:</strong> se buscan y preparan las ${nCanc} canciones. Tarda unos minutos.`;
  $("prepare").textContent = n === 1 ? "Preparar el CD" : `Preparar los ${n} CD`;
  $("prepare").disabled = S.busy || !!S.cargando || !n;

  if (est === "preparando") renderPreparando();
  if (est === "grabar" || est === "nada") renderGrabar();
  if (est === "hecho") renderHecho();
}
function renderGrabadora() {
  const sin = S.canBurn && S.drivesLeidas && !S.drives.length;
  $("grabadora").textContent = !S.canBurn ? "Solo en Windows" : !S.drivesLeidas ? "Buscando…"
    : sin ? "No se encuentra ninguna grabadora." : S.drives.length === 1 ? S.drives[0].name : "";
  $("drive").hidden = S.drives.length < 2;
  $("drive").disabled = S.busy;
  $("buscar").hidden = !sin;
  $("opc-grab").hidden = !S.canBurn || sin || !S.drivesLeidas;
  $("expulsar").disabled = S.busy;
  $("comprobar").disabled = S.busy || S.comprobando;
  $("comprobar").textContent = S.comprobando ? "Comprobando…" : "Comprobar el CD";
  const est = $("disco-estado"), de = S.discoEstado;
  est.textContent = S.comprobando ? "Mirando qué disco hay en la grabadora…"
    : de ? de.message : "Mete un CD-R virgen y pulsa «Comprobar el CD».";
  est.className = "disco-estado" + (de && !S.comprobando ? (de.ok ? " ok" : " mal") : "");
  // Velocidades: las que dice la grabadora con el disco metido; si no se sabe, las habituales
  const vel = S.velocidades.length ? S.velocidades : VELOCIDADES_TIPICAS;
  const ops = [{ value: 0, label: "Automática" }, ...vel];
  if (S.burnSpeed && !ops.some((o) => o.value === S.burnSpeed)) ops.push({ value: S.burnSpeed, label: `${Math.round(S.burnSpeed / 75)}x` });
  $("velocidad").innerHTML = ops.map((o) => `<option value="${o.value}" ${o.value === S.burnSpeed ? "selected" : ""}>${esc(o.label)}</option>`).join("");
  $("velocidad").disabled = S.busy;
  $("como").innerHTML = (S.mode === "audio" ? [
    "Cada canción va en su propia pista, en calidad CD (sin pasar por MP3).",
    "Entre canción y canción queda una pausa de 2 segundos.",
    "Al acabar, el disco se cierra para que lo lea cualquier radio. Ya no se le puede añadir nada.",
  ] : [
    "Se graba como disco de datos con los MP3 (320 kbps) y sus carpetas.",
    "Los nombres y las etiquetas se ven en la pantalla de la radio.",
    "Al acabar, el disco se cierra para que lo lea cualquier radio. Ya no se le puede añadir nada.",
  ]).concat([
    "Antes de grabar, ListaCD comprueba el disco y te pide confirmación.",
    "Un CD-RW con música se puede borrar y volver a grabar (te lo pregunta antes).",
  ]).map((t) => `<li>${t}</li>`).join("");
}
const VELOCIDADES_TIPICAS = [4, 8, 16, 24, 32, 48].map((x) => ({ value: x * 75, label: `${x}x` }));
async function comprobar() {
  const drive = unidad();
  if (!drive || S.busy || S.comprobando) return;
  S.comprobando = true; renderGrabadora();
  try {
    const r = await S.api.drive_status(drive);
    S.discoEstado = r; if (r.speeds && r.speeds.length) S.velocidades = r.speeds;
  } finally { S.comprobando = false; renderGrabadora(); }
}
const ORDEN = { Error: 0, Esperando: 1, Convirtiendo: 2, Descargando: 3, Buscando: 4 };
const ACTIVA = { Convirtiendo: 1, Descargando: 1, Buscando: 1 };
function renderPreparando() {
  const listas = [], pend = [], fuera = new Set(excluidas());
  S.col.tracks.forEach((t, k) => {
    const i = k + 1; if (fuera.has(i)) return;
    (S.status[i] === "Lista" ? listas : pend).push(i);
  });
  pend.sort((a, b) => (ORDEN[S.status[a]] ?? 5) - (ORDEN[S.status[b]] ?? 5) || a - b);
  const total = S.total || listas.length + pend.length;
  $("h-prep").textContent = `Preparando las canciones: ${S.done} de ${total}.`;
  renderEspera();
  // Los discos se van llenando con las canciones ya preparadas
  $("prep-discos").innerHTML = S.discos.map((d) => {
    const hechas = d.items.filter((i) => S.status[i] === "Lista");
    const seg = hechas.reduce((a, i) => a + pista(i).seconds, 0);
    const lleno = S.mode === "audio" ? seg / CAP_AUDIO : (seg * 40000) / CAP_MP3;
    return `<div class="prep-cd">${cdr(lleno, 0, "medio", "", `CD ${d.number}`)}<span><b>CD ${d.number}</b> ${hechas.length} de ${d.items.length}</span></div>`;
  }).join("");
  // La pausa de YouTube también cuenta: hasta que pase no avanza nada
  const pausa = Math.max(0, (S.esperaHasta - Date.now()) / 1000);
  const left = (S.done ? (Date.now() - S.t0 - S.pausado) / S.done * (total - S.done) / 1000 : 0) + pausa;
  $("prog-q").textContent = left > 30 ? `Quedan unos ${Math.ceil(left / 60)} min.` : "";
  $("prog-b").setAttribute("aria-valuemax", total); $("prog-b").setAttribute("aria-valuenow", S.done);
  $("prog-b").firstChild.style.width = `${(S.done / Math.max(1, total)) * 100}%`;
  const fila = (i) => {
    const e = S.status[i], t = pista(i), fallo = e === "Error", act = ACTIVA[e], espera = e === "Esperando";
    const txt = fallo ? "Falló" : espera ? (S.esperaHasta > Date.now() ? "Esperando a YouTube" : "Se reintentará") : act ? `${e}…` : "En espera";
    return `<li class="${fallo ? "fallo" : espera ? "espera" : act ? "ahora" : ""}"><span class="n">${i}</span>
      <span class="t">${esc(t.title)}<em>${esc(t.artist)}</em>${(fallo || espera) && S.errors[i] ? `<span class="motivo">${esc(motivoAmable(S.errors[i]))}</span>` : ""}</span>
      <span class="est ${fallo ? "fallo" : espera ? "espera" : act ? "activa" : ""}"><i aria-hidden="true"></i>${txt}</span></li>`;
  };
  $("canc").innerHTML = pend.map(fila).join("");
  const abierto = $("listas").open;
  $("listas").hidden = !listas.length;
  $("listas").innerHTML = `<summary><span class="ok" aria-hidden="true">${TICK}</span>
    <span class="t"><strong>${canc(listas.length)} ya ${listas.length === 1 ? "preparada" : "preparadas"}</strong></span>
    <span class="ver">Ver ${listas.length === 1 ? "la" : `las ${listas.length}`} <svg class="flecha" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 6l4 4 4-4"/></svg></span></summary>
    <ul class="canc num">${listas.map((i) => `<li><span class="n">${i}</span><span class="t">${esc(pista(i).title)}<em>${esc(pista(i).artist)}</em></span><span class="est"><i aria-hidden="true" style="background:var(--acento);border-color:var(--acento)"></i>Lista</span></li>`).join("")}</ul>`;
  $("listas").open = abierto;
  const n = S.discos.length;
  if (!$("pie-prep").dataset.cancelando) $("pie-prep").innerHTML = `<strong>Después:</strong> grabar los CD. Ten a mano ${n} CD-R ${n === 1 ? "virgen" : "vírgenes"}.`;
}
// Un único texto por motivo (lo manda Python como código): rate, forbidden, bot o retry (segundo intento)
function textoEspera(motivo, t) {
  if (motivo === "retry") return `Volviendo a intentar las que YouTube frenó dentro de ${t}. No hace falta que hagas nada.`;
  const por = motivo === "bot" ? "Pide comprobar que no eres un robot"
    : motivo === "forbidden" ? "No deja descargar ahora mismo" : "Ha frenado las descargas por ir muy seguidas";
  const extra = motivo === "bot" && S.browsers.length && !S.cookies ? " Si se repite, en Ajustes elige el navegador con el que entras en YouTube." : "";
  return `Esperando a YouTube (${t}). ${por}; se reanudan solas, no hace falta que hagas nada.${extra}`;
}
// «Comprobar otra vez» en el aviso de la sesión del navegador (p. ej. tras cerrar Opera GX)
async function recomprobarSesion() {
  const b = $("aviso-prep-b"); if (!S.cookies || b.disabled) return;
  b.disabled = true; b.textContent = "Comprobando…";
  try {
    const r = await S.api.check_browser(S.cookies);
    if (r.ok) { S.avisoPrep = ""; tell("Sesión del navegador", `${r.message} Las próximas descargas ya la usan.`); }
    else S.avisoPrep = r.message;
  } finally { b.disabled = false; b.textContent = "Comprobar otra vez"; renderEspera(); }
}
// «Esperando a YouTube (1:20)»: cuenta atrás mientras YouTube frena las descargas
let relojEspera = null;
function renderEspera() {
  const quedan = Math.ceil((S.esperaHasta - Date.now()) / 1000);
  const activa = S.busy && !S.burning && S.esperaHasta > 0;
  $("espera").hidden = !activa;
  if (activa) $("espera-t").textContent = quedan > 0 ? textoEspera(S.esperaMotivo, reloj(quedan))
    : "Reintentando las canciones que YouTube frenó…";
  // Aviso durante la preparación (p. ej. «Cierra Opera GX…»): se ve hasta que acaba
  $("aviso-prep").hidden = !(S.busy && !S.burning && S.avisoPrep);
  $("aviso-prep-t").textContent = S.avisoPrep;
  $("aviso-prep-b").hidden = !S.cookies;
  if (activa && quedan > 0 && !relojEspera) relojEspera = setInterval(() => {
    if (estadoDiscos() !== "preparando" || S.esperaHasta <= Date.now()) { clearInterval(relojEspera); relojEspera = null; }
    if (estadoDiscos() === "preparando") renderPreparando();
  }, 1000);
}

const siguienteDisco = () => (S.discos.find((d) => !S.burned.has(d.number)) || {}).number;
function renderGrabar() {
  const sinGrab = !S.canBurn || !S.drives.length, sig = siguienteDisco();
  const n = S.discos.length, est = estadoDiscos();
  // Protagonista: el disco que se graba ahora (o el siguiente)
  const actual = S.discos.find((d) => d.number === (S.burning ? S.burnDisc : sig)) || S.discos[n - 1];
  if (actual) {
    const pct = Math.round(S.burnFrac * 100);
    $("grab-cdr").outerHTML = cdr(llenoDe(actual), S.burning ? S.burnFrac * llenoDe(actual) : 0, "grande" + (S.burning ? " vivo" : ""),
      S.col.name, n > 1 ? `CD ${actual.number}/${n}` : "")
      .replace('<span class="cdr', '<span id="grab-cdr" class="cdr');
    if (window.ANIM && ANIM.laser) ANIM.laser(S.burning ? { frac: S.burnFrac, lleno: llenoDe(actual), disco: actual.number,
      pistas: actual.items.map((i) => (pista(i) || {}).seconds || 0) } : null);  // anim/grabar.js
    $("h-grab").textContent = S.burning ? `Grabando el CD ${actual.number}${n > 1 ? ` de ${n}` : ""}`
      : !S.canBurn ? (n === 1 ? "Tu CD está preparado" : `Tus ${n} CD están preparados`)
      : sinGrab && S.drivesLeidas ? "Conecta una grabadora"
      : `Mete un CD-R virgen para el CD ${actual.number}${n > 1 ? ` de ${n}` : ""}`;
    $("grab-sub").textContent = !S.canBurn
      ? "Desde aquí solo se puede grabar en Windows. Graba la carpeta de cada disco con tu programa de grabación."
      : `${S.col.name}: ${canc(actual.items.length)}, ${minutos(actual.seconds)} min.${S.burning ? "" : sinGrab && S.drivesLeidas
        ? " No se encuentra ninguna grabadora: conéctala y pulsa «Buscar de nuevo»." : " Después pulsa «Grabar» abajo a la derecha."}`;
    $("grab-vivo").hidden = !S.burning;
    if (S.burning) {
      $("grab-pct").textContent = `${pct} %`;
      const pasado = Date.now() - S.burnT0;
      $("grab-fin").textContent = S.burnFrac > 0.03 && S.burnT0 ? `Termina hacia las ${hora(Date.now() + pasado / S.burnFrac * (1 - S.burnFrac))}` : "Calculando cuánto falta…";
      $("grab-barra").setAttribute("aria-valuenow", pct);
      $("grab-barra").setAttribute("aria-label", `Grabando el CD ${actual.number}`);
      $("grab-barra").firstChild.style.width = `${pct}%`;
      $("grab-ahora").textContent = S.burnText || "Grabando…";
    }
  }
  $("discos").innerHTML = S.discos.map((d) => {
    const cab = `<b>CD ${d.number}: ${canc(d.items.length)}, ${minutos(d.seconds)} min</b>`;
    const espera = S.burning ? ` title="Espera a que acabe el CD ${S.burnDisc}"` : "";
    const off = S.busy || sinGrab ? " disabled" : "";
    if (S.burning && d.number === S.burnDisc) return `<li class="disco vivo" aria-current="true">${cdr(llenoDe(d), S.burnFrac * llenoDe(d), "mini", "", d.number)}
        <span class="t">${cab}<span class="ahora">Grabando ahora, ${Math.round(S.burnFrac * 100)} %</span></span></li>`;
    if (S.burned.has(d.number)) return `<li class="disco hecho">${cdr(llenoDe(d), llenoDe(d), "mini", "", d.number)}
      <span class="t">${cab}<span class="ok">${TICK16}Grabado</span></span>
      <button type="button" class="btn" data-grabar="${d.number}"${off}${espera}>Grabar otra copia</button></li>`;
    const esSig = sig === d.number && !S.burning;
    return `<li class="disco${esSig ? " sig" : ""}">${cdr(llenoDe(d), 0, "mini", "", d.number)}
      <span class="t">${cab}<span>${S.burning ? `Podrás grabarlo cuando acabe el CD ${S.burnDisc}.` : esSig ? "Es el siguiente." : "Listo para grabar."}</span></span>
      <button type="button" class="btn" data-grabar="${d.number}"${off}${espera}>${sinGrab && S.canBurn && S.drivesLeidas ? "Sin grabadora" : `Grabar CD ${d.number}`}</button></li>`;
  }).join("");
  $("aviso-grab").hidden = !S.avisoGrab || S.burning; $("aviso-grab").textContent = S.avisoGrab;
  renderFaltan(est);
  renderOir();
  // Pie: siempre lleva la acción principal
  const b = $("grabar-sig");
  b.hidden = !S.canBurn;
  b.classList.toggle("sin", sinGrab && S.drivesLeidas);
  b.textContent = S.burning ? `Grabando el CD ${S.burnDisc}…` : sinGrab ? (S.drivesLeidas ? "Sin grabadora" : "Buscando la grabadora…") : sig ? `Grabar CD ${sig}` : "Grabar";
  b.disabled = S.busy || sinGrab || !sig;
  b.dataset.grabar = sig || "";
  $("open-folder").className = S.canBurn ? "btn" : "btn primario grande";
  $("open-folder").textContent = S.canBurn ? "Abrir la carpeta" : "Abrir la carpeta de los discos";
  $("pie-grab").innerHTML = S.burning
    ? (S.burnDisc < n ? `<strong>Siguiente:</strong> cuando acabe, saca el CD ${S.burnDisc} y mete un CD-R virgen para el CD ${S.burnDisc + 1}.` : "<strong>Último disco.</strong> Cuando acabe, ya puedes llevártelos al coche.")
    : !S.canBurn ? "Graba la carpeta de cada disco con tu programa de grabación."
    : sinGrab && S.drivesLeidas ? "<strong>Sin grabadora:</strong> conéctala y pulsa «Buscar de nuevo», a la derecha."
    : sig ? `<strong>Siguiente:</strong> mete un CD-R virgen y pulsa «Grabar CD ${sig}».` : "";
}
function renderFaltan(est) {
  const nf = S.failed.length;
  renderPropios();  // «Usar un archivo mío…» en cada canción que falta (también si no se preparó ninguna)
  $("faltan-caja").hidden = !nf;
  if (!nf) return;
  const nombres = S.failed.slice(0, 3).map((i) => `«${pista(i).title}»`).join(", ");
  // El motivo más repetido, siempre a la vista y sin códigos (registro.txt guarda el error exacto de cada una)
  const cuenta = new Map();
  for (const i of S.failed) { const m = motivoAmable(S.errors[i]); cuenta.set(m, (cuenta.get(m) || 0) + 1); }
  let [motivo, veces] = [...cuenta].sort((a, b) => b[1] - a[1])[0];
  // Si YouTube las ha frenado, su sesión en un navegador de este PC suele bastar
  const bloqueadas = S.failed.some((i) => S.blocked.has(i));
  $("sesion").hidden = !(bloqueadas && S.browsers.length);
  if (!$("sesion").hidden) motivo = motivo.replace(/ En Ajustes.*$/, "")
    + " Elige el navegador en el que entras en YouTube y pulsa «Usar su sesión y reintentar».";
  const cuantas = est === "nada" ? (nf === 1 ? "No se pudo preparar la canción" : `No se pudo preparar ninguna de las ${nf} canciones`)
    : nf === 1 ? "Falta 1 canción" : `Faltan ${nf} canciones`;
  $("faltan").textContent = `${cuantas}: ${nombres}${nf > 3 ? "…" : "."} `
    + (motivo ? `${nf > 1 && veces > 1 ? (veces === nf ? "Todas: " : `${veces} de ellas: `) : ""}${motivo}` : "");
  // Detalle exacto, plegado
  const crudos = S.failed.filter((i) => S.errors[i] && S.errors[i] !== motivoAmable(S.errors[i]));
  $("faltan-det").hidden = !crudos.length;
  $("faltan-det-l").innerHTML = crudos.map((i) => `<li><b>${esc(pista(i).title)}</b>: ${esc(S.errors[i])}</li>`).join("");
  if (!$("sesion").hidden && $("nav").options.length !== S.browsers.length) {
    $("nav").replaceChildren(...S.browsers.map((b) => Object.assign(document.createElement("option"), { value: b.value, textContent: b.name })));
    if (S.browsers.some((b) => b.value === S.cookies)) $("nav").value = S.cookies;
  }
  $("usar-nav").disabled = $("nav").disabled = S.busy;
  const grab = S.discos.filter((d) => S.burned.has(d.number)).map((d) => `CD ${d.number}`);
  if (grab.length) $("faltan").textContent += ` ${grab.length === 1 ? `El ${grab[0]} ya está grabado y no se tocará` : `Los ${grab.join(" y ")} ya están grabados y no se tocarán`}: lo que recuperes irá a los CD sin grabar o a uno nuevo.`;
  $("reintentar").textContent = nf === 1 ? "Reintentar" : `Reintentar las ${nf}`;
  $("reintentar").className = "btn";
  $("reintentar").hidden = est === "nada";  // en «nada» la acción principal va en el pie
  $("reintentar").disabled = $("reintentar-pie").disabled = S.busy;
  $("reintentar-pie").textContent = $("reintentar").textContent;
}
// Todos los CD grabados: el momento de éxito
function renderHecho() {
  const n = S.discos.length;
  const nc = S.discos.reduce((a, d) => a + d.items.length, 0), seg = S.discos.reduce((a, d) => a + d.seconds, 0);
  const portada = S.cov.estado === "lista" && S.cov.fronts[S.cov.fi] ? S.cov.fronts[S.cov.fi].img : (S.col.cover || "");
  $("exito-discos").innerHTML = S.discos.slice(0, 4).map((d) => cdr(llenoDe(d), llenoDe(d), "medio", "", `CD ${d.number}`)).join("")
    + (portada ? `<span class="exito-caja"><img src="${esc(portada)}" alt=""></span>` : "")
    + `<span class="exito-ok">${TICK16}</span>`;
  $("h-hecho").textContent = n === 1 ? "Tu CD está listo para el coche" : `Tus ${n} CD están listos para el coche`;
  $("exito-sub").textContent = `${S.col.name}: ${canc(nc)}, ${largo(seg)}.`;
  const t1 = S.discos[0] && pista(S.discos[0].items[0]);
  if (window.ANIM && ANIM.final && t1) ANIM.final({ clave: `${S.col.name}|${S.prepN || 0}|${n}`, titulo: t1.title, artista: t1.artist, discos: n });  // anim/final.js
  const nf = S.failed.length;
  $("exito-falta").hidden = !nf;
  if (nf) {
    const t = pista(S.failed[0]);
    $("exito-falta-t").textContent = nf === 1 ? `Falta «${t ? t.title : "1 canción"}», que no se pudo preparar.` : `Faltan ${nf} canciones que no se pudieron preparar.`;
    $("exito-reintentar").textContent = nf === 1 ? "Buscarla otra vez" : "Buscarlas otra vez";
    $("exito-reintentar").disabled = S.busy;
  }
  $("exito-copia").innerHTML = `¿Necesitas otra copia? ${S.discos.map((d) =>
    `<button type="button" class="btn sm" data-grabar="${d.number}" ${S.busy || !S.drives.length ? "disabled" : ""}>Grabar otra del CD ${d.number}</button>`).join(" ")}`;
}

function enlazarDiscos() {
  $("tipos").addEventListener("change", async (ev) => {
    if (S.busy || ev.target.value === S.mode) return;
    S.mode = ev.target.value === "mp3" ? "mp3" : "audio"; S.prepared = false; S.burned.clear();
    await S.api.set_options(S.mode, S.normalize); replan();
  });
  $("normalize").addEventListener("change", async () => {
    S.normalize = $("normalize").checked; S.prepared = false; S.burned.clear();
    await S.api.set_options(S.mode, S.normalize); render();
  });
  $("prepare").addEventListener("click", prepare);
  $("reintentar").addEventListener("click", () => prepare(true));
  $("reintentar-pie").addEventListener("click", () => prepare(true));
  // Lo recuperado va a un CD nuevo: los grabados no se tocan
  $("exito-reintentar").addEventListener("click", () => prepare(true));
  $("exito-otra").addEventListener("click", () => { irA("lista"); $("url").select(); $("url").focus(); });
  $("usar-nav").addEventListener("click", async () => {
    const c = S.api.check_browser ? await S.api.check_browser($("nav").value) : { ok: true };
    if (!c.ok) return tell("No se puede usar esa sesión", c.message);
    const r = await S.api.use_browser($("nav").value);
    if (r.ok) { S.cookies = $("nav").value; prepare(true); }
    else if (r.message) tell("Espera un momento", r.message);
  });
  $("cancel").addEventListener("click", () => {
    S.api.cancel(); $("pie-prep").dataset.cancelando = "1";
    $("pie-prep").textContent = "Cancelando: se terminan las canciones en curso…";
  });
  // Un único sitio para cambiar el tipo o el volumen con algo preparado: «Cambiar el tipo o el volumen»
  $("cambiar").addEventListener("click", descartarPreparado);
  $("open-folder").addEventListener("click", () => S.api.open_folder());
  $("buscar").addEventListener("click", loadDrives);
  $("comprobar").addEventListener("click", comprobar);
  $("velocidad").addEventListener("change", async () => { S.burnSpeed = +$("velocidad").value; await S.api.set_burn_speed(S.burnSpeed); });
  $("discos").addEventListener("click", (ev) => { const b = ev.target.closest("[data-grabar]"); if (b) burn(+b.dataset.grabar); });
  $("exito-copia").addEventListener("click", (ev) => { const b = ev.target.closest("[data-grabar]"); if (b) burn(+b.dataset.grabar); });
  $("grabar-sig").addEventListener("click", () => { const k = +$("grabar-sig").dataset.grabar; if (k) burn(k); });
  $("exito-caratula").addEventListener("click", () => irA("caratula"));
  $("exito-carpeta").addEventListener("click", () => S.api.open_folder());
}

// Volver a «Elegir» descarta lo preparado (y, si hay CD grabados, deja de contar con ellos): se pregunta
async function descartarPreparado() {
  if (S.busy) return false;
  if (S.prepared) {
    const nb = S.burned.size;
    const texto = nb ? `Habrá que volver a preparar las canciones. ${nb === 1 ? "El CD grabado no cambia, pero" : "Los CD grabados no cambian, pero"} ListaCD dejará de contar con ${nb === 1 ? "él" : "ellos"} y repartirá todo de nuevo.`
      : "Habrá que volver a preparar las canciones (lo ya descargado no se pierde).";
    if (!(await ask("¿Cambiar el tipo o el volumen?", texto, "Cambiar", "Cancelar"))) return false;
  }
  S.prepared = false; S.burned.clear(); S.failed = []; S.avisoGrab = ""; render();
  return true;
}
window.descartarPreparado = descartarPreparado;

// ------------------------------------------- archivos propios y sesión del navegador
// En «Grabar», cada canción que falta se puede sacar de un archivo del PC («Usar un archivo mío…»)
function renderPropios() {
  const caja = $("propios-caja"), faltan = S.failed.filter((i) => pista(i));
  caja.hidden = !faltan.length;
  if (!faltan.length) return;
  // Con más de 5, plegadas (se abren con un clic); el usuario decide después
  const det = $("propios-det"), sum = $("propios-sum"), muchas = faltan.length > 5;
  if (det._n !== faltan.length) { det._n = faltan.length; det.open = !muchas; }
  sum.hidden = !muchas;
  if (!muchas) det.open = true;
  sum.textContent = `Ver las ${faltan.length} canciones que faltan`;
  $("propios").innerHTML = faltan.map((i) => {
    const mio = S.propios[i];
    return `<li><span class="t">${i}. ${esc(pista(i).title)} <em>· ${esc(pista(i).artist)}</em>${mio ? ` <span class="mio">· usará «${esc(mio)}»</span>` : ""}</span>
      <button type="button" class="btn" data-propio="${i}"${S.busy ? " disabled" : ""}>${mio ? "Cambiar archivo…" : "Usar un archivo mío…"}</button></li>`;
  }).join("");
}
async function usarArchivo(i) {
  if (S.busy || !S.api.choose_file) return;
  const r = await S.api.choose_file(i);
  if (r && r.ok) { S.propios[i] = r.name; render(); }
  else if (r && r.message) tell("No se puede usar ese archivo", r.message);
}
async function comprobarSesion() {
  const out = $("s-cookies-r"), b = $("s-cookies-check");
  out.className = "ayuda"; out.textContent = "Comprobando…"; b.disabled = true;
  try {
    const r = await S.api.check_browser($("s-cookies").value);
    out.textContent = r.message; out.className = "ayuda " + (r.ok ? "ok" : "mal");
  } finally { b.disabled = false; }
}
function enlazarRobustez() {
  $("propios").addEventListener("click", (ev) => { const b = ev.target.closest("[data-propio]"); if (b) usarArchivo(+b.dataset.propio); });
  $("s-cookies-check").addEventListener("click", comprobarSesion);
  $("aviso-prep-b").addEventListener("click", recomprobarSesion);
  $("s-cookies").addEventListener("change", () => { $("s-cookies-r").textContent = ""; });
}
window.usarArchivo = usarArchivo;

// ============================================================== general
// Al repintar con innerHTML se pierde el foco: se guarda qué control lo tenía y se devuelve
function claveFoco() {
  const a = document.activeElement;
  if (!a || !a.dataset) return null;
  if (a.dataset.i) return `#filas input[data-i="${a.dataset.i}"]`;
  if (a.dataset.duda) return `#duda input[data-duda="${a.dataset.duda}"][value="${a.value}"]`;
  return null;
}
function render() {
  const foco = claveFoco();
  pintar();
  if (foco) { const e = document.querySelector(foco); if (e && e !== document.activeElement) e.focus(); }
}
// El progreso también en el título de la ventana: se ve en la barra de tareas de Windows
function tituloVentana() {
  const est = S.col ? estadoDiscos() : "";
  document.title = S.burning ? `${Math.round(S.burnFrac * 100)} % grabando el CD ${S.burnDisc}, ListaCD`
    : est === "preparando" ? `${S.total ? `${Math.round((S.done / S.total) * 100)} % ` : ""}preparando (${S.done} de ${S.total || "?"}), ListaCD`
    : est === "hecho" ? "CD listos, ListaCD" : "ListaCD";
}
function pintar() {
  if (S.pestaña === "discos" && !puedeDiscos()) S.pestaña = "lista";
  for (const p of PESTAÑAS) {
    $(`v-${p}`).hidden = S.pestaña !== p;
    $(`tab-${p}`).setAttribute("aria-selected", String(S.pestaña === p));
  }
  $("tab-discos").disabled = !puedeDiscos();
  $("tab-discos").title = puedeDiscos() ? "" : S.cargando ? "Espera a que termine de cargar" : "Carga una lista primero";
  $("tab-discos-por").textContent = puedeDiscos() ? "" : ` (${$("tab-discos").title.toLowerCase()})`;
  renderLista(); renderDiscos(); renderCaratula(); tituloVentana();
}

async function loadDrives() {
  if (!S.canBurn) return render();
  S.drives = await S.api.drives(); S.drivesLeidas = true;
  const sel = $("drive"), prev = sel.value; sel.replaceChildren();
  for (const d of S.drives) { const o = document.createElement("option"); o.value = d.id; o.textContent = d.name; sel.append(o); }
  if (S.drives.some((d) => d.id === prev)) sel.value = prev;
  render();
  if (S.drives.length && !S.busy) comprobar();
}
const unidad = () => $("drive").value || (S.drives[0] && S.drives[0].id) || "";

function errorCarga(msg) {
  S.cargando = null;
  if (S.col) { render(); return tell("No se pudo cargar", msg); }
  $("l-error").hidden = false; $("l-error-t").textContent = " " + msg;
  $("url").setAttribute("aria-invalid", "true");
  render();
}
async function load(ev, append = false, confirmado = false) {
  ev && ev.preventDefault();
  const escrito = $("url").value.trim();
  const url = S.pegadoRaw && S.pegadoRaw.replace(/[\r\n]+/g, "") === escrito.replace(/[\r\n]+/g, "") ? S.pegadoRaw : escrito;
  if (S.busy || S.cargando) return;
  if (!url) { $("url").focus(); return; }
  if (S.col && !append && !confirmado && !(await ask("¿Cambiar de lista?", `Se perderán los cambios en «${S.col.name}».`, "Cambiar de lista"))) return;
  S.cargando = append ? "add" : "load";
  $("l-error").hidden = true; $("url").removeAttribute("aria-invalid");
  $("l-cargando-t").textContent = "Leyendo la lista…"; $("l-cargando-b").style.width = "30%";
  if (S.col) $(append ? "add" : "load").textContent = append ? "Añadiendo…" : "Cargando…";
  render();
  const r = await S.api.load(url, append);
  if (!r.ok) errorCarga(r.error);
}
// Algo pegado: sin lista, se carga; con lista, se pregunta si añadirlo o empezar otra
// ¿Es algo que se puede cargar? Enlaces de Spotify o YouTube Music, o canciones escritas «Artista - Canción»
const cargable = (t) => /spotify|music\.youtube|youtube\.com\/(playlist|browse)/i.test(t) || /\S\s[-–—]\s\S/.test(t);
async function pegado(t) {
  S.pegadoRaw = t.trim();  // con sus saltos de línea (el campo los quita): una canción por línea
  $("url").value = t.trim();
  if (S.busy || S.cargando) return;
  if (!S.col) return load();
  const varias = (t.match(/track[/:]/g) || []).length > 1 || /\n/.test(t.trim());
  const añadir = await ask(varias ? "Canciones pegadas" : "Enlace pegado",
    `¿Las añades a «${S.col.name}» o empiezas una lista nueva?`, "Añadir a esta lista", "Empezar una nueva");
  if (añadir) return load(null, true);
  if ($("dlg-msg").returnValue === "cancel") load(null, false, true); // «Empezar una nueva» (Esc no hace nada)
}
async function readDisc(paraCaratula = false) {
  if (S.busy || S.cargando) return;
  S.leerParaCaratula = paraCaratula === true;
  if (S.col && !(await ask("¿Leer un CD?", `Se perderán los cambios en «${S.col.name}».`, "Leer el CD"))) return;
  S.cargando = "read"; $("l-cargando-t").textContent = "Leyendo el CD…"; render();
  const r = await S.api.read_disc(unidad());
  if (!r.ok) { S.cargando = null; render(); tell("No se puede leer el CD", r.error); }
}
// conservar = «Reintentar»: los CD ya grabados no se tocan (lo recuperado va a los demás o a un CD nuevo)
async function prepare(conservar = false) {
  const fuera = excluidas();
  const grabados = conservar === true ? S.discos.filter((d) => S.burned.has(d.number)) : [];
  if (!(await S.api.start(fuera, LISTAS.orden, LISTAS.fijas, grabados.map((d) => d.number)))) return;
  empezoPreparar(fuera, grabados);
}
// También la llama extras.js cuando empieza sola una preparación programada («Preparar más tarde»)
function empezoPreparar(fuera, grabados = []) {
  const yaGrabadas = grabados.flatMap((d) => d.items);
  S.busy = true; S.prepared = false; S.status = {}; S.errors = {}; S.failed = []; S.esperaHasta = 0;
  if (!grabados.length) S.burned.clear();
  for (const i of yaGrabadas) S.status[i] = "Lista";
  S.t0 = Date.now(); S.done = 0; S.total = S.col.tracks.length - fuera.length - yaGrabadas.length; S.pausado = 0;
  S.avisoPrep = ""; S.avisoGrab = ""; S.esperaMotivo = ""; renderEspera();
  delete $("pie-prep").dataset.cancelando;
  S.pestaña = "discos"; render();
}
window.prepare = prepare; // para la demostración (tools/web_demo.js)
async function burn(n) {
  const drive = unidad();
  if (!drive) return tell("Falta la grabadora", "Conecta la grabadora de CD y pulsa «Buscar de nuevo».");
  const chk = await S.api.check_disc(n, drive);
  const d = S.discos.find((x) => x.number === n);
  let erase = false;
  if (!chk.ok && chk.erasable) {
    erase = await ask("Borrar el CD-RW", `${chk.message} Se borrará lo que tiene y se grabarán ${canc(d.items.length)} (${minutos(d.seconds)} min). No se puede deshacer.`,
      "Borrar y grabar");
    if (!erase) return;
  } else if (!chk.ok) return tell("Todavía no se puede grabar", chk.message);
  if (!erase && !(await ask(`Grabar el CD ${n}`,
    `${chk.message} Se grabarán ${canc(d.items.length)} (${minutos(d.seconds)} min) a ${S.burnSpeed ? `${Math.round(S.burnSpeed / 75)}x` : "la velocidad que elija la grabadora"}${$("expulsar").checked ? " y se expulsará al terminar" : ""}. Tarda unos minutos; no cierres ListaCD mientras tanto.`,
    `Grabar el CD ${n}`))) return;
  if (await S.api.burn(n, drive, erase, $("expulsar").checked, S.burnSpeed)) {
    S.busy = S.burning = true; S.burnDisc = n; S.burnFrac = 0; S.burnT0 = Date.now(); S.burnText = "Preparando la grabación…";
    render();
    if (window.ANIM && ANIM.bandejaEntra) ANIM.bandejaEntra();  // anim/grabar.js
  }
}

// ============================================================ 3. CARÁTULA
// Cambia al volver a preparar (S.prepN) o, sin preparar, al cambiar qué canciones entran: la trasera
// lleva siempre las canciones exactas del CD
const claveCov = () => (S.col ? `${S.col.name}|${S.prepared ? `${S.prepN || 0}|${$("cov-disc").value}` : excluidas().join(",")}` : null);
async function entrarCaratula() {
  const info = await S.api.cover_info();
  const sel = $("cov-disc"), prev = sel.value, varios = info.discs > 1;
  sel.replaceChildren();
  if (varios) for (let n = 1; n <= info.discs; n++) {
    const o = document.createElement("option"); o.value = String(n); o.textContent = `CD ${n} de ${info.discs}`; sel.append(o);
  }
  if (varios && prev && +prev <= info.discs) sel.value = prev;
  sel.hidden = $("cov-disc-l").hidden = !varios;
  // Con una lista cargada, se rellena y se busca sola (una vez por lista y disco)
  if (info.loaded && S.cov.rellenada !== S.col.name) {
    $("cov-artist").value = info.artist; $("cov-title").value = info.title; S.cov.rellenada = S.col.name;
  }
  if (info.loaded && S.cov.auto !== claveCov() && S.cov.estado !== "buscando") { S.cov.auto = claveCov(); buscarCaratula(); }
  else render();
}
async function buscarCaratula(ev) {
  ev && ev.preventDefault();
  if (S.cov.estado === "buscando") return;
  const artist = $("cov-artist").value.trim(), title = $("cov-title").value.trim();
  if (!S.col && !artist && !title) return $("cov-artist").focus();
  const r = await S.api.cover_search(artist, title, +($("cov-disc").hidden ? 0 : $("cov-disc").value), excluidas());
  if (!r.ok) return tell("No se puede buscar", r.message);
  S.cov.estado = "buscando";
  $("cov-buscando-t").textContent = title ? `Buscando la carátula de «${title}»…` : "Buscando la carátula…";
  render();
}
function renderPieza(lado, ops, i) {
  const op = ops[i];
  $(`cov-${lado}-img`).src = op ? op.img : "";
  $(`cov-${lado}-img`).alt = op ? `${lado === "front" ? "Delantera" : "Trasera"}: ${op.label}` : "";
  $(`cov-${lado}-n`).textContent = op ? `${i + 1} de ${ops.length}: ${op.label}` : "";
  $(`cov-${lado}-prev`).disabled = i <= 0; $(`cov-${lado}-next`).disabled = i >= ops.length - 1;
  $(`cov-${lado}-src`).innerHTML = op ? esc(op.nota) + (op.aviso ? `<span class="aviso-img">${esc(op.aviso)}</span>` : "") : "";
}
function renderCaratula() {
  const c = S.cov, v = $("v-caratula");
  v.dataset.estado = c.estado;
  $("cov-search").disabled = c.estado === "buscando";
  $("cov-search").textContent = c.estado === "buscando" ? "Buscando…" : "Buscar";
  $("cov-read-ayuda").hidden = !S.canBurn;
  $("cov-mia").hidden = !S.col;
  $("cov-mia").disabled = c.estado === "buscando";
  $("cov-error-t").textContent = c.error;
  $("cov-pdf").disabled = c.estado !== "lista";
  $("cov-label-pdf").disabled = c.estado !== "lista" || !!c.etOcupada;
  if (c.estado !== "lista") return;
  renderPieza("front", c.fronts, c.fi); renderPieza("back", c.backs, c.bi);
  renderEstilos(); pedirEtiqueta();
  $("cov-avisos").innerHTML = c.warnings.map((w) => `<li>${esc(w)}</li>`).join("");
}
async function guardarCaratula() {
  const b = $("cov-pdf"); if (b.disabled) return;
  b.disabled = true; b.textContent = "Guardando…";
  const r = await S.api.cover_pdf(S.cov.fi, S.cov.bi);
  b.textContent = "Imprimir la carátula"; render();
  if (r.ok) tell("Carátula guardada", r.message); else tell("No se pudo guardar", r.message);
}
// ------------------------------------------- estilos, portada con IA y etiqueta del disco
// Galería de delanteras (estilos generados, originales, IA): se elige con un clic
function renderEstilos() {
  const c = S.cov, g = $("cov-estilos");
  g.hidden = c.fronts.length < 2;
  if (g._fronts !== c.fronts) {
    g._fronts = c.fronts;
    g.innerHTML = c.fronts.map((op, i) => `<button type="button" role="radio" class="cov-estilo" data-fi="${i}"
      title="${esc(op.nota || op.label)}"><img src="${op.img}" alt=""><span>${esc(op.label)}</span></button>`).join("");
  }
  g.querySelectorAll("[data-fi]").forEach((b) => {
    const sel = +b.dataset.fi === c.fi;
    b.setAttribute("aria-checked", String(sel)); b.tabIndex = sel ? 0 : -1;
  });
  // IA: solo para listas propias o mezclas (un álbum que ya existe lleva su carátula original)
  $("cov-ia").hidden = c.oficial !== false;
  $("cov-ia-btn").disabled = !!c.iaOcupada;
  $("cov-ia-btn").lastChild.textContent = c.iaOcupada ? "Haciendo la portada… (hasta un minuto)" : "Generar con IA";
}
function elegirDelantera(i) {
  S.cov.fi = Math.max(0, Math.min(S.cov.fronts.length - 1, i)); render();
  const b = document.querySelector(`#cov-estilos [data-fi="${S.cov.fi}"]`); if (b) b.focus();
}
async function generarIA() {
  if (S.cov.iaOcupada || S.cov.estado !== "lista") return;
  const r = await S.api.cover_ai();
  if (!r.ok) {
    if (r.sinClave) {
      const ir = await ask("Falta la clave para la IA", r.message, "Conseguir una clave", "Ahora no");
      if (ir) S.api.open_url(r.web);
      return;
    }
    return tell("No se puede generar", r.message);
  }
  S.cov.iaOcupada = true; render();
}
const opcionesEtiqueta = () => ({
  texto: (document.querySelector('input[name="cov-et-texto"]:checked') || {}).value || "arco",
  agujero: +$("cov-et-agujero").value, guia: $("cov-et-guia").checked,
});
let relojEtiqueta = null;
// Vista previa de la etiqueta: se pide cuando cambian la delantera o las opciones (sin repetir)
function pedirEtiqueta() {
  if (!S.api.cover_label) return;
  const o = opcionesEtiqueta(), clave = `${S.cov.fronts.length}|${S.cov.fi}|${o.texto}|${o.agujero}|${o.guia}|${S.cov.version || 0}`;
  if (S.cov.etClave === clave) return;
  S.cov.etClave = clave;
  clearTimeout(relojEtiqueta);
  relojEtiqueta = setTimeout(async () => {
    const r = await S.api.cover_label(S.cov.fi, o.texto, o.agujero, o.guia, true);
    if (r && r.ok && S.cov.etClave === clave) $("cov-label-img").src = r.img;
  }, 200);
  // los ajustes de texto no aplican a la guía
  document.querySelectorAll('input[name="cov-et-texto"]').forEach((x) => { x.disabled = o.guia; });
}
async function guardarEtiqueta() {
  const b = $("cov-label-pdf"); if (b.disabled) return;
  const o = opcionesEtiqueta();
  S.cov.etOcupada = true; b.textContent = "Guardando…"; render();
  const r = await S.api.cover_label(S.cov.fi, o.texto, o.agujero, o.guia, false);
  S.cov.etOcupada = false; b.textContent = "Imprimir la etiqueta del disco"; render();
  if (r.ok) tell(o.guia ? "Guía guardada" : "Etiqueta guardada", r.message); else tell("No se pudo guardar", r.message);
}
function enlazarEtiqueta() {
  $("cov-estilos").addEventListener("click", (ev) => { const b = ev.target.closest("[data-fi]"); if (b) elegirDelantera(+b.dataset.fi); });
  $("cov-estilos").addEventListener("keydown", (ev) => {
    const paso = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key];
    if (paso) { ev.preventDefault(); elegirDelantera(S.cov.fi + paso); }
  });
  $("cov-ia-btn").addEventListener("click", generarIA);
  $("cov-label-pdf").addEventListener("click", guardarEtiqueta);
  $("cov-et-ranura-guia").addEventListener("click", () => {  // radios de ranura: mejor a rotulador
    const g = $("cov-et-guia"); if (!g.checked) { g.checked = true; g.dispatchEvent(new Event("change", { bubbles: true })); }
    g.focus();
  });
  for (const el of [...document.querySelectorAll('input[name="cov-et-texto"]'), $("cov-et-agujero"), $("cov-et-guia")])
    el.addEventListener("change", pedirEtiqueta);
}
window.generarIA = generarIA;

// Imagen propia (pegada, arrastrada o elegida): pasa a ser la opción 1 de esa pieza
async function imagenPropia(lado, datos) {
  if (S.cov.estado !== "lista") return tell("Primero busca la carátula", "Pulsa «Buscar» y después añade tu imagen.");
  const r = datos ? await S.api.cover_add_image(lado, datos) : await S.api.cover_paste(lado);
  if (!r.ok) return tell("No se pudo usar la imagen", r.message);
  Object.assign(S.cov, { fronts: r.fronts, backs: r.backs, version: (S.cov.version || 0) + 1 });
  S.cov[lado === "back" ? "bi" : "fi"] = 0;  // la otra pieza no cambia de número de opciones
  render();
}
const leerArchivo = (f) => new Promise((res) => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.readAsDataURL(f); });
function enlazarCaratula() {
  for (const lado of ["front", "back"]) {
    document.querySelector(`[data-pegar="${lado}"]`).addEventListener("click", () => imagenPropia(lado));
    document.querySelector(`[data-elegir="${lado}"]`).addEventListener("click", () => $(`cov-${lado}-file`).click());
    document.querySelector(`[data-google="${lado}"]`).addEventListener("click", () =>
      S.api.cover_google(lado, $("cov-artist").value.trim(), $("cov-title").value.trim()));
    $(`cov-${lado}-file`).addEventListener("change", async (ev) => {
      const f = ev.target.files[0]; ev.target.value = "";
      if (f) imagenPropia(lado, await leerArchivo(f));
    });
    const marco = $(`cov-${lado}-img`).parentElement;
    marco.addEventListener("dragover", (ev) => { ev.preventDefault(); marco.classList.add("soltar"); });
    marco.addEventListener("dragleave", () => marco.classList.remove("soltar"));
    marco.addEventListener("drop", async (ev) => {
      ev.preventDefault(); marco.classList.remove("soltar");
      const f = [...ev.dataTransfer.files].find((x) => x.type.startsWith("image/"));
      if (f) imagenPropia(lado, await leerArchivo(f));
      else tell("No se pudo usar la imagen", "Arrastra un archivo de imagen, o cópiala en el navegador y pulsa «Pegar imagen».");
    });
  }
  // Ctrl+V en la pestaña: si no se sabe a qué pieza va, se pregunta
  document.addEventListener("paste", async (ev) => {
    if (S.pestaña !== "caratula" || ev.target.matches("input")) return;
    const f = [...(ev.clipboardData ? ev.clipboardData.files : [])].find((x) => x.type.startsWith("image/"));
    ev.preventDefault();
    const zona = document.activeElement.closest && document.activeElement.closest("[data-lado]");
    let lado = zona ? zona.dataset.lado : null;
    if (!lado) {
      const delantera = await ask("Imagen pegada", "¿Dónde la pones?", "En la delantera", "En la trasera");
      if (!delantera && $("dlg-msg").returnValue !== "cancel") return;  // Esc: nada
      lado = delantera ? "front" : "back";
    }
    imagenPropia(lado, f ? await leerArchivo(f) : null);
  });

  $("cov-form").addEventListener("submit", buscarCaratula);
  $("cov-retry").addEventListener("click", () => buscarCaratula());
  $("cov-disc").addEventListener("change", () => buscarCaratula());
  $("cov-pdf").addEventListener("click", guardarCaratula);
  // «Usar mi lista»: el nombre de la lista y las portadas de sus canciones
  $("cov-mia").addEventListener("click", () => {
    if (!S.col) return;
    $("cov-artist").value = ""; $("cov-title").value = S.col.name; buscarCaratula();
  });
  // Ctrl+P: imprimir la carátula
  document.addEventListener("keydown", (ev) => {
    if (S.pestaña !== "caratula" || !(ev.ctrlKey || ev.metaKey) || ev.key.toLowerCase() !== "p") return;
    ev.preventDefault();
    if (S.cov.estado === "lista") guardarCaratula();
  });
  for (const [lado, k] of [["front", "fi"], ["back", "bi"]]) {
    const total = () => (lado === "front" ? S.cov.fronts : S.cov.backs).length;
    // Al llegar a un extremo la flecha se desactiva: el foco pasa a la otra para no perderse
    const mover = (d, otra) => {
      S.cov[k] = Math.min(total() - 1, Math.max(0, S.cov[k] + d)); render();
      if (document.activeElement.disabled || document.activeElement === document.body) $(`cov-${lado}-${otra}`).focus();
    };
    $(`cov-${lado}-prev`).addEventListener("click", () => mover(-1, "next"));
    $(`cov-${lado}-next`).addEventListener("click", () => mover(1, "prev"));
  }
}

// -------------------------------------------------------------------- eventos
function onEvent(e) {
  switch (e.type) {
    case "loaded": {
      const nuevaLista = S.cargando !== "add";
      S.col = e.collection; S.cargando = null; S.status = {}; S.errors = {}; S.failed = [];
      S.propios = {}; S.col.tracks.forEach((t, k) => { if (t.local) S.propios[k + 1] = t.local; });
      S.prepared = false; S.burned.clear(); S.coinc = {};
      if (nuevaLista) { S.desmarcadas.clear(); S.decision.clear(); S.recuperadas.clear(); S.dudaAbierta = null; }
      else $("url").value = "";
      if (nuevaLista) listasNueva(S.col.tracks.length); else listasAñadidas(S.col.tracks.length);
      // Al añadir, las decisiones de dudas que ya no existen se olvidan
      const ids = new Set(dudas().map((d) => d.id));
      for (const k of [...S.decision.keys()]) if (!ids.has(k)) S.decision.delete(k);
      S.quitadas = new Map(((S.col.duplicados || {}).quitadas || []).filter((q) => !S.recuperadas.has(q.index)).map((q) => [q.index, q]));
      $("l-error").hidden = true; $("url").removeAttribute("aria-invalid");
      S.pestaña = "lista";
      if (S.cargando === null && S.leerParaCaratula && S.col.kind === "disc") { S.pestaña = "caratula"; entrarCaratula(); }
      S.leerParaCaratula = false;
      replan(); break;
    }
    case "load_progress":
      $("l-cargando-t").textContent = `Leyendo ${e.done} de ${e.total}…`;
      $("l-cargando-b").style.width = `${Math.round((e.done / Math.max(1, e.total)) * 100)}%`;
      if (S.col) $(S.cargando === "add" ? "add" : "load").textContent = `Leyendo ${e.done} de ${e.total}…`;
      break;
    case "load_error":
      if (S.cargando === "read") { S.cargando = null; render(); tell("No se pudo leer el CD", e.message); }
      else errorCarga(e.message);
      break;
    case "track":
      S.status[e.index] = e.status; if (e.text) S.errors[e.index] = e.text;
      if (estadoDiscos() === "preparando") renderPreparando(); break;
    case "progress":
      S.done = e.done; S.total = e.total;
      if (estadoDiscos() === "preparando") renderPreparando();
      tituloVentana(); break;
    case "wait":  // YouTube frena: se espera `seconds` antes de reintentar (0 = se reanuda)
      if (S.esperaHasta > Date.now() && S.esperaDesde) S.pausado += Date.now() - S.esperaDesde;  // para el «Quedan…»
      S.esperaDesde = e.seconds > 0 ? Date.now() : 0;
      S.esperaHasta = e.seconds > 0 ? Date.now() + e.seconds * 1000 : 0; S.esperaMotivo = e.seconds > 0 ? e.motivo || "" : "";
      clearInterval(relojEspera); relojEspera = null;  // la cuenta atrás vuelve a contar desde este momento
      if (estadoDiscos() === "preparando") renderPreparando(); else renderEspera();
      break;
    case "notice":
      S.avisoPrep = e.text || ""; renderEspera(); break;
    case "match":  // qué vídeo se usa para cada canción («Revisa esta», ▶, «Otra versión…»)
      S.coinc[e.index] = e; break;
    case "job_done":
      S.busy = false; S.esperaHasta = 0; renderEspera();
      if (e.cancelled) { render(); break; }
      S.discos = e.discs; S.prepared = true; S.prepN = e.prep || (S.prepN || 0) + 1;
      S.burned = new Set(e.discs.filter((d) => d.burned).map((d) => d.number)); S.avisoGrab = e.aviso || "";
      S.failed = e.failed.map((f) => f.index);
      S.blocked = new Set(e.failed.filter((f) => f.blocked).map((f) => f.index));
      for (const f of e.failed) S.errors[f.index] = f.reason;
      render(); loadDrives();
      if (!S.discos.length) $("h-nada").focus();
      break;
    case "job_error":
      S.busy = false; S.esperaHasta = 0; renderEspera(); render(); tell("No se pudo preparar", e.message); break;
    case "burn_progress":
      S.burnFrac = e.frac; S.burnText = e.text; renderGrabar(); tituloVentana(); break;
    case "burn_done":
      S.busy = S.burning = false; S.burned.add(e.disc); S.discoEstado = null; render(); cargarHistorial();
      if (todosGrabados()) { $("h-hecho").focus(); break; }  // la pantalla de éxito ya lo dice
      {  // la bandeja sale expulsada (anim/grabar.js) y luego llega el aviso
        const aviso = () => ($("dlg-msg").open ? $("dlg-msg").addEventListener("close", () => setTimeout(aviso), { once: true })
          : tell(`CD ${e.disc} grabado`, e.more ? `Saca el disco, mete otro CD-R virgen y pulsa «Grabar CD ${e.disc + 1}».` : "Ya puedes llevártelo al coche."));
        if (window.ANIM && ANIM.bandejaSale && ANIM.bandejaSale(e.disc)) setTimeout(aviso, 1100); else aviso();
      }
      break;
    case "cover_ready":
      Object.assign(S.cov, { estado: "lista", fronts: e.fronts, backs: e.backs, warnings: e.warnings, fi: 0, bi: 0,
        oficial: e.oficial !== false, iaOcupada: false, version: (S.cov.version || 0) + 1 });
      render(); montarCaja(); break;
    case "cover_ai_ready":  // la portada con IA llega como primera delantera
      Object.assign(S.cov, { fronts: e.fronts, fi: 0, iaOcupada: false, version: (S.cov.version || 0) + 1 });
      render(); montarCaja(); break;
    case "cover_ai_error":
      S.cov.iaOcupada = false; render(); tell("No se pudo hacer la portada con IA", e.message); break;
    case "cover_error":
      Object.assign(S.cov, { estado: "error", error: e.message, auto: null }); render(); break;
    case "burn_error":
      S.busy = S.burning = false; render();
      tell(`No se pudo grabar el CD ${e.disc}`, e.message); break;
  }
  if (window.EXTRAS) window.EXTRAS.evento(e);  // sonidos, logros, bandeja (extras.js)
  if (window.ANIM && window.ANIM.evento) window.ANIM.evento(e);  // animaciones (anim/*.js)
}
// La carátula nueva se «monta» en su caja (anim/final.js), solo si se está mirando la pestaña
function montarCaja() {
  if (!window.ANIM || !ANIM.caja || S.pestaña !== "caratula" || S.cov.estado !== "lista") return;
  const f = S.cov.fronts[S.cov.fi], b = (S.cov.backs || [])[S.cov.bi];
  ANIM.caja({ delantera: f && f.img, trasera: b && b.img, version: `${claveCov()}|${S.cov.version}` });
}
async function pump() {
  try { for (const e of await S.api.poll()) onEvent(e); } catch (err) { console.error(err); }
  setTimeout(pump, 150);
}

// ------------------------------------------------------------------- ajustes
// Ajustes por secciones (navegación lateral): Básico, Sonido, Carátula e IA, Extras
const AJ_SECCIONES = ["basico", "sonido", "caratula", "extras"];
function ajustesIr(sec, foco = false) {
  for (const k of AJ_SECCIONES) {
    const t = $(`aj-t-${k}`), on = k === sec;
    t.setAttribute("aria-selected", String(on)); t.tabIndex = on ? 0 : -1;
    $(`aj-${k}`).hidden = !on;
  }
  if (foco) $(`aj-t-${sec}`).focus();
}
function enlazarAjustes() {
  const nav = document.querySelector(".aj-nav");
  nav.addEventListener("click", (ev) => { const t = ev.target.closest("[role=tab]"); if (t) ajustesIr(t.id.slice(5)); });
  nav.addEventListener("keydown", (ev) => {
    const k = AJ_SECCIONES.indexOf(ev.target.id.slice(5));
    const paso = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[ev.key];
    if (k < 0 || (!paso && !["Home", "End"].includes(ev.key))) return;
    ev.preventDefault();
    const n = ev.key === "Home" ? 0 : ev.key === "End" ? AJ_SECCIONES.length - 1 : (k + paso + AJ_SECCIONES.length) % AJ_SECCIONES.length;
    ajustesIr(AJ_SECCIONES[n], true);
  });
}
async function openSettings(sec) {
  ajustesIr(AJ_SECCIONES.includes(sec) ? sec : "basico");  // con el ratón llega el evento del clic
  const info = await S.api.init(); const s = info.settings;
  $("s-out").value = s.outputDir; $("s-id").value = s.clientId; $("s-secret").value = "";
  $("s-secret").placeholder = s.hasSecret ? "Guardado (déjalo vacío para no cambiarlo)" : "";
  $("s-discogs").value = ""; $("s-discogs-quitar").checked = false;
  $("s-discogs").placeholder = s.hasDiscogs ? "Guardada (déjala vacía para no cambiarla)" : "";
  $("s-discogs-quitar-l").hidden = !s.hasDiscogs;
  $("s-cookies").value = s.cookies; $("s-workers").value = String(s.workers); $("s-cookies-r").textContent = "";
  $("s-cover-web").checked = s.coverWeb !== false;
  S.iaProviders = info.iaProviders || [];
  $("s-ia-prov").innerHTML = S.iaProviders.map((p) => `<option value="${esc(p.value)}">${esc(p.name)}</option>`).join("");
  if (s.iaProvider) $("s-ia-prov").value = s.iaProvider;
  $("s-ia").value = ""; $("s-ia-quitar").checked = false;
  $("s-ia").placeholder = s.hasIaKey ? "Guardada (déjala vacía para no cambiarla)" : "";
  $("s-ia-quitar-l").hidden = !s.hasIaKey;
  $("s-ytdlp").textContent = info.ytdlp ? `Descargas con ${info.ytdlp}.` : "";
  showCache((await S.api.cache_info()).bytes);
  const d = $("dlg-settings"); d.returnValue = ""; d.showModal();
  d.addEventListener("close", async () => {
    if (d.returnValue !== "save") return;
    const r = await S.api.save_settings({ outputDir: $("s-out").value, clientId: $("s-id").value, clientSecret: $("s-secret").value,
      cookies: $("s-cookies").value, workers: $("s-workers").value,
      discogsToken: $("s-discogs").value, discogsClear: $("s-discogs-quitar").checked, coverWeb: $("s-cover-web").checked,
      iaKey: $("s-ia").value, iaClear: $("s-ia-quitar").checked, iaProvider: $("s-ia-prov").value });
    if (r && r.ok === false) return tell("No se han guardado los ajustes", r.message);
    S.cookies = $("s-cookies").value;
  }, { once: true });
}
function showCache(bytes) { $("s-cache").textContent = `Audios guardados para no volver a descargarlos: ${Math.round(bytes / 1e6)} MB`; }

// ---------------------------------------------- sonido: escuchar, «Otra versión…» y Ajustes de sonido
// S.coinc[i] = qué vídeo se usa para la canción i (evento «match»): puntuación, aviso y «revisar»
S.coinc = {}; S.oyendo = 0; S.oirCargando = 0; S.sonido = null;
const NIVEL_AYUDA = {
  suave: "Más bajo y con más margen: para escuchar tranquilo o con niños.",
  normal: "El de casi todas las canciones de la radio.",
  fuerte: "Más alto, para que se oiga con ruido de carretera. Nunca llega a saturar.",
};
function parecido(score) { return score >= 0.9 ? "Muy parecida" : score >= 0.75 ? "Parecida" : "Dudosa"; }
function diferencia(seg, ref) {
  if (!ref || !seg) return "";
  const d = Math.round(seg - ref);
  if (Math.abs(d) < 3) return "dura lo mismo";
  return `${fmt(Math.abs(d))} ${d > 0 ? "más larga" : "más corta"}`;
}
function porRevisar() { return S.discos.flatMap((d) => d.items).filter((i) => S.coinc[i] && S.coinc[i].revisar); }
function renderOir() {
  const caja = $("oir-caja");
  if (!caja || !S.col) return;
  const items = S.discos.flatMap((d) => d.items);
  caja.hidden = !S.prepared || !items.length;
  if (caja.hidden) return;
  const rev = porRevisar();
  $("oir-t").innerHTML = rev.length ? `Escucha antes de grabar <span class="revisa-n">${rev.length === 1 ? "Revisa 1 canción" : `Revisa ${rev.length} canciones`}</span>`
    : "Escucha antes de grabar";
  if (rev.length && !caja.dataset.tocado) caja.open = true;  // se abre sola si hay canciones dudosas
  const foco = document.activeElement && document.activeElement.closest("#oir-l") ? document.activeElement.dataset : null;
  $("oir-l").innerHTML = S.discos.map((d) => `<h3 class="oir-cd num">CD ${d.number}</h3><ul class="oir-filas">${d.items.map((i) => {
    const t = pista(i), c = S.coinc[i] || {}, oye = S.oyendo === i, carga = S.oirCargando === i;
    const motivo = c.aviso || (c.revisar ? "Puede que no sea la versión de Spotify." : "");
    return `<li class="oir-f${c.revisar ? " revisa" : ""}${oye ? " oyendo" : ""}">
      <button type="button" class="play" data-oir="${i}" aria-pressed="${oye}" aria-label="${oye ? "Parar" : "Escuchar"} «${esc(t.title)}»"${S.busy || carga ? " disabled" : ""}>${carga
        ? '<span class="gira" aria-hidden="true"></span>' : oye ? '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="4" y="4" width="8" height="8" rx="1"/></svg>'
        : '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 3.5v9l7.5-4.5z"/></svg>'}</button>
      <span class="t"><b>${esc(t.title)}</b><span>${esc(t.artist)}${t.artist ? ", " : ""}${fmt(c.final || t.seconds)}${c.manual ? ", la elegiste tú" : ""}</span>
        ${c.revisar ? `<span class="revisa-et">Revisa esta</span><span class="motivo">${esc(motivo)}</span>` : ""}</span>
      <button type="button" class="btn sm" data-version="${i}"${S.busy || t.unknown ? " disabled" : ""}>Otra versión…</button></li>`;
  }).join("")}</ul>`).join("");
  if (foco && (foco.oir || foco.version)) {
    const b = document.querySelector(foco.oir ? `[data-oir="${foco.oir}"]` : `[data-version="${foco.version}"]`);
    if (b) b.focus();
  }
}
function pararOir() {
  const a = $("oir-audio");
  a.pause(); a.removeAttribute("src"); S.oyendo = 0; renderOir();
}
async function oir(i) {
  if (S.oyendo === i) return pararOir();
  if (S.oyendo) pararOir();
  S.oirCargando = i; renderOir();
  const r = await S.api.preview(i, 0, 20);
  S.oirCargando = 0;
  if (!r || !r.ok) { renderOir(); return tell("No se puede escuchar", (r && r.message) || "Esa canción no está preparada."); }
  const a = $("oir-audio");
  a.src = r.url; a.dataset.hasta = r.seconds; S.oyendo = i; renderOir();
  try { await a.play(); } catch (_) { /* sin altavoces o el navegador no deja: se queda parado */ }
}
async function otraVersion(i) {
  if (S.busy) return;
  const t = pista(i), d = $("dlg-versiones");
  $("v-h").textContent = `Otra versión de «${t.title}»`;
  $("v-sub").textContent = "Buscando versiones en YouTube Music…";
  $("v-lista-op").innerHTML = '<p class="ayuda cargando-v" role="status">Buscando…</p>';
  $("v-ok").disabled = true; d.returnValue = ""; d.showModal();
  const r = await S.api.alternatives(i);
  if (!r || !r.ok) { $("v-sub").textContent = (r && r.message) || "No se pudo buscar."; $("v-lista-op").innerHTML = ""; return; }
  $("v-sub").textContent = `${t.artist}${t.artist ? ", " : ""}en Spotify dura ${fmt(r.seconds)}. Elige la que quieras grabar.`;
  if (!r.options.length) { $("v-lista-op").innerHTML = '<p class="ayuda">No hay otras versiones. Puedes usar un archivo tuyo.</p>'; return; }
  $("v-lista-op").innerHTML = r.options.map((o, k) => `<label class="ver${o.current ? " actual" : ""}${o.revisar ? " dudosa" : ""}">
      <input type="radio" name="ver" value="${esc(o.video_id)}" ${o.current || (!r.options.some((x) => x.current) && k === 0) ? "checked" : ""}>
      <span class="t"><b>${esc(o.title)}</b>${o.current ? '<span class="ahora-et">La que se usa ahora</span>' : ""}
        <span class="num">${esc(o.channel || "Canal desconocido")}, ${fmt(o.duration)}${diferencia(o.duration, r.seconds) ? ` (${diferencia(o.duration, r.seconds)})` : ""}</span>
        <span class="par ${o.score >= 0.75 ? "" : "dudosa"}">${parecido(o.score)}${o.aviso ? `. ${esc(o.aviso)}` : ""}</span></span></label>`).join("");
  const marcar = () => {
    const sel = d.querySelector('input[name="ver"]:checked'), act = r.options.find((o) => o.current);
    $("v-ok").disabled = !sel || (act && sel.value === act.video_id);
  };
  $("v-lista-op").onchange = marcar; marcar();
  d.addEventListener("close", async () => {
    if (d.returnValue !== "ok") return;
    const sel = d.querySelector('input[name="ver"]:checked');
    if (!sel) return;
    if (S.oyendo) pararOir();
    const res = await S.api.choose_version(i, sel.value);
    if (!res.ok) return tell("No se pudo cambiar la versión", res.message);
    // Se vuelve a preparar: las demás canciones se reutilizan al momento
    empezoPreparar(excluidas());
  }, { once: true });
}
function textoSonido() {
  const so = S.sonido;
  if (!so) return "";
  const nivel = (so.niveles.find((n) => n.value === so.volumen) || { name: "Normal" }).name;
  const partes = [S.normalize ? `Volumen ${nivel.toLowerCase()}${so.respetarAlbum ? ", respetando cada álbum" : ""}.` : "Volumen original de cada canción."];
  if (so.sinSilencios) partes.push(so.fundido ? "Sin silencios entre canciones y con final suave." : "Sin silencios entre canciones.");
  else if (so.fundido) partes.push("Con final suave.");
  if (so.quitarIntros) partes.push("Sin intros de videoclip.");
  return partes.join(" ");
}
function renderSonidoRes() {
  if (!$("sonido-res-t")) return;
  $("sonido-res-t").textContent = textoSonido();
  $("sonido-cambiar").disabled = S.busy;
}
function ayudaNivel() { $("s-volumen-a").textContent = NIVEL_AYUDA[$("s-volumen").value] || ""; }
function rellenarSonido() {
  const so = S.sonido;
  if (!so) return;
  $("s-volumen").value = so.volumen; $("s-album").checked = so.respetarAlbum; $("s-silencios").checked = so.sinSilencios;
  $("s-fundido").checked = so.fundido; $("s-intros").checked = so.quitarIntros; ayudaNivel();
}
async function cargarSonido() { if (S.api.sonido) { S.sonido = await S.api.sonido(); renderSonidoRes(); } }
function enlazarSonido() {
  cargarSonido();
  $("oir-l").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-oir]"), v = ev.target.closest("[data-version]");
    if (b) oir(+b.dataset.oir); else if (v) otraVersion(+v.dataset.version);
  });
  $("oir-caja").addEventListener("toggle", () => { $("oir-caja").dataset.tocado = "1"; if (!$("oir-caja").open && S.oyendo) pararOir(); });
  const a = $("oir-audio");
  a.addEventListener("timeupdate", () => { if (a.currentTime >= +(a.dataset.hasta || 20)) pararOir(); });
  a.addEventListener("ended", pararOir);
  $("s-volumen").addEventListener("change", ayudaNivel);
  $("sonido-cambiar").addEventListener("click", async () => { await openSettings("sonido"); rellenarSonido(); $("s-volumen").focus(); });
  // Ajustes: la parte de sonido se rellena al abrir y se guarda con «Guardar»
  $("open-settings").addEventListener("click", rellenarSonido);
  $("dlg-settings").addEventListener("close", async () => {
    if ($("dlg-settings").returnValue !== "save" || !S.api.guardar_sonido) return;
    S.sonido = await S.api.guardar_sonido({ volumen: $("s-volumen").value, respetarAlbum: $("s-album").checked,
      sinSilencios: $("s-silencios").checked, fundido: $("s-fundido").checked, quitarIntros: $("s-intros").checked });
    renderSonidoRes();
  });
}
window.oir = oir; window.otraVersion = otraVersion;

// ----------------------------------------------------------------------- inicio
async function start() {
  S.api = window.pywebview.api;
  const info = await S.api.init();
  S.mode = info.settings.mode; S.normalize = info.settings.normalize; S.canBurn = info.canBurn;
  S.burnSpeed = info.settings.burnSpeed || 0;
  S.browsers = info.browsers || []; S.cookies = info.settings.cookies || "";
  $("link-form").addEventListener("submit", load);
  $("add").addEventListener("click", () => load(null, true));
  $("read-disc").addEventListener("click", () => readDisc(S.pestaña === "caratula"));
  $("paste").addEventListener("click", async () => {
    let t = await S.api.paste();
    if (!t && navigator.clipboard) { try { t = await navigator.clipboard.readText(); } catch (_) {} }
    if (!t) return $("url").focus();
    pegado(t);
  });
  // Ctrl+V en el campo hace lo mismo que «Pegar» (y conserva los saltos de línea de las canciones copiadas)
  $("url").addEventListener("paste", (ev) => {
    const t = ev.clipboardData && ev.clipboardData.getData("text");
    if (!t || !cargable(t) || S.busy || S.cargando) return;
    ev.preventDefault(); pegado(t);
  });
  // Ctrl+V en cualquier sitio de «1. Lista» (fuera de un campo) también pega el enlace
  document.addEventListener("paste", (ev) => {
    if (S.pestaña !== "lista" || ev.target.closest("input, textarea, [contenteditable=plaintext-only], [contenteditable=true], dialog")) return;
    const t = ev.clipboardData && ev.clipboardData.getData("text");
    if (!t || !cargable(t) || S.busy || S.cargando) return;
    ev.preventDefault(); pegado(t);
  });
  // Ctrl+1/2/3: pestañas; «?»: atajos
  document.addEventListener("keydown", (ev) => {
    if (document.querySelector("dialog[open]")) return;
    const k = { 1: "lista", 2: "discos", 3: "caratula" }[ev.key];
    if (k && (ev.ctrlKey || ev.metaKey) && !ev.altKey) { ev.preventDefault(); irA(k, true); return; }
    if (ev.key === "?" && !ev.target.closest("input, textarea, select, [contenteditable=plaintext-only]")) { ev.preventDefault(); $("dlg-atajos").showModal(); }
  });
  $("atajos").addEventListener("click", () => $("dlg-atajos").showModal());
  $("tab-lista").addEventListener("click", () => irA("lista"));
  $("tab-discos").addEventListener("click", () => irA("discos"));
  $("tab-caratula").addEventListener("click", () => irA("caratula"));
  document.querySelector(".barra").addEventListener("keydown", (ev) => {
    if (!ev.target.matches(".tab") || !["ArrowLeft", "ArrowRight"].includes(ev.key)) return;
    const libres = PESTAÑAS.filter((p) => p !== "discos" || puedeDiscos());
    const k = libres.indexOf(S.pestaña), paso = ev.key === "ArrowRight" ? 1 : -1;
    irA(libres[(k + paso + libres.length) % libres.length], true);
  });
  enlazarAjustes(); enlazarLista(); enlazarDiscos(); enlazarCaratula(); enlazarRobustez(); enlazarListas(); enlazarSonido(); enlazarEtiqueta();
  $("s-ia-web").addEventListener("click", () => {
    const p = (S.iaProviders || []).find((x) => x.value === $("s-ia-prov").value);
    if (p) S.api.open_url(p.web);
  });
  $("open-settings").addEventListener("click", openSettings);
  $("s-pick").addEventListener("click", async () => { const p = await S.api.choose_folder(); if (p) $("s-out").value = p; });
  $("s-dash").addEventListener("click", () => S.api.open_url("https://developer.spotify.com/dashboard"));
  $("s-discogs-web").addEventListener("click", () => S.api.open_url("https://www.discogs.com/settings/developers"));
  $("s-clear").addEventListener("click", async () => { const r = await S.api.clear_cache(); if (r.ok) showCache(r.bytes); });
  render(); pump(); cargarHistorial(); mirarPortapapeles();
  if (S.canBurn) loadDrives();
  if (window.LISTACD_DEMO) window.LISTACD_DEMO(onEvent, S, render);
}
if (window.pywebview && window.pywebview.api) start(); else window.addEventListener("pywebviewready", start);
