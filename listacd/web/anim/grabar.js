"use strict";
// 8. Grabación con láser: el CD grande gira, el cabezal va de dentro afuera (velocidad lineal constante,
//    como una grabadora de verdad) y deja detrás el arcoíris del disco grabado, con chispas en el borde.
//    Ligado al % real (ANIM.laser({frac, lleno, pistas, disco}) desde renderGrabar en app.js).
// 9. Bandeja: al empezar a grabar sale la bandeja, cae el disco con «clic» y entra; al terminar un CD
//    que no es el último, la bandeja sale expulsada con rebote (ANIM.bandejaEntra / ANIM.bandejaSale).
(() => {
  const A = (window.ANIM ||= {});
  const K = (A._k ||= { confeti: 0, laserCuadros: 0, bandeja: [], radio: 0, caja: 0, sonidos: [] });
  const activas = () => (A.activas ? A.activas() : !matchMedia("(prefers-reduced-motion: reduce)").matches && document.documentElement.dataset.animaciones !== "no");
  const ruido = (n) => A.ruido && A.ruido(n);
  const css = (n, def) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || def;
  const heroe = () => document.querySelector("#v-discos .heroe-grab");
  const disco = () => document.getElementById("grab-cdr");

  // ================================================================== 8. láser
  const L = { lienzo: null, raf: 0, frac: 0, visto: 0, angulo: 0, chispas: [], pistas: [], lleno: 1, disco: 0, antes: 0, colores: null, aparece: 0 };

  function colocar(cv) {  // el lienzo cubre el CD grande con margen para el cabezal y las chispas
    const d = disco(), h = heroe(); if (!d || !h) return 0;
    const lado = d.offsetWidth, m = Math.round(lado * 0.14), dpr = Math.min(2, devicePixelRatio || 1);
    const W = lado + 2 * m;
    cv.style.left = `${d.offsetLeft - m}px`; cv.style.top = `${d.offsetTop - m}px`;
    cv.style.width = cv.style.height = `${W}px`;
    if (cv.width !== Math.round(W * dpr)) { cv.width = cv.height = Math.round(W * dpr); }
    return { W, lado, dpr };
  }
  function leerColores() {
    return {
      iris: [1, 2, 3, 4, 5, 6].map((i) => css(`--anim-iris-${i}`, "#8CF29B")),
      laser: css("--anim-laser", "#FF3B2F"), chispa: css("--anim-chispa", "#FFE7B0"), acento: css("--acento", "#0E6470"),
      grabado: css("--grabado", "#3B2F5C"), c1: css("--cdr-1", "#8D96A0"), c2: css("--cdr-2", "#E6EAEE"), c4: css("--cdr-4", "#F3F5F7"),
      c5: css("--cdr-5", "#DDE2E7"), c6: css("--cdr-6", "#C9D0D7"), c7: css("--cdr-7", "#9EA7B1"), negro: css("--anim-negro", "#14181D"),
      gris: css("--anim-gris", "#2A3038"), gris3: css("--anim-gris-3", "#59636F"), fondo: css("--superficie", "#FFFFFF"),
      // Marca: trazo de tinta, sombra dura y lo escrito a rotulador en el disco
      tinta: css("--texto", "#1E1915"), sombra: css("--sombra-suave", "rgba(30,25,21,.14)"), rotulador: css("--rotulador", "#1F3A93"),
      mano: css("--f-mano", "cursive"), rotulo: ((disco() || {}).querySelector?.(".rot") || {}).textContent || "",
    };
  }
  // Radio de lo grabado: la espiral va a velocidad lineal constante → r = √(r0² + (r1² − r0²)·t)
  const radioDe = (t, r0, r1) => Math.sqrt(r0 * r0 + (r1 * r1 - r0 * r0) * Math.max(0, Math.min(1, t)));

  function pintar(t) {
    const cv = L.lienzo; if (!cv || !cv.isConnected) return parar();
    const h = heroe(); if (!h || !h.offsetParent) return parar();
    const geo = colocar(cv); if (!geo) return;
    const { W, lado, dpr } = geo, g = cv.getContext("2d"), C = L.colores;
    const dt = Math.min(3, (t - (L.antes || t)) / 16.67); L.antes = t;
    L.visto += (L.frac - L.visto) * Math.min(1, 0.06 * dt);
    L.angulo += 0.045 * dt;  // ~0,4 vueltas por segundo: se ve girar sin marear
    K.laserCuadros++;
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, W);
    const cx = W / 2, cy = W / 2, R = lado / 2, r0 = R * 0.26, r1 = R * (0.26 + 0.72 * L.lleno), rG = radioDe(L.visto, r0, r1);
    const aparece = Math.max(0, Math.min(1, (t - L.aparece) / 380));
    g.globalAlpha = aparece;

    // Disco base (cara grabable sin grabar: tinte del acento sobre plata)
    g.save(); g.translate(cx, cy);
    const trazo = Math.max(1.5, R * 0.024);
    g.fillStyle = C.sombra; g.beginPath(); g.arc(R * 0.03 + 1, R * 0.03 + 1, R + trazo, 0, 7); g.fill();  // sombra dura de imprenta
    let rg = g.createRadialGradient(0, 0, R * 0.25, 0, 0, R);
    rg.addColorStop(0, C.c4); rg.addColorStop(0.7, C.c5); rg.addColorStop(0.97, C.c6); rg.addColorStop(1, C.c7);
    g.fillStyle = rg; g.beginPath(); g.arc(0, 0, R, 0, 7); g.fill();
    g.globalAlpha = aparece * 0.16; g.fillStyle = C.acento; g.beginPath(); g.arc(0, 0, r1, 0, 7); g.arc(0, 0, r0, 0, 7, true); g.fill();
    g.globalAlpha = aparece;

    // Lo grabado: arcoíris (luz fija, ondula un poco) oscurecido por el tinte del disco grabado
    if (rG > r0 + 0.5) {
      g.save(); g.beginPath(); g.arc(0, 0, rG, 0, 7); g.arc(0, 0, r0, 0, 7, true); g.clip();
      if (g.createConicGradient) {
        const cg = g.createConicGradient(-0.6 + Math.sin(t / 1400) * 0.25, 0, 0);
        const st = [...C.iris, ...C.iris, C.iris[0]];
        st.forEach((c, i) => cg.addColorStop(i / (st.length - 1), c));
        g.fillStyle = cg;
      } else g.fillStyle = C.iris[3];
      g.fillRect(-R, -R, 2 * R, 2 * R);
      g.globalAlpha = aparece * 0.42; g.fillStyle = C.grabado; g.fillRect(-R, -R, 2 * R, 2 * R);
      g.globalAlpha = aparece;
      // Brillo radial que gira con el disco: se nota que da vueltas
      g.rotate(L.angulo);
      for (let k = 0; k < 2; k++) {
        g.rotate(Math.PI);
        const lg = g.createLinearGradient(0, -R * 0.2, 0, R * 0.2);
        lg.addColorStop(0, "rgba(255,255,255,0)"); lg.addColorStop(0.5, "rgba(255,255,255,.32)"); lg.addColorStop(1, "rgba(255,255,255,0)");
        g.fillStyle = lg; g.beginPath(); g.moveTo(0, 0); g.arc(0, 0, R, -0.18, 0.18); g.closePath(); g.fill();
      }
      g.restore();
      // Separación entre canciones: anillos finos en el radio donde empieza cada una
      const tot = L.pistas.reduce((a, b) => a + b, 0);
      if (tot > 0) {
        let acc = 0; g.strokeStyle = "rgba(0,0,0,.28)"; g.lineWidth = 1;
        for (let i = 0; i < L.pistas.length - 1; i++) {
          acc += L.pistas[i]; const r = radioDe(acc / tot, r0, r1);
          if (r > rG) break;
          g.beginPath(); g.arc(0, 0, r, 0, 7); g.stroke();
        }
      }
    }
    // Surcos: anillos muy finos en toda la zona de datos
    g.strokeStyle = "rgba(255,255,255,.08)"; g.lineWidth = 0.6;
    for (let r = r0 + 3; r < R * 0.98; r += 3.2) { g.beginPath(); g.arc(0, 0, r, 0, 7); g.stroke(); }
    // Reflejo general fijo (la luz de la habitación)
    if (g.createConicGradient) {
      const cg = g.createConicGradient(0.5, 0, 0);
      [[0, .32], [0.11, 0], [0.24, .22], [0.38, 0], [0.53, .3], [0.67, 0], [0.82, .2], [1, .32]].forEach(([p, a]) => cg.addColorStop(p, `rgba(255,255,255,${a})`));
      g.fillStyle = cg; g.beginPath(); g.arc(0, 0, R, 0, 7); g.arc(0, 0, r0, 0, 7, true); g.fill();
    }
    // Centro: anillo transparente y etiqueta del número de disco, que gira
    g.fillStyle = C.c2; g.beginPath(); g.arc(0, 0, R * 0.25, 0, 7); g.fill();
    g.strokeStyle = C.c1; g.lineWidth = Math.max(1, R * 0.012); g.beginPath(); g.arc(0, 0, R * 0.13, 0, 7); g.stroke();
    g.save(); g.rotate(L.angulo);
    g.fillStyle = C.c1; g.font = `700 ${Math.round(R * 0.07)}px ${css("--f-titulo", "system-ui")}`; g.textAlign = "center"; g.textBaseline = "middle";
    if (L.disco) g.fillText(`CD ${L.disco}`, 0, -R * 0.19);
    if (C.rotulo) {  // lo rotulado gira con el disco, como en el CD de CSS
      g.rotate(-0.07); g.fillStyle = C.rotulador; g.font = `400 ${Math.round(R * 0.2)}px ${C.mano}`;
      g.fillText(C.rotulo.length > 22 ? `${C.rotulo.slice(0, 21)}…` : C.rotulo, 0, -R * 0.7, R * 1.3);
    }
    g.restore();
    g.globalCompositeOperation = "destination-out"; g.beginPath(); g.arc(0, 0, R * 0.12, 0, 7); g.fill(); g.globalCompositeOperation = "source-over";
    g.strokeStyle = C.tinta; g.lineWidth = trazo; g.beginPath(); g.arc(0, 0, R + trazo / 2, 0, 7); g.stroke();
    g.beginPath(); g.arc(0, 0, R * 0.12 + trazo / 2, 0, 7); g.stroke();

    // Rastro caliente: el surco recién quemado, que se enfría detrás del cabezal (el disco gira bajo él)
    const ang = -0.42;  // el cabezal está a la derecha, un poco arriba, en un carril que sale del centro
    g.save(); g.globalCompositeOperation = "lighter";
    for (let k = 0; k < 18; k++) {
      g.strokeStyle = C.laser; g.globalAlpha = aparece * 0.55 * (1 - k / 18); g.lineWidth = 2.2 - k * 0.08;
      g.beginPath(); g.arc(0, 0, rG, ang + k * 0.09, ang + (k + 1) * 0.09); g.stroke();  // gira en el sentido del reloj
    }
    g.restore();

    // Carril del cabezal y cabezal (sombra, cuerpo, lente con el haz)
    const hx = Math.cos(ang) * rG, hy = Math.sin(ang) * rG;
    g.save(); g.rotate(ang);
    // dos guías metálicas por debajo del disco, del centro al borde
    g.globalAlpha = aparece * 0.55; g.fillStyle = C.gris3;
    g.fillRect(r0, -R * 0.085, R * 0.99 - r0, 2); g.fillRect(r0, R * 0.085 - 2, R * 0.99 - r0, 2);
    g.globalAlpha = aparece;
    g.shadowColor = "rgba(0,0,0,.35)"; g.shadowBlur = 8; g.shadowOffsetY = 3;
    g.fillStyle = C.gris; const cw = R * 0.2, ch = R * 0.15;
    if (g.roundRect) { g.beginPath(); g.roundRect(rG - cw / 2, -ch / 2, cw, ch, 4); g.fill(); } else g.fillRect(rG - cw / 2, -ch / 2, cw, ch);
    g.shadowColor = "transparent";
    g.fillStyle = C.gris3; g.beginPath(); g.arc(rG, 0, ch * 0.28, 0, 7); g.fill();
    g.restore();
    // Haz: halo rojo latiendo suave (sin parpadeo: varía menos del 20 %)
    const pulso = 0.85 + Math.sin(t / 180) * 0.15;
    g.save(); g.globalCompositeOperation = "lighter";
    rg = g.createRadialGradient(hx, hy, 0, hx, hy, R * 0.16 * pulso);
    rg.addColorStop(0, "rgba(255,255,255,.95)"); rg.addColorStop(0.15, C.laser); rg.addColorStop(1, "rgba(255,0,0,0)");
    g.globalAlpha = aparece; g.fillStyle = rg; g.beginPath(); g.arc(hx, hy, R * 0.16 * pulso, 0, 7); g.fill();

    // Chispas: salen tangentes al giro desde el borde de lo grabado
    if (aparece > 0.5 && L.frac < 0.999) for (let k = 0; k < 3; k++) {
      const v = 1.8 + Math.random() * 4.6, a = ang + Math.PI / 2 + (Math.random() - 0.5) * 1.6;
      L.chispas.push({ x: hx, y: hy, vx: Math.cos(a) * v, vy: Math.sin(a) * v, vida: 1, dv: 0.022 + Math.random() * 0.035 });
    }
    g.lineCap = "round";
    L.chispas = L.chispas.filter((p) => (p.vida -= p.dv * dt) > 0);
    for (const p of L.chispas) {
      p.x += p.vx * dt; p.y += p.vy * dt; p.vy += 0.05 * dt; p.vx *= 0.97; p.vy *= 0.97;
      g.strokeStyle = p.vida > 0.5 ? C.chispa : C.laser; g.globalAlpha = aparece * p.vida; g.lineWidth = 2.2 * p.vida + 0.5;
      g.beginPath(); g.moveTo(p.x, p.y); g.lineTo(p.x - p.vx * 2.2, p.y - p.vy * 2.2); g.stroke();
    }
    g.restore();
    g.restore();
    L.raf = requestAnimationFrame(pintar);
  }
  function parar() {
    cancelAnimationFrame(L.raf); L.raf = 0;
    if (L.lienzo) L.lienzo.remove();
    L.lienzo = null; L.chispas = [];
    const h = heroe(); if (h) h.classList.remove("anim-k-laser");
  }
  // estado: {frac, lleno, pistas: [segundos…], disco} mientras graba; null cuando no
  function laser(estado) {
    if (!estado || !activas()) { if (L.lienzo) parar(); return false; }
    const h = heroe(); if (!h) return false;
    if (L.disco !== estado.disco) { L.visto = 0; L.disco = estado.disco; }
    L.frac = Math.max(0, Math.min(1, +estado.frac || 0));
    L.lleno = Math.max(0.05, Math.min(1, +estado.lleno || 1));
    L.pistas = (estado.pistas || []).map(Number).filter((s) => s > 0);
    if (!L.lienzo || !L.lienzo.isConnected) {
      L.colores = leerColores();
      L.lienzo = document.createElement("canvas"); L.lienzo.className = "anim-k-lienzo"; L.lienzo.setAttribute("aria-hidden", "true");
      h.append(L.lienzo); h.classList.add("anim-k-laser");
      // Si la bandeja está metiendo el disco, el láser aparece cuando ella termina
      L.aparece = performance.now() + (B.activa ? Math.max(0, B.finEntra - performance.now()) : 0);
      L.antes = 0; L.raf = requestAnimationFrame(pintar);
    }
    return true;
  }

  // ================================================================== 9. bandeja
  const B = { el: null, timers: [], activa: false, finEntra: 0 };
  const T = (ms, fn) => B.timers.push(setTimeout(fn, ms));
  function limpiarBandeja() {
    B.timers.forEach(clearTimeout); B.timers = []; B.activa = false;
    if (B.el) B.el.remove(); B.el = null;
    const h = heroe(); if (h) h.classList.remove("anim-k-bandeja");
  }
  function montarBandeja(grabado) {
    limpiarBandeja();
    const h = heroe(), d = disco(); if (!h || !d || !h.offsetParent) return null;
    const lado = d.offsetWidth, w = lado * 1.16, hh = lado;
    const el = document.createElement("div"); el.className = "anim-k-band"; el.setAttribute("aria-hidden", "true");
    el.style.cssText = `left:${d.offsetLeft - (w - lado) / 2}px;top:${d.offsetTop - (hh - lado) / 2}px;width:${w}px;height:${hh}px`;
    el.innerHTML = `<div class="akb-plano"><div class="akb-bandeja"><span class="akb-sombra"></span><span class="akb-disco${grabado ? " grabado" : ""}"></span></div>
      <div class="akb-cuerpo"></div><div class="akb-frente"><span class="akb-luz"></span><span class="akb-boton"></span></div></div>`;
    h.append(el); h.classList.add("anim-k-bandeja");
    B.el = el; B.activa = true;
    return el;
  }
  const fuera = (el) => el.querySelector(".akb-bandeja").offsetHeight * 0.92;
  // Al pulsar «Grabar»: sale la bandeja, cae el disco con «clic», entra y se enciende la luz (~1,4 s, no bloquea)
  function bandejaEntra() {
    if (!activas()) return false;
    const el = montarBandeja(false); if (!el) return false;
    K.bandeja.push("entra");
    const band = el.querySelector(".akb-bandeja"), dsc = el.querySelector(".akb-disco"), som = el.querySelector(".akb-sombra"), sale = fuera(el);
    const z = "translateZ(9px)";
    band.animate([{ transform: `${z} translateY(0)` }, { transform: `${z} translateY(${sale}px)` }], { duration: 380, easing: "cubic-bezier(.2,.7,.3,1)", fill: "forwards" });
    ruido("bandeja");
    dsc.animate([{ transform: "translate(-50%,-50%) translateZ(220px) rotate(-40deg)", opacity: 0 }, { opacity: 1, offset: 0.3 },
      { transform: "translate(-50%,-50%) translateZ(2px) rotate(0deg)", opacity: 1 }], { duration: 420, delay: 300, easing: "cubic-bezier(.55,0,.9,.5)", fill: "both" });
    som.animate([{ opacity: 0, transform: "translate(-50%,-50%) translateZ(1px) scale(1.4)" }, { opacity: 1, transform: "translate(-50%,-50%) translateZ(1px) scale(1)" }],
      { duration: 420, delay: 300, easing: "ease-in", fill: "both" });
    T(720, () => { ruido("clic"); dsc.animate([{ transform: "translate(-50%,-50%) translateZ(2px) scale(1)" }, { transform: "translate(-50%,-50%) translateZ(2px) scale(.97)" },
      { transform: "translate(-50%,-50%) translateZ(2px) scale(1)" }], { duration: 140 }); });
    T(860, () => { ruido("bandeja"); band.animate([{ transform: `${z} translateY(${sale}px)` }, { transform: `${z} translateY(0)` }], { duration: 360, easing: "cubic-bezier(.6,0,.4,1)", fill: "forwards" }); });
    T(1220, () => el.classList.add("encendida"));
    T(1380, () => { el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 320, fill: "forwards" }); });
    T(1720, () => { if (B.el === el) limpiarBandeja(); });
    B.finEntra = performance.now() + 1380;
    if (L.lienzo) L.aparece = B.finEntra;  // el láser ya estaba: que espere a que entre el disco
    return true;
  }
  // Al acabar un CD que no es el último: la bandeja sale expulsada con rebote y el disco da un saltito (~1,9 s)
  function bandejaSale() {
    if (!activas()) return false;
    const el = montarBandeja(true); if (!el) return false;
    K.bandeja.push("sale");
    el.classList.add("encendida");
    const band = el.querySelector(".akb-bandeja"), dsc = el.querySelector(".akb-disco"), som = el.querySelector(".akb-sombra"), sale = fuera(el);
    const z = "translateZ(9px)";
    som.style.opacity = "1";
    el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, fill: "both" });
    T(220, () => {
      el.classList.remove("encendida"); ruido("expulsa");
      band.animate([{ transform: `${z} translateY(0)` }, { transform: `${z} translateY(${sale * 1.08}px)`, offset: 0.55 },
        { transform: `${z} translateY(${sale * 0.97}px)`, offset: 0.78 }, { transform: `${z} translateY(${sale}px)` }],
      { duration: 520, easing: "cubic-bezier(.2,.9,.3,1)", fill: "forwards" });
      dsc.animate([{ transform: "translate(-50%,-50%) translateZ(2px)" }, { transform: "translate(-50%,-50%) translateZ(46px) rotate(8deg)", offset: 0.45 },
        { transform: "translate(-50%,-50%) translateZ(2px) rotate(0)", offset: 0.8 }, { transform: "translate(-50%,-50%) translateZ(10px)", offset: 0.9 },
        { transform: "translate(-50%,-50%) translateZ(2px)" }], { duration: 620, delay: 260, easing: "ease-out", fill: "both" });
    });
    T(1500, () => el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 400, fill: "forwards" }));
    T(1920, () => { if (B.el === el) limpiarBandeja(); });
    return true;
  }

  Object.assign(A, { laser, pararLaser: parar, bandejaEntra, bandejaSale, pararBandeja: limpiarBandeja });
})();
