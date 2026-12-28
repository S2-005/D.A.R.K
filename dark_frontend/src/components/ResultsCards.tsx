import { useEffect, useRef, useState, type CSSProperties } from "react";
import type { ResultItem } from "@/lib/dark-state";
import { ImageLightbox, type ImageAction } from "@/components/ImageLightbox";
import { TextoDescifrado } from "@/components/LineaViva";
import { MarcoLleno } from "@/components/TesseractEnvelope";
import {
  DUR_VIAJE_MS,
  ESCALON_MS,
  despliegue,
  faseEn,
  posicionEn,
  type Punto,
} from "@/lib/teseracto/despliegue";
import { tr } from "@/lib/idioma/idioma";

/**
 * Los resultados nacen del núcleo (decidido en `prototipos/overlay-conectado/`):
 * cada uno es un vértice del teseracto que suelta sus aristas, sale flotando hasta
 * su sitio en la columna de la derecha y, al llegar, se descifra su nombre al lado
 * del punto y debajo se enciende la etiqueta con la imagen y el título. El punto
 * lo pinta `CapaDespliegue`; aquí solo se marca dónde va (`.dark-nodo-punto`).
 */
export function ResultsCards({
  results,
  onSelect,
  onAction,
  onClear,
  skin,
  acento,
  acento2,
}: {
  results: ResultItem[];
  /** Compat: click antiguo = acción por defecto del backend */
  onSelect?: (index: number) => void;
  /** Nuevo: acción explícita desde el lightbox */
  onAction?: (index: number, action: ImageAction) => void;
  onClear?: () => void;
  /** La piel de la variante: estas cards se pintan fuera de `.dark-screen`. */
  skin?: string;
  /** Acentos del estado: fuera de `.dark-screen` no se heredan, viajan aquí. */
  acento?: string;
  acento2?: string;
}) {
  const [openIndex, setOpenIndex] = useState<number | null>(null);

  useEffect(() => {
    if (openIndex != null || !onClear) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClear();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClear, openIndex]);

  if (!results || results.length === 0) return null;

  const handleAction = (index: number, action: ImageAction) => {
    setOpenIndex(null);
    if (onAction) onAction(index, action);
    else if (onSelect) onSelect(index);
  };

  return (
    <>
      <div
        className="dark-nodos-resultados pointer-events-none fixed z-30"
        data-interfaz={skin}
        style={
          {
            "--neb-acento": acento,
            "--neb-acento2": acento2,
          } as CSSProperties
        }
      >
        {results.map((r, i) => (
          <NodoResultado
            key={`${i}:${r.url}`}
            resultado={r}
            indice={i}
            onAbrir={() => setOpenIndex(i)}
          />
        ))}
      </div>

      {openIndex != null && results[openIndex] && (
        <ImageLightbox
          item={results[openIndex]}
          index={openIndex}
          onClose={() => setOpenIndex(null)}
          onAction={handleAction}
          skin={skin}
          acento={acento}
          acento2={acento2}
        />
      )}
    </>
  );
}

/** El nombre corto que va al lado del punto: la fuente, o el dominio. */
function nombreDe(r: ResultItem, i: number): string {
  if (r.source) return r.source;
  let dominio = "";
  try {
    dominio = new URL(r.url).hostname.replace(/^www\./, "");
  } catch {
    // Sin URL válida (miniaturas sembradas, data:): se numera.
  }
  return dominio || `Resultado ${i + 1}`;
}

function centroDe(el: Element | null): Punto | null {
  if (!el || !el.isConnected) return null;
  const caja = el.getBoundingClientRect();
  return { x: caja.left + caja.width / 2, y: caja.top + caja.height / 2 };
}

/** Los nodos con el ratón encima: la capa les da más luz a sus puntos. */
const iluminados = new Set<string>();

