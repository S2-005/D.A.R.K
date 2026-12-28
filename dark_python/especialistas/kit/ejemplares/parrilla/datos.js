// Todo lo de este negocio: quién, dónde, cuándo y qué dice cada botón. guion.js solo sabe moverlo.
// Sirve para lo que pasa a la vez en varios sitios: un festival, las clases de un gimnasio, las charlas de un congreso, una cartelera.
const TITULO = 'Tres Noches, cantera de Alcor';
const EMPIEZA = 18;                                // a qué hora cuenta el minuto 0
// pases: [nombre, número de escenario, minuto en que empieza, cuánto dura]. Si lo que se reserva es el sitio (una sala, una pista), el nombre es el
// del sitio y se repite en cada hora: no se inventa uno para cada una.
const ESCENARIOS = ['La Grúa', 'El Pozo', 'Olivar'];
const DIAS = [
  { dia: 'Jueves', fecha: 8, pases: [['Marea Baja', 0, 150, 75], ['Los Tendidos', 0, 270, 90], ['Caballo Loco', 0, 420, 90], ['Ruido Vecinal', 1, 60, 50], ['Mano Izquierda', 1, 180, 60], ['Faro Once', 1, 300, 75], ['Turbina', 1, 450, 120], ['Nélida Paz', 2, 30, 60], ['Coro de Alcor', 2, 120, 50], ['Tito Lerma', 2, 230, 60], ['Grillos', 2, 350, 70]] },
  { dia: 'Viernes', fecha: 9, pases: [['Pan y Cielo', 0, 120, 60], ['Verbena Eléctrica', 0, 240, 90], ['Ova', 0, 390, 100], ['Las Primas', 1, 40, 50], ['Hormigón', 1, 150, 60], ['Tía Carmen', 1, 280, 60], ['Bajo Cero', 1, 440, 130], ['Julia Sanz', 2, 20, 50], ['Tres al Cuarto', 2, 110, 60], ['Lobo Manso', 2, 220, 70], ['Radio Pirata', 2, 360, 80]] },
  { dia: 'Sábado', fecha: 10, pases: [['Siete Leguas', 0, 140, 70], ['Gris Perla', 0, 260, 80], ['La Tremenda', 0, 400, 110], ['Pólvora', 1, 50, 50], ['Ana y el Resto', 1, 170, 60], ['Kilómetro Cero', 1, 310, 70], ['Fin de Obra', 1, 470, 120], ['Abuelo Dub', 2, 40, 60], ['Las Diez y Pico', 2, 140, 50], ['Cal Viva', 2, 240, 60], ['Bengala', 2, 370, 80]] },
];
const ANDAR = 8;                                   // minutos entre escenarios
const fecha = (d) => `${d.dia} ${d.fecha}`;         // lo que pone el botón de cada día
// Lo que cuesta ir uno, dos o tres días. Si se paga cada cosa que se elige (una clase, una sala, una pista), lo que cuestan una, dos y tres, y precio
// empieza así: «Una clase, …». La página ve por esa palabra qué tiene que contar. Vacía ([]) si no se dicen precios.
const TARIFA = [38, 66, 84];
const precio = (dias) => (dias ? `${['Una noche', 'Dos noches', 'Las tres noches'][dias - 1]}, ${dinero(TARIFA[dias - 1])}` : `Una noche, ${dinero(TARIFA[0])}. Dos, ${dinero(TARIFA[1])}. Las tres, ${dinero(TARIFA[2])}`);
// Lo que hay que preguntar al pedir, además de lo que ya se pregunta. Lo que va con «si» solo sale al marcarlo:
// [{ si: 'Es para regalar', pide: ['Para quién es', 'Qué ponemos en la tarjeta'] }, { pide: ['A qué dirección lo llevamos'] }]
const PREGUNTAS = [];
const TEXTOS = {
  sePisan: (a, b, rato) => `${a} y ${b} se pisan ${rato}.`,
  tarde: (a, b, rato) => `Llegas ${rato} tarde a ${b}: desde ${a} hay ${ANDAR} andando.`,
  masChoques: (n) => `Y otros ${n} choques, marcados con rayas.`,
  bien: (dia, desde, hasta) => `${dia}: empiezas ${desde} y acabas ${hasta}. No se pisa nada.`,
  pedir: 'Pedir entradas',
  pedirPara: (dias) => `Pedir entradas para el ${dias}`,
  asunto: 'Entradas para Tres Noches',
  cuantas: (n) => (n === 1 ? 'Una entrada' : `${n} entradas`),
  mensaje: (dias, n) => (dias ? `Hola, quiero ${n === 1 ? 'una entrada' : `${n} entradas`} para el ${dias}.` : `Hola, quiero ${n === 1 ? 'una entrada' : `${n} entradas`}. ¿Para qué noches quedan?`),
};
const CORREO = 'entradas@tresnoches.example';
