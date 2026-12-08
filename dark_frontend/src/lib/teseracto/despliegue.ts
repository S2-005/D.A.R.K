/**
 * El despliegue: cada resultado nace de un vértice del teseracto (decidido en
 * `prototipos/overlay-conectado/`).
 *
 *   1. desenlace — las aristas del vértice más interior se retraen hacia sus
 *      extremos y el punto queda flotando, todavía dentro de la figura;
 *   2. saliendo  — el punto se separa y viaja hasta el sitio de su resultado;
 *   3. fuera     — flota allí; a su lado aparece el texto y debajo la etiqueta;
 *   4. volviendo — al quitar el resultado regresa a su vértice y, al llegar,
 *      las aristas se reenlazan.
 *
 * Antes de eso, mientras D.A.R.K. busca en internet, las aristas del cubo interior
 * se desenlazan y sus ocho puntos flotan DENTRO de la figura (`buscar`). Al llegar
 * los resultados salen de entre ellos; los que sobran se reenlazan.
 *
 * Las fases salen del reloj, no de un estado que alguien tenga que avanzar: la
 * figura (`TesseractCore`), la capa que pinta los puntos (`CapaDespliegue`) y las
 * tarjetas leen el mismo nodo con su `ahora` y no pueden desincronizarse.
 *
 * Sin teseracto en pantalla (otra interfaz, o la figura desmontada) no hay vértice
 * del que salir: el punto aparece ya en su sitio (`vertice: -1`).
 */

export const DUR_DESENLACE_MS = 550;
export const DUR_VIAJE_MS = 950;
/** Entre un punto que se suelta al buscar y el siguiente. */
const ESCALON_SUELTA_MS = 70;
/** Entre la salida de un resultado y la del siguiente. */
export const ESCALON_MS = 450;

/** Lo que esperan sueltos tras la búsqueda: que salgan hasta tres resultados. */
const ESPERA_RESULTADOS_MS = 3 * ESCALON_MS;

export type Punto = { x: number; y: number };
export type Fase = "desenlace" | "saliendo" | "fuera" | "volviendo" | "dentro";

export type NodoDespliegue = {
  /** El vértice del que salió; -1 si no había figura. */
  vertice: number;
  inicio: number;
  /** Cuándo empezó a volver; null mientras sigue fuera. */
  vuelta: number | null;
  /** Dónde estaba cuando empezó a volver. */
  desde: Punto | null;
};

const suave = (k: number) => (k <= 0 ? 0 : k >= 1 ? 1 : k * k * (3 - 2 * k));
const mezclar = (a: Punto, b: Punto, k: number): Punto => ({
  x: a.x + (b.x - a.x) * k,
  y: a.y + (b.y - a.y) * k,
});

/** El vértice libre más interior (menor profundidad en el cuarto eje); -1 si no queda. */
export function elegirVertice(
  profundidades: readonly number[],
  ocupados: ReadonlySet<number>,
): number {
  let elegido = -1;
  profundidades.forEach((p, i) => {
    if (ocupados.has(i)) return;
    if (elegido < 0 || p < profundidades[elegido]!) elegido = i;
  });
  return elegido;
}

/** Los ocho vértices del cubo más interior: la cara 4D de menor profundidad. */
export function cuboInterior(profundidades: readonly number[]): number[] {
  let mejor: number[] = [];
  let menor = Infinity;
  for (const bit of [1, 2, 4, 8]) {
    for (const lado of [0, bit]) {
      const cara = profundidades
        .map((_, i) => i)
        .filter((i) => (i & bit) === lado);
      const suma = cara.reduce((s, i) => s + profundidades[i]!, 0);
      if (suma < menor) {
        menor = suma;
        mejor = cara;
      }
    }
  }
  return mejor;
}

export function faseEn(n: NodoDespliegue, ahora: number): Fase {
  if (n.vuelta !== null) {
    return ahora - n.vuelta >= DUR_VIAJE_MS ? "dentro" : "volviendo";
  }
  if (n.vertice < 0) return "fuera";
  const t = ahora - n.inicio;
  if (t < DUR_DESENLACE_MS) return "desenlace";
  if (t < DUR_DESENLACE_MS + DUR_VIAJE_MS) return "saliendo";
  return "fuera";
}

