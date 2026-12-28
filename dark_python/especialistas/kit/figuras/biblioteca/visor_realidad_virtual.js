// BASE: visor de realidad virtual: carcasa blanca de cantos suaves, cristal negro que deja ver el mundo que hay dentro (sol,
// montañas y suelo de neón con profundidad), correas, almohadilla y dos mandos que flotan a los lados.
// Capas (cada una es una función):
//   bulto         -> caja redondeada (superelipsoide) con normales exactas.
//   cinta         -> banda plana a lo largo de una curva.
//   crearCarcasa  -> cuerpo, almohadilla, cámaras y botones.
//   crearCristal  -> frontal: mundo de neón por dentro y reflejos por fuera.
//   crearCorreas  -> banda de la cabeza, banda superior y ajuste trasero.
//   crearMando    -> empuñadura con aro de luz, palanca y botones.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const BLANCO = M.solido({ color: 0xd9dce2, rugosidad: 0.22 }), GRIS = M.solido({ color: 0x2b2f38, rugosidad: 0.7, grano: 0.5, escala: 45 }), NEGRO = M.solido({ color: 0x101217, rugosidad: 0.25 }), METAL = M.metal({ color: 0x9aa3ae, rugosidad: 0.16 }), V3 = THREE.Vector3;

  function bulto(a, b, c, n, material) {
    const g = new THREE.SphereGeometry(1, 128, 88), p = g.attributes.position, q = g.attributes.normal, s = (v) => Math.sign(v) * Math.abs(v) ** (n - 1);
    for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), k = (Math.abs(x) ** n + Math.abs(y) ** n + Math.abs(z) ** n) ** (-1 / n), nx = s(x * k) / a, ny = s(y * k) / b, nz = s(z * k) / c, l = Math.hypot(nx, ny, nz); p.setXYZ(i, x * k * a, y * k * b, z * k * c); q.setXYZ(i, nx / l, ny / l, nz / l); }
    return new THREE.Mesh(g, material);
  }

  function cinta(puntos, ancho, grosor, lado, material) {
    const pos = [], nor = [], cara = (a, b, c, d, n) => { const e = b.clone().sub(a).cross(c.clone().sub(a)); for (const v of e.dot(n) > 0 ? [a, b, c, a, c, d] : [a, c, b, a, d, c]) { pos.push(v.x, v.y, v.z); nor.push(n.x, n.y, n.z); } }, N = puntos.length;
    const sec = puntos.map((p, i) => { const n = puntos[Math.min(N - 1, i + 1)].clone().sub(puntos[Math.max(0, i - 1)]).cross(lado).normalize(), q = (u, v) => p.clone().addScaledVector(lado, u * ancho / 2).addScaledVector(n, v * grosor / 2); return { n, e: [q(1, 1), q(-1, 1), q(-1, -1), q(1, -1)] }; });
    for (let i = 0; i < N - 1; i++) { const A = sec[i], B = sec[i + 1], ns = [A.n, lado.clone().negate(), A.n.clone().negate(), lado]; for (let k = 0; k < 4; k++) cara(A.e[k], A.e[(k + 1) % 4], B.e[(k + 1) % 4], B.e[k], ns[k]); }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2)); return new THREE.Mesh(g, material);
  }

  function crearCarcasa() {
    const g = new THREE.Group(), almohada = bulto(1.55, 0.86, 0.42, 3.6, GRIS); almohada.position.z = -0.72; g.add(bulto(1.82, 1.0, 0.78, 4.2, BLANCO), almohada);
    for (const s of [1, -1]) {
      const e = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.34, 0.2, 48).rotateZ(Math.PI / 2), BLANCO); e.position.set(s * 1.84, 0.02, -0.2); g.add(e); const a = new THREE.Mesh(new THREE.TorusGeometry(0.22, 0.025, 12, 48).rotateY(Math.PI / 2), METAL); a.position.set(s * 1.95, 0.02, -0.2); g.add(a);
      const b = new THREE.Mesh(new THREE.CapsuleGeometry(0.05, 0.34, 6, 16).rotateZ(Math.PI / 2), METAL); b.position.set(s * 0.8, 1.0, 0.05); g.add(b);
    }
    return g;
  }

  function crearCristal() {
    const material = new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec3 vCam; void main() { vP = position; vCam = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec3 vCam;
        void main() {
          vec2 e = vP.xy / vec2(1.6, 0.8); float marco = pow(pow(abs(e.x), 5.0) + pow(abs(e.y), 5.0), 0.2); if (vP.z < 0.1) discard; vec3 n = normalize(vN), v = normalize(vV), w0 = normalize(vP - vCam), d = vec3(vP.x * 0.4 + w0.x * 0.55, vP.y * 0.4 + (w0.y + 0.16) * 0.3 + 0.05, -1.0); vec3 c;
          float h = d.y, mt = 0.05 + 0.085 * abs(snoise(vec3(d.x * 5.0, 1.0, 0.0))) * smoothstep(0.02, 0.4, abs(d.x)) + 0.03 * abs(snoise(vec3(d.x * 14.0, 4.0, 0.0)));
          if (h > 0.0) { c = mix(vec3(1.0, 0.16, 0.45), vec3(0.05, 0.02, 0.22), smoothstep(0.0, 0.42, h)); vec2 s = vec2(d.x, h - 0.17); float r = length(s), disco = smoothstep(0.172, 0.166, r) * step(0.0, max(sin(s.y * 95.0) + 0.55 + s.y * 7.0, step(0.05, s.y))); c = mix(c, mix(vec3(1.7, 0.3, 0.5), vec3(1.9, 1.15, 0.2), smoothstep(-0.12, 0.14, s.y)), disco); c += vec3(0.9, 0.2, 0.4) * exp(-max(r - 0.17, 0.0) * 11.0) * 0.5; c += step(0.985, fract(sin(dot(floor(d.xy * 130.0), vec2(12.9, 78.2))) * 43758.5)) * smoothstep(0.2, 0.45, h) * 0.9; if (h < mt) c = mix(vec3(0.05, 0.02, 0.14), vec3(0.1, 0.5, 0.9), smoothstep(mt - 0.012, mt, h)); }
          else { vec2 p = vec2(d.x, 1.0) / -h * 0.5; p.y += uT * 1.4; vec2 w = fwidth(p) * 1.3 + 0.03, l = smoothstep(w, vec2(0.0), abs(fract(p) - 0.5)); float lejos = exp(h * 5.0); c = vec3(0.03, 0.01, 0.1) + vec3(0.1, 1.1, 1.7) * max(l.x, l.y) * (0.35 + 0.65 * (1.0 - lejos)) + vec3(1.0, 0.15, 0.5) * exp(h * 26.0) * 0.9; }
          c *= smoothstep(1.0, 0.86, marco) * 0.95; float f = 0.05 + 0.75 * pow(1.0 - max(dot(n, v), 0.0), 4.0); c += estudio(reflect(-v, n), 0.05) * f + vec3(0.1, 0.8, 1.2) * smoothstep(0.022, 0.0, abs(marco - 1.0)) * 0.7;
          gl_FragColor = vec4(c, 1.0);
        }` });
    return { malla: bulto(1.72, 0.9, 0.9, 4.2, material), material };
  }

  function crearCorreas() {
    const g = new THREE.Group(), banda = [], alta = []; for (let i = 0; i <= 80; i++) { const a = Math.PI * i / 80, c = Math.cos(a), s = Math.sin(a); banda.push(new V3(Math.sign(c) * Math.abs(c) ** 0.75 * 1.88, 0.02 + 0.1 * s, -0.2 - 2.75 * s ** 0.85)); alta.push(new V3(0, 0.05 + 1.65 * s ** 0.8, -1.45 + 1.5 * c)); }
    alta[0].y = 0.9; g.add(cinta(banda, 0.42, 0.09, new V3(0, 1, 0), GRIS), cinta(alta, 0.42, 0.08, new V3(1, 0, 0), GRIS)); const t = bulto(0.62, 0.36, 0.2, 3.5, BLANCO); t.position.set(0, 0.12, -2.98); g.add(t); return g;
  }

  function crearMando(s) {
    const g = new THREE.Group(), luz = new THREE.MeshBasicMaterial({ color: 0x33ccff }), cuerpo = bulto(0.21, 0.62, 0.25, 2.8, BLANCO), cabeza = bulto(0.34, 0.16, 0.36, 2.8, NEGRO), aro = new THREE.Mesh(new THREE.TorusGeometry(0.58, 0.06, 18, 90), NEGRO), filo = new THREE.Mesh(new THREE.TorusGeometry(0.6, 0.022, 10, 90), luz);
    cuerpo.position.y = -0.55; cuerpo.rotation.x = 0.25; cabeza.position.set(0, 0.02, 0.05); aro.position.set(s * 0.05, 0.14, 0.1); aro.rotation.x = filo.rotation.x = 1.15; filo.position.copy(aro.position).add(new V3(0, 0.055, 0.02)); g.add(cuerpo, cabeza, aro, filo);
    const p = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.06, 0.12, 24), METAL), q = new THREE.Mesh(new THREE.SphereGeometry(0.1, 28, 16), GRIS); q.scale.y = 0.45; p.position.set(-s * 0.1, 0.2, 0.02); q.position.set(-s * 0.1, 0.27, 0.02); g.add(p, q); for (const z of [-0.06, 0.14]) { const b = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, 0.06, 24), z > 0 ? luz : BLANCO); b.position.set(s * 0.13, 0.19, z); g.add(b); }
    g.position.set(s * 2.45, -0.75, 0.75); return { grupo: g, luz };
  }

  const visor = new THREE.Group(), cristal = crearCristal(), mandos = [1, -1].map((s) => [s, crearMando(s)]), grupo = new THREE.Group();
  visor.add(crearCarcasa(), cristal.malla, crearCorreas()); visor.position.set(0, 0.35, 0.6);
  const halo = M.halo({ color: 0x7a2fb0, radio: 4.6, intensidad: 0.42 });
  grupo.add(halo, visor, ...mandos.map(([, m]) => m.grupo)); grupo.scale.setScalar(1.04);
  escena.add(grupo);

  return {
    actualizar(t) {
      cristal.material.uniforms.uT.value = t; halo.material.uniforms.uT.value = t;
      visor.rotation.set(0.12 + 0.05 * Math.sin(t * 0.5), -0.42 + 0.3 * Math.sin(t * 0.32), 0.03 * Math.sin(t * 0.7)); visor.position.y = 0.35 + 0.06 * Math.sin(t * 0.8);
      for (const [s, m] of mandos) { m.grupo.rotation.set(0.2 + 0.1 * Math.sin(t * 0.9 + s), -s * 0.35 + 0.15 * Math.sin(t * 0.6 + s * 2), -s * 0.22); m.grupo.position.y = -0.75 + 0.12 * Math.sin(t * 0.9 + s * 1.4); const k = 0.8 + 0.4 * Math.sin(t * 2.4 + s); m.luz.color.setRGB(0.1 * k, 0.9 * k, 1.6 * k); }
    },
  };
}
