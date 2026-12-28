// BASE: la nube informática: nube hecha de cientos de cubos de cristal por los que corren pulsos, tres bases de datos
// debajo y haces por los que suben y bajan paquetes de información.
// Capas (cada una es una función):
//   crearNube      -> cubos sobre la superficie de una nube de esferas.
//   crearBases     -> tres cilindros de discos apilados con anillos de luz.
//   crearHaces     -> columnas tenues con corriente.
//   crearPaquetes  -> cubos que viajan; devuelve la función que los mueve.
//   crearSuelo     -> rejilla circular bajo las bases.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 71;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const o = new THREE.Object3D(), uT = { value: 0 }, SITIOS = [[-1.65, 0.1], [0, 0.55], [1.65, 0.1]], PISO = -2.55, TECHO = -1.05;
  const VERT = `attribute float aFase; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec3 vO; varying float vF; void main() { mat4 m = modelViewMatrix; vP = position; vO = position; vF = 0.0;
    #ifdef USE_INSTANCING
      m = m * instanceMatrix; vO = (instanceMatrix * vec4(position, 1.0)).xyz; vF = aFase;
    #endif
    vN = mat3(m) * normal; vec4 mv = m * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`;

  function crearNube() {
    const BOLAS = [[0, 0.35, 0, 1.25], [-1.25, -0.05, 0.1, 0.95], [1.3, 0.02, 0, 1.0], [-2.1, -0.38, 0, 0.62], [2.15, -0.36, 0.05, 0.64], [-0.62, 0.75, -0.2, 0.85], [0.85, 0.72, -0.1, 0.8], [0.3, -0.2, 0.75, 0.8], [-0.7, -0.25, 0.65, 0.72]], G = 0.17, SUELO = -0.72, celdas = [];
    const dentro = (x, y, z) => y > SUELO && BOLAS.some(([a, b, c, r]) => (x - a) ** 2 + (y - b) ** 2 + (z - c) ** 2 < r * r);
    for (let x = -17; x <= 17; x++) for (let y = -5; y <= 11; y++) for (let z = -8; z <= 9; z++) { const p = [x * G, y * G, z * G]; if (!dentro(...p)) continue; if ([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]].every(([a, b, c]) => dentro(p[0] + a * G, p[1] + b * G, p[2] + c * G))) continue; celdas.push(p); }
    const geo = new THREE.BoxGeometry(G * 0.9, G * 0.9, G * 0.9); geo.setAttribute("aFase", new THREE.InstancedBufferAttribute(new Float32Array(celdas.map(azar)), 1));
    const m = new THREE.InstancedMesh(geo, new THREE.ShaderMaterial({ uniforms: { uT }, vertexShader: VERT, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec3 vO; varying float vF;
      void main() { vec3 n = normalize(vN), v = normalize(vV); vec3 a = abs(vP) / ${(G * 0.45).toFixed(4)}; float mx = max(a.x, max(a.y, a.z)), mn = min(a.x, min(a.y, a.z)), md = a.x + a.y + a.z - mx - mn, filo = smoothstep(0.8, 0.97, md), d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), alto = smoothstep(-0.8, 1.5, vO.y);
        vec3 c = mix(vec3(0.02, 0.14, 0.4), vec3(0.62, 0.8, 0.95), alto) * (0.95 * d + 0.28) + estudio(reflect(-v, n), 0.12) * 0.22; float corriente = pow(max(0.0, 1.0 - abs(snoise(vec3(vO * 0.75 + vec3(0.0, -uT * 0.35, uT * 0.1))))), 9.0), chispa = step(0.93, fract(vF * 17.0 + uT * 0.22)) ;
        c += vec3(0.05, 0.75, 1.4) * (corriente * (0.45 + 0.7 * filo) + chispa * 0.9) + vec3(0.1, 0.6, 1.0) * filo * 0.16 + vec3(0.05, 0.5, 1.0) * exp(-(vO.y + 0.75) * 5.0) * 0.55; gl_FragColor = vec4(c, 1.0); }` }), celdas.length);
    celdas.forEach((p, i) => { o.position.set(...p); o.updateMatrix(); m.setMatrixAt(i, o.matrix); }); m.frustumCulled = false; const g = new THREE.Group(); g.add(m); g.position.y = 0.55; return g;
  }

  function crearBases() {
    const g = new THREE.Group(), CUERPO = M.metal({ color: 0x3a4658, rugosidad: 0.25 }), perfil = [[0, 0], [0.56, 0], [0.6, 0.03], [0.6, 0.24], [0.56, 0.27], [0, 0.27]].map(([x, y]) => new THREE.Vector2(x, y)), disco = new THREE.LatheGeometry(perfil, 72), luces = [];
    for (const [x, z] of SITIOS) for (let i = 0; i < 3; i++) { const d = new THREE.Mesh(disco, CUERPO), l = new THREE.MeshBasicMaterial({ color: 0x33bbff }), a = new THREE.Mesh(new THREE.CylinderGeometry(0.565, 0.565, 0.06, 64), l); d.position.set(x, PISO + i * 0.32, z); a.position.set(x, PISO + 0.295 + i * 0.32, z); g.add(d, a); luces.push(l); for (let k = 0; k < 3; k++) { const p = new THREE.Mesh(new THREE.SphereGeometry(0.026, 12, 8), l), an = Math.PI / 2 - 0.25 + k * 0.17; p.position.set(x + Math.cos(an) * 0.605, PISO + 0.135 + i * 0.32, z + Math.sin(an) * 0.605); g.add(p); } }
    return { grupo: g, luces };
  }

  function crearHaces() {
    const g = new THREE.Group(), m = new THREE.ShaderMaterial({ uniforms: { uT }, vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `uniform float uT; varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { float c = pow(abs(dot(normalize(vN), normalize(vV))), 2.0), r = smoothstep(0.7, 1.0, sin(vUv.x * 80.0)) * smoothstep(0.55, 1.0, fract(vUv.y * 2.0 - uT * 0.6 + floor(vUv.x * 12.7) * 0.37)); gl_FragColor = vec4(vec3(0.05, 0.5, 1.0) * (c * 0.16 + r * 0.55) * smoothstep(0.0, 0.1, vUv.y) * smoothstep(1.0, 0.85, vUv.y), 1.0); }`, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide });
    for (const [x, z] of SITIOS) { const h = TECHO + 1.05 - PISO, c = new THREE.Mesh(new THREE.CylinderGeometry(0.4, 0.4, h, 48, 1, true), m); c.position.set(x, PISO + 0.95 + (h - 0.95) / 2, z); c.scale.y = (h - 0.95) / h; g.add(c); } return g;
  }

  function crearPaquetes() {
    const N = 48, datos = Array.from({ length: N }, (_, i) => ({ s: SITIOS[i % 3], a: azar() * 6.283, r: 0.08 + azar() * 0.24, v: 0.16 + azar() * 0.16, f: azar(), sube: azar() > 0.45 })), malla = (color, lista) => { const m = new THREE.InstancedMesh(new THREE.BoxGeometry(0.1, 0.1, 0.1), new THREE.MeshBasicMaterial({ color }), lista.length); m.frustumCulled = false; return [m, lista]; }, dos = [malla(new THREE.Color(0.2, 1.3, 2.0), datos.filter((d) => d.sube)), malla(new THREE.Color(2.0, 0.85, 0.2), datos.filter((d) => !d.sube))], g = new THREE.Group(); g.add(dos[0][0], dos[1][0]);
    return { grupo: g, mover(t) { for (const [m, l] of dos) { l.forEach((d, i) => { const u = (t * d.v + d.f) % 1, k = d.sube ? u : 1 - u, e = Math.min(1, Math.min(u, 1 - u) * 8); o.position.set(d.s[0] + Math.cos(d.a) * d.r, PISO + 0.98 + k * 1.5, d.s[1] + Math.sin(d.a) * d.r); o.rotation.set(t * 1.5 + d.a, t + d.a, 0); o.scale.setScalar(Math.max(0.01, e)); o.updateMatrix(); m.setMatrixAt(i, o.matrix); }); m.instanceMatrix.needsUpdate = true; } o.rotation.set(0, 0, 0); o.scale.setScalar(1); } };
  }

  function crearSuelo() {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(7.6, 7.6).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({ uniforms: { uT }, vertexShader: `varying vec2 vC; void main() { vC = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`, fragmentShader: `uniform float uT; varying vec2 vC; void main() { float r = length(vC); vec2 q = abs(fract(vC * 2.4) - 0.5), w = fwidth(vC * 2.4) + 0.015; float l = max(smoothstep(0.5 - w.x, 0.5, q.x), smoothstep(0.5 - w.y, 0.5, q.y)), o = exp(-pow(fract(r * 0.3 - uT * 0.22) * 6.0 - 3.0, 2.0) * 1.5); gl_FragColor = vec4(vec3(0.04, 0.4, 0.8) * (l * (0.16 + 0.5 * o)) * smoothstep(3.7, 1.2, r), 1.0); }`, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
    m.position.y = PISO - 0.01; return m;
  }

  const nube = crearNube(), bases = crearBases(), paquetes = crearPaquetes(), sistema = new THREE.Group(), grupo = new THREE.Group();
  sistema.add(nube, bases.grupo, crearHaces(), paquetes.grupo, crearSuelo()); sistema.position.y = 0.45;
  const halo = M.halo({ color: 0x1b62b8, radio: 4.7, intensidad: 0.42 });
  grupo.add(halo, sistema);
  escena.add(grupo);

  return {
    actualizar(t) {
      uT.value = t; halo.material.uniforms.uT.value = t; paquetes.mover(t);
      nube.position.y = 0.55 + 0.06 * Math.sin(t * 0.7); sistema.rotation.y = 0.34 * Math.sin(t * 0.28);
      bases.luces.forEach((l, i) => { const k = 0.45 + 0.75 * Math.max(0, Math.sin(t * 2.6 - (i % 3) * 0.8 + Math.floor(i / 3) * 1.7)) ** 2; l.color.setRGB(0.1 * k, 0.8 * k, 1.6 * k); });
    },
  };
}
