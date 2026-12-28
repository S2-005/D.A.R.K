const $ = (id) => document.getElementById(id);
const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;

// El terreno: dónde cae cada sitio, por dónde se anda y cómo se dibuja. Hay tres, y datos.js elige.
const suelo = $('suelo');
const ALTA = suelo.clientWidth < 600;                  // en un móvil el lugar se dibuja en vertical: entero y con los nombres legibles
const [ANCHO, ALTO] = ALTA ? [1300, 1700] : [2400, 1500];
const PUERTA = { x: ANCHO / 2, y: ALTO - 50 };
const NOMBRE = document.title.split(/[,.|]/)[0];
const peso = (p) => 2 + p.vende.length;
const tono = (hex) => [1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) / 255) ** 2.2).reduce((s, c, i) => s + c * [0.21, 0.72, 0.07][i], 0);
const FONDO = getComputedStyle(document.documentElement).getPropertyValue('--baldosa').trim();
// Un color que se confunde con el fondo no se vería: sale el segundo de la página.
function seVe(color) {
  if (!/^#[0-9a-f]{6}$/i.test(color ?? '') || !/^#[0-9a-f]{6}$/i.test(FONDO)) return color ?? 'var(--toldo)';
  const [a, b] = [tono(color), tono(FONDO)];
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) < 2 ? 'var(--toldo)' : color;
}
const estampa = (v, x, y, lado, color) => (v.dibujo ? dibujo(v.dibujo).replace('<svg', `<svg x="${x}" y="${y}" width="${lado}" height="${lado}" style="color:${color}"`) : '');
const letra = (texto, ancho, tope) => Math.min(tope, ancho / (texto.length * 0.54));
// Un nombre largo se parte en dos renglones antes que encogerse hasta no leerse.
function renglones(nombre, ancho, tope) {
  const palabras = nombre.split(' ');
  const cuerpo = letra(nombre, ancho, tope);
  if (cuerpo > tope * 0.8 || palabras.length < 2) return { lineas: [nombre], cuerpo };
  const mayor = (lineas) => lineas.reduce((a, b) => (b.length > a.length ? b : a));
  const lineas = palabras.slice(1).map((_, i) => [palabras.slice(0, i + 1).join(' '), palabras.slice(i + 1).join(' ')]).sort((a, b) => mayor(a).length - mayor(b).length)[0];
  return { lineas, cuerpo: letra(mayor(lineas), ancho, tope) };
}
const rotulo = ({ lineas, cuerpo }, x, y, mas = '') => `<text ${mas} style="font-size:${cuerpo}px">${lineas.map((l, i) => `<tspan x="${x}" y="${y + i * cuerpo}">${l}</tspan>`).join('')}</text>`;
const tienda = (p, dentro) => `<g class="tienda" data-id="${p.id}" tabindex="0" role="button" aria-label="${p.nombre}">${dentro}</g>`;

// Reparte los sitios por las paredes, en su orden: a quien más cosas tiene, más sitio. Pared: [x, ancho, y, alto, a qué pasillo da].
function repartir(paredes, hueco) {
  const largo = paredes.reduce((s, w) => s + w[1], 0);
  const total = PUESTOS.reduce((s, p) => s + peso(p), 0);
  const grupos = paredes.map(() => []);
  let llevo = 0;
  PUESTOS.forEach((p) => {
    const medio = ((llevo + peso(p) / 2) / total) * largo;
    let hasta = 0;
    grupos[Math.max(0, paredes.findIndex((w) => (hasta += w[1]) >= medio))].push(p);
    llevo += peso(p);
  });
  grupos.forEach((grupo, k) => {
    const [x0, ancho, y, h, da] = paredes[k];
    const suma = grupo.reduce((s, p) => s + peso(p), 0);
    let x = x0;
    for (const p of grupo) {
      const w = ((ancho - hueco * (grupo.length - 1)) * peso(p)) / suma;
      Object.assign(p, { x, y, w, h, da });
      x += w + hueco;
    }
  });
}
// De la puerta se entra al último pasillo. Por ellos se anda recto si es el mismo, o por el paso que menos alargue.
function porPasillos(pasillos, pasos) {
  return {
    frente: (p) => ({ x: p.x + p.w / 2, y: pasillos[p.da] }),
    marca: (p) => ({ x: p.x + p.w / 2, y: pasillos[p.da] + (p.y < pasillos[p.da] ? -42 : 42) }),   // arrimada a su sitio: enfrente puede haber otra
    tramo(a, b) {
      if (a === PUERTA) {
        const dentro = { x: PUERTA.x, y: pasillos.at(-1) };
        const sigue = this.tramo(dentro, b);
        return { puntos: [dentro, ...sigue.puntos], largo: PUERTA.y - dentro.y + sigue.largo };
      }
      if (a.y === b.y) return { puntos: [b], largo: Math.abs(a.x - b.x) };
      const paso = pasos.map((x) => ({ x, largo: Math.abs(a.x - x) + Math.abs(b.x - x) + Math.abs(a.y - b.y) })).sort((p, q) => p.largo - q.largo)[0];
      return { puntos: [{ x: paso.x, y: a.y }, { x: paso.x, y: b.y }, b], largo: paso.largo };
    },
  };
}

