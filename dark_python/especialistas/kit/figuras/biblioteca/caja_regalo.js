// BASE: caja de regalo que se abre: papel carmesí con estrellas doradas, cinta de raso y lazo de ocho vueltas; la tapa se
// levanta, sale luz del interior y suben estrellas y chispas.
// Capas (cada una es una función):
//   cinta          -> banda con grosor a lo largo de una curva.
//   crearPapel     -> material del envoltorio con su estampado.
//   crearCaja      -> cuatro paredes, interior encendido y cintas.
//   crearLazo      -> vueltas, colas y nudo.
//   crearTapa      -> tapa forrada con sus cintas y el lazo.
//   crearLuz       -> haz que sale de la caja.
//   crearEstrellas -> estrellas y chispas; devuelve la función que las mueve.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 97;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const V3 = THREE.Vector3, L = 2.7, H = 2.0, BASE = -2.35, o = new THREE.Object3D();
  const RASO = new THREE.ShaderMaterial({ vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, side: THREE.DoubleSide, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vec3 v = normalize(vV), n = normalize(vN); if (dot(n, v) < 0.0) n = -n; n = normalize(n + 0.05 * vec3(snoise(vP * 3.0), snoise(vP * 3.0 + 7.0), 0.0)); float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), f = pow(1.0 - max(dot(n, v), 0.0), 2.5); vec3 b = vec3(0.85, 0.5, 0.12); gl_FragColor = vec4(b * (0.62 * d + 0.12) + (estudio(reflect(-v, n), 0.45) + estudio(reflect(-v, normalize(n + vec3(0.2, 0.1, 0.0))), 0.45)) * vec3(0.36, 0.21, 0.055) + vec3(0.5, 0.28, 0.08) * f * 0.5, 1.0); }` });

  function cinta(puntos, ancho, grosor, lado, material) {
    const pos = [], nor = [], N = puntos.length, cara = (a, b, c, d, n) => { const e = b.clone().sub(a).cross(c.clone().sub(a)); for (const v of e.dot(n[0]) > 0 ? [[a, 0], [b, 0], [c, 1], [a, 0], [c, 1], [d, 1]] : [[a, 0], [c, 1], [b, 0], [a, 0], [d, 1], [c, 1]]) { pos.push(v[0].x, v[0].y, v[0].z); nor.push(n[v[1]].x, n[v[1]].y, n[v[1]].z); } };
    const sec = puntos.map((p, i) => { const n = puntos[Math.min(N - 1, i + 1)].clone().sub(puntos[Math.max(0, i - 1)]).cross(lado).normalize(), q = (u, v) => p.clone().addScaledVector(lado, u * ancho / 2).addScaledVector(n, v * grosor / 2); return { n, e: [q(1, 1), q(-1, 1), q(-1, -1), q(1, -1)] }; }), menos = lado.clone().negate();
    for (let i = 0; i < N - 1; i++) { const A = sec[i], B = sec[i + 1], ns = [[A.n, B.n], [menos, menos], [A.n.clone().negate(), B.n.clone().negate()], [lado, lado]]; for (let k = 0; k < 4; k++) cara(A.e[k], A.e[(k + 1) % 4], B.e[(k + 1) % 4], B.e[k], ns[k]); }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); return new THREE.Mesh(g, material);
  }

  function crearPapel() {
    return new THREE.ShaderMaterial({ uniforms: { uLuz: { value: 0 } }, vertexShader: `varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; void main() { vP = position; vNo = normal; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV;
      float estrella(vec2 p, float r) { float a = atan(p.x, p.y), k = 6.28319 / 5.0; a = abs(mod(a + k * 0.5, k) - k * 0.5); vec2 q = length(p) * vec2(sin(a), cos(a)); vec2 A = vec2(0.0, r), B = 0.42 * r * vec2(sin(k * 0.5), cos(k * 0.5)); vec2 e = B - A, w = q - A; return (e.x * w.y - e.y * w.x) / length(e); }
      void main() { vec3 an = abs(vNo); vec2 p = an.x > 0.6 ? vP.zy : an.y > 0.6 ? vP.xz : vP.xy; vec3 n = normalize(vN), v = normalize(vV); vec2 q = p * 2.1; q.x += 0.5 * mod(floor(q.y), 2.0); vec2 id = floor(q), f = fract(q) - 0.5; float g = fract(sin(dot(id, vec2(12.9, 78.2))) * 43758.5), a = g * 6.28; f = mat2(cos(a), -sin(a), sin(a), cos(a)) * f; float s = estrella(f, 0.2 + 0.1 * g), w = fwidth(s) + 0.004, oro = 1.0 - smoothstep(-w, w, -s); oro = smoothstep(-w, w, -s) ; vec2 h = fract(q * 2.0 + 0.25) - 0.5; oro = max(oro, smoothstep(0.05, 0.035, length(h)) * step(0.3, length(f)));
        n = normalize(n + 0.02 * vec3(snoise(vP * 4.0), snoise(vP * 4.0 + 5.0), 0.0)); float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), fr = pow(1.0 - max(dot(n, v), 0.0), 4.0); vec3 c = mix(vec3(0.42, 0.012, 0.03), vec3(0.85, 0.52, 0.16), oro); vec3 re = estudio(reflect(-v, n), 0.2); gl_FragColor = vec4(c * (1.05 * d + 0.24) + re * mix(vec3(0.03 + 0.16 * fr), vec3(0.6, 0.4, 0.16), oro), 1.0); }` });
  }

  const PAPEL = crearPapel(), caja = (w, h, d, m, x, y, z, g) => { const c = new THREE.Mesh(new THREE.BoxGeometry(w, h, d).translate(x, y, z), m); g.add(c); return c; };

  function crearCaja() {
    const g = new THREE.Group(), e = 0.08, INT = new THREE.MeshBasicMaterial({ color: new THREE.Color(1.15, 0.62, 0.22) }); for (const s of [1, -1]) { caja(L, H, e, PAPEL, 0, H / 2, s * (L / 2 - e / 2), g); caja(e, H, L - 2 * e, PAPEL, s * (L / 2 - e / 2), H / 2, 0, g); caja(0.5, H + 0.01, 0.03, RASO, 0, H / 2, s * (L / 2 + 0.012), g); caja(0.03, H + 0.01, 0.5, RASO, s * (L / 2 + 0.012), H / 2, 0, g); } caja(L, 0.05, L, PAPEL, 0, 0.025, 0, g);
    const f = new THREE.Mesh(new THREE.PlaneGeometry(L - 2 * e, L - 2 * e).rotateX(-Math.PI / 2), INT); f.position.y = H - 0.35; g.add(f); g.position.y = BASE; return { grupo: g, interior: INT };
  }

  function crearLazo() {
    const g = new THREE.Group(), vuelta = (a, l, alza, ancho, hinchado) => { const d = new V3(Math.cos(a), 0, Math.sin(a)), lado = new V3(-Math.sin(a), 0, Math.cos(a)), e = d.clone().multiplyScalar(Math.cos(alza)).add(new V3(0, Math.sin(alza), 0)), n = d.clone().multiplyScalar(-Math.sin(alza)).add(new V3(0, Math.cos(alza), 0)), p = []; for (let i = 0; i <= 46; i++) { const t = -Math.PI / 4 + i / 46 * Math.PI / 2, r = l * Math.sqrt(Math.max(0, Math.cos(2 * t))); p.push(e.clone().multiplyScalar(r * Math.cos(t)).addScaledVector(n, r * Math.sin(t) * hinchado)); } g.add(cinta(p, ancho, 0.022, lado, RASO)); };
    for (let i = 0; i < 4; i++) vuelta(i * Math.PI / 2 + 0.55, 1.2, 0.3, 0.44, 1.35); for (let i = 0; i < 4; i++) vuelta(i * Math.PI / 2 + 0.55 + Math.PI / 4, 0.88, 0.85, 0.38, 1.4);
    for (const s of [0.25, 2.3]) { const d = new V3(Math.cos(s), 0, Math.sin(s)), lado = new V3(-Math.sin(s), 0, Math.cos(s)), p = []; for (let i = 0; i <= 40; i++) { const u = i / 40; p.push(d.clone().multiplyScalar(0.1 + 1.35 * u).add(new V3(0, 0.09 + 0.1 * Math.sin(u * 9) * (1 - 0.4 * u), 0))); } g.add(cinta(p, 0.36, 0.02, lado, RASO)); }
    const n = new THREE.Mesh(new THREE.SphereGeometry(0.2, 32, 22), RASO); n.scale.set(1, 0.8, 1); n.position.y = 0.16; g.add(n); return g;
  }

  function crearTapa() { const g = new THREE.Group(), T = L + 0.18, h = 0.46; caja(T, 0.08, T, PAPEL, 0, h - 0.04, 0, g); for (const s of [1, -1]) { caja(T, h - 0.08, 0.07, PAPEL, 0, h / 2 - 0.04, s * (T / 2 - 0.035), g); caja(0.07, h - 0.08, T - 0.14, PAPEL, s * (T / 2 - 0.035), h / 2 - 0.04, 0, g); caja(0.5, h + 0.02, 0.03, RASO, 0, h / 2, s * (T / 2 + 0.012), g); caja(0.03, h + 0.02, 0.5, RASO, s * (T / 2 + 0.012), h / 2, 0, g); } caja(T, 0.025, 0.5, RASO, 0, h + 0.012, 0, g); caja(0.5, 0.026, T, RASO, 0, h + 0.014, 0, g); const l = crearLazo(); l.position.y = h + 0.02; g.add(l); return g; }

  function crearLuz() {
    const m = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 }, uK: { value: 1 } }, vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `uniform float uT; uniform float uK; varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { float r = 0.6 + 0.25 * sin(vUv.x * 44.0 + uT * 0.7) + 0.2 * sin(vUv.x * 75.0 - uT * 1.1), f = pow(abs(dot(normalize(vN), normalize(vV))), 1.6); gl_FragColor = vec4(vec3(1.3, 0.72, 0.25) * r * f * pow(1.0 - vUv.y, 2.2) * 0.42 * uK, 1.0); }`, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending });
    const c = new THREE.Mesh(new THREE.CylinderGeometry(2.0, 1.2, 2.6, 64, 1, true), m); c.position.y = BASE + H + 1.28; return { malla: c, material: m };
  }

  function crearEstrellas() {
    const s = new THREE.Shape(); for (let i = 0; i < 10; i++) { const a = i / 10 * 6.283 + Math.PI / 2, r = i % 2 ? 0.42 : 1; i ? s.lineTo(Math.cos(a) * r, Math.sin(a) * r) : s.moveTo(Math.cos(a) * r, Math.sin(a) * r); } s.closePath();
    const N = 22, K = 90, estrellas = new THREE.InstancedMesh(new THREE.ExtrudeGeometry(s, { depth: 0.18, bevelEnabled: true, bevelThickness: 0.12, bevelSize: 0.1, bevelSegments: 2 }).translate(0, 0, -0.09), M.metal({ color: 0xffc45a, rugosidad: 0.12, patina: 0 }), N), chispas = new THREE.InstancedMesh(new THREE.OctahedronGeometry(1, 0), new THREE.MeshBasicMaterial({ color: new THREE.Color(2.2, 1.35, 0.5) }), K), dato = () => ({ a: azar() * 6.283, r: 0.35 + azar() * 0.75, f: azar(), v: 0.11 + azar() * 0.09, k: 0.6 + azar() * 0.7 }), d1 = Array.from({ length: N }, dato), d2 = Array.from({ length: K }, dato), g = new THREE.Group(); estrellas.frustumCulled = chispas.frustumCulled = false; g.add(estrellas, chispas); g.position.y = BASE + H - 0.3;
    return { grupo: g, mover(t, k) { for (const [m, l, e] of [[estrellas, d1, 0.105], [chispas, d2, 0.02]]) { l.forEach((d, i) => { const u = (t * d.v + d.f) % 1, r = d.r + 1.9 * u ** 1.3, a = d.a + 0.9 * u; o.position.set(Math.cos(a) * r, 3.6 * u * (1.35 - 0.45 * u), Math.sin(a) * r); o.rotation.set(t * d.k + d.a, t * 1.3 * d.k, d.a); o.scale.setScalar(e * d.k * k * Math.min(1, u * 9) * Math.min(1, (1 - u) * 4) + 0.0001); o.updateMatrix(); m.setMatrixAt(i, o.matrix); }); m.instanceMatrix.needsUpdate = true; } } };
  }

  const caja1 = crearCaja(), tapa = crearTapa(), luz = crearLuz(), estrellas = crearEstrellas(), regalo = new THREE.Group(), grupo = new THREE.Group();
  regalo.add(caja1.grupo, tapa, luz.malla, estrellas.grupo);
  const halo = M.halo({ color: 0xa8571c, radio: 4.7, intensidad: 0.42 });
  grupo.add(halo, regalo);
  escena.add(grupo);

  return {
    actualizar(t) {
      const s = (t + 3) % 14, k0 = Math.min(1, s / 1.6) - Math.min(1, Math.max(0, (s - 12) / 1.6)), k = k0 * k0 * (3 - 2 * k0);
      tapa.position.set(-0.35 * k, BASE + H - 0.4 + k * (1.25 + 0.1 * Math.sin(t * 1.1)), -0.25 * k); tapa.rotation.set(-0.16 * k, 0.3 * k, 0.3 * k + 0.03 * Math.sin(t * 0.9) * k);
      luz.material.uniforms.uT.value = t; luz.material.uniforms.uK.value = k; halo.material.uniforms.uT.value = t; halo.material.uniforms.uInt.value = 0.25 + 0.25 * k; estrellas.mover(t, k);
      regalo.rotation.y = 0.55 + 0.35 * Math.sin(t * 0.3);
    },
  };
}
