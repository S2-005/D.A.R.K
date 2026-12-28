// La mesa es un plato giratorio: cada cosa pedida tiene su ángulo, y al pedir otra la mesa gira hasta ponerla delante.
const $ = (id) => document.getElementById(id);
const dinero = (n) => (n > 0 ? n.toLocaleString('es', { style: 'currency', currency: 'EUR', maximumFractionDigits: n % 1 ? 2 : 0 }) : '');      // lo que no lleva precio no dice nada
// Un texto de TEXTOS con sus datos. Si no hay importe se va la frase que lo decía, y no queda «Total: » a medias.
const escrito = (texto, ...datos) => texto(...datos.map((d) => (d === '' ? '§' : d)))
  .replace(/(^|[.\n]\s*)[^.\n§]*\b(?:total|suma|importe|precio|cuesta|sale)\b[^.\n§]*§[^.\n]*\.?/gi, '$1')
  .replace(/§ y /g, '').replace(/\s*[:,]\s*§/g, '').replace(/[^.\n§]*§[^.\n]*\.?/g, '').trim();
const juntar = new Intl.ListFormat('es', { type: 'conjunction' });
const calma = matchMedia('(prefers-reduced-motion: reduce)').matches;
const PLATOS = CARTA.flatMap((grupo) => grupo.platos);
const LLEVAN = [...new Set(PLATOS.flatMap((p) => p.lleva ?? []))];
// Lo que dice la página sola. Vale para cualquier negocio; si uno lo dice de otra manera, basta ponerlo en TEXTOS.
const DECIR = {
  quitar: (nombre) => `Quitar uno: ${nombre}`,
  lleva: (cosas) => `Lleva ${cosas}.`,
  puesto: (nombre, n) => `Puesto: ${nombre}${n > 1 ? `, van ${n}` : ''}.`,
  retirado: (nombre) => `Quitado: ${nombre}.`,
  noPuede: (nombres) => `Quitado por lo que lleva: ${nombres}.`,
  somos: (n) => (n === 1 ? 'Una persona' : `Somos ${n}`),
  suma: (total, cada) => (cada ? `Total ${total}, a ${cada} cada uno` : `Total ${total}`),
  llega: (comen, personas) => (comen < personas ? `Con esto ${comen === 1 ? 'come una persona' : `comen ${comen}`} de ${personas}. ` : comen > personas * 1.6 ? 'Va a sobrar comida. ' : 'Con esto comen todos. '),
  total: (total, cada) => (cada ? `${total} en total, ${cada} por persona` : `${total} en total`),
  cerrado: 'Ese día no abrimos. Elige otro.',
  tarde: 'Hoy ya no quedan horas. Elige otro día.',
  pasada: 'La hora que tenías ya ha pasado. Mira si te va bien esta.',
  hecho: 'Se abre tu correo con todo escrito. Falta que lo envíes tú.',
  ...TEXTOS,
};
const RECUERDO = `${document.title}: mesa`;

let pedido = new Map();          // número de plato → cuántos, en el orden en que se pidieron
let somos = PERSONAS;
let giro = 0;
const sin = new Set();
try {
  const antes = JSON.parse(localStorage.getItem(RECUERDO)) ?? {};
  pedido = new Map((antes.pedido ?? []).filter(([i, n]) => PLATOS[i] && n > 0));
  if (PERSONAS && antes.somos > 0) somos = antes.somos;
  (antes.sin ?? []).filter((cosa) => LLEVAN.includes(cosa)).forEach((cosa) => sin.add(cosa));      // una alergia no se olvida al recargar
} catch { /* nada guardado: mesa vacía */ }

// La carta ------------------------------------------------------------------
let numero = 0;
const POCAS = PLATOS.length <= 6;       // con pocas cosas caben dibujadas desde el principio, y más grandes en la mesa
document.body.classList.toggle('pocas', POCAS);
// La última palabra y el precio van juntos: un precio solo al principio de una línea parece de otro plato.
const rotulo = (p) => { const palabras = p.nombre.split(' '); const fin = palabras.pop(); return `${(POCAS && p.dibujo && dibujo(p.dibujo)) || ''}${palabras.join(' ')} <span class="fin">${fin}<span class="precio">${dinero(p.precio)}</span></span>`; };
$('carta').innerHTML = CARTA.map((grupo) => `<section><h2>${grupo.nombre}</h2> ${grupo.platos.map((p) => `<button type="button" class="pide" data-i="${numero++}">${rotulo(p)}</button>`).join(' ')}</section>`).join('');
const botones = [...$('carta').querySelectorAll('.pide')];
$('sin').hidden = !LLEVAN.length;
$('sin').insertAdjacentHTML('beforeend', LLEVAN.map((cosa) => `<label><input type="checkbox" value="${cosa}" ${sin.has(cosa) ? 'checked' : ''}>${cosa}</label>`).join(''));

