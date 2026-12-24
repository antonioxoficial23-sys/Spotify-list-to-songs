"use strict";
// Animaciones de «Preparando» (L):
//   6 Cada canción preparada dibuja su forma de onda (la real, con Api.waveform, o una inventada y siempre
//     igual para esa canción) y la onda se enrolla en un surco del disco, que va girando y llenándose.
//   7 Debajo, una carretera vista desde arriba: cada canción lista planta un cartel kilométrico y el coche
//     avanza; al terminar, cruza la meta.
// Es un único <canvas> decorativo (aria-hidden): el progreso de verdad sigue en el texto y la barra.
(() => {
  const A = (window.ANIM ||= {});
  const $ = (id) => document.getElementById(id);
  const dpr = () => Math.min(2, window.devicePixelRatio || 1);
  const T = {
    caja: null, cv: null, surcos: null, cola: [], actual: null, hechas: [], giro: 0, bucle: 0, total: 0,
    coche: 0, colores: null, ultimo: 0, cache: {}, meta: null, carteles: [],
  };
  const preparando = () => typeof S !== "undefined" && S.busy && !S.burning && !S.prepared;

  function colores() {
    const c = (n, d) => A.css(n) || d;
    return { acento: c("--acento", "teal"), texto: c("--texto", "black"), texto3: c("--texto-3", "gray"), sup: c("--superficie", "white"),
      linea: c("--linea", "lightgray"), hundido: c("--hundido", "whitesmoke"), pista: c("--pista-b", "cadetblue"), sobre: c("--sobre-acento", "white"),
      aviso: c("--aviso", "darkgoldenrod") };
  }
  function montar() {
    if (T.caja) return;
    const ref = $("prep-discos"); if (!ref) return;
    T.caja = document.createElement("div");
    T.caja.className = "anim-taller"; T.caja.setAttribute("aria-hidden", "true");
    T.caja.innerHTML = '<canvas class="anim-taller-cv"></canvas>';
    ref.after(T.caja);
    T.cv = T.caja.firstChild;
    new ResizeObserver(medir).observe(T.caja);
  }
  function medir() {
    const r = T.caja.getBoundingClientRect(); if (!r.width) return;
    T.cv.width = Math.round(r.width * dpr()); T.cv.height = Math.round(r.height * dpr());
    T.cv.style.width = `${r.width}px`; T.cv.style.height = `${r.height}px`;
    T.surcos = null; repintarSurcos();
  }
  // Medidas: el disco a la izquierda; la onda se dibuja a su derecha y la carretera ocupa la franja baja
  function geo() {
    const W = T.cv.width, H = T.cv.height, k = dpr();
    const R = Math.min(H * 0.5 - 6 * k, 86 * k), cx = R + 10 * k, cy = H / 2;
    const x0 = cx + R + 24 * k;
    return { W, H, k, R, cx, cy, rIn: R * 0.34, onda: { x: x0, y: H * 0.3, w: Math.min(W - x0 - 12 * k, 360 * k), a: H * 0.16 },
      road: { x: x0, y: H * 0.56, w: W - x0 - 10 * k, h: Math.min(H * 0.34, 46 * k) } };
  }

  // ------------------------------------------------------------ formas de onda
  function sintetica(i) {  // inventada pero estable: la misma canción siempre tiene la misma onda
    let s = A.hash(`${i}|${(pistaDe(i) || {}).title || ""}`) || 1;
    const rnd = () => ((s = (s * 1103515245 + 12345) >>> 0) / 4294967296);
    const out = []; let v = 0.5;
    for (let k = 0; k < 200; k++) {
      v += (rnd() - 0.5) * 0.35; v = Math.max(0.15, Math.min(1, v));
      const env = Math.min(1, k / 14) * Math.min(1, (200 - k) / 18);
      out.push(Math.max(0.05, v * env * (0.65 + rnd() * 0.35)));
    }
    return out;
  }
  const pistaDe = (i) => (typeof S !== "undefined" && S.col ? S.col.tracks[i - 1] : null);
  async function picos(i) {
    if (T.cache[i]) return T.cache[i];
    let p = null;
    try {
      const r = S.api && S.api.waveform ? await S.api.waveform(i, 200) : null;
      if (r && r.ok && r.picos && r.picos.length > 8) p = r.picos;
    } catch (_) {}
    return (T.cache[i] = { picos: p || sintetica(i), real: !!p });
  }

  // Radio del surco de la canción: por orden de llegada, del centro hacia fuera
  const radioDe = (g, n) => g.rIn + (g.R * 0.95 - g.rIn) * ((n + 0.5) / Math.max(T.total, n + 1, 1));
  function anillo(c, g, pk, n, alfa, giro = 0) {
    const r0 = radioDe(g, n), amp = Math.max(1.1 * g.k, ((g.R * 0.95 - g.rIn) / Math.max(T.total, 1)) * 0.48);
    c.beginPath();
    for (let j = 0; j <= pk.length; j++) {
      const v = pk[j % pk.length], a = -Math.PI / 2 + (j / pk.length) * Math.PI * 2 + giro;
      const r = r0 + (v - 0.5) * amp * 1.6;
      j ? c.lineTo(g.cx + Math.cos(a) * r, g.cy + Math.sin(a) * r) : c.moveTo(g.cx + Math.cos(a) * r, g.cy + Math.sin(a) * r);
    }
    c.globalAlpha = alfa; c.stroke(); c.globalAlpha = 1;
  }
  // Los surcos ya enrollados se pintan una vez en un lienzo aparte (y ese lienzo es el que gira)
  function repintarSurcos() {
    if (!T.cv || !T.cv.width) return;
    const g = geo();
    T.surcos ||= document.createElement("canvas");
    T.surcos.width = T.cv.width; T.surcos.height = T.cv.height;
    const c = T.surcos.getContext("2d");
    c.lineWidth = Math.max(1, g.k * 1.1); c.lineJoin = "round";
    T.hechas.forEach((h, n) => { c.strokeStyle = n % 2 ? T.colores.pista : T.colores.acento; anillo(c, g, h.picos, n, 0.92); });
  }

  // ------------------------------------------------------------ dibujo de cada fotograma
  function disco(c, g) {
    const C = T.colores;
    c.save();
    // Cara del CD: plata con reflejos (degradado cónico con el acento muy rebajado) y el hueco central
    const fondo = c.createRadialGradient(g.cx, g.cy, g.rIn * 0.5, g.cx, g.cy, g.R);
    fondo.addColorStop(0, C.hundido); fondo.addColorStop(1, C.sup);
    c.fillStyle = fondo; c.beginPath(); c.arc(g.cx, g.cy, g.R, 0, 7); c.fill();
    if (c.createConicGradient) {
      const iri = c.createConicGradient(T.giro * 0.6, g.cx, g.cy);
      [0, 0.17, 0.33, 0.5, 0.67, 0.83, 1].forEach((p, k) => iri.addColorStop(p, k % 2 ? "rgba(255,255,255,0)" : C.acento));
      c.globalAlpha = 0.1; c.fillStyle = iri; c.beginPath(); c.arc(g.cx, g.cy, g.R, 0, 7); c.fill(); c.globalAlpha = 1;
    }
    c.strokeStyle = C.linea; c.lineWidth = g.k; c.beginPath(); c.arc(g.cx, g.cy, g.R, 0, 7); c.stroke();
    // Surcos ya hechos, girando
    if (T.surcos) {
      c.translate(g.cx, g.cy); c.rotate(T.giro); c.translate(-g.cx, -g.cy);
      c.drawImage(T.surcos, 0, 0);
      c.setTransform(1, 0, 0, 1, 0, 0);
    }
    c.fillStyle = C.sup; c.beginPath(); c.arc(g.cx, g.cy, g.rIn * 0.82, 0, 7); c.fill();
    c.strokeStyle = C.linea; c.beginPath(); c.arc(g.cx, g.cy, g.rIn * 0.82, 0, 7); c.stroke();
    c.fillStyle = C.hundido; c.beginPath(); c.arc(g.cx, g.cy, g.rIn * 0.36, 0, 7); c.fill();
    // Número de canciones dentro del hueco
    c.fillStyle = C.texto; c.font = `600 ${Math.round(g.rIn * 0.44)}px ${A.css("--f") || "sans-serif"}`;
    c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(String(T.hechas.length), g.cx, g.cy - g.rIn * 0.56 + g.rIn * 0.56);
    c.restore();
  }
  // La onda de la canción que acaba de quedar lista: se dibuja en línea y se enrolla en su surco
  function ondaActual(c, g, ahora) {
    const a = T.actual; if (!a) return;
    const p = Math.min(1, (ahora - a.t0) / a.dur), pk = a.picos, N = pk.length;
    const trazo = Math.min(1, p / 0.42), enrolla = Math.max(0, (p - 0.42) / 0.58);
    const e = enrolla < 0.5 ? 4 * enrolla ** 3 : 1 - (-2 * enrolla + 2) ** 3 / 2;
    const r0 = radioDe(g, a.n), amp = Math.max(1.1 * g.k, ((g.R * 0.95 - g.rIn) / Math.max(T.total, 1)) * 0.48);
    c.save();
    c.lineWidth = Math.max(1.2, g.k * 1.6) * (1 - e * 0.35); c.lineJoin = "round";
    c.strokeStyle = a.n % 2 ? T.colores.pista : T.colores.acento;
    c.beginPath();
    const hasta = Math.max(2, Math.floor(N * trazo));
    for (let j = 0; j < hasta; j++) {
      const v = pk[j];
      // en línea: barras arriba y abajo del eje (como un editor de audio)
      const lx = g.onda.x + (j / (N - 1)) * g.onda.w, ly = g.onda.y + (j % 2 ? -1 : 1) * v * g.onda.a;
      const ang = -Math.PI / 2 + (j / N) * Math.PI * 2 + T.giro, rr = r0 + (v - 0.5) * amp * 1.6;
      const px = g.cx + Math.cos(ang) * rr, py = g.cy + Math.sin(ang) * rr;
      const x = lx + (px - lx) * e, y = ly + (py - ly) * e;
      j ? c.lineTo(x, y) : c.moveTo(x, y);
    }
    c.globalAlpha = A.reducido() ? Math.min(1, p * 2) : 1;
    c.stroke();
    // Título de la canción junto a la onda mientras se dibuja
    if (e < 0.35) {
      const t = pistaDe(a.i);
      c.globalAlpha = 1 - e / 0.35;
      c.fillStyle = T.colores.texto; c.font = `600 ${Math.round(12 * g.k)}px ${A.css("--f") || "sans-serif"}`;
      c.textAlign = "left"; c.textBaseline = "alphabetic";
      if (t) c.fillText(`${a.i}. ${t.title}`.slice(0, 46), g.onda.x, g.onda.y - g.onda.a - 6 * g.k);
    }
    c.restore();
    if (p >= 1) {  // queda grabada en su surco
      T.hechas.push({ i: a.i, picos: pk });
      T.actual = null; repintarSurcos();
    }
  }
  // ---------------------------------------------- 7: carretera vista desde arriba
  function carretera(c, g, ahora) {
    const C = T.colores, R = g.road, k = g.k;
    if (R.w < 60 * k) return;
    const prog = T.meta ? 1 : Math.min(1, (S.done || 0) / Math.max(1, S.total || T.total || 1));
    // El coche persigue su posición con suavidad
    T.coche += (prog - T.coche) * (T.meta ? 0.12 : 0.06);
    c.save();
    // Arcén y asfalto
    c.fillStyle = C.texto; c.globalAlpha = 0.86;
    c.beginPath(); c.roundRect ? c.roundRect(R.x, R.y, R.w, R.h, 6 * k) : c.rect(R.x, R.y, R.w, R.h); c.fill();
    c.globalAlpha = 1;
    // Línea discontinua que corre (más deprisa cuando trabaja)
    const vel = preparando() || T.meta ? 1 : 0.15;
    T.raya = ((T.raya || 0) + vel * 2.4 * k) % (28 * k);
    c.strokeStyle = C.sup; c.lineWidth = 2 * k; c.setLineDash([14 * k, 14 * k]); c.lineDashOffset = T.raya;
    c.beginPath(); c.moveTo(R.x + 8 * k, R.y + R.h / 2); c.lineTo(R.x + R.w - 8 * k, R.y + R.h / 2); c.stroke();
    c.setLineDash([]);
    // Meta a cuadros
    const xm = R.x + R.w - 16 * k, cuad = R.h / 6;
    for (let f = 0; f < 6; f++) for (let col = 0; col < 2; col++) {
      c.fillStyle = (f + col) % 2 ? C.texto : C.sup;
      c.fillRect(xm + col * cuad, R.y + f * cuad, cuad, cuad);
    }
    // Carteles kilométricos: uno por canción lista, a lo largo del arcén de arriba
    const largo = R.w - 40 * k, total = Math.max(1, S.total || T.total || 1);
    T.carteles.forEach((ct, n) => {
      const x = R.x + 12 * k + largo * ((n + 1) / total);
      const vida = Math.min(1, (ahora - ct.t0) / 260), sube = A.reducido() ? 1 : 1 - (1 - vida) ** 3;
      const ys = R.y - 4 * k - 16 * k * sube;
      c.globalAlpha = A.reducido() ? vida : 1;
      c.strokeStyle = C.texto3; c.lineWidth = k; c.beginPath(); c.moveTo(x, R.y - 2 * k); c.lineTo(x, ys + 10 * k); c.stroke();
      if (total <= 40 || n % Math.ceil(total / 40) === 0 || n === T.carteles.length - 1) {
        c.fillStyle = C.acento; const w = 18 * k, h = 11 * k;
        c.beginPath(); c.roundRect ? c.roundRect(x - w / 2, ys, w, h, 2 * k) : c.rect(x - w / 2, ys, w, h); c.fill();
        c.fillStyle = C.sobre; c.font = `700 ${Math.round(8 * k)}px ${A.css("--f") || "sans-serif"}`; c.textAlign = "center"; c.textBaseline = "middle";
        c.fillText(String(ct.i), x, ys + h / 2 + 0.5 * k);
      }
      c.globalAlpha = 1;
    });
    // El coche (visto desde arriba, mirando a la derecha)
    const cx = R.x + 12 * k + largo * T.coche, cy = R.y + R.h * 0.72, L = 26 * k, An = 13 * k;
    const bote = A.reducido() ? 0 : Math.sin(ahora / 70) * 0.4 * k * vel;
    c.translate(cx, cy + bote);
    c.fillStyle = C.texto; [[-L * 0.3, -An / 2], [L * 0.22, -An / 2], [-L * 0.3, An / 2 - 3 * k], [L * 0.22, An / 2 - 3 * k]]
      .forEach(([x, y]) => c.fillRect(x, y - 0.5 * k, 7 * k, 4 * k));
    c.fillStyle = C.acento; c.beginPath();
    c.roundRect ? c.roundRect(-L / 2, -An / 2 + k, L, An - 2 * k, 4 * k) : c.rect(-L / 2, -An / 2 + k, L, An - 2 * k); c.fill();
    c.fillStyle = C.sup; c.globalAlpha = 0.85;
    c.fillRect(L * 0.06, -An / 2 + 3 * k, 5 * k, An - 6 * k);  // parabrisas
    c.globalAlpha = 0.5; c.fillRect(-L * 0.36, -An / 2 + 3.5 * k, 3 * k, An - 7 * k);  // luna trasera
    c.globalAlpha = 1;
    if (T.meta) {  // faros encendidos al llegar
      c.fillStyle = C.sup; c.globalAlpha = 0.35 + 0.25 * Math.sin(ahora / 90);
      c.beginPath(); c.moveTo(L / 2, -An / 3); c.lineTo(L / 2 + 22 * k, -An); c.lineTo(L / 2 + 22 * k, An); c.lineTo(L / 2, An / 3); c.fill();
      c.globalAlpha = 1;
    }
    c.restore();
  }

  function fotograma(ahora) {
    T.bucle = 0;
    if (!T.cv || !T.caja.offsetParent || !T.cv.width) { if (preparando()) T.bucle = requestAnimationFrame(fotograma); return; }
    const c = T.cv.getContext("2d"), g = geo();
    T.rect = T.caja.getBoundingClientRect();
    c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, g.W, g.H);
    const dt = Math.min(64, ahora - (T.ultimo || ahora)); T.ultimo = ahora;
    if (!A.reducido()) T.giro += dt * (preparando() ? 0.0011 : 0.00025);
    if (!T.actual && T.cola.length) siguiente(ahora);
    disco(c, g); ondaActual(c, g, ahora); carretera(c, g, ahora);
    if (preparando() || T.actual || T.cola.length || Math.abs(T.coche - 1) > 0.002 && T.meta) T.bucle = requestAnimationFrame(fotograma);
  }
  const animar = () => { if (!T.bucle) T.bucle = requestAnimationFrame(fotograma); };
  function siguiente(ahora) {
    const s = T.cola.shift();
    // Si llegan muchas a la vez, cada una se enrolla más deprisa (la animación nunca se queda atrás)
    const dur = A.reducido() ? 320 : Math.max(260, 900 / (1 + T.cola.length * 0.6));
    T.actual = { ...s, t0: ahora, dur, n: T.hechas.length };
    A.apunta("onda");
  }

  // ------------------------------------------------------------ eventos
  function empezar() {
    montar(); if (!T.caja) return;
    T.colores = colores();
    T.cola = []; T.actual = null; T.hechas = []; T.carteles = []; T.coche = 0; T.meta = null; T.giro = 0; T.cache = {};
    const fuera = new Set(typeof excluidas === "function" ? excluidas() : []);
    T.total = S.col ? S.col.tracks.filter((_, k) => !fuera.has(k + 1)).length : 0;
    T.caja.hidden = !A.ajuste(); T.activo = true;
    medir(); A.apunta("carretera"); animar();
  }
  A.oir(async (e) => {
    if (!A.ajuste()) { if (T.caja) T.caja.hidden = true; return; }
    if (e.type === "track" && e.status === "Lista") {
      if (!T.activo) empezar();
      if (!T.caja || T.carteles.some((c) => c.i === e.index)) return;
      T.carteles.push({ i: e.index, t0: performance.now() });
      const p = await picos(e.index);
      T.cola.push({ i: e.index, picos: p.picos, real: p.real });
      animar();
    }
    if (e.type === "progress") animar();
    if (e.type === "job_done" || e.type === "job_error") {
      if (!e.cancelled && e.discs && e.discs.length && T.activo) meta();
      T.activo = false;
    }
  });
  // Al pulsar «Preparar» (busy pasa a true) se reinicia el taller
  let antes = false;
  setInterval(() => {
    const ahora = preparando();
    if (ahora && !antes && !T.activo) empezar();
    antes = ahora;
  }, 200);

  // Meta: la vista cambia a «Grabar» al terminar, así que la carretera se queda un momento flotando
  // donde estaba y el coche cruza la meta (no bloquea nada: pointer-events none).
  function meta() {
    if (!T.cv || !T.cv.width) return;
    A.apunta("meta");
    T.meta = { t0: performance.now() };
    const r = T.rect;  // la vista ya ha cambiado: se usa dónde estaba en el último fotograma
    if (!r || !r.width || A.reducido()) return;
    const flota = document.createElement("div");
    flota.className = "anim-meta"; flota.setAttribute("aria-hidden", "true");
    Object.assign(flota.style, { left: `${r.left}px`, top: `${Math.max(60, r.top)}px`, width: `${r.width}px`, height: `${r.height}px` });
    flota.innerHTML = '<span class="anim-meta-t">¡Meta! Todo preparado</span>';
    flota.prepend(T.cv);
    document.body.append(flota);
    T.coche = Math.min(T.coche, 0.86);
    const bucle = (ahora) => {
      const c = T.cv.getContext("2d"), g = geo();
      c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, g.W, g.H);
      T.giro += 0.03; disco(c, g); carretera(c, g, ahora);
      if (ahora - T.meta.t0 < 1500) requestAnimationFrame(bucle);
    };
    requestAnimationFrame(bucle);
    setTimeout(() => { flota.classList.add("fuera"); }, 1300);
    setTimeout(() => { T.caja.prepend(T.cv); flota.remove(); }, 1700);
  }

  Object.assign(A, { taller: T, ondaSintetica: sintetica });
})();
