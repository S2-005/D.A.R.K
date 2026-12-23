// BASE: monstera en maceta de barro con plato: hojas grandes acorazonadas con sus cortes, nervio central y nervios
// laterales, translúcidas; tallos que arquean, un brote nuevo enrollado, tierra con piedrecitas y motas de luz.
// Capas (cada una es una función):
//   geometriaHoja -> hoja unitaria: contorno de corazón, cortes entre nervios (CORTES) y caída hacia la punta.
//   torneado      -> perfil [radio, y] suavizado y girado alrededor del eje vertical.
//   crearMaceta   -> maceta, tierra, piedras y plato.
//   crearTallos   -> tallos curvos con la hoja en su extremo; las de fuera caen más.
//   crearBrote    -> hoja nueva todavía enrollada.
//   crearMotas    -> polvo luminoso que flota.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 71;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const CORTES = 6, Y_TIERRA = 1.62;
  const HOJA = M.hoja({ base: 0x2c6a30, medio: 0x25662f, punta: 0x4b9440, nervio: 0xa8d68a, ramas: CORTES, brillo: 1 });
  const TALLO = M.solido({ color: 0x4d8a3c, rugosidad: 0.5 });
  const suave = (a, b, x) => { const k = Math.min(1, Math.max(0, (x - a) / (b - a))); return k * k * (3 - 2 * k); };

  // Mide 1 de largo hacia +Y, con el haz hacia +Z. `hondo` 0..1: profundidad de los cortes (0 = hoja joven, entera).
  function geometriaHoja(hondo) {
    const g = new THREE.PlaneGeometry(1, 1, 18, 126), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const u = p.getX(i) * 2, v = p.getY(i) + 0.5, b = Math.abs(u);
      const corte = Math.abs(Math.cos(Math.PI * v * CORTES)) ** 16 * suave(0.12, 0.2, v) * suave(0.93, 0.8, v) * hondo;
      const ancho = 0.5 * Math.sin(Math.PI * v ** 0.54) ** 0.6 * (1 - corte);
      let y = v + 0.24 * b * ancho * 2 * (1 - v) - 0.2 * b ** 1.5 * (1 - v) ** 5, z = 0.1 * b - 0.16 * b * b + 0.018 * Math.cos(2 * Math.PI * v * CORTES) * b;
      const a = 0.42 * y * Math.max(y, 0);                                      // la punta se vence por su peso
      p.setXYZ(i, u * ancho, y * (1 - a * a / 6) + z * Math.sin(a), z * Math.cos(a) - y * a * 0.5);
    }
    g.computeVertexNormals();
    return g;
  }

  function torneado(perfil, material, puntos = 160) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(puntos).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    const g = new THREE.LatheGeometry(pts, 96), p = g.attributes.position, c = [];
    for (let i = 0; i < p.count; i++) {                                          // manchas de cal y humedad del barro usado
      const y = p.getY(i), a = Math.atan2(p.getZ(i), p.getX(i)), onda = 0.06 * Math.sin(a * 3 + 1) + 0.04 * Math.sin(a * 7);
      const cal = Math.exp(-(((y - 0.42 - onda) / 0.1) ** 2)) * 0.28, k = 0.9 + 0.1 * suave(0.1, 0.9, y);
      c.push(k + cal, k + cal * 1.7, k + cal * 2.3);
    }
    g.setAttribute("color", new THREE.Float32BufferAttribute(c, 3));
    return new THREE.Mesh(g, material);
  }

  function crearMaceta() {
    const grupo = new THREE.Group(), barro = M.solido({ color: 0xa8502c, rugosidad: 0.95, grano: 0.5, escala: 16, colores: true });
    grupo.add(torneado([[0, 0.1], [0.8, 0.1], [0.86, 0.13], [0.9, 0.2], [1.0, 0.6], [1.1, 1.08], [1.13, 1.2], [1.14, 1.23], [1.25, 1.25], [1.29, 1.3], [1.31, 1.5], [1.33, 1.7], [1.31, 1.78], [1.24, 1.79], [1.18, 1.74], [1.15, 1.5]], barro));
    grupo.add(torneado([[0, 0], [1.05, 0], [1.2, 0.03], [1.42, 0.17], [1.47, 0.23], [1.43, 0.255], [1.38, 0.22], [1.2, 0.09], [0, 0.08]], barro));
    // Tierra: disco con relieve, más alto junto a los tallos.
    const g = new THREE.RingGeometry(0.001, 1.19, 72, 26).rotateX(-Math.PI / 2), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const r = Math.hypot(p.getX(i), p.getZ(i)); p.setY(i, Y_TIERRA + 0.12 * Math.exp(-r * r * 3) + (azar() - 0.5) * 0.045); }
    g.computeVertexNormals();
    grupo.add(new THREE.Mesh(g, M.solido({ color: 0x3a261a, rugosidad: 1, grano: 0.7, escala: 20 })));
    const N = 70, piedras = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 1), M.solido({ color: 0x8a7a68, rugosidad: 0.8, grano: 0.3 }), N), m = new THREE.Matrix4(), q = new THREE.Quaternion();
    for (let i = 0; i < N; i++) {
      const a = azar() * 6.28, r = 0.3 + 0.83 * Math.sqrt(azar()), s = 0.025 + 0.045 * azar();
      q.setFromEuler(new THREE.Euler(azar() * 3, azar() * 3, 0));
      piedras.setMatrixAt(i, m.compose(new THREE.Vector3(Math.cos(a) * r, Y_TIERRA + 0.12 * Math.exp(-r * r * 3) + 0.01, Math.sin(a) * r), q, new THREE.Vector3(s, s * 0.7, s * 1.2)));
    }
    grupo.add(piedras);
    return grupo;
  }

  function tubo(curva, r0, r1, material) {
    const N = 40, g = new THREE.TubeGeometry(curva, N, 1, 14, false), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const u = Math.floor(i / 15) / N, c = curva.getPointAt(u), r = r0 + (r1 - r0) * u;
      p.setXYZ(i, c.x + (p.getX(i) - c.x) * r, c.y + (p.getY(i) - c.y) * r, c.z + (p.getZ(i) - c.z) * r);
    }
    g.computeVertexNormals();
    return new THREE.Mesh(g, material);
  }

  // Cada hoja: [ángulo, distancia al centro, altura, tamaño, caída (rad), cortes 0/1].
  const HOJAS = [
    [0.5, 1.35, 1.45, 1.6, 0.5, 1], [1.75, 1.2, 1.7, 1.7, 0.62, 1], [3.0, 1.4, 1.4, 1.6, 0.5, 1], [4.25, 1.3, 1.75, 1.7, 0.55, 1], [5.45, 1.4, 1.3, 1.5, 0.5, 1],
    [1.1, 0.6, 2.6, 1.55, 0.72, 1], [2.55, 0.8, 2.45, 1.55, 0.5, 1], [4.8, 0.7, 2.9, 1.55, 0.35, 1], [6.0, 0.9, 2.3, 1.35, 0.45, 0], [3.75, 0.5, 3.1, 1.1, 0.4, 0],
  ];

  function crearTallos() {
    const grupo = new THREE.Group(), hojas = [], cortada = geometriaHoja(0.62), joven = geometriaHoja(0);
    HOJAS.forEach(([a, r, h, largo, cae, corte], i) => {
      const dir = new THREE.Vector3(Math.cos(a), 0, Math.sin(a)), en = (k, y) => dir.clone().multiplyScalar(k).setY(Y_TIERRA + y);
      const curva = new THREE.CatmullRomCurve3([en(0.13, 0), en(0.16 + r * 0.12, h * 0.4), en(r * 0.42, h * 0.82), en(r * 0.8, h * 1.0), en(r, h * 0.98)]);
      grupo.add(tubo(curva, 0.052, 0.03, TALLO));
      const eje = dir.clone().multiplyScalar(Math.cos(cae)).setY(-Math.sin(cae)), haz = dir.clone().multiplyScalar(Math.sin(cae)).setY(Math.cos(cae));
      const pivote = new THREE.Object3D(), hoja = new THREE.Mesh(corte ? cortada : joven, HOJA);
      const q = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(new THREE.Vector3().crossVectors(eje, haz), eje, haz));
      pivote.position.copy(en(r, h * 0.98)); pivote.quaternion.copy(q);
      hoja.scale.set(largo * 0.98, largo, largo);
      hoja.position.y = -0.04;
      hoja.rotation.y = (azar() - 0.5) * 0.4;
      pivote.add(hoja);
      grupo.add(pivote);
      hojas.push({ pivote, q, fase: i * 1.7 });
    });
    return { grupo, hojas };
  }

  function crearBrote() {
    const curva = new THREE.CatmullRomCurve3([[0, 0, 0.05], [0.05, 1.3, 0.12], [0.02, 2.3, 0.2]].map(([x, y, z]) => new THREE.Vector3(x, Y_TIERRA + y, z)));
    const grupo = new THREE.Group(), g = new THREE.CylinderGeometry(0.012, 0.07, 1.0, 28, 30, true), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {                                          // cucurucho con la espiral de la hoja enrollada
      const y = p.getY(i) + 0.5, a = Math.atan2(p.getZ(i), p.getX(i)), k = (1 + 0.28 * (((a + y * 9) / 6.283 % 1 + 1) % 1)) * (0.6 + 1.5 * Math.sin(Math.PI * Math.min(1, y * 0.8 + 0.12)));
      p.setXYZ(i, p.getX(i) * k + y * y * 0.1, y, p.getZ(i) * k);
    }
    g.computeVertexNormals();
    const punta = new THREE.Mesh(g, M.solido({ color: 0x8cbf52, rugosidad: 0.4 }));
    punta.position.copy(curva.getPointAt(1));
    grupo.add(tubo(curva, 0.045, 0.04, TALLO), punta);
    return grupo;
  }

  function crearMotas() {
    const N = 60, base = [], colores = [];
    for (let i = 0; i < N; i++) { base.push([(azar() - 0.5) * 6, 1 + azar() * 4.6, (azar() - 0.5) * 4, azar() * 6.28]); const b = 0.2 + 0.6 * azar() ** 2; colores.push(b * 0.75, b, b * 0.5); }
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores, tamano: 0.055 }), p = puntos.geometry.attributes.position;
    puntos.frustumCulled = false;
    function mover(t) {
      base.forEach(([x, y, z, f], i) => p.setXYZ(i, x + Math.sin(t * 0.3 + f) * 0.35, y + Math.sin(t * 0.25 + f * 2) * 0.3, z + Math.cos(t * 0.3 + f) * 0.35));
      p.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const planta = new THREE.Group(), tallos = crearTallos(), motas = crearMotas(), mata = new THREE.Group();
  mata.add(tallos.grupo, crearBrote());
  planta.add(crearMaceta(), mata, motas.puntos);
  planta.scale.setScalar(1.08);
  planta.position.y = -2.85;
  const halo = M.halo({ color: 0x3f8a4a, radio: 4.7, intensidad: 0.32 }), grupo = new THREE.Group();
  grupo.add(halo, planta);
  grupo.rotation.x = 0.1;
  escena.add(grupo);

  const giro = new THREE.Euler(), qa = new THREE.Quaternion();
  return {
    actualizar(t) {
      for (const h of tallos.hojas) {
        giro.set(Math.sin(t * 0.9 + h.fase) * 0.05, Math.sin(t * 0.7 + h.fase * 2) * 0.05, Math.sin(t * 0.8 + h.fase * 3) * 0.03);
        h.pivote.quaternion.copy(h.q).multiply(qa.setFromEuler(giro));
      }
      mata.rotation.z = Math.sin(t * 0.5) * 0.015;
      motas.mover(t);
      halo.material.uniforms.uT.value = t;
      planta.rotation.y = t * 0.16;
    },
  };
}
