// BASE: espejo barroco encantado: marco dorado con hojas, volutas, perlas y un rubí; el cristal refleja de verdad una sala
// (ventana con luna, velas, suelo ajedrezado) que cambia al moverse, y cada poco lo recorre una onda.
// Capas (cada una es una función):
//   elipse        -> punto del contorno a cada ángulo.
//   crearHoja     -> hoja de acanto curvada con nervios.
//   crearVoluta   -> espiral de grosor decreciente.
//   crearMarco    -> molduras, perlas, hojas y remates.
//   crearRubi     -> piedra tallada con brillo interior.
//   crearCristal  -> reflejo calculado rayo a rayo dentro de la sala.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const ORO = M.metal({ color: 0xd8a03c, rugosidad: 0.2, patina: 0.25 }), ORO2 = M.metal({ color: 0xf0c060, rugosidad: 0.1, patina: 0 }), A = 1.42, B = 2.02, V3 = THREE.Vector3, o = new THREE.Object3D();

  function elipse(a, d = 0) { const nx = Math.cos(a) / A, ny = Math.sin(a) / B, l = Math.hypot(nx, ny); return { p: new V3(Math.cos(a) * A + nx / l * d, Math.sin(a) * B + ny / l * d, 0), giro: Math.atan2(ny, nx) }; }

  function crearHoja() {
    const NU = 22, NV = 14, pos = [], ind = []; for (let i = 0; i <= NU; i++) for (let j = 0; j <= NV; j++) { const u = i / NU, v = j / NV * 2 - 1, w = 0.42 * Math.sin(Math.PI * Math.min(1, u * 0.93 + 0.07)) ** 0.8 * (1 - 0.35 * u) * (1 + 0.13 * Math.sin(u * 30)); pos.push(u - 0.12 * u * u, v * w, 0.26 * Math.sin(u * 2.6) - 0.3 * u ** 4 - 0.16 * v * v + 0.035 * Math.cos(v * 13 + u * 3) + 0.05 * Math.exp(-v * v * 60)); }
    for (let i = 0; i < NU; i++) for (let j = 0; j < NV; j++) { const a = i * (NV + 1) + j, b = a + NV + 1; ind.push(a, b, a + 1, a + 1, b, b + 1); } const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2)); g.setIndex(ind); g.computeVertexNormals(); return g;
  }

  function crearVoluta(s, vueltas = 1.7) {
    const c = new THREE.CatmullRomCurve3(Array.from({ length: 60 }, (_, i) => { const u = i / 59, a = u * vueltas * 6.283, r = 0.42 * (1 - u) ** 1.1 + 0.05; return new V3(s * (Math.cos(a) * r - 0.42), Math.sin(a) * r, 0.05 * u); })), g = new THREE.TubeGeometry(c, 130, 0.075, 12), p = g.attributes.position; for (let i = 0; i <= 130; i++) { const e = c.getPointAt(i / 130), k = 1 - 0.45 * i / 130; for (let j = 0; j <= 12; j++) { const n = i * 13 + j; p.setXYZ(n, e.x + (p.getX(n) - e.x) * k, e.y + (p.getY(n) - e.y) * k, e.z + (p.getZ(n) - e.z) * k * 1.4); } } g.computeVertexNormals();
    const m = new THREE.Group(), f = c.getPointAt(1), b = new THREE.Mesh(new THREE.SphereGeometry(0.075, 24, 16), ORO2); b.position.copy(f); m.add(new THREE.Mesh(g, ORO), b); return m;
  }

  function crearMarco() {
    const g = new THREE.Group(), aro = (d, r, m, z) => { const c = new THREE.CatmullRomCurve3(Array.from({ length: 96 }, (_, i) => elipse(i / 96 * 6.28319, d).p), true), t = new THREE.Mesh(new THREE.TubeGeometry(c, 240, r, 20, true), m); t.position.z = z; g.add(t); }, hoja = crearHoja();
    aro(0.2, 0.17, ORO, 0); aro(0.04, 0.05, ORO2, 0.1); aro(0.4, 0.06, ORO2, 0.03);
    const N = 92, perlas = new THREE.InstancedMesh(new THREE.SphereGeometry(0.036, 16, 12), ORO2, N); for (let i = 0; i < N; i++) { o.position.copy(elipse(i / N * 6.28319, 0.2).p); o.position.z = 0.165; o.updateMatrix(); perlas.setMatrixAt(i, o.matrix); } g.add(perlas);
    const H = 34, hojas = new THREE.InstancedMesh(hoja, ORO, H); for (let i = 0; i < H; i++) { const e = elipse((i + 0.5) / H * 6.28319, 0.32); o.position.copy(e.p); o.position.z = i % 2 ? -0.02 : 0.03; o.rotation.set(0, 0, e.giro + (i % 2 ? 0.3 : -0.3)); o.scale.setScalar(i % 2 ? 0.42 : 0.5); o.updateMatrix(); hojas.setMatrixAt(i, o.matrix); } o.rotation.set(0, 0, 0); o.scale.setScalar(1); g.add(hojas);
    for (const s of [1, -1]) { for (const [x, y, giro, k] of [[0.12, 2.5, 0.5, 1.0], [0.1, -2.42, -2.4, 0.85], [1.72, 0.42, -0.5, 0.62], [1.72, -0.42, -2.1, 0.62], [1.05, 1.85, -0.3, 0.7], [1.05, -1.85, -2.2, 0.7]]) { const e = new THREE.Group(); e.add(crearVoluta(-1)); e.rotation.z = giro; e.scale.setScalar(k); const f = new THREE.Group(); f.add(e); f.position.set(s * x, y, 0.1); f.scale.x = s; g.add(f); } }
    for (let i = 0; i < 7; i++) { const a = (i - 3) * 0.36, h = new THREE.Mesh(hoja, i % 2 ? ORO2 : ORO); h.position.set(Math.sin(a) * 0.18, 2.62, 0.1 - Math.abs(i - 3) * 0.02); h.rotation.z = Math.PI / 2 - a; h.scale.set(0.85 - Math.abs(i - 3) * 0.1, 0.5, 0.7); g.add(h); }
    for (let i = 0; i < 5; i++) { const a = (i - 2) * 0.4, h = new THREE.Mesh(hoja, i % 2 ? ORO2 : ORO); h.position.set(Math.sin(a) * 0.15, -2.46, 0.1); h.rotation.z = -Math.PI / 2 + a; h.scale.set(0.6 - Math.abs(i - 2) * 0.08, 0.4, 0.6); g.add(h); }
    const fondo = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 0.08, 96).rotateX(Math.PI / 2), M.solido({ color: 0x2a1a10, rugosidad: 0.6 })); fondo.scale.set(A + 0.2, B + 0.2, 1); fondo.position.z = -0.12; g.add(fondo); return g;
  }

  function crearRubi() {
    const m = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 } }, vertexShader: `varying vec3 vN; varying vec3 vV; varying vec3 vP; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.estudioGLSL} uniform float uT; varying vec3 vN; varying vec3 vV; varying vec3 vP; void main() { vec3 n = normalize(cross(dFdx(vP), dFdy(vP))), v = normalize(vV), m = normalize(vN); float f = pow(1.0 - max(dot(m, v), 0.0), 3.0); vec3 c = vec3(0.75, 0.01, 0.06) * (0.35 + 1.4 * pow(max(dot(estudio(refract(-v, m, 0.6) + n * 0.4, 0.05), vec3(0.4)), 0.0), 1.2)) + estudio(reflect(-v, m), 0.02) * (0.12 + 0.6 * f); gl_FragColor = vec4(c + vec3(0.9, 0.05, 0.12) * (0.25 + 0.2 * sin(uT * 1.8)), 1.0); }` });
    const g = new THREE.Group(), r = new THREE.Mesh(new THREE.IcosahedronGeometry(0.25, 1), m), a = new THREE.Mesh(new THREE.TorusGeometry(0.25, 0.05, 14, 48), ORO2); r.scale.set(0.95, 0.95, 0.6); r.position.z = 0.06; g.add(r, a); g.position.set(0, 2.52, 0.3); return { grupo: g, material: m };
  }

  function crearCristal() {
    const m = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 } }, vertexShader: `varying vec3 vP; varying vec3 vCam; void main() { vP = position * vec3(${A}, ${B}, 1.0); vCam = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz * vec3(${A}, ${B}, 1.0); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec3 vP; varying vec3 vCam;
        vec3 vela(vec3 p, vec3 d, vec3 c, float f) { vec3 w = c - p; float s = max(dot(w, d), 0.0); vec3 q = p + d * s - c; float r = length(q), tiembla = 1.0 + 0.12 * sin(uT * 9.0 + f) * sin(uT * 13.7 + f * 2.0); return vec3(1.6, 0.75, 0.25) * (exp(-r * r * 9.0) * 0.4 + 0.1 * exp(-r * 1.6)) * tiembla + vec3(2.2, 1.6, 0.8) * exp(-(q.x * q.x * 420.0 + pow(q.y + 0.03, 2.0) * 90.0)) + vec3(0.75, 0.68, 0.55) * smoothstep(0.062, 0.05, abs(q.x)) * step(q.y, -0.14) * step(-0.75, q.y) * (0.35 + 0.8 * exp((q.y + 0.14) * 4.0)); }
        void main() {
          vec2 e = vP.xy; float r = length(e - vec2(0.15, 0.2)), ph = mod(uT, 7.0) * 1.1, w = exp(-pow(r - ph, 2.0) * 14.0) * exp(-ph * 0.35); vec2 on = normalize(e - vec2(0.15, 0.2) + 1e-4) * cos((r - ph) * 16.0) * w * 0.09;
          vec3 d = normalize(vP - vCam), n = normalize(vec3(on, 1.0)); d = reflect(d, n); vec3 p = vec3(vP.xy, 0.0); const float X = 3.3, Y0 = -2.7, Y1 = 3.6, Zf = 7.0;
          float tx = ((d.x > 0.0 ? X : -X) - p.x) / d.x, ty = ((d.y > 0.0 ? Y1 : Y0) - p.y) / d.y, tz = (Zf - p.z) / d.z, t = min(tx, min(ty, tz)); vec3 h = p + d * t, c; float ambar = 0.0;
          vec2 vc = h.xy - vec2(0.0, 0.55); 
          if (t == tz) { float arco = vc.y > 0.7 ? length(vec2(vc.x, vc.y - 0.7)) - 1.15 : max(abs(vc.x) - 1.15, -vc.y - 1.6); if (arco < 0.0) { vec2 s = h.xy + d.xy / d.z * 6.0; vec3 cielo = mix(vec3(0.1, 0.2, 0.42), vec3(0.01, 0.02, 0.09), smoothstep(-1.2, 3.0, h.y)); cielo += step(0.988, fract(sin(dot(floor(s * 12.0), vec2(12.9, 78.2))) * 43758.5)) * 0.8; float l = length(vc - vec2(0.35, 0.85)); cielo += vec3(0.9, 0.95, 1.05) * smoothstep(0.37, 0.35, l) * (0.85 + 0.25 * snoise(vec3(vc * 4.0, 2.0))) + vec3(0.2, 0.32, 0.55) * exp(-max(l - 0.35, 0.0) * 2.6); cielo = mix(cielo, vec3(0.012, 0.025, 0.05), smoothstep(0.03, 0.0, vc.y + 0.75 - 0.35 * snoise(vec3(s.x * 0.8, 0.0, 3.0)))); float barra = min(min(abs(vc.x), abs(abs(vc.x) - 0.6)), min(abs(vc.y - 0.7), abs(vc.y + 0.45))); c = mix(vec3(0.05, 0.035, 0.03), cielo, smoothstep(0.03, 0.045, barra)); } else { vec2 q = abs(fract(h.xy * vec2(0.62, 0.36) + vec2(0.5, 0.2)) - 0.5); float panel = smoothstep(0.02, 0.0, abs(max(q.x, q.y) - 0.42)); c = vec3(0.07, 0.022, 0.035) + vec3(0.2, 0.12, 0.04) * panel * 0.5 + vec3(0.5, 0.33, 0.12) * smoothstep(0.1, 0.06, arco) * 0.45; ambar = 1.0; } }
          else if (t == ty && d.y < 0.0) { vec2 q = floor(h.xz * 0.95), f = fract(h.xz * 0.95); float j = mod(q.x + q.y, 2.0), junta = smoothstep(0.0, 0.03, min(min(f.x, f.y), min(1.0 - f.x, 1.0 - f.y))), ve = smoothstep(0.05, 0.0, abs(snoise(vec3(h.xz * 1.3, j * 7.0)))); c = mix(vec3(0.02, 0.02, 0.028), vec3(0.32, 0.29, 0.27), j) * (1.0 + (j > 0.5 ? -0.35 : 1.6) * ve) * (0.3 + 0.7 * junta); vec2 luzV = vec2(h.x * 0.8, 0.0); c += vec3(0.22, 0.32, 0.5) * smoothstep(1.2, 0.7, abs(h.x)) * smoothstep(2.0, 6.5, h.z) * 0.6 * (0.5 + j); ambar = 0.8; }
          else if (t == ty) c = vec3(0.03, 0.02, 0.025); else { float col = smoothstep(0.32, 0.4, abs(fract(h.z * 0.42) - 0.5)); c = mix(vec3(0.07, 0.022, 0.035), vec3(0.24, 0.18, 0.13), col) * (0.5 + 0.12 * h.z); ambar = 1.0; }
          vec3 L1 = vec3(-2.15, 0.35, 5.2), L2 = vec3(2.15, 0.35, 5.2); c += c * ambar * vec3(2.6, 1.4, 0.6) * (1.6 / (1.0 + dot(h - L1, h - L1)) + 1.6 / (1.0 + dot(h - L2, h - L2))); c += vela(p, d, L1, 0.0) + vela(p, d, L2, 3.0);
          float borde = length(e / vec2(${A}, ${B})), bisel = smoothstep(0.93, 0.945, borde); c = mix(c * vec3(0.92, 0.98, 1.0), c * 0.6 + estudio(normalize(vec3(e * 0.7, 0.6)), 0.05) * 0.35, bisel); c += vec3(0.25, 0.6, 1.2) * w * (0.25 + 0.75 * pow(abs(cos((r - ph) * 16.0)), 4.0)) * 0.6 + vec3(0.04, 0.06, 0.09) * smoothstep(0.25, 0.0, abs(e.x + e.y * 0.55 - 0.5)) * 0.8;
          gl_FragColor = vec4(c, 1.0);
        }` }), c = new THREE.Mesh(new THREE.CircleGeometry(1, 128), m); c.scale.set(A, B, 1); c.position.z = 0.02; return { malla: c, material: m };
  }

  const espejo = new THREE.Group(), cristal = crearCristal(), rubi = crearRubi(), grupo = new THREE.Group();
  espejo.add(crearMarco(), rubi.grupo, cristal.malla); espejo.scale.setScalar(0.98); espejo.position.y = -0.12;
  const halo = M.halo({ color: 0x8a5a1c, radio: 4.7, intensidad: 0.4 });
  grupo.add(halo, espejo);
  escena.add(grupo);

  return {
    actualizar(t) {
      cristal.material.uniforms.uT.value = t; rubi.material.uniforms.uT.value = t; halo.material.uniforms.uT.value = t;
      espejo.rotation.set(-0.06, 0.34 * Math.sin(t * 0.35 - 0.9), 0.015 * Math.sin(t * 0.6));
    },
  };
}
