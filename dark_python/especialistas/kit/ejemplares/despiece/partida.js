// Lo propio de este negocio: textos y precios. guion.js solo sabe moverlo.
// Si la persona dijo cuáles tiene, esas y ninguna más, aunque sean tres; si no, entre cinco y nueve piezas. Cada una es un servicio o un producto. sintoma: lo que nota el cliente. trabajo: lo que se le hace. minutos: solo si al cliente le importa cuánto se tarda en cada una; si no, se quita.
// dibujo: el nombre de uno de dibujos.js; la pieza se coloca sola en el banco.
const PIEZAS = [
  { id: 'rueda', nombre: 'Ruedas', dibujo: 'rueda', precio: 22, minutos: 40, sintoma: 'Rozan en un punto cada vuelta, o la bici culea al frenar.', trabajo: 'Las centramos en el potro y miramos si el buje tiene juego.' },
  { id: 'cadena', nombre: 'Cadena', dibujo: 'cadena', precio: 38, minutos: 45, sintoma: 'Salta al pedalear con fuerza o cruje aunque la engrases.', trabajo: 'Medimos el desgaste y cambiamos cadena y piñones a la vez.' },
  { id: 'frenos', nombre: 'Frenos', dibujo: 'disco_de_freno', precio: 24, minutos: 30, sintoma: 'Chillan, o tienes que apretar la maneta hasta el puño.', trabajo: 'Cambiamos pastillas y cables, y ajustamos el tacto a tu mano.' },
  { id: 'manillar', nombre: 'Manillar', dibujo: 'manillar', precio: 20, minutos: 35, sintoma: 'Se te duermen las manos o los cables van duros.', trabajo: 'Ponemos cinta nueva y buscamos la altura que descarga las muñecas.' },
  { id: 'sillin', nombre: 'Sillín', dibujo: 'sillin', precio: 12, minutos: 20, sintoma: 'Se baja solo, o te duelen las rodillas al volver a casa.', trabajo: 'Ajustamos altura e inclinación contigo encima.' },
  { id: 'pedales', nombre: 'Pedales', dibujo: 'pedal', precio: 34, minutos: 60, sintoma: 'Notas un golpe siempre con el mismo pie.', trabajo: 'Cambiamos el eje si tiene juego y apretamos las bielas.' },
];
// Si lo elegido por separado cuesta más que esto, se cobra esto. Con null no hay precio cerrado.
const COMPLETO = { precio: 95, minutos: 180 };
// Los próximos cinco días que se puede venir. dia: 0 es domingo. FIESTAS: los días sueltos que se cierra, «día/mes».
// VARIAS: true si tiene sentido pedir más de una de cada (rosas, pasteles); false si no (nadie centra dos veces la misma rueda).
const VARIAS = false;
const FIESTAS = ['1/1', '25/12'];
const abre = (dia) => dia >= 2;
// A qué horas se puede reservar: ['9:00', '9:45', …]. Vacía si solo hace falta el día (se deja la bici y ya se avisa); una barbería o una consulta sí la llevan.
const HORAS = [];
// Lo que hay que preguntar al pedir, además de lo que ya se pregunta. Lo que va con «si» solo sale al marcarlo:
// [{ si: 'Es para regalar', pide: ['Para quién es', 'Qué ponemos en la tarjeta'] }, { pide: ['A qué dirección lo llevamos'] }]
const PREGUNTAS = [];
const TEXTOS = {
  junta: 'Recogido',
  abierta: 'A la vista',
  anadir: 'Añadir a la hoja',
  quitar: 'Quitar de la hoja',
  vacia: 'vacía',
  cuantos: (n) => `${n} ${n === 1 ? 'trabajo' : 'trabajos'}`,
  total: (precio, tiempo) => `${precio}${tiempo ? ` y ${tiempo} de banco` : ''}`,
  consejo: (suelto, completo) => `Suelto, ${suelto}. La revisión completa cuesta ${completo}, así que te cobramos esa.`,
  asunto: 'Cita para mi bici',
  mensaje: (nombre, dia, lista, total) => `Hola, soy ${nombre}. Llevo la bici el ${dia}.\n\n${lista}\n\nTotal de la hoja: ${total}`,
  // hecho: lo que pasa de verdad. Se abre el correo de la persona con todo escrito y es ella quien lo envía: no prometas otra cosa.
  hecho: 'Se abre tu correo con la hoja escrita. Envíalo y te confirmamos la hora.',
};
const CORREO = 'taller@pinonlibre.example';
