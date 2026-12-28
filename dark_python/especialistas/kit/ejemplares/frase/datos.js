// Lo propio de este negocio: textos, precios y dibujos. guion.js solo sabe moverlo.
// Los huecos de la frase, cada uno con sus opciones. «peso» suma urgencia; las reglas de valorar mandan sobre la suma.
// salvo: con qué opciones del primer hueco no tiene sentido. mientras: qué hacer entretanto.
const HUECOS = {
  animal: [
    { id: 'perro', texto: 'perro' }, { id: 'gato', texto: 'gato' }, { id: 'conejo', texto: 'conejo' }, { id: 'loro', texto: 'loro' },
  ],
  sintoma: [
    { id: 'rasca', texto: 'se rasca sin parar', peso: 0, mientras: 'No le pongas cremas tuyas: pueden ser tóxicas para él. Mira si tiene calvas o heridas y hazles una foto.' },
    { id: 'cojea', texto: 'apoya mal una pata', peso: 1, mientras: 'Que no salte ni corra. No le des antiinflamatorios de personas, son tóxicos para él.' },
    { id: 'come', texto: 'no quiere comer', peso: 1, mientras: 'Ofrécele agua a menudo y apunta cuándo comió por última vez y qué era.' },
    { id: 'vomita', texto: 'vomita', peso: 1, salvo: ['conejo'], mientras: 'Retira la comida unas horas y deja agua en poca cantidad. Hazle una foto a lo que devuelva.' },
    { id: 'orina', texto: 'no consigue orinar', peso: 3, salvo: ['loro'], mientras: 'No le aprietes la barriga y no esperes a mañana para ver si se le pasa.' },
    { id: 'toxico', texto: 'puede estar intoxicado', peso: 3, mientras: 'No le provoques el vómito. Trae el envase o una foto de lo que se ha comido.' },
    { id: 'respira', texto: 'respira con dificultad', peso: 3, mientras: 'Llévalo tranquilo, sin apretarle el cuello ni el pecho y con las ventanillas abiertas.' },
  ],
  tiempo: [
    { id: 'rato', texto: 'hace un rato', peso: 0 }, { id: 'ayer', texto: 'ayer', peso: 1 }, { id: 'dias', texto: 'hace varios días', peso: 2 },
  ],
  animo: [
    { id: 'bien', texto: 'animado', peso: 0 }, { id: 'flojo', texto: 'más parado de lo normal', peso: 1 }, { id: 'mal', texto: 'muy decaído', peso: 3 },
  ],
};
const EMPIEZA = { animal: 'perro', sintoma: 'rasca', tiempo: 'rato', animo: 'bien' };
// La frase entera. hueco(cuál, pregunta que lo explica) pone el desplegable en su sitio.
const FRASE = (hueco) => `Mi ${hueco('animal', 'Qué animal es')} ${hueco('sintoma', 'Qué le pasa')} desde ${hueco('tiempo', 'Desde cuándo')} y está ${hueco('animo', 'Cómo lo ves')}`;

