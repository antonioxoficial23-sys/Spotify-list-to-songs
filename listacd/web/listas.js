"use strict";
// Listas inteligentes (se carga antes que app.js y usa su estado S cuando se llama):
//  - ¿Cargar la lista copiada? (portapapeles al abrir o al volver a la ventana)
//  - Reordenar: arrastrar filas, Alt+↑/↓, «Mezclar», «Para conducir», «Intercalar listas», «Orden original»
//  - «Pasar al CD 2» en «Así quedarán tus CD»
//  - Modo viaje: «¿Cuánto dura el viaje?» y «Solo 1 CD»
//  - Una sola sugerencia para el último CD casi vacío: «Quitar n min» o rellenarlo con canciones parecidas
//  - «Hazme los CD» (modo coche): orden para conducir, volumen igualado, reparto sin CD casi vacíos y a preparar

const LISTAS = {
  orden: [],          // posiciones (1..N) en el orden en que irán en los CD
  fijas: {},          // posición → CD, de las canciones pasadas a mano a otro CD
  texto: "",          // explicación del último orden aplicado
  ordenActivo: "original", // botón de orden pulsado (null si se ha movido algo a mano)
  quitadasCoche: null, // posiciones desmarcadas con «Quitar n min» (para «Deshacer»)
  viaje: null,        // {base: Set de desmarcadas antes del viaje, r: respuesta de trip}
  sug: null,          // {estado: buscando|lista|error, items, elegidas: Set, libre, disco, message}
  porta: null,        // enlace copiado que se ofrece cargar
  portaNo: new Set(), // enlaces que el usuario ya ha dicho que no
  arrastrando: 0,
};
const ORIGEN_N = 6;  // colores de origen (o0..o5)

// ------------------------------------------------------------ estado común
function listasNueva(n) {
  LISTAS.orden = Array.from({ length: n }, (_, k) => k + 1);
  LISTAS.fijas = {}; LISTAS.texto = ""; LISTAS.viaje = null; LISTAS.sug = null;
  LISTAS.ordenActivo = "original"; LISTAS.quitadasCoche = null;
}
function listasAñadidas(n) {  // se han añadido canciones al final (otra lista o parecidas)
  const ya = new Set(LISTAS.orden.filter((i) => i <= n));
  LISTAS.orden = [...LISTAS.orden.filter((i) => i <= n)];
  for (let i = 1; i <= n; i++) if (!ya.has(i)) LISTAS.orden.push(i);
  LISTAS.sug = null;
}
// Tras repartir, las fijas se apuntan al CD en el que han quedado (los CD vacíos desaparecen)
function listasNormaliza() {
  if (!Object.keys(LISTAS.fijas).length) return;
  const f = {};
  for (const d of S.discos) for (const i of d.items) if (LISTAS.fijas[i] != null) f[i] = d.number;
  LISTAS.fijas = f;
}
const hayFijas = () => Object.keys(LISTAS.fijas).length > 0;
function origenes() { return (S.col && S.col.origenes) || []; }
function claseOrigen(t) {
  const k = origenes().indexOf(t.origen);
  return k < 0 ? "" : `o${k % ORIGEN_N}`;
}
function avisar(txt) { const n = $("orden-nota"); if (n) { n.textContent = txt; n.hidden = !txt; } }

