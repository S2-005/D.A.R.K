import type { Ref } from "react";
import { LienzoNebulosa } from "@/components/interfaces/LienzoNebulosa";

/** Lado en px de la caja del gas; quien la usa la coloca y la escala con `transform`. */
export const LADO_GAS = 420;

/** La misma nebulosa del escenario, como núcleo del Centro. */
export function NebulosaCentro({ hablando, ref }: { hablando: boolean; ref: Ref<HTMLDivElement> }) {
  return (
    <div
      aria-hidden="true"
      ref={ref}
      style={{ position: "absolute", left: 0, top: 0, width: LADO_GAS, height: LADO_GAS, pointerEvents: "none" }}
    >
      <LienzoNebulosa activo estado={hablando ? "speaking" : "idle"} modo="nucleo" />
    </div>
  );
}
