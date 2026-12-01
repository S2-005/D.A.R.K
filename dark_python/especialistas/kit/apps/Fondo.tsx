import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { CSS3DObject, CSS3DRenderer } from "three/examples/jsm/renderers/CSS3DRenderer.js";
import type { Objeto3D, PaletaVisual } from "./datos";
import "./Fondo.css";

const AVANCE_SELECCION = 3.8;
/** Ancho en píxeles del panel grabado en la tapa de la CPU (F4). */
export const ANCHO_TAPA_PX = 420;
/** Lado de la tapa de la CPU en unidades de escena y altura de su cara. */
const LADO_TAPA = 2.55;
const CARA_TAPA_Z = 0.42;

type ObjetoEscena = {
  definicion: Objeto3D;
  grupo: THREE.Group;
  base: THREE.Vector3;
  destino: THREE.Vector3;
  boton: HTMLButtonElement | null;
  marcador: HTMLElement | null;
  fase: number;
};

export default function Fondo({ paleta, objetos, seleccion, onSeleccionar, grabado = null, tapa = null, onListo }: {
  paleta: PaletaVisual;
  objetos: Objeto3D[];
  seleccion: string | null;
  onSeleccionar: (id: string) => void;
  /** Objeto en cuya tapa está grabado el panel de acceso: la cámara vuela hasta él. */
  grabado?: string | null;
  /** Elemento DOM del panel grabado (lo rellena el Cascaron con un portal). */
  tapa?: HTMLElement | null;
  onListo?: (listo: boolean) => void;
}) {
  const lienzoRef = useRef<HTMLCanvasElement>(null);
  const capaRef = useRef<HTMLDivElement>(null);
  const grabadoRef = useRef(grabado);
  const animarRef = useRef<() => void>(() => undefined);
  const controlesRef = useRef<HTMLDivElement>(null);
  const estadoRef = useRef<HTMLDivElement>(null);
  const seleccionRef = useRef(seleccion);
  const [sinGpu, setSinGpu] = useState(false);
  const [motivoPausa, setMotivoPausa] = useState("");

  useEffect(() => {
    seleccionRef.current = seleccion;
  }, [seleccion]);

  useEffect(() => {
    grabadoRef.current = grabado;
    animarRef.current();
  }, [grabado]);

  useEffect(() => {
    const lienzo = lienzoRef.current;
    if (!lienzo) return;
    setSinGpu(false);

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true });
    } catch {
      setSinGpu(true);
      onListo?.(false);
      return;
    }
    onListo?.(true);
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setClearColor(paleta.fondo, 1);

    const escena = new THREE.Scene();
    const camara = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, 0.1, 40);
    camara.position.z = 9;
    escena.add(new THREE.AmbientLight(0xffffff, 1.4));
    const luz = new THREE.DirectionalLight(0xffffff, 2.2);
    luz.position.set(3, 5, 8);
    escena.add(luz);
    const contraluz = new THREE.DirectionalLight(new THREE.Color(paleta.acento), 1.3);
    contraluz.position.set(-5, -2, 4);
    escena.add(contraluz);

    const geometrias: THREE.BufferGeometry[] = [];
    const materiales: THREE.Material[] = [];
    const geometria = <T extends THREE.BufferGeometry>(valor: T): T => {
      geometrias.push(valor);
      return valor;
    };
    const material = (parametros: THREE.MeshStandardMaterialParameters) => {
      const valor = new THREE.MeshStandardMaterial(parametros);
      materiales.push(valor);
      return valor;
    };
    const oscuro = material({ color: paleta.linea, metalness: 0.55, roughness: 0.48 });
    const metal = material({ color: paleta.texto, metalness: 0.82, roughness: 0.26 });
    const acento = material({
      color: paleta.acento, emissive: paleta.acento, emissiveIntensity: 0.24,
      metalness: 0.45, roughness: 0.32,
    });
    const circuito = material({
      color: paleta.acento, emissive: paleta.acento, emissiveIntensity: 0.5,
      metalness: 0.2, roughness: 0.45,
    });
    const caja = (grupo: THREE.Group, ancho: number, alto: number, fondo: number,
      revestimiento: THREE.Material, x: number, y: number, z: number) => {
      const malla = new THREE.Mesh(geometria(new THREE.BoxGeometry(ancho, alto, fondo)), revestimiento);
      malla.position.set(x, y, z);
      grupo.add(malla);
      return malla;
    };
    const construirCpu = () => {
      const grupo = new THREE.Group();
      caja(grupo, 2.9, 2.9, 0.16, oscuro, 0, 0, 0);
      caja(grupo, 2.55, 2.55, 0.05, metal, 0, 0, 0.11);
      caja(grupo, 1.35, 1.35, 0.22, acento, 0, 0, 0.2);
      caja(grupo, 1.08, 1.08, 0.06, oscuro, 0, 0, 0.34);
      caja(grupo, 0.62, 0.62, 0.03, circuito, 0, 0, 0.38);
      for (let indice = 0; indice < 9; indice++) {
        const posicion = -1.08 + indice * 0.27;
        caja(grupo, 0.1, 0.24, 0.08, acento, posicion, 1.37, 0.06);
        caja(grupo, 0.1, 0.24, 0.08, acento, posicion, -1.37, 0.06);
        caja(grupo, 0.24, 0.1, 0.08, acento, 1.37, posicion, 0.06);
        caja(grupo, 0.24, 0.1, 0.08, acento, -1.37, posicion, 0.06);
      }
      for (const signo of [-1, 1]) {
        caja(grupo, 0.72, 0.025, 0.025, circuito, signo * 0.93, 0.52, 0.15);
        caja(grupo, 0.72, 0.025, 0.025, circuito, signo * 0.93, -0.52, 0.15);
        caja(grupo, 0.025, 0.72, 0.025, circuito, signo * 0.93, 0, 0.15);
      }
      return grupo;
    };
    const construirGpu = () => {
      const grupo = new THREE.Group();
      caja(grupo, 3.7, 0.72, 1.05, oscuro, 0, 0, 0);
      caja(grupo, 3.45, 0.12, 0.12, acento, 0, 0.39, 0.36);
      caja(grupo, 0.18, 0.92, 1.2, metal, -1.88, 0, 0);
      for (const x of [-0.92, 0.92]) {
        const aro = new THREE.Mesh(geometria(new THREE.TorusGeometry(0.37, 0.045, 8, 32)), acento);
        aro.position.set(x, 0, 0.56);
        grupo.add(aro);
        for (let indice = 0; indice < 7; indice++) {
          const angulo = indice * Math.PI * 2 / 7;
          const aspa = caja(grupo, 0.12, 0.3, 0.04, metal,
            x + Math.sin(angulo) * 0.17, Math.cos(angulo) * 0.17, 0.57);
          aspa.rotation.z = -angulo;
        }
        const eje = new THREE.Mesh(geometria(new THREE.CylinderGeometry(0.09, 0.09, 0.06, 20)), acento);
        eje.rotation.x = Math.PI / 2;
        eje.position.set(x, 0, 0.6);
        grupo.add(eje);
      }
      return grupo;
    };
    const construirRam = () => {
      const grupo = new THREE.Group();
      for (const y of [-0.48, 0.48]) {
        caja(grupo, 2.9, 0.78, 0.12, oscuro, 0, y, 0);
        caja(grupo, 2.65, 0.06, 0.14, acento, 0, y + 0.32, 0);
        for (let indice = 0; indice < 8; indice++) {
          const x = -1.12 + indice * 0.32;
          caja(grupo, 0.23, 0.42, 0.08, metal, x, y, 0.1);
          caja(grupo, 0.16, 0.09, 0.03, circuito, x, y - 0.29, 0.08);
        }
      }
      return grupo;
    };

    // F4: el panel de acceso es DOM real sobre la tapa de la CPU (CSS3D encima del lienzo).
    const capa = capaRef.current;
    const css = capa && tapa ? new CSS3DRenderer() : null;
    const tapaObjeto = css && tapa ? new CSS3DObject(tapa) : null;
    // Al enfocar un campo de la tapa, el navegador desplaza este contenedor (overflow:
    // hidden) para «mostrarlo» y la capa entera se descuadra respecto a la CPU: se fija.
    const sinDesplazar = () => {
      if (!css) return;
      css.domElement.scrollLeft = 0;
      css.domElement.scrollTop = 0;
    };
    if (css && capa) {
      css.setSize(innerWidth, innerHeight);
      capa.appendChild(css.domElement);
      css.domElement.addEventListener("scroll", sinDesplazar);
    }
    if (tapaObjeto) {
      tapaObjeto.position.set(0, 0, CARA_TAPA_Z);
      tapaObjeto.scale.setScalar(LADO_TAPA / ANCHO_TAPA_PX);
      tapaObjeto.visible = false;
    }
    const miraCamara = new THREE.Vector3(0, 0, 0);
    const destinoCamara = new THREE.Vector3(0, 0, 9);
    const destinoMira = new THREE.Vector3();

    const objetosEscena: ObjetoEscena[] = objetos.map((definicion, indice) => {
      const grupo = definicion.tipo === "cpu" ? construirCpu()
        : definicion.tipo === "gpu" ? construirGpu() : construirRam();
      const base = new THREE.Vector3(...definicion.posicion);
      grupo.position.copy(base);
      grupo.scale.setScalar(definicion.escala);
      grupo.rotation.set(0.08, 0.16, definicion.tipo === "ram" ? -0.08 : 0.04);
      grupo.traverse((nodo: THREE.Object3D) => { nodo.userData.objetoId = definicion.id; });
      escena.add(grupo);
      const boton = [...(controlesRef.current?.querySelectorAll<HTMLButtonElement>("[data-objeto3d]") ?? [])]
        .find((nodo) => nodo.dataset.objeto3d === definicion.id) ?? null;
      const marcador = [...(estadoRef.current?.querySelectorAll<HTMLElement>("[data-objeto3d]") ?? [])]
        .find((nodo) => nodo.dataset.objeto3d === definicion.id) ?? null;
      if (boton) boton.dataset.posicionZ = base.z.toFixed(3);
      if (marcador) {
        marcador.dataset.posicionZ = base.z.toFixed(3);
        marcador.dataset.renderizado = "true";
      }
      return { definicion, grupo, base, destino: base.clone(), boton, marcador, fase: indice * 1.7 };
    });

    const cantidad = 420;
    const posiciones = new Float32Array(cantidad * 3);
    for (let indice = 0; indice < cantidad; indice++) {
      const radio = 6 + Math.random() * 9;
      const angulo = Math.random() * Math.PI * 2;
      const vertical = Math.acos(2 * Math.random() - 1);
      posiciones[indice * 3] = radio * Math.sin(vertical) * Math.cos(angulo);
      posiciones[indice * 3 + 1] = radio * Math.sin(vertical) * Math.sin(angulo) * 0.5;
      posiciones[indice * 3 + 2] = radio * Math.cos(vertical) - 6;
    }
    const geometriaPuntos = geometria(new THREE.BufferGeometry());
    geometriaPuntos.setAttribute("position", new THREE.BufferAttribute(posiciones, 3));
    const materialPuntos = new THREE.PointsMaterial({
      color: paleta.acento, size: 0.05, transparent: true, opacity: 0.4,
      depthWrite: false, blending: THREE.AdditiveBlending,
    });
    materiales.push(materialPuntos);
    const puntos = new THREE.Points(geometriaPuntos, materialPuntos);
    escena.add(puntos);
    renderer.setSize(innerWidth, innerHeight);

    const raycaster = new THREE.Raycaster();
    const puntero = new THREE.Vector2();
    const gruposSeleccionables = objetosEscena
      .filter((objeto) => objeto.definicion.seleccionable).map((objeto) => objeto.grupo);
    const mediaReducido = matchMedia("(prefers-reduced-motion: reduce)");
    let marco = 0;
    const debeEstarQuieto = () => document.hidden || mediaReducido.matches;
    const actualizarObjetos = (tiempo: number, inmediato: boolean) => {
      for (const objeto of objetosEscena) {
        const grabadoAqui = grabadoRef.current === objeto.definicion.id && objeto.definicion.tipo === "cpu";
        const elegido = seleccionRef.current === objeto.definicion.id || grabadoAqui;
        const factor = inmediato || mediaReducido.matches ? 1 : 0.09;
        const flotacion = mediaReducido.matches || grabadoAqui ? 0
          : Math.sin(tiempo * 0.0008 + objeto.fase) * 0.14;
        objeto.destino.set(objeto.base.x, objeto.base.y + flotacion,
          objeto.base.z + (elegido ? AVANCE_SELECCION : 0));
        objeto.grupo.position.lerp(objeto.destino, factor);
        const rotacion = mediaReducido.matches || inmediato ? 0
          : Math.sin(tiempo * 0.00045 + objeto.fase) * 0.08;
        // Grabado: la tapa mira de frente a la cámara para que el panel quede alineado.
        const giroDeseado = grabadoAqui ? 0 : (elegido ? -0.16 : 0.16) + rotacion;
        objeto.grupo.rotation.y += (giroDeseado - objeto.grupo.rotation.y) * factor;
        const inclinacion = grabadoAqui ? 0 : 0.08;
        objeto.grupo.rotation.x += (inclinacion - objeto.grupo.rotation.x) * factor;
        const torsion = grabadoAqui ? 0 : objeto.definicion.tipo === "ram" ? -0.08 : 0.04;
        objeto.grupo.rotation.z += (torsion - objeto.grupo.rotation.z) * factor;
        if (grabadoAqui && tapaObjeto && tapaObjeto.parent !== objeto.grupo) objeto.grupo.add(tapaObjeto);
        const escala = objeto.definicion.escala * (elegido ? 1.07 : 1);
        objeto.grupo.scale.lerp(new THREE.Vector3(escala, escala, escala), factor);
        if (objeto.boton) {
          objeto.boton.dataset.posicionZ = objeto.grupo.position.z.toFixed(3);
          objeto.boton.dataset.seleccionado = String(elegido);
        }
        if (objeto.marcador) {
          objeto.marcador.dataset.posicionZ = objeto.grupo.position.z.toFixed(3);
          objeto.marcador.dataset.seleccionado = String(elegido);
        }
      }
    };
    const moverCamara = (inmediato: boolean) => {
      const objeto = objetosEscena.find((candidato) => candidato.definicion.id === grabadoRef.current
        && candidato.definicion.tipo === "cpu");
      if (tapaObjeto) tapaObjeto.visible = Boolean(objeto);
      if (objeto) {
        // La tapa llena el 85 % del lado menor de la ventana.
        objeto.grupo.updateMatrixWorld();
        objeto.grupo.localToWorld(destinoMira.set(0, 0, CARA_TAPA_Z));
        const lado = LADO_TAPA * objeto.grupo.scale.x;
        const tangente = Math.tan(THREE.MathUtils.degToRad(camara.fov / 2));
        const distancia = lado / (0.85 * 2 * tangente * Math.min(1, camara.aspect));
        destinoCamara.copy(destinoMira).add(new THREE.Vector3(0, 0, distancia));
      } else {
        destinoMira.set(0, 0, 0);
        destinoCamara.set(0, 0, 9);
      }
      const factor = inmediato || mediaReducido.matches ? 1 : 0.08;
      camara.position.lerp(destinoCamara, factor);
      miraCamara.lerp(destinoMira, factor);
      camara.lookAt(miraCamara);
    };
    const cuadro = (tiempo: number, inmediato = false) => {
      actualizarObjetos(tiempo, inmediato);
      moverCamara(inmediato);
      puntos.rotation.y = tiempo * 0.00002;
      puntos.position.y = Math.sin(tiempo * 0.00015) * 0.3;
      renderer.render(escena, camara);
      css?.render(escena, camara);
    };
    const bucle = (tiempo: number) => {
      cuadro(tiempo);
      if (debeEstarQuieto()) {
        setMotivoPausa(mediaReducido.matches ? "movimiento reducido" : "pestaña en segundo plano");
        return;
      }
      setMotivoPausa("");
      marco = requestAnimationFrame(bucle);
    };
    const asegurarAnimando = () => {
      if (debeEstarQuieto()) {
        cuadro(performance.now(), true);
        return;
      }
      cancelAnimationFrame(marco);
      marco = requestAnimationFrame(bucle);
    };
    animarRef.current = asegurarAnimando;
    const asentar = () => cuadro(performance.now(), true);
    const ajustar = () => {
      renderer.setSize(innerWidth, innerHeight);
      css?.setSize(innerWidth, innerHeight);
      camara.aspect = innerWidth / innerHeight;
      camara.updateProjectionMatrix();
      cuadro(performance.now(), debeEstarQuieto());
    };
    const alPulsar = (evento: PointerEvent) => {
      if (!(evento.target instanceof Element)) return;
      if (evento.target.closest("a, button, input, textarea, select, form, label, [data-accion], [data-panel3d]")) return;
      const rectangulo = lienzo.getBoundingClientRect();
      puntero.set((evento.clientX - rectangulo.left) / rectangulo.width * 2 - 1,
        -(evento.clientY - rectangulo.top) / rectangulo.height * 2 + 1);
      raycaster.setFromCamera(puntero, camara);
      const impacto = raycaster.intersectObjects(gruposSeleccionables, true)[0];
      const id = impacto?.object.userData.objetoId;
      if (typeof id === "string") onSeleccionar(id);
    };

    asegurarAnimando();
    window.addEventListener("resize", ajustar);
    window.addEventListener("pointerup", alPulsar);
    window.addEventListener("dark:asentar-3d", asentar);
    document.addEventListener("visibilitychange", asegurarAnimando);
    mediaReducido.addEventListener?.("change", asegurarAnimando);

    return () => {
      cancelAnimationFrame(marco);
      window.removeEventListener("resize", ajustar);
      window.removeEventListener("pointerup", alPulsar);
      window.removeEventListener("dark:asentar-3d", asentar);
      document.removeEventListener("visibilitychange", asegurarAnimando);
      mediaReducido.removeEventListener?.("change", asegurarAnimando);
      geometrias.forEach((valor) => valor.dispose());
      materiales.forEach((valor) => valor.dispose());
      renderer.dispose();
      animarRef.current = () => undefined;
      tapaObjeto?.removeFromParent();
      css?.domElement.removeEventListener("scroll", sinDesplazar);
      css?.domElement.remove();
    };
  }, [paleta.fondo, paleta.acento, paleta.linea, paleta.texto, objetos, onSeleccionar, tapa, onListo]);

  const seleccionables = objetos.filter((objeto) => objeto.seleccionable);
  if (sinGpu) return <>
    <div className="fondo fondo-sin-gpu" aria-hidden="true" />
    {objetos.length > 0 && <p className="aviso-3d" role="status">
      Vista 3D no disponible; los controles de la aplicación siguen activos.
    </p>}
  </>;
  return (
    <>
      <div className="fondo" data-escena3d={objetos.length ? "activa" : "decorativa"} aria-hidden="true">
        <canvas ref={lienzoRef} />
        <div className="capa-tapa" ref={capaRef} />
        <div className={`aviso-calma${motivoPausa ? " activo" : ""}`}>
          {motivoPausa && `fondo en pausa · ${motivoPausa}`}
        </div>
      </div>
      <div className="escena3d-estado" ref={estadoRef} aria-hidden="true">
        {objetos.map((objeto) => <span key={objeto.id} data-objeto3d={objeto.id}
          data-tipo={objeto.tipo} data-seleccionable={objeto.seleccionable} />)}
      </div>
      {seleccionables.length > 0 && <div className="controles-3d" ref={controlesRef} role="group" aria-label="Componentes 3D">
        <span className="controles-3d-titulo">Componentes</span>
        {seleccionables.map((objeto) => <button type="button" key={objeto.id}
          data-seleccionar-objeto={objeto.id} data-objeto3d={objeto.id}
          aria-pressed={seleccion === objeto.id} onClick={() => onSeleccionar(objeto.id)}>
          {objeto.tipo.toUpperCase()}
        </button>)}
      </div>}
    </>
  );
}
