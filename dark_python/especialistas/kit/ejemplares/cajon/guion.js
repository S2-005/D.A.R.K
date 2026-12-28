const $ = (id) => document.getElementById(id);
const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;
const dinero = (n) => (n > 0 ? n.toLocaleString('es', { style: 'currency', currency: 'EUR', maximumFractionDigits: n % 1 ? 2 : 0 }) : '');      // lo que no lleva precio no dice nada

// Una funda del color de la página se perdería: lleva un canto.
const tono = (hex) => [1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) / 255) ** 2.2).reduce((s, c, i) => s + c * [0.21, 0.72, 0.07][i], 0);
const PAPEL = getComputedStyle(document.documentElement).getPropertyValue('--papel').trim();
const sePierde = (hex) => { const [a, b] = [tono(hex), tono(PAPEL)]; return !((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) > 1.35); };
$('fundas').innerHTML = COSAS.map((d, i) => `<div class="funda ${d.son ? 'suena' : ''} ${sePierde(d.tintas[0]) ? 'canto' : ''}" data-i="${i}" style="color:${d.tintas[2]};--hueco:${d.tintas[0]}"><div class="sale">${sale(d)}</div>
  <svg viewBox="0 0 300 300" aria-hidden="true">${(ARTE[d.portada] ?? ARTE[Object.keys(ARTE)[i % Object.keys(ARTE).length]])(d.tintas)}${dibujo(d.dibujo).replace('<svg', '<svg x="50" y="50" width="200" height="200"')}</svg></div>`).join('');
const fundas = [...$('fundas').children];
for (const d of COSAS) {                                                    // «Potos, Potos: para colgar» lo dice dos veces
  d.titulo = String(d.titulo ?? '');
  if (d.titulo.startsWith(d.nombre) && /^\s*[:,.–—-]/.test(d.titulo.slice(d.nombre.length))) d.titulo = d.titulo.slice(d.nombre.length).replace(/^[\s:,.–—-]+/, '');
  if (d.nombre.includes(d.titulo)) d.titulo = '';
  d.titulo = d.titulo.charAt(0).toUpperCase() + d.titulo.slice(1);
}
const generos = [...new Set(COSAS.map((d) => d.grupo))];
$('separadores').hidden = generos.length < 2;                // un solo grupo no separa nada
$('separadores').innerHTML = generos.map((g) => `<button type="button" data-g="${g}">${g}</button>`).join('');

const CLAVE = `${document.title} bolsa`;
let bolsa = new Map();                                 // cuántas se llevan de cada cosa
try { bolsa = new Map(JSON.parse(localStorage.getItem(CLAVE) || '[]').filter(([i, n]) => COSAS[i] && n > 0)); } catch { /* se empieza vacía */ }

// Posición: un número con decimales. Todo se dibuja a partir de él ---------------------
let pos = 0;
let meta = 0;
let actual = -1;
let cuadro = 0;
const tope = (v) => Math.max(0, Math.min(COSAS.length - 1, v));

function colocar() {
  fundas.forEach((f, i) => {
    const d = i - pos;
    if (d < 0) {
      const k = Math.min(1, -d);      // pasada: cae hacia quien mira
      f.style.transform = `translateZ(${k * 60}px) rotateX(${-k * 84}deg)`;
      f.style.opacity = d < -1.05 ? 0 : 1 - Math.max(0, k - 0.6) * 2.5;
    } else {
      f.style.transform = `translateZ(${-d * 74}px) translateY(${-d * 3.4}%) rotateX(${Math.min(d, 1) * 5}deg)`;
      f.style.opacity = 1;
    }
    f.style.zIndex = COSAS.length - i;
    f.style.pointerEvents = d < -0.5 ? 'none' : 'auto';
  });
  const cerca = Math.round(pos);
  if (cerca !== actual) asomar(cerca);
}

function animar() {
  pos += (meta - pos) * (quieto ? 1 : 0.16);
  if (Math.abs(meta - pos) < 0.002) pos = meta;
  colocar();
  cuadro = pos === meta ? 0 : requestAnimationFrame(animar);
}
function ir(a) {
  meta = tope(a);
  if (!cuadro) cuadro = requestAnimationFrame(animar);
}

