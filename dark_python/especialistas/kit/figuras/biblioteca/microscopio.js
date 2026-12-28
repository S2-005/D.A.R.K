// BASE: microscopio clásico de latón y esmalte negro: pie de herradura, brazo curvo, tubo con ocular, revólver de tres
// objetivos, platina con muestra iluminada desde abajo, y un círculo que enseña las células que se ven por él.
// Capas (cada una es una función):
//   torneado      -> sólido de revolución a partir de un perfil suave.
//   crearPie      -> herradura, columna y charnela.
//   crearBrazo    -> brazo curvo con los mandos de enfoque.
//   crearOptica   -> tubo, ocular y revólver de objetivos.
//   crearPlatina  -> mesa, pinzas, portaobjetos y muestra.
//   crearEspejo   -> espejo orientable y haz de luz.
//   crearVision   -> el campo del ocular: células vivas en un círculo flotante.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const LATON = M.metal({ color: 0xc9973f, rugosidad: 0.15 }), ACERO = M.metal({ color: 0x9aa3ae, rugosidad: 0.14 }), ESMALTE = M.solido({ color: 0x14171d, rugosidad: 0.1 }), EJE = 0.35;
  const vec = (l) => l.map((p) => new THREE.Vector3(...p));

  function torneado(puntos, material, x = 0, z = 0) {
    const c = new THREE.SplineCurve(puntos.map(([a, b]) => new THREE.Vector2(a, b))), m = new THREE.Mesh(new THREE.LatheGeometry(c.getPoints(puntos.length * 10).map((p) => new THREE.Vector2(Math.max(p.x, 0.0001), p.y)), 72), material);
    m.position.set(x, 0, z); return m;
  }
  const cilindro = (r, largo, material, x, y, z) => { const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, largo, 56).rotateZ(Math.PI / 2), material); m.position.set(x, y, z); return m; };

  function crearPie() {
    const g = new THREE.Group(), s = new THREE.Shape();
    s.moveTo(-1.2, 1.25); s.lineTo(-1.2, -0.25); s.absarc(0, -0.25, 1.2, Math.PI, Math.PI * 2, false); s.lineTo(1.2, 1.25); s.absarc(0.94, 1.25, 0.26, 0, Math.PI, false); s.lineTo(0.68, 0); s.absarc(0, 0, 0.68, 0, Math.PI, true); s.lineTo(-0.68, 1.25); s.absarc(-0.94, 1.25, 0.26, 0, Math.PI, false);
    const capa = (alto, bisel, material, y) => { const m = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: alto, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 8, curveSegments: 48 }).rotateX(Math.PI / 2), material); m.position.set(0, y, 0); return m; };
    g.add(capa(0.16, 0.06, ESMALTE, -2.38), capa(0.03, 0.02, LATON, -2.28));
    g.add(torneado([[0, -2.28], [0.42, -2.27], [0.44, -2.2], [0.3, -2.12], [0.2, -1.95], [0.17, -1.6], [0.2, -1.42], [0.27, -1.36], [0.24, -1.28], [0, -1.27]], LATON, 0, -0.85));
    g.add(cilindro(0.24, 0.5, LATON, 0, -1.12, -0.85), cilindro(0.17, 0.62, ACERO, 0, -1.12, -0.85), cilindro(0.08, 0.68, LATON, 0, -1.12, -0.85));
    return g;
  }

  function crearBrazo() {
    const g = new THREE.Group(), curva = new THREE.CatmullRomCurve3(vec([[0, -1.12, -0.85], [0, -0.75, -1.12], [0, -0.1, -1.36], [0, 0.65, -1.3], [0, 1.25, -0.88], [0, 1.5, -0.3]])), t = new THREE.TubeGeometry(curva, 120, 1, 40), p = t.attributes.position;
    for (let i = 0; i < p.count; i++) { const u = Math.floor(i / 41) / 120, c = curva.getPointAt(u), r = 0.2 + 0.05 * Math.sin(u * Math.PI); p.setXYZ(i, (p.getX(i) - c.x) * r * 0.85, c.y + (p.getY(i) - c.y) * r, c.z + (p.getZ(i) - c.z) * r); }
    t.computeVertexNormals(); g.add(new THREE.Mesh(t, ESMALTE));
    const cremallera = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.95, 0.24), LATON); cremallera.position.set(0, 1.38, -0.12); g.add(cremallera);
    for (const [y, z, r, x] of [[0.98, -1.1, 0.27, 0.42], [-0.35, -1.31, 0.17, 0.36]]) for (const s of [1, -1]) {
      g.add(cilindro(0.07, 0.4, ACERO, s * 0.2, y, z), cilindro(r, 0.15, LATON, s * x, y, z), cilindro(r * 0.62, 0.19, ESMALTE, s * x, y, z));
      const N = 44, d = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.013, 0.013, 0.14, 6).rotateZ(Math.PI / 2), LATON, N), o = new THREE.Object3D(); for (let i = 0; i < N; i++) { const a = i / N * 6.2832; o.position.set(s * x, y + Math.cos(a) * r, z + Math.sin(a) * r); o.updateMatrix(); d.setMatrixAt(i, o.matrix); } g.add(d);
    }
    return g;
  }

  function crearOptica() {
    const g = new THREE.Group(), INCLINA = 0.42;
    g.add(torneado([[0, 0.42], [0.3, 0.43], [0.33, 0.5], [0.27, 0.58], [0.25, 0.66], [0.25, 1.0], [0.29, 1.03], [0.29, 1.12], [0.25, 1.15], [0.25, 1.95], [0.3, 1.99], [0.3, 2.1], [0.25, 2.14], [0.21, 2.18], [0.21, 2.45], [0, 2.46]], LATON), torneado([[0, 2.42], [0.23, 2.43], [0.27, 2.5], [0.25, 2.68], [0.31, 2.78], [0.33, 2.86], [0.28, 2.9], [0.17, 2.88], [0.13, 2.83], [0, 2.82]], ESMALTE));
    const lente = new THREE.Mesh(new THREE.SphereGeometry(0.15, 40, 16, 0, Math.PI * 2, 0, 0.9), M.solido({ color: 0x15304a, rugosidad: 0.03 })); lente.position.y = 2.76; g.add(lente);
    const revolver = new THREE.Group(); revolver.position.y = 0.42; revolver.rotation.x = INCLINA;
    revolver.add(torneado([[0, 0.06], [0.34, 0.05], [0.4, -0.02], [0.38, -0.1], [0.24, -0.2], [0, -0.22]], ACERO));
    for (let i = 0; i < 3; i++) {
      const brazo = new THREE.Group(), o = new THREE.Group(), l = [0.92, 0.72, 0.58][i]; brazo.rotation.y = i * Math.PI * 2 / 3; o.rotation.x = -INCLINA;
      o.add(torneado([[0, -0.06], [0.15, -0.07], [0.16, -0.14], [0.135, -0.2], [0.135, -l * 0.66], [0.11, -l * 0.74], [0.075, -l * 0.94], [0.05, -l], [0, -l]], LATON), torneado([[0.138, -l * 0.5], [0.146, -l * 0.49], [0.146, -l * 0.42], [0.138, -l * 0.41]], [ACERO, ESMALTE, ACERO][i]));
      brazo.add(o); revolver.add(brazo);
    }
    g.add(revolver); g.position.z = EJE;
    return g;
  }

  function crearPlatina() {
    const g = new THREE.Group(), s = new THREE.Shape(), a = 0.88, b = 0.8, r = 0.16;
    s.moveTo(-a + r, -b); s.lineTo(a - r, -b); s.quadraticCurveTo(a, -b, a, -b + r); s.lineTo(a, b - r); s.quadraticCurveTo(a, b, a - r, b); s.lineTo(-a + r, b); s.quadraticCurveTo(-a, b, -a, b - r); s.lineTo(-a, -b + r); s.quadraticCurveTo(-a, -b, -a + r, -b); s.holes.push(new THREE.Path().absarc(0, 0, 0.16, 0, Math.PI * 2, true));
    const mesa = (alto, m, y) => { const p = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: alto, bevelEnabled: true, bevelThickness: 0.02, bevelSize: 0.02, bevelSegments: 5, curveSegments: 32 }).rotateX(Math.PI / 2), m); p.position.y = y; return p; };
    g.add(mesa(0.07, ESMALTE, -0.02), mesa(0.02, LATON, -0.12));
    const soporte = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.2, 0.75), LATON); soporte.position.set(0, -0.22, -1.1); g.add(soporte, torneado([[0.1, -0.13], [0.3, -0.14], [0.32, -0.24], [0.24, -0.34], [0.2, -0.46], [0.1, -0.47]], LATON));
    const porta = new THREE.Mesh(new THREE.BoxGeometry(1.25, 0.03, 0.4), M.vidrio({ color: 0x9fd6e8, opacidad: 0.3, brillo: 0.7 })); porta.position.y = 0.025; g.add(porta);
    for (const x of [-0.42, 0.42]) { g.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(vec([[x * 1.35, 0.02, -0.62], [x * 1.3, 0.09, -0.4], [x * 1.1, 0.07, -0.1], [x, 0.055, 0.12]])), 40, 0.028, 10), ACERO)); const t = cilindro(0.055, 0.05, LATON, x * 1.35, 0.03, -0.62); t.rotation.z = Math.PI / 2; g.add(t); }
    const muestra = new THREE.Mesh(new THREE.SphereGeometry(0.11, 32, 16).scale(1, 0.2, 1), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.5, 2.0, 1.3) })); muestra.position.y = 0.045; g.add(muestra);
    g.position.set(0, -0.66, EJE);
    return g;
  }

  function crearEspejo() {
    const g = new THREE.Group(), disco = new THREE.Group();
    disco.add(torneado([[0, -0.05], [0.36, -0.05], [0.4, 0], [0.36, 0.05], [0.33, 0.03], [0, 0.03]], LATON)); const luna = new THREE.Mesh(new THREE.CircleGeometry(0.33, 56).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.85, 1.15, 1.35) })); luna.position.y = 0.036; disco.add(luna); disco.rotation.x = 0.38; g.add(disco);
    const horquilla = new THREE.Mesh(new THREE.TorusGeometry(0.46, 0.035, 14, 60, Math.PI), LATON); horquilla.rotation.z = Math.PI; g.add(horquilla, cilindro(0.03, 0.98, ACERO, 0, 0, 0)); g.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(vec([[0, -0.46, 0], [0, -0.5, -0.5], [0, -0.2, -1.12]])), 30, 0.045, 12), LATON));
    const haz = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.3, 0.86, 48, 1, true), new THREE.ShaderMaterial({
      vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { float n = abs(dot(normalize(vN), normalize(vV))); gl_FragColor = vec4(vec3(0.5, 0.8, 1.0) * n * n * (0.18 + 0.3 * vUv.y), 1.0); }`,
      transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
    })); haz.position.y = 0.46; g.add(haz);
    g.position.set(0, -1.68, EJE);
    return g;
  }

  function crearVision() {
    const g = new THREE.Group(), material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec2 vXY; void main() { vXY = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL} uniform float uT; varying vec2 vXY;
        vec2 azar2(vec2 p) { return fract(sin(vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)))) * 43758.5453); }
        void main() {
          float r = length(vXY) / 0.82; vec2 p = vXY * 3.0 + vec2(uT * 0.06, 0.0) + 0.09 * vec2(snoise(vec3(vXY * 2.5, uT * 0.2)), snoise(vec3(vXY * 2.5 + 5.0, uT * 0.2))), i = floor(p), f = fract(p), centro, id; float d1 = 9.0, d2 = 9.0;
          for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { vec2 g = vec2(x, y), a = azar2(i + g), q = g + 0.5 + 0.36 * sin(uT * 0.4 + 6.2831 * a) - f; float d = dot(q, q); if (d < d1) { d2 = d1; d1 = d; centro = q; id = a; } else if (d < d2) d2 = d; }
          float pared = sqrt(d2) - sqrt(d1), n = length(centro + 0.06 * (id - 0.5)), nucleo = smoothstep(0.17, 0.14, n), g = snoise(vec3(p * 7.0, uT * 0.1));
          vec3 c = mix(vec3(0.05, 0.42, 0.33), vec3(0.16, 0.62, 0.42), id.x) * (0.55 + 0.2 * g + 0.5 * smoothstep(0.0, 0.3, pared)); c = mix(c, vec3(0.42, 0.1, 0.5) * (0.9 + 0.3 * g), nucleo); c = mix(c, vec3(0.75, 0.35, 0.8), smoothstep(0.06, 0.04, n)); c = mix(vec3(0.55, 1.0, 0.75), c, smoothstep(0.02, 0.09, pared));
          c *= 0.95 * smoothstep(1.02, 0.55, r) + 0.12; gl_FragColor = vec4(c, 1.0);
        }`,
    });
    g.add(new THREE.Mesh(new THREE.CircleGeometry(0.82, 96), material), new THREE.Mesh(new THREE.TorusGeometry(0.85, 0.035, 16, 120), LATON));
    return { grupo: g, material };
  }

  const micro = new THREE.Group(), optica = crearOptica(), vision = crearVision(), giro = new THREE.Group(), grupo = new THREE.Group();
  micro.add(crearPie(), crearBrazo(), optica, crearPlatina(), crearEspejo());
  micro.position.set(0, -0.15, 0.2);
  giro.add(micro); giro.position.x = -0.65;
  vision.grupo.position.set(1.75, 1.35, 0.3);
  // Líneas que unen el ocular con lo que se ve.
  const guia = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(vec([[-0.62, 2.72, 0.3], [-0.2, 2.98, 0.3], [0.6, 2.75, 0.3], [1.18, 2.02, 0.3]])), 60, 0.009, 8), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.3, 1.0, 0.75) }));
  const halo = M.halo({ color: 0x2f7f78, radio: 4.8, intensidad: 0.38 });
  grupo.add(halo, giro, vision.grupo, guia);
  grupo.position.y = -0.05;
  escena.add(grupo);

  return {
    actualizar(t) {
      giro.rotation.y = 0.85 + 0.3 * Math.sin(t * 0.35);
      optica.position.y = 0.035 * Math.sin(t * 0.8);
      vision.material.uniforms.uT.value = t;
      vision.grupo.position.y = 1.35 + 0.04 * Math.sin(t * 0.9);
      vision.grupo.rotation.y = -0.15;
      halo.material.uniforms.uT.value = t;
    },
  };
}
