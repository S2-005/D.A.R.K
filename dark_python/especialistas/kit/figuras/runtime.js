/*
 * Gestor de figuras en vivo del kit del coder.
 *
 * Una figura es un script clásico `<base><id>.js` que llama
 * `window.DARK_FIGURA(id, version, function crearFigura({ THREE, escena, renderer, camara, M }) {...})`.
 * El gestor monta la figura en un grupo de la escena y, mientras el coder la edita, sondea
 * `<base>estado.js` (que llama `window.DARK_FIGURAS_ESTADO({ versiones, terminado })`) para recoger cada
 * versión nueva y sustituir la anterior con una transición corta, sin recargar la página. Todo se hace con
 * etiquetas <script> porque desde file:// no hay fetch ni import().
 *
 * Es una pieza independiente del motor: cualquier página con THREE, renderer, cámara y materiales (M) la usa.
 * Se empaqueta con quien la importa (ver la cabecera de inmersivo/motor.js).
 */

const INTERVALO_SONDEO_MS = 4000;
const DURACION_TRANSICION = 0.6;   // segundos
const ESCALA_ENTRADA = 0.85;

export function crearGestorFiguras({ THREE, renderer, camara, M, base = "kit/figuras/" }) {
  const huecos = new Map();      // id -> hueco (ver montar)
  const vistas = new Map();      // id -> mayor versión recibida (buena o mala)
  const pedidas = new Map();     // id -> versión pedida con un <script> aún sin ejecutar
  let sondeo = null;
  let ultimoEstado = null;

  // Libera la GPU de una figura retirada: geometrías, materiales y texturas.
  function liberar(raiz) {
    raiz.traverse((nodo) => {
      if (nodo.geometry) nodo.geometry.dispose();
      const materiales = Array.isArray(nodo.material) ? nodo.material : nodo.material ? [nodo.material] : [];
      for (const m of materiales) {
        for (const valor of Object.values(m)) if (valor && valor.isTexture) valor.dispose();
        if (m.uniforms) for (const u of Object.values(m.uniforms)) if (u && u.value && u.value.isTexture) u.value.dispose();
        m.dispose();
      }
    });
  }

  function insertarScript(url, alTerminar) {
    const s = document.createElement("script");
    s.src = url;
    const quitar = () => { s.remove(); if (alTerminar) alTerminar(); };
    s.onload = quitar;
    s.onerror = quitar;
    document.head.appendChild(s);
  }

  function pedirFigura(id) {
    insertarScript(`${base}${id}.js?v=${Date.now()}`);
  }

  // Crea la versión dentro de un subgrupo propio. Si algo lanza, la figura actual no se toca.
  function construir(hueco, version, crearFigura) {
    const sub = new THREE.Group();
    sub.scale.setScalar(ESCALA_ENTRADA);
    hueco.grupo.add(sub);
    try {
      const objeto = crearFigura({ THREE, escena: sub, renderer, camara, M });
      if (!objeto || typeof objeto.actualizar !== "function") throw new Error("la figura no devuelve actualizar()");
      objeto.actualizar(hueco.t, 0);   // un fallo de la primera pasada se atrapa antes de sustituir nada
      return { version, sub, objeto, roto: false };
    } catch (e) {
      hueco.grupo.remove(sub);
      liberar(sub);
      console.warn(`[figuras] ${hueco.id} v${version}: no se pudo crear, sigo con la anterior`, e);
      return null;
    }
  }

  function recibir(id, version, crearFigura) {
    const hueco = huecos.get(id);
    if (!hueco) { console.warn(`[figuras] llegó «${id}» sin estación que la muestre`); return; }
    if (pedidas.get(id) === version) pedidas.delete(id);
    vistas.set(id, Math.max(vistas.get(id) || 0, version));
    if (hueco.actual && version <= hueco.actual.version) return;
    const nueva = construir(hueco, version, crearFigura);
    if (!nueva) return;
    if (hueco.saliente) { hueco.grupo.remove(hueco.saliente.sub); liberar(hueco.saliente.sub); }
    hueco.saliente = hueco.actual;   // null en la primera
    hueco.actual = nueva;
    hueco.inicio = null;             // la transición arranca en el siguiente cuadro
    if (!hueco.saliente) nueva.sub.scale.setScalar(1);
  }

  // Si la versión nueva falla al animarse, se vuelve a la anterior (mientras aún no se ha liberado).
  function fallo(hueco, e) {
    const roto = hueco.actual;
    roto.roto = true;
    console.warn(`[figuras] ${hueco.id} v${roto.version}: falló al animarse`, e);
    if (hueco.saliente) {
      hueco.grupo.remove(roto.sub);
      liberar(roto.sub);
      hueco.actual = hueco.saliente;
      hueco.actual.sub.scale.setScalar(1);
      hueco.actual.sub.visible = true;
      hueco.saliente = null;
    } else {
      roto.sub.visible = false;
    }
  }

  function avanzar(hueco, t, dt) {
    hueco.t = t;
    const { actual, saliente } = hueco;
    if (!actual || actual.roto) return;
    try { actual.objeto.actualizar(t, dt); } catch (e) { fallo(hueco, e); return; }
    if (!saliente) return;
    if (hueco.inicio === null) hueco.inicio = t;
    const k = Math.min(1, (t - hueco.inicio) / DURACION_TRANSICION);
    const suave = k * k * (3 - 2 * k);
    actual.sub.scale.setScalar(ESCALA_ENTRADA + (1 - ESCALA_ENTRADA) * suave);
    saliente.sub.scale.setScalar(1 + 0.08 * suave);
    saliente.sub.visible = k < 0.5;   // la vieja se retira a mitad de la transición
    if (!saliente.roto) { try { saliente.objeto.actualizar(t, dt); } catch (_) { saliente.roto = true; } }
    if (k >= 1) {
      hueco.grupo.remove(saliente.sub);
      liberar(saliente.sub);
      hueco.saliente = null;
    }
  }

  window.DARK_FIGURA = (id, version, crearFigura) => recibir(id, version, crearFigura);

  function terminado() {
    if (!ultimoEstado || !ultimoEstado.terminado) return false;
    return Object.entries(ultimoEstado.versiones || {}).every(([id, v]) => (vistas.get(id) || 0) >= v);
  }

  window.DARK_FIGURAS_ESTADO = (estado) => {
    ultimoEstado = estado || {};
    for (const [id, version] of Object.entries(ultimoEstado.versiones || {})) {
      if (!huecos.has(id)) continue;
      const tengo = Math.max(vistas.get(id) || 0, pedidas.get(id) || 0);
      if (version > tengo) {
        pedidas.set(id, version);
        insertarScript(`${base}${id}.js?v=${version}-${Date.now()}`, () => {
          // Si el archivo no existía o no llamó a DARK_FIGURA, no se insiste con esa versión.
          if (pedidas.get(id) === version) { pedidas.delete(id); vistas.set(id, Math.max(vistas.get(id) || 0, version)); }
        });
      }
    }
    if (terminado() && sondeo !== null) { clearInterval(sondeo); sondeo = null; }
  };

  function sondear() {
    insertarScript(`${base}estado.js?v=${Date.now()}`);
  }

  function iniciarSondeo() {
    if (sondeo !== null || terminado()) return;
    sondear();
    sondeo = setInterval(sondear, INTERVALO_SONDEO_MS);
  }

  return {
    // Monta la figura `id` dentro de `grupo`. Devuelve su manejador: { actualizar(t, dt) }.
    montar(id, grupo) {
      const hueco = { id, grupo, actual: null, saliente: null, inicio: null, t: 0 };
      huecos.set(id, hueco);
      pedirFigura(id);
      iniciarSondeo();
      return { actualizar: (t, dt) => avanzar(hueco, t, dt) };
    },
    // Actualiza todas las figuras montadas (para páginas que no llevan el manejador de cada una).
    actualizar(t, dt) {
      for (const hueco of huecos.values()) avanzar(hueco, t, dt);
    },
  };
}
