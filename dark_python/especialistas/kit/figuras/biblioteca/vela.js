// BASE: vela de cera en una palmatoria de latón: la cera se enciende por dentro cerca de la llama, tiene el borde
// derretido y goterones que escurren hasta el plato, un charco líquido, mecha curvada y una llama que se mece.
// Capas (cada una es una función):
//   latido       -> parpadeo de la llama; lo usan todas las capas para respirar a la vez.
//   crearCera    -> cuerpo con los goterones (lista GOTAS) modelados en la propia superficie.
//   crearCharco  -> cera líquida que refleja la llama.
//   crearPlato   -> palmatoria de latón con asa, y la luz de la vela sobre ella.
//   crearMecha   -> hilo curvado con la punta al rojo.
//   crearLlama   -> gota de fuego: base azul, corazón translúcido junto a la mecha y cuerpo blanco dorado.
//   crearChispas -> motas de luz que suben con el aire caliente.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 13;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const PIE = 0.16, TOPE = 2.55, RADIO = 0.68;
  const LATIDO = `float latido(float t) { return 0.9 + 0.06 * sin(t * 7.3) * sin(t * 3.1) + 0.04 * sin(t * 12.7 + 1.0); }`;
  const latido = (t) => 0.9 + 0.06 * Math.sin(t * 7.3) * Math.sin(t * 3.1) + 0.04 * Math.sin(t * 12.7 + 1);
  const suave = (a, b, x) => { const k = Math.min(1, Math.max(0, (x - a) / (b - a))); return k * k * (3 - 2 * k); };

  // Goterones: [ángulo, largo, medio ancho en radianes, relieve].
  const GOTAS = [[0.35, 1.25, 0.13, 0.1], [0.75, 0.6, 0.11, 0.08], [1.55, 1.75, 0.15, 0.12], [2.2, 0.85, 0.12, 0.09], [3.1, 1.45, 0.14, 0.11], [3.9, 0.55, 0.12, 0.08], [4.45, 2.0, 0.14, 0.11], [5.2, 1.0, 0.13, 0.1], [5.75, 0.45, 0.1, 0.07]];
  const labio = (a) => TOPE - 0.07 - 0.06 * Math.sin(a * 2 + 0.6) - 0.045 * Math.sin(a * 3 + 2) - 0.02 * Math.sin(a * 7);

  function crearCera() {
    const NA = 220, NY = 150, NT = 26, pos = [], idx = [];
    const fila = (f) => { for (let j = 0; j < NA; j++) { const a = j / NA * Math.PI * 2, [r, y] = f(a); pos.push(Math.cos(a) * r, y, Math.sin(a) * r); } };
    const relieve = (a, y) => {
      let r = 0.012 * Math.sin(a * 5 + y * 2) + 0.09 * suave(PIE + 0.35, PIE, y);                  // se ensancha al pie
      for (const [ga, largo, w, h] of GOTAS) {
        const d = Math.atan2(Math.sin(a - ga - 0.04 * Math.sin(y * 4)), Math.cos(a - ga - 0.04 * Math.sin(y * 4))), fin = TOPE - largo, s = y - fin;
        const bulbo = Math.exp(-((s - 0.05) ** 2) / 0.008), cuerpo = suave(-0.06, 0.05, s), ancho = w * (0.62 + 0.5 * bulbo + 0.7 * suave(largo * 0.6, largo, s));
        r += h * cuerpo * (0.75 + 0.7 * bulbo) * Math.exp(-((d / ancho) ** 2));
      }
      return r;
    };
    for (let i = 0; i <= NY; i++) fila((a) => { const y = PIE - 0.03 + (labio(a) - PIE + 0.03) * i / NY; return [RADIO + relieve(a, y), y]; });
    for (let i = 1; i <= NT; i++) fila((a) => {                                 // labio redondeado y pared interior del cuenco
      const k = i / NT, y = labio(a), r = RADIO + relieve(a, y), giro = Math.min(1, k * 2.2) * Math.PI;
      return k < 0.4545 ? [r - 0.055 * (1 - Math.cos(giro)), y + 0.055 * Math.sin(giro)] : [(r - 0.11) * (1 - 0.25 * (k - 0.4545)), y - 0.42 * (k - 0.4545)];
    });
    for (let i = 0; i < NY + NT; i++) for (let j = 0; j < NA; j++) { const p = i * NA + j, q = i * NA + (j + 1) % NA; idx.push(p, p + NA, q, q, p + NA, q + NA); }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setIndex(idx);
    g.computeVertexNormals();
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL}${LATIDO}
        uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV); if (dot(n, v) < 0.0) n = -n;
          float hondo = max(${TOPE.toFixed(2)} - vP.y, 0.0), k = latido(uT), grueso = smoothstep(${(RADIO - 0.02).toFixed(2)}, ${(RADIO + 0.14).toFixed(2)}, length(vP.xz));
          vec3 cera = vec3(0.86, 0.7, 0.46) * (0.95 + 0.07 * snoise(vP * 3.0));
          float dif = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.4) / 1.4, 0.0);
          vec3 c = cera * (vec3(0.42, 0.38, 0.36) * dif + vec3(0.07, 0.06, 0.07));
          // Luz que entra por arriba y se vuelve rojiza al bajar; los goterones, más gruesos, la dejan pasar menos.
          c += (vec3(1.0, 0.62, 0.26) * exp(-hondo * 1.7) * 1.5 + vec3(0.95, 0.33, 0.07) * exp(-hondo * 0.8) * 0.75) * k * (1.0 - 0.42 * grueso) * (0.72 + 0.28 * max(dot(n, v), 0.0));
          c += estudio(reflect(-v, n), 0.25) * (0.03 + 0.35 * pow(1.0 - max(dot(n, v), 0.0), 4.0)) * 0.55;
          gl_FragColor = vec4(c, 1.0);
        }`,
      side: THREE.DoubleSide,
    });
    return new THREE.Mesh(g, material);
  }

  function crearCharco() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec2 vP; varying vec3 vV; void main() { vP = position.xz; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${LATIDO}
        uniform float uT; varying vec2 vP; varying vec3 vV;
        void main() {
          float r = length(vP), onda = snoise(vec3(vP * 5.0, uT * 0.5));
          vec3 c = mix(vec3(0.72, 0.34, 0.1), vec3(1.15, 0.78, 0.36), exp(-r * r * 6.0)) * latido(uT);
          c += vec3(1.5, 1.2, 0.8) * exp(-pow(length(vP - vec2(0.03 * onda, 0.17)) * 9.0, 2.0));         // reflejo de la llama
          c *= 0.7 + 0.3 * smoothstep(0.0, 0.1, r);
          gl_FragColor = vec4(c, 1.0);
        }`,
    });
    const malla = new THREE.Mesh(new THREE.CircleGeometry(RADIO, 72).rotateX(-Math.PI / 2), material);
    malla.position.y = TOPE - 0.24;
    return malla;
  }

  function crearPlato() {
    const grupo = new THREE.Group(), LATON = M.metal({ color: 0xd9a54e, rugosidad: 0.2, patina: 0.12 });
    const torneado = (perfil) => new THREE.LatheGeometry(new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(180).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y)), 128);
    const plato = torneado([[0, 0.02], [0.9, 0.02], [0.95, -0.04], [1.02, -0.05], [1.06, 0.0], [1.35, 0.06], [1.62, 0.2], [1.72, 0.32], [1.78, 0.35], [1.79, 0.38], [1.75, 0.4], [1.68, 0.36], [1.56, 0.24], [1.32, 0.13], [1.0, 0.1], [0, 0.1]]);
    grupo.add(new THREE.Mesh(plato, LATON));
    grupo.add(new THREE.Mesh(torneado([[0.74, 0.1], [0.92, 0.12], [0.93, 0.17], [0.86, 0.2], [0.85, 0.3], [0.88, 0.34], [0.84, 0.37], [0.78, 0.35], [0.76, 0.2]]), LATON));    // aro que sujeta la vela
    const asa = new THREE.CatmullRomCurve3([[1.66, 0.32, 0], [1.95, 0.52, 0], [2.3, 0.62, 0], [2.5, 0.36, 0], [2.3, 0.08, 0], [1.98, 0.06, 0], [1.6, 0.16, 0]].map((q) => new THREE.Vector3(...q)));
    grupo.add(new THREE.Mesh(new THREE.TubeGeometry(asa, 90, 0.055, 18, false), LATON));
    // Charco de luz cálida sobre el metal, con la sombra que deja la propia vela.
    const luz = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec2 vP; void main() { vP = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${LATIDO} uniform float uT; varying vec2 vP;
        void main() { float r = length(vP); gl_FragColor = vec4(vec3(0.6, 0.27, 0.07) * smoothstep(0.85, 1.5, r) * (1.0 - smoothstep(1.55, 1.75, r)) * latido(uT) * 0.55, 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    });
    grupo.add(new THREE.Mesh(plato, luz));
    return { grupo, luz };
  }

  function crearMecha() {
    const y = TOPE - 0.26, curva = new THREE.CatmullRomCurve3([[0, y, 0], [0.01, y + 0.2, 0], [0.05, y + 0.36, 0.01], [0.12, y + 0.44, 0.02]].map((q) => new THREE.Vector3(...q)));
    const g = new THREE.TubeGeometry(curva, 30, 0.026, 12, false), p = g.attributes.position, col = [];
    for (let i = 0; i < p.count; i++) { const k = suave(y + 0.38, y + 0.46, p.getY(i)); col.push(0.02 + 2.2 * k, 0.012 + 0.55 * k, 0.01 + 0.08 * k); }
    g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
    return new THREE.Mesh(g, new THREE.MeshBasicMaterial({ vertexColors: true }));
  }

  function crearLlama() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec2 vUv;
        void main() { vUv = uv; float k = length(modelMatrix[1].xyz); gl_Position = projectionMatrix * (modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0) + vec4(position.xy, 0.0, 0.0) * k); }`,
      fragmentShader: `${M.ruidoGLSL}${LATIDO}
        uniform float uT; varying vec2 vUv;
        void main() {
          float alto = 0.86 + 0.14 * (latido(uT) - 0.8) / 0.2, y = vUv.y / alto, x = (vUv.x - 0.5) * 2.0;
          x -= (0.1 * sin(uT * 2.1 - y * 2.2) + 0.16 * snoise(vec3(1.0, y * 1.3 - uT * 1.5, uT * 0.3))) * y * y;     // se mece, más cuanto más arriba
          float ancho = 0.62 * pow(max(y, 0.0), 0.5) * pow(max(1.0 - y, 0.0), 0.82) * 1.55 + 0.0001;
          float d = abs(x) / ancho, dentro = step(0.0, y) * step(y, 1.0);
          float cuerpo = smoothstep(1.0, 0.35, d) * dentro;
          vec3 c = mix(vec3(1.5, 0.42, 0.06), vec3(2.3, 1.35, 0.42), smoothstep(0.1, 0.6, cuerpo));
          c = mix(c, vec3(2.7, 2.25, 1.4), smoothstep(0.55, 1.0, cuerpo) * smoothstep(0.15, 0.45, y));
          float fuerza = cuerpo * mix(0.42, 1.0, smoothstep(0.04, 0.34, y)) * (1.0 - 0.35 * smoothstep(0.7, 1.0, y));
          fuerza *= 1.0 - 0.45 * exp(-pow((y - 0.16) * 7.0, 2.0) - x * x * 40.0);                                       // zona oscura junto a la mecha
          vec3 azul = vec3(0.1, 0.32, 1.3) * smoothstep(1.05, 0.7, d) * dentro * exp(-y * 9.0) * 1.1;
          gl_FragColor = vec4(c * fuerza + azul, clamp(fuerza * 0.9, 0.0, 1.0));
        }`,
      transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    const malla = new THREE.Mesh(new THREE.PlaneGeometry(0.95, 1.75).translate(0, 0.875, 0), material);
    malla.position.set(0.05, TOPE - 0.14, 0);
    malla.renderOrder = 3;
    malla.frustumCulled = false;
    return malla;
  }

  function crearChispas() {
    const N = 26, base = [];
    for (let i = 0; i < N; i++) base.push([(azar() - 0.5) * 1.6, azar(), (azar() - 0.5) * 1.6, azar() * 6.28, 0.3 + 0.7 * azar()]);
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3).fill(1), tamano: 0.05 });
    const p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    puntos.frustumCulled = false;
    function mover(t) {
      base.forEach(([x, f, z, ph, b], i) => {
        const u = (t * 0.06 + f) % 1, a = Math.sin(Math.PI * u) * b;
        p.setXYZ(i, x * (0.5 + u) + Math.sin(t * 0.6 + ph) * 0.2, TOPE - 0.4 + u * 3, z * (0.5 + u) + Math.cos(t * 0.5 + ph) * 0.2);
        c.setXYZ(i, a, a * 0.55, a * 0.2);
      });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const cera = crearCera(), charco = crearCharco(), plato = crearPlato(), llama = crearLlama(), chispas = crearChispas(), INTENSIDAD = 0.75;
  const halo = M.halo({ color: 0xc8641e, radio: 3.4, intensidad: INTENSIDAD });
  halo.position.y = TOPE + 0.6;
  const vela = new THREE.Group(), grupo = new THREE.Group();
  vela.add(plato.grupo, cera, charco, crearMecha(), llama, chispas.puntos, halo);
  vela.position.y = -2.15;
  grupo.add(vela);
  grupo.scale.setScalar(1.08);
  grupo.rotation.x = 0.1;
  escena.add(grupo);

  return {
    actualizar(t) {
      for (const m of [cera.material, charco.material, plato.luz, llama.material, halo.material]) m.uniforms.uT.value = t;
      halo.material.uniforms.uInt.value = INTENSIDAD * latido(t);
      chispas.mover(t);
      vela.rotation.y = -0.5 + t * 0.1;
    },
  };
}
