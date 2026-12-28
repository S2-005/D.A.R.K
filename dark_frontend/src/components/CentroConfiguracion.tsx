import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { BibliotecaPanel } from "@/components/BibliotecaPanel";
import { ClavesPanel } from "@/components/ClavesPanel";
import { Guia, Marco, PrimerArranque, SIN_CONEXION, useEscape } from "@/components/PrimerArranque";
import { SeccionBloques } from "@/components/SeccionBloques";
import { ResumenCapacidades } from "@/components/ResumenCapacidades";
import { BLANCO, GUION_GIRO, rgba, suave, type PerfilIgnicion } from "@/lib/presencia/ignicion";
import { LADO_GAS, NebulosaCentro } from "@/components/NebulosaCentro";
import type { DarkState } from "@/lib/dark-state";
import { colorDe, estiloDe, figuraDe } from "@/lib/presencia/centro-perfil";
import type { CentroData } from "@/lib/dark-state";
import { tr } from "@/lib/idioma/idioma";

/**
 * Centro de configuración (prototipos/centro-configuracion).
 *
 * Dos modos: el **primer arranque** (el recorrido inmersivo de `PrimerArranque`) y el
 * **Centro**, a pantalla completa: el teseracto es la fuente de luz, las secciones son
 * puntos que salen de él y quedan en arco a su lado, y la sección abierta es un vértice
 * que se soltó de la figura. El menú se construye con su marco y, al cambiar de sección
 * o cerrar, se deshace en chispas que vuelven al núcleo.
 *
 * No decide nada: pinta lo que manda el Núcleo (`menuData.centroData`) y le envía las
 * acciones de la persona. Las bibliotecas usan una pantalla genérica.
 */
type EnviarConfig = (
  operacion: string,
  extra?: Record<string, unknown>,
) => boolean;

type Props = {
  onConfig: EnviarConfig;
  onClose: () => void;
  /** D.A.R.K. está diciendo la guía en voz alta: el núcleo brilla más. */
  hablando?: boolean;
  /** Hay enlace con el Núcleo. Sin él no se puede guardar nada, pero lo escrito se conserva. */
  conectado?: boolean;
  /** La interfaz elegida: decide la figura y la paleta. */
  perfil?: PerfilIgnicion;
  /** El estado del asistente: el color del núcleo lo sigue. */
  estado?: DarkState;
};

export function CentroConfiguracion({
  open,
  datos,
  ...resto
}: Props & { open: boolean; datos: CentroData | null | undefined }) {
  // Se pinta en el `body`, fuera de la columna central del overlay (que es estrecha por
  // diseño). Hasta montar no hay `document` (renderizado en servidor).
  const [montado, setMontado] = useState(false);
  useEffect(() => setMontado(true), []);

  if (!open || !montado) return null;
  return createPortal(
    datos?.primerArranque ? (
      <PrimerArranque datos={datos} {...resto} />
    ) : (
      <Centro datos={datos ?? null} {...resto} />
    ),
    document.body,
  );
}

/** Dónde está el núcleo: el mismo punto del que sale la luz (`--nx`, `--ny` en el CSS). */
const NX = 0.2;
const NY = 0.44;
/** Los puntos salen antes de que se construya el primer menú. */
const ENTRADA_MS = 1200;
const ESPERA_DATOS_MS = 8000;
const SALIDA_MS = 560;
const CONSTRUYE_MS = 200;
const VIAJE_MS = 850;

const sinMovimiento = () =>
  window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

type Particula = { x: number; y: number; t0: number; curva: number };

