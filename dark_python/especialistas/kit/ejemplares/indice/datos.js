// Todo lo de este negocio: textos, medidas y dibujos. guion.js solo sabe moverlo.
// medida: la magnitud que manda (aquí metros cuadrados; pueden ser años, precio, páginas, horas). De ella sale el cuerpo de letra.
// salas, dentro y entradas solo sirven para dibujar la planta. Si no hay plantas, cada fila lleva dibujo: el nombre de uno de dibujos.js.
const FILAS = [
  { nombre: 'Parada de autobús', lugar: 'Tragacete', anio: 2013, medida: 6, grupo: 'Público', salas: 1, dentro: 'banco', entradas: 0, texto: 'Tres muros de piedra seca y un banco que mira al lado por el que viene el autobús.', nota: 'La levantaron los vecinos en dos fines de semana.' },
  { nombre: 'Quiosco de la alameda', lugar: 'Soria', anio: 2016, medida: 11, grupo: 'Trabajo', salas: 2, texto: 'Se abre entero por la mañana y de noche parece un armario cerrado bajo los árboles.', nota: 'Ahora vende libros usados y café.' },
  { nombre: 'Refugio de pastores', lugar: 'Albarracín', anio: 2018, medida: 24, grupo: 'Vivienda', salas: 2, texto: 'Medio enterrado para que no lo encuentre el viento. La chimenea calienta también el banco.', nota: 'No tiene llave.' },
  { nombre: 'Taller para una ceramista', lugar: 'Úbeda', anio: 2021, medida: 52, grupo: 'Trabajo', salas: 3, texto: 'El horno está en el centro y todo lo demás se ordena según el calor que aguanta.', nota: 'El barro sobrante de la obra acabó en sus primeras piezas.' },
  { nombre: 'Farmacia en esquina', lugar: 'Teruel', anio: 2015, medida: 78, grupo: 'Trabajo', salas: 4, texto: 'La esquina se recorta en diagonal para que quien espera no ocupe la acera.', nota: 'Lleva abierta de guardia desde el primer día.' },
  { nombre: 'Casa para dos hermanas', lugar: 'Cuenca', anio: 2019, medida: 142, grupo: 'Vivienda', salas: 6, entradas: 2, texto: 'Dos casas iguales que comparten cocina. Cada una tiene su puerta y ninguna pasa por la de la otra.', nota: 'La cocina se decidió en una comida de cuatro horas.' },
  { nombre: 'Casa con un nogal dentro', lugar: 'Ronda', anio: 2022, medida: 186, grupo: 'Vivienda', salas: 6, dentro: 'arbol', texto: 'El nogal estaba antes. La casa le da la vuelta y todas las habitaciones lo ven.', nota: 'En octubre se recogen las nueces desde el pasillo.' },
  { nombre: 'Escuela infantil', lugar: 'Almenara', anio: 2017, medida: 640, grupo: 'Público', salas: 9, texto: 'No hay pasillos: se va de un aula a otra por patios pequeños, y los niños eligen por cuál.', nota: 'Los tiradores están a sesenta centímetros del suelo.' },
  { nombre: 'Biblioteca en un molino', lugar: 'Zamora', anio: 2020, medida: 920, grupo: 'Público', salas: 8, dentro: 'circulo', texto: 'Las muelas siguen en su sitio y la sala de lectura gira alrededor. El río se oye, y nos pidieron que se oyera.', nota: 'El archivo está en la planta alta, por si vuelve a crecer.' },
  { nombre: 'Ocho casas y un patio', lugar: 'Écija', anio: 2023, medida: 1120, grupo: 'Vivienda', salas: 11, texto: 'El patio es más grande que cualquiera de las casas, y así lo votaron quienes viven en ellas.', nota: 'En verano se riega a las siete y baja cuatro grados.' },
  { nombre: 'Piscina municipal', lugar: 'Alcañiz', anio: 2024, medida: 1850, grupo: 'Público', salas: 6, dentro: 'agua', texto: 'El agua está a la altura del campo de al lado. Desde dentro, nadar parece cruzar el trigo.', nota: 'Se calienta con lo que sobra de la panificadora.' },
  { nombre: 'Centro de salud', lugar: 'Ávila', anio: 2025, medida: 2300, grupo: 'Público', salas: 14, texto: 'Cada sala de espera tiene una ventana baja, porque quien espera suele estar sentado.', nota: 'Todas las consultas se encuentran sin preguntar.' },
];
const medir = (n) => `${n.toLocaleString('es')} m²`;
const ficha = (o) => `${o.lugar}, ${o.anio}, ${medir(o.medida)}`;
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
const ORDENES = {
  Año: (a, b) => b.anio - a.anio,
  Tamaño: (a, b) => b.medida - a.medida,
  Nombre: (a, b) => a.nombre.localeCompare(b.nombre, 'es'),
  Lugar: (a, b) => a.lugar.localeCompare(b.lugar, 'es'),
};

