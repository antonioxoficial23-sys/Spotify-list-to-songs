"use strict";
// Animaciones del reparto en discos (L):
//   4 «Tetris» de canciones: cada canción cae como un bloque y encaja en la barra de su CD mientras el
//     anillo del disco se llena; al acabar, un sello «¡Cabe!» (o «Casi vacío» si sobra mucho sitio).
//   5 En «2. Discos», los CD salen de su caja translúcida; y en toda la app, al pasar el ratón por un CD,
//     se inclina y su brillo sigue al ratón.
// app.js rehace el HTML de los discos en cada render(): se vigila con MutationObserver y, si se rehace
// a mitad de animación, la nueva copia continúa desde el mismo instante (currentTime).
(() => {
  const A = (window.ANIM ||= {});
  const $ = (id) => document.getElementById(id);
  const estado = {};  // por contenedor: { firma, t0 }
  const DUR_MAX = 1100;

  const firma = () => (typeof S === "undefined" || !S.discos ? ""
    : `${S.mode}:${S.discos.map((d) => d.items.join(",")).join("|")}`);

  function tetris(caja, t0) {
    const ahora = performance.now(), pasado = ahora - t0;
    const tarjetas = [...caja.querySelectorAll(".cd")];
    tarjetas.forEach((cd, n) => {
      const bloques = [...cd.querySelectorAll(".pistas i")], pistas = cd.querySelector(".pistas"), disco = cd.querySelector(".cdr");
      const base = n * 140, paso = Math.min(42, 620 / Math.max(1, bloques.length));
      const fin = base + bloques.length * paso + 340;
      if (pasado > fin + 900) return;
      pistas.classList.add("anim-tetris");
      bloques.forEach((b, k) => {
        const lado = (A.hash(b.title || k) % 3) - 1;
        const an = b.animate([
          { transform: `translate(${lado * 6}px, -34px) rotate(${lado * 12}deg)`, opacity: 0 },
          { transform: `translate(${lado * 2}px, -12px) rotate(${lado * 4}deg)`, opacity: 1, offset: 0.55 },
          { transform: "translateY(1px) scaleY(.7)", offset: 0.82 },
          { transform: "none", opacity: 1 },
        ], { duration: 340, delay: base + k * paso, easing: "cubic-bezier(.45,0,.6,1)", fill: "backwards" });
        an.currentTime = pasado;
      });
      if (disco) {
        const lleno = parseFloat(disco.style.getPropertyValue("--lleno")) || 0;
        const an = disco.animate([{ "--lleno": 0 }, { "--lleno": lleno }], { duration: fin - base, delay: base, easing: "cubic-bezier(.3,.1,.3,1)", fill: "backwards" });
        an.currentTime = pasado;
      }
      // El sello aparece al encajar el último bloque
      const corto = cd.classList.contains("corto");
      const sello = document.createElement("span");
      sello.className = `anim-cabe${corto ? " corto" : ""}`; sello.setAttribute("aria-hidden", "true");
      sello.textContent = corto ? "Sobra sitio" : "¡Cabe!";
      cd.classList.add("anim-con-sello"); cd.append(sello);
      const s = sello.animate([
        { transform: "scale(2.2) rotate(-24deg)", opacity: 0 },
        { transform: "scale(.92) rotate(-9deg)", opacity: 1, offset: 0.35 },
        { transform: "scale(1) rotate(-9deg)", opacity: 1, offset: 0.5 },
        { transform: "scale(1) rotate(-9deg)", opacity: 1, offset: 0.85 },
        { transform: "scale(.96) rotate(-9deg)", opacity: 0 },
      ], { duration: 1500, delay: fin - 120, easing: "ease-out", fill: "both" });
      s.currentTime = pasado;
      s.finished.then(() => sello.remove(), () => {});
      setTimeout(() => pistas.classList.remove("anim-tetris"), Math.max(0, fin - pasado + 40));
    });
  }

  // 5: los CD de «2. Discos» salen de su caja (la caja es un cuadrado translúcido con bisagra)
  function cajas(caja, t0) {
    const pasado = performance.now() - t0;
    [...caja.querySelectorAll(".cd")].forEach((cd, n) => {
      const disco = cd.querySelector(".cdr"); if (!disco) return;
      const estuche = document.createElement("span");
      estuche.className = "anim-estuche"; estuche.setAttribute("aria-hidden", "true");
      disco.before(estuche);
      const d = n * 120;
      const a1 = disco.animate([
        { transform: "translateY(0) scale(.86)", opacity: 0.85 },
        { transform: "translateY(-46%) scale(.92) rotate(-30deg)", opacity: 1, offset: 0.45 },
        { transform: "translateY(4%) rotate(8deg)", offset: 0.78 },
        { transform: "none", opacity: 1 },
      ], { duration: 760, delay: d, easing: "cubic-bezier(.4,0,.3,1)", fill: "backwards" });
      const a2 = estuche.animate([
        { transform: "translate(0,0) rotate(0)", opacity: 1 },
        { transform: "translate(0,0) rotate(0)", opacity: 1, offset: 0.35 },
        { transform: "translate(-18%, 30%) rotate(-8deg)", opacity: 0 },
      ], { duration: 760, delay: d, easing: "cubic-bezier(.5,0,.7,.4)", fill: "both" });
      a1.currentTime = a2.currentTime = pasado;
      a2.finished.then(() => estuche.remove(), () => {});
    });
  }

  function vigilar(id, conCajas) {
    const caja = $(id); if (!caja) return;
    const e = (estado[id] ||= { firma: "", t0: 0 });
    new MutationObserver(() => {
      if (!caja.children.length || !caja.offsetParent || !A.ajuste()) return;
      const f = firma(), ahora = performance.now();
      if (f !== e.firma) {  // un reparto nuevo: empieza la animación
        e.firma = f; e.t0 = ahora;
        A.apunta(conCajas ? "cajas" : "tetris");
      } else if (ahora - e.t0 > DUR_MAX + 1700) return;  // ya terminó: el disco se queda quieto
      if (A.reducido()) {
        if (ahora - e.t0 < 50) { caja.classList.remove("anim-fundido"); void caja.offsetWidth; caja.classList.add("anim-fundido"); }
        return;
      }
      const ir = () => { if (conCajas) cajas(caja, e.t0); tetris(caja, e.t0 + (conCajas ? 380 : 0)); };
      // Si el CD grande de la carga sigue a la vista, el tetris espera a que se vaya (si no, nadie lo ve)
      if (!conCajas && A.trasCarga && document.querySelector(".anim-carga")) {
        caja.classList.add("anim-espera");  // vacíos hasta que empiece su animación
        if (!e.espera) { e.espera = true; A.trasCarga(() => { e.espera = false; caja.classList.remove("anim-espera"); e.t0 = performance.now(); ir(); }); }
        return;
      }
      ir();
    }).observe(caja, { childList: true });
  }

  // 5: inclinación y brillo que siguen al ratón (cualquier CD de las tarjetas, el grande al grabar y el éxito)
  const CD_INCLINABLE = ".cd .cdr, .cdr.grande, .exito-discos .cdr, .prep-cd .cdr";
  let sobre = null;
  addEventListener("pointermove", (ev) => {
    const el = ev.target.closest && ev.target.closest(".cd, .heroe-grab, .exito-discos, .prep-cd");
    const cdr = el && (el.matches(".exito-discos") ? ev.target.closest(".cdr") : el.querySelector(".cdr"));
    if (sobre && sobre !== cdr) { sobre.classList.remove("anim-inclina"); sobre = null; }
    if (!cdr || !cdr.matches(CD_INCLINABLE) || cdr.classList.contains("vivo") || !A.activas()) return;
    const r = cdr.getBoundingClientRect();
    const x = Math.max(-1, Math.min(1, (ev.clientX - (r.left + r.width / 2)) / (r.width / 1.2)));
    const y = Math.max(-1, Math.min(1, (ev.clientY - (r.top + r.height / 2)) / (r.height / 1.2)));
    cdr.style.setProperty("--anim-rx", `${(-y * 16).toFixed(1)}deg`);
    cdr.style.setProperty("--anim-ry", `${(x * 16).toFixed(1)}deg`);
    cdr.style.setProperty("--anim-gx", `${(50 + x * 38).toFixed(1)}%`);
    cdr.style.setProperty("--anim-gy", `${(50 + y * 38).toFixed(1)}%`);
    cdr.style.setProperty("--anim-giro", `${(x * 40 + y * 25).toFixed(1)}deg`);
    cdr.classList.add("anim-inclina"); sobre = cdr;
  }, { passive: true });

  const iniciar = () => { vigilar("cds", false); vigilar("d-cds", true); };
  if (document.readyState === "loading") addEventListener("DOMContentLoaded", iniciar); else iniciar();
  Object.assign(A, { tetris, cajas });
})();
