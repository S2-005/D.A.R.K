import { useEffect, useRef, useState } from "react";
import type { RecuerdosData } from "@/lib/dark-state";
import {
  MEMORIA_ESPACIO,
  cursorDeMano,
  leerManoEspacio,
  trazosDeMano,
  type Estado,
} from "@/lib/gestos/gestos-logica";
import { tr } from "@/lib/idioma/idioma";

/** Zonas del espacio: nombre y centro (x, y, z) de cada grupo. */
const GRUPOS: Record<string, [string, number, number, number]> = {
  personal: ["Personal", -260, -120, 0],
  trabajo: ["Trabajo", 250, -110, 90],
  proyectos: ["Proyectos", 110, 150, -200],
  otros: ["Otros", -150, 170, 190],
};
const zonaDe = (grupo: string) => (GRUPOS[grupo] ? grupo : "otros");
const LIMITE = 170; // píxeles que hay que alejar un punto para borrarlo

type Punto = { x: number; y: number; z: number };
type Pantalla = { X: number; Y: number; f: number; k: number; z: number };
type Gesto = {
  x: number;
  y: number;
  x0: number;
  y0: number;
  uid: string | null;
  desplaza: boolean;
  movido: boolean;
  /** Gesto hecho con la mano: gira en un solo eje, el que fije el primer impulso. */
  mano: boolean;
  eje: "x" | "y" | null;
};

/** Número estable en [0, 1) a partir del uid: cada recuerdo cae siempre en el mismo sitio. */
function semilla(texto: string, sal: number): number {
  let h = 2166136261 ^ sal;
  for (let i = 0; i < texto.length; i++) h = Math.imul(h ^ texto.charCodeAt(i), 16777619);
  // Mezcla final: sin ella, uids que solo difieren en el último carácter caen juntos.
  h = Math.imul(h ^ (h >>> 16), 0x85ebca6b);
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

/** Puntos sobre dos hemisferios arrugados: la silueta de un cerebro. */
const CEREBRO: Punto[] = Array.from({ length: 90 }, (_, i) => {
  const lado = i % 2 ? 1 : -1;
  const v = 1 - (2 * (Math.floor(i / 2) + 0.5)) / 45;
  const giro = i * 2.39996;
  const r = Math.sqrt(1 - v * v) * (1 + 0.1 * Math.sin(giro * 3 + v * 7));
  return {
    x: lado * (0.08 + Math.abs(Math.cos(giro)) * r * 0.66),
    y: v * 0.72 * (v < 0 ? 1.05 : 0.85),
    z: Math.sin(giro) * r,
  };
});
const UNIONES: [number, number][] = CEREBRO.flatMap((a, i) =>
  CEREBRO.map((b, j) => [j, Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z)] as const)
    .filter(([j]) => j > i && j % 2 === i % 2)
    .sort((a, b) => a[1] - b[1])
    .slice(0, 3)
    .map(([j]) => [i, j] as [number, number]),
);

/** El acceso rápido: un cerebro de nodos que gira despacio de izquierda a derecha.
 *  Se entra con clic o agarrándolo y haciéndole zoom, como a los núcleos. */
