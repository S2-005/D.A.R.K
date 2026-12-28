const $ = (id) => document.getElementById(id);
const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;
const dinero = (n) => (n > 0 ? n.toLocaleString('es', { style: 'currency', currency: 'EUR', maximumFractionDigits: n % 1 ? 2 : 0 }) : '');      // lo que no lleva precio no dice nada
// Un texto de TEXTOS con sus datos. Si no hay importe se va la frase que lo decía, y no queda «Total: » a medias.
const escrito = (texto, ...datos) => texto(...datos.map((d) => (d === '' ? '§' : d)))
  .replace(/(^|[.\n]\s*)[^.\n§]*\b(?:total|suma|importe|precio|cuesta|sale)\b[^.\n§]*§[^.\n]*\.?/gi, '$1')
  .replace(/§ y /g, '').replace(/\s*[:,]\s*§/g, '').replace(/[^.\n§]*§[^.\n]*\.?/g, '').trim();

// Cada cosa en su punto de la escala ------------------------------------------------
const orden = [...COSAS].sort((a, b) => a.en - b.en);
$('escala').innerHTML = orden.map((p) => {
  const e = estado(p);
  return `<li class="cosa ${e.clase}" id="${p.id}">
    ${dibujo(p.dibujo)}
    <div class="texto">
      <p class="punto">${marca(p.en)}</p>
      <h2>${p.nombre}</h2>
      <p>${p.texto}</p>
      <p class="estado">${e.frase}. ${dinero(p.precio)}</p>
      ${e.clase === 'fuera' ? '' : `<div class="cantidad" data-id="${p.id}"><button type="button" data-n="-1" aria-label="Quitar ${p.uno}">−</button><output aria-label="Unidades apartadas: ${p.uno}">0</output><button type="button" data-n="1" aria-label="Guardar ${p.uno}">+</button></div>`}
    </div></li>`;
}).join('');
const filas = [...$('escala').children];

const inicio = portada();
$('ahora').textContent = inicio.titulo;
$('detalle').textContent = inicio.detalle;
$('ir').textContent = inicio.boton;
$('asoma').innerHTML = dibujo(COSAS.find((p) => p.id === inicio.ir)?.dibujo);
$('ir').addEventListener('click', () => $(inicio.ir).scrollIntoView({ block: 'center', behavior: quieto ? 'auto' : 'smooth' }));

// A la altura que le toca, pero nunca encima de la anterior: dos cosas del mismo momento van seguidas.
let puntos = [];
function colocar() {
  const largo = innerHeight * 0.95 * orden.length;
  let fin = -innerHeight * 0.1;
  puntos = [[DESDE, 0]];
  orden.forEach((p, i) => {
    const alto = filas[i].offsetHeight;
    const suyo = ((p.en - DESDE) / (HASTA - DESDE)) * largo - alto / 2;
    const y = Math.max(suyo, fin + innerHeight * 0.16);
    filas[i].style.top = `${y}px`;
    fin = y + alto;
    puntos.push([p.en, y + alto / 2]);
  });
  const total = Math.max(largo, fin + innerHeight * 0.2);
  $('escala').style.height = `${total}px`;
  puntos.push([HASTA, total]);
}

