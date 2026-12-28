// BASE: hoja viva a contraluz: nervios que brillan por dentro con savia que corre, borde dentado, gotas de rocío como
// lentes y una mariquita que pasea por ella; se mece con el viento.
// Capas (cada una es una función):
//   punto          -> posición de la lámina en (largo, ancho); la usan todas las demás.
//   crearLamina    -> hoja con relieve, nervios, translucidez y savia.
//   crearTallo     -> nervio central en relieve y rabillo.
//   crearRocio     -> gotas apoyadas y una que resbala.
//   crearMariquita -> insecto que recorre la hoja.
//   crearPolen     -> motas de luz alrededor.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 137;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const V3 = THREE.Vector3, L = 5.2, NERVIOS = 11, uT = { value: 0 }, o = new THREE.Object3D();
  const ancho = (u) => 1.62 * Math.pow(Math.sin(Math.PI * Math.pow(u, 0.72)), 0.82) * (1 - 0.28 * u);

  function punto(u, v, sale = 0) { const w = ancho(u) * (1 + 0.03 * Math.abs(v) ** 8 * (((u * NERVIOS * 3) % 1) * 2 - 1)), a = Math.abs(v), s = u * NERVIOS - a * 2.1, f = s - Math.floor(s); return new V3(v * w, (u - 0.5) * L, 0.42 * a * a * (1 - 0.4 * u) + 0.11 * Math.sin(Math.PI * f) * a * (1 - a) * 2.2 - 0.72 * (u - 0.42) ** 2 * 2.1 + 0.1 * a * Math.sin(u * 13 + v * 2) + sale); }

  function crearLamina() {
    const g = new THREE.PlaneGeometry(1, 1, 90, 330), p = g.attributes.position, q = g.attributes.uv; for (let i = 0; i < p.count; i++) { const e = punto(0.004 + 0.994 * q.getY(i), q.getX(i) * 2 - 1); p.setXYZ(i, e.x, e.y, e.z); } g.computeVertexNormals();
    return new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: { uT }, side: THREE.DoubleSide, vertexShader: `varying vec2 vUv; varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vUv = uv; vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec2 vUv; varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vec3 v = normalize(vV), n = normalize(vN); if (dot(n, v) < 0.0) n = -n; float u = vUv.y, x = vUv.x * 2.0 - 1.0, a = abs(x), s = u * ${NERVIOS}.0 - a * 2.1, f = abs(fract(s) - 0.5); f = 0.5 - f; float id = floor(s + 0.5);
      float w2 = 0.05 * (1.0 - 0.75 * a), ner = smoothstep(w2, w2 * 0.25, f), hal = exp(-f * f * 90.0) * (1.0 - 0.5 * a); vec2 q = vec2(a * 9.0, s * 5.0) + 0.25 * vec2(snoise(vP * 4.0), snoise(vP * 4.0 + 5.0)); float t3 = abs(fract(q.x + 0.25 * sin(s * 6.2832)) - 0.5), red = smoothstep(0.44, 0.5, t3) * 0.6; vec2 c1 = floor(vP.xy * 15.0), fr = fract(vP.xy * 15.0); float d1 = 9.0, d2 = 9.0; for (int j = -1; j < 2; j++) for (int i = -1; i < 2; i++) { vec2 g = vec2(float(i), float(j)), h = fract(sin(vec2(dot(c1 + g, vec2(127.1, 311.7)), dot(c1 + g, vec2(269.5, 183.3)))) * 43758.5); float d = length(g + h - fr); if (d < d1) { d2 = d1; d1 = d; } else d2 = min(d2, d); } float cel = smoothstep(0.1, 0.02, d2 - d1);
      float man = fbm(vP * 0.9 + 3.0), borde = smoothstep(0.8, 1.0, a + 0.1 * man); vec3 carne = mix(vec3(0.02, 0.17, 0.045), vec3(0.08, 0.33, 0.05), 0.5 + 0.6 * man); carne = mix(carne, vec3(0.42, 0.34, 0.03), borde * 0.65); n = normalize(n + 0.05 * vec3(snoise(vP * 14.0), snoise(vP * 14.0 + 3.0), 0.0)); float dl = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), contra = 0.45 + 0.55 * smoothstep(-2.6, 2.2, vP.y + vP.x * 0.7);
      vec3 c = carne * (0.3 + 0.85 * dl) + carne * vec3(1.6, 1.5, 0.4) * contra * 0.75; c *= 1.0 - 0.22 * cel - 0.2 * red; vec3 luz = vec3(0.62, 0.95, 0.22); c = mix(c, luz * (0.4 + 0.45 * contra), ner * 0.85); c += luz * hal * 0.1 * contra; float pul = exp(-pow((fract(a * 0.5 + id * 0.37 - uT * 0.16) - 0.5) / 0.05, 2.0)); c += vec3(0.75, 1.3, 0.3) * pul * (ner * 1.3 + hal * 0.22); c += estudio(reflect(-v, n), 0.22) * (0.05 + 0.4 * pow(1.0 - max(dot(n, v), 0.0), 4.0)); gl_FragColor = vec4(c, 1.0); }` }));
  }

  function crearTallo() {
    const pts = []; for (let i = 0; i <= 26; i++) pts.push(punto(0.004 + i / 26 * 0.98, 0, -0.005)); pts.unshift(new V3(-0.42, -3.5, -0.95), new V3(-0.16, -3.05, -0.72)); const c = new THREE.CatmullRomCurve3(pts), S = 160, g = new THREE.TubeGeometry(c, S, 1, 14), a = g.attributes.position; for (let i = 0; i <= S; i++) { const e = c.getPointAt(i / S), r = 0.075 * (1 - i / S) ** 0.8 + 0.006 + (i < 4 ? (4 - i) * 0.012 : 0); for (let j = 0; j <= 14; j++) { const k = i * 15 + j; a.setXYZ(k, e.x + (a.getX(k) - e.x) * r, e.y + (a.getY(k) - e.y) * r, e.z + (a.getZ(k) - e.z) * r); } } g.computeVertexNormals(); return new THREE.Mesh(g, M.solido({ color: 0x9ab83c, rugosidad: 0.35 }));
  }

  // Marco local sobre la lámina: posición y giro con la normal hacia el eje Z.
  function apoyar(obj, u, v, sale, rumbo) { const p = punto(u, v), du = punto(u + 0.01, v).sub(p).normalize(), dv = punto(u, v + 0.02).sub(p).normalize(), n = dv.clone().cross(du).normalize(); if (n.z < 0) n.negate(); const f = du.multiplyScalar(Math.cos(rumbo)).add(dv.multiplyScalar(Math.sin(rumbo))); f.addScaledVector(n, -f.dot(n)).normalize(); obj.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(f.clone().cross(n), f, n)); obj.position.copy(p).addScaledVector(n, sale); return n; }

  function crearRocio() {
    const m = new THREE.ShaderMaterial({ vertexShader: `varying vec3 vN; varying vec3 vV; varying vec3 vL; void main() { vL = position; vN = normalMatrix * mat3(instanceMatrix) * normal; vec4 mv = modelViewMatrix * instanceMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.estudioGLSL} varying vec3 vN; varying vec3 vV; varying vec3 vL; void main() { vec3 n = normalize(vN), v = normalize(vV); float f = pow(1.0 - max(dot(n, v), 0.0), 2.5); vec3 l = normalize(vec3(-0.45, 0.75, 0.5)); vec3 c = vec3(0.1, 0.32, 0.06) * (0.45 + 0.5 * smoothstep(-0.8, 0.8, -dot(n, l))) + vec3(0.6, 1.0, 0.35) * pow(max(dot(n, -l + 1.3 * v), 0.0), 5.0) * 0.12; c += estudio(reflect(-v, n), 0.02) * (0.12 + 0.75 * f) + vec3(2.2) * smoothstep(0.965, 0.985, dot(n, normalize(l + 0.7 * v))); gl_FragColor = vec4(c, 0.72 + 0.28 * f); }`, transparent: true }), N = 46, d = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 32, 20), m, N); d.frustumCulled = false; d.renderOrder = 2;
    for (let i = 1; i < N; i++) { const r = 0.035 + 0.15 * azar() ** 3; apoyar(o, 0.12 + 0.76 * azar(), (azar() * 2 - 1) * 0.84, r * 0.4, 0); o.scale.set(r, r * 1.08, r * 0.72); o.updateMatrix(); d.setMatrixAt(i, o.matrix); } return { malla: d, mover(t) { const s = (t * 0.11) % 1, k = s * s, r = 0.15 * Math.min(1, s * 8); apoyar(o, 0.72 - 0.66 * k, 0.32 - 0.26 * Math.sqrt(k) + 0.03 * Math.sin(k * 30), r * 0.4, 0); if (s > 0.9) o.position.y -= 40 * (s - 0.9) ** 2 * 6; o.scale.set(r * 0.95, r * (1.1 + 0.5 * k), r * 0.72); o.updateMatrix(); d.setMatrixAt(0, o.matrix); d.instanceMatrix.needsUpdate = true; } };
  }

  function crearMariquita() {
    const g = new THREE.Group(), NEGRO = M.solido({ color: 0x0d0d10, rugosidad: 0.2 }), cuerpo = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 32).scale(0.27, 0.33, 0.2), new THREE.ShaderMaterial({ vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.estudioGLSL} varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vec3 n = normalize(vN), v = normalize(vV); vec2 p = vec2(abs(vP.x), vP.y); float m = min(min(length(p - vec2(0.13, 0.12)) - 0.05, length(p - vec2(0.16, -0.07)) - 0.055), min(length(p - vec2(0.07, -0.2)) - 0.045, length(p - vec2(0.0, 0.2)) - 0.055)); float k = smoothstep(0.006, -0.004, min(m, abs(vP.x) - 0.006)); vec3 c = mix(vec3(0.78, 0.035, 0.015), vec3(0.012), max(k, step(vP.z, 0.0))); gl_FragColor = vec4(c * (0.3 + 0.95 * max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0)) + estudio(reflect(-v, n), 0.05) * (0.08 + 0.6 * pow(1.0 - max(dot(n, v), 0.0), 4.0)), 1.0); }` })); g.add(cuerpo);
    const e = (r, x, y, z, m, sx = 1, sy = 1, sz = 1) => { const b = new THREE.Mesh(new THREE.SphereGeometry(r, 24, 16), m); b.position.set(x, y, z); b.scale.set(sx, sy, sz); g.add(b); return b; }, BLANCO = M.solido({ color: 0xf2ead8, rugosidad: 0.3 }); e(0.15, 0, 0.3, 0.02, NEGRO, 1.1, 0.75, 0.85); e(0.1, 0, 0.42, 0, NEGRO, 1, 0.8, 0.8); for (const s of [1, -1]) { e(0.04, s * 0.1, 0.34, 0.09, BLANCO); e(0.02, s * 0.06, 0.47, 0.04, BLANCO); const c = new THREE.CatmullRomCurve3([new V3(s * 0.04, 0.48, 0.03), new V3(s * 0.09, 0.57, 0.08), new V3(s * 0.15, 0.61, 0.07)]); g.add(new THREE.Mesh(new THREE.TubeGeometry(c, 10, 0.009, 6), NEGRO)); }
    const patas = []; for (const s of [1, -1]) for (let i = 0; i < 3; i++) { const h = new THREE.Group(), y = 0.18 - i * 0.17, c = new THREE.CatmullRomCurve3([new V3(0, 0, 0), new V3(s * 0.13, 0.02, 0.04), new V3(s * 0.22, 0.02 - i * 0.02, -0.12)]); h.add(new THREE.Mesh(new THREE.TubeGeometry(c, 10, 0.016, 7), NEGRO)); h.position.set(s * 0.2, y, -0.01); g.add(h); patas.push([h, s, i]); } g.scale.setScalar(1.15);
    return { grupo: g, andar(t) { const a = t * 0.17 + 0.4, u = (x) => 0.55 + 0.2 * Math.sin(x), v = (x) => 0.5 * Math.cos(x * 1), rumbo = Math.atan2((v(a + 0.02) - v(a)) * 1.3, (u(a + 0.02) - u(a)) * L); apoyar(g, u(a), v(a), 0.15, rumbo); patas.forEach(([h, s, i]) => { h.rotation.z = 0.35 * Math.sin(t * 9 + (i % 2 ? 0 : Math.PI) + (s > 0 ? 0 : Math.PI)); }); } };
  }

  function crearPolen() { const N = 46, m = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 8, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.3, 1.5, 0.55) }), N), d = Array.from({ length: N }, () => [(azar() - 0.5) * 6.4, azar(), (azar() - 0.5) * 4, 0.02 + azar() * 0.04, azar() * 6.3]); m.frustumCulled = false; return { malla: m, mover(t) { d.forEach(([x, f, z, v, a], i) => { const u = (f + t * v) % 1; o.position.set(x + 0.35 * Math.sin(t * 0.5 + a), -2.9 + 5.8 * u, z + 0.3 * Math.cos(t * 0.4 + a)); o.rotation.set(0, 0, 0); o.scale.setScalar(0.022 * Math.sin(Math.PI * u) * (0.6 + 0.4 * Math.sin(t * 2 + a)) + 0.0001); o.updateMatrix(); m.setMatrixAt(i, o.matrix); }); m.instanceMatrix.needsUpdate = true; } }; }

  const hoja = new THREE.Group(), rocio = crearRocio(), mariquita = crearMariquita(), polen = crearPolen(), grupo = new THREE.Group();
  hoja.add(crearLamina(), crearTallo(), rocio.malla, mariquita.grupo); hoja.position.y = 0.2; hoja.scale.setScalar(1.1);
  const halo = M.halo({ color: 0x4f9c3a, radio: 4.7, intensidad: 0.4 });
  grupo.add(halo, hoja, polen.malla);
  escena.add(grupo);

  return {
    actualizar(t) {
      uT.value = t; halo.material.uniforms.uT.value = t; rocio.mover(t); mariquita.andar(t); polen.mover(t);
      hoja.rotation.set(-0.12 + 0.05 * Math.sin(t * 0.8), 0.42 * Math.sin(t * 0.35 - 0.6), -0.42 + 0.06 * Math.sin(t * 0.62) + 0.02 * Math.sin(t * 1.7));
    },
  };
}
