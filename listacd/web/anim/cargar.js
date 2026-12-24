"use strict";
// Animaciones al cargar una lista (L):
//   1 Las portadas de las canciones caen en espiral dentro de un CD y lo tiñen con sus colores.
//   2 El nombre de la lista y sus primeras canciones se escriben solos en la etiqueta, como con rotulador
//     (con un roce de rotulador muy suave si «Sonidos» está activado).
//   3 El título de la lista «sintoniza» en un display de radio de segmentos antes de quedarse quieto.
// Todo dura unos 2,4 s, no bloquea nada (un clic o Esc lo salta) y con «reducir movimiento» es un fundido.
(() => {
  const A = (window.ANIM ||= {});
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  let enCurso = null;
  // Lo que debe esperar a que se vaya el CD grande (el tetris del reparto, el dial del título)
  const esperando = [];
  A._trasSalir = () => { for (const fn of esperando.splice(0)) { try { fn(); } catch (err) { console.error(err); } } };
  A.trasCarga = (fn) => { if (enCurso && enCurso.isConnected) esperando.push(fn); else fn(); };

  // ------------------------------------------------------------ 1 + 2: el CD que se tiñe y se rotula
  function portada(t, k) {
    const c = A.colorDe(`${t.title}|${t.artist}`, k);
    const ini = (t.artist || t.title || "?").trim().slice(0, 1).toUpperCase();
    // Portada real si Spotify la dio; si no, una «portada» de color con la inicial del artista
    return t.cover
      ? `<i class="anim-portada" style="--c:${c}"><img src="${esc(t.cover)}" alt="" crossorigin="anonymous" referrerpolicy="no-referrer"></i>`
      : `<i class="anim-portada" style="--c:${c}"><b>${esc(ini)}</b></i>`;
  }
  // Puntos de una espiral desde fuera de la pantalla hasta el centro (Web Animations, solo transform)
  function espiral(k, n, radio) {
    const a0 = (k / n) * Math.PI * 2 + 0.4, vueltas = 1.15, pasos = 7, frames = [];
    for (let p = 0; p <= pasos; p++) {
      const f = p / pasos, e = 1 - (1 - f) ** 2.2;
      const a = a0 + e * vueltas * Math.PI * 2, r = radio * (1 - e);
      frames.push({
        transform: `translate(${Math.cos(a) * r}px, ${Math.sin(a) * r}px) rotate(${(1 - e) * 220 + k * 13}deg) scale(${1 - e * 0.82})`,
        opacity: p === pasos ? 0 : 1, offset: f,
      });
    }
    return frames;
  }
  function tinte(colores) {
    if (!colores.length) return "transparent";
    const paso = 100 / colores.length;
    return `conic-gradient(from -90deg, ${colores.map((c, i) => `${c} ${(i * paso).toFixed(2)}% ${((i + 1) * paso).toFixed(2)}%`).join(", ")})`;
  }
  async function cdQueSeTiñe(col) {
    const ts = col.tracks.filter((t) => t.title).slice(0, 14);
    if (!ts.length) return;
    const lineas = col.tracks.slice(0, 3).map((t) => t.title).filter(Boolean), nombre = recorta(col.name || "", 24);
    const fuente = document.fonts && document.fonts.load ? document.fonts.load('30px "ListaCD Rotulador"').catch(() => {}) : null;
    const capa = A.capa("anim-carga", () => { enCurso = null; if (A._trasSalir) A._trasSalir(); });
    enCurso = capa;
    capa.innerHTML = `<div class="anim-carga-cd">
        <div class="anim-cd-tinte"></div><div class="anim-cd-brillo"></div>
        <svg class="anim-etiqueta" viewBox="0 0 300 300">
          <defs><clipPath id="anim-clip-t"><rect class="anim-clip-r" x="40" y="0" width="0" height="300"/></clipPath>
            ${lineas.map((_, i) => `<clipPath id="anim-clip-${i}"><rect class="anim-clip-r" x="70" y="0" width="0" height="300"/></clipPath>`).join("")}</defs>
          <text class="anim-rotulo" x="150" y="${lineas.length ? 112 : 104}" text-anchor="middle" clip-path="url(#anim-clip-t)" style="font-size:${tamaño(nombre)}px">${esc(nombre)}</text>
          <path class="anim-subrayado" d="M92 ${lineas.length ? 122 : 114} q58 6 116 -3" pathLength="1"/>
          ${lineas.map((l, i) => `<text class="anim-rotulo peq" x="150" y="${194 + i * 18}" text-anchor="middle" clip-path="url(#anim-clip-${i})">${i + 1}. ${esc(recorta(l, 24))}</text>`).join("")}
        </svg>
        <div class="anim-cd-hueco"></div>
      </div>
      <div class="anim-portadas">${ts.map(portada).join("")}</div>`;
    const cd = capa.querySelector(".anim-carga-cd"), tin = capa.querySelector(".anim-cd-tinte");
    const radio = Math.hypot(innerWidth, innerHeight) * 0.62;
    const colores = [];
    // Portadas en espiral: cada una, al llegar, deja su color en el disco
    const vuelos = [...capa.querySelectorAll(".anim-portada")].map((el, k) => {
      const img = el.querySelector("img");
      if (img) img.addEventListener("load", () => { const c = mediaDe(img); if (c) el.style.setProperty("--c", c); }, { once: true });
      const an = el.animate(espiral(k, ts.length, radio), { duration: 720, delay: k * 32, easing: "cubic-bezier(.5,0,.75,.4)", fill: "both" });
      an.finished.then(() => {
        if (!capa.isConnected) return;
        colores.push(el.style.getPropertyValue("--c"));
        tin.style.background = tinte(colores);
        cd.animate([{ transform: "scale(1.035)" }, { transform: "scale(1)" }], { duration: 160, easing: "ease-out" });
      }, () => {});
      return an;
    });
    // El rotulador empieza cuando aterriza la penúltima portada (se solapan un poco: más ritmo)
    await Promise.race([Promise.all(vuelos.slice(0, -2).map((v) => v.finished.catch(() => {}))), A.espera(1300)]);
    await Promise.race([fuente, A.espera(150)]);
    if (!capa.isConnected) return;
    // 2: el rotulador escribe el nombre y las canciones
    capa.classList.add("escribe");
    const rects = [...capa.querySelectorAll(".anim-clip-r")];
    const escribir = (r, ms, ancho) => r.animate([{ width: "0px" }, { width: `${ancho}px` }], { duration: ms, easing: "cubic-bezier(.4,.1,.6,1)", fill: "forwards" }).finished;
    A.rotulador(0.42, 0.05);
    await escribir(rects[0], 440, 220).catch(() => {});
    capa.querySelector(".anim-subrayado").classList.add("ya");
    for (let i = 1; i < rects.length; i++) {
      if (!capa.isConnected) return;
      A.rotulador(0.16, 0.03);
      await escribir(rects[i], 140, 160).catch(() => {});
    }
    await A.espera(220);
    if (!capa.isConnected) return;
    // El CD vuela hacia el título de la lista y desaparece
    const dest = $("titulo"), r = cd.getBoundingClientRect(), d = dest && dest.getBoundingClientRect();
    const dx = d && d.width ? d.left + 30 - (r.left + r.width / 2) : 0, dy = d && d.width ? d.top + d.height / 2 - (r.top + r.height / 2) : 0;
    capa.classList.add("sale");
    if (A._trasSalir) A._trasSalir();
    await cd.animate([{ transform: "none", opacity: 1 }, { transform: `translate(${dx}px, ${dy}px) scale(.12) rotate(200deg)`, opacity: 0.2 }],
      { duration: 380, easing: "cubic-bezier(.6,0,.4,1)", fill: "forwards" }).finished.catch(() => {});
    capa.quitar(); enCurso = null;
  }
  const recorta = (t, n) => (t.length > n ? `${t.slice(0, n - 1).trimEnd()}…` : t);
  const tamaño = (t) => Math.round(Math.max(18, Math.min(32, 196 / Math.max(1, t.length * 0.46))));
  // Color medio de una portada (8×8 px). Si la imagen no deja leerse (otro origen sin permiso), se queda el inventado
  function mediaDe(img) {
    try {
      const c = document.createElement("canvas"); c.width = c.height = 8;
      const g = c.getContext("2d", { willReadFrequently: true }); g.drawImage(img, 0, 0, 8, 8);
      const d = g.getImageData(0, 0, 8, 8).data; let r = 0, v = 0, b = 0;
      for (let k = 0; k < d.length; k += 4) { r += d[k]; v += d[k + 1]; b += d[k + 2]; }
      const n = d.length / 4;
      return `rgb(${Math.round(r / n)} ${Math.round(v / n)} ${Math.round(b / n)})`;
    } catch (_) { return ""; }
  }

  // ------------------------------------------------------------ 3: el título sintoniza como una radio
  const SIGNOS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
  async function sintonizar(nombre) {
    const h = $("titulo");
    // render() pone el título cuando llega el reparto (asíncrono): se espera a verlo
    for (let k = 0; k < 40 && !(h.textContent === nombre && h.offsetParent); k++) await A.espera(30);
    if (!h.offsetParent) return;
    const caja = h.getBoundingClientRect();
    const d = document.createElement("div");
    d.className = "anim-dial"; d.setAttribute("aria-hidden", "true");
    const texto = nombre.toUpperCase();
    d.innerHTML = `<span class="anim-dial-fm"><b>FM</b><span class="anim-dial-mhz">87.5</span></span>
      <span class="anim-dial-t" data-fondo="${esc(texto.replace(/\S/g, "8"))}"></span><i class="anim-dial-aguja"></i>`;
    Object.assign(d.style, { left: `${caja.left - 12}px`, top: `${caja.top - 6}px`, minHeight: `${caja.height + 12}px` });
    document.body.append(d);
    h.classList.add("anim-sintoniza");
    const t = d.querySelector(".anim-dial-t"), mhz = d.querySelector(".anim-dial-mhz");
    const fin = 87.5 + (A.hash(nombre) % 205) / 10, t0 = performance.now(), DUR = 950;
    await new Promise((listo) => {
      const paso = (ahora) => {
        if (!d.isConnected) return listo();
        const p = Math.min(1, (ahora - t0) / DUR);
        mhz.textContent = (87.5 + (fin - 87.5) * (1 - (1 - p) ** 3)).toFixed(1);
        d.style.setProperty("--anim-p", p.toFixed(3));
        t.textContent = [...texto].map((c, i) => (c === " " || p >= (i + 1) / texto.length * 0.85 ? c
          : SIGNOS[(Math.floor(ahora / 55) + i * 7) % SIGNOS.length])).join("");
        if (p < 1) requestAnimationFrame(paso); else listo();
      };
      requestAnimationFrame(paso);
    });
    t.textContent = texto;
    d.classList.add("fija");
    await A.espera(520);
    d.classList.add("fuera");
    h.classList.remove("anim-sintoniza");
    await A.espera(320);
    d.remove();
  }

  // ------------------------------------------------------------ al cargar
  async function alCargar(col) {
    if (!col || !col.tracks || !col.tracks.length || !A.ajuste()) return;
    if (enCurso) enCurso.quitar();
    if (A.reducido()) {  // con «reducir movimiento»: la lista aparece con un fundido, sin vuelos
      A.apunta("cargar");
      const c = document.querySelector("#v-lista .cuerpo");
      if (c) { c.classList.remove("anim-fundido"); void c.offsetWidth; c.classList.add("anim-fundido"); }
      return;
    }
    A.apunta("cargar");
    const tit = sintonizarDespues(col.name);
    const listo = cdQueSeTiñe(col);
    A.trasCarga(tit);
    await listo;
    tit();
  }
  // El dial empieza cuando el CD ya se va (o enseguida si se saltó la animación)
  function sintonizarDespues(nombre) {
    let hecho = false;
    const ir = () => { if (!hecho) { hecho = true; A.apunta("sintonizar"); sintonizar(nombre); } };
    setTimeout(ir, 4200);
    return ir;
  }

  A.oir((e) => { if (e.type === "loaded") alCargar(e.collection); });
  Object.assign(A, { cargar: alCargar, sintonizar });
})();
