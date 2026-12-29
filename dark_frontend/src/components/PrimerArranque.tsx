import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { BibliotecaPanel } from "@/components/BibliotecaPanel";
import { ClavesPanel } from "@/components/ClavesPanel";
import { ResumenCapacidades } from "@/components/ResumenCapacidades";
import { SeccionBloques } from "@/components/SeccionBloques";
import {
  BLANCO,
  GUION_GIRO,
  clamp,
  pintarFigura,
  rgba,
  salida,
  suave,
} from "@/lib/presencia/ignicion";
import type { PerfilIgnicion } from "@/lib/presencia/ignicion";
import { LADO_GAS, NebulosaCentro } from "@/components/NebulosaCentro";
import type { DarkState } from "@/lib/dark-state";
import { tr } from "@/lib/idioma/idioma";
import { colorDe, estiloDe, figuraDe } from "@/lib/presencia/centro-perfil";
import {
  claveDeEscena,
  descifrarTexto,
  duracionDeHabla,
  poseDeEscena,
  posicionDeNucleo,
  puntosDeProgreso,
  type PoseNucleo,
} from "@/lib/primer-arranque";
import type { CentroData, CentroPrimerArranque } from "@/lib/dark-state";

/**
 * El primer arranque como recorrido inmersivo (prototipos/primer-arranque):
 * D.A.R.K. presenta cada paso en una escena a pantalla completa. El núcleo se
 * aparta a un lado, lo que dice se descifra bajo él (es lo mismo que oye, el
 * Núcleo lo habla), y el menú se construye: el marco se dibuja línea a línea y
 * las piezas entran una tras otra. Al pasar a la siguiente, el menú se deshace
 * en puntos que vuelan al núcleo.
 *
 * No decide nada: pinta lo que manda el Núcleo (`centroData.primerArranque`) y
 * le envía las acciones. Dentro del marco están los mismos paneles del Centro
 * (claves, bibliotecas, secciones de bloques).
 */
type EnviarConfig = (operacion: string, extra?: Record<string, unknown>) => boolean;

const SALIDA_MS = 650;
const MOVER_MS = 650;
const CONSTRUYE_MS = 380;

type Motor = {
  de: { x: number; y: number; s: number };
  a: { x: number; y: number; s: number };
  t0: number;
  dur: number;
  pose: PoseNucleo;
  particulas: { x: number; y: number; t0: number; dur: number; curva: number; b: number }[];
  latido: number;
};

const ahoraPose = (m: Motor) => {
  const k = suave((performance.now() - m.t0) / m.dur);
  return {
    x: m.de.x + (m.a.x - m.de.x) * k,
    y: m.de.y + (m.a.y - m.de.y) * k,
    s: m.de.s + (m.a.s - m.de.s) * k,
  };
};

export const SIN_CONEXION =
  "Se cortó la conexión con mi núcleo y la estoy recuperando. Lo que haya escrito sigue aquí.";

/** Escape cierra esté donde esté el foco: al cambiar de pantalla, el botón pulsado desaparece y el foco se pierde. */
export function useEscape(alPulsar: () => void) {
  const accion = useRef(alPulsar);
  accion.current = alPulsar;
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !e.defaultPrevented) accion.current();
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, []);
}

