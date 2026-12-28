// Navegador del agente de código. Abre una página del proyecto en una ventana oculta, hace lo que haría una
// persona y cuenta qué falla y qué cambia. La página es código recién generado: no sale a internet, no lee
// fuera de su carpeta y no abre correo, ventanas, descargas ni impresión; solo se anota que lo habría hecho.
//   electron navegador.cjs <trabajo.json> <resultado.json>
// trabajo.json: {carpeta, entrada, capturas, pasos: [[verbo, ...]]}. Sin pasos hace la revisión completa.
// Con leer: [páginas] solo cuenta lo que hay escrito en cada una.
const { app, BrowserWindow, nativeImage } = require("electron");
const fs = require("fs");
const path = require("path");
const { fileURLToPath, pathToFileURL } = require("url");

const [, , rutaTrabajo, rutaResultado] = process.argv;
const trabajo = JSON.parse(fs.readFileSync(rutaTrabajo, "utf-8"));
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const MUNDO = 999;                       // mundo aislado: ve el DOM sin mezclarse con el código de la página
const MINI = [144, 96];
const PANTALLAS = { escritorio: [1440, 900, false], movil: [390, 844, true] };
const TECLAS = {
  enter: ["Enter", 13, "\r"], tab: ["Tab", 9], escape: ["Escape", 27], esc: ["Escape", 27], espacio: [" ", 32, " "],
  arrowleft: ["ArrowLeft", 37], arrowup: ["ArrowUp", 38], arrowright: ["ArrowRight", 39], arrowdown: ["ArrowDown", 40],
  izquierda: ["ArrowLeft", 37], arriba: ["ArrowUp", 38], derecha: ["ArrowRight", 39], abajo: ["ArrowDown", 40],
  home: ["Home", 36], end: ["End", 35], pageup: ["PageUp", 33], pagedown: ["PageDown", 34],
  backspace: ["Backspace", 8], delete: ["Delete", 46],
};

const errores = [];
const avisos = [];
const capturas = [];
let salidas = [];                        // lo que la página quiso abrir fuera: correo, enlaces, impresión
let win;
let pantalla = "escritorio";
let raton = [720, 450];

const anotar = (lista, texto) => {
  if (!lista.some((x) => x.endsWith(texto))) lista.push(pantalla === "movil" ? `(móvil) ${texto}` : texto);
};
const cdp = (metodo, datos = {}) => win.webContents.debugger.sendCommand(metodo, datos);
const js = (codigo) => win.webContents.executeJavaScriptInIsolatedWorld(MUNDO, [{ code: `globalThis.A ??= (${enPagina})(); ${codigo}` }]);

