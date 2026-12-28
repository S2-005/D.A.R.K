// BASE: jarrón de porcelana azul y blanca reparado con oro (kintsugi), con ramas de cerezo en flor que se mecen y pétalos
// que caen girando.
// Capas (cada una es una función):
//   dibujarPintura -> lienzo con cenefas, peonías, hojas y ramas en azul cobalto.
//   crearJarron    -> porcelana vidriada con la pintura y las grietas doradas.
//   crearRamas     -> ramas de cerezo; devuelve dónde van las flores.
//   crearFlor      -> cinco pétalos ahuecados en una malla.
//   crearFlores    -> flores y capullos sobre las ramas.
//   crearPetalos   -> pétalos sueltos; devuelve la función que los mueve.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 83;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const V3 = THREE.Vector3, o = new THREE.Object3D(), BASE = -2.75, ALTO = 3.05;

  function dibujarPintura() {
    const l = document.createElement("canvas"), x = l.getContext("2d"), W = 2048, H = 1024; l.width = W; l.height = H; x.fillStyle = "#000"; x.fillRect(0, 0, W, H); const g = (v) => `rgb(${v},${v},${v})`;
    const banda = (y, h, v) => { x.fillStyle = g(v); x.fillRect(0, y, W, h); };
    banda(966, 10, 230); banda(988, 26, 210); banda(60, 8, 230); banda(150, 10, 230); banda(800, 8, 230); banda(816, 4, 180); banda(256, 6, 220);
    x.strokeStyle = g(235); x.lineWidth = 8; for (let i = 0; i < 32; i++) { const a = i * 64, y = 78; x.beginPath(); x.moveTo(a, y + 60); x.lineTo(a, y); x.lineTo(a + 52, y); x.lineTo(a + 52, y + 44); x.lineTo(a + 20, y + 44); x.lineTo(a + 20, y + 22); x.lineTo(a + 36, y + 22); x.stroke(); }
    for (let i = 0; i < 24; i++) { const a = (i + 0.5) * W / 24; x.fillStyle = g(200); x.beginPath(); x.moveTo(a - 40, 826); x.quadraticCurveTo(a - 38, 910, a, 955); x.quadraticCurveTo(a + 38, 910, a + 40, 826); x.fill(); x.fillStyle = "#000"; x.beginPath(); x.moveTo(a - 24, 836); x.quadraticCurveTo(a - 22, 896, a, 926); x.quadraticCurveTo(a + 22, 896, a + 24, 836); x.fill(); x.fillStyle = g(150); x.beginPath(); x.ellipse(a, 862, 9, 26, 0, 0, 6.3); x.fill(); }
    for (let i = 0; i < 32; i++) { x.strokeStyle = g(190); x.lineWidth = 5; for (let k = 1; k < 4; k++) { x.beginPath(); x.arc((i + 0.5) * 64, 250, k * 15, Math.PI, 0); x.stroke(); } }
    const hoja = (a, b, r, giro, v) => { x.save(); x.translate(a, b); x.rotate(giro); x.fillStyle = g(v); x.beginPath(); x.moveTo(0, 0); x.quadraticCurveTo(r * 0.5, -r * 0.36, r, 0); x.quadraticCurveTo(r * 0.5, r * 0.36, 0, 0); x.fill(); x.strokeStyle = g(30); x.lineWidth = 3; x.beginPath(); x.moveTo(6, 0); x.lineTo(r * 0.9, 0); x.stroke(); x.restore(); };
    const peonia = (a, b, r) => { for (let c = 4; c > 0; c--) { const n = 5 + c * 2, d = r * c / 4; for (let i = 0; i < n; i++) { const t = i / n * 6.283 + c * 0.6, u = a + Math.cos(t) * d * 0.62, v = b + Math.sin(t) * d * 0.62, q = x.createRadialGradient(a, b, d * 0.3, u, v, d * 0.75); q.addColorStop(0, g(225)); q.addColorStop(0.75, g(60)); q.addColorStop(1, g(20)); x.fillStyle = q; x.beginPath(); x.arc(u, v, d * 0.42, 0, 6.3); x.fill(); x.strokeStyle = g(235); x.lineWidth = 4; x.stroke(); } } x.fillStyle = g(240); for (let i = 0; i < 12; i++) { x.beginPath(); x.arc(a + (azar() - 0.5) * r * 0.3, b + (azar() - 0.5) * r * 0.3, 4, 0, 6.3); x.fill(); } };
    for (let i = 0; i < 4; i++) { const a = 256 + i * 512, b = 520 + (i % 2 ? 50 : -30); x.strokeStyle = g(215); x.lineWidth = 10; x.beginPath(); x.moveTo(a - 256, b + 120); x.bezierCurveTo(a - 150, b - 160, a + 150, b + 220, a + 256, b + (i % 2 ? -200 : 40) + 120); x.stroke(); for (let k = 0; k < 11; k++) { const t = k / 11 * 6.283 + 0.3; hoja(a + Math.cos(t) * 118, b + Math.sin(t) * 112, 78 + azar() * 40, t + (azar() - 0.5) * 0.7, 130 + azar() * 100); } peonia(a, b, 128); for (let k = 0; k < 7; k++) hoja(a + 256 + (azar() - 0.5) * 150, 340 + azar() * 400, 60, azar() * 6.3, 150 + azar() * 80); }
    const t = new THREE.CanvasTexture(l); t.wrapS = THREE.RepeatWrapping; t.anisotropy = 16; return t;
  }

  function crearJarron() {
    const c = new THREE.CatmullRomCurve3([[0.62, 0], [0.66, 0.05], [0.64, 0.14], [0.86, 0.6], [1.2, 1.25], [1.32, 1.75], [1.16, 2.2], [0.72, 2.52], [0.5, 2.72], [0.5, 2.88], [0.62, 3.02], [0.66, 3.05], [0.6, 3.03], [0.45, 2.85], [0.44, 2.6]].map(([x, y]) => new V3(x, y, 0))), pts = c.getPoints(150).map((p) => new THREE.Vector2(p.x, p.y)), material = new THREE.ShaderMaterial({ uniforms: { uMapa: { value: dibujarPintura() }, uT: { value: 0 } }, side: THREE.DoubleSide,
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform sampler2D uMapa; uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV;
        vec3 h3(vec3 p) { return fract(sin(vec3(dot(p, vec3(127.1, 311.7, 74.7)), dot(p, vec3(269.5, 183.3, 246.1)), dot(p, vec3(113.5, 271.9, 124.6)))) * 43758.5453); }
        float grieta(vec3 p) { vec3 i = floor(p), f = p - i, m = vec3(0.0); float a = 9.0; for (int x = -1; x < 2; x++) for (int y = -1; y < 2; y++) for (int z = -1; z < 2; z++) { vec3 g = vec3(float(x), float(y), float(z)), r = g + h3(i + g) - f; float d = dot(r, r); if (d < a) { a = d; m = r; } } float b = 9.0; for (int x = -1; x < 2; x++) for (int y = -1; y < 2; y++) for (int z = -1; z < 2; z++) { vec3 g = vec3(float(x), float(y), float(z)), r = g + h3(i + g) - f; vec3 q = r - m; if (dot(q, q) > 1e-4) b = min(b, dot(0.5 * (m + r), normalize(q))); } return b; }
        void main() {
          vec3 v = normalize(vV), n = normalize(vN); if (dot(n, v) < 0.0) n = -n; float r = length(vP.xz), dentro = step(2.55, vP.y) * step(r, 0.475 + 0.17 * smoothstep(2.88, 3.05, vP.y)), a = atan(vP.z, vP.x) / 6.28319, a2 = fract(a + 0.5) - 0.5; vec2 u = vec2(a, vP.y / ${ALTO.toFixed(2)}); float px = min(fwidth(a), fwidth(a2)), pin = textureGrad(uMapa, u, vec2(px, 0.0), vec2(0.0, fwidth(u.y))).r * (1.0 - dentro); pin *= 0.82 + 0.25 * snoise(vP * 5.0);
          vec3 q = vP * vec3(0.85, 0.72, 0.85) + 0.09 * vec3(snoise(vP * 3.0), snoise(vP * 3.0 + 9.0), snoise(vP * 3.0 + 21.0)) + vec3(0.3, 0.0, 0.2); float g = grieta(q), w = 0.02 + 0.008 * snoise(vP * 4.0), oro = smoothstep(w, w * 0.6, g) * step(vP.y, 3.0) * (1.0 - dentro);
          float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), f = 0.05 + 0.7 * pow(1.0 - max(dot(n, v), 0.0), 4.0); vec3 c = mix(vec3(0.72, 0.76, 0.8), vec3(0.006, 0.035, 0.27), clamp(pin * 1.9, 0.0, 1.0)); c *= 0.85 * d + 0.22 + 0.1 * n.y; c += estudio(reflect(-v, n), 0.03) * f * 1.1; c += (vec3(0.25, 0.3, 0.4) * pow(1.0 - max(dot(n, v), 0.0), 2.0)) * 0.3;
          vec3 no = normalize(n + 0.25 * vec3(snoise(vP * 26.0), snoise(vP * 26.0 + 5.0), 0.0)); vec3 co = vec3(1.0, 0.62, 0.18) * (estudio(reflect(-v, no), 0.2) * 1.1 + 0.35 * d + 0.14) + vec3(1.2, 0.65, 0.15) * pow(max(0.0, sin(vP.y * 2.2 + a * 6.28 - uT * 1.1)), 24.0) * 0.8; c = mix(c, co, oro); c *= mix(1.0, 0.16, dentro); gl_FragColor = vec4(c, 1.0);
        }` });
    const m = new THREE.Mesh(new THREE.LatheGeometry(pts, 160), material); m.position.y = BASE; return { malla: m, material };
  }

  function crearRamas() {
    const g = new THREE.Group(), CORTEZA = M.solido({ color: 0x4a2c20, rugosidad: 0.75, grano: 0.8, escala: 14 }), flores = [], rama = (p, dir, largo, r, nivel) => { const pts = [p.clone()], d = dir.clone(), q = p.clone(), N = 7; for (let i = 0; i < N; i++) { d.add(new V3((azar() - 0.5) * 0.5, (azar() - 0.35) * 0.3, (azar() - 0.5) * 0.5)).normalize(); q.addScaledVector(d, largo / N); pts.push(q.clone()); }
      const c = new THREE.CatmullRomCurve3(pts), S = 40, t = new THREE.TubeGeometry(c, S, r, 9), a = t.attributes.position; for (let i = 0; i <= S; i++) { const e = c.getPointAt(i / S), k = 1 - 0.72 * i / S; for (let j = 0; j <= 9; j++) { const n = i * 10 + j; a.setXYZ(n, e.x + (a.getX(n) - e.x) * k, e.y + (a.getY(n) - e.y) * k, e.z + (a.getZ(n) - e.z) * k); } } t.computeVertexNormals(); g.add(new THREE.Mesh(t, CORTEZA));
      const F = nivel === 0 ? 7 : 8; for (let i = 0; i < F; i++) { const u = nivel === 0 ? 0.45 + 0.55 * i / F : 0.2 + 0.8 * i / (F - 1), e = c.getPointAt(Math.min(1, u)), n = new V3(azar() - 0.5, azar() - 0.2, azar() - 0.3).normalize(); flores.push({ p: e.addScaledVector(n, 0.05), n, k: 0.7 + 0.5 * azar() }); }
      if (nivel < 2) for (let i = 0; i < (nivel ? 2 : 4); i++) { const u = nivel ? 0.35 + 0.3 * i : 0.34 + 0.17 * i, e = c.getPointAt(u), n = c.getTangentAt(u).add(new V3((i % 2 ? 1 : -1) * (0.5 + azar() * 0.5), azar() * 0.4, (azar() - 0.4) * 0.9)).normalize(); rama(e, n, largo * (nivel ? 0.5 : 0.45), r * (nivel ? 0.6 : 0.5), nivel + 1); } };
    rama(new V3(0.05, 2.3, 0), new V3(0.42, 1, 0.05).normalize(), 3.0, 0.075, 0); rama(new V3(-0.08, 2.3, 0.05), new V3(-0.5, 1, 0.12).normalize(), 2.6, 0.065, 0); rama(new V3(0, 2.3, -0.05), new V3(-0.02, 1, -0.1).normalize(), 2.7, 0.055, 1); g.position.y = BASE; return { grupo: g, flores };
  }

  const PETALO = new THREE.ShaderMaterial({ side: THREE.DoubleSide, vertexShader: `attribute float aR; varying float vR; varying vec3 vN; varying vec3 vV; varying float vI; void main() { mat4 m = modelViewMatrix; vI = 0.0;
    #ifdef USE_INSTANCING
      m = m * instanceMatrix; vI = fract(float(gl_InstanceID) * 0.618);
    #endif
    vR = aR; vN = mat3(m) * normal; vec4 mv = m * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `varying float vR; varying vec3 vN; varying vec3 vV; varying float vI; void main() { vec3 v = normalize(vV), n = normalize(vN); float d = dot(n, normalize(vec3(-0.45, 0.75, 0.5))), f = pow(1.0 - abs(dot(n, v)), 2.0); vec3 c = mix(vec3(0.75, 0.06, 0.2), mix(vec3(0.95, 0.5, 0.6), vec3(1.0, 0.78, 0.82), vI), smoothstep(0.08, 0.55, vR)); if (vR < 0.0) c = vec3(1.0, 0.7, 0.15); gl_FragColor = vec4(c * (0.4 + 0.4 * max(d, 0.0) + 0.24 * max(-d, 0.0)) + vec3(0.25, 0.1, 0.14) * f, 1.0); }` });

  function crearFlor(petalos) {
    const pos = [], r = [], ind = [], NU = 7, NV = 6; for (let k = 0; k < petalos; k++) { const a = k / 5 * 6.283, b = pos.length / 3; for (let i = 0; i <= NU; i++) for (let j = 0; j <= NV; j++) { const u = i / NU, v = j / NV * 2 - 1, w = 0.42 * Math.sin(Math.PI * (0.06 + 0.8 * u)) ** 0.75, l = u * (1 - 0.12 * Math.exp(-v * v * 10) * u ** 6), x = l, y = v * w, z = 0.32 * u * u + 0.22 * v * v * u; pos.push(x * Math.cos(a) - y * Math.sin(a), x * Math.sin(a) + y * Math.cos(a), z); r.push(u); } for (let i = 0; i < NU; i++) for (let j = 0; j < NV; j++) { const p = b + i * (NV + 1) + j, q = p + NV + 1; ind.push(p, q, p + 1, p + 1, q, q + 1); } }
    if (petalos > 1) for (let k = 0; k < 9; k++) { const a = k * 2.4, d = 0.1 + 0.16 * (k % 3) / 2, b = pos.length / 3, e = 0.035; pos.push(Math.cos(a) * d - e, Math.sin(a) * d, 0.3, Math.cos(a) * d + e, Math.sin(a) * d, 0.3, Math.cos(a) * d, Math.sin(a) * d + e * 1.6, 0.32); r.push(-1, -1, -1); ind.push(b, b + 1, b + 2); }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("aR", new THREE.Float32BufferAttribute(r, 1)); g.setIndex(ind); g.computeVertexNormals(); return g;
  }

  function crearFlores(lista) { const m = new THREE.InstancedMesh(crearFlor(5), PETALO, lista.length * 2), z = new V3(0, 0, 1); lista.forEach((f, i) => { for (let k = 0; k < 2; k++) { const n = f.n.clone().add(new V3((azar() - 0.5) * 1.6 * k, (azar() - 0.5) * 1.6 * k, 0.35)).normalize(); o.position.copy(f.p).addScaledVector(n, 0.03 + 0.07 * k); o.quaternion.setFromUnitVectors(z, n); o.rotateZ(azar() * 6.3); o.scale.setScalar(0.15 * f.k * (k ? 0.75 : 1)); o.updateMatrix(); m.setMatrixAt(i * 2 + k, o.matrix); } }); o.quaternion.identity(); m.frustumCulled = false; return m; }

  function crearPetalos() { const N = 26, m = new THREE.InstancedMesh(crearFlor(1), PETALO, N), d = Array.from({ length: N }, () => [(azar() - 0.5) * 4.2, azar(), (azar() - 0.3) * 2.2, azar() * 6.3, 0.07 + azar() * 0.05]); m.frustumCulled = false; return { malla: m, mover(t) { d.forEach(([x, f, z, a, v], i) => { const u = (t * v + f) % 1; o.position.set(x + 0.45 * Math.sin(t * 0.8 + a) + 0.5 * u, 2.6 - 5.4 * u, z + 0.3 * Math.cos(t * 0.7 + a)); o.rotation.set(t * 1.3 + a, t * 0.9 + a * 2, a); o.scale.setScalar(0.17 * Math.min(1, Math.min(u, 1 - u) * 12) + 0.0001); o.updateMatrix(); m.setMatrixAt(i, o.matrix); }); m.instanceMatrix.needsUpdate = true; } }; }

  const jarron = crearJarron(), ramas = crearRamas(), petalos = crearPetalos(), pieza = new THREE.Group(), copa = new THREE.Group(), grupo = new THREE.Group(), flores = crearFlores(ramas.flores); flores.position.y = BASE;
  copa.add(ramas.grupo, flores); pieza.add(jarron.malla, copa);
  const halo = M.halo({ color: 0x9c4a66, radio: 4.6, intensidad: 0.36 });
  grupo.add(halo, pieza, petalos.malla); grupo.scale.setScalar(1.03);
  escena.add(grupo);

  return {
    actualizar(t) {
      jarron.material.uniforms.uT.value = t; halo.material.uniforms.uT.value = t; petalos.mover(t);
      pieza.rotation.y = t * 0.16; copa.rotation.z = 0.012 * Math.sin(t * 0.9); copa.rotation.x = 0.01 * Math.sin(t * 0.7);
    },
  };
}
