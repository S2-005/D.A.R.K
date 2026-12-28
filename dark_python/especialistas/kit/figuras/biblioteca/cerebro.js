// BASE: cerebro con circunvoluciones de verdad (los surcos siguen líneas sinuosas de un ruido), dos hemisferios, cerebelo
// y tronco; por los surcos corre corriente azul y saltan arcos de una zona a otra.
// Capas (cada una es una función):
//   crearRuido       -> ruido suave en CPU.
//   pliegue          -> altura del giro en un punto: 0 en el fondo del surco, 1 en lo alto.
//   materialTejido   -> tejido húmedo; `color.r` guarda el pliegue y por ahí circula la corriente.
//   crearHemisferios -> los dos lóbulos moldeados desde una esfera.
//   crearCerebelo    -> cerebelo laminado y tronco.
//   crearSinapsis    -> arcos con un impulso que los recorre y chispas alrededor.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 53;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);

  function crearRuido() {
    const N = 16, v = Array.from({ length: N * N * N }, () => { const a = azar() * 6.283, z = azar() * 2 - 1, r = Math.sqrt(1 - z * z); return [Math.cos(a) * r, Math.sin(a) * r, z]; });
    const s = (t) => t * t * t * (t * (t * 6 - 15) + 10), l = (a, b, t) => a + (b - a) * t;
    return (x, y, z) => {
      const X = Math.floor(x), Y = Math.floor(y), Z = Math.floor(z), a = x - X, b = y - Y, c = z - Z, u = s(a), w = s(b), q = s(c);
      const f = (i, j, k) => { const g = v[((X + i) & 15) + N * (((Y + j) & 15) + N * ((Z + k) & 15))]; return g[0] * (a - i) + g[1] * (b - j) + g[2] * (c - k); };
      return l(l(l(f(0, 0, 0), f(1, 0, 0), u), l(f(0, 1, 0), f(1, 1, 0), u), w), l(l(f(0, 0, 1), f(1, 0, 1), u), l(f(0, 1, 1), f(1, 1, 1), u), w), q);
    };
  }
  const ruido = crearRuido();

  function pliegue(x, y, z) {
    const E = 2.15, a = ruido(x * 1.3 + 7, y * 1.3, z * 1.3), b = ruido(x * 1.3, y * 1.3 + 7, z * 1.3), n = ruido(x * E + a * 1.7, y * E + b * 1.7, z * E + a * 1.2), m = ruido(x * E + b * 1.5 + 5, y * E + a * 1.5 + 5, z * E + 5);
    return Math.min(1, Math.min(Math.abs(n) * 6.5, Math.abs(m) * 7.5 + 0.12)) ** 0.62;
  }

  const material = materialTejido();
  function materialTejido() {
    return new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } }, vertexColors: true, side: THREE.DoubleSide,
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; varying float vH; void main() { vP = position; vH = color.r; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying float vH;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV); if (dot(n, v) < 0.0) n = -n;
          float dif = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.35) / 1.35, 0.0), h = smoothstep(0.1, 0.95, vH), f = 0.035 + 0.9 * pow(1.0 - max(dot(n, v), 0.0), 5.0);
          vec3 c = mix(vec3(0.16, 0.022, 0.035), vec3(0.72, 0.36, 0.34), h) * (0.94 + 0.08 * snoise(vP * 8.0));
          vec3 luz = c * (vec3(1.35, 1.25, 1.18) * dif + vec3(0.22, 0.22, 0.3)) * mix(0.55, 1.0, h) + vec3(0.35, 0.05, 0.04) * pow(1.0 - max(dot(n, v), 0.0), 2.5) * 0.4;
          float onda = snoise(vP * 1.1 + vec3(0.0, -uT * 0.45, uT * 0.3)), corriente = pow(1.0 - h, 3.2) * smoothstep(0.05, 0.75, onda) * (0.7 + 0.3 * sin(uT * 7.0 + vP.z * 9.0 + vP.y * 7.0));
          gl_FragColor = vec4(luz + estudio(reflect(-v, n), 0.12) * f * h * 0.9 + vec3(0.15, 0.85, 1.9) * corriente * 2.2, 1.0);
        }`,
    });
  }

  function moldear(g, forma) {
    const p = g.attributes.position, c = new Float32Array(p.count * 3);
    for (let i = 0; i < p.count; i++) { const [x, y, z, h] = forma(p.getX(i), p.getY(i), p.getZ(i)); p.setXYZ(i, x, y, z); c[i * 3] = c[i * 3 + 1] = c[i * 3 + 2] = h; }
    g.setAttribute("color", new THREE.BufferAttribute(c, 3)); g.computeVertexNormals();
    return new THREE.Mesh(g, material);
  }

  function crearHemisferios() {
    const grupo = new THREE.Group();
    for (const s of [1, -1]) grupo.add(moldear(new THREE.SphereGeometry(1, 300, 200), (x, y, z) => {
      const X = 0.07 + (x > 0 ? Math.pow(x, 0.9) * 1.42 * (1 - 0.16 * Math.max(z, 0) ** 2) : x * 0.05), abajo = y < 0 ? 0.72 : 1, lobulo = 0.22 * Math.exp(-((y + 0.45) ** 2) * 9 - (z - 0.15) ** 2 * 3) * Math.max(x, 0);
      const Y = y * 1.42 * abajo - 0.1 * z * z - 0.18 * Math.max(-z, 0) * Math.max(-y, 0), Z = z * 1.98, h = pliegue(X * s * 0.95, Y * 0.95, Z * 0.95), k = 1 - 0.115 * (1 - h);
      return [(X * (x > 0 ? k : 1) + lobulo) * s, Y * k, Z * k, h];
    }));
    return grupo;
  }

  function crearCerebelo() {
    const grupo = new THREE.Group();
    for (const s of [1, -1]) {
      const m = moldear(new THREE.SphereGeometry(1, 120, 160), (x, y, z) => { const lam = 0.5 + 0.5 * Math.sin((y + 0.13 * z * z + 0.05 * ruido(x * 3, y * 3, z * 3)) * 40), h = Math.pow(lam, 0.6), k = 1 - 0.055 * (1 - h); return [x * 0.74 * k + 0.0, y * 0.52 * k, z * 0.66 * k, 0.25 + 0.75 * h]; });
      m.position.set(s * 0.52, -1.02, -1.22);
      grupo.add(m);
    }
    const curva = new THREE.CatmullRomCurve3([[0, -0.6, -0.35], [0, -1.15, -0.55], [0, -1.7, -0.72], [0, -2.35, -0.85]].map((q) => new THREE.Vector3(...q))), N = 60, K = 40, g = new THREE.TubeGeometry(curva, N, 1, K), p = g.attributes.position, c = new Float32Array(p.count * 3).fill(0.85);
    for (let i = 0; i < p.count; i++) { const u = Math.floor(i / (K + 1)) / N, o = curva.getPointAt(u), r = 0.4 - 0.2 * u + 0.13 * Math.exp(-((u - 0.28) ** 2) * 40); p.setXYZ(i, o.x + (p.getX(i) - o.x) * r, o.y + (p.getY(i) - o.y) * r, o.z + (p.getZ(i) - o.z) * r); }
    g.setAttribute("color", new THREE.BufferAttribute(c, 3)); g.computeVertexNormals();
    const tapa = new THREE.Mesh(new THREE.SphereGeometry(0.2, 32, 20).scale(1, 0.5, 1), material); tapa.position.set(0, -2.35, -0.85);
    tapa.geometry.setAttribute("color", new THREE.BufferAttribute(new Float32Array(tapa.geometry.attributes.position.count * 3).fill(0.85), 3));
    grupo.add(new THREE.Mesh(g, material), tapa);
    return grupo;
  }

  function crearSinapsis() {
    const grupo = new THREE.Group(), arcos = [], punto = (a, b) => new THREE.Vector3(Math.cos(a) * Math.cos(b) * 1.42, Math.sin(b) * 1.36, Math.sin(a) * Math.cos(b) * 1.95);
    for (let i = 0; i < 11; i++) {
      const a = azar() * 6.28, b = 0.15 + 1.1 * azar(), p = punto(a, b), q = punto(a + (azar() < 0.5 ? 1 : -1) * (0.5 + 0.7 * azar()), Math.min(1.3, Math.max(0.1, b + (azar() - 0.5) * 0.9))), m = p.clone().add(q).multiplyScalar(0.5 * (1.32 + 0.22 * azar()));
      const mat = new THREE.ShaderMaterial({
        uniforms: { uPaso: { value: 0 } },
        vertexShader: `varying float vU; void main() { vU = uv.x; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
        fragmentShader: `uniform float uPaso; varying float vU; void main() { float d = uPaso - vU; gl_FragColor = vec4(vec3(0.2, 0.8, 1.6) * (0.22 * sin(3.1416 * vU) + (d > 0.0 ? exp(-d * 9.0) : exp(d * 60.0)) * 1.6), 1.0); }`,
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      });
      grupo.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.QuadraticBezierCurve3(p, m, q), 60, 0.017, 8), mat)); arcos.push([mat, azar(), 0.35 + 0.3 * azar()]);
    }
    const N = 130, base = Array.from({ length: N }, () => [azar() * 6.28, (azar() - 0.35) * 2.4, 1.15 + 0.5 * azar(), azar()]), motas = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3), tamano: 0.05 }), pp = motas.geometry.attributes.position, c = motas.geometry.attributes.aColor;
    grupo.add(motas);
    function mover(t) {
      for (const [m, f, v] of arcos) m.uniforms.uPaso.value = ((t * v + f) % 1) * 1.7;
      base.forEach(([a, y, r, b], i) => { const k = b ** 2 * (0.3 + 0.7 * Math.sin(t * 1.6 + a * 9) ** 2), q = punto(a + t * 0.05, y * 0.5).multiplyScalar(r); pp.setXYZ(i, q.x, q.y, q.z); c.setXYZ(i, k * 0.25, k * 0.75, k * 1.2); });
      pp.needsUpdate = true; c.needsUpdate = true;
    }
    return { grupo, mover };
  }

  const cerebro = new THREE.Group(), sinapsis = crearSinapsis(), grupo = new THREE.Group();
  cerebro.add(crearHemisferios(), crearCerebelo(), sinapsis.grupo);
  cerebro.position.y = 0.4;
  const halo = M.halo({ color: 0x2a6fb0, radio: 4.1, intensidad: 0.42 });
  grupo.add(halo, cerebro);
  grupo.scale.setScalar(1.15);
  escena.add(grupo);

  return {
    actualizar(t) {
      material.uniforms.uT.value = t;
      sinapsis.mover(t);
      cerebro.rotation.set(0.05, 0.75 + t * 0.2, 0);
      cerebro.position.y = 0.4 + Math.sin(t * 0.7) * 0.05;
      halo.material.uniforms.uT.value = t;
    },
  };
}
