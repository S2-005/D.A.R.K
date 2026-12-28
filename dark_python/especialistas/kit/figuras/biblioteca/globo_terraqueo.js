// BASE: globo terráqueo de biblioteca: mapa de aire antiguo con las costas en su sitio, relieve y retícula dorada,
// barnizado; meridiano graduado de latón, casquetes con el huso horario y pie torneado de nogal. Eje a 23,5°.
// Capas (cada una es una función):
//   costa          -> contorno [lon, lat] con el detalle quebrado de una costa real.
//   dibujarMapa    -> lienzo equirrectangular: mares, tierras (TIERRAS), hielos, rutas y retícula.
//   torneado       -> perfil [radio, y] suavizado y girado alrededor del eje vertical.
//   crearEsfera    -> la bola con su relieve y su barniz.
//   crearMeridiano -> aro de latón con graduación, ejes y casquetes.
//   crearPeana     -> pie de nogal con anillos de latón.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 17;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const R = 1.95, EJE = 23.5 * Math.PI / 180, LATON = M.metal({ color: 0xd9a54e, rugosidad: 0.15, patina: 0.12 });
  const TIERRAS = [
    [-168, 66, -156, 71, -128, 70, -110, 68, -95, 72, -82, 68, -94, 59, -82, 55, -79, 51, -77, 62, -65, 59, -56, 52, -66, 49, -65, 44, -74, 40, -76, 35, -81, 31, -80, 25, -83, 29, -90, 29, -97, 27, -97, 21, -90, 21, -87, 21, -88, 16, -83, 14, -82, 9, -77, 8, -80, 7, -86, 11, -95, 16, -105, 20, -109, 26, -114, 31, -110, 23, -117, 33, -124, 40, -124, 48, -134, 58, -150, 60, -160, 55, -157, 59, -165, 61],
    [-77, 8, -72, 12, -62, 10, -51, 4, -44, -2, -35, -6, -39, -14, -41, -22, -48, -27, -54, -34, -62, -39, -65, -45, -68, -52, -72, -53, -75, -48, -73, -38, -70, -20, -76, -14, -81, -5, -79, 1],
    [-55, 60, -44, 60, -22, 70, -20, 81, -40, 83, -62, 81, -70, 77, -54, 70],
    [-17, 15, -16, 24, -9, 32, -2, 35, 10, 37, 20, 31, 32, 31, 37, 21, 43, 12, 51, 12, 46, 2, 39, -7, 40, -16, 33, -26, 27, -34, 18, -34, 12, -18, 13, -6, 9, 3, 4, 6, -8, 4],
    [-9, 43, -9, 37, -2, 37, 3, 42, 8, 44, 12, 42, 16, 38, 18, 40, 13, 45, 19, 42, 23, 37, 26, 41, 36, 37, 35, 31, 43, 13, 52, 16, 59, 22, 51, 25, 48, 30, 57, 26, 67, 24, 73, 20, 77, 8, 81, 15, 90, 22, 95, 16, 98, 8, 103, 1, 100, 13, 105, 9, 109, 13, 106, 20, 117, 23, 122, 31, 119, 38, 126, 38, 129, 36, 130, 43, 140, 48, 141, 53, 136, 55, 155, 59, 157, 51, 163, 58, 179, 63, 180, 69, 160, 70, 140, 73, 113, 74, 105, 78, 80, 73, 68, 68, 44, 67, 41, 66, 33, 67, 28, 71, 15, 69, 5, 62, 7, 58, 12, 58, 16, 57, 18, 62, 24, 66, 22, 61, 30, 60, 22, 57, 20, 55, 10, 54, 8, 54, 2, 51, -4, 48, -1, 44],
    [114, -22, 122, -18, 130, -12, 137, -12, 141, -17, 143, -11, 146, -19, 153, -26, 150, -37, 144, -38, 137, -34, 131, -31, 118, -35, 115, -33],
    [-5, 50, 1, 51, 0, 54, -3, 58, -6, 57, -3, 54], [-10, 52, -6, 52, -6, 55, -9, 54], [-24, 64, -14, 65, -17, 66.5, -23, 66], [44, -25, 47, -25, 50, -15, 49, -12, 44, -17],
    [131, 31, 136, 34, 141, 36, 141, 41, 144, 43, 141, 45, 139, 38, 132, 35], [95, 5, 104, -2, 106, -6, 101, -2], [109, 1, 114, 5, 118, 6, 117, -2, 111, -3], [106, -6, 114, -7, 114, -8.5, 106, -7.5], [120, 1, 125, 1, 121, -5, 119, -3],
    [131, -1, 141, -3, 150, -10, 143, -8, 138, -8], [173, -35, 178, -38, 174, -41, 168, -46, 172, -41], [-85, 22, -75, 20, -78, 22.5], [-74, 20, -68, 18.5, -73, 18], [80, 9, 82, 7, 80, 6], [120, 18, 124, 12, 126, 7, 122, 10], [-90, 72, -72, 72, -62, 66, -75, 65], [-118, 72, -104, 70, -108, 74], [-90, 77, -65, 82, -80, 83, -95, 80], [52, 71, 68, 77, 58, 74],
  ];

  function costa(plano) {
    let pts = [];
    for (let i = 0; i < plano.length; i += 2) pts.push([plano[i], plano[i + 1]]);
    for (let v = 0; v < 4; v++) pts = pts.flatMap((a, i) => { const b = pts[(i + 1) % pts.length], dx = b[0] - a[0], dy = b[1] - a[1], k = (azar() - 0.5) * 0.36; return [a, [(a[0] + b[0]) / 2 - dy * k, (a[1] + b[1]) / 2 + dx * k]]; });
    return pts;
  }

  function dibujarMapa() {
    const W = 2048, H = 1024, c = document.createElement("canvas");
    c.width = W; c.height = H;
    const g = c.getContext("2d"), X = (lon) => (lon + 180) / 360 * W, Y = (lat) => (90 - lat) / 180 * H, contornos = TIERRAS.map(costa);
    const mar = g.createLinearGradient(0, 0, 0, H);
    mar.addColorStop(0, "#5f8f97"); mar.addColorStop(0.3, "#1c5569"); mar.addColorStop(0.5, "#17485e"); mar.addColorStop(0.75, "#1c5569"); mar.addColorStop(1, "#6b98a0");
    g.fillStyle = mar; g.fillRect(0, 0, W, H);
    const trazo = (pts) => { g.beginPath(); pts.forEach(([a, b], i) => g[i ? "lineTo" : "moveTo"](X(a), Y(b))); g.closePath(); };
    g.lineJoin = "round";
    for (const [w, col] of [[26, "rgba(120,190,190,0.13)"], [15, "rgba(140,205,200,0.18)"], [7, "rgba(170,220,205,0.3)"]]) { g.lineWidth = w; g.strokeStyle = col; for (const p of contornos) { trazo(p); g.stroke(); } }   // aguas someras
    const tierra = g.createLinearGradient(0, 0, 0, H);
    [[0, "#e9e6da"], [0.12, "#d8d2b6"], [0.2, "#8f9a62"], [0.32, "#a59a5c"], [0.38, "#d0a765"], [0.45, "#b9a05c"], [0.5, "#5f8a4e"], [0.58, "#7d9354"], [0.65, "#c09a5c"], [0.75, "#95965e"], [1, "#eef0ec"]].forEach(([k, col]) => tierra.addColorStop(k, col));
    for (const p of contornos) {
      g.save(); trazo(p); g.fillStyle = tierra; g.fill(); g.clip();
      for (let i = 0; i < p.length * 2; i++) { const [a, b] = p[Math.floor(azar() * p.length)], [d, e] = p[Math.floor(azar() * p.length)], k = azar(), r = 6 + 30 * azar(); g.fillStyle = azar() < 0.5 ? "rgba(70,60,25,0.07)" : "rgba(255,240,190,0.07)"; g.beginPath(); g.ellipse(X(a + (d - a) * k), Y(b + (e - b) * k), r, r * 0.6, azar() * 3, 0, 7); g.fill(); }
      g.restore();
      g.lineWidth = 2; g.strokeStyle = "#4a3516"; trazo(p); g.stroke();
    }
    g.fillStyle = "#eff2ee"; g.beginPath(); g.moveTo(0, H);
    for (let x = 0; x <= W; x += 8) g.lineTo(x, Y(-70) + 14 * Math.sin(x / W * Math.PI * 6) + 9 * Math.sin(x / W * Math.PI * 22) + 4 * azar() * (x > 0 && x < W ? 1 : 0));
    g.lineTo(W, H); g.fill();
    g.strokeStyle = "rgba(226,186,104,0.42)"; g.lineWidth = 1.4; g.beginPath();
    for (let a = -180; a <= 180; a += 15) { g.moveTo(X(a), 0); g.lineTo(X(a), H); }
    for (let a = -75; a <= 75; a += 15) { g.moveTo(0, Y(a)); g.lineTo(W, Y(a)); }
    g.stroke();
    g.strokeStyle = "rgba(240,200,120,0.85)"; g.lineWidth = 3; g.beginPath(); g.moveTo(0, Y(0)); g.lineTo(W, Y(0)); g.stroke();
    g.setLineDash([14, 9]); g.lineWidth = 2; for (const a of [23.5, -23.5]) { g.beginPath(); g.moveTo(0, Y(a)); g.lineTo(W, Y(a)); g.stroke(); }
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace; t.wrapS = THREE.RepeatWrapping; t.anisotropy = 16;
    return t;
  }

  function torneado(perfil, material, puntos = 200) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(puntos).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    return new THREE.Mesh(new THREE.LatheGeometry(pts, 96), material);
  }

  function crearEsfera() {
    return new THREE.Mesh(new THREE.SphereGeometry(R, 128, 80), new THREE.ShaderMaterial({
      uniforms: { uTex: { value: dibujarMapa() } },
      vertexShader: `varying vec3 vP; varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { vP = position; vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform sampler2D uTex; uniform mat3 normalMatrix; varying vec3 vP; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() {
          vec3 c = texture2D(uTex, vUv).rgb, n0 = normalize(vN), v = normalize(vV), q = vP * 3.4; float tierra = smoothstep(-0.02, 0.1, c.r - c.b);
          vec3 g = vec3(snoise(q * 2.0), snoise(q * 2.0 + 9.0), snoise(q * 2.0 + 19.0)) + 0.6 * vec3(snoise(q * 5.0), snoise(q * 5.0 + 9.0), snoise(q * 5.0 + 19.0));
          vec3 n = normalize(n0 + normalMatrix * g * 0.17 * tierra);                                                   // cordilleras en relieve
          float dif = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.25) / 1.25, 0.0), f = 0.045 + 0.95 * pow(1.0 - max(dot(n0, v), 0.0), 5.0);
          vec3 luz = vec3(1.5, 1.42, 1.3) * dif + vec3(0.2, 0.25, 0.32) * (0.55 + 0.45 * n.y) + vec3(0.35, 0.5, 0.75) * pow(max(dot(n0, normalize(vec3(0.9, 0.1, -0.25))), 0.0), 1.5);
          gl_FragColor = vec4(c * luz + estudio(reflect(-v, n0), 0.05) * f, 1.0);
        }`,
    }));
  }

  function crearMeridiano() {
    const grupo = new THREE.Group(), A = R + 0.24, pts = [[A - 0.05, -0.1], [A + 0.05, -0.1], [A + 0.08, -0.07], [A + 0.08, 0.07], [A + 0.05, 0.1], [A - 0.05, 0.1], [A - 0.08, 0.07], [A - 0.08, -0.07], [A - 0.05, -0.1]].map((q) => new THREE.Vector2(...q));
    grupo.add(new THREE.Mesh(new THREE.LatheGeometry(pts, 200).toNonIndexed().rotateX(Math.PI / 2), LATON));
    grupo.children[0].geometry.computeVertexNormals();
    const N = 72, marcas = new THREE.InstancedMesh(new THREE.BoxGeometry(0.012, 1, 0.215), new THREE.MeshBasicMaterial({ color: 0x1c1206 }), N), m = new THREE.Matrix4(), q = new THREE.Quaternion(), z = new THREE.Vector3(0, 0, 1);
    for (let i = 0; i < N; i++) { const a = i / N * Math.PI * 2, l = i % 6 ? 0.055 : 0.11; marcas.setMatrixAt(i, m.compose(new THREE.Vector3(Math.sin(a) * (A + 0.05 - l / 2), Math.cos(a) * (A + 0.05 - l / 2), 0), q.setFromAxisAngle(z, -a), new THREE.Vector3(1, l, 1))); }
    grupo.add(marcas);
    for (const s of [1, -1]) {
      const eje = torneado([[0, 0.42], [0.05, 0.4], [0.09, 0.34], [0.05, 0.27], [0.06, 0.2], [0.05, 0.1], [0.05, 0.04], [0.34, 0.015], [0.4, -0.03], [0.42, -0.06]], LATON, 90);
      eje.position.y = s * R; eje.rotation.z = s > 0 ? 0 : Math.PI;
      grupo.add(eje);
    }
    return grupo;
  }

  function crearPeana() {
    const grupo = new THREE.Group(), NOGAL = M.madera({ color: 0x7a4426, oscuro: 0x2a1108, eje: [1, 0, 0], barniz: 0.5 });
    grupo.add(torneado([[0, -3.52], [1.24, -3.52], [1.3, -3.48], [1.3, -3.4], [1.22, -3.34], [1.16, -3.3], [1.12, -3.22], [0.85, -3.12], [0.42, -3.04], [0.22, -2.92], [0.17, -2.8], [0.25, -2.7], [0.27, -2.6], [0.2, -2.5], [0, -2.48]], NOGAL));
    grupo.add(torneado([[0.18, -2.56], [0.26, -2.52], [0.27, -2.46], [0.18, -2.42], [0.15, -2.34], [0.17, -2.22], [0.16, -2.16], [0, -2.14]], LATON, 80));
    const aro = new THREE.Mesh(new THREE.TorusGeometry(1.17, 0.03, 14, 120).rotateX(Math.PI / 2), LATON);
    aro.position.y = -3.3;
    grupo.add(aro);
    return grupo;
  }

  const eje = new THREE.Group(), esfera = crearEsfera(), globo = new THREE.Group(), grupo = new THREE.Group();
  eje.add(esfera, crearMeridiano());
  eje.rotation.z = -EJE;
  globo.add(eje, crearPeana());
  globo.position.y = 0.68;
  const halo = M.halo({ color: 0x7a5a30, radio: 4.8, intensidad: 0.42 });
  grupo.add(halo, globo);
  escena.add(grupo);

  return {
    actualizar(t) {
      esfera.rotation.y = -1.2 + t * 0.22;
      globo.rotation.y = -0.25 + Math.sin(t * 0.25) * 0.22;
      halo.material.uniforms.uT.value = t;
    },
  };
}