export function PrimerArranque({
  datos,
  onConfig,
  onClose,
  hablando = false,
  conectado = true,
  perfil = "teseracto",
  estado = "idle",
}: {
  datos: CentroData;
  onConfig: EnviarConfig;
  onClose: () => void;
  /** D.A.R.K. está diciendo la guía en voz alta. */
  hablando?: boolean;
  /** Hay enlace con el Núcleo. */
  conectado?: boolean;
  /** La interfaz elegida: decide la figura y la paleta. */
  perfil?: PerfilIgnicion;
  /** El estado del asistente: el color del núcleo lo sigue. */
  estado?: DarkState;
}) {
  const pa = datos.primerArranque!;
  const clave = claveDeEscena(pa.paso, pa.seccion);
  const raizRef = useRef<HTMLElement>(null);
  const lienzoRef = useRef<HTMLCanvasElement>(null);
  const gasRef = useRef<HTMLDivElement>(null);
  const estadoRef = useRef<DarkState>(estado);
  estadoRef.current = estado;
  const contenidoRef = useRef<HTMLDivElement>(null);
  const [tam, setTam] = useState(() => ({ w: window.innerWidth, h: window.innerHeight }));

  // Lo que se ve: la escena actual (o la que se está deshaciendo) y su fase.
  const [vista, setVista] = useState({ clave, datos });
  const [fase, setFase] = useState<"entra" | "listo" | "sale">("entra");
  const vistaRef = useRef(vista);
  vistaRef.current = vista;
  const faseRef = useRef(fase);
  faseRef.current = fase;
  const destino = useRef({ clave, datos });
  destino.current = { clave, datos };

  const motor = useRef<Motor | null>(null);
  if (motor.current === null) {
    const inicio = posicionDeNucleo(poseDeEscena(pa.paso, pa.seccion), tam.w, tam.h);
    motor.current = { de: inicio, a: inicio, t0: 0, dur: 1, pose: poseDeEscena(pa.paso, pa.seccion), particulas: [], latido: -1e9 };
  }

  const mover = useCallback((pose: PoseNucleo) => {
    const m = motor.current!;
    m.de = ahoraPose(m);
    m.a = posicionDeNucleo(pose, window.innerWidth, window.innerHeight);
    m.t0 = performance.now();
    m.dur = MOVER_MS;
    m.pose = pose;
  }, []);

  const absorber = useCallback((elementos: Element[]) => {
    const m = motor.current!;
    const ahora = performance.now();
    for (const el of elementos) {
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) continue;
      const n = Math.min(36, Math.max(6, Math.round((r.width + r.height) / 40)));
      for (let i = 0; i < n; i++) {
        const u = Math.random();
        const lado = Math.floor(Math.random() * 4);
        const x = lado === 1 ? r.right : lado === 3 ? r.left : r.left + u * r.width;
        const y = lado === 0 ? r.top : lado === 2 ? r.bottom : r.top + u * r.height;
        m.particulas.push({ x, y, t0: ahora + Math.random() * 220, dur: 480 + Math.random() * 260, curva: (Math.random() - 0.5) * 0.4, b: 0.5 + Math.random() * 0.5 });
      }
    }
  }, []);

  // El tamaño de la ventana.
  useEffect(() => {
    const medir = () => setTam({ w: window.innerWidth, h: window.innerHeight });
    window.addEventListener("resize", medir);
    return () => window.removeEventListener("resize", medir);
  }, []);
  useEffect(() => {
    const m = motor.current!;
    const p = posicionDeNucleo(m.pose, tam.w, tam.h);
    m.de = p;
    m.a = p;
  }, [tam]);

  // Cambia la escena: lo viejo se deshace en el núcleo y entra lo nuevo.
  useEffect(() => {
    if (clave === vistaRef.current.clave) return;
    setFase("sale");
    const piezas = contenidoRef.current ? [contenidoRef.current, ...Array.from(contenidoRef.current.children)] : [];
    absorber(piezas);
    const id = window.setTimeout(() => {
      const d = destino.current;
      const [paso, ...resto] = d.clave.split(":");
      mover(poseDeEscena(paso ?? "", resto.join(":")));
      motor.current!.latido = performance.now();
      setVista({ clave: d.clave, datos: d.datos });
      setFase("entra");
    }, SALIDA_MS);
    return () => window.clearTimeout(id);
  }, [clave, absorber, mover]);

  // Mismo paso: el contenido sigue a los datos (las pruebas, los avisos…).
  useEffect(() => {
    if (vistaRef.current.clave === clave && faseRef.current !== "sale") setVista({ clave, datos });
  }, [datos, clave]);

  // Tras entrar, el menú se construye cuando el núcleo ya casi llegó.
  useEffect(() => {
    if (fase !== "entra") return;
    const id = window.setTimeout(() => setFase("listo"), vista.clave === clave && motor.current!.t0 === 0 ? 120 : CONSTRUYE_MS);
    return () => window.clearTimeout(id);
  }, [fase, vista.clave, clave]);

  // El núcleo: el teseracto, que se mueve entre poses y recoge los menús.
  useEffect(() => {
    const lienzo = lienzoRef.current;
    const ctx = lienzo?.getContext("2d");
    if (!lienzo || !ctx) return;
    let raf = 0;
    const cuadro = (ahora: number) => {
      raf = requestAnimationFrame(cuadro);
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const W = window.innerWidth;
      const H = window.innerHeight;
      if (lienzo.width !== W * dpr || lienzo.height !== H * dpr) {
        lienzo.width = W * dpr;
        lienzo.height = H * dpr;
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.globalCompositeOperation = "lighter";
      const m = motor.current!;
      const n = ahoraPose(m);
      const lado = Math.min(W, H) * 0.62 * n.s;
      const pulso = Math.max(0, 1 - (ahora - m.latido) / 500);
      const color: [number, number, number] = [...colorDe(perfil, estadoRef.current)];
      if (gasRef.current) {
        gasRef.current.style.transform = `translate(${n.x - LADO_GAS / 2}px, ${n.y - LADO_GAS / 2}px) scale(${(lado * 1.2) / LADO_GAS})`;
      }
      const figura = figuraDe(perfil);
      const halo = ctx.createRadialGradient(n.x, n.y, 0, n.x, n.y, lado * 0.62);
      halo.addColorStop(0, rgba(color, 0.1 + 0.25 * pulso));
      halo.addColorStop(1, rgba(color, 0));
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(n.x, n.y, lado * 0.62, 0, Math.PI * 2);
      ctx.fill();
      const meta = colorDe(perfil, estadoRef.current);
      for (let i = 0; i < 3; i += 1) color[i] = (color[i] ?? 0) + ((meta[i] ?? 0) - (color[i] ?? 0)) * 0.08;
      const nodos = figura.proyectar(ahora / 1000 + 1, GUION_GIRO, { cx: n.x, cy: n.y, lado: lado * (1 + 0.06 * pulso) });
      if (perfil !== "nebulosa") pintarFigura(ctx, figura, nodos, color, 1, 1, Math.max(0.6, n.s));
      // Las partículas vuelan al núcleo y lo hacen latir al llegar.
      m.particulas = m.particulas.filter((pt) => {
        const e = (ahora - pt.t0) / pt.dur;
        if (e < 0) return true;
        if (e >= 1) {
          m.latido = ahora;
          return false;
        }
        const k = salida(e);
        const dx = n.x - pt.x;
        const dy = n.y - pt.y;
        const arco = Math.sin(Math.PI * k) * pt.curva;
        const x = pt.x + dx * k - dy * arco;
        const y = pt.y + dy * k + dx * arco;
        const g = ctx.createRadialGradient(x, y, 0, x, y, 6);
        g.addColorStop(0, rgba(BLANCO, 0.9 * pt.b));
        g.addColorStop(0.3, rgba(color, 0.5 * pt.b));
        g.addColorStop(1, rgba(color, 0));
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(x, y, 6, 0, Math.PI * 2);
        ctx.fill();
        return true;
      });
    };
    raf = requestAnimationFrame(cuadro);
    return () => cancelAnimationFrame(raf);
  }, [perfil]);

  useEffect(() => {
    raizRef.current?.focus({ preventScroll: true });
  }, []);
  useEscape(onClose);

  const v = vista.datos.primerArranque!;
  const seccion = vista.datos.secciones.find((x) => x.id === v.seccion);
  const enSeccion = v.seccion !== "";
  const pose = poseDeEscena(v.paso, v.seccion);
  const esUltimo = v.indice >= v.total - 1;
  const paso = (accion: string) => onConfig("paso", { datos: { accion } });
  const titulo = enSeccion ? (seccion?.titulo ?? v.seccion) : (tituloDePaso(v.paso) ?? v.paso);
  const guia = v.guia || seccion?.guia || "";
  const p = posicionDeNucleo(pose, tam.w, tam.h);

  return (
    <section
      aria-label={tr("Primer arranque")}
      className={`dark-luz dark-pa dark-pa-${fase}`}
      data-interactive
      ref={raizRef}
      // De dónde sale la luz que reciben fondos y bordes: del núcleo.
      style={{ ...estiloDe(perfil, estado), "--nx": `${p.x}px`, "--ny": `${p.y}px` } as CSSProperties}
      tabIndex={-1}
    >
      {perfil === "nebulosa" && <NebulosaCentro hablando={hablando} ref={gasRef} />}
      <canvas aria-hidden="true" className="dark-pa-nucleo" ref={lienzoRef} />

      <Guia
        ancha={pose !== "lado"}
        hablando={hablando}
        key={vista.clave}
        left={p.x}
        texto={guia}
        top={p.y + Math.min(tam.w, tam.h) * 0.17 * p.s * 1.25 + 26}
      />

      <button className="dark-pa-salir" onClick={() => (conectado ? paso("salir") : onClose())} type="button">
        {tr("Salir del asistente")}
      </button>

      <div className={`dark-pa-menu is-${pose}`} inert={!conectado} key={`m:${vista.clave}`}>
        {pose !== "centro" && <Marco listo={fase === "listo"} />}
        <div className="dark-pa-contenido" ref={contenidoRef}>
          <p className="dark-pa-etiqueta">
            {tr("PASO {0} DE {1}", v.indice + 1, v.total)}
          </p>
          <h2 className="dark-pa-titulo">{titulo}</h2>
          <Cuerpo datos={vista.datos} onConfig={onConfig} />
          <div className="dark-pa-acciones">
            <button className="dark-sitios-cerrar" disabled={v.indice === 0} onClick={() => paso("anterior")} type="button">
              {tr("Atrás")}
            </button>
            <button className="dark-sitios-cerrar" onClick={() => paso("omitir")} type="button">
              {enSeccion ? tr("Más tarde") : tr("Omitir este paso")}
            </button>
            <button className="dark-sitios-guardar" data-foco="siguiente" onClick={() => paso("siguiente")} type="button">
              {esUltimo ? tr("Terminar") : v.paso === "bienvenida" ? tr("Comenzar") : tr("Siguiente")}
            </button>
          </div>
        </div>
      </div>

      <div className="dark-pa-estado">
        {!conectado && (
          <p className="dark-sitios-aviso" role="alert">
            {tr("Se cortó la conexión con mi núcleo y la estoy recuperando. Lo que haya escrito sigue aquí.")}
          </p>
        )}
        {datos.errores.map((error) => (
          <p className="dark-sitios-aviso" key={error} role="alert">
            {error}
          </p>
        ))}
        {datos.aviso && (
          <p className={datos.aviso.error ? "dark-sitios-aviso" : "dark-biblioteca-ok"} role={datos.aviso.error ? "alert" : "status"}>
            {datos.aviso.mensaje}
          </p>
        )}
      </div>

      <div aria-hidden="true" className="dark-pa-progreso">
        {puntosDeProgreso(pa.total, pa.indice).map((estado, i) => (
          <span className={estado === "pendiente" ? "" : `is-${estado}`} key={i} />
        ))}
      </div>
    </section>
  );
}

