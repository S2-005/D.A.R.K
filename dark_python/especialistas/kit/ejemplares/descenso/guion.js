const $ = (id) => document.getElementById(id);
const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;

const AGUA = [1, 3, 5].map((i) => parseInt(getComputedStyle(document.documentElement).getPropertyValue('--agua').trim().slice(i, i + 2), 16));
// La ley que manda en toda la página: el tono del fondo es el que más lejos llega; los demás se apagan antes (en el agua, el rojo a los cinco metros).
const ALCANCE = AGUA.map((v) => ((4.5 + 55.5 * (v / Math.max(...AGUA)) ** 4.5) * FONDO) / 40);
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const css = (c) => `rgb(${c.map((v) => Math.round(v)).join(' ')})`;
const aguaEn = (m) => AGUA.map((v, i) => v * Math.exp(-m / (ALCANCE[i] * 0.95)));
function apagar(hex, m) {
  const velo = Math.min(0.5, m / FONDO / 1.75);
  const fondo = aguaEn(m);
  return css(rgb(hex).map((v, i) => v * Math.exp(-m / ALCANCE[i]) * (1 - velo) + fondo[i] * velo));
}

const poner = (e, p) => (VIDA[e.que]?.(p) ?? dibujo(e.dibujo)).replace('<svg', `<svg style="--m:${e.m};--x:${e.x};--w:${e.w};color:${p(e.color ?? '#f4c31b')};--hueco:${p('#2a1a16')}"`);
const colgado = ESCENA.filter((e) => e.x === 'cabo');
const escena = ESCENA.filter((e) => e.x !== 'cabo');
$('mar').innerHTML = escena.map((e) => poner(e, (c) => apagar(c, e.m))).join('');
$('luz').innerHTML = escena.map((e) => poner(e, (c) => c)).join('');
const tramos = serie(21, (i) => `, ${css(aguaEn((i * FONDO) / 20))} calc(60svh + var(--metro) * ${(i * FONDO) / 20})`);
document.documentElement.style.setProperty('--fondo', FONDO);
// Tanto camino como cosas hay que ver: tres paradas y poco más no dan para siete pantallas.
document.documentElement.style.setProperty('--alto', Math.max(330, Math.min(680, (PARADAS.length + ESCENA.length + DATOS.length) * 50)));
$('mar').style.background = `linear-gradient(${css(AGUA)}${tramos})`;
$('luz').style.background = $('mar').style.background;
$('fondo').style.background = css(aguaEn(FONDO));
const dinero = (n) => (typeof n === 'string' ? n : n > 0 ? n.toLocaleString('es', { style: 'currency', currency: 'EUR', maximumFractionDigits: n % 1 ? 2 : 0 }) : '');      // lo que no lleva precio no dice nada
$('cursos').innerHTML = PARADAS.map((c) => `<section class="curso ${c.lado}" style="--m:${c.m}"><h2>${c.nombre}</h2><p>${c.texto}</p><b>${TEXTOS.cifra(c)}</b><a href="mailto:${CORREO}?subject=${encodeURIComponent(TEXTOS.asunto(c))}">${TEXTOS.pedir(c)}</a></section>`).join('')
  + `<div class="cabo" aria-hidden="true">${colgado.map((e) => poner(e, (c) => c)).join('')}${serie(Math.ceil(FONDO / MARCAS) - 1, (i) => `<span style="--m:${(i + 1) * MARCAS}">${(i + 1) * MARCAS}</span>`)}</div>`
  + DATOS.map((d) => `<p class="dato" style="--m:${d.m};left:${d.x}">${d.texto}</p>`).join('');

