// BASE: instante de una gota que cae en el agua: gota tensa en el aire, corona de salpicadura con dedos y perlas, chorro
// central que rebota y ondas que se alejan por un disco de agua. Se repite cada cinco segundos.
// Capas (cada una es una función):
//   crearAgua   -> material del agua; recibe cómo se deforma cada pieza.
//   crearDisco  -> superficie con cráter y ondas.
//   crearCuenco -> costado y fondo del disco de agua.
//   crearCorona -> lámina que se levanta en el impacto.
//   crearChorro -> columna central con su perla.
//   crearPerlas -> gotitas que salen despedidas de la corona.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 157;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const R = 2.95, CICLO = 5, CAE = 1.15, uT = { value: 0 }, uS = { value: 0 }, o = new THREE.Object3D();
  const ONDAS = `float onda(float r, float s) { if (s < 0.0) return 0.0; float f = r - 1.05 * s, a = 0.2 * exp(-s * 0.55) * smoothstep(0.0, 0.25, s); return a * cos(8.5 * f) * exp(-f * f * 2.6) - 0.5 * exp(-r * r / (0.06 + 0.5 * s)) * smoothstep(0.0, 0.12, s) * smoothstep(0.95, 0.35, s); } float alto(float r) { return (onda(r, uS) + onda(r, uS + ${CICLO}.0) + 0.012 * sin(r * 14.0 - uT * 3.0)) * smoothstep(${R.toFixed(2)}, ${(R - 0.7).toFixed(2)}, r); }`;

  function crearAgua(forma, alfa = 1) {
    return new THREE.ShaderMaterial({ uniforms: { uT, uS }, side: THREE.DoubleSide, transparent: alfa < 1, vertexShader: `uniform float uT; uniform float uS; varying vec3 vP; varying vec3 vN; varying vec3 vV; ${ONDAS} vec3 forma(vec3 p) { ${forma} } void main() { vec3 p = forma(position), t = abs(normal.y) < 0.9 ? normalize(cross(normal, vec3(0.0, 1.0, 0.0))) : vec3(1.0, 0.0, 0.0), b = cross(normal, t); vec3 n = cross(forma(position + t * 0.004) - p, forma(position + b * 0.004) - p); vP = p; vN = normalMatrix * n; vec4 mv = modelViewMatrix * vec4(p, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vec3 v = normalize(vV), n = normalize(vN); if (dot(n, v) < 0.0) n = -n; float f = pow(1.0 - max(dot(n, v), 0.0), 3.0), r = length(vP.xz); vec3 l = normalize(vec3(-0.45, 0.75, 0.5)); vec3 c = mix(vec3(0.004, 0.09, 0.2), vec3(0.02, 0.42, 0.62), smoothstep(-0.3, 1.3, vP.y + 0.3 * dot(n, l))); float cau = pow(1.0 - abs(snoise(vec3(vP.xz * 1.6, uT * 0.25))), 8.0); c += vec3(0.05, 0.4, 0.45) * cau * 0.4 * step(vP.y, 0.3); c += vec3(0.12, 0.6, 0.7) * pow(max(dot(n, -l + 1.2 * v), 0.0), 4.0) * 0.12 * step(0.05, vP.y); c += estudio(reflect(-v, n), 0.02) * (0.1 + 0.85 * f) * mix(0.22, 1.0, smoothstep(0.1, 0.35, vP.y)) + vec3(1.7) * smoothstep(0.975, 0.99, dot(n, normalize(l + v))); gl_FragColor = vec4(c, ${alfa.toFixed(2)} + ${(1 - alfa).toFixed(2)} * f); }` });
  }

  function crearDisco() { const g = new THREE.PlaneGeometry(1, 1, 160, 220), p = g.attributes.position, u = g.attributes.uv, n = g.attributes.normal; for (let i = 0; i < p.count; i++) { const a = u.getX(i) * 6.28319, r = 0.0005 + u.getY(i) * R; p.setXYZ(i, Math.cos(a) * r, 0, Math.sin(a) * r); n.setXYZ(i, 0, 1, 0); } const m = new THREE.Mesh(g, crearAgua("return vec3(p.x, alto(length(p.xz)), p.z);")); m.frustumCulled = false; return m; }

  function crearCuenco() { const c = new THREE.CatmullRomCurve3([[0, -1.05], [0.8, -1.02], [1.8, -0.82], [2.55, -0.46], [2.88, -0.14], [R, 0]].map(([x, y]) => new THREE.Vector3(x, y, 0))).getPoints(50).map((q) => new THREE.Vector2(Math.max(0.0001, q.x), q.y)); return new THREE.Mesh(new THREE.LatheGeometry(c, 140), new THREE.ShaderMaterial({ uniforms: { uT }, side: THREE.DoubleSide, vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vec3 v = normalize(vV), n = normalize(vN); if (dot(n, v) < 0.0) n = -n; float y = smoothstep(-1.05, 0.0, vP.y), cau = pow(1.0 - abs(snoise(vec3(atan(vP.z, vP.x) * 4.0, vP.y * 3.0, uT * 0.2))), 7.0); vec3 c = mix(vec3(0.002, 0.02, 0.07), vec3(0.01, 0.28, 0.42), y * y) + vec3(0.04, 0.35, 0.4) * cau * y * 0.5 + vec3(0.4, 0.8, 0.9) * smoothstep(0.93, 1.0, y) * 0.35; gl_FragColor = vec4(c + estudio(reflect(-v, n), 0.05) * (0.05 + 0.5 * pow(1.0 - max(dot(n, v), 0.0), 3.0)), 1.0); }` })); }

  // Radio y altura de la corona según el tiempo desde el impacto; los usan la lámina y las perlas.
  const radio = (s) => 0.3 + 0.95 * Math.pow(Math.max(0, s), 0.6), altura = (s) => (s > 0 && s < 1.25 ? 1.55 * Math.sin(Math.PI * Math.pow(s / 1.25, 0.72)) : 0);

  function crearCorona() { const g = new THREE.CylinderGeometry(1, 1, 1, 220, 40, true).translate(0, 0.5, 0), m = new THREE.Mesh(g, crearAgua(`float s = max(uS, 0.0), h = p.y, a = atan(p.z, p.x), d = 0.5 + 0.5 * cos(a * 17.0 + 1.6 * sin(a * 3.0)), H = s < 1.25 ? 1.55 * sin(3.14159 * pow(s / 1.25, 0.72)) : 0.0; float r = length(p.xz) * (0.3 + 0.95 * pow(s, 0.6)) * (0.84 + 0.1 * h + 0.36 * h * h) * (1.0 + 0.03 * h * sin(a * 5.0 + 2.0)); float y = H * h * (0.68 + (0.42 * d * d + 0.08 * sin(a * 4.0)) * h * h); r += 0.045 * smoothstep(0.86, 1.0, h) * d; return vec3(cos(a) * r, y - 0.03, sin(a) * r);`, 0.72)); m.frustumCulled = false; m.renderOrder = 2; return m; }

  function crearChorro() {
    const g = new THREE.CylinderGeometry(1, 1, 1, 48, 80, true).translate(0, 0.5, 0), m = new THREE.Mesh(g, crearAgua("float k = clamp((uS - 0.95) / 1.7, 0.0, 1.0), H = 1.75 * sin(3.14159 * k), h = p.y, w = 0.1 + 0.5 * exp(-h * H * 5.5) + 0.02 * sin(h * 17.0 - uS * 9.0); w *= sqrt(max(0.0, 1.0 - pow(h, 14.0))) * smoothstep(0.0, 0.25, H); return vec3(p.x * w, H * h - 0.02, p.z * w);")); m.frustumCulled = false;
    const bola = crearAgua("return p;"), perla = new THREE.Mesh(new THREE.SphereGeometry(0.2, 48, 32), bola), hija = new THREE.Mesh(new THREE.SphereGeometry(0.1, 36, 24), bola); return { malla: m, perla, hija, bola };
  }

  function crearPerlas(material) {
    const N = 62, m = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 20, 14), new THREE.ShaderMaterial({ vertexShader: `varying vec3 vN; varying vec3 vV; void main() { vN = normalMatrix * mat3(instanceMatrix) * normal; vec4 mv = modelViewMatrix * instanceMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.estudioGLSL} varying vec3 vN; varying vec3 vV; void main() { vec3 n = normalize(vN), v = normalize(vV), l = normalize(vec3(-0.45, 0.75, 0.5)); float f = pow(1.0 - max(dot(n, v), 0.0), 2.5); gl_FragColor = vec4(mix(vec3(0.01, 0.2, 0.34), vec3(0.06, 0.55, 0.72), 0.5 - 0.5 * dot(n, l)) + estudio(reflect(-v, n), 0.02) * (0.15 + 0.8 * f) + vec3(1.6) * smoothstep(0.96, 0.985, dot(n, normalize(l + v))), 1.0); }` }), N); m.frustumCulled = false; void material;
    const d = Array.from({ length: N }, (_, i) => { const k = (i % 17) / 17 * 6.28319; return { a: k + (azar() - 0.5) * 0.16, sale: 0.16 + 0.5 * azar(), v: 0.5 + azar() * 0.7, y: 0.9 + azar() * 1.5, r: 0.022 + 0.055 * azar() ** 2 }; });
    return { malla: m, mover(s) { d.forEach((q, i) => { const e = s - q.sale, r = radio(q.sale) * 1.2 + q.v * e, y = altura(q.sale) * 0.95 + q.y * e - 2.1 * e * e, vivo = e > 0 && y > 0 && r < R - 0.1; if (vivo) o.position.set(Math.cos(q.a) * r, y, Math.sin(q.a) * r); else o.position.set(0, 0, 0); o.scale.setScalar(vivo ? q.r * Math.min(1, e * 12) : 0.0001); o.updateMatrix(); m.setMatrixAt(i, o.matrix); }); m.instanceMatrix.needsUpdate = true; } };
  }

  const agua = new THREE.Group(), corona = crearCorona(), chorro = crearChorro(), perlas = crearPerlas(), gota = new THREE.Mesh(new THREE.SphereGeometry(0.3, 64, 48), crearAgua("float y = p.y / 0.3; float k = y > 0.0 ? 1.0 - 0.45 * y * y : 1.0; return vec3(p.x * k, p.y * (y > 0.0 ? 1.0 + 0.55 * y : 1.0), p.z * k);")), grupo = new THREE.Group();
  agua.add(crearDisco(), crearCuenco(), corona, chorro.malla, chorro.perla, chorro.hija, perlas.malla, gota); agua.position.y = -0.95; gota.scale.setScalar(1.25);
  const halo = M.halo({ color: 0x1f86b8, radio: 4.7, intensidad: 0.42 });
  grupo.add(halo, agua);
  escena.add(grupo);

  return {
    actualizar(t) {
      const s = (t % CICLO) - CAE, k = Math.min(1, Math.max(0, (s - 0.95) / 1.7)), sube = Math.sin(Math.PI * k); uT.value = t; uS.value = s; halo.material.uniforms.uT.value = t; perlas.mover(s);
      gota.visible = s < 0.03; gota.position.y = 3.1 * (1 - Math.min(1.02, (s + CAE) / CAE) ** 2) + 0.1; gota.scale.set(1.3, 1.3 + 0.06 * Math.sin(t * 22), 1.3); corona.visible = s > 0 && s < 1.25; chorro.malla.visible = k > 0 && k < 1;
      chorro.perla.visible = k > 0.05 && k < 0.97; chorro.perla.position.y = 1.75 * sube + 0.12 + 0.28 * sube * k; chorro.perla.scale.set(1 + 0.08 * Math.sin(t * 15), 1 - 0.08 * Math.sin(t * 15), 1 + 0.08 * Math.sin(t * 15)); chorro.hija.visible = k > 0.35 && k < 0.95; chorro.hija.position.y = 1.75 * sube + 0.55 + 0.5 * sube * k;
      agua.rotation.set(0.04 * Math.sin(t * 0.5), t * 0.1, 0);
    },
  };
}
