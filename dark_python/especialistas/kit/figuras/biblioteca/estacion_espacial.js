// BASE: estación espacial en órbita: módulos blancos con mantas térmicas y ventanas encendidas, viga de celosía, ocho
// paneles solares que siguen al sol, radiadores, antena, cápsula acoplada y luces de navegación.
// Capas (cada una es una función):
//   torneado      -> sólido de revolución a partir de un perfil suave.
//   crearModulo   -> cilindro presurizado con aros, ventanas y asideros.
//   crearModulos  -> eje principal, laboratorios laterales y cúpula.
//   crearViga     -> celosía de barras con montantes.
//   crearPaneles  -> alas solares con mástil; devuelve los ejes que giran.
//   crearRadiadores -> paneles blancos plisados.
//   crearCapsula  -> nave acoplada con sus dos alas.
//   crearAntena   -> parábola orientable.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const BLANCO = M.solido({ color: 0xb4bbc4, rugosidad: 0.4, grano: 0.35, escala: 12 }), GRIS = M.metal({ color: 0x8a929d, rugosidad: 0.28 }), ORO = M.metal({ color: 0xc58f38, rugosidad: 0.3, patina: 0.1 }), NEGRO = M.solido({ color: 0x15181e, rugosidad: 0.4 });
  const VENTANA = new THREE.MeshBasicMaterial({ color: new THREE.Color(1.7, 1.15, 0.5) }), o = new THREE.Object3D();

  function torneado(puntos, material, lados = 64) {
    const c = new THREE.SplineCurve(puntos.map(([x, y]) => new THREE.Vector2(x, y)));
    return new THREE.Mesh(new THREE.LatheGeometry(c.getPoints(puntos.length * 8).map((p) => new THREE.Vector2(Math.max(p.x, 0.0001), p.y)), lados), material);
  }
  const barra = (a, b, r, m) => { const v = b.clone().sub(a), c = new THREE.Mesh(new THREE.CylinderGeometry(r, r, v.length(), 10), m); c.position.copy(a).add(b).multiplyScalar(0.5); c.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), v.normalize()); return c; };

  function crearModulo(largo, r, ventanas = 4) {
    const g = new THREE.Group(), h = largo / 2;
    g.add(torneado([[0, -h], [r * 0.5, -h], [r * 0.55, -h + 0.04], [r * 0.95, -h + 0.13], [r, -h + 0.2], [r, h - 0.2], [r * 0.95, h - 0.13], [r * 0.55, h - 0.04], [r * 0.5, h], [0, h]], BLANCO));
    for (let i = 0; i < 4; i++) { const a = new THREE.Mesh(new THREE.TorusGeometry(r * 1.005, 0.016, 8, 72).rotateX(Math.PI / 2), i % 3 ? GRIS : ORO); a.position.y = -h + 0.22 + i * (largo - 0.44) / 3; g.add(a); }
    for (const s of [1, -1]) { const a = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.56, r * 0.56, 0.07, 48), GRIS); a.position.y = s * h; g.add(a); }
    const v = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.034, 0.034, 0.02, 20), VENTANA, ventanas * 2), marco = new THREE.InstancedMesh(new THREE.TorusGeometry(0.042, 0.012, 8, 24).rotateX(Math.PI / 2), GRIS, ventanas * 2), asas = new THREE.InstancedMesh(new THREE.TorusGeometry(0.05, 0.007, 6, 16, Math.PI), ORO, 12);
    for (let i = 0; i < ventanas * 2; i++) { const a = i % 2 ? 0.75 : 2.4, y = -h + 0.35 + Math.floor(i / 2) * (largo - 0.7) / Math.max(1, ventanas - 1); o.position.set(Math.cos(a) * r, y, Math.sin(a) * r); o.rotation.set(0, -a, -Math.PI / 2); o.scale.setScalar(1); o.updateMatrix(); v.setMatrixAt(i, o.matrix); marco.setMatrixAt(i, o.matrix); }
    for (let i = 0; i < 12; i++) { const a = 1.57 + (i % 3 - 1) * 0.5; o.position.set(Math.cos(a) * r, -h + 0.3 + (i / 11) * (largo - 0.6), Math.sin(a) * r); o.rotation.set(0, -a, -Math.PI / 2); o.updateMatrix(); asas.setMatrixAt(i, o.matrix); }
    g.add(v, marco, asas);
    return g;
  }

  function crearModulos() {
    const g = new THREE.Group(), poner = (m, x, y, z, eje) => { if (eje === "z") m.rotation.x = Math.PI / 2; if (eje === "x") m.rotation.z = Math.PI / 2; m.position.set(x, y, z); g.add(m); };
    poner(crearModulo(1.35, 0.34), 0, -0.45, 0.35, "z"); poner(crearModulo(1.2, 0.3), 0, -0.45, -1.0, "z"); poner(crearModulo(0.85, 0.28, 3), 0, -0.45, 1.52, "z");
    poner(crearModulo(0.95, 0.27, 3), 0.78, -0.45, 1.5, "x"); poner(crearModulo(1.1, 0.27, 3), -0.86, -0.45, 1.5, "x"); poner(crearModulo(0.7, 0.24, 2), 0, -1.02, -0.8);
    const cupula = new THREE.Group(); cupula.add(new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.26, 0.2, 6), GRIS)); for (let i = 0; i < 6; i++) { const a = (i + 0.5) / 6 * Math.PI * 2, v = new THREE.Mesh(new THREE.PlaneGeometry(0.16, 0.15), VENTANA); v.position.set(Math.sin(a) * 0.187, 0, Math.cos(a) * 0.187); v.rotation.set(-0.43, a, 0, "YXZ"); cupula.add(v); } cupula.position.set(0, -0.05, 0.75); g.add(cupula);
    return g;
  }

  function crearViga() {
    const g = new THREE.Group(), L = 2.75, a = 0.15, N = 18, esquinas = [[a, a], [a, -a], [-a, -a], [-a, a]];
    for (const [y, z] of esquinas) g.add(barra(new THREE.Vector3(-L, y, z), new THREE.Vector3(L, y, z), 0.02, GRIS));
    const lista = [];
    for (let i = 0; i <= N; i++) { const x = -L + i / N * 2 * L; for (let k = 0; k < 4; k++) { const [y, z] = esquinas[k], [y2, z2] = esquinas[(k + 1) % 4]; lista.push([new THREE.Vector3(x, y, z), new THREE.Vector3(x, y2, z2)]); if (i < N) lista.push([new THREE.Vector3(x, y, z), new THREE.Vector3(x + 2 * L / N, y2, z2)]); } }
    const m = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.011, 0.011, 1, 8), GRIS, lista.length);
    lista.forEach(([p, q], i) => { const v = q.clone().sub(p); o.position.copy(p).add(q).multiplyScalar(0.5); o.scale.set(1, v.length(), 1); o.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), v.normalize()); o.updateMatrix(); m.setMatrixAt(i, o.matrix); }); o.rotation.set(0, 0, 0); o.scale.setScalar(1); g.add(m);
    for (const x of [-1.35, -0.7, 0.7, 1.35]) { const c = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.2, 0.2), x > 0 ? ORO : BLANCO); c.position.x = x; g.add(c); }
    g.add(barra(new THREE.Vector3(0, -0.12, 0), new THREE.Vector3(0, -0.45, 0), 0.1, GRIS)); g.position.y = 0.1;
    return g;
  }

  function crearPaneles(viga) {
    const celdas = new THREE.ShaderMaterial({
      side: THREE.DoubleSide,
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() { vec3 n = normalize(vN), v = normalize(vV); bool dorso = dot(n, v) < 0.0; if (dorso) n = -n; vec2 c = vP.xz / vec2(0.093, 0.093), f = abs(fract(c) - 0.5); float id = fract(sin(dot(floor(c), vec2(12.9, 78.2))) * 43758.5), linea = smoothstep(0.43, 0.48, max(f.x, f.y)), chaflan = smoothstep(0.8, 0.84, f.x + f.y), bus = smoothstep(0.03, 0.01, abs(f.y - 0.22));
          vec3 col = mix(vec3(0.012, 0.022, 0.085), vec3(0.02, 0.05, 0.17), id); col = mix(col, vec3(0.42, 0.27, 0.1), max(linea, chaflan) * 0.85 + bus * 0.2); if (dorso) col = vec3(0.3, 0.17, 0.06) * (0.8 + 0.3 * id) * (1.0 - 0.4 * linea);
          float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0); vec3 re = estudio(reflect(-v, n), 0.12); gl_FragColor = vec4(col * (1.7 * d + 0.45) + re * vec3(0.5, 0.6, 1.0) * (dorso ? 0.02 : 0.045 + 0.35 * pow(max(1.0 - dot(n, v), 0.0), 4.0)), 1.0); }`,
    });
    const ejes = [];
    for (const x of [-2.55, -1.85, 1.85, 2.55]) {
      const eje = new THREE.Group(); eje.position.x = x;
      for (const s of [1, -1]) {
        for (const w of [-0.155, 0.155]) { const p = new THREE.Mesh(new THREE.PlaneGeometry(0.28, 1.86, 1, 1).rotateX(-Math.PI / 2), celdas); p.position.set(w, 0, s * 1.27); eje.add(p); }
        eje.add(barra(new THREE.Vector3(0, 0, s * 0.12), new THREE.Vector3(0, 0, s * 2.24), 0.014, GRIS)); for (const z of [0.33, 2.21]) { const t = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.035, 0.05), z < 1 ? ORO : GRIS); t.position.z = s * z; eje.add(t); }
      }
      const junta = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.24, 32).rotateX(Math.PI / 2), GRIS); eje.add(junta); viga.add(eje); ejes.push(eje);
    }
    return ejes;
  }

  function crearRadiadores() {
    const g = new THREE.Group();
    for (const s of [1, -1]) for (let i = 0; i < 5; i++) { const p = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.018, 0.27), BLANCO); p.position.set(s * 0.95, 0.02 + (i % 2) * 0.05, -0.36 - i * 0.255); p.rotation.x = i % 2 ? 0.19 : -0.19; g.add(p); }
    return g;
  }

  function crearCapsula() {
    const g = new THREE.Group(), alas = new THREE.MeshBasicMaterial({ color: 0x0b1430 });
    g.add(torneado([[0, 0], [0.12, 0], [0.13, 0.06], [0.24, 0.2], [0.27, 0.36], [0.27, 0.62], [0.22, 0.66], [0, 0.67]], BLANCO), torneado([[0.272, 0.36], [0.282, 0.37], [0.282, 0.41], [0.272, 0.42]], ORO), torneado([[0, 0.66], [0.12, 0.67], [0.14, 0.74], [0.18, 0.84], [0.15, 0.84], [0.1, 0.74]], NEGRO));
    for (const s of [1, -1]) { const a = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.02, 0.22), alas); a.position.set(s * 0.58, 0.5, 0); a.rotation.x = 1.2; g.add(a); const b = new THREE.Mesh(new THREE.TorusGeometry(0.045, 0.01, 8, 20), VENTANA); b.position.set(s * 0.12, 0.28, 0.22); g.add(b); }
    g.rotation.x = Math.PI / 2; g.position.set(0, -0.45, 1.97);
    return g;
  }

  function crearAntena() {
    const g = new THREE.Group(), plato = new THREE.Group(); plato.add(torneado([[0, 0], [0.12, 0.02], [0.24, 0.09], [0.31, 0.17], [0.3, 0.175], [0.23, 0.105], [0.11, 0.035], [0, 0.015]], BLANCO)); for (let i = 0; i < 3; i++) { const a = i / 3 * 6.283; plato.add(barra(new THREE.Vector3(Math.cos(a) * 0.24, 0.1, Math.sin(a) * 0.24), new THREE.Vector3(0, 0.3, 0), 0.007, GRIS)); } const f = new THREE.Mesh(new THREE.SphereGeometry(0.03, 16, 12), ORO); f.position.y = 0.3; plato.add(f);
    plato.position.y = 0.42; g.add(barra(new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, 0.42, 0), 0.018, GRIS), plato); g.position.set(0.35, 0.22, 0);
    return { grupo: g, plato };
  }

  const estacion = new THREE.Group(), viga = crearViga(), ejes = crearPaneles(viga), antena = crearAntena(), luces = [], grupo = new THREE.Group();
  estacion.add(viga, crearModulos(), crearRadiadores(), crearCapsula(), antena.grupo);
  for (const [x, y, z, c] of [[-2.78, 0.1, 0, [2.6, 0.15, 0.1]], [2.78, 0.1, 0, [0.1, 2.2, 0.4]], [0, -1.42, -0.8, [2.2, 2.2, 2.4]], [0, -0.45, -1.66, [2.2, 2.2, 2.4]]]) { const m = new THREE.MeshBasicMaterial({ color: 0 }), l = new THREE.Mesh(new THREE.SphereGeometry(0.045, 16, 12), m); l.position.set(x, y, z); estacion.add(l); luces.push([m, c]); }
  estacion.position.y = 0.15;
  const halo = M.halo({ color: 0x2f62a8, radio: 4.8, intensidad: 0.38 });
  grupo.add(halo, estacion);
  escena.add(grupo);

  return {
    actualizar(t) {
      estacion.rotation.set(0.42 + 0.05 * Math.sin(t * 0.3), -0.55 + 0.35 * Math.sin(t * 0.16), 0.16 + 0.04 * Math.sin(t * 0.23));
      ejes.forEach((e, i) => { e.rotation.z = 0.3 + 0.28 * Math.sin(t * 0.22 + (i > 1 ? 0.4 : 0)); });
      antena.plato.rotation.set(0.7 + 0.25 * Math.sin(t * 0.4), 0, 0.5 * Math.sin(t * 0.27));
      luces.forEach(([m, c], i) => { const k = 0.12 + Math.pow(Math.max(0, Math.sin(t * 2.4 + (i > 1 ? 1.6 : 0))), 12); m.color.setRGB(c[0] * k, c[1] * k, c[2] * k); });
      halo.material.uniforms.uT.value = t;
    },
  };
}