// --------------------------------------------------------------- portapapeles
async function mirarPortapapeles() {
  if (!S.api || !S.api.clipboard_check || S.col || S.cargando || S.busy || S.pestaña !== "lista") return;
  let r;
  try { r = await S.api.clipboard_check(); } catch (_) { return; }
  if (!r || !r.found || LISTAS.portaNo.has(r.url) || S.col || S.cargando) { LISTAS.porta = null; renderPortapapeles(); return; }
  LISTAS.porta = r; renderPortapapeles();
}
function textoPorta(r) {
  if (r.count) return `Tienes copiadas ${r.count} canciones de Spotify.`;
  if (r.label) return `Tienes copiado ${r.kind === "lista" ? "la lista" : r.kind === "álbum" ? "el álbum" : r.kind === "canción" ? "la canción" : `«${r.kind}»`} «${r.label}».`;
  return r.kind && r.kind.includes("YouTube") ? `Tienes copiado un enlace de ${r.kind.replace(/^(Álbum|Lista)/, (m) => m.toLowerCase())}.`
    : `Tienes copiado un enlace de ${r.kind === "lista" ? "una lista" : r.kind === "álbum" ? "un álbum" : "una canción"} de Spotify.`;
}
function renderPortapapeles() {
  const c = $("l-porta"); if (!c) return;
  const r = LISTAS.porta, ver = !!r && !S.col && !S.cargando;
  c.hidden = !ver;
  if (!ver) return;
  $("l-porta-t").textContent = textoPorta(r);
  $("l-porta-si").textContent = r.count ? "Cargarlas" : r.label ? `Cargar «${r.label.length > 40 ? r.label.slice(0, 39) + "…" : r.label}»` : "Cargarlo";
}
function enlazarPortapapeles() {
  $("l-porta-si").addEventListener("click", () => {
    const r = LISTAS.porta; if (!r) return;
    LISTAS.porta = null; renderPortapapeles();
    pegado(r.url);
  });
  $("l-porta-no").addEventListener("click", () => {
    if (LISTAS.porta) LISTAS.portaNo.add(LISTAS.porta.url);
    LISTAS.porta = null; renderPortapapeles(); $("url").focus();
  });
  window.addEventListener("focus", () => mirarPortapapeles());
  document.addEventListener("visibilitychange", () => { if (!document.hidden) mirarPortapapeles(); });
}

// ---------------------------------------------------------------- reordenar
function moverA(i, j, despues) {
  if (S.busy || i === j) return;
  const o = LISTAS.orden.filter((x) => x !== i);
  o.splice(o.indexOf(j) + (despues ? 1 : 0), 0, i);
  LISTAS.orden = o; delete LISTAS.fijas[i]; LISTAS.texto = ""; LISTAS.ordenActivo = null;
  return cambiaLista();
}
// Filas de canciones tal como se ven (agrupadas por CD)
const filasVisibles = () => [...document.querySelectorAll("#filas tr[data-i]")].map((r) => +r.dataset.i);
async function moverConTeclado(i, paso) {
  const v = filasVisibles(), k = v.indexOf(i), j = v[k + paso];
  if (j == null) return;
  await moverA(i, j, paso > 0);
  const t = pista(i), pos = filasVisibles().indexOf(i) + 1;
  avisar(`«${t.title}» movida al puesto ${pos}.`);
  const chk = document.querySelector(`#filas input[data-i="${i}"]`); if (chk) chk.focus();
}
async function reordenar(kind) {
  if (S.busy || !S.col) return;
  const r = await S.api.reorder(kind, excluidas(), LISTAS.orden);
  LISTAS.orden = r.order; LISTAS.fijas = {}; LISTAS.texto = r.texto || ""; LISTAS.ordenActivo = kind;
  await cambiaLista();
  avisar(LISTAS.texto);
}
function enlazarOrden() {
  $("orden-barra").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-orden]"); if (b) reordenar(b.dataset.orden);
  });
  const filas = $("filas");
  filas.addEventListener("keydown", (ev) => {
    if (!ev.altKey || !["ArrowUp", "ArrowDown"].includes(ev.key)) return;
    const tr = ev.target.closest("tr[data-i]"); if (!tr || S.busy) return;
    ev.preventDefault(); moverConTeclado(+tr.dataset.i, ev.key === "ArrowUp" ? -1 : 1);
  });
  filas.addEventListener("dragstart", (ev) => {
    const tr = ev.target.closest("tr[data-i]"); if (!tr || S.busy) { ev.preventDefault(); return; }
    LISTAS.arrastrando = +tr.dataset.i; tr.classList.add("arrastrada");
    ev.dataTransfer.effectAllowed = "move"; ev.dataTransfer.setData("text/plain", tr.dataset.i);
  });
  const limpiar = () => document.querySelectorAll("#filas .soltar-antes, #filas .soltar-despues, #filas .arrastrada")
    .forEach((r) => r.classList.remove("soltar-antes", "soltar-despues", "arrastrada"));
  const mitad = (tr, ev) => { const b = tr.getBoundingClientRect(); return ev.clientY > b.top + b.height / 2; };
  filas.addEventListener("dragover", (ev) => {
    const tr = ev.target.closest("tr[data-i]"); if (!tr || !LISTAS.arrastrando) return;
    ev.preventDefault(); ev.dataTransfer.dropEffect = "move";
    document.querySelectorAll("#filas .soltar-antes, #filas .soltar-despues").forEach((r) => r.classList.remove("soltar-antes", "soltar-despues"));
    tr.classList.add(mitad(tr, ev) ? "soltar-despues" : "soltar-antes");
  });
  filas.addEventListener("drop", (ev) => {
    const tr = ev.target.closest("tr[data-i]"), i = LISTAS.arrastrando || +ev.dataTransfer.getData("text/plain");
    limpiar(); LISTAS.arrastrando = 0;
    if (!tr || !i) return;
    ev.preventDefault();
    moverA(i, +tr.dataset.i, mitad(tr, ev)).then(() => { avisar(`«${pista(i).title}» movida.`); resaltar([i]); });
  });
  filas.addEventListener("dragend", () => { limpiar(); LISTAS.arrastrando = 0; });
}
function renderOrden() {
  const barra = $("orden-barra"); if (!barra) return;
  const varias = origenes().length > 1;
  barra.querySelector('[data-orden="intercalar"]').hidden = !varias;
  barra.querySelectorAll("button").forEach((b) => {
    b.disabled = S.busy;
    b.setAttribute("aria-pressed", String(b.dataset.orden === LISTAS.ordenActivo));
  });
  $("origenes").hidden = !varias;
  $("origenes").innerHTML = varias ? origenes().map((o, k) => `<li class="o${k % ORIGEN_N}"><i aria-hidden="true"></i>${esc(o)}</li>`).join("") : "";
}
// Lo que añade cada fila de la tabla: arrastrable, con su origen
function filaExtra(i) {
  const t = pista(i), cls = claseOrigen(t);
  return { attrs: `data-i="${i}" draggable="${S.busy ? "false" : "true"}"`,
    origen: cls && origenes().length > 1 ? `<span class="origen ${cls}" title="De «${esc(t.origen)}»"><i aria-hidden="true"></i><span class="sr">De «${esc(t.origen)}»</span></span>` : "" };
}