// Lo que se ejecuta dentro de la página --------------------------------------------------------------------
function enPagina() {
  const USABLES = 'a[href],button,input:not([type=hidden]),select,textarea,summary,label,[role=button],[role=tab],[role=option],[role=link],[role=slider],[tabindex]:not([tabindex="-1"]),[onclick]';
  const limpio = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, " ").trim().toLowerCase();
  const corto = (s, n = 40) => { const t = (s || "").replace(/\s+/g, " ").trim(); return t.length > n ? `${t.slice(0, n)}…` : t; };
  const nombre = (e) => { const s = e.tagName.toLowerCase(); return e.id ? `${s}#${e.id}` : e.classList.length ? `${s}.${e.classList[0]}` : s; };
  const rotulo = (e) => e.getAttribute("aria-label") || (e.labels && e.labels[0] && e.labels[0].textContent) || e.getAttribute("placeholder")
    || e.getAttribute("title") || e.innerText || e.textContent || (e.querySelector("img[alt]") || { alt: "" }).alt || "";
  const visible = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && e.checkVisibility({ visibilityProperty: true }); };
  const enVista = (r) => r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth;
  const directo = (e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim());
  const opacidad = (e) => { let o = 1; for (let a = e; a; a = a.parentElement) o *= parseFloat(getComputedStyle(a).opacity); return o; };
  const cajaTexto = (e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };

  const lienzo = new OffscreenCanvas(1, 1).getContext("2d", { willReadFrequently: true });
  const colores = new Map();
  const rgba = (c) => {
    if (!colores.has(c)) { lienzo.clearRect(0, 0, 1, 1); lienzo.fillStyle = c; lienzo.fillRect(0, 0, 1, 1); const d = lienzo.getImageData(0, 0, 1, 1).data; colores.set(c, [d[0], d[1], d[2], d[3] / 255]); }
    return colores.get(c);
  };
  const luz = (c) => { const [r, g, b] = c.map((v) => { const s = v / 255; return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const contraste = (a, b) => { const [x, y] = [luz(a), luz(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

  // Color que hay justo detrás de un texto, o null si detrás hay un dibujo o una imagen y no se puede saber.
  const fondoDe = (e, r) => {
    const pila = document.elementsFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    const desde = pila.indexOf(e);
    if (desde < 0) return null;
    for (const d of pila.slice(desde)) {
    if (d !== e && e.contains(d)) continue;            // un hueco o un botón dentro de la frase no es su fondo
      if (d.closest("svg,canvas,img,video")) return null;
      const s = getComputedStyle(d);
      if (s.backgroundImage !== "none") return null;
      const c = rgba(s.backgroundColor);
      if (c[3] > 0.98) return c;
      if (c[3] > 0) return null;
    }
    return [255, 255, 255];
  };

  const buscar = (que) => {
    try { const e = [...document.querySelectorAll(que)].find(visible); if (e) return e; } catch { /* no era un selector */ }
    const q = limpio(que);
    const usables = [...document.querySelectorAll(USABLES)].filter(visible);
    return usables.find((e) => limpio(rotulo(e)) === q) || usables.find((e) => limpio(rotulo(e)).includes(q))
      || [...document.querySelectorAll("body *")].filter((e) => visible(e) && limpio(e.textContent).includes(q)).pop() || null;
  };

  const punto = (que) => {
    const e = buscar(que);
    if (!e) return { falta: [...document.querySelectorAll(USABLES)].filter(visible).map((x) => corto(rotulo(x), 24)).filter(Boolean).slice(0, 14) };
    let r = e.getBoundingClientRect();
    if (r.top < 0 || r.left < 0 || r.bottom > innerHeight || r.right > innerWidth) {
      e.scrollIntoView({ block: "center", inline: "center", behavior: "instant" });
      r = e.getBoundingClientRect();
    }
    let encima = "";
    for (const [px, py] of [[.5, .5], [.5, .3], [.5, .7], [.3, .5], [.7, .5], [.2, .2], [.8, .8], [.2, .8], [.8, .2], [.5, .06], [.5, .94], [.06, .5], [.94, .5]]) {
      const [x, y] = [r.left + r.width * px, r.top + r.height * py];
      const t = document.elementFromPoint(x, y);
      if (!t) continue;
      const etiqueta = t.closest("label");
      if (e.contains(t) || (etiqueta && etiqueta.control === e)) return { x, y };
      if (!t.contains(e)) encima ||= nombre(t);
    }
    return { tapado: encima || "nada: está fuera de la vista" };
  };

  const poner = (que, valor) => {
    const e = buscar(que);
    if (!e) return "no existe";
    const campo = e.matches("label") && e.control ? e.control : e;
    if (campo.matches("select")) {
      const o = [...campo.options].find((x) => limpio(x.textContent) === limpio(valor) || x.value === valor) || [...campo.options].find((x) => limpio(x.textContent).includes(limpio(valor)));
      if (!o) return `no tiene la opción «${valor}»; tiene ${[...campo.options].map((x) => corto(x.textContent, 20)).join(", ")}`;
      campo.selectedIndex = o.index;
    } else if (/^(checkbox|radio)$/.test(campo.type)) return "se marca con clic";
    else if (campo.matches("input,textarea")) {
      campo.focus();
      Object.getOwnPropertyDescriptor(campo.matches("textarea") ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype, "value").set.call(campo, valor);
    } else return "no es un campo";
    campo.dispatchEvent(new Event("input", { bubbles: true }));
    campo.dispatchEvent(new Event("change", { bubbles: true }));
    return "";
  };

  const MARCAS = ["aria-expanded", "aria-pressed", "aria-selected", "aria-current", "aria-checked", "open"];
  const estado = () => {
    const f = document.activeElement;
    return {
      lineas: document.body.innerText.split("\n").map((s) => s.replace(/\s+/g, " ").trim()).filter(Boolean).slice(0, 800),
      valores: [...document.querySelectorAll("input,select,textarea")].map((e) => (/checkbox|radio/.test(e.type) ? e.checked : e.value)).join("|"),
      marcas: [...document.querySelectorAll(MARCAS.map((m) => `[${m}]`).join())].map((e) => MARCAS.map((m) => e.getAttribute(m)).join()).join("|"),
      x: Math.round(scrollX), y: Math.round(scrollY), url: location.pathname.split("/").pop() + location.hash,
      foco: f && f !== document.body ? `${nombre(f)} «${corto(rotulo(f), 30)}»` : "ninguna parte",
    };
  };

  // Textos uno encima de otro. Lo que flota con su propio fondo tapa a propósito, y el decorado no cuenta.
  const flota = (e) => { for (let a = e; a && a !== document.body; a = a.parentElement) if (/fixed|sticky/.test(getComputedStyle(a).position)) return true; return false; };
  const soloParaLector = (e) => { for (let a = e; a && a !== document.body; a = a.parentElement) { const s = getComputedStyle(a); if (s.clipPath === "inset(50%)" || (s.position === "absolute" && a.offsetWidth <= 1 && s.overflow === "hidden")) return true; } return false; };
  const legibles = () => [...document.querySelectorAll("body *")].filter((e) => !e.closest("svg *") && visible(e) && directo(e) && opacidad(e) > 0.3)
    .map((e) => ({ e, r: cajaTexto(e) })).filter(({ r }) => r.width > 0 && enVista(r)).slice(0, 220);
  const pisados = (textos) => {
    const salida = [], de = (e) => { const c = e.closest("[class]")?.classList[0]; return c ? `.${c}` : e.localName; };
    // La caja de una línea trae aire por arriba y por abajo: en un titular apretado las cajas se montan y las letras no.
    const letras = (e, r) => { const c = parseFloat(getComputedStyle(e).fontSize); return { left: r.left, right: r.right, width: r.width, top: r.top + c * 0.2, bottom: r.bottom - c * 0.18, height: Math.max(1, r.height - c * 0.38) }; };
    const cuentan = textos.filter(({ e }) => !e.closest("[aria-hidden=true]") && !flota(e) && !soloParaLector(e)).map(({ e, r }) => ({ e, r: letras(e, r) }));
    for (let i = 0; i < cuentan.length && salida.length < 3; i += 1) for (let j = i + 1; j < cuentan.length; j += 1) {
      const [a, b] = [cuentan[i], cuentan[j]];
      if (a.e.contains(b.e) || b.e.contains(a.e)) continue;
      const w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
      const h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
      if (w > 4 && h > 4 && (w * h) / Math.min(a.r.width * a.r.height, b.r.width * b.r.height) > 0.35) { salida.push(`Se pisan «${corto(a.e.textContent, 24)}» y «${corto(b.e.textContent, 24)}»: sepáralos en estilo.css (${[...new Set([de(a.e), de(b.e)])].join(", ")}).`); break; }
    }
    return salida;
  };

  const revisar = (movil) => {
    const [mal, ojo] = [[], []];
    const raiz = document.documentElement;
    if (movil && !document.querySelector("meta[name=viewport]")) mal.push('Falta <meta name="viewport" content="width=device-width, initial-scale=1">: en un teléfono se ve en miniatura.');
    const sobra = raiz.scrollWidth - raiz.clientWidth;
    const todos = [...document.querySelectorAll("body *")].filter((e) => !e.closest("svg *") && visible(e));
    if (sobra > 1 && raiz.scrollWidth < raiz.clientWidth * 1.5) {
      const fin = (e) => e.getBoundingClientRect().right + scrollX;
      const culpable = todos.filter((e) => fin(e) > raiz.clientWidth + 1).sort((a, b) => fin(b) - fin(a))[0];
      // Con overflow-x: hidden no hay forma de moverla: un aro que gira o una cinta que pasa asoman y no se ven.
      const [html, body] = [raiz, document.body].map((e) => getComputedStyle(e).overflowX);
      const tapado = /hidden|clip/.test(html) || (html === "visible" && /hidden|clip/.test(body));
      (tapado ? ojo : mal).push(`La página se desborda ${sobra} px a lo ancho${culpable ? ` por ${nombre(culpable)}` : ""}.`);
    }
    const textos = todos.filter((e) => directo(e) && opacidad(e) > 0.3).map((e) => ({ e, r: cajaTexto(e) })).filter(({ r }) => r.width > 0 && enVista(r)).slice(0, 220);

    const desplazable = (e) => { for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) if (/auto|scroll/.test(getComputedStyle(a).overflowX)) return true; return false; };
    const cortados = textos.filter(({ e, r }) => r.right > innerWidth + 3 && !desplazable(e)).slice(0, 3);
    if (cortados.length) ojo.push(`Texto cortado por el borde derecho: ${cortados.map(({ e }) => `«${corto(e.textContent, 30)}»`).join(", ")}.`);

    for (const h of document.querySelectorAll("h1,h2,h3")) {
      if (!visible(h)) continue;
      const nodos = document.createTreeWalker(h, NodeFilter.SHOW_TEXT);
      for (let n = nodos.nextNode(); n; n = nodos.nextNode()) for (const m of n.data.matchAll(/\S+/g)) {
        const rango = document.createRange(); rango.setStart(n, m.index); rango.setEnd(n, m.index + m[0].length);
        const altos = [...rango.getClientRects()].filter((c) => c.width > 0).map((c) => c.top);
        if (altos.length > 1 && Math.max(...altos) - Math.min(...altos) > 8) ojo.push(`La palabra «${m[0]}» del título se parte en dos líneas.`);
      }
    }

    const flojos = [];
    for (const { e, r } of textos) {
      const fondo = fondoDe(e, r);
      if (!fondo) continue;
      if (e.closest("[aria-hidden=true]")) continue;      // decorado: el número gigante de fondo, por ejemplo
      const s = getComputedStyle(e);
      const t = rgba(s.color);
      const o = t[3] * opacidad(e);
      const c = contraste([0, 1, 2].map((i) => t[i] * o + fondo[i] * (1 - o)), fondo.slice(0, 3));
      const cuerpo = parseFloat(s.fontSize);
      const minimo = cuerpo >= 24 || (cuerpo >= 18.6 && s.fontWeight >= 700) ? 3 : 4.5;
      if (c < 1.9) mal.push(`No se lee «${corto(e.textContent, 28)}» en ${nombre(e)}: tiene casi el color de su fondo.`);
      else if (c < minimo) flojos.push([c, `contraste ${c.toFixed(1)} (mínimo ${minimo}) en ${nombre(e)} «${corto(e.textContent, 28)}»`]);
    }
    ojo.push(...flojos.sort((a, b) => a[0] - b[0]).slice(0, 4).map((f) => f[1]));

    // Un renglón para escribir con el borde y el fondo del mismo color que lo de detrás: nadie sabe que está ahí.
    const detras = (e) => { for (let a = e.parentElement; a; a = a.parentElement) { const s = getComputedStyle(a); if (s.backgroundImage !== "none") return null; const c = rgba(s.backgroundColor); if (c[3] > 0.98) return c; if (c[3] > 0) return null; } return [255, 255, 255, 1]; };
    for (const e of [...document.querySelectorAll("input,select,textarea")].filter((x) => visible(x) && !/checkbox|radio|range|button|submit|reset|file|color|image|hidden/.test(x.type))) {
      const fondo = detras(e), s = getComputedStyle(e);
      if (!fondo || s.backgroundImage !== "none" || s.boxShadow !== "none" || opacidad(e) < 0.3) continue;
      const seVe = (c) => { const k = rgba(c); return contraste([0, 1, 2].map((i) => k[i] * k[3] + fondo[i] * (1 - k[3])), fondo.slice(0, 3)) >= 1.15; };
      if (!seVe(s.backgroundColor) && !["Top", "Right", "Bottom", "Left"].some((l) => parseFloat(s[`border${l}Width`]) > 0 && s[`border${l}Style`] !== "none" && seVe(s[`border${l}Color`])))
        mal.push(`El campo «${corto(rotulo(e) || e.placeholder || e.name, 28)}» no se ve: su borde y su fondo son del color de lo que tiene detrás.`);
    }

    mal.push(...pisados(textos));

    const usables = [...document.querySelectorAll(USABLES)].filter(visible);
    const mudos = usables.filter((e) => !e.matches("label") && !limpio(rotulo(e)) && !e.getAttribute("aria-labelledby"));
    if (mudos.length) ojo.push(`Sin nombre para quien no ve la pantalla: ${mudos.slice(0, 4).map(nombre).join(", ")}.`);
    if (movil) {
      const chicos = usables.filter((e) => {
        if (e.matches("label") || (/checkbox|radio/.test(e.type) && e.labels.length) || e.closest("svg *")) return false;
        if (getComputedStyle(e).display === "inline" && e.parentElement && directo(e.parentElement)) return false;
        const r = e.getBoundingClientRect();
        return r.height < 40 || r.width < 40;
      });
      if (chicos.length) ojo.push(`${chicos.length} zonas para tocar miden menos de 44 px: ${chicos.slice(0, 4).map((e) => `${nombre(e)} «${corto(rotulo(e), 18)}»`).join(", ")}.`);
    }
    return { mal, ojo };
  };

  // Qué ocupa cada celda de la ventana: T título, t texto, d dibujo, b bloque de color.
  const tipos = (columnas, filas) => {
    let salida = "";
    for (let f = 0; f < filas; f += 1) for (let c = 0; c < columnas; c += 1) {
      const cuenta = { T: 0, t: 0, d: 0, b: 0 };
      for (const y of [.2, .5, .8]) for (const x of [.2, .5, .8]) {
        const e = document.elementFromPoint(((c + x) * innerWidth) / columnas, ((f + y) * innerHeight) / filas);
        if (!e) continue;
        const clase = e.closest("svg,canvas,img,video") ? "d" : !directo(e) ? "b" : parseFloat(getComputedStyle(e).fontSize) >= 40 ? "T" : "t";
        cuenta[clase] += clase === "b" ? 0.3 : 1;
      }
      salida += Object.entries(cuenta).sort((a, b) => b[1] - a[1])[0][0];
    }
    return salida;
  };

  const caracter = () => {
    const cuerpo = (e) => parseFloat(getComputedStyle(e).fontSize);
    const mayor = [...document.querySelectorAll("body *")].filter((e) => directo(e) && visible(e) && enVista(e.getBoundingClientRect())).sort((a, b) => cuerpo(b) - cuerpo(a))[0];
    const raiz = document.documentElement;
    const pantallas = raiz.scrollHeight / innerHeight;
    return {
      letra: mayor ? getComputedStyle(mayor).fontFamily.split(",")[0].replace(/["']/g, "") : "",
      recorrido: raiz.scrollWidth > innerWidth * 1.5 ? "horizontal" : pantallas < 1.15 ? "ventana" : pantallas < 3.5 ? "corto" : "largo",
    };
  };

  const asentar = () => {
    for (const a of document.getAnimations()) {
      try { if (a.timeline === document.timeline && a.effect.getComputedTiming().endTime !== Infinity) a.finish(); } catch { /* sin fin posible */ }
    }
  };
  const alto = () => Math.max(0, document.documentElement.scrollHeight - innerHeight);
  // Los textos como sonarían en voz alta: cada desplegable dice su opción, y la frase que lleva alguno se repite con otras.
  const TEXTO = "h1,h2,h3,h4,p,li,dt,dd,button,a,label,legend,figcaption,summary,td,th";
  const BLOQUE = "h1,h2,h3,h4,p,li,dt,dd,div,section,form,fieldset,ul,table";
  const voz = () => {
    const suelto = (e) => !e.querySelector(BLOQUE);
    const dice = (e, vuelta) => {
      const copia = e.cloneNode(true);
      // Lo que en pantalla va en cajas separadas se lee por separado: junto parece una frase mal escrita.
      const cajas = [...e.querySelectorAll("*")].map((x) => x.tagName === "BR" || !/^inline$|^contents$|^none$/.test(getComputedStyle(x).display) && x.tagName !== "SELECT");
      [...copia.querySelectorAll("*")].forEach((x, k) => { if (cajas[k]) { x.before("\u0001"); x.after("\u0001"); } });
      const suyos = [...e.querySelectorAll("select")];
      [...copia.querySelectorAll("select")].forEach((s, k) => {
        const hay = [...suyos[k].options].filter((o) => !o.disabled);
        s.replaceWith((vuelta < 0 ? suyos[k].selectedOptions[0] : hay[(vuelta + k) % hay.length])?.text ?? "");
      });
      copia.querySelectorAll("svg,script,style,input,textarea").forEach((x) => x.remove());
      return copia.textContent.split("\u0001").map((t) => t.replace(/\s+/g, " ").trim().slice(0, 300)).filter(Boolean);
    };
    const salida = new Set();
    for (const e of document.querySelectorAll(TEXTO)) {
      const padre = e.parentElement.closest(TEXTO);
      if (!suelto(e) || !visible(e) || (padre && suelto(padre))) continue;
      for (const vuelta of e.querySelector("select") ? [-1, 0, 1, 2, 3] : [-1]) dice(e, vuelta).forEach((t) => salida.add(t));
    }
    return [...salida].filter((t) => /\p{L}{2}/u.test(t)).slice(0, 90);
  };

  return { punto, poner, estado, voz, revisar, pisados: () => pisados(legibles()), tipos, caracter, asentar, alto };
}

// Fotos y huella -----------------------------------------------------------------------------------------------
const lejos = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

async function foto(nombre) {
  await js("A.asentar()");
  const datos = Buffer.from((await cdp("Page.captureScreenshot", { format: "jpeg", quality: 82 })).data, "base64");
  if (nombre) {
    const ruta = path.join(trabajo.capturas, `${nombre}.jpg`);
    fs.writeFileSync(ruta, datos);
    capturas.push(ruta);
  }
  const mini = nativeImage.createFromBuffer(datos).resize({ width: MINI[0], height: MINI[1], quality: "good" }).toBitmap();
  const puntos = [];
  for (let i = 0; i < mini.length; i += 4) puntos.push([mini[i + 2], mini[i + 1], mini[i]]);
  return puntos;
}

const movido = (a, b) => a.filter((p, i) => lejos(p, b[i]) > 24).length / a.length;

function colorPrincipal(puntos) {
  const cubos = new Map();
  for (const p of puntos) {
    const clave = p.map((v) => v >> 4).join();
    const c = cubos.get(clave) || [0, 0, 0, 0];
    cubos.set(clave, [c[0] + 1, c[1] + p[0], c[2] + p[1], c[3] + p[2]]);
  }
  const m = [...cubos.values()].sort((a, b) => b[0] - a[0])[0];
  return m ? [1, 2, 3].map((i) => Math.round(m[i] / m[0])) : null;
}

async function huella(puntos) {
  const [columnas, filas] = [12, 8];
  const [w, h] = [MINI[0] / columnas, MINI[1] / filas];
  const tipos = await js(`A.tipos(${columnas}, ${filas})`);
  const fondo = colorPrincipal(puntos);
  const figura = colorPrincipal(puntos.filter((p) => lejos(p, fondo) > 70)) || fondo;
  let rejilla = "";
  for (let f = 0; f < filas; f += 1) for (let c = 0; c < columnas; c += 1) {
    let llenos = 0;
    for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) if (lejos(puntos[(f * h + y) * MINI[0] + c * w + x], fondo) > 40) llenos += 1;
    rejilla += llenos / (w * h) > 0.04 ? tipos[f * columnas + c] : ".";
  }
  return { rejilla, fondo, figura, ...(await js("A.caracter()")) };
}

// Navegación ------------------------------------------------------------------------------------------------------
async function abrirEn(cual) {
  pantalla = cual;
  const [width, height, mobile] = PANTALLAS[cual];
  raton = [width / 2, height / 2];
  await cdp("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile });
  await cdp("Emulation.setTouchEmulationEnabled", { enabled: mobile });
  await win.loadURL(pathToFileURL(path.join(trabajo.carpeta, trabajo.entrada)).href);
  await Promise.race([js("document.fonts.ready.then(() => 1)"), espera(3000)]);
  await espera(700);
}

// De arriba abajo, como quien baja leyendo. Los textos amontonados casi nunca están en la portada.
async function recorrer() {
  const [, alto] = PANTALLAS[pantalla];
  const total = await js("A.alto()");
  const paso = Math.max(alto * 0.8, total / 14);
  for (let y = 0; y <= total + paso && total > 0; y += paso) { await js(`scrollTo({ top: ${Math.min(y, total)}, behavior: "instant" })`); await espera(110); (await js("A.pisados()")).forEach((t) => anotar(errores, `${pantalla === "movil" ? "(móvil) " : ""}${t}`)); }
  return total;
}

async function revision() {
  const resultado = {};
  for (const cual of ["escritorio", "movil"]) {
    await abrirEn(cual);
    const puntos = await foto(cual);
    const { mal, ojo } = await js(`A.revisar(${cual === "movil"})`);
    mal.forEach((t) => anotar(errores, t));
    ojo.forEach((t) => anotar(avisos, t));
    const h = await huella(puntos);
    if (cual === "escritorio") resultado.huella = h;
    if ([...h.rejilla].filter((x) => x !== ".").length < 3) anotar(errores, "La primera pantalla sale casi vacía.");
    const total = await recorrer();
    const mala = (await js("A.estado()")).lineas.find((l) => /\bundefined\b|\bNaN\b|\[object \w+\]/.test(l));
    if (mala) anotar(errores, `En pantalla se lee «${mala.slice(0, 80)}»: falta un dato o un campo.`);
    if (cual === "escritorio" && total > PANTALLAS.escritorio[1] * 0.4) {
      await js(`scrollTo({ top: ${total * 0.55}, behavior: "instant" })`);
      await espera(350);
      await foto("escritorio_abajo");
    }
  }
  return resultado;
}

// Pasos de una persona -----------------------------------------------------------------------------------------------
const mouse = (type, x, y, mas = {}) => cdp("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1, ...mas });

async function ir(que) {
  const p = await js(`A.punto(${JSON.stringify(que)})`);
  if (p.falta) throw new Error(`no encuentro «${que}». Se puede tocar: ${p.falta.join(", ") || "nada"}`);
  if (p.tapado) throw new Error(`«${que}» no se puede tocar: lo tapa ${p.tapado}`);
  raton = [p.x, p.y];
  await mouse("mouseMoved", p.x, p.y, { button: "none", clickCount: 0 });
  return p;
}

const HACER = {
  async clic(que) {
    const { x, y } = await ir(que);
    await mouse("mousePressed", x, y);
    await mouse("mouseReleased", x, y);
  },
  async escribe(que, valor = "") {
    const fallo = await js(`A.poner(${JSON.stringify(que)}, ${JSON.stringify(valor)})`);
    if (fallo) throw new Error(`«${que}» ${fallo}`);
  },
  // Sin valor, otra opción de las que haya en cada uno: sirve para probar una página sin saber qué datos lleva.
  async elige(que, valor = "") {
    if (valor) return HACER.escribe(que, valor);
    const hay = await js(`(() => {
      const todos = [...document.querySelectorAll(${JSON.stringify(que)})];
      for (const e of todos) {
        if (e.list) e.value = (e.list.options[0] || {}).value || "";
        else if (e.options) e.selectedIndex = (e.selectedIndex + 1) % e.options.length;
        for (const s of ["input", "change"]) e.dispatchEvent(new Event(s, { bubbles: true }));
      }
      return todos.length;
    })()`);
    if (!hay) throw new Error(`no encuentro «${que}»`);
  },
  async abre(cual = "") {
    if (!/^[^:*?"<>|]+\.html?$/i.test(cual)) throw new Error("dime el archivo, como contacto.html");
    await win.loadURL(pathToFileURL(path.join(trabajo.carpeta, cual)).href);
    await espera(500);
  },
  async tecla(cual = "") {
    const partes = cual.toLowerCase().split("+");
    const letra = partes.pop();
    if (!TECLAS[letra] && letra.length !== 1) throw new Error(`no conozco la tecla «${cual}»`);
    const [key, codigo, text] = TECLAS[letra] || [letra, letra.toUpperCase().charCodeAt(0), letra];
    const code = key === " " ? "Space" : key.length === 1 ? `Key${key.toUpperCase()}` : key;
    const datos = { key, code, windowsVirtualKeyCode: codigo, modifiers: partes.includes("shift") ? 8 : 0 };
    await cdp("Input.dispatchKeyEvent", { type: text ? "keyDown" : "rawKeyDown", text, ...datos });
    await cdp("Input.dispatchKeyEvent", { type: "keyUp", ...datos });
  },
  async rueda(cuanto = "600") {
    await cdp("Input.dispatchMouseEvent", { type: "mouseWheel", x: raton[0], y: raton[1], deltaX: 0, deltaY: Number(cuanto) || 600 });
    await espera(350);
  },
  async arrastra(que, dx = "0", dy = "0") {
    const { x, y } = await ir(que);
    await mouse("mousePressed", x, y);
    for (let i = 1; i <= 10; i += 1) { await mouse("mouseMoved", x + (Number(dx) * i) / 10, y + (Number(dy) * i) / 10, { buttons: 1 }); await espera(16); }
    await mouse("mouseReleased", x + Number(dx), y + Number(dy));
  },
  async pasa(que) { await ir(que); },
  async espera(ms = "500") { await espera(Math.min(5000, Number(ms) || 500)); },
  async movil() { await abrirEn("movil"); },
  async escritorio() { await abrirEn("escritorio"); },
};

// El mismo paso dicho de otra manera.
const TAMBIEN = {
  clic: "click cliquea clica clickea pulsa pulsar toca tocar presiona haz aprieta", escribe: "escribir rellena teclea pon", elige: "elegir selecciona seleccionar escoge",
  tecla: "teclado key", rueda: "scroll baja desplaza desplazate bajar", arrastra: "arrastrar desliza", pasa: "hover raton", abre: "abrir navega navegar ve", espera: "esperar wait", movil: "telefono mobile", escritorio: "ordenador desktop",
};
for (const [verbo, otros] of Object.entries(TAMBIEN)) for (const o of otros.split(" ")) HACER[o] = HACER[verbo];

function diferencia(a, b, parte, verbo) {
  const [antes, despues] = [new Set(a.lineas), new Set(b.lineas)];
  const lista = (l) => `${l.slice(0, 4).map((t) => `«${t.slice(0, 90)}»`).join(", ")}${l.length > 4 ? ` y ${l.length - 4} textos más` : ""}`;
  const [nuevas, idas] = [b.lineas.filter((l) => !antes.has(l)), a.lineas.filter((l) => !despues.has(l))];
  return [
    ...salidas,
    nuevas.length && `aparece ${lista(nuevas)}`,
    idas.length && `desaparece ${lista(idas)}`,
    a.valores !== b.valores && "cambian los campos",
    a.marcas !== b.marcas && "cambia el estado de los controles",
    (Math.abs(a.y - b.y) > 4 || Math.abs(a.x - b.x) > 4) && `la página se desplaza a ${b.x ? `${b.x}, ` : ""}${b.y} px`,
    a.url !== b.url && `la dirección pasa a ${b.url}`,
    verbo === "tecla" && a.foco !== b.foco && `el foco pasa a ${b.foco}`,
    parte > 0.01 && `cambia el ${Math.max(1, Math.round(parte * 100))} % de la pantalla`,
  ].filter(Boolean).join("; ");
}

async function usar(pasos) {
  const hechos = [];
  await abrirEn("escritorio");
  for (let [verbo, ...datos] of pasos) {
    const paso = [verbo, ...datos].join(" ");
    if (String(verbo).endsWith("?")) {                 // «clic? #mas»: si esta página no lo lleva, no hace falta
      if ((await js(`A.punto(${JSON.stringify(datos[0])})`)).falta) continue;
      verbo = verbo.slice(0, -1);
    }
    const hacer = HACER[String(verbo).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")];
    if (!hacer) { hechos.push({ paso, ok: false, cambio: `no conozco ese paso; hay ${Object.keys(TAMBIEN).join(", ")}` }); continue; }
    try {
      salidas = [];
      // Dos fotos antes de tocar nada: lo que se mueve solo no cuenta como respuesta.
      const quieta = await foto();
      await espera(160);
      const previa = await foto();
      const antes = await js("A.estado()");
      await hacer(...datos);
      await espera(420);
      const parte = movido(previa, await foto()) - 2 * movido(quieta, previa);
      hechos.push({ paso, ok: true, cambio: diferencia(antes, await js("A.estado()"), parte, verbo) });
    } catch (e) {
      hechos.push({ paso, ok: false, cambio: String((e && e.message) || e).slice(0, 300) });
    }
  }
  await foto("uso");
  return { pasos: hechos };
}

// Arranque --------------------------------------------------------------------------------------------------------------
async function leer(paginas) {
  const leido = {};
  await abrirEn("escritorio");
  for (const pagina of paginas) {
    await HACER.abre(pagina);
    leido[pagina] = { lineas: (await js("A.estado()")).lineas, voz: await js("A.voz()") };
  }
  return { leido };
}

function cerrarPuertas(ses) {
  const raiz = path.resolve(trabajo.carpeta) + path.sep;
  ses.webRequest.onBeforeRequest((d, seguir) => {
    if (/^(data|blob|devtools):/.test(d.url)) return seguir({});
    if (d.url.startsWith("file:")) {
      const dentro = path.resolve(fileURLToPath(d.url)).startsWith(raiz);
      if (!dentro) anotar(errores, `Pide un archivo de fuera del proyecto: ${d.url.split("/").pop()}`);
      return seguir({ cancel: !dentro });
    }
    anotar(errores, `Pide a internet ${d.url.slice(0, 90)}`);
    return seguir({ cancel: true });
  });
  ses.webRequest.onErrorOccurred((d) => {
    if (d.url.startsWith("file:") && d.error === "net::ERR_FILE_NOT_FOUND") anotar(errores, `No existe ${decodeURIComponent(d.url.split("/").pop())}`);
  });
  const fuera = (url) => { let u = url; try { u = decodeURIComponent(url); } catch { /* tal cual */ } salidas.push(`abriría ${u.slice(0, 400).replace(/\s+/g, " ")}`); };
  ses.setPermissionRequestHandler((_, permiso, decidir, d) => { if (permiso === "openExternal" && d.externalURL) fuera(d.externalURL); decidir(false); });
  ses.on("will-download", (e, item) => { e.preventDefault(); salidas.push(`descargaría ${item.getFilename()}`); });
  win.webContents.setWindowOpenHandler(({ url }) => { fuera(url); return { action: "deny" }; });
  win.webContents.on("will-navigate", (e) => { if (!e.url.startsWith("file:")) { e.preventDefault(); fuera(e.url); } });
}

async function main() {
  win = new BrowserWindow({
    show: false, width: 1440, height: 900,
    webPreferences: { offscreen: true, backgroundThrottling: false, sandbox: true, disableDialogs: true, partition: `dark-agente-${process.pid}-${Date.now()}` },
  });
  win.webContents.setAudioMuted(true);
  win.webContents.setFrameRate(60);
  win.webContents.on("paint", () => {});
  win.webContents.on("console-message", (e) => {
    if (e.message === "[agente] imprimir") salidas.push("abriría la impresión");
    else if (e.level === "error" && !/Failed to load resource/.test(e.message)) anotar(errores, `${e.message.slice(0, 240)}${e.sourceId ? ` (${String(e.sourceId).split("/").pop()}:${e.lineNumber})` : ""}`);
  });
  cerrarPuertas(win.webContents.session);
  await win.loadURL("about:blank");     // sin un documento, el depurador se queda esperando para siempre
  fs.writeFileSync(`${rutaResultado}.abierto`, "");     // desde aquí, si algo se cuelga es la página
  win.webContents.debugger.attach("1.3");
  await cdp("Page.enable");
  await cdp("Emulation.setFocusEmulationEnabled", { enabled: true });
  await cdp("Page.addScriptToEvaluateOnNewDocument", { source: 'window.print = () => console.info("[agente] imprimir");' });
  if (trabajo.leer) return leer(trabajo.leer);
  const pasos = trabajo.pasos || [];
  return pasos.length ? usar(pasos) : revision();
}

// Perfil propio: el de siempre lo tiene ocupado la ventana de D.A.R.K.
setTimeout(() => process.kill(process.pid), 100000);     // si quien lo lanzó ya no está para pararlo, se cierra solo; app.exit espera al que se colgó
app.setPath("userData", path.join(path.dirname(rutaResultado), "perfil"));
app.commandLine.appendSwitch("disable-renderer-backgrounding");
app.commandLine.appendSwitch("disable-background-timer-throttling");
app.whenReady().then(async () => {
  let salida;
  try { salida = await main(); } catch (e) { salida = { averia: String((e && e.stack) || e).slice(0, 800) }; }
  fs.writeFileSync(rutaResultado, JSON.stringify({ ok: !errores.length && !salida.averia, errores, avisos, capturas, huella: {}, pasos: [], ...salida }), "utf-8");
  app.exit(0);
});
