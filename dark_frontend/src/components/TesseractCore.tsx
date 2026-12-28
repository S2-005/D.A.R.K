import { giroAcumulado } from "@/lib/teseracto/giro";
import {
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
} from "react";
import type { DarkState } from "@/lib/dark-state";
import type { CoreEntityProps } from "@/types/interfaces";
import { aristaEn, nodoEn } from "@/lib/teseracto/bloqueo";
import { despliegue, type FuenteFigura } from "@/lib/teseracto/despliegue";
import {
  ARISTAS,
  VERTICES,
  cerca,
  proyectarUnidad,
  type Vertice,
} from "@/lib/teseracto/geometria";
import {
  INTENSIDAD_VOZ,
  REACCION_REPOSO,
  envolventeHabla,
  nivelVoz,
  reaccionarAVoz,
  seguir,
  type ReaccionVoz,
} from "@/lib/voz/envolvente";
import { tr } from "@/lib/idioma/idioma";

/**
 * Un solo cian, como el instalador y el primer arranque: el estado no se lee en el
 * color sino en la energía (halo, giro, paquetes por las aristas). Solo el bloqueo
 * cambia de color. Decidido en `prototipos/overlay-conectado/`.
 */
const CIAN = "#8fdcf2";

const STATE_STYLE: Record<
  DarkState,
  {
    color: string;
    scale: number;
    speed: number;
    tilt: number;
    glow: string;
    /** Brillo del halo que ilumina el espacio alrededor de la figura. */
    halo: number;
    /** Energía de reposo de cada vértice: el tamaño de su chispa. */
    energia: number;
  }
> = {
  lock: {
    color: "#ff3030",
    scale: 0.94,
    speed: 0.18,
    tilt: 0.3,
    glow: "40%",
    halo: 0.1,
    energia: 0.25,
  },
  listening: {
    color: CIAN,
    scale: 1,
    speed: 0.48,
    tilt: 0.45,
    glow: "38%",
    halo: 0.13,
    energia: 0.35,
  },
  thinking: {
    color: CIAN,
    scale: 1.12,
    speed: 0.72,
    tilt: 0.9,
    glow: "34%",
    halo: 0.15,
    energia: 0.3,
  },
  speaking: {
    color: CIAN,
    scale: 1.18,
    speed: 0.34,
    tilt: 0.32,
    glow: "46%",
    halo: 0.13,
    energia: 0.35,
  },
  transcribing: {
    color: CIAN,
    scale: 0.86,
    speed: 0.82,
    tilt: 1.1,
    glow: "32%",
    halo: 0.13,
    energia: 0.3,
  },
  showing_results: {
    color: CIAN,
    scale: 0.94,
    speed: 0.28,
    tilt: 0.62,
    glow: "30%",
    halo: 0.1,
    energia: 0.3,
  },
  acting: {
    color: CIAN,
    scale: 1.04,
    speed: 0.62,
    tilt: 0.75,
    glow: "36%",
    halo: 0.15,
    energia: 0.3,
  },
  // El reposo estaba en `speed: 0`, y con 0 el bucle de animación ni se
  // enganchaba: la figura se quedaba petrificada en su pose base. En el
  // escritorio de HollOSW eso se lee como "se colgó", así que el reposo gira
  // lento (una vuelta cada minuto) en las dos interfaces a la vez.
  idle: {
    color: CIAN,
    scale: 0.86,
    speed: 0.1,
    tilt: 0.2,
    glow: "22%",
    halo: 0.05,
    energia: 0.15,
  },
};

/** Estados en los que la energía circula por las aristas en paquetes de luz. */
const TRABAJANDO: ReadonlySet<DarkState> = new Set([
  "thinking",
  "acting",
  "transcribing",
]);
/** Cada cuánto sale un paquete, y lo que tarda en recorrer su arista. */
const PAQUETE_CADA_MS = 110;
const PAQUETE_DURA_MS = 380;
/** Lo que dura el destello de un vértice al que llega energía. */
const DESTELLO_MS = 700;
/** El latido del núcleo al cambiar de estado. */
const LATIDO_MS = 600;

const RADIO = 84;
/** Hasta dónde flota, desde el centro, un punto suelto por una búsqueda. */
const RADIO_FLOTANTE = 34;

type Rgb = [number, number, number];

