// Lo propio de este negocio: la carta, los precios y los textos. guion.js solo sabe moverlo.
// Si la persona dijo cuáles tiene, esas y ninguna más, aunque sean tres; si no, entre diez y veinticuatro cosas, en dos a cinco apartados. nombre: corto, se lee en letra gigante. dice: qué trae y cómo se hace, en una frase.
// lleva: lo que alguien puede no poder tomar (gluten, leche…); si no viene al caso, se quita en todas. cunde: a cuántas personas les llega una; una tapa, 0.5. Si no es comida, se quita en todas.
// dibujo: el nombre de uno de dibujos.js.
const CARTA = [
  { nombre: 'De la barra', platos: [
    { nombre: 'Aceitunas partidas', precio: 3, dibujo: 'aceitunas', cunde: 0.25, dice: 'Aliñadas aquí con tomillo y piel de naranja.' },
    { nombre: 'Pan con tomate', precio: 4, dibujo: 'tostada', cunde: 0.5, lleva: ['gluten'], dice: 'Dos rebanadas a la brasa, el tomate rallado al momento.' },
    { nombre: 'Tortilla', precio: 7, dibujo: 'tortilla', cunde: 0.75, lleva: ['huevo'], dice: 'Con cebolla y poco cuajada. Sale cada media hora.' },
    { nombre: 'Queso viejo', precio: 11, dibujo: 'queso', cunde: 0.75, lleva: ['leche'], dice: 'De oveja, dieciocho meses, en lascas gruesas.' },
  ] },
  { nombre: 'De la freidora', platos: [
    { nombre: 'Croquetas de puchero', precio: 9, dibujo: 'croquetas', cunde: 0.75, lleva: ['gluten', 'leche', 'huevo'], dice: 'Seis, con la carne del cocido del día antes.' },
    { nombre: 'Calamares', precio: 12, dibujo: 'calamares', cunde: 1, lleva: ['gluten', 'pescado'], dice: 'En harina de garbanzo, con un gajo de limón.' },
    { nombre: 'Patatas bravas', precio: 6, dibujo: 'patatas', cunde: 0.75, dice: 'La salsa pica. Si la quieres aparte, dilo.' },
  ] },
  { nombre: 'De la plancha', platos: [
    { nombre: 'Gambas', precio: 16, dibujo: 'gamba', cunde: 1, lleva: ['pescado'], dice: 'Doce, con sal gorda y nada más.' },
    { nombre: 'Pincho moruno', precio: 5, dibujo: 'pincho', cunde: 0.5, dice: 'De cerdo, un día entero en el adobo.' },
    { nombre: 'Chuletón', precio: 38, dibujo: 'filete', cunde: 2, dice: 'Un kilo con hueso, trinchado para compartir.' },
  ] },
  { nombre: 'Para beber', platos: [
    { nombre: 'Caña', precio: 2, dibujo: 'cerveza', lleva: ['gluten'], dice: 'De doscientos, tirada en dos veces.' },
    { nombre: 'Vino de la casa', precio: 3, dibujo: 'copa', dice: 'Tempranillo joven, algo fresco.' },
    { nombre: 'Vermut', precio: 4, dibujo: 'coctel', dice: 'De grifo, con sifón en la mesa.' },
  ] },
];
// Con cuántas personas se empieza a contar. Si es para llevar o de encargo, null: no se pregunta cuántos sois ni sale el precio por persona.
const PERSONAS = 4;
// 0 es domingo.
const abre = (dia) => dia !== 1;
// A qué horas se puede quedar. Si no se queda a una hora (un regalo, una consulta, un encargo que se acuerda hablando), []: no se pregunta ni día ni hora.
const HORAS = ['13:00', '14:00', '15:00', '20:30', '21:30', '22:30'];
// Lo que hay que preguntar al pedir, además de lo que ya se pregunta. Lo que va con «si» solo sale al marcarlo:
// [{ si: 'Es para regalar', pide: ['Para quién es', 'Qué ponemos en la tarjeta'] }, { pide: ['A qué dirección lo llevamos'] }]
const PREGUNTAS = [];
const TEXTOS = {
  vacia: 'La mesa está puesta y vacía. Toca un plato de la carta.',
  asunto: 'Reservar mesa',
  // La página no reserva: escribe el correo y lo envía la persona.
  mensaje: (nombre, dia, hora, somos, lista, total) => `Hola, soy ${nombre}. ¿Hay mesa el ${dia} a las ${hora}${somos ? ` para ${somos}` : ''}?\n\nHemos pensado en esto:\n${lista}\n\nNos sale por ${total}.`,
};
const CORREO = 'mesa@terceraronda.example';
