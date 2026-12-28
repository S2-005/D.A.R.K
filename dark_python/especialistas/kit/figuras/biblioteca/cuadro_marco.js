// BASE: cuadro vivo: marco dorado tallado con esquinas de roseta y lámpara de latón, y dentro un óleo de noche estrellada
// pintado a pinceladas gruesas que siguen remolinos y se mueven despacio.
// Capas (cada una es una función):
//   crearMoldura  -> perfil tallado que recorre los cuatro lados a inglete.
//   crearRosetas  -> adornos de las esquinas y del centro de cada lado.
//   crearLienzo   -> el óleo: escena, dirección de las pinceladas y relieve de la pintura.
//   crearLampara  -> brazo, pantalla y luz sobre el cuadro.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const A = 2.05, B = 1.45, ORO = M.metal({ color: 0xcf9a3c, rugosidad: 0.24, patina: 0.3 }), ORO2 = M.metal({ color: 0xf0c060, rugosidad: 0.12, patina: 0 }), V3 = THREE.Vector3;

  function crearMoldura() {
    const g = new THREE.Group(), PERFIL = [[-0.06, 0.02], [-0.05, 0.1], [0, 0.13], [0.05, 0.1], [0.07, 0.05], [0.14, 0.06], [0.22, 0.12], [0.3, 0.22], [0.38, 0.3], [0.46, 0.33], [0.54, 0.3], [0.58, 0.22], [0.61, 0.2], [0.65, 0.24], [0.7, 0.2], [0.72, 0.08], [0.72, -0.12]].map(([d, z]) => new V3(d, z, 0)), fino = new THREE.CatmullRomCurve3(PERFIL, false, "centripetal").getPoints(64);
    for (let k = 0; k < 4; k++) { const h = k % 2 ? B : A, f = k % 2 ? A : B, N = 240, pos = [], ind = []; for (let i = 0; i <= N; i++) for (const q of fino) { const d = q.x, l = (i / N * 2 - 1) * (h + d), s = (i / N * 2 - 1) * h, banda = Math.exp(-((d - 0.3) ** 2) / 0.012), ola = Math.exp(-((d - 0.5) ** 2) / 0.003), u = s * 5.2, hoja = Math.abs(Math.sin(u + (d - 0.3) * 6 * Math.sign(Math.cos(u)))) ** 0.7 * (0.75 + 0.25 * Math.cos((d - 0.3) * 60)); pos.push(l, -f - d, q.y + 0.07 * banda * hoja + 0.035 * ola * (0.5 + 0.5 * Math.cos(s * 32))); } const M1 = fino.length; for (let i = 0; i < N; i++) for (let j = 0; j < M1 - 1; j++) { const a = i * M1 + j, b = a + M1; ind.push(a, a + 1, b, a + 1, b + 1, b); } const e = new THREE.BufferGeometry(); e.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); e.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2)); e.setIndex(ind); e.computeVertexNormals(); const m = new THREE.Mesh(e, ORO); m.rotation.z = k * Math.PI / 2; g.add(m); }
    const f = new THREE.Mesh(new THREE.BoxGeometry(2 * A + 1.4, 2 * B + 1.4, 0.06), M.madera({ color: 0x5a3a20, oscuro: 0x2a180c, eje: [1, 0, 0], barniz: 0.05 })); f.position.z = -0.12; g.add(f); return g;
  }

  function crearRosetas() {
    const g = new THREE.Group(), petalo = new THREE.SphereGeometry(1, 20, 14).scale(0.12, 0.2, 0.07).translate(0, 0.17, 0), flor = (x, y, k) => { const e = new THREE.Group(); for (let c = 0; c < 2; c++) for (let i = 0; i < 8; i++) { const p = new THREE.Mesh(petalo, c ? ORO2 : ORO); p.rotation.z = (i + c / 2) / 8 * 6.283; p.scale.setScalar(c ? 0.62 : 1); p.position.z = c * 0.06; p.rotation.order = "ZXY"; p.rotation.x = 0.25; e.add(p); } const b = new THREE.Mesh(new THREE.SphereGeometry(0.075, 24, 16), ORO2); b.position.z = 0.1; e.add(b); e.position.set(x, y, 0.36); e.scale.setScalar(k); g.add(e); };
    for (const x of [1, -1]) for (const y of [1, -1]) flor(x * (A + 0.4), y * (B + 0.4), 1.15); for (const s of [1, -1]) { flor(s * (A + 0.4), 0, 0.72); flor(0, s * (B + 0.4), 0.72); } return g;
  }

  function crearLienzo() {
    const material = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 } }, vertexShader: `varying vec2 vP; varying vec3 vV; void main() { vP = position.xy / ${B.toFixed(2)}; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL} uniform float uT; varying vec2 vP; varying vec3 vV;
        const int NE = 7; vec4 astro(int i) { if (i == 0) return vec4(1.02, 0.66, 0.17, 1.0); if (i == 1) return vec4(-1.12, 0.72, 0.085, 0.0); if (i == 2) return vec4(-0.62, 0.8, 0.065, 0.0); if (i == 3) return vec4(-0.9, 0.24, 0.07, 0.0); if (i == 4) return vec4(0.42, 0.8, 0.07, 0.0); if (i == 5) return vec4(0.72, 0.18, 0.06, 0.0); return vec4(-0.3, 0.05, 0.055, 0.0); }
        float colinas(float x) { return -0.42 + 0.1 * sin(x * 2.1 + 0.6) + 0.05 * sin(x * 5.3); } float cipres(vec2 p) { float y = p.y + 1.0, w = 0.19 * (1.0 - y / 1.62) * (0.75 + 0.25 * sin(y * 9.0 + p.x * 6.0)) + 0.03 * sin(y * 17.0) * (1.0 - y / 1.62); return abs(p.x + 1.0 - 0.05 * sin(y * 3.0)) - w; }
        vec2 giro(vec2 p, vec2 c, float r, float s) { vec2 d = p - c; return s * vec2(-d.y, d.x) / r * exp(-dot(d, d) / (r * r)); }
        vec2 flujo(vec2 p) { if (cipres(p) < 0.0) return vec2(0.25 * sin(p.y * 9.0), 1.0); float h = colinas(p.x); if (p.y < h) { return vec2(1.0, 0.21 * cos(p.x * 2.1 + 0.6) + 0.27 * cos(p.x * 5.3)); } vec2 f = vec2(0.55, 0.12 * sin(p.x * 3.0)) + giro(p, vec2(-0.18, 0.42), 0.34, 4.2) + giro(p, vec2(0.38, 0.3), 0.24, -3.4); for (int i = 0; i < NE; i++) { vec4 a = astro(i); f += giro(p, a.xy, a.z * 1.9, 4.0); } return f; }
        vec3 escena(vec2 p, float z) {
          if (cipres(p) < 0.0) return mix(vec3(0.012, 0.03, 0.02), vec3(0.08, 0.13, 0.04), z * z); float h = colinas(p.x);
          if (p.y < h) { vec3 c = mix(vec3(0.02, 0.06, 0.17), vec3(0.05, 0.17, 0.27), z); c = mix(c, vec3(0.04, 0.12, 0.09), smoothstep(-0.55, -0.9, p.y)); vec2 q = vec2(p.x * 6.5, (p.y + 0.86) * 9.0); float id = floor(q.x), al = 0.75 + 0.7 * fract(sin(id * 12.9) * 43.7), cx = abs(fract(q.x) - 0.5); if (p.x > -0.62 && q.y > 0.0 && q.y < al + 0.55 - cx * 1.4 && cx < 0.4) { c = q.y > al ? vec3(0.17, 0.06, 0.05) : vec3(0.07, 0.1, 0.17); if (cx < 0.16 && abs(q.y - al * 0.5) < 0.2) c = vec3(1.3, 0.72, 0.12); } float ig = abs(p.x - 0.23); if (p.y > -0.86 && ig < 0.045 && p.y < -0.5) c = vec3(0.09, 0.12, 0.2); if (p.y >= -0.5 && p.y < -0.22 && ig < 0.045 * (1.0 - (p.y + 0.5) / 0.28)) c = vec3(0.05, 0.07, 0.15); return c; }
          float ag = -0.22; if (abs(p.x - 0.23) < 0.045 * (1.0 - (p.y + 0.5) / 0.28) && p.y < ag) return vec3(0.05, 0.07, 0.15);
          float n = snoise(vec3(p * 2.0, uT * 0.05)); vec3 c = mix(vec3(0.02, 0.07, 0.32), vec3(0.06, 0.28, 0.58), 0.5 + 0.5 * n); c = mix(c, vec3(0.32, 0.55, 0.62), step(0.72, z) * 0.7); c = mix(c, vec3(0.45, 0.55, 0.4), smoothstep(0.3, 0.0, p.y - h) * 0.6);
          vec2 d1 = p - vec2(-0.18, 0.42), d2 = p - vec2(0.38, 0.3); float r1 = length(d1), r2 = length(d2), e1 = sin(r1 * 34.0 - atan(d1.y, d1.x) - uT * 0.9), e2 = sin(r2 * 40.0 + atan(d2.y, d2.x) - uT * 0.9); c = mix(c, mix(vec3(0.03, 0.12, 0.42), vec3(0.62, 0.75, 0.72), 0.5 + 0.5 * e1), smoothstep(0.42, 0.2, r1) * 0.8); c = mix(c, mix(vec3(0.03, 0.12, 0.42), vec3(0.62, 0.72, 0.6), 0.5 + 0.5 * e2), smoothstep(0.3, 0.14, r2) * 0.8);
          for (int i = 0; i < NE; i++) { vec4 a = astro(i); float r = length(p - a.xy) / a.z, o = 0.5 + 0.5 * sin(r * 7.0 - uT * 1.2 + float(i)); vec3 lu = mix(vec3(0.85, 0.45, 0.05), vec3(1.15, 0.95, 0.4), o); c = mix(c, lu, smoothstep(2.3, 0.6, r) * (0.55 + 0.35 * o)); if (r < 0.8) c = vec3(1.5, 1.25, 0.6); if (a.w > 0.5 && r < 1.0) c = length(p - a.xy - vec2(0.075, 0.03)) < a.z * 0.72 ? vec3(0.95, 0.6, 0.1) : vec3(1.6, 1.25, 0.5); }
          return c * (0.86 + 0.28 * z); }
        void main() {
          vec3 col = escena(vP, 0.4) * 0.7; float rel = 0.0;
          for (int k = 0; k < 3; k++) { float E = k == 0 ? 11.0 : k == 1 ? 17.0 : 26.0; vec2 q = vP * E + float(k) * 7.3, b = floor(q); for (int y = -1; y < 2; y++) for (int x = -1; x < 2; x++) { vec2 g = b + vec2(float(x), float(y)); vec3 r = fract(sin(vec3(dot(g, vec2(127.1, 311.7)), dot(g, vec2(269.5, 183.3)), dot(g, vec2(419.2, 371.9))) + float(k)) * 43758.5); vec2 c = (g + 0.5 + (r.xy - 0.5) * 0.8 - float(k) * 7.3) / E, f = normalize(flujo(c) + 1e-3), d = (vP - c) * E; vec2 w = vec2(dot(d, f), dot(d, vec2(-f.y, f.x))); w.y += 0.12 * w.x * w.x * (r.z - 0.5); float m = 1.0 - smoothstep(0.75, 1.0, length(w / vec2(1.25, 0.36))); m *= 0.75 + 0.25 * sin(w.y * 42.0 + r.x * 20.0); if (m > 0.05) { col = mix(col, escena(c, r.z), min(1.0, m * 1.5)); rel = mix(rel, w.y * (f.x) * 1.6 + 0.35 * sin(w.y * 42.0 + r.x * 20.0) + 0.35 * smoothstep(0.4, 1.2, w.x), m); } } }
          float luz = 0.62 + 0.5 * exp(-pow(length((vP - vec2(0.0, 1.05)) * vec2(0.55, 0.8)), 2.0)); col *= luz * (1.0 + 0.32 * rel); col += vec3(0.16, 0.14, 0.1) * pow(clamp(0.5 + 0.55 * rel, 0.0, 1.0), 6.0) * luz; col *= smoothstep(0.0, 0.05, min(${(A / B).toFixed(4)} - abs(vP.x), 1.0 - abs(vP.y)) + 0.02); gl_FragColor = vec4(col, 1.0);
        }` });
    const m = new THREE.Mesh(new THREE.PlaneGeometry(2 * A, 2 * B), material); m.position.z = 0.03; return { malla: m, material };
  }

  function crearLampara() {
    const g = new THREE.Group(), Y = B + 0.72, c = new THREE.CatmullRomCurve3([[0, Y - 0.1, -0.08], [0, Y + 0.35, 0.0], [0, Y + 0.62, 0.4], [0, Y + 0.5, 0.82]].map((p) => new V3(...p))); g.add(new THREE.Mesh(new THREE.TubeGeometry(c, 50, 0.04, 14), ORO2)); const t = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.13, 1.7, 40, 1, true, Math.PI * 0.5, Math.PI * 1.2).rotateZ(Math.PI / 2), ORO2); t.material.side = THREE.DoubleSide; t.position.set(0, Y + 0.45, 0.85); const b = new THREE.Mesh(new THREE.CapsuleGeometry(0.05, 1.45, 8, 16).rotateZ(Math.PI / 2), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.9, 1.35, 0.7) })); b.position.set(0, Y + 0.42, 0.85); g.add(t, b); for (const s of [1, -1]) { const e = new THREE.Mesh(new THREE.SphereGeometry(0.135, 28, 18).scale(0.45, 1, 1), ORO2); e.position.set(s * 0.85, Y + 0.45, 0.85); g.add(e); } return g;
  }

  const cuadro = new THREE.Group(), lienzo = crearLienzo(), grupo = new THREE.Group();
  cuadro.add(crearMoldura(), crearRosetas(), lienzo.malla, crearLampara()); cuadro.position.y = -0.3;
  const halo = M.halo({ color: 0x2f4f9c, radio: 4.7, intensidad: 0.38 });
  grupo.add(halo, cuadro);
  escena.add(grupo);

  return {
    actualizar(t) {
      lienzo.material.uniforms.uT.value = t; halo.material.uniforms.uT.value = t;
      cuadro.rotation.set(-0.08, 0.36 * Math.sin(t * 0.33 - 0.8), 0.01 * Math.sin(t * 0.7));
    },
  };
}