export function CerebroIcono({
  color,
  onClick,
  agarrable,
  escala = 1,
}: {
  color: string;
  onClick: () => void;
  /** Id gestual, o nada mientras la zona aún no admite agarres. */
  agarrable?: string | undefined;
  escala?: number;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = ref.current?.getContext("2d");
    if (!ctx) return;
    const quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let cuadro = 0;
    const pintar = (t: number) => {
      const a = quieto ? 0.6 : t / 2600;
      const p = CEREBRO.map((n) => ({
        X: 90 + (n.x * Math.cos(a) + n.z * Math.sin(a)) * 62,
        Y: 70 + n.y * 62,
        f: (-n.x * Math.sin(a) + n.z * Math.cos(a) + 1.3) / 2.6, // 0 atrás, 1 delante
      }));
      ctx.setTransform(2, 0, 0, 2, 0, 0);
      ctx.clearRect(0, 0, 180, 140);
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.lineWidth = 1;
      for (const [i, j] of UNIONES) {
        ctx.globalAlpha = 0.08 + 0.4 * p[i]!.f;
        ctx.beginPath();
        ctx.moveTo(p[i]!.X, p[i]!.Y);
        ctx.lineTo(p[j]!.X, p[j]!.Y);
        ctx.stroke();
      }
      for (const n of p) {
        ctx.globalAlpha = 0.25 + 0.75 * n.f;
        ctx.beginPath();
        ctx.arc(n.X, n.Y, 1 + 1.8 * n.f, 0, 7);
        ctx.fill();
      }
      cuadro = requestAnimationFrame(pintar);
    };
    cuadro = requestAnimationFrame(pintar);
    return () => cancelAnimationFrame(cuadro);
  }, [color]);
  return (
    <button
      type="button"
      className="dark-cerebro pointer-events-auto"
      onClick={onClick}
      aria-label={tr("Abrir mis recuerdos")}
      data-agarrable={agarrable}
      data-agarrable-fijo="1"
      style={escala > 1 ? { scale: String(escala) } : undefined}
      title={tr("Recuerdos")}
    >
      <canvas ref={ref} width={360} height={280} />
    </button>
  );
}


interface Props {
  datos: RecuerdosData | null | undefined;
  /** "r, g, b" del color de la interfaz activa. */
  color: string;
  constelacion: boolean;
  /** Las manos del canal gestual, en píxeles de pantalla. */
  manos: Estado["manos"];
  /** Sale del espacio; `borrar` son los recuerdos arrastrados fuera. */
  onClose: (borrar: string[]) => void;
}

/**
 * Los recuerdos como puntos unidos en un espacio con profundidad. Arrastrar el
 * vacío gira, clic derecho o Espacio desplazan, la rueda acerca, arrastrar un
 * punto lejos lo quita y Ctrl+Z lo devuelve. Nada se borra de verdad hasta salir.
 */
