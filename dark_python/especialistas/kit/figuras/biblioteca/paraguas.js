// BASE: paraguas abierto bajo la lluvia: ocho gajos de seda mostaza y azul noche tensados entre varillas, que dejan
// pasar la luz, varillaje de acero con corredera, bastón y mango curvo de nogal. Las gotas rebotan en la tela.
// Capas (cada una es una función):
//   puntoDosel    -> punto de la tela: gajo k, u de varilla a varilla (0-1) y s del centro al borde (0-1).
//   crearDosel    -> los GAJOS con su ribete y su tela translúcida.
//   crearVarillas -> varillas, puntales, corredera y punteras.
//   crearBaston   -> mástil, contera y mango en gancho.
//   crearLluvia   -> trazos de lluvia que terminan en la tela y salpicaduras.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 91;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const R = 2.75, H = 1.25, GAJOS = 8, ACERO = M.metal({ color: 0xc6cdd6, rugosidad: 0.14, patina: 0.05 }), LATON = M.metal({ color: 0xd9a54e, rugosidad: 0.15, patina: 0.1 });
  const varilla = (k, s) => { const a = k / GAJOS * Math.PI * 2, r = R * Math.sin(s * 1.25) / Math.sin(1.25); return new THREE.Vector3(Math.cos(a) * r, H * (Math.cos(s * 1.25) - Math.cos(1.25)) / (1 - Math.cos(1.25)), Math.sin(a) * r); };

  function puntoDosel(k, u, s) {
    const e = s * (1 - 0.1 * 4 * u * (1 - u) * s * s), p = varilla(k, e).lerp(varilla(k + 1, e), u);                // el borde se recoge entre varillas
    p.y += 0.1 * Math.sin(Math.PI * u) * Math.sin(Math.PI * Math.min(1, e * 1.05)) - 0.05 * Math.sin(Math.PI * u) * e;
    return p;
  }

  function crearDosel() {
    const grupo = new THREE.Group(), NU = 20, NS = 40;
    const telas = [[0.82, 0.47, 0.06], [0.03, 0.08, 0.27]].map((c) => new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Vector3(...c) } }, side: THREE.DoubleSide,
      vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform vec3 uColor; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV), L = normalize(vec3(-0.45, 0.75, 0.5)); if (dot(n, v) < 0.0) n = -n;
          float hilo = 0.96 + 0.05 * sin(vUv.x * 420.0 * vUv.y) * sin(vUv.y * 460.0), tension = snoise(vec3(vUv.x * 7.0, vUv.y * 1.3, 2.0)) * (1.0 - vUv.y) * 0.18;
          float d = dot(n, L), costura = smoothstep(0.0, 0.03, min(vUv.x, 1.0 - vUv.x) * vUv.y) * smoothstep(1.0, 0.985, vUv.y);
          vec3 c = uColor * hilo * mix(0.55, 1.0, costura) * (1.0 + tension);
          vec3 luz = vec3(1.6, 1.5, 1.38) * max((d + 0.25) / 1.25, 0.0) + vec3(0.28, 0.34, 0.45) * (0.6 + 0.4 * n.y) + vec3(1.3, 1.05, 0.75) * max(-d, 0.0) * 0.75;   // la seda deja pasar la luz
          float brillo = pow(max(dot(normalize(L + v), n), 0.0), 26.0), f = 0.05 + 0.5 * pow(1.0 - max(dot(n, v), 0.0), 4.0);
          gl_FragColor = vec4(c * luz + (uColor * 0.7 + 0.12) * brillo * 0.7 + estudio(reflect(-v, n), 0.4) * f * 0.5, 1.0);
        }`,
    }));
    for (let k = 0; k < GAJOS; k++) {
      const pos = [], uv = [], ind = [], borde = [];
      for (let j = 0; j <= NS; j++) for (let i = 0; i <= NU; i++) {
        const p = puntoDosel(k, i / NU, 0.004 + 0.996 * j / NS); pos.push(p.x, p.y, p.z); uv.push(i / NU, j / NS);
        if (j === NS) borde.push(p);
        if (i && j) { const a = j * (NU + 1) + i; ind.push(a, a - 1, a - NU - 2, a, a - NU - 2, a - NU - 1); }
      }
      const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(ind); g.computeVertexNormals();
      grupo.add(new THREE.Mesh(g, telas[k % 2]), new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(borde), 30, 0.013, 6), telas[k % 2]));
    }
    return grupo;
  }

  function crearVarillas() {
    const grupo = new THREE.Group(), tubo = (pts, r) => grupo.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 40, r, 8), ACERO));
    for (let k = 0; k < GAJOS; k++) {
      const baja = (s) => varilla(k, s).add(new THREE.Vector3(0, -0.025, 0));
      tubo(Array.from({ length: 12 }, (_, i) => baja(0.02 + 0.98 * i / 11)), 0.018);
      const medio = baja(0.56), a = k / GAJOS * Math.PI * 2;
      tubo([new THREE.Vector3(Math.cos(a) * 0.11, -0.35, Math.sin(a) * 0.11), medio.clone().lerp(new THREE.Vector3(0, -0.35, 0), 0.5), medio], 0.016);
      const puntera = new THREE.Mesh(new THREE.SphereGeometry(0.05, 18, 14), LATON); puntera.position.copy(varilla(k, 1.0)); grupo.add(puntera);
    }
    const corredera = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.1, 0.34, 32), ACERO); corredera.position.y = -0.42;
    grupo.add(corredera);
    return grupo;
  }

  function crearBaston() {
    const grupo = new THREE.Group(), pieza = (g, m, y) => { const p = new THREE.Mesh(g, m); p.position.y = y; grupo.add(p); };
    pieza(new THREE.CylinderGeometry(0.05, 0.05, 3.7, 24), ACERO, -0.55); pieza(new THREE.CylinderGeometry(0.014, 0.05, 0.42, 24), ACERO, 1.5); pieza(new THREE.SphereGeometry(0.024, 14, 10), LATON, 1.72);
    pieza(new THREE.ConeGeometry(0.2, 0.12, 40), LATON, 1.3); pieza(new THREE.CylinderGeometry(0.095, 0.085, 0.16, 32), LATON, -2.42);
    const pts = [new THREE.Vector3(0, -2.45, 0), new THREE.Vector3(0, -2.8, 0), new THREE.Vector3(0, -3.05, 0)];
    for (let i = 1; i <= 14; i++) { const a = Math.PI + i / 14 * Math.PI * 1.06; pts.push(new THREE.Vector3(0.36 + 0.36 * Math.cos(a), -3.1 + 0.36 * Math.sin(a), 0)); }
    const fin = pts[pts.length - 1], punta = new THREE.Mesh(new THREE.SphereGeometry(0.088, 24, 18), LATON);
    punta.position.copy(fin);
    grupo.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 120, 0.085, 24), M.madera({ color: 0x8a4f2a, oscuro: 0x33160a, barniz: 0.55 })), punta);
    return grupo;
  }

  function crearLluvia() {
    const N = 230, S = 90, grupo = new THREE.Group(), TECHO = 3.6, SUELO = -3.7;
    const gotas = Array.from({ length: N }, () => { const r = 3.9 * Math.sqrt(azar()), a = azar() * 6.28, dentro = r < R * 0.97, s = Math.asin(Math.min(1, r / R * Math.sin(1.25))) / 1.25; return [Math.cos(a) * r, Math.sin(a) * r, dentro ? varilla(0, s).y : SUELO, azar(), 5.2 + azar() * 1.6, dentro]; });
    const g = new THREE.BufferGeometry(), p = new THREE.BufferAttribute(new Float32Array(N * 6), 3), c = new Float32Array(N * 6);
    for (let i = 0; i < N; i++) c.set([0.02, 0.03, 0.04, 0.42, 0.56, 0.75], i * 6);
    g.setAttribute("position", p); g.setAttribute("color", new THREE.BufferAttribute(c, 3));
    const trazos = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
    trazos.frustumCulled = false;
    const caen = gotas.filter((q) => q[5]).slice(0, S), salpica = M.particulas({ posiciones: new Float32Array(caen.length * 9), colores: new Float32Array(caen.length * 9), tamano: 0.05 }), sp = salpica.geometry.attributes.position, sc = salpica.geometry.attributes.aColor;
    grupo.add(trazos, salpica);
    function mover(t) {
      const caida = ([, , fin, f, v]) => { const largo = (TECHO - fin) / v + 0.45; return [((t / largo + f) % 1) * largo, v]; };
      gotas.forEach((q, i) => { const [s, v] = caida(q), y = Math.max(q[2], TECHO - s * v); p.setXYZ(i * 2, q[0], Math.max(q[2], Math.min(TECHO, y + 0.34)), q[1]); p.setXYZ(i * 2 + 1, q[0], y, q[1]); });
      caen.forEach((q, i) => {
        const [s, v] = caida(q), d = s - (TECHO - q[2]) / v, k = d > 0 ? (1 - d / 0.45) * 0.9 : 0;
        for (let j = 0; j < 3; j++) { const a = q[3] * 40 + j * 2.1, e = Math.max(d, 0); sp.setXYZ(i * 3 + j, q[0] + Math.cos(a) * e * 0.7, q[2] + 0.04 + e * 1.5 - e * e * 4, q[1] + Math.sin(a) * e * 0.7); sc.setXYZ(i * 3 + j, k * 0.6, k * 0.8, k); }
      });
      p.needsUpdate = sp.needsUpdate = sc.needsUpdate = true;
    }
    return { grupo, mover };
  }

  const paraguas = new THREE.Group(), lluvia = crearLluvia(), todo = new THREE.Group(), grupo = new THREE.Group();
  paraguas.add(crearDosel(), crearVarillas(), crearBaston());
  todo.add(paraguas, lluvia.grupo);
  todo.position.y = 0.95;
  const halo = M.halo({ color: 0x35608f, radio: 4.8, intensidad: 0.4 });
  grupo.add(halo, todo);
  escena.add(grupo);

  return {
    actualizar(t) {
      paraguas.rotation.y = t * 0.25;
      todo.rotation.set(-0.3, 0, -0.2 + Math.sin(t * 0.6) * 0.03);
      lluvia.mover(t);
      halo.material.uniforms.uT.value = t;
    },
  };
}
