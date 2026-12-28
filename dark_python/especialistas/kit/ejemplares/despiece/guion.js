// Cada pieza reúne su dibujo, hacia dónde sale al desmontar y el servicio que representa.
// El menú de la página no existe aparte: es este objeto dibujado.
const dinero = (n) => (n > 0 ? n.toLocaleString('es', { style: 'currency', currency: 'EUR', maximumFractionDigits: n % 1 ? 2 : 0 }) : '');      // lo que no lleva precio no dice nada
// Un texto de TEXTOS con sus datos. Si no hay importe se va la frase que lo decía, y no queda «Total: » a medias.
const escrito = (texto, ...datos) => texto(...datos.map((d) => (d === '' ? '§' : d)))
  .replace(/(^|[.\n]\s*)[^.\n§]*\b(?:total|suma|importe|precio|cuesta|sale)\b[^.\n§]*§[^.\n]*\.?/gi, '$1')
  .replace(/§ y /g, '').replace(/\s*[:,]\s*§/g, '').replace(/[^.\n§]*§[^.\n]*\.?/g, '').trim();
const tiempo = (min) => (!min ? '' : min < 60 ? `${min} min` : `${Math.floor(min / 60)} h${min % 60 ? ` ${min % 60} min` : ''}`);

const $ = (id) => document.getElementById(id);
const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;
const porId = (id) => PIEZAS.find((p) => p.id === id);

// Las piezas que solo nombran un dibujo se reparten solas: recogidas, pequeñas y apretadas en el centro, sin pisarse; abiertas, una o dos filas.
const sueltas = PIEZAS.filter((p) => !p.sale);
sueltas.forEach((p, i) => {
  const filas = sueltas.length > 5 ? 2 : 1;
  const porFila = Math.ceil(sueltas.length / filas);
  const fila = Math.floor(i / porFila);
  const paso = 1200 / (fila ? sueltas.length - porFila : porFila);
  const lado = Math.min(paso * 0.72, 700 / filas - 96, 360);
  const [x, y] = [paso * ((i % porFila) + 0.5), (700 / filas) * (fila + 0.5) - 20];
  const celda = lado * 0.6;
  const enFila = fila ? sueltas.length - porFila : porFila;
  const [x0, y0] = [600 + ((i % porFila) - (enFila - 1) / 2) * celda, 340 + (fila - (filas - 1) / 2) * celda];
  p.recogida = [x0, y0];
  p.sale = [x - x0, y - y0];
  p.rotulo = [x, y + lado / 2 + 36, 'middle'];
  p.dibujo = `<rect class="zona" x="${x0 - lado / 2 - 14}" y="${y0 - lado / 2 - 8}" width="${lado + 28}" height="${lado + 62}"/>${dibujo(p.dibujo).replace('<svg', `<svg x="${x0 - lado / 2}" y="${y0 - lado / 2}" width="${lado}" height="${lado}"`).replace('class="dibujo"', 'class="suelta"')}`;
});

// Dibujo ---------------------------------------------------------------------
const bici = $('bici');
bici.innerHTML = PIEZAS.map((p) => `
  <g class="pieza" id="${p.id}" tabindex="0" role="button" aria-pressed="false" aria-label="${p.nombre}">
    ${p.dibujo}
    <text x="${p.rotulo[0] - p.sale[0]}" y="${p.rotulo[1] - p.sale[1]}" text-anchor="${p.rotulo[2]}" aria-hidden="true">${p.nombre}</text>
  </g>`).join('');
$('lista').innerHTML = PIEZAS.map((p) => `<button type="button" data-id="${p.id}" aria-pressed="false">${p.nombre}</button>`).join('');

const tirador = $('tirador');
const grupos = PIEZAS.map((p) => ({ p, g: $(p.id), texto: $(p.id).querySelector('text') }));

function separar(t) {
  for (const { p, g, texto } of grupos) {
    const [x, y] = p.recogida || [0, 0];
    const talla = p.recogida ? 0.56 + 0.44 * t : 1;
    g.setAttribute('transform', `translate(${p.sale[0] * t + x * (1 - talla)} ${p.sale[1] * t + y * (1 - talla)}) scale(${talla})`);
    texto.style.opacity = Math.max(0, t * 2 - 1);
  }
  bici.classList.toggle('desmontada', t > 0.6);        // montada, las piezas se tocan entre sí: ahí no se agranda ninguna
  tirador.setAttribute('aria-valuetext', t < 0.05 ? TEXTOS.junta : t > 0.95 ? TEXTOS.abierta : `${Math.round(t * 100)} %`);
}

// Los rótulos viven dentro del dibujo: al encoger el dibujo hay que agrandarlos para que se sigan leyendo.
new ResizeObserver(() => {
  const caja = bici.getBoundingClientRect();
  bici.style.setProperty('--rotulo', `${Math.max(23, 13 / Math.min(caja.width / 1200, caja.height / 700)).toFixed(1)}px`);
}).observe(bici);