const tituloDePaso = (paso: string): string | undefined =>
  ({
    bienvenida: tr("Bienvenida"),
    equipo: tr("Su equipo"),
    ruta: tr("¿Cómo desea configurarme?"),
    prueba: tr("Una prueba antes de terminar"),
    recuerdos: tr("Sus recuerdos"),
    resumen: tr("Qué puedo hacer en su equipo"),
  })[paso];

/** Lo que D.A.R.K. dice, descifrándose bajo el núcleo al ritmo de una voz. */
export function Guia({ texto, left, top, hablando, ancha }: { texto: string; left: number; top: number; hablando: boolean; ancha: boolean }) {
  const [visible, setVisible] = useState("");
  useEffect(() => {
    const t0 = performance.now();
    const dur = duracionDeHabla(texto);
    let raf = 0;
    const paso = () => {
      const p = (performance.now() - t0) / dur;
      setVisible(descifrarTexto(texto, clamp(p)));
      if (p < 1) raf = requestAnimationFrame(paso);
    };
    paso();
    return () => cancelAnimationFrame(raf);
  }, [texto]);
  return (
    <p className={`dark-pa-guia${hablando ? " is-hablando" : ""}${ancha ? " is-centro" : ""}`} role="note" style={{ left, top }}>
      <span aria-hidden="true" className="dark-pa-guia-quien">
        D.A.R.K.
      </span>
      {visible}
    </p>
  );
}

