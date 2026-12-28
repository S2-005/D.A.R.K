// Lo propio de este negocio: la frase, sus opciones y qué se responde. guion.js solo sabe moverlo.
// Los huecos de la frase: tres o cuatro, los que de verdad cambian la respuesta, cada uno con sus opciones. Ni el día ni la hora: se eligen debajo, entre los ratos libres. Cada texto lleva su artículo o su preposición si hace falta: la frase tiene que sonar bien en voz alta con cualquiera de ellos. «peso» suma urgencia. mientras: qué hacer entretanto. salvo: con qué opciones del primer hueco no tiene sentido.
const HUECOS = {
  animal: [
    { id: 'perro', texto: 'perro' }, { id: 'gato', texto: 'gato' }, { id: 'conejo', texto: 'conejo' }, { id: 'tortuga', texto: 'tortuga' },
  ],
  sintoma: [
    { id: 'rasca', texto: 'se rasca sin parar', peso: 0, salvo: ['tortuga'], mientras: 'No le pongas cremas tuyas. Mira si tiene heridas y hazles una foto.' },
    { id: 'cojea', texto: 'apoya mal una pata', peso: 1, mientras: 'Que no salte ni corra, y nada de antiinflamatorios de personas.' },
    { id: 'come', texto: 'no quiere comer', peso: 1, mientras: 'Ofrécele agua a menudo y apunta cuándo comió por última vez.' },
    { id: 'respira', texto: 'respira con dificultad', peso: 3, mientras: 'Llévalo tranquilo y sin apretarle el cuello ni el pecho.' },
  ],
  tiempo: [
    { id: 'rato', texto: 'hace un rato', peso: 0 }, { id: 'ayer', texto: 'ayer', peso: 1 }, { id: 'dias', texto: 'hace varios días', peso: 2 },
  ],
};
const EMPIEZA = { animal: 'perro', sintoma: 'rasca', tiempo: 'rato' };
// La frase entera. hueco(cuál, pregunta que lo explica) pone el desplegable en su sitio.
const FRASE = (hueco) => `Mi ${hueco('animal', 'Qué animal es')} ${hueco('sintoma', 'Qué le pasa')} desde ${hueco('tiempo', 'Desde cuándo')}`;

// La respuesta: [nivel, motivo]. Los niveles son 'calma', 'pronto' y 'ya'. peso: la suma de lo elegido.
function valorar({ animal, sintoma }, peso) {
  if (sintoma === 'respira') return ['ya', 'Cuando cuesta respirar, los minutos cuentan.'];
  if (animal === 'conejo' && sintoma === 'come') return ['ya', 'A un conejo se le para el intestino si pasa medio día sin comer.'];
  if (peso >= 2) return ['pronto', 'No parece una urgencia, pero conviene verlo antes de que vaya a más.'];
  return ['calma', 'Con lo que cuentas no corre prisa. Si cambia algo, vuelve a esta frase.'];
}
// Lo que se lee en grande con cada nivel. h: las próximas horas libres; decirDia(h[0]) dice cuándo es la primera.
const TITULOS = {
  ya: () => 'Ven ahora mismo',
  pronto: (h) => `Tráelo ${decirDia(h[0])}`,
  calma: () => 'Puede esperar unos días',
};
// Lo que hay que preguntar al pedir, además de lo que ya se pregunta. Lo que va con «si» solo sale al marcarlo:
// [{ si: 'Es para regalar', pide: ['Para quién es', 'Qué ponemos en la tarjeta'] }, { pide: ['A qué dirección lo llevamos'] }]
const PREGUNTAS = [];
const TEXTOS = {
  falta: { titulo: 'Elige qué le pasa', motivo: 'Lo que habías elegido no vale para este animal. Toca el hueco.', hueco: '¿qué le pasa?' },
  ya: 'Entra por la puerta lateral, sin cita. Avísanos y lo tenemos todo preparado.',
  llamar: (telefono) => `Llamar al ${telefono}`,
  avisar: 'Avisar de que voy',                    // manda aviso con la frase; sin esto no sale el botón
  aviso: (frase) => `Voy para allá ahora mismo. ${frase}`,
  huecos: 'Huecos libres',
  nombre: '¿Cómo se llama?',
  pedir: 'Pedir cita',
  asunto: (nombre) => `Cita para ${nombre}`,
  mensaje: (nombre, frase, cuando) => `${frase} Se llama ${nombre}.\n\nMe viene bien ${cuando}.`,
  hecho: 'Se abre tu correo con la frase y la hora. Envíalo y te confirmamos.',
};
const CORREO = 'citas@cuatromasuno.example';
const TELEFONO = '960 000 000';                // si no hay, déjalo vacío y no sale el botón
// Cuándo está abierto: día de la semana (0 es domingo) y hora.
const FIESTAS = ['1/1', '6/1', '1/5', '15/8', '12/10', '1/11', '6/12', '8/12', '25/12'];
const abre = (dia, h) => (dia === 6 ? h >= 10 && h < 14 : dia !== 0 && h >= 9 && h < 20);
// El dibujo grande que cambia con lo elegido: para cada opción de un hueco, el nombre de uno de dibujos.js.
const personaje = (e) => dibujo({ perro: 'perro', gato: 'gato', conejo: 'conejo', tortuga: 'tortuga' }[e.animal]);
