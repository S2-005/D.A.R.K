// Lo propio de este negocio: textos, precios y dibujos. guion.js solo sabe moverlo.
const serie = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join('');
// Portadas: cada función recibe tres tintas y devuelve un dibujo de 300 por 300. Encima va, si lo hay, el dibujo de la cosa.
const ARTE = {
  rayas: ([a, b, c]) => `<rect width="300" height="300" fill="${a}"/>${serie(9, (i) => `<path d="M-20 ${i * 40 - 20}Q150 ${i * 40 + 60} 320 ${i * 40 - 30}" stroke="${i % 3 ? b : c}" stroke-width="${8 + i * 2}" fill="none"/>`)}`,
  sol: ([a, b, c]) => `<rect width="300" height="300" fill="${a}"/><circle cx="150" cy="190" r="104" fill="${b}"/>${serie(6, (i) => `<rect y="${196 + i * 18}" width="300" height="${4 + i * 2.4}" fill="${a}"/>`)}<path d="M0 250L90 180L150 236L214 168L300 244V300H0Z" fill="${c}"/>`,
  dameros: ([a, b, c]) => `<rect width="300" height="300" fill="${a}"/>${serie(36, (i) => (((i % 6) + Math.floor(i / 6)) % 2 ? `<rect x="${(i % 6) * 50}" y="${Math.floor(i / 6) * 50}" width="50" height="50" fill="${i % 7 ? b : c}"/>` : ''))}`,
  ondas: ([a, b, c]) => `<rect width="300" height="300" fill="${a}"/>${serie(11, (i) => `<circle cx="${110 + i * 4}" cy="150" r="${230 - i * 21}" fill="${i % 2 ? b : a}"/>`)}<circle cx="152" cy="150" r="16" fill="${c}"/>`,
  corte: ([a, b, c]) => `<rect width="300" height="300" fill="${a}"/><path d="M0 0H190L70 300H0Z" fill="${b}"/><circle cx="196" cy="116" r="62" fill="${c}"/><rect x="150" y="214" width="150" height="26" fill="${b}"/>`,
  manos: ([a, b, c]) => `<rect width="300" height="300" fill="${a}"/>${serie(5, (i) => `<rect x="${46 + i * 43}" y="${[96, 52, 38, 58, 112][i]}" width="34" height="230" rx="17" fill="${b}"/>`)}<circle cx="150" cy="238" r="34" fill="${c}"/>`,
  lluvia: ([a, b, c]) => `<rect width="300" height="300" fill="${a}"/>${serie(60, (i) => `<rect x="${(i * 67) % 300}" y="${(i * 41) % 290}" width="5" height="${16 + ((i * 13) % 40)}" fill="${i % 6 ? b : c}"/>`)}`,
  escalera: ([a, b, c]) => `<rect width="300" height="300" fill="${a}"/>${serie(7, (i) => `<rect x="${i * 43}" y="${258 - i * 42}" width="${300 - i * 43}" height="43" fill="${i % 2 ? b : c}"/>`)}`,
};
// nombre: lo que se lee en gigante. portada: una de ARTE. tintas: fondo, segunda y tercera. dibujo (si hay): uno de dibujos.js.
// son (si suena): compases en semitonos sobre la nota base; null es silencio.
const COSAS = [
  { nombre: 'Los Tendidos', titulo: 'Ropa al sol', anio: 1974, grupo: 'Cumbia', precio: 18, portada: 'sol', tintas: ['#f7c948', '#e4572e', '#17555c'], nota: 'Portada con una esquina doblada. El vinilo suena limpio.', son: { bpm: 188, base: 196, onda: 'square', notas: [0, null, 7, 0, 3, null, 7, null, 5, null, 0, 5, 8, null, 7, 3] } },
  { nombre: 'Nélida Paz', titulo: 'Río de noche', anio: 1981, grupo: 'Cumbia', precio: 24, portada: 'rayas', tintas: ['#12345b', '#4fb3bf', '#f2e863'], nota: 'Primera edición, con el encarte de las letras.', son: { bpm: 170, base: 174, onda: 'triangle', notas: [0, null, 3, 7, null, 10, 7, null, 8, null, 7, 3, 5, null, 3, null] } },
  { nombre: 'Ova', titulo: 'Cuarteto en la cocina', anio: 1962, grupo: 'Jazz', precio: 35, portada: 'corte', tintas: ['#efe6d2', '#1d4e89', '#f26419'], nota: 'Mono. Se oye una cafetera al final de la cara A, y es de verdad.', son: { bpm: 210, base: 147, onda: 'sine', notas: [0, null, 4, 7, 11, null, 9, 7, 5, null, 9, 12, 10, null, 7, 4] } },
  { nombre: 'Tito Lerma', titulo: 'Escaleras', anio: 1969, grupo: 'Jazz', precio: 29, portada: 'escalera', tintas: ['#d9e4dd', '#c1121f', '#1b2a41'], nota: 'Contrabajo solo en la cara B. Marcas leves de uso.', son: { bpm: 150, base: 98, onda: 'triangle', notas: [0, 2, 3, 5, 7, 8, 10, 12, 10, 8, 7, 5, 3, 2, 0, null] } },
  { nombre: 'Ruido Vecinal', titulo: 'Queja formal', anio: 1983, grupo: 'Punk', precio: 15, portada: 'dameros', tintas: ['#f4f4f0', '#111111', '#ff3d7f'], nota: 'Once canciones en diecinueve minutos.', son: { bpm: 330, base: 82, onda: 'sawtooth', notas: [0, 0, 0, 0, 5, 5, 5, 5, 7, 7, 7, 7, 5, 5, 3, 3] } },
  { nombre: 'Mano Izquierda', titulo: 'No firmar', anio: 1986, grupo: 'Punk', precio: 21, portada: 'manos', tintas: ['#ffb703', '#023047', '#d62828'], nota: 'Funda de cartón serigrafiada a mano, numerada.', son: { bpm: 300, base: 110, onda: 'sawtooth', notas: [0, null, 0, 3, 0, null, 0, 5, 0, null, 0, 6, 5, 3, 0, null] } },
  { nombre: 'Gris Perla', titulo: 'Aparcamiento vacío', anio: 1992, grupo: 'Ambiental', precio: 27, portada: 'lluvia', tintas: ['#2b2d6e', '#8fb8ff', '#ffd6e0'], nota: 'Para poner bajito mientras llueve. Como nuevo.', son: { bpm: 80, base: 220, onda: 'sine', notas: [0, null, 7, null, 12, null, 14, null, 11, null, 7, null, 4, null, 2, null] } },
  { nombre: 'Faro Once', titulo: 'Señal débil', anio: 1997, grupo: 'Ambiental', precio: 32, portada: 'ondas', tintas: ['#0b6e4f', '#fa9f42', '#fff3b0'], nota: 'Doble. El segundo disco sigue precintado.', son: { bpm: 96, base: 165, onda: 'sine', notas: [0, 7, null, null, 9, 4, null, null, 5, 12, null, null, 7, 2, null, null] } },
];
// Lo que sale al sacar una cosa. Si no es un disco, sirve su propio dibujo: const sale = (d) => dibujo(d.dibujo);
const sale = ({ tintas: [, , c] }) => `<svg viewBox="0 0 300 300" aria-hidden="true"><g><circle cx="150" cy="150" r="146" fill="#101010"/>${serie(7, (i) => `<circle cx="150" cy="150" r="${64 + i * 11}" fill="none" stroke="#2c2c2c" stroke-width="1.5"/>`)}<circle cx="150" cy="150" r="50" fill="${c}"/><rect x="146" y="106" width="8" height="26" fill="#101010"/><circle cx="150" cy="150" r="6" fill="#f3a9c4"/></g></svg>`;
const CORREO = 'hola@carab.example';
// Segunda mano: de cada cosa hay una sola. Si se pueden pedir varias iguales, false.
const UNICAS = true;
// Lo que hay que preguntar al pedir, además de lo que ya se pregunta. Lo que va con «si» solo sale al marcarlo:
// [{ si: 'Es para regalar', pide: ['Para quién es', 'Qué ponemos en la tarjeta'] }, { pide: ['A qué dirección lo llevamos'] }]
const PREGUNTAS = [];
const TEXTOS = {
  sacar: 'Sacar y escuchar',
  guardar: 'Guardar el disco',
  apartar: (precio) => `Apartar por ${precio}`,
  devolver: 'Devolver al cajón',
  apartado: 'apartado',
  devuelto: 'de vuelta en el cajón',
  bolsa: (n, total) => `${n === 1 ? 'Un disco apartado' : `${n} discos apartados`}, ${total}`,
  avisar: 'Avisar a la tienda',
  asunto: 'Apartar discos',
  saludo: 'Hola, quiero apartar estos discos:',
};