/** Cuándo llega el punto a su sitio: entonces aparecen el texto y la etiqueta. */
export function llegadaEn(n: NodoDespliegue): number {
  return n.vertice < 0 ? n.inicio : n.inicio + DUR_DESENLACE_MS + DUR_VIAJE_MS;
}

/** Cuánto siguen enlazadas las aristas del vértice: 1 enteras, 0 sueltas. */
export function enlaceEn(n: NodoDespliegue, ahora: number): number {
  if (n.vuelta !== null) {
    // Se reenlazan en el último quinto del regreso, cuando el punto ya llega.
    const k = (ahora - n.vuelta) / DUR_VIAJE_MS;
    return suave((k - 0.8) / 0.2);
  }
  return 1 - suave((ahora - n.inicio) / DUR_DESENLACE_MS);
}

/**
 * Dónde pintar el punto fuera de la figura; null mientras lo pinta la figura
 * (desenlace) o cuando ya volvió.
 */
export function posicionEn(
  n: NodoDespliegue,
  ahora: number,
  vertice: Punto | null,
  destino: Punto,
): Punto | null {
  const fase = faseEn(n, ahora);
  if (fase === "desenlace" || fase === "dentro") return null;
  if (fase === "fuera") return destino;
  if (fase === "saliendo") {
    const k = suave((ahora - n.inicio - DUR_DESENLACE_MS) / DUR_VIAJE_MS);
    return vertice ? mezclar(vertice, destino, k) : destino;
  }
  const desde = n.desde ?? destino;
  const k = suave((ahora - n.vuelta!) / DUR_VIAJE_MS);
  return vertice ? mezclar(desde, vertice, k) : desde;
}

/** Los vértices de la figura en pantalla ahora mismo; null si no se pueden leer. */
export type FuenteFigura = () => {
  puntos: Punto[];
  profundidades: number[];
} | null;

export type Registro = {
  clave: string;
  nodo: NodoDespliegue;
  /** El centro del punto en pantalla, que da la tarjeta; null si ya no está. */
  destino: () => Punto | null;
  /** La última posición pintada: de ahí vuelve si la tarjeta ya se fue. */
  ultima: Punto | null;
};

/**
 * El almacén compartido. Uno por pantalla (`despliegue`); `crearDespliegue` existe
 * para las pruebas.
 */