const agua = $('agua');
// En una pantalla estrecha no caben a la par: el animal que coincide con un texto nada justo encima o justo debajo.
function apartar() {
  const textos = innerWidth > 760 ? [] : [...document.querySelectorAll('.curso, .dato')].map((t) => t.getBoundingClientRect());
  [...$('mar').children].forEach((animal, i) => {
    const pareja = [animal, $('luz').children[i]];
    let baja = 0;
    for (const s of pareja) s.style.marginTop = '';
    for (const t of textos) {
      const r = animal.getBoundingClientRect();
      if (r.right < t.left || r.left > t.right || r.bottom < t.top || r.top > t.bottom) continue;
      baja += r.top + r.bottom < t.top + t.bottom ? t.top - r.bottom - 24 : t.bottom - r.top + 24;
      for (const s of pareja) s.style.marginTop = `${baja}px`;
    }
  });
}
addEventListener('resize', apartar);
document.fonts.ready.then(apartar);

let mano = null;                      // dónde apunta el ratón o el dedo; si nadie apunta, la linterna busca al animal más cercano
function mirar() {
  const caja = agua.getBoundingClientRect();
  const metro = (caja.height - innerHeight * 0.6) / FONDO;
  const m = Math.max(0, Math.min(FONDO, Math.round((innerHeight * -0.1 - caja.top) / metro * 10) / 10));
  const [grande, ...chicas] = lectura(m);
  $('ordenador').innerHTML = `<strong>${grande}</strong>${chicas.map((t) => `<span>${t}</span>`).join('')}`;
  $('ordenador').classList.toggle('fuera', caja.bottom < innerHeight * (innerWidth > 760 ? 0.8 : 1.05));
  const centro = innerHeight / 2;
  let [x, y] = mano ?? [...$('mar').children].map((s) => s.getBoundingClientRect()).map((r) => [r.left + r.width / 2, r.top + r.height / 2]).sort((a, b) => Math.abs(a[1] - centro) - Math.abs(b[1] - centro))[0];
  if (!mano) y = Math.max(innerHeight * 0.2, Math.min(innerHeight * 0.8, y));   // entre dos animales espera dentro de la pantalla
  $('luz').classList.toggle('sola', !mano);
  const luz = $('luz').style;
  luz.setProperty('--lx', `${x}px`);
  luz.setProperty('--ly', `${y - caja.top}px`);
  luz.setProperty('--radio', `${m < 1.5 && caja.top > -innerHeight * 0.3 ? 0 : Math.max(110, innerWidth * 0.11)}px`);
}
let cuadro = 0;
const pedir = () => { cancelAnimationFrame(cuadro); cuadro = requestAnimationFrame(mirar); };
for (const ev of ['pointermove', 'pointerdown']) addEventListener(ev, (e) => { mano = [e.clientX, e.clientY]; pedir(); }, { passive: true });
for (const ev of ['pointercancel', 'keydown']) addEventListener(ev, () => { mano = null; pedir(); }, { passive: true });
addEventListener('scroll', pedir, { passive: true });
addEventListener('resize', pedir);
mirar();

// Subir como se debe: despacio y con una parada a cinco metros. Si el usuario mueve la rueda, manda él.
let subida = 0;
const general = TEXTOS.preguntar || '';
$('preguntar').href = `mailto:${CORREO}?subject=${encodeURIComponent(general)}`;
const parar = () => { cancelAnimationFrame(subida); $('subir').textContent = TEXTOS.subir; };
for (const ev of ['wheel', 'touchstart', 'keydown']) addEventListener(ev, parar, { passive: true });
function nadar(hasta, ms, luego) {
  const de = scrollY;
  const t0 = performance.now();
  const paso = (t) => {
    const k = Math.min(1, (t - t0) / ms);
    scrollTo(0, de + (hasta - de) * (k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2));
    if (k < 1) subida = requestAnimationFrame(paso); else luego?.();
  };
  subida = requestAnimationFrame(paso);
}
$('subir').addEventListener('click', () => {
  parar();
  if (quieto) { scrollTo(0, 0); return; }
  const metro = (agua.offsetHeight - innerHeight * 0.6) / FONDO;
  if (!DESCANSO) { nadar(0, 5200); return; }
  nadar(metro * DESCANSO + innerHeight * 0.1, 5200, () => { const t0 = performance.now(); const espera = (t) => { subida = t - t0 < 2400 ? requestAnimationFrame(espera) : requestAnimationFrame(() => nadar(0, 1800)); }; subida = requestAnimationFrame(espera); });
});