// Lo que se ve de cada fila. Con dibujos.js basta esto: const retrato = (o) => ({ ancho: 240, alto: 240, svg: dibujo(o.dibujo) });
// Aquí es la planta a escala: se parte un rectángulo en salas con un azar fijo por obra, siempre la misma.
function planta(o) {
  let s = o.medida * 7919 + o.anio;
  const azar = () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; };
  const alto = Math.sqrt(o.medida / (1.25 + azar() * 0.5));
  const ancho = o.medida / alto;
  const salas = [];
  const puertas = [];
  (function partir(x, y, w, h, n) {
    if (n === 1) { salas.push({ x, y, w, h }); return; }
    const a = Math.floor(n / 2) + (n % 2 && azar() > 0.5 ? 1 : 0);
    const k = Math.min(0.72, Math.max(0.28, a / n + (azar() - 0.5) * 0.24));
    const d = 0.25 + azar() * 0.4;
    if (w > h) { partir(x, y, w * k, h, a); partir(x + w * k, y, w * (1 - k), h, n - a); puertas.push({ x: x + w * k, y: y + h * d, v: true }); }
    else { partir(x, y, w, h * k, a); partir(x, y + h * k, w, h * (1 - k), n - a); puertas.push({ x: x + w * d, y: y + h * k, v: false }); }
  }(0, 0, ancho, alto, o.salas));
  return { ancho, alto, salas, puertas };
}
function retrato(o) {
  const { ancho, alto, salas, puertas } = planta(o);
  const g = Math.max(0.12, ancho * 0.011);               // grosor de muro
  const hoja = Math.min(1.1, alto * 0.24);
  const mayor = [...salas].sort((a, b) => b.w * b.h - a.w * a.h)[0];
  const cx = mayor.x + mayor.w / 2;
  const cy = mayor.y + mayor.h / 2;
  const r = Math.min(mayor.w, mayor.h) * 0.36;
  const extra = {
    arbol: () => Array.from({ length: 9 }, (_, i) => `<circle class="relleno" stroke-width="${g / 3}" cx="${cx + Math.cos(i * 0.7) * r * 0.45}" cy="${cy + Math.sin(i * 0.7) * r * 0.45}" r="${r * 0.5}"/>`).join(''),
    circulo: () => [1, 0.62, 0.2].map((k) => `<circle class="relleno" stroke-width="${g / 2}" cx="${cx}" cy="${cy}" r="${r * k}"/>`).join(''),
    banco: () => `<path class="relleno" stroke-width="${g / 2}" d="M${ancho * 0.12} ${alto * 0.2}H${ancho * 0.88}V${alto * 0.38}H${ancho * 0.12}Z"/>`,
    agua: () => Array.from({ length: 9 }, (_, i) => `<path class="relleno" stroke-width="${g / 3}" d="M${mayor.x + mayor.w * 0.1} ${mayor.y + mayor.h * (0.14 + i * 0.09)}H${mayor.x + mayor.w * 0.9}"/>`).join(''),
  }[o.dentro]?.() ?? '';
  const huecos = puertas.map((p) => (p.v
    ? `<path class="hueco" stroke-width="${g * 1.6}" d="M${p.x} ${p.y}v${hoja}"/><path class="puerta" stroke-width="${g / 3}" d="M${p.x} ${p.y}h${hoja}a${hoja} ${hoja} 0 0 1 ${-hoja} ${hoja}"/>`
    : `<path class="hueco" stroke-width="${g * 1.6}" d="M${p.x} ${p.y}h${hoja}"/><path class="puerta" stroke-width="${g / 3}" d="M${p.x} ${p.y}v${hoja}a${hoja} ${hoja} 0 0 0 ${hoja} ${-hoja}"/>`)).join('');
  const { entradas = 1 } = o;
  const tabiques = entradas ? salas.map((c) => `<rect class="muro" stroke-width="${g}" x="${c.x}" y="${c.y}" width="${c.w}" height="${c.h}"/>`).join('') : '';
  const fachada = `<path class="muro" stroke-width="${g * 2}" d="M0 ${alto}V0H${ancho}V${alto}${entradas ? 'Z' : ''}"/>`;
  const calle = [0.12, 0.72].slice(0, entradas).map((k) => `<path class="hueco" stroke-width="${g * 2.6}" d="M${ancho * k} ${alto}h${hoja * 1.3}"/>`).join('');
  return { ancho, alto, g, escala: true, svg: tabiques + fachada + huecos + extra + calle };
}