function asomar(i) {
  actual = i;
  const d = COSAS[i];
  callar();
  $('artista').textContent = d.nombre;
  $('titulo').textContent = [d.titulo, d.anio].filter(Boolean).join(', ');
  $('nota').textContent = d.nota;
  $('oir').hidden = !(d.son || d.dentro);              // un botón que no enseña nada nuevo sobra
  $('voz').textContent = [d.nombre, d.titulo, dinero(d.precio)].filter(Boolean).join(', ');
  $('antes').setAttribute('aria-disabled', i === 0);     // apagar de verdad el botón haría perder el foco
  $('despues').setAttribute('aria-disabled', i === COSAS.length - 1);
  for (const b of $('separadores').children) b.setAttribute('aria-current', b.dataset.g === d.grupo);
  pintarBolsa();
  ajustarTitular();
}

// Una «Á» o una letra estrecha se salen de su renglón: se mide lo que ocupan de verdad, y el nombre baja lo justo o, bajo la balda, encoge.
const lienzo = document.createElement('canvas').getContext('2d');
function tinta(h) {
  const c = getComputedStyle(h);
  lienzo.font = `${c.fontWeight} ${c.fontSize} ${c.fontFamily}`;
  const [m, n] = [lienzo.measureText(h.textContent), h.getBoundingClientRect()];
  const base = n.top + (n.height + m.fontBoundingBoxAscent - m.fontBoundingBoxDescent) / 2;
  return [base - m.actualBoundingBoxAscent, base + m.actualBoundingBoxDescent];
}
function entero(h) {
  h.style.translate = '';
  const [tienda, balda] = [$('tienda').getBoundingClientRect(), document.querySelector('.madera').getBoundingClientRect()];
  const bajoLaBalda = h.getBoundingClientRect().top > balda.top;
  const [techo, suelo] = bajoLaBalda ? [balda.bottom + 10, tienda.bottom - 10] : [tienda.top + 8, Infinity];
  let [alto, bajo] = tinta(h);
  if (bajo - alto > suelo - techo) {
    h.style.fontSize = `${(parseFloat(getComputedStyle(h).fontSize) * (suelo - techo)) / (bajo - alto)}px`;
    [alto, bajo] = tinta(h);
  }
  const mueve = Math.ceil(Math.max(0, techo - alto) - Math.max(0, bajo - suelo));
  if (mueve) h.style.translate = `0 ${mueve}px`;
  return mueve;
}

function ajustarTitular() {
  const h = $('artista');
  h.style.fontSize = '100px';
  const parte = parseFloat(getComputedStyle(h).getPropertyValue('--parte')) || 1;      // qué trozo de la ventana le deja el reparto
  const ancho = document.documentElement.clientWidth * parte - 2 * h.offsetLeft;
  let cuerpo = Math.min((100 * ancho) / h.offsetWidth, innerHeight * (innerWidth > 820 ? parseFloat(getComputedStyle(h).getPropertyValue('--alto')) || 0.5 : 0.16));
  h.style.fontSize = `${cuerpo}px`;
  entero(h);
  // Lo que tenga debajo manda: el nombre llega hasta ahí y no más.
  for (const e of innerWidth > 820 ? [document.querySelector('.datos'), $('separadores'), document.querySelector('.bolsa')] : []) for (let i = 0; i < 4; i += 1) {
    const [n, r] = [h.getBoundingClientRect(), e.getBoundingClientRect()];
    if (!r.width || r.top < n.top + 40 || r.left > n.right || r.top > n.bottom + 12) break;
    cuerpo *= (r.top - 13 - n.top) / n.height;
    h.style.fontSize = `${cuerpo}px`;
  }
  $('tienda').style.setProperty('--nombre', `${h.offsetHeight + entero(h)}px`);
  // El rótulo de la madera, igual: entero entre las dos flechas.
  const r = $('rotulo');
  r.style.fontSize = '';
  const cabe = $('cajon').offsetWidth - 2 * document.querySelector('.pasar button').offsetWidth - 36;
  if (r.offsetWidth > cabe) r.style.fontSize = `${(parseFloat(getComputedStyle(r).fontSize) * cabe) / r.offsetWidth}px`;
  document.querySelector('.madera small')?.style.setProperty('max-width', `${cabe}px`);
}

// Gestos -----------------------------------------------------------------------------
const cajon = $('cajon');
let agarre = null;
cajon.addEventListener('pointerdown', (e) => { agarre = { y: e.clientY, meta, id: e.pointerId, movido: false }; });
addEventListener('pointermove', (e) => {
  if (!agarre || e.pointerId !== agarre.id) return;
  const dy = e.clientY - agarre.y;
  if (Math.abs(dy) > 6) agarre.movido = true;
  if (agarre.movido) ir(agarre.meta + dy / 90);
});
addEventListener('pointerup', (e) => {
  if (!agarre || e.pointerId !== agarre.id) return;
  const funda = e.target.closest?.('.funda');
  if (agarre.movido) ir(Math.round(meta));
  else if (funda) { const i = Number(funda.dataset.i); if (i === actual) sonar(); else ir(i); }
  agarre = null;
});
addEventListener('pointercancel', () => { agarre = null; ir(Math.round(meta)); });

