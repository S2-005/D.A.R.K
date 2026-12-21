// Escena de una figura del kit: cámara fija, luces, estrellas opcionales y un postproceso moderado
// (bloom bajo + tone mapping) para que la figura no se queme. La pieza coloca y gira el grupo; la figura
// la carga el gestor del kit (kit/figuras/<base>.js, script clásico).
//
// RENDIMIENTO: todas las escenas de la página comparten UN solo WebGLRenderer (un contexto, una compilación
// de shaders). Cada escena se dibuja en la esquina de un lienzo WebGL común (viewport + scissor) y el
// resultado se copia con drawImage al canvas 2D de su tarjeta. Se eligió esta técnica (y no un lienzo fijo
// detrás del contenido con scissor sobre la página) porque las tarjetas tienen fondo propio y recortes
// (clip-path del revelado): el canvas de cada tarjeta se queda donde está y la composición del navegador
// sigue haciendo su trabajo. El postproceso tiene un composer por escena, solo para sus buffers.
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { crearMateriales } from "../../../dark_python/especialistas/kit/figuras/materiales.js";
import { crearGestorFiguras } from "../../../dark_python/especialistas/kit/figuras/runtime.js";

const REGISTRO = [];
// Fracción de la resolución a la que se dibuja cada base (el navegador estira el lienzo): la nebulosa es un
// volumen de 72 pasos por píxel y es con diferencia lo más caro; es gas difuso, a media resolución no se nota.
const ESCALA_BASE = { nebulosa: 0.5 };
const ESCALA_MIN = 0.35;   // hasta aquí puede bajar sola una escena que no llega a 30 fps
const RATIO_MAX = 1.25;   // tope de devicePixelRatio: más píxeles no se notan en una figura con bloom

// Renderer único de la página (se crea con la primera escena y solo crece cuando una escena lo pide).
let COMPARTIDO = null;
function rendererCompartido() {
  if (!COMPARTIDO) {
    const lienzo = document.createElement("canvas");
    const renderer = new THREE.WebGLRenderer({ canvas: lienzo, antialias: false, alpha: true });
    renderer.setClearColor(0x000000, 0);
    renderer.setPixelRatio(1);   // las escenas trabajan ya en píxeles de dispositivo
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    COMPARTIDO = renderer;
  }
  return COMPARTIDO;
}