// --------------------------------------------------------- pasar a otro CD
function renderMover() {
  const caja = $("d-mover"); if (!caja) return;
  caja.hidden = !S.discos.length || S.prepared;
  if (caja.hidden) return;
  $("d-mover-auto").hidden = !hayFijas();
  const n = S.discos.length;
  $("d-mover-l").innerHTML = S.discos.map((d) => `<div class="m-cd"><h3 class="num">CD ${d.number} <span>${esc(cabDisco(d).replace(/^CD \d+: /, ""))}, ${canc(d.items.length)}</span></h3>
    <ol>${d.items.map((i) => { const t = pista(i);
      const ops = S.discos.filter((x) => x.number !== d.number).map((x) => `<option value="${x.number}">Pasar al CD ${x.number}</option>`).join("")
        + `<option value="0">Pasar a un CD nuevo (CD ${n + 1})</option>`;
      return `<li><span class="t">${esc(t.title)}<em>${esc(t.artist)}</em></span><span class="d num">${fmt(t.seconds || 210)}</span>
        <select data-mover="${i}" aria-label="Pasar «${esc(t.title)}» a otro CD" ${S.busy ? "disabled" : ""}><option value="">Pasar a…</option>${ops}</select></li>`; }).join("")}</ol></div>`).join("");
}
async function pasarDeCD(i, destino) {
  const r = await S.api.move_to_disc(i, destino, excluidas(), LISTAS.orden, LISTAS.fijas);
  if (!r.ok) { renderMover(); const s = document.querySelector(`[data-mover="${i}"]`); if (s) s.focus(); return tell("No cabe en ese CD", r.message); }
  LISTAS.fijas = r.fijas; S.discos = r.discs; S.prepared = false; S.burned.clear(); S.failed = [];
  render();
  const d = S.discos.find((x) => x.items.includes(i));
  $("d-mover-nota").textContent = `«${pista(i).title}» está ahora en el CD ${d ? d.number : "?"}.`;
  const s = document.querySelector(`[data-mover="${i}"]`); if (s) s.focus();
}
function enlazarMover() {
  $("d-mover-l").addEventListener("change", (ev) => {
    const s = ev.target.closest("[data-mover]"); if (!s || s.value === "" || S.busy) return;
    pasarDeCD(+s.dataset.mover, +s.value);
  });
  $("d-mover-auto").addEventListener("click", () => {
    LISTAS.fijas = {}; $("d-mover-nota").textContent = "Las canciones se han vuelto a repartir solas, en orden.";
    cambiaLista();
  });
}

