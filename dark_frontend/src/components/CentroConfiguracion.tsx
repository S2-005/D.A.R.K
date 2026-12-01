import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { BibliotecaPanel } from "@/components/BibliotecaPanel";
import { ClavesPanel } from "@/components/ClavesPanel";
import { PrimerArranque } from "@/components/PrimerArranque";
import { SeccionBloques } from "@/components/SeccionBloques";
import { ResumenCapacidades } from "@/components/ResumenCapacidades";
import { TesseractEnvelope } from "@/components/TesseractEnvelope";
import type { CentroData } from "@/lib/dark-state";

/**
 * Centro de configuración (P2 del primer arranque).
 *
 * Dos modos: el **primer arranque** (el recorrido inmersivo de `PrimerArranque`,
 * a pantalla completa, con «Atrás», «Omitir» y «Salir» siempre a mano) y el
 * **Centro** normal (una tarjeta con la lista de secciones a la izquierda y su
 * contenido a la derecha). El primer arranque es solo un recorrido guiado por las
 * mismas secciones del Centro.
 *
 * No decide nada: pinta lo que manda el Núcleo (`menuData.centroData`) y le envía las
 * acciones de la persona. Las bibliotecas usan una pantalla genérica.
 */
type EnviarConfig = (
  operacion: string,
  extra?: Record<string, unknown>,
) => boolean;

export function CentroConfiguracion({
  open,
  datos,
  onConfig,
  onClose,
  hablando = false,
}: {
  open: boolean;
  datos: CentroData | null | undefined;
  onConfig: EnviarConfig;
  onClose: () => void;
  /** D.A.R.K. está diciendo la guía en voz alta: el rayo del teseracto corre. */
  hablando?: boolean;
}) {
  const cerrarRef = useRef<HTMLButtonElement>(null);
  // El Centro se pinta en el `body`, fuera de la columna central del overlay (que es
  // estrecha por diseño): ahí no cabría un menú con navegación. Hasta montar no hay
  // `document` (renderizado en servidor).
  const [montado, setMontado] = useState(false);
  useEffect(() => setMontado(true), []);

  useEffect(() => {
    // preventScroll: enfocar un botón de abajo no debe dejar el contenido desplazado.
    if (open && montado) cerrarRef.current?.focus({ preventScroll: true });
  }, [open, montado]);

  if (!open || !montado) return null;

  const asistente = datos?.primerArranque ?? null;

  if (datos && asistente) {
    return createPortal(
      <PrimerArranque datos={datos} hablando={hablando} onClose={onClose} onConfig={onConfig} />,
      document.body,
    );
  }

  return createPortal(
    <section
      aria-label="Centro de configuración"
      className="dark-centro-raiz"
      onKeyDown={(evento) => {
        if (evento.key === "Escape") onClose();
      }}
    >
      <div className="dark-centro-interactivo" data-interactive>
      <TesseractEnvelope>
        <div className="dark-sitios-card dark-centro-card">
          <h3 className="dark-hud-title mb-3">Centro de configuración</h3>

          {datos?.errores.map((error) => (
            <p className="dark-sitios-aviso" key={error} role="alert">
              {error}
            </p>
          ))}
          {datos?.aviso && (
            <p
              className={datos.aviso.error ? "dark-sitios-aviso" : "dark-biblioteca-ok"}
              role={datos.aviso.error ? "alert" : "status"}
            >
              {datos.aviso.mensaje}
            </p>
          )}

          {!datos ? (
            <p className="dark-sitios-vacio">Cargando…</p>
          ) : (
            <div className="dark-centro-cuerpo">
              <nav aria-label="Secciones" className="dark-centro-nav">
                {datos.secciones.map((seccion) => (
                  <button
                    aria-current={seccion.id === datos.seccion ? "page" : undefined}
                    className={`dark-centro-seccion ${seccion.id === datos.seccion ? "is-activa" : ""}`}
                    key={seccion.id}
                    onClick={() => onConfig("abrir", { seccion: seccion.id })}
                    type="button"
                  >
                    {seccion.titulo}
                    {seccion.aviso && (
                      <span aria-label="requiere atención" className="dark-centro-aviso" />
                    )}
                  </button>
                ))}
              </nav>
              <div className="dark-centro-contenido">
                <GuiaDark
                  key={datos.seccion}
                  texto={datos.secciones.find((s) => s.id === datos.seccion)?.guia ?? ""}
                />
                {datos.seccion === "resumen" && (
                  <ResumenCapacidades datos={datos.capacidades} />
                )}
                {datos.bloques && datos.seccion === datos.bloques.id && (
                  <SeccionBloques datos={datos.bloques} onConfig={onConfig} />
                )}
                {datos.claves && datos.seccion === "claves" && (
                  <ClavesPanel datos={datos.claves} onConfig={onConfig} />
                )}
                {datos.biblioteca && datos.seccion.startsWith("bib:") && (
                  <BibliotecaPanel datos={datos.biblioteca} onConfig={onConfig} />
                )}
              </div>
            </div>
          )}

          <div className="dark-sitios-acciones">
            <button
              className="dark-sitios-cerrar"
              onClick={onClose}
              ref={cerrarRef}
              type="button"
            >
              Cerrar
            </button>
          </div>
        </div>
      </TesseractEnvelope>
      </div>
    </section>,
    document.body,
  );
}

/** Lo que D.A.R.K. dice al abrir una sección: una burbuja breve en primera persona. */
function GuiaDark({ texto }: { texto: string }) {
  if (!texto) return null;
  return (
    <p className="dark-centro-guia" role="note">
      <span aria-hidden="true" className="dark-centro-guia-quien">
        D.A.R.K.
      </span>
      {texto}
    </p>
  );
}