const choca = (p) => (p.lleva ?? []).some((cosa) => sin.has(cosa));
const contar = (p) => `${p.nombre}. ${p.dice ?? ''}${p.lleva?.length ? ` ${DECIR.lleva(juntar.format(p.lleva))}` : ''}`;

// La mesa -------------------------------------------------------------------
const disco = $('disco');
const enCss = (nombre) => parseFloat(getComputedStyle($('mesa')).getPropertyValue(nombre)) || 0;
function paso() {
  const ancho = enCss('--plato-px') || disco.querySelector('.plato')?.offsetWidth || enCss('--plato') * parseFloat(getComputedStyle(document.documentElement).fontSize);
  const radio = disco.offsetWidth / 2 - ancho / 2 - 22;
  const justo = ((ancho + 26) / radio) * (180 / Math.PI);
  return enCss('--entera') ? 360 / Math.max(pedido.size, 6) : Math.min(justo, 360 / Math.max(1, pedido.size));
}
function girar(a, seguido = false) {
  giro = a;
  disco.classList.toggle('en-mano', seguido);
  disco.style.setProperty('--giro', `${a}deg`);
}
function ponerDelante(i) {
  const lugar = [...pedido.keys()].indexOf(i);
  if (lugar < 0 || enCss('--entera')) return;
  // Hasta tres se ven todos; con más, el recién puesto queda a la vista con los dos de antes.
  const centro = pedido.size <= 3 ? (pedido.size - 1) / 2 : Math.min(Math.max(lugar, 1), pedido.size - 2);
  girar(enCss('--frente') - centro * paso());
}
function colocar(nuevo) {
  const cada = paso();
  const habia = new Map([...disco.children].map((n) => [Number(n.dataset.i), n]));
  let lugar = 0;
  for (const [i, n] of pedido) {
    const p = PLATOS[i];
    let plato = habia.get(i);
    if (!plato) {
      plato = document.createElement('button');
      plato.type = 'button';
      plato.className = 'plato';
      plato.dataset.i = i;
      plato.setAttribute('aria-label', DECIR.quitar(p.nombre));
      plato.innerHTML = `${(p.dibujo && dibujo(p.dibujo)) || `<i>${p.nombre.trim().slice(0, 1)}</i>`}<span>${p.nombre}</span><b></b>`;
      disco.append(plato);
    }
    habia.delete(i);
    plato.style.setProperty('--a', `${lugar * cada}deg`);
    plato.querySelector('b').textContent = n > 1 ? n : '';
    if (i === nuevo && !calma) plato.animate([{ scale: 1.5, opacity: 0 }, { scale: 0.94, opacity: 1, offset: 0.6 }, { scale: 1 }], { duration: 420, easing: 'ease-out' });
    lugar += 1;
  }
  habia.forEach((plato) => plato.remove());
}

