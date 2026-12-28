const $ = (id) => document.getElementById(id);
const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;

const dinero = (n) => (n > 0 ? n.toLocaleString('es', { style: 'currency', currency: 'EUR', maximumFractionDigits: n % 1 ? 2 : 0 }) : '');      // lo que no lleva precio no dice nada

const CLAVE = `${document.title} elegidos`;
let elegidos = new Set();
try { elegidos = new Set(JSON.parse(localStorage.getItem(CLAVE) || '[]').filter((c) => /^\d-\d+$/.test(c) && DIAS[c[0]]?.pases[c.slice(2)])); } catch { /* se empieza sin nada elegido */ }
let noche = 0;
let cuantas = 1;

const HORAS = Math.ceil(Math.max(...DIAS.flatMap((n) => n.pases.map((p) => p[2] + p[3]))) / 60);
document.documentElement.style.setProperty('--horas', HORAS);
const hora = (t) => `${(EMPIEZA + Math.floor(t / 60)) % 24}:${String(t % 60).padStart(2, '0')}`;
const aLas = (t) => `${hora(t).startsWith('1:') ? 'a la' : 'a las'} ${hora(t)}`;
// La hora ya llega con su «a las»: «de a las 15:00 a a las 20:00» se queda en «de las 15:00 a las 20:00».
const seguido = (t) => t.replace(/\b(de|desde|hasta) a (las?) (?=\d)/gi, '$1 $2 ').replace(/\ba a (las?) (?=\d)/gi, 'a $1 ');
const clave = (i, n = noche) => `${n}-${i}`;
const pases = (n = noche) => DIAS[n].pases.map(([nombre, escenario, t, d], i) => ({ i, nombre, escenario, t, d, fin: t + d, mio: elegidos.has(clave(i, n)) }));

// Cartel: los elegidos van arriba y casi solos en su línea; el resto se aprieta debajo -----------------
function repartir(lista, porLinea) {
  const n = Math.ceil(lista.length / porLinea);
  return Array.from({ length: n }, (_, k) => lista.slice(Math.round((k * lista.length) / n), Math.round(((k + 1) * lista.length) / n)));
}
const lapiz = document.createElement('canvas').getContext('2d');
function pintarCartel() {
  const caja = $('cartel');
  const [ancho, alto] = [caja.clientWidth, caja.clientHeight];
  const todos = pases();
  const mios = todos.filter((p) => p.mio).sort((a, b) => a.t - b.t);
  const resto = todos.filter((p) => !p.mio).sort((a, b) => b.fin - a.fin);
  lapiz.font = '800 100px "Big Shoulders"';
  const largo = (l) => l.reduce((s, p) => s + lapiz.measureText(p.nombre).width + (p.mio ? 16 : 0), 0) + (l.length - 1) * 24;
  // Cuánto ocupa de verdad cada línea: hay letras el doble de altas que otras, y una «g» o una tilde no pueden tocar la línea de al lado.
  const talla = (l) => {
    const c = lapiz.measureText(l.map((p) => p.nombre).join(' '));
    const [sube, baja, centro] = [c.actualBoundingBoxAscent / 100 + 0.03, c.actualBoundingBoxDescent / 100 + 0.03, (c.fontBoundingBoxAscent - c.fontBoundingBoxDescent) / 100];
    const alta = Math.max(2 * sube - centro, 2 * baja + centro);
    const [arriba, abajo] = l.some((p) => p.mio) ? [0, -0.07] : [(alta + centro) / 2 - sube, (alta - centro) / 2 - baja];      // lo elegido lleva fondo: no se recorta
    return { alta, arriba, abajo, ocupa: alta - arriba - abajo + (l.some((p) => p.mio) ? 0.04 : 0) };
  };
  // Se prueban varios repartos y se queda el que mejor llena la caja sin desbordarla.
  let mejor = null;
  for (let a = 1; a <= 4; a += 1) {
    for (let b = mios.length ? a + 1 : 2; b <= 8; b += 1) {
      const arriba = repartir(mios, a);
      const lineas = [...arriba, ...repartir(resto, b)];
      const cuerpos = lineas.map((l) => (100 * ancho) / largo(l));
      const tallas = lineas.map(talla);
      const suma = cuerpos.reduce((s, c, i) => s + c * tallas[i].ocupa, 0);
      const k = Math.min(1, alto / suma);
      const ilegible = Math.min(...cuerpos) * k < 19 ? 1 : 0;
      const hueco = ilegible + (k < 1 ? (1 - k) * 1.4 : 1 - suma / alto);
      if (!mejor || hueco < mejor.hueco) mejor = { hueco, lineas, tallas, cuerpos: cuerpos.map((c) => c * k * 0.995) };
    }
  }
  caja.innerHTML = mejor.lineas.map((l, i) => `<div class="linea" style="font-size:${((100 * mejor.cuerpos[i]) / ancho).toFixed(3)}cqi;--alta:${mejor.tallas[i].alta.toFixed(3)};--arriba:${(-mejor.tallas[i].arriba).toFixed(3)}em;--abajo:${(-mejor.tallas[i].abajo).toFixed(3)}em">${l.map((p) => `<span class="${p.mio ? 'mia' : ''}" style="view-transition-name:p${p.i}">${p.nombre}</span>`).join('')}</div>`).join('');
}

