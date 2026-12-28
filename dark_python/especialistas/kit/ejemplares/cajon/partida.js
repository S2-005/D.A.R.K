// Lo propio de este negocio: textos y precios. guion.js solo sabe moverlo.
const serie = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join('');
// El fondo de cada funda: recibe tres tintas y llena 300 por 300. Encima se pone solo el dibujo de la cosa, con la tercera tinta.
const ARTE = {
  liso: ([a]) => `<rect width="300" height="300" fill="${a}"/>`,
  suelo: ([a, b]) => `<rect width="300" height="300" fill="${a}"/><rect y="196" width="300" height="104" fill="${b}"/>`,
  circulo: ([a, b]) => `<rect width="300" height="300" fill="${a}"/><circle cx="150" cy="150" r="124" fill="${b}"/>`,
  rayas: ([a, b]) => `<rect width="300" height="300" fill="${a}"/>${serie(6, (i) => `<rect x="${i * 50}" width="25" height="300" fill="${b}"/>`)}`,
  diagonal: ([a, b]) => `<rect width="300" height="300" fill="${a}"/><path d="M0 300V60L300 210V300Z" fill="${b}"/>`,
};
// Si la persona dijo cuáles tiene, esas y ninguna más, aunque sean tres; si no, entre seis y quince. nombre: lo que se lee en gigante. titulo: qué la distingue, no el nombre otra vez. grupo: si todas son de lo mismo, ponles el mismo y no salen pestañas. portada: una de ARTE. tintas: fondo, segunda y la del dibujo (que se vea sobre las otras dos). dibujo: uno de dibujos.js. Si al sacarla hay algo más que contar, dentro: lo que se lee entonces; sin él no sale ese botón.
const COSAS = [
  { nombre: 'Los Tendidos', titulo: 'Ropa al sol', grupo: 'Cumbia', precio: 18, portada: 'circulo', tintas: ['#f7c948', '#e4572e', '#0d3b40'], dibujo: 'camiseta', nota: 'Portada con una esquina doblada. El vinilo suena limpio.', dentro: 'Ocho cumbias. La mejor es la última de la cara B.' },
  { nombre: 'Nélida Paz', titulo: 'Río de noche', grupo: 'Cumbia', precio: 24, portada: 'suelo', tintas: ['#12345b', '#1f6f8b', '#f2e863'], dibujo: 'barco', nota: 'Primera edición, con el encarte de las letras.', dentro: 'Seis temas largos, grabados en una noche.' },
  { nombre: 'Ova', titulo: 'Cuarteto en la cocina', grupo: 'Jazz', precio: 35, portada: 'diagonal', tintas: ['#efe6d2', '#f2a65a', '#1d3f72'], dibujo: 'cafetera', nota: 'Mono. Se oye una cafetera al final de la cara A.', dentro: 'Contrabajo, piano, trompeta y escobillas.' },
  { nombre: 'Tito Lerma', titulo: 'Escaleras', grupo: 'Jazz', precio: 29, portada: 'rayas', tintas: ['#d9e4dd', '#b9d0c3', '#a30f1c'], dibujo: 'piano', nota: 'Marcas leves de uso en la cara B.', dentro: 'Una sola pieza de piano, partida en dos caras.' },
  { nombre: 'Ruido Vecinal', titulo: 'Queja formal', grupo: 'Punk', precio: 15, portada: 'liso', tintas: ['#ff3d7f', '#ff3d7f', '#1a0710'], dibujo: 'microfono', nota: 'Once canciones en diecinueve minutos.', dentro: 'Trae el cartel del concierto, sin doblar.' },
  { nombre: 'Mano Izquierda', titulo: 'No firmar', grupo: 'Punk', precio: 21, portada: 'circulo', tintas: ['#023047', '#ffb703', '#8f1414'], dibujo: 'guitarra', nota: 'Funda serigrafiada a mano, numerada.', dentro: 'Es la copia 112 de 300.' },
];
// Lo que sale al sacar una cosa de su funda.
const sale = (d) => dibujo(d.dibujo);
const CORREO = 'hola@carab.example';
// Segunda mano: de cada cosa hay una sola. Si se pueden pedir varias iguales, false.
const UNICAS = true;
// Lo que hay que preguntar al pedir, además de lo que ya se pregunta. Lo que va con «si» solo sale al marcarlo:
// [{ si: 'Es para regalar', pide: ['Para quién es', 'Qué ponemos en la tarjeta'] }, { pide: ['A qué dirección lo llevamos'] }]
const PREGUNTAS = [];
const TEXTOS = {
  sacar: 'Ver qué trae',
  guardar: 'Guardar',
  apartar: (precio) => `Apartar por ${precio}`,
  devolver: 'Quitar',
  apartado: 'apartado',
  devuelto: 'quitado',
  bolsa: (n, total) => `${n === 1 ? 'Un disco apartado' : `${n} discos apartados`}, ${total}`,
  avisar: 'Avisar a la tienda',
  asunto: 'Apartar discos',
  saludo: 'Hola, quiero apartar estos discos:',
};