function pintar(nuevo) {
  const hay = pedido.size > 0;
  $('mesa').classList.toggle('servida', hay);
  colocar(nuevo);
  botones.forEach((b, i) => {
    const n = pedido.get(i) ?? 0;
    b.classList.toggle('pedido', n > 0);
    b.dataset.n = n > 1 ? n : '';
    b.disabled = choca(PLATOS[i]);
  });
  let [total, comen] = [0, 0];
  for (const [i, n] of pedido) {
    total += (PLATOS[i].precio || 0) * n;
    comen += (PLATOS[i].cunde ?? 0) * n;
  }
  const cada = total && somos > 1 ? dinero(Math.ceil((total / somos) * 10) / 10) : '';
  $('suma').textContent = hay ? DECIR.suma(dinero(total), cada) : '';
  $('somos').hidden = !PERSONAS;
  $('personas').textContent = PERSONAS ? DECIR.somos(somos) : '';
  $('menos').disabled = somos <= 1;
  $('mas').disabled = somos >= 30;
  $('hecho').textContent = '';
  $('sillas').innerHTML = PERSONAS ? Array.from({ length: Math.min(somos, 12) }, (_, k, de = Math.min(somos, 12)) => `<i style="--k:${k - (de - 1) / 2};--de:${de}"></i>`).join('') : '';
  if (!hay) $('dice').textContent = DECIR.vacia;
  $('ver').hidden = $('cobro').hidden = !hay;
  $('vacia').hidden = hay;
  $('lineas').innerHTML = [...pedido].map(([i, n]) => `<li><span class="cuantos">${n}</span><span>${PLATOS[i].nombre}</span><span>${dinero(PLATOS[i].precio * n)}</span><span class="tocar"><button type="button" data-i="${i}" data-suma="-1" aria-label="${DECIR.quitar(PLATOS[i].nombre)}">−</button><button type="button" data-i="${i}" data-suma="1" aria-label="Uno más: ${PLATOS[i].nombre}">+</button></span></li>`).join('');
  const come = PERSONAS && PLATOS.some((p) => p.cunde) && comen ? DECIR.llega(Math.max(1, Math.floor(comen)), somos) : '';
  $('total').textContent = total ? `${come}${DECIR.total(dinero(total), cada)}.` : come;
  $('comanda').innerHTML = [...pedido].map(([i, n]) => `<li><b>${n}</b> ${PLATOS[i].nombre}</li>`).join('');
  try { localStorage.setItem(RECUERDO, JSON.stringify({ pedido: [...pedido], somos, sin: [...sin] })); } catch { /* sin almacenamiento, la mesa dura lo que la pestaña */ }
}

function pedir(i, cuantos) {
  const n = (pedido.get(i) ?? 0) + cuantos;
  const estrena = !pedido.has(i);
  if (n > 0) pedido.set(i, n); else pedido.delete(i);
  pintar(estrena ? i : undefined);
  if (n > 0) ponerDelante(i);
  if (pedido.size) $('dice').textContent = n > 0 ? contar(PLATOS[i]) : DECIR.retirado(PLATOS[i].nombre);
  $('aviso').textContent = n > 0 ? DECIR.puesto(PLATOS[i].nombre, n) : DECIR.retirado(PLATOS[i].nombre);
}

$('carta').addEventListener('click', (e) => { const b = e.target.closest('.pide'); if (b) pedir(Number(b.dataset.i), 1); });
for (const gesto of ['pointerover', 'focusin']) {
  $('carta').addEventListener(gesto, (e) => { const b = e.target.closest('.pide'); if (b && e.pointerType !== 'touch') $('dice').textContent = contar(PLATOS[b.dataset.i]); });
}
$('sin').addEventListener('change', (e) => {
  if (e.target.checked) sin.add(e.target.value); else sin.delete(e.target.value);
  const fuera = [...pedido.keys()].filter((i) => choca(PLATOS[i]));
  fuera.forEach((i) => pedido.delete(i));
  pintar();
  if (fuera.length) $('dice').textContent = $('aviso').textContent = DECIR.noPuede(juntar.format(fuera.map((i) => PLATOS[i].nombre)));
});
$('mas').addEventListener('click', () => { somos += 1; pintar(); });
$('menos').addEventListener('click', () => { somos = Math.max(1, somos - 1); pintar(); });

// Girarla con la mano: manda el ángulo del dedo alrededor del centro. Un toque sin arrastrar quita el plato.
let mano = null;
const angulo = (e) => {
  const caja = disco.getBoundingClientRect();
  return Math.atan2(e.clientY - caja.top - caja.height / 2, e.clientX - caja.left - caja.width / 2) * (180 / Math.PI);
};
disco.addEventListener('pointerdown', (e) => { mano = { desde: angulo(e), giro, x: e.clientX, y: e.clientY, arrastra: false }; });
addEventListener('pointermove', (e) => {
  if (!mano) return;
  if (!mano.arrastra && Math.hypot(e.clientX - mano.x, e.clientY - mano.y) < 7) return;
  mano.arrastra = true;
  girar(mano.giro + ((angulo(e) - mano.desde + 540) % 360) - 180, true);
});
for (const fin of ['pointerup', 'pointercancel']) addEventListener(fin, () => { if (mano) setTimeout(() => { mano = null; }); });
disco.addEventListener('click', (e) => {
  const plato = e.target.closest('.plato');
  if (!plato || mano?.arrastra) return;
  const i = Number(plato.dataset.i);
  pedir(i, -1);
  if (!pedido.has(i)) (disco.querySelector('.plato') ?? botones[i]).focus({ preventScroll: true });
});
disco.addEventListener('focusin', (e) => { if (e.target.matches('.plato:focus-visible')) ponerDelante(Number(e.target.dataset.i)); });

