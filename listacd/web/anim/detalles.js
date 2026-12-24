"use strict";
// Animaciones de ListaCD (L): núcleo compartido + detalles que se notan en toda la app.
//   · ANIM.activas(): ¿se anima? (ajuste «Animaciones» y sin «reducir movimiento»). Lo leen también los
//     archivos de K (anim/*.js). Con reducir movimiento, cada animación se cambia por un fundido.
//   · 13 Cursor-disco que gira más deprisa cuando la app trabaja.
//   · 14 Botones con presión física (en anim.css; aquí solo el «rebote» al soltar).
//   · 15 Cambio de pestaña como un cambio de pista (giro de un cuarto con perspectiva).
//   · El ajuste «Animaciones» en Ajustes › Extras (se guarda con los extras en Python).
// Todo lo que se dibuja es decorativo (aria-hidden) y usa solo las variables CSS de la marca.
(() => {
  const A = (window.ANIM ||= {});
  const LS = "listacd.animaciones";
  const $ = (id) => document.getElementById(id);
  const reducido = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  // La demo (tools/web_demo.js) las apaga salvo con ?anim=1, para que capturas y pruebas no dependan de ellas
  const demoApagadas = !!window.ANIM_DEMO_APAGADAS;
  let ajuste = !demoApagadas && localStorage.getItem(LS) !== "0";

  // ------------------------------------------------------------ utilidades comunes
  const css = (nombre, el = document.documentElement) => getComputedStyle(el).getPropertyValue(nombre).trim();
  // Color de la marca → [h, s, l] (acepta #rgb, #rrggbb y rgb()); sirve para inventar colores coherentes
  function hsl(color) {
    const c = document.createElement("canvas").getContext("2d");
    c.fillStyle = "#000"; c.fillStyle = color || "#000";
    const v = c.fillStyle; let r, g, b;
    if (v.startsWith("#")) [r, g, b] = [1, 3, 5].map((k) => parseInt(v.slice(k, k + 2), 16) / 255);
    else [r, g, b] = (v.match(/[\d.]+/g) || [0, 0, 0]).slice(0, 3).map((x) => +x / 255);
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, d = mx - mn;
    let h = 0, s = 0;
    if (d) {
      s = d / (1 - Math.abs(2 * l - 1));
      h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
      h = (h * 60 + 360) % 360;
    }
    return [h, s * 100, l * 100];
  }
  const hash = (t) => [...String(t)].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7);
  // Un color por canción: el acento de la marca girado en el círculo cromático (siempre el mismo por título)
  function colorDe(texto, k = 0) {
    const [h, s] = hsl(css("--acento"));
    const n = hash(texto) + k * 97;
    return `hsl(${Math.round((h + ((n % 7) - 3) * 24 + 360) % 360)} ${Math.max(40, Math.min(72, s))}% ${34 + (n % 5) * 6}%)`;
  }
  // Capa decorativa a pantalla completa. Se salta con clic o Esc (nunca atrapa al usuario)
  function capa(clase, alSaltar) {
    const el = document.createElement("div");
    el.className = `anim-capa ${clase}`; el.setAttribute("aria-hidden", "true");
    const saltar = (ev) => {
      if (ev.type === "keydown" && ev.key !== "Escape") return;
      quitar(); if (alSaltar) alSaltar();
    };
    const quitar = () => { el.remove(); removeEventListener("keydown", saltar, true); };
    el.addEventListener("pointerdown", saltar);
    addEventListener("keydown", saltar, true);
    el.quitar = quitar;
    document.body.append(el);
    return el;
  }
  const espera = (ms) => new Promise((r) => setTimeout(r, ms));
  // Registro de lo que se ha disparado (lo miran tools/probar_ui.js y la demo)
  A.hechas = A.hechas || [];
  const apunta = (nombre) => { A.hechas.push(reducido() ? `${nombre}:fundido` : nombre); };

  // Sonido de rotulador: ruido filtrado muy corto, con el ajuste «Sonidos» de los extras
  let ctx = null;
  function rotulador(dur = 0.25, vol = 0.05) {
    const ex = window.EXTRAS && window.EXTRAS.X;
    if (!ex || !ex.ajustes || !ex.ajustes.sonidos || !A.activas()) return;
    try {
      ctx ||= new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state === "suspended") ctx.resume();
      const t = ctx.currentTime + 0.01, n = Math.round(ctx.sampleRate * dur);
      const buf = ctx.createBuffer(1, n, ctx.sampleRate), d = buf.getChannelData(0);
      for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (0.6 + 0.4 * Math.sin(i / 90));
      const src = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
      f.type = "bandpass"; f.frequency.value = 3200 + Math.random() * 900; f.Q.value = 1.4;
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(vol, t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      src.buffer = buf; src.connect(f).connect(g).connect(ctx.destination); src.start(t);
      A.sonidos = (A.sonidos || 0) + 1;
    } catch (_) { /* el sonido nunca debe molestar */ }
  }

  Object.assign(A, {
    activas: () => ajuste && !reducido() && document.documentElement.dataset.animaciones !== "no",
    reducido,
    ajuste: () => ajuste,
    css, hsl, colorDe, hash, capa, espera, apunta, rotulador,
  });
  const marcar = () => {
    document.documentElement.dataset.anim = !ajuste ? "no" : reducido() ? "fundido" : "si";
  };
  marcar();
  matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", marcar);

  // ------------------------------------------------------------ eventos de Python → cada animación
  const oyentes = (A._oyentes ||= []);
  A.oir = (fn) => oyentes.push(fn);
  A.evento = (e) => { for (const fn of oyentes) { try { fn(e); } catch (err) { console.error(err); } } };

  // ============================================================ 13. cursor-disco
  // Un CD pequeño como cursor (SVG en data URL). No se puede animar un cursor con CSS, así que se cambia
  // entre 8 fotogramas: despacio en reposo, deprisa si la app trabaja (prepara, graba, carga).
  const FOTOS = 8;
  let fotos = [], fotosMano = [], foto = 0, ultimoMov = 0, relojCursor = 0;
  function svgDisco(giro, colorA, colorT, mano, w) {
    const r = mano ? 9.5 : 8.5;
    const s = `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
      <g transform="rotate(${giro} 12 12)">
        <circle cx="12" cy="12" r="${r}" fill="${colorT}"/>
        <circle cx="12" cy="12" r="${r - 1.2}" fill="${mano ? colorA : w}"/>
        <path d="M12 12 L12 ${12 - r + 1.4} A${r - 1.4} ${r - 1.4} 0 0 1 ${12 + (r - 1.4) * 0.87} ${12 - (r - 1.4) * 0.5} Z" fill="${mano ? w : colorA}" opacity=".55"/>
        <circle cx="12" cy="12" r="3.1" fill="${colorT}"/><circle cx="12" cy="12" r="1.3" fill="${w}"/>
      </g></svg>`;
    return `url("data:image/svg+xml,${encodeURIComponent(s.replace(/\s+/g, " "))}") 12 12`;
  }
  function prepararCursor() {
    const a = css("--acento") || "teal", t = css("--texto") || "black", w = css("--superficie") || "white";
    fotos = Array.from({ length: FOTOS }, (_, k) => svgDisco((360 / FOTOS) * k, a, t, false, w));
    fotosMano = Array.from({ length: FOTOS }, (_, k) => svgDisco((360 / FOTOS) * k, a, t, true, w));
  }
  const trabajando = () => typeof S !== "undefined" && (S.busy || !!S.cargando);
  function pintarCursor() {
    const raiz = document.documentElement;
    if (!A.activas()) { raiz.classList.remove("anim-cursor"); return; }
    if (!fotos.length) prepararCursor();
    raiz.classList.add("anim-cursor");
    raiz.style.setProperty("--anim-cursor", `${fotos[foto]}, default`);
    raiz.style.setProperty("--anim-cursor-mano", `${fotosMano[foto]}, pointer`);
    raiz.classList.toggle("anim-trabaja", trabajando());
  }
  function latido() {
    // Solo se mueve si el ratón se ha movido hace poco y la ventana está a la vista (ahorra recálculos)
    const quieto = performance.now() - ultimoMov > 2500 || document.hidden;
    const trab = trabajando();
    if (!quieto && A.activas()) { foto = (foto + 1) % FOTOS; pintarCursor(); }
    relojCursor = setTimeout(latido, trab ? 70 : 420);
  }
  addEventListener("pointermove", () => { ultimoMov = performance.now(); }, { passive: true });
  A.cursor = { pintar: pintarCursor, fotograma: () => foto, trabajando };

  // ============================================================ 14. botones con presión
  // El hundido va en CSS (:active). Al soltar, un «muelle» corto: la clase anim-suelta lo dispara una vez.
  const BOTONES = ".btn, .btn-q, .tab, .segmentado button, .ex-hist-b, .flecha";
  addEventListener("pointerup", (ev) => {
    const b = ev.target.closest && ev.target.closest(BOTONES);
    if (!b || b.disabled || !A.activas()) return;
    b.classList.remove("anim-suelta"); void b.offsetWidth; b.classList.add("anim-suelta");
    setTimeout(() => b.classList.remove("anim-suelta"), 420);
  }, true);

  // ============================================================ 15. cambio de pestaña como cambio de pista
  // app.js llama a ANIM.pestaña(antes, después) justo antes de cambiar. Tras el render, la vista que se va
  // se deja a la vista un momento (inerte, fija en su sitio) y gira un cuarto hacia fuera; la nueva entra
  // girando desde el otro lado, como el salto de pista de una radio. Con reducir movimiento: fundido corto.
  const ORDEN = ["lista", "discos", "caratula"];
  let saliendo = null;
  function acabarSalida() {
    if (!saliendo) return;
    const { vieja, antes } = saliendo; saliendo = null;
    vieja.classList.remove("anim-pista-sale"); vieja.style.removeProperty("position");
    ["left", "top", "width", "height", "--anim-dir"].forEach((k) => vieja.style.removeProperty(k));
    vieja.inert = false;
    if (typeof S !== "undefined") vieja.hidden = S.pestaña !== antes;
  }
  A.pestaña = (antes, despues) => {
    if (!antes || antes === despues || !ajuste) return;
    const vieja = $(`v-${antes}`), nueva = $(`v-${despues}`);
    if (!vieja || !nueva || vieja.hidden) return;
    acabarSalida();
    apunta("pestaña");
    const dir = ORDEN.indexOf(despues) > ORDEN.indexOf(antes) ? 1 : -1;
    const r = vieja.getBoundingClientRect();
    // Después del render de app.js (que ya ha escondido la vieja)
    Promise.resolve().then(() => {
      if (!reducido()) {
        saliendo = { vieja, antes };
        vieja.hidden = false; vieja.inert = true;
        Object.assign(vieja.style, { position: "fixed", left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px` });
        vieja.style.setProperty("--anim-dir", dir);
        vieja.classList.add("anim-pista-sale");
        setTimeout(acabarSalida, 430);
      }
      nueva.style.setProperty("--anim-dir", dir);
      nueva.classList.remove("anim-pista-entra"); void nueva.offsetWidth; nueva.classList.add("anim-pista-entra");
      setTimeout(() => nueva.classList.remove("anim-pista-entra"), 520);
    });
    // Rótulo de pista, como el de la radio, saliendo de la pestaña: «02 ▸▸ Discos»
    const tab = $(`tab-${despues}`), rt = tab && tab.getBoundingClientRect();
    const n = ORDEN.indexOf(despues) + 1, nombre = { lista: "Lista", discos: "Discos", caratula: "Carátula" }[despues];
    const rot = document.createElement("div");
    rot.className = "anim-rotulo-pista"; rot.setAttribute("aria-hidden", "true");
    rot.innerHTML = `<b>${String(n).padStart(2, "0")}</b><span>${dir > 0 ? "▸▸" : "◂◂"}</span>${nombre}`;
    if (rt) { rot.style.left = `${rt.left + rt.width / 2}px`; rot.style.top = `${rt.bottom + 6}px`; }
    document.body.append(rot); setTimeout(() => rot.remove(), 900);
  };

  // ============================================================ ajuste «Animaciones»
  function montarAjuste() {
    const sec = $("aj-extras");
    if (!sec || $("anim-s")) return;
    sec.insertAdjacentHTML("beforeend", `
      <label class="casilla"><input type="checkbox" id="anim-s">Animaciones</label>
      <p class="ayuda" id="anim-s-a">Portadas que caen en el CD, discos que se llenan, el láser al grabar… Si tu ordenador pide
        «reducir movimiento», se cambian por fundidos suaves.</p>`);
    $("open-settings").addEventListener("click", () => { $("anim-s").checked = ajuste; });
    $("dlg-settings").addEventListener("close", async () => {
      if ($("dlg-settings").returnValue !== "save") return;
      guardar($("anim-s").checked);
      const api = typeof S !== "undefined" && S.api;
      if (api && api.extras_guardar) { try { await api.extras_guardar({ animaciones: ajuste }); } catch (_) {} }
    });
  }
  function guardar(v) {
    ajuste = !!v; localStorage.setItem(LS, ajuste ? "1" : "0"); marcar(); pintarCursor();
  }
  A.guardarAjuste = guardar;
  async function leerAjuste() {
    if (demoApagadas) return;
    if (typeof S === "undefined" || !S.api) return setTimeout(leerAjuste, 80);
    try {
      const i = S.api.extras_info && (await S.api.extras_info());
      if (i && i.ajustes && "animaciones" in i.ajustes) guardar(i.ajustes.animaciones);
    } catch (_) {}
  }

  // ------------------------------------------------------------ arranque
  const iniciar = () => { montarAjuste(); pintarCursor(); latido(); leerAjuste(); };
  if (document.readyState === "loading") addEventListener("DOMContentLoaded", iniciar); else iniciar();
  addEventListener("pagehide", () => clearTimeout(relojCursor));
})();
