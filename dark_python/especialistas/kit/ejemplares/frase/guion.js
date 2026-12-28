const $ = (id) => document.getElementById(id);

const eleccion = { ...EMPIEZA };
const elegido = (k) => HUECOS[k].find((o) => o.id === eleccion[k]);

// Frase ------------------------------------------------------------------------------
const hueco = (k, etiqueta) => `<select id="h-${k}" name="${k}" aria-label="${etiqueta}"></select>`;
$('frase').innerHTML = FRASE(hueco);
const claves = [...$('frase').querySelectorAll('select')].map((s) => s.name);      // la primera manda: las demás pueden no valer para ella
for (const k of claves) if (!HUECOS[k]) throw new Error(`FRASE pide el hueco «${k}» y en HUECOS no está`);
if (claves.length > 5) console.error(`La frase lleva ${claves.length} huecos y deja de leerse: quédate con los tres o cuatro que deciden la respuesta`);
for (const s of $('frase').querySelectorAll('select')) {             // el punto o la coma no se quedan solos al principio de una línea
  const sigue = s.nextSibling;
  const signo = sigue?.nodeType === 3 && sigue.data.match(/^[.,;:!?)»…]+/)?.[0];
  if (!signo) continue;
  sigue.data = sigue.data.slice(signo.length);
  const junto = document.createElement('span');
  junto.style.whiteSpace = 'nowrap';
  s.replaceWith(junto);
  junto.append(s, signo);
}
const frase = () => { const d = $('frase').cloneNode(true); d.querySelectorAll('select').forEach((s) => s.replaceWith(elegido(s.name).texto)); return `${d.textContent.trim().replace(/[.…]?$/, '')}.`; };

function rellenar() {
  for (const k of claves) {
    const posibles = HUECOS[k].filter((o) => !o.salvo?.includes(eleccion[claves[0]]));
    if (!posibles.some((o) => o.id === eleccion[k])) eleccion[k] = '';   // lo elige la persona: cambiarle el síntoma sería inventárselo
    const vacio = eleccion[k] ? '' : `<option value="" selected disabled>${TEXTOS.falta.hueco}</option>`;
    $(`h-${k}`).innerHTML = vacio + posibles.map((o) => `<option value="${o.id}" ${o.id === eleccion[k] ? 'selected' : ''}>${o.texto}</option>`).join('');
  }
  encajar();
}

// Una respuesta larga no se corta: el hueco puede ocupar todo el ancho y, si aun así no cabe, encoge la frase entera.
const regla = document.createElement('canvas').getContext('2d');
function encajar() {
  const f = $('frase');
  f.style.fontSize = f.style.minWidth = '';
  const fuera = getComputedStyle(f.parentElement);
  const sitio = f.parentElement.clientWidth - parseFloat(fuera.paddingLeft) - parseFloat(fuera.paddingRight);
  const letra = getComputedStyle($(`h-${claves[0]}`));
  regla.font = `${letra.fontWeight} ${letra.fontSize} ${letra.fontFamily}`;
  const ancho = Math.max(...claves.map((k) => regla.measureText($(`h-${k}`).selectedOptions[0]?.text ?? '').width)) + 2 * parseFloat(letra.paddingLeft) + 4;
  if (ancho > f.clientWidth) f.style.minWidth = `${Math.min(ancho, sitio)}px`;
  if (ancho > sitio) f.style.fontSize = `${(parseFloat(letra.fontSize) * sitio * 0.99) / ancho}px`;
}
addEventListener('resize', encajar);
document.fonts?.ready.then(encajar);

function asomar() { $('paciente').innerHTML = personaje(eleccion).replace(/^<svg/, '<svg class="cabeza" x="135" y="0" width="330" height="330"'); }
if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
  addEventListener('pointermove', (e) => {
    const caja = $('paciente').getBoundingClientRect();
    const dx = e.clientX - caja.left - caja.width / 2;
    const dy = e.clientY - caja.top - caja.height / 2;
    const largo = Math.hypot(dx, dy) || 1;
    const k = Math.min(9, largo / 24);
    for (const p of document.querySelectorAll('.pupila')) p.setAttribute('transform', `translate(${(dx / largo) * k} ${(dy / largo) * k})`);
  }, { passive: true });
}