// El número gigante: qué punto de la escala pasa ahora por el centro de la pantalla ----------
function enPantalla(y) {
  const i = Math.max(1, puntos.findIndex(([, py]) => py >= y));
  const [[n0, y0], [n1, y1]] = [puntos[i - 1], puntos[i]];
  return n0 + (n1 - n0) * Math.min(1, Math.max(0, (y - y0) / (y1 - y0 || 1)));
}
function pasar() {
  const y = innerHeight / 2 - $('escala').getBoundingClientRect().top;
  const n = y < 0 ? AHORA : enPantalla(y);
  document.documentElement.classList.toggle('girado', girado(n));
  $('reloj').textContent = marca(Math.round(n));
}
let pedido = 0;
const alMover = () => { cancelAnimationFrame(pedido); pedido = requestAnimationFrame(pasar); };
// Una palabra larga encoge su título (partida, «desparasitació-n» no se lee) y el número cabe entero sea cual sea la letra.
function encajar() {
  for (const h of $('escala').querySelectorAll('h2')) {
    h.style.fontSize = '';
    const cabe = h.parentElement.clientWidth;
    if (h.offsetWidth > cabe) h.style.fontSize = `${Math.floor((parseFloat(getComputedStyle(h).fontSize) * cabe) / h.offsetWidth)}px`;
  }
  const r = $('reloj');
  r.style.fontSize = '';
  r.textContent = [marca(AHORA), ...orden.map((p) => marca(p.en))].reduce((a, b) => (String(b).length > String(a).length ? b : a));
  const texto = document.createRange();
  texto.selectNodeContents(r);
  const [ancho, cabe] = [texto.getBoundingClientRect().width, Math.min(r.clientWidth, document.documentElement.clientWidth) * 0.96];
  if (ancho > cabe + 1) r.style.fontSize = `${(parseFloat(getComputedStyle(r).fontSize) * cabe) / ancho}px`;
}
const recolocar = () => { encajar(); colocar(); pasar(); };
addEventListener('scroll', alMover, { passive: true });
addEventListener('resize', recolocar);
document.fonts.ready.then(recolocar);
recolocar();
// Una pestaña olvidada prometería lo que ya no está.
const abiertaDesde = Date.now();
document.addEventListener('visibilitychange', () => { if (!document.hidden && !cesta.size && Date.now() - abiertaDesde > 10 * 60000) location.reload(); });

// Cesta ----------------------------------------------------------------------------
const TOPE = 12;
const cesta = new Map();
$('escala').addEventListener('click', (e) => {
  const paso = Number(e.target.dataset.n);
  if (!paso) return;
  const caja = e.target.parentElement;
  const n = Math.max(0, Math.min(TOPE, (cesta.get(caja.dataset.id) || 0) + paso));
  if (n) cesta.set(caja.dataset.id, n); else cesta.delete(caja.dataset.id);
  caja.querySelector('output').textContent = n;
  pintarCesta();
  // La cesta aparece abajo, más alta cuanto más se pregunta, y no debe tapar lo que se está tocando.
  document.documentElement.style.scrollPaddingBlockEnd = `${$('cesta').offsetHeight + 16}px`;
  caja.scrollIntoView({ block: 'nearest' });
});

function elegido() {
  const cosas = orden.filter((p) => cesta.has(p.id));
  const lista = new Intl.ListFormat('es').format(cosas.map((p) => `${cesta.get(p.id)} ${cesta.get(p.id) === 1 ? p.uno : p.varios}`));
  return { cosas, lista, total: dinero(cosas.reduce((s, p) => s + (p.precio || 0) * cesta.get(p.id), 0)) };
}

function pintarCesta() {
  $('cesta').hidden = cesta.size === 0;
  $('cesta').classList.remove('lista');
  if (!cesta.size) return;
  const { cosas, lista, total } = elegido();
  $('resumen').textContent = `${escrito(TEXTOS.resumen, lista, total, cosas)}${[...cesta.values()].includes(TOPE) ? ` ${TEXTOS.tope}` : ''}`;
}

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
$('cesta').insertAdjacentHTML('afterbegin', preguntas());

$('seguir').addEventListener('click', () => {
  cesta.clear();
  for (const o of $('escala').querySelectorAll('output')) o.textContent = 0;
  pintarCesta();
  // Se sigue donde se estaba: en el primer botón a la vista, no en el principio de la página.
  const aLaVista = [...$('escala').querySelectorAll('button')].find((b) => b.getBoundingClientRect().top > 0);
  (aLaVista || $('ir')).focus({ preventScroll: true });
});
$('cesta').addEventListener('submit', (e) => {
  e.preventDefault();
  const { cosas, lista } = elegido();
  const nombre = $('nombre').value.trim();
  location.href = `mailto:${CORREO}?subject=${encodeURIComponent(TEXTOS.asunto(nombre))}&body=${encodeURIComponent(TEXTOS.mensaje(nombre, lista, cosas) + contestado())}`;
  $('resumen').textContent = TEXTOS.hecho(nombre);
  $('cesta').classList.add('lista');
  $('resumen').focus();
});
