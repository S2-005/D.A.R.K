// BASE: copa de campeón de oro pulido: cuerpo gallonado, estrella en relieve entre laureles, asas de voluta, nudo
// torneado y peana de mármol negro veteado con placa. La envuelve una lluvia lenta de confeti dorado.
// Capas (cada una es una función):
//   torneado       -> perfil [radio, y] suavizado y girado; `gallones` talla el bajo de la copa.
//   crearCopa      -> copa por fuera y por dentro, nudo y pie.
//   crearAsas      -> dos asas en S con su voluta.
//   crearEmblema   -> estrella facetada y dos ramas de laurel.
//   crearPeana     -> mármol en dos cuerpos, filetes y placa grabada.
//   crearConfeti   -> laminillas de oro que caen girando.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 41;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const ORO = M.metal({ color: 0xf0b43c, rugosidad: 0.09, patina: 0.03 }), MATE = M.metal({ color: 0xd99a30, rugosidad: 0.32, patina: 0.1 });

  function torneado(perfil, material, gallones = 0) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(260).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y)), g = new THREE.LatheGeometry(pts, gallones ? gallones * 12 : 128), p = g.attributes.position;
    if (gallones) {
      for (let i = 0; i < p.count; i++) { const y = p.getY(i), k = Math.max(0, Math.min(1, (0.72 - y) / 0.16)) * Math.max(0, Math.min(1, (y - 0.02) / 0.15)), f = 1 + 0.045 * k * Math.abs(Math.sin(Math.atan2(p.getZ(i), p.getX(i)) * gallones / 2)); p.setX(i, p.getX(i) * f); p.setZ(i, p.getZ(i) * f); }
      g.computeVertexNormals();
    }
    return new THREE.Mesh(g, material);
  }

  function crearCopa() {
    const grupo = new THREE.Group();
    grupo.add(torneado([[0.2, 0], [0.5, 0.06], [0.88, 0.28], [1.12, 0.62], [1.2, 1.0], [1.2, 1.5], [1.25, 2.0], [1.36, 2.36], [1.45, 2.48], [1.47, 2.53], [1.43, 2.57], [1.36, 2.53], [1.26, 2.36], [1.15, 2.0], [1.1, 1.5], [1.05, 0.8], [0.6, 0.35], [0, 0.25]], ORO, 28));
    for (const [r, y, g] of [[1.165, 0.75, 0.028], [1.225, 1.88, 0.022], [1.245, 1.97, 0.022]]) { const a = new THREE.Mesh(new THREE.TorusGeometry(r, g, 14, 140).rotateX(Math.PI / 2), ORO); a.position.y = y; grupo.add(a); }
    grupo.add(torneado([[0.22, 0.04], [0.16, -0.05], [0.14, -0.12], [0.24, -0.18], [0.31, -0.28], [0.24, -0.38], [0.13, -0.44], [0.12, -0.6], [0.17, -0.78], [0.32, -0.96], [0.62, -1.08], [0.78, -1.13], [0.82, -1.18], [0.82, -1.25], [0.76, -1.28], [0, -1.28]], ORO));
    return grupo;
  }

  function crearAsas() {
    const grupo = new THREE.Group();
    for (const s of [1, -1]) {
      const pts = [[1.22, 2.12], [1.55, 2.32], [1.95, 2.2], [2.08, 1.8], [1.95, 1.35], [1.6, 1.0], [1.3, 0.72], [1.12, 0.5]].map(([x, y]) => new THREE.Vector3(s * x, y, 0)), curva = new THREE.CatmullRomCurve3(pts), N = 120, K = 20, g = new THREE.TubeGeometry(curva, N, 1, K), p = g.attributes.position;
      for (let i = 0; i < p.count; i++) { const u = Math.floor(i / (K + 1)) / N, c = curva.getPointAt(u), r = 0.075 + 0.045 * Math.sin(Math.PI * u); p.setXYZ(i, c.x + (p.getX(i) - c.x) * r, c.y + (p.getY(i) - c.y) * r, (p.getZ(i) - c.z) * r * 1.35); }
      g.computeVertexNormals();
      grupo.add(new THREE.Mesh(g, ORO));
      const voluta = Array.from({ length: 40 }, (_, i) => { const a = i / 39 * 7.6, r = 0.27 * (1 - i / 48); return new THREE.Vector3(s * (1.8 - Math.cos(a) * r), 2.5 + Math.sin(a) * r * 0.95 - 0.02, 0); });
      grupo.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(voluta), 120, 0.052, 14), ORO));
      const boton = new THREE.Mesh(new THREE.SphereGeometry(0.085, 24, 18), ORO); boton.position.copy(voluta[39]); grupo.add(boton);
    }
    return grupo;
  }

  function crearEmblema() {
    const grupo = new THREE.Group(), pos = [], pico = (i) => { const a = Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 0.16 : 0.4; return [Math.cos(a) * r, Math.sin(a) * r, 0]; };
    for (let i = 0; i < 10; i++) pos.push(0, 0, 0.13, ...pico(i), ...pico(i + 1));
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
    const estrella = new THREE.Mesh(g, ORO); estrella.position.set(0, 1.36, 1.215); grupo.add(estrella);
    const hoja = new THREE.SphereGeometry(1, 20, 14).scale(0.052, 0.125, 0.03), N = 9, hojas = new THREE.InstancedMesh(hoja, MATE, N * 4), m = new THREE.Matrix4(), uno = new THREE.Vector3(1, 1, 1);
    let k = 0;
    for (const s of [1, -1]) for (let i = 0; i < N; i++) for (const d of [0.5, -0.5]) {
      const a = -Math.PI / 2 + s * (0.25 + i * 0.255), x = Math.cos(a) * 0.55, y = 1.34 + Math.sin(a) * 0.52, lado = Math.asin(Math.min(1, x / 1.2));
      const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(0, lado, 0)).multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), a + (s > 0 ? 0 : Math.PI) + s * d));
      hojas.setMatrixAt(k++, m.compose(new THREE.Vector3(x + Math.cos(a) * d * 0.09, y + Math.sin(a) * d * 0.09, Math.cos(lado) * 1.215), q, uno));
    }
    grupo.add(hojas);
    return grupo;
  }

  function crearPeana() {
    const grupo = new THREE.Group(), marmol = new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() { vec3 n = normalize(vN), v = normalize(vV), q = vP * 1.5 + 0.55 * vec3(fbm(vP * 1.3), fbm(vP * 1.3 + 5.0), fbm(vP * 1.3 + 9.0));
          float veta = pow(1.0 - abs(snoise(q)), 14.0) + 0.45 * pow(1.0 - abs(snoise(q * 2.3 + 4.0)), 18.0);
          vec3 c = vec3(0.012, 0.013, 0.017) + vec3(0.5, 0.42, 0.3) * veta * 0.55; float d = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.25) / 1.25, 0.0);
          gl_FragColor = vec4(c * (1.5 * d + 0.3) + estudio(reflect(-v, n), 0.05) * (0.055 + 0.9 * pow(1.0 - max(dot(n, v), 0.0), 5.0)), 1.0); }`,
    });
    const bloque = (w, h, y, r = 0.12) => {
      const s = new THREE.Shape(), a = w / 2 - r - 0.04;
      s.absarc(a, a, r, 0, Math.PI / 2); s.absarc(-a, a, r, Math.PI / 2, Math.PI); s.absarc(-a, -a, r, Math.PI, Math.PI * 1.5); s.absarc(a, -a, r, Math.PI * 1.5, Math.PI * 2);
      return new THREE.ExtrudeGeometry(s, { depth: h - 0.08, bevelEnabled: true, bevelThickness: 0.04, bevelSize: 0.04, bevelSegments: 5, curveSegments: 12 }).translate(0, 0, 0.04).rotateX(-Math.PI / 2).translate(0, y, 0);
    };
    grupo.add(new THREE.Mesh(bloque(1.95, 0.95, -2.25), marmol), new THREE.Mesh(bloque(2.35, 0.3, -2.58), marmol), new THREE.Mesh(bloque(2.05, 0.09, -2.3, 0.14), ORO));
    // Placa con el texto grabado en un lienzo.
    const T = 512, c = document.createElement("canvas"); c.width = T; c.height = 200;
    const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, T, 200); g.fillStyle = "#1a1005"; g.strokeStyle = "#5b3d10"; g.lineWidth = 5; g.strokeRect(14, 14, T - 28, 172); g.textAlign = "center"; g.textBaseline = "middle";
    g.font = "bold 62px Georgia, serif"; g.fillText("CAMPEÓN", T / 2, 78); g.font = "36px Georgia, serif"; g.fillText("· MMXXVI ·", T / 2, 140);
    const tex = new THREE.CanvasTexture(c); tex.anisotropy = 16;
    const placa = new THREE.Mesh(new THREE.PlaneGeometry(1.36, 0.53), new THREE.ShaderMaterial({ uniforms: { uTex: { value: tex } },
      vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} uniform sampler2D uTex; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() { vec3 n = normalize(vN), v = normalize(vV); gl_FragColor = vec4(vec3(0.87, 0.5, 0.09) * (estudio(reflect(-v, n), 0.3) + 0.55 * estudio(n, 1.0) + 0.1) * mix(0.12, 1.0, texture2D(uTex, vUv).r), 1.0); }` }));
    placa.position.set(0, -1.78, 0.985);
    grupo.add(placa);
    return grupo;
  }

  function crearConfeti() {
    const N = 90, malla = new THREE.InstancedMesh(new THREE.PlaneGeometry(0.075, 0.12), ORO, N), m = new THREE.Matrix4(), e = new THREE.Euler(), q = new THREE.Quaternion(), v = new THREE.Vector3(), s = new THREE.Vector3();
    const base = Array.from({ length: N }, () => [azar(), 1.9 + 1.9 * azar(), azar() * 6.28, azar(), 0.5 + 0.7 * azar()]);
    malla.frustumCulled = false;
    function mover(t) {
      base.forEach(([f, r, a, b, k], i) => {
        const u = (f + t * 0.055 * (0.7 + 0.6 * b)) % 1;
        q.setFromEuler(e.set(t * (1.2 + b * 2) + a, t * 1.1 + a * 3, a)); s.setScalar(k * Math.min(1, Math.sin(Math.PI * u) * 3));
        malla.setMatrixAt(i, m.compose(v.set(Math.cos(a) * r + Math.sin(t + a * 4) * 0.14, 3.6 - 6.6 * u, Math.sin(a) * r), q, s));
      });
      malla.instanceMatrix.needsUpdate = true;
    }
    return { malla, mover };
  }

  const trofeo = new THREE.Group(), confeti = crearConfeti(), grupo = new THREE.Group();
  trofeo.add(crearCopa(), crearAsas(), crearEmblema(), crearPeana());
  const halo = M.halo({ color: 0xb07a24, radio: 4.8, intensidad: 0.45 });
  grupo.add(halo, trofeo, confeti.malla);
  escena.add(grupo);

  return {
    actualizar(t) {
      trofeo.rotation.set(0.04, -0.3 + Math.sin(t * 0.35) * 0.55, 0);
      confeti.mover(t);
      halo.material.uniforms.uT.value = t;
    },
  };
}
