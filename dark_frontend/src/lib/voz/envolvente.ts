/**
 * La voz en la figura de D.A.R.K.
 *
 * Voz real. Mientras habla, el Núcleo manda unas 30 veces por segundo el nivel del
 * bloque que suena (hilo `voz-figura`, `nivel_voz_para_figura`), en un mensaje
 * corto del puente: `{"level":0.53}`. `useDarkBridge` lo deja aquí
 * (`publicarNivelVoz`) sin pasar por el estado de React, y la figura lo lee en su
 * bucle de dibujo (`nivelVoz`). `reaccionarAVoz` lo convierte en las cuatro capas
 * elegidas en `prototipos/voz-figura/`: respira (crece con el volumen), sílabas
 * (cada golpe de voz da un pulso), pausas (en comas y puntos toma aire) y ondas
 * (los acentos fuertes irradian).
 *
 * Envolvente sintética. Si no llega nivel (motor de voz sin audio medible, como el
 * MP3 por VLC, o sondeo HTTP sin WebSocket), el frente genera su propio ritmo de
 * habla: una sucesión intermitente de ráfagas y pausas de duración irregular,
 * sorteada con una semilla fija. Cada ráfaga tiene ataque, sílabas y una caída que
 * la devuelve a cero. Es una función del tiempo (segundos) con valores en [0, 1] y
 * cero exacto en las pausas.
 */