function NodoResultado({
  resultado,
  indice,
  onAbrir,
}: {
  resultado: ResultItem;
  indice: number;
  onAbrir: () => void;
}) {
  const puntoRef = useRef<HTMLSpanElement>(null);
  const [llegado, setLlegado] = useState(false);
  const clave = `resultado:${indice}:${resultado.url}`;

  useEffect(() => {
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      setLlegado(true);
      return;
    }
    let llega = 0;
    // Uno detrás de otro, como en el instalador.
    const sale = window.setTimeout(() => {
      const llegada = despliegue.sacar(
        clave,
        () => centroDe(puntoRef.current),
        performance.now(),
      );
      llega = window.setTimeout(
        () => setLlegado(true),
        Math.max(0, llegada - performance.now()),
      );
    }, indice * ESCALON_MS);
    return () => {
      window.clearTimeout(sale);
      window.clearTimeout(llega);
      iluminados.delete(clave);
      despliegue.recoger(clave, performance.now());
    };
  }, [clave, indice]);

  return (
    <div
      className="dark-nodo-resultado"
      data-llegado={llegado ? "1" : "0"}
      onMouseEnter={() => iluminados.add(clave)}
      onMouseLeave={() => iluminados.delete(clave)}
    >
      <span ref={puntoRef} className="dark-nodo-punto" aria-hidden="true" />
      <div className="dark-nodo-cuerpo">
        <p className="dark-nodo-nombre">
          {llegado && (
            <TextoDescifrado
              texto={nombreDe(resultado, indice).toUpperCase()}
            />
          )}
        </p>
        <button
          type="button"
          className={`dark-result-card dark-nodo-etiqueta ${llegado ? "pointer-events-auto" : ""}`}
          // Hasta que llega su punto la etiqueta no existe: ni se pulsa ni se anuncia.
          inert={!llegado}
          onClick={onAbrir}
          aria-label={tr("Ver opciones: {0}", resultado.title || tr("Sin título"))}
        >
          <MarcoLleno />
          <img
            src={resultado.thumbnail}
            alt=""
            loading="lazy"
            referrerPolicy="no-referrer"
            onError={(e) => {
              (e.target as HTMLImageElement).style.opacity = "0";
            }}
          />
          <span>{resultado.title || tr("Sin título")}</span>
        </button>
      </div>
    </div>
  );
}

const CIAN = "143,220,242";

/**
 * La capa donde viajan los puntos de los resultados entre el teseracto y su sitio.
 * Va siempre montada (los puntos siguen volviendo cuando las tarjetas ya se
 * fueron) y solo anima mientras hay alguno: sin puntos no pide cuadros.
 */
export function CapaDespliegue() {
  const lienzoRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const lienzo = lienzoRef.current;
    const ctx = lienzo?.getContext("2d");
    if (!lienzo || !ctx) return;
    let frame = 0;
    const rastros = new Map<string, Punto[]>();
    const ajustar = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      lienzo.width = window.innerWidth * dpr;
      lienzo.height = window.innerHeight * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    const chispa = (x: number, y: number, r: number, f: number) => {
      if (f <= 0.005) return;
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, `rgba(255,255,255,${0.95 * f})`);
      g.addColorStop(0.18, `rgba(${CIAN},${0.6 * f})`);
      g.addColorStop(1, `rgba(${CIAN},0)`);
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
    };

    const pintar = (ahora: number) => {
      despliegue.purgar(ahora);
      const registros = despliegue.registros();
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
      if (registros.length === 0) {
        frame = 0;
        rastros.clear();
        return;
      }
      frame = requestAnimationFrame(pintar);
      ctx.globalCompositeOperation = "lighter";
      for (const r of registros) {
        const destino = r.destino() ?? r.ultima;
        if (!destino) continue;
        const flota = {
          x: destino.x,
          y: destino.y + Math.sin(ahora / 1300 + r.nodo.vertice) * 2,
        };
        const vertice = despliegue.verticeEnPantalla(r.nodo.vertice);
        const pos = posicionEn(r.nodo, ahora, vertice, flota);
        if (!pos) {
          rastros.delete(r.clave);
          continue;
        }
        r.ultima = pos;
        const fase = faseEn(r.nodo, ahora);
        // Estela mientras viaja; quieto, se consume.
        const rastro = rastros.get(r.clave) ?? [];
        if ((fase === "saliendo" || fase === "volviendo") && vertice) {
          rastro.push({ ...pos });
          if (rastro.length > 14) rastro.shift();
        } else if (rastro.length) rastro.shift();
        rastros.set(r.clave, rastro);
        rastro.forEach((q, i) =>
          chispa(q.x, q.y, 3 + i * 0.5, 0.05 + 0.03 * i),
        );
        // Sin figura de la que salir, el punto se enciende y se apaga en su sitio.
        let brillo = fase === "fuera" ? 1 : 0.75;
        if (!vertice) {
          brillo =
            fase === "volviendo"
              ? 1 - (ahora - (r.nodo.vuelta ?? ahora)) / DUR_VIAJE_MS
              : Math.min(1, (ahora - r.nodo.inicio) / 400);
        }
        const luz = iluminados.has(r.clave) ? 1 : 0;
        chispa(pos.x, pos.y, 14 + 6 * luz, Math.min(1, brillo + 0.3 * luz));
        chispa(pos.x, pos.y, 40, 0.12 * brillo + 0.1 * luz);
      }
      ctx.globalCompositeOperation = "source-over";
    };
    const despertar = () => {
      if (!frame) frame = requestAnimationFrame(pintar);
    };

    ajustar();
    window.addEventListener("resize", ajustar);
    const quitar = despliegue.suscribir(despertar);
    despertar();
    return () => {
      quitar();
      window.removeEventListener("resize", ajustar);
      cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <canvas
      ref={lienzoRef}
      className="pointer-events-none fixed inset-0 z-30 h-full w-full"
      aria-hidden="true"
    />
  );
}
