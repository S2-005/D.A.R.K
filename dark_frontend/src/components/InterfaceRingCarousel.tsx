import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
} from "react";
import { getAllInterfaces } from "@/lib/interfaces/registry";
import {
  indiceAlAbrir,
  pasoDeRueda,
  rotaHacia,
  seResincroniza,
} from "@/lib/interfaces/carrusel";
import { X } from "lucide-react";
import { cajaDelNucleo, marcarOrigenTransformacion } from "@/hooks/useIgnicionArranque";
import {
  COLOR_PERFIL,
  FIGURAS,
  brilloGas,
  pintarFigura,
  GUION_GIRO,
  perfilDe,
  suave,
  type Caja,
} from "@/lib/presencia/ignicion";
import { tr } from "@/lib/idioma/idioma";

interface InterfaceRingCarouselProps {
  open: boolean;
  activeInterfaceId: string;
  onSelect: (id: string) => void;
  onClose: () => void;
  /** La piel de la variante activa: el selector se pinta fuera de `.dark-screen`. */
  skin?: string;
  /** Acentos del estado: fuera de `.dark-screen` no se heredan, viajan aquí. */
  acento?: string;
  acento2?: string;
}

/** La talla de una pieza del anillo respecto al núcleo (la de delante). */
const ESCALA_PIEZA = 0.2;
/** Lo que tardan las otras piezas en recogerse al elegir una. */
const CIERRE_MS = 450;

type Pieza = { x: number; y: number; s: number; frente: number };

/** Dónde cae la pieza `i` del anillo: una elipse alrededor del núcleo. */
function enAnillo(i: number, total: number, giro: number, caja: Caja): Pieza {
  const ang = Math.PI / 2 + (i * Math.PI * 2) / total + giro;
  const m = Math.min(window.innerWidth, window.innerHeight);
  const frente = (Math.sin(ang) + 1) / 2;
  return {
    x: caja.cx + Math.cos(ang) * m * 0.44,
    y: caja.cy + m * 0.1 + Math.sin(ang) * m * 0.2,
    s: ESCALA_PIEZA * (0.65 + 0.35 * frente),
    frente,
  };
}

const anguloCorto = (x: number) => Math.atan2(Math.sin(x), Math.cos(x));

/**
 * El selector de interfaces: un anillo de constelaciones alrededor del núcleo
 * (prototipos/transformacion). Cada pieza es la figura de su interfaz en
 * pequeño; la de delante es la que se activa. Flechas, rueda (un gesto, un
 * paso) o clic en una pieza; Enter activa la de delante.
 *
 * El núcleo del centro es el real: el overlay se levanta mientras el carrusel
 * está abierto. Al elegir, la pieza elegida se queda donde está (de ahí sale la
 * transformación, que la recoge) y las demás se recogen hacia el núcleo.
 */
