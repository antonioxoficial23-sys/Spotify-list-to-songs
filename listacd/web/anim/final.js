"use strict";
// 10. Final: el CD vuela a una radio de coche, entra por la ranura, se encienden las luces y la pantalla
//     enseña la 1.ª canción desplazándose (ANIM.final({clave, titulo, artista, discos}) desde renderHecho).
// 11. Montaje de la caja: la carátula se imprime, la trasera pliega sus lomos, todo entra en la caja,
//     se cierra con «clac» y la caja gira enseñando delantera y trasera (ANIM.caja({delantera, trasera, nombre})).
// Las dos se saltan con un clic o Esc y no tapan ningún botón (la caja deja pasar los clics).
(() => {
  const A = (window.ANIM ||= {});
  const K = (A._k ||= { confeti: 0, laserCuadros: 0, bandeja: [], radio: 0, caja: 0, sonidos: [] });
  const activas = () => (A.activas ? A.activas() : !matchMedia("(prefers-reduced-motion: reduce)").matches && document.documentElement.dataset.animaciones !== "no");
  const ruido = (n) => A.ruido && A.ruido(n);
  const fundido = (el, ms = 360) => { try { el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms, easing: "ease-out" }); } catch (_) { /* sin WAAPI */ } };
  const escapar = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const urlCss = (u) => `url("${String(u).replace(/["\\\n]/g, (c) => `\\${c}`)}")`;

  // ================================================================== 10. radio
  const R = { el: null, clave: null, timers: [] };
  function terminarRadio() {
    R.timers.forEach(clearTimeout); R.timers = [];
    if (R.el) { R.el.classList.remove("vuela"); R.el.classList.add("on", "fin"); }
    document.removeEventListener("keydown", teclaRadio, true);
  }
  function teclaRadio(ev) { if (ev.key === "Escape" && R.el && !R.el.classList.contains("fin")) { terminarRadio(); } }
  function final(info) {
    const sec = document.querySelector('#v-discos .exito'), ref = document.getElementById("exito-discos");
    if (!sec || !ref || !info) return false;
    const clave = info.clave || `${info.titulo}|${info.discos}`;
    if (R.el && R.el.isConnected && R.clave === clave) return true;  // ya está (render() llama muchas veces)
    if (R.el) R.el.remove();
    terminarRadio();
    R.clave = clave; K.radio++;
    const texto = `${info.titulo || "Pista 1"}${info.artista ? ` · ${info.artista}` : ""}`;
    const el = document.createElement("div");
    el.className = "anim-k-radio"; el.setAttribute("aria-hidden", "true");
    el.innerHTML = `<div class="akr-salp"></div>
      <div class="akr-radio"><div class="akr-ranura"></div>
        <span class="akr-mando"></span>
        <div class="akr-pantalla"><span class="akr-num">${info.discos > 1 ? "CD1 " : ""}01</span><div class="akr-marq"><span>${escapar(texto)}</span></div>
          <div class="akr-eq">${"<i></i>".repeat(14)}</div></div>
        <span class="akr-mando der"></span>
        <div class="akr-teclas">${"<i></i>".repeat(6)}</div></div>
      <div class="akr-cd-zona"><span class="akr-cd"></span></div>`;
    ref.before(el); sec.classList.add("anim-k-con-radio");
    R.el = el;
    // El texto largo se desplaza (2 pasadas, luego quieto: nada se mueve más de 5 s sin pedirlo)
    requestAnimationFrame(() => {
      const m = el.querySelector(".akr-marq"), s = m.querySelector("span");
      const sobra = s.scrollWidth - m.clientWidth;
      if (sobra > 4) { el.style.setProperty("--akr-ancho", `${m.clientWidth}px`); el.style.setProperty("--akr-t", `${Math.min(9, 2 + sobra / 60)}s`); }
      else s.style.animation = "none";
    });
    if (!activas()) { el.classList.add("on", "fin"); fundido(el); return true; }
    el.addEventListener("click", terminarRadio);
    document.addEventListener("keydown", teclaRadio, true);
    const T = (ms, fn) => R.timers.push(setTimeout(fn, ms));
    fundido(el, 300);
    T(120, () => el.classList.add("vuela"));
    T(1100, () => { el.classList.add("dentro"); ruido("clic"); });
    T(1300, () => { el.classList.add("on"); ruido("radio"); if (A.confeti) A.confeti(el.querySelector(".akr-pantalla")); });
    T(1600, () => el.classList.remove("vuela"));
    T(16000, () => document.removeEventListener("keydown", teclaRadio, true));  // el texto ya se paró solo
    return true;
  }

  // ================================================================== 11. caja
  const C = { el: null, timers: [], version: null };
  function pararCaja() {
    C.timers.forEach(clearTimeout); C.timers = [];
    document.removeEventListener("keydown", saltarCaja, true); document.removeEventListener("pointerdown", saltarCaja, true);
    if (C.el) { const el = C.el; C.el = null; el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220, fill: "forwards" }).onfinish = () => el.remove(); }
  }
  function saltarCaja(ev) { if (ev.type === "pointerdown" || ev.key === "Escape") pararCaja(); }
  // datos: {delantera, trasera (URL o data URL), nombre, version}. Una vez por versión de la carátula.
  function caja(datos) {
    const zona = document.querySelector("#v-caratula .cov-zona");
    if (!datos || !zona || !zona.offsetParent) return false;
    if (datos.version != null && datos.version === C.version) return false;
    C.version = datos.version ?? Math.random();
    if (!activas()) return false;  // sin movimiento la carátula ya aparece sola (fundido del propio panel)
    pararCaja(); K.caja++;
    const r = zona.getBoundingClientRect();
    const el = document.createElement("div"); el.className = "anim-k-caja"; el.setAttribute("aria-hidden", "true");
    el.style.cssText = `left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px`;
    // Las imágenes se ponen luego con el.style (una data URL puede llevar comillas)
    const del = "", tra = "";
    el.innerHTML = `<div class="akc-impresora"><span class="akc-luz"></span></div>
      <div class="akc-hojas"><div class="akc-hoja del" ><i class="akc-escaneo"></i></div>
        <div class="akc-hoja tra"><div class="akc-tra-c" style="background-size:112% 100%"></div>
          <div class="akc-lomo i" style="background-size:1700% 100%;background-position:0 0"></div>
          <div class="akc-lomo d" style="background-size:1700% 100%;background-position:100% 0"></div><i class="akc-escaneo"></i></div></div>
      <div class="akc-escena"><div class="akc-caja">
        <div class="akc-cara akc-base"></div>
        <div class="akc-cara akc-del" ></div>
        <div class="akc-tapa"><div class="akc-plastico"></div><div class="akc-bisagra"></div></div>
        <div class="akc-cara akc-trasera" ></div>
        <div class="akc-lado" style="background-size:1700% 100%;background-position:0 0"></div>
        <div class="akc-lado d" style="background-size:1700% 100%;background-position:100% 0"></div>
      </div></div>`;
    const fDel = datos.delantera ? urlCss(datos.delantera) : "var(--anim-iris)";
    const fTra = datos.trasera ? urlCss(datos.trasera) : "linear-gradient(var(--acento),var(--acento))";
    el.querySelectorAll(".akc-hoja.del,.akc-del").forEach((x) => { x.style.backgroundImage = fDel; });
    el.querySelectorAll(".akc-tra-c,.akc-lomo,.akc-trasera,.akc-lado").forEach((x) => { x.style.backgroundImage = fTra; });
    document.body.append(el); C.el = el;
    // Hacia dónde vuelan las hojas: la delantera al centro de la caja; la trasera, detrás
    const hd = el.querySelector(".akc-hoja.del").getBoundingClientRect(), ht = el.querySelector(".akc-hoja.tra").getBoundingClientRect();
    const ce = el.querySelector(".akc-escena").getBoundingClientRect();
    const cx = ce.left + ce.width / 2, cy = ce.top + ce.height / 2;
    // .akc-hoja tiene translateY(-102%) al medirla (aún no ha salido): su sitio final está una altura más abajo
    const dTop = hd.top + hd.height * 1.02, tTop = ht.top + ht.height * 1.02;
    const sDel = (ce.width * 0.91) / hd.width;
    el.style.setProperty("--akc-dx", `${cx + ce.width * 0.025 - (hd.left + hd.width / 2)}px`);
    el.style.setProperty("--akc-dy", `${cy - (dTop + hd.height / 2)}px`);
    el.style.setProperty("--akc-s", sDel.toFixed(3));
    el.style.setProperty("--akc-tx", `${cx - (ht.left + ht.width / 2)}px`);
    el.style.setProperty("--akc-ty", `${cy - (tTop + ht.height / 2)}px`);
    el.style.setProperty("--akc-ts", (ce.width / ht.width).toFixed(3));
    fundido(el, 200);
    document.addEventListener("keydown", saltarCaja, true);
    setTimeout(() => C.el === el && document.addEventListener("pointerdown", saltarCaja, true), 50);
    const T = (ms, fn) => C.timers.push(setTimeout(() => { if (C.el === el) fn(); }, ms));
    T(60, () => { el.classList.add("imprime"); ruido("imprime"); });
    T(1050, () => el.classList.add("pliega"));
    T(1400, () => el.classList.add("entra"));
    T(1880, () => el.classList.add("cierra"));
    T(2220, () => { el.classList.add("clac"); ruido("clac"); });
    T(2520, () => { el.classList.remove("clac"); el.classList.add("gira"); });
    T(4150, pararCaja);
    return true;
  }

  Object.assign(A, { final, saltarFinal: terminarRadio, caja, pararCaja });
})();
