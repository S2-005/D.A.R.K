// Lo propio de este negocio: textos, precios y dibujos. guion.js solo sabe moverlo.
function rueda(x, y) {
  const radios = Array.from({ length: 28 }, (_, i) => {
    const a = (i / 28) * Math.PI * 2;
    const b = a + (i % 2 ? 0.5 : -0.5);
    return `M${(x + Math.cos(b) * 13).toFixed(1)} ${(y + Math.sin(b) * 13).toFixed(1)}L${(x + Math.cos(a) * 134).toFixed(1)} ${(y + Math.sin(a) * 134).toFixed(1)}`;
  }).join('');
  return `<circle class="zona" cx="${x}" cy="${y}" r="150"/>
    <g class="gira" data-centro="${x} ${y}">
      <circle class="linea" cx="${x}" cy="${y}" r="143" stroke-width="13"/>
      <circle class="linea" cx="${x}" cy="${y}" r="131" stroke-width="3"/>
      <path class="linea" d="${radios}" stroke-width="1.6"/>
      <circle class="masa" cx="${x}" cy="${y}" r="14"/>
    </g>`;
}
// Cada pieza es un servicio. sintoma: lo que nota el cliente. trabajo: lo que se le hace. minutos: si no se sabe, se quita.
// dibujo: lo normal es el nombre de uno de dibujos.js, y entonces la pieza se coloca sola en el banco.
// Aquí van dibujadas a mano en un lienzo de 1200 x 700, y por eso dicen hacia dónde salen y dónde va su rótulo.
const PIEZAS = [
  {
    id: 'rueda-trasera', nombre: 'Rueda trasera', sale: [-215, 40], rotulo: [155, 668, 'middle'],
    dibujo: rueda(370, 440), precio: 22, minutos: 40,
    sintoma: 'Roza en un punto cada vuelta, o notas que la bici culea al frenar.',
    trabajo: 'La centramos en el potro, igualamos la tensión de los radios y miramos si el buje tiene juego.',
  },
  {
    id: 'cadena', nombre: 'Cadena y piñones', sale: [-20, 122], rotulo: [452, 664, 'middle'],
    dibujo: `<rect class="zona" x="340" y="396" width="280" height="118"/>
      <path class="linea" d="M370 414L565 403A52 52 0 0 1 565 507L370 466A26 26 0 0 1 370 414Z" stroke-width="7" stroke-dasharray="1 9"/>
      <circle class="linea" cx="370" cy="440" r="19" stroke-width="8" stroke-dasharray="5 4"/>`,
    precio: 38, minutos: 45,
    sintoma: 'Salta al pedalear con fuerza, cruje aunque la engrases o el cambio va cuando quiere.',
    trabajo: 'Medimos el desgaste. Si pasa del 0,75 % cambiamos cadena y piñones a la vez, y ajustamos el cambio.',
  },
  {
    id: 'rueda-delantera', nombre: 'Rueda delantera', sale: [215, 40], rotulo: [1045, 668, 'middle'],
    dibujo: rueda(830, 440), precio: 18, minutos: 30,
    sintoma: 'El manillar tiembla cuesta abajo o la rueda pierde aire de un día para otro.',
    trabajo: 'Buscamos el pinchazo en agua, revisamos la cubierta por dentro y dejamos la llanta centrada.',
  },
  {
    id: 'horquilla', nombre: 'Dirección', sale: [38, 48], rotulo: [838, 306, 'start'],
    dibujo: `<rect class="zona" x="735" y="225" width="110" height="220"/>
      <path class="linea" d="M748 232L761 288" stroke-width="8"/>
      <path class="linea" d="M752 292L772 286" stroke-width="16"/>
      <path class="linea" d="M763 292L776 328Q796 402 830 440" stroke-width="12"/>`,
    precio: 26, minutos: 50,
    sintoma: 'Oyes un clac al frenar delante, o el manillar se queda clavado en el centro.',
    trabajo: 'Desmontamos la horquilla, limpiamos los rodamientos, los engrasamos y quitamos la holgura.',
  },
  {
    id: 'cuadro', nombre: 'Cuadro', sale: [0, 0], rotulo: [628, 335, 'middle'],
    dibujo: `<path class="zona" d="M370 440L515 245L745 225L762 288L565 455Z"/>
      <path class="linea" d="M515 245L742 236M565 455L760 282M565 455L511 225M740 218L761 288" stroke-width="15"/>
      <path class="linea" d="M370 440L565 455M370 440L515 250" stroke-width="8"/>`,
    precio: 45, minutos: 90,
    sintoma: 'Un crujido que no sabes de dónde viene, o un golpe después de una caída.',
    trabajo: 'Comprobamos la alineación, buscamos grietas en las soldaduras y apretamos cada tornillo a su par.',
  },
  {
    id: 'frenos', nombre: 'Frenos', sale: [-160, -78], rotulo: [262, 246, 'end'],
    dibujo: `<rect class="zona" x="425" y="286" width="68" height="70"/>
      <path class="linea" d="M448 296Q476 292 478 316L474 340M448 296Q432 306 436 338" stroke-width="8"/>
      <path class="linea" d="M466 344h16M428 342h16" stroke-width="10"/>
      <circle class="masa" cx="449" cy="297" r="7"/>`,
    precio: 24, minutos: 30,
    sintoma: 'Chillan, tienes que apretar la maneta hasta el puño o frenan a tirones.',
    trabajo: 'Cambiamos las zapatas y los cables, limpiamos la llanta y ajustamos el tacto a tu mano.',
  },
  {
    id: 'pedalier', nombre: 'Pedales y bielas', sale: [112, 148], rotulo: [677, 692, 'middle'],
    dibujo: `<circle class="zona" cx="565" cy="455" r="84"/>
      <circle class="linea" cx="565" cy="455" r="45" stroke-width="7" stroke-dasharray="6 3"/>
      <path class="linea" d="M565 455L537 422M565 455L600 430M565 455L592 488M565 455L545 495" stroke-width="5"/>
      <path class="linea" d="M565 455L638 482M565 455L492 428" stroke-width="11"/>
      <path class="linea" d="M622 482h34M474 428h34" stroke-width="13"/>`,
    precio: 34, minutos: 60,
    sintoma: 'Notas un golpe en el mismo punto de cada pedalada, siempre con el mismo pie.',
    trabajo: 'Cambiamos el eje de pedalier si tiene juego y apretamos las bielas con llave dinamométrica.',
  },
  {
    id: 'sillin', nombre: 'Sillín', sale: [-62, -98], rotulo: [352, 96, 'end'],
    dibujo: `<rect class="zona" x="432" y="160" width="132" height="84"/>
      <path class="linea" d="M505 190L514 240" stroke-width="10"/>
      <path class="masa" d="M438 180Q478 162 520 172L562 178Q560 192 528 190Q486 190 456 200Q432 200 438 180Z"/>`,
    precio: 12, minutos: 20,
    sintoma: 'Se baja solo, cruje al sentarte o te duelen las rodillas al volver a casa.',
    trabajo: 'Ajustamos altura, inclinación y retroceso contigo encima, y engrasamos la tija para que no se suelde.',
  },
  {
    id: 'manillar', nombre: 'Manillar', sale: [62, -104], rotulo: [946, 122, 'start'],
    dibujo: `<rect class="zona" x="732" y="172" width="142" height="104"/>
      <path class="linea" d="M744 218L772 194H816Q848 196 848 230Q848 262 808 262H786" stroke-width="10"/>
      <path class="linea" d="M836 196Q848 180 860 192Q868 212 856 246" stroke-width="7"/>`,
    precio: 20, minutos: 35,
    sintoma: 'La cinta está despegada, se te duermen las manos o los cables van duros.',
    trabajo: 'Ponemos cinta nueva, cambiamos fundas y cables, y buscamos la altura que descarga las muñecas.',
  },
];
// Si lo elegido por separado cuesta más que esto, se cobra esto. Con null no hay precio cerrado.
const COMPLETO = { precio: 95, minutos: 180 };
// Los próximos cinco días que se puede venir (martes a sábado, sin fiestas).
// VARIAS: true si tiene sentido pedir más de una de cada (rosas, pasteles); false si no (nadie centra dos veces la misma rueda).
const VARIAS = false;
const FIESTAS = ['1/1', '6/1', '1/5', '15/8', '12/10', '1/11', '6/12', '8/12', '25/12'];
const abre = (dia) => dia >= 2;
// A qué horas se puede reservar: ['9:00', '9:45', …]. Vacía si solo hace falta el día (se deja la bici y ya se avisa); una barbería o una consulta sí la llevan.
const HORAS = [];
// Lo que hay que preguntar al pedir, además de lo que ya se pregunta. Lo que va con «si» solo sale al marcarlo:
// [{ si: 'Es para regalar', pide: ['Para quién es', 'Qué ponemos en la tarjeta'] }, { pide: ['A qué dirección lo llevamos'] }]
const PREGUNTAS = [];
const TEXTOS = {
  junta: 'Montada',
  abierta: 'En piezas',
  anadir: 'Añadir a la hoja',
  quitar: 'Quitar de la hoja',
  vacia: 'vacía',
  cuantos: (n) => `${n} ${n === 1 ? 'trabajo' : 'trabajos'}`,
  total: (precio, tiempo) => `${precio}${tiempo ? ` y ${tiempo} de banco` : ''}`,
  consejo: (suelto, completo) => `Suelto, ${suelto}. La revisión completa cuesta ${completo} e incluye todas las piezas, así que te cobramos esa.`,
  asunto: 'Cita para mi bici',
  mensaje: (nombre, dia, lista, total) => `Hola, soy ${nombre}. Llevo la bici el ${dia}.\n\n${lista}\n\nTotal de la hoja: ${total}`,
  // hecho: lo que pasa de verdad. Se abre el correo de la persona con todo escrito y es ella quien lo envía: no prometas otra cosa.
  hecho: 'Se abre tu correo con la hoja escrita. Envíalo y te confirmamos la hora el mismo día.',
};
const CORREO = 'taller@pinonlibre.example';