const FORMAS = {
  bola: (x, y, c) => `<circle cx="${x}" cy="${y}" r="13" fill="${c}"/>`,
  grano: (x, y, c) => serie(5, (i) => `<circle cx="${x + Math.cos(i * 2.4) * 8}" cy="${y + Math.sin(i * 2.4) * 8}" r="4.6" fill="${c}"/>`),
  pez: (x, y, c) => `<ellipse cx="${x}" cy="${y}" rx="15" ry="6.5" fill="${c}" transform="rotate(${(x * 7 + y * 3) % 50 - 25} ${x} ${y})"/>`,
};
const casa = (y, ancho) => `<text class="casa" aria-hidden="true" x="${ANCHO / 2}" y="${y}" text-anchor="middle" textLength="${Math.min(ancho, NOMBRE.length * 105)}" lengthAdjust="spacingAndGlyphs">${NOMBRE}</text>`;

const TERRENOS = {
  // Un edificio con dos pasillos y toldos a rayas en la espalda de cada puesto.
  puestos() {
    const pocos = PUESTOS.length < 10;                 // con pocos, la isla del centro se queda libre
    const PASILLOS = !ALTA ? [510, 1000] : pocos ? [400, 1100] : [255, 660, 1065, 1480];
    const paredes = ALTA ? (pocos ? [[90, 1120, 60, 280, 0], [90, 1120, 460, 280, 0], [90, 1120, 760, 280, 1], [90, 430, 1160, 280, 1], [780, 430, 1160, 280, 1]] : [60, 305, 465, 710, 870, 1115, 1275].map((y, k) => [90, 1120, y, 145, Math.floor(k / 2)])) : [[110, 2180, 130, 290, 0], [110, 1030, 600, 145, 0], [1260, 1030, 600, 145, 0], [110, 1030, 765, 145, 1], [1260, 1030, 765, 145, 1], [110, 990, 1090, 280, 1], [1300, 990, 1090, 280, 1]];
    repartir(pocos && !ALTA ? [paredes[0], paredes[5], paredes[6]] : paredes, 40);
    const dibujar = (p) => {
      const arriba = p.y < PASILLOS[p.da];             // el toldo queda en el lado contrario al pasillo
      const toldo = p.h > 200 ? 74 : 30;
      const yT = arriba ? p.y : p.y + p.h - toldo;
      const n = p.vende.length;
      const nombre = renglones(p.nombre, p.w - 34, p.h > 200 ? 46 : 42);
      const [filas, cuerpo] = [nombre.lineas.length, nombre.cuerpo];
      const alto = filas * cuerpo + 12;                // lo que se lleva el nombre
      const hueco = (p.w - 28 - (n - 1) * 12) / n;
      const lado = Math.min(hueco, p.h > 200 ? Math.min(156, p.h - toldo - alto - 16) : p.h - alto - 14);
      const pisos = p.h > 200 || filas === 1 ? 2 : 1;  // si el nombre ocupa dos renglones, la caja se queda en uno
      const caja = pisos === 2 ? 78 : 46;
      const cajas = p.vende.map((v, k) => {
        const x = p.x + 14 + k * (hueco + 12);
        const cols = Math.max(2, Math.floor((hueco - 14) / 30));
        if (!FORMAS[v.forma]) return estampa(v, x + (hueco - lado) / 2, arriba ? p.y + p.h - lado - 10 : p.y + 12, lado, seVe(v.color));
        const yC = arriba ? p.y + p.h - caja - 14 : p.y + 14;
        return `<rect x="${x}" y="${yC}" width="${hueco}" height="${caja}" fill="#a97b48"/><rect x="${x + 5}" y="${yC + 5}" width="${hueco - 10}" height="${caja - 10}" fill="#fbeccb"/>${serie(cols * pisos, (i) => FORMAS[v.forma](x + hueco / 2 + ((i % cols) - (cols - 1) / 2) * 29, yC + 23 + Math.floor(i / cols) * 32, v.color))}`;
      }).join('');
      const ancho = Math.min(p.w, Math.max(...nombre.lineas.map((l) => l.length)) * cuerpo * 0.54 + 34);
      const cartel = p.h > 200
        ? rotulo(nombre, p.x + 16, (arriba ? p.y + toldo + 6 : p.y + p.h - toldo - alto) + cuerpo * 0.9)
        : `<rect x="${p.x}" y="${arriba ? p.y : p.y + p.h - alto}" width="${ancho}" height="${alto}" fill="var(--baldosa)"/>${rotulo(nombre, p.x + 14, (arriba ? p.y : p.y + p.h - alto) + 4 + cuerpo * 0.85)}`;
      return tienda(p, `<rect class="suelo-puesto" x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" fill="var(--puesto)"/><rect x="${p.x}" y="${yT}" width="${p.w}" height="${toldo}" fill="url(#rayas)"/>${cajas}${cartel}`);
    };
    return { ...porPasillos(PASILLOS, ALTA ? [45, 1255] : [50, 1200, 2350]), dibujar,
      suelo: `<rect x="-3000" y="-3000" width="8400" height="7500" fill="var(--calle)"/><rect width="${ANCHO}" height="${ALTO}" fill="url(#losas)"/>${pocos && !ALTA ? casa(800, 1500) : ''}` };
  },
  // Habitaciones con sus muros y sus puertas a un pasillo ancho, como en el plano de un arquitecto.
  salas() {
    const uno = PUESTOS.length < 7;                    // en vertical, con siete o más hacen falta dos pasillos y un paso entre ellos
    const PASILLOS = !ALTA ? [730] : uno ? [780] : [505, 1240];
    const [bisagra, tope] = ALTA ? [64, 46] : [100, 54];
    repartir(!ALTA ? [[60, 2280, 70, 530, 0], [60, 1000, 860, 520, 0], [1340, 1000, 860, 520, 0]]
      : uno ? [[60, 1180, 60, 640, 0], [60, 480, 860, 720, 0], [760, 480, 860, 720, 0]]
        : [[60, 1180, 60, 380, 0], [60, 1020, 570, 300, 0], [60, 1020, 870, 300, 1], [60, 480, 1310, 270, 1], [760, 480, 1310, 270, 1]], 0);
    const dibujar = (p) => {
      const arriba = p.y < PASILLOS[p.da];
      const [muro, medio, n] = [arriba ? p.y + p.h : p.y, p.x + p.w / 2, p.vende.length];
      const nombre = renglones(p.nombre, p.w - 60, tope);
      const alto = 30 + nombre.lineas.length * nombre.cuerpo;
      const libre = p.h - alto - bisagra - 20;         // lo que queda entre el nombre y la puerta
      const lado = Math.min(250, (p.w - 90) / n - 16, libre);
      const total = n * lado + (n - 1) * 16;
      const vuelo = arriba ? -bisagra : bisagra;
      return tienda(p, `<rect class="suelo-puesto" x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" fill="var(--baldosa)"/>
        ${p.vende.map((v, k) => estampa(v, medio - total / 2 + k * (lado + 16), (arriba ? p.y + alto : p.y + bisagra + 20) + (libre - lado) / 2, lado, seVe(v.color))).join('')}
        ${rotulo(nombre, p.x + 30, arriba ? p.y + 20 + nombre.cuerpo : p.y + p.h - 32 - (nombre.lineas.length - 1) * nombre.cuerpo)}
        <path class="muro" d="M${medio - bisagra / 2} ${muro}H${p.x}V${arriba ? p.y : p.y + p.h}H${p.x + p.w}V${muro}H${medio + bisagra / 2}"/><path class="hoja" d="M${medio - bisagra / 2} ${muro}v${vuelo}a${bisagra} ${bisagra} 0 0 ${arriba ? 1 : 0} ${bisagra} ${-vuelo}"/>`);
    };
    return { ...porPasillos(PASILLOS, [ALTA ? 1160 : 1200]), dibujar,
      suelo: `<rect x="-3000" y="-3000" width="8400" height="7500" fill="var(--calle)"/><path d="${ALTA ? 'M60 60H1240V1580H760V1700H540V1580H60Z' : 'M60 70H2340V1380H1340V1500H1060V1380H60Z'}" fill="var(--puesto)"/>${ALTA ? '' : casa(780, 1700)}` };
  },
  // Al aire libre: un camino que da la vuelta, y cada sitio, una parcela a su orilla.
  campo() {
    const N = 240;
    const semilla = [...NOMBRE].reduce((s, c) => (s * 31 + c.charCodeAt(0)) % 997, 7);      // cada lugar tiene su camino y sus árboles
    const azar = (k) => { const x = Math.sin(k * 91.7 + semilla) * 43758.5; return x - Math.floor(x); };
    const [mx, my, rx, ry] = ALTA ? [650, 800, 325, 440] : [1200, 745, 735, 400];
    const [f, g] = [azar(1) * 6.28, azar(2) * 6.28];
    const vuelta = Array.from({ length: N }, (_, i) => {
      const t = (i / N) * 2 * Math.PI + Math.PI / 2;
      return { x: mx + rx * Math.cos(t) * (1 + 0.05 * Math.cos(3 * t + f)), y: my + ry * Math.sin(t) * (1 + 0.07 * Math.sin(2 * t + g)) };
    });
    const hasta = [0];                                 // cuánto se lleva andado en cada punto de la vuelta
    vuelta.forEach((p, i) => hasta.push(hasta[i] + Math.hypot(p.x - vuelta[(i + 1) % N].x, p.y - vuelta[(i + 1) % N].y)));
    PUESTOS.forEach((p, k) => {
      const i = Math.round(N * (0.075 + (0.85 * (k + 0.5)) / PUESTOS.length)) % N;
      const t = (i / N) * 2 * Math.PI + Math.PI / 2;
      const [nx, ny] = [Math.cos(t) / rx, Math.sin(t) / ry];
      const w = Math.min(ALTA ? 240 : 355, ((ALTA ? 2450 : 3150) / PUESTOS.length) * 0.94);
      const h = w * (ALTA ? 0.86 : 0.7);
      const lejos = 62 + (Math.abs(nx / Math.hypot(nx, ny)) * w + Math.abs(ny / Math.hypot(nx, ny)) * h) / 2;
      const [cx, cy] = [vuelta[i].x + (nx / Math.hypot(nx, ny)) * lejos, vuelta[i].y + (ny / Math.hypot(nx, ny)) * lejos];
      Object.assign(p, { i, w, h, x: Math.max(20, Math.min(ANCHO - 20 - w, cx - w / 2)), y: Math.max(20, Math.min(ALTO - 20 - h, cy - h / 2)) });
    });
    const dibujar = (p, k) => {
      const puntos = Array.from({ length: 10 }, (_, i) => {
        const [t, r] = [(i / 10) * 2 * Math.PI, 0.93 + azar(k * 10 + i) * 0.13];
        const cuadra = (v) => Math.sign(v) * Math.abs(v) ** 0.62;      // más parcela que huevo
        return [p.x + p.w / 2 + (cuadra(Math.cos(t)) * p.w * r) / 2, p.y + p.h / 2 + (cuadra(Math.sin(t)) * p.h * r) / 2];
      });
      const mitad = (a, b) => `${(a[0] + b[0]) / 2} ${(a[1] + b[1]) / 2}`;
      const borde = `M${mitad(puntos.at(-1), puntos[0])}${puntos.map((q, i) => `Q${q[0]} ${q[1]} ${mitad(q, puntos[(i + 1) % 10])}`).join('')}Z`;
      const n = p.vende.length;
      const nombre = renglones(p.nombre, p.w * 0.76, ALTA ? 46 : 42);
      const dos = nombre.lineas.length > 1;
      const encima = marca(p).y > p.y + p.h / 2;       // el nombre va en el lado contrario al del número
      const lado = Math.min(p.h * (dos ? 0.42 : 0.52), (p.w * 0.78) / n - 10);
      return tienda(p, `<path class="suelo-puesto" d="${borde}" fill="var(--toldo)"/>${p.vende.map((v, i) => estampa(v, p.x + p.w / 2 - (n * (lado + 10) - 10) / 2 + i * (lado + 10), p.y + p.h * (encima ? 0.9 : dos ? 0.1 : 0.14) - (encima ? lado : 0), lado, 'var(--baldosa)')).join('')}
        ${rotulo(nombre, p.x + p.w / 2, encima ? p.y + p.h * (dos ? 0.09 : 0.12) + nombre.cuerpo * 0.85 : p.y + p.h * (dos ? 0.88 : 0.83) - (dos ? nombre.cuerpo : 0), 'class="claro" text-anchor="middle"')}`);
    };
    const cartel = renglones(NOMBRE, rx * 1.5, ALTA ? 120 : 170);
    const mitad = (cartel.lineas.length * cartel.cuerpo) / 2;
    const libre = (x, y, r) => !(Math.abs(x - mx) < rx - 70 && Math.abs(y - my) < mitad + r + 12) && !(Math.abs(x - mx) < 260 && y > my + ry * 0.84)
      && vuelta.every((q) => Math.hypot(q.x - x, q.y - y) > r + 55) && PUESTOS.every((p) => x + r < p.x - 6 || x - r > p.x + p.w + 6 || y + r < p.y - 6 || y - r > p.y + p.h + 6);
    const copas = Array.from({ length: 420 }, (_, k) => [azar(k) * ANCHO, azar(k + 500) * ALTO, 14 + azar(k + 900) * 30]).filter(([x, y, r]) => libre(x, y, r));
    // El número va prendido del borde de su parcela, por el lado del camino.
    const marca = (p) => {
      const [cx, cy] = [p.x + p.w / 2, p.y + p.h / 2];
      const [dx, dy] = [vuelta[p.i].x - cx, vuelta[p.i].y - cy];
      const k = 0.97 / (Math.abs(dx / (p.w / 2)) ** 3 + Math.abs(dy / (p.h / 2)) ** 3) ** (1 / 3);
      return { x: cx + dx * k, y: cy + dy * k };
    };
    const senda = `M${ANCHO / 2} ${ALTO}L${vuelta[0].x} ${vuelta[0].y}M${vuelta.map((q) => `${q.x} ${q.y}`).join('L')}Z`;
    return {
      frente: (p) => ({ ...vuelta[p.i], i: p.i }), marca, dibujar,
      tramo(a, b) {
        const [de, a_] = [a.i ?? 0, b.i ?? 0];
        const sigue = (a_ - de + N) % N;
        const andado = a_ >= de ? hasta[a_] - hasta[de] : hasta[N] - hasta[de] + hasta[a_];
        const signo = andado <= hasta[N] / 2 ? 1 : -1;
        const pasos = signo > 0 ? sigue : N - sigue;
        return { puntos: [...(a.i === undefined ? [vuelta[0]] : []), ...Array.from({ length: pasos }, (_, k) => vuelta[(de + signo * (k + 1) + N) % N]).map((q, k) => (k === pasos - 1 ? { ...q, i: a_ } : q))], largo: Math.min(andado, hasta[N] - andado) + (a.i === undefined ? Math.hypot(PUERTA.x - vuelta[0].x, PUERTA.y - vuelta[0].y) : 0) };
      },
      suelo: `<rect x="-3000" y="-3000" width="8400" height="7500" fill="var(--baldosa)"/><g class="copas">${copas.map(([x, y, r]) => `<circle cx="${x}" cy="${y}" r="${r}"/>`).join('')}</g><path class="senda" d="${senda}"/>${rotulo(cartel, mx, my - mitad + cartel.cuerpo * 0.86, 'class="casa" aria-hidden="true" text-anchor="middle"')}`,
    };
  },
};
const terreno = (TERRENOS[typeof TERRENO === 'undefined' ? 'puestos' : TERRENO] ?? TERRENOS.puestos)();
const { frente, marca } = terreno;
const tramo = (a, b) => terreno.tramo(a, b);
// Dos sitios pueden tener lo mismo: cada cosa se apunta con el suyo.
const COSAS = PUESTOS.flatMap((p) => p.vende.map((v) => ({ clave: `${p.id}/${v.que}`, que: v.que, sitio: p })));
const DONDE = new Map(COSAS.map((c) => [c.clave, c]));

