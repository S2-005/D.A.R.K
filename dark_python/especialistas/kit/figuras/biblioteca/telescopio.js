// BASE: telescopio refractor de observatorio: tubo de esmalte marfil con aros de latón, parasol, objetivo de cristal con
// reflejos azules, buscador, enfoque de cremallera y trípode de nogal con bandeja. Barre el cielo y sigue una estrella.
// Capas (cada una es una función):
//   torneado       -> perfil [radio, largo] suavizado y girado; el tubo se modela a lo largo de +y y luego se tumba.
//   crearTubo      -> tubo, aros, parasol, objetivo, enfoque y ocular.
//   crearBuscador  -> anteojo pequeño paralelo con sus soportes.
//   crearMontura   -> columna, horquilla y mandos.
//   crearTripode   -> patas de nogal, herrajes y bandeja.
//   crearEstrella  -> la estrella observada y la constelación que la rodea.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const LATON = M.metal({ color: 0xd9a54e, rugosidad: 0.14, patina: 0.1 }), NEGRO = M.solido({ color: 0x14161a, rugosidad: 0.5 }), ACERO = M.metal({ color: 0xc6cdd6, rugosidad: 0.15, patina: 0.1 });
  const MARFIL = M.solido({ color: 0xb9b3a2, rugosidad: 0.1 }), NOGAL = M.madera({ color: 0x7a4426, oscuro: 0x2a1108, barniz: 0.5 }), ARRIBA = new THREE.Vector3(0, 1, 0);

  function torneado(perfil, material, puntos = 90) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(puntos).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    return new THREE.Mesh(new THREE.LatheGeometry(pts, 80), material);
  }
  function cilindro(padre, r1, r2, a, b, material) {
    const va = new THREE.Vector3(...a), vb = new THREE.Vector3(...b), m = new THREE.Mesh(new THREE.CylinderGeometry(r2, r1, va.distanceTo(vb), 40), material);
    m.position.copy(va).lerp(vb, 0.5); m.quaternion.setFromUnitVectors(ARRIBA, vb.sub(va).normalize());
    padre.add(m);
    return m;
  }
  const aro = (padre, r, y, g = 0.03) => { const m = new THREE.Mesh(new THREE.TorusGeometry(r, g, 16, 80).rotateX(Math.PI / 2), LATON); m.position.y = y; padre.add(m); };

  function objetivo(r) {
    return new THREE.Mesh(new THREE.SphereGeometry(r * 1.9, 48, 20, 0, Math.PI * 2, 0, 0.555).translate(0, -r * 1.62, 0), new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() { vec3 n = normalize(vN), v = normalize(vV); float c = max(dot(n, v), 0.0), f = 0.07 + 0.93 * pow(1.0 - c, 4.0), r = length(vP.xz) / ${r.toFixed(2)};
          vec3 capa = mix(vec3(0.06, 0.12, 0.5), vec3(0.35, 0.1, 0.42), smoothstep(0.4, 0.95, 1.0 - c)), fondo = vec3(0.004, 0.01, 0.03) + vec3(0.02, 0.07, 0.2) * smoothstep(0.2, 1.0, r);
          gl_FragColor = vec4(fondo + capa * 0.55 * estudio(reflect(-v, -n), 0.05) + estudio(reflect(-v, n), 0.03) * f, 1.0); }`,
    }));
  }

  function crearTubo() {
    const g = new THREE.Group(), pieza = (m, y = 0) => { m.position.y = y; g.add(m); return m; };
    pieza(new THREE.Mesh(new THREE.CylinderGeometry(0.4, 0.4, 2.9, 80, 1, true), MARFIL), 0.35);
    pieza(new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.48, 0.85, 80, 1, true), MARFIL), 2.2);                 // parasol
    pieza(new THREE.Mesh(new THREE.CylinderGeometry(0.47, 0.45, 0.8, 80, 1, true), NEGRO), 2.2);
    for (const [r, y, k] of [[0.485, 2.62, 0.035], [0.49, 1.79, 0.04], [0.42, 1.68, 0.03], [0.41, 0.98, 0.028], [0.41, -0.42, 0.028], [0.41, -1.08, 0.035]]) aro(g, r, y, k);
    pieza(objetivo(0.45), 2.0);
    g.add(torneado([[0.4, -1.08], [0.39, -1.16], [0.3, -1.26], [0.22, -1.34], [0.2, -1.42], [0.2, -1.8], [0.24, -1.83], [0.24, -1.9], [0.17, -1.94], [0.155, -2.2], [0.19, -2.24], [0.2, -2.36], [0.17, -2.42], [0.09, -2.43], [0.07, -2.38], [0, -2.38]], LATON, 200));
    cilindro(g, 0.035, 0.035, [-0.4, -1.6, 0], [0.4, -1.6, 0], ACERO);                                             // mandos de enfoque
    for (const x of [-0.42, 0.42]) { const m = torneado([[0, -0.05], [0.12, -0.05], [0.14, -0.02], [0.14, 0.02], [0.12, 0.05], [0, 0.05]], LATON, 40); m.rotation.z = Math.PI / 2; m.position.set(x, -1.6, 0); g.add(m); }
    return g;
  }

  function crearBuscador() {
    const g = new THREE.Group();
    g.add(torneado([[0.1, -0.62], [0.12, -0.6], [0.12, -0.5], [0.075, -0.46], [0.07, -0.3], [0.09, -0.27], [0.09, 0.4], [0.1, 0.44], [0.14, 0.55], [0.14, 0.8], [0.125, 0.81], [0.12, 0.7]], NEGRO, 160));
    aro(g, 0.142, 0.79, 0.014); aro(g, 0.092, 0.38, 0.012); aro(g, 0.092, -0.25, 0.012);
    const o = objetivo(0.12); o.position.y = 0.68; g.add(o);
    for (const y of [-0.1, 0.25]) { aro(g, 0.125, y, 0.02); cilindro(g, 0.028, 0.035, [0, y, -0.12], [0, y, -0.3], LATON); }
    g.position.set(0, -0.35, -0.69);
    g.rotation.y = Math.PI;
    return g;
  }

  function crearMontura() {
    const g = new THREE.Group();
    g.add(torneado([[0.3, -1.12], [0.36, -1.08], [0.36, -0.98], [0.22, -0.92], [0.15, -0.8], [0.15, -0.66], [0.24, -0.6], [0.26, -0.54], [0.2, -0.5], [0, -0.49]], LATON, 120));
    const pts = [[-0.56, 0.06, 0], [-0.57, -0.25, 0], [-0.4, -0.5, 0], [0, -0.58, 0], [0.4, -0.5, 0], [0.57, -0.25, 0], [0.56, 0.06, 0]].map((q) => new THREE.Vector3(...q));
    g.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 90, 0.075, 20), LATON));
    for (const s of [1, -1]) { const m = torneado([[0, 0.44], [0.1, 0.44], [0.12, 0.5], [0.12, 0.62], [0.2, 0.65], [0.2, 0.74], [0.16, 0.77], [0, 0.78]], LATON, 70); m.rotation.z = -s * Math.PI / 2; g.add(m); }
    return g;
  }

  function crearTripode() {
    const g = new THREE.Group();
    for (let k = 0; k < 3; k++) {
      const a = k * Math.PI * 2 / 3 + Math.PI / 6, x = Math.cos(a), z = Math.sin(a), t = [-z * 0.1, 0, x * 0.1], p = (r, y, s = 0) => [x * r + t[0] * s, y, z * r + t[2] * s];
      for (const s of [1, -1]) cilindro(g, 0.055, 0.065, p(0.92, -2.55, s), p(0.26, -1.0, s), NOGAL);             // dos listones arriba, uno abajo
      cilindro(g, 0.05, 0.085, p(1.5, -3.9), p(0.88, -2.42), NOGAL);
      cilindro(g, 0.13, 0.13, p(0.95, -2.58), p(0.87, -2.4), LATON); cilindro(g, 0.012, 0.062, p(1.565, -4.06), p(1.48, -3.86), LATON);
      cilindro(g, 0.05, 0.05, p(0.27, -1.02, 1.9), p(0.27, -1.02, -1.9), LATON);
      cilindro(g, 0.02, 0.02, p(0.0, -2.36), p(0.86, -2.46), LATON);
    }
    const bandeja = torneado([[0, -2.33], [0.4, -2.33], [0.46, -2.31], [0.48, -2.27], [0.46, -2.25], [0.43, -2.29], [0, -2.3]], NOGAL, 80);
    g.add(bandeja);
    return g;
  }

  function crearEstrella() {
    const PUNTOS = [[-2.75, 2.55, 0], [-3.3, 1.75, 0], [-2.35, 3.15, 0], [-1.55, 2.75, 0], [-3.55, 2.75, 0], [-1.35, 3.35, 0]], LINEAS = [0, 1, 0, 2, 2, 3, 0, 4, 3, 5], grupo = new THREE.Group();
    const g = new THREE.BufferGeometry().setFromPoints(LINEAS.map((i) => new THREE.Vector3(...PUNTOS[i])));
    grupo.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x24405f, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })));
    const puntos = M.particulas({ posiciones: PUNTOS.flat(), colores: PUNTOS.flatMap((_, i) => (i ? [0.7, 0.85, 1.1] : [2, 2.1, 2.4])), tamano: 0.2 });
    grupo.add(puntos);
    grupo.position.z = -1.4;
    return { grupo, puntos };
  }

  const optica = new THREE.Group(), cabeza = new THREE.Group(), base = new THREE.Group(), estrella = crearEstrella(), grupo = new THREE.Group();
  optica.add(crearTubo(), crearBuscador());
  cabeza.add(crearMontura(), optica);
  base.add(cabeza, crearTripode());
  base.position.y = 1.1; base.scale.setScalar(0.98);
  const halo = M.halo({ color: 0x2c4f86, radio: 4.8, intensidad: 0.42 });
  grupo.add(halo, estrella.grupo, base);
  escena.add(grupo);

  return {
    actualizar(t) {
      // El tubo apunta a +y; tumbarlo hacia +z y girar la cabeza lo lleva a la estrella.
      optica.rotation.x = 0.98 + Math.sin(t * 0.3) * 0.07;
      cabeza.rotation.y = -0.95 + Math.sin(t * 0.22) * 0.22;
      const u = estrella.puntos.geometry.attributes.aColor, k = 1 + 0.25 * Math.sin(t * 3.1) * Math.sin(t * 1.7);
      u.setXYZ(0, 2 * k, 2.1 * k, 2.4 * k); u.needsUpdate = true;
      halo.material.uniforms.uT.value = t;
    },
  };
}