let reposo = 0;
$('tienda').addEventListener('wheel', (e) => {
  const baja = document.documentElement.scrollHeight > innerHeight + 4;
  if (e.ctrlKey || (baja && !e.target.closest('.cajon')) || Math.abs(e.deltaY) < 8) return;   // en una ventana baja la rueda también tiene que bajar la página
  e.preventDefault();
  ir(meta + Math.sign(e.deltaY) * Math.min(1, Math.abs(e.deltaY) / 100));
  clearTimeout(reposo);
  const { deltaY } = e;
  reposo = setTimeout(() => ir(deltaY > 0 ? Math.ceil(meta - 0.03) : Math.floor(meta + 0.03)), 130);   // un gesto corto también pasa un disco
}, { passive: false });

const TECLAS = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 };
cajon.addEventListener('keydown', (e) => {
  if (TECLAS[e.key]) ir(Math.round(meta) + TECLAS[e.key]);
  else if (e.key === 'Home') ir(0);
  else if (e.key === 'End') ir(COSAS.length - 1);
  else if (e.target === cajon && (e.key === 'Enter' || e.key === ' ')) sonar();
  else return;
  e.preventDefault();
});
$('antes').addEventListener('click', () => ir(Math.round(meta) - 1));
$('despues').addEventListener('click', () => ir(Math.round(meta) + 1));
$('separadores').addEventListener('click', (e) => { if (e.target.dataset.g) ir(COSAS.findIndex((d) => d.grupo === e.target.dataset.g)); });

// Sacar una cosa. Si suena: cuatro vueltas del compás, sin archivos ----------------------------------------
let audio = null;
let salida = null;
let fin = 0;
function callar() {
  clearTimeout(fin);
  if (salida) { salida.gain.setTargetAtTime(0, audio.currentTime, 0.05); salida = null; }
  fundas.forEach((f) => f.classList.remove('fuera'));
  $('oir').textContent = TEXTOS.sacar;
  $('nota').textContent = COSAS[actual].nota;
}
function sonar() {
  if (fundas[actual].classList.contains('fuera')) { callar(); return; }
  const { son, dentro } = COSAS[actual];
  fundas[actual].classList.add('fuera');
  $('oir').textContent = TEXTOS.guardar;
  if (dentro) $('nota').textContent = dentro;
  if (!son) return;
  audio ||= new AudioContext();
  audio.resume();
  salida = audio.createGain();
  salida.gain.value = 0.13;
  salida.connect(audio.destination);
  const paso = 60 / son.bpm;
  const t0 = audio.currentTime + 0.35;
  for (let i = 0; i < son.notas.length * 4; i += 1) {
    const n = son.notas[i % son.notas.length];
    if (n === null) continue;
    const osc = audio.createOscillator();
    const vol = audio.createGain();
    osc.type = son.onda;
    osc.frequency.value = son.base * 2 ** (n / 12);
    vol.gain.setValueAtTime(0, t0 + i * paso);
    vol.gain.linearRampToValueAtTime(1, t0 + i * paso + 0.012);
    vol.gain.exponentialRampToValueAtTime(0.001, t0 + (i + 0.95) * paso);
    osc.connect(vol).connect(salida);
    osc.start(t0 + i * paso);
    osc.stop(t0 + (i + 1) * paso);
  }
  fin = setTimeout(callar, (son.notas.length * 4 * paso + 0.8) * 1000);
}
$('oir').addEventListener('click', sonar);

// Lo que se pregunta de más al pedir ------------------------------------------------------
// Cada respuesta se guarda por su sitio («0-1») y no por su texto: dos preguntas pueden llamarse igual o llevar comillas.
const extra = (typeof PREGUNTAS === 'undefined' ? [] : PREGUNTAS).map(({ si, pide }) => ({ si, pide: [].concat(pide || []) }));
const dicho = {};
const sinCodigo = (t) => String(t || '').replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
const renglonLibre = (que, donde) => `<label>${sinCodigo(que)}<input type="text" data-que="${donde}" value="${sinCodigo(dicho[donde])}"></label>`;
const preguntas = () => (extra.length ? `<div class="preguntas">${extra.map(({ si, pide }, i) => {
  const renglones = pide.map((que, j) => renglonLibre(que, `${i}-${j}`)).join('');
  return si ? `<div class="opcion"><label><input type="checkbox" data-que="${i}" ${dicho[i] ? 'checked' : ''}>${sinCodigo(si)}</label><div>${renglones}</div></div>` : renglones;
}).join('')}</div>` : '');
const contestado = () => extra.flatMap(({ si, pide }, i) => (si && !dicho[i] ? [] : [si, ...pide.map((que, j) => dicho[`${i}-${j}`] && `${que}: ${dicho[`${i}-${j}`]}`)]))
  .filter(Boolean).map((r, i) => (i ? '\n' : '\n\n') + r).join('');