// La respuesta: [nivel, motivo]. Los niveles son 'calma' (mesa verde), 'pronto' (amarilla) y 'ya' (roja). peso: la suma de lo elegido.
function valorar({ animal, sintoma, tiempo, animo }, peso) {
  if (sintoma === 'respira') return ['ya', 'Cuando cuesta respirar, los minutos cuentan.'];
  if (sintoma === 'orina') return ['ya', animal === 'gato' ? 'En un gato puede ser un tapón en la uretra, y en un día se vuelve muy grave.' : 'Si la orina no sale, los riñones sufren en pocas horas.'];
  if (sintoma === 'toxico') return ['ya', 'Con un tóxico importa actuar antes de que lo absorba, aunque ahora lo veas bien.'];
  if (animal === 'conejo' && sintoma === 'come') return ['ya', 'A un conejo se le para el intestino si pasa medio día sin comer.'];
  if (animal === 'gato' && sintoma === 'come' && tiempo === 'dias') return ['ya', 'A un gato que pasa días sin comer se le daña el hígado, aunque parezca animado.'];
  if (animal === 'loro' && (sintoma === 'come' || animo !== 'bien')) return ['ya', 'Las aves disimulan. Cuando se les nota, suelen llevar tiempo enfermas.'];
  if (animo === 'mal') return ['ya', 'El síntoma podría esperar, pero que esté tan decaído no.'];
  if (peso >= 2) return ['pronto', tiempo === 'dias' ? 'Lleva demasiados días como para que se pase solo.' : 'No parece una urgencia, pero conviene verlo antes de que vaya a más.'];
  return ['calma', 'Con lo que cuentas no corre prisa. Si cambia algo, vuelve a esta frase.'];
}
// Lo que se lee en grande con cada nivel. h: las próximas horas libres.
const TITULOS = {
  ya: () => 'Ven ahora mismo',
  pronto: (h) => `Tráelo ${decirDia(h[0])}`,
  calma: () => 'Puede esperar unos días',
};
// Lo que hay que preguntar al pedir, además de lo que ya se pregunta. Lo que va con «si» solo sale al marcarlo:
// [{ si: 'Es para regalar', pide: ['Para quién es', 'Qué ponemos en la tarjeta'] }, { pide: ['A qué dirección lo llevamos'] }]
const PREGUNTAS = [];
const TEXTOS = {
  falta: { titulo: 'Elige qué le pasa', motivo: 'Lo que habías elegido no vale para este animal. Toca el hueco y cuéntanos qué ves.', hueco: '¿qué le pasa?' },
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

// Quién asoma por detrás de la mesa según lo elegido. Puede ser un dibujo de dibujos.js: const personaje = (e) => dibujo('navaja');
const ojo = (x, y, r) => `<circle class="claro" cx="${x}" cy="${y}" r="${r}"/><circle class="pelo pupila" cx="${x}" cy="${y}" r="${r * 0.52}"/><rect class="parpado" x="${x - r - 2}" y="${y - r - 2}" width="${r * 2 + 4}" height="${r * 2 + 4}"/>`;
const PACIENTES = {
  perro: `<path class="pelo" d="M176 330Q168 118 300 112Q432 118 424 330Z"/><path class="pelo" d="M196 158Q104 132 84 238Q88 304 146 292Q186 250 206 188ZM404 158Q496 132 516 238Q512 304 454 292Q414 250 394 188Z"/>${ojo(250, 206, 23)}${ojo(350, 206, 23)}<ellipse class="claro" cx="300" cy="262" rx="33" ry="22"/><path class="trazo" d="M300 284V310"/>`,
  gato: `<path class="pelo" d="M160 330Q152 210 172 82L252 140Q300 126 348 140L428 82Q448 210 440 330Z"/>${ojo(242, 218, 27)}${ojo(358, 218, 27)}<path class="claro" d="M284 262h32l-16 18Z"/><path class="trazo" d="M300 282Q286 304 268 296M300 282Q314 304 332 296"/><path class="bigote" d="M148 258L66 240M148 280L62 284M452 258L534 240M452 280L538 284"/>`,
  conejo: `<path class="pelo" d="M184 330Q176 172 300 166Q424 172 416 330Z"/><path class="pelo" d="M226 190Q172 -6 226 -26Q282 -10 284 178ZM374 190Q444 26 404 -8Q344 -14 316 178Z"/>${ojo(236, 240, 20)}${ojo(364, 240, 20)}<path class="claro" d="M282 268h36l-18 16Z"/><path class="trazo" d="M300 286V304"/>`,
  loro: `<path class="pelo" d="M188 330Q164 96 300 92Q436 96 412 330Z"/><path class="pelo" d="M282 104Q236 34 276 22Q290 60 300 98Q306 34 344 36Q342 78 320 108Z"/>${ojo(238, 204, 25)}${ojo(362, 204, 25)}<path class="claro" d="M262 216Q300 194 338 216Q340 282 300 318Q286 270 262 216Z"/><path d="M276 238Q300 228 326 238" fill="none" stroke="var(--tinta)" stroke-width="6" stroke-linecap="round"/>`,
};
const personaje = (e) => `<g class="cabeza">${PACIENTES[e.animal]}</g>`;
