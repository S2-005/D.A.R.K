// BASE: llave antigua de latón: anilla con filigrana de volutas en trébol y una gema granate, collares torneados,
// tramo de caña retorcida y paletón calado con sus guardas. Flota girando sobre sí misma entre polvo dorado.
// Capas (cada una es una función):
//   rizo         -> tubo que se afina a lo largo de una curva; con él se dibujan las volutas.
//   crearAnilla  -> aros, perlas, volutas (VOLUTAS por vuelta), gema engastada y remate.
//   crearCana    -> caña de una pieza: collares, tramo retorcido y punta.
//   crearPaleton -> placa con dientes y calados, y su refuerzo.
//   crearPolvo   -> motas doradas que centellean.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 88;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const LATON = M.metal({ color: 0xd8a24a, rugosidad: 0.15, patina: 0.28 });
  const OSCURO = M.metal({ color: 0x9a6a2a, rugosidad: 0.32, patina: 0.6 });
  const R = 0.98, VOLUTAS = 3;

  function rizo(puntos, r0, r1, material) {
    const curva = new THREE.CatmullRomCurve3(puntos), N = 90, K = 16, g = new THREE.TubeGeometry(curva, N, 1, K, false), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const u = Math.floor(i / (K + 1)) / N, c = curva.getPointAt(u), r = r0 + (r1 - r0) * u;
      p.setXYZ(i, c.x + (p.getX(i) - c.x) * r, c.y + (p.getY(i) - c.y) * r, c.z + (p.getZ(i) - c.z) * r * 1.15);
    }
    g.computeVertexNormals();
    return new THREE.Mesh(g, material);
  }
  function pieza(padre, geometria, material, x = 0, y = 0, z = 0) {
    const m = new THREE.Mesh(geometria, material);
    m.position.set(x, y, z);
    padre.add(m);
    return m;
  }

  function crearAnilla() {
    const grupo = new THREE.Group();
    pieza(grupo, new THREE.TorusGeometry(R, 0.095, 28, 140), LATON);
    pieza(grupo, new THREE.TorusGeometry(R - 0.135, 0.032, 16, 140), OSCURO);
    const N = 62, perlas = new THREE.InstancedMesh(new THREE.SphereGeometry(0.042, 18, 14), LATON, N), m = new THREE.Matrix4();
    for (let i = 0; i < N; i++) { const a = i / N * Math.PI * 2; perlas.setMatrixAt(i, m.makeTranslation(Math.cos(a) * (R + 0.09), Math.sin(a) * (R + 0.09), 0)); }
    grupo.add(perlas);
    // Voluta: arranca recta desde el centro y se enrolla cada vez más.
    for (let k = 0; k < VOLUTAS; k++) for (const s of [1, -1]) {
      const pts = [], PASOS = 60, LARGO = 1.42;
      let x = 0.035, y = 0.2;
      for (let i = 0; i <= PASOS; i++) {
        pts.push(new THREE.Vector3(s * x, y, 0));
        const u = i / PASOS, rumbo = 0.12 + 7.6 * u ** 2.1;
        x += Math.sin(rumbo) * LARGO / PASOS; y += Math.cos(rumbo) * LARGO / PASOS;
      }
      const giro = new THREE.Group();
      giro.rotation.z = k * Math.PI * 2 / VOLUTAS;
      giro.add(rizo(pts, 0.052, 0.03, LATON));
      pieza(giro, new THREE.SphereGeometry(0.062, 20, 16), LATON, pts[PASOS].x, pts[PASOS].y, 0);
      if (s > 0) { pieza(giro, new THREE.SphereGeometry(0.05, 18, 14), LATON, 0, 0.8, 0); pieza(giro, new THREE.CapsuleGeometry(0.035, 0.6, 8, 14), LATON, 0, -0.54, 0); }
      grupo.add(giro);
    }
    // Gema tallada en su engaste, por las dos caras.
    pieza(grupo, new THREE.TorusGeometry(0.2, 0.045, 18, 60), LATON);
    const gema = new THREE.SphereGeometry(0.19, 10, 6).scale(1, 0.72, 1).rotateX(Math.PI / 2).toNonIndexed();
    gema.computeVertexNormals();
    pieza(grupo, gema, M.metal({ color: 0xd01238, rugosidad: 0.03, patina: 0 }));
    const remate = [[0, 0.3], [0.05, 0.27], [0.075, 0.2], [0.04, 0.13], [0.1, 0.08], [0.11, 0.03], [0.06, 0]].map((q) => new THREE.Vector2(...q));
    pieza(grupo, new THREE.LatheGeometry(new THREE.SplineCurve(remate).getPoints(50).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y)), 32), LATON, 0, R + 0.06, 0);
    return grupo;
  }

  function crearCana() {
    const perfil = [[0.06, -0.98], [0.2, -1.02], [0.23, -1.08], [0.21, -1.14], [0.12, -1.18], [0.11, -1.24], [0.16, -1.31], [0.21, -1.42], [0.16, -1.53], [0.11, -1.59], [0.12, -1.63], [0.19, -1.66], [0.19, -1.71], [0.12, -1.75], [0.11, -1.8],
      [0.11, -2.45], [0.12, -2.49], [0.165, -2.52], [0.165, -2.58], [0.12, -2.61], [0.105, -2.66], [0.105, -3.2], [0.105, -3.95], [0.13, -3.98], [0.15, -4.04], [0.13, -4.1], [0.09, -4.13], [0.08, -4.2], [0.05, -4.26], [0, -4.28]];
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(520).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    const g = new THREE.LatheGeometry(pts, 64), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {                                          // tramo retorcido entre collares
      const y = p.getY(i), k = Math.max(0, 1 - Math.abs((y + 2.125) / 0.32) ** 8);
      const f = 1 + 0.2 * k * Math.cos(4 * Math.atan2(p.getZ(i), p.getX(i)) + y * 15);
      p.setX(i, p.getX(i) * f); p.setZ(i, p.getZ(i) * f);
    }
    g.computeVertexNormals();
    return new THREE.Mesh(g, LATON);
  }

  function crearPaleton() {
    const grupo = new THREE.Group(), s = new THREE.Shape();
    const borde = [[0.05, -2.86], [0.86, -2.86], [0.86, -3.02], [0.66, -3.02], [0.66, -3.1], [0.86, -3.1], [0.86, -3.3], [0.72, -3.3], [0.72, -3.42], [0.86, -3.42], [0.86, -3.62], [0.6, -3.62], [0.6, -3.7], [0.86, -3.7], [0.86, -3.86], [0.05, -3.86]];
    borde.forEach((q, i) => (i ? s.lineTo(...q) : s.moveTo(...q)));
    s.closePath();
    const calado = (pts) => { const h = new THREE.Path(); pts.forEach((q, i) => (i ? h.lineTo(...q) : h.moveTo(...q))); h.closePath(); s.holes.push(h); };
    const cx = 0.4, cy = -3.36, a = 0.045, b = 0.17;                             // cruz central
    calado([[cx - a, cy - b], [cx + a, cy - b], [cx + a, cy - a], [cx + b, cy - a], [cx + b, cy + a], [cx + a, cy + a], [cx + a, cy + b], [cx - a, cy + b], [cx - a, cy + a], [cx - b, cy + a], [cx - b, cy - a], [cx - a, cy - a]]);
    for (const y of [-3.02, -3.7]) { const h = new THREE.Path(); h.absarc(0.36, y, 0.06, 0, Math.PI * 2, true); s.holes.push(h); }
    pieza(grupo, new THREE.ExtrudeGeometry(s, { depth: 0.08, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.022, bevelSegments: 5, curveSegments: 20 }).translate(0, 0, -0.04), LATON);
    for (const z of [1, -1]) for (const y of [-2.92, -3.8]) pieza(grupo, new THREE.CapsuleGeometry(0.02, 0.62, 6, 12).rotateZ(Math.PI / 2), OSCURO, 0.46, y, z * 0.07);
    return grupo;
  }

  function crearPolvo() {
    const N = 130, base = [];
    for (let i = 0; i < N; i++) base.push([(azar() - 0.5) * 6.5, (azar() - 0.5) * 7, (azar() - 0.5) * 4, azar() * 6.28, 0.2 + 0.8 * azar() ** 3]);
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3).fill(1), tamano: 0.06 });
    const p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    puntos.frustumCulled = false;
    function mover(t) {
      base.forEach(([x, y, z, f, b], i) => {
        p.setXYZ(i, x + Math.sin(t * 0.3 + f) * 0.3, y + Math.sin(t * 0.22 + f * 2) * 0.35, z + Math.cos(t * 0.27 + f) * 0.3);
        const k = b * (0.45 + 0.55 * Math.sin(t * 1.4 + f * 7) ** 2);
        c.setXYZ(i, k, k * 0.7, k * 0.32);
      });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const cuerpo = new THREE.Group(), llave = new THREE.Group(), polvo = crearPolvo();
  cuerpo.add(crearAnilla(), crearCana(), crearPaleton());
  cuerpo.position.y = 1.5;
  llave.add(cuerpo);
  llave.rotation.order = "ZYX";                                                  // gira sobre su propio eje, ya inclinada
  const halo = M.halo({ color: 0xa8742c, radio: 4.1, intensidad: 0.42 }), grupo = new THREE.Group();
  grupo.add(halo, polvo.puntos, llave);
  grupo.scale.setScalar(1.16);
  escena.add(grupo);

  return {
    actualizar(t) {
      llave.rotation.set(0.08, -0.75 + t * 0.35, -0.55 + Math.sin(t * 0.5) * 0.05);
      llave.position.y = Math.sin(t * 0.8) * 0.1;
      halo.material.uniforms.uT.value = t;
      polvo.mover(t);
    },
  };
}
