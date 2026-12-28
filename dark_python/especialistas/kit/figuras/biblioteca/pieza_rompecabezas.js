// BASE: rompecabezas de cuatro piezas lacadas: tres ya encajadas y la cuarta que llega girando por el aire, entra en su
// hueco y dispara una onda de luz por las juntas; luego vuelve a salir.
// Capas (cada una es una función):
//   lado          -> puntos de un borde con lengüeta, hueco o recto.
//   crearPieza    -> forma completa a partir de sus cuatro lados, con canto redondeado.
//   crearJuntas   -> luz que recorre las uniones al encajar.
//   crearChispas  -> destellos que saltan del encaje.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 193;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const L = 1.75, GR = 0.44, V2 = THREE.Vector2, o = new THREE.Object3D(), uT = { value: 0 }, uG = { value: 0 }, uO = { value: -1 };

  // Va de a hacia b; s = 1 saca lengüeta a la derecha del sentido de avance, -1 la mete y 0 deja el borde recto.
  function lado(a, b, s) {
    const d = b.clone().sub(a), n = new V2(d.y, -d.x), P = (u, v) => a.clone().addScaledVector(d, u).addScaledVector(n, v * s); if (!s) return Array.from({ length: 12 }, (_, i) => P(i / 12, 0)); const pts = [], bez = (p0, p1, p2, p3, N, fin) => { for (let i = 0; i < N + (fin ? 1 : 0); i++) { const t = i / N, k = 1 - t; pts.push(P(k ** 3 * p0[0] + 3 * k * k * t * p1[0] + 3 * k * t * t * p2[0] + t ** 3 * p3[0], k ** 3 * p0[1] + 3 * k * k * t * p1[1] + 3 * k * t * t * p2[1] + t ** 3 * p3[1])); } };
    bez([0, 0], [0.2, 0.03], [0.4, 0.045], [0.41, 0.005], 14); bez([0.41, 0.005], [0.42, 0.05], [0.345, 0.08], [0.345, 0.15], 12); bez([0.345, 0.15], [0.345, 0.27], [0.655, 0.27], [0.655, 0.15], 24); bez([0.655, 0.15], [0.655, 0.08], [0.58, 0.05], [0.59, 0.005], 12); bez([0.59, 0.005], [0.6, 0.045], [0.8, 0.03], [1, 0], 14); return pts;
  }

  function crearPieza(cx, cy, [abajo, derecha, arriba, izquierda], color) {
    const h = L / 2, A = new V2(-h, -h), B = new V2(h, -h), C = new V2(h, h), D = new V2(-h, h), s = new THREE.Shape([...lado(A, B, abajo), ...lado(B, C, derecha), ...lado(C, D, arriba), ...lado(D, A, izquierda)]), b = 0.055, g = new THREE.ExtrudeGeometry(s, { depth: GR - 2 * b, bevelEnabled: true, bevelSize: b, bevelOffset: -b - 0.004, bevelThickness: b, bevelSegments: 6 }).translate(0, 0, -GR / 2 + b);
    const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: { uT, uG, uO, uC: { value: new THREE.Color(color) }, uP: { value: new V2(cx, cy) } }, vertexShader: `varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; void main() { vP = position; vNo = normal; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; uniform float uG; uniform float uO; uniform vec3 uC; uniform vec2 uP; varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; void main() { vec3 n = normalize(vN), v = normalize(vV); vec2 q = vP.xy + uP; float cara = smoothstep(0.9, 0.99, abs(vNo.z)), d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), f = pow(1.0 - max(dot(n, v), 0.0), 4.0); float a = atan(q.y, q.x), r = length(q), dib = smoothstep(0.03, 0.0, abs(fract(r * 2.6 - 0.12 * sin(a * 6.0)) - 0.5) - 0.02) * cara; vec3 c = uC * (0.9 + 0.16 * snoise(vec3(q * 0.8, 1.0))); c = mix(c, c * 1.55 + 0.03, dib * 0.45); c = c * (0.24 + 0.95 * d) + estudio(reflect(-v, n), 0.06) * (0.07 + 0.6 * f); c += (uC + 0.12) * smoothstep(0.96, 0.7, abs(vNo.z)) * 0.18; float on = exp(-pow((r - uO) / 0.2, 2.0)) * step(0.0, uO) * exp(-uO * 0.45); c += (uC * 1.6 + 0.35) * on * (0.45 + 0.8 * dib) + uC * uG * 0.22; gl_FragColor = vec4(c, 1.0); }` })); m.position.set(cx, cy, 0); return m;
  }

  function crearJuntas() { const g = new THREE.Group(), h = L, m = new THREE.ShaderMaterial({ uniforms: { uG, uT }, vertexShader: `varying vec3 vP; void main() { vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`, fragmentShader: `uniform float uG; uniform float uT; varying vec3 vP; void main() { gl_FragColor = vec4(vec3(1.5, 1.25, 0.8) * uG * (0.75 + 0.25 * sin(length(vP.xy) * 9.0 - uT * 8.0)), 1.0); }`, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }); for (const [a, b, s] of JUNTAS) { const p = lado(new V2(...a).multiplyScalar(h), new V2(...b).multiplyScalar(h), s).map((q) => new THREE.Vector3(q.x, q.y, GR / 2 - 0.035)); g.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(p), 150, 0.026, 8), m)); } return g; }

  function crearChispas() { const N = 70, m = new THREE.InstancedMesh(new THREE.OctahedronGeometry(1, 0), new THREE.MeshBasicMaterial({ color: new THREE.Color(2.0, 1.5, 0.7) }), N), d = Array.from({ length: N }, () => { const a = azar() * 6.283, l = azar() < 0.5; return [l ? 0 : azar() * L, l ? azar() * L : 0, Math.cos(a) * (0.4 + azar()), Math.sin(a) * (0.4 + azar()), 0.5 + azar() * 1.4, 0.02 + 0.03 * azar(), azar() * 6]; }); m.frustumCulled = false; return { malla: m, mover(s) { m.visible = s > 0 && s < 1.4; if (!m.visible) return; d.forEach(([x, y, vx, vy, vz, r, g], i) => { const u = s / 1.4; o.position.set(x + vx * s, y + vy * s - 0.5 * s * s, GR / 2 + vz * s * (1 - 0.35 * u)); o.rotation.set(g + s * 4, g * 2 + s * 5, 0); o.scale.setScalar(r * (1 - u) + 0.0001); o.updateMatrix(); m.setMatrixAt(i, o.matrix); }); m.instanceMatrix.needsUpdate = true; } }; }

  // Uniones interiores (en unidades de L) con su sentido, para dibujar la luz: coinciden con los lados de las piezas.
  const JUNTAS = [[[0, 0], [1, 0], 1], [[0, 1], [0, 0], 1], [[-1, 0], [0, 0], -1], [[0, -1], [0, 0], 1]], h = L / 2, tablero = new THREE.Group(), viajera = new THREE.Group(), grupo = new THREE.Group();
  const p1 = crearPieza(-h, h, [-1, -1, 1, 1], 0x1488c8), p2 = crearPieza(-h, -h, [-1, 1, 1, 1], 0xe0a010), p3 = crearPieza(h, -h, [1, -1, -1, -1], 0x18a070), p4 = crearPieza(h, h, [1, 1, -1, 1], 0xd8283f), chispas = crearChispas(); p4.position.set(0, 0, 0); viajera.add(p4); tablero.add(p1, p2, p3, viajera, crearJuntas(), chispas.malla); tablero.scale.setScalar(1.06);
  const halo = M.halo({ color: 0x7a3fb0, radio: 4.4, intensidad: 0.4 });
  grupo.add(halo, tablero);
  escena.add(grupo);

  return {
    actualizar(t) {
      const s = (t + 0.6) % 10, r = (a, b) => { const u = Math.min(1, Math.max(0, (s - a) / (b - a))); return u * u * (3 - 2 * u); }, lejos = 1 - r(0.6, 3.4) + r(8.2, 10), cae = 1 - r(3.2, 3.9) + r(7.8, 8.5), e = s - 3.85; uT.value = t; halo.material.uniforms.uT.value = t;
      viajera.position.set(h + 0.75 * lejos, h + 0.5 * lejos + 0.05 * Math.sin(t * 1.6) * Math.min(1, cae * 2), 0.95 * cae + 0.55 * lejos); viajera.rotation.set(-0.45 * lejos, 0.75 * lejos, -0.55 * lejos + 0.0);
      uG.value = e > 0 ? Math.exp(-e * 0.8) * Math.min(1, e * 10) * Math.min(1, Math.max(0, (7.9 - s) * 3)) : 0; uO.value = e > 0 && e < 3 ? e * 1.9 : -1; chispas.mover(e);
      tablero.rotation.set(-0.22 + 0.06 * Math.sin(t * 0.5), -0.42 + 0.3 * Math.sin(t * 0.3), 0.1);
    },
  };
}