/** PRNG chico y determinista (mulberry32): el ritmo no depende del azar real. */
function mulberry32(semilla: number): () => number {
  let a = semilla >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type Tramo = {
  ini: number;
  fin: number;
  habla: boolean;
  /** Amplitud propia de la ráfaga (unas frases van más fuertes que otras). */
  amp: number;
  /** Sílabas de la ráfaga y su fase: el temblor fino dentro de la frase. */
  sil: number;
  fase: number;
};

const azar = mulberry32(0x5eed1a);
const tramos: Tramo[] = [];
let finTotal = 0;
let tocaHabla = true;

function nuevoTramo(): Tramo {
  const ini = finTotal;
  let tr: Tramo;
  if (tocaHabla) {
    const dur = 0.7 + azar() * 1.6;
    tr = {
      ini,
      fin: ini + dur,
      habla: true,
      amp: 0.8 + azar() * 0.2,
      sil: 3 + Math.floor(azar() * 5),
      fase: azar() * Math.PI * 2,
    };
  } else {
    // Pausa corta entre ráfagas; de vez en cuando una larga, de fin de oración.
    const dur = azar() < 0.18 ? 1.1 + azar() * 0.8 : 0.25 + azar() * 0.7;
    tr = { ini, fin: ini + dur, habla: false, amp: 0, sil: 0, fase: 0 };
  }
  finTotal = tr.fin;
  tocaHabla = !tocaHabla;
  tramos.push(tr);
  return tr;
}

function suave(a: number, b: number, x: number): number {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

/**
 * Amplitud de habla en [0, 1] para el instante `t` (segundos).
 * En las pausas vale 0: la figura vuelve a su talla natural hasta la próxima
 * ráfaga. El calendario de tramos se extiende bajo demanda y se cachea, así que
 * llamar con `t` fuera de orden no cambia el resultado.
 */
export function envolventeHabla(t: number): number {
  if (!Number.isFinite(t) || t < 0) return 0;
  while (finTotal <= t) nuevoTramo();
  let lo = 0;
  let hi = tramos.length - 1;
  while (lo < hi) {
    const med = (lo + hi + 1) >> 1;
    if (tramos[med]!.ini <= t) lo = med;
    else hi = med - 1;
  }
  const tr = tramos[lo]!;
  if (!tr.habla || t >= tr.fin) return 0;
  const d = (t - tr.ini) / (tr.fin - tr.ini);
  const ataque = suave(0, 0.1, d);
  const caida = 1 - suave(0.82, 1, d);
  const silabas =
    0.6 + 0.4 * (0.5 + 0.5 * Math.sin(d * Math.PI * tr.sil + tr.fase));
  return Math.min(1, Math.max(0, ataque * caida * silabas * tr.amp));
}

/**
 * Acercamiento asimétrico: sube rápido (ataque de voz) y baja más lento (la
 * figura se relaja con calma en la pausa). `dt` en segundos.
 */
export function seguir(
  actual: number,
  objetivo: number,
  dt: number,
  subida = 0.09,
  bajada = 0.28,
): number {
  const tau = objetivo > actual ? subida : bajada;
  const k = 1 - Math.exp(-dt / tau);
  return actual + (objetivo - actual) * k;
}

// ---------------------------------------------------------------------------
// Voz real
// ---------------------------------------------------------------------------

/** Cuánto amplifica la figura la voz: la intensidad elegida en el prototipo. */
export const INTENSIDAD_VOZ = 1.8;

/**
 * Sin mensajes en este tiempo no hay voz real: el motor no mide su audio. Es largo
 * a propósito, porque entre dos frases el Núcleo calla un rato y eso sigue siendo
 * voz real a cero, no motivo para inventar sílabas.
 */
const VIGENCIA_NIVEL_MS = 3000;

let ultimoNivel = 0;
let tUltimoNivel = Number.NEGATIVE_INFINITY;

const recortar = (v: number) => Math.min(1, Math.max(0, v));

/**
 * El nivel de un mensaje ligero del puente (`{"level":0.53}`), o null si el texto
 * es otra cosa. Barato a propósito: llegan unos 30 por segundo.
 */
export function nivelDeMensaje(texto: string): number | null {
  if (texto.length > 24 || !texto.startsWith('{"level":')) return null;
  const valor = Number(texto.slice(9, -1));
  return Number.isFinite(valor) ? recortar(valor) : null;
}

/** Guarda el último nivel recibido. `ahora` en ms del reloj de `performance`. */
export function publicarNivelVoz(
  valor: number,
  ahora = performance.now(),
): void {
  ultimoNivel = recortar(valor);
  tUltimoNivel = ahora;
}

/** El nivel de la voz real, o null si no está llegando (usar la sintética). */
export function nivelVoz(ahora = performance.now()): number | null {
  return ahora - tUltimoNivel > VIGENCIA_NIVEL_MS ? null : ultimoNivel;
}

export type ReaccionVoz = {
  /** Envolvente: respira con el volumen. */
  voz: number;
  /** Media lenta, para notar cuándo la voz sube de golpe. */
  lento: number;
  /** Sílaba: salta a 1 con cada golpe de voz y se apaga en ~130 ms. */
  pulso: number;
  /** Cuánto está tomando aire (0..1): coma o punto mientras habla. */
  pausa: number;
  /** Segundos que lleva casi en silencio. */
  silencio: number;
};

export const REACCION_REPOSO: ReaccionVoz = {
  voz: 0,
  lento: 0,
  pulso: 0,
  pausa: 0,
  silencio: 0,
};

/**
 * Un cuadro de la reacción a la voz. `nivel` en [0, 1], `dt` en segundos y
 * `hablando` si el estado es `speaking` (fuera de él un silencio no es una coma).
 * `golpe` marca una sílaba nueva y `onda`, un acento que irradia.
 */
export function reaccionarAVoz(
  previa: ReaccionVoz,
  nivel: number,
  dt: number,
  hablando: boolean,
): { reaccion: ReaccionVoz; golpe: boolean; onda: boolean } {
  const n = hablando ? recortar(nivel) : 0;
  const voz = seguir(previa.voz, n, dt, 0.05, 0.2);
  const lento = seguir(previa.lento, n, dt, 0.25, 0.25);
  const golpe = n - lento > 0.11 && previa.pulso < 0.45;
  const pulso = (golpe ? 1 : previa.pulso) * Math.exp(-dt / 0.13);
  const silencio = n > 0.12 ? 0 : previa.silencio + dt;
  const tomaAire = hablando && silencio > 0.16;
  const pausa = seguir(previa.pausa, tomaAire ? 1 : 0, dt, 0.22, 0.12);
  return {
    reaccion: { voz, lento, pulso, pausa, silencio },
    golpe,
    onda: golpe && n > 0.62,
  };
}
