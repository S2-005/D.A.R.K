// BASE: molécula de cafeína en bolas y varillas con su estructura real (8 carbonos, 10 hidrógenos, 4 nitrógenos y 2
// oxígenos): átomos de esmalte, enlaces por los que corre energía, vibración térmica y electrones en órbita.
// Datos: ATOMOS (elemento y posición) y ENLACES (pares unidos y orden del enlace).
// Capas (cada una es una función):
//   crearAtomos     -> esferas pulidas con brillo interior por elemento.
//   crearEnlaces    -> varillas de dos colores con pulsos de luz; dobles donde toca.
//   crearNube       -> velo de densidad electrónica alrededor.
//   crearOrbitas    -> electrones con estela.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const V3 = THREE.Vector3, o = new THREE.Object3D(), uT = { value: 0 }, Y = new V3(0, 1, 0);
  const TIPO = { C: { r: 0.4, c: [0.05, 0.055, 0.07], g: [0.12, 0.3, 0.42] }, N: { r: 0.38, c: [0.03, 0.12, 0.85], g: [0.05, 0.3, 1.2] }, O: { r: 0.37, c: [0.85, 0.03, 0.03], g: [1.2, 0.12, 0.05] }, H: { r: 0.25, c: [0.78, 0.8, 0.84], g: [0.3, 0.4, 0.5] } };
  const ATOMOS = [["N", -1.21, 0.7, 0], ["C", -1.21, -0.7, 0], ["N", 0, -1.4, 0], ["C", 1.21, -0.7, 0], ["C", 1.21, 0.7, 0], ["C", 0, 1.4, 0], ["N", 2.54, 1.13, 0], ["C", 3.36, 0, 0], ["N", 2.54, -1.13, 0], ["O", 0, 2.64, 0], ["O", -2.28, -1.32, 0], ["C", -2.48, 1.43, 0], ["C", 0, -2.87, 0], ["C", 2.98, 2.53, 0], ["H", 4.44, 0, 0]];
  const ENLACES = [[0, 1, 1], [1, 2, 1], [2, 3, 1], [3, 4, 2], [4, 5, 1], [5, 0, 1], [4, 6, 1], [6, 7, 1], [7, 8, 2], [8, 3, 1], [5, 9, 2], [1, 10, 2], [0, 11, 1], [2, 12, 1], [6, 13, 1], [7, 14, 1]];
  // Tres hidrógenos en tetraedro por cada metilo: índice del carbono y del átomo al que va unido.
  for (const [c, a] of [[11, 0], [12, 2], [13, 6]]) { const p = new V3(...ATOMOS[c].slice(1)), d = p.clone().sub(new V3(...ATOMOS[a].slice(1))).normalize(), u = new V3(0, 0, 1), w = new V3().crossVectors(d, u); for (let k = 0; k < 3; k++) { const g = k / 3 * 6.28319 + 0.5, h = p.clone().addScaledVector(d, 0.37).addScaledVector(u, 1.03 * Math.cos(g)).addScaledVector(w, 1.03 * Math.sin(g)); ATOMOS.push(["H", h.x, h.y, h.z]); ENLACES.push([c, ATOMOS.length - 1, 1]); } }
  const base = ATOMOS.map(([, x, y, z]) => new V3(x - 0.75, y - 0.05, z)), actual = base.map((p) => p.clone());

  function crearAtomos() {
    const N = ATOMOS.length, g = new THREE.SphereGeometry(1, 56, 40), c = new Float32Array(N * 3), l = new Float32Array(N * 3); ATOMOS.forEach(([e], i) => { c.set(TIPO[e].c, i * 3); l.set(TIPO[e].g, i * 3); }); g.setAttribute("aColor", new THREE.InstancedBufferAttribute(c, 3)); g.setAttribute("aLuz", new THREE.InstancedBufferAttribute(l, 3));
    const m = new THREE.InstancedMesh(g, new THREE.ShaderMaterial({ uniforms: { uT }, vertexShader: `attribute vec3 aColor; attribute vec3 aLuz; varying vec3 vC; varying vec3 vL; varying vec3 vN; varying vec3 vV; varying float vI; void main() { vC = aColor; vL = aLuz; vI = float(gl_InstanceID); vN = normalMatrix * mat3(instanceMatrix) * normal; vec4 mv = modelViewMatrix * instanceMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.estudioGLSL} uniform float uT; varying vec3 vC; varying vec3 vL; varying vec3 vN; varying vec3 vV; varying float vI; void main() { vec3 n = normalize(vN), v = normalize(vV); float ndv = max(dot(n, v), 0.0), f = pow(1.0 - ndv, 3.0), d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), p = 0.6 + 0.4 * sin(uT * 1.6 + vI * 1.7); vec3 c = vC * (0.3 + 0.95 * d) + vL * (0.75 * f + 0.1 * pow(1.0 - ndv, 1.2)) * p; c += estudio(reflect(-v, n), 0.04) * (0.09 + 0.55 * f); gl_FragColor = vec4(c, 1.0); }` }), N); m.frustumCulled = false; return m;
  }

  function crearEnlaces() {
    const lista = []; ENLACES.forEach(([a, b, k], i) => { if (k === 2) lista.push([a, b, 0.115, 0.068, i], [a, b, -0.115, 0.068, i]); else lista.push([a, b, 0, 0.095, i]); }); const N = lista.length, g = new THREE.CylinderGeometry(1, 1, 1, 28, 1, true), ca = new Float32Array(N * 3), cb = new Float32Array(N * 3); lista.forEach(([a, b], i) => { ca.set(TIPO[ATOMOS[a][0]].c.map((x) => x + 0.03), i * 3); cb.set(TIPO[ATOMOS[b][0]].c.map((x) => x + 0.03), i * 3); }); g.setAttribute("aA", new THREE.InstancedBufferAttribute(ca, 3)); g.setAttribute("aB", new THREE.InstancedBufferAttribute(cb, 3));
    const m = new THREE.InstancedMesh(g, new THREE.ShaderMaterial({ uniforms: { uT }, vertexShader: `attribute vec3 aA; attribute vec3 aB; varying vec3 vA; varying vec3 vB; varying float vY; varying vec3 vN; varying vec3 vV; varying float vI; void main() { vA = aA; vB = aB; vY = position.y + 0.5; vI = float(gl_InstanceID); vN = normalMatrix * mat3(instanceMatrix) * (normal * vec3(1.0, 0.0, 1.0)); vec4 mv = modelViewMatrix * instanceMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.estudioGLSL} uniform float uT; varying vec3 vA; varying vec3 vB; varying float vY; varying vec3 vN; varying vec3 vV; varying float vI; void main() { vec3 n = normalize(vN), v = normalize(vV); float f = pow(1.0 - max(dot(n, v), 0.0), 3.0), d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0); vec3 c = mix(vA, vB, smoothstep(0.48, 0.52, vY)) * (0.35 + 0.95 * d) + estudio(reflect(-v, n), 0.12) * (0.1 + 0.4 * f); float s = fract(uT * 0.45 + vI * 0.37), p = exp(-pow((vY - mix(-0.2, 1.2, s)) / 0.09, 2.0)); c += vec3(0.25, 1.1, 1.4) * p; gl_FragColor = vec4(c, 1.0); }` }), N); m.frustumCulled = false;
    return { malla: m, colocar() { lista.forEach(([a, b, dx, r], i) => { const p = actual[a], q = actual[b], d = q.clone().sub(p), l = d.length(); d.normalize(); const lat = new V3(-d.y, d.x, 0).normalize(); o.position.copy(p).add(q).multiplyScalar(0.5).addScaledVector(lat, dx); o.quaternion.setFromUnitVectors(Y, d); o.scale.set(r, l, r); o.updateMatrix(); m.setMatrixAt(i, o.matrix); }); o.quaternion.identity(); m.instanceMatrix.needsUpdate = true; } };
  }

  function crearNube() { const N = ATOMOS.length, m = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({ uniforms: { uT }, vertexShader: `varying vec2 vUv; varying float vI; void main() { vUv = uv; vI = float(gl_InstanceID); vec4 mv = modelViewMatrix * vec4(instanceMatrix[3].xyz, 1.0); mv.xy += position.xy * 3.0; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.ruidoGLSL} uniform float uT; varying vec2 vUv; varying float vI; void main() { vec2 p = (vUv - 0.5) * 2.0; float r = length(p), n = 0.65 + 0.35 * snoise(vec3(p * 2.2, uT * 0.25 + vI * 3.0)); gl_FragColor = vec4(mix(vec3(0.05, 0.35, 0.6), vec3(0.3, 0.12, 0.6), fract(vI * 0.37)) * pow(max(0.0, 1.0 - r), 2.0) * n * 0.16, 1.0); }`, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }), N); m.frustumCulled = false; m.renderOrder = -1; return m; }

  function crearOrbitas() {
    const g = new THREE.Group(), lista = []; [[4.75, 3.7, 1.25, 0.2, 0.42], [4.5, 3.9, -1.2, 0.5, -0.36], [4.9, 3.5, 1.5, -0.55, 0.3]].forEach(([a, b, rx, rz, v], k) => { const h = new THREE.Group(), N = 240, p = new Float32Array((N + 1) * 3), u = new Float32Array(N + 1); for (let i = 0; i <= N; i++) { const t = i / N * 6.28319; p.set([a * Math.cos(t), b * Math.sin(t), 0], i * 3); u[i] = i / N; } const e = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(Array.from({ length: 90 }, (_, i) => new V3(a * Math.cos(i / 90 * 6.28319), b * Math.sin(i / 90 * 6.28319), 0)), true), 260, 0.018, 8, true), m = new THREE.Mesh(e, new THREE.ShaderMaterial({ uniforms: { uF: { value: 0 } }, vertexShader: `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`, fragmentShader: `uniform float uF; varying vec2 vUv; void main() { float s = fract((uF - vUv.x) * ${v > 0 ? "1.0" : "-1.0"}), t = pow(1.0 - s, 7.0); gl_FragColor = vec4(vec3(0.08, 0.3, 0.42) + vec3(0.5, 1.5, 1.8) * t, 0.22 + 0.78 * t); }`, transparent: true, depthWrite: false })), el = new THREE.Mesh(new THREE.SphereGeometry(0.095, 24, 16), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.1, 2.0, 2.3) })); h.add(m, el); h.rotation.set(rx, 0, rz); g.add(h); lista.push([el, m, a, b, v, k]); }); return { grupo: g, mover(t) { for (const [el, m, a, b, v, k] of lista) { const f = (((t * v * 0.4 + k * 0.33) % 1) + 1) % 1; m.material.uniforms.uF.value = f; el.position.set(a * Math.cos(f * 6.28319), b * Math.sin(f * 6.28319), 0); } } };
  }

  const molecula = new THREE.Group(), atomos = crearAtomos(), enlaces = crearEnlaces(), nube = crearNube(), orbitas = crearOrbitas(), grupo = new THREE.Group();
  molecula.add(atomos, enlaces.malla, nube, orbitas.grupo); molecula.scale.setScalar(0.7);
  const halo = M.halo({ color: 0x2f7fa8, radio: 4.7, intensidad: 0.4 });
  grupo.add(halo, molecula);
  escena.add(grupo);

  return {
    actualizar(t) {
      uT.value = t; halo.material.uniforms.uT.value = t;
      actual.forEach((p, i) => { const k = ATOMOS[i][0] === "H" ? 0.055 : 0.028; p.copy(base[i]); p.x += k * Math.sin(t * 2.1 + i * 1.3); p.y += k * Math.sin(t * 1.8 + i * 2.1); p.z += k * 1.6 * Math.sin(t * 2.4 + i * 0.9); o.position.copy(p); o.scale.setScalar(TIPO[ATOMOS[i][0]].r); o.updateMatrix(); atomos.setMatrixAt(i, o.matrix); nube.setMatrixAt(i, o.matrix); }); atomos.instanceMatrix.needsUpdate = true; nube.instanceMatrix.needsUpdate = true; enlaces.colocar(); orbitas.mover(t);
      molecula.rotation.set(-0.3 + 0.12 * Math.sin(t * 0.4), 0.55 * Math.sin(t * 0.32), 0.12 * Math.sin(t * 0.25));
    },
  };
}
