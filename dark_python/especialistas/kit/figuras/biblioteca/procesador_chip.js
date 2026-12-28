// BASE: procesador en vista despiezada: base con cientos de contactos dorados, silicio con sus núcleos encendidos que
// calculan, columnas de datos que suben y tapa de metal cepillado con la marca grabada, que sube y baja.
// Capas (cada una es una función):
//   losa          -> prisma de esquinas redondas con canto biselado.
//   crearBase     -> sustrato con contactos por debajo y condensadores por encima.
//   crearSilicio  -> dado de silicio: núcleos, memoria y buses que se encienden.
//   crearTapa     -> disipador escalonado con grabado.
//   crearDatos    -> haces y paquetes de luz entre el silicio y la tapa.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 43;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const ORO = M.metal({ color: 0xdba640, rugosidad: 0.14, patina: 0 }), PLATA = M.metal({ color: 0xaab2bc, rugosidad: 0.2 }), o = new THREE.Object3D(), LADO = 3.7;

  function losa(w, r, alto, bisel, material) {
    const s = new THREE.Shape(), a = w / 2 - bisel; s.moveTo(-a + r, -a); s.lineTo(a - r, -a); s.quadraticCurveTo(a, -a, a, -a + r); s.lineTo(a, a - r); s.quadraticCurveTo(a, a, a - r, a); s.lineTo(-a + r, a); s.quadraticCurveTo(-a, a, -a, a - r); s.lineTo(-a, -a + r); s.quadraticCurveTo(-a, -a, -a + r, -a);
    return new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: alto - 2 * bisel, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 6, curveSegments: 14 }).translate(0, 0, bisel), material);
  }

  function crearBase() {
    const g = new THREE.Group(), material = new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; void main() { vP = position; vNo = normal; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV;
        void main() { vec3 n = normalize(vN), v = normalize(vV); float cara = step(0.5, vNo.z); vec2 p = vP.xy, a = abs(p); float m = max(a.x, a.y), menor = min(a.x, a.y);
          float pista = smoothstep(0.32, 0.4, abs(fract((a.x > a.y ? p.y : p.x) * (1.55 - 0.42 * m) * 9.0) - 0.5) * 2.0 - 0.45) * smoothstep(0.86, 0.95, m) * smoothstep(1.7, 1.62, m) * step(menor, m * 0.93), marco = smoothstep(0.012, 0.004, abs(m - 1.72)) + smoothstep(0.012, 0.004, abs(m - 0.88));
          float esquina = step(p.x + p.y, -${(LADO - 0.42).toFixed(2)}) ; float oro = clamp((pista * 0.75 + marco + esquina), 0.0, 1.0) * cara; vec3 c = mix(vec3(0.008, 0.06, 0.05), vec3(0.75, 0.48, 0.15), oro); float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0);
          gl_FragColor = vec4(c * (1.35 * d + 0.35) + estudio(reflect(-v, n), 0.18) * mix(vec3(0.07), vec3(0.5, 0.35, 0.15), oro) + vec3(0.03, 0.35, 0.6) * exp(-max(m - 0.8, 0.0) * 3.2) * cara * 0.55, 1.0); }`,
    });
    g.add(losa(LADO, 0.12, 0.16, 0.025, material));
    const N = 21, pines = []; for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) if (Math.max(Math.abs(i - 10), Math.abs(j - 10)) > 3) pines.push([(i - 10) * 0.165, (j - 10) * 0.165]);
    const m = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.03, 0.022, 0.24, 10).rotateX(Math.PI / 2), ORO, pines.length); pines.forEach(([x, y], i) => { o.position.set(x, y, -0.11); o.updateMatrix(); m.setMatrixAt(i, o.matrix); }); g.add(m);
    const cond = new THREE.InstancedMesh(new THREE.BoxGeometry(0.13, 0.07, 0.06), M.solido({ color: 0x7a5a3a, rugosidad: 0.4 }), 40), puntas = new THREE.InstancedMesh(new THREE.BoxGeometry(0.17, 0.066, 0.055), PLATA, 40); for (let i = 0; i < 40; i++) { const l = i % 4, u = (Math.floor(i / 4) - 4.5) * 0.2, d = 1.08; o.position.set(l < 2 ? u : (l === 2 ? d : -d), l < 2 ? (l ? d : -d) : u, 0.19); o.rotation.z = l < 2 ? Math.PI / 2 : 0; o.updateMatrix(); cond.setMatrixAt(i, o.matrix); puntas.setMatrixAt(i, o.matrix); } o.rotation.z = 0; g.add(puntas, cond);
    return g;
  }

  function crearSilicio() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; void main() { vP = position; vNo = normal; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} uniform float uT; varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV;
        float azar1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); } float caja(vec2 p, vec2 b) { vec2 q = abs(p) - b; return max(q.x, q.y); }
        void main() {
          vec3 n = normalize(vN), v = normalize(vV); float cara = step(0.5, vNo.z); vec2 p = vP.xy / 0.8; vec3 c = vec3(0.012, 0.016, 0.03);
          vec2 g = vec2((p.x + 0.94) / 0.47, (abs(p.y) - 0.28) / 0.33), id = floor(g), f = fract(g) - 0.5; float nucleo = step(0.0, g.x) * step(g.x, 4.0) * step(0.0, g.y) * step(g.y, 2.0), clave = azar1(id + 7.0 * step(0.0, p.y)), carga = pow(0.5 + 0.5 * sin(uT * (0.9 + clave * 1.6) + clave * 30.0), 3.0);
          float b = caja(f, vec2(0.44, 0.42)), dentro = smoothstep(0.0, -0.02, b) * nucleo; vec2 h = f * vec2(13.0, 9.0), hi = floor(h); float celda = azar1(hi + id * 17.0), brilla = step(0.45, celda) * smoothstep(0.45, 0.3, max(abs(fract(h.x) - 0.5), abs(fract(h.y) - 0.5))), parp = 0.35 + 0.65 * step(0.45, fract(uT * (0.6 + celda) + celda * 9.0));
          vec3 tono = mix(vec3(0.05, 0.65, 1.3), vec3(1.4, 0.45, 0.08), smoothstep(0.55, 1.0, carga)); c += dentro * (tono * 0.08 + tono * brilla * parp * (0.2 + 1.0 * carga)) + tono * smoothstep(0.03, 0.0, abs(b)) * nucleo * (0.35 + 0.8 * carga);
          float banda = smoothstep(0.25, 0.235, abs(p.y)) * step(abs(p.x), 0.94); vec2 q = vec2(p.x * 26.0, p.y * 14.0); float mem = step(0.3, azar1(floor(q))) * smoothstep(0.46, 0.36, max(abs(fract(q.x) - 0.5), abs(fract(q.y) - 0.5))), onda = exp(-abs(fract(uT * 0.35) * 2.6 - 1.3 - p.x) * 5.0); c += banda * mem * (vec3(0.35, 0.12, 0.8) * 0.35 + vec3(0.6, 0.4, 1.4) * onda);
          c += vec3(0.1, 0.8, 1.3) * smoothstep(0.012, 0.0, abs(max(abs(p.x), abs(p.y)) - 0.965)) * 0.8; c *= cara; c += estudio(reflect(-v, n), 0.05) * (0.05 + 0.4 * pow(max(1.0 - dot(n, v), 0.0), 4.0)) * mix(vec3(1.0), 0.6 + 0.6 * cos(6.28 * (dot(n, v) * 2.0 + vP.x * 0.3 + vec3(0.0, 0.33, 0.67))), 0.6);
          gl_FragColor = vec4(c, 1.0);
        }`,
    });
    const m = losa(1.6, 0.03, 0.09, 0.012, material); m.position.z = 0.17;
    return { malla: m, material };
  }

  function crearTapa() {
    const l = document.createElement("canvas"), x = l.getContext("2d"); l.width = l.height = 1024; x.fillStyle = "#000"; x.fillRect(0, 0, 1024, 1024); x.fillStyle = x.strokeStyle = "#fff"; x.textAlign = "center"; x.font = "700 168px 'Segoe UI', Arial, sans-serif"; x.fillText("D.A.R.K.", 512, 520); x.font = "500 58px Consolas, monospace"; x.fillText("NÚCLEO X1 · 16 HILOS", 512, 640); x.font = "40px Consolas, monospace"; x.fillText("5,20 GHz   3 nm   L2612A", 512, 720); x.lineWidth = 7; x.beginPath(); x.moveTo(512, 210); x.lineTo(592, 256); x.lineTo(592, 348); x.lineTo(512, 394); x.lineTo(432, 348); x.lineTo(432, 256); x.closePath(); x.moveTo(512, 394); x.lineTo(512, 302); x.lineTo(592, 256); x.moveTo(512, 302); x.lineTo(432, 256); x.stroke(); x.lineWidth = 3; x.strokeRect(70, 70, 884, 884); for (let i = 0; i < 12; i++) for (let j = 0; j < 12; j++) if (azar() < 0.5 || i * j === 0) x.fillRect(110 + i * 9, 830 + j * 9, 9, 9);
    const t = new THREE.CanvasTexture(l); t.anisotropy = 16;
    const material = new THREE.ShaderMaterial({
      uniforms: { uMapa: { value: t } },
      vertexShader: `varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; varying vec3 vX; void main() { vP = position; vNo = normal; vN = normalMatrix * normal; vX = normalMatrix * vec3(1.0, 0.0, 0.0); vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform sampler2D uMapa; varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; varying vec3 vX;
        void main() { float cara = step(0.6, vNo.z); vec2 u = vP.xy / 2.35 + 0.5; float raya = snoise(vec3(vP.x * 1.5, vP.y * 130.0, 1.0)) * 0.6 + snoise(vec3(vP.x * 4.0, vP.y * 260.0, 4.0)) * 0.4, g = texture2D(uMapa, u).r * cara, r = (texture2D(uMapa, u + vec2(-0.002, 0.002)).r - texture2D(uMapa, u - vec2(-0.002, 0.002)).r) * cara;
          vec3 n = normalize(normalize(vN) + 0.035 * raya * vec3(0.0, 1.0, 0.0) - 0.16 * r * normalize(vX)), v = normalize(vV); vec3 re = (estudio(reflect(-v, n), 0.3) + estudio(reflect(-v, normalize(n + vec3(0.0, 0.12, 0.0))), 0.35) + estudio(reflect(-v, normalize(n - vec3(0.0, 0.12, 0.0))), 0.35)) / 3.0; float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0);
          vec3 c = vec3(0.6, 0.63, 0.68) * (re * 0.8 + 0.42 * d + 0.06) * (1.0 + 0.09 * raya); c = mix(c, vec3(0.025, 0.03, 0.04) + c * 0.1, g * 0.9); if (vNo.z < -0.5) c += vec3(0.05, 0.4, 0.7) * exp(-dot(vP.xy, vP.xy) * 0.7) * 0.7;
          gl_FragColor = vec4(c, 1.0); }`,
    });
    const g = new THREE.Group(), arriba = losa(2.62, 0.16, 0.2, 0.04, material); arriba.position.z = 0.1; g.add(losa(3.0, 0.22, 0.12, 0.025, material), arriba);
    return g;
  }

  function crearDatos() {
    const g = new THREE.Group(), material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `attribute float aFase; varying float vF; varying float vU; void main() { vF = aFase; vU = position.y + 0.5; gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position.x, position.z, position.y + 0.5, 1.0); }`,
      fragmentShader: `uniform float uT; varying float vF; varying float vU; void main() { float x = fract(uT * (0.35 + 0.4 * fract(vF * 7.0)) + vF) * 1.4 - vU, p = x > 0.0 ? exp(-x * 9.0) : exp(x * 60.0); gl_FragColor = vec4(mix(vec3(0.1, 0.8, 1.5), vec3(0.75, 0.35, 1.5), step(0.75, fract(vF * 13.0))) * (0.05 + p * 1.2) * smoothstep(0.0, 0.04, vU) * smoothstep(1.0, 0.9, vU), 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    }), N = 120, geo = new THREE.CylinderGeometry(0.009, 0.009, 1, 6, 12, true); geo.setAttribute("aFase", new THREE.InstancedBufferAttribute(new Float32Array(Array.from({ length: N }, azar)), 1));
    const m = new THREE.InstancedMesh(geo, material, N); for (let i = 0; i < N; i++) { o.position.set((Math.round(azar() * 13) / 13 - 0.5) * 1.45, (Math.round(azar() * 13) / 13 - 0.5) * 1.45, 0); o.updateMatrix(); m.setMatrixAt(i, o.matrix); } m.position.z = 0.27; m.frustumCulled = false; g.add(m);
    return { grupo: g, haces: m, material };
  }

  const silicio = crearSilicio(), tapa = crearTapa(), datos = crearDatos(), chip = new THREE.Group(), plano = new THREE.Group(), grupo = new THREE.Group();
  chip.add(crearBase(), silicio.malla, tapa, datos.grupo); chip.position.z = -1.05;
  plano.add(chip); plano.rotation.x = -1.12;
  const halo = M.halo({ color: 0x2468b4, radio: 4.6, intensidad: 0.42 });
  grupo.add(halo, plano);
  grupo.scale.setScalar(1.04);
  escena.add(grupo);

  return {
    actualizar(t) {
      const alto = 2.0 + 0.25 * Math.sin(t * 0.6);
      tapa.position.z = 0.27 + alto; datos.haces.scale.z = alto;
      silicio.material.uniforms.uT.value = t; datos.material.uniforms.uT.value = t; halo.material.uniforms.uT.value = t;
      chip.rotation.z = 0.62 + 0.3 * Math.sin(t * 0.24);
    },
  };
}
