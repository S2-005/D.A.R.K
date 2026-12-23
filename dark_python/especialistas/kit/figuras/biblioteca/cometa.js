// BASE: cometa cerca del sol: núcleo de roca y hielo iluminado por delante, chorros de gas, coma verdosa y dos colas
// que se abren hacia atrás: la de iones, azul, recta y en filamentos; la de polvo, dorada, ancha y curvada.
// Capas (cada una es una función):
//   crearNucleo  -> roca irregular con cráteres en relieve y vetas de hielo que brillan.
//   crearComa    -> nube de gas alrededor, con el arco de choque del lado del sol.
//   crearCola    -> lámina que siempre se muestra de cara, con filamentos que fluyen; sirve para las dos colas.
//   crearPolvo   -> granos sueltos que viajan por las colas.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 31;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const gauss = () => (azar() + azar() + azar() - 1.5) * 0.8;
  // Las colas salen hacia -x; el sol queda hacia +x, algo arriba y del lado de la cámara.
  const COLAS = {
    iones: { largo: 8.2, curva: [0, 0.25, 0], ancho0: 0.34, ancho1: 1.15, color: [0.16, 0.42, 1.0], claro: [0.6, 0.9, 1.0], hilos: 5.5, fuerza: 1.9, vel: 0.5 },
    polvo: { largo: 7.4, curva: [0, -2.3, 0.4], ancho0: 0.42, ancho1: 2.1, color: [0.85, 0.46, 0.16], claro: [1.0, 0.86, 0.6], hilos: 2.6, fuerza: 1.5, vel: 0.2 },
  };

  function crearNucleo() {
    const material = new THREE.ShaderMaterial({
      vertexShader: `${M.ruidoGLSL}
        varying vec3 vP; varying mat3 vGiro; varying vec3 vVista;
        void main() {
          vec3 p = normalize(position); vGiro = mat3(modelMatrix);
          float r = 1.0 + 0.24 * snoise(p * 1.3 + 2.0) + 0.1 * snoise(p * 3.1);
          vP = p * r; vec4 w = modelMatrix * vec4(vP * vec3(0.72, 0.5, 0.54), 1.0);
          vVista = cameraPosition - w.xyz; gl_Position = projectionMatrix * viewMatrix * w;
        }`,
      fragmentShader: `${M.ruidoGLSL}
        varying vec3 vP; varying mat3 vGiro; varying vec3 vVista;
        float altura(vec3 p) {
          float h = 0.4 * snoise(p * 2.2) + 0.2 * snoise(p * 5.0) + 0.07 * snoise(p * 12.0);
          float c = snoise(p * 2.6 + 9.0), d = snoise(p * 5.5 + 4.0);
          return h - 0.55 * smoothstep(0.35, 0.62, c) + 0.16 * smoothstep(0.2, 0.35, c) * smoothstep(0.5, 0.35, c) - 0.25 * smoothstep(0.45, 0.65, d);
        }
        void main() {
          // Relieve: la pendiente de la altura inclina la normal de la roca.
          vec3 p = normalize(vP), r = vP; float h = altura(r), e = 0.02;
          vec3 g = vec3(altura(r + vec3(e, 0, 0)), altura(r + vec3(0, e, 0)), altura(r + vec3(0, 0, e))) - h;
          vec3 n = normalize(vGiro * normalize(p - 0.13 * (g - p * dot(g, p)) / e));
          float sol = max(dot(n, normalize(vec3(0.72, 0.45, 0.55))), 0.0);
          float hielo = smoothstep(0.45, 0.85, snoise(vP * 1.7 + 5.0) + 0.4 * snoise(vP * 5.0));
          vec3 color = mix(vec3(0.24, 0.2, 0.17) + 0.14 * h, vec3(0.7, 0.88, 1.0), hielo * 0.85);
          float brillo = pow(max(dot(reflect(-normalize(vVista), n), normalize(vec3(0.72, 0.45, 0.55))), 0.0), 20.0) * hielo;
          float borde = pow(1.0 - max(dot(n, normalize(vVista)), 0.0), 2.5);
          gl_FragColor = vec4(color * (sol * 2.3 + vec3(0.06, 0.12, 0.17)) + brillo * 1.2 + vec3(0.12, 0.4, 0.5) * borde * 0.4, 1.0);
        }`,
    });
    return new THREE.Mesh(new THREE.IcosahedronGeometry(1, 40), material);
  }

  function crearComa() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec2 vXY; varying vec2 vSol;
        void main() {
          vXY = position.xy; float k = length(modelMatrix[1].xyz);
          vSol = (modelViewMatrix * vec4(1.0, 0.0, 0.0, 0.0)).xy / k;
          gl_Position = projectionMatrix * (modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0) + vec4(position.xy, 0.9, 0.0) * k);
        }`,
      fragmentShader: `${M.ruidoGLSL}
        uniform float uT; varying vec2 vXY; varying vec2 vSol;
        void main() {
          float a = dot(vXY, vSol), r = length(vXY - vSol * min(a, 0.0) * 0.55);          // se estira hacia la cola
          float gas = 0.8 + 0.4 * fbm(vec3(vXY * 1.3 + vSol * uT * 0.25, uT * 0.1));
          float ang = atan(vXY.y, vXY.x);
          float chorros = pow(max(snoise(vec3(cos(ang), sin(ang), uT * 0.06) * 1.7), 0.0), 2.0) * exp(-r * 1.5) * smoothstep(0.35, 0.7, r) * smoothstep(-0.3, 0.8, a);
          float choque = exp(-pow((r - 1.18) * 5.0, 2.0)) * smoothstep(0.1, 1.1, a) * 0.05;
          vec3 c = vec3(0.5, 0.95, 0.85) * exp(-r * r * 1.7) * 0.42 * gas + vec3(0.14, 0.42, 0.5) * exp(-r * 1.35) * 0.4 * gas
                 + vec3(0.7, 0.95, 1.0) * (chorros * 0.45 + choque);
          c *= 0.35 + 0.65 * smoothstep(0.2, 0.75, r);                                     // deja ver la roca
          gl_FragColor = vec4(c * (1.0 - smoothstep(1.9, 3.0, length(vXY))), 1.0);
        }`,
      transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
    });
    const malla = new THREE.Mesh(new THREE.PlaneGeometry(6, 6), material);
    malla.renderOrder = 3;
    return malla;
  }

  function crearCola(k, orden) {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uLargo: { value: k.largo }, uCurva: { value: new THREE.Vector3(...k.curva) }, uAncho: { value: new THREE.Vector2(k.ancho0, k.ancho1) },
        uColor: { value: new THREE.Vector3(...k.color) }, uClaro: { value: new THREE.Vector3(...k.claro) }, uHilos: { value: k.hilos }, uFuerza: { value: k.fuerza }, uVel: { value: k.vel } },
      vertexShader: `uniform float uLargo; uniform vec3 uCurva; uniform vec2 uAncho; varying vec2 vUW;
        void main() {
          float u = position.x + 0.5, w = position.y * 2.0; vUW = vec2(u, w);
          vec4 c = modelViewMatrix * vec4(vec3(0.35 - uLargo * u, 0.0, 0.0) + uCurva * u * u, 1.0);
          vec3 tangente = (modelViewMatrix * vec4(vec3(-uLargo, 0.0, 0.0) + uCurva * 2.0 * u, 0.0)).xyz;
          vec3 lado = normalize(cross(tangente, c.xyz));                                   // la lámina gira hacia la cámara
          c.xyz += lado * w * mix(uAncho.x, uAncho.y, pow(u, 0.8)) * length(modelMatrix[1].xyz) * 1.5;
          gl_Position = projectionMatrix * c;
        }`,
      fragmentShader: `${M.ruidoGLSL}
        uniform float uT; uniform vec3 uColor; uniform vec3 uClaro; uniform float uHilos; uniform float uFuerza; uniform float uVel; varying vec2 vUW;
        void main() {
          float u = vUW.x, w = vUW.y, s = u * 3.0 - uT * uVel;
          float q = w + 0.1 * snoise(vec3(u * 2.2 - uT * uVel * 0.6, w * 1.2, 3.0)) * u;       // los filamentos ondulan
          float hilo = 0.5 + 0.5 * snoise(vec3(q * uHilos, s * 0.35, uHilos)) ;
          hilo = 0.35 + 0.9 * hilo * hilo + 0.5 * pow(0.5 + 0.5 * snoise(vec3(q * uHilos * 3.1, s * 0.5, 8.0)), 3.0);
          float nudos = 0.75 + 0.5 * fbm(vec3(q * 1.5, s, 1.0));
          float perfil = exp(-w * w * 5.0) * (1.0 - smoothstep(0.75, 1.0, abs(w)));
          float largo = pow(1.0 - u, 1.6) * smoothstep(0.0, 0.05, u);
          float l = perfil * largo * hilo * nudos * uFuerza;
          gl_FragColor = vec4(mix(uColor, uClaro, clamp(l * 1.1 - 0.1, 0.0, 1.0)) * l, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    });
    const malla = new THREE.Mesh(new THREE.PlaneGeometry(1, 1, 80, 1), material);
    malla.frustumCulled = false;
    malla.renderOrder = orden;
    return malla;
  }

  function crearPolvo() {
    const N = 700, datos = [];
    for (let i = 0; i < N; i++) {
      const k = i % 3 ? COLAS.polvo : COLAS.iones;
      datos.push({ k, fase: azar(), vel: (0.6 + 0.8 * azar()) * (i % 3 ? 0.035 : 0.07), a: gauss(), b: gauss(), brillo: 0.2 + 1.1 * azar() ** 4 });
    }
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3), tamano: 0.045 });
    const p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    puntos.renderOrder = 2;
    function mover(t) {
      datos.forEach((d, i) => {
        const u = (d.fase + t * d.vel) % 1, w = (d.k.ancho0 + (d.k.ancho1 - d.k.ancho0) * u) * 0.8;
        p.setXYZ(i, 0.3 - d.k.largo * u, d.k.curva[1] * u * u + d.a * w, d.k.curva[2] * u * u + d.b * w);
        const l = d.brillo * Math.min(1, u * 12) * (1 - u) ** 1.2;
        c.setXYZ(i, d.k.claro[0] * l, d.k.claro[1] * l, d.k.claro[2] * l);
      });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const nucleo = crearNucleo(), coma = crearComa(), polvo = crearPolvo();
  const colas = [crearCola(COLAS.polvo, 0), crearCola(COLAS.iones, 1)];
  const cometa = new THREE.Group();
  cometa.add(...colas, nucleo, polvo.puntos, coma);
  cometa.position.set(2.5, 0.75, 0);
  cometa.rotation.z = 0.2;
  const grupo = new THREE.Group();
  grupo.add(cometa);
  escena.add(grupo);

  return {
    actualizar(t) {
      nucleo.rotation.set(t * 0.12, t * 0.2, 0);
      for (const m of [coma, ...colas]) m.material.uniforms.uT.value = t;
      polvo.mover(t);
      grupo.rotation.y = Math.sin(t * 0.2) * 0.25;
      grupo.position.y = Math.sin(t * 0.5) * 0.08;
    },
  };
}
