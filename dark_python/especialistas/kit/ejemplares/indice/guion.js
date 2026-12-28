const $ = (id) => document.getElementById(id);
const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;

const RAIZ_MAYOR = Math.sqrt(Math.max(...FILAS.map((o) => o.medida)));

const pedir = typeof PEDIR === 'undefined' ? null : PEDIR;
const carta = (asunto, cuerpo = '') => `mailto:${typeof CORREO === 'undefined' ? '' : CORREO}?subject=${encodeURIComponent(asunto)}${cuerpo ? `&body=${encodeURIComponent(cuerpo)}` : ''}`;
if ($('escribir')) $('escribir').href = carta(pedir?.general || '');

// Lista ------------------------------------------------------------------------------------------------
$('obras').innerHTML = FILAS.map((o, i) => {
  const p = retrato(o);
  const largo = p.ancho + (p.g ?? 0) * 2;
  const peso = (Math.sqrt(o.medida) / RAIZ_MAYOR).toFixed(3);
  const metros = [1, 2, 5, 10].find((m) => m / largo > 0.16) ?? 10;
  return `<li class="obra" data-i="${i}">
    <h2 style="font:inherit"><button type="button" class="titulo" aria-expanded="false" aria-controls="d${i}" style="--peso:${peso}"><span class="nombre">${o.nombre}</span><span class="ficha">${ficha(o)}</span></button></h2>
    <div class="detalle" id="d${i}"><div><div class="dentro"><figure style="--peso:${peso};--forma:${(largo / (p.alto + (p.g ?? 0) * 2)).toFixed(3)}"><svg viewBox="${-(p.g ?? 0)} ${-(p.g ?? 0)} ${largo} ${p.alto + (p.g ?? 0) * 2}" role="img" aria-label="${o.nombre}">${p.svg}</svg>${p.escala ? `<figcaption style="width:${((100 * metros) / largo).toFixed(2)}%">${metros} ${metros === 1 ? 'metro' : 'metros'}</figcaption>` : ''}</figure><div><p>${o.texto}</p>${o.nota ? `<p>${o.nota}</p>` : ''}${pedir ? `<a class="pedir" href="${carta(pedir.asunto(o), pedir.mensaje(o))}">${pedir.texto}</a>` : ''}</div></div></div></div></li>`;
}).join('');
const filas = [...$('obras').children];

const estado = { orden: PRIMERO, filtro: TODO };
const botones = (caja, textos, clave) => {
  $(caja).innerHTML = textos.map((t) => `<button type="button" aria-pressed="${t === estado[clave]}">${t}</button>`).join('');
  $(caja).addEventListener('click', (e) => {
    if (e.target.tagName !== 'BUTTON') return;
    estado[clave] = e.target.textContent;
    for (const b of $(caja).children) b.setAttribute('aria-pressed', b === e.target);
    colocar();
  });
};
botones('orden', Object.keys(ORDENES), 'orden');
botones('filtro', [TODO, ...new Set(FILAS.map((o) => o.grupo))], 'filtro');

// Al reordenar, cada fila viaja desde donde estaba: se ve qué ha subido y qué ha bajado.
function colocar(animado = true) {
  const antes = new Map(filas.filter((f) => !f.hidden).map((f) => [f, f.getBoundingClientRect()]));
  const orden = [...filas].sort((a, b) => ORDENES[estado.orden](FILAS[a.dataset.i], FILAS[b.dataset.i]));
  for (const f of orden) f.hidden = estado.filtro !== TODO && FILAS[f.dataset.i].grupo !== estado.filtro;
  $('obras').append(...orden);
  const n = orden.filter((f) => !f.hidden).length;
  $('cuenta').textContent = cuenta(n, orden.filter((f) => !f.hidden).reduce((s, f) => s + FILAS[f.dataset.i].medida, 0));
  if (!animado || quieto) return;
  for (const f of orden) {
    if (f.hidden) continue;
    const [ahora, previo] = [f.getBoundingClientRect(), antes.get(f)];
    const de = previo ? `${previo.left - ahora.left}px, ${previo.top - ahora.top}px` : '0, 40px';
    f.animate([{ transform: `translate(${de})`, opacity: antes.has(f) ? 1 : 0 }, { transform: 'none', opacity: 1 }], { duration: 620, easing: 'cubic-bezier(.2,.8,.2,1)' });
  }
}