export function crearDespliegue() {
  const registros = new Map<string, Registro>();
  const oyentes = new Set<() => void>();
  // La figura no publica sus vértices en cada cuadro (leer su caja fuerza un
  // layout): deja una fuente que se consulta solo cuando hay algo que desplegar.
  let figura: FuenteFigura | null = null;
  let busqueda: {
    vertices: number[];
    inicio: number;
    fin: number | null;
  } | null = null;
  const avisar = () => oyentes.forEach((f) => f());

  /** Cuánto está suelto el vértice por una búsqueda: 0 enlazado, 1 flotando. */
  const soltura = (v: number, ahora: number): number => {
    const orden = busqueda ? busqueda.vertices.indexOf(v) : -1;
    if (!busqueda || orden < 0) return 0;
    const suelta = suave(
      (ahora - busqueda.inicio - orden * ESCALON_SUELTA_MS) / DUR_DESENLACE_MS,
    );
    if (busqueda.fin === null) return suelta;
    const vuelve = (ahora - busqueda.fin - ESPERA_RESULTADOS_MS) / DUR_VIAJE_MS;
    return Math.min(suelta, 1 - suave(vuelve));
  };

  return {
    soltura,
    /** El vértice más suelto por una búsqueda (0 si no hay ninguna). */
    sueltoMaximo(ahora: number): number {
      return busqueda
        ? Math.max(...busqueda.vertices.map((v) => soltura(v, ahora)))
        : 0;
    },
    /** Empieza una búsqueda: el cubo interior se suelta y sus puntos flotan dentro. */
    buscar(ahora: number) {
      if (
        busqueda &&
        (busqueda.fin === null || ahora < busqueda.fin + ESPERA_RESULTADOS_MS)
      ) {
        busqueda.fin = null;
        return;
      }
      const pose = figura?.() ?? null;
      busqueda = pose
        ? {
            vertices: cuboInterior(pose.profundidades),
            inicio: ahora,
            fin: null,
          }
        : null;
    },
    terminarBusqueda(ahora: number) {
      if (busqueda && busqueda.fin === null) busqueda.fin = ahora;
    },
    /** Hay puntos sueltos, o reenlazándose, por una búsqueda. */
    buscando(ahora: number): boolean {
      return (
        busqueda !== null &&
        (busqueda.fin === null ||
          ahora < busqueda.fin + ESPERA_RESULTADOS_MS + DUR_VIAJE_MS)
      );
    },
    /** La figura deja aquí de dónde leer sus vértices en coordenadas de pantalla. */
    publicarFigura(fuente: FuenteFigura) {
      figura = fuente;
    },
    /** Solo la retira quien la publicó: otra pudo montarse antes de este cierre. */
    retirarFigura(fuente: FuenteFigura) {
      if (figura === fuente) figura = null;
    },
    verticeEnPantalla(v: number): Punto | null {
      return v >= 0 && figura ? (figura()?.puntos[v] ?? null) : null;
    },
    /** Saca un resultado; devuelve cuándo llega a su sitio. */
    sacar(clave: string, destino: () => Punto | null, ahora: number): number {
      const previo = registros.get(clave);
      if (previo && previo.nodo.vuelta === null) {
        previo.destino = destino;
        return llegadaEn(previo.nodo);
      }
      const ocupados = new Set(
        [...registros.values()]
          .filter((r) => r.clave !== clave)
          .map((r) => r.nodo.vertice),
      );
      const pose = figura?.() ?? null;
      // Si venía de buscar, sale uno de los que ya flotaban.
      const sueltos = pose?.profundidades.map(
        (_, i) => soltura(i, ahora) > 0.9,
      );
      const enlazados = new Set(ocupados);
      sueltos?.forEach((s, i) => !s && enlazados.add(i));
      let vertice = pose ? elegirVertice(pose.profundidades, enlazados) : -1;
      const flotaba = vertice >= 0;
      if (pose && !flotaba)
        vertice = elegirVertice(pose.profundidades, ocupados);
      const nodo: NodoDespliegue = {
        vertice,
        // El que flotaba ya se soltó: sale sin repetir el desenlace.
        inicio: flotaba ? ahora - DUR_DESENLACE_MS : ahora,
        vuelta: null,
        desde: null,
      };
      registros.set(clave, { clave, nodo, destino, ultima: null });
      avisar();
      return llegadaEn(nodo);
    },
    /** Devuelve el punto a la figura (o lo apaga si no salió de ninguna). */
    recoger(clave: string, ahora: number) {
      const r = registros.get(clave);
      if (!r || r.nodo.vuelta !== null) return;
      if (faseEn(r.nodo, ahora) === "desenlace") {
        // Aún no había salido: se olvida y sus aristas vuelven enteras de golpe
        // (el desenlace dura medio segundo; no merece un regreso animado).
        registros.delete(clave);
      } else {
        r.nodo.vuelta = ahora;
        r.nodo.desde = r.ultima ?? r.destino();
      }
      avisar();
    },
    /** Olvida los que ya volvieron. */
    purgar(ahora: number) {
      let cambio = false;
      for (const [clave, r] of registros) {
        if (faseEn(r.nodo, ahora) === "dentro") {
          registros.delete(clave);
          cambio = true;
        }
      }
      if (cambio) avisar();
    },
    /** Cuánto siguen enlazadas las aristas del vértice `v` (1 si nadie lo usa). */
    enlace(v: number, ahora: number): number {
      for (const r of registros.values()) {
        if (r.nodo.vertice === v)
          return Math.min(enlaceEn(r.nodo, ahora), 1 - soltura(v, ahora));
      }
      return 1 - soltura(v, ahora);
    },
    /** El punto del vértice `v` está fuera de la figura (lo pinta la capa, no ella). */
    verticeFuera(v: number, ahora: number): boolean {
      for (const r of registros.values()) {
        if (r.nodo.vertice !== v) continue;
        const fase = faseEn(r.nodo, ahora);
        return fase !== "desenlace" && fase !== "dentro";
      }
      return false;
    },
    registros(): Registro[] {
      return [...registros.values()];
    },
    suscribir(f: () => void): () => void {
      oyentes.add(f);
      return () => {
        oyentes.delete(f);
      };
    },
  };
}

export type Despliegue = ReturnType<typeof crearDespliegue>;

export const despliegue = crearDespliegue();