// --------------------------------------------------------------- modo viaje
async function viaje(texto) {
  if (S.busy || !S.col) return;
  const v = LISTAS.viaje || { base: new Set(S.desmarcadas) }, antes = new Set(S.desmarcadas);
  S.desmarcadas = new Set(v.base);  // cada viaje parte de lo que había antes del primero
  const r = await S.api.trip(texto, excluidas(), LISTAS.orden);
  if (!r.ok) { $("viaje-r").textContent = r.message; $("viaje-r").className = "viaje-r mal"; S.desmarcadas = antes; return; }
  const dentro = new Set(r.incluidas), fuera = new Set(excluidas());
  for (const i of LISTAS.orden) if (!fuera.has(i) && !dentro.has(i)) S.desmarcadas.add(i);
  v.r = r; v.etiqueta = String(texto).trim().toLowerCase() === "1cd" ? "Solo 1 CD: las mejores 80 min" : `Modo viaje: ${largo(r.objetivo)}`;
  LISTAS.viaje = v; LISTAS.fijas = {};
  await cambiaLista();
}
function renderViaje() {
  const v = LISTAS.viaje;
  $("etq-viaje").hidden = !v || !v.r;
  if (v && v.r) $("etq-viaje-t").textContent = v.etiqueta;
  $("etq-viaje-x").disabled = S.busy;
  $("viaje-deshacer").hidden = !v;
  $("viaje-ir").disabled = $("viaje-1cd").disabled = S.busy;
  if (!v || !v.r) { if ($("viaje-r").className !== "viaje-r mal") $("viaje-r").textContent = ""; return; }
  $("viaje-r").className = "viaje-r"; $("viaje-r").textContent = v.r.texto;
}
function enlazarViaje() {
  $("viaje-form").addEventListener("submit", (ev) => { ev.preventDefault(); viaje($("viaje-t").value); });
  $("viaje-1cd").addEventListener("click", () => viaje("1cd"));
  const quitarViaje = () => {
    if (!LISTAS.viaje || S.busy) return;
    S.desmarcadas = new Set(LISTAS.viaje.base); LISTAS.viaje = null;
    $("viaje-r").textContent = "Vuelven a estar marcadas las de antes."; return cambiaLista();
  };
  $("viaje-deshacer").addEventListener("click", quitarViaje);
  $("etq-viaje-x").addEventListener("click", () => {
    const p = quitarViaje(); if (p) p.then(() => { avisar("Modo viaje quitado: vuelven a estar marcadas las de antes."); enfocarVista("lista"); });
  });
}