function hexARgb(hex: string): Rgb {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** Mezcla dos colores en sRGB; t=0 devuelve `a`, t=1 devuelve `b`. */
function mezclarRgb(a: Rgb, b: Rgb, t: number): Rgb {
  return [
    a[0] + (b[0] - a[0]) * t,
    a[1] + (b[1] - a[1]) * t,
    a[2] + (b[2] - a[2]) * t,
  ];
}

const rgbCss = (c: Rgb) => `rgb(${c.map((v) => Math.round(v)).join(",")})`;
const BLANCO: Rgb = [255, 255, 255];

/**
 * Lo que el estado cambia de golpe y la figura alcanza con un muelle: velocidad,
 * inclinación, color, sombra y halo. Todo se interpola aquí, cuadro a cuadro, con
 * una constante de ~0,35 s (una transición CSS se comería las sílabas de la voz).
 */
type Movimiento = {
  speed: number;
  tilt: number;
  color: Rgb;
  glow: number;
  halo: number;
  energia: number;
};

/** Una onda de voz en su vuelo: sale de la órbita (r 87) y se apaga en 900 ms. */
type Onda = { r: number; opacidad: number; grosor: number };

/** Un paquete de energía a mitad de su arista: de `a` a `b`, recorrido `k`. */
type Paquete = { a: number; b: number; k: number };

type Cuadro = {
  giro: { plano: number; profundidad: number };
  reaccion: ReaccionVoz;
  color: Rgb;
  glow: number;
  halo: number;
  energia: number;
  latido: number;
  destellos: number[];
  paquetes: Paquete[];
  ondas: Onda[];
  ahora: number;
};

const VIDA_ONDA_MS = 900;
/** Cuadros por segundo cuando no habla (con voz, los de la pantalla). */
const CUADROS_SIN_VOZ = 30;

/** La pose, en píxeles del viewBox de 240. */
function project(point: Vertice, a: number, b: number, radio = RADIO) {
  const p = proyectarUnidad(point, a, b);
  return {
    x: 120 + p.x * radio,
    y: 120 + p.y * radio,
    profundidad: p.profundidad,
  };
}

const VECINOS: number[][] = VERTICES.map((_, i) =>
  ARISTAS.filter(([a, b]) => a === i || b === i).map(([a, b]) =>
    a === i ? b : a,
  ),
);

/*
 * El ángulo que lleva rodado la figura vive FUERA del componente
 * (lib/teseracto/giro.ts): `DarkOverlay` desmonta y remonta el `<TesseractCore>`
 * cada vez que la ventana del overlay toma o suelta el foco, y con el acumulador
 * dentro cada remontaje nacía en la pose base. La ignición del arranque deja allí
 * la pose en la que terminó, para que el teseracto real siga desde ella.
 */

/**
 * El sólido con los dos props del contrato que aquí tienen lectura propia:
 *
 * `tumble` no es el mismo efecto que el `rotate()` CSS del wrapper: ahí gira la
 * silueta; aquí el sólido se tambalea en sus dos planos, con el mismo reparto
 * (0.63) que `rotate4d` ya usa entre el plano yw y el xz.
 *
 * `construccion` (segundos de la secuencia de acceso, `undefined` fuera de ella)
 * dibuja la figura a medio materializar: los nodos aparecen de uno en uno y las
 * aristas se estiran desde su nodo de origen.
 *
 * `level` no entra: es el estado de React y llegaría a destiempo. La voz que suena
 * la lee el bucle de dibujo de `nivelVoz()` (lib/voz/envolvente.ts), que el puente
 * alimenta unas 30 veces por segundo mientras D.A.R.K. habla.
 *
 * Al hablar, la figura se mueve con la voz real en cuatro capas (decididas en
 * `prototipos/voz-figura/`, con intensidad 1,80): respira con el volumen, cada
 * sílaba enciende las aristas del frente, en las comas y los puntos toma aire
 * (se recoge, frena y baja el halo) y los acentos fuertes sueltan una onda desde
 * la órbita. Si el motor de voz no mide su audio, sigue la envolvente sintética.
 *
 * La luz es la del instalador (`prototipos/overlay-conectado/`): un halo que
 * ilumina el espacio, cada vértice es una chispa, al pensar o actuar la energía
 * corre por las aristas en paquetes y el vértice al que llega destella, y cada
 * cambio de estado es un latido. Los resultados nacen de sus vértices: la figura
 * suelta las aristas del vértice que sale y publica dónde está cada uno en la
 * pantalla para que el punto salga de ahí (lib/teseracto/despliegue.ts).
 */
export function TesseractCore({
  state,
  active,
  tumble = 0,
  construccion,
  sinHud,
}: CoreEntityProps) {
  // Los resultados salen de la figura central. El centinela y el hub montan la
  // suya con `sinHud`: si también se publicaran, los puntos saldrían de la esquina.
  const principal = !sinHud;
  const style = STATE_STYLE[state];
  const svgRef = useRef<SVGSVGElement>(null);
  const idGrad = `tes${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;

  // El estado manda la VELOCIDAD, nunca el ángulo: cada plano integra su propia
  // velocidad en `giroAcumulado`, que sobrevive al ciclo de vida del efecto y al
  // del componente. Es el mismo arreglo que `_giroXW`/`_giroYZ` en TesseractView.cs.
  const styleRef = useRef(style);
  styleRef.current = style;
  const stateRef = useRef(state);
  stateRef.current = state;
  // Sin bucle (inactivo o movimiento reducido) se pinta la pose guardada con el
  // estilo del estado tal cual; con bucle, el cuadro que este calcula.
  const [cuadro, setCuadro] = useState<Cuadro | null>(null);
  const [giroQuieto, setGiroQuieto] = useState(() => ({ ...giroAcumulado }));

  useEffect(() => {
    if (
      !active ||
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    )
      return;
    const inicial = styleRef.current;
    const mov: Movimiento = {
      speed: inicial.speed,
      tilt: inicial.tilt,
      color: hexARgb(inicial.color),
      glow: parseInt(inicial.glow, 10),
      halo: inicial.halo,
      energia: inicial.energia,
    };
    let reaccion = REACCION_REPOSO;
    const ondas: number[] = [];
    const destellos = new Array<number>(16).fill(-1e9);
    const paquetes: { a: number; b: number; nace: number }[] = [];
    let ultimoPaquete = 0;
    let estadoPrevio = stateRef.current;
    let latido = -1e9;
    let frame = 0;
    let last = 0;
    // Con voz, o con algo que se despliega, a la frecuencia de la pantalla (antes
    // a 18 fps: una sílaba dura ~200 ms y a 18 fps le tocaban tres o cuatro
    // cuadros). Sin nada de eso, a 30 fps: el giro lento no gana nada con más y el
    // overlay está siempre encendido, así que en reposo no se gasta CPU de balde.
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      const conVoz =
        stateRef.current === "speaking" ||
        reaccion.voz > 0.01 ||
        reaccion.pulso > 0.01 ||
        reaccion.pausa > 0.01 ||
        ondas.length > 0;
      const fluido =
        conVoz ||
        paquetes.length > 0 ||
        despliegue.registros().length > 0 ||
        (principal && despliegue.buscando(now)) ||
        now - latido < LATIDO_MS;
      if (!fluido && last && now - last < 1000 / CUADROS_SIN_VOZ) return;
      const dt = last ? Math.min(0.1, (now - last) / 1000) : 0;
      last = now;
      const st = styleRef.current;
      const estado = stateRef.current;
      const hablando = estado === "speaking";
      if (estado !== estadoPrevio) {
        estadoPrevio = estado;
        latido = now;
      }

      const k = 1 - Math.exp(-dt / 0.35);
      mov.speed += (st.speed - mov.speed) * k;
      mov.tilt += (st.tilt - mov.tilt) * k;
      mov.glow += (parseInt(st.glow, 10) - mov.glow) * k;
      mov.halo += (st.halo - mov.halo) * k;
      mov.energia += (st.energia - mov.energia) * k;
      mov.color = mezclarRgb(mov.color, hexARgb(st.color), k);

      const real = hablando ? nivelVoz(now) : 0;
      if (real === null) {
        reaccion = {
          ...REACCION_REPOSO,
          voz: seguir(reaccion.voz, envolventeHabla(now / 1000), dt),
        };
      } else {
        const paso = reaccionarAVoz(reaccion, real, dt, hablando);
        reaccion = paso.reaccion;
        if (paso.onda) {
          ondas.push(now);
          if (ondas.length > 4) ondas.shift();
        }
      }
      while (ondas.length && now - ondas[0]! >= VIDA_ONDA_MS) ondas.shift();

      // La energía circula: un paquete por una arista enlazada, y al llegar el
      // vértice destella.
      const suelto = principal ? despliegue.sueltoMaximo(now) : 0;
      if (
        (TRABAJANDO.has(estado) || suelto > 0.5) &&
        now - ultimoPaquete > PAQUETE_CADA_MS
      ) {
        ultimoPaquete = now;
        const a = Math.floor(Math.random() * 16);
        const b = VECINOS[a]![Math.floor(Math.random() * 4)]!;
        if (
          despliegue.enlace(a, now) > 0.99 &&
          despliegue.enlace(b, now) > 0.99
        )
          paquetes.push({ a, b, nace: now });
      }
      for (let i = paquetes.length - 1; i >= 0; i--) {
        if (now - paquetes[i]!.nace >= PAQUETE_DURA_MS) {
          destellos[paquetes[i]!.b] = now;
          paquetes.splice(i, 1);
        }
      }

      // Al tomar aire, el giro frena; al volver a hablar, retoma.
      // Buscando, casi se detiene: si siguiera girando en 4D, el cubo exterior
      // pasaría a ser el interior y los puntos sueltos quedarían fuera de él.
      const freno = (1 - 0.55 * reaccion.pausa) * (1 - 0.8 * suelto);
      giroAcumulado.plano += dt * mov.speed * freno;
      giroAcumulado.profundidad += dt * mov.speed * mov.tilt * freno;

      setCuadro({
        giro: { ...giroAcumulado },
        reaccion,
        color: mov.color,
        glow: mov.glow,
        halo: mov.halo,
        energia: mov.energia,
        latido: Math.max(0, 1 - (now - latido) / LATIDO_MS),
        destellos: destellos.map((t) =>
          Math.max(0, 1 - (now - t) / DESTELLO_MS),
        ),
        paquetes: paquetes.map((q) => ({
          a: q.a,
          b: q.b,
          k: (now - q.nace) / PAQUETE_DURA_MS,
        })),
        ondas: ondas.map((nace) => {
          const e = (now - nace) / VIDA_ONDA_MS;
          return {
            r: 87 + 46 * (1 - Math.pow(1 - e, 2.2)),
            opacidad: 0.32 * (1 - e),
            grosor: 1.2 * (1 - e) + 0.2,
          };
        }),
        ahora: now,
      });
    };
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      setGiroQuieto({ ...giroAcumulado });
      setCuadro(null);
    };
  }, [active, principal]);

  const ahora = cuadro?.ahora ?? 0;
  const giro = cuadro?.giro ?? giroQuieto;
  const r = cuadro?.reaccion ?? REACCION_REPOSO;
  // La voz, amplificada con la intensidad elegida; el pulso es la sílaba.
  const v = Math.min(1.6, r.voz * INTENSIDAD_VOZ);
  const p = r.pulso * INTENSIDAD_VOZ;
  const pausa = r.pausa;
  const latido = cuadro?.latido ?? 0;
  const radio =
    RADIO * (1 + 0.09 * v + 0.025 * p - 0.03 * pausa) * (1 + 0.05 * latido);

  const vertices = useMemo(() => {
    const giro4d = typeof tumble === "number" ? tumble : (tumble?.rotZ ?? 0);
    const plano = giro.plano + giro4d;
    const profundidad = giro.profundidad + 0.4 + giro4d * 0.63;
    return VERTICES.map((vertex, i) => {
      const q = project(vertex, plano, profundidad, radio);
      // Suelto por una búsqueda: deja su esquina y flota cerca del centro.
      const s = principal && ahora ? despliegue.soltura(i, ahora) : 0;
      if (s <= 0) return q;
      const dx = q.x - 120;
      const dy = q.y - 120;
      const k = Math.min(1, RADIO_FLOTANTE / (Math.hypot(dx, dy) || 1));
      const fx = 120 + dx * k + 10 * Math.sin(ahora / 1100 + i * 1.7);
      const fy = 120 + dy * k + 9 * Math.cos(ahora / 1350 + i * 2.3);
      return { ...q, x: q.x + (fx - q.x) * s, y: q.y + (fy - q.y) * s };
    });
  }, [giro, tumble, radio, principal, ahora]);

  // Dónde está cada vértice en la pantalla: de ahí salen los puntos de los
  // resultados. No se publica en cada cuadro (leer la caja fuerza un layout): se
  // deja una fuente que el despliegue consulta solo mientras hay resultados. La
  // caja del SVG ya trae la escala del estado aplicada.
  const verticesRef = useRef(vertices);
  useLayoutEffect(() => {
    verticesRef.current = vertices;
  }, [vertices]);
  useEffect(() => {
    if (!principal) return;
    const fuente: FuenteFigura = () => {
      const caja = svgRef.current?.getBoundingClientRect();
      if (!caja || caja.width === 0) return null;
      const actuales = verticesRef.current;
      return {
        puntos: actuales.map((q) => ({
          x: caja.left + (q.x / 240) * caja.width,
          y: caja.top + (q.y / 240) * caja.height,
        })),
        profundidades: actuales.map((q) => q.profundidad),
      };
    };
    despliegue.publicarFigura(fuente);
    return () => despliegue.retirarFigura(fuente);
  }, [principal]);

  // Cuánto de la secuencia va puesto sobre cada pieza. Sin `construccion` los
  // factores son 1 y el componente dibuja exactamente lo de siempre.
  const primerNodo = construccion === undefined ? 1 : nodoEn(construccion, 0);
  const enlace = (i: number) =>
    principal && construccion === undefined && cuadro
      ? despliegue.enlace(i, ahora)
      : 1;
  const destello = (i: number) => cuadro?.destellos[i] ?? 0;

  // El encendido va al trazo nítido (color hacia blanco), no al halo: el
  // drop-shadow tiene offset 0 y copia la arista desenfocada sobre sí misma,
  // así que subirle el alfa lava la línea y se lee como pérdida de calidad.
  const base = cuadro?.color ?? hexARgb(style.color);
  const color = rgbCss(
    mezclarRgb(base, BLANCO, Math.min(0.55, v * 0.3 + p * 0.18)),
  );
  const glowBase = cuadro?.glow ?? parseInt(style.glow, 10);
  const glow = `${Math.max(10, Math.round(glowBase + v * 8 + p * 6 - pausa * 10))}%`;
  // El halo ilumina el espacio: sube con la voz y con cada latido; al escuchar,
  // respira.
  const respira = state === "listening" && cuadro ? Math.sin(ahora / 900) : 0;
  const halo = Math.max(
    0,
    (cuadro?.halo ?? style.halo) +
      0.22 * latido +
      0.18 * v -
      0.05 * pausa +
      0.04 * respira,
  );
  const energia = (cuadro?.energia ?? style.energia) + 0.12 * respira;

  return (
    <>
      <div
        className="dark-tesseract-halo"
        aria-hidden="true"
        style={{
          color: rgbCss(base),
          opacity: Math.min(1, halo * 2.2) * primerNodo,
          transform: `scale(${1 + 0.12 * v + 0.04 * respira})`,
        }}
      />
      <svg
        ref={svgRef}
        className="dark-tesseract dark-core-entity"
        data-state={state}
        aria-hidden={!active}
        viewBox="0 0 240 240"
        role="img"
        aria-label={tr("Núcleo geométrico: {0}", state)}
        style={
          {
            "--tesseract-color": color,
            "--tesseract-scale": style.scale,
            "--tesseract-glow": glow,
          } as CSSProperties
        }
      >
        <defs>
          {/* La chispa del instalador: centro blanco, cuerpo del color, borde que se apaga. */}
          <radialGradient id={`${idGrad}-chispa`}>
            <stop offset="0" stopColor="#fff" stopOpacity="0.95" />
            <stop offset="0.18" stopColor="currentColor" stopOpacity="0.6" />
            <stop offset="1" stopColor="currentColor" stopOpacity="0" />
          </radialGradient>
        </defs>
        <circle
          className="dark-tesseract-orbit"
          cx="120"
          cy="120"
          r="87"
          style={{ opacity: (0.12 + 0.1 * v - 0.05 * pausa) * primerNodo }}
        />
        {cuadro?.ondas.map((onda, i) => (
          <circle
            key={i}
            className="dark-tesseract-onda"
            cx="120"
            cy="120"
            r={onda.r}
            style={{ opacity: onda.opacidad, strokeWidth: onda.grosor }}
          />
        ))}
        {ARISTAS.map(([from, to], i) => {
          const a = vertices[from]!;
          const b = vertices[to]!;
          // El grosor y la opacidad los manda la profundidad en el cuarto eje, no
          // el índice de la arista: así la figura tiene fondo.
          const t = cerca((a.profundidad + b.profundidad) / 2);
          // La sílaba enciende sobre todo el frente (lo cercano): la figura articula.
          const frente = Math.max(0, (t - 0.45) / 0.55);
          // En la secuencia la arista aún no llega hasta el otro nodo: se estira
          // desde `a`, que es el nodo del que nació. Con r = 1 es la arista entera.
          const estirada =
            construccion === undefined ? 1 : aristaEn(construccion, i);
          // Si uno de sus vértices sale a ser un resultado, la arista se suelta:
          // se retrae hacia sus dos extremos hasta desaparecer.
          const en = Math.min(enlace(from), enlace(to));
          if (en < 0.02) return null;
          // El vértice al que acaba de llegar energía enciende sus aristas.
          const f = Math.max(destello(from), destello(to));
          const estilo: CSSProperties = {
            opacity:
              Math.min(
                1,
                (0.28 + 0.72 * t) *
                  (1 + 0.35 * v + 0.6 * p * frente) *
                  (1 - 0.18 * pausa) +
                  0.7 * f,
              ) *
              estirada *
              (0.4 + 0.6 * en),
            strokeWidth:
              (0.75 + 0.7 * t) * (1 + 0.6 * v + 0.7 * p * frente) + 1.4 * f,
            ...(f > 0.25
              ? { stroke: rgbCss(mezclarRgb(base, BLANCO, f)) }
              : {}),
          };
          if (en > 0.98) {
            return (
              <line
                key={`${from}-${to}`}
                x1={a.x}
                y1={a.y}
                x2={a.x + (b.x - a.x) * estirada}
                y2={a.y + (b.y - a.y) * estirada}
                className="dark-tesseract-edge"
                style={estilo}
              />
            );
          }
          const h = 0.5 * en;
          return (
            <g key={`${from}-${to}`}>
              <line
                x1={a.x}
                y1={a.y}
                x2={a.x + (b.x - a.x) * h}
                y2={a.y + (b.y - a.y) * h}
                className="dark-tesseract-edge"
                style={estilo}
              />
              <line
                x1={b.x}
                y1={b.y}
                x2={b.x - (b.x - a.x) * h}
                y2={b.y - (b.y - a.y) * h}
                className="dark-tesseract-edge"
                style={estilo}
              />
            </g>
          );
        })}
        {vertices.map((point, index) => {
          // El que ya salió lo pinta la capa del despliegue, fuera de la figura.
          if (principal && cuadro && despliegue.verticeFuera(index, ahora))
            return null;
          const t = cerca(point.profundidad);
          const frente = Math.max(0, (t - 0.45) / 0.55);
          const f =
            construccion === undefined ? 1 : nodoEn(construccion, index);
          // Los que flotan buscando brillan más: son lo que hay que mirar.
          const d = Math.max(
            destello(index),
            principal && ahora ? 0.55 * despliegue.soltura(index, ahora) : 0,
          );
          return (
            <g key={index}>
              <circle
                cx={point.x}
                cy={point.y}
                r={(3 + 6 * energia + 7 * d) * (0.6 + 0.6 * t) * (1 + 0.3 * v)}
                fill={`url(#${idGrad}-chispa)`}
                style={{ opacity: Math.min(1, 0.25 + 0.6 * energia + d) * f }}
              />
              <circle
                className="dark-tesseract-node"
                cx={point.x}
                cy={point.y}
                r={(1.25 + 0.55 * t) * (1 + 0.3 * v + 0.9 * p * frente) * f}
                style={{
                  opacity:
                    Math.min(
                      1,
                      (0.4 + 0.55 * t) * (1 + 0.3 * v + 0.5 * p * frente),
                    ) * f,
                }}
              />
            </g>
          );
        })}
        {cuadro?.paquetes.map((q, i) => {
          const a = vertices[q.a]!;
          const b = vertices[q.b]!;
          return (
            <circle
              key={`p${i}`}
              cx={a.x + (b.x - a.x) * q.k}
              cy={a.y + (b.y - a.y) * q.k}
              r={6}
              fill={`url(#${idGrad}-chispa)`}
              style={{ opacity: 0.9 }}
            />
          );
        })}
      </svg>
    </>
  );
}
