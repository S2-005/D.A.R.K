// BASE: batería de cristal que se carga: energía líquida con volumen y burbujas que sube de nivel, cambia de rojo a verde
// según la carga, rayo macizo en el centro, casquillos de metal y arcos eléctricos por fuera.
// Capas (cada una es una función):
//   torneado        -> sólido de revolución a partir de un perfil suave.
//   carga           -> nivel de 0 a 1 en cada momento: sube, se queda llena y vuelve a empezar.
//   crearCasquillos -> polos de metal, aros y varillas.
//   crearLiquido    -> energía atravesada rayo a rayo, con superficie y burbujas.
//   crearRayo       -> símbolo macizo del interior.
//   crearCristal    -> tubo exterior: solo reflejos y marcas de nivel.
//   crearArcos      -> descargas alrededor.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 67;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const ACERO = M.metal({ color: 0xa4acb7, rugosidad: 0.13 }), OSCURO = M.metal({ color: 0x2c323c, rugosidad: 0.28 }), R = 1.16, H = 1.72, tinte = { value: new THREE.Color() }, nivel = { value: 0 };

  function torneado(puntos, material) { const c = new THREE.CurvePath(); for (let i = 1; i < puntos.length; i++) c.add(new THREE.LineCurve(new THREE.Vector2(...puntos[i - 1]), new THREE.Vector2(...puntos[i]))); return new THREE.Mesh(new THREE.LatheGeometry(puntos.map(([x, y]) => new THREE.Vector2(Math.max(x, 0.0001), y)), 120), material); }

  function carga(t) { const s = t % 14, k = Math.min(1, s / 10); return s > 13 ? 1 - (s - 13) * 0.95 : 0.05 + 0.95 * k + 0.012 * Math.sin(t * 3) * (1 - k); }

  function crearCasquillos() {
    const g = new THREE.Group(), luz = new THREE.MeshBasicMaterial({ color: 0xffffff });
    const tapa = [[0, 0.02], [R - 0.05, 0.02], [R + 0.09, 0.0], [R + 0.13, 0.05], [R + 0.13, 0.2], [R + 0.09, 0.24], [R + 0.09, 0.3], [R + 0.13, 0.34], [R + 0.13, 0.46], [R + 0.05, 0.56], [R - 0.25, 0.6], [0, 0.6]];
    const arriba = torneado(tapa, ACERO), abajo = torneado(tapa, OSCURO), polo = torneado([[0.5, 0.58], [0.5, 0.64], [0.45, 0.68], [0.45, 0.88], [0.4, 0.94], [0, 0.94]], ACERO); arriba.position.y = polo.position.y = H; abajo.position.y = -H; abajo.rotation.x = Math.PI; g.add(arriba, abajo, polo);
    for (const s of [1, -1]) { const a = new THREE.Mesh(new THREE.TorusGeometry(R + 0.1, 0.026, 14, 120).rotateX(Math.PI / 2), luz), b = new THREE.Mesh(new THREE.TorusGeometry(R + 0.02, 0.05, 16, 120).rotateX(Math.PI / 2), OSCURO); a.position.y = s * (H + 0.27); b.position.y = s * (H - 0.02); g.add(a, b); }
    for (let i = 0; i < 4; i++) { const a = i / 4 * Math.PI * 2 + Math.PI / 4, v = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 2 * H, 20), OSCURO); v.position.set(Math.cos(a) * (R + 0.07), 0, Math.sin(a) * (R + 0.07)); g.add(v); for (const y of [-1.3, 1.3]) { const t = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.16, 6), ACERO); t.position.set(v.position.x, y, v.position.z); g.add(t); } }
    return { grupo: g, luz };
  }

  function crearLiquido() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uNivel: nivel, uTinte: tinte },
      vertexShader: `varying vec3 vP; varying vec3 vCam; void main() { vP = position; vCam = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL} uniform float uT; uniform float uNivel; uniform vec3 uTinte; varying vec3 vP; varying vec3 vCam;
        float altura(vec2 p) { return ${(-H).toFixed(2)} + uNivel * ${(2 * H).toFixed(2)} + 0.035 * sin(p.x * 5.0 + uT * 2.6) + 0.028 * sin(p.y * 6.0 - uT * 2.1) + 0.015 * sin((p.x + p.y) * 11.0 + uT * 4.0); }
        void main() {
          vec3 d = normalize(vP - vCam); float A = dot(d.xz, d.xz), B = dot(vCam.xz, d.xz), C = dot(vCam.xz, vCam.xz) - 1.0816, D = max(B * B - A * C, 0.0), t0 = (-B - sqrt(D)) / A, t1 = (-B + sqrt(D)) / A; float ya = (-${H.toFixed(2)} - vCam.y) / d.y, yb = (${H.toFixed(2)} - vCam.y) / d.y; t0 = max(t0, min(ya, yb)); t1 = min(t1, max(ya, yb)); if (t1 <= t0) discard;
          float paso = (t1 - t0) / 16.0, s = t0 + paso * 0.5, T = 1.0; vec3 c = vec3(0.0); bool antes = false;
          for (int i = 0; i < 16; i++) { vec3 p = vCam + d * s; float h = altura(p.xz) - p.y; if (h > 0.0) { float r = length(p.xz), n = snoise(vec3(p.x * 1.3, p.y * 1.1 - uT * 0.45, p.z * 1.3)), hilo = pow(1.0 - abs(n), 7.0), k = 1.0 - exp(-paso * 0.62); c += T * k * uTinte * (0.42 + 0.9 * hilo + 0.75 * exp(-h * 3.2) + 0.35 * smoothstep(0.7, 1.04, r)); T *= 1.0 - k; } s += paso; }
          vec3 e = vCam + d * t0; float he = altura(e.xz) - e.y, u = (altura(vec2(0.0)) - vCam.y) / d.y; vec3 q = vCam + d * u; if (u > t0 && u < t1) { float r = length(q.xz) / 1.04, o = snoise(vec3(q.xz * 3.5, uT * 0.8)); c += uTinte * (0.35 + 0.3 * o + 0.9 * smoothstep(0.86, 1.0, r)) * 0.9; T *= 0.72; }
          c += (uTinte + 0.25) * exp(-abs(he) * 34.0) * 0.9;
          for (int i = 0; i < 3; i++) { float f = float(i), z = 0.75 - 0.6 * f; float tz = t0 + (t1 - t0) * (0.12 + 0.36 * f); vec3 p = vCam + d * tz; vec2 g = vec2(atan(p.z, p.x) * (3.0 + f), p.y * 2.4 - uT * (0.8 + 0.3 * f)), id = floor(g); vec2 a = fract(sin(vec2(dot(id, vec2(127.1, 311.7)), dot(id, vec2(269.5, 183.3)))) * 43758.5); vec2 w = (fract(g) - 0.5 - (a - 0.5) * 0.6) / vec2(3.0 + f, 2.4); float b = length(w), rad = 0.012 + 0.03 * a.x * a.x; if (a.y > 0.45 && altura(p.xz) - p.y > 0.06) c += (uTinte * 0.8 + 0.25) * (smoothstep(rad, rad * 0.8, b) * (0.12 + 0.5 * smoothstep(rad * 0.3, rad, b)) + 0.9 * smoothstep(0.012, 0.0, length(w - rad * vec2(-0.35, 0.4)))) * 0.85; }
          gl_FragColor = vec4(c, (1.0 - T) * 0.85);
        }`,
      transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    const m = new THREE.Mesh(new THREE.CylinderGeometry(1.045, 1.045, 2 * H, 96, 1, false), material); m.renderOrder = 2;
    return { malla: m, material };
  }

  function crearRayo() {
    const s = new THREE.Shape(); [[0.2, 1.1], [-0.52, -0.12], [-0.06, -0.12], [-0.2, -1.1], [0.52, 0.2], [0.07, 0.2]].forEach(([x, y], i) => (i ? s.lineTo(x, y) : s.moveTo(x, y))); s.closePath();
    const material = new THREE.MeshBasicMaterial({ color: 0xffffff }), g = new THREE.Group(), canto = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: 0.16, bevelEnabled: true, bevelThickness: 0.05, bevelSize: 0.05, bevelSegments: 4 }).translate(0, 0, -0.08), ACERO), cara = new THREE.ShapeGeometry(s);
    g.add(canto); for (const z of [1, -1]) { const c = new THREE.Mesh(cara, material); c.position.z = z * 0.135; if (z < 0) c.rotation.y = Math.PI; if (z < 0) c.scale.x = -1; material.side = THREE.DoubleSide; g.add(c); }
    return { grupo: g, material };
  }

  function crearCristal() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uNivel: nivel, uTinte: tinte },
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} uniform float uNivel; uniform vec3 uTinte; varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() { vec3 n = normalize(vN), v = normalize(vV); float f = 0.045 + 0.9 * pow(max(1.0 - dot(n, v), 0.0), 3.0), y = (vP.y + ${H.toFixed(2)}) / ${(2 * H).toFixed(2)}, a = fract(atan(vP.z, vP.x) / 1.5707963), m = fract(y * 20.0 + 0.5) - 0.5, larga = step(abs(fract(y * 4.0 + 0.5) - 0.5), 0.06), raya = smoothstep(0.09, 0.05, abs(m)) * step(abs(a - 0.5), 0.035 + 0.05 * larga) * step(0.04, y) * step(y, 0.96);
          gl_FragColor = vec4(estudio(reflect(-v, n), 0.04) * f + mix(vec3(0.16, 0.18, 0.21), uTinte * 0.9 + 0.12, step(y, uNivel)) * raya, 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const m = new THREE.Mesh(new THREE.CylinderGeometry(R, R, 2 * H, 120, 1, true), material); m.renderOrder = 3; return m;
  }

  function crearArcos() {
    const N = 6, g = new THREE.Group(), VAR = 5, lista = [], material = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false });
    for (let i = 0; i < N * VAR; i++) { const a0 = i * 2.4, giro = 0.5 + azar() * 1.1, y0 = -1.5 + azar() * 1.6, alto = 0.9 + azar() * 1.1, pts = []; for (let k = 0; k <= 22; k++) { const u = k / 22, a = a0 + giro * u + (azar() - 0.5) * 0.13, r = R + 0.13 + 0.3 * Math.sin(Math.PI * u) + (azar() - 0.5) * 0.08; pts.push(new THREE.Vector3(Math.cos(a) * r, y0 + alto * u + (azar() - 0.5) * 0.1, Math.sin(a) * r)); } const m = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts, false, "catmullrom", 0.1), 66, 0.011, 6), material); m.visible = false; g.add(m); lista.push(m); }
    return { grupo: g, material, mover: (t, k) => lista.forEach((m, i) => { const n = Math.floor(t * 9 + i * 0.37); m.visible = k > 0.03 && (Math.abs(Math.sin(n * 78.233 + i * 12.9) * 43758.5) % 1) > 0.9; }) };
  }

  const casquillos = crearCasquillos(), liquido = crearLiquido(), rayo = crearRayo(), arcos = crearArcos(), bateria = new THREE.Group(), grupo = new THREE.Group(), TONOS = [[0, new THREE.Color(1.35, 0.1, 0.05)], [0.35, new THREE.Color(1.3, 0.48, 0.04)], [0.65, new THREE.Color(0.6, 1.0, 0.08)], [1, new THREE.Color(0.06, 1.05, 0.42)]];
  bateria.add(casquillos.grupo, rayo.grupo, liquido.malla, crearCristal(), arcos.grupo);
  bateria.position.y = -0.1;
  const halo = M.halo({ color: 0x1f9a50, radio: 4.8, intensidad: 0.42 });
  grupo.add(halo, bateria);
  escena.add(grupo);

  return {
    actualizar(t) {
      const c = carga(t + 6), i = c < 0.35 ? 0 : c < 0.65 ? 1 : 2, [a, ca] = TONOS[i], [b, cb] = TONOS[i + 1], llena = Math.max(0, (c - 0.97) / 0.03);
      nivel.value = c; tinte.value.copy(ca).lerp(cb, Math.min(1, Math.max(0, (c - a) / (b - a))));
      const k = 0.85 + 0.25 * Math.sin(t * 3) + 0.5 * llena; casquillos.luz.color.copy(tinte.value).multiplyScalar(1.25 * k); rayo.material.color.copy(tinte.value).multiplyScalar(0.7).addScalar(0.75).multiplyScalar(k * 1.15); arcos.material.color.copy(tinte.value).multiplyScalar(0.9).addScalar(0.3);
      halo.material.uniforms.uColor.value.copy(tinte.value).multiplyScalar(0.35); halo.material.uniforms.uT.value = t; liquido.material.uniforms.uT.value = t;
      arcos.mover(t, 1 - llena);
      bateria.rotation.set(0.05, 0.38 * Math.sin(t * 0.35), 0.1 + 0.03 * Math.sin(t * 0.6)); rayo.grupo.rotation.y = 0.3 * Math.sin(t * 0.5);
    },
  };
}