document.addEventListener('input', ({ target: t }) => { if (t.dataset.que) dicho[t.dataset.que] = t.type === 'checkbox' ? t.checked : t.value.trim(); }, true);

// Bolsa --------------------------------------------------------------------------------
$('bolsa').innerHTML = `<div></div>${preguntas()}<a></a>`;
const [lista, avisar] = [$('bolsa').firstElementChild, $('bolsa').lastElementChild];
function dejar(i, n) {
  if (n > 0) bolsa.set(i, n); else bolsa.delete(i);
  try { localStorage.setItem(CLAVE, JSON.stringify([...bolsa])); } catch { /* sin almacenamiento */ }
  $('voz').textContent = `${COSAS[i].nombre}, ${n > 1 ? n : n ? TEXTOS.apartado : TEXTOS.devuelto}`;
  pintarBolsa();
}
$('llevar').addEventListener('click', () => dejar(actual, bolsa.has(actual) ? 0 : 1));
$('bolsa').addEventListener('click', (e) => {
  const { i, paso } = e.target.dataset;
  if (!paso) return;
  const sitio = [...$('bolsa').querySelectorAll('[data-paso]')].indexOf(e.target);
  dejar(Number(i), bolsa.get(Number(i)) + Number(paso));
  const quedan = $('bolsa').querySelectorAll('[data-paso]');
  (quedan[Math.min(sitio, quedan.length - 1)] || $('llevar')).focus();
});
$('bolsa').addEventListener('toggle', ajustarTitular, true);
// Dos cosas con el mismo nombre se distinguen por su título.
const llamar = (d) => (COSAS.some((o) => o !== d && o.nombre === d.nombre) ? `${d.nombre}, ${d.titulo}` : d.nombre);
const renglon = (d, i, n) => `<li>${llamar(d)} ${UNICAS ? `<button type="button" class="quitar" data-i="${i}" data-paso="-1" aria-label="Quitar ${llamar(d)}">Quitar</button>`
  : `<button type="button" data-i="${i}" data-paso="-1" aria-label="Una menos de ${llamar(d)}">−</button><b>${n}</b><button type="button" data-i="${i}" data-paso="1" aria-label="Una más de ${llamar(d)}">+</button>`}</li>`;
const sinHueco = (frase) => frase.replace(/(?:[\s,:]|\bpor\b)+$/, '');      // «Apartar por » cuando no hay precio
function pintarBolsa() {
  $('llevar').textContent = bolsa.has(actual) ? TEXTOS.devolver : sinHueco(TEXTOS.apartar(dinero(COSAS[actual].precio)));
  $('bolsa').hidden = !bolsa.size;
  if (!bolsa.size) { lista.innerHTML = ''; return; }
  const abierta = lista.querySelector('details')?.open ?? false;
  const elegidos = [...bolsa].map(([i, n]) => ({ ...COSAS[i], n }));
  const total = elegidos.reduce((s, d) => s + (d.precio || 0) * d.n, 0);
  const cuerpo = `${TEXTOS.saludo}\n\n${elegidos.map((d) => `- ${UNICAS ? '' : `${d.n} de `}${[d.nombre, d.titulo].filter(Boolean).join(', ')}${d.precio ? ` (${dinero(d.precio * d.n)})` : ''}`).join('\n')}${total ? `\n\nTotal: ${dinero(total)}` : ''}`;
  lista.innerHTML = `<details ${abierta ? 'open' : ''}><summary>${sinHueco(TEXTOS.bolsa(elegidos.reduce((s, d) => s + d.n, 0), dinero(total)))}</summary><ul>${[...bolsa].map(([i, n]) => renglon(COSAS[i], i, n)).join('')}</ul></details>`;
  avisar.textContent = TEXTOS.avisar;
  avisar.href = `mailto:${CORREO}?subject=${encodeURIComponent(TEXTOS.asunto)}&body=${encodeURIComponent(cuerpo + contestado())}`;
}
$('bolsa').addEventListener('input', () => { pintarBolsa(); ajustarTitular(); });

addEventListener('resize', ajustarTitular);
document.fonts.ready.then(ajustarTitular);
colocar();
