// BASE: buzón rojo de campo con la puerta abierta: poste de madera, bandera amarilla que sube al llegar carta, sobres
// que vuelan en fila hasta entrar y un montículo de hierba con flores.
// Capas (cada una es una función):
//   arco           -> contorno del buzón (recto abajo, redondo arriba).
//   crearCuerpo    -> túnel de chapa esmaltada, fondo, aros y rótulo.
//   crearPuerta    -> tapa abatible con tirador.
//   crearBandera   -> aviso que gira; devuelve su eje.
//   crearPoste     -> madera, tirante y soporte.
//   crearPrado     -> montículo, briznas y flores.
//   crearSobres    -> cartas; devuelve la función que las mueve.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 109;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const V3 = THREE.Vector3, o = new THREE.Object3D(), R = 0.78, H = 0.82, L = 2.7, ROJO = M.solido({ color: 0xb8231c, rugosidad: 0.16 }), ACERO = M.metal({ color: 0x9aa2ac, rugosidad: 0.2, patina: 0.1 }), MATE = M.solido({ color: 0x9c1a15, rugosidad: 0.55 }), MADERA = M.madera({ color: 0x8a6844, oscuro: 0x45301c, eje: [0, 1, 0], barniz: 0.05 });

  function arco(d = 0) { const s = new THREE.Shape(), r = R - d; s.moveTo(-r, d); s.lineTo(r, d); s.absarc(0, H, r, 0, Math.PI, false); s.closePath(); return s; }

  function crearCuerpo() {
    const g = new THREE.Group(), s = arco(); s.holes.push(new THREE.Path(arco(0.05).getPoints(40).reverse())); g.add(new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: L, bevelEnabled: false, curveSegments: 40 }), ROJO), new THREE.Mesh(new THREE.ExtrudeGeometry(arco(0.02), { depth: 0.05, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.03, curveSegments: 40 }), ROJO));
    const tunel = new THREE.Mesh(new THREE.ExtrudeGeometry(arco(0.052), { depth: L - 0.12, bevelEnabled: false, curveSegments: 40 }).translate(0, 0, 0.1), M.solido({ color: 0x2a0c0a, rugosidad: 0.7 })); tunel.material.side = THREE.BackSide; g.add(tunel);
    for (const z of [0.02, 0.9, 1.8, L - 0.05]) { const p = arco(-0.012).getPoints(60).map((q) => new V3(q.x, q.y, 0)), t = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(p, true, "catmullrom", 0.02), 200, z > 2 || z < 0.1 ? 0.045 : 0.025, 10, true), z > 2 || z < 0.1 ? ACERO : ROJO); t.position.z = z; g.add(t); }
    const l = document.createElement("canvas"), x = l.getContext("2d"); l.width = 1024; l.height = 256; x.fillStyle = "#fff"; x.textAlign = "center"; x.font = "800 150px 'Segoe UI', Arial, sans-serif"; x.fillText("D.A.R.K.", 512, 150); x.font = "600 62px 'Segoe UI', Arial, sans-serif"; x.fillText("— CORREO —", 512, 232); const tx = new THREE.CanvasTexture(l); tx.anisotropy = 16; for (const s1 of [1, -1]) { const m = new THREE.Mesh(new THREE.PlaneGeometry(0.88, 0.22), new THREE.MeshBasicMaterial({ map: tx, transparent: true, color: 0xd8ccb4 })); m.position.set(s1 * (R + 0.006), 0.48, 1.35); m.rotation.y = s1 * Math.PI / 2; g.add(m); }
    return g;
  }

  function crearPuerta() { const g = new THREE.Group(), p = new THREE.Mesh(new THREE.ExtrudeGeometry(arco(0.0), { depth: 0.05, bevelEnabled: true, bevelSize: 0.025, bevelThickness: 0.025, curveSegments: 40 }), MATE), t = new THREE.Mesh(new THREE.TorusGeometry(0.13, 0.03, 12, 32, Math.PI), ACERO); t.position.set(0, 1.28, 0.08); t.rotation.x = Math.PI / 2; const q = new THREE.Mesh(new THREE.ExtrudeGeometry(arco(0.16), { depth: 0.02, bevelEnabled: true, bevelSize: 0.015, bevelThickness: 0.015, curveSegments: 40 }), MATE); q.position.z = 0.07; g.add(p, t, q); g.position.z = L; return g; }

  function crearBandera() { const eje = new THREE.Group(), A = M.solido({ color: 0xe6b422, rugosidad: 0.25 }), v = new THREE.Mesh(new THREE.BoxGeometry(0.04, 1.0, 0.09), A), b = new THREE.Mesh(new THREE.BoxGeometry(0.045, 0.32, 0.5), A), r = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.08, 28).rotateZ(Math.PI / 2), ACERO); v.position.y = 0.45; b.position.set(0, 0.82, 0.2); eje.add(v, b, r); eje.position.set(R + 0.06, 0.62, 2.3); return eje; }

  function crearPoste() { const g = new THREE.Group(), c = (w, h, d, x, y, z, rx = 0) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), MADERA); m.position.set(x, y, z); m.rotation.x = rx; g.add(m); }; c(0.34, 3.1, 0.34, 0, -1.62, 1.1); c(0.95, 0.12, 2.3, 0, -0.07, 1.35); c(0.2, 1.25, 0.2, 0, -0.62, 1.68, 0.75); const t = new THREE.Mesh(new THREE.ConeGeometry(0.03, 0.03, 6), ACERO); for (const y of [-0.3, -1.05]) { const k = t.clone(); k.position.set(0.17, y, 1.1); g.add(k); } return g; }

  function crearPrado() {
    const g = new THREE.Group(), suelo = new THREE.Mesh(new THREE.SphereGeometry(1, 80, 30, 0, 6.2832, 0, Math.PI / 2), M.solido({ color: 0x2f5a24, rugosidad: 0.9, grano: 0.8, escala: 12 })), alto = (x, z) => 0.5 * Math.sqrt(Math.max(0, 1 - (x * x + z * z) / 3.61)); suelo.scale.set(1.9, 0.5, 1.9); g.add(suelo); const fondo = new THREE.Mesh(new THREE.CircleGeometry(1.9, 64).rotateX(Math.PI / 2), M.solido({ color: 0x3a2616, rugosidad: 0.9 })); g.add(fondo);
    const N = 2600, b = new THREE.ConeGeometry(0.018, 1, 3, 4).translate(0, 0.5, 0), p = b.attributes.position; for (let i = 0; i < p.count; i++) p.setZ(i, p.getZ(i) + 0.3 * p.getY(i) ** 2); const briznas = new THREE.InstancedMesh(b, new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 } }, vertexShader: `uniform float uT; varying float vY; varying float vI; void main() { vY = position.y; vI = fract(float(gl_InstanceID) * 0.618); vec4 w = instanceMatrix * vec4(position, 1.0); w.x += 0.05 * vY * vY * sin(uT * 1.6 + w.x * 2.0 + w.z * 1.5); gl_Position = projectionMatrix * modelViewMatrix * w; }`, fragmentShader: `varying float vY; varying float vI; void main() { gl_FragColor = vec4(mix(vec3(0.015, 0.06, 0.01), mix(vec3(0.16, 0.42, 0.06), vec3(0.4, 0.55, 0.12), vI), vY), 1.0); }`, side: THREE.DoubleSide }), N); for (let i = 0; i < N; i++) { const a = azar() * 6.283, r = Math.sqrt(azar()) * 1.88, x = Math.cos(a) * r, z = Math.sin(a) * r; o.position.set(x, alto(x, z) - 0.02, z); o.rotation.set((azar() - 0.5) * 0.5, azar() * 6.283, (azar() - 0.5) * 0.5); const h = 0.16 + azar() * 0.26; o.scale.set(1, h, h); o.updateMatrix(); briznas.setMatrixAt(i, o.matrix); } g.add(briznas);
    const F = 42, petalo = new THREE.SphereGeometry(0.035, 10, 8).scale(1, 0.35, 1.7).translate(0, 0, 0.055), flores = [0xf2efe6, 0xe85a7a, 0xf2c230].map((c) => new THREE.InstancedMesh(petalo, M.solido({ color: c, rugosidad: 0.5 }), F / 3 * 6)), centro = new THREE.InstancedMesh(new THREE.SphereGeometry(0.03, 12, 8), M.solido({ color: 0xc98a14, rugosidad: 0.6 }), F); for (let i = 0; i < F; i++) { const a = azar() * 6.283, r = 0.5 + Math.sqrt(azar()) * 1.3, x = Math.cos(a) * r, z = Math.sin(a) * r, y = alto(x, z) + 0.24 + azar() * 0.16, c = i % 3, k = Math.floor(i / 3); o.rotation.set(0, 0, 0); o.scale.setScalar(1.1); o.position.set(x, y + 0.012, z); o.updateMatrix(); centro.setMatrixAt(i, o.matrix); for (let j = 0; j < 6; j++) { o.position.set(x, y, z); o.rotation.set(0.25, j / 6 * 6.283, 0, "YXZ"); o.updateMatrix(); flores[c].setMatrixAt(k * 6 + j, o.matrix); } } o.rotation.set(0, 0, 0, "XYZ"); o.scale.setScalar(1); g.add(...flores, centro); return { grupo: g, briznas };
  }

  function crearSobres() {
    const l = document.createElement("canvas"), x = l.getContext("2d"); l.width = 512; l.height = 340; x.fillStyle = "#efe6d2"; x.fillRect(0, 0, 512, 340); x.strokeStyle = "#b9a98a"; x.lineWidth = 5; x.beginPath(); x.moveTo(0, 340); x.lineTo(200, 160); x.moveTo(512, 340); x.lineTo(312, 160); x.stroke(); x.fillStyle = "#e3d7bd"; x.beginPath(); x.moveTo(0, 0); x.lineTo(256, 205); x.lineTo(512, 0); x.fill(); x.stroke(); x.fillStyle = "#a81f24"; x.beginPath(); x.arc(256, 190, 40, 0, 6.3); x.fill(); x.fillStyle = "#d8545a"; x.beginPath(); x.moveTo(256, 214); x.bezierCurveTo(212, 184, 236, 158, 256, 178); x.bezierCurveTo(276, 158, 300, 184, 256, 214); x.fill(); for (let i = 0; i < 26; i++) { x.fillStyle = i % 2 ? "#b8322e" : "#2f558f"; x.save(); x.translate(i * 20, 0); x.transform(1, 0, -0.5, 1, 0, 0); x.fillRect(0, 0, 13, 12); x.fillRect(170, 328, 13, 12); x.restore(); }
    const tx = new THREE.CanvasTexture(l); tx.colorSpace = THREE.SRGBColorSpace; tx.anisotropy = 16; const cara = new THREE.ShaderMaterial({ uniforms: { uMapa: { value: tx } }, vertexShader: `varying vec2 vUv; varying vec3 vN; void main() { vUv = uv; vN = normalMatrix * normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`, fragmentShader: `uniform sampler2D uMapa; varying vec2 vUv; varying vec3 vN; void main() { float d = max(dot(normalize(vN), normalize(vec3(-0.45, 0.75, 0.5))), 0.0); gl_FragColor = vec4(texture2D(uMapa, vUv).rgb * (0.75 * d + 0.42), 1.0); }` }), papel = M.solido({ color: 0xe6dcc6, rugosidad: 0.7 }), g = new THREE.Group(), geo = new THREE.BoxGeometry(0.92, 0.6, 0.035), c = new THREE.CatmullRomCurve3([[2.9, 2.2, 3.6], [2.1, 2.15, 4.3], [0.8, 1.75, 4.7], [-0.5, 1.2, 5.0], [-0.25, 0.75, 3.9], [0, 0.72, 2.6], [0, 0.6, 1.4]].map((p) => new V3(...p))), N = 5, lista = Array.from({ length: N }, () => { const e = new THREE.Mesh(geo, [papel, papel, papel, papel, cara, cara]); g.add(e); return e; });
    return { grupo: g, mover(t) { lista.forEach((e, i) => { const u = (t * 0.085 + i / N) % 1, q = c.getPointAt(u), d = Math.min(1, Math.max(0, (u - 0.5) / 0.22)), k = d * d * (3 - 2 * d); e.position.copy(q); e.position.y += 0.08 * Math.sin(t * 2 + i) * (1 - k); e.rotation.set(-0.2 + (0.35 * Math.sin(t * 1.4 + i * 2)) * (1 - k) - 1.25 * k, (0.5 * Math.sin(t + i * 1.7) + 0.2) * (1 - k), 0.35 * Math.sin(t * 1.1 + i) * (1 - k)); e.scale.setScalar(Math.min(1, u * 9) * (1 - 0.0 * k) + 0.0001); e.visible = u < 0.97; }); } };
  }

  const buzon = new THREE.Group(), puerta = crearPuerta(), bandera = crearBandera(), prado = crearPrado(), sobres = crearSobres(), conjunto = new THREE.Group(), grupo = new THREE.Group();
  buzon.add(crearCuerpo(), puerta, bandera, crearPoste(), sobres.grupo); buzon.position.set(0, 0.6, -1.1); prado.grupo.position.y = -2.65; conjunto.add(buzon, prado.grupo); conjunto.scale.setScalar(0.98);
  const halo = M.halo({ color: 0x8c3524, radio: 4.7, intensidad: 0.38 });
  grupo.add(halo, conjunto);
  escena.add(grupo);

  return {
    actualizar(t) {
      halo.material.uniforms.uT.value = t; prado.briznas.material.uniforms.uT.value = t; sobres.mover(t);
      puerta.rotation.x = 1.75 + 0.04 * Math.sin(t * 1.3); const u = (t * 0.085 * 5) % 1, k = Math.exp(-u * 5); bandera.rotation.x = -0.05 + 0.3 * k * Math.sin(u * 40);
      conjunto.rotation.y = -0.72 + 0.22 * Math.sin(t * 0.3);
    },
  };
}