export function InterfaceRingCarousel({
  open,
  activeInterfaceId,
  onSelect,
  onClose,
  skin,
  acento,
  acento2,
}: InterfaceRingCarouselProps) {
  const interfaces = getAllInterfaces();
  const ids = useMemo(() => interfaces.map((i) => i.id), [interfaces]);
  const total = ids.length;

  const [currentIndex, setCurrentIndex] = useState(() =>
    indiceAlAbrir(ids, activeInterfaceId),
  );
  const abiertoAntes = useRef(false);
  // Tras elegir, el anillo sigue unos ms para recoger las demás piezas.
  const [cierre, setCierre] = useState<{ id: string; t0: number } | null>(null);
  const lienzoRef = useRef<HTMLCanvasElement>(null);
  const piezasRef = useRef<Pieza[]>([]);
  const datosRef = useRef({ currentIndex, cierre, activeInterfaceId });
  datosRef.current = { currentIndex, cierre, activeInterfaceId };

  // Poner delante la interfaz activa SOLO al entrar (ver `seResincroniza`).
  useEffect(() => {
    if (seResincroniza(open, abiertoAntes.current)) {
      setCurrentIndex(indiceAlAbrir(ids, activeInterfaceId));
      setCierre(null);
    }
    abiertoAntes.current = open;
  }, [open, ids, activeInterfaceId]);

  const elegir = useCallback(
    (id: string) => {
      if (id !== activeInterfaceId) {
        const i = ids.indexOf(id);
        const p = piezasRef.current[i];
        if (p) marcarOrigenTransformacion({ x: p.x, y: p.y }, p.s);
        setCierre({ id, t0: performance.now() });
        onSelect(id);
      }
      onClose();
    },
    [activeInterfaceId, ids, onSelect, onClose],
  );

  useEffect(() => {
    if (!cierre) return;
    const id = window.setTimeout(() => setCierre(null), CIERRE_MS);
    return () => window.clearTimeout(id);
  }, [cierre]);

  // Teclado: flechas giran, Enter activa la de delante, Escape cierra.
  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
        e.preventDefault();
        setCurrentIndex((prev) => rotaHacia(prev, ids, -1));
      } else if (e.key === "ArrowRight" || e.key === "ArrowDown") {
        e.preventDefault();
        setCurrentIndex((prev) => rotaHacia(prev, ids, 1));
      } else if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        const elegida = ids[currentIndex];
        if (elegida) elegir(elegida);
      } else if (
        e.key === "Escape" ||
        (e.key.toLowerCase() === "i" && (e.ctrlKey || e.metaKey))
      ) {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, currentIndex, ids, onClose, elegir]);

  // La rueda: un gesto, un paso. Cada evento alarga el gesto.
  const ultimaRueda = useRef(-Infinity);
  useEffect(() => {
    if (!open) return;
    const handleWheel = (e: WheelEvent) => {
      const ahora = performance.now();
      const paso = pasoDeRueda(e.deltaX, e.deltaY, ahora, ultimaRueda.current);
      ultimaRueda.current = ahora;
      if (paso !== 0) setCurrentIndex((prev) => rotaHacia(prev, ids, paso));
    };
    window.addEventListener("wheel", handleWheel, { passive: true });
    return () => window.removeEventListener("wheel", handleWheel);
  }, [open, ids]);

  const visible = open || cierre !== null;

  // El anillo: lo pinta su propio bucle; React no se repinta por cuadro.
  useEffect(() => {
    if (!visible) return;
    const lienzo = lienzoRef.current;
    const ctx = lienzo?.getContext("2d");
    if (!lienzo || !ctx) return;
    const perfiles = interfaces.map((it) => perfilDe(it.entityId));
    let caja = cajaDelNucleo();
    const medir = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      lienzo.width = window.innerWidth * dpr;
      lienzo.height = window.innerHeight * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      caja = cajaDelNucleo();
    };
    medir();
    window.addEventListener("resize", medir);
    const t0 = performance.now();
    let giro = -(datosRef.current.currentIndex * Math.PI * 2) / total;
    let ultimo = t0;
    let raf = 0;
    const cuadro = (ahora: number) => {
      raf = requestAnimationFrame(cuadro);
      const dt = Math.min(0.1, (ahora - ultimo) / 1000);
      ultimo = ahora;
      const { currentIndex: frente, cierre: c, activeInterfaceId: activa } = datosRef.current;
      const objetivo = -(frente * Math.PI * 2) / total;
      giro += anguloCorto(objetivo - giro) * Math.min(1, dt * 7);
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
      ctx.globalCompositeOperation = "lighter";
      const t = (ahora - t0) / 1000;
      const recoge = c ? suave((ahora - c.t0) / CIERRE_MS) : 0;
      const piezas: Pieza[] = [];
      interfaces.forEach((it, i) => {
        const p = enAnillo(i, total, giro, caja);
        piezas.push(p);
        // La elegida la recoge la transformación: aquí ya no se pinta.
        if (c && it.id === c.id) return;
        const x = caja.cx + (p.x - caja.cx) * (1 - 0.25 * recoge);
        const y = caja.cy + (p.y - caja.cy) * (1 - 0.25 * recoge);
        const s = p.s * (1 - 0.3 * recoge);
        const alfa = (0.35 + 0.65 * p.frente) * (it.id === activa ? 0.45 : 1) * (1 - recoge);
        if (alfa <= 0.003) return;
        const perfil = perfiles[i]!;
        if (perfil === "nebulosa") {
          brilloGas(ctx, x, y, caja.lado * 0.3 * s, alfa);
          return;
        }
        const figura = FIGURAS[perfil];
        const nodos = figura.proyectar(t + 2, GUION_GIRO, { cx: x, cy: y, lado: caja.lado * s });
        pintarFigura(ctx, figura, nodos, COLOR_PERFIL[perfil], alfa, alfa, s);
      });
      piezasRef.current = piezas;
    };
    raf = requestAnimationFrame(cuadro);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", medir);
    };
  }, [visible, interfaces, total]);

  // Clic: la pieza más cercana al puntero (dentro de un radio) se activa.
  const piezaEn = (x: number, y: number) => {
    let mejor = -1;
    let dist = 80;
    piezasRef.current.forEach((p, i) => {
      const d = Math.hypot(x - p.x, y - p.y);
      if (d < dist) {
        dist = d;
        mejor = i;
      }
    });
    return mejor;
  };

  if (!visible) return null;

  const delante = interfaces[currentIndex];
  const esActual = delante?.id === activeInterfaceId;

  return (
    <div
      className={`dark-anillo fixed inset-0 z-50 ${cierre ? "is-cerrando" : ""}`}
      style={
        {
          pointerEvents: open ? "auto" : "none",
          "--neb-acento": acento,
          "--neb-acento2": acento2,
        } as CSSProperties
      }
      role="dialog"
      aria-modal="true"
      aria-label={tr("Selector de interfaces visuales")}
      data-interfaz={skin}
      // Es la superficie modal: sin esto, `useOverlayClickThrough` —que solo conoce
      // las zonas interactivas del overlay— devuelve la ventana a click-through a
      // los 250 ms de abrir y ni el clic ni el teclado llegan al anillo.
      data-interactive
      onClick={(e) => {
        const i = piezaEn(e.clientX, e.clientY);
        const id = i >= 0 ? ids[i] : undefined;
        if (id) elegir(id);
      }}
      onMouseMove={(e) => {
        e.currentTarget.style.cursor = piezaEn(e.clientX, e.clientY) >= 0 ? "pointer" : "default";
      }}
    >
      <canvas ref={lienzoRef} className="dark-anillo-lienzo" aria-hidden="true" />

      <button
        onClick={(e) => {
          e.stopPropagation();
          onClose();
        }}
        type="button"
        className="dark-nav-btn dark-recorte absolute top-6 end-8 p-2"
        aria-label={tr("Cerrar selector")}
      >
        <X className="w-5 h-5" />
      </button>

      {/* Lo que está delante: su nombre, para qué es y cómo se mueve el anillo. */}
      <div className="dark-anillo-rotulo" aria-live="polite">
        <p className="dark-anillo-matriz">{tr("MATRIZ DE INTERFACES")}</p>
        <h2>
          {tr(delante?.name ?? "")}
          {esActual && <span className="dark-anillo-actual">{tr("ACTUAL")}</span>}
        </h2>
        <p className="dark-anillo-descripcion">{tr(delante?.description ?? "")}</p>
        <p className="dark-anillo-pista">
          {esActual
            ? tr("← → O RUEDA PARA GIRAR · ENTER PARA MANTENER")
            : tr("← → O RUEDA PARA GIRAR · ENTER PARA ACTIVAR")}
        </p>
      </div>
    </div>
  );
}
