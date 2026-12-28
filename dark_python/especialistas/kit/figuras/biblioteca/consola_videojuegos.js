// BASE: consola portátil encendida: cuerpo crema de cantos redondos, pantalla con un juego de plataformas en píxeles que se
// juega solo, cruceta, cuatro botones de color, dos palancas y gatillos; los botones se hunden cuando el personaje salta.
// Capas (cada una es una función):
//   placa          -> prisma de esquinas redondas con canto suave.
//   salto          -> altura del personaje en cada momento (también mueve el botón).
//   dibujarJuego   -> un fotograma del juego en un lienzo de 128 x 72.
//   crearPantalla  -> cristal con el juego y los reflejos.
//   crearMandos    -> cruceta, botones, palancas, gatillos, rejilla y luz.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const CREMA = M.solido({ color: 0xe2d9c6, rugosidad: 0.28 }), NEGRO = M.solido({ color: 0x16181e, rugosidad: 0.25 }), GOMA = M.solido({ color: 0x23262e, rugosidad: 0.7, grano: 0.4, escala: 40 }), CORAL = M.solido({ color: 0xd8472c, rugosidad: 0.25 }), Z = 0.34;

  function placa(w, h, r, alto, bisel, m) {
    const s = new THREE.Shape(), a = w / 2 - bisel, b = h / 2 - bisel; s.absarc(a - r, -b + r, r, -Math.PI / 2, 0, false); s.absarc(a - r, b - r, r, 0, Math.PI / 2, false); s.absarc(-a + r, b - r, r, Math.PI / 2, Math.PI, false); s.absarc(-a + r, -b + r, r, Math.PI, Math.PI * 1.5, false);
    return new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: alto - 2 * bisel, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 8, curveSegments: 20 }).translate(0, 0, bisel - alto / 2), m);
  }

  function salto(t) { const u = (t % 1.6) / 0.85; return u < 1 ? 4 * u * (1 - u) : 0; }

  const lienzo = document.createElement("canvas"), x = lienzo.getContext("2d"); lienzo.width = 128; lienzo.height = 72;
  const textura = new THREE.CanvasTexture(lienzo); textura.magFilter = THREE.NearestFilter; textura.minFilter = THREE.LinearFilter; textura.generateMipmaps = false;
  const HEROE = ["..RRRR..", ".RRRRRR.", ".NPPNPP.", ".PPPPPP.", ".AARRAA.", "PAARRAAP", ".AAAAAA."], PIES = [[".AA..AA.", ".MM..MM."], ["..AAAA..", "..MMMM.."]], TINTA = { R: "#2ec9c0", N: "#7dffef", P: "#173b52", A: "#f4f1e6", M: "#ff8a3d" };

  function dibujarJuego(t) {
    const av = Math.floor(t * 34), p = (c, a, b, w, h) => { x.fillStyle = c; x.fillRect(a, b, w, h); }, SUELO = 60;
    ["#2b1a55", "#4a2268", "#7a2f78", "#b8457a", "#ea6a6a", "#ff9d62", "#ffc977"].forEach((c, i) => p(c, 0, i * 8, 128, 16));
    x.fillStyle = "#fff0b8"; for (let i = -9; i <= 9; i++) { const w = Math.round(Math.sqrt(90 - i * i)); x.fillRect(92 - w, 34 + i, 2 * w, 1); }
    for (let i = 0; i < 24; i++) p("#fff4d8", (i * 47) % 128, (i * 23) % 26, 1, 1);
    for (const [vel, c, base, alto, f] of [[0.12, "#7d3a78", 44, 13, 0.05], [0.3, "#4b2560", 52, 9, 0.09]]) for (let i = 0; i < 128; i++) { const q = (i + Math.floor(av * vel)) * f, h = Math.round(alto * (0.5 + 0.35 * Math.sin(q) + 0.25 * Math.sin(q * 2.3 + 1))); p(c, i, base - h, 1, 30 + h); }
    for (let i = -1; i < 18; i++) { const a = i * 8 - av % 8, k = i + Math.floor(av / 8); p("#6fd44a", a, SUELO, 8, 3); p("#3f9a36", a, SUELO + 2, 8, 1); p(k % 2 ? "#a5562c" : "#8f4724", a, SUELO + 3, 8, 9); p("#6f3319", a + (k % 2 ? 2 : 5), SUELO + 6, 2, 1); }
    // Un obstáculo y una fila de monedas por cada salto (1,6 s de recorrido).
    const ciclo = 1.6 * 34, x0 = 30 + 0.42 * 34; for (let k = -1; k < 4; k++) { const n = Math.floor(t / 1.6) + k, ox = Math.round(n * ciclo + x0 - t * 34); if (ox < -30 || ox > 140) continue; for (let q = 0; q < 12; q++) { const w = Math.min(q + 1, 5); p("#7b4bff", ox - w, SUELO - 12 + q, 2 * w, 1); p("#c9b0ff", ox - w, SUELO - 12 + q, w - 1, 1); } for (let j = -1; j <= 1; j++) { const cx = ox + j * 9; if (cx > 32) { const w = [3, 2, 1, 2][Math.floor(t * 8) % 4]; p("#ffd53d", cx - w, SUELO - 32 + Math.abs(j) * 4, 2 * w, 6); p("#fff6b0", cx - w, SUELO - 32 + Math.abs(j) * 4, 1, 6); } } }
    const y = SUELO - 9 - Math.round(20 * salto(t)), filas = HEROE.concat(PIES[salto(t) > 0 ? 0 : Math.floor(t * 9) % 2]); filas.forEach((f, j) => [...f].forEach((c, i) => { if (c !== ".") p(TINTA[c], 26 + i, y + j, 1, 1); }));
    x.font = "bold 8px monospace"; x.fillStyle = "#fff"; x.fillText(String(Math.floor(t / 1.6) * 300 + 1200).padStart(6, "0"), 4, 9); for (let i = 0; i < 3; i++) { const a = 100 + i * 9; p("#ff3d54", a, 3, 2, 2); p("#ff3d54", a + 3, 3, 2, 2); p("#ff3d54", a, 4, 5, 2); p("#ff3d54", a + 1, 6, 3, 1); p("#ff3d54", a + 2, 7, 1, 1); }
    textura.needsUpdate = true;
  }

  function crearPantalla() {
    const g = new THREE.Group(), m = new THREE.Mesh(new THREE.PlaneGeometry(3.02, 1.7), new THREE.ShaderMaterial({ uniforms: { uMapa: { value: textura } }, vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} uniform sampler2D uMapa; varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { vec3 c = pow(texture2D(uMapa, vUv).rgb, vec3(2.2)) * 1.35; vec2 f = fract(vUv * vec2(128.0, 72.0)); c *= 0.9 + 0.1 * step(0.12, f.y) * step(0.12, f.x); vec3 n = normalize(vN), v = normalize(vV); gl_FragColor = vec4(c + estudio(reflect(-v, n), 0.05) * (0.04 + 0.5 * pow(1.0 - max(dot(n, v), 0.0), 4.0)), 1.0); }` })), marco = placa(3.34, 2.02, 0.16, 0.06, 0.02, NEGRO);
    marco.position.z = Z - 0.005; m.position.z = Z + 0.028; g.add(marco, m); return g;
  }

  function crearMandos() {
    const g = new THREE.Group(), botones = [], palancas = [], pon = (m, a, b, z = Z) => { m.position.set(a, b, z); g.add(m); return m; };
    const s = new THREE.Shape(), a = 0.12, b = 0.36; [[-a, b], [a, b], [a, a], [b, a], [b, -a], [a, -a], [a, -b], [-a, -b], [-a, -a], [-b, -a], [-b, a], [-a, a]].reverse().forEach(([u, v], i) => (i ? s.lineTo(u, v) : s.moveTo(u, v))); const hueco = new THREE.CylinderGeometry(0.44, 0.44, 0.03, 64).rotateX(Math.PI / 2);
    pon(new THREE.Mesh(hueco, GOMA), -2.1, -0.42); const cruz = pon(new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: 0.07, bevelEnabled: true, bevelThickness: 0.025, bevelSize: 0.025, bevelSegments: 4 }), NEGRO), -2.1, -0.42);
    [["A", 0.3, 0, 0xd8472c], ["B", 0, -0.3, 0xe0a32a], ["X", 0, 0.3, 0x2f7fd0], ["Y", -0.3, 0, 0x3a9c58]].forEach(([l, u, v, c]) => { const e = new THREE.Group(), f = new THREE.Mesh(new THREE.LatheGeometry([[0, 0.13], [0.08, 0.127], [0.125, 0.11], [0.145, 0.07], [0.145, -0.02]].reverse().map(([p, q]) => new THREE.Vector2(p, q)), 40).rotateX(Math.PI / 2), M.solido({ color: c, rugosidad: 0.18 })), k = document.createElement("canvas"), y = k.getContext("2d"); k.width = k.height = 64; y.fillStyle = "#fff"; y.font = "bold 50px 'Segoe UI', Arial, sans-serif"; y.textAlign = "center"; y.fillText(l, 32, 50); const r = new THREE.Mesh(new THREE.PlaneGeometry(0.17, 0.17), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(k), transparent: true, color: 0xb8b8b8 })); r.position.z = 0.134; e.add(f, r); pon(e, 2.16 + u, 0.44 + v); botones.push(e); });
    for (const [u, v] of [[-2.16, 0.5], [2.16, -0.5]]) { const e = new THREE.Group(), tapa = new THREE.Mesh(new THREE.LatheGeometry([[0.09, 0], [0.09, 0.14], [0.27, 0.17], [0.3, 0.2], [0.29, 0.25], [0.24, 0.255], [0.19, 0.225], [0, 0.215]].map(([p, q]) => new THREE.Vector2(p, q)), 60).rotateX(Math.PI / 2), GOMA), base = new THREE.Mesh(new THREE.CylinderGeometry(0.37, 0.37, 0.04, 64).rotateX(Math.PI / 2), NEGRO), aro = new THREE.Mesh(new THREE.TorusGeometry(0.37, 0.022, 12, 64), CORAL); base.position.set(u, v, Z); aro.position.set(u, v, Z + 0.015); g.add(base, aro); e.add(tapa); pon(e, u, v, Z + 0.01); palancas.push(e); }
    for (const e of [1, -1]) { const h = placa(1.0, 0.34, 0.1, 0.42, 0.06, CORAL); h.position.set(e * 1.72, 1.24, -0.02); g.add(h); const r = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.022, 0.022, 0.02, 12).rotateX(Math.PI / 2), NEGRO, 12), o = new THREE.Object3D(); for (let i = 0; i < 12; i++) { o.position.set(e * 2.24 + (i % 6 - 2.5) * 0.09, -1.07 - Math.floor(i / 6) * 0.08, Z); o.updateMatrix(); r.setMatrixAt(i, o.matrix); } g.add(r); const p = new THREE.Mesh(new THREE.CapsuleGeometry(0.035, 0.14, 6, 14).rotateZ(Math.PI / 2), NEGRO); pon(p, e * 1.84, 0.98); }
    const luz = new THREE.MeshBasicMaterial({ color: new THREE.Color(0.15, 1.8, 0.5) }); pon(new THREE.Mesh(new THREE.SphereGeometry(0.03, 14, 10), luz), 0, 1.09); const l = document.createElement("canvas"), y = l.getContext("2d"); l.width = 256; l.height = 48; y.fillStyle = "#5a5348"; y.font = "bold 34px 'Segoe UI', Arial, sans-serif"; y.textAlign = "center"; y.fillText("D.A.R.K.", 128, 36); pon(new THREE.Mesh(new THREE.PlaneGeometry(0.6, 0.1125), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(l), transparent: true })), 0, -1.1, Z + 0.004);
    return { grupo: g, botones, palancas, cruz };
  }

  const consola = new THREE.Group(), mandos = crearMandos(), grupo = new THREE.Group(), filo = placa(5.68, 2.6, 0.95, 0.1, 0.03, CORAL);
  consola.add(placa(5.7, 2.62, 0.95, 0.68, 0.14, CREMA), filo, crearPantalla(), mandos.grupo); filo.scale.set(1.006, 1.012, 1);
  const halo = M.halo({ color: 0xb0502c, radio: 4.6, intensidad: 0.4 });
  grupo.add(halo, consola);
  escena.add(grupo);

  return {
    actualizar(t) {
      dibujarJuego(t); halo.material.uniforms.uT.value = t;
      const u = t % 1.6; mandos.botones.forEach((b, i) => { b.position.z = Z - (i === 0 ? 0.07 * Math.exp(-((u - 0.06) ** 2) * 90) : 0); });
      mandos.palancas[0].rotation.set(0.05 * Math.sin(t * 2.2), 0.28 + 0.06 * Math.sin(t * 3), 0); mandos.palancas[1].rotation.set(0.2 * Math.sin(t * 0.9), 0.2 * Math.cos(t * 0.9), 0); mandos.cruz.rotation.y = 0.05 * Math.sin(t * 1.3);
      consola.rotation.set(-0.22 + 0.06 * Math.sin(t * 0.5), -0.3 + 0.28 * Math.sin(t * 0.36), 0.05 + 0.03 * Math.sin(t * 0.6)); consola.position.y = 0.07 * Math.sin(t * 0.8);
    },
  };
}