$('mapa').innerHTML = `<defs>
    <pattern id="rayas" width="56" height="56" patternUnits="userSpaceOnUse"><rect width="56" height="56" fill="var(--baldosa)"/><rect width="28" height="56" fill="var(--toldo)"/></pattern>
    <pattern id="losas" width="100" height="100" patternUnits="userSpaceOnUse"><rect width="100" height="100" fill="var(--baldosa)"/><path d="M0 0H100M0 0V100" stroke="var(--junta)" stroke-width="3"/></pattern>
  </defs>${terreno.suelo}
  <text class="pasillo" x="${ANCHO / 2}" y="${ALTO - 20}" text-anchor="middle" style="font-size:${ALTA ? 46 : 34}px">${ENTRADA}</text>
  ${PUESTOS.map((p, k) => terreno.dibujar(p, k)).join('')}<g id="ruta"></g>`;

// Cámara: lo único que se mueve es el encuadre --------------------------------------------------
const cam = { x: ANCHO / 2, y: ALTO / 2, w: ANCHO };
const escala = () => cam.w / suelo.clientWidth;
function encuadrar() {
  const h = suelo.clientHeight * escala();
  cam.x = Math.max(0, Math.min(ANCHO, cam.x));
  cam.y = Math.max(0, Math.min(ALTO + (abierto ? h / 2 : 0), cam.y));
  suelo.classList.toggle('entero', cam.w >= limitar(Infinity) * 0.98);
  $('mapa').setAttribute('viewBox', `${cam.x - cam.w / 2} ${cam.y - h / 2} ${cam.w} ${h}`);
}
const limitar = (w) => Math.max(520, Math.min(Math.max(ANCHO * 1.08, (ALTO * 1.08 * suelo.clientWidth) / suelo.clientHeight), w));
let viaje = 0;
function volar(a, ms = 650) {
  cancelAnimationFrame(viaje);
  const de = { ...cam };
  const fin = { ...cam, ...a };
  fin.w = limitar(fin.w);
  if (quieto) { Object.assign(cam, fin); encuadrar(); return; }
  const t0 = performance.now();
  const paso = (t) => {
    const k = Math.min(1, (t - t0) / ms);
    const e = k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2;
    for (const c of ['x', 'y', 'w']) cam[c] = de[c] + (fin[c] - de[c]) * e;
    encuadrar();
    if (k < 1) viaje = requestAnimationFrame(paso);
  };
  viaje = requestAnimationFrame(paso);
}
const verTodo = (ms) => volar({ x: ANCHO / 2, y: ALTO / 2, w: Infinity }, ms);