// ------------------------------------------------------- rellenar el hueco
function libreUltimo() {
  const d = S.discos[S.discos.length - 1]; if (!d) return 0;
  return S.mode === "audio" ? CAP_AUDIO - d.seconds - 2 * Math.max(0, d.items.length - 1) : (CAP_MP3 - d.size) / 40000;
}
// El último CD va casi vacío: menos de 20 min con más de un CD de audio
function ultimoCorto() {
  const n = S.discos.length, d = S.discos[n - 1];
  return S.mode === "audio" && n > 1 && d.seconds < 20 * 60 ? d : null;
}
function renderRellenar() {
  const sec = $("sec-rellenar"); if (!sec) return;
  const libre = libreUltimo(), d = S.discos[S.discos.length - 1], sug = LISTAS.sug, corto = d && ultimoCorto();
  sec.hidden = !d || (libre < 8 * 60 && !sug) || S.prepared;
  if (sec.hidden) return;
  const min = corto ? Math.max(1, minutos(d.seconds)) : 0;
  $("rell-t").textContent = corto ? `El CD ${d.number} solo lleva ${min} min.` : `Al CD ${d.number} le sobran ${largo(libre)}.`;
  $("rell-quitar").hidden = !corto || !!sug;
  $("rell-quitar").disabled = S.busy;
  $("rell-quitar").textContent = `Quitar ${min} min`;
  $("rell-buscar").hidden = !!sug && sug.estado !== "error";
  $("rell-buscar").disabled = S.busy;
  $("rell-buscar").textContent = sug && sug.estado === "error" ? "Volver a buscar" : "Rellenar con canciones parecidas";
  const est = $("rell-estado");
  est.textContent = !sug ? (corto ? `Quita esas ${canc(d.items.length)} y todo cabe en ${S.discos.length - 1} CD, o rellénalo con canciones parecidas a las últimas.`
    : "Te proponemos canciones parecidas a las últimas, para que elijas.") : sug.estado === "buscando" ? "Buscando canciones parecidas…"
    : sug.estado === "error" ? sug.message : "";
  est.className = "ayuda" + (sug && sug.estado === "error" ? " mal" : "");
  const lista = sug && sug.estado === "lista";
  $("rell-lista").hidden = !lista; $("rell-pie").hidden = !lista;
  if (!lista) return;
  $("rell-lista").innerHTML = sug.items.map((s, k) => `<li><label class="casilla"><input class="chk" type="checkbox" data-sug="${k}" ${sug.elegidas.has(k) ? "checked" : ""}>
    <span class="t">${esc(s.title)}<em>${esc(s.artist)}</em></span><span class="d num">${fmt(s.seconds)}</span></label></li>`).join("");
  const seg = [...sug.elegidas].reduce((a, k) => a + sug.items[k].seconds + 2, 0);
  const pasa = seg > libre;
  $("rell-cuenta").textContent = sug.elegidas.size ? `${canc(sug.elegidas.size)}, ${largo(seg)} de ${largo(libre)} libres.` : "Marca las que quieras añadir.";
  $("rell-cuenta").className = "num" + (pasa ? " mal" : "");
  if (pasa) $("rell-cuenta").textContent += " No caben todas: las que sobren irán a un CD nuevo.";
  $("rell-add").disabled = !sug.elegidas.size || S.busy;
}
async function buscarParecidas() {
  LISTAS.sug = { estado: "buscando", items: [], elegidas: new Set() }; renderRellenar();
  const r = await S.api.suggestions(excluidas(), LISTAS.orden, LISTAS.fijas);
  if (!r.ok) { LISTAS.sug = { estado: "error", message: r.message, items: [], elegidas: new Set() }; return renderRellenar(); }
  // Se marcan solas las que caben, en orden
  const elegidas = new Set(); let usado = 0;
  r.items.forEach((s, k) => { if (usado + s.seconds + 2 <= r.libre) { elegidas.add(k); usado += s.seconds + 2; } });
  LISTAS.sug = { estado: "lista", items: r.items, elegidas, libre: r.libre, disco: r.disco };
  renderRellenar();
  const p = document.querySelector("#rell-lista input"); if (p) p.focus();
}
// «Quitar n min»: desmarca las canciones del último CD (siguen en la tabla, en «No se grabarán»)
async function quitarUltimo() {
  const d = ultimoCorto(); if (!d || S.busy) return;
  LISTAS.quitadasCoche = [...d.items];
  for (const i of d.items) S.desmarcadas.add(i);
  await cambiaLista();
  avisar(`Quitadas ${canc(LISTAS.quitadasCoche.length)}: todo cabe en ${S.discos.length} CD. Siguen abajo, en «No se grabarán», por si quieres marcar alguna.`);
  resaltar(LISTAS.quitadasCoche);
  enfocarVista("lista");
}
function enlazarRellenar() {
  $("rell-buscar").addEventListener("click", buscarParecidas);
  $("rell-quitar").addEventListener("click", quitarUltimo);
  $("rell-lista").addEventListener("change", (ev) => {
    const k = ev.target.dataset.sug; if (k == null || !LISTAS.sug) return;
    ev.target.checked ? LISTAS.sug.elegidas.add(+k) : LISTAS.sug.elegidas.delete(+k);
    renderRellenar(); const e = document.querySelector(`#rell-lista input[data-sug="${k}"]`); if (e) e.focus();
  });
  $("rell-no").addEventListener("click", () => { LISTAS.sug = null; renderRellenar(); });
  $("rell-add").addEventListener("click", async () => {
    const s = LISTAS.sug; if (!s || S.busy) return;
    S.cargando = "add";
    const r = await S.api.add_suggestions([...s.elegidas].sort((a, b) => a - b).map((k) => s.items[k]));
    if (!r.ok) { S.cargando = null; render(); return tell("No se pudieron añadir", r.message); }
  });
}

