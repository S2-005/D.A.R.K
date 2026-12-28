// BASE: teclado mecánico con luz de colores: chasis de aluminio, 61 teclas con su letra translúcida, base iluminada que
// asoma entre ellas y un mensaje que se escribe solo: cada pulsación hunde la tecla y lanza una onda de luz.
// Capas (cada una es una función):
//   repartir      -> posición y ancho de cada tecla según sus filas.
//   dibujarLetras -> lienzo con todas las leyendas en su sitio.
//   placa         -> prisma de esquinas redondas para el chasis.
//   crearTecla    -> capuchón ahusado con canto suave.
//   crearChasis   -> cuerpo, bandeja de luz, rueda y pies.
//   crearCable    -> cable rizado con conector.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const U = 0.385, MENSAJE = "HOLA SOY DARK ", RITMO = 0.3;
  const FILAS = [[["Esc", 1], ..."1234567890'¡".split("").map((c) => [c, 1]), ["Borrar", 2]], [["Tab", 1.5], ..."QWERTYUIOP`+".split("").map((c) => [c, 1]), ["Ç", 1.5]], [["Bloq", 1.75], ..."ASDFGHJKLÑ´".split("").map((c) => [c, 1]), ["Intro", 2.25]], [["Mayús", 2.25], ..."ZXCVBNM,.-".split("").map((c) => [c, 1]), ["Mayús", 2.75]], [["Ctrl", 1.25], ["◆", 1.25], ["Alt", 1.25], [" ", 6.25], ["Alt", 1.25], ["Fn", 1.25], ["☰", 1.25], ["Ctrl", 1.25]]];
  const uniforms = { uT: { value: 0 }, uMapa: { value: null }, uGolpes: { value: Array.from({ length: 4 }, () => new THREE.Vector3(0, 0, 9)) } };
  const COLOR = `uniform float uT; uniform vec3 uGolpes[4]; vec3 arco(vec2 p) { vec3 c = 0.5 + 0.5 * cos(6.2832 * (p.x * 0.11 + p.y * 0.09 - uT * 0.12 + vec3(0.0, 0.33, 0.67))); c = pow(c, vec3(1.6)); float o = 0.0; for (int i = 0; i < 4; i++) { float r = length(p - uGolpes[i].xy) - uGolpes[i].z * 3.2; o += exp(-r * r * 9.0) * exp(-uGolpes[i].z * 1.7); } return c * (0.75 + 2.0 * o) + vec3(0.7) * o * 0.6; }`;
  const VERT = `attribute vec2 aCentro; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec2 vC; varying vec3 vNo; void main() { vP = position; vC = aCentro; vNo = normal; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`;

  function repartir() { const l = []; FILAS.forEach((f, j) => { let x = -7.5; for (const [n, w] of f) { l.push({ n, w, x: (x + w / 2) * U, y: (2 - j) * U, j }); x += w; } }); return l; }

  function dibujarLetras(teclas) {
    const l = document.createElement("canvas"), x = l.getContext("2d"), E = 128; l.width = 15 * E; l.height = 5 * E; x.fillStyle = "#000"; x.fillRect(0, 0, l.width, l.height); x.fillStyle = "#fff"; x.textAlign = "center"; x.textBaseline = "middle";
    for (const t of teclas) { x.font = `600 ${t.n.length > 1 ? 27 : 58}px 'Segoe UI', Arial, sans-serif`; x.fillText(t.n, (t.x / U + 7.5) * E, (2.5 - t.y / U) * E + 3); }
    const t = new THREE.CanvasTexture(l); t.anisotropy = 16; return t;
  }

  function placa(w, h, r, alto, bisel, m) {
    const s = new THREE.Shape(), a = w / 2 - bisel, b = h / 2 - bisel; s.absarc(a - r, -b + r, r, -Math.PI / 2, 0, false); s.absarc(a - r, b - r, r, 0, Math.PI / 2, false); s.absarc(-a + r, b - r, r, Math.PI / 2, Math.PI, false); s.absarc(-a + r, -b + r, r, Math.PI, Math.PI * 1.5, false);
    return new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: alto - 2 * bisel, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 5, curveSegments: 14 }).translate(0, 0, bisel), m);
  }

  const TECLA = new THREE.ShaderMaterial({ uniforms, vertexShader: VERT, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL}${COLOR} uniform sampler2D uMapa; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec2 vC; varying vec3 vNo;
    void main() { vec3 n = normalize(vN), v = normalize(vV); vec2 p = vP.xy + vC; float letra = texture2D(uMapa, vec2((p.x / ${U} + 7.5) / 15.0, (p.y / ${U} + 2.5) / 5.0)).r * step(0.8, vNo.z), d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), f = pow(1.0 - max(dot(n, v), 0.0), 3.0); vec3 luz = arco(vC / ${U});
      vec3 c = vec3(0.035, 0.038, 0.047) * (1.6 * d + 0.45) * (1.0 + 0.12 * snoise(vP * 60.0)) + estudio(reflect(-v, n), 0.35) * (0.05 + 0.3 * f); c += luz * letra * 1.35 + luz * smoothstep(0.17, 0.0, vP.z) * 0.55 * (1.0 - step(0.8, vNo.z)); gl_FragColor = vec4(c, 1.0); }` });

  function crearTecla(t) {
    const g = placa(t.w * U - 0.045, U - 0.045, 0.045, 0.26, 0.025, TECLA).geometry, p = g.attributes.position, a = t.w * U / 2, b = U / 2; for (let i = 0; i < p.count; i++) { const k = 0.055 * p.getZ(i) / 0.26, x = p.getX(i), y = p.getY(i); p.setXYZ(i, x * (1 - k / a), y * (1 - k / b) + 0.012 * p.getZ(i) / 0.26, p.getZ(i)); } g.computeVertexNormals();
    const c = new Float32Array(p.count * 2); for (let i = 0; i < p.count; i++) { c[2 * i] = t.x; c[2 * i + 1] = t.y; } g.setAttribute("aCentro", new THREE.BufferAttribute(c, 2)); const m = new THREE.Mesh(g, TECLA); m.position.set(t.x, t.y, 0.1); return m;
  }

  function crearChasis() {
    const g = new THREE.Group(), ALU = M.metal({ color: 0x59616e, rugosidad: 0.28, patina: 0 }), w = 15 * U, h = 5 * U, base = placa(w + 0.42, h + 0.42, 0.14, 0.34, 0.05, ALU); base.position.z = -0.34; g.add(base);
    for (const s of [1, -1]) { const a = new THREE.Mesh(new THREE.BoxGeometry(w + 0.3, 0.12, 0.2), ALU), b = new THREE.Mesh(new THREE.BoxGeometry(0.12, h + 0.3, 0.2), ALU); a.position.set(0, s * (h / 2 + 0.09), 0.06); b.position.set(s * (w / 2 + 0.09), 0, 0.06); g.add(a, b); }
    const luz = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.ShaderMaterial({ uniforms, vertexShader: `varying vec2 vC; void main() { vC = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`, fragmentShader: `${COLOR} varying vec2 vC; void main() { gl_FragColor = vec4(arco(vC / ${U}) * 0.95, 1.0); }` })); luz.position.z = 0.02; g.add(luz);
    for (const s of [1, -1]) { const p = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.12, 0.2), M.solido({ color: 0x111318, rugosidad: 0.7 })); p.position.set(s * 2.3, 0.85, -0.42); g.add(p); }
    return g;
  }

  function crearCable() {
    const g = new THREE.Group(), pts = [], TELA = M.solido({ color: 0x8a2f4a, rugosidad: 0.45 }), ORO = M.metal({ color: 0xd9a441, rugosidad: 0.18 }); for (let i = 0; i <= 420; i++) { const u = i / 420, k = Math.min(1, Math.min(u, 1 - u) * 9), a = u * Math.PI * 2 * 22, x = -1.9 + 2.9 * u; pts.push(new THREE.Vector3(x, 1.95 + 0.13 * k * Math.cos(a), -0.12 + 0.13 * k * Math.sin(a))); } pts.unshift(new THREE.Vector3(-2.2, 1.75, -0.14), new THREE.Vector3(-2.24, 1.5, -0.15), new THREE.Vector3(-2.24, 1.1, -0.15)); pts.splice(0, 3, pts[2], pts[1], pts[0]);
    g.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 900, 0.036, 8), TELA)); const c = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.085, 0.34, 32).rotateZ(Math.PI / 2), ORO); c.position.set(1.12, 1.95, -0.12); g.add(c); return g;
  }

  const teclas = repartir(); uniforms.uMapa.value = dibujarLetras(teclas); teclas.forEach((t) => { t.malla = crearTecla(t); });
  const teclado = new THREE.Group(), grupo = new THREE.Group(), orden = [...MENSAJE].map((c) => teclas.find((t) => t.n === c)); teclado.add(crearChasis(), crearCable(), ...teclas.map((t) => t.malla)); teclado.position.y = -0.1;
  const halo = M.halo({ color: 0x4a3bb0, radio: 4.6, intensidad: 0.42 }), plano = new THREE.Group(); plano.add(teclado);
  grupo.add(halo, plano);
  escena.add(grupo);

  return {
    actualizar(t) {
      uniforms.uT.value = t; halo.material.uniforms.uT.value = t; for (const k of teclas) k.malla.position.z = 0.1;
      const n = Math.floor(t / RITMO); for (let i = 0; i < 4; i++) { const k = orden[(((n - i) % orden.length) + orden.length) % orden.length], e = t - (n - i) * RITMO; uniforms.uGolpes.value[i].set(k.x / U, k.y / U, e); k.malla.position.z = Math.min(k.malla.position.z, 0.1 - 0.085 * Math.min(1, e / 0.05) * Math.exp(-Math.max(0, e - 0.09) * 16)); }
      plano.rotation.set(-0.82 + 0.05 * Math.sin(t * 0.5), 0, 0); teclado.rotation.z = 0.24 + 0.16 * Math.sin(t * 0.3); plano.position.y = 0.06 * Math.sin(t * 0.8);
    },
  };
}