/** El marco chaflanado, que se dibuja línea a línea como las aristas de la ignición. */
export function Marco({ listo }: { listo: boolean }) {
  const ref = useRef<SVGSVGElement>(null);
  const [caja, setCaja] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const padre = ref.current?.parentElement;
    if (!padre) return;
    const medir = () => setCaja({ w: padre.clientWidth, h: padre.clientHeight });
    medir();
    const obs = new ResizeObserver(medir);
    obs.observe(padre);
    return () => obs.disconnect();
  }, []);
  const { w, h } = caja;
  const c = 16;
  // Empieza por el lado que mira al núcleo: el borde parece salir de él.
  const puntos = `0.6,${h / 2} 0.6,${c} ${c},0.6 ${w - c},0.6 ${w - 0.6},${c} ${w - 0.6},${h - c} ${w - c},${h - 0.6} ${c},${h - 0.6} 0.6,${h - c}`;
  return (
    <svg aria-hidden="true" className={`dark-pa-marco${listo ? " is-listo" : ""}`} height={h} ref={ref} width={w}>
      <polygon pathLength={1} points={puntos} />
    </svg>
  );
}

/** El contenido de cada pantalla: lo del Núcleo, con los paneles de siempre. */
function Cuerpo({ datos, onConfig }: { datos: CentroData; onConfig: EnviarConfig }): ReactNode {
  const pa = datos.primerArranque!;
  const enSeccion = pa.seccion !== "";
  if (pa.paso === "bienvenida") {
    const a = datos.bienvenida?.aceptacion;
    // Una sola línea: el núcleo está solo en el centro y la guía ocupa el resto.
    const detalle = a
      ? tr("Condiciones aceptadas: versión {0}", a.version) +
        (a.aceptadasEn ? tr(" · el {0}", a.aceptadasEn.slice(0, 10)) : "")
      : tr("Condiciones: sin registro (instalación de desarrollo)");
    return <p className="dark-pa-datos-linea">{tr("Canal Usuario · {0}", detalle)}</p>;
  }
  if (pa.paso === "equipo") {
    return (
      <>
        <div aria-hidden="true" className="dark-pa-barrido" />
        <PasoEquipo equipo={pa.equipo} />
      </>
    );
  }
  if (pa.paso === "ruta" && !enSeccion) return <PasoRuta onConfig={onConfig} pa={pa} />;
  if (pa.paso === "ruta" && enSeccion) {
    return (
      <div data-foco="contenido">
        {datos.claves && pa.seccion === "claves" && <ClavesPanel datos={datos.claves} onConfig={onConfig} />}
        {datos.biblioteca && pa.seccion.startsWith("bib:") && <BibliotecaPanel datos={datos.biblioteca} onConfig={onConfig} />}
        {datos.bloques && pa.seccion === datos.bloques.id && <SeccionBloques datos={datos.bloques} onConfig={onConfig} />}
      </div>
    );
  }
  if (pa.paso === "prueba") return <PasoPrueba onConfig={onConfig} pa={pa} />;
  if (pa.paso === "recuerdos") return <PasoRecuerdos onConfig={onConfig} pa={pa} />;
  if (pa.paso === "resumen") return <ResumenCapacidades datos={datos.capacidades} />;
  return null;
}