export function crearEscenaFigura({ canvas, base, exposicion = 0.6, fuerzaBloom = 0.25, umbralBloom = 1.2,
                                    colorEstrellas = null, ruta = "kit/figuras/", escalaRender = null }) {
  const renderer = rendererCompartido();
  const destino = canvas.getContext("2d");
  // Lo único que el kit pide del renderer es la altura del lienzo (tamaño de los puntos): la de ESTA escena.
  const vista = { domElement: { height: 1 } };

  const escena = new THREE.Scene();
  const camara = new THREE.PerspectiveCamera(50, 1, 0.1, 300);
  camara.position.set(0, 2, 9);
  camara.lookAt(0, 0, 0);
  escena.add(new THREE.AmbientLight(0xffffff, 0.6));
  const sol = new THREE.DirectionalLight(0xffffff, 1.5);
  sol.position.set(5, 8, 6);
  escena.add(sol);

  if (colorEstrellas) {   // estrellas tenues y fijas, repartidas en una esfera lejana (determinista)
    let s = 4242;
    const azar = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
    const n = 900, pos = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const u = azar() * 2 - 1, a = azar() * Math.PI * 2, r = Math.sqrt(1 - u * u), d = 90;
      pos.set([d * r * Math.cos(a), d * u, d * r * Math.sin(a)], i * 3);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    const puntos = new THREE.Points(g, new THREE.PointsMaterial({
      size: 1.3, sizeAttenuation: false, color: colorEstrellas, transparent: true, opacity: 0.45, fog: false }));
    puntos.frustumCulled = false;
    escena.add(puntos);
  }

  const grupo = new THREE.Group();
  escena.add(grupo);
  const M = crearMateriales({ THREE, camara, renderer: vista, lentes: [] });
  const gestor = crearGestorFiguras({ THREE, renderer: vista, camara, M, base: ruta });
  // El gestor del kit cuelga de window.DARK_FIGURA / DARK_FIGURAS_ESTADO, que son únicos: con varias escenas
  // en la página cada gestor pisaría al anterior. Aquí se registran todos y se reparte cada llamada.
  REGISTRO.push({ base, figura: window.DARK_FIGURA, estado: window.DARK_FIGURAS_ESTADO });
  window.DARK_FIGURA = (id, version, crear) => REGISTRO.forEach((r) => { if (r.base === id) r.figura(id, version, crear); });
  window.DARK_FIGURAS_ESTADO = (estado) => REGISTRO.forEach((r) => r.estado(estado));
  const manejador = gestor.montar(base, grupo);

  const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType }));
  composer.addPass(new RenderPass(escena, camara));
  const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), fuerzaBloom, 0.5, umbralBloom);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());
  // Lienzo transparente: algunas capas de la figura (aditivas, con alfa 1 y color negro) dejarían manchas
  // opacas. La opacidad final sale del brillo (rgb ya es premultiplicado): lo oscuro deja ver la página.
  composer.addPass(new ShaderPass({
    uniforms: { tDiffuse: { value: null } },
    vertexShader: "varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: "uniform sampler2D tDiffuse; varying vec2 vUv; void main(){ vec4 c=texture2D(tDiffuse,vUv); gl_FragColor=vec4(c.rgb, clamp(max(c.r,max(c.g,c.b)),0.0,1.0)); }",
  }));

  let ancho = 0, alto = 0, dpr = 0, pw = 1, ph = 1;
  let reduccion = escalaRender || ESCALA_BASE[base] || 1;
  let ultimo = 0, lentos = 0;
  return {
    grupo, camara,
    // Ajusta la escena a w×h píxeles CSS (solo si cambió).
    tamano(w, h, ratio) {
      ratio = Math.min(ratio, RATIO_MAX);
      if (w === ancho && h === alto && ratio === dpr) return;
      ancho = w; alto = h; dpr = ratio;
      pw = Math.max(1, Math.round(w * ratio * reduccion)); ph = Math.max(1, Math.round(h * ratio * reduccion));
      if (canvas.width !== pw || canvas.height !== ph) { canvas.width = pw; canvas.height = ph; }
      composer.setSize(pw, ph);                      // el composer trabaja en píxeles de dispositivo
      bloom.setSize(pw * 0.5, ph * 0.5);             // bloom a media resolución (es un halo difuso: no la necesita)
      vista.domElement.height = ph;
      camara.aspect = w / h;
      camara.updateProjectionMatrix();
      M.reescalar();
    },
    // «Escala» de la figura vista desde la cámara (zoom de la cámara). No se escala el grupo: los billboards
    // de las figuras (corona, disco) dejan de coincidir con su cuerpo si el grupo cambia de escala.
    escalar(k) { camara.zoom = k; camara.updateProjectionMatrix(); },
    // Desplaza la imagen (px CSS) sin mover la figura del origen: así sus «billboards» siguen alineados.
    desplazar(dx, dy) {
      if (!ancho) return;
      if (dx === 0 && dy === 0) camara.clearViewOffset();
      else camara.setViewOffset(ancho, alto, -dx, -dy, ancho, alto);
      camara.updateProjectionMatrix();
    },
    avanzar(t, dt) { manejador.actualizar(t, dt); },
    // Dibuja en la esquina del renderer común y copia el resultado al canvas de la escena.
    dibujar() {
      // Resolución adaptativa (solo en modo normal; en captura el reloj no es el real): si la escena va por
      // debajo de ~30 fps de forma sostenida baja su resolución un escalón. Solo baja, nunca vuelve a subir.
      if (window.DARK && DARK.vida.modo === "normal") {
        const ahora = performance.now(), d = ahora - ultimo;
        ultimo = ahora;
        if (d < 250) {   // un intervalo largo es una pausa (fuera de pantalla), no lentitud
          lentos = d > 36 ? lentos + 1 : Math.max(0, lentos - 2);
          if (lentos >= 20 && reduccion > ESCALA_MIN) {
            reduccion = Math.max(ESCALA_MIN, reduccion * 0.75); lentos = 0;
            const w = ancho, h = alto, r = dpr; ancho = 0; this.tamano(w, h, r);
          }
        }
      }
      const lienzo = renderer.domElement;
      if (lienzo.width < pw || lienzo.height < ph) renderer.setSize(Math.max(lienzo.width, pw), Math.max(lienzo.height, ph), false);
      renderer.toneMappingExposure = exposicion;
      renderer.setViewport(0, 0, pw, ph);
      renderer.setScissor(0, 0, pw, ph);
      renderer.setScissorTest(true);
      composer.render();
      destino.clearRect(0, 0, pw, ph);
      destino.drawImage(lienzo, 0, lienzo.height - ph, pw, ph, 0, 0, pw, ph);   // el origen de GL es abajo a la izquierda
    },
    liberar() { composer.dispose(); },
  };
}
