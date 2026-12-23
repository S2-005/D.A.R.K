// BASE: nebulosa de emisión con volumen real (raymarching), filamentos, vetas de polvo y estrellas jóvenes dentro.
// Capas (cada una es una función; para otra nebulosa cambia ESTRELLAS, la paleta o la función densidad):
//   ESTRELLAS      -> datos de las estrellas jóvenes (posición, color, brillo). Iluminan el gas que las rodea.
//   crearVolumen   -> una caja con un shader que recorre cada rayo y acumula gas: densidad, color y polvo.
//   crearPolvoEstelar -> estrellas pequeñas de fondo repartidas dentro del volumen (partículas).
// El gas no está encerrado en una esfera: la forma sale de una envolvente irregular + ruido (función densidad).
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const MEDIA_CAJA = new THREE.Vector3(5.4, 3.4, 5.4);   // la caja solo acota el cálculo (y no gira: así su tamaño es fijo); el gas se desvanece antes

  // Estrellas jóvenes: brillan y tiñen de su color el gas cercano. Máximo 4 (el shader recorre 4).
  const ESTRELLAS = [
    { pos: [0.1, 0.05, 0.0],  color: [0.65, 0.8, 1.0], brillo: 1.0 },
    { pos: [-1.5, 0.55, 0.8], color: [0.8, 0.85, 1.0], brillo: 0.55 },
    { pos: [1.3, -0.45, 1.0], color: [1.0, 0.85, 0.7], brillo: 0.45 },
    { pos: [0.7, 0.8, -1.5],  color: [0.7, 0.8, 1.0],  brillo: 0.6 },
  ];

  // ---- Shader del volumen ----------------------------------------------------------------------------
  const VERTEX = `
    varying vec3 vObjeto;
    void main() { vObjeto = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }
  `;
  const FRAGMENT = `
    ${M.ruidoGLSL}
    uniform float uT;
    uniform float uGiro;               // giro de la nebulosa sobre su eje vertical (rad)
    uniform vec3 uCamObjeto;
    uniform vec3 uEstrellaPos[4];
    uniform vec3 uEstrellaColor[4];
    varying vec3 vObjeto;
    const vec3 MEDIA = vec3(${MEDIA_CAJA.x.toFixed(2)}, ${MEDIA_CAJA.y.toFixed(2)}, ${MEDIA_CAJA.z.toFixed(2)});

    // Ruido fractal barato (3 octavas) para no pagar 5 por cada paso del rayo.
    float fbm3(vec3 p) {
      float a = 0.5, s = 0.0;
      for (int i = 0; i < 3; i++) { s += a * snoise(p); p = p * 2.03 + vec3(11.0); a *= 0.5; }
      return s;
    }
    vec3 rotY(vec3 p, float a) { return vec3(cos(a) * p.x + sin(a) * p.z, p.y, -sin(a) * p.x + cos(a) * p.z); }
    float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

    // Cuánto gas hay en p (0 = vacío). Tres ingredientes:
    //  1) envolvente: elipsoide aplanado con borde deformado por ruido y una cavidad vaciada por las estrellas;
    //  2) filamentos: ruido «de cresta» sobre coordenadas deformadas (hilos y láminas finas);
    //  3) nube difusa de fondo.
    float densidad(vec3 p) {
      vec3 q = p + vec3(uT * 0.02, 0.0, 0.0);
      float borde = fbm3(q * 0.35 + 5.0);
      vec3 curvo = p + vec3(0.0, 0.6 * sin(p.x * 0.55 + 0.5), 0.0);      // eje principal doblado
      float envolvente = smoothstep(1.0 + 0.45 * borde, 0.15, length(curvo / vec3(5.0, 2.1, 3.3)));
      // Cavidad: las estrellas jóvenes han barrido el gas a su alrededor; quedan paredes iluminadas.
      envolvente *= smoothstep(0.6 + 0.5 * borde, 2.0 + 0.8 * borde, length((p - vec3(0.2, 0.0, 0.2)) * vec3(1.0, 1.6, 1.0)));
      if (envolvente < 0.004) return 0.0;
      vec3 w = q * 0.7 + 1.6 * vec3(fbm3(q * 0.5), fbm3(q * 0.5 + 7.0), fbm3(q * 0.5 + 13.0));
      float cresta = 1.0 - abs(snoise(w));
      float hilos = pow(cresta, 5.0);
      float hilosFinos = pow(1.0 - abs(snoise(w * 2.3 + 4.0)), 6.0);
      float difuso = 0.5 + fbm3(q * 0.9);
      float gas = 1.0 * hilos + 0.5 * hilosFinos * hilos + 0.08 * difuso * difuso;
      return envolvente * gas;
    }

    // Color del gas: rojo-magenta (hidrógeno), verde azulado (oxígeno) y violeta, repartidos por zonas.
    vec3 colorGas(vec3 p) {
      vec3 hidrogeno = vec3(1.0, 0.1, 0.22);
      vec3 oxigeno = vec3(0.02, 0.7, 0.8);
      vec3 violeta = vec3(0.5, 0.16, 0.9);
      vec3 c = mix(hidrogeno, violeta, smoothstep(-0.3, 0.4, snoise(p * 0.45 + 2.0)));
      return mix(c, oxigeno, smoothstep(0.05, 0.55, snoise(p * 0.32 + vec3(8.0, 1.0, 3.0))));
    }

    void main() {
      vec3 ro = uCamObjeto;
      vec3 rd = normalize(vObjeto - ro);
      // Entrada y salida del rayo en la caja (método de las losas).
      vec3 t1 = (-MEDIA - ro) / rd, t2 = (MEDIA - ro) / rd;
      vec3 tmin = min(t1, t2), tmax = max(t1, t2);
      float tIni = max(max(tmin.x, tmin.y), max(tmin.z, 0.0));
      float tFin = min(min(tmax.x, tmax.y), tmax.z);
      if (tFin <= tIni) discard;

      const int PASOS = 72;
      float ds = (tFin - tIni) / float(PASOS);
      float t = tIni + ds * hash(gl_FragCoord.xy);      // desplazamiento aleatorio: evita bandas
      vec3 luz = vec3(0.0);
      float transmitancia = 1.0;
      for (int i = 0; i < PASOS; i++) {
        vec3 p = rotY(ro + rd * t, uGiro);     // el gas gira; la caja y la cámara no
        float d = densidad(p);
        // Luz de las estrellas jóvenes: ilumina el gas cercano y brilla ella misma (núcleo + halo).
        vec3 deEstrellas = vec3(0.0);
        for (int k = 0; k < 4; k++) {
          vec3 v = p - uEstrellaPos[k];
          deEstrellas += uEstrellaColor[k] / (1.0 + 2.5 * dot(v, v));
        }
        if (d > 0.002) {
          // Emisión propia (rojos/verdes) + reflexión azulada de las estrellas, más fuerte donde hay más gas.
          vec3 emision = colorGas(p) * (0.4 + 2.2 * d) + 1.1 * deEstrellas * vec3(0.7, 0.85, 1.0);
          luz += transmitancia * emision * pow(d, 1.3) * ds * 2.4;
          // El polvo absorbe: vetas oscuras donde hay láminas densas.
          float polvo = d * (1.4 + 3.5 * smoothstep(0.55, 0.9, 1.0 - abs(snoise(p * 1.1 + 20.0))));
          transmitancia *= exp(-polvo * ds);
        }
        // Las estrellas se pintan como destello cuando el rayo pasa por su profundidad: el gas de delante las tapa.
        for (int k = 0; k < 4; k++) {
          vec3 sMundo = rotY(uEstrellaPos[k], -uGiro);
          float tS = dot(sMundo - ro, rd);
          if (tS >= t && tS < t + ds) {
            vec3 v = sMundo - (ro + rd * tS);
            float d2 = dot(v, v);
            luz += transmitancia * uEstrellaColor[k] * (4.5 * exp(-d2 * 450.0) + 0.7 / (1.0 + d2 * 30.0) * exp(-d2 * 2.0));
          }
        }
        if (transmitancia < 0.03) break;
        t += ds;
      }
      // Premultiplicado: el color ya lleva el brillo; alfa = lo que tapa del fondo.
      gl_FragColor = vec4(luz, 1.0 - transmitancia);
    }
  `;

  function crearVolumen() {
    const material = new THREE.ShaderMaterial({
      uniforms: {
        uT: { value: 0 },
        uGiro: { value: 0 },
        uCamObjeto: { value: new THREE.Vector3() },
        uEstrellaPos: { value: ESTRELLAS.map((e) => new THREE.Vector3(...e.pos)) },
        uEstrellaColor: { value: ESTRELLAS.map((e) => new THREE.Vector3(...e.color).multiplyScalar(e.brillo)) },
      },
      vertexShader: VERTEX,
      fragmentShader: FRAGMENT,
      transparent: true, depthWrite: false,
      blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    const caja = new THREE.Mesh(new THREE.BoxGeometry(MEDIA_CAJA.x * 2, MEDIA_CAJA.y * 2, MEDIA_CAJA.z * 2), material);
    // El shader necesita la cámara en el espacio de la caja; se calcula justo antes de pintar.
    caja.onBeforeRender = (rend, esc, cam) => {
      material.uniforms.uCamObjeto.value.copy(cam.position).applyMatrix4(caja.matrixWorld.clone().invert());
    };
    return caja;
  }

  function crearPolvoEstelar() {
    let semilla = 99;
    const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
    const n = 260, pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      // Reparto gaussiano aproximado en un disco grueso (suma de uniformes).
      const g = () => (azar() + azar() + azar() - 1.5) * 0.66;
      pos.set([g() * 2.6, g() * 1.4, g() * 2.4], i * 3);
      const b = 0.4 + azar() * 1.2;
      col.set([b * (0.8 + 0.2 * azar()), b * 0.9, b], i * 3);
    }
    return M.particulas({ posiciones: pos, colores: col, tamano: 0.028 });
  }

  const volumen = crearVolumen();
  const polvo = crearPolvoEstelar();
  const grupo = new THREE.Group();
  volumen.renderOrder = 1;
  grupo.add(polvo, volumen);     // el volumen se pinta después y tapa con su polvo lo que tiene detrás
  escena.add(grupo);

  return {
    actualizar(t, dt) {
      volumen.material.uniforms.uT.value = t;
      volumen.material.uniforms.uGiro.value = t * 0.02;
      polvo.rotation.y = -t * 0.02;
    },
  };
}