function PasoEquipo({ equipo }: { equipo: CentroPrimerArranque["equipo"] }) {
  if (!equipo) return <p className="dark-sitios-vacio">{tr("No pude leer su equipo.")}</p>;
  return (
    <div className="dark-centro-equipo" data-foco="equipo">
      <dl className="dark-centro-datos">
        <dt>{tr("Memoria (RAM)")}</dt>
        <dd>{tr(equipo.ramTexto)}</dd>
        <dt>{tr("Espacio libre para modelos")}</dt>
        <dd>{tr(equipo.libreTexto)}</dd>
        <dt>{tr("Tarjeta gráfica (VRAM)")}</dt>
        <dd>{tr(equipo.vram)}</dd>
        <dt>{tr("Perfil recomendado")}</dt>
        <dd>{equipo.perfil}</dd>
        <dt>Ollama</dt>
        <dd>
          {equipo.ollama.responde
            ? equipo.ollama.modelos.length > 0
              ? tr("Responde. Modelos instalados: {0}", equipo.ollama.modelos.join(", "))
              : tr("Responde, pero no tiene modelos instalados.")
            : tr("No responde. Ábralo si lo tiene, o instálelo desde ollama.com para usar modelos en su equipo.")}
        </dd>
      </dl>
      <p className="dark-capacidades-datos">{equipo.nota}</p>
    </div>
  );
}

