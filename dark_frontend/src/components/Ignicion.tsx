import { useEffect, useRef } from "react";
import {
  BLANCO,
  brilloGas,
  pintarFigura,
  rgba,
  CIAN,
  COLOR_PERFIL,
  FIGURAS,
  GUION_GAS_TRANSFORMACION,
  GUION_GIRO,
  T_TRANSFORMACION,
  planTransformacion,
  avanceChispa,
  azar,
  clamp,
  colorEn,
  crearImplosion,
  crearPolvo,
  mezcla,
  nodoCompleto,
  posicionGrano,
  posicionPolvo,
  posicionesDeOrden,
  puntoArco,
  radioBola,
  salida,
  suave,
  temblor,
  type Caja,
  type FiguraIgnicion,
  type Guion,
  type PerfilIgnicion,
  type Punto,
  type PuntoIgnicion,
  type RGB,
} from "@/lib/presencia/ignicion";
import { ignicionGas } from "@/lib/presencia/ignicion-gas";
import type { PiezaArranque } from "@/lib/dark-state";
import { tr } from "@/lib/idioma/idioma";


/** Un punto de luz con halo: la chispa del despertar. */
function chispa(c: CanvasRenderingContext2D, x: number, y: number, radio: number, color: RGB, fuerza: number) {
  const g = c.createRadialGradient(x, y, 0, x, y, radio);
  g.addColorStop(0, rgba(BLANCO, 0.95 * fuerza));
  g.addColorStop(0.18, rgba(color, 0.6 * fuerza));
  g.addColorStop(1, rgba(color, 0));
  c.fillStyle = g;
  c.beginPath();
  c.arc(x, y, radio, 0, Math.PI * 2);
  c.fill();
}

/** El estallido del gas al llegar la chispa: se dispersa y se apaga. */
function crearEstallido(cantidad: number) {
  const r = azar(11);
  return Array.from({ length: cantidad }, () => {
    const ang = r() * Math.PI * 2;
    const vel = 380 + Math.pow(r(), 0.6) * 1200;
    return {
      vx: Math.cos(ang) * vel,
      vy: Math.sin(ang) * vel,
      arrastre: 2.2 + r() * 1.6,
      brillo: 0.35 + r() * 0.65,
      talla: 0.6 + r() * 1.1,
    };
  });
}
const GLIFOS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/<>#+";

/** Un texto a medio descifrar: las letras se fijan de izquierda a derecha. */
function descifrar(texto: string, p: number): string {
  const fijas = Math.floor(clamp(p) * texto.length);
  let s = texto.slice(0, fijas);
  for (let i = fijas; i < texto.length; i++) {
    const c = texto[i]!;
    s += c === " " || c === "." ? c : GLIFOS[Math.floor(Math.random() * GLIFOS.length)];
  }
  return s;
}

const ESTADO_LOG: Record<PiezaArranque["estado"], { texto: string; clase: string }> = {
  en_linea: { texto: "EN LÍNEA", clase: "" },
  cargando: { texto: "CARGANDO", clase: "is-cargando" },
  en_espera: { texto: "EN ESPERA", clase: "is-espera" },
  sin_respuesta: { texto: "SIN RESPUESTA", clase: "is-error" },
};
const LOG_INICIO = 1.7;
const LOG_PASO = 0.42;
const LOG_VERIFICA = 0.35;

/**
 * La ignición del arranque (ver lib/presencia/ignicion.ts). Pinta en dos
 * lienzos a pantalla completa —el polvo, con estela, y la luz, que se limpia en
 * cada cuadro— y escribe el log de arranque con las piezas reales que publica
 * el Núcleo. Todo lo anima su propio bucle: React no se repinta por cuadro.
 *
 * Con la Nebulosa no hay figura que armar: aquí va la implosión y la explosión,
 * y el gas lo condensan los lienzos de la Nebulosa leyendo `ignicionGas`.
 *
 * Con `origen` es el despertar del centinela: en vez del latido (o de la
 * implosión) una chispa se encoge en el centinela y salta en arco al núcleo.
 */
