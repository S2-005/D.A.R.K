// BASE: portal abierto a otro mundo: anillo de metal oscuro con glifos que se encienden en ronda, cuñas de luz, borde de
// energía en remolino y, al otro lado, un paisaje con profundidad propia (cambia al moverte, no es una foto).
// Capas (cada una es una función):
//   torneado     -> sólido de revolución a partir de un perfil suave.
//   crearAnillo  -> aro, corona de glifos y nueve cuñas.
//   crearVentana -> el otro mundo (cielo, planeta, montañas, agua) y el remolino del borde.
//   crearPeana   -> escalones de piedra con ranuras de luz.
//   crearChispas -> motas que giran y caen hacia dentro.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 47;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const R = 2.02, OSCURO = M.metal({ color: 0x3b424e, rugosidad: 0.24 }), LATON = M.metal({ color: 0xb98a3c, rugosidad: 0.18 }), PIEDRA = M.solido({ color: 0x3a3d46, rugosidad: 0.7, grano: 0.7, escala: 9 });
  const relojes = [];

  function torneado(puntos, material) {
    const c = new THREE.SplineCurve(puntos.map(([x, y]) => new THREE.Vector2(x, y))), m = new THREE.Mesh(new THREE.LatheGeometry(c.getPoints(puntos.length * 8), 180), material);
    m.rotation.x = Math.PI / 2; return m;
  }

  function crearAnillo() {
    const g = new THREE.Group();
    g.add(torneado([[R, -0.2], [R + 0.05, -0.27], [R + 0.3, -0.29], [R + 0.56, -0.25], [R + 0.64, -0.12], [R + 0.64, 0.12], [R + 0.56, 0.22], [R + 0.52, 0.17], [R + 0.12, 0.17], [R + 0.08, 0.24], [R, 0.2], [R - 0.02, 0], [R, -0.2]], OSCURO));
    for (const [r, k] of [[R + 0.02, 0.03], [R + 0.6, 0.035]]) { const a = new THREE.Mesh(new THREE.TorusGeometry(r, k, 14, 180), LATON); a.position.z = 0.215; g.add(a); }
    const glifos = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV;
        float azar1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
        float tramo(vec2 p, vec2 a, vec2 b) { vec2 q = p - a, s = b - a; return length(q - s * clamp(dot(q, s) / dot(s, s), 0.0, 1.0)); }
        void main() {
          float r = length(vP.xy), a = (atan(vP.y, vP.x) / 6.2831853 + 0.5) * 36.0, id = floor(a); vec2 p = vec2(fract(a) - 0.5, (r - ${(R + 0.32).toFixed(2)}) / 0.4) * vec2(1.05, 1.0); float d = 9.0;
          for (int i = 0; i < 4; i++) { float k = float(i); vec2 u = floor(vec2(azar1(vec2(id, k)), azar1(vec2(id, k + 5.0))) * 3.0) - 1.0, v = floor(vec2(azar1(vec2(id, k + 9.0)), azar1(vec2(id, k + 13.0))) * 3.0) - 1.0; if (distance(u, v) < 0.5) v = u + vec2(0.0, u.y > 0.0 ? -1.0 : 1.0); d = min(d, tramo(p, u * 0.23, v * 0.23)); }
          float junta = smoothstep(0.47, 0.5, abs(fract(a) - 0.5)), giro = fract(uT * 0.11 - id / 36.0), viva = 0.25 + 1.3 * pow(giro, 5.0) + 0.25 * sin(uT * 2.0 + id * 2.4) * sin(uT * 1.3 + id);
          vec3 n = normalize(vN + 0.03 * snoise(vP * 14.0)), v = normalize(vV), c = vec3(0.055, 0.062, 0.078) * (0.8 + 1.4 * max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0)) + estudio(reflect(-v, n), 0.4) * 0.12; c *= 1.0 - 0.75 * junta;
          c += vec3(0.12, 0.8, 1.35) * (smoothstep(0.045, 0.02, d) * 1.5 + exp(-d * 16.0) * 0.35) * max(viva, 0.12);
          gl_FragColor = vec4(c, 1.0);
        }`,
    });
    const corona = new THREE.Mesh(new THREE.RingGeometry(R + 0.09, R + 0.55, 180, 1), glifos); corona.position.z = 0.176; g.add(corona); relojes.push(glifos);
    const s = new THREE.Shape(); s.moveTo(-0.17, 0.32); s.lineTo(0.17, 0.32); s.lineTo(0.1, -0.12); s.lineTo(0, -0.2); s.lineTo(-0.1, -0.12); s.closePath();
    const cuna = new THREE.ExtrudeGeometry(s, { depth: 0.1, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.03, bevelSegments: 5 }), luces = [];
    for (let i = 0; i < 9; i++) {
      const u = new THREE.Group(), luz = new THREE.MeshBasicMaterial({ color: 0xffffff }), gema = new THREE.Mesh(new THREE.OctahedronGeometry(0.09).scale(1, 1.5, 0.6), luz), a = i / 9 * Math.PI * 2;
      gema.position.set(0, 0.08, 0.15); u.add(new THREE.Mesh(cuna, LATON), gema); u.position.set(Math.sin(a) * (R + 0.42), Math.cos(a) * (R + 0.42), 0.17); u.rotation.z = -a; g.add(u); luces.push(luz);
    }
    return { grupo: g, luces };
  }

  function crearVentana() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } }, side: THREE.DoubleSide,
      vertexShader: `varying vec3 vP; varying vec3 vCam; void main() { vP = position; vCam = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL} uniform float uT; varying vec3 vP; varying vec3 vCam;
        float cresta(float x, float k) { return 0.5 * snoise(vec3(x * 0.55, k, 0.0)) + 0.24 * abs(snoise(vec3(x * 1.5, k + 3.0, 0.0))) + 0.08 * snoise(vec3(x * 5.0, k + 7.0, 0.0)); }
        void main() {
          vec3 d = normalize(vP - vCam); vec2 k = d.xy / max(abs(d.z), 0.25); float r = length(vP.xy) / ${R.toFixed(2)}, a = atan(vP.y, vP.x);
          float torsion = 0.05 * smoothstep(0.55, 1.0, r); vec2 b = vP.xy + torsion * vec2(sin(vP.y * 7.0 + uT * 1.6), cos(vP.x * 7.0 - uT * 1.4));
          vec2 cielo = b + k * 4.0 + vec2(0.0, 0.75); float h = cielo.y;
          vec3 c = mix(vec3(1.25, 0.5, 0.2), vec3(0.42, 0.13, 0.36), smoothstep(-0.2, 0.75, h)); c = mix(c, vec3(0.03, 0.035, 0.13), smoothstep(0.55, 1.9, h));
          vec2 g = floor(cielo * 16.0), f = fract(cielo * 16.0) - 0.5; float e = fract(sin(dot(g, vec2(12.98, 78.23))) * 43758.5); c += vec3(0.9, 0.95, 1.0) * step(0.93, e) * smoothstep(0.16, 0.0, length(f)) * smoothstep(0.5, 1.4, h) * (0.6 + 0.4 * sin(uT * 3.0 + e * 90.0));
          vec2 pl = cielo - vec2(0.62, 1.05); float rp = length(pl) / 0.52;      // planeta con anillo
          if (rp < 1.0) { vec3 n = vec3(pl / 0.52, sqrt(1.0 - rp * rp)); float luz = max(dot(n, normalize(vec3(-0.7, -0.35, 0.5))), 0.0); c = mix(c, mix(vec3(0.2, 0.42, 0.55), vec3(0.75, 0.62, 0.55), 0.5 + 0.5 * sin(n.y * 14.0 + 1.5 * snoise(n * 2.5))) * (0.08 + 1.1 * luz), smoothstep(1.0, 0.97, rp)); }
          vec2 q = mat2(0.94, -0.34, 0.34, 0.94) * pl; float an = length(q * vec2(1.0, 4.2)); c += vec3(0.75, 0.6, 0.5) * smoothstep(0.68, 0.72, an) * smoothstep(1.02, 0.95, an) * (0.5 + 0.3 * sin(an * 60.0)) * (q.y > 0.0 && rp < 1.0 ? 0.0 : 1.0) * 0.7;
          c += vec3(1.6, 0.75, 0.3) * exp(-length((cielo - vec2(-0.75, 0.12)) * vec2(1.0, 1.5)) * 2.6) + vec3(1.6, 1.2, 0.8) * smoothstep(0.2, 0.17, length(cielo - vec2(-0.75, 0.16)));
          for (int i = 0; i < 3; i++) { float n = float(i), prof = 3.0 - n * 0.95; vec2 m = b + k * prof + vec2(0.0, 0.6 + 0.1 * n); float alto = cresta(m.x * (1.0 + 0.2 * n) + n * 9.0, n * 5.0) * (0.75 - 0.1 * n) - 0.05 - 0.33 * n; vec3 roca = mix(vec3(0.42, 0.17, 0.27), vec3(0.025, 0.02, 0.06), 0.3 + 0.35 * n) + vec3(0.5, 0.18, 0.06) * smoothstep(0.1, 0.0, alto - m.y) * (0.6 - 0.2 * n); c = mix(c, roca, smoothstep(0.012, -0.012, m.y - alto)); }
          float lago = -0.95 - (b.y + k.y * 1.1) ; if (lago > 0.0) { float onda = sin((b.y + k.y * 1.1) * 60.0 / (0.4 + lago) + 2.0 * snoise(vec3(b.x * 3.0, lago * 9.0, uT * 0.4))); c = mix(vec3(0.5, 0.2, 0.2), vec3(0.03, 0.05, 0.12), smoothstep(0.0, 0.8, lago)) * (0.8 + 0.25 * onda) + vec3(1.3, 0.6, 0.25) * exp(-abs(b.x + 0.75) * 5.0) * smoothstep(0.2, 0.9, onda) * 0.7; }
          // Remolino de energía en el borde.
          vec2 u = vP.xy / max(length(vP.xy), 0.01); float giro = uT * 0.55 + (1.0 - r) * 4.0; mat2 mg = mat2(cos(giro), -sin(giro), sin(giro), cos(giro)); float hilo = pow(1.0 - abs(snoise(vec3(mg * u * 2.3, r * 3.0 - uT * 0.25))), 5.0), fino = pow(1.0 - abs(snoise(vec3(mg * u * 5.0, r * 7.0 + uT * 0.4))), 7.0);
          float borde = smoothstep(0.6, 1.0, r); c = mix(c, vec3(0.01, 0.1, 0.22), borde * 0.8) + vec3(0.12, 0.75, 1.35) * (hilo * 0.9 + fino * 0.6) * borde * borde + vec3(0.35, 1.0, 1.5) * smoothstep(0.93, 1.0, r) * 0.9;
          gl_FragColor = vec4(c, 1.0);
        }`,
    });
    relojes.push(material);
    return new THREE.Mesh(new THREE.CircleGeometry(R + 0.02, 160), material);
  }

  function crearPeana() {
    const g = new THREE.Group(), luz = new THREE.MeshBasicMaterial({ color: new THREE.Color(0.15, 0.8, 1.3) });
    [[1.95, 0.62, -2.72, 0.24], [2.35, 0.85, -2.96, 0.24]].forEach(([a, f, y, h]) => { const s = new THREE.Shape(); s.moveTo(-a, -f); s.lineTo(a, -f); s.lineTo(a - 0.18, f); s.lineTo(-a + 0.18, f); s.closePath(); const m = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: h - 0.08, bevelEnabled: true, bevelThickness: 0.04, bevelSize: 0.04, bevelSegments: 4 }).rotateX(Math.PI / 2), PIEDRA); m.position.y = y + h / 2; m.scale.z = -1; g.add(m); const l = new THREE.Mesh(new THREE.BoxGeometry(a * 1.5, 0.022, 0.02), luz); l.position.set(0, y, f + 0.045); g.add(l); });
    for (const s of [1, -1]) { const p = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.95, 0.62), PIEDRA); p.position.set(s * 1.52, -2.25, 0); p.rotation.z = s * 0.5; g.add(p); }
    return g;
  }

  function crearChispas() {
    const N = 190, base = Array.from({ length: N }, () => [azar() * 6.28, azar(), 0.12 + azar() * 0.16, azar()]), puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3), tamano: 0.055 }), p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    function mover(t) { base.forEach(([a, f, v, b], i) => { const u = (f + t * v) % 1, r = (R + 0.15) * (1 - 0.55 * u * u), g = a + t * 0.7 + u * 2.6, k = Math.sin(Math.PI * u) * (0.3 + b) * 1.2; p.setXYZ(i, Math.cos(g) * r, Math.sin(g) * r, 0.12 + (1 - u) * 0.75 * b); c.setXYZ(i, k * 0.3, k * 0.85, k * 1.3); }); p.needsUpdate = true; c.needsUpdate = true; }
    return { puntos, mover };
  }

  const anillo = crearAnillo(), chispas = crearChispas(), portal = new THREE.Group(), grupo = new THREE.Group();
  portal.add(anillo.grupo, crearVentana(), crearPeana(), chispas.puntos);
  portal.position.y = 0.2;
  const halo = M.halo({ color: 0x1c7fb8, radio: 4.8, intensidad: 0.4 });
  relojes.push(halo.material);
  grupo.add(halo, portal);
  escena.add(grupo);

  return {
    actualizar(t) {
      for (const m of relojes) m.uniforms.uT.value = t;
      anillo.luces.forEach((l, i) => { const k = 0.35 + 1.3 * Math.pow(0.5 + 0.5 * Math.sin(t * 1.4 - i * 0.7), 4); l.color.setRGB(1.5 * k, 0.62 * k, 0.12 * k); });
      chispas.mover(t);
      portal.rotation.y = 0.42 * Math.sin(t * 0.32);
    },
  };
}
