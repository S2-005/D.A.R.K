// BASE: candado de seguridad: cuerpo de láminas de acero remachadas entre dos tapas de latón, escudo con cerradura cuyo
// bombín gira, anillo de luz que pasa de rojo a verde, y arco de acero que salta, gira y vuelve a cerrarse.
// Capas (cada una es una función):
//   rectRedondeado -> forma 2D con esquinas redondeadas.
//   crearCuerpo    -> pila de LAMINAS de acero, tapas de latón, remaches y casquillos del arco.
//   crearCerradura -> escudo, bombín con ojo de llave y anillo luminoso.
//   crearArco      -> arco en U que gira sobre su pata larga (la izquierda).
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const ANCHO = 2.9, FONDO = 1.25, LAMINAS = 9, PASO = 0.235, X = 0.86, ARRIBA = LAMINAS * PASO / 2 + 0.3;
  const LATON = M.metal({ color: 0xdaa648, rugosidad: 0.16, patina: 0.12 });
  const ACERO = M.metal({ color: 0xaab4c2, rugosidad: 0.24, patina: 0.2 });
  const CROMO = M.metal({ color: 0xd4dbe4, rugosidad: 0.07, patina: 0.04 });
  const NEGRO = new THREE.MeshBasicMaterial({ color: 0x030303 });
  const suave = (a, b, x) => { const u = Math.min(1, Math.max(0, (x - a) / (b - a))); return u * u * (3 - 2 * u); };

  function rectRedondeado(w, h, r) {
    const s = new THREE.Shape(), x = w / 2 - r, y = h / 2 - r;
    s.absarc(x, y, r, 0, Math.PI / 2); s.absarc(-x, y, r, Math.PI / 2, Math.PI); s.absarc(-x, -y, r, Math.PI, Math.PI * 1.5); s.absarc(x, -y, r, Math.PI * 1.5, Math.PI * 2);
    s.closePath();
    return s;
  }
  function pieza(padre, geometria, material, x = 0, y = 0, z = 0) {
    const m = new THREE.Mesh(geometria, material);
    m.position.set(x, y, z);
    padre.add(m);
    return m;
  }

  function crearCuerpo() {
    const grupo = new THREE.Group();
    const placa = (w, f, alto, bisel) => new THREE.ExtrudeGeometry(rectRedondeado(w - bisel * 2, f - bisel * 2, 0.3), { depth: alto - bisel * 2, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 5, curveSegments: 16 }).translate(0, 0, -(alto - bisel * 2) / 2).rotateX(Math.PI / 2);
    const laminas = new THREE.InstancedMesh(placa(ANCHO, FONDO, PASO * 0.97, 0.045), ACERO, LAMINAS), m = new THREE.Matrix4();
    for (let i = 0; i < LAMINAS; i++) laminas.setMatrixAt(i, m.makeTranslation(0, (i - (LAMINAS - 1) / 2) * PASO, 0));
    grupo.add(laminas);
    for (const s of [1, -1]) {
      pieza(grupo, placa(ANCHO + 0.1, FONDO + 0.1, 0.3, 0.09), LATON, 0, s * (LAMINAS * PASO / 2 + 0.14), 0);
      for (const x of [-1.15, 1.15]) for (const z of [-0.38, 0.38]) pieza(grupo, new THREE.SphereGeometry(0.1, 24, 16).scale(1, 0.5, 1), CROMO, x, s * ARRIBA, z);
    }
    for (const x of [-X, X]) {
      pieza(grupo, new THREE.TorusGeometry(0.29, 0.05, 16, 60).rotateX(Math.PI / 2), CROMO, x, ARRIBA, 0);
      pieza(grupo, new THREE.CircleGeometry(0.28, 40).rotateX(-Math.PI / 2), NEGRO, x, ARRIBA + 0.004, 0);
    }
    return grupo;
  }

  function crearCerradura() {
    const grupo = new THREE.Group(), bombin = new THREE.Group(), s = new THREE.Shape();
    s.moveTo(0, -0.98); s.bezierCurveTo(0.5, -0.78, 0.84, -0.45, 0.84, 0.05); s.lineTo(0.84, 0.72); s.quadraticCurveTo(0.42, 0.7, 0, 0.9); s.quadraticCurveTo(-0.42, 0.7, -0.84, 0.72); s.lineTo(-0.84, 0.05); s.bezierCurveTo(-0.84, -0.45, -0.5, -0.78, 0, -0.98);
    const bisel = { depth: 0.05, bevelEnabled: true, bevelThickness: 0.05, bevelSize: 0.05, bevelSegments: 6, curveSegments: 40 };
    pieza(grupo, new THREE.ExtrudeGeometry(s, bisel), LATON);
    for (const [x, y] of [[-0.68, 0.56], [0.68, 0.56], [0, -0.78]]) pieza(grupo, new THREE.SphereGeometry(0.06, 20, 14).scale(1, 1, 0.6), CROMO, x, y, 0.1);
    pieza(grupo, new THREE.TorusGeometry(0.47, 0.05, 18, 80), CROMO, 0, 0, 0.11);
    const luz = new THREE.MeshBasicMaterial({ color: 0xffffff });
    pieza(grupo, new THREE.TorusGeometry(0.4, 0.032, 12, 80), luz, 0, 0, 0.17);
    pieza(bombin, new THREE.CylinderGeometry(0.35, 0.37, 0.1, 60).rotateX(Math.PI / 2), M.metal({ color: 0xd4dbe4, rugosidad: 0.14, cepillado: 0.8, patina: 0 }));
    const ojo = new THREE.Shape();
    ojo.absarc(0, 0.07, 0.085, -Math.PI * 0.3, Math.PI * 1.3); ojo.lineTo(-0.075, -0.2); ojo.lineTo(0.075, -0.2);
    pieza(bombin, new THREE.ShapeGeometry(ojo, 24), NEGRO, 0, 0, 0.052);
    bombin.position.z = 0.13;
    grupo.add(bombin);
    grupo.position.z = FONDO / 2 - 0.02;
    return { grupo, bombin, luz };
  }

  function crearArco() {
    const pivote = new THREE.Group(), ALTO = 1.05, R = 0.21, pts = [new THREE.Vector3(0, -1.5, 0), new THREE.Vector3(0, -0.7, 0)];
    pts.push(new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, ALTO * 0.5, 0));
    for (let i = 0; i <= 24; i++) { const a = Math.PI * (1 - i / 24); pts.push(new THREE.Vector3(X + X * Math.cos(a), ALTO + X * Math.sin(a), 0)); }
    pts.push(new THREE.Vector3(2 * X, ALTO * 0.5, 0), new THREE.Vector3(2 * X, 0, 0), new THREE.Vector3(2 * X, -0.42, 0));
    pieza(pivote, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts, false, "centripetal"), 240, R, 32), CROMO);
    pieza(pivote, new THREE.SphereGeometry(R, 32, 20).scale(1, 0.45, 1), CROMO, 2 * X, -0.42, 0);
    pieza(pivote, new THREE.TorusGeometry(R - 0.01, 0.035, 12, 48).rotateX(Math.PI / 2), M.metal({ color: 0x59616c, rugosidad: 0.4, patina: 0.3 }), 2 * X, -0.22, 0);   // muesca del cierre
    return pivote;
  }

  const candado = new THREE.Group(), cerradura = crearCerradura(), arco = crearArco(), grupo = new THREE.Group();
  candado.add(crearCuerpo(), cerradura.grupo, arco);
  candado.position.y = -0.95;
  const halo = M.halo({ color: 0xffffff, radio: 4.2, intensidad: 0.36 }), ROJO = new THREE.Color(1.0, 0.03, 0.02), VERDE = new THREE.Color(0.02, 0.85, 0.3);
  grupo.add(halo, candado);
  grupo.scale.setScalar(1.12);
  escena.add(grupo);

  return {
    actualizar(t) {
      // Ciclo de 9 s: gira el bombín, salta el arco, se abre, y todo vuelve por el mismo camino.
      const c = (t + 1.2) % 9, llave = suave(1.2, 1.7, c) - suave(7.6, 8.1, c), salto = suave(1.75, 2.0, c) - suave(7.0, 7.35, c), giro = suave(2.1, 3.0, c) - suave(5.9, 6.8, c);
      cerradura.bombin.rotation.z = -llave * Math.PI / 2;
      cerradura.luz.color.copy(ROJO).lerp(VERDE, llave).multiplyScalar(1.7);
      halo.material.uniforms.uColor.value.copy(ROJO).lerp(VERDE, llave).multiplyScalar(0.55);
      halo.material.uniforms.uT.value = t;
      const rebote = c > 1.9 && c < 3 ? Math.exp(-(c - 1.9) * 7) * Math.sin((c - 1.9) * 38) * 0.04 : 0;
      arco.position.set(-X, ARRIBA + salto * 0.62 + rebote, 0);
      arco.rotation.y = giro * 1.15;
      candado.rotation.set(0.06, -0.38 + Math.sin(t * 0.45) * 0.32, 0);
      candado.position.y = -0.95 + Math.sin(t * 0.8) * 0.05;
    },
  };
}