export function Ignicion({
  perfil,
  guion,
  inicio,
  caja,
  rojo,
  piezas,
  origen = null,
}: {
  perfil: PerfilIgnicion;
  guion: Guion;
  /** performance.now() del instante 0. */
  inicio: number;
  /** La caja del núcleo en pantalla: ahí se arma la figura. */
  caja: Caja;
  /** El rojo de la puerta de la entidad, o null si no hay bloqueo. */
  rojo: RGB | null;
  piezas: readonly PiezaArranque[];
  /** De dónde sale la chispa del despertar (null en el arranque). */
  origen?: Punto | null;
}) {
  const polvoRef = useRef<HTMLCanvasElement>(null);
  const luzRef = useRef<HTMLCanvasElement>(null);
  const logRef = useRef<HTMLUListElement>(null);
  const piezasRef = useRef(piezas);
  piezasRef.current = piezas;

  useEffect(() => {
    const lienzoPolvo = polvoRef.current;
    const lienzoLuz = luzRef.current;
    const polvo = lienzoPolvo?.getContext("2d");
    const ctx = lienzoLuz?.getContext("2d");
    if (!lienzoPolvo || !lienzoLuz || !polvo || !ctx) return;
    const g = guion;
    const gas = perfil === "nebulosa";
    const figura = gas ? null : FIGURAS[perfil];
    const pos = figura ? posicionesDeOrden(figura) : [];

    let W = 0;
    let H = 0;
    const medir = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      W = window.innerWidth;
      H = window.innerHeight;
      for (const [c, k] of [
        [lienzoPolvo, polvo],
        [lienzoLuz, ctx],
      ] as const) {
        c.width = W * dpr;
        c.height = H * dpr;
        k.setTransform(dpr, 0, 0, dpr, 0, 0);
      }
    };
    medir();
    window.addEventListener("resize", medir);

    // El polvo: menos partículas si el equipo no da (se mide al principio).
    const despertar = Boolean(origen && g.chispa);
    // El despertar es más ligero: el polvo justo para que cada punto se llene.
    let cantidad = despertar && figura ? Math.max(500, figura.n * 4) : 1200;
    let particulas = figura ? crearPolvo(cantidad, figura, g) : [];
    let granos = gas && !despertar ? crearImplosion(Math.round(cantidad * 1.6), g) : [];
    let estallido = gas && despertar ? crearEstallido(900) : [];
    let emaCuadro = 1 / 60;
    let cuadros = 0;

    if (gas) {
      ignicionGas.activa = true;
      ignicionGas.inicio = inicio;
      ignicionGas.guion = g;
      ignicionGas.conRojo = rojo !== null;
    }

    let raf = 0;
    let ultimo = performance.now();
    const cuadro = (ahora: number) => {
      raf = requestAnimationFrame(cuadro);
      const t = (ahora - inicio) / 1000;
      const dt = Math.min(0.1, (ahora - ultimo) / 1000);
      ultimo = ahora;
      if (t > g.fin + 0.3) return;

      // Calidad adaptativa: si el arranque va lento (el equipo está cargando
      // todo a la vez), se reduce el polvo una vez.
      emaCuadro = emaCuadro * 0.9 + dt * 0.1;
      cuadros++;
      if (cuadros === 45 && emaCuadro > 1 / 35 && cantidad > 500) {
        cantidad = 500;
        if (figura) particulas = crearPolvo(cantidad, figura, g);
        if (gas && !despertar) granos = crearImplosion(Math.round(cantidad * 1.6), g);
        if (gas && despertar) estallido = crearEstallido(450);
      }

      // La chispa del despertar ya viene teñida: el blanco es del arranque.
      const color = despertar && t < g.ignicion ? CIAN : colorEn(t, g, rojo);
      const cx = caja.cx;
      const cy = caja.cy;

      polvo.globalCompositeOperation = "source-over";
      polvo.globalCompositeOperation = "destination-out";
      polvo.fillStyle = "rgba(0,0,0,0.22)";
      polvo.fillRect(0, 0, W, H);
      polvo.globalCompositeOperation = "lighter";
      ctx.globalCompositeOperation = "source-over";
      ctx.clearRect(0, 0, W, H);
      ctx.globalCompositeOperation = "lighter";

      // 1) El punto que late (figuras).
      if (!gas && t >= g.latidoInicio && t < g.ignicion + 0.25) {
        const u = t - g.latidoInicio;
        const latido = Math.max(0, Math.sin(u * Math.PI * 2.5)) ** 3;
        const crece = suave(u / (g.ignicion - g.latidoInicio));
        const r = (2 + crece * 4 + latido * 6) * 6;
        const apaga = t > g.ignicion ? 1 - (t - g.ignicion) / 0.25 : 1;
        const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
        grad.addColorStop(0, rgba(BLANCO, 0.95 * apaga));
        grad.addColorStop(0.15, rgba(color, 0.5 * apaga));
        grad.addColorStop(1, rgba(color, 0));
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.fill();
      }

      // 1b) El despertar: el centinela toma aire y queda en una chispa, que
      //     salta en arco hasta el núcleo dejando estela.
      if (despertar && origen && g.chispa) {
        const { comprime, viaje } = g.chispa;
        if (t < comprime + 0.02) {
          const k = clamp(t / comprime);
          chispa(ctx, origen.x, origen.y, 8 + 22 * k, color, 0.3 + 0.7 * k);
        }
        if (t >= comprime && t < viaje + 0.05) {
          const k = avanceChispa(t, g);
          const centro = { x: cx, y: cy };
          const p = puntoArco(k, origen, centro, H);
          chispa(ctx, p.x, p.y, 30 - 8 * k, color, 1);
          const r = azar(Math.floor(t * 240));
          for (let i = 0; i < 6; i++) {
            const q = puntoArco(Math.max(0, k - r() * 0.08), origen, centro, H);
            polvo.fillStyle = rgba(r() < 0.4 ? BLANCO : color, 0.5 + 0.5 * r());
            polvo.fillRect(q.x + (r() - 0.5) * 10, q.y + (r() - 0.5) * 10, 1.4, 1.4);
          }
        }
        const llega = t - g.ignicion;
        if (llega >= -0.02 && llega < 0.18) {
          const k = clamp(llega / 0.18);
          chispa(ctx, cx, cy, 40 + 120 * k, color, 1 - k);
        }
      }

      // 2) Ondas de choque.
      const maxR = despertar ? Math.min(W, H) * 0.55 : Math.hypot(W, H) * 0.6;
      for (const d of g.ondas) {
        const u = (t - g.ignicion - d) / g.ondaDuracion;
        if (u <= 0 || u >= 1) continue;
        ctx.strokeStyle = rgba(color, 0.55 * (1 - u));
        ctx.lineWidth = 1.5 * (1 - u) + 0.4;
        ctx.beginPath();
        ctx.arc(cx, cy, salida(u) * maxR, 0, Math.PI * 2);
        ctx.stroke();
      }

      // 3) Destello de la ignición (la explosión de la Nebulosa ciega más).
      const fl = t - g.ignicion;
      const flMax = g.destelloIgnicion ?? (gas ? 0.85 : 0.5);
      const flDur = despertar ? 0.25 : gas ? 0.5 : 0.35;
      if (fl >= 0 && fl < flDur) {
        ctx.fillStyle = rgba(BLANCO, flMax * (1 - fl / flDur));
        ctx.fillRect(0, 0, W, H);
      }

      if (gas) {
        // 4a) La bola comprimida y los granos de la implosión.
        if (t >= 0.9 && t < g.ignicion + 0.05) {
          const tb = temblor(t, g);
          const rb = radioBola(t, g);
          const carga = suave((t - 0.9) / (g.compresion - 0.9));
          const aguanta = t > g.compresion ? 0.6 + 0.4 * Math.sin((t - g.compresion) * 60) : 1;
          const rg = rb * (3 + 5 * carga);
          const grad = ctx.createRadialGradient(cx + tb.x, cy + tb.y, 0, cx + tb.x, cy + tb.y, rg);
          grad.addColorStop(0, rgba(BLANCO, (0.4 + 0.6 * carga) * aguanta));
          grad.addColorStop(0.2, rgba(color, 0.35 * carga * aguanta));
          grad.addColorStop(1, rgba(color, 0));
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(cx + tb.x, cy + tb.y, rg, 0, Math.PI * 2);
          ctx.fill();
        }
        // 4a') El despertar: el polvo del estallido se dispersa y se apaga.
        const tau = t - g.ignicion;
        if (tau >= 0) {
          for (const pt of estallido) {
            const a = pt.brillo * (1 - suave(tau / 0.55));
            if (a <= 0.003) continue;
            const f = (1 - Math.exp(-pt.arrastre * tau)) / pt.arrastre;
            polvo.fillStyle = rgba(tau < 0.15 ? BLANCO : color, a);
            polvo.fillRect(cx + pt.vx * f, cy + pt.vy * f, pt.talla, pt.talla);
          }
        }
        const diag = Math.hypot(W, H);
        for (const pt of granos) {
          if (t < pt.ts - 0.35) continue;
          const p = posicionGrano(pt, t, g, cx, cy, diag);
          if (p.alfa <= 0.003) continue;
          polvo.fillStyle = rgba(mezcla(color, BLANCO, p.calor), pt.brillo * p.alfa * 0.9);
          polvo.fillRect(p.x, p.y, pt.talla, pt.talla);
        }
      } else if (figura) {
        // 4b) El polvo que converge sobre la figura.
        const nodos = figura.proyectar(t, g, caja);
        if (t >= g.ignicion) {
          for (const pt of particulas) {
            const p = posicionPolvo(pt, t, g, nodos, cx, cy);
            const a = pt.brillo * (p.fase >= 1 ? 0.25 : 0.85) * clamp((t - g.ignicion) / 0.15);
            polvo.fillStyle = rgba(p.fase > 0.85 ? BLANCO : color, a);
            polvo.fillRect(p.x, p.y, pt.talla, pt.talla);
          }
        }
        // 5) Puntos encendidos.
        for (let i = 0; i < figura.n; i++) {
          const tc = nodoCompleto(pos[i]!, figura, g);
          if (t < tc - 0.2) continue;
          const e = clamp((t - tc + 0.2) / 0.3);
          const n = nodos[i]!;
          const pico = Math.max(0, 1 - Math.abs(t - tc) / 0.3);
          if (figura.nodo === "punto") {
            ctx.fillStyle = rgba(pico > 0.2 ? BLANCO : color, (0.25 + 0.7 * n.p) * e + pico * 0.5);
            ctx.beginPath();
            ctx.arc(n.x, n.y, (0.8 + 1.1 * n.p) * e + pico * 1.6, 0, Math.PI * 2);
            ctx.fill();
            continue;
          }
          const r = ((1.6 + 0.9 * n.p) * e + pico * 3) * 5;
          const grad = ctx.createRadialGradient(n.x, n.y, 0, n.x, n.y, r);
          grad.addColorStop(0, rgba(BLANCO, 0.9 * e));
          grad.addColorStop(0.25, rgba(color, 0.45 * e));
          grad.addColorStop(1, rgba(color, 0));
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(n.x, n.y, r, 0, Math.PI * 2);
          ctx.fill();
        }
        // 6) Líneas que se estiran de punto a punto.
        const reparto = g.aristasDur ?? figura.aristasDur;
        const paso = figura.aristas.length ? reparto / figura.aristas.length : 0;
        const tramo = g.aristasDur !== undefined ? 0.2 : 0.35;
        const fino = figura.nodo === "punto";
        figura.aristas.forEach(([i, j], k) => {
          const e = suave((t - g.aristasInicio - k * paso) / tramo);
          if (e <= 0) return;
          const a = nodos[i]!;
          const b = nodos[j]!;
          const prof = (a.p + b.p) / 2;
          ctx.strokeStyle = rgba(color, (fino ? 0.08 + 0.4 * prof : 0.25 + 0.6 * prof) * e);
          ctx.lineWidth = fino ? 0.5 + 0.5 * prof : 0.7 + 0.8 * prof;
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(a.x + (b.x - a.x) * e, a.y + (b.y - a.y) * e);
          ctx.stroke();
        });
      }

      // 7) Destello final.
      const df = t - g.destello;
      if (df >= 0 && df < 0.5) {
        const r = Math.min(W, H) * 0.45;
        const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
        grad.addColorStop(0, rgba(BLANCO, 0.35 * (1 - df / 0.5)));
        grad.addColorStop(1, rgba(color, 0));
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, W, H);
      }

      // La entrega: la figura de la ignición se desvanece mientras el núcleo
      // real aparece en su sitio (lo funde la hoja de estilos).
      const sale = 1 - suave((t - g.entrega) / 0.6);
      lienzoPolvo.style.opacity = String(sale);
      lienzoLuz.style.opacity = String(sale);

      // El log de arranque: cada pieza se verifica una tras otra.
      const log = logRef.current;
      if (log) {
        const lista = piezasRef.current;
        while (log.children.length < lista.length) log.appendChild(document.createElement("li"));
        lista.forEach((pieza, i) => {
          const fila = log.children[i] as HTMLLIElement;
          const ti = LOG_INICIO + i * LOG_PASO;
          if (t < ti) {
            fila.textContent = "";
            return;
          }
          const resuelto = t >= ti + LOG_VERIFICA;
          const est = ESTADO_LOG[pieza.estado] ?? ESTADO_LOG.en_linea;
          const rotulo = tr(pieza.nombre);
          const puntos = ".".repeat(Math.max(2, 24 - rotulo.length));
          const nombre = descifrar(rotulo, (t - ti) / 0.25);
          const estado = resuelto
            ? descifrar(tr(est.texto), (t - ti - LOG_VERIFICA) / 0.25)
            : tr("VERIFICANDO…");
          fila.className = resuelto ? est.clase : "is-verificando";
          fila.innerHTML = "";
          const a = document.createElement("span");
          a.textContent = `▸ ${nombre} `;
          const b = document.createElement("span");
          b.className = "dark-ignicion-guia";
          b.textContent = puntos;
          const c = document.createElement("span");
          c.className = "dark-ignicion-estado";
          c.textContent = estado;
          fila.append(a, b, c);
        });
        log.style.opacity = String(1 - suave((t - g.entrega) / 0.6));
      }
    };
    raf = requestAnimationFrame(cuadro);

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", medir);
      if (gas) ignicionGas.activa = false;
    };
    // El guion corre una sola vez con lo que había al empezar.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div aria-hidden="true" className="dark-ignicion">
      <canvas className="dark-ignicion-lienzo" ref={polvoRef} />
      <canvas className="dark-ignicion-lienzo" ref={luzRef} />
      <ul className="dark-ignicion-log" ref={logRef} />
    </div>
  );
}

