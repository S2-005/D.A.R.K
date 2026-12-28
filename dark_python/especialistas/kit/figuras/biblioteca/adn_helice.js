// BASE: doble hélice de ADN: dos hebras de metal (azul y cobre) con surco mayor y menor como la molécula real, pares de
// bases esmaltados que encajan en el centro, y un pulso de luz que recorre la cadena leyendo sus letras.
// Capas (cada una es una función):
//   puntoHelice   -> posición de una hebra (0 o 1) a una altura; SURCO es el desfase entre ambas.
//   crearHebras   -> los dos tubos de la columna y una cuenta por nucleótido.
//   crearPeldanos -> cada par de bases (A-T, C-G) en dos mitades de color con su unión.
//   crearPulso    -> banda de luz que sube por las hebras y enciende los peldaños.
//   crearMotas    -> partículas que orbitan despacio.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 23;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const RADIO = 1.12, ALTO = 6.6, VUELTAS = 2.25, PARES = 34, SURCO = 2.45;
  const BASES = [0x1fa58c, 0xd9962e, 0x4a63d8, 0xc9405f];                        // A, T, C, G
  const eje = new THREE.Vector3(0, 1, 0);

  function puntoHelice(u, hebra) {
    const a = u * VUELTAS * Math.PI * 2 + hebra * SURCO;
    return new THREE.Vector3(Math.cos(a) * RADIO, (u - 0.5) * ALTO, Math.sin(a) * RADIO);
  }

  function crearHebras() {
    const grupo = new THREE.Group(), geometrias = [], m = new THREE.Matrix4();
    [M.metal({ color: 0x5f93d8, rugosidad: 0.14, patina: 0.05 }), M.metal({ color: 0xd98a55, rugosidad: 0.14, patina: 0.05 })].forEach((material, h) => {
      const pts = Array.from({ length: 121 }, (_, i) => puntoHelice(i / 120, h));
      const g = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 420, 0.1, 18);
      geometrias.push(g);
      const cuentas = new THREE.InstancedMesh(new THREE.SphereGeometry(0.175, 28, 20), material, PARES);
      for (let i = 0; i < PARES; i++) { const p = puntoHelice((i + 0.5) / PARES, h); cuentas.setMatrixAt(i, m.makeTranslation(p.x, p.y, p.z)); }
      grupo.add(new THREE.Mesh(g, material), cuentas);
    });
    return { grupo, geometrias };
  }

  function crearPeldanos() {
    const grupo = new THREE.Group(), m = new THREE.Matrix4(), q = new THREE.Quaternion(), uno = new THREE.Vector3(1, 1, 1);
    const listas = BASES.map(() => []), uniones = [];
    for (let i = 0; i < PARES; i++) {
      const u = (i + 0.5) / PARES, a = puntoHelice(u, 0), b = puntoHelice(u, 1), par = azar() < 0.5 ? [0, 1] : [2, 3];
      if (azar() < 0.5) par.reverse();
      q.setFromUnitVectors(eje, b.clone().sub(a).normalize());
      listas[par[0]].push(m.compose(a.clone().lerp(b, 0.27), q, uno).clone());
      listas[par[1]].push(m.compose(a.clone().lerp(b, 0.73), q, uno).clone());
      uniones.push(m.compose(a.clone().lerp(b, 0.5), q, uno).clone());
    }
    const largo = puntoHelice(0, 0).distanceTo(puntoHelice(0, 1)), barra = new THREE.CapsuleGeometry(0.085, largo * 0.43 - 0.17, 8, 18);
    const poner = (g, material, matrices) => { const malla = new THREE.InstancedMesh(g, material, matrices.length); matrices.forEach((x, i) => malla.setMatrixAt(i, x)); grupo.add(malla); };
    listas.forEach((l, k) => l.length && poner(barra, M.solido({ color: BASES[k], rugosidad: 0.12 }), l));
    poner(new THREE.CylinderGeometry(0.035, 0.035, largo * 0.16, 12), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.75, 1.1, 1.5) }), uniones);
    return grupo;
  }

  function crearPulso(geometrias) {
    const grupo = new THREE.Group();
    const material = new THREE.ShaderMaterial({
      uniforms: { uOla: { value: 0 } },
      vertexShader: `varying float vY; varying vec3 vN; varying vec3 vV;
        void main() { vec3 p = position + normal * 0.03; vY = p.y; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(p, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `uniform float uOla; varying float vY; varying vec3 vN; varying vec3 vV;
        void main() { float d = uOla - vY, cola = d > 0.0 ? exp(-d * 1.5) : exp(-d * d * 60.0), n = abs(dot(normalize(vN), normalize(vV)));
          gl_FragColor = vec4(vec3(0.35, 0.95, 1.6) * cola * (0.25 + 0.9 * n), 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    for (const g of geometrias) grupo.add(new THREE.Mesh(g, material));
    return { grupo, material };
  }

  function crearMotas() {
    const N = 150, base = Array.from({ length: N }, () => [1.5 + 1.8 * azar(), azar() * 6.28, (azar() - 0.5) * 6.8, 0.15 + 0.85 * azar() ** 3]);
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: base.flatMap(([, , , b]) => [0.3 * b, 0.75 * b, 1.1 * b]), tamano: 0.06 });
    const p = puntos.geometry.attributes.position;
    function mover(t) {
      base.forEach(([r, a, y, b], i) => p.setXYZ(i, Math.cos(a + t * 0.12) * r, y + Math.sin(t * 0.4 + a * 3) * 0.25, Math.sin(a + t * 0.12) * r));
      p.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const cadena = new THREE.Group(), hebras = crearHebras(), pulso = crearPulso(hebras.geometrias), motas = crearMotas(), inclinado = new THREE.Group(), grupo = new THREE.Group();
  cadena.add(hebras.grupo, crearPeldanos(), pulso.grupo);
  const halo = M.halo({ color: 0x2a6fa8, radio: 4.8, intensidad: 0.4 });
  inclinado.add(cadena, motas.puntos);
  inclinado.rotation.z = -0.42;
  grupo.add(halo, inclinado);
  escena.add(grupo);

  return {
    actualizar(t) {
      cadena.rotation.y = t * 0.35;
      pulso.material.uniforms.uOla.value = (t * 1.9) % (ALTO + 4) - ALTO / 2;
      motas.mover(t);
      halo.material.uniforms.uT.value = t;
    },
  };
}
