// BASE: altavoz de estudio sonando: caja de nogal, frontal negro, cono de cobre trenzado que golpea con el ritmo, agudos de
// seda, ondas de sonido que salen hacia delante y ecualizador circular de barras a los pies.
// Capas (cada una es una función):
//   placa          -> prisma de esquinas redondas con canto suave.
//   torneado       -> sólido de revolución mirando al frente.
//   golpe          -> fuerza del bombo en cada momento.
//   crearCaja      -> nogal, frontal, salida de graves, mandos y pies.
//   crearCono      -> altavoz con aro atornillado, goma y membrana que se mueve.
//   crearOndas     -> anillos de presión que avanzan.
//   crearEspectro  -> corona de barras de colores.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const NEGRO = M.solido({ color: 0x14161b, rugosidad: 0.42, grano: 0.3, escala: 40 }), GOMA = M.solido({ color: 0x0d0e12, rugosidad: 0.5 }), ACERO = M.metal({ color: 0x9da5b0, rugosidad: 0.15, patina: 0 }), ORO = M.metal({ color: 0xcf9a45, rugosidad: 0.16, patina: 0 }), Z = 1.0, o = new THREE.Object3D();

  function placa(w, h, r, alto, bisel, m, huecos = []) {
    const s = new THREE.Shape(), a = w / 2 - bisel, b = h / 2 - bisel; s.absarc(a - r, -b + r, r, -Math.PI / 2, 0, false); s.absarc(a - r, b - r, r, 0, Math.PI / 2, false); s.absarc(-a + r, b - r, r, Math.PI / 2, Math.PI, false); s.absarc(-a + r, -b + r, r, Math.PI, Math.PI * 1.5, false);
    for (const [x, y, q] of huecos) s.holes.push(new THREE.Path().absarc(x, y, q + bisel, 0, Math.PI * 2, true));
    return new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: alto - 2 * bisel, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 5, curveSegments: 14 }).translate(0, 0, bisel - alto), m);
  }

  function torneado(puntos, m) { return new THREE.Mesh(new THREE.LatheGeometry(puntos.map(([x, y]) => new THREE.Vector2(Math.max(x, 0.0001), y)), 96).rotateX(Math.PI / 2), m); }

  function golpe(t) { const u = (t % 2) / 0.5, k = Math.floor(u), f = (u - k) * 0.5; return [1, 0.45, 0.9, 0.6][k] * Math.exp(-f * 9) * Math.cos(f * 38); }

  function crearCaja() {
    const g = new THREE.Group(), NOGAL = M.madera({ color: 0x7a4a28, oscuro: 0x3a1f0f, eje: [0, 1, 0], barniz: 0.2 }), HUECOS = [[0, -0.5, 0.84], [0, 1.25, 0.36]], cuerpo = placa(2.6, 4.5, 0.14, 2.1, 0.06, NOGAL, HUECOS), frente = placa(2.42, 4.32, 0.1, 0.12, 0.03, NEGRO, HUECOS), dorso = new THREE.Mesh(new THREE.BoxGeometry(2.3, 4.2, 0.04), NEGRO); dorso.position.z = Z - 2.12; g.add(dorso); cuerpo.position.z = Z - 0.03; frente.position.z = Z + 0.04; g.add(cuerpo, frente);
    const boca = torneado([[0.36, 0], [0.33, 0.045], [0.27, 0.05], [0.21, 0], [0.2, -0.3]], ACERO), fondo = new THREE.Mesh(new THREE.CircleGeometry(0.21, 48), new THREE.MeshBasicMaterial({ color: 0x010102 })); boca.position.set(0, -1.75, Z + 0.04); fondo.position.set(0, -1.75, Z + 0.043); g.add(boca, fondo);
    for (const s of [1, -1]) { const p = torneado([[0.13, 0], [0.13, 0.09], [0.11, 0.12], [0, 0.12]], ACERO), r = new THREE.Mesh(new THREE.BoxGeometry(0.018, 0.08, 0.01), GOMA); p.position.set(s * 0.82, -1.75, Z + 0.04); r.position.set(s * 0.82 + 0.03, -1.7, Z + 0.163); r.rotation.z = -0.5; g.add(p, r); for (const z of [0.6, -0.8]) { const c = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.07, 0.16, 28), ORO); c.position.set(s * 1.0, -2.33, z); g.add(c); } }
    const luz = new THREE.Mesh(new THREE.SphereGeometry(0.03, 14, 10), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.2, 1.4, 2.0) })); luz.position.set(0, -2.03, Z + 0.05); g.add(luz); return g;
  }

  function crearCono(r, y, tornillos, tejido) {
    const g = new THREE.Group(), movil = new THREE.Group(), aro = torneado([[r * 1.2, 0], [r * 1.2, 0.05], [r * 1.16, 0.075], [r * 1.0, 0.075], [r * 0.97, 0.03]], ACERO), goma = torneado([[r * 0.98, 0.03], [r * 0.955, 0.075], [r * 0.91, 0.095], [r * 0.865, 0.075], [r * 0.84, 0.02]], GOMA);
    const m = new THREE.ShaderMaterial({ vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, side: THREE.DoubleSide, fragmentShader: `${M.estudioGLSL} varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vec3 v = normalize(vV), n = normalize(vN); if (dot(n, v) < 0.0) n = -n; vec2 q = vP.xy * 17.0; q = vec2(q.x + q.y, q.x - q.y); vec2 f = fract(q) - 0.5; float par = mod(floor(q.x) + floor(q.y), 2.0), hilo = par > 0.5 ? f.x : f.y; n = normalize(n + (par > 0.5 ? vec3(1.0, 1.0, 0.0) : vec3(1.0, -1.0, 0.0)) * hilo * 0.5); float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0); vec3 c = vec3(0.62, 0.27, 0.1); gl_FragColor = vec4((c * (0.9 * d + 0.12) + estudio(reflect(-v, n), 0.28) * c * 1.1) * (1.0 - 0.55 * hilo * hilo * 4.0) * smoothstep(0.0, ${(r * 0.7).toFixed(3)}, length(vP.xy)) , 1.0); }` });
    const cono = torneado([[r * 0.85, 0.02], [r * 0.6, -0.12], [r * 0.4, -0.24], [r * 0.3, -0.3]], tejido ? m : GOMA), tapa = torneado(tejido ? [[r * 0.36, -0.27], [r * 0.32, -0.16], [r * 0.22, -0.09], [r * 0.1, -0.06], [0, -0.055]] : [[r * 0.8, 0.01], [r * 0.7, 0.09], [r * 0.45, 0.17], [r * 0.2, 0.205], [0, 0.21]], tejido ? GOMA : M.solido({ color: 0x3a4049, rugosidad: 0.3 }));
    movil.add(cono, tapa); g.add(aro, goma, movil); for (let i = 0; i < tornillos; i++) { const a = (i + 0.5) / tornillos * 6.283, t = new THREE.Mesh(new THREE.CylinderGeometry(0.038, 0.038, 0.03, 6).rotateX(Math.PI / 2), GOMA); t.position.set(Math.cos(a) * r * 1.09, Math.sin(a) * r * 1.09, 0.08); g.add(t); }
    g.position.set(0, y, Z + 0.04); return { grupo: g, movil, goma };
  }

  function crearOndas() {
    const g = new THREE.Group(), lista = []; for (let i = 0; i < 4; i++) { const m = new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }), a = new THREE.Mesh(new THREE.TorusGeometry(1, 0.012, 8, 120), m); g.add(a); lista.push([a, m]); } g.position.set(0, -0.5, Z);
    return { grupo: g, mover(t) { lista.forEach(([a, m], i) => { const n = Math.floor(t / 0.5) - i, e = t - n * 0.5, u = e / 2, f = [1, 0.45, 0.9, 0.6][((n % 4) + 4) % 4]; a.position.z = 0.15 + u * 2.1; a.scale.setScalar(0.85 + u * 0.75); const k = f * (1 - u) ** 1.6 * Math.min(1, u * 8); m.color.setRGB(0.2 * k, 0.85 * k, 1.5 * k); }); } };
  }

  function crearEspectro() {
    const N = 84, m = new THREE.InstancedMesh(new THREE.BoxGeometry(0.075, 1, 0.075).translate(0, 0.5, 0), new THREE.MeshBasicMaterial({ color: 0xffffff }), N), c = new THREE.Color(); m.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(N * 3), 3); m.frustumCulled = false; m.position.y = -2.45;
    return { malla: m, mover(t) { const b = Math.max(0, golpe(t)); for (let i = 0; i < N; i++) { const u = Math.abs(i / N * 2 - 1), a = i / N * 6.283 + Math.PI / 2, h = 0.07 + 1.15 * (b * Math.exp(-u * 5) + 0.42 * Math.abs(Math.sin(t * (3 + u * 6) + u * 23)) * Math.abs(Math.sin(u * 17 + t * 1.7)) * (1 - 0.4 * u)); o.position.set(Math.cos(a) * 2.45, 0, Math.sin(a) * 2.45); o.rotation.y = -a; o.scale.set(1, h, 1); o.updateMatrix(); m.setMatrixAt(i, o.matrix); c.setHSL(0.52 + 0.4 * u, 0.95, 0.5).multiplyScalar(0.5 + 1.2 * h); m.setColorAt(i, c); } m.instanceMatrix.needsUpdate = true; m.instanceColor.needsUpdate = true; } };
  }

  const altavoz = new THREE.Group(), grave = crearCono(0.88, -0.5, 8, true), agudo = crearCono(0.38, 1.25, 4, false), ondas = crearOndas(), espectro = crearEspectro(), escenario = new THREE.Group(), grupo = new THREE.Group();
  altavoz.add(crearCaja(), grave.grupo, agudo.grupo, ondas.grupo); escenario.add(altavoz, espectro.malla); escenario.position.y = 0.12;
  const halo = M.halo({ color: 0x2a6fb8, radio: 4.7, intensidad: 0.4 });
  grupo.add(halo, escenario);
  escena.add(grupo);

  return {
    actualizar(t) {
      const b = golpe(t); grave.movil.position.z = 0.075 * b; grave.goma.scale.z = 1 + 0.6 * b; agudo.movil.position.z = 0.012 * Math.sin(t * 60);
      ondas.mover(t); espectro.mover(t); halo.material.uniforms.uT.value = t; halo.material.uniforms.uInt.value = 0.36 + 0.14 * Math.max(0, b);
      altavoz.scale.setScalar(1 + 0.008 * b); escenario.rotation.y = -0.42 + 0.3 * Math.sin(t * 0.3);
    },
  };
}
