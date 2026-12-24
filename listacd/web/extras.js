"use strict";
// Extras de ListaCD: sonidos (Web Audio, sin archivos), logros con pegatinas y confeti, «Tu año en CD»,
// seguir en la bandeja del sistema al cerrar y «Preparar más tarde». Se carga después de app.js y usa
// sus utilidades globales (S, $, esc, canc, ask, tell, irA, prepare, empezoPreparar…).
// app.js le pasa cada evento de Python con EXTRAS.evento(e). Todo se puede apagar en Ajustes.
(() => {
  const X = {
    ajustes: { sonidos: true, logros: true, bandeja: true }, bandeja: false, años: [], logros: { hechos: 0, total: 0 },
    programa: { activo: false }, ctx: null, salida: null, ultimoTick: 0, sonidos: [], resumen: null, carta: 0, confeti: false,
  };
  const COLORES = ["#1F3A93", "#1E1915", "#A32513", "#2C6B2F", "#3E2A4F", "#9E2B4B", "#7A4F00"];
  const api = (n, ...a) => (S.api && typeof S.api[n] === "function" ? S.api[n](...a) : Promise.resolve(null));
  const movimiento = () => !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const añoActual = () => new Date().getFullYear();
  const fechaLarga = (iso) => { const f = new Date(iso); return isNaN(f) ? "" : f.toLocaleDateString("es-ES", { day: "numeric", month: "long", year: "numeric" }); };
  const fechaDia = (iso) => { const f = new Date(iso); return isNaN(f) ? "" : f.toLocaleDateString("es-ES", { day: "numeric", month: "long" }); };
  const colorDe = (id) => COLORES[[...String(id)].reduce((a, c) => a + c.charCodeAt(0), 0) % COLORES.length];
  const giroDe = (id) => ([...String(id)].reduce((a, c) => a * 31 + c.charCodeAt(0), 7) % 13) - 6;
  const html = (s) => { const t = document.createElement("template"); t.innerHTML = s.trim(); return t.content.firstElementChild; };

  // ================================================================ sonidos
  // Pequeños sonidos sintetizados: nada de archivos con derechos. Volumen bajo y un filtro suave.
  function audio() {
    if (!X.ajustes.sonidos) return null;
    try {
      if (!X.ctx) {
        X.ctx = new (window.AudioContext || window.webkitAudioContext)();
        const f = X.ctx.createBiquadFilter(); f.type = "lowpass"; f.frequency.value = 5200;
        X.salida = X.ctx.createGain(); X.salida.gain.value = 0.9;
        X.salida.connect(f).connect(X.ctx.destination);
      }
      if (X.ctx.state === "suspended") X.ctx.resume();
      return X.ctx;
    } catch (_) { return null; }
  }
  function nota(c, frec, t, dur, { tipo = "sine", vol = 0.1, ataque = 0.01, hasta = 0 } = {}) {
    const o = c.createOscillator(), g = c.createGain();
    o.type = tipo; o.frequency.setValueAtTime(frec, t);
    if (hasta) o.frequency.exponentialRampToValueAtTime(hasta, t + dur);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(vol, t + ataque);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(X.salida); o.start(t); o.stop(t + dur + 0.05);
  }
  function clac(c, t) {  // la bandeja de la grabadora: un golpe de ruido muy corto
    const n = c.createBuffer(1, Math.round(c.sampleRate * 0.03), c.sampleRate), d = n.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / d.length) ** 3;
    const s = c.createBufferSource(), g = c.createGain(), f = c.createBiquadFilter();
    f.type = "bandpass"; f.frequency.value = 1800; g.gain.value = 0.18;
    s.buffer = n; s.connect(f).connect(g).connect(X.salida); s.start(t);
  }
  const SONIDOS = {
    cargado: (c, t) => { clac(c, t); nota(c, 392, t + 0.05, 0.16, { tipo: "triangle", vol: 0.09 }); nota(c, 587.3, t + 0.13, 0.28, { tipo: "triangle", vol: 0.09 }); },
    tick: (c, t) => nota(c, 1760, t, 0.045, { vol: 0.018, ataque: 0.003 }),
    preparado: (c, t) => [523.3, 659.3, 784].forEach((f, i) => nota(c, f, t + i * 0.07, 0.35, { vol: 0.06 })),
    grabado: (c, t) => { nota(c, 659.3, t, 0.18, { tipo: "triangle", vol: 0.09 }); nota(c, 987.8, t + 0.1, 0.45, { tipo: "triangle", vol: 0.08 }); },
    final: (c, t) => {  // pequeña fanfarria: arpegio y acorde final
      [523.3, 659.3, 784].forEach((f, i) => nota(c, f, t + i * 0.11, 0.2, { tipo: "triangle", vol: 0.1 }));
      [1046.5, 1318.5, 1568].forEach((f) => nota(c, f, t + 0.34, 0.9, { tipo: "triangle", vol: 0.055, ataque: 0.02 }));
      nota(c, 2093, t + 0.36, 0.5, { vol: 0.02 });
    },
    error: (c, t) => { nota(c, 440, t, 0.18, { vol: 0.07 }); nota(c, 349.2, t + 0.16, 0.3, { vol: 0.07 }); },
    logro: (c, t) => [880, 1108.7, 1318.5, 1760].forEach((f, i) => nota(c, f, t + i * 0.06, 0.3, { vol: 0.045 })),
  };
  function sonar(nombre) {
    if (!X.ajustes.sonidos || !SONIDOS[nombre]) return;
    if (nombre === "tick") { const ahora = performance.now(); if (ahora - X.ultimoTick < 140) return; X.ultimoTick = ahora; }
    X.sonidos.push(nombre);
    const c = audio(); if (!c) return;
    try { SONIDOS[nombre](c, c.currentTime + 0.01); } catch (_) { /* el sonido nunca debe molestar */ }
  }
  // Los navegadores solo dejan sonar tras una pulsación: se prepara el audio con la primera
  const desbloquear = () => { if (X.ajustes.sonidos) audio(); };
  addEventListener("pointerdown", desbloquear, { once: true, capture: true });
  addEventListener("keydown", desbloquear, { once: true, capture: true });

  // ================================================================ logros
  function pegatina(l, extra = "") {
    return `<span class="ex-sello ${extra}" style="--c:${colorDe(l.id)};--giro:${giroDe(l.id)}deg" aria-hidden="true"><span>${esc(l.sello)}</span></span>`;
  }
  function confeti(origen) {
    if (!movimiento() || !X.ajustes.logros) return;
    if (window.ANIM && ANIM.confeti) {  // confeti de mini-CD (anim/confeti.js)
      X.confeti = true; if (!ANIM.confeti(origen, () => { X.confeti = false; })) X.confeti = false;
      return;
    }
    const cv = $("ex-confeti"), g = cv.getContext("2d");
    cv.width = innerWidth; cv.height = innerHeight; X.confeti = true;
    const r = origen ? origen.getBoundingClientRect() : { left: innerWidth / 2, top: innerHeight / 2, width: 0 };
    const ox = r.left + 36, oy = r.top + 30;
    const piezas = Array.from({ length: 110 }, (_, i) => {
      const a = -Math.PI / 2 + (Math.random() - 0.5) * 2.1, v = 5 + Math.random() * 9;
      return { x: ox, y: oy, vx: Math.cos(a) * v, vy: Math.sin(a) * v, g: 0.22 + Math.random() * 0.12, rot: Math.random() * 6, vr: (Math.random() - 0.5) * 0.35,
        w: 5 + Math.random() * 6, h: 3 + Math.random() * 4, c: i % 5 === 0 ? "#EBDDB0" : COLORES[i % COLORES.length], disco: i % 7 === 0 };
    });
    const t0 = performance.now();
    const paso = (t) => {
      g.clearRect(0, 0, cv.width, cv.height);
      const vida = (t - t0) / 1900;
      for (const p of piezas) {
        p.vy += p.g; p.vx *= 0.99; p.x += p.vx; p.y += p.vy; p.rot += p.vr;
        g.save(); g.globalAlpha = Math.max(0, 1 - vida ** 3); g.translate(p.x, p.y); g.rotate(p.rot); g.fillStyle = p.c;
        if (p.disco) { g.beginPath(); g.arc(0, 0, p.w * 0.7, 0, 7); g.fill(); g.fillStyle = "#fff"; g.beginPath(); g.arc(0, 0, p.w * 0.2, 0, 7); g.fill(); }
        else g.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
        g.restore();
      }
      if (vida < 1) requestAnimationFrame(paso); else { g.clearRect(0, 0, cv.width, cv.height); X.confeti = false; }
    };
    requestAnimationFrame(paso);
  }
  function mostrarLogros(nuevos, alAbrir = false) {
    if (!nuevos || !nuevos.length || !X.ajustes.logros) return;
    const varios = nuevos.length > 1;
    const t = html(`<div class="ex-toast${varios ? " varios" : ""}" role="status">
      <span class="ex-toast-sellos">${nuevos.slice(0, 3).map((l) => pegatina(l)).join("")}</span>
      <div class="ex-toast-t">
        <p class="ex-toast-k">${varios ? (alAbrir ? "Por los CD que ya habías grabado" : "Logros conseguidos") : "Logro conseguido"}</p>
        <b>${varios ? `${nuevos.length} logros nuevos` : esc(nuevos[0].titulo)}</b>
        <span>${varios ? esc(nuevos.map((l) => l.titulo).join(", ")) + "." : esc(nuevos[0].texto)}</span>
        <button type="button" class="ex-enlace" data-ver-logros>Ver tus logros</button>
      </div>
      <button type="button" class="ex-x" aria-label="Cerrar el aviso"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M3.5 3.5l7 7M10.5 3.5l-7 7"/></svg></button>
    </div>`);
    const quitar = () => { t.classList.add("sale"); setTimeout(() => t.remove(), movimiento() ? 220 : 0); };
    let reloj = setTimeout(quitar, 9000);
    const parar = () => clearTimeout(reloj), seguir = () => { parar(); reloj = setTimeout(quitar, 5000); };
    t.addEventListener("mouseenter", parar); t.addEventListener("focusin", parar);
    t.addEventListener("mouseleave", seguir); t.addEventListener("focusout", seguir);
    t.querySelector(".ex-x").addEventListener("click", quitar);
    t.querySelector("[data-ver-logros]").addEventListener("click", () => { quitar(); abrirLogros(); });
    $("ex-toasts").append(t);
    X.logros.hechos += nuevos.length; pintarEntradas();
    sonar("logro"); confeti(t);
  }
  async function abrirLogros() {
    const v = (await api("logros_vitrina")) || [];
    const hechos = v.filter((l) => l.desbloqueado).length;
    X.logros = { hechos, total: v.length }; pintarEntradas();
    $("ex-lg-n").textContent = hechos ? `Tienes ${hechos} de ${v.length}. Se consiguen grabando CD, imprimiendo carátulas y rescatando canciones.`
      : "Aún no tienes ninguno. Graba tu primer CD para estrenar la colección.";
    $("ex-pegatinas").innerHTML = v.map((l) => {
      const [a, b] = l.progreso || [0, 1];
      const estado = l.desbloqueado ? `Conseguido el ${esc(fechaLarga(l.fecha))}`
        : b > 1 ? `Llevas ${a} de ${b}` : "Pendiente";
      return `<li class="${l.desbloqueado ? "si" : "no"}">${pegatina(l, l.desbloqueado ? "" : "pend")}
        <div><b>${esc(l.titulo)}</b><span>${esc(l.texto)}</span>
        <span class="ex-estado num">${!l.desbloqueado && b > 1 ? `<i class="ex-barrita" aria-hidden="true"><i style="width:${Math.round((a / b) * 100)}%"></i></i>` : ""}${estado}<span class="sr">${l.desbloqueado ? "" : " (todavía no)"}</span></span></div></li>`;
    }).join("");
    const d = $("dlg-logros"); if (!d.open) d.showModal();
    d.querySelector(".acciones .btn").focus();  // no la lista (se puede desplazar y Chrome le daría el foco)
  }

  // ================================================================ tu año en CD
  const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
  function horasDe(seg) { const h = seg / 3600; return h >= 10 ? Math.round(h) : Math.round(h * 10) / 10; }
  function cartas(r) {
    if (!r || !r.discos) return [{ c: "#1E1915", vacia: true }];
    const h = horasDe(r.segundos), km = Math.round((r.segundos / 3600) * 100);
    const listas = r.listas === 1 ? "de una sola lista" : `de ${r.listas} listas distintas`;
    return [
      { c: "#1E1915", intro: true },
      { c: "#1F3A93", pre: `En ${r.año} grabaste`, num: r.discos, unidad: "CD para el coche", nota: `${cap(listas)}.${r.primero ? ` El primero fue «${r.primero.name}», el ${fechaDia(r.primero.fecha)}.` : ""}` },
      r.segundos >= 3600
        ? { c: "#A32513", pre: "Eso son", num: h, unidad: h === 1 ? "hora de música" : "horas de música", nota: `A 100 km/h, música para ${km.toLocaleString("es-ES")} km de carretera.` }
        : { c: "#A32513", pre: "Eso son", num: Math.round(r.segundos / 60), unidad: "minutos de música", nota: "Suficiente para un buen trayecto." },
      { c: "#2C6B2F", pre: "Con", num: r.canciones, unidad: r.canciones === 1 ? "canción" : "canciones", nota: `De ${r.artistas} ${r.artistas === 1 ? "artista" : "artistas distintos"}.` },
      r.artista && { c: "#3E2A4F", pre: "Tu artista del año", nombre: r.artista.nombre, nota: `${canc(r.artista.canciones)} ${r.artista.canciones === 1 ? "suya" : "suyas"} en tus CD.` },
      r.cancion && r.cancion.veces > 1 && { c: "#9E2B4B", pre: "La canción que más repites", nombre: r.cancion.titulo, sub: r.cancion.artista, nota: `Está en ${r.cancion.veces} de tus CD.` },
      r.mes && { c: "#7A4F00", pre: "Tu mes con más CD", nombre: cap(r.mes.nombre), nota: `${r.mes.discos} CD en ${r.mes.nombre}. Sueles grabar ${r.dia} ${r.franja}.` },
      { c: "#1E1915", final: true },
    ].filter(Boolean);
  }
  function htmlCarta(k, r) {
    if (k.vacia) return `<p class="ex-pre">Tu ${r ? r.año : añoActual()} en CD</p><p class="ex-nombre">Aún no has grabado ningún CD este año</p>
      <p class="ex-nota">Cuando grabes tu primero, aquí verás cuántas horas de música llevas, tu artista del año y mucho más.</p>
      <p class="ex-acciones"><button type="button" class="btn inverso primario" data-año-cerrar>Ir a cargar una lista</button></p>`;
    if (k.intro) return `<p class="ex-pre">Un repaso a la música que te llevaste al coche</p><p class="ex-titulo">Tu ${r.año}<br>en CD</p>
      <p class="ex-nota">Pulsa «Siguiente» o la flecha derecha.</p>`;
    if (k.final) return `<p class="ex-pre">Tu año en una imagen</p><div class="ex-poster"><canvas id="ex-poster" width="1080" height="1350" role="img" aria-label="Resumen de tu ${r.año} en CD"></canvas></div>
      <p class="ex-acciones"><button type="button" class="btn inverso primario" id="ex-guardar">Guardar como imagen</button>
      <button type="button" class="btn inverso" id="ex-carpeta" hidden>Abrir la carpeta</button></p><p class="ex-nota" id="ex-guardado" role="status"></p>`;
    const n = k.num !== undefined ? `<p class="ex-num num" data-n="${k.num}">${String(k.num).replace(".", ",")}</p><p class="ex-unidad">${esc(k.unidad)}</p>` : "";
    return `<p class="ex-pre">${esc(k.pre)}</p>${n}${k.nombre ? `<p class="ex-nombre">${esc(k.nombre)}</p>` : ""}${k.sub ? `<p class="ex-sub">${esc(k.sub)}</p>` : ""}<p class="ex-nota">${esc(k.nota)}</p>`;
  }
  function contar(el) {
    if (!el || !movimiento()) return;
    const fin = +el.dataset.n, dec = !Number.isInteger(fin), t0 = performance.now();
    const paso = (t) => {
      const p = Math.min(1, (t - t0) / 800), v = fin * (1 - (1 - p) ** 3);
      el.textContent = (dec ? (Math.round(v * 10) / 10).toFixed(1) : Math.round(v).toLocaleString("es-ES")).replace(".", ",");
      if (p < 1) requestAnimationFrame(paso); else el.textContent = String(fin).replace(".", ",");
    };
    requestAnimationFrame(paso);
  }
  function pintarCarta(dir = 0) {
    const r = X.resumen, ks = cartas(r), k = ks[X.carta], d = $("dlg-año");
    d.style.setProperty("--carta", k.c);
    $("ex-segs").innerHTML = ks.map((_, i) => `<li class="${i < X.carta ? "visto" : i === X.carta ? "ahora" : ""}"></li>`).join("");
    const caja = $("ex-carta");
    caja.innerHTML = htmlCarta(k, r);
    caja.setAttribute("aria-label", `Tarjeta ${X.carta + 1} de ${ks.length}`);
    caja.className = `ex-carta${k.final ? " final" : ""}${k.vacia ? " vacia" : ""}${k.intro ? " intro" : ""}`;
    if (dir && movimiento()) { caja.classList.add(dir > 0 ? "entra-d" : "entra-i"); }
    // El disco «se graba» a medida que avanzas por tu año y gira un poco con cada tarjeta
    const disco = $("ex-año-cdr");
    disco.style.setProperty("--grab", ks.length > 1 ? (X.carta / (ks.length - 1)).toFixed(3) : "0");
    disco.style.transform = `rotate(${X.carta * 38}deg)`;
    $("ex-año-pos").textContent = `${X.carta + 1} de ${ks.length}`;
    $("ex-ant").disabled = X.carta === 0;
    $("ex-sig").hidden = X.carta === ks.length - 1;
    contar(caja.querySelector(".ex-num"));
    if (k.final) {
      pintarPoster($("ex-poster"), r);
      $("ex-guardar").addEventListener("click", guardarPoster);
      $("ex-carpeta").addEventListener("click", () => api("resumen_abrir_carpeta"));
    }
    const cerrar = caja.querySelector("[data-año-cerrar]");
    if (cerrar) cerrar.addEventListener("click", () => { d.close(); irA("lista"); $("url").focus(); });
  }
  function moverCarta(paso) {
    const n = cartas(X.resumen).length, k = Math.max(0, Math.min(n - 1, X.carta + paso));
    if (k === X.carta) return;
    X.carta = k; pintarCarta(paso);
    const f = document.activeElement;  // el botón pulsado puede quedar oculto o desactivado
    if ($("ex-sig").hidden && (f === $("ex-sig") || f === document.body)) ($("ex-guardar") || $("ex-ant")).focus();
    else if (k === 0 && (f === $("ex-ant") || f === document.body)) $("ex-sig").focus();
  }
  async function abrirAño(año) {
    const d = $("dlg-año");
    X.resumen = (await api("resumen_anual", año || X.añoElegido || null)) || { año: año || añoActual(), discos: 0 };
    X.añoElegido = X.resumen.año; X.carta = 0;
    const sel = $("ex-año-sel"), años = [...new Set([X.resumen.año, ...X.años])].sort((a, b) => b - a);
    sel.innerHTML = años.map((a) => `<option ${a === X.resumen.año ? "selected" : ""}>${a}</option>`).join("");
    sel.hidden = años.length < 2;
    pintarCarta();
    if (!d.open) d.showModal();
    $(cartas(X.resumen).length > 1 ? "ex-sig" : "ex-año-x").focus();
  }
  // ------------------------------------------------- la imagen para guardar
  function recorta(g, txt, ancho) {
    txt = String(txt || "");
    if (g.measureText(txt).width <= ancho) return txt;
    while (txt.length > 1 && g.measureText(txt + "…").width > ancho) txt = txt.slice(0, -1);
    return txt.trimEnd() + "…";
  }
  function pintarPoster(cv, r) {
    if (!cv) return;
    const g = cv.getContext("2d"), W = cv.width, H = cv.height, F = '"Barlow Condensed","Segoe UI Variable Display","Segoe UI",system-ui,sans-serif';
    g.fillStyle = "#1E1915"; g.fillRect(0, 0, W, H);
    // el CD-R, medio fuera de la imagen: plata, zona grabada y agujero
    const cx = W - 120, cy = 250, R = 330;
    const plata = g.createRadialGradient(cx, cy, 40, cx, cy, R);
    plata.addColorStop(0, "#F3F5F7"); plata.addColorStop(0.7, "#DDE2E7"); plata.addColorStop(1, "#AEB6BF");
    g.fillStyle = plata; g.beginPath(); g.arc(cx, cy, R, 0, 7); g.fill();
    g.fillStyle = "#2A2145"; g.beginPath(); g.arc(cx, cy, R * 0.93, 0, 7); g.fill();
    for (let k = 0; k < 6; k++) { g.strokeStyle = `rgba(255,255,255,${0.05 + k * 0.012})`; g.lineWidth = 2; g.beginPath(); g.arc(cx, cy, R * (0.4 + k * 0.09), 0, 7); g.stroke(); }
    g.fillStyle = "#E6EAEE"; g.beginPath(); g.arc(cx, cy, R * 0.25, 0, 7); g.fill();
    g.fillStyle = "#1E1915"; g.beginPath(); g.arc(cx, cy, R * 0.12, 0, 7); g.fill();
    g.fillStyle = "#fff"; g.textBaseline = "alphabetic";
    g.font = `700 132px ${F}`; g.fillText(`Mi ${r.año}`, 80, 300); g.fillText("en CD", 80, 430);
    const datos = [[String(r.discos), "CD grabados"], [String(horasDe(r.segundos)).replace(".", ","), "horas de música"],
      [String(r.canciones), "canciones"], [String(r.artistas), "artistas"]];
    datos.forEach(([n, t], i) => {
      const x = 80 + (i % 2) * 470, y = 640 + Math.floor(i / 2) * 230;
      g.font = `700 120px ${F}`; g.fillText(n, x, y);
      g.font = `400 40px ${F}`; g.fillStyle = "#EBDDB0"; g.fillText(t, x + 4, y + 56); g.fillStyle = "#fff";
    });
    g.fillStyle = "rgba(255,255,255,.18)"; g.fillRect(80, 1010, W - 160, 2); g.fillStyle = "#fff";
    const filas = [r.artista && ["Artista del año", r.artista.nombre], r.cancion && r.cancion.veces > 1 && ["La que más repites", r.cancion.titulo],
      r.mes && ["Mes con más CD", cap(r.mes.nombre)]].filter(Boolean);
    filas.forEach(([k, v], i) => {
      const y = 1080 + i * 70;
      g.font = `400 36px ${F}`; g.fillStyle = "#EBDDB0"; g.fillText(k, 80, y);
      g.font = `600 40px ${F}`; g.fillStyle = "#fff"; g.fillText(recorta(g, v, W - 560), 480, y);
    });
    g.font = `400 30px ${F}`; g.fillStyle = "#EBDDB0"; g.fillText("Hecho con ListaCD", 80, H - 50);
  }
  async function guardarPoster() {
    const b = $("ex-guardar"), cv = $("ex-poster");
    b.disabled = true; b.textContent = "Guardando…";
    const r = (await api("resumen_guardar", cv.toDataURL("image/png"), X.resumen.año)) || { ok: false, message: "No se pudo guardar." };
    b.disabled = false; b.textContent = r.ok ? "Guardar otra vez" : "Volver a intentarlo";
    $("ex-guardado").textContent = r.message || "";
    $("ex-carpeta").hidden = !r.ok;
    if (r.ok) sonar("preparado");
  }

  // ================================================================ bandeja y cerrar
  function preguntarCerrar(e) {
    const d = $("dlg-cerrar");
    if (d.open) return;
    const que = e.grabando ? `ListaCD está grabando el CD ${S.burnDisc || ""}`.trim() : S.busy ? "ListaCD está preparando los CD"
      : `Tienes una preparación programada a las ${X.programa.hora || ""}`.trim();
    $("ex-c-h").textContent = que;
    $("ex-c-t").textContent = e.grabando
      ? "Si cierras ahora, el CD quedará inservible. Puedes esconder ListaCD junto al reloj: seguirá grabando y te avisaremos al terminar."
      : S.busy ? "Si cierras, se cancela la preparación. Puedes esconder ListaCD junto al reloj: seguirá trabajando y te avisaremos al terminar."
      : "Si cierras, no se preparará. Puedes esconder ListaCD junto al reloj hasta entonces.";
    $("ex-c-cerrar").textContent = e.grabando ? "Cerrar y estropear el CD" : S.busy ? "Cancelar y cerrar" : "Anular y cerrar";
    d.returnValue = ""; d.showModal(); $("ex-c-fondo").focus();
  }
  async function segundoPlano() {
    const r = await api("segundo_plano");
    if (r && !r.ok) tell("No se puede seguir en segundo plano", r.message);
  }

  // ================================================================ preparar más tarde
  function pintarPrograma() {
    const p = X.programa, chip = $("ex-prog-chip");
    chip.hidden = !p.activo;
    if (p.activo) $("ex-prog-chip-t").textContent = `Se prepara a las ${p.hora}`;
    const b = $("ex-luego");
    if (b) b.textContent = p.activo ? `Programado a las ${p.hora}` : "Preparar más tarde…";
  }
  function abrirLuego() {
    const d = $("dlg-luego"), p = X.programa;
    $("ex-l-nuevo").hidden = p.activo; $("ex-l-activo").hidden = !p.activo;
    $("ex-l-acc-nuevo").hidden = p.activo; $("ex-l-acc-activo").hidden = !p.activo;
    $("ex-l-err").hidden = true;
    $("ex-l-bandeja-l").hidden = !X.bandeja;
    if (p.activo) $("ex-l-texto").textContent = p.texto || `Se preparará a las ${p.hora}.`;
    d.showModal();
    (p.activo ? $("ex-l-anular") : $("ex-l-hora")).focus();
  }
  async function programar() {
    const hora = $("ex-l-hora").value;
    const r = (await api("programar", hora, excluidas(), typeof LISTAS === "undefined" ? null : LISTAS.orden, typeof LISTAS === "undefined" ? null : LISTAS.fijas)) || { ok: false, message: "No se pudo programar." };
    if (!r.ok) { $("ex-l-err").textContent = r.message; $("ex-l-err").hidden = false; $("ex-l-hora").focus(); return; }
    X.programa = { ...r, activo: true };
    $("dlg-luego").close(); pintarPrograma();
    if (X.bandeja && $("ex-l-bandeja").checked) segundoPlano();
    else tell(`Se preparará a las ${r.hora}`, `${r.texto} Puedes seguir usando ListaCD mientras tanto.`);
  }
  async function anularPrograma() {
    await api("programa_cancelar"); X.programa = { activo: false };
    $("dlg-luego").close(); pintarPrograma();
  }

  // ================================================================ entradas (cabecera e historial)
  function pintarEntradas() {
    const tiene = X.años.length > 0, año = X.años.includes(añoActual()) ? añoActual() : X.años[0];
    $("ex-año-btn").hidden = !tiene;
    $("ex-año-btn-t").textContent = `Tu ${año || añoActual()}`;
    $("ex-hist-año").hidden = !tiene;
    $("ex-hist-año-t").textContent = `Ver tu ${año || añoActual()} en CD`;
    $("ex-hist-logros").hidden = !X.ajustes.logros;
    // La cifra la da Python (extras_info); hasta que llega no se inventa ninguna
    $("ex-hist-logros-t").textContent = X.logros.total ? `Tus logros: ${X.logros.hechos} de ${X.logros.total}` : "Tus logros";
    X.añoElegido = año;
  }
  async function refrescar() {
    const i = await api("extras_info"); if (!i) return;
    X.ajustes = i.ajustes; X.bandeja = i.bandeja; X.años = i.años || []; X.logros = i.logros || X.logros;
    X.programa = i.programa || { activo: false };
    pintarEntradas(); pintarPrograma();
  }

  // ================================================================ eventos de Python
  function evento(e) {
    switch (e.type) {
      case "loaded":
        sonar("cargado");
        if (X.programa.activo) anularPrograma();  // otra lista: lo programado ya no vale
        break;
      case "track": if (e.status === "Lista") sonar("tick"); break;
      case "job_done": if (!e.cancelled) sonar(e.discs && e.discs.length ? "preparado" : "error"); break;
      case "burn_done": sonar(e.more ? "grabado" : "final"); refrescar(); break;
      case "load_error": case "job_error": case "burn_error": case "cover_error": sonar("error"); break;
      case "logros": mostrarLogros(e.nuevos); break;
      case "cerrar": preguntarCerrar(e); break;
      case "programa":
        X.programa = { activo: false }; pintarPrograma();
        if (e.estado === "empezado") { if (S.col) empezoPreparar(e.excluded || []); }
        else if (e.estado === "anulado") tell("Se anuló lo programado", "Cambiaste de lista, así que no se ha preparado nada. Prográmalo otra vez si quieres.");
        else tell("No se pudo empezar a preparar", "Algo lo impidió a la hora programada. Pulsa «Preparar» para hacerlo ahora.");
        break;
    }
  }

  // ================================================================ montaje
  const ICONO_AÑO = '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="9" r="5.6"/><circle cx="7" cy="9" r="1.4"/><path d="M12.5 1.2v3.2M10.9 2.8h3.2"/></svg>';
  function montar() {
    document.body.insertAdjacentHTML("beforeend", `
<div class="ex-toasts" id="ex-toasts"></div>
<canvas class="ex-confeti" id="ex-confeti" aria-hidden="true"></canvas>
<dialog id="dlg-logros" aria-labelledby="ex-lg-h">
  <form method="dialog" class="dlg ex-vitrina">
    <h2 id="ex-lg-h">Tus logros</h2>
    <p class="ayuda" id="ex-lg-n"></p>
    <ul class="ex-pegatinas" id="ex-pegatinas"></ul>
    <div class="acciones"><button value="ok" class="btn primario">Cerrar</button></div>
  </form>
</dialog>
<dialog id="dlg-año" class="ex-año" aria-labelledby="ex-año-h">
  <span class="cdr ex-año-cdr" id="ex-año-cdr" style="--lleno:1;--grab:0" aria-hidden="true"></span>
  <div class="ex-año-cab">
    <h2 id="ex-año-h" class="sr">Tu año en CD</h2>
    <ol class="ex-segs" id="ex-segs" aria-hidden="true"></ol>
    <label class="sr" for="ex-año-sel">Año</label><select id="ex-año-sel" class="ex-sel"></select>
    <button type="button" class="btn inverso icono" id="ex-año-x" aria-label="Cerrar el resumen"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M3.5 3.5l7 7M10.5 3.5l-7 7"/></svg></button>
  </div>
  <section class="ex-carta" id="ex-carta" aria-live="polite" aria-roledescription="tarjeta"></section>
  <div class="ex-año-pie">
    <span class="num" id="ex-año-pos"></span>
    <button type="button" class="btn inverso" id="ex-ant">Anterior</button>
    <button type="button" class="btn inverso primario" id="ex-sig">Siguiente</button>
  </div>
</dialog>
<dialog id="dlg-cerrar" aria-labelledby="ex-c-h">
  <form method="dialog" class="dlg peq">
    <h2 id="ex-c-h"></h2>
    <p id="ex-c-t"></p>
    <div class="acciones ex-acc-3">
      <button value="cerrar" class="btn peligro" id="ex-c-cerrar"></button>
      <span class="ex-hueco"></span>
      <button value="volver" class="btn" id="ex-c-volver">No cerrar</button>
      <button value="fondo" class="btn primario" id="ex-c-fondo">Seguir en segundo plano</button>
    </div>
  </form>
</dialog>
<dialog id="dlg-luego" aria-labelledby="ex-l-h">
  <form method="dialog" class="dlg peq">
    <h2 id="ex-l-h">Preparar más tarde</h2>
    <div id="ex-l-nuevo" class="ex-l">
      <p>ListaCD empezará a preparar los CD sola, a la hora que elijas. Deja el ordenador encendido y ListaCD abierta: no dejaremos que se suspenda.</p>
      <label class="f">Empezar a las<input type="time" id="ex-l-hora" value="02:00" required></label>
      <label class="casilla" id="ex-l-bandeja-l"><input type="checkbox" id="ex-l-bandeja" checked>Esconder ListaCD junto al reloj hasta entonces</label>
      <p class="ex-error" id="ex-l-err" role="alert" hidden></p>
    </div>
    <div id="ex-l-activo" hidden><p id="ex-l-texto"></p></div>
    <div class="acciones" id="ex-l-acc-nuevo">
      <button value="cancel" class="btn">Cancelar</button>
      <button type="button" class="btn primario" id="ex-l-ok">Programar</button>
    </div>
    <div class="acciones" id="ex-l-acc-activo" hidden>
      <button type="button" class="btn" id="ex-l-anular">Anular</button>
      <button type="button" class="btn" id="ex-l-ya">Empezar ahora</button>
      <button value="ok" class="btn primario">Cerrar</button>
    </div>
  </form>
</dialog>`);
    // Cabecera: «Tu 2026» y lo programado
    $("atajos").insertAdjacentHTML("beforebegin",
      `<button class="btn-q ex-chip" id="ex-prog-chip" hidden><svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.2"/><path d="M8 4.6V8l2.4 1.6"/></svg><span id="ex-prog-chip-t"></span></button>
       <button class="btn-q" id="ex-año-btn" hidden>${ICONO_AÑO}<span id="ex-año-btn-t"></span></button>`);
    // «Tus últimos CD»: el resumen del año y la vitrina
    $("hist").insertAdjacentHTML("afterend", `<div class="ex-hist">
      <button type="button" class="ex-hist-b" id="ex-hist-año" hidden>${ICONO_AÑO}<span id="ex-hist-año-t"></span></button>
      <button type="button" class="ex-hist-b" id="ex-hist-logros"><span class="ex-sello mini" style="--c:var(--acento);--giro:-5deg" aria-hidden="true"><span>1</span></span><span id="ex-hist-logros-t"></span></button></div>`);
    // Ajustes: interruptores de los extras (su propia sección)
    $("aj-extras").insertAdjacentHTML("beforeend", `<h3 class="ex-aj-h">Extras</h3>
      <label class="casilla"><input type="checkbox" id="ex-s-sonidos">Sonidos</label>
      <p class="ayuda">Un acorde al grabar cada CD y avisos suaves. Útil si te vas a otra habitación mientras graba.</p>
      <label class="casilla"><input type="checkbox" id="ex-s-logros">Logros y celebraciones</label>
      <p class="ayuda">Pegatinas por tus hitos («Primer CD», «Maratón»…) con un poco de confeti, y el resumen de tu año.</p>
      <label class="casilla" id="ex-s-bandeja-l"><input type="checkbox" id="ex-s-bandeja">Al cerrar, ofrecer seguir junto al reloj</label>
      <p class="ayuda" id="ex-s-bandeja-a">Si cierras mientras prepara o graba, ListaCD puede seguir escondida en la bandeja del sistema y avisarte al terminar.</p>`);
    // «Preparar más tarde…» junto a «Preparar»
    $("prepare").insertAdjacentHTML("beforebegin", '<button type="button" class="btn" id="ex-luego">Preparar más tarde…</button>');
    new MutationObserver(() => { $("ex-luego").disabled = $("prepare").disabled && !X.programa.activo; })
      .observe($("prepare"), { attributes: true, attributeFilter: ["disabled"] });
    $("ex-luego").disabled = $("prepare").disabled;

    $("ex-año-btn").addEventListener("click", () => abrirAño());
    $("ex-hist-año").addEventListener("click", () => abrirAño());
    $("ex-hist-logros").addEventListener("click", abrirLogros);
    $("ex-año-x").addEventListener("click", () => $("dlg-año").close());
    $("ex-ant").addEventListener("click", () => moverCarta(-1));
    $("ex-sig").addEventListener("click", () => moverCarta(1));
    $("ex-año-sel").addEventListener("change", (ev) => abrirAño(+ev.target.value));
    $("dlg-año").addEventListener("keydown", (ev) => {
      if (ev.target.closest("select")) return;
      if (ev.key === "ArrowRight") { ev.preventDefault(); moverCarta(1); }
      if (ev.key === "ArrowLeft") { ev.preventDefault(); moverCarta(-1); }
    });
    $("dlg-cerrar").addEventListener("close", () => {
      const v = $("dlg-cerrar").returnValue;
      if (v === "fondo") segundoPlano();
      else if (v === "cerrar") api("cerrar_ya");
    });
    $("ex-prog-chip").addEventListener("click", abrirLuego);
    $("ex-luego").addEventListener("click", abrirLuego);
    $("ex-l-ok").addEventListener("click", programar);
    $("ex-l-hora").addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); programar(); } });
    $("ex-l-anular").addEventListener("click", anularPrograma);
    $("ex-l-ya").addEventListener("click", async () => { await anularPrograma(); prepare(); });
    // Ajustes: se rellenan al abrir y se guardan con «Guardar»
    $("open-settings").addEventListener("click", () => {
      $("ex-s-sonidos").checked = X.ajustes.sonidos; $("ex-s-logros").checked = X.ajustes.logros;
      $("ex-s-bandeja").checked = X.ajustes.bandeja;
      $("ex-s-bandeja-l").hidden = $("ex-s-bandeja-a").hidden = !X.bandeja;
    });
    $("dlg-settings").addEventListener("close", async () => {
      if ($("dlg-settings").returnValue !== "save") return;
      const i = await api("extras_guardar", { sonidos: $("ex-s-sonidos").checked, logros: $("ex-s-logros").checked, bandeja: $("ex-s-bandeja").checked });
      if (i) { X.ajustes = i.ajustes; pintarEntradas(); }
    });
    // El título de la página (progreso) también en la ventana de Windows y su botón de la barra de tareas
    const titulo = document.querySelector("title");
    new MutationObserver(() => api("set_window_title", document.title)).observe(titulo, { childList: true, characterData: true, subtree: true });
  }

  async function iniciar() {
    if (typeof S === "undefined" || !S.api) return setTimeout(iniciar, 60);
    await refrescar();
    pintarEntradas();
    const previos = await api("logros_comprobar");  // lo ya grabado antes de tener logros
    if (previos && previos.length) setTimeout(() => mostrarLogros(previos, true), 900);
  }

  montar();
  window.EXTRAS = { evento, sonar, abrirAño, abrirLogros, mostrarLogros, abrirLuego, pintarPoster, X, cartas };
  iniciar();
})();