function proximosHuecos(cuantos, salto) {
  const salida = [];
  const d = new Date();
  d.setMinutes(d.getMinutes() < 30 ? 30 : 60, 0, 0);
  d.setHours(d.getHours() + 1);
  for (let i = 0; salida.length < cuantos && i < 600; i += 1) {
    const dia = d.getDay();
    const h = d.getHours();
    const fiesta = FIESTAS.includes(`${d.getDate()}/${d.getMonth() + 1}`);
    const abierto = !fiesta && abre(dia, h);
    if (abierto) { salida.push(new Date(d)); d.setMinutes(d.getMinutes() + salto); } else d.setMinutes(d.getMinutes() + 30);
  }
  return salida;
}
const hora = (d) => `${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`;
function decirDia(d) {
  const cero = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate());
  const dias = Math.round((cero(d) - cero(new Date())) / 864e5);
  const dia = dias === 0 ? 'hoy' : dias === 1 ? 'mañana' : `el ${d.toLocaleDateString('es', { weekday: 'long' })}`;
  return `${dia} a las ${hora(d)}`;
}
// En el correo va la fecha entera: «mañana» deja de ser verdad cuando se lee otro día.
const fechaEntera = (d) => `el ${d.toLocaleDateString('es', { weekday: 'long', day: 'numeric', month: 'long' })} a las ${hora(d)}`;

let primera = null;
const cita = { mote: '', hora: '' };           // lo ya escrito sobrevive a cualquier cambio de la frase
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

function responder() {
  if (claves.some((k) => !eleccion[k])) {
    document.documentElement.dataset.nivel = 'falta';
    $('veredicto').textContent = TEXTOS.falta.titulo;
    $('motivo').textContent = TEXTOS.falta.motivo;
    $('mientras').textContent = '';
    $('accion').innerHTML = '';
    return;
  }
  const [nivel, motivo] = valorar(eleccion, claves.reduce((s, k) => s + (elegido(k).peso || 0), 0));
  document.documentElement.dataset.nivel = nivel;
  const huecos = nivel === 'ya' ? [] : proximosHuecos(3, nivel === 'pronto' ? 90 : 60 * 26);
  [primera] = huecos;
  $('veredicto').textContent = TITULOS[nivel](huecos);
  $('motivo').textContent = motivo;
  $('mientras').textContent = claves.map((k) => elegido(k).mientras).filter(Boolean).join(' ');
  $('accion').innerHTML = nivel === 'ya'
    ? `<p class="rotulo">${TEXTOS.ya}</p>${TELEFONO ? `<a class="hacer" href="tel:${TELEFONO.replace(/[^+\d]/g, '')}">${TEXTOS.llamar(TELEFONO)}</a> ` : ''}${TEXTOS.avisar ? `<a class="hacer" href="mailto:${CORREO}?subject=${encodeURIComponent(TEXTOS.avisar)}&body=${encodeURIComponent(TEXTOS.aviso(frase()))}">${TEXTOS.avisar}</a>` : ''}`
    : `<form id="cita"><fieldset class="huecos"><legend>${TEXTOS.huecos}</legend><div>${huecos.map((h, i) => `<label><input type="radio" name="hora" value="${fechaEntera(h)}" ${(huecos.some((x) => fechaEntera(x) === cita.hora) ? fechaEntera(h) === cita.hora : !i) ? 'checked' : ''}>${decirDia(h)}</label>`).join('')}</div></fieldset>
       <label class="rotulo" for="mote" style="display:block;padding-top:.9rem">${TEXTOS.nombre}</label><input id="mote" name="mote" type="text" autocomplete="off" required pattern=".*\\S.*" title="Escribe su nombre">${preguntas()}
       <p style="padding-top:.9rem"><button class="hacer" type="submit">${TEXTOS.pedir}</button></p><p id="aviso" role="status"></p></form>`;
  if ($('mote')) $('mote').value = cita.mote;
}

$('relato').addEventListener('change', (e) => {
  eleccion[e.target.name] = e.target.value;
  if (e.target.name === claves[0]) rellenar();
  asomar();
  responder();
});
$('accion').addEventListener('input', (e) => { cita[e.target.name] = e.target.value; });
document.addEventListener('visibilitychange', () => {                    // al volver, solo se repinta si la primera hora ya pasó
  if (!document.hidden && primera && primera - Date.now() < 36e5 / 2) responder();
});
$('relato').addEventListener('submit', (e) => e.preventDefault());
$('accion').addEventListener('submit', (e) => {
  e.preventDefault();
  const datos = new FormData(e.target);
  const mote = datos.get('mote').trim();
  location.href = `mailto:${CORREO}?subject=${encodeURIComponent(TEXTOS.asunto(mote))}&body=${encodeURIComponent(TEXTOS.mensaje(mote, frase(), datos.get('hora')) + contestado())}`;
  $('aviso').textContent = TEXTOS.hecho;
});

rellenar();
asomar();
responder();