export function EspacioRecuerdos({ datos, color, constelacion, manos, onClose }: Props) {
  const lienzo = useRef<HTMLCanvasElement>(null);
  const rotulo = useRef<HTMLDivElement>(null);
  const conManos = useRef<(manos: Estado["manos"]) => void>(() => {});
  const [abierto, setAbierto] = useState<string | null>(null);
  const [aviso, setAviso] = useState("");
  const vivo = useRef({ datos, color, constelacion, onClose, abierto });
  vivo.current = { datos, color, constelacion, onClose, abierto };

  useEffect(() => conManos.current(manos), [manos]);

  useEffect(() => {
    if (!aviso) return;
    const t = setTimeout(() => setAviso(""), 2600);
    return () => clearTimeout(t);
  }, [aviso]);

  useEffect(() => {
    const el = lienzo.current;
    const ctx = el?.getContext("2d");
    if (!el || !ctx) return;
    const quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const borrados: { uid: string; puente: [string, string][] }[] = [];
    const fuera = () => new Set(borrados.map((b) => b.uid));
    const arrastre = new Map<string, { dx: number; dy: number }>();
    let vista = new Map<string, Pantalla>();
    let gx = -0.18;
    let gy = 0.35;
    let gz = 0; // giro de volante, solo con las dos manos
    let zoom = 1;
    let pan: [number, number] = [0, 0];
    let meta = { zoom: 1, pan: [0, 0] as [number, number] };
    let gesto: Gesto | null = null;
    let sobre: string | null = null;
    let espacio = false;
    let enviado = false;
    let cuadro = 0;
    let enMano: Estado["manos"] = [];
    let memoria = MEMORIA_ESPACIO;
    let conMano = 0;
    let leyendoHasta = 0; // hasta entonces las manos no hacen nada
    let zoomMax = 3; // el mayor acercamiento con todos los puntos dentro

    const sitio = (uid: string, grupo: string): Punto => {
      const [, x, y, z] = GRUPOS[zonaDe(grupo)]!;
      return {
        x: x + (semilla(uid, 1) - 0.5) * 210,
        y: y + (semilla(uid, 2) - 0.5) * 190,
        z: z + (semilla(uid, 3) - 0.5) * 210,
      };
    };
    const proyectar = ({ x, y, z }: Punto): Pantalla => {
      const x1 = x * Math.cos(gy) + z * Math.sin(gy);
      const z1 = -x * Math.sin(gy) + z * Math.cos(gy);
      const y2 = y * Math.cos(gx) - z1 * Math.sin(gx);
      const z2 = y * Math.sin(gx) + z1 * Math.cos(gx);
      const f = 900 / Math.max(240, 900 + z2);
      const k = f * zoom * Math.max(0.55, Math.min(1, el.clientWidth / 900));
      return {
        X: el.clientWidth / 2 + pan[0] + (x1 * Math.cos(gz) - y2 * Math.sin(gz)) * k,
        Y: el.clientHeight / 2 + pan[1] + (x1 * Math.sin(gz) + y2 * Math.cos(gz)) * k,
        f,
        k,
        z: z2,
      };
    };
    const vivos = () => {
      const no = fuera();
      return (vivo.current.datos?.nodos ?? []).filter((n) => !no.has(n.uid));
    };
    const aristas = (): [string, string][] => [
      ...(vivo.current.datos?.aristas ?? []),
      ...borrados.flatMap((b) => b.puente),
    ];

    /** La mano entera y, encima, el punto con el que apunta (relleno si agarra). */
    const dibujarMano = (m: Estado["manos"][number], c: string) => {
      const agarra = memoria.modo === "agarra" && memoria.id === m.id;
      const trazos = trazosDeMano(m, cursorDeMano(m));
      ctx.lineCap = ctx.lineJoin = "round";
      ctx.lineWidth = 2;
      ctx.strokeStyle = `rgba(${c}, ${agarra ? 0.85 : 0.5})`;
      ctx.fillStyle = `rgba(${c}, 0.8)`;
      for (const trazo of trazos) {
        ctx.beginPath();
        for (const p of trazo) ctx.lineTo(p.x, p.y);
        ctx.stroke();
        for (const p of trazo) {
          ctx.beginPath();
          ctx.arc(p.x, p.y, 2.5, 0, 7);
          ctx.fill();
        }
      }
      const punto = cursorDeMano(m);
      ctx.strokeStyle = ctx.fillStyle = "rgba(255, 255, 255, 0.9)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(punto.x, punto.y, agarra ? 9 : 14, 0, 7);
      if (agarra) ctx.fill();
      else ctx.stroke();
    };

    /** Ni se salen de la pantalla ni se acerca tanto que no quepan. */
    const encuadrar = (an: number, al: number) => {
      const puntos = [...vista].map(([uid, p]) => {
        const a = arrastre.get(uid);
        return { x: p.X - (a?.dx ?? 0), y: p.Y - (a?.dy ?? 0) };
      });
      const xs = puntos.map((p) => p.x);
      const ys = puntos.map((p) => p.y);
      const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
      const margen = 90;
      const cabe = Math.min(
        (an - 2 * margen) / Math.max(1, x1 - x0),
        (al - 2 * margen) / Math.max(1, y1 - y0),
      );
      zoomMax = Math.max(1, Math.min(3, zoom * cabe));
      meta.zoom = Math.min(meta.zoom, zoomMax);
      const corregir = (menor: number, mayor: number, lado: number) =>
        menor < margen ? margen - menor : mayor > lado - margen ? lado - margen - mayor : 0;
      const dx = corregir(x0, x1, an);
      const dy = corregir(y0, y1, al);
      if (!dx && !dy) return;
      pan = [pan[0] + dx, pan[1] + dy];
      meta.pan = [meta.pan[0] + dx, meta.pan[1] + dy];
      for (const p of vista.values()) {
        p.X += dx;
        p.Y += dy;
      }
    };

    const pintar = (t: number) => {
      const { color: c, constelacion: cielo, abierto: leyendo } = vivo.current;
      const an = el.clientWidth;
      const al = el.clientHeight;
      const d = Math.min(window.devicePixelRatio || 1, 2);
      if (el.width !== Math.round(an * d) || el.height !== Math.round(al * d)) {
        el.width = Math.round(an * d);
        el.height = Math.round(al * d);
      }
      ctx.setTransform(d, 0, 0, d, 0, 0);
      ctx.clearRect(0, 0, an, al);
      // Sin manos y sin acercar, el espacio vuelve solo al centro.
      if (memoria.id !== null) conMano = t;
      else if (conMano && t - conMano > 1500 && meta.zoom <= 1.05) meta.pan = [0, 0];
      zoom += (meta.zoom - zoom) * 0.14;
      pan = [pan[0] + (meta.pan[0] - pan[0]) * 0.14, pan[1] + (meta.pan[1] - pan[1]) * 0.14];
      if (!gesto && !leyendo && !sobre && !quieto) gy += 0.0006;
      const tenue = leyendo ? 0.14 : 1;
      const nodos = vivos();
      vista = new Map();
      for (const n of nodos) {
        const base = sitio(n.uid, n.grupo);
        if (!quieto) base.y += Math.sin(t / 1400 + semilla(n.uid, 4) * 6.28) * 3;
        const p = proyectar(base);
        const a = arrastre.get(n.uid);
        if (a) {
          p.X += a.dx;
          p.Y += a.dy;
          if (gesto?.uid !== n.uid) {
            a.dx *= 0.82; // vuelve a su sitio
            a.dy *= 0.82;
          }
        }
        vista.set(n.uid, p);
      }
      if (!leyendo && vista.size) encuadrar(an, al);
      ctx.lineWidth = cielo ? 0.8 : 1.2;
      ctx.setLineDash(cielo ? [2, 5] : []);
      for (const [de, a] of aristas()) {
        const p = vista.get(de);
        const q = vista.get(a);
        if (!p || !q) continue;
        ctx.strokeStyle = `rgba(${c}, ${Math.min(0.7, 0.14 * (p.f + q.f)) * tenue})`;
        ctx.beginPath();
        ctx.moveTo(p.X, p.Y);
        ctx.lineTo(q.X, q.Y);
        ctx.stroke();
      }
      ctx.setLineDash([]);
      ctx.textAlign = "center";
      for (const [clave, [nombre, x, y, z]] of Object.entries(GRUPOS)) {
        const cuantos = nodos.filter((n) => zonaDe(n.grupo) === clave).length;
        if (!cuantos) continue;
        const p = proyectar({ x, y: y - 135, z });
        ctx.font = `${Math.max(10, 12 * p.f)}px "Cascadia Code", Consolas, monospace`;
        ctx.fillStyle = `rgba(${c}, ${Math.min(1, 0.55 * p.f) * tenue})`;
        ctx.fillText(`${tr(nombre).toUpperCase()}  ${cuantos}`, p.X, p.Y);
      }
      for (const [uid, p] of [...vista].sort((a, b) => b[1].z - a[1].z)) {
        const a = arrastre.get(uid);
        const lejos = gesto?.uid === uid && !!a && Math.hypot(a.dx, a.dy) > LIMITE;
        const r = Math.min(12, Math.max(6, 6 * p.k)) * (sobre === uid ? 1.6 : 1);
        const luz = Math.min(1, 0.35 + 0.65 * p.f * p.f) * tenue;
        const tinta = lejos ? "255, 70, 70" : c;
        const halo = ctx.createRadialGradient(p.X, p.Y, 0, p.X, p.Y, r * 4);
        halo.addColorStop(0, `rgba(${tinta}, ${0.55 * luz})`);
        halo.addColorStop(1, `rgba(${tinta}, 0)`);
        ctx.fillStyle = halo;
        ctx.beginPath();
        ctx.arc(p.X, p.Y, r * 4, 0, 7);
        ctx.fill();
        ctx.fillStyle = `rgba(${tinta}, ${luz})`;
        ctx.beginPath();
        ctx.arc(p.X, p.Y, r, 0, 7);
        ctx.fill();
        if (cielo) {
          ctx.strokeStyle = `rgba(255, 255, 255, ${0.5 * luz})`;
          ctx.lineWidth = 0.7;
          ctx.beginPath();
          ctx.moveTo(p.X - r * 3, p.Y);
          ctx.lineTo(p.X + r * 3, p.Y);
          ctx.moveTo(p.X, p.Y - r * 3);
          ctx.lineTo(p.X, p.Y + r * 3);
          ctx.stroke();
        }
        if (lejos) {
          ctx.fillStyle = "rgb(255, 120, 120)";
          ctx.font = "13px Consolas, monospace";
          ctx.fillText(tr("Suelta para borrar"), p.X, p.Y - 20);
        }
      }
      for (const m of enMano) dibujarMano(m, c);
      const marca = rotulo.current;
      if (marca) {
        const p = sobre && !leyendo && !gesto?.movido ? vista.get(sobre) : undefined;
        marca.style.display = p ? "block" : "none";
        if (p) {
          marca.textContent = nodos.find((n) => n.uid === sobre)?.titulo ?? "";
          marca.style.left = `${Math.max(8, Math.min(p.X + 14, an - marca.offsetWidth - 8))}px`;
          marca.style.top = `${p.Y - 34}px`;
        }
      }
      cuadro = requestAnimationFrame(pintar);
    };

    const bajo = (x: number, y: number, radio = 18): string | null => {
      let mejor: string | null = null;
      let d = radio;
      for (const [uid, p] of vista) {
        const dist = Math.hypot(p.X - x, p.Y - y);
        if (dist < d) {
          d = dist;
          mejor = uid;
        }
      }
      return mejor;
    };
    const cerrarRecuerdo = () => {
      if (!vivo.current.abierto) return;
      setAbierto(null);
      vivo.current.abierto = null;
      meta = { zoom: 1, pan: [0, 0] };
    };
    const abrirRecuerdo = (uid: string) => {
      const n = vivos().find((x) => x.uid === uid);
      if (!n) return;
      setAbierto(uid);
      vivo.current.abierto = uid;
      leyendoHasta = performance.now() + 1000;
      gesto = null;
      sobre = null;
      const antes = { zoom, pan };
      zoom = 4;
      pan = [0, 0];
      const p = proyectar(sitio(n.uid, n.grupo));
      ({ zoom, pan } = antes);
      meta = { zoom: 4, pan: [el.clientWidth / 2 - p.X, el.clientHeight / 2 - p.Y] };
    };

    const borrar = (uid: string) => {
      const no = fuera();
      const vecinos = aristas()
        .filter(([a, b]) => a === uid || b === uid)
        .map(([a, b]) => (a === uid ? b : a))
        .filter((v) => !no.has(v));
      borrados.push({ uid, puente: vecinos.slice(1).map((v, i) => [vecinos[i]!, v]) });
      arrastre.delete(uid);
      setAviso(tr("Recuerdo borrado. Ctrl+Z para deshacer"));
    };
    const deshacer = () => {
      setAviso(borrados.pop() ? tr("Recuerdo restablecido") : tr("No hay nada que deshacer"));
    };
    const salir = () => {
      enviado = true;
      vivo.current.onClose(borrados.map((b) => b.uid));
    };

    // La mano recorre la pantalla con poco gesto: gira a media velocidad.
    let giro = 0.006;
    const tomar = (x: number, y: number, desplaza: boolean, radio?: number) => {
      giro = radio ? 0.003 : 0.006;
      if (vivo.current.abierto) return radio ? undefined : cerrarRecuerdo();
      const uid = desplaza ? null : bajo(x, y, radio);
      gesto = { x, y, x0: x, y0: y, uid, desplaza, movido: false, mano: !!radio, eje: null };
    };
    const mover = (x: number, y: number, umbral = 5) => {
      if (!gesto) return;
      const dx = x - gesto.x;
      const dy = y - gesto.y;
      gesto.x = x;
      gesto.y = y;
      if (Math.hypot(x - gesto.x0, y - gesto.y0) > umbral) gesto.movido = true;
      if (!gesto.movido) return;
      if (gesto.uid) {
        arrastre.set(gesto.uid, { dx: x - gesto.x0, dy: y - gesto.y0 });
        sobre = gesto.uid;
      } else if (gesto.desplaza) {
        meta.pan = [meta.pan[0] + dx, meta.pan[1] + dy];
        pan = [pan[0] + dx, pan[1] + dy];
      } else {
        // Con la mano se gira en un solo eje por agarre, el del primer impulso.
        if (gesto.mano)
          gesto.eje ??= Math.abs(x - gesto.x0) >= Math.abs(y - gesto.y0) ? "x" : "y";
        if (gesto.eje !== "y") gy += dx * giro;
        if (gesto.eje !== "x") gx = Math.max(-1.3, Math.min(1.3, gx + dy * giro));
      }
    };
    const soltar = () => {
      if (!gesto) return;
      const { uid, movido, mano } = gesto;
      gesto = null;
      sobre = null;
      if (!uid) return;
      const a = arrastre.get(uid);
      if (!movido) {
        if (!mano) abrirRecuerdo(uid);
      }
      else if (a && Math.hypot(a.dx, a.dy) > LIMITE) borrar(uid);
    };
    /** Acerca o aleja hacia (x, y); muy cerca de un punto, lo abre. */
    const acercar = (factor: number, x: number, y: number, radio?: number) => {
      if (vivo.current.abierto) {
        if (factor < 0.97) cerrarRecuerdo();
        return;
      }
      const cerca = bajo(x, y, radio);
      const nuevo = Math.max(1, Math.min(zoomMax, meta.zoom * factor));
      const k = nuevo / meta.zoom;
      const cx = x - el.clientWidth / 2;
      const cy = y - el.clientHeight / 2;
      meta = { zoom: nuevo, pan: [cx - (cx - meta.pan[0]) * k, cy - (cy - meta.pan[1]) * k] };
      // Con las manos (radio sin límite) el punto elegido viene hacia el centro.
      const punto = radio === Infinity && cerca && factor > 1 ? vista.get(cerca) : undefined;
      if (punto) {
        meta.pan = [
          meta.pan[0] + (el.clientWidth / 2 - punto.X) * 0.12,
          meta.pan[1] + (el.clientHeight / 2 - punto.Y) * 0.12,
        ];
      }
      // Al tope de acercamiento, seguir separando entra en el recuerdo.
      if (factor > 1.01 && cerca && meta.zoom >= zoomMax * 0.95) abrirRecuerdo(cerca);
    };

    const abajo = (e: PointerEvent) => {
      tomar(e.clientX, e.clientY, espacio || e.button === 2);
      el.setPointerCapture(e.pointerId);
    };
    const mueve = (e: PointerEvent) => {
      if (gesto) return mover(e.clientX, e.clientY);
      sobre = vivo.current.abierto ? null : bajo(e.clientX, e.clientY);
      el.style.cursor = sobre ? "pointer" : "default";
    };
    const rueda = (e: WheelEvent) => {
      e.preventDefault();
      acercar(Math.exp(-e.deltaY * 0.0012), e.clientX, e.clientY);
    };

    // Manos: las reglas (qué mano manda, cuándo suelta) viven en gestos-logica.
    conManos.current = (nuevas) => {
      enMano = nuevas;
      const leido = leerManoEspacio(memoria, nuevas, performance.now(), {
        ancho: el.clientWidth,
        alto: el.clientHeight,
      });
      memoria = leido.memoria;
      if (performance.now() < leyendoHasta) return;
      for (const paso of leido.pasos) {
        if (paso.tipo === "tomar") tomar(paso.x, paso.y, false, 70);
        else if (paso.tipo === "mover") mover(paso.x, paso.y, 18);
        else if (paso.tipo === "soltar") soltar();
        else if (paso.tipo === "clic") {
          gesto = null;
          const uid = bajo(paso.x, paso.y, 70);
          if (vivo.current.abierto) cerrarRecuerdo();
          else if (uid) abrirRecuerdo(uid);
        }
        else if (paso.tipo === "cancelar") gesto = sobre = null;
        else if (paso.tipo === "acercar") {
          if (!vivo.current.abierto) gz += paso.giro;
          acercar(paso.factor, el.clientWidth / 2, el.clientHeight / 2, Infinity);
        }
        else if (vivo.current.abierto) continue;
        else if (paso.tipo === "apuntar") sobre = bajo(paso.x, paso.y, 70);
        else if (paso.tipo === "desplazar") {
          // Con tope, para no perder de vista los recuerdos.
          const tope = (v: number, lado: number) => {
            const max = lado * 0.25 * Math.max(1, meta.zoom);
            return Math.max(-max, Math.min(max, v));
          };
          meta.pan = [
            tope(meta.pan[0] + paso.dx * 0.5, el.clientWidth),
            tope(meta.pan[1] + paso.dy * 0.5, el.clientHeight),
          ];
        }
      }
    };

    const tecla = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        cerrarRecuerdo();
        deshacer();
      } else if (e.key === "Escape") {
        e.stopPropagation();
        if (vivo.current.abierto) cerrarRecuerdo();
        else salir();
      } else if (e.code === "Space") {
        e.preventDefault();
        espacio = true;
      }
    };
    const suelta = (e: KeyboardEvent) => {
      if (e.code === "Space") espacio = false;
    };
    const menu = (e: Event) => e.preventDefault();

    el.addEventListener("pointerdown", abajo);
    el.addEventListener("pointermove", mueve);
    el.addEventListener("pointerup", soltar);
    el.addEventListener("pointercancel", soltar);
    el.addEventListener("wheel", rueda, { passive: false });
    el.addEventListener("contextmenu", menu);
    window.addEventListener("keydown", tecla, true);
    window.addEventListener("keyup", suelta);
    cuadro = requestAnimationFrame(pintar);
    return () => {
      cancelAnimationFrame(cuadro);
      window.removeEventListener("keydown", tecla, true);
      window.removeEventListener("keyup", suelta);
      el.removeEventListener("pointerdown", abajo);
      el.removeEventListener("pointermove", mueve);
      el.removeEventListener("pointerup", soltar);
      el.removeEventListener("pointercancel", soltar);
      el.removeEventListener("wheel", rueda);
      el.removeEventListener("contextmenu", menu);
      // Si la interfaz se va por otro camino (bloqueo, «escóndete»), lo que se
      // quitó también se aplica: la persona ya salió del espacio.
      if (!enviado && borrados.length) vivo.current.onClose(borrados.map((b) => b.uid));
    };
  }, []);

  const recuerdo = datos?.nodos.find((n) => n.uid === abierto);
  const vacio =
    datos && !datos.nodos.length ? datos.aviso || tr("Todavía no hay recuerdos guardados.") : "";
  return (
    <div
      className="dark-recuerdos pointer-events-auto"
      style={{ ["--recuerdo" as string]: color }}
    >
      <canvas ref={lienzo} />
      <div ref={rotulo} className="dark-recuerdos-rotulo" />
      <blockquote className={recuerdo ? "ver" : ""} aria-live="polite">
        <h2>{recuerdo?.titulo}</h2>
        {recuerdo && recuerdo.resumen !== recuerdo.titulo && <p>{recuerdo.resumen}</p>}
        <footer>{recuerdo && `— ${tr(GRUPOS[zonaDe(recuerdo.grupo)]![0])}`}</footer>
      </blockquote>
      {vacio && <p className="dark-recuerdos-aviso ver">{vacio}</p>}
      <p className={`dark-recuerdos-aviso ${aviso ? "ver" : ""}`} role="status">
        {aviso}
      </p>
      <p className="dark-recuerdos-ayuda">{tr("Esc para salir · Ctrl+Z deshace")}</p>
    </div>
  );
}