/**
 * La transformación entre interfaces (ver `T_TRANSFORMACION`): la figura vieja
 * se desarma en sus puntos, la pieza elegida vuela desde el carrusel hasta el
 * centro como un fantasma, y los puntos viajan, se parten o se funden y se
 * reconectan como la nueva. Con la Nebulosa, el gas se vuelve chispas al
 * salir, y al entrar los puntos se deshacen en polvo y el gas se condensa (lo
 * pintan sus lienzos leyendo `ignicionGas`).
 *
 * El núcleo real está escondido mientras dura: cambia de interfaz en
 * `T_TRANSFORMACION.cambio` y reaparece fundido en la entrega.
 */
export function Transformacion({
  de,
  a,
  inicio,
  caja,
  origen,
}: {
  de: PerfilIgnicion;
  a: PerfilIgnicion;
  /** performance.now() del instante 0. */
  inicio: number;
  caja: Caja;
  /** La pieza elegida en el carrusel (centro y escala); null si se cambió por voz. */
  origen: (Punto & { escala?: number }) | null;
}) {
  const polvoRef = useRef<HTMLCanvasElement>(null);
  const luzRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const lienzoPolvo = polvoRef.current;
    const lienzoLuz = luzRef.current;
    const polvo = lienzoPolvo?.getContext("2d");
    const ctx = lienzoLuz?.getContext("2d");
    if (!lienzoPolvo || !lienzoLuz || !polvo || !ctx) return;
    const T = T_TRANSFORMACION;
    const G = GUION_GIRO;
    const FD = de === "nebulosa" ? null : FIGURAS[de];
    const FA = a === "nebulosa" ? null : FIGURAS[a];
    const colDe = COLOR_PERFIL[de];
    const colA = COLOR_PERFIL[a];
    const { cx, cy } = caja;
    const centro = { x: cx, y: cy };

    let W = 0;
    let H = 0;
    const medir = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      W = window.innerWidth;
      H = window.innerHeight;
      for (const [c, k] of [
        [lienzoPolvo, polvo],
        [lienzoLuz, ctx],
      ] as const) {
        c.width = W * dpr;
        c.height = H * dpr;
        k.setTransform(dpr, 0, 0, dpr, 0, 0);
      }
    };
    medir();
    window.addEventListener("resize", medir);

    const r = azar(31);
    // Los puntos de salida: los de la figura vieja al soltarse, o las chispas
    // en que se recoge el gas. Los de llegada: la figura nueva, o un disco
    // pequeño donde el polvo se deshace antes de que el gas se condense.
    const nNuevos = FA ? FA.n : Math.max(40, FD?.n ?? 40);
    const disco = (n: number, radio: number) =>
      Array.from({ length: n }, () => {
        const ang = r() * Math.PI * 2;
        const rad = Math.pow(r(), 0.7) * radio;
        return { dx: Math.cos(ang) * rad, dy: Math.sin(ang) * rad, p: r() };
      });
    const chispasGas = FD ? [] : disco(nNuevos, caja.lado * 0.4);
    const discoGas = FA ? [] : disco(nNuevos, caja.lado * 0.18);
    const viejos0: PuntoIgnicion[] = FD
      ? FD.proyectar(T.desarma[0], G, caja)
      : chispasGas.map((d) => ({ x: cx + d.dx, y: cy + d.dy, p: d.p }));
    const destinoEn = (t: number): PuntoIgnicion[] =>
      FA ? FA.proyectar(t, G, caja) : discoGas.map((d) => ({ x: cx + d.dx, y: cy + d.dy, p: d.p }));
    const plan = planTransformacion(viejos0, destinoEn(T.viaje + 0.3), centro);
    const deriva = viejos0.map(() => ({
      amp: 5 + r() * 12,
      w: 1.5 + r() * 2,
      f: r() * 6.28,
      g: r() * 6.28,
    }));
    const polvoGas = FA
      ? []
      : Array.from({ length: 700 }, () => {
          const ang = r() * Math.PI * 2;
          const vel = 80 + Math.pow(r(), 0.6) * 420;
          return {
            o: Math.floor(r() * nNuevos),
            vx: Math.cos(ang) * vel,
            vy: Math.sin(ang) * vel,
            k: 2 + r() * 1.5,
            b: 0.4 + r() * 0.6,
          };
        });

    /** Dónde está un punto viejo: girando con su figura, o ya suelto y flotando. */
    const puntoViejo = (i: number, t: number): PuntoIgnicion => {
      if (FD && t < T.desarma[0]) return FD.proyectar(t, G, caja)[i]!;
      const o = viejos0[i]!;
      const d = deriva[i]!;
      const u = Math.max(0, t - T.desarma[0]);
      // Se abre un poco; las chispas del gas, en cambio, se recogen.
      const abre = FD ? 1 + 0.12 * suave(u / 0.6) : 1.35 - 0.35 * suave(u / 0.6);
      return {
        x: cx + (o.x - cx) * abre + d.amp * (Math.sin(d.w * u + d.f) - Math.sin(d.f)),
        y: cy + (o.y - cy) * abre + d.amp * (Math.cos(d.w * u + d.g) - Math.cos(d.g)),
        p: o.p,
      };
    };

    if (!FA) {
      ignicionGas.activa = true;
      ignicionGas.inicio = inicio;
      ignicionGas.guion = GUION_GAS_TRANSFORMACION;
      ignicionGas.conRojo = false;
    }

    // La pieza del carrusel mide lo que medía en el anillo.
    const s0 = Math.min(1, origen?.escala ?? 0.2);
    let raf = 0;
    const cuadro = (ahora: number) => {
      raf = requestAnimationFrame(cuadro);
      const t = (ahora - inicio) / 1000;
      if (t > T.fin + 0.3) return;

      polvo.globalCompositeOperation = "destination-out";
      polvo.fillStyle = "rgba(0,0,0,0.25)";
      polvo.fillRect(0, 0, W, H);
      polvo.globalCompositeOperation = "lighter";
      ctx.globalCompositeOperation = "source-over";
      ctx.clearRect(0, 0, W, H);
      ctx.globalCompositeOperation = "lighter";

      // 1) La pieza elegida: late en el carrusel, vuela al centro y queda de fantasma.
      {
        const desde = origen ?? centro;
        const k = origen ? salida((t - T.vuela[0]) / (T.vuela[1] - T.vuela[0])) : 1;
        const ctrl = { x: desde.x + (cx - desde.x) * 0.2, y: Math.min(desde.y, cy) - H * 0.12 };
        const u = 1 - k;
        const x = u * u * desde.x + 2 * u * k * ctrl.x + k * k * cx;
        const y = u * u * desde.y + 2 * u * k * ctrl.y + k * k * cy;
        const s = s0 + (1 - s0) * k;
        const late = origen ? 1 + 0.8 * Math.sin(Math.PI * clamp(t / T.elige)) : 1;
        const aparece = origen ? 1 : suave((t - T.desarma[0]) / 0.4);
        const fantasma = (t < T.vuela[0] ? 1 : 1 - 0.85 * k) * aparece;
        const vaSe = 1 - suave((t - T.aristasInicio) / 0.25);
        if (!FA) {
          brilloGas(ctx, x, y, caja.lado * 0.3 * s, fantasma * vaSe);
        } else {
          const nodos = FA.proyectar(t, G, { cx: x, cy: y, lado: caja.lado * s });
          const brillo = Math.min(1.6, late);
          pintarFigura(ctx, FA, nodos, colA, fantasma * vaSe * brillo, (1 - k) * aparece * brillo, s);
          if (origen && t < T.vuela[0]) chispa(ctx, x, y, 40, colA, 0.25 * (late - 1));
        }
      }

      // 2) La figura vieja: adelgaza, borra sus líneas una a una y suelta los puntos.
      if (FD) {
        const pts = viejos0.map((_, i) => puntoViejo(i, t));
        const fino = FD.nodo === "punto";
        FD.aristas.forEach(([i, j], k) => {
          const borra = T.desarma[0] + (k / FD.aristas.length) * 0.45;
          const e = (1 - 0.45 * suave(t / T.elige)) * (1 - suave((t - borra) / 0.15));
          if (e <= 0.003) return;
          const p = pts[i]!;
          const q = pts[j]!;
          const prof = (p.p + q.p) / 2;
          ctx.strokeStyle = rgba(colDe, (fino ? 0.08 + 0.4 * prof : 0.25 + 0.6 * prof) * e);
          ctx.lineWidth = fino ? 0.5 + 0.5 * prof : 0.7 + 0.8 * prof;
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(q.x, q.y);
          ctx.stroke();
        });
        // Los puntos que aún no han salido (si se parte, hasta la última copia).
        const brilla = 1 + 0.6 * suave(t / T.elige);
        pts.forEach((p, i) => {
          if (t >= plan.ultimoSale[i]!) return;
          ctx.fillStyle = rgba(fino ? colDe : BLANCO, Math.min(1, (0.25 + 0.7 * p.p) * brilla));
          ctx.beginPath();
          ctx.arc(p.x, p.y, fino ? 0.8 + 1.1 * p.p : 1.4 + 0.9 * p.p, 0, Math.PI * 2);
          ctx.fill();
        });
      }

      // 3) El viaje: cada punto sale hacia su sitio nuevo; se parte o se funde.
      const destinos = destinoEn(t);
      for (const v of plan.viajes) {
        const desde = puntoViejo(v.o, Math.min(t, v.ini));
        if (!FD && t < v.ini) {
          // Las chispas nacen dentro del gas mientras se apaga.
          const nace = suave((t - T.desarma[0] - (v.o / viejos0.length) * 0.3) / 0.3);
          if (nace > 0)
            chispa(ctx, desde.x, desde.y, 6, mezcla(colDe, BLANCO, 0.3), (nace * 0.8) / plan.salen[v.o]!);
          continue;
        }
        if (t < v.ini) continue;
        const hasta = destinos[v.d]!;
        const e = clamp((t - v.ini) / v.dur);
        const k = salida(e);
        const dx = hasta.x - desde.x;
        const dy = hasta.y - desde.y;
        const arco = Math.sin(Math.PI * k) * v.curva;
        const x = desde.x + dx * k - dy * arco;
        const y = desde.y + dy * k + dx * arco;
        const color = mezcla(colDe, colA, k);
        if (e < 1) {
          chispa(ctx, x, y, 7, color, v.brillo * 0.7);
          polvo.fillStyle = rgba(color, 0.6 * v.brillo);
          polvo.fillRect(x - 0.7, y - 0.7, 1.4, 1.4);
          if (v.abre && t - v.ini < 0.15)
            chispa(ctx, desde.x, desde.y, 11, BLANCO, 0.4 * (1 - (t - v.ini) / 0.15));
        } else if (FA) {
          const tl = t - (v.ini + v.dur);
          if (plan.llegan[v.d]! > 1 && v.ini + v.dur === plan.ultimaLlegada[v.d] && tl < 0.15)
            chispa(ctx, x, y, 11, BLANCO, 0.4 * (1 - tl / 0.15));
        } else if (t < T.condensa[0]) {
          chispa(ctx, x, y, 5, color, 0.6);
        }
      }

      // 4) Llegan: los puntos nuevos se encienden y las líneas se estiran.
      if (FA) {
        const fino = FA.nodo === "punto";
        destinos.forEach((n, j) => {
          const tc = plan.ultimaLlegada[j]!;
          if (t < tc - 0.15) return;
          const e = clamp((t - tc + 0.15) / 0.2);
          const pico = Math.max(0, 1 - Math.abs(t - tc) / 0.2);
          if (fino) {
            ctx.fillStyle = rgba(pico > 0.2 ? BLANCO : colA, (0.25 + 0.7 * n.p) * e + pico * 0.5);
            ctx.beginPath();
            ctx.arc(n.x, n.y, (0.8 + 1.1 * n.p) * e + pico * 1.4, 0, Math.PI * 2);
            ctx.fill();
            return;
          }
          const rr = ((1.6 + 0.9 * n.p) * e + pico * 3) * 5;
          const g = ctx.createRadialGradient(n.x, n.y, 0, n.x, n.y, rr);
          g.addColorStop(0, rgba(BLANCO, 0.9 * e));
          g.addColorStop(0.25, rgba(colA, 0.45 * e));
          g.addColorStop(1, rgba(colA, 0));
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(n.x, n.y, rr, 0, Math.PI * 2);
          ctx.fill();
        });
        const paso = FA.aristas.length ? T.aristasDur / FA.aristas.length : 0;
        FA.aristas.forEach(([i, j], k) => {
          const e = suave((t - T.aristasInicio - k * paso) / T.aristaDur);
          if (e <= 0) return;
          const p = destinos[i]!;
          const q = destinos[j]!;
          const prof = (p.p + q.p) / 2;
          ctx.strokeStyle = rgba(colA, (fino ? 0.08 + 0.4 * prof : 0.25 + 0.6 * prof) * e);
          ctx.lineWidth = fino ? 0.5 + 0.5 * prof : 0.7 + 0.8 * prof;
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(p.x + (q.x - p.x) * e, p.y + (q.y - p.y) * e);
          ctx.stroke();
        });
      } else if (t >= T.condensa[0]) {
        // Entrar en la Nebulosa: los puntos se deshacen en polvo.
        const tau = t - T.condensa[0];
        for (const pt of polvoGas) {
          const al = pt.b * (1 - suave(tau / 0.6));
          if (al <= 0.003) continue;
          const o = destinos[pt.o]!;
          const f = (1 - Math.exp(-pt.k * tau)) / pt.k;
          polvo.fillStyle = rgba(tau < 0.12 ? BLANCO : colA, al);
          polvo.fillRect(o.x + pt.vx * f, o.y + pt.vy * f, 1.3, 1.3);
        }
        if (tau < 0.2) chispa(ctx, cx, cy, 60 + 160 * (tau / 0.2), colA, 0.6 * (1 - tau / 0.2));
      }

      // 5) Destello de entrega.
      const df = t - T.destello;
      if (df >= 0 && df < 0.45) {
        const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.min(W, H) * 0.42);
        g.addColorStop(0, rgba(BLANCO, 0.3 * (1 - df / 0.45)));
        g.addColorStop(1, rgba(colA, 0));
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, W, H);
      }

      // La entrega: la figura del lienzo se funde mientras aparece el núcleo real.
      const sale = 1 - suave((t - T.destello) / 0.5);
      lienzoPolvo.style.opacity = String(sale);
      lienzoLuz.style.opacity = String(sale);
    };
    raf = requestAnimationFrame(cuadro);

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", medir);
      if (!FA) ignicionGas.activa = false;
    };
    // Corre una sola vez con lo que había al empezar.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div aria-hidden="true" className="dark-ignicion">
      <canvas className="dark-ignicion-lienzo" ref={polvoRef} />
      <canvas className="dark-ignicion-lienzo" ref={luzRef} />
    </div>
  );
}
