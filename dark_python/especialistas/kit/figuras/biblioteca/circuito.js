// BASE: placa de circuito viva: pistas doradas que salen en abanico del procesador y llevan pulsos de luz, chips con sus
// patas, condensadores, bobinas, resistencias, conector de borde y leds que parpadean.
// Capas (cada una es una función):
//   trazarPistas     -> calcula el abanico de pistas: salida recta, tramo a 45° y recta hasta su pastilla.
//   dibujarPlaca     -> lienzo de datos: rojo = cobre, verde = avance por la pista, azul = serigrafía.
//   crearPlaca       -> tarjeta con el shader que hace correr los pulsos.
//   crearChip        -> encapsulado con patas e inscripción.
//   crearComponentes -> condensadores, bobinas, resistencias, leds y tornillos.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 31;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const W = 5.8, H = 4.0, PXU = 330, NEGRO = M.solido({ color: 0x14161b, rugosidad: 0.32, grano: 0.25, escala: 30 }), ORO = M.metal({ color: 0xd9a441, rugosidad: 0.18, patina: 0.05 }), PLATA = M.metal({ color: 0xb4bbc4, rugosidad: 0.18 }), COBRE = M.metal({ color: 0xb5622c, rugosidad: 0.2 }), o = new THREE.Object3D();

  function trazarPistas() {
    const lista = [], LADOS = [[1, 0, 2.05, 2.35], [-1, 0, 2.05, 2.35], [0, 1, 1.12, 1.75], [0, -1, 1.12, 1.75]];
    for (const [dx, dy, largo, abre] of LADOS) for (let i = -5; i <= 5; i++) {
      const o1 = i * 0.115, o2 = o1 * abre, salto = Math.abs(o2 - o1), a = 0.82, b = a + 0.12 + (5 - Math.abs(i)) * 0.07, fin = 0.8 + largo - (Math.abs(i) % 2) * 0.17, p = (l, d) => (dx ? [l * dx, d] : [d, l * dy]); lista.push([p(a, o1), p(b, o1), p(Math.min(b + salto, fin - 0.05), o2), p(fin, o2)]);
    }
    return lista;
  }

  function dibujarPlaca(pistas) {
    const l = document.createElement("canvas"), x = l.getContext("2d"), px = (p) => [(p[0] + W / 2) * PXU, (H / 2 - p[1]) * PXU]; l.width = W * PXU; l.height = H * PXU; x.fillStyle = "#000"; x.fillRect(0, 0, l.width, l.height); x.lineCap = "round";
    // Serigrafía y rejilla de vías.
    x.strokeStyle = x.fillStyle = "rgb(0,0,255)"; x.lineWidth = 3; x.strokeRect(24, 24, l.width - 48, l.height - 48); x.font = "bold 40px Consolas, monospace"; x.fillText("D.A.R.K.  NÚCLEO  R3", 70, 100); x.font = "24px Consolas, monospace"; for (let i = 0; i < 26; i++) x.fillText("RCUL"[i % 4] + (10 + i * 7), 90 + azar() * (l.width - 240), 150 + azar() * (l.height - 230)); x.lineWidth = 4; x.strokeRect(...px([-0.92, 0.92]), 1.84 * PXU, 1.84 * PXU);
    x.fillStyle = "rgb(120,0,0)"; for (let i = 0; i < 150; i++) { const [u, v] = [azar() * l.width, azar() * l.height]; x.beginPath(); x.arc(u, v, 5, 0, 6.3); x.fill(); }
    for (const p of pistas) {
      const tramos = p.slice(1).map((q, i) => Math.hypot(q[0] - p[i][0], q[1] - p[i][1])), total = tramos.reduce((a, b) => a + b), fase = azar(); let hecho = 0;
      tramos.forEach((t, i) => { const n = Math.max(1, Math.round(t * 60)); for (let k = 0; k < n; k++) { const a = k / n, b = (k + 1) / n, m = (u) => px([p[i][0] + (p[i + 1][0] - p[i][0]) * u, p[i][1] + (p[i + 1][1] - p[i][1]) * u]), avance = (hecho + t * (a + b) / 2) / total; x.strokeStyle = `rgb(255,${Math.round(20 + 200 * avance)},0)`; x.lineWidth = 11; x.beginPath(); x.moveTo(...m(a)); x.lineTo(...m(b)); x.stroke(); } hecho += t; });
      const f = px(p[3]); x.fillStyle = "rgb(255,222,0)"; x.beginPath(); x.arc(...f, 17, 0, 6.3); x.fill(); x.fillStyle = "#000"; x.beginPath(); x.arc(...f, 7, 0, 6.3); x.fill();
    }
    const t = new THREE.CanvasTexture(l); t.anisotropy = 16; return t;
  }

  function crearPlaca(pistas) {
    const s = new THREE.Shape(), a = W / 2, b = H / 2, r = 0.16; s.moveTo(-a + r, -b); s.lineTo(a - r, -b); s.absarc(a - r, -b + r, r, -Math.PI / 2, 0, false); s.lineTo(a, b - r); s.absarc(a - r, b - r, r, 0, Math.PI / 2, false); s.lineTo(-a + r, b); s.absarc(-a + r, b - r, r, Math.PI / 2, Math.PI, false); s.lineTo(-a, -b + r); s.absarc(-a + r, -b + r, r, Math.PI, Math.PI * 1.5, false);
    const material = new THREE.ShaderMaterial({
      uniforms: { uMapa: { value: dibujarPlaca(pistas) }, uT: { value: 0 } },
      vertexShader: `varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; void main() { vP = position; vNo = normal; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform sampler2D uMapa; uniform float uT; varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV); float cara = step(0.5, vNo.z); vec2 u = vP.xy / vec2(${W.toFixed(1)}, ${H.toFixed(1)}) + 0.5; vec3 m = texture2D(uMapa, u).rgb * cara; float cobre = smoothstep(0.35, 0.65, m.r), avance = (m.g * 255.0 / max(m.r, 0.05) - 20.0) / 200.0;
          vec2 e = vec2(0.0014, 0.002); float alto = texture2D(uMapa, u + e * vec2(-1.0, 1.0)).r - texture2D(uMapa, u + e * vec2(1.0, -1.0)).r;
          float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), fibra = 0.5 + 0.25 * sin(vP.x * 150.0) + 0.25 * sin(vP.y * 150.0); vec3 c = vec3(0.006, 0.05, 0.075) * (0.85 + 0.25 * fibra); c = mix(c, vec3(0.03, 0.17, 0.19), smoothstep(0.1, 0.4, m.r) * 0.6); c = mix(c, vec3(0.5, 0.29, 0.07), cobre * 0.85); c = mix(c, vec3(0.62, 0.7, 0.74), m.b * 0.85); if (cara < 0.5) c = vec3(0.05, 0.07, 0.05);
          vec3 re = estudio(reflect(-v, n), 0.2); float linea = fract(sin(floor(atan(vP.y, vP.x) * 9.0) * 12.9) * 43758.5), viaje = fract(uT * (0.28 + 0.2 * linea) + linea * 7.0), x = viaje * 1.5 - avance, pulso = x > 0.0 ? exp(-x * 11.0) : exp(x * 70.0);
          c = c * (1.5 * d + 0.35) * (1.0 + 0.9 * alto) + re * (0.05 + 0.2 * cobre) * mix(vec3(1.0), vec3(1.0, 0.72, 0.35), cobre);
          c += vec3(0.08, 0.95, 1.5) * pulso * cobre * 1.8 + vec3(0.02, 0.3, 0.5) * exp(-length(max(abs(vP.xy) - 0.85, 0.0)) * 3.5) * cara * 0.5;
          gl_FragColor = vec4(c, 1.0);
        }`,
    });
    return { malla: new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: 0.09, bevelEnabled: false, curveSegments: 12 }).translate(0, 0, -0.09), material), material };
  }

  function rotulo(texto, w, h, color = "#c9d1da") { const l = document.createElement("canvas"), x = l.getContext("2d"); l.width = 512; l.height = Math.round(512 * h / w); x.fillStyle = color; x.textAlign = "center"; x.textBaseline = "middle"; texto.forEach((t, i) => { x.font = `bold ${i ? 38 : 84}px Consolas, monospace`; x.fillText(t, 256, l.height * (i ? 0.72 + 0.12 * (i - 1) : 0.42)); }); const t = new THREE.CanvasTexture(l); t.anisotropy = 16; return new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: t, transparent: true, color: 0x9aa4b0 })); }

  function crearChip(w, h, alto, patas, texto, cuatro = false) {
    const g = new THREE.Group(), s = new THREE.Shape(), a = w / 2 - 0.03, b = h / 2 - 0.03; s.moveTo(-a, -b); s.lineTo(a, -b); s.lineTo(a, b); s.lineTo(-a, b); s.closePath();
    g.add(new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: alto - 0.05, bevelEnabled: true, bevelThickness: 0.025, bevelSize: 0.03, bevelSegments: 4 }).translate(0, 0, 0.05), NEGRO));
    const n = patas * (cuatro ? 4 : 2), m = new THREE.InstancedMesh(new THREE.BoxGeometry(0.12, h / patas * 0.45, 0.025), PLATA, n); for (let i = 0; i < n; i++) { const l = Math.floor(i / patas), u = ((i % patas) + 0.5) / patas - 0.5; if (l < 2) { o.position.set((l ? -1 : 1) * (w / 2 + 0.05), u * h * 0.95, 0.03); o.rotation.set(0, 0, 0); } else { o.position.set(u * w * 0.95, (l === 2 ? 1 : -1) * (h / 2 + 0.05), 0.03); o.rotation.set(0, 0, Math.PI / 2); } o.updateMatrix(); m.setMatrixAt(i, o.matrix); } o.rotation.set(0, 0, 0); g.add(m);
    const punto = new THREE.Mesh(new THREE.CircleGeometry(0.03, 20), PLATA); punto.position.set(-a + 0.08, b - 0.08, alto + 0.028); g.add(punto); const r = rotulo(texto, w * 0.8, h * 0.6); r.position.z = alto + 0.029; g.add(r);
    return g;
  }

  function crearComponentes() {
    const g = new THREE.Group(), leds = [], pon = (m, x, y, z = 0) => { m.position.set(x, y, z); g.add(m); return m; };
    const perfil = (p, m) => new THREE.Mesh(new THREE.LatheGeometry(p.map(([a, b]) => new THREE.Vector2(a, b)), 48).rotateX(Math.PI / 2), m), AZUL = M.solido({ color: 0x1b2f63, rugosidad: 0.18 });
    for (const [x, y, k] of [[-1.72, 1.62, 1], [-2.16, 1.62, 1], [1.72, 1.62, 1], [2.16, 1.62, 1], [-1.72, -1.6, 0.9], [1.72, -1.6, 0.9]]) { const c = new THREE.Group(); c.add(perfil([[0.17, 0], [0.18, 0.02], [0.165, 0.07], [0.18, 0.11], [0.18, 0.46], [0.165, 0.5], [0.14, 0.505]], AZUL), perfil([[0.145, 0.503], [0.13, 0.495], [0, 0.495]], PLATA)); for (const a of [0, Math.PI / 2]) { const r = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.012, 0.004), NEGRO); r.position.z = 0.497; r.rotation.z = a; c.add(r); } c.scale.setScalar(k); pon(c, x, y); }
    for (const s of [1, -1]) { const b = new THREE.Group(), n = new THREE.Mesh(new THREE.TorusGeometry(0.17, 0.065, 16, 48), NEGRO); b.add(n); const hilo = new THREE.InstancedMesh(new THREE.TorusGeometry(0.082, 0.017, 8, 24), COBRE, 22); for (let i = 0; i < 22; i++) { const a = i / 22 * 6.283; o.position.set(Math.cos(a) * 0.17, Math.sin(a) * 0.17, 0); o.rotation.set(Math.PI / 2, a, 0, "ZXY"); o.rotation.set(Math.PI / 2, 0, 0); o.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), new THREE.Vector3(-Math.sin(a), Math.cos(a), 0)); o.updateMatrix(); hilo.setMatrixAt(i, o.matrix); } o.quaternion.identity(); b.add(hilo); pon(b, s * 2.2, -1.55, 0.1); }
    const N = 34, cuerpo = new THREE.InstancedMesh(new THREE.BoxGeometry(0.1, 0.075, 0.05), NEGRO, N), topes = new THREE.InstancedMesh(new THREE.BoxGeometry(0.16, 0.07, 0.042), PLATA, N); for (let i = 0; i < N; i++) { const s = i % 2 ? 1 : -1, k = Math.floor(i / 2); o.position.set(k < 9 ? s * (0.98 + (k % 3) * 0.24) : s * (2.35 + (k % 2) * 0.27), k < 9 ? (k < 3 ? 1.78 : k < 6 ? -1.3 : -1.8) : -1.15 + Math.floor((k - 9) / 2) * 0.76, 0.03); o.rotation.z = k < 9 ? 0 : Math.PI / 2; o.updateMatrix(); cuerpo.setMatrixAt(i, o.matrix); topes.setMatrixAt(i, o.matrix); } o.rotation.z = 0; g.add(topes, cuerpo);
    for (let i = 0; i < 6; i++) { const m = new THREE.MeshBasicMaterial({ color: 0 }), l = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.07, 0.05), m); pon(l, -0.62 + i * 0.25, 1.86, 0.025); leds.push(m); }
    const dedos = new THREE.InstancedMesh(new THREE.BoxGeometry(0.075, 0.2, 0.012), ORO, 26); for (let i = 0; i < 26; i++) { o.position.set(-1.32 + i * 0.1055, -1.89, 0.005); o.updateMatrix(); dedos.setMatrixAt(i, o.matrix); } g.add(dedos);
    for (const x of [1, -1]) for (const y of [1, -1]) { pon(new THREE.Mesh(new THREE.TorusGeometry(0.1, 0.03, 12, 40), ORO), x * 2.68, y * 1.8, 0.01); pon(new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.05, 32).rotateX(Math.PI / 2), PLATA), x * 2.68, y * 1.8, 0.02); }
    return { grupo: g, leds };
  }

  const placa = crearPlaca(trazarPistas()), partes = crearComponentes(), tarjeta = new THREE.Group(), inclinada = new THREE.Group(), grupo = new THREE.Group();
  const nucleo = crearChip(1.42, 1.42, 0.17, 14, ["D.A.R.K.", "NÚCLEO X1"], true); tarjeta.add(placa.malla, partes.grupo, nucleo);
  const anillo = new THREE.MeshBasicMaterial({ color: 0x40d0ff }); { const m = new THREE.Mesh(new THREE.TorusGeometry(0.86, 0.012, 8, 4), anillo); m.rotation.z = Math.PI / 4; m.position.z = 0.205; tarjeta.add(m); }
  for (const s of [1, -1]) for (const y of [0.62, -0.62]) { const c = crearChip(0.62, 0.78, 0.13, 8, ["RAM", "8 GB"]); c.position.set(s * 1.98, y, 0); tarjeta.add(c); }
  inclinada.rotation.x = -0.72; inclinada.add(tarjeta);
  const halo = M.halo({ color: 0x147a9c, radio: 4.8, intensidad: 0.4 });
  grupo.add(halo, inclinada);
  escena.add(grupo);

  return {
    actualizar(t) {
      placa.material.uniforms.uT.value = t; halo.material.uniforms.uT.value = t;
      const k = 0.7 + 0.5 * Math.sin(t * 2.2); anillo.color.setRGB(0.15 * k, 1.1 * k, 1.8 * k);
      partes.leds.forEach((m, i) => { const e = Math.sin(t * (2.1 + i * 1.3) + i * 2) > 0.1 ? 1 : 0.08; m.color.setRGB(i % 3 === 1 ? 2.2 * e : 0.1 * e, i % 3 === 1 ? 0.9 * e : 2.0 * e, 0.3 * e); });
      tarjeta.rotation.z = 0.32 * Math.sin(t * 0.25); inclinada.position.y = 0.06 * Math.sin(t * 0.7);
      inclinada.rotation.y = 0.12 * Math.sin(t * 0.4);
    },
  };
}