/** Primero sí o no; solo tras un «no» se pregunta qué hacer con la memoria. */
function PasoRecuerdos({ pa, onConfig }: { pa: CentroPrimerArranque; onConfig: EnviarConfig }) {
  const eleccion = pa.recuerdos?.eleccion ?? "";
  const [negado, setNegado] = useState(false);
  const dijoNo = negado || eleccion === "solo_local" || eleccion === "apagada";
  const elegir = (valor: string) => onConfig("recuerdos_elegir", { datos: { eleccion: valor } });
  const opcion = (valor: string, elegida: boolean, grande: string, detalle: string, pulsar: () => void) => (
    <button
      aria-pressed={elegida}
      className={`dark-pa-mitad${elegida ? " is-elegida" : ""}`}
      key={valor}
      onClick={pulsar}
      type="button"
    >
      <span className="dark-pa-grande">{grande}</span>
      <span className="dark-capacidades-datos">{detalle}</span>
    </button>
  );
  return (
    <div className="dark-centro-ruta dark-pa-recuerdos" data-foco="recuerdos">
      {/* En el primer arranque casi nunca hay modelos aún: se avisa en condicional. */}
      <p className="dark-capacidades-datos">
        {tr("Si maneja modelos en la nube, los recuerdos del asistente pasarán por la nube, a no ser que limite el uso de recuerdos exclusivamente a modelos locales.")}
      </p>
      <div className="dark-pa-mitades" role="group" aria-label={tr("Sus recuerdos")}>
        {opcion("aceptada", eleccion === "aceptada" && !negado, tr("Aceptar"),
          tr("Cuando responda un modelo de nube, podrá recibir mis recuerdos."),
          () => { setNegado(false); elegir("aceptada"); })}
        {opcion("no", dijoNo, tr("No, gracias"),
          tr("Mis recuerdos no salen de este equipo."),
          () => { setNegado(true); })}
      </div>
      {dijoNo && <p className="dark-pa-etiqueta">{tr("¿Qué hago entonces?")}</p>}
      {dijoNo && (
        <div className="dark-pa-mitades" role="group" aria-label={tr("¿Qué hago entonces?")}>
          {opcion("solo_local", eleccion === "solo_local", tr("Solo en este equipo"),
            tr("Guardo y uso recuerdos solo cuando responde un modelo local."),
            () => elegir("solo_local"))}
          {opcion("apagada", eleccion === "apagada", tr("Apagar la memoria"),
            tr("No guardo ni uso recuerdos nuevos."),
            () => elegir("apagada"))}
        </div>
      )}
      <p className="dark-capacidades-datos">
        {tr("Este permiso cubre los recuerdos guardados. Si usa la nube, lo que se hable en la conversación sigue yendo a su proveedor.")}
      </p>
    </div>
  );
}

