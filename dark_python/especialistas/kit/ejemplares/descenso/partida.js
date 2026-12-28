// Todo lo de este negocio: qué hay a cada altura de la escala y qué dice la página. guion.js solo sabe moverlo.
// Sirve para lo que tiene fondo, altura o edad: buceo, una cueva, una bodega, un pozo, una mina, un edificio visto por plantas.
const FONDO = 40;                                  // hasta dónde llega la escala
const MARCAS = 5;                                  // cada cuánto pone un número en el cabo
const serie = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join('');
const VIDA = {};                                   // dibujos propios, si hicieran falta; lo normal es usar los de dibujos.js
// Lo que hay en la escena. m: a qué altura de la escala. x, w: dónde cae y cuánto ocupa. dibujo: uno de dibujos.js, con su color de verdad.
const ESCENA = [
  { dibujo: 'barco', color: '#e8321f', x: 'cabo', w: '6rem' },   // en la punta del cabo, arriba del todo: lo que dé pie a bajar; sin esta línea, nada
  { dibujo: 'estrella', color: '#e8321f', m: 3.4, x: '79vw', w: '14vw' }, { dibujo: 'pez', color: '#f4c31b', m: 7.6, x: '30vw', w: '20vw' },
  { dibujo: 'tortuga', color: '#5fbf4a', m: 12.4, x: '70vw', w: '26vw' }, { dibujo: 'pulpo', color: '#d2552f', m: 20, x: '28vw', w: '22vw' },
  { dibujo: 'cangrejo', color: '#ff6a3d', m: 26, x: '72vw', w: '18vw' }, { dibujo: 'ancla', color: '#a9552b', m: 36, x: '60vw', w: '24vw' },
];
// Si la persona dijo cuáles tiene, esas y ninguna más, aunque sean tres; si no, entre tres y seis paradas. Repartidas de arriba abajo.
const PARADAS = [
  { m: 5.4, lado: 'izq', nombre: 'Bautizo', tope: 6, dura: 'una mañana', precio: 65, texto: 'Un instructor para ti. Basta con saber nadar.' },
  { m: 17.6, lado: 'der', nombre: 'Primer título', tope: 18, dura: 'cuatro días', precio: 390, texto: 'Dos días de poza y dos de mar. Sales con el carné.' },
  { m: 29.6, lado: 'izq', nombre: 'Avanzado', tope: 30, dura: 'dos días', precio: 310, texto: 'Cinco inmersiones: de noche, con corriente y a treinta metros.' },
];
const DATOS = [
  { m: 11, x: '14vw', texto: 'Aquí el rojo ya se ve marrón. Ilumínalo.' },
  { m: 33.4, x: '10vw', texto: 'El ancla es de un barco que se hundió en 1931. No murió nadie.' },
];
// El aparato de la esquina: [lo grande, y dos líneas pequeñas] según por dónde se va.
const lectura = (m) => [`${m.toLocaleString('es', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} m`, `${Math.round(23 - m * 0.24)} °C`, m < 1 ? 'superficie' : 'bajo el agua'];
const TEXTOS = {
  cifra: (p) => [`Hasta ${p.tope} metros`, p.dura, dinero(p.precio)].filter(Boolean).join(', '),
  pedir: (p) => `Apuntarme al ${p.nombre.toLowerCase()}`,
  asunto: (p) => `Curso: ${p.nombre}`,
  preguntar: 'Quiero bucear',
  subir: 'Subir con parada de seguridad',
};
const DESCANSO = 5;                                // a qué altura para un momento al volver arriba; con 0 sube del tirón
const CORREO = 'hola@boga.example';
