// BASE: hora del té: tetera de esmalte azul que escurre sobre verde celadón, con asa, pitorro y tapa de filo dorado; se
// inclina, sirve un chorro ámbar en la taza, que se llena, y sale vapor. Todo sobre una bandeja de madera.
// Capas (cada una es una función):
//   torneado      -> sólido de revolución a partir de un perfil.
//   tuboAhusado   -> tubo cuyo grosor cambia a lo largo.
//   crearEsmalte  -> material vidriado de dos colores con chorretes.
//   crearTetera   -> cuerpo, tapa, pitorro y asa.
//   crearTaza     -> taza con té, plato y bandeja.
//   crearChorro   -> caída del té; se recalcula según la inclinación.
//   crearVapor    -> volutas sobre la taza y la tetera.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const V3 = THREE.Vector3, ORO = M.metal({ color: 0xdca84a, rugosidad: 0.15, patina: 0 }), VERT = `varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec2 vUv; void main() { vP = position; vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, uT = { value: 0 }, PUNTA = new V3(2.02, 0.86, 0);

  function torneado(puntos, m, suave = true) { const p = puntos.map(([x, y]) => new V3(Math.max(x, 0.0001), y, 0)), q = suave ? new THREE.CatmullRomCurve3(p, false, "centripetal").getPoints(puntos.length * 8) : p; return new THREE.Mesh(new THREE.LatheGeometry(q.map((v) => new THREE.Vector2(Math.max(v.x, 0.0001), v.y)), 120), m); }

  function tuboAhusado(puntos, radio, m, S = 80) { const c = new THREE.CatmullRomCurve3(puntos.map((p) => new V3(...p))), t = new THREE.TubeGeometry(c, S, 1, 28), a = t.attributes.position; for (let i = 0; i <= S; i++) { const e = c.getPointAt(i / S), r = radio(i / S); for (let j = 0; j <= 28; j++) { const n = i * 29 + j; a.setXYZ(n, e.x + (a.getX(n) - e.x) * r, e.y + (a.getY(n) - e.y) * r, e.z + (a.getZ(n) - e.z) * r); } } t.computeVertexNormals(); return new THREE.Mesh(t, m); }

  function crearEsmalte(corte) {
    return new THREE.ShaderMaterial({ vertexShader: VERT, side: THREE.DoubleSide, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vec3 v = normalize(vV), n = normalize(vN); if (dot(n, v) < 0.0) n = -n; float a = atan(vP.z, vP.x), g = snoise(vec3(cos(a) * 2.6, sin(a) * 2.6, 1.0)) * 0.24 + snoise(vec3(cos(a) * 7.0, sin(a) * 7.0, 3.0)) * 0.12, h = vP.y - ${corte.toFixed(2)} + g, k = smoothstep(-0.05, 0.05, h), borde = exp(-h * h * 260.0); float mota = smoothstep(0.55, 0.8, snoise(vP * 16.0));
      vec3 c = mix(vec3(0.24, 0.42, 0.33) + 0.05 * snoise(vP * 3.0), mix(vec3(0.02, 0.1, 0.32), vec3(0.03, 0.24, 0.4), 0.5 + 0.5 * snoise(vP * vec3(4.0, 1.2, 4.0))), k); c = mix(c, vec3(0.5, 0.62, 0.6), borde * 0.55); c = mix(c, vec3(0.12, 0.07, 0.03), mota * (1.0 - k) * 0.6); n = normalize(n + 0.025 * vec3(snoise(vP * 5.0), snoise(vP * 5.0 + 8.0), 0.0) + vec3(0.0, borde * 0.12, 0.0)); float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), f = 0.055 + 0.7 * pow(1.0 - max(dot(n, v), 0.0), 4.0); gl_FragColor = vec4(c * (1.05 * d + 0.26) + estudio(reflect(-v, n), 0.04) * f, 1.0); }` });
  }

  function crearTetera() {
    const g = new THREE.Group(), E = crearEsmalte(0.12), aro = (r, y, k, m = ORO) => { const a = new THREE.Mesh(new THREE.TorusGeometry(r, k, 14, 90).rotateX(Math.PI / 2), m); a.position.y = y; g.add(a); };
    g.add(torneado([[0, -0.98], [0.6, -0.98], [0.72, -0.92], [1.08, -0.6], [1.26, -0.12], [1.15, 0.36], [0.78, 0.72], [0.56, 0.8]], E)); aro(0.6, -0.98, 0.05); aro(0.57, 0.81, 0.045);
    const tapa = new THREE.Group(); tapa.add(torneado([[0.54, 0.82], [0.5, 0.9], [0.3, 1.02], [0.1, 1.07], [0, 1.07]], E), torneado([[0.06, 1.05], [0.05, 1.12], [0.13, 1.19], [0.15, 1.28], [0.08, 1.36], [0, 1.375]], ORO)); g.add(tapa);
    g.add(tuboAhusado([[0.9, -0.42, 0], [1.32, -0.3, 0], [1.56, 0.1, 0], [1.72, 0.55, 0], [2.02, 0.86, 0]], (u) => 0.31 - 0.2 * u ** 0.75, E)); const boca = new THREE.Mesh(new THREE.TorusGeometry(0.115, 0.03, 12, 40), ORO); boca.position.copy(PUNTA); boca.quaternion.setFromUnitVectors(new V3(0, 0, 1), new V3(0.7, 0.72, 0).normalize()); g.add(boca);
    g.add(tuboAhusado([[-0.86, 0.5, 0], [-1.25, 0.82, 0], [-1.72, 0.72, 0], [-1.9, 0.2, 0], [-1.66, -0.32, 0], [-1.16, -0.44, 0]], (u) => 0.115 + 0.04 * Math.abs(2 * u - 1) ** 3, E)); return { grupo: g, tapa };
  }

  function crearTaza() {
    const g = new THREE.Group(), E = crearEsmalte(0.42), nivel = { value: 0.5 }; g.add(torneado([[0, 0.03], [0.26, 0], [0.3, 0.06], [0.42, 0.16], [0.6, 0.45], [0.65, 0.74], [0.62, 0.745], [0.56, 0.46], [0.4, 0.2], [0, 0.13]], E)); const a = new THREE.Mesh(new THREE.TorusGeometry(0.636, 0.022, 12, 90).rotateX(Math.PI / 2), ORO); a.position.y = 0.745; g.add(a, tuboAhusado([[0.6, 0.6, 0], [0.86, 0.64, 0], [0.95, 0.42, 0], [0.78, 0.24, 0], [0.5, 0.28, 0]], () => 0.05, E, 50));
    const te = new THREE.Mesh(new THREE.CircleGeometry(1, 72).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({ uniforms: { uT, uC: { value: 0 } }, vertexShader: VERT, fragmentShader: `${M.estudioGLSL} uniform float uT; uniform float uC; varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { float r = length(vP.xz); vec3 n = normalize(vN + 0.16 * uC * vec3(normalize(vP.xz + 1e-4).x, 0.0, normalize(vP.xz + 1e-4).y) * sin(r * 26.0 - uT * 13.0) * exp(-r * 1.6)), v = normalize(vV); gl_FragColor = vec4(mix(vec3(0.75, 0.27, 0.03), vec3(0.32, 0.075, 0.01), r) * 0.75 + estudio(reflect(-v, n), 0.03) * 0.22, 1.0); }` })); g.add(te);
    const plato = torneado([[0, -0.03], [0.5, -0.03], [0.62, 0.0], [1.02, 0.1], [1.05, 0.13], [1.0, 0.14], [0.6, 0.04], [0, 0.02]], E), filo = new THREE.Mesh(new THREE.TorusGeometry(1.04, 0.018, 10, 100).rotateX(Math.PI / 2), ORO); filo.position.y = 0.13; g.add(plato, filo); return { grupo: g, te };
  }

  const TE = new THREE.ShaderMaterial({ uniforms: { uT }, vertexShader: VERT, transparent: true, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vec3 v = normalize(vV), n = normalize(normalize(vN) + 0.2 * vec3(snoise(vec3(vP.x * 9.0, vP.y * 4.0 + uT * 9.0, 0.0)), 0.0, 0.0)); float f = pow(1.0 - max(dot(n, v), 0.0), 2.0); gl_FragColor = vec4(mix(vec3(1.0, 0.42, 0.06), vec3(0.42, 0.11, 0.01), f) * 0.85 + estudio(reflect(-v, n), 0.05) * (0.12 + 0.5 * f), 0.92); }` });

  function crearChorro() { const m = new THREE.Mesh(new THREE.BufferGeometry(), TE); m.frustumCulled = false; return { malla: m, poner(p, q, k0, k1) { m.visible = k1 > k0 + 0.02; if (!m.visible) return; const pts = [], N = 26; for (let i = 0; i <= N; i++) { const u = k0 + (k1 - k0) * i / N; pts.push(new V3(p.x + (q.x - p.x) * (0.75 * u + 0.25 * (1 - (1 - u) ** 2)), p.y + (q.y - p.y) * u * u + 0.05 * Math.sin(Math.PI * u) , p.z)); } const c = new THREE.CatmullRomCurve3(pts), t = new THREE.TubeGeometry(c, N, 1, 14), a = t.attributes.position, uu = c; for (let i = 0; i <= N; i++) { const e = uu.getPointAt(i / N), r = 0.085 - 0.04 * i / N; for (let j = 0; j <= 14; j++) { const n = i * 15 + j; a.setXYZ(n, e.x + (a.getX(n) - e.x) * r, e.y + (a.getY(n) - e.y) * r, e.z + (a.getZ(n) - e.z) * r); } } m.geometry.dispose(); m.geometry = t; } }; }

  function crearVapor(w, h) { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h).translate(0, h / 2, 0), new THREE.ShaderMaterial({ uniforms: { uT, uK: { value: 1 } }, vertexShader: `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`, fragmentShader: `${M.ruidoGLSL} uniform float uT; uniform float uK; varying vec2 vUv; void main() { vec2 p = vUv; float x = (p.x - 0.5) * 2.0 + 0.32 * p.y * snoise(vec3(p.y * 1.8 - uT * 0.35, 1.0, uT * 0.1)); float n = pow(max(0.0, 1.0 - abs(snoise(vec3(x * 1.7, p.y * 1.7 - uT * 0.42, uT * 0.12)))), 3.5) * 0.7 + 0.3 * max(0.0, fbm(vec3(x * 2.0, p.y * 2.2 - uT * 0.5, 4.0))); float e = smoothstep(0.35 + 0.6 * p.y, 0.0, abs(x)) * smoothstep(0.0, 0.14, p.y) * smoothstep(1.0, 0.35, p.y); gl_FragColor = vec4(vec3(0.75, 0.82, 0.88) * n * e * 0.5 * uK, 1.0); }`, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide })); m.renderOrder = 4; return m; }

  const tetera = crearTetera(), taza = crearTaza(), chorro = crearChorro(), vapor = crearVapor(1.7, 2.3), mesa = new THREE.Group(), grupo = new THREE.Group(), CX = 1.55, CY = -2.02;
  taza.grupo.position.set(CX, CY, 0.15); vapor.position.set(CX, CY + 0.72, 0.15);
  const bandeja = torneado([[0, -2.32], [2.75, -2.32], [2.9, -2.24], [2.94, -2.02], [2.86, -2.0], [2.78, -2.14], [0, -2.14]], M.madera({ color: 0x7a4a28, oscuro: 0x361c0d, eje: [1, 0, 0.2], barniz: 0.3 }), false); mesa.add(tetera.grupo, taza.grupo, chorro.malla, vapor, bandeja); mesa.position.y = 0.25;
  const halo = M.halo({ color: 0x2f7f86, radio: 4.7, intensidad: 0.36 });
  grupo.add(halo, mesa);
  escena.add(grupo);

  return {
    actualizar(t) {
      const s = (t + 3) % 14, r = (a, b) => { const u = Math.min(1, Math.max(0, (s - a) / (b - a))); return u * u * (3 - 2 * u); }, sirve = r(0.4, 2) - r(8, 9.6), giro = -0.82 * sirve, tp = tetera.grupo; uT.value = t; halo.material.uniforms.uT.value = t;
      tp.rotation.z = giro; tp.position.set(-0.75 + 0.05 * sirve, -0.9 + 1.55 * sirve + 0.02 * Math.sin(t * 1.3), 0.15); if (sirve < 0.01) tp.position.y = -1.11 + 0.21; tetera.tapa.position.y = 0.012 * Math.max(0, Math.sin(t * 14)) * (1 - sirve);
      const c = Math.cos(giro), n = Math.sin(giro), p = new V3(tp.position.x + PUNTA.x * c - PUNTA.y * n, tp.position.y + PUNTA.x * n + PUNTA.y * c, 0.15), lleno = 0.2 + 0.42 * r(2, 8.4) - 0.42 * r(11.5, 13.8), cae = r(1.7, 2.3), corta = r(8.0, 8.7);
      taza.te.position.y = lleno; taza.te.scale.setScalar(0.38 + 0.4 * (lleno - 0.16)); taza.te.material.uniforms.uC.value = cae * (1 - corta); chorro.poner(p, new V3(CX - 0.05, CY + lleno, 0.15), corta, cae); vapor.material.uniforms.uK.value = 0.55 + 0.45 * r(2, 6);
      mesa.rotation.y = -0.12 + 0.3 * Math.sin(t * 0.3); vapor.rotation.y = -mesa.rotation.y;
    },
  };
}
