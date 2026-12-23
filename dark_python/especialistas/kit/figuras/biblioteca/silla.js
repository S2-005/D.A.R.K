// BASE: silla de comedor clásica de nogal: patas delanteras torneadas con puntera de latón, montantes traseros en
// sable, respaldo curvado con copete y cinco palillos, asiento tapizado en burdeos con vivo y tachuelas.
// Capas (cada una es una función):
//   viga          -> pieza de madera de sección redondeada que sigue una curva y cambia de grosor.
//   crearPatas    -> patas torneadas delante; detrás, montantes curvos que suben hasta el copete.
//   crearRespaldo -> copete arqueado, travesaño y palillos.
//   crearAsiento  -> bastidor, tapizado mullido, vivo y tachuelas de latón.
//   crearTravesanos -> unión en H entre las patas.
//   crearSuelo    -> luz cálida en el suelo con la sombra de contacto.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const nogal = (eje) => M.madera({ color: 0x7a4426, oscuro: 0x2a1108, eje, barniz: 0.45 });
  const MADERA = { x: nogal([1, 0, 0]), y: nogal([0, 1, 0]), z: nogal([0, 0, 1]) };      // según hacia dónde corre la veta
  const LATON = M.metal({ color: 0xe0b060, rugosidad: 0.18, patina: 0.25 });
  const TELA = M.solido({ color: 0x751620, rugosidad: 0.95, grano: 0.3, escala: 42, colores: true });
  const VIVO = M.solido({ color: 0x5e1018, rugosidad: 0.8 });
  const Y = 1.62, FX = 0.9, FZ = 0.88, TX = 0.76, TZ = -0.82;                             // altura del asiento; patas delanteras y traseras

  // `puntos` en coordenadas de la silla; `a` y `b`: medio ancho y medio canto (número o función de u); `lado`: hacia dónde va el ancho.
  function viga(puntos, a, b, lado, material) {
    const curva = new THREE.CatmullRomCurve3(puntos.map((q) => new THREE.Vector3(...q))), N = 48, K = 28;
    const val = (v, u) => (typeof v === "function" ? v(u) : v), L = new THREE.Vector3(...lado), pos = [], idx = [];
    const f = (x) => Math.sign(x) * Math.abs(x) ** 0.5;                                   // sección: rectángulo de cantos redondos
    const pasos = [[0, 0], [0, 0.8], ...Array.from({ length: N + 1 }, (_, i) => [i / N, 1]), [1, 0.8], [1, 0]];
    for (const [u, k] of pasos) {
      const c = curva.getPointAt(u), t = curva.getTangentAt(u), n = new THREE.Vector3().crossVectors(t, L).normalize(), s = new THREE.Vector3().crossVectors(n, t);
      for (let j = 0; j < K; j++) {
        const g = j / K * Math.PI * 2, x = f(Math.cos(g)) * val(a, u) * k, y = f(Math.sin(g)) * val(b, u) * k;
        pos.push(c.x + s.x * x + n.x * y, c.y + s.y * x + n.y * y, c.z + s.z * x + n.z * y);
      }
    }
    for (let i = 0; i < pasos.length - 1; i++) for (let j = 0; j < K; j++) {
      const p = i * K + j, q = i * K + (j + 1) % K;
      idx.push(p, q, p + K, q, q + K, p + K);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setIndex(idx);
    g.computeVertexNormals();
    return new THREE.Mesh(g, material);
  }
  function torneado(perfil, material, x, z, puntos = 220) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(puntos).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    return new THREE.Mesh(new THREE.LatheGeometry(pts, 48).translate(x, 0, z), material);
  }

  // Montante trasero: pie hacia atrás, recto en el asiento y respaldo reclinado. `u` 0 en el suelo, 1 arriba.
  const montante = (s) => [[s * TX, 0.0, TZ - 0.3], [s * TX, 0.7, TZ - 0.07], [s * TX, Y, TZ], [s * (TX + 0.02), 2.6, TZ - 0.1], [s * (TX + 0.06), 3.75, TZ - 0.42]];

  function crearPatas() {
    const grupo = new THREE.Group();
    const perfil = [[0.0, 0.1], [0.06, 0.1], [0.075, 0.24], [0.085, 0.3], [0.06, 0.34], [0.07, 0.37], [0.1, 0.62], [0.125, 0.95], [0.12, 1.04], [0.08, 1.08],
      [0.11, 1.12], [0.135, 1.17], [0.11, 1.22], [0.085, 1.25], [0.1, 1.28], [0.1, 1.33]];
    for (const s of [1, -1]) {
      grupo.add(torneado(perfil, MADERA.y, s * FX, FZ));
      grupo.add(torneado([[0.0, 0.0], [0.045, 0.0], [0.055, 0.02], [0.068, 0.17], [0.075, 0.185], [0.068, 0.2], [0.0, 0.2]], LATON, s * FX, FZ, 60));
      grupo.add(viga([[s * FX, 1.27, FZ], [s * FX, 1.4, FZ], [s * FX, Y + 0.02, FZ]], 0.13, 0.13, [1, 0, 0], MADERA.y));                // taco superior
      grupo.add(viga(montante(s), (u) => 0.085 + 0.025 * Math.sin(Math.PI * Math.min(u * 1.2, 1)), (u) => 0.1 + 0.05 * Math.sin(Math.PI * Math.min(u * 1.15, 1)), [1, 0, 0], MADERA.y));
    }
    return grupo;
  }

  const zRespaldo = (y) => TZ - 0.1 * Math.max(0, (y - Y) / 1) - 0.115 * Math.max(0, y - 2.6);      // reclinación aproximada del respaldo
  function crearRespaldo() {
    const grupo = new THREE.Group();
    const arco = (y, comba, sube, w) => [-1, -0.5, 0, 0.5, 1].map((u) => [u * w, y + sube * (1 - u * u), zRespaldo(y) - comba * (1 - u * u)]);
    // Copete: más alto en el centro, con las puntas vueltas.
    grupo.add(viga(arco(3.72, 0.2, 0.17, 0.98), 0.066, (u) => 0.2 + 0.06 * Math.sin(Math.PI * u) - 0.05 * Math.abs(2 * u - 1) ** 8, [0, 0, 1], MADERA.x));
    grupo.add(viga(arco(2.05, 0.12, 0.05, TX + 0.02), 0.05, 0.085, [0, 0, 1], MADERA.x));
    for (let k = -2; k <= 2; k++) {
      const u = k / 2.9, b = (1 - u * u), x = k * 0.27;
      const pts = [[x * 0.92, 2.06 + 0.05 * b, zRespaldo(2.05) - 0.12 * b], [x, 2.7, zRespaldo(2.7) - 0.2 * b], [x * 1.05, 3.62 + 0.15 * b, zRespaldo(3.65) - 0.2 * b]];
      grupo.add(viga(pts, (v) => 0.034 + 0.04 * Math.sin(Math.PI * v), 0.026, [1, 0, 0], MADERA.y));
    }
    return grupo;
  }

  // Contorno del asiento: trapecio de esquinas redondas. `g` 0..2π, `m` margen hacia dentro.
  function contorno(g, m = 0) {
    const f = (x) => Math.sign(x) * Math.abs(x) ** 0.36, z = f(Math.sin(g)), x = f(Math.cos(g));
    return [x * (0.92 + 0.11 * z - m), z * (1.0 - m) + 0.03];
  }

  function crearAsiento() {
    const grupo = new THREE.Group(), y = Y - 0.12;
    grupo.add(viga([[-FX + 0.05, y, FZ + 0.03], [0, y, FZ + 0.06], [FX - 0.05, y, FZ + 0.03]], 0.045, (u) => 0.15 - 0.045 * Math.sin(Math.PI * u) ** 2, [0, 0, 1], MADERA.x));
    grupo.add(viga([[-TX, y, TZ], [0, y, TZ], [TX, y, TZ]], 0.045, 0.14, [0, 0, 1], MADERA.x));
    for (const s of [1, -1]) grupo.add(viga([[s * FX, y, FZ], [s * (FX + TX) / 2, y, 0], [s * TX, y, TZ]], 0.045, 0.14, [1, 0, 0], MADERA.z));
    // Tapizado: anillos concéntricos que suben formando el mullido, con cuatro capitonés suaves.
    const NA = 140, NR = 44, pos = [], col = [], idx = [];
    for (let i = 0; i <= NR; i++) for (let j = 0; j < NA; j++) {
      const r = i / NR, [cx, cz] = contorno(j / NA * Math.PI * 2), x = cx * r, z = cz * r + 0.03 * (1 - r);
      let alto = 0.27 * (1 - r ** 5) ** 0.5, sombra = 0.72 + 0.28 * Math.min(1, (1 - r) * 5);
      for (const bx of [-0.36, 0.36]) for (const bz of [-0.33, 0.42]) {
        const d = Math.hypot(x - bx, z - bz);
        alto -= 0.085 * Math.exp(-d * d * 42) + 0.03 * Math.exp(-d * d * 9);
        sombra -= 0.5 * Math.exp(-d * d * 130);
      }
      pos.push(x, Y + 0.03 + alto, z); col.push(sombra, sombra, sombra);
      if (i < NR) { const p = i * NA + j, q = i * NA + (j + 1) % NA; idx.push(p, p + NA, q, q, p + NA, q + NA); }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
    g.setIndex(idx); g.computeVertexNormals();
    grupo.add(new THREE.Mesh(g, TELA));
    for (const bx of [-0.36, 0.36]) for (const bz of [-0.33, 0.42]) {
      const boton = new THREE.Mesh(new THREE.SphereGeometry(0.05, 24, 12).scale(1, 0.45, 1), VIVO);
      boton.position.set(bx, Y + 0.205, bz);
      grupo.add(boton);
    }
    const borde = Array.from({ length: 120 }, (_, j) => { const [x, z] = contorno(j / 120 * Math.PI * 2); return new THREE.Vector3(x, Y + 0.045, z); });
    grupo.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(borde, true), 260, 0.03, 10, true), VIVO));
    // Tachuelas a distancia constante por el canto.
    const linea = new THREE.CatmullRomCurve3(borde, true), N = 84, tachuelas = new THREE.InstancedMesh(new THREE.SphereGeometry(0.026, 16, 10), LATON, N), m = new THREE.Matrix4();
    for (let k = 0; k < N; k++) { const c = linea.getPointAt(k / N); tachuelas.setMatrixAt(k, m.makeTranslation(c.x * 1.018, Y - 0.005, (c.z - 0.03) * 1.018 + 0.03)); }
    grupo.add(tachuelas);
    return grupo;
  }

  function crearTravesanos() {
    const grupo = new THREE.Group(), y = 0.62, grueso = (u) => 0.036 + 0.026 * Math.sin(Math.PI * u) ** 2;
    for (const s of [1, -1]) grupo.add(viga([[s * FX, y, FZ], [s * (FX + TX) / 2, y, 0], [s * TX, y, TZ - 0.09]], grueso, grueso, [1, 0, 0], MADERA.z));
    grupo.add(viga([[-(FX + TX) / 2, y, 0.05], [0, y, 0.05], [(FX + TX) / 2, y, 0.05]], grueso, grueso, [0, 0, 1], MADERA.x));
    return grupo;
  }

  function crearSuelo() {
    const patas = [[FX, FZ], [-FX, FZ], [TX, TZ - 0.3], [-TX, TZ - 0.3]].map((q) => new THREE.Vector2(...q));
    const material = new THREE.ShaderMaterial({
      uniforms: { uPatas: { value: patas } },
      vertexShader: `varying vec2 vXZ; void main() { vXZ = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL}
        uniform vec2 uPatas[4]; varying vec2 vXZ;
        void main() {
          float r = length(vXZ), l = exp(-r * r * 0.42) * (0.9 + 0.12 * snoise(vec3(vXZ * vec2(1.2, 9.0), 1.0)));
          float sombra = 0.62 * exp(-dot(vXZ, vXZ) * 0.75);
          for (int i = 0; i < 4; i++) { float d = length(vXZ - uPatas[i]); sombra = max(sombra, exp(-d * d * 30.0)); }
          gl_FragColor = vec4(vec3(0.5, 0.28, 0.13) * l * (1.0 - sombra) * (1.0 - smoothstep(2.2, 3.1, r)), 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    return new THREE.Mesh(new THREE.PlaneGeometry(6.4, 6.4).rotateX(-Math.PI / 2), material);
  }

  const silla = new THREE.Group();
  silla.add(crearSuelo(), crearPatas(), crearRespaldo(), crearAsiento(), crearTravesanos());
  silla.scale.setScalar(1.18);
  silla.position.y = -2.4;
  const halo = M.halo({ color: 0x9a5a2a, radio: 4.8, intensidad: 0.3 }), grupo = new THREE.Group();
  grupo.add(halo, silla);
  grupo.rotation.x = 0.06;
  escena.add(grupo);

  return {
    actualizar(t) {
      silla.rotation.y = -0.6 + t * 0.2;
      halo.material.uniforms.uT.value = t;
    },
  };
}