// La cuenta -----------------------------------------------------------------
$('lineas').addEventListener('click', (e) => {
  const { i, suma } = e.target.dataset;
  if (!suma) return;
  pedir(Number(i), Number(suma));
  ($('lineas').querySelector(`[data-i="${i}"][data-suma="${suma}"]`) ?? $('lineas').querySelector('button') ?? $('vacia')).focus();
});
$('ensenar').addEventListener('click', () => { $('barra').showModal(); $('barra').scrollTop = 0; });
$('cerrar').addEventListener('click', () => $('barra').close());

const enFecha = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const manana = new Date();
do manana.setDate(manana.getDate() + 1); while (!abre(manana.getDay()));
// Sin horas no hay cita: no se pregunta cuándo.
for (const id of HORAS.length ? [] : ['dia', 'hora']) {
  $(id).disabled = $(id).hidden = true;
  $('reserva').querySelector(`label[for="${id}"]`).hidden = true;
}
$('dia').min = enFecha(new Date());
$('dia').value = enFecha(manana);
const enMinutos = (h) => { const [a, b] = `${h}`.match(/\d+/g) || [24]; return a * 60 + +(b || 0) + (/p\.?\s*m/i.test(h) && a < 12 ? 720 : 0); };      // «9:00» es antes que «14:30», y «3 pm» después
function ponerHoras() {
  const ahora = new Date();
  const quedan = HORAS.filter((h) => $('dia').value !== enFecha(ahora) || enMinutos(h) > ahora.getHours() * 60 + ahora.getMinutes());
  const antes = $('hora').value;
  $('hora').innerHTML = quedan.map((h) => `<option ${h === antes ? 'selected' : ''}>${h}</option>`).join('') || `<option value="">${DECIR.tarde}</option>`;
  const cierra = $('dia').value && !abre(new Date(`${$('dia').value}T12:00`).getDay());
  $('dia').setCustomValidity(cierra ? DECIR.cerrado : quedan.length ? '' : DECIR.tarde);
}
$('dia').addEventListener('input', ponerHoras);
document.addEventListener('visibilitychange', ponerHoras);           // con la pestaña abierta, las horas también pasan
$('reserva').addEventListener('input', () => { $('hecho').textContent = ''; });
$('reserva').querySelector('[type="submit"]')?.addEventListener('click', (e) => {
  const antes = $('hora').value;
  ponerHoras();
  if (!$('hora').value || $('hora').value === antes) return;        // sin horas, lo dice el propio día al enviar
  e.preventDefault();
  $('hecho').textContent = DECIR.pasada;
  $('hora').focus();
});
ponerHoras();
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
$('reserva').querySelector('[type="submit"]').insertAdjacentHTML('beforebegin', preguntas());
$('reserva').addEventListener('submit', (e) => {
  e.preventDefault();
  const d = new FormData(e.target);
  const total = [...pedido].reduce((s, [i, n]) => s + (PLATOS[i].precio || 0) * n, 0);
  const dia = HORAS.length ? new Date(`${d.get('dia')}T12:00`).toLocaleDateString('es', { weekday: 'long', day: 'numeric', month: 'long' }) : '';
  const texto = escrito(DECIR.mensaje, d.get('nombre').trim(), dia, d.get('hora') ?? '', PERSONAS ? somos : 0, [...pedido].map(([i, n]) => `- ${n} × ${PLATOS[i].nombre}`).join('\n'), dinero(total));
  location.href = `mailto:${CORREO}?subject=${encodeURIComponent(DECIR.asunto)}&body=${encodeURIComponent(texto + contestado())}`;
  $('hecho').textContent = DECIR.hecho;
});

pintar();
if (pedido.size) ponerDelante([...pedido.keys()].at(-1));
addEventListener('resize', () => { colocar(); if (pedido.size) ponerDelante([...pedido.keys()].at(-1)); });
