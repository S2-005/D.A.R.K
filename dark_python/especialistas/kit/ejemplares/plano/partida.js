// Todo lo de este negocio: los sitios, lo que hay en cada uno y lo que dice la página. guion.js solo sabe moverlo.
// Sirve para cualquier lugar que se recorra: un mercado, un museo, una feria, un camping, una biblioteca, un centro de salud.
const serie = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join('');
// Cómo es el lugar. 'puestos': un edificio con pasillos y toldos (mercado, feria). 'salas': habitaciones con puerta a un pasillo (museo, clínica, hotel, coworking). 'campo': al aire libre, a la orilla de un camino (camping, parque, finca).
const TERRENO = 'puestos';
// Si la persona dijo cuáles tiene, esas y ninguna más, aunque sean tres; si no, entre seis y doce sitios. Se colocan solos, en este orden; quien más cosas tiene ocupa más.
// vende: lo que se busca ahí, en minúscula, con el color que tiene de verdad (que no sea el del fondo) y su dibujo: el nombre de uno de dibujos.js. Si no hay dibujo, forma: 'bola', 'grano' o 'pez', que se repite en una caja.
const PUESTOS = [
  { id: 'nines', nombre: 'Pescados Nines', dice: 'Pregunta por lo que ha entrado hoy y te lo limpia como quieras.', vende: [{ que: 'merluza', color: '#5f86a3', dibujo: 'pez' }, { que: 'pulpo', color: '#b3476c', dibujo: 'pulpo' }, { que: 'gambas', color: '#e0664a', dibujo: 'gamba' }] },
  { id: 'lazaro', nombre: 'Huevos Lázaro', dice: 'Si devuelves el cartón, te hace precio.', vende: [{ que: 'huevos', color: '#c98d56', dibujo: 'huevo' }, { que: 'pollo', color: '#c9581e', dibujo: 'gallina' }] },
  { id: 'amparo', nombre: 'Fruta de Amparo', dice: 'Dile para qué día es y te la elige en su punto.', vende: [{ que: 'limones', color: '#d9ae00', dibujo: 'limon' }, { que: 'manzanas', color: '#d92f3a', dibujo: 'manzana' }, { que: 'uvas', color: '#6d3f8f', dibujo: 'uvas' }, { que: 'plátanos', color: '#e0b000', dibujo: 'platano' }] },
  { id: 'urrutia', nombre: 'Carnes Urrutia', dice: 'Pica la carne delante de ti.', vende: [{ que: 'ternera', color: '#9e2a2b', dibujo: 'filete' }, { que: 'jamón', color: '#b0452c', dibujo: 'jamon' }] },
  { id: 'quesos', nombre: 'Quesos Olmedo', dice: 'Corta desde cien gramos y lo envuelve en papel.', vende: [{ que: 'queso', color: '#d99a1c', dibujo: 'queso' }] },
  { id: 'paulina', nombre: 'Flores Paulina', dice: 'El sábado a última hora, los ramos a mitad de precio.', vende: [{ que: 'rosas', color: '#d6336c', dibujo: 'rosa' }, { que: 'girasoles', color: '#d99a00', dibujo: 'girasol' }, { que: 'lavanda', color: '#7a55b0', dibujo: 'lavanda' }] },
  { id: 'tano', nombre: 'Café Tano', dice: 'Tuesta los martes y los jueves. Dile qué cafetera tienes.', vende: [{ que: 'café', color: '#54321d', dibujo: 'taza' }, { que: 'té', color: '#5f7031', dibujo: 'hoja' }] },
  { id: 'coll', nombre: 'Verduras Hermanas Coll', dice: 'Los puerros llevan todavía la tierra.', vende: [{ que: 'tomates', color: '#e03a2f', dibujo: 'tomate' }, { que: 'zanahorias', color: '#e8772e', dibujo: 'zanahoria' }, { que: 'pimientos', color: '#2f8f46', dibujo: 'pimiento' }, { que: 'patatas', color: '#a98246', forma: 'bola' }] },
  { id: 'panes', nombre: 'Pan Requena', dice: 'El de ayer está en la cesta de abajo, a la mitad.', vende: [{ que: 'pan', color: '#b8762f', dibujo: 'hogaza' }, { que: 'harina', color: '#b39a62', dibujo: 'espiga' }] },
  { id: 'vinos', nombre: 'Vinos a granel', dice: 'Rellena tu botella. También aceite.', vende: [{ que: 'vino', color: '#6e1530', dibujo: 'botella' }, { que: 'aceite', color: '#8f8312', dibujo: 'gota' }] },
];
const ENTRADA = 'Puerta de la plaza';
const TEXTOS = {
  vacia: 'Apunta algo o toca un puesto del plano para ver qué vende.',
  camino: (metros, paradas) => `${metros} metros desde la puerta, ${paradas === 1 ? 'una parada' : `${paradas} paradas`}.`,
  varios: (cuales) => `Hay ${cuales}. ¿Cuál apunto?`,
  nada: (que) => `No encuentro «${que}» en ningún puesto. Prueba con el nombre concreto, como merluza o pan.`,
  repetido: (que) => `Ya tenías ${que} en la lista.`,
  apuntado: (que, sitio) => `${que[0].toUpperCase()}${que.slice(1)}, en ${sitio}.`,
};
