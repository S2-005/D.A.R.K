// BASE: flor de loto rosa sobre su tallo: pétalos acopados en espiral que se abren de dentro hacia fuera, translúcidos
// y con vetas, corona de estambres dorados, gotas de rocío, dos hojas y polen flotando. Los pétalos respiran.
// Capas (cada una es una función):
//   crearPetalo   -> lámina que nace en la base, se curva hacia fuera y se acopa; sirve para pétalos, sépalos y hojas.
//   crearCorola   -> todos los pétalos en espiral áurea: los de fuera grandes y abiertos, los de dentro cerrados.
//   crearCentro   -> receptáculo y estambres con sus anteras.
//   crearTallo    -> tallo afinado, sépalos y hojas.
//   crearPolen    -> motas doradas que flotan.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 19;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const ORO = Math.PI * (3 - Math.sqrt(5)), mezcla = (a, b, k) => a + (b - a) * k;
  const PETALO = M.hoja({ base: 0xf6dfae, medio: 0xe98db4, punta: 0xc21f6e });
  const HOJA = M.hoja({ base: 0x1f4a22, medio: 0x3c7d38, punta: 0x6fae4c, nervio: 0xb9dd93, ramas: 7, brillo: 0.8 });
  const SEPALO = M.hoja({ base: 0x3c6e30, medio: 0x5f9145, punta: 0xb0567a });

  // Punto de la lámina. `u` -1..1 de borde a borde, `v` 0..1 de base a punta. Crece hacia +Y y se vence hacia +Z:
  // `abre` es la inclinación al nacer y `curva` lo que se dobla hasta la punta; `copa` levanta los bordes.
  function punto(d, u, v) {
    const ancho = d.ancho / 2 * Math.sin(Math.PI * v ** d.panza) ** 0.72;
    let y = 0, z = 0;
    const N = 14;
    for (let k = 0; k < N; k++) { const a = d.abre + d.curva * (k + 0.5) / N * v; y += Math.cos(a) * d.largo * v / N; z += Math.sin(a) * d.largo * v / N; }
    const a = d.abre + d.curva * v, sube = d.copa * u * u * ancho + 0.025 * Math.sin(u * 4 + v * 9 + d.fase) * v * Math.abs(u);
    return new THREE.Vector3(u * ancho * (1 - 0.18 * d.copa * u * u), y + Math.sin(a) * sube, z - Math.cos(a) * sube);
  }
  function crearPetalo(d, material) {
    const g = new THREE.PlaneGeometry(1, 1, 16, 26), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const q = punto(d, p.getX(i) * 2, p.getY(i) + 0.5); p.setXYZ(i, q.x, q.y, q.z); }
    g.computeVertexNormals();
    return new THREE.Mesh(g, material);
  }

  function crearCorola() {
    const grupo = new THREE.Group(), petalos = [], N = 26;
    const rocio = M.solido({ color: 0xaebfd0, rugosidad: 0.02 });
    for (let i = 0; i < N; i++) {
      const k = i / (N - 1);                                                    // 0 = fuera, 1 = dentro
      const d = { largo: mezcla(2.15, 1.2, k) * (0.94 + 0.12 * azar()), ancho: mezcla(1.12, 0.72, k), panza: 0.78, abre: mezcla(1.3, 0.5, k ** 0.9) + (azar() - 0.5) * 0.12,
                  curva: mezcla(0.05, -0.42, k), copa: mezcla(0.42, 0.75, k), fase: azar() * 6.28 };
      const malla = crearPetalo(d, PETALO), pivote = new THREE.Object3D();
      pivote.rotation.y = i * ORO;
      malla.position.set(0, -0.12 + 0.16 * k, mezcla(0.2, 0.36, k));
      pivote.add(malla);
      grupo.add(pivote);
      petalos.push({ malla, fase: azar() * 6.28, amplitud: mezcla(0.05, 0.03, k) });
      if (i % 3 === 0 && k < 0.7) for (let j = 0; j < 3; j++) {                 // gotas de rocío
        const gota = new THREE.Mesh(new THREE.SphereGeometry(0.022 + 0.026 * azar(), 16, 12), rocio);
        gota.position.copy(punto(d, (azar() - 0.5) * 1.1, 0.5 + 0.38 * azar()));
        malla.add(gota);
      }
    }
    return { grupo, petalos };
  }

  function crearCentro() {
    const grupo = new THREE.Group(), N = 150;
    const perfil = [[0, 0.36], [0.2, 0.36], [0.25, 0.32], [0.2, 0.1], [0.1, -0.12]].map((q) => new THREE.Vector2(...q));
    grupo.add(new THREE.Mesh(new THREE.LatheGeometry(new THREE.SplineCurve(perfil).getPoints(40).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y)), 40), M.solido({ color: 0xa9a432, rugosidad: 0.6 })));
    const hilos = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.007, 0.011, 1, 6).translate(0, 0.5, 0), M.solido({ color: 0xc99a2e, rugosidad: 0.6 }), N);
    const anteras = new THREE.InstancedMesh(new THREE.CapsuleGeometry(0.021, 0.055, 4, 10), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.15, 0.62, 0.12) }), N);
    const semillas = new THREE.InstancedMesh(new THREE.SphereGeometry(0.026, 12, 8), M.solido({ color: 0x5d6b1c, rugosidad: 0.5 }), 13);
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), arriba = new THREE.Vector3(0, 1, 0), uno = new THREE.Vector3(1, 1, 1);
    for (let i = 0; i < N; i++) {
      const a = i * ORO, k = i / N, largo = 0.5 + 0.22 * azar(), dir = new THREE.Vector3(Math.cos(a) * (0.35 + 0.65 * k), 1, Math.sin(a) * (0.35 + 0.65 * k)).normalize();
      const pie = new THREE.Vector3(Math.cos(a) * 0.2, 0.05, Math.sin(a) * 0.2);
      q.setFromUnitVectors(arriba, dir);
      hilos.setMatrixAt(i, m.compose(pie, q, new THREE.Vector3(1, largo, 1)));
      anteras.setMatrixAt(i, m.compose(pie.addScaledVector(dir, largo), q, uno));
    }
    for (let i = 0; i < 13; i++) { const r = 0.048 * Math.sqrt(i) , a = i * ORO; semillas.setMatrixAt(i, m.makeTranslation(r * Math.cos(a), 0.36, r * Math.sin(a))); }
    grupo.add(hilos, anteras, semillas);
    return grupo;
  }

  function crearTallo() {
    const grupo = new THREE.Group();
    const curva = new THREE.CatmullRomCurve3([[0, 0.02, 0], [0.02, -0.5, -0.12], [0.16, -1.6, -0.2], [-0.02, -2.9, -0.05], [-0.12, -3.9, 0.05]].map((q) => new THREE.Vector3(...q)));
    const g = new THREE.TubeGeometry(curva, 90, 1, 20, false), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {                                          // se ensancha junto a la flor y en el pie
      const u = Math.floor(i / 21) / 90, c = curva.getPointAt(u), r = 0.062 + 0.12 * Math.exp(-u * 16) + 0.025 * u;
      p.setXYZ(i, c.x + (p.getX(i) - c.x) * r, c.y + (p.getY(i) - c.y) * r, c.z + (p.getZ(i) - c.z) * r);
    }
    g.computeVertexNormals();
    grupo.add(new THREE.Mesh(g, M.solido({ color: 0x3f7a34, rugosidad: 0.55, grano: 0.2 })));
    for (const [u, giro, largo, abre] of [[0.5, 1.15, 1.75, 0.75], [0.72, -1.5, 1.95, 0.65]]) {
      const hoja = crearPetalo({ largo, ancho: 0.82, panza: 0.72, abre, curva: 1.15, copa: 0.3, fase: giro }, HOJA), pivote = new THREE.Object3D();
      pivote.position.copy(curva.getPointAt(u));
      pivote.rotation.y = giro;
      pivote.add(hoja);
      grupo.add(pivote);
    }
    return grupo;
  }

  function crearSepalos() {
    const grupo = new THREE.Group();
    for (let i = 0; i < 6; i++) {
      const s = crearPetalo({ largo: 1.25, ancho: 0.62, panza: 0.7, abre: 1.62, curva: 0.35, copa: 0.3, fase: i }, SEPALO), pivote = new THREE.Object3D();
      s.position.set(0, -0.14, 0.08);
      pivote.rotation.y = i * Math.PI / 3 + 0.3;
      pivote.add(s);
      grupo.add(pivote);
    }
    return grupo;
  }

  function crearPolen() {
    const N = 80, base = [], colores = [];
    for (let i = 0; i < N; i++) { base.push([(azar() - 0.5) * 6, azar(), (azar() - 0.5) * 4, azar() * 6.28]); const b = 0.25 + 0.75 * azar() ** 2; colores.push(b, b * 0.72, b * 0.35); }
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores, tamano: 0.06 }), p = puntos.geometry.attributes.position;
    puntos.frustumCulled = false;
    function mover(t) {
      base.forEach(([x, y, z, f], i) => p.setXYZ(i, x + Math.sin(t * 0.4 + f) * 0.35, ((y + t * 0.02) % 1) * 6 - 2.6, z + Math.cos(t * 0.35 + f) * 0.35));
      p.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const corola = crearCorola(), cabeza = new THREE.Group(), flor = new THREE.Group(), polen = crearPolen();
  cabeza.add(corola.grupo, crearCentro(), crearSepalos());
  cabeza.rotation.x = 0.88;
  flor.add(cabeza, crearTallo());
  flor.position.y = 0.95;
  const halo = M.halo({ color: 0xb23a78, radio: 4.6, intensidad: 0.36 }), grupo = new THREE.Group();
  grupo.add(halo, flor, polen.puntos);
  grupo.scale.setScalar(1.05);
  escena.add(grupo);

  return {
    actualizar(t) {
      for (const p of corola.petalos) p.malla.rotation.x = p.amplitud * (Math.sin(t * 0.7 + p.fase * 0.25) + 0.3 * Math.sin(t * 1.7 + p.fase));
      cabeza.rotation.y = t * 0.12;
      cabeza.rotation.x = 0.88 + Math.sin(t * 0.5) * 0.05;
      flor.rotation.set(0, Math.sin(t * 0.25) * 0.4, Math.sin(t * 0.45) * 0.035);
      halo.material.uniforms.uT.value = t;
      polen.mover(t);
    },
  };
}
