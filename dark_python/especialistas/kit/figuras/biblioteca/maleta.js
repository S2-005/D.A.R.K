// BASE: maleta de viaje clásica: cuero cosido con esquineras, correas con hebilla de latón, asa, cierres, pegatinas de
// destinos y una avioneta que da la vuelta alrededor dejando su ruta de puntos.
// Capas (cada una es una función):
//   cinta           -> banda con grosor a lo largo de una curva.
//   crearCuerpo     -> cofre de cuero con esquineras, costuras y remaches en el shader.
//   crearHerrajes   -> junta de latón, cierres, asa, bisagras y pies.
//   crearCorreas    -> dos cinturones con hebilla.
//   crearPegatinas  -> destinos dibujados en lienzo.
//   crearAvioneta   -> avión con hélice; devuelve sus partes.
//   crearRuta       -> estela de trazos que sigue al avión.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const W = 4.5, H = 3.0, D = 1.5, V3 = THREE.Vector3, LATON = M.metal({ color: 0xd2a04a, rugosidad: 0.18, patina: 0.15 }), OSCURO = M.solido({ color: 0x3a1d10, rugosidad: 0.45, grano: 0.5, escala: 22 });

  function cinta(puntos, ancho, grosor, lado, material) {
    const pos = [], nor = [], N = puntos.length, menos = lado.clone().negate(), cara = (a, b, c, d, n) => { const e = b.clone().sub(a).cross(c.clone().sub(a)); for (const v of e.dot(n) > 0 ? [a, b, c, a, c, d] : [a, c, b, a, d, c]) { pos.push(v.x, v.y, v.z); nor.push(n.x, n.y, n.z); } };
    const sec = puntos.map((p, i) => { const n = puntos[Math.min(N - 1, i + 1)].clone().sub(puntos[Math.max(0, i - 1)]).cross(lado).normalize(), q = (u, v) => p.clone().addScaledVector(lado, u * ancho / 2).addScaledVector(n, v * grosor / 2); return { n, e: [q(1, 1), q(-1, 1), q(-1, -1), q(1, -1)] }; });
    for (let i = 0; i < N - 1; i++) { const A = sec[i], B = sec[i + 1], ns = [A.n, menos, A.n.clone().negate(), lado]; for (let k = 0; k < 4; k++) cara(A.e[k], A.e[(k + 1) % 4], B.e[(k + 1) % 4], B.e[k], ns[k]); }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2)); return new THREE.Mesh(g, material);
  }

  function crearCuerpo() {
    const s = new THREE.Shape(), b = 0.12, a = W / 2 - b, h = H / 2 - b, r = 0.2; s.absarc(a - r, -h + r, r, -Math.PI / 2, 0, false); s.absarc(a - r, h - r, r, 0, Math.PI / 2, false); s.absarc(-a + r, h - r, r, Math.PI / 2, Math.PI, false); s.absarc(-a + r, -h + r, r, Math.PI, Math.PI * 1.5, false);
    return new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: D - 2 * b, bevelEnabled: true, bevelThickness: b, bevelSize: b, bevelSegments: 9, curveSegments: 18 }).translate(0, 0, b - D / 2), new THREE.ShaderMaterial({ vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} varying vec3 vP; varying vec3 vN; varying vec3 vV;
      void main() { vec2 q = vec2(${(W / 2).toFixed(2)}, ${(H / 2).toFixed(2)}) - abs(vP.xy); float e = q.x + q.y - 1.02 + 0.1 * sin(clamp(q.x - q.y, -1.0, 1.0) * 1.5) * 0.0, ab = length(q - vec2(-0.05)) - 0.78, esq = smoothstep(0.012, -0.012, ab), costura = smoothstep(0.018, 0.008, abs(ab + 0.07)) * step(0.35, fract(atan(q.y, q.x) * 14.0)), borde = min(q.x, q.y), co2 = smoothstep(0.016, 0.007, abs(borde - 0.16)) * step(0.35, fract((q.x < q.y ? vP.y : vP.x) * 9.0)) * step(0.0, ab) * step(0.6, abs(vP.z)); costura = max(costura * esq, co2); float rem = smoothstep(0.06, 0.05, length(q - vec2(0.24)));
        vec3 g = vP * 13.0; float poro = snoise(g) * 0.6 + snoise(g * 2.3) * 0.4, uso = smoothstep(0.1, 0.8, fbm(vP * 0.9 + 3.0) + 0.35); float hundir = smoothstep(0.03, 0.0, abs(ab)) + 0.6 * costura; vec3 n = normalize(normalize(vN) + 0.09 * vec3(snoise(g + 4.0), poro, 0.0)), v = normalize(vV); float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0);
        vec3 c = mix(vec3(0.34, 0.125, 0.04), vec3(0.52, 0.24, 0.09), uso); c = mix(c, vec3(0.1, 0.035, 0.015), esq); c *= 1.0 - 0.45 * smoothstep(0.35, 0.0, borde) * (1.0 - uso) - 0.5 * hundir * (1.0 - costura); c = mix(c, vec3(0.72, 0.55, 0.33), costura); vec3 re = estudio(reflect(-v, n), 0.38); vec3 col = c * (1.05 * d + 0.26) + re * (0.07 + 0.35 * pow(1.0 - max(dot(n, v), 0.0), 4.0)); vec3 nr = normalize(normalize(vN) - vec3((q - 0.24) * -sign(vP.xy) * 9.0, 0.0)); col = mix(col, vec3(1.0, 0.68, 0.28) * (estudio(reflect(-v, nr), 0.12) * 0.9 + 0.12), rem); gl_FragColor = vec4(col, 1.0); }` }));
  }

  function crearHerrajes() {
    const g = new THREE.Group(), pon = (geo, m, x, y, z) => { const c = new THREE.Mesh(geo, m); c.position.set(x, y, z); g.add(c); return c; }, p = [], a = W / 2 + 0.008, h = H / 2 + 0.008, r = 0.32; for (const [cx, cy, a0] of [[a - r, h - r, 0], [-a + r, h - r, 1], [-a + r, -h + r, 2], [a - r, -h + r, 3]]) for (let i = 0; i <= 10; i++) { const t = (a0 + i / 10) * Math.PI / 2; p.push(new V3(cx + Math.cos(t) * r, cy + Math.sin(t) * r, 0)); } p.push(p[0].clone(), p[1].clone()); g.add(cinta(p, 0.13, 0.035, new V3(0, 0, 1), LATON));
    for (const s of [1, -1]) { pon(new THREE.BoxGeometry(0.44, 0.05, 0.42), LATON, s * 1.0, H / 2 + 0.03, 0.02); pon(new THREE.BoxGeometry(0.26, 0.07, 0.2), LATON, s * 1.0, H / 2 + 0.075, 0.08); const t = new THREE.Mesh(new THREE.TorusGeometry(0.13, 0.035, 12, 32).rotateY(Math.PI / 2), LATON); t.position.set(s * 0.52, H / 2 + 0.12, 0); g.add(t); pon(new THREE.BoxGeometry(0.22, 0.06, 0.3), LATON, s * 0.52, H / 2 + 0.03, 0); for (const z of [0.45, -0.45]) pon(new THREE.CylinderGeometry(0.1, 0.13, 0.1, 24), LATON, s * 1.75, -H / 2 - 0.05, z); }
    const c = new THREE.CatmullRomCurve3([[-0.52, 0.16], [-0.5, 0.36], [-0.3, 0.5], [0, 0.54], [0.3, 0.5], [0.5, 0.36], [0.52, 0.16]].map(([x, y]) => new V3(x, H / 2 + y, 0))), t = new THREE.TubeGeometry(c, 70, 0.1, 18), q = t.attributes.position; for (let i = 0; i <= 70; i++) { const e = c.getPointAt(i / 70), k = 0.55 + 0.55 * Math.sin(Math.PI * i / 70) ** 0.7; for (let j = 0; j <= 18; j++) { const n = i * 19 + j; q.setXYZ(n, e.x + (q.getX(n) - e.x) * k, e.y + (q.getY(n) - e.y) * k, (q.getZ(n)) * k * 1.25); } } t.computeVertexNormals(); g.add(new THREE.Mesh(t, OSCURO)); return g;
  }

  function crearCorreas() {
    const g = new THREE.Group(); for (const s of [1, -1]) { const p = [], b = H / 2 + 0.03, z = D / 2 + 0.03, r = 0.16; for (const [cy, cz, a0] of [[b - r, z - r, 0], [b - r, -z + r, 1], [-b + r, -z + r, 2], [-b + r, z - r, 3]]) for (let i = 0; i <= 8; i++) { const t = (a0 + i / 8) * Math.PI / 2; p.push(new V3(s * 1.55, cy + Math.cos(t - 0) * 0 + Math.sin(Math.PI / 2 - t) * 0 + (a0 === 0 ? Math.sin(t) : a0 === 1 ? Math.sin(t) : Math.sin(t)) * r, cz + Math.cos(t) * r)); } p.push(p[0].clone(), p[1].clone()); g.add(cinta(p, 0.32, 0.05, new V3(1, 0, 0), OSCURO));
      const h = new THREE.Group(), barra = (w, a, x, y) => { const c = new THREE.Mesh(new THREE.BoxGeometry(w, a, 0.06), LATON); c.position.set(x, y, 0); h.add(c); }; barra(0.46, 0.055, 0, 0.17); barra(0.46, 0.055, 0, -0.17); barra(0.055, 0.39, 0.21, 0); barra(0.055, 0.39, -0.21, 0); barra(0.045, 0.3, 0, 0.02); h.position.set(s * 1.55, 0.55, D / 2 + 0.085); g.add(h); for (let i = 0; i < 3; i++) { const o = new THREE.Mesh(new THREE.TorusGeometry(0.028, 0.011, 8, 20), LATON); o.position.set(s * 1.55, 0.15 - i * 0.2, D / 2 + 0.057); g.add(o); } const l = new THREE.Mesh(new THREE.BoxGeometry(0.37, 0.1, 0.09), OSCURO); l.position.set(s * 1.55, 0.29, D / 2 + 0.055); g.add(l); }
    return g;
  }

  function crearPegatinas() {
    const g = new THREE.Group(), T = 512, nueva = (dibujo, x, y, w, giro) => { const l = document.createElement("canvas"), c = l.getContext("2d"); l.width = l.height = T; dibujo(c); c.globalCompositeOperation = "destination-out"; for (let i = 0; i < 160; i++) { const a = i * 2.399, r = 238 + (i * 37 % 40); c.beginPath(); c.arc(256 + Math.cos(a) * r, 256 + Math.sin(a) * r, 2 + i % 5, 0, 6.3); c.fill(); } const t = new THREE.CanvasTexture(l); t.anisotropy = 16; t.colorSpace = THREE.SRGBColorSpace; const m = new THREE.Mesh(new THREE.PlaneGeometry(w, w), new THREE.MeshBasicMaterial({ map: t, transparent: true, color: 0xece4d6, polygonOffset: true, polygonOffsetFactor: -2 })); m.position.set(x, y, D / 2 + 0.004); m.rotation.z = giro; g.add(m); };
    const disco = (c, f, r = 250) => { c.fillStyle = f; c.beginPath(); c.arc(256, 256, r, 0, 6.3); c.fill(); }, texto = (c, s, y, p, f) => { c.fillStyle = f; c.font = `800 ${p}px 'Segoe UI', Arial, sans-serif`; c.textAlign = "center"; c.fillText(s, 256, y); }, cuadro = (c, f, y, h) => { c.fillStyle = f; c.fillRect(20, y, 472, h); };
    nueva((c) => { disco(c, "#f3e6c8"); disco(c, "#1f5f7a", 230); c.save(); c.beginPath(); c.arc(256, 256, 230, 0, 6.3); c.clip(); c.fillStyle = "#f2b04a"; c.beginPath(); c.arc(256, 220, 90, 0, 6.3); c.fill(); c.fillStyle = "#efe7d6"; c.beginPath(); c.moveTo(60, 400); c.lineTo(256, 130); c.lineTo(452, 400); c.fill(); c.fillStyle = "#29455a"; c.beginPath(); c.moveTo(20, 420); c.lineTo(186, 226); c.lineTo(222, 262); c.lineTo(256, 232); c.lineTo(292, 266); c.lineTo(326, 226); c.lineTo(500, 420); c.fill(); c.fillStyle = "#c4402a"; c.fillRect(0, 350, 512, 90); c.restore(); texto(c, "TOKIO", 418, 74, "#f3e6c8"); }, -0.72, 0.62, 1.15, 0.16);
    nueva((c) => { cuadro(c, "#f3e6c8", 70, 372); c.fillStyle = "#b8452f"; c.fillRect(38, 88, 436, 336); c.fillStyle = "#f6c56a"; c.beginPath(); c.arc(350, 200, 60, 0, 6.3); c.fill(); c.strokeStyle = c.fillStyle = "#2a1c1c"; c.beginPath(); c.moveTo(200, 340); c.quadraticCurveTo(228, 240, 236, 110); c.lineTo(244, 110); c.quadraticCurveTo(252, 240, 280, 340); c.lineTo(258, 340); c.quadraticCurveTo(240, 290, 222, 340); c.fill(); c.fillRect(206, 288, 68, 10); c.fillRect(222, 222, 36, 9); c.fillStyle = "#f3e6c8"; c.fillRect(38, 340, 436, 84); texto(c, "PARÍS", 410, 80, "#b8452f"); }, 0.52, 0.5, 1.25, -0.12);
    nueva((c) => { disco(c, "#f3e6c8"); disco(c, "#e9873a", 232); c.save(); c.beginPath(); c.arc(256, 256, 232, 0, 6.3); c.clip(); c.fillStyle = "#f9d57a"; c.beginPath(); c.arc(256, 280, 100, 0, 6.3); c.fill(); c.fillStyle = "#187a78"; c.fillRect(0, 290, 512, 230); c.strokeStyle = "#6a3a1c"; c.lineWidth = 14; c.beginPath(); c.moveTo(150, 340); c.quadraticCurveTo(160, 220, 200, 150); c.stroke(); c.strokeStyle = "#1f5a34"; c.lineWidth = 16; for (const a of [-2.8, -2.2, -1.2, -0.5, 0.2]) { c.beginPath(); c.moveTo(200, 150); c.quadraticCurveTo(200 + Math.cos(a) * 60, 150 + Math.sin(a) * 70, 200 + Math.cos(a) * 105, 180 + Math.sin(a) * 50); c.stroke(); } c.restore(); texto(c, "HAWÁI", 410, 72, "#f3e6c8"); }, 0.35, -0.72, 1.1, 0.1);
    nueva((c) => { cuadro(c, "#f3e6c8", 130, 250); c.fillStyle = "#23324a"; c.fillRect(36, 146, 440, 218); c.strokeStyle = "#f3e6c8"; c.lineWidth = 5; c.strokeRect(50, 160, 412, 190); texto(c, "FRÁGIL", 290, 100, "#f3e6c8"); }, -0.72, -0.52, 1.1, -0.2);
    return g;
  }

  function crearAvioneta() {
    const g = new THREE.Group(), ROJO = M.solido({ color: 0xc23a26, rugosidad: 0.2 }), CREMA = M.solido({ color: 0xe6dcc4, rugosidad: 0.25 }), c = (geo, m, x, y, z) => { const e = new THREE.Mesh(geo, m); e.position.set(x, y, z); g.add(e); return e; }; g.add(new THREE.Mesh(new THREE.LatheGeometry([[0, -0.42], [0.03, -0.4], [0.06, -0.2], [0.1, 0.05], [0.11, 0.2], [0.09, 0.28], [0, 0.29]].map(([x, y]) => new THREE.Vector2(x, y)), 32).rotateZ(-Math.PI / 2), ROJO));
    for (const y of [0.13, -0.05]) c(new THREE.CapsuleGeometry(0.09, 0.85, 6, 16).rotateX(Math.PI / 2).scale(1, 0.16, 1), CREMA, 0.1, y, 0); for (const s of [1, -1]) c(new THREE.CylinderGeometry(0.01, 0.01, 0.18, 8), OSCURO, 0.1, 0.04, s * 0.32); c(new THREE.CapsuleGeometry(0.05, 0.26, 6, 12).rotateX(Math.PI / 2).scale(1, 0.18, 1), CREMA, -0.36, 0.02, 0); c(new THREE.CapsuleGeometry(0.055, 0.08, 6, 12).scale(1, 1, 0.2), ROJO, -0.37, 0.09, 0); const h = c(new THREE.BoxGeometry(0.012, 0.36, 0.035), LATON, 0.31, 0, 0); c(new THREE.SphereGeometry(0.032, 16, 10), LATON, 0.31, 0, 0); return { grupo: g, helice: h };
  }

  function crearRuta() {
    const m = new THREE.ShaderMaterial({ uniforms: { uA: { value: 0 } }, vertexShader: `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`, fragmentShader: `uniform float uA; varying vec2 vUv; void main() { float d = fract(uA - vUv.x), k = smoothstep(0.62, 0.0, d) * step(0.03, d) * step(0.42, fract(vUv.x * 54.0)); if (k < 0.01) discard; gl_FragColor = vec4(vec3(1.3, 0.95, 0.5) * k, k); }`, transparent: true, depthWrite: false }); return new THREE.Mesh(new THREE.TorusGeometry(3.05, 0.02, 8, 220).rotateX(Math.PI / 2), m);
  }

  const maleta = new THREE.Group(), avioneta = crearAvioneta(), ruta = crearRuta(), orbita = new THREE.Group(), grupo = new THREE.Group();
  maleta.add(crearCuerpo(), crearHerrajes(), crearCorreas(), crearPegatinas()); maleta.position.y = -0.2; orbita.add(ruta, avioneta.grupo); orbita.rotation.set(0.12, 0, 0.32); orbita.position.y = 0.1;
  const halo = M.halo({ color: 0x9c5a24, radio: 4.7, intensidad: 0.4 });
  grupo.add(halo, maleta, orbita);
  escena.add(grupo);

  return {
    actualizar(t) {
      const a = t * 0.55 + 0.7; avioneta.grupo.position.set(Math.cos(a) * 3.05, 0.04 * Math.sin(t * 2), -Math.sin(a) * 3.05); avioneta.grupo.rotation.set(0, a + Math.PI / 2, 0); avioneta.grupo.rotateX(-0.35); avioneta.helice.rotation.x = t * 30; ruta.material.uniforms.uA.value = -a / 6.28319; halo.material.uniforms.uT.value = t;
      maleta.rotation.set(0.04, -0.38 + 0.3 * Math.sin(t * 0.32), 0.025 * Math.sin(t * 0.9)); maleta.position.y = -0.2 + 0.05 * Math.sin(t * 0.8);
    },
  };
}
