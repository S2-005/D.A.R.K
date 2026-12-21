// Ventana de Electron para verificar una web en modo NORMAL (sin captura=1): recorre la página con
// scroll real, mide los fps (cuadros de requestAnimationFrame en 2 s) en la portada y en el bloque de
// tarjetas, y lista los elementos que se quedaron con opacidad 0. Lo invoca verificar.py:
//   electron verificar.cjs <trabajo.json> <resultado.json>
// trabajo.json: {"url": "file:///.../index.html", "ancho": 1440, "alto": 900, "modo": "offscreen|oculta"}
const { app, BrowserWindow } = require("electron");
const fs = require("fs");

const [, , rutaTrabajo, rutaResultado] = process.argv;
const espera = (ms) => new Promise((r) => setTimeout(r, ms));

// Mide cuadros por segundo con requestAnimationFrame durante `ms` milisegundos.
const JS_FPS = (ms) => `new Promise((r) => { let n = 0; const t0 = performance.now();
  (function p() { n++; const d = performance.now() - t0; if (d >= ${ms}) r(Math.round(n / d * 10000) / 10); else requestAnimationFrame(p); })(); })`;

// Elementos que deberían haberse revelado (data-vida o opacidad puesta en línea) y siguen a opacidad 0.
const JS_OCULTOS = `(() => {
  const sel = (e) => { let s = e.tagName.toLowerCase(); if (e.id) return s + '#' + e.id;
    const c = (e.getAttribute('class') || '').trim().split(/\s+/).filter(Boolean)[0]; if (c) s += '.' + c;
    const p = e.closest('[data-pieza]'); return (p ? '[' + p.getAttribute('data-pieza') + '#' + p.getAttribute('data-bloque') + '] ' : '') + s
      + (e.textContent.trim() ? ' «' + e.textContent.trim().slice(0, 24) + '»' : ''); };
  const hay = [...document.querySelectorAll('[data-vida], [style*="opacity"]')];
  // Oculto = la revelación nunca se disparó: el estilo en línea sigue en opacity 0 (vida.js lo pone al preparar
  // y lo pasa a 1 al revelar). No se mira la opacidad calculada: con la ventana tapada el navegador frena los
  // cuadros, la transición no avanza y una revelación ya disparada parecería oculta.
  const nunca = (a) => a.style && a.style.opacity === '0';
  return hay.filter((e) => { for (let a = e; a; a = a.parentElement) if (nunca(a)) return true; return false; }).map(sel);
})()`;

// Titulares (h1-h3 y clases con «titular»/«titulo») con texto desbordado o con una palabra partida entre líneas
// (se detecta con un Range por palabra: si pinta en dos líneas distintas, está partida).
const JS_TITULARES = `(() => {
  const sel = [...document.querySelectorAll('h1, h2, h3, [class*="titular"], [class*="titulo"]')];
  const malos = [];
  for (const e of sel) {
    if (!e.clientWidth || !e.getClientRects().length) continue;
    const texto = e.textContent.trim().replace(/\\s+/g, ' ');
    if (!texto) continue;
    let motivo = null;
    if (e.scrollWidth > e.clientWidth + 2) motivo = 'desborda su caja (' + e.scrollWidth + ' > ' + e.clientWidth + ' px)';
    const nodos = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    for (let n = nodos.nextNode(); n && !motivo; n = nodos.nextNode()) {
      const re = /\\S+/g; let m;
      while ((m = re.exec(n.data))) {
        const r = document.createRange(); r.setStart(n, m.index); r.setEnd(n, m.index + m[0].length);
        const tops = [...r.getClientRects()].filter((c) => c.width > 0).map((c) => Math.round(c.top));
        if (tops.length && Math.max(...tops) - Math.min(...tops) > 4) { motivo = 'palabra partida entre líneas: «' + m[0] + '»'; break; }
      }
    }
    if (motivo) malos.push('«' + texto.slice(0, 50) + '» ' + motivo);
  }
  return malos;
})()`;

async function main() {
  const t = JSON.parse(fs.readFileSync(rutaTrabajo, "utf-8"));
  const modo = t.modo || "offscreen";
  const win = new BrowserWindow({
    show: false, width: t.ancho || 1440, height: t.alto || 900,
    webPreferences: { offscreen: modo === "offscreen", backgroundThrottling: false, sandbox: true,
                      partition: `dark-verif-${process.pid}-${Date.now()}` },
  });
  const consola = [];
  win.webContents.on("console-message", (e) => {   // con el origen y la línea: verificar.py los usa para localizar la pieza
    if (e.level === "error") consola.push(e.message + (e.sourceId ? ` (${String(e.sourceId).split("/").pop()}:${e.lineNumber})` : ""));
  });
  if (modo === "offscreen") { win.webContents.setFrameRate(60); win.webContents.on("paint", () => {}); }
  const js = (c) => win.webContents.executeJavaScript(c);
  const res = { ok: true, modo, errores_consola: consola, ocultos: [], titulares: [], fps: {}, error: null };
  try {
    // Calibración: cuadros de una página vacía. Si el propio Electron va estrangulado (le pasa a veces a
    // la ventana offscreen, sin que la web tenga culpa), verificar.py no culpa a la web de fps ni ocultos.
    await win.loadURL("data:text/html,<body style='background:#000'></body>");
    res.fps.referencia = await js(JS_FPS(1000));
    await win.loadURL(t.url);
    await espera(t.espera_ms || 2500);
    res.fps.portada = await js(JS_FPS(2000));
    // Dónde cae cada bloque (en px de documento) y cuánto se puede recorrer: componer.py lo usa para decir qué
    // pieza se ve en cada captura (?avance= pone el scroll en avance × recorrible).
    res.bloques = await js(`[...document.querySelectorAll('[data-pieza]')].map((s) => { const r = s.getBoundingClientRect();
      return { pieza: s.getAttribute('data-pieza'), bloque: +s.getAttribute('data-bloque'), top: Math.round(r.top + scrollY), alto: Math.round(r.height) }; })`);
    res.recorrible = await js("Math.max(0, document.documentElement.scrollHeight - innerHeight)");
    // Recorrido con scroll real, por pasos de media pantalla, para que se disparen las revelaciones.
    const alto = await js("document.documentElement.scrollHeight - innerHeight");
    const paso = (t.alto || 900) * 0.5;
    for (let y = 0; y <= alto + paso; y += paso) { await js(`window.scrollTo(0, ${Math.min(y, alto)})`); await espera(260); }
    // Al final se queda un rato, como un visitante: con la ventana tapada los temporizadores van frenados
    // (hasta 1 s) y la revisión de las últimas secciones aún no había corrido al volver a subir.
    await espera(1800);
    // Bloque de tarjetas: centrado en pantalla, 2 s de cuadros.
    const hay = await js(`(() => { const s = document.querySelector('[data-pieza="tarjetas-escenario"]');
      if (!s) return false; const r = s.getBoundingClientRect(); window.scrollTo(0, scrollY + r.top + r.height / 2 - innerHeight / 2); return true; })()`);
    if (hay) { await espera(900); res.fps.tarjetas = await js(JS_FPS(2000)); }
    else res.fps.tarjetas = null;
    await espera(1400);   // deja acabar las transiciones de revelado
    res.ocultos = await js(JS_OCULTOS);
    await js("window.scrollTo(0, 0)");
    res.titulares = await js(JS_TITULARES);
  } catch (e) { res.ok = false; res.error = String(e && e.message || e); }
  fs.writeFileSync(rutaResultado, JSON.stringify(res, null, 1), "utf-8");
  app.exit(0);
}
app.whenReady().then(main);