// ------------------------------------------------- «Hazme los CD» (modo coche)
// Reparte en orden con el mismo tiempo en cada CD (sin uno casi vacío al final): {posición: CD}
function equilibrar(discos) {
  const n = discos.length, seq = discos.flatMap((d) => d.items);
  if (n < 2) return {};
  const dur = (i) => (pista(i).seconds || 210) + 2, total = seq.reduce((a, i) => a + dur(i), 0), meta = total / n;
  const f = {}; let acum = 0;
  for (const i of seq) { f[i] = Math.min(n, Math.floor((acum + dur(i) / 2) / meta) + 1); acum += dur(i); }
  return f;
}
function textoCoche() {
  return " «Hazme los CD» los ordena para conducir, iguala el volumen y los reparte bien.";
}
function renderCoche(nMarcadas) {
  const b = $("hazme"); if (!b) return;
  b.disabled = S.busy || !!S.cargando || !nMarcadas;
  b.lastChild.textContent = S.coche && S.busy ? "Preparando tus CD…" : "Hazme los CD";
}
// Solo se para si hay algo que únicamente el usuario puede decidir (versiones dudosas)
async function hazmeLosCD() {
  if (S.busy || S.cargando || !S.col || !excluidasMarcadas()) return;
  const pend = pendientes();
  if (pend.length) {
    S.dudaAbierta = pend[0].id; renderLista();
    avisar(`Antes de hacerlos, dinos qué hacer con «${pend[0].titulo}»: ${pend.length === 1 ? "es la única duda" : `quedan ${pend.length} dudas`}. Después vuelve a pulsar «Hazme los CD».`);
    const r = document.querySelector("#duda input"); if (r) r.focus();
    return;
  }
  S.coche = true;
  const b = $("hazme"); b.disabled = true; b.lastChild.textContent = "Preparando tus CD…";
  try {
    if (!S.normalize) { S.normalize = true; await S.api.set_options(S.mode, true); }
    if (excluidasMarcadas() > 2 && LISTAS.ordenActivo !== "conducir") {
      const r = await S.api.reorder("conducir", excluidas(), LISTAS.orden);
      LISTAS.orden = r.order; LISTAS.texto = r.texto || ""; LISTAS.ordenActivo = "conducir";
    }
    LISTAS.fijas = {};
    S.discos = await S.api.plan(excluidas(), LISTAS.orden, {});
    if (S.mode === "audio" && S.discos.length > 1) {
      LISTAS.fijas = equilibrar(S.discos);
      S.discos = await S.api.plan(excluidas(), LISTAS.orden, LISTAS.fijas);
      listasNormaliza();
    }
    S.prepared = false; S.burned.clear(); S.failed = [];
    S.pestaña = "discos"; render();
    await prepare();
  } finally {
    if (!S.busy) S.coche = false;
    render();
  }
  const h = $("h-prep"); if (h && S.busy) { h.tabIndex = -1; h.focus(); }
}
const excluidasMarcadas = () => (S.col ? S.col.tracks.length - excluidas().length : 0);
function enlazarCoche() { $("hazme").addEventListener("click", hazmeLosCD); }

function renderListas() { renderPortapapeles(); renderOrden(); renderViaje(); renderRellenar(); }
function enlazarListas() { enlazarPortapapeles(); enlazarOrden(); enlazarMover(); enlazarViaje(); enlazarRellenar(); enlazarCoche(); }
