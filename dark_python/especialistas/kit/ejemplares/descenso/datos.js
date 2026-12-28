// Todo lo de este negocio: qué hay a cada altura de la escala y qué dice la página. guion.js solo sabe moverlo.
// Sirve para lo que tiene fondo, altura o edad: buceo, una cueva, una bodega, un pozo, una mina, un edificio visto por plantas.
const FONDO = 40;                                  // hasta dónde llega la escala
const MARCAS = 5;                                  // cada cuánto pone un número en el cabo
const serie = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join('');
// Dibujos propios: cada función recibe un pintor que devuelve el color a su profundidad (o el real, con linterna).
const VIDA = {
  boya: (p) => `<svg viewBox="0 0 92 112"><path fill="${p('#e8321f')}" d="M46 0Q92 0 92 50Q92 112 46 112Q0 112 0 50Q0 0 46 0Z"/><path fill="${p('#f2fdff')}" d="M0 48H92Q93 60 90 70H2Q-1 60 0 48Z"/></svg>`,
  estrella: (p) => `<svg viewBox="0 0 200 200"><path fill="${p('#e8321f')}" stroke="${p('#e8321f')}" stroke-width="16" stroke-linejoin="round" d="M100 14L124 74L188 78L138 118L156 182L100 146L44 182L62 118L12 78L76 74Z"/>${serie(25, (i) => `<circle fill="${p('#ffc3a0')}" cx="${100 + Math.cos((Math.floor(i / 5) * 72 - 90) * Math.PI / 180) * (i % 5) * 16}" cy="${102 + Math.sin((Math.floor(i / 5) * 72 - 90) * Math.PI / 180) * (i % 5) * 16}" r="4"/>`)}</svg>`,
  banco: (p) => `<svg viewBox="0 0 520 260">${serie(17, (i) => { const x = 40 + ((i * 97) % 430); const y = 26 + ((i * 53) % 200); return `<g transform="translate(${x} ${y})"><ellipse fill="${p('#f4c31b')}" rx="25" ry="12"/><path fill="${p('#f4c31b')}" d="M20 0L40 -12V12Z"/><path fill="none" stroke="${p('#2456c7')}" stroke-width="4" d="M-20 -2H20"/><circle fill="${p('#101820')}" cx="-15" cy="-3" r="2.6"/></g>`; })}</svg>`,
  mero: (p) => `<svg viewBox="0 0 460 260"><path fill="${p('#8a4a24')}" d="M20 138Q70 40 210 44Q330 50 372 118L440 70Q430 138 444 204L372 160Q320 224 200 222Q74 218 20 138Z"/><path fill="${p('#6b3517')}" d="M120 58Q210 6 316 72Q220 50 120 58ZM180 220Q214 262 262 214Z"/>${serie(18, (i) => `<ellipse fill="${p('#e0a765')}" cx="${120 + ((i * 71) % 220)}" cy="${84 + ((i * 37) % 110)}" rx="${8 + (i % 3) * 4}" ry="${6 + (i % 2) * 4}"/>`)}<circle fill="${p('#f7e08a')}" cx="84" cy="112" r="15"/><circle fill="${p('#101820')}" cx="82" cy="112" r="8"/><path fill="none" stroke="${p('#3e1c0a')}" stroke-width="6" stroke-linecap="round" d="M24 146Q54 160 88 152"/></svg>`,
  pulpo: (p) => `<svg viewBox="0 0 400 340">${serie(8, (i) => { const a = i - 3.5; return `<path fill="none" stroke="${p('#d2552f')}" stroke-width="${26 - Math.abs(a) * 2}" stroke-linecap="round" d="M${200 + a * 14} 180Q${200 + a * 40} ${250 + (i % 2) * 34} ${200 + a * 52} ${290 - Math.abs(a) * 10}T${200 + a * 62 + (i % 2 ? 22 : -16)} ${250 + (i % 3) * 22}"/>`; })}<path fill="${p('#d2552f')}" d="M120 170Q96 30 200 24Q304 30 280 170Q240 214 200 212Q160 214 120 170Z"/><ellipse fill="${p('#ffe7c2')}" cx="164" cy="150" rx="19" ry="15"/><ellipse fill="${p('#ffe7c2')}" cx="238" cy="150" rx="19" ry="15"/><rect fill="${p('#101820')}" x="152" y="147" width="24" height="7" rx="3"/><rect fill="${p('#101820')}" x="226" y="147" width="24" height="7" rx="3"/></svg>`,
  gorgonia: (p) => { let s = ''; (function rama(x, y, a, l, g) { if (g < 1) return; const u = x + Math.cos(a) * l; const v = y + Math.sin(a) * l; s += `<path stroke-width="${g * 2.3}" d="M${x.toFixed(0)} ${y.toFixed(0)}L${u.toFixed(0)} ${v.toFixed(0)}"/>`; rama(u, v, a - 0.36, l * 0.82, g - 1); rama(u, v, a + 0.31, l * 0.86, g - 1); }(250, 420, -Math.PI / 2, 92, 7)); return `<svg viewBox="0 0 500 430"><g fill="none" stroke="${p('#d4163c')}" stroke-linecap="round">${s}</g></svg>`; },
  pecio: (p) => `<svg viewBox="0 0 900 380"><path fill="${p('#8c3b1b')}" d="M30 150L830 96L790 250Q760 330 640 344L170 366Q70 330 30 150Z"/><path fill="${p('#5f2610')}" d="M30 150L830 96L824 124L40 180Z"/><path fill="${p('#a9552b')}" d="M300 134L318 34L520 22L536 118Z"/>${serie(3, (i) => `<rect fill="${p('#1c1310')}" x="${336 + i * 62}" y="${58 - i * 4}" width="38" height="34"/>`)}<path fill="none" stroke="${p('#5f2610')}" stroke-width="12" d="M640 108L664 -60M664 -50L560 116M664 -50L770 100"/>${serie(9, (i) => `<circle fill="${p('#1c1310')}" cx="${130 + i * 72}" cy="${218 - i * 4}" r="13"/>`)}${serie(16, (i) => `<circle fill="${p(i % 2 ? '#ff8a3d' : '#f2c14e')}" cx="${90 + ((i * 131) % 700)}" cy="${190 + ((i * 61) % 140)}" r="${7 + (i % 4) * 4}"/>`)}</svg>`,
};
// Lo que hay en la escena. m: a qué altura de la escala. x, w: dónde cae y cuánto ocupa.
// que: uno de VIDA, o dibujo y color: { dibujo: 'botella', color: '#2e8b57', m: 3.4, x: '79vw', w: '15vw' }
const ESCENA = [
  { que: 'boya', x: 'cabo', w: '4.6rem' },           // en la punta del cabo, arriba del todo: lo que dé pie a bajar; sin esta línea, nada
  { que: 'estrella', m: 3.4, x: '79vw', w: '15vw' }, { que: 'banco', m: 7.6, x: '28vw', w: '38vw' },
  { que: 'estrella', m: 11.6, x: '37vw', w: '15vw' }, { que: 'mero', m: 18, x: '27vw', w: '32vw' },
  { que: 'banco', m: 21.8, x: '70vw', w: '30vw' }, { que: 'gorgonia', m: 26.4, x: '24vw', w: '30vw' },
  { que: 'pulpo', m: 30.4, x: '72vw', w: '25vw' }, { que: 'pecio', m: 37.4, x: '56vw', w: '64vw' },
];
const PARADAS = [
  { m: 5.4, lado: 'izq', nombre: 'Bautizo', tope: 6, dura: 'una mañana', precio: 65, texto: 'Un instructor para ti. No hace falta nada más que saber nadar y no estar resfriado.' },
  { m: 17.6, lado: 'der', nombre: 'Primer título', tope: 18, dura: 'cuatro días', precio: 390, texto: 'Dos días de poza y dos de mar. Sales con el carné que te piden en cualquier sitio del mundo.' },
  { m: 29.6, lado: 'izq', nombre: 'Avanzado', tope: 30, dura: 'dos días', precio: 310, texto: 'Cinco inmersiones: de noche, con corriente, con brújula, en el pecio y a treinta metros.' },
];
const DATOS = [
  { m: 11.6, x: '55vw', texto: 'Es la misma estrella de arriba. Ilumínala.' },
  { m: 24.2, x: '56vw', texto: 'La gorgonia es roja. Aquí abajo nadie lo sabe hasta que lleva luz.' },
  { m: 34, x: '10vw', texto: 'El Carmen se hundió en 1931 con la bodega llena de ladrillos. No murió nadie.' },
];
// Minutos sin descompresión a cada profundidad (tabla recreativa).
const LIMITES = [[10, 219], [12, 147], [14, 98], [16, 72], [18, 56], [20, 45], [22, 37], [25, 29], [30, 20], [35, 14], [40, 9]];
// El aparato de la esquina: [lo grande, y dos líneas pequeñas] según por dónde se va.
const lectura = (m) => [`${m.toLocaleString('es', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} m`, `${Math.round(23 - m * 0.24)} °C`, m < 1 ? 'superficie' : `${LIMITES.find(([h]) => m <= h)[1]} min sin parada`];
const TEXTOS = {
  cifra: (p) => [`Hasta ${p.tope} metros`, p.dura, dinero(p.precio)].filter(Boolean).join(', '),
  pedir: (p) => `Apuntarme al ${p.nombre.toLowerCase()}`,
  asunto: (p) => `Curso: ${p.nombre}`,
  preguntar: 'Quiero bucear',
  subir: 'Subir con parada de seguridad',
};
const DESCANSO = 5;                                // a qué altura para un momento al volver arriba; con 0 sube del tirón
const CORREO = 'hola@boga.example';
