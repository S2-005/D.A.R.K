// BASE: router wifi: carcasa negra facetada con rejilla, cuatro antenas que se orientan, luces de estado, puertos detrás
// y la señal hecha visible: arcos que suben y cúpulas de energía que se expanden.
// Capas (cada una es una función):
//   contorno      -> planta de la carcasa con esquinas cortadas.
//   crearCarcasa  -> cuerpo, tapa facetada, rejillas, filo de luz y leds.
//   crearAntenas  -> cuatro palas articuladas; devuelve sus ejes.
//   crearSenal    -> los tres arcos del wifi, encendidos en secuencia.
//   crearOndas    -> cúpulas y anillos que se alejan.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const NEGRO = M.solido({ color: 0x1c1f26, rugosidad: 0.24 }), MATE = M.solido({ color: 0x0c0e12, rugosidad: 0.6 }), METAL = M.metal({ color: 0x9aa3ae, rugosidad: 0.16 }), o = new THREE.Object3D(), BASE = -1.75;
  const aditivo = (uniforms, vertexShader, fragmentShader, extra = {}) => new THREE.ShaderMaterial({ uniforms, vertexShader, fragmentShader, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, ...extra });

  function contorno(a, b, c) { const s = new THREE.Shape(); s.moveTo(-a + c, -b); s.lineTo(a - c, -b); s.lineTo(a, -b + c); s.lineTo(a, b - c * 0.6); s.lineTo(a - c * 0.6, b); s.lineTo(-a + c * 0.6, b); s.lineTo(-a, b - c * 0.6); s.lineTo(-a, -b + c); s.closePath(); return s; }

  function crearCarcasa() {
    const g = new THREE.Group(), losa = (a, b, c, alto, bisel, m, y) => { const e = new THREE.Mesh(new THREE.ExtrudeGeometry(contorno(a, b, c), { depth: alto, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 4 }).rotateX(-Math.PI / 2), m); e.position.y = y; g.add(e); return e; }, luz = new THREE.MeshBasicMaterial({ color: 0x33ccff }), leds = [];
    losa(2.2, 1.28, 0.5, 0.16, 0.06, MATE, 0.06); losa(2.265, 1.345, 0.52, 0.018, 0.004, luz, 0.3); losa(2.2, 1.28, 0.5, 0.12, 0.08, NEGRO, 0.4); losa(1.5, 0.82, 0.34, 0.02, 0.09, NEGRO, 0.62);
    for (const s of [1, -1]) { const m = new THREE.InstancedMesh(new THREE.CapsuleGeometry(0.022, 0.5, 4, 10).rotateX(Math.PI / 2), MATE, 9); for (let i = 0; i < 9; i++) { o.position.set(s * (1.72 + (i % 9) * 0.058), 0.607, 0.05 - i * 0.012); o.updateMatrix(); m.setMatrixAt(i, o.matrix); } g.add(m); }
    for (let i = 0; i < 6; i++) { const m = new THREE.MeshBasicMaterial({ color: 0 }), l = new THREE.Mesh(new THREE.CapsuleGeometry(0.028, 0.1, 6, 14).rotateZ(Math.PI / 2), m); l.position.set(-0.75 + i * 0.3, 0.2, 1.345); g.add(l); leds.push(m); }
    for (let i = 0; i < 5; i++) { const p = new THREE.Mesh(new THREE.BoxGeometry(0.27, 0.17, 0.05), i ? MATE : METAL); p.position.set(-0.9 + i * 0.42, 0.16, -1.34); g.add(p); } for (const x of [1.7, -1.7]) for (const z of [0.8, -0.8]) { const p = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.17, 0.07, 28), MATE); p.position.set(x, 0, z); g.add(p); }
    return { grupo: g, luz, leds };
  }

  function crearAntenas() {
    const g = new THREE.Group(), ejes = [], s = new THREE.Shape(); s.moveTo(-0.1, 0); s.lineTo(0.1, 0); s.lineTo(0.17, 0.5); s.lineTo(0.17, 2.0); s.quadraticCurveTo(0.17, 2.2, 0, 2.22); s.quadraticCurveTo(-0.17, 2.2, -0.17, 2.0); s.lineTo(-0.17, 0.5); s.closePath();
    const pala = new THREE.ExtrudeGeometry(s, { depth: 0.05, bevelEnabled: true, bevelThickness: 0.035, bevelSize: 0.03, bevelSegments: 5, curveSegments: 16 }).translate(0, 0.12, -0.025), nervio = new THREE.BoxGeometry(0.02, 1.35, 0.13), punta = new THREE.MeshBasicMaterial({ color: 0x33ccff });
    for (const [x, z, giro] of [[-1.95, -1.05, 0.3], [-0.68, -1.36, 0.1], [0.68, -1.36, -0.1], [1.95, -1.05, -0.3]]) { const base = new THREE.Group(), eje = new THREE.Group(); base.add(new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.15, 0.22, 36), METAL)); const b = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.26, 32).rotateX(Math.PI / 2), MATE); b.position.y = 0.17; base.add(b); eje.position.y = 0.14; const n = new THREE.Mesh(nervio, MATE); n.position.y = 1.35; const p = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.022, 0.135), punta); p.position.y = 2.06; eje.add(new THREE.Mesh(pala, NEGRO), n, p); base.add(eje); base.position.set(x, 0.62, z); g.add(base); ejes.push([eje, giro]); }
    return { grupo: g, ejes, punta };
  }

  function crearSenal() {
    const g = new THREE.Group(), partes = [], VERT = `varying vec3 vN; varying vec3 vV; varying vec2 vUv; void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, FRAG = `uniform float uK; varying vec3 vN; varying vec3 vV; void main() { float n = max(dot(normalize(vN), normalize(vV)), 0.0); gl_FragColor = vec4((vec3(0.08, 0.6, 1.2) * (0.35 + 0.9 * pow(1.0 - n, 1.5)) + vec3(0.55, 0.9, 1.1) * pow(n, 6.0) * 0.6) * uK, 1.0); }`;
    [0, 0.55, 1.0, 1.45].forEach((r, i) => { const m = aditivo({ uK: { value: 1 } }, VERT, FRAG), geo = i ? new THREE.TorusGeometry(r, 0.085, 24, 100, Math.PI / 2).rotateZ(Math.PI / 4) : new THREE.SphereGeometry(0.15, 40, 28); g.add(new THREE.Mesh(geo, m)); if (i) for (const a of [Math.PI / 4, Math.PI * 0.75]) { const t = new THREE.Mesh(new THREE.SphereGeometry(0.085, 24, 16), m); t.position.set(Math.cos(a) * r, Math.sin(a) * r, 0); g.add(t); } partes.push(m); });
    g.position.set(0, 1.3, 0.1);
    return { grupo: g, partes };
  }

  function crearOndas() {
    const g = new THREE.Group(), cupulas = [], suelo = aditivo({ uT: { value: 0 } }, `varying vec2 vXY; void main() { vXY = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`, `uniform float uT; varying vec2 vXY; void main() { float r = length(vXY), x = fract(r * 0.62 - uT * 0.32); gl_FragColor = vec4(vec3(0.05, 0.42, 0.85) * (exp(-x * 9.0) + exp(-(1.0 - x) * 40.0)) * smoothstep(4.0, 1.5, r) * 0.42, 1.0); }`), s = new THREE.Mesh(new THREE.PlaneGeometry(8.2, 8.2), suelo); s.rotation.x = -Math.PI / 2; s.position.y = -0.04; g.add(s);
    for (let i = 0; i < 3; i++) { const m = aditivo({ uK: { value: 0 } }, `varying vec3 vN; varying vec3 vV; varying vec3 vP; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, `uniform float uK; varying vec3 vN; varying vec3 vV; varying vec3 vP; void main() { float f = 1.0 - abs(dot(normalize(vN), normalize(vV))); vec2 h = vec2(atan(vP.z, vP.x) * 9.0, vP.y * 11.0); float red = smoothstep(0.46, 0.5, max(abs(fract(h.x) - 0.5), abs(fract(h.y) - 0.5))); gl_FragColor = vec4(vec3(0.07, 0.5, 1.0) * (pow(f, 3.5) * 0.9 + red * 0.06) * uK * smoothstep(0.0, 0.25, vP.y), 1.0); }`, { side: THREE.DoubleSide }), c = new THREE.Mesh(new THREE.SphereGeometry(1, 72, 36, 0, Math.PI * 2, 0, Math.PI / 2), m); g.add(c); cupulas.push([c, m, i / 3]); }
    return { grupo: g, cupulas, suelo };
  }

  const carcasa = crearCarcasa(), antenas = crearAntenas(), senal = crearSenal(), ondas = crearOndas(), router = new THREE.Group(), equipo = new THREE.Group(), grupo = new THREE.Group();
  equipo.add(carcasa.grupo, antenas.grupo);
  router.add(ondas.grupo, equipo, senal.grupo); router.position.y = BASE;
  const halo = M.halo({ color: 0x1c6fb4, radio: 4.8, intensidad: 0.4 });
  grupo.add(halo, router);
  escena.add(grupo);

  return {
    actualizar(t) {
      halo.material.uniforms.uT.value = t; ondas.suelo.uniforms.uT.value = t;
      senal.partes.forEach((m, i) => { const x = (t * 0.75) % 1.9 - i * 0.22; m.uniforms.uK.value = 0.4 + 0.95 * (x > 0 ? Math.exp(-x * 1.7) : 0); });
      ondas.cupulas.forEach(([c, m, f]) => { const u = (t * 0.2 + f) % 1; c.scale.setScalar(0.6 + 3.0 * u); m.uniforms.uK.value = Math.sin(Math.PI * u) ** 1.4 * 0.75; });
      antenas.ejes.forEach(([e, g], i) => { e.rotation.z = g + 0.07 * Math.sin(t * 0.6 + i * 1.3); });
      const k = 0.75 + 0.35 * Math.sin(t * 2.1); carcasa.luz.color.setRGB(0.1 * k, 0.85 * k, 1.6 * k); antenas.punta.color.copy(carcasa.luz.color);
      carcasa.leds.forEach((m, i) => { const e = i < 2 || Math.sin(t * (4 + i * 2.7) + i * 3) > -0.1 ? 1 : 0.1; m.color.setRGB(i === 5 ? 1.8 * e : 0.12 * e, (i === 5 ? 0.8 : 1.8) * e, (i === 5 ? 0.1 : 0.6) * e); });
      equipo.rotation.y = 0.32 * Math.sin(t * 0.3); senal.grupo.rotation.y = 0.2 * Math.sin(t * 0.3); senal.grupo.position.y = 1.3 + 0.05 * Math.sin(t * 1.1);
    },
  };
}