function abrirFila(fila, abrir) {
  const y = fila.getBoundingClientRect().top;
  for (const f of filas) {
    f.classList.toggle('seca', f !== fila);              // las demás se cierran de golpe: si no, la página seguiría encogiendo
    f.classList.toggle('abierta', abrir && f === fila);
    f.querySelector('.titulo').setAttribute('aria-expanded', abrir && f === fila);
  }
  // Lo que se ha tocado no se mueve de sitio. Al final de la página hace falta reservar el alto mientras la ficha crece.
  document.body.style.minHeight = `${scrollY + innerHeight + Math.max(0, fila.getBoundingClientRect().top - y)}px`;
  scrollBy(0, fila.getBoundingClientRect().top - y);
  setTimeout(() => { document.body.style.minHeight = ''; }, 600);
  $('planta').classList.remove('visible');
}
$('obras').addEventListener('click', (e) => {
  const fila = e.target.closest('.titulo')?.closest('.obra');
  if (fila) abrirFila(fila, !fila.classList.contains('abierta'));
});
$('obras').addEventListener('keydown', (e) => {
  const fila = e.target.closest('.obra.abierta');
  if (e.key === 'Escape' && fila) abrirFila(fila, false);
});

// Planta que asoma, siempre a la misma escala ---------------------------------------------------------------
function asomar(fila) {
  if (!fila || fila.classList.contains('abierta')) { $('planta').classList.remove('visible'); return; }
  const planta = $('planta');
  const p = retrato(FILAS[fila.dataset.i]);
  const medir = (metro) => {
    planta.style.setProperty('--metro', `${metro}px`);
    $('dibujo').setAttribute('width', p.ancho * metro);
    $('dibujo').setAttribute('height', p.alto * metro);
    return planta.offsetHeight;
  };
  $('dibujo').setAttribute('viewBox', `0 0 ${p.ancho} ${p.alto}`);
  $('dibujo').innerHTML = p.svg;
  planta.style.removeProperty('--metro');
  planta.classList.toggle('sin-escala', !p.escala);
  const metro = p.escala ? parseFloat(getComputedStyle(planta.querySelector('figcaption')).width) / 5 : (Math.min(innerWidth * 0.2, 300) * (0.55 + 0.45 * Math.sqrt(FILAS[fila.dataset.i].medida) / RAIZ_MAYOR)) / p.ancho;
  // Nunca encima de la obra que se mira: va al lado con más sitio y, si ni ahí cabe, encoge.
  const { top, bottom } = fila.getBoundingClientRect();
  const borde = parseFloat(getComputedStyle(planta).right) + 12;
  const abajo = innerHeight - bottom - borde;
  const arriba = top - borde;
  const alto = medir(metro);
  const cabe = Math.max(abajo, arriba);
  if (alto > cabe) medir(Math.max(1, metro - (alto - cabe) / p.alto));
  planta.classList.toggle('arriba', alto > abajo && arriba > abajo);
  planta.classList.add('visible');
}
$('obras').addEventListener('pointerover', (e) => { if (e.pointerType !== 'touch') asomar(e.target.closest('.titulo')?.closest('.obra')); });
$('obras').addEventListener('pointerleave', () => asomar());
$('obras').addEventListener('focusin', (e) => { if (e.target.matches('.titulo:focus-visible')) asomar(e.target.closest('.obra')); });
$('obras').addEventListener('focusout', () => asomar());

colocar(false);
