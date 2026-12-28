// Todo lo de este negocio: textos, precios y horario. guion.js solo sabe moverlo.
// La página es una escala por la que se baja. Aquí son las horas de una mañana; en otro sitio pueden ser meses, semanas o grados.
const DESDE = 5 * 60;                    // dónde empieza y dónde acaba, en la unidad de la escala
const HASTA = 14 * 60;
const girado = (n) => n >= 380 && n < 1290;   // en qué tramo se intercambian los dos colores (aquí, cuando es de día)
const marca = (n) => `${Math.floor(n / 60)}:${String(Math.floor(n % 60)).padStart(2, '0')}`;   // cómo se escribe un punto de la escala
const CORREO = 'pan@tahonaelvira.example';

// Dónde estamos ahora mismo en esa escala
const hoy = new Date();
const AHORA = hoy.getHours() * 60 + hoy.getMinutes();
const LUNES = 1;
const PUERTA = 6 * 60;                   // el horno empieza antes de que se pueda entrar
const abierto = hoy.getDay() !== LUNES && AHORA < HASTA;
const siguiente = new Date(hoy);
if (!abierto) do siguiente.setDate(siguiente.getDate() + 1); while (siguiente.getDay() === LUNES);
const manana = new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate() + 1);
const cuando = abierto ? 'hoy' : (siguiente.toDateString() === manana.toDateString() ? 'mañana' : `el ${siguiente.toLocaleDateString('es', { weekday: 'long' })}`);
const lapso = (min) => (min < 60 ? `${min} min` : `${Math.floor(min / 60)} h${min % 60 ? ` ${min % 60} min` : ''}`);

// en: su punto de la escala. dura: hasta cuándo queda. dibujo: el nombre de uno de dibujos.js. con: el nombre con su artículo.
const COSAS = [
  { id: 'hogaza', uno: 'hogaza', varios: 'hogazas', nombre: 'Hogaza de centeno', con: 'la hogaza de centeno', en: 350, dura: 400, precio: 4.2, dibujo: 'hogaza', texto: 'Lleva fermentando desde ayer a mediodía. Aguanta cinco días envuelta en un paño.' },
  { id: 'barra', uno: 'barra', varios: 'barras', nombre: 'Barra de la primera', con: 'la barra de la primera', en: 405, dura: 150, precio: 1.3, dibujo: 'barra', texto: 'La que baja a buscar medio barrio en zapatillas.' },
  { id: 'cruasan', uno: 'cruasán', varios: 'cruasanes', nombre: 'Cruasán', con: 'el cruasán', en: 460, dura: 130, precio: 1.8, dibujo: 'cruasan', texto: 'Solo mantequilla. Hacemos sesenta y no hacemos más.' },
  { id: 'bollos', uno: 'bollo', varios: 'bollos', nombre: 'Bollos de leche', con: 'los bollos de leche', plural: true, en: 520, dura: 220, precio: 1.1, dibujo: 'bollos', texto: 'Para el recreo. Si vienes con niños, pide el de la punta.' },
  { id: 'empanada', uno: 'empanada', varios: 'empanadas', nombre: 'Empanada de bonito', con: 'la empanada de bonito', en: 610, dura: 170, precio: 14, dibujo: 'empanada', texto: 'Entera, para cuatro. La cebolla se pocha tres horas, por eso no sale antes.' },
  { id: 'segunda', uno: 'barra de la segunda', varios: 'barras de la segunda', nombre: 'Barra de la segunda', con: 'la barra de la segunda', en: 690, dura: 140, precio: 1.3, dibujo: 'barra', texto: 'La misma masa, a tiempo para comer.' },
  { id: 'torta', uno: 'torta', varios: 'tortas', nombre: 'Torta de aceite', con: 'la torta de aceite', en: 765, dura: 75, precio: 2.4, dibujo: 'torta', texto: 'Se cuece con el horno ya bajando. Anís, ajonjolí y nada más.' },
];

// Cómo está cada cosa en este momento. clase: 'espera' (aún no), 'reciente' (ahora mismo), 'queda' o 'fuera' (ya no se puede pedir).
function estado(p) {
  const v = (uno, varios) => (p.plural ? varios : uno);
  if (!abierto) return { clase: 'espera', frase: `${v('Sale', 'Salen')} ${cuando} a las ${marca(p.en)}` };
  const hace = AHORA - p.en;
  if (hace < 0) return { clase: 'espera', frase: `${v('Sale', 'Salen')} en ${lapso(-hace)}` };
  if (hace < 30) return { clase: 'reciente', frase: `Del horno ahora mismo, todavía ${v('quema', 'queman')}` };
  if (hace < p.dura) return { clase: 'queda', frase: `${v('Queda. Lleva', 'Quedan. Llevan')} ${lapso(hace)} fuera del horno` };
  return { clase: 'fuera', frase: `${v('Se acabó', 'Se acabaron')} por hoy` };
}

// La primera frase dice lo único que importa al llegar: qué hay en este momento. ir: a qué cosa lleva el botón.
function portada() {
  const quemando = COSAS.find((p) => estado(p).clase === 'reciente');
  const proxima = COSAS.find((p) => estado(p).clase === 'espera');
  const ultima = abierto ? [...COSAS].reverse().find((p) => p.en <= AHORA && estado(p).clase !== 'fuera') : null;
  if (!abierto || AHORA < COSAS[0].en) {
    return { titulo: `El primer pan sale ${cuando} a las ${marca(COSAS[0].en)}`, detalle: 'Baja por la mañana y aparta lo que quieras. Te lo guardamos con tu nombre.', boton: 'Ver la mañana', ir: COSAS[0].id };
  }
  return {
    titulo: quemando ? `${quemando.nombre}, del horno ahora mismo` : `Son las ${marca(AHORA)} y queda pan`,
    detalle: proxima ? `Lo siguiente ${proxima.plural ? 'son' : 'es'} ${proxima.con}, a las ${marca(proxima.en)}.` : 'Ya ha salido todo. Lo que ves es lo que queda.',
    boton: ultima ? 'Ver lo último que ha salido' : 'Ver la mañana',
    ir: (ultima || COSAS[0]).id,
  };
}

// Lo que se dice al apartar. lista: «2 hogazas y 1 barra». cosas: las elegidas.
const recogida = (cosas) => marca(Math.max(...cosas.map((p) => p.en), PUERTA, abierto ? AHORA : 0));
// Lo que hay que preguntar al pedir, además de lo que ya se pregunta. Lo que va con «si» solo sale al marcarlo:
// [{ si: 'Es para regalar', pide: ['Para quién es', 'Qué ponemos en la tarjeta'] }, { pide: ['A qué dirección lo llevamos'] }]
const PREGUNTAS = [];
const TEXTOS = {
  resumen: (lista, total, cosas) => `${lista}: ${total}. Está todo listo ${cuando} a las ${recogida(cosas)}.`,
  tope: 'Más de doce iguales se encargan en la tienda.',
  asunto: (nombre) => `Pan para ${nombre}`,
  mensaje: (nombre, lista, cosas) => `Hola, soy ${nombre}. ¿Me guardáis ${lista}? Paso ${cuando} desde las ${recogida(cosas)}.`,
  hecho: (nombre) => `Se abre tu correo con el encargo escrito, ${nombre}. Envíalo y lo apartamos.`,
};
