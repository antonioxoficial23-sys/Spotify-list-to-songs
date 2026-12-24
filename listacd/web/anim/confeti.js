"use strict";
// 12. Confeti de mini-CD iridiscentes que giran como monedas y rebotan en el borde de la ventana.
// También trae lo común del bloque K (8-12): ANIM.activas() y ANIM.ruido() (sonidos cortos sintetizados).
(() => {
  const A = (window.ANIM ||= {});
  const K = (A._k ||= { confeti: 0, laserCuadros: 0, bandeja: [], radio: 0, caja: 0, sonidos: [] });

  // ¿Se anima? Ajuste «Animaciones» (html[data-animaciones=no] lo apaga) y prefers-reduced-motion
  const activas = A.activas || (() => !matchMedia("(prefers-reduced-motion: reduce)").matches
    && document.documentElement.dataset.animaciones !== "no");
  // Un fundido corto para sustituir cualquier animación cuando no hay movimiento (no lo frena el CSS global)
  const fundido = A.fundido || ((el, ms = 320) => { try { el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms, easing: "ease-out" }); } catch (_) { /* sin WAAPI */ } });

  // ------------------------------------------------------------------ sonidos (respetan «Sonidos»)
  let ctx = null;
  const sonidosOn = () => !(window.EXTRAS && EXTRAS.X && EXTRAS.X.ajustes && EXTRAS.X.ajustes.sonidos === false);
  function audio() {
    if (!sonidosOn()) return null;
    try {
      const C = window.AudioContext || window.webkitAudioContext;
      if (!ctx && C) ctx = new C();
      if (ctx && ctx.state === "suspended") ctx.resume();
    } catch (_) { ctx = null; }
    return ctx;
  }
  // Ruido filtrado de duración corta (clics y golpes de plástico) y un tono suave
  function golpe(c, t, { f = 2400, q = 3, dur = 0.05, vol = 0.12, tipo = "bandpass" } = {}) {
    const n = Math.ceil(c.sampleRate * dur), b = c.createBuffer(1, n, c.sampleRate), d = b.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / n) ** 3;
    const s = c.createBufferSource(), fl = c.createBiquadFilter(), g = c.createGain();
    s.buffer = b; fl.type = tipo; fl.frequency.value = f; fl.Q.value = q; g.gain.value = vol;
    s.connect(fl).connect(g).connect(c.destination); s.start(t);
  }
  function tono(c, t, f, dur, vol = 0.035, tipo = "sine") {
    const o = c.createOscillator(), g = c.createGain();
    o.type = tipo; o.frequency.setValueAtTime(f, t);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vol, t + 0.01); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(c.destination); o.start(t); o.stop(t + dur + 0.02);
  }
  const RUIDOS = {
    clic: (c, t) => { golpe(c, t, { f: 3200, q: 4, dur: 0.035, vol: 0.14 }); golpe(c, t + 0.03, { f: 1400, q: 2, dur: 0.05, vol: 0.08 }); },
    bandeja: (c, t) => golpe(c, t, { f: 600, q: 0.8, dur: 0.32, vol: 0.05, tipo: "lowpass" }),
    expulsa: (c, t) => { golpe(c, t, { f: 2600, q: 3, dur: 0.03, vol: 0.1 }); golpe(c, t + 0.02, { f: 700, q: 0.8, dur: 0.28, vol: 0.05, tipo: "lowpass" }); },
    clac: (c, t) => { golpe(c, t, { f: 1800, q: 1.5, dur: 0.06, vol: 0.2 }); golpe(c, t + 0.045, { f: 900, q: 1.2, dur: 0.08, vol: 0.12 }); },
    imprime: (c, t) => { for (let k = 0; k < 9; k++) golpe(c, t + k * 0.07, { f: 1500 + (k % 2) * 500, q: 6, dur: 0.03, vol: 0.03 }); },
    radio: (c, t) => { golpe(c, t, { f: 2800, q: 3, dur: 0.03, vol: 0.12 }); [523.25, 783.99].forEach((f, i) => tono(c, t + 0.12 + i * 0.09, f, 0.35, 0.03, "triangle")); },
    chispa: (c, t) => golpe(c, t, { f: 6000, q: 8, dur: 0.02, vol: 0.015 }),
    rebote: (c, t) => tono(c, t, 1900 + Math.random() * 900, 0.08, 0.012, "triangle"),
  };
  function ruido(nombre) {
    const c = audio(); if (!c || !RUIDOS[nombre]) return;
    K.sonidos.push(nombre);
    try { RUIDOS[nombre](c, c.currentTime + 0.005); } catch (_) { /* el sonido nunca debe molestar */ }
  }

  // ------------------------------------------------------------------ confeti
  const css = (n, def) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || def;
  // Dos caras pintadas una vez: la grabable (arcoíris) y la de la etiqueta (plata con un toque de acento)
  let caras = null;
  function pintarCaras() {
    const T = 64, iris = [1, 2, 3, 4, 5, 6].map((i) => css(`--anim-iris-${i}`, "#8CF29B"));
    const cara = (fn) => { const cv = document.createElement("canvas"); cv.width = cv.height = T; const g = cv.getContext("2d"); fn(g); return cv; };
    const agujero = (g) => { g.globalCompositeOperation = "destination-out"; g.beginPath(); g.arc(T / 2, T / 2, T * 0.075, 0, 7); g.fill(); g.globalCompositeOperation = "source-over"; };
    const delantera = cara((g) => {
      g.beginPath(); g.arc(T / 2, T / 2, T / 2 - 1, 0, 7); g.clip();
      if (g.createConicGradient) {
        const cg = g.createConicGradient(Math.random() * 6, T / 2, T / 2);
        iris.concat(iris[0]).forEach((c, i) => cg.addColorStop(i / iris.length, c)); g.fillStyle = cg;
      } else g.fillStyle = iris[3];
      g.fillRect(0, 0, T, T);
      const rg = g.createRadialGradient(T / 2, T / 2, T * 0.1, T / 2, T / 2, T / 2);
      rg.addColorStop(0, "rgba(255,255,255,.95)"); rg.addColorStop(0.3, "rgba(255,255,255,.75)"); rg.addColorStop(0.32, "rgba(255,255,255,.1)"); rg.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = rg; g.fillRect(0, 0, T, T);
      g.strokeStyle = css("--texto", "#1E1915"); g.lineWidth = 2.5; g.beginPath(); g.arc(T / 2, T / 2, T / 2 - 2.2, 0, 7); g.stroke();
      agujero(g);
    });
    const trasera = cara((g) => {
      const lg = g.createLinearGradient(0, 0, T, T);
      lg.addColorStop(0, css("--cdr-4", "#F3F5F7")); lg.addColorStop(0.5, css("--cdr-6", "#C9D0D7")); lg.addColorStop(1, css("--cdr-4", "#F3F5F7"));
      g.fillStyle = lg; g.beginPath(); g.arc(T / 2, T / 2, T / 2 - 1, 0, 7); g.fill();
      // Marca «Mixtape de guantera»: contorno de tinta y lo escrito a rotulador (azul) con un subrayado rojo
      g.strokeStyle = css("--texto", "#1E1915"); g.lineWidth = 2.5; g.beginPath(); g.arc(T / 2, T / 2, T / 2 - 2.2, 0, 7); g.stroke();
      g.lineCap = "round"; g.strokeStyle = css("--rotulador", "#1F3A93"); g.lineWidth = 3;
      g.beginPath(); g.moveTo(T * 0.24, T * 0.3); g.bezierCurveTo(T * 0.36, T * 0.18, T * 0.5, T * 0.34, T * 0.62, T * 0.22); g.lineTo(T * 0.76, T * 0.28); g.stroke();
      g.strokeStyle = css("--acento", "#C22E1A"); g.lineWidth = 2.5;
      g.beginPath(); g.moveTo(T * 0.3, T * 0.74); g.quadraticCurveTo(T * 0.5, T * 0.8, T * 0.7, T * 0.72); g.stroke();
      agujero(g);
    });
    // Trozos de cinta de carrocero (el gesto de la marca) entre los discos
    const cinta = cara((g) => {
      const h = T * 0.34, y = (T - h) / 2, d = T * 0.05;
      g.fillStyle = css("--cinta", "#EBDDB0"); g.beginPath(); g.moveTo(0, y);
      for (let i = 0; i <= 4; i++) g.lineTo(i % 2 ? d : 0, y + (h * i) / 4);
      for (let i = 4; i >= 0; i--) g.lineTo(T - (i % 2 ? d : 0), y + (h * i) / 4);
      g.closePath(); g.fill();
      g.fillStyle = css("--cinta-sombra", "#D9C68F"); g.fillRect(d, y, T - 2 * d, 2);
    });
    return { delantera, trasera, cinta };
  }

  let lienzo = null, vivo = null;
  // origen: elemento del que salen (o el centro); fin: se llama al acabar. Dura ~2,8 s y no bloquea nada.
  function confeti(origen, fin) {
    if (!activas()) { if (fin) fin(); return false; }
    if (vivo) vivo.parar();
    caras = pintarCaras();  // se repinta: la marca (acento) puede haber cambiado
    if (!lienzo) {
      lienzo = document.createElement("canvas"); lienzo.className = "anim-k-confeti"; lienzo.setAttribute("aria-hidden", "true");
      document.body.append(lienzo);
    }
    const dpr = Math.min(2, devicePixelRatio || 1), W = innerWidth, H = innerHeight;
    lienzo.width = W * dpr; lienzo.height = H * dpr; lienzo.hidden = false;
    const g = lienzo.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const r = origen && origen.getBoundingClientRect ? origen.getBoundingClientRect() : { left: W / 2, top: H / 2, width: 0, height: 0 };
    const ox = r.left + r.width / 2, oy = r.top + Math.min(r.height / 2, 40);
    const N = Math.round(Math.min(64, Math.max(34, W / 22)));
    const piezas = Array.from({ length: N }, (_, i) => {
      const a = -Math.PI / 2 + (Math.random() - 0.5) * 2.3, v = 7 + Math.random() * 10;
      return { x: ox + (Math.random() - 0.5) * 20, y: oy, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 2, r: 6 + Math.random() * 9 + (i % 9 === 0 ? 6 : 0),
        rot: Math.random() * 6.28, vr: (Math.random() - 0.5) * 0.3, giro: Math.random() * 6.28, vg: 0.12 + Math.random() * 0.22,
        botes: 0, retraso: Math.random() * 120, cinta: i % 6 === 5 };
    });
    let t0 = performance.now(), antes = t0, raf = 0, sonados = 0;
    K.confeti++;
    const DUR = 2800;
    const parar = () => { cancelAnimationFrame(raf); g.clearRect(0, 0, W, H); lienzo.hidden = true; vivo = null; if (fin) fin(); };
    const paso = (t) => {
      const dt = Math.min(2.5, (t - antes) / 16.67); antes = t;
      const vida = (t - t0) / DUR;
      g.clearRect(0, 0, W, H);
      const alfa = vida < 0.78 ? 1 : Math.max(0, 1 - (vida - 0.78) / 0.22);
      for (const p of piezas) {
        if (t - t0 < p.retraso) continue;
        p.vy += 0.42 * dt; p.vx *= 0.995 ** dt; p.x += p.vx * dt; p.y += p.vy * dt;
        const suelo = H - p.r * 0.35 - 2;
        if (p.y > suelo && p.vy > 0) {  // rebote: pierde fuerza y empieza a rodar
          p.y = suelo; p.vy *= -(0.62 - p.botes * 0.12); p.vx *= 0.82; p.botes++; p.vg *= 0.6;
          if (Math.abs(p.vy) < 1.2) p.vy = 0;
          if (p.botes === 1 && sonados < 6 && Math.random() < 0.35) { sonados++; ruido("rebote"); }
        }
        if (p.x < p.r && p.vx < 0) { p.x = p.r; p.vx *= -0.6; }
        if (p.x > W - p.r && p.vx > 0) { p.x = W - p.r; p.vx *= -0.6; }
        if (p.vy === 0) p.rot += p.vx / p.r * dt;  // rueda por el suelo
        else p.rot += p.vr * dt;
        p.giro += p.vg * dt;
        const c = Math.cos(p.giro), ancho = Math.max(0.08, Math.abs(c));
        g.save(); g.globalAlpha = alfa; g.translate(p.x, p.y); g.rotate(p.rot); g.scale(ancho, 1);
        if (p.cinta) { g.drawImage(caras.cinta, -p.r * 1.3, -p.r * 1.3, p.r * 2.6, p.r * 2.6); g.restore(); continue; }
        g.drawImage(c >= 0 ? caras.delantera : caras.trasera, -p.r, -p.r, p.r * 2, p.r * 2);
        // destello al ponerse de cara a la luz
        if (c > 0.92) { g.globalAlpha = alfa * (c - 0.92) * 9; g.fillStyle = "#fff"; g.beginPath(); g.arc(0, 0, p.r * 0.95, 0, 7); g.fill(); }
        g.restore();
      }
      if (vida < 1) raf = requestAnimationFrame(paso); else parar();
    };
    raf = requestAnimationFrame(paso);
    vivo = { parar };
    return true;
  }

  Object.assign(A, { activas, fundido, ruido, confeti, pararConfeti: () => vivo && vivo.parar() });
})();
