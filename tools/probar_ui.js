// Pruebas de comportamiento de la interfaz web con el puente simulado (tools/web_demo.js).
// Uso: node tools/probar_ui.js   → imprime OK/FALLO por caso y sale con código 1 si algo falla.
const { chromium } = require("playwright");
const path = require("path");
const { pathToFileURL } = require("url");

const root = path.resolve(__dirname, "..");
const casos = [];
const caso = (nombre, estado, fn) => casos.push({ nombre, estado, fn });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

caso("Recuperar una repetida sobrevive a «Añadir otra lista»", "lista", async (p) => {
  await p.evaluate(() => { document.getElementById("rep").open = true; });
  await p.click('[data-recuperar="9"]'); await sleep(100);
  await p.evaluate(() => { S.cargando = "add"; onEvent({ type: "loaded", collection: { ...S.col } }); });
  await sleep(100);
  return p.evaluate(() => !S.quitadas.has(9) && !excluidas().includes(9));
});
caso("Dos versiones del mismo artista tienen opciones distintas", "lista", async (p) => {
  await p.evaluate(() => { S.col.tracks[12].artist = "Camela"; render(); });
  await sleep(100);
  const ops = await p.$$eval("#duda .op", (ls) => ls.map((l) => l.textContent.trim()));
  return new Set(ops).size === ops.length && ops.length === 3;
});
caso("El pie no promete grabar una versión desmarcada", "lista", async (p) => {
  await p.click('#filas input[data-i="13"]'); await sleep(150);
  const pie = await p.textContent("#pie-l");
  return !/se grabarán las dos/.test(pie);
});
caso("Las flechas en una duda no pierden el foco", "lista", async (p) => {
  await p.focus('#duda input[value="todas"]');
  await p.keyboard.press("ArrowDown"); await sleep(150);
  return p.evaluate(() => !!document.activeElement.closest("#sec-dudas"));
});
caso("Mientras carga otra lista no se puede ir a Discos ni preparar", "lista", async (p) => {
  await p.evaluate(() => { S.cargando = "load"; render(); });
  return p.evaluate(() => document.getElementById("tab-discos").disabled && document.getElementById("prepare").disabled);
});

(async () => {
  const browser = await chromium.launch();
  let fallos = 0;
  for (const c of casos) {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    const errores = [];
    page.on("pageerror", (e) => errores.push(e.message));
    await page.addInitScript({ path: path.join(root, "tools", "web_demo.js") });
    await page.goto(pathToFileURL(path.join(root, "listacd", "web", "index.html")).href + `?estado=${c.estado}`);
    await sleep(500);
    let ok = false;
    try { ok = await c.fn(page); } catch (e) { errores.push(e.message); }
    ok = ok && !errores.length;
    if (!ok) fallos++;
    console.log(`${ok ? "OK   " : "FALLO"} ${c.nombre}${errores.length ? ` (${errores.join("; ")})` : ""}`);
    await page.close();
  }
  await browser.close();
  process.exit(fallos ? 1 : 0);
})();
