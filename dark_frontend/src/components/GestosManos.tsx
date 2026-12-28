import { useEffect, useRef, useState } from "react";
import {
  CONFIG,
  espejoVisible,
  geometriaVideo,
  lecturaDeEstado,
  trazosDeMano,
  type Estado,
  type EventoCuadro,
  type ModoEspejo,
} from "@/lib/gestos/gestos-logica";

/**
 * ANDAMIO DE CALIBRACIÓN, no producto: pinta detrás el cuadro que está
 * procesando el motor y encima, con el MISMA geometría, dónde ve cada mano y
 * cuánto puño queda para apagar los gestos. Sirve para ajustar el embrague, los
 * umbrales y la correspondencia cámara↔pantalla mirando la pantalla en vez de
 * adivinar; cuando el sistema esté calibrado se quita este fichero, su `import`,
 * el bloque `{mostrarManos && ...}` de `DarkOverlay`, el `pedirVideo` del hook, el
 * estado `canal` con su `?canal=` y las reglas `.dark-gestos-*` de `styles.css`.
 * Lo que queda para siempre es el anillo de agarre de
 * `.dark-core-transform[data-agarrado]`, que es la confirmación de que lo sujeto
 * es lo que se mueve.
 *
 * El panel de abajo (`lecturaDeEstado`) es la mitad numérica del andamio: los
 * números crudos de cada mano, la decisión del motor y la transformación que salió.
 * La línea de 1 Hz que escribe el motor en `gestos.log` es el instrumento, no el
 * andamio: la enciende el despliegue (`gestos/config.py:LECTURA`), así que sigue
 * escribiendo con este fichero borrado y sin el `?gestos=manos` delante.
 */

const RADIO = 14;
const RADIO_ANILLO = 34;
const CIRCUNFERENCIA = 2 * Math.PI * RADIO_ANILLO;

export function GestosManos({
  estado,
  cuadro,
  conectado,
}: {
  estado: Estado;
  cuadro: EventoCuadro | null;
  conectado: boolean;
}) {
  const cerrada = estado.manos.find((mano) => mano.cerrada);

  return (
    <div className="dark-gestos-manos" aria-hidden="true">
      {cuadro && (
        <img
          className="dark-gestos-video"
          src={cuadro.imagen}
          alt=""
          style={geometriaVideo()}
        />
      )}

      {estado.manos.map((mano) => (
        <span
          key={mano.id}
          className="dark-gesto-mano"
          data-cerrada={mano.cerrada ? "si" : undefined}
          style={{ left: mano.x - RADIO, top: mano.y - RADIO }}
        />
      ))}

      {estado.progresoCierre !== null && cerrada && (
        <svg
          className="dark-gesto-cierre"
          width={RADIO_ANILLO * 2 + 8}
          height={RADIO_ANILLO * 2 + 8}
          style={{
            left: cerrada.x - RADIO_ANILLO - 4,
            top: cerrada.y - RADIO_ANILLO - 4,
          }}
        >
          <circle
            cx={RADIO_ANILLO + 4}
            cy={RADIO_ANILLO + 4}
            r={RADIO_ANILLO}
            fill="none"
            strokeWidth={3}
            strokeLinecap="round"
            strokeDasharray={CIRCUNFERENCIA}
            strokeDashoffset={CIRCUNFERENCIA * (1 - estado.progresoCierre)}
            transform={`rotate(-90 ${RADIO_ANILLO + 4} ${RADIO_ANILLO + 4})`}
          />
        </svg>
      )}

      <pre className="dark-gestos-lectura">
        {lecturaDeEstado(estado, CONFIG, conectado).join("\n")}
      </pre>
    </div>
  );
}

/**
 * El espejo de gestos (Centro → Gestos): lo que ve la cámara, muy tenue y en
 * espejo, detrás de la interfaz, y encima cada mano marcada con puntos y líneas
 * cian. Sirve para coordinar la mano con el objeto que se quiere agarrar. Usa la
 * misma geometría que el andamio de calibración, así que la mano cae donde está
 * la mano; lo que cambia es la tinta y que NO lleva panel de números.
 *
 * Modo «siempre»: a la vista mientras los gestos estén armados. Modo «auto»:
 * aparece cuando la cámara ve una mano y se va solo poco después. El anillo
 * completo es el agarre vigente; el arco, la mano quieta que va a coger.
 */
export function EspejoGestos({
  modo,
  estado,
  cuadro,
}: {
  /** "off" no enseña la cámara, pero las manos se ven siempre. */
  modo: ModoEspejo;
  estado: Estado;
  cuadro: EventoCuadro | null;
}) {
  const [visible, setVisible] = useState(false);
  const ultimaMano = useRef(-Infinity);
  const hayManos = estado.manos.length > 0;
  const hayManosRef = useRef(hayManos);
  hayManosRef.current = hayManos;

  useEffect(() => {
    if (hayManos) ultimaMano.current = performance.now();
  }, [hayManos, estado.manos]);

  useEffect(() => {
    const evaluar = () =>
      setVisible(
        espejoVisible(modo, estado.activo, hayManosRef.current, ultimaMano.current, performance.now()),
      );
    evaluar();
    const id = window.setInterval(evaluar, 200);
    return () => window.clearInterval(id);
  }, [modo, estado.activo, hayManos]);

  return (
    <div
      className={`dark-espejo${visible || (estado.activo && hayManos) ? " is-visible" : ""}`}
      aria-hidden="true"
    >
      {modo !== "off" && cuadro && (
        <img className="dark-espejo-video" src={cuadro.imagen} alt="" style={geometriaVideo()} />
      )}
      <svg className="dark-espejo-manos">
        {estado.manos.map((mano) => {
          const agarra = estado.grupoManos.includes(mano.id) && estado.agarrado !== null;
          const progreso =
            !mano.cerrada && !agarra && mano.quietud > 0
              ? Math.min(1, mano.quietud / CONFIG.permanencia)
              : 0;
          const trazos = trazosDeMano(mano);
          return (
            <g key={mano.id} className={mano.cerrada ? "is-cerrada" : undefined}>
              {trazos.map((t, i) => (
                <polyline key={i} points={t.map((p) => `${p.x},${p.y}`).join(" ")} />
              ))}
              {trazos.flat().map((p, i) => (
                <circle key={i} cx={p.x} cy={p.y} r={1.8} />
              ))}
              <circle className="dark-espejo-cursor" cx={mano.x} cy={mano.y} r={8} />
              {agarra && <circle className="dark-espejo-agarre" cx={mano.x} cy={mano.y} r={RADIO_ANILLO} />}
              {progreso > 0 && (
                <circle
                  className="dark-espejo-progreso"
                  cx={mano.x}
                  cy={mano.y}
                  r={RADIO_ANILLO}
                  strokeDasharray={CIRCUNFERENCIA}
                  strokeDashoffset={CIRCUNFERENCIA * (1 - progreso)}
                  transform={`rotate(-90 ${mano.x} ${mano.y})`}
                />
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