// El tirador es la única animación larga. Si el usuario lo agarra, manda él.
let marcha = 0;
function desmontarHasta(fin, ms = 900) {
  cancelAnimationFrame(marcha);
  const ini = Number(tirador.value) / 100;
  if (quieto) { tirador.value = fin * 100; separar(fin); return; }
  const t0 = performance.now();
  const paso = (ahora) => {
    const k = Math.min(1, (ahora - t0) / ms);
    const v = ini + (fin - ini) * (1 - (1 - k) ** 4);
    tirador.value = v * 100;
    separar(v);
    if (k < 1) marcha = requestAnimationFrame(paso);
  };
  marcha = requestAnimationFrame(paso);
}
tirador.addEventListener('input', () => { cancelAnimationFrame(marcha); separar(tirador.value / 100); });

// Elegir una pieza -------------------------------------------------------------
let elegida = null;
function elegir(id) {
  const abre = id !== elegida;
  const cambiar = () => {
    elegida = id === elegida ? null : id;
    bici.classList.toggle('elegida', Boolean(elegida));
    for (const { p, g } of grupos) {
      g.classList.toggle('activa', p.id === elegida);
      g.setAttribute('aria-pressed', p.id === elegida);
    }
    for (const b of $('lista').children) b.setAttribute('aria-pressed', b.dataset.id === elegida);
    $('diagnostico').hidden = !elegida;
    if (!elegida) return;
    pintarDiagnostico();
    // Quien usa teclado sigue leyendo aquí, y en un teléfono el panel queda más abajo que la pantalla.
    $('d-nombre').focus({ preventScroll: true });
    if (matchMedia('(max-width: 820px)').matches) $('diagnostico').scrollIntoView({ block: 'nearest' });
  };
  // El dibujo encoge para dejar sitio: la transición de vista enseña ese cambio.
  if (document.startViewTransition && !quieto) document.startViewTransition(cambiar); else cambiar();
  if (!abre) return;
  if (Number(tirador.value) < 60) desmontarHasta(1);
  const giro = !quieto && $(id).querySelector('.gira');
  if (giro) {
    const [x, y] = giro.dataset.centro.split(' ');
    giro.style.transformOrigin = `${x}px ${y}px`;
    giro.animate([{ transform: 'rotate(0)' }, { transform: 'rotate(540deg)' }], { duration: 2600, easing: 'cubic-bezier(.12,.7,.2,1)' });
  }
}

function pintarDiagnostico() {
  const p = porId(elegida);
  $('d-nombre').textContent = p.nombre;
  $('d-sintoma').textContent = p.sintoma;
  $('d-trabajo').textContent = p.trabajo;
  $('d-precio').textContent = [dinero(p.precio), tiempo(p.minutos)].filter(Boolean).join(', ');
  $('d-anadir').textContent = varias ? `${TEXTOS.anadir}${veces(p.id) ? ` (${veces(p.id)})` : ''}` : hoja.includes(p.id) ? TEXTOS.quitar : TEXTOS.anadir;
}

// Montada, las piezas se pisan: manda el trazo que hay bajo el dedo o, si no, el más cercano.
function trazoCerca(x, y) {
  for (const r of [0, 7, 14, 21]) {
    for (let a = 0; a < Math.PI * 2; a += r ? Math.PI / 4 : 7) {
      const trazo = document.elementsFromPoint(x + Math.cos(a) * r, y + Math.sin(a) * r).find((n) => n.matches('.pieza .linea, .pieza .masa, .suelta *'));
      if (trazo) return trazo;
    }
  }
  return null;
}
bici.addEventListener('click', (e) => {
  const g = ((e.detail && trazoCerca(e.clientX, e.clientY)) || e.target).closest('.pieza');
  if (g) elegir(g.id);
});
bici.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' && e.key !== ' ') return;
  e.preventDefault();
  elegir(e.target.closest('.pieza').id);
});
$('lista').addEventListener('click', (e) => { if (e.target.dataset.id) elegir(e.target.dataset.id); });
$('d-cerrar').addEventListener('click', () => { const id = elegida; elegir(id); $(id).focus({ preventScroll: true }); });
addEventListener('keydown', (e) => { if (e.key === 'Escape' && elegida && $('banco').contains(document.activeElement)) $('d-cerrar').click(); });

// Hoja de taller ----------------------------------------------------------------
const CLAVE = `${document.title} hoja`;
const varias = typeof VARIAS !== 'undefined' && VARIAS;
let hoja = [];
const veces = (id) => hoja.filter((x) => x === id).length;
const decir = (p) => `${veces(p.id) > 1 ? `${veces(p.id)} × ` : ''}${p.nombre}`;
try { hoja = JSON.parse(localStorage.getItem(CLAVE) || '[]').filter(porId); } catch { hoja = []; }