let mano = null;
let pinza = null;
const dedos = new Map();
const separacion = () => { const [a, b] = [...dedos.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
const soltar = (e) => { dedos.delete(e.pointerId); if (dedos.size < 2) pinza = null; };
suelo.addEventListener('pointerdown', (e) => {
  if (e.target.closest('.puesto, .lupa')) return;
  cancelAnimationFrame(viaje);
  dedos.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (dedos.size === 2) { mano = null; pinza = { d: separacion(), w: cam.w }; return; }
  mano = { x: e.clientX, y: e.clientY, cx: cam.x, cy: cam.y, movida: false };
});
addEventListener('pointermove', (e) => {
  if (dedos.has(e.pointerId)) dedos.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (pinza) { cam.w = limitar((pinza.w * pinza.d) / separacion()); encuadrar(); return; }
  if (!mano) return;
  const dx = e.clientX - mano.x;
  const dy = e.clientY - mano.y;
  if (Math.hypot(dx, dy) > 6) mano.movida = true;
  if (!mano.movida) return;
  cam.x = mano.cx - dx * escala();
  cam.y = mano.cy - dy * escala();
  encuadrar();
});
addEventListener('pointerup', (e) => {
  soltar(e);
  if (!mano) return;
  const tienda = !mano.movida && e.target.closest?.('.tienda');
  mano = null;
  if (tienda) abrir(tienda.dataset.id);
});
addEventListener('pointercancel', (e) => { soltar(e); mano = null; });
suelo.addEventListener('wheel', (e) => {
  if (e.ctrlKey) return;                               // ampliar la página entera sigue siendo cosa del navegador
  e.preventDefault();
  cancelAnimationFrame(viaje);
  const r = suelo.getBoundingClientRect();
  const antes = escala();
  cam.w = limitar(cam.w * Math.exp(e.deltaY * 0.0012));
  const cambio = antes - escala();                     // el punto bajo el cursor no se mueve
  cam.x += (e.clientX - r.left - r.width / 2) * cambio;
  cam.y += (e.clientY - r.top - r.height / 2) * cambio;
  encuadrar();
}, { passive: false });
suelo.addEventListener('keydown', (e) => {
  const tienda = e.target.closest?.('.tienda');
  if (tienda && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); abrir(tienda.dataset.id); $('puesto').querySelector('button').focus({ preventScroll: true }); return; }
  const m = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (!m) return;
  e.preventDefault();
  volar({ x: cam.x + m[0] * cam.w * 0.2, y: cam.y + m[1] * cam.w * 0.2 }, 220);
});
addEventListener('keydown', (e) => { if (e.key === 'Escape' && abierto) cerrar(); });
$('mapa').addEventListener('focusin', (e) => {
  const p = PUESTOS.find((q) => q.id === e.target.closest('.tienda')?.dataset.id);
  if (p && e.target.matches(':focus-visible')) volar({ x: p.x + p.w / 2, y: p.y + p.h / 2, w: 1200 }, 350);
});
$('acercar').addEventListener('click', () => volar({ w: cam.w / 1.5 }, 260));
$('alejar').addEventListener('click', () => volar({ w: cam.w * 1.5 }, 260));
$('todo').addEventListener('click', () => verTodo());

// Lista y camino más corto -------------------------------------------------------------------------
const CLAVE = `${document.title} lista`;
let lista = [];
try { lista = JSON.parse(localStorage.getItem(CLAVE) || '[]').filter((v) => DONDE.has(v)); } catch { lista = []; }

// El orden más corto de verdad: para cada grupo de puestos ya visitados se guarda el mejor camino que acaba en cada uno.
function ordenar(faltan) {
  const n = faltan.length;
  if (!n) return { orden: [], largo: 0 };
  const pasos = faltan.map((p) => faltan.map((q) => tramo(frente(p), frente(q)).largo));
  const largo = new Float32Array((1 << n) * n).fill(Infinity);
  const previo = new Int8Array((1 << n) * n).fill(-1);
  faltan.forEach((p, i) => { largo[(1 << i) * n + i] = tramo(PUERTA, frente(p)).largo; });
  for (let grupo = 1; grupo < 1 << n; grupo += 1) for (let i = 0; i < n; i += 1) {
    const hasta = largo[grupo * n + i];
    if (hasta === Infinity) continue;
    for (let j = 0; j < n; j += 1) {
      const sitio = (grupo | (1 << j)) * n + j;
      if (!(grupo & (1 << j)) && hasta + pasos[i][j] < largo[sitio]) { largo[sitio] = hasta + pasos[i][j]; previo[sitio] = i; }
    }
  }
  let grupo = (1 << n) - 1;
  let ultimo = 0;
  for (let i = 1; i < n; i += 1) if (largo[grupo * n + i] < largo[grupo * n + ultimo]) ultimo = i;
  const total = largo[grupo * n + ultimo];
  const orden = [];
  while (ultimo >= 0) { orden.unshift(faltan[ultimo]); const antes = previo[grupo * n + ultimo]; grupo ^= 1 << ultimo; ultimo = antes; }
  return { orden, largo: total };
}
function calcular() {
  const { orden: paradas, largo } = ordenar([...new Set(lista.map((v) => DONDE.get(v).sitio))]);
  const puntos = [PUERTA];
  for (const p of paradas) puntos.push(...tramo(puntos.at(-1), frente(p)).puntos);
  return { paradas, puntos, metros: Math.round(largo / 40) };
}

function pintar() {
  try { localStorage.setItem(CLAVE, JSON.stringify(lista)); } catch { /* la lista vive en la pestaña */ }
  const { paradas, puntos, metros } = calcular();
  $('camino').innerHTML = paradas.map((p, i) => `<li><b>${i + 1}</b><button type="button" class="ir" data-ir="${p.id}">${p.nombre}</button>
    <div class="cosas">${lista.filter((v) => DONDE.get(v).sitio === p).map((v) => `<button type="button" data-quitar="${v}" aria-label="Quitar ${DONDE.get(v).que}">${DONDE.get(v).que}</button>`).join('')}</div></li>`).join('');
  $('resumen').textContent = paradas.length ? TEXTOS.camino(metros, paradas.length) : TEXTOS.vacia;
  $('ruta').innerHTML = paradas.length ? `<polyline class="ruta" points="${puntos.map((q) => `${q.x},${q.y}`).join(' ')}"/>${paradas.map((p, i) => `<g class="parada"><circle cx="${marca(p).x}" cy="${marca(p).y}" r="33"/><text x="${marca(p).x}" y="${marca(p).y + 14}">${i + 1}</text></g>`).join('')}` : '';
}
function alternar(v) {
  lista = lista.includes(v) ? lista.filter((x) => x !== v) : [...lista, v];
  pintar();
  pintarPuesto();
}

let abierto = null;
const llano = (t) => t.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
const raiz = (t) => t.replace(/ces$/, 'z').replace(/s$/, '').replace(/e$/, '');   // limón y limones son lo mismo
const SOBRAN = new Set('el la los las un una unos unas de del al a y o con para por en'.split(' '));
const palabras = (t) => llano(t).split(/[^a-z0-9]+/).filter((p) => p && !SOBRAN.has(p)).map(raiz);
$('productos').innerHTML = [...new Set([...COSAS.map((c) => c.que), ...PUESTOS.map((p) => p.nombre)])].sort((a, b) => a.localeCompare(b, 'es')).map((v) => `<option value="${v}">`).join('');
$('anadir').addEventListener('submit', (e) => {
  e.preventDefault();
  const busca = palabras($('producto').value);
  if (!busca.length) { $('producto').value = ''; $('producto').reportValidity(); return; }
  const lleva = (texto) => { const suyas = palabras(texto); return busca.filter((p) => suyas.includes(p)).length; };
  const justa = (texto) => palabras(texto).join(' ') === busca.join(' ');
  // Primero lo que se llama justo así; si no, lo que lleva todas las palabras; si no, alguna. Vale también el nombre del sitio.
  const suena = (entre, nombre) => [(x) => justa(nombre(x)), (x) => lleva(nombre(x)) === busca.length, (x) => lleva(nombre(x))].map((vale) => entre.filter(vale)).find((g) => g.length) ?? [];
  const enumera = (nombres) => TEXTOS.varios(new Intl.ListFormat('es').format(new Set(nombres)));
  let sitios = suena(PUESTOS, (p) => p.nombre);
  const suyo = sitios.length === 1 && justa(sitios[0].nombre);
  const casi = suyo ? COSAS.filter((c) => c.sitio === sitios[0]) : suena(COSAS, (c) => c.que);
  if (!casi.length && !sitios.length) sitios = PUESTOS.filter((p) => lleva(p.dice) === busca.length);      // «lavabos»: lo cuenta la ficha de un sitio
  if (casi.length !== 1 && sitios.length === 1) {
    $('aviso').textContent = `${sitios[0].nombre}: toca lo que quieras apuntar.`;
    $('producto').value = '';
    abrir(sitios[0].id);
    return;
  }
  if (casi.length > 1) { $('aviso').textContent = enumera(casi.map((c) => (casi.every((o) => o.que === c.que) ? c.sitio.nombre : c.que))); return; }
  if (!casi.length) { $('aviso').textContent = sitios.length ? enumera(sitios.map((p) => p.nombre)) : TEXTOS.nada($('producto').value.trim()); return; }
  const [{ clave: v, que, sitio }] = casi;
  $('aviso').textContent = lista.includes(v) ? TEXTOS.repetido(que) : TEXTOS.apuntado(que, sitio.nombre);
  if (!lista.includes(v)) alternar(v);
  $('producto').value = '';
  verTodo();
});
$('camino').addEventListener('click', (e) => {
  if (e.target.dataset.quitar) {
    // El recorrido se reordena al quitar algo: se recuerda cuál era el siguiente, no su posición.
    const cosas = [...$('camino').querySelectorAll('[data-quitar]')].map((b) => b.dataset.quitar);
    const sitio = cosas.indexOf(e.target.dataset.quitar);
    const vecino = cosas[sitio + 1] ?? cosas[sitio - 1];
    alternar(e.target.dataset.quitar);
    ($('camino').querySelector(`[data-quitar="${vecino}"]`) || $('producto')).focus();
  }
  if (e.target.dataset.ir) { abrir(e.target.dataset.ir); suelo.scrollIntoView({ block: 'nearest' }); }
});

// Puesto abierto ---------------------------------------------------------------------------------------
function abrir(id) {
  abierto = PUESTOS.find((p) => p.id === id);
  document.querySelectorAll('.tienda').forEach((g) => g.classList.toggle('abierta', g.dataset.id === id));
  pintarPuesto();
  const [ficha, r] = [$('puesto').getBoundingClientRect(), suelo.getBoundingClientRect()];
  const [x, y] = [abierto.x + abierto.w / 2, abierto.y + abierto.h / 2];
  if (ficha.width < r.width * 0.55) { const w = Math.min(1300, abierto.w * 2.4); volar({ x, y: y + w * 0.12, w }); return; }
  // Si la ficha ocupa todo el ancho, el sitio va entero en lo que queda por encima.
  const queda = Math.max(90, ficha.top - r.top);
  const w = limitar(Math.max(abierto.w * 1.25, (abierto.h * 1.25 * r.width) / queda));
  volar({ x, y: y + ((r.height - queda) / 2) * (w / r.width), w });
}
function pintarPuesto() {
  $('puesto').hidden = !abierto;
  if (!abierto) return;
  $('puesto').innerHTML = `<h2>${abierto.nombre}</h2><p>${abierto.dice}</p><div class="genero">${COSAS.filter((c) => c.sitio === abierto).map(({ clave, que }) => `<button type="button" data-v="${clave}" aria-pressed="${lista.includes(clave)}">${que}</button>`).join('')}</div><button type="button" class="cerrar" aria-label="Cerrar">×</button>`;
}
function cerrar() {
  const id = abierto?.id;
  abierto = null;
  pintarPuesto();
  document.querySelector('.tienda.abierta')?.classList.remove('abierta');
  if (ALTA) verTodo();
  if (id && !document.activeElement.closest('.lista')) document.querySelector(`[data-id="${id}"]`).focus({ preventScroll: true });
}
$('puesto').addEventListener('click', (e) => {
  if (e.target.closest('.cerrar')) { cerrar(); return; }
  if (e.target.dataset.v) { const v = e.target.dataset.v; alternar(v); $('puesto').querySelector(`[data-v="${v}"]`).focus(); }
});

addEventListener('resize', () => { cam.w = limitar(cam.w); encuadrar(); });
pintar();
cam.w = limitar(Infinity);
encuadrar();
