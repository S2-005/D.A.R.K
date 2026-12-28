// Todo lo de este negocio. guion.js solo sabe moverlo.
// Si la persona dijo cuáles tiene, esas y ninguna más, aunque sean tres; si no, entre seis y quince filas. medida: la magnitud que manda (aquí metros cuadrados; pueden ser años, precio, páginas, horas). De ella sale el cuerpo de letra.
// dibujo: el nombre de uno de dibujos.js; se ve al pasar por la fila.
const FILAS = [
  { nombre: 'Quiosco de la alameda', lugar: 'Soria', anio: 2016, medida: 11, grupo: 'Trabajo', dibujo: 'libro', texto: 'Se abre entero por la mañana y de noche parece un armario cerrado.', nota: 'Ahora vende libros usados y café.' },
  { nombre: 'Refugio de pastores', lugar: 'Albarracín', anio: 2018, medida: 24, grupo: 'Vivienda', dibujo: 'oveja', texto: 'Medio enterrado para que no lo encuentre el viento.', nota: 'No tiene llave.' },
  { nombre: 'Taller para una ceramista', lugar: 'Úbeda', anio: 2021, medida: 52, grupo: 'Trabajo', dibujo: 'jarron', texto: 'El horno está en el centro y todo se ordena según el calor que aguanta.', nota: 'El barro sobrante acabó en sus primeras piezas.' },
  { nombre: 'Casa para dos hermanas', lugar: 'Cuenca', anio: 2019, medida: 142, grupo: 'Vivienda', dibujo: 'puerta', texto: 'Dos casas iguales que comparten cocina, cada una con su puerta.', nota: 'La cocina se decidió en una comida de cuatro horas.' },
  { nombre: 'Casa con un nogal dentro', lugar: 'Ronda', anio: 2022, medida: 186, grupo: 'Vivienda', dibujo: 'arbol', texto: 'El nogal estaba antes. La casa le da la vuelta.', nota: 'En octubre se recogen las nueces desde el pasillo.' },
  { nombre: 'Escuela infantil', lugar: 'Almenara', anio: 2017, medida: 640, grupo: 'Público', dibujo: 'lapiz', texto: 'No hay pasillos: se va de un aula a otra por patios pequeños.', nota: 'Los tiradores están a sesenta centímetros del suelo.' },
  { nombre: 'Piscina municipal', lugar: 'Alcañiz', anio: 2024, medida: 1850, grupo: 'Público', dibujo: 'ola', texto: 'El agua está a la altura del campo de al lado.', nota: 'Se calienta con lo que sobra de la panificadora.' },
];
const medir = (n) => `${n.toLocaleString('es')} m²`;
// La línea pequeña de cada fila: solo lo que la distingue de las demás (aquí lugar, año y tamaño). Si se vende o se reserva algo, cada fila lleva también precio y sale aquí: nadie tiene que abrirla para saber cuánto cuesta.
const ficha = (o) => `${o.lugar}, ${o.anio}, ${medir(o.medida)}`;
// Lo que se lee bajo la lista. Si sumar no le dice nada al cliente, basta con cuántas hay.
const cuenta = (n, suma) => `${n} ${n === 1 ? 'obra' : 'obras'}, ${medir(suma)} construidos.`;
const CORREO = 'estudio@lindes.example';
// Lo que se puede hacer con cada fila al abrirla: pedirla, reservarla, preguntar por ella. Con null no sale nada.
const PEDIR = {
  texto: 'Preguntar por esta obra',
  asunto: (o) => `Sobre ${o.nombre}`,
  mensaje: (o) => `Hola, he visto «${o.nombre}» y quiero preguntaros por algo parecido.\n\nEl sitio está en: `,
  general: 'Tenemos un terreno',              // el asunto del enlace del pie
};
const TODO = 'Todo';                      // el filtro que lo enseña todo; los demás salen de «grupo»
const PRIMERO = 'Año';                    // por cuál se ordena al llegar
// Cada orden tiene que dejar la lista distinta: si dos dan lo mismo, sobra uno.
const ORDENES = {
  Año: (a, b) => b.anio - a.anio,
  Tamaño: (a, b) => b.medida - a.medida,
  Nombre: (a, b) => a.nombre.localeCompare(b.nombre, 'es'),
};
const retrato = (o) => ({ ancho: 240, alto: 240, svg: dibujo(o.dibujo) });