function Centro({ datos, onConfig, onClose, hablando = false, conectado = true, perfil = "teseracto", estado = "idle" }: Props & { datos: CentroData | null }) {
  const raizRef = useRef<HTMLElement>(null);
  const lienzoRef = useRef<HTMLCanvasElement>(null);
  const gasRef = useRef<HTMLDivElement>(null);
  const estadoRef = useRef<DarkState>(estado);
  estadoRef.current = estado;
  const contenidoRef = useRef<HTMLDivElement>(null);
  const puntosRef = useRef<(HTMLButtonElement | null)[]>([]);
  const particulas = useRef<Particula[]>([]);
  const latido = useRef(-1e9);

  // Lo que se ve (la sección abierta o la que se está deshaciendo) y su fase.
  const [vista, setVista] = useState<CentroData | null>(null);
  const [fase, setFase] = useState<"entra" | "listo" | "sale">("sale");
  const [cerrando, setCerrando] = useState(false);
  const [tam, setTam] = useState(() => ({ w: window.innerWidth, h: window.innerHeight }));

  const secciones = datos?.secciones ?? [];
  const activa = cerrando ? -1 : secciones.findIndex((s) => s.id === datos?.seccion);
  // Lo último que llegó por props, para el bucle de dibujo y los temporizadores.
  const ultimo = useRef({ datos, vista, activa, hablando, total: secciones.length });
  ultimo.current = { datos, vista, activa, hablando, total: secciones.length };

  const absorber = useCallback(() => {
    if (sinMovimiento()) return;
    const ahora = performance.now();
    const menu = contenidoRef.current?.parentElement?.getBoundingClientRect();
    if (!menu) return;
    for (let i = 0; i < 110; i++) {
      particulas.current.push({
        x: menu.left + Math.random() * menu.width,
        y: menu.top + Math.random() * menu.height,
        t0: ahora + Math.random() * 180,
        curva: (Math.random() - 0.5) * 0.4,
      });
    }
  }, []);

  // Cambia la sección: lo viejo se deshace en el núcleo y entra lo nuevo.
  const seccion = datos?.seccion;
  useEffect(() => {
    if (seccion === undefined) return;
    const previa = ultimo.current.vista;
    if (previa?.seccion === seccion) {
      setFase("entra"); // volvió a la misma antes de que terminara de irse
      return;
    }
    if (previa) absorber();
    setFase("sale");
    const id = window.setTimeout(
      () => {
        latido.current = performance.now();
        setVista(ultimo.current.datos);
        setFase("entra");
      },
      sinMovimiento() ? 0 : previa ? SALIDA_MS : ENTRADA_MS,
    );
    return () => window.clearTimeout(id);
  }, [seccion, absorber]);

  // La misma sección: el contenido sigue a los datos (pruebas, avisos…).
  useEffect(() => {
    if (datos) setVista((v) => (v && v.seccion === datos.seccion ? datos : v));
  }, [datos]);

  useEffect(() => {
    if (fase !== "entra") return;
    const id = window.setTimeout(() => setFase("listo"), CONSTRUYE_MS);
    return () => window.clearTimeout(id);
  }, [fase]);

  // Al cerrar, el menú vuelve al núcleo antes de irse.
  useEffect(() => {
    if (!cerrando) return;
    absorber();
    setFase("sale");
    const id = window.setTimeout(onClose, sinMovimiento() ? 0 : SALIDA_MS);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cerrando, absorber]);

  useEffect(() => {
    raizRef.current?.focus({ preventScroll: true });
    const medir = () => setTam({ w: window.innerWidth, h: window.innerHeight });
    window.addEventListener("resize", medir);
    return () => window.removeEventListener("resize", medir);
  }, []);

  useEscape(() => setCerrando(true));

  // Si los ajustes no llegan, se dice y se puede reintentar: «Un momento…» no es para siempre.
  const [tarda, setTarda] = useState(false);
  const sinDatos = datos === null;
  useEffect(() => {
    setTarda(false);
    if (!sinDatos) return;
    const id = window.setTimeout(() => setTarda(true), ESPERA_DATOS_MS);
    return () => window.clearTimeout(id);
  }, [sinDatos]);

  // El núcleo, los puntos de las secciones y las chispas que vuelven.
  useEffect(() => {
    const lienzo = lienzoRef.current;
    const ctx = lienzo?.getContext("2d");
    if (!lienzo || !ctx) return;
    const quieto = sinMovimiento();
    const figura = figuraDe(perfil);
    const color: [number, number, number] = [...colorDe(perfil, estadoRef.current)];
    // Las figuras de muchos puntos llevan chispas más pequeñas para no empastarse.
    const grosor = figura.n > 40 ? 0.45 : 1;
    const enlace = new Float32Array(figura.n).fill(1);
    const brillo: number[] = [];
    const inicio = performance.now();
    let antes = inicio;
    let raf = 0;

    const chispa = (x: number, y: number, r: number, f: number) => {
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, rgba(BLANCO, f));
      g.addColorStop(0.2, rgba(color, 0.6 * f));
      g.addColorStop(1, rgba(color, 0));
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
    };

    const cuadro = (ahora: number) => {
      raf = requestAnimationFrame(cuadro);
      const dt = Math.min(0.1, Math.max(0, (ahora - antes) / 1000));
      antes = ahora;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const W = window.innerWidth;
      const H = window.innerHeight;
      const ancho = Math.round(W * dpr);
      const alto = Math.round(H * dpr);
      if (lienzo.width !== ancho || lienzo.height !== alto) {
        lienzo.width = ancho;
        lienzo.height = alto;
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.globalCompositeOperation = "lighter";

      const { activa: abierta, total, hablando: voz } = ultimo.current;
      const cx = W * NX;
      const cy = H * NY;
      const R = Math.min(W, H) * 0.15;
      const meta = colorDe(perfil, estadoRef.current);
      for (let i = 0; i < 3; i += 1) color[i] = (color[i] ?? 0) + ((meta[i] ?? 0) - (color[i] ?? 0)) * 0.08;
      const pulso = Math.max(0, 1 - (ahora - latido.current) / 600) + (voz ? 0.3 + 0.2 * Math.sin(ahora / 140) : 0);
      if (gasRef.current) {
        gasRef.current.style.transform = `translate(${cx - LADO_GAS / 2}px, ${cy - LADO_GAS / 2}px) scale(${(R * 3.4 * (1 + 0.05 * pulso)) / LADO_GAS})`;
      }
      const halo = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 2.8);
      halo.addColorStop(0, rgba(color, 0.2 + 0.25 * pulso));
      halo.addColorStop(0.45, rgba(color, 0.06));
      halo.addColorStop(1, rgba(color, 0));
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy, R * 2.8, 0, Math.PI * 2);
      ctx.fill();

      const nodos = figura.proyectar(quieto ? 1 : ahora / 1000 + 1, GUION_GIRO, {
        cx,
        cy,
        lado: R * 2.9 * (1 + 0.05 * pulso),
      });
      const suelto = abierta < 0 ? -1 : abierta % figura.n;
      for (let v = 0; v < figura.n; v++) {
        enlace[v] = enlace[v]! + ((v === suelto ? 0 : 1) - enlace[v]!) * (1 - Math.exp(-dt / 0.16));
      }
      for (const [i, j] of figura.aristas) {
        // Una arista suelta se retrae hacia sus dos extremos.
        const h = 0.5 * Math.min(enlace[i]!, enlace[j]!);
        if (h < 0.01) continue;
        const a = nodos[i]!;
        const b = nodos[j]!;
        const dx = (b.x - a.x) * h;
        const dy = (b.y - a.y) * h;
        ctx.strokeStyle = rgba(color, Math.min(1, 0.3 + 0.6 * ((a.p + b.p) / 2) + 0.2 * pulso));
        ctx.lineWidth = 0.8 + a.p;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(a.x + dx, a.y + dy);
        ctx.moveTo(b.x, b.y);
        ctx.lineTo(b.x - dx, b.y - dy);
        ctx.stroke();
      }
      nodos.forEach((n, v) => {
        if (v !== suelto && perfil !== "nebulosa") chispa(n.x, n.y, (6 + 6 * n.p) * grosor, 0.7);
      });

      // Cada sección sale de su vértice y flota en el arco.
      for (let i = 0; i < total; i++) {
        const boton = puntosRef.current[i];
        if (!boton) continue;
        const k = quieto ? 1 : suave((ahora - inicio - 200 - i * 70) / VIAJE_MS);
        const u = total > 1 ? (i / (total - 1)) * 2 - 1 : 0;
        const origen = nodos[i % figura.n]!;
        const x = origen.x + (cx + W * 0.155 * Math.sqrt(1 - 0.62 * u * u) - origen.x) * k;
        const y =
          origen.y +
          (cy + u * H * 0.37 - origen.y) * k +
          (quieto ? 0 : Math.sin(ahora / 1300 + i) * 2 * k);
        const meta = i === abierta ? 1 : boton.matches(":hover, :focus-visible") ? 0.5 : 0;
        const b = (brillo[i] ?? 0) + (meta - (brillo[i] ?? 0)) * (1 - Math.exp(-dt / 0.12));
        brillo[i] = b;
        if (k > 0.02) chispa(x, y, 8 + 12 * b, 0.55 + 0.45 * b);
        boton.classList.toggle("is-fuera", k > 0.95);
        boton.style.transform = `translate(${x}px, ${y}px) translateY(-50%)`;
      }

      particulas.current = particulas.current.filter((q) => {
        const e = (ahora - q.t0) / 480;
        if (e < 0) return true;
        if (e >= 1) {
          latido.current = ahora;
          return false;
        }
        const k = e * e;
        const dx = cx - q.x;
        const dy = cy - q.y;
        const arco = Math.sin(Math.PI * k) * q.curva;
        chispa(q.x + dx * k - dy * arco, q.y + dy * k + dx * arco, 6, 0.8);
        return true;
      });
    };
    raf = requestAnimationFrame(cuadro);
    return () => cancelAnimationFrame(raf);
  }, [perfil]);

  const abierta = vista?.secciones.find((s) => s.id === vista.seccion);
  const guia = abierta?.guia ?? "";

  return (
    <section
      aria-label={tr("Centro de configuración")}
      className={`dark-luz dark-pa dark-centro dark-pa-${fase}`}
      data-interactive
      ref={raizRef}
      style={estiloDe(perfil, estado)}
      tabIndex={-1}
    >
      {perfil === "nebulosa" && <NebulosaCentro hablando={hablando} ref={gasRef} />}
      <canvas aria-hidden="true" className="dark-pa-nucleo" ref={lienzoRef} />

      <Guia
        ancha={false}
        hablando={hablando}
        key={`g:${vista?.seccion ?? ""}`}
        left={tam.w * NX}
        texto={datos ? guia : tr("Un momento…")}
        top={tam.h * NY + Math.min(tam.w, tam.h) * 0.26}
      />

      <nav aria-label={tr("Secciones")}>
        {secciones.map((s, i) => (
          <button
            aria-current={i === activa ? "page" : undefined}
            disabled={!conectado}
            className={`dark-centro-punto${i === activa ? " is-activa" : ""}`}
            key={s.id}
            onClick={() => onConfig("abrir", { seccion: s.id })}
            ref={(el) => {
              puntosRef.current[i] = el;
            }}
            type="button"
          >
            {s.titulo}
            {s.aviso && <span aria-label={tr("requiere atención")} className="dark-centro-aviso" />}
          </button>
        ))}
      </nav>

      {vista && (
        <div className="dark-pa-menu is-lado" inert={fase === "sale" || !conectado} key={vista.seccion}>
          <Marco listo={fase === "listo"} />
          <div className="dark-pa-contenido" ref={contenidoRef}>
            <h2 className="dark-pa-titulo">{abierta?.titulo ?? ""}</h2>
            {vista.seccion === "resumen" && (
              <ResumenCapacidades
                datos={vista.capacidades}
                onIr={(destino) => onConfig("abrir", { seccion: destino })}
              />
            )}
            {vista.bloques && vista.seccion === vista.bloques.id && (
              <SeccionBloques datos={vista.bloques} onConfig={onConfig} />
            )}
            {vista.claves && vista.seccion === "claves" && (
              <ClavesPanel datos={vista.claves} onConfig={onConfig} />
            )}
            {vista.biblioteca && vista.seccion.startsWith("bib:") && (
              <BibliotecaPanel datos={vista.biblioteca} onConfig={onConfig} />
            )}
          </div>
        </div>
      )}

      <div className="dark-pa-estado">
        {!conectado && (
          <p className="dark-sitios-aviso" role="alert">
            {SIN_CONEXION}
          </p>
        )}
        {tarda && conectado && (
          <p className="dark-sitios-aviso" role="alert">
            {tr("No pude cargar los ajustes.")}{" "}
            <button className="dark-sitios-cerrar" onClick={() => onConfig("abrir", { seccion: "resumen" })} type="button">
              {tr("Reintentar")}
            </button>
          </p>
        )}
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
      </div>

      <button
        className="dark-sitios-cerrar dark-centro-cerrar"
        onClick={() => setCerrando(true)}
        type="button"
      >
        {tr("Cerrar")}
      </button>
    </section>
  );
}