function PasoRuta({ pa, onConfig }: { pa: CentroPrimerArranque; onConfig: EnviarConfig }) {
  const [acepta, setAcepta] = useState<Record<string, boolean>>({});
  return (
    <div className="dark-centro-ruta">
      <div className="dark-pa-mitades" data-foco="ruta" role="group" aria-label={tr("Ruta")}>
        {(
          [
            ["rapida", tr("Ruta rápida"), tr("Un paso"), tr("Elija con qué pienso y mi voz. Lo demás se refina después.")],
            ["personalizada", tr("Ruta personalizada"), tr("Menú por menú"), tr("Todos mis ajustes: claves, modelos, voces, escucha, cámara, trato, gestos, memoria y privacidad.")],
          ] as const
        ).map(([id, nombre, grande, detalle]) => (
          <button
            aria-pressed={pa.ruta === id}
            className={`dark-pa-mitad${pa.ruta === id ? " is-elegida" : ""}${pa.ruta && pa.ruta !== id ? " is-otra" : ""}`}
            key={id}
            onClick={() => onConfig("ruta_elegir", { datos: { ruta: id } })}
            type="button"
          >
            <span className="dark-pa-etiqueta">{nombre.toUpperCase()}</span>
            <span className="dark-pa-grande">{grande}</span>
            <span className="dark-capacidades-datos">{detalle}</span>
          </button>
        ))}
      </div>
      {pa.ruta === "personalizada" && (
        <p className="dark-capacidades-datos">{tr("Con «Siguiente» lo llevo por cada menú.")}</p>
      )}
      {pa.ruta === "rapida" && pa.presets && !pa.presets.some((p) => p.aplicable) && (
        <p className="dark-capacidades-datos">
          {tr("Todavía no tengo un modelo con el que pensar. Con «Siguiente» elegimos uno y después mi voz.")}
        </p>
      )}
      {pa.ruta === "rapida" && pa.presets?.some((p) => p.aplicable) && (
        <ul className="dark-biblioteca-lista">
          {pa.presets.map((preset) => (
            <li className="dark-biblioteca-fila dark-centro-preset" key={preset.id}>
              <strong>{preset.nombre}</strong>
              <span className="dark-capacidades-datos">{preset.descripcion}</span>
              {preset.faltan.map((f) => (
                <span className="dark-capacidades-datos" key={f}>
                  {tr("Falta · {0}", f)}
                </span>
              ))}
              {preset.avisos.map((a) => (
                <span className="dark-capacidades-datos" key={a}>
                  {tr("Tenga en cuenta · {0}", a)}
                </span>
              ))}
              {preset.usaNube && preset.aplicable && (
                <label className="dark-rostro-check">
                  <input
                    checked={acepta[preset.id] === true}
                    onChange={(e) => setAcepta({ ...acepta, [preset.id]: e.target.checked })}
                    type="checkbox"
                  />
                  <span>
                    {tr("Entiendo que D.A.R.K. enviará lo que escribo y lo que él diga a mis proveedores y los usará automáticamente, también como respaldo.")}
                  </span>
                </label>
              )}
              <button
                className="dark-sitios-guardar"
                disabled={!preset.aplicable || (preset.usaNube && acepta[preset.id] !== true)}
                onClick={() => onConfig("preset_aplicar", { datos: { preset: preset.id, aceptado: acepta[preset.id] === true } })}
                type="button"
              >
                {tr("Usar esta opción")}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const estadoDePrueba = (estado: string): string | undefined =>
  ({ sin_probar: tr("sin probar"), probando: tr("probando…"), ok: tr("funciona"), fallo: tr("falló") })[estado];

function PasoPrueba({ pa, onConfig }: { pa: CentroPrimerArranque; onConfig: EnviarConfig }) {
  const prueba = pa.prueba;
  if (!prueba || prueba.items.length === 0) {
    return (
      <p className="dark-capacidades-datos">
        {tr("Todavía no eligió ningún modelo ni voz, así que no hay nada que probar. Puede continuar y hacerlo después desde el Centro.")}
      </p>
    );
  }
  return (
    <div className="dark-centro-prueba">
      <ul className="dark-biblioteca-lista">
        {prueba.items.map((item, i) => (
          <li className="dark-biblioteca-fila" key={`${item.tipo}:${item.recurso}`}>
            <span>
              <strong>{item.nombre}</strong>
              <span className="dark-capacidades-datos"> · {item.funcion}</span>
            </span>
            <span
              className={`dark-capacidades-datos ${item.estado === "fallo" ? "dark-sitios-aviso" : ""}`}
              role={item.estado === "fallo" ? "alert" : undefined}
            >
              {estadoDePrueba(item.estado)}
              {item.mensaje && ` — ${item.mensaje}`}
            </span>
            <button
              className="dark-sitios-cerrar"
              data-foco={i === 0 ? "probar" : undefined}
              disabled={item.estado === "probando"}
              onClick={() => onConfig("bib_probar", { datos: { tipo: item.tipo, recurso: item.recurso } })}
              type="button"
            >
              {tr("Probar")}
            </button>
          </li>
        ))}
      </ul>
      {prueba.vozPendiente && (
        <p className="dark-sitios-aviso" role="status">
          {tr("Pruebe la voz elegida antes de terminar (o use «Omitir este paso»).")}
        </p>
      )}
    </div>
  );
}
