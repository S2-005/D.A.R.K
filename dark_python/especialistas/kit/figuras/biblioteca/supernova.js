// BASE: supernova: remanente volumétrico de filamentos que se hincha, con gas naranja, magenta y turquesa, estrella de
// neutrones que late en el centro, onda de choque en anillo y metralla que sale despedida.
// Capas (cada una es una función):
//   crearRuido     -> ruido suave en CPU que se repite cada PERIODO celdas.
//   crearRemanente -> cáscara de gas recorrida rayo a rayo; los colores salen de la profundidad y del ruido.
//   crearNucleo    -> estrella central con destello en cruz.
//   crearOnda      -> anillos de choque que se expanden.
//   crearMetralla  -> fragmentos con estela radial.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 71;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const PERIODO = 8, CAJA = 2.95;

  function crearRuido() {
    const N = PERIODO, v = Array.from({ length: N * N * N }, () => { const a = azar() * 6.283, z = azar() * 2 - 1, r = Math.sqrt(1 - z * z); return [Math.cos(a) * r, Math.sin(a) * r, z]; });
    const m = (a) => ((a % N) + N) % N, s = (t) => t * t * t * (t * (t * 6 - 15) + 10), l = (a, b, t) => a + (b - a) * t;
    return (x, y, z) => {
      const X = Math.floor(x), Y = Math.floor(y), Z = Math.floor(z), a = x - X, b = y - Y, c = z - Z, u = s(a), w = s(b), q = s(c);
      const f = (i, j, k) => { const g = v[m(X + i) + N * (m(Y + j) + N * m(Z + k))]; return g[0] * (a - i) + g[1] * (b - j) + g[2] * (c - k); };
      return l(l(l(f(0, 0, 0), f(1, 0, 0), u), l(f(0, 1, 0), f(1, 1, 0), u), w), l(l(f(0, 0, 1), f(1, 0, 1), u), l(f(0, 1, 1), f(1, 1, 1), u), w), q);
    };
  }

  function crearRemanente() {
    // Rojo: filamentos (crestas finas). Verde: nubes suaves.
    const N = 56, ruido = crearRuido(), datos = new Uint8Array(N * N * N * 2);
    for (let k = 0; k < N; k++) for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) { const x = i / N * 4, y = j / N * 4, z = k / N * 4, a = Math.abs(ruido(x, y, z)), b = Math.abs(ruido(x * 2, y * 2, z * 2)), n = 2 * (i + N * (j + N * k)); datos[n] = 255 * Math.pow(Math.max(0, 1 - a * 2.4), 2.2) * (0.45 + 0.55 * Math.max(0, 1 - b * 2.2)); datos[n + 1] = 255 * Math.min(1, Math.max(0, 0.5 + 0.9 * ruido(x + 1.7, y, z + 0.6))); }
    const vol = new THREE.Data3DTexture(datos, N, N, N);
    vol.format = THREE.RGFormat; vol.minFilter = vol.magFilter = THREE.LinearFilter; vol.wrapS = vol.wrapT = vol.wrapR = THREE.RepeatWrapping; vol.unpackAlignment = 1; vol.needsUpdate = true;
    const material = new THREE.ShaderMaterial({
      uniforms: { uVol: { value: vol }, uT: { value: 0 }, uR: { value: 2 }, uLatido: { value: 1 } },
      vertexShader: `varying vec3 vP; varying vec3 vCam; void main() { vP = position; vCam = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `precision highp sampler3D; uniform sampler3D uVol; uniform float uT; uniform float uR; uniform float uLatido; varying vec3 vP; varying vec3 vCam;
        void main() {
          vec3 d = normalize(vP - vCam); float b = dot(vCam, d), q = b * b - dot(vCam, vCam) + ${(CAJA * CAJA).toFixed(3)}; if (q < 0.0) discard; q = sqrt(q);
          float t0 = max(-b - q, 0.0), t1 = -b + q, paso = (t1 - t0) / 46.0, s = t0 + paso * fract(52.9829 * fract(dot(gl_FragCoord.xy, vec2(0.06711, 0.00584)))), T = 1.0; vec3 c = vec3(0.0);
          for (int i = 0; i < 46; i++) {
            vec3 p = vCam + d * s; float r = length(p); vec3 e = p / max(r, 0.01);
            vec2 g = texture(uVol, p * 0.21 / uR * 2.0 + 0.5).rg, h = texture(uVol, p * 0.52 / uR * 2.0 + 0.2 + 0.008 * uT).rg; float radio = uR * (0.82 + 0.38 * (g.g - 0.5)), x = (r - radio) / uR;
            float cascara = exp(-x * x * 38.0) * smoothstep(${CAJA.toFixed(2)}, ${(CAJA - 0.35).toFixed(2)}, r), fil = g.r * 0.75 + h.r * 0.75, hilo = max(fil - 0.3, 0.0), dens = cascara * (hilo * hilo * 3.4 + 0.025), dentro = exp(-r * r * 0.9 / uR) * (0.3 + h.r);
            vec3 col = mix(vec3(1.5, 0.36, 0.06), vec3(0.05, 0.75, 0.95), smoothstep(-0.02, 0.14, x + 0.35 * (h.g - 0.5))); col = mix(col, vec3(1.15, 0.1, 0.5), smoothstep(0.55, 0.85, g.g) * 0.75); col += vec3(1.2, 0.9, 0.6) * smoothstep(0.8, 1.35, fil) * 0.7;
            c += T * paso * (col * dens * 0.95 + vec3(0.32, 0.5, 1.15) * dentro * 0.2 * uLatido); T *= exp(-paso * dens * 0.85); s += paso;
          }
          gl_FragColor = vec4(c, 1.0 - T);
        }`,
      transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    const malla = new THREE.Mesh(new THREE.SphereGeometry(CAJA, 48, 32), material); malla.renderOrder = 3;
    return { malla, material };
  }

  function crearNucleo() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uK: { value: 1 }, uT: { value: 0 } },
      vertexShader: `varying vec2 vXY; void main() { vXY = position.xy; vec4 c = modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0); c.xy += position.xy * length(modelMatrix[1].xyz); gl_Position = projectionMatrix * c; }`,
      fragmentShader: `uniform float uK; uniform float uT; varying vec2 vXY; void main() { float r = length(vXY); vec2 a = abs(vXY), g = abs(mat2(0.7071, -0.7071, 0.7071, 0.7071) * vXY);
        float cruz = exp(-a.x * 2.4 - a.y * 34.0) + exp(-a.y * 2.4 - a.x * 34.0) + 0.35 * (exp(-g.x * 4.5 - g.y * 45.0) + exp(-g.y * 4.5 - g.x * 45.0));
        gl_FragColor = vec4((vec3(1.6, 1.8, 2.3) * exp(-r * r * 170.0) * 2.2 + vec3(0.45, 0.65, 1.4) * exp(-r * 5.5) * 0.7 + vec3(0.8, 1.0, 1.7) * cruz * 0.85) * uK * smoothstep(1.7, 0.9, r), 1.0); }`,
      transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
    });
    const malla = new THREE.Mesh(new THREE.PlaneGeometry(3.4, 3.4), material); malla.renderOrder = 5; malla.frustumCulled = false;
    return { malla, material };
  }

  function crearOnda() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec2 vXY; void main() { vXY = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL} uniform float uT; varying vec2 vXY; void main() { float r = length(vXY), luz = 0.0; vec2 e = vXY / max(r, 0.01);
        for (int i = 0; i < 2; i++) { float u = fract(uT * 0.11 + float(i) * 0.5), x = r - 0.5 - 3.4 * u; luz += (exp(-x * x * 260.0) + 0.3 * exp(min(x, 0.0) * 5.0) * step(x, 0.0) * smoothstep(0.0, 0.5, r - 3.0 * u)) * pow(1.0 - u, 1.4) * smoothstep(0.0, 0.08, u); }
        gl_FragColor = vec4(vec3(0.35, 0.75, 1.35) * luz * (0.55 + 0.45 * snoise(vec3(e * 5.0, r * 0.8 - uT * 0.2))) * smoothstep(4.2, 3.4, r), 1.0); }`,
      transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
    });
    const malla = new THREE.Mesh(new THREE.PlaneGeometry(8.4, 8.4), material); malla.rotation.set(-1.25, 0.28, 0); malla.renderOrder = 2;
    return { malla, material };
  }

  function crearMetralla() {
    const N = 90, TRAMOS = 5, base = Array.from({ length: N }, () => { const z = azar() * 2 - 1, a = azar() * 6.283, r = Math.sqrt(1 - z * z); return [Math.cos(a) * r, z, Math.sin(a) * r, azar(), 0.05 + 0.07 * azar(), azar()]; });
    const puntos = M.particulas({ posiciones: new Float32Array(N * TRAMOS * 3), colores: new Float32Array(N * TRAMOS * 3), tamano: 0.06 }), p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor; puntos.renderOrder = 4;
    function mover(t) { base.forEach(([x, y, z, f, v, b], i) => { const u = (f + t * v) % 1; for (let k = 0; k < TRAMOS; k++) { const r = 0.6 + 3.1 * u - k * 0.055 * (0.4 + b), e = Math.sin(Math.PI * u) * (0.35 + b) * Math.pow(0.6, k) * 1.3, n = i * TRAMOS + k; p.setXYZ(n, x * r, y * r, z * r); c.setXYZ(n, e * 1.3, e * (0.45 + 0.4 * b), e * (0.15 + 0.7 * b)); } }); p.needsUpdate = true; c.needsUpdate = true; }
    return { puntos, mover };
  }

  const gas = crearRemanente(), nucleo = crearNucleo(), onda = crearOnda(), metralla = crearMetralla(), giro = new THREE.Group(), grupo = new THREE.Group();
  giro.add(gas.malla, metralla.puntos);
  const halo = M.halo({ color: 0x9a3a2a, radio: 4.8, intensidad: 0.42 });
  grupo.add(halo, onda.malla, giro, nucleo.malla);
  escena.add(grupo);

  return {
    actualizar(t) {
      const latido = 0.85 + 0.3 * Math.pow(0.5 + 0.5 * Math.sin(t * 5.2), 6);
      gas.material.uniforms.uR.value = 2.3 + 0.2 * Math.sin(t * 0.35);
      gas.material.uniforms.uLatido.value = latido; nucleo.material.uniforms.uK.value = latido;
      for (const m of [gas.material, nucleo.material, onda.material, halo.material]) m.uniforms.uT.value = t;
      metralla.mover(t);
      giro.rotation.set(0.15, t * 0.07, 0.1);
    },
  };
}
