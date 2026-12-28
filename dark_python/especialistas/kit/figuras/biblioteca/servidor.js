// BASE: armario de servidores: bastidor negro con guías, equipos con bandejas de discos, conmutador con cables de colores,
// panel con gráficas en marcha, cientos de luces que parpadean y un equipo que sale de su raíl y vuelve a entrar.
// Capas (cada una es una función):
//   frontal        -> panel de esquinas redondas para la cara de cada equipo.
//   crearArmario   -> montantes, techo, zócalo, laterales y tiras de luz.
//   crearEquipo    -> un equipo: frontal, asas y su contenido según el tipo.
//   crearCables    -> latiguillos del conmutador.
//   crearLuces     -> todos los leds en una sola malla.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 59;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const W = 2.5, ALTO = 5.5, FONDO = 2.1, U = 0.5, CHASIS = M.metal({ color: 0x434a57, rugosidad: 0.32, patina: 0.1 }), FRENTE = M.metal({ color: 0x7a8494, rugosidad: 0.3 }), PLATA = M.metal({ color: 0xa6aeb8, rugosidad: 0.18 }), HUECO = M.solido({ color: 0x07080b, rugosidad: 0.8 }), o = new THREE.Object3D(), leds = [], relojes = [];

  function frontal(w, h, fondo, r, material) {
    const s = new THREE.Shape(), a = w / 2, b = h / 2; s.moveTo(-a + r, -b); s.lineTo(a - r, -b); s.quadraticCurveTo(a, -b, a, -b + r); s.lineTo(a, b - r); s.quadraticCurveTo(a, b, a - r, b); s.lineTo(-a + r, b); s.quadraticCurveTo(-a, b, -a, b - r); s.lineTo(-a, -b + r); s.quadraticCurveTo(-a, -b, -a + r, -b);
    return new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: fondo, bevelEnabled: true, bevelThickness: 0.012, bevelSize: 0.012, bevelSegments: 3, curveSegments: 6 }), material);
  }
  const caja = (w, h, d, m, x, y, z) => { const c = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); c.position.set(x, y, z); return c; };

  function crearArmario() {
    const g = new THREE.Group(), y = ALTO / 2, luz = new THREE.MeshBasicMaterial({ color: new THREE.Color(0.12, 0.75, 1.35) });
    for (const x of [1, -1]) for (const z of [1, -1]) g.add(caja(0.16, ALTO, 0.16, CHASIS, x * (W / 2 + 0.1), 0, z * (FONDO / 2)));
    const techo = frontal(W + 0.44, FONDO + 0.3, 0.14, 0.12, CHASIS), zocalo = frontal(W + 0.44, FONDO + 0.3, 0.2, 0.12, CHASIS); techo.rotation.x = zocalo.rotation.x = -Math.PI / 2; techo.position.y = y; zocalo.position.y = -y - 0.2; g.add(techo, zocalo);
    for (const s of [1, -1]) {
      g.add(caja(0.03, ALTO, FONDO - 0.12, M.solido({ color: 0x0f1217, rugosidad: 0.3 }), s * (W / 2 + 0.13), 0, 0), caja(0.022, ALTO - 0.3, 0.022, luz, s * (W / 2 + 0.1), 0, FONDO / 2 + 0.09), caja(0.1, ALTO, 0.03, PLATA, s * (W / 2 - 0.02), 0, FONDO / 2 - 0.12));
      const N = 34, r = new THREE.InstancedMesh(new THREE.BoxGeometry(0.012, 0.055, FONDO * 0.62), CHASIS, N); for (let i = 0; i < N; i++) { o.position.set(s * (W / 2 + 0.152), -y + 0.35 + i * (ALTO - 0.7) / (N - 1), 0); o.updateMatrix(); r.setMatrixAt(i, o.matrix); } g.add(r);
    }
    for (const x of [1, -1]) for (const z of [1, -1]) { const p = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.15, 0.12, 24), PLATA); p.position.set(x * 1.15, -y - 0.27, z * 0.9); g.add(p); }
    g.add(caja(W, ALTO, 0.03, HUECO, 0, 0, -FONDO / 2)); const r = document.createElement("canvas"), x = r.getContext("2d"); r.width = 512; r.height = 64; x.fillStyle = "#fff"; x.font = "bold 46px 'Segoe UI', Arial, sans-serif"; x.textAlign = "center"; x.fillText("D . A . R . K .", 256, 48); const m = new THREE.Mesh(new THREE.PlaneGeometry(0.9, 0.112), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(r), transparent: true, color: 0x8fd8ff })); m.position.set(0, y + 0.075, FONDO / 2 + 0.165); g.add(m);
    return g;
  }

  function crearEquipo(tipo, y) {
    const g = new THREE.Group(), h = U - 0.05, z = 0.05, led = (x, dy, color, ritmo) => leds.push({ g, x, y: dy, color, ritmo, f: azar() });
    g.add(caja(W - 0.22, h - 0.05, FONDO - 0.3, CHASIS, 0, 0, -FONDO / 2 + 0.13), frontal(W - 0.03, h, 0.04, 0.03, FRENTE));
    for (const s of [1, -1]) { const a = new THREE.Mesh(new THREE.TorusGeometry(0.11, 0.018, 10, 24, Math.PI), PLATA); a.rotation.set(0, s > 0 ? Math.PI / 2 : Math.PI / 2, Math.PI / 2); a.rotation.set(Math.PI / 2, Math.PI / 2, 0); a.position.set(s * (W / 2 - 0.09), 0, z); g.add(a); }
    if (tipo === "discos") {
      const N = 10, marco = new THREE.InstancedMesh(new THREE.BoxGeometry(0.182, h - 0.09, 0.03), HUECO, N), palanca = new THREE.InstancedMesh(new THREE.BoxGeometry(0.13, h - 0.17, 0.035), CHASIS, N), tira = new THREE.InstancedMesh(new THREE.BoxGeometry(0.1, 0.022, 0.05), PLATA, N);
      for (let i = 0; i < N; i++) { const x = -0.93 + i * 0.196; o.position.set(x, 0, z); o.updateMatrix(); marco.setMatrixAt(i, o.matrix); o.position.z = z + 0.01; o.updateMatrix(); palanca.setMatrixAt(i, o.matrix); o.position.set(x, -0.1, z + 0.015); o.updateMatrix(); tira.setMatrixAt(i, o.matrix); led(x - 0.035, 0.105, [0.1, 1.9, 0.5], 1); led(x + 0.035, 0.105, [0.15, 0.9, 2.2], 5); } g.add(marco, palanca, tira);
    } else if (tipo === "red") {
      const N = 24, p = new THREE.InstancedMesh(new THREE.BoxGeometry(0.105, 0.1, 0.03), HUECO, N), b = new THREE.InstancedMesh(new THREE.BoxGeometry(0.06, 0.025, 0.036), M.metal({ color: 0xd9a441 }), N);
      for (let i = 0; i < N; i++) { const x = -0.86 + (i % 12) * 0.135, dy = i < 12 ? 0.075 : -0.095; o.position.set(x, dy, z); o.updateMatrix(); p.setMatrixAt(i, o.matrix); o.position.y = dy + 0.035; o.updateMatrix(); b.setMatrixAt(i, o.matrix); led(x, dy + 0.075, i % 5 ? [0.2, 1.8, 0.35] : [2.0, 0.9, 0.1], 7); } g.add(p, b); for (let i = 0; i < 3; i++) led(0.9, 0.1 - i * 0.09, [[0.1, 1.9, 0.5], [0.15, 0.9, 2.2], [2.0, 0.9, 0.1]][i], 2);
    } else {
      const pantalla = tipo === "pantalla", material = new THREE.ShaderMaterial({
        uniforms: { uT: { value: 0 } }, vertexShader: `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
        fragmentShader: pantalla ? `${M.ruidoGLSL} uniform float uT; varying vec2 vUv; void main() { vec2 p = vUv; vec3 c = vec3(0.004, 0.02, 0.035); float m = step(0.36, p.x); if (m > 0.5) { float x = (p.x - 0.38) / 0.6, y = 0.45 + 0.2 * snoise(vec3(x * 3.0 + uT * 0.5, 1.0, 0.0)) + 0.1 * snoise(vec3(x * 9.0 + uT * 1.5, 4.0, 0.0)); c += vec3(0.05, 0.5, 0.8) * step(p.y, y) * (0.15 + 0.4 * p.y) + vec3(0.2, 1.3, 1.9) * smoothstep(0.05, 0.0, abs(p.y - y)); c += vec3(0.02, 0.1, 0.14) * (step(0.95, fract(x * 12.0)) + step(0.92, fract(p.y * 4.0))); } else { float i = floor(p.x / 0.045), alto = 0.25 + 0.6 * abs(sin(uT * (0.8 + fract(i * 0.618) * 1.4) + i)); c += mix(vec3(0.1, 1.2, 0.5), vec3(1.7, 0.6, 0.1), step(0.62, p.y)) * step(p.y, alto) * step(0.25, fract(p.x / 0.045)) * step(0.25, fract(p.y * 9.0)) * step(p.x, 0.32) * step(0.08, p.y); } gl_FragColor = vec4(c, 1.0); }`
          : `varying vec2 vUv; uniform float uT; void main() { vec2 p = vUv * vec2(46.0, 9.0); p.x += 0.5 * mod(floor(p.y), 2.0); float d = length(fract(p) - 0.5); vec3 c = mix(vec3(0.004, 0.012, 0.02) + vec3(0.02, 0.22, 0.36) * exp(-pow((vUv.x - 0.5) * 2.6, 2.0)) * (0.6 + 0.4 * sin(uT * 1.5)), vec3(0.05, 0.055, 0.065) * (0.7 + 0.7 * vUv.y), smoothstep(0.33, 0.38, d)); gl_FragColor = vec4(c, 1.0); }`,
      }), m = new THREE.Mesh(new THREE.PlaneGeometry(1.75, h - 0.12), material); m.position.set(-0.05, 0, 0.057); g.add(m); relojes.push(material); for (let i = 0; i < 3; i++) led(0.94, 0.1 - i * 0.09, [[0.1, 1.9, 0.5], [0.15, 0.9, 2.2], [2.0, 0.9, 0.1]][i], 1 + i * 2);
    }
    g.position.set(0, y, FONDO / 2 - 0.06);
    return g;
  }

  function crearCables(y) {
    const g = new THREE.Group(), tonos = [0x1f5fbf, 0xc4471c, 0x2a8f4f, 0xc79a1f].map((c) => M.solido({ color: c, rugosidad: 0.35 }));
    for (let i = 0; i < 9; i++) { const x = -0.86 + i * 0.135 * 1.33, dy = i % 2 ? 0.075 : -0.095, s = i < 5 ? -1 : 1, z = FONDO / 2, fin = s * (W / 2 - 0.02 - (i % 3) * 0.035), c = new THREE.CatmullRomCurve3([[x, y + dy, z], [x, y + dy - 0.02, z + 0.16], [x + (fin - x) * 0.45, y - 0.24 - 0.05 * (i % 4), z + 0.25], [fin, y - 0.42 - (i % 3) * 0.06, z + 0.16], [fin, y - 1.1, z + 0.1], [fin, y - 1.6 - (i % 3) * 0.25, z - 0.02]].map((p) => new THREE.Vector3(...p))); g.add(new THREE.Mesh(new THREE.TubeGeometry(c, 60, 0.022, 10), tonos[i % 4])); const e = caja(0.07, 0.07, 0.1, tonos[i % 4], x, y + dy, z + 0.03); g.add(e); }
    return g;
  }

  function crearLuces(armario) {
    const m = new THREE.InstancedMesh(new THREE.SphereGeometry(0.021, 10, 8), new THREE.MeshBasicMaterial({ color: 0xffffff }), leds.length), c = new THREE.Color(); m.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(leds.length * 3), 3); m.frustumCulled = false; armario.add(m);
    return (t) => { leds.forEach((l, i) => { o.position.set(l.x, l.g.position.y + l.y, l.g.position.z + 0.075); o.updateMatrix(); m.setMatrixAt(i, o.matrix); const n = Math.floor(t * l.ritmo * 1.7 + l.f * 50), on = l.ritmo === 1 ? 1 : (Math.sin(n * 91.7 + l.f * 700) * 43758.5 % 1 + 1) % 1 > 0.42 ? 1 : 0.06; c.setRGB(l.color[0] * on, l.color[1] * on, l.color[2] * on); m.setColorAt(i, c); }); m.instanceMatrix.needsUpdate = true; m.instanceColor.needsUpdate = true; };
  }

  const armario = new THREE.Group(), TIPOS = ["rejilla", "red", "discos", "discos", "pantalla", "discos", "rejilla", "discos", "discos", "rejilla"], equipos = TIPOS.map((tipo, i) => { const e = crearEquipo(tipo, ALTO / 2 - 0.38 - i * (U + 0.025)); armario.add(e); return e; });
  armario.add(crearArmario(), crearCables(equipos[1].position.y));
  const parpadear = crearLuces(armario), grupo = new THREE.Group();
  armario.position.y = 0.05;
  const halo = M.halo({ color: 0x1f6fa8, radio: 4.8, intensidad: 0.4 });
  relojes.push(halo.material);
  grupo.add(halo, armario);
  escena.add(grupo);

  return {
    actualizar(t) {
      for (const m of relojes) m.uniforms.uT.value = t;
      const s = t % 9, k = Math.min(1, Math.max(0, s / 1.6)) - Math.min(1, Math.max(0, (s - 5) / 1.6)), e = k * k * (3 - 2 * k);
      equipos[5].position.z = FONDO / 2 - 0.06 + 0.75 * e;
      parpadear(t);
      armario.rotation.y = -0.5 + 0.28 * Math.sin(t * 0.3);
    },
  };
}