// Horario ------------------------------------------------------------------------------------------------
const minutos = (n) => (n === 1 ? 'un minuto' : `${n} minutos`);
function choques(lista) {
  const mios = lista.filter((p) => p.mio).sort((a, b) => a.t - b.t);
  const salida = [];
  mios.forEach((a, k) => mios.slice(k + 1).forEach((b) => {
    const pisa = a.fin - b.t;
    if (pisa > 0) salida.push({ a, b, pierdes: Math.min(pisa, b.d), texto: TEXTOS.sePisan(a.nombre, b.nombre, minutos(Math.min(pisa, b.d))) });
    else if (a.escenario !== b.escenario && -pisa < ANDAR) salida.push({ a, b, pierdes: ANDAR + pisa, texto: TEXTOS.tarde(a.nombre, b.nombre, minutos(ANDAR + pisa)) });
  }));
  return salida.sort((x, y) => y.pierdes - x.pierdes);
}
function pintarHorario() {
  const lista = pases();
  const malos = choques(lista);
  const pisa = new Set(malos.flatMap((c) => [c.a.i, c.b.i]));
  const x = $('tira').scrollLeft;
  $('tira').innerHTML = `<div class="lienzo"><div class="horas" aria-hidden="true">${Array.from({ length: HORAS }, (_, h) => `<span style="--t:${h * 60}">${hora(h * 60)}</span>`).join('')}</div>
    ${ESCENARIOS.map((e, k) => `<div class="escenario" role="group" aria-label="${e}"><b>${e}</b>${lista.filter((p) => p.escenario === k).map((p) => `<button type="button" class="pase ${pisa.has(p.i) ? 'pisa' : ''}" data-i="${p.i}" aria-pressed="${p.mio}" style="--t:${p.t};--d:${p.d}"><strong>${p.nombre}</strong>${hora(p.t)} a ${hora(p.fin)}</button>`).join('')}</div>`).join('')}</div>`;
  $('tira').scrollLeft = x;
  const mios = lista.filter((p) => p.mio);
  const frases = malos.slice(0, 3).map((c) => c.texto);
  if (malos.length > 3) frases.push(TEXTOS.masChoques(malos.length - 3));
  if (mios.length && !malos.length) frases.push(seguido(TEXTOS.bien(DIAS[noche].dia, aLas(Math.min(...mios.map((p) => p.t))), aLas(Math.max(...mios.map((p) => p.fin))))));
  $('aviso').innerHTML = frases.map((f) => `<p>${f}</p>`).join('');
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
$('comprar').parentElement.insertAdjacentHTML('beforebegin', preguntas());
$('entrada').addEventListener('input', () => pintarEntrada());

// Un festival cobra el día y da igual cuánto se vea; una sala, una clase o una pista se pagan una a una. Lo dice el propio precio: «Una noche, 38 €» o «Una clase, 12 €».
const POR_DIA = /\b(?:d[ií]as?|noches?|tardes?|ma[ñn]anas?|jornadas?|abonos?|bonos?|fin(?:es)? de semana)\b/i.test(precio(1));
const importe = (n) => (n <= TARIFA.length ? TARIFA[n - 1] : TARIFA.at(-1) + (n - TARIFA.length) * (TARIFA.at(-1) - (TARIFA.at(-2) ?? 0)));      // de ahí en adelante, cada una cuesta lo que costó la última
function cuesta(n) {
  if (n <= TARIFA.length) return precio(n);
  return TARIFA.length > 1 ? precio(TARIFA.length).replace(/^\S+/, n).replace(dinero(TARIFA.at(-1)), dinero(importe(n))) : `${n} por ${dinero(importe(n))}`;
}
const elegidas = () => DIAS.flatMap((d, k) => pases(k).filter((p) => p.mio).sort((a, b) => a.t - b.t).map((p) => `- ${fecha(d)}, de ${hora(p.t)} a ${hora(p.fin)}: ${p.nombre}${p.nombre === ESCENARIOS[p.escenario] ? '' : ` (${ESCENARIOS[p.escenario]})`}`));

function pintarEntrada() {
  const dias = DIAS.filter((_, n) => [...elegidos].some((c) => c.startsWith(`${n}-`)));
  const lista = POR_DIA && TARIFA.length ? [] : elegidas();
  const detalle = lista.length ? `\n\n${lista.join('\n')}${TARIFA.length ? `\n\n${cuesta(lista.length)}` : ''}` : '';
  const cual = new Intl.ListFormat('es').format(dias.map((d) => d.dia.toLowerCase()));
  $('precio').textContent = TARIFA.length ? cuesta(POR_DIA ? dias.length : lista.length) : cual ? cual[0].toUpperCase() + cual.slice(1) : TITULO;
  $('cuantas').textContent = TEXTOS.cuantas(cuantas);
  $('menos').disabled = cuantas <= 1;
  $('mas').disabled = cuantas >= 20;
  $('comprar').href = `mailto:${CORREO}?subject=${encodeURIComponent(TEXTOS.asunto)}&body=${encodeURIComponent(TEXTOS.mensaje(cual, cuantas) + detalle + contestado())}`;
  $('comprar').textContent = dias.length ? TEXTOS.pedirPara(cual) : TEXTOS.pedir;
}
function pintarPapel() {
  const noches = DIAS.map((n, k) => ({ ...n, lista: pases(k).filter((p) => p.mio).sort((a, b) => a.t - b.t) })).filter((n) => n.lista.length);
  $('papel').innerHTML = `<h2>${TITULO}</h2>${noches.map((n) => `<h3>${fecha(n)}</h3><ul>${n.lista.map((p) => `<li>${hora(p.t)} a ${hora(p.fin)} <b>${p.nombre}</b>, ${ESCENARIOS[p.escenario]}</li>`).join('')}</ul>`).join('') || `<p>${DIAS.map(fecha).join(', ')}</p>`}`;
}
function pintar() {
  for (const b of $('noches').children) b.setAttribute('aria-pressed', Number(b.dataset.n) === noche);
  pintarCartel();
  pintarHorario();
  pintarEntrada();
  pintarPapel();
}
// Los nombres vuelan a su sitio nuevo: el navegador empareja cada uno por su view-transition-name.
function cambiar(f) {
  const foco = document.activeElement?.dataset?.i;
  const hacer = () => { f(); pintar(); if (foco !== undefined) document.querySelector(`.pase[data-i="${foco}"]`)?.focus({ preventScroll: true }); };
  if (document.startViewTransition && !quieto) document.startViewTransition(hacer); else hacer();
}

$('noches').innerHTML = DIAS.map((n, i) => `<button type="button" data-n="${i}">${fecha(n)}</button>`).join('');
$('noches').addEventListener('click', (e) => { if (e.target.dataset.n) cambiar(() => { noche = Number(e.target.dataset.n); }); });
$('tira').addEventListener('click', (e) => {
  const b = e.target.closest('.pase');
  if (!b) return;
  cambiar(() => {
    const c = clave(b.dataset.i);
    if (elegidos.has(c)) elegidos.delete(c); else elegidos.add(c);
    try { localStorage.setItem(CLAVE, JSON.stringify([...elegidos])); } catch { /* sin almacenamiento */ }
  });
});
$('menos').addEventListener('click', () => { cuantas -= 1; pintarEntrada(); });
$('mas').addEventListener('click', () => { cuantas += 1; pintarEntrada(); });
$('imprimir').addEventListener('click', () => print());
addEventListener('resize', pintarCartel);
pintar();
document.fonts.load('800 100px "Big Shoulders"').then(pintarCartel);
