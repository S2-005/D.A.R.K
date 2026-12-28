/**
 * La figura y la paleta del Centro según la interfaz elegida. La animación es la misma
 * para todas; cambian la forma y el color. El teseracto conserva los suyos.
 */
import type { CSSProperties } from "react";
import type { DarkState } from "@/lib/dark-state";
import { IDENTIDAD } from "@/lib/presencia/identidad";
import { paletaDe } from "@/lib/interfaces/nebulosa";
import { CIAN, FIGURAS, type FiguraIgnicion, type PerfilIgnicion, type RGB } from "@/lib/presencia/ignicion";

/** La nebulosa la pinta su propio gas; estos puntos solo dicen de dónde salen las secciones. */
const PUNTOS = 12;
const NEBULOSA: FiguraIgnicion = {
  ...FIGURAS.teseracto,
  n: PUNTOS,
  orden: Array.from({ length: PUNTOS }, (_, i) => i),
  aristas: [],
  proyectar(t, _g, caja) {
    return Array.from({ length: PUNTOS }, (_, i) => {
      const angulo = (i / PUNTOS) * Math.PI * 2 + t * 0.35;
      return {
        x: caja.cx + Math.cos(angulo) * caja.lado * 0.2,
        y: caja.cy + Math.sin(angulo) * caja.lado * 0.2,
        p: 0.5,
      };
    });
  },
};

export function figuraDe(perfil: PerfilIgnicion): FiguraIgnicion {
  return perfil === "nebulosa" ? NEBULOSA : FIGURAS[perfil];
}


function hexARgb(hex: string): RGB {
  const n = parseInt(hex.replace("#", ""), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** Colores propios de cada interfaz; el teseracto conserva el del Centro. */
const COLOR_FIJO: Partial<Record<PerfilIgnicion, RGB>> = {
  orbe: hexARgb(IDENTIDAD.orbe.color),
  reactor: hexARgb(IDENTIDAD.reactor.color),
  jarvis: hexARgb(IDENTIDAD.jarvis.color),
};

/** La nebulosa sigue el color de su gas (cambia con el estado); las demás tienen uno fijo. */
export function colorDe(perfil: PerfilIgnicion, estado: DarkState = "idle"): RGB {
  if (perfil === "nebulosa") return hexARgb(paletaDe(estado).c1);
  return COLOR_FIJO[perfil] ?? CIAN;
}

/** Variables CSS de la paleta; el teseracto no define ninguna y queda como estaba. */
export function estiloDe(perfil: PerfilIgnicion, estado: DarkState = "idle"): CSSProperties {
  if (perfil === "teseracto") return {};
  const rgb = colorDe(perfil, estado);
  const claro = rgb.map((c) => Math.round(c + (255 - c) * 0.4));
  return {
    "--pa-rgb": rgb.join(", "),
    "--pa-claro": `rgb(${claro.join(", ")})`,
    "--dark-cyan": `rgb(${rgb.join(", ")})`,
  } as CSSProperties;
}
