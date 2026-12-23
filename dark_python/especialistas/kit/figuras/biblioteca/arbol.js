// BASE: árbol de la vida (Yggdrasil) a contraluz dentro de una nebulosa. El tronco es un haz grueso de fibras trenzadas
// con forma de reloj de arena, verde y con el corazón dorado: es la fuente de luz. Las mismas fibras siguen por las
// raíces y las ramas, que al alejarse del tronco se vuelven siluetas oscuras y nudosas. La copa es una cúpula ancha de
// nubes azules y cian con vetas rosas, abierta por el centro: por ese hueco se ven las ramas contra la luz.
// Capas (cada una es una función):
//   esqueletoRaices/esqueletoRamas -> líneas centrales y grosor de cada raíz y rama (no se dibujan solas).
//   crearMadera     -> corteza de raíces y ramas, corazón del tronco y fibras trenzadas, en una sola malla opaca.
//   crearNebulosa   -> plano que mira a la cámara, detrás de todo: resplandor verde, bruma azul y nubes oscuras.
//   crearNubes      -> jirones de nube (copa, flores rosas y nubes oscuras del pie), ordenados de atrás hacia delante.
//   crearChispas    -> puntos de luz rosas y blancos en la piel de la copa.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const Y_BASE = -2.0;      // donde el tronco se abre en raíces
  const Y_CINTURA = -0.95;  // lo más estrecho y lo más luminoso
  const Y_TOPE = 0.1;       // donde se abre en ramas
  const COPA = { y: 0.9, radio: 3.65, alto: 2.5 };   // cúpula: media elipse apoyada en y

  let semilla = 11;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const entre = (a, b) => a + (b - a) * azar();
  const polar = (r, ang, y) => new THREE.Vector3(r * Math.cos(ang), y, r * Math.sin(ang));

  // ---- Esqueleto -----------------------------------------------------------------------------------------
  // Radio del reloj de arena a la altura y.
  function radioTronco(y) {
    const d = (y - Y_CINTURA) / (y < Y_CINTURA ? Y_CINTURA - Y_BASE : Y_TOPE - Y_CINTURA);
    return 0.33 + 0.42 * Math.abs(d) ** 2.2;
  }

  // Curva nudosa entre dos puntos. `arco` la levanta por el medio; `nudo` es cuánto se tuerce.
  function curvaNudosa(desde, hasta, arco, nudo, pasos = 7, inicio = []) {
    const pts = [...inicio];   // `inicio`: puntos previos, para que raíces y ramas nazcan dentro del tronco
    for (let i = 0; i <= pasos; i++) {
      const u = i / pasos, suelto = Math.sin(u * Math.PI);
      const q = desde.clone().lerp(hasta, u);
      q.y += arco * suelto;
      q.add(new THREE.Vector3(azar() - 0.5, (azar() - 0.5) * 0.8, azar() - 0.5).multiplyScalar(nudo * suelto));
      pts.push(q);
    }
    return new THREE.CatmullRomCurve3(pts);
  }

  // Cada trazo: {curva, r0, r1, a}. r0/r1 = grosor al empezar y al acabar; a = ángulo con que sale del tronco.
  // Principales primero; luego sus hijas, que nacen a mitad de camino.
  function esqueletoRaices() {
    const principales = [], hijas = [];
    const N = 11;
    for (let k = 0; k < N; k++) {
      const a = (k / N) * Math.PI * 2 + entre(-0.15, 0.15);
      const largo = entre(1.9, 3.1);
      const curva = curvaNudosa(polar(0.72, a, Y_BASE - 0.02),
        polar(largo, a + entre(-0.35, 0.35), entre(-2.95, -2.35)), entre(0.05, 0.45), 0.6, 7,
        [polar(0.1, a, Y_CINTURA - entre(0, 0.3)), polar(0.34, a, Y_CINTURA - 0.68)]);
      principales.push({ curva, r0: entre(0.16, 0.21), r1: 0.018, a });
      for (let h = 0; h < 3; h++) {
        const desde = curva.getPointAt(entre(0.45, 0.8));
        const hasta = desde.clone().add(polar(entre(0.6, 1.2), a + entre(-1.3, 1.3), entre(-0.5, 0.3)));
        hijas.push({ curva: curvaNudosa(desde, hasta, entre(-0.1, 0.35), 0.4, 5), r0: entre(0.05, 0.08), r1: 0.01, a });
      }
    }
    return { principales, hijas };
  }

  function esqueletoRamas() {
    const principales = [], hijas = [];
    const N = 10;
    for (let k = 0; k < N; k++) {
      const a = (k / N) * Math.PI * 2 + entre(-0.2, 0.2);
      const elev = k % 3 === 0 ? entre(1.0, 1.35) : entre(0.15, 0.75);   // unas suben, otras se tienden
      const enCupula = (e, ang, f) => polar(COPA.radio * f * Math.cos(e), ang, COPA.y + COPA.alto * f * Math.sin(e));
      const curva = curvaNudosa(polar(0.55, a, Y_TOPE + 0.02), enCupula(elev, a, 0.72), 0.12, 0.5, 7,
        [polar(0.1, a, Y_CINTURA + entre(0.1, 0.4)), polar(0.32, a, Y_TOPE - 0.35)]);
      principales.push({ curva, r0: entre(0.14, 0.19), r1: 0.03, a });
      for (let h = 0; h < 4; h++) {
        const desde = curva.getPointAt(entre(0.5, 0.95));
        const rama = curvaNudosa(desde, enCupula(elev + entre(-0.45, 0.45), a + entre(-0.6, 0.6), entre(0.85, 1.0)), 0.1, 0.4, 5);
        hijas.push({ curva: rama, r0: entre(0.035, 0.06), r1: 0.008, a });
        const brote = rama.getPointAt(entre(0.3, 0.6));
        hijas.push({ curva: curvaNudosa(brote, brote.clone().add(polar(entre(0.3, 0.8), a + entre(-1.5, 1.5), entre(0.1, 0.6))), 0, 0.25, 4),
          r0: 0.025, r1: 0.006, a });
      }
    }
    return { principales, hijas };
  }

  // ---- Madera: todos los tubos en una sola malla ---------------------------------------------------------
  const distanciaAngulo = (x, y) => Math.abs(Math.atan2(Math.sin(x - y), Math.cos(x - y)));
  const masCercana = (trazos, a) => trazos.reduce((m, t) => (distanciaAngulo(t.a, a) < distanciaAngulo(m.a, a) ? t : m));

  // Una fibra: punta de raíz -> enroscada en la raíz -> tronco en diagonal -> enroscada en la rama.
  function caminoFibra(a0, giro, hundida, raices, ramas) {
    const pts = [];
    const enroscar = (trazo, u, fase) => {
      const r = trazo.r0 + (trazo.r1 - trazo.r0) * u, tangente = trazo.curva.getTangentAt(u);
      const n1 = new THREE.Vector3(-tangente.z, 0, tangente.x).normalize(), n2 = tangente.cross(n1);
      return trazo.curva.getPointAt(u).addScaledVector(n1, Math.cos(fase) * r).addScaledVector(n2, Math.sin(fase) * r);
    };
    const aAbajo = a0 + giro * (Y_BASE - Y_CINTURA), aArriba = a0 + giro * (Y_TOPE - Y_CINTURA);
    const raiz = masCercana(raices, aAbajo), rama = masCercana(ramas, aArriba);
    const fase = azar() * 6.28, desdeTronco = 0.36, finRaiz = entre(0.55, 0.97), finRama = entre(0.6, 0.97);
    for (let i = 12; i >= 1; i--) pts.push(enroscar(raiz, desdeTronco + (finRaiz - desdeTronco) * i / 12, fase + i * 0.35));
    for (let i = 0; i <= 10; i++) {
      const y = Y_BASE + 0.2 + (Y_TOPE - Y_BASE - 0.3) * (i / 10);
      pts.push(polar(radioTronco(y) - hundida, a0 + giro * (y - Y_CINTURA), y));
    }
    for (let i = 1; i <= 12; i++) pts.push(enroscar(rama, desdeTronco + (finRama - desdeTronco) * i / 12, fase + i * 0.35));
    return new THREE.CatmullRomCurve3(pts);
  }

  function crearMadera(raices, ramas) {
    const pos = [], nor = [], dat = [], ind = [];
    // `luz`: cuánto recoge del corazón (0 corteza, 1 brasa). `fase`: desfase del pulso de una fibra (0 = no es fibra).
    function agregar(geometria, luz, fase) {
      const base = pos.length / 3, p = geometria.attributes.position, uv = geometria.attributes.uv;
      pos.push(...p.array); nor.push(...geometria.attributes.normal.array);
      for (let i = 0; i < p.count; i++) dat.push(luz, uv.getX(i), fase);
      for (const i of geometria.index.array) ind.push(base + i);
      geometria.dispose();
    }
    function tubo(curva, r0, r1, luz, fase, tramos, lados) {
      const g = new THREE.TubeGeometry(curva, tramos, 1, lados, false);
      const p = g.attributes.position, n = g.attributes.normal;
      for (let i = 0; i < p.count; i++) {
        const u = g.attributes.uv.getX(i), r = r0 + (r1 - r0) * u;   // normal unitaria: basta con encoger por ella
        p.setXYZ(i, p.getX(i) + n.getX(i) * (r - 1), p.getY(i) + n.getY(i) * (r - 1), p.getZ(i) + n.getZ(i) * (r - 1));
      }
      agregar(g, luz, fase);
    }
    for (const t of [...raices.principales, ...ramas.principales]) tubo(t.curva, t.r0, t.r1, 0.35, 0, 56, 9);
    for (const t of [...raices.hijas, ...ramas.hijas]) tubo(t.curva, t.r0, t.r1, 0, 0, 18, 6);
    // Corazón: sólido de revolución por dentro de las fibras; se ve entre ellas.
    const perfil = [new THREE.Vector2(0.001, Y_BASE + 0.05)];
    for (let i = 0; i <= 24; i++) {
      const y = Y_BASE + 0.3 + (Y_TOPE - Y_BASE - 0.35) * (i / 24);
      perfil.push(new THREE.Vector2(radioTronco(y) * 0.9, y));
    }
    agregar(new THREE.LatheGeometry(perfil, 40), 1, 0);
    // Fibras: casi todas giran a un lado; una de cada cuatro las cruza y forma la trenza.
    const N = 96;
    for (let k = 0; k < N; k++) {
      const giro = (k % 4 ? 1 : -1) * entre(0.75, 1.15);
      const curva = caminoFibra((k / N) * 6.2832, giro, entre(-0.02, 0.05), raices.principales, ramas.principales);
      const grosor = entre(0.014, 0.034);
      tubo(curva, grosor, grosor * 0.6, entre(0.25, 0.9), entre(0.5, 6.7), 150, 5);
    }

    const geometria = new THREE.BufferGeometry();
    geometria.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    geometria.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3));
    geometria.setAttribute("aDato", new THREE.Float32BufferAttribute(dat, 3));
    geometria.setIndex(ind);
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `
        attribute vec3 aDato; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec3 vD;
        void main() {
          vP = position; vD = aDato; vN = normalMatrix * normal;
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          vV = -mv.xyz; gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        ${M.ruidoGLSL}
        uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec3 vD;
        void main() {
          float frente = abs(dot(normalize(vN), normalize(vV)));
          float r = length(vP.xz), alto = (vP.y - ${Y_CINTURA.toFixed(2)});
          // Calor: 1 en la cintura; cae al subir, al bajar y al separarse del eje.
          float calor = exp(-alto * alto / (alto > 0.0 ? 1.8 : 1.2)) * exp(-max(0.0, r - 0.4) * 2.0);
          float ang = atan(vP.z, vP.x);
          float veta = 0.5 + 0.5 * snoise(vec3(cos(ang - alto) * 5.0, sin(ang - alto) * 5.0, vP.y * 0.8 - uT * 0.12));
          float pulso = 0.8 + 0.2 * sin(vD.y * 40.0 - uT * 1.6 + vD.z);
          // Corteza a contraluz: casi negra, con el borde teñido por la niebla.
          float cerca = exp(-length(vec3(vP.xz * 0.5, alto * 0.62)));
          float borde = pow(1.0 - frente, 2.5) * (vD.z > 0.0 ? 0.15 : 1.0);   // en las fibras, tan finas, el borde parpadearía
          vec3 corteza = vec3(0.004, 0.022, 0.026) + vec3(0.02, 0.2, 0.17) * borde * (0.2 + 1.6 * cerca);
          vec3 verde = mix(vec3(0.02, 0.3, 0.14), vec3(0.28, 1.5, 0.1), calor);
          vec3 oro = vec3(2.6, 2.2, 0.3);
          vec3 fuego = mix(verde, oro, calor * pow(frente, 3.0) * smoothstep(0.5, 1.1, veta * 0.75 + vD.x * 0.45));
          float encendido = calor * (0.2 + 1.0 * vD.x) * (0.2 + 0.9 * veta) * pulso;
          vec3 brasa = vec3(3.4, 2.5, 0.7) * exp(-alto * alto / 0.22) * pow(frente, 5.0) * smoothstep(0.45, 0.95, veta) * step(r, 0.6);
          gl_FragColor = vec4(corteza + (fuego * encendido + brasa) * (0.2 + 0.8 * frente), 1.0);
        }`,
    });
    return new THREE.Mesh(geometria, material);
  }

  // ---- Nebulosa de fondo ---------------------------------------------------------------------------------
  function crearNebulosa() {
    const ANCHO = 11.8, ALTO = 9.6;
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `
        varying vec2 vXY;
        void main() {
          vXY = position.xy;
          float escala = length(modelMatrix[1].xyz);
          vec4 centro = modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0);
          gl_Position = projectionMatrix * (centro + vec4(position.xy, -2.6, 0.0) * escala);
        }`,
      fragmentShader: `
        ${M.ruidoGLSL}
        uniform float uT; varying vec2 vXY;
        float mancha(vec2 p, vec2 c, vec2 r) { vec2 d = (p - c) / r; return exp(-dot(d, d)); }
        void main() {
          vec2 p = vXY;
          vec3 q = vec3(p * 0.42, uT * 0.025);
          float n1 = fbm(q), n2 = fbm(q * 2.1 + vec3(4.0 + n1 * 1.4, 9.0, 0.0));
          vec2 w = p + vec2(n1, n2) * 0.9;                         // coordenadas arrastradas por el gas
          float gas = clamp(0.62 + 0.55 * n1 + 0.45 * n2, 0.0, 1.6);
          vec3 luz = vec3(0.05, 0.40, 0.29) * mancha(w, vec2(0.0, -0.9), vec2(4.3, 2.0)) * 2.0      // verde a los lados del tronco
                   + vec3(0.20, 0.72, 0.45) * mancha(p, vec2(0.0, -0.7), vec2(2.3, 1.3)) * 1.0
                   + vec3(0.42, 0.80, 0.06) * mancha(w, vec2(0.0, -2.5), vec2(2.2, 0.8)) * 1.3      // brasa bajo las raíces
                   + vec3(0.03, 0.17, 0.42) * mancha(w, vec2(0.2, 1.9), vec2(5.8, 3.4)) * 2.4        // azul tras la copa
                   + vec3(0.12, 0.06, 0.26) * mancha(w, vec2(3.2, 2.4), vec2(2.4, 2.0)) * 1.3        // violeta a un lado
                   + vec3(0.45, 0.95, 0.72) * mancha(p + 0.25 * vec2(n2, n1), vec2(0.0, 1.75), vec2(0.8, 1.05)) * 1.6;  // luz del interior de la copa
          float oscuro = smoothstep(0.15, 0.6, fbm(vec3(p * 0.6 + 20.0, uT * 0.02)) + 0.07 * length(p * vec2(0.5, 0.4)) - 0.12);
          float borde = 1.0 - smoothstep(0.45, 1.0, length(p / vec2(5.8, 4.7)) + 0.3 * n1);
          borde *= 1.0 - smoothstep(0.7, 1.0, length(p / vec2(5.9, 4.8)));     // nunca llega al filo del plano
          luz *= gas * (1.0 - 0.85 * oscuro) * borde;
          gl_FragColor = vec4(luz, clamp(borde * 0.85, 0.0, 1.0));
        }`,
      transparent: true, depthWrite: false,
      blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    const plano = new THREE.Mesh(new THREE.PlaneGeometry(ANCHO, ALTO), material);
    plano.renderOrder = -1;
    plano.frustumCulled = false;
    return plano;
  }

  // ---- Nubes ---------------------------------------------------------------------------------------------
  // Textura de humo repetible: R = densidad, G = vetas finas (ruido de cresta).
  function texturaHumo() {
    const L = 256, datos = new Uint8Array(L * L * 4);
    const rejilla = Float32Array.from({ length: 4096 }, azar);
    const suave = (x) => x * x * (3 - 2 * x);
    const valor = (x, y, per, capa) => {
      const xi = Math.floor(x), yi = Math.floor(y), fx = suave(x - xi), fy = suave(y - yi);
      const g = (i, j) => rejilla[(((j % per) * per + (i % per)) * 7 + capa * 577) & 4095];
      return (g(xi, yi) * (1 - fx) + g(xi + 1, yi) * fx) * (1 - fy) + (g(xi, yi + 1) * (1 - fx) + g(xi + 1, yi + 1) * fx) * fy;
    };
    for (let j = 0; j < L; j++) for (let i = 0; i < L; i++) {
      let humo = 0, vetas = 0, peso = 0.5, per = 4;
      for (let o = 0; o < 6; o++, per *= 2, peso *= 0.55) {
        const v = valor(i / L * per, j / L * per, per, o);
        humo += v * peso;
        vetas += (1 - Math.abs(2 * valor(i / L * per, j / L * per, per, o + 9) - 1)) * peso;
      }
      const k = (j * L + i) * 4;
      datos[k] = Math.min(255, humo * 235); datos[k + 1] = Math.min(255, vetas * 235); datos[k + 3] = 255;
    }
    const t = new THREE.DataTexture(datos, L, L);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.minFilter = t.magFilter = THREE.LinearFilter;
    t.needsUpdate = true;
    return t;
  }

  // Lista de jirones: {p, tam, color, alfa, rosa}. `rosa` tiñe sus vetas.
  function repartirNubes(ramas) {
    const nubes = [], AZUL = [0.015, 0.17, 0.8], CIAN = [0.02, 0.52, 0.72], VIOLETA = [0.16, 0.13, 0.75], CLARO = [0.2, 0.75, 1.15];
    const mezcla = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
    const puntas = ramas.hijas.map((t) => t.curva.getPointAt(1));
    // Copa: racimos alrededor de las puntas de las ramas y otros que cierran la piel de la cúpula.
    const centros = puntas.filter((_, i) => i % 2 === 0);
    for (let k = 0; k < 30; k++) {
      const e = Math.asin(entre(0.02, 1)), a = k * 2.39996, f = entre(0.86, 1.02);
      centros.push(polar(COPA.radio * f * Math.cos(e), a, COPA.y + COPA.alto * f * Math.sin(e)));
    }
    for (const c of centros) {
      const lado = c.x / COPA.radio, altura = (c.y - COPA.y) / COPA.alto;
      const tono = mezcla(mezcla(CIAN, AZUL, Math.min(1, Math.max(0, altura * 0.9 + entre(-0.3, 0.4)))), VIOLETA, Math.max(0, lado) * entre(0.1, 0.8));
      for (let k = 0; k < 5; k++) {
        const p = c.clone().add(new THREE.Vector3(entre(-0.42, 0.42), entre(-0.26, 0.26), entre(-0.42, 0.42)));
        const arriba = Math.min(1, Math.max(0, (p.y - c.y) * 2.0 + 0.45));       // la cara de arriba de cada racimo, más clara
        nubes.push({ p, tam: entre(0.4, 0.8), color: mezcla(tono.map((v) => v * 0.3), mezcla(tono, CLARO, 0.5).map((v) => v * 1.9), arriba), alfa: entre(0.35, 0.75), rosa: azar() * azar() * 0.6 });
      }
      if (azar() < 0.6) for (let k = 0; k < 3; k++) {                             // flores: motas rosas agrupadas
        const p = c.clone().multiplyScalar(1.03).add(new THREE.Vector3(entre(-0.5, 0.5), entre(-0.25, 0.35), entre(-0.5, 0.5)));
        nubes.push({ p, tam: entre(0.14, 0.34), color: mezcla([1.7, 0.45, 0.8], [1.5, 1.2, 1.7], azar() * azar()), alfa: entre(0.5, 0.95), rosa: 1 });
      }
    }
    // Nubes oscuras del pie, a los lados: dan profundidad y se comen las puntas de las raíces.
    for (let k = 0; k < 34; k++) {
      const a = entre(0, 6.28), r = entre(2.7, 3.9);
      nubes.push({ p: polar(r, a, -2.55 + entre(-0.45, 0.35) + (r - 2.7) * 0.5), tam: entre(0.5, 1.1), color: [0.006, 0.035, 0.045], alfa: entre(0.5, 0.9), rosa: 0 });
    }
    return nubes;
  }

  function crearNubes(nubes) {
    const n = nubes.length, orden = nubes.map((_, i) => i), POR_NUBE = 12;
    const fuente = new Float32Array(n * POR_NUBE);
    nubes.forEach((b, i) => fuente.set([b.p.x, b.p.y, b.p.z, b.tam, ...b.color, b.alfa, azar(), azar(), azar() * 6.28, b.rosa], i * POR_NUBE));
    const buffer = new THREE.InstancedInterleavedBuffer(fuente.slice(), POR_NUBE);
    buffer.setUsage(THREE.DynamicDrawUsage);
    const plano = new THREE.PlaneGeometry(2, 2), geometria = new THREE.InstancedBufferGeometry();
    geometria.index = plano.index;
    geometria.setAttribute("position", plano.attributes.position);
    geometria.setAttribute("aSitio", new THREE.InterleavedBufferAttribute(buffer, 4, 0));
    geometria.setAttribute("aColor", new THREE.InterleavedBufferAttribute(buffer, 4, 4));
    geometria.setAttribute("aVar", new THREE.InterleavedBufferAttribute(buffer, 4, 8));
    geometria.instanceCount = n;
    geometria.boundingBox = new THREE.Box3().setFromPoints(nubes.map((b) => b.p)).expandByScalar(0.6);
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uHumo: { value: texturaHumo() } },
      vertexShader: `
        attribute vec4 aSitio; attribute vec4 aColor; attribute vec4 aVar;
        uniform float uT; varying vec2 vQ; varying vec4 vC; varying vec4 vS;
        void main() {
          vec3 c = aSitio.xyz;
          c += 0.05 * vec3(sin(uT * 0.5 + aVar.z), 0.7 * sin(uT * 0.4 + aVar.z * 2.0), cos(uT * 0.45 + aVar.z));
          float escala = length(modelMatrix[1].xyz);
          vec4 mv = modelViewMatrix * vec4(c, 1.0);
          // Hueco de la copa, siempre de cara a la cámara: deja ver las ramas a contraluz.
          vec2 h = (mv.xy - (modelViewMatrix * vec4(0.0, 1.7, 0.0, 1.0)).xy) / escala;
          float hueco = smoothstep(0.55, 1.4, length(h / vec2(1.0, 0.95)) + 0.5 * (aVar.x - 0.5));
          hueco *= smoothstep(0.75, 1.2, length((h + vec2(0.0, 3.0)) / vec2(2.3, 1.95)));      // y despeja el tronco y las raíces
          vC = vec4(aColor.rgb, aColor.a * mix(0.06, 1.0, hueco));
          vQ = position.xy; vS = aVar;
          mv.xy += position.xy * aSitio.w * escala;
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform float uT; uniform sampler2D uHumo; varying vec2 vQ; varying vec4 vC; varying vec4 vS;
        void main() {
          vec2 uv = vQ * 0.2 * (0.6 + vS.x) + vS.xy + vec2(uT * 0.004, 0.0);
          vec4 h = texture2D(uHumo, uv);
          vec2 q = vQ + (h.rg - 0.5) * vec2(1.1, -0.9);            // el propio humo deforma el contorno: nunca un círculo
          float masa = min(1.0 - dot(q, q), 1.6 * (1.0 - dot(vQ, vQ)));
          float a = smoothstep(0.32, 0.95, masa * 0.75 + (h.r - 0.5) * 2.4 + 0.12);
          a *= smoothstep(0.0, 0.55, masa);
          // Las flores (rosa = 1) no son masa: solo los hilos brillantes del humo.
          a = mix(a, smoothstep(0.66, 0.84, h.g) * smoothstep(0.0, 0.7, masa), step(0.99, vS.w));
          float relieve = clamp(0.62 + (h.r - texture2D(uHumo, uv + vec2(-0.012, 0.03)).r) * 5.0, 0.12, 1.7);   // luz desde arriba
          float veta = smoothstep(0.70, 0.86, h.g);
          vec3 color = vC.rgb * relieve;
          color += mix(vec3(0.2, 0.7, 0.9), vec3(1.2, 0.45, 0.8), vS.w) * veta * dot(vC.rgb, vec3(0.45));
          a *= vC.a;
          gl_FragColor = vec4(color * a, a);
        }`,
      transparent: true, depthWrite: false,
      blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    const malla = new THREE.Mesh(geometria, material);
    malla.frustumCulled = false;
    // De atrás hacia delante según la cámara que pinta; solo se reordena cuando el ángulo ha cambiado.
    const eje = new THREE.Vector3(), previo = new THREE.Vector3(), prof = new Float32Array(n);
    malla.onBeforeRender = (rend, esc, cam) => {
      const e = eje.set(0, 0, 0).applyMatrix4(cam.matrixWorld).applyMatrix4(malla.matrixWorld.clone().invert()).normalize();
      if (e.distanceToSquared(previo) < 0.0009) return;
      previo.copy(e);
      nubes.forEach((b, i) => { prof[i] = b.p.dot(e); });
      orden.sort((i, j) => prof[i] - prof[j]);
      orden.forEach((i, k) => buffer.array.set(fuente.subarray(i * POR_NUBE, (i + 1) * POR_NUBE), k * POR_NUBE));
      buffer.needsUpdate = true;
    };
    return malla;
  }

  function crearChispas() {
    const posiciones = [], colores = [];
    for (let k = 0; k < 240; k++) {
      const e = Math.asin(entre(0, 1)), f = entre(0.95, 1.12), q = polar(COPA.radio * f * Math.cos(e), azar() * 6.28, COPA.y + COPA.alto * f * Math.sin(e));
      posiciones.push(q.x, q.y, q.z);
      const b = entre(0.3, 1);
      colores.push(...(azar() < 0.65 ? [b, b * 0.4, b * 0.6] : [b * 0.6, b * 0.85, b]));
    }
    return M.particulas({ posiciones, colores, tamano: 0.06 });
  }

  // ---- Montaje -------------------------------------------------------------------------------------------
  const raices = esqueletoRaices(), ramas = esqueletoRamas();
  const nebulosa = crearNebulosa();
  const madera = crearMadera(raices, ramas);
  const nubes = crearNubes(repartirNubes(ramas));
  const chispas = crearChispas();
  const grupo = new THREE.Group();
  grupo.add(nebulosa, madera, nubes, chispas);
  grupo.scale.setScalar(0.9);
  grupo.position.y = -0.15;
  escena.add(grupo);

  return {
    actualizar(t, dt) {
      for (const capa of [nebulosa, madera, nubes]) capa.material.uniforms.uT.value = t;
      grupo.rotation.y = t * 0.05;
    },
  };
}
