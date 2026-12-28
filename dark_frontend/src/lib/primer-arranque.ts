/**
 * El recorrido inmersivo del primer arranque (prototipos/primer-arranque): la
 * lógica pura que decide dónde está el núcleo en cada escena, cómo se descifra
 * lo que dice D.A.R.K. y qué punto del progreso se enciende. El dibujo y el
 * tiempo viven en `components/PrimerArranque.tsx`.
 */

/** Dónde se coloca el núcleo: en el centro presentándose, arriba mientras se
 * elige, o a un lado mientras el menú ocupa la pantalla. */
export type PoseNucleo = "centro" | "arriba" | "lado";

/** La clave de una escena: cambia cuando cambia la pantalla del recorrido. */
export function claveDeEscena(paso: string, seccion: string): string {
  return `${paso}:${seccion}`;
}

/**
 * La pose del núcleo en una escena. La bienvenida es el núcleo solo, en el
 * centro; elegir la ruta lo sube para dejar sitio a las dos mitades; el resto
 * (equipo, secciones, prueba, resumen) lo aparta a un lado.
 */
export function poseDeEscena(paso: string, seccion: string): PoseNucleo {
  if (paso === "bienvenida") return "centro";
  if (paso === "ruta" && seccion === "") return "arriba";
  return "lado";
}

/** Un paso del progreso: ya hecho, el actual o aún por venir. */
export type PuntoProgreso = "hecho" | "actual" | "pendiente";

export function puntosDeProgreso(total: number, indice: number): PuntoProgreso[] {
  return Array.from({ length: Math.max(0, total) }, (_, i) =>
    i < indice ? "hecho" : i === indice ? "actual" : "pendiente",
  );
}

/** Lo que tarda en descifrarse un texto: al ritmo de una voz tranquila. */
export function duracionDeHabla(texto: string): number {
  return Math.max(1200, texto.length * 48);
}

const GLIFOS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/<>#+";
const SIN_CIFRAR = " .,;:¿?¡!«»—-()";

/**
 * Un texto a medio descifrar: las letras se fijan de izquierda a derecha y las
 * siguientes (unas pocas) parpadean como glifos. `p` va de 0 a 1; con 1 es el
 * texto tal cual, y los signos y espacios nunca se cifran.
 */
export function descifrarTexto(
  texto: string,
  p: number,
  azar: () => number = Math.random,
): string {
  const fijas = Math.floor(Math.min(1, Math.max(0, p)) * texto.length);
  // La escritura árabe se liga: descifrada letra a letra no se reconoce.
  if (fijas >= texto.length || /[\u0600-\u06ff]/.test(texto)) return texto;
  let s = texto.slice(0, fijas);
  const hasta = Math.min(texto.length, fijas + 6);
  for (let i = fijas; i < hasta; i++) {
    const c = texto[i]!;
    s += SIN_CIFRAR.includes(c) ? c : GLIFOS[Math.floor(azar() * GLIFOS.length)]!;
  }
  return s;
}

/** Dónde cae el centro del núcleo y su escala (1 = tamaño de presentación) en cada pose. */
export function posicionDeNucleo(
  pose: PoseNucleo,
  ancho: number,
  alto: number,
): { x: number; y: number; s: number } {
  if (pose === "centro") return { x: ancho * 0.5, y: alto * 0.4, s: 1 };
  if (pose === "arriba") return { x: ancho * 0.5, y: alto * 0.24, s: 0.5 };
  return { x: ancho * 0.19, y: alto * 0.38, s: 0.62 };
}