function alternar(id) {
  cambiarHoja(hoja.includes(id) && !varias ? hoja.filter((x) => x !== id) : [...hoja, id]);
}
const quitarUna = (id) => cambiarHoja(hoja.filter((_, i) => i !== hoja.lastIndexOf(id)));
function cambiarHoja(nueva) {
  hoja = nueva;
  try { localStorage.setItem(CLAVE, JSON.stringify(hoja)); } catch { /* sin almacenamiento, la hoja vive en la pestaña */ }
  pintarHoja();
  if (elegida) pintarDiagnostico();
}

function cuenta() {
  const suma = hoja.map(porId).reduce((a, p) => ({ precio: a.precio + (p.precio || 0), minutos: a.minutos + (p.minutos || 0) }), { precio: 0, minutos: 0 });
  return { ...suma, completa: Boolean(COMPLETO) && !varias && suma.precio > COMPLETO.precio };
}

function pintarHoja() {
  const hay = hoja.length > 0;
  const c = cuenta();
  $('contador').textContent = hay ? TEXTOS.cuantos(hoja.length) : TEXTOS.vacia;
  $('vacia').hidden = hay;
  $('total').hidden = $('cita').hidden = !hay;
  $('consejo').hidden = !c.completa;
  $('trabajos').innerHTML = [...new Set(hoja)].map(porId).map((p) => `
    <li><span>${decir(p)}</span><span>${dinero(p.precio * veces(p.id))}</span><span class="botones">${varias ? `<button type="button" data-mas="${p.id}" aria-label="Uno más: ${p.nombre}">Uno más</button> ` : ''}<button type="button" data-id="${p.id}" aria-label="Quitar ${p.nombre}">Quitar${veces(p.id) > 1 ? ' uno' : ''}</button></span></li>`).join('');
  const final = c.completa ? COMPLETO : c;
  $('total').textContent = final.precio || final.minutos ? escrito(TEXTOS.total, dinero(final.precio), tiempo(final.minutos) || 0) : '';
  $('consejo').textContent = c.completa ? TEXTOS.consejo(dinero(c.precio), dinero(COMPLETO.precio)) : '';
}
$('d-anadir').addEventListener('click', () => alternar(elegida));
$('trabajos').addEventListener('click', (e) => {
  const { id, mas } = e.target.dataset;
  if (!id && !mas) return;
  if (mas) alternar(mas); else quitarUna(id);
  ($('trabajos').querySelector(mas ? `[data-mas="${mas}"]` : `[data-id="${id}"]`) || $('trabajos').querySelector('button') || $('vacia')).focus();
});

const dias = [];
for (let d = new Date(), i = 0; dias.length < 5 && i < 60; i += 1) {
  d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1);
  if (abre(d.getDay()) && !['1/1', '25/12', ...FIESTAS].includes(`${d.getDate()}/${d.getMonth() + 1}`)) dias.push(d.toLocaleDateString('es', { weekday: 'long', day: 'numeric', month: 'long' }));
}
$('dias').innerHTML = dias.map((d, i) => `<label><input type="radio" name="dia" value="${d}" ${i ? '' : 'checked'}>${d}</label>`).join('');
const horas = typeof HORAS === 'undefined' ? [] : HORAS;
if (horas.length) $('dias').closest('fieldset').insertAdjacentHTML('afterend', `<label for="hora">A qué hora</label><select id="hora" name="hora">${horas.map((h) => `<option>${h}</option>`).join('')}</select>`);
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
$('cita').querySelector('[type="submit"]').insertAdjacentHTML('beforebegin', preguntas());
$('cita').addEventListener('submit', (e) => {
  e.preventDefault();
  const datos = new FormData(e.target);
  const c = cuenta();
  const final = c.completa ? COMPLETO : c;
  const cuerpo = escrito(TEXTOS.mensaje, datos.get('nombre').trim(), datos.get('hora') ? `${datos.get('dia')} a las ${datos.get('hora')}` : datos.get('dia'), [...new Set(hoja)].map((id) => `- ${decir(porId(id))}`).join('\n'), dinero(final.precio));
  location.href = `mailto:${CORREO}?subject=${encodeURIComponent(TEXTOS.asunto)}&body=${encodeURIComponent(cuerpo + contestado())}`;
  $('aviso').textContent = TEXTOS.hecho;
});

[tirador.previousElementSibling.textContent, tirador.nextElementSibling.textContent] = [TEXTOS.junta, TEXTOS.abierta];

// Entrada: aparece todo junto y se abre una vez, para enseñar que se puede.
separar(0);
pintarHoja();
setTimeout(() => { if (!elegida && Number(tirador.value) === 0) desmontarHasta(1, 1600); }, 700);
