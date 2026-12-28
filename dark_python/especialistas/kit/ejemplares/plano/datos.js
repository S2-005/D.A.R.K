// Todo lo de este negocio: los sitios, lo que hay en cada uno y lo que dice la página. guion.js solo sabe moverlo.
// Sirve para cualquier lugar que se recorra: un mercado, un museo, una feria, un camping, una biblioteca, un centro de salud.
const serie = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join('');
// Cómo es el lugar. 'puestos': un edificio con pasillos y toldos (mercado, feria). 'salas': habitaciones con puerta a un pasillo (museo, clínica, hotel, coworking). 'campo': al aire libre, a la orilla de un camino (camping, parque, finca).
const TERRENO = 'puestos';
// Los sitios se colocan solos, en este orden, a los lados de los dos pasillos; quien más cosas tiene ocupa más.
// vende: qué hay y cómo se pinta: forma ('bola', 'grano' o 'pez', repetida en una caja) o dibujo (el nombre de uno de dibujos.js).
const PUESTOS = [
  { id: 'nines', nombre: 'Pescados Nines', dice: 'Pregunta por lo que ha entrado hoy y te lo limpia como quieras.', vende: [{ que: 'merluza', color: '#a9bccb', forma: 'pez' }, { que: 'pulpo', color: '#b3476c', forma: 'bola' }, { que: 'mejillones', color: '#26324a', forma: 'grano' }, { que: 'sardinas', color: '#7f9db0', forma: 'pez' }] },
  { id: 'lazaro', nombre: 'Huevos Lázaro', dice: 'Huevos de esta semana. Si devuelves el cartón, te hace precio.', vende: [{ que: 'huevos', color: '#e8c39e', forma: 'bola' }, { que: 'pollo', color: '#f0cf8b', forma: 'bola' }] },
  { id: 'amparo', nombre: 'Fruta de Amparo', dice: 'Dile para qué día es y te la elige en su punto.', vende: [{ que: 'limones', color: '#ffd93b', forma: 'bola' }, { que: 'naranjas', color: '#ff8a1f', forma: 'bola' }, { que: 'manzanas', color: '#d92f3a', forma: 'bola' }, { que: 'uvas', color: '#6d3f8f', forma: 'grano' }, { que: 'plátanos', color: '#ffe169', forma: 'pez' }] },
  { id: 'bota', nombre: 'Encurtidos La Bota', dice: 'Te deja probar antes de llenar el bote.', vende: [{ que: 'aceitunas', color: '#7c8b2c', forma: 'grano' }, { que: 'pepinillos', color: '#4f8a3a', forma: 'pez' }, { que: 'cebolletas', color: '#efe9f3', forma: 'grano' }] },
  { id: 'urrutia', nombre: 'Carnes Urrutia', dice: 'Pica la carne delante de ti.', vende: [{ que: 'ternera', color: '#9e2a2b', forma: 'bola' }, { que: 'chorizo', color: '#c4421a', forma: 'pez' }, { que: 'costillas', color: '#c96f6f', forma: 'pez' }] },
  { id: 'samira', nombre: 'Especias Samira', dice: 'Muele la mezcla al momento. El comino huele desde la puerta.', vende: [{ que: 'pimentón', color: '#c1301c', forma: 'grano' }, { que: 'comino', color: '#a5772f', forma: 'grano' }, { que: 'azafrán', color: '#e25822', forma: 'grano' }, { que: 'canela', color: '#8a4b23', forma: 'pez' }] },
  { id: 'quesos', nombre: 'Quesos Olmedo', dice: 'Corta desde cien gramos y lo envuelve en papel.', vende: [{ que: 'queso curado', color: '#e9b949', forma: 'bola' }, { que: 'queso fresco', color: '#f4efdf', forma: 'bola' }, { que: 'mantequilla', color: '#ffe89a', forma: 'pez' }] },
  { id: 'paulina', nombre: 'Flores Paulina', dice: 'El sábado a última hora, los ramos a mitad de precio.', vende: [{ que: 'flores', color: '#e65a9c', forma: 'bola' }, { que: 'albahaca', color: '#3f9b4c', forma: 'grano' }, { que: 'laurel', color: '#55713a', forma: 'pez' }] },
  { id: 'tano', nombre: 'Café Tano', dice: 'Tuesta los martes y los jueves. Dile qué cafetera tienes.', vende: [{ que: 'café', color: '#54321d', forma: 'grano' }, { que: 'té', color: '#7b8b4a', forma: 'grano' }, { que: 'chocolate', color: '#6b3b26', forma: 'pez' }] },
  { id: 'granel', nombre: 'Legumbres a granel', dice: 'Trae tu bote. Te apunta en la tapa cuánto tienen que cocer.', vende: [{ que: 'garbanzos', color: '#d9b071', forma: 'grano' }, { que: 'lentejas', color: '#7a5a35', forma: 'grano' }, { que: 'alubias', color: '#f1ece1', forma: 'grano' }, { que: 'arroz', color: '#f3f0e6', forma: 'grano' }, { que: 'nueces', color: '#a97c50', forma: 'bola' }] },
  { id: 'panes', nombre: 'Pan Requena', dice: 'El de ayer está en la cesta de abajo, a la mitad.', vende: [{ que: 'pan', color: '#c98b45', forma: 'pez' }, { que: 'harina', color: '#f5f1e6', forma: 'bola' }] },
  { id: 'ferran', nombre: 'Setas Ferrán', dice: 'Solo lo que da el monte esa semana.', vende: [{ que: 'setas', color: '#b98f62', forma: 'bola' }, { que: 'castañas', color: '#6d3a20', forma: 'bola' }, { que: 'ajos', color: '#efe6ea', forma: 'bola' }] },
  { id: 'anden', nombre: 'Bar El Andén', dice: 'Te cocina lo que acabas de comprar por cuatro euros.', vende: [{ que: 'desayuno', color: '#e8a33d', forma: 'bola' }, { que: 'vermú', color: '#8c1c2b', forma: 'bola' }] },
  { id: 'coll', nombre: 'Verduras Hermanas Coll', dice: 'Son de la vega. Los puerros llevan todavía la tierra.', vende: [{ que: 'tomates', color: '#e03a2f', forma: 'bola' }, { que: 'lechuga', color: '#7cbf4b', forma: 'bola' }, { que: 'patatas', color: '#c9a46a', forma: 'bola' }, { que: 'cebollas', color: '#d98f4e', forma: 'bola' }, { que: 'puerros', color: '#a9cf8a', forma: 'pez' }, { que: 'pimientos', color: '#2f8f46', forma: 'pez' }] },
  { id: 'otero', nombre: 'Bacalao Otero', dice: 'Ya desalado si lo encargas el día antes.', vende: [{ que: 'bacalao', color: '#efe9dc', forma: 'pez' }, { que: 'anchoas', color: '#8a4a3c', forma: 'pez' }] },
  { id: 'miel', nombre: 'Miel del Páramo', dice: 'Brezo, romero y mil flores. Tiene cucharillas para probar.', vende: [{ que: 'miel', color: '#e59c1c', forma: 'bola' }, { que: 'membrillo', color: '#c9581e', forma: 'bola' }] },
  { id: 'vinos', nombre: 'Vinos a granel', dice: 'Rellena tu botella. También vinagre y aceite.', vende: [{ que: 'vino', color: '#6e1530', forma: 'bola' }, { que: 'aceite', color: '#b9a81f', forma: 'bola' }, { que: 'vinagre', color: '#8d3b1f', forma: 'bola' }] },
];
const ENTRADA = 'Puerta de la plaza';
const TEXTOS = {
  vacia: 'Apunta algo o toca un puesto del plano para ver qué vende.',
  camino: (metros, paradas) => `${metros} metros desde la puerta, ${paradas === 1 ? 'una parada' : `${paradas} paradas`}.`,
  varios: (cuales) => `Hay ${cuales}. ¿Cuál apunto?`,
  nada: (que) => `No encuentro «${que}» en ningún puesto. Prueba con el nombre concreto, como merluza o aceite.`,
  repetido: (que) => `Ya tenías ${que} en la lista.`,
  apuntado: (que, sitio) => `${que[0].toUpperCase()}${que.slice(1)}, en ${sitio}.`,
};
