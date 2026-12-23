// BASE: brújula de marino en latón: bisel estriado, limbo grabado con los grados, rosa de los vientos de dieciséis
// puntas con flor de lis, aguja facetada que oscila y se asienta (y da sombra sobre el papel), cristal y cadena.
// Capas (cada una es una función):
//   torneado      -> perfil [radio, y] suavizado y girado; `estrias` talla el canto.
//   dibujarEsfera -> lienzo con los grados, los rumbos y la rosa.
//   crearEsfera   -> papel iluminado, con la sombra del bisel y la de la aguja.
//   crearCaja     -> cuerpo, bisel estriado, corona y argolla.
//   crearCadena   -> eslabones que salen de la argolla.
//   crearAguja    -> dos rombos facetados sobre su pivote.
//   crearCristal  -> cúpula de vidrio.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const LATON = M.metal({ color: 0xd9a54e, rugosidad: 0.15, patina: 0.14 }), VIEJO = M.metal({ color: 0xa8752f, rugosidad: 0.3, patina: 0.35 });
  const R = 1.72;

  function torneado(perfil, material, estrias = null) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(200).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    const g = new THREE.LatheGeometry(pts, estrias ? estrias.n * 8 : 160), p = g.attributes.position;
    if (estrias) {
      for (let i = 0; i < p.count; i++) {
        const r = Math.hypot(p.getX(i), p.getZ(i)), k = Math.min(1, Math.max(0, (r - estrias.desde) / 0.05)), f = 1 + 0.0055 * k * Math.cos(Math.atan2(p.getZ(i), p.getX(i)) * estrias.n);
        p.setX(i, p.getX(i) * f); p.setZ(i, p.getZ(i) * f);
      }
      g.computeVertexNormals();
    }
    return new THREE.Mesh(g, material);
  }

  function dibujarEsfera() {
    const T = 1600, c = document.createElement("canvas");
    c.width = c.height = T;
    const g = c.getContext("2d"), m = T / 2, TINTA = "#241a10", ROJO = "#a3241a", ORO = "#a87c2e", FUENTE = "Georgia, 'Times New Roman', serif";
    const fondo = g.createRadialGradient(m, m, 60, m, m, m);
    fondo.addColorStop(0, "#f3e6c4"); fondo.addColorStop(0.75, "#e6d3a4"); fondo.addColorStop(1, "#c4a56a");
    g.fillStyle = fondo; g.fillRect(0, 0, T, T);
    let s = 7;
    const azar = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
    for (let i = 0; i < 5000; i++) { g.fillStyle = `rgba(90,55,20,${0.06 * azar()})`; g.fillRect(azar() * T, azar() * T, 1 + azar() * 8, 1 + azar() * 2); }
    g.translate(m, m); g.textAlign = "center"; g.textBaseline = "middle";
    const aro = (r, w, col = TINTA) => { g.strokeStyle = col; g.lineWidth = w; g.beginPath(); g.arc(0, 0, r, 0, 7); g.stroke(); };
    const enAngulo = (grados, f) => { g.save(); g.rotate(grados * Math.PI / 180); f(); g.restore(); };
    aro(782, 5); aro(718, 3); aro(612, 3); aro(600, 7, ORO); aro(588, 2); aro(300, 2); aro(290, 5, ORO);
    for (let d = 0; d < 360; d++) enAngulo(d, () => { g.fillStyle = TINTA; if (d % 2 === 0) g.fillRect(-7, -780, 14, 9); const l = d % 10 === 0 ? 62 : d % 5 === 0 ? 46 : 26; g.fillRect(d % 10 === 0 ? -2.5 : -1.2, -780, d % 10 === 0 ? 5 : 2.4, l); });
    g.font = `44px ${FUENTE}`;
    for (let d = 0; d < 360; d += 15) enAngulo(d, () => { g.fillStyle = d % 90 === 0 ? ROJO : TINTA; g.fillText(String(d), 0, -664); });
    // Rosa: de las puntas menores a las mayores, cada una mitad clara y mitad oscura.
    const punta = (grados, largo, ancho, claro, oscuro) => enAngulo(grados, () => {
      for (const [l, col] of [[1, claro], [-1, oscuro]]) { g.fillStyle = col; g.beginPath(); g.moveTo(0, -largo); g.lineTo(l * ancho, -ancho * 1.25); g.lineTo(0, 0); g.closePath(); g.fill(); g.strokeStyle = TINTA; g.lineWidth = 2; g.stroke(); }
    });
    for (let i = 0; i < 8; i++) punta(i * 45 + 22.5, 350, 38, "#e9d7a8", "#8a6a34");
    for (let i = 0; i < 4; i++) punta(i * 90 + 45, 450, 60, "#e3c47c", ORO);
    for (let i = 0; i < 4; i++) punta(i * 90, 490, 72, i ? "#6f5a3a" : "#d8543f", i ? TINTA : ROJO);
    [["N", 0], ["E", 90], ["S", 180], ["O", 270]].forEach(([t, a]) => enAngulo(a, () => { g.fillStyle = a ? TINTA : ROJO; g.font = `bold 92px ${FUENTE}`; g.fillText(t, 0, -540); }));
    [["NE", 45], ["SE", 135], ["SO", 225], ["NO", 315]].forEach(([t, a]) => enAngulo(a, () => { g.fillStyle = TINTA; g.font = `54px ${FUENTE}`; g.fillText(t, 0, -520); }));
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 16;
    return t;
  }

  function crearEsfera() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uTex: { value: dibujarEsfera() }, uAguja: { value: 0 } },
      vertexShader: `varying vec2 vXY; varying vec2 vUv; varying vec3 vN; void main() { vXY = vec2(position.x, -position.z); vUv = uv; vN = normalMatrix * normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform sampler2D uTex; uniform float uAguja; varying vec2 vXY; varying vec2 vUv; varying vec3 vN;
        void main() {
          vec3 c = texture2D(uTex, vUv).rgb;
          float l = max((dot(normalize(vN), normalize(vec3(-0.45, 0.75, 0.5))) + 0.3) / 1.3, 0.0);
          vec2 p = vXY - vec2(0.07, -0.09), q = vec2(cos(uAguja) * p.x + sin(uAguja) * p.y, -sin(uAguja) * p.x + cos(uAguja) * p.y);
          float ancho = 0.13 * (1.0 - min(abs(q.y) / 1.36, 1.0)), sombra = smoothstep(0.05, -0.03, abs(q.x) - ancho) * step(abs(q.y), 1.4);
          float bisel = smoothstep(${(R - 0.02).toFixed(2)}, ${(R - 0.4).toFixed(2)}, length(vXY - vec2(0.1, -0.13)));                     // el bisel tapa la luz
          gl_FragColor = vec4(c * (vec3(1.18, 1.1, 0.98) * l + 0.1) * (1.0 - 0.55 * sombra) * mix(0.32, 1.0, bisel), 1.0);
        }`,
    });
    const malla = new THREE.Mesh(new THREE.CircleGeometry(R, 128).rotateX(-Math.PI / 2), material);
    malla.position.y = 0.0;
    return malla;
  }

  function crearCaja() {
    const grupo = new THREE.Group();
    grupo.add(torneado([[0, -0.42], [1.3, -0.42], [1.62, -0.38], [1.86, -0.27], [1.95, -0.1], [1.96, 0.02], [1.92, 0.08], [1.9, 0.12]], LATON));
    grupo.add(torneado([[1.9, 0.1], [2.02, 0.11], [2.05, 0.14], [2.06, 0.24], [2.05, 0.33], [2.01, 0.37], [1.94, 0.39], [1.9, 0.38]], LATON, { n: 130, desde: 1.98 }));
    grupo.add(torneado([[1.93, 0.38], [1.88, 0.41], [1.84, 0.38], [1.8, 0.3], [1.76, 0.14], [1.73, 0.06], [1.7, 0.0]], LATON));
    const eje = (g) => g.rotateX(Math.PI / 2);
    const poner = (g, m, z) => { const p = new THREE.Mesh(g, m); p.position.set(0, 0.06, z); grupo.add(p); };
    poner(eje(new THREE.CylinderGeometry(0.17, 0.24, 0.24, 48)), LATON, -2.08);
    const corona = new THREE.CylinderGeometry(0.2, 0.2, 0.24, 192, 1), p = corona.attributes.position;
    for (let i = 0; i < p.count; i++) { const f = Math.hypot(p.getX(i), p.getZ(i)) > 0.1 ? 1 + 0.05 * Math.cos(Math.atan2(p.getZ(i), p.getX(i)) * 24) : 1; p.setX(i, p.getX(i) * f); p.setZ(i, p.getZ(i) * f); }
    corona.computeVertexNormals();
    poner(eje(corona), LATON, -2.3);
    poner(new THREE.SphereGeometry(0.13, 28, 18).scale(1, 1, 0.7), LATON, -2.45);
    poner(new THREE.TorusGeometry(0.36, 0.05, 18, 64).rotateX(Math.PI / 2 - 0.35), LATON, -2.72);
    return grupo;
  }

  function crearCadena() {
    const curva = new THREE.CatmullRomCurve3([[0.1, 0.12, -3.02], [0.62, 0.0, -3.12], [1.4, -0.2, -2.85], [2.1, -0.34, -2.25], [2.5, -0.4, -1.4], [2.42, -0.42, -0.5], [2.62, -0.42, 0.35], [2.95, -0.44, 0.95]].map((q) => new THREE.Vector3(...q)));
    const N = 38, malla = new THREE.InstancedMesh(new THREE.TorusGeometry(0.085, 0.022, 10, 28).scale(1.35, 0.85, 1), VIEJO, N), m = new THREE.Matrix4(), q = new THREE.Quaternion(), giro = new THREE.Quaternion(), x = new THREE.Vector3(1, 0, 0), uno = new THREE.Vector3(1, 1, 1);
    for (let i = 0; i < N; i++) {
      const u = i / (N - 1);
      q.setFromUnitVectors(x, curva.getTangentAt(u)).multiply(giro.setFromAxisAngle(x, (i % 2 ? 1 : -1) * Math.PI / 4 + 0.2 * Math.sin(i)));
      malla.setMatrixAt(i, m.compose(curva.getPointAt(u), q, uno));
    }
    return malla;
  }

  function crearAguja() {
    const pivote = new THREE.Group();
    const rombo = (lado, material) => {                                          // cuatro facetas con arista central
      const L = lado * 1.4, a = 0.135, h = 0.05, cima = [0, h, 0], pos = [];
      for (const s of [1, -1]) pos.push(0, 0, L, s * a, 0, 0, ...cima, 0, 0, L, s * a, 0, 0, 0, -0.012, 0);
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      g.computeVertexNormals();
      pivote.add(new THREE.Mesh(g, material));
    };
    rombo(-1, M.solido({ color: 0xb51f1a, rugosidad: 0.12 }));                   // el norte mira hacia -Z, como la esfera
    rombo(1, M.solido({ color: 0x2b3f66, rugosidad: 0.1 }));
    const centro = torneado([[0, 0.17], [0.05, 0.16], [0.075, 0.12], [0.08, 0.09], [0.14, 0.07], [0.15, 0.03], [0.13, 0.0]], LATON);
    const rubi = new THREE.Mesh(new THREE.SphereGeometry(0.05, 24, 16), M.metal({ color: 0xd01238, rugosidad: 0.04, patina: 0 }));
    rubi.position.y = 0.165;
    pivote.add(centro, rubi);
    pivote.position.y = 0.1;
    return pivote;
  }

  function crearCristal() {
    // Solo suma reflejos: lo de debajo se ve limpio, sin velo.
    const material = new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vN; varying vec3 vV; void main() { vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} varying vec3 vN; varying vec3 vV;
        void main() { vec3 n = normalize(vN), v = normalize(vV); gl_FragColor = vec4(estudio(reflect(-v, n), 0.02) * (0.022 + 0.3 * pow(1.0 - max(dot(n, v), 0.0), 5.0)), 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const malla = torneado([[1.86, 0.34], [1.7, 0.41], [1.3, 0.49], [0.7, 0.54], [0, 0.56]], material);
    malla.renderOrder = 6;
    return malla;
  }

  const brujula = new THREE.Group(), esfera = crearEsfera(), aguja = crearAguja(), grupo = new THREE.Group();
  brujula.add(crearCaja(), crearCadena(), esfera, aguja, crearCristal());
  brujula.scale.setScalar(1.22);
  const halo = M.halo({ color: 0x8f6a34, radio: 4.8, intensidad: 0.4 });
  grupo.add(halo, brujula);
  escena.add(grupo);

  return {
    actualizar(t) {
      // Cada 9 s la aguja se agita y vuelve a asentarse: oscilación amortiguada más un temblor fino.
      const ph = t % 9, entra = Math.min(1, ph * 2.5);
      aguja.rotation.y = 0.35 + 1.1 * entra * Math.exp(-ph * 0.5) * Math.sin(ph * 4.6) + 0.03 * Math.sin(t * 1.7) + 0.01 * Math.sin(t * 6.3);
      esfera.material.uniforms.uAguja.value = aguja.rotation.y;
      brujula.rotation.set(0.95 + Math.sin(t * 0.3) * 0.08, -0.22 + Math.sin(t * 0.25) * 0.3, 0);
      brujula.position.y = 0.05 + Math.sin(t * 0.7) * 0.06;
      halo.material.uniforms.uT.value = t;
    },
  };
}
