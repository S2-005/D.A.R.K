// BASE: impresora 3D trabajando: bastidor de aluminio, cabezal que recorre el contorno de la pieza, jarrón retorcido que
// crece capa a capa con la última todavía caliente, bobina que gira, tubo del filamento y pantalla con el progreso.
// Capas (cada una es una función):
//   radio           -> contorno de la pieza a cada altura y ángulo (el mismo en JS y en el shader).
//   crearBastidor   -> base, postes, marco superior, cama y tiras de luz.
//   crearPieza      -> pared con sus capas y tapa del corte con el relleno.
//   crearCabezal    -> carriles, travesaño y boquilla; devuelve las partes que se mueven.
//   crearBobina     -> carrete con el filamento enrollado.
//   crearPantalla   -> panel con la barra de avance.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const ALU = M.metal({ color: 0x7b8592, rugosidad: 0.26, patina: 0 }), NEGRO = M.solido({ color: 0x1a1d24, rugosidad: 0.3 }), ORO = M.metal({ color: 0xc98f35, rugosidad: 0.2 }), CAMA = -1.5, ALTO = 2.5;
  const VERT = `varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec2 vUv; void main() { vP = position; vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`;
  const RADIO = `float radio(float a, float y) { return (0.66 + 0.32 * sin(y * 4.3 + 0.4)) * (1.0 + 0.1 * cos(a * 7.0 + y * 6.0)); }`;
  const caja = (w, h, d, m, x, y, z, g) => { const c = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); c.position.set(x, y, z); g.add(c); return c; };

  function radio(a, y) { return (0.66 + 0.32 * Math.sin(y * 4.3 + 0.4)) * (1 + 0.1 * Math.cos(a * 7 + y * 6)); }

  function crearBastidor() {
    const g = new THREE.Group(), luz = new THREE.MeshBasicMaterial({ color: new THREE.Color(0.75, 1.0, 1.25) }), s = new THREE.Shape(), a = 1.95, b = 1.65, r = 0.2;
    s.moveTo(-a + r, -b); s.lineTo(a - r, -b); s.quadraticCurveTo(a, -b, a, -b + r); s.lineTo(a, b - r); s.quadraticCurveTo(a, b, a - r, b); s.lineTo(-a + r, b); s.quadraticCurveTo(-a, b, -a, b - r); s.lineTo(-a, -b + r); s.quadraticCurveTo(-a, -b, -a + r, -b);
    const base = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: 0.5, bevelEnabled: true, bevelThickness: 0.05, bevelSize: 0.05, bevelSegments: 4 }).rotateX(-Math.PI / 2), NEGRO); base.position.y = -2.3; g.add(base);
    for (const x of [1, -1]) for (const z of [1, -1]) { caja(0.17, 4.2, 0.17, ALU, x * 1.75, 0.3, z * 1.45, g); caja(0.24, 0.24, 0.24, NEGRO, x * 1.75, 2.42, z * 1.45, g); const p = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.2, 0.12, 24), NEGRO); p.position.set(x * 1.6, -2.4, z * 1.3); g.add(p); }
    for (const s1 of [1, -1]) { caja(3.4, 0.17, 0.17, ALU, 0, 2.42, s1 * 1.45, g); caja(0.17, 0.17, 2.8, ALU, s1 * 1.75, 2.42, 0, g); caja(3.2, 0.03, 0.05, luz, 0, 2.32, s1 * 1.42, g); }
    caja(2.5, 0.05, 2.3, NEGRO, 0, CAMA - 0.1, 0, g); caja(2.35, 0.05, 2.15, M.solido({ color: 0x23262e, rugosidad: 0.55, grano: 0.5, escala: 40 }), 0, CAMA - 0.03, 0, g);
    for (const x of [1, -1]) { const h = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 4, 16), ALU); h.position.set(x * 1.5, 0.3, -1.45); g.add(h); }
    return g;
  }

  function crearPieza() {
    const uniforms = { uH: { value: 0 }, uB: { value: new THREE.Vector2() } }, NA = 224, NY = 90, pos = [], ind = [], g = new THREE.Group();
    for (let j = 0; j <= NY; j++) for (let i = 0; i <= NA; i++) { const a = i / NA * Math.PI * 2 - Math.PI, y = j / NY, r = radio(a, y); pos.push(Math.cos(a) * r, y * ALTO, Math.sin(a) * r); }
    for (let j = 0; j < NY; j++) for (let i = 0; i < NA; i++) { const a = j * (NA + 1) + i, b = a + NA + 1; ind.push(a, b, a + 1, a + 1, b, b + 1); }
    const geo = new THREE.BufferGeometry(); geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); geo.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2)); geo.setIndex(ind); geo.computeVertexNormals();
    const pared = new THREE.Mesh(geo, new THREE.ShaderMaterial({ uniforms, vertexShader: VERT, side: THREE.DoubleSide, fragmentShader: `${M.estudioGLSL} uniform float uH; varying vec3 vP; varying vec3 vN; varying vec3 vV;
      void main() { float y = vP.y / ${ALTO.toFixed(2)}; if (y > uH) discard; vec3 v = normalize(vV), n = normalize(vN); if (dot(n, v) < 0.0) n = -n; float o = vP.y * 26.0, capa = abs(fract(o) - 0.5) * 2.0; n = normalize(n + vec3(0.0, 1.0, 0.0) * (fract(o) - 0.5) * 0.7 * smoothstep(9.0, 6.0, length(vV) * 0.55));
        float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), f = pow(1.0 - max(dot(n, v), 0.0), 3.0); vec3 tono = mix(vec3(0.02, 0.42, 0.5), vec3(0.42, 0.1, 0.6), smoothstep(0.0, 1.0, y)); vec3 c = tono * (1.5 * d + 0.4) * (0.72 + 0.28 * (1.0 - capa * capa)) + estudio(reflect(-v, n), 0.12) * (0.1 + 0.55 * f);
        c += vec3(1.8, 0.55, 0.1) * exp(-(uH - y) * 42.0) * 0.9; gl_FragColor = vec4(c, 1.0); }` }));
    const corte = new THREE.Mesh(new THREE.CircleGeometry(1.15, 96).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({ uniforms, vertexShader: VERT, fragmentShader: `${RADIO} uniform float uH; uniform vec2 uB; varying vec3 vP;
      void main() { float r = length(vP.xz), R = radio(atan(vP.z, vP.x), uH); if (r > R) discard; vec2 q = vec2(vP.x + vP.z, vP.x - vP.z) * 5.0; float malla = max(smoothstep(0.3, 0.42, abs(fract(q.x) - 0.5)), smoothstep(0.3, 0.42, abs(fract(q.y) - 0.5))), borde = smoothstep(R - 0.09, R - 0.06, r), calor = exp(-length(vP.xz - uB) * 3.2);
        vec3 tono = mix(vec3(0.03, 0.5, 0.6), vec3(0.5, 0.14, 0.7), uH); gl_FragColor = vec4(tono * (0.08 + 0.55 * max(malla, borde)) + vec3(1.7, 0.55, 0.1) * max(malla, borde) * calor, 1.0); }` }));
    g.add(pared, corte); g.position.y = CAMA; return { grupo: g, corte, uniforms };
  }

  function crearCabezal() {
    const alto = new THREE.Group(), puente = new THREE.Group(), carro = new THREE.Group(), hot = new THREE.MeshBasicMaterial({ color: new THREE.Color(2.2, 0.9, 0.25) });
    for (const s of [1, -1]) { const r = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 2.8, 14).rotateX(Math.PI / 2), ALU); r.position.x = s * 1.6; alto.add(r); caja(0.26, 0.2, 0.3, NEGRO, s * 1.6, 0, 0, puente); caja(0.2, 0.16, 0.2, NEGRO, s * 1.68, 0, 1.38, alto); caja(0.2, 0.16, 0.2, NEGRO, s * 1.68, 0, -1.38, alto); const b = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 3.1, 14).rotateZ(Math.PI / 2), ALU); b.position.z = s * 0.09; puente.add(b); }
    caja(0.52, 0.46, 0.4, NEGRO, 0, 0.02, 0.02, carro); const v = new THREE.Mesh(new THREE.TorusGeometry(0.15, 0.02, 10, 40), ALU); v.position.set(0, 0.03, 0.23); carro.add(v);
    const aspas = new THREE.Group(); for (let i = 0; i < 7; i++) { const a = new THREE.Mesh(new THREE.BoxGeometry(0.045, 0.12, 0.012), ALU); a.position.y = 0.075; const e = new THREE.Group(); e.rotation.z = i / 7 * 6.283; e.add(a); aspas.add(e); } aspas.position.set(0, 0.03, 0.235); carro.add(aspas);
    caja(0.26, 0.14, 0.22, ORO, 0, -0.27, 0, carro); const boca = new THREE.Mesh(new THREE.ConeGeometry(0.09, 0.15, 24).rotateX(Math.PI), ORO); boca.position.y = -0.41; const punta = new THREE.Mesh(new THREE.SphereGeometry(0.03, 14, 10), hot); punta.position.y = -0.48; carro.add(boca, punta);
    puente.add(carro); alto.add(puente); return { alto, puente, carro, aspas };
  }

  function crearBobina() {
    const g = new THREE.Group(), hilo = M.solido({ color: 0x1597a8, rugosidad: 0.25 }), eje = (r, h, m, x) => { const c = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 64).rotateZ(Math.PI / 2), m); c.position.x = x; g.add(c); };
    eje(0.7, 0.05, NEGRO, -0.24); eje(0.7, 0.05, NEGRO, 0.24); eje(0.12, 0.7, ALU, -0.05); const vueltas = new THREE.InstancedMesh(new THREE.TorusGeometry(0.52, 0.035, 8, 60).rotateY(Math.PI / 2), hilo, 7), o = new THREE.Object3D(); for (let i = 0; i < 7; i++) { o.position.x = -0.19 + i * 0.063; o.updateMatrix(); vueltas.setMatrixAt(i, o.matrix); } g.add(vueltas); eje(0.51, 0.44, hilo, 0);
    for (let i = 0; i < 5; i++) { const a = i / 5 * 6.283, d = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 0.012, 24).rotateZ(Math.PI / 2), ALU); d.position.set(0.268, Math.cos(a) * 0.4, Math.sin(a) * 0.4); g.add(d); }
    g.position.set(2.25, 1.0, -0.2); return g;
  }

  function crearPantalla(uH) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(1.3, 0.36), new THREE.ShaderMaterial({ uniforms: { uH, uT: { value: 0 } }, vertexShader: VERT, fragmentShader: `uniform float uH; uniform float uT; varying vec2 vUv; void main() { vec2 p = vUv * vec2(3.6, 1.0); vec3 c = vec3(0.01, 0.03, 0.05); float b = step(0.25, p.x) * step(p.x, 3.35) * step(0.2, p.y) * step(p.y, 0.4); c = mix(c, mix(vec3(0.03, 0.1, 0.13), vec3(0.1, 1.2, 1.4), step((p.x - 0.25) / 3.1, uH)), b); float i = floor(p.x * 6.0), o = 0.62 + 0.16 * sin(p.x * 5.0 - uT * 3.0); c += vec3(1.3, 0.5, 0.1) * smoothstep(0.05, 0.0, abs(p.y - o)) * step(0.25, p.x) * step(p.x, 3.35); gl_FragColor = vec4(c, 1.0); }` }));
    m.position.set(0, -2.05, 1.705); return m;
  }

  const impresora = new THREE.Group(), pieza = crearPieza(), cabezal = crearCabezal(), bobina = crearBobina(), pantalla = crearPantalla(pieza.uniforms.uH), tubo = new THREE.Mesh(new THREE.BufferGeometry(), M.solido({ color: 0xd8dde4, rugosidad: 0.3 })), grupo = new THREE.Group();
  impresora.add(crearBastidor(), pieza.grupo, cabezal.alto, bobina, pantalla, tubo);
  impresora.position.set(-0.15, -0.05, 0); impresora.scale.setScalar(1.05);
  const halo = M.halo({ color: 0x1f7f9c, radio: 4.6, intensidad: 0.4 });
  grupo.add(halo, impresora);
  escena.add(grupo);

  return {
    actualizar(t) {
      const s = (t + 8.5) % 20, h = Math.max(0.02, Math.min(1, s / 15)), fin = Math.min(1, Math.max(0, (s - 15) / 1.2)), fuera = Math.min(1, Math.max(0, (s - 18.5) / 1.4)), a = -s * 2.6, r = radio(a, h) - 0.04, x = Math.cos(a) * r * (1 - fin) - 1.1 * fin, z = Math.sin(a) * r * (1 - fin) - 0.9 * fin;
      pieza.uniforms.uH.value = h; pieza.uniforms.uB.value.set(x, z); pieza.corte.position.y = h * ALTO + 0.002; pieza.grupo.scale.setScalar(Math.max(0.001, 1 - fuera * fuera));
      const y = CAMA + h * ALTO + 0.5 + 0.35 * fin - (h * ALTO + 0.35) * fuera; cabezal.alto.position.y = y; cabezal.puente.position.z = z; cabezal.carro.position.x = x; cabezal.aspas.rotation.z = t * 18;
      const V3 = THREE.Vector3; tubo.geometry.dispose(); tubo.geometry = new THREE.TubeGeometry(new THREE.CubicBezierCurve3(new V3(2.25, 1.6, -0.35), new V3(2.1, 3.0, -0.4), new V3(x + 0.1, 3.0, z), new V3(x, y + 0.22, z)), 30, 0.028, 7);
      bobina.rotation.x = -s * 0.5 * (1 - fin); pantalla.material.uniforms.uT.value = t; halo.material.uniforms.uT.value = t;
      impresora.rotation.y = -0.45 + 0.28 * Math.sin(t * 0.28);
    },
  };
}
