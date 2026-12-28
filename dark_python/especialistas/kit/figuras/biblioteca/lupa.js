// BASE: lupa que aumenta de verdad: recorre una ficha con una huella dactilar y el cristal calcula qué trozo de papel ve
// cada rayo, con curvatura y bordes de color; aro de latón, mango de nogal, sombra y mancha de luz en el papel.
// Capas (cada una es una función):
//   torneado     -> sólido de revolución a partir de un perfil suave.
//   dibujarFicha -> lienzo de la ficha: huella, reglas, sello y escritura.
//   crearFicha   -> papel con grosor; recibe la sombra y la luz concentrada de la lupa.
//   crearLente   -> cristal: lleva cada rayo al papel y lo acerca AUMENTO veces.
//   crearMontura -> aro moleteado y mango.
//   recorrido    -> camino que sigue la lupa sobre el papel.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 83;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const ANCHO = 4.9, ALTO = 3.5, RL = 1.02, ALTURA = 0.75, AUMENTO = 2.1, PXU = 418;

  function torneado(puntos, material) {
    const c = new THREE.SplineCurve(puntos.map(([x, y]) => new THREE.Vector2(x, y)));
    return new THREE.Mesh(new THREE.LatheGeometry(c.getPoints(puntos.length * 10).map((p) => new THREE.Vector2(Math.max(p.x, 0.0001), p.y)), 72), material);
  }

  function dibujarFicha() {
    const W = Math.round(ANCHO * PXU), H = Math.round(ALTO * PXU), l = document.createElement("canvas"), x = l.getContext("2d"), TINTA = "#1d2a44";
    l.width = W; l.height = H; x.fillStyle = "#e6d7b6"; x.fillRect(0, 0, W, H);
    for (let i = 0; i < 2600; i++) { x.fillStyle = `rgba(${azar() < 0.5 ? "120,85,40" : "255,246,222"},${0.05 + azar() * 0.07})`; x.fillRect(azar() * W, azar() * H, 1 + azar() * 22, 1 + azar() * 1.6); }
    x.strokeStyle = TINTA; x.lineWidth = 6; x.strokeRect(50, 50, W - 100, H - 100); x.lineWidth = 2; x.strokeRect(66, 66, W - 132, H - 132);
    // Huella: verticilo de crestas con poros, bifurcaciones y presión desigual.
    const cx = W * 0.35, cy = H * 0.52; x.lineCap = "round";
    for (let k = 1; k < 34; k++) {
      const rx = k * 13.5, ry = k * 17.5; let traza = false; x.lineWidth = 7.2;
      for (let i = 0; i <= 420; i++) {
        const a = i / 420 * Math.PI * 2 + k * 0.31, onda = 1 + 0.035 * Math.sin(a * 3 + k * 0.33) + 0.022 * Math.sin(a * 5 - k * 0.5), px = cx + Math.cos(a) * rx * onda + 24 * Math.min(1, k / 12) * Math.sin(a * 2 + 0.6), py = cy + Math.sin(a) * ry * onda * (Math.sin(a) > 0 ? 0.92 : 1);
        const e = Math.hypot((px - cx) / 375, (py - cy) / 520), corta = e > 0.98 + 0.03 * Math.sin(k * 7) || Math.sin(i * 0.21 + k * 2.4) > 0.985;
        if (corta) { if (traza) x.stroke(); traza = false; continue; }
        if (!traza) { x.beginPath(); x.moveTo(px, py); x.globalAlpha = 0.72 + 0.28 * azar(); traza = true; } else x.lineTo(px, py);
      }
      if (traza) x.stroke();
    }
    x.globalAlpha = 1; x.fillStyle = "rgba(230,215,182,0.75)";
    for (let i = 0; i < 1500; i++) { const a = azar() * 6.28, r = Math.sqrt(azar()); x.beginPath(); x.arc(cx + Math.cos(a) * 370 * r, cy + Math.sin(a) * 515 * r, 1.3 + azar() * 1.4, 0, 6.3); x.fill(); }
    x.strokeStyle = "#9a2a22"; x.lineWidth = 3; x.beginPath(); x.arc(cx + 120, cy - 150, 62, 0, 6.3); x.moveTo(cx + 165, cy - 194); x.lineTo(cx + 330, cy - 420); x.stroke();
    // Texto y casillas.
    const tx = W * 0.62; x.fillStyle = TINTA; x.textBaseline = "alphabetic"; x.font = "bold 92px Georgia, serif"; x.fillText("EXPEDIENTE", tx, 235); x.font = "italic 64px Georgia, serif"; x.fillText("Muestra N.º 27", tx, 325); x.lineWidth = 3; x.strokeStyle = TINTA;
    for (let i = 0; i < 8; i++) { const y = 430 + i * 88; x.globalAlpha = 0.4; x.beginPath(); x.moveTo(tx, y); x.lineTo(W - 130, y); x.stroke(); x.globalAlpha = 0.9; x.beginPath(); const fin = tx + (0.55 + 0.42 * azar()) * (W - 130 - tx); let u = tx + 8; x.moveTo(u, y - 10); while (u < fin) { if (azar() < 0.17) { u += 26; x.moveTo(u, y - 10); } const h = azar() < 0.2 ? 46 : 20; x.bezierCurveTo(u + 6, y - 14 - h, u + 14, y - 14 - h, u + 13, y - 10); u += 17; } if (i < 6) x.stroke(); }
    x.globalAlpha = 0.72; x.save(); x.translate(W * 0.83, H * 0.79); x.rotate(-0.2); x.strokeStyle = x.fillStyle = "#a02b22"; x.lineWidth = 9; x.strokeRect(-235, -75, 470, 150); x.lineWidth = 3; x.strokeRect(-219, -59, 438, 118); x.font = "bold 78px Georgia, serif"; x.textAlign = "center"; x.fillText("RESUELTO", 0, 27); x.restore();
    x.globalAlpha = 1; x.fillStyle = TINTA; for (let i = 0; i <= 60; i++) x.fillRect(110 + i * 20.9, H - 66 - (i % 10 ? (i % 5 ? 20 : 32) : 48), 2.5, i % 10 ? (i % 5 ? 20 : 32) : 48);
    const t = new THREE.CanvasTexture(l); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 16; return t;
  }

  const textura = dibujarFicha(), uLente = { value: new THREE.Vector2() }, uMango = { value: new THREE.Vector2(0.64, -0.77) };

  function crearFicha() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uMapa: { value: textura }, uLente, uMango },
      vertexShader: `varying vec2 vXY; varying vec3 vN; varying vec3 vNo; void main() { vXY = position.xy; vNo = normal; vN = normalMatrix * normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL} uniform sampler2D uMapa; uniform vec2 uLente; uniform vec2 uMango; varying vec2 vXY; varying vec3 vN; varying vec3 vNo;
        void main() {
          vec3 c = vNo.z > 0.5 ? texture2D(uMapa, vXY / vec2(${ANCHO}, ${ALTO}) + 0.5).rgb : vec3(0.55, 0.44, 0.28); float d = max(dot(normalize(vN), normalize(vec3(-0.35, 0.55, 0.75))), 0.0);
          vec2 s = vXY - uLente - vec2(0.3, -0.36); float r = length(s) / ${RL}, k = clamp(dot(s, uMango), ${(RL * 1.05).toFixed(2)}, 3.6), mango = length(s - uMango * k);
          float sombra = 0.62 * smoothstep(0.2, 0.03, abs(r - 1.05)) + 0.6 * smoothstep(0.3, 0.06, mango) + 0.2 * smoothstep(1.05, 0.95, r); sombra = vNo.z > 0.5 ? min(sombra, 0.68) : 0.0;
          float foco = vNo.z > 0.5 ? exp(-dot(s, s) * 11.0) : 0.0;
          gl_FragColor = vec4(c * (vec3(1.12, 1.06, 0.96) * d * (1.0 - sombra) + vec3(0.09, 0.1, 0.13) + vec3(0.85, 0.7, 0.45) * foco) * (0.97 + 0.03 * snoise(vec3(vXY * 26.0, 0.0))), 1.0);
        }`,
    });
    return new THREE.Mesh(new THREE.BoxGeometry(ANCHO, ALTO, 0.05), material);
  }

  function crearLente(ficha) {
    const g = new THREE.SphereGeometry(1, 80, 40, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2).scale(RL, RL, 0.17), inversa = new THREE.Matrix4(), centro = new THREE.Vector3();
    const material = new THREE.ShaderMaterial({
      uniforms: { uMapa: { value: textura }, uAHoja: { value: inversa }, uCentro: { value: centro } },
      vertexShader: `uniform mat4 uAHoja; varying vec3 vH; varying vec3 vCam; varying vec2 vL; varying vec3 vN; varying vec3 vV;
        void main() { vL = position.xy / ${RL}; vec4 w = modelMatrix * vec4(position, 1.0); vH = (uAHoja * w).xyz; vCam = (uAHoja * vec4(cameraPosition, 1.0)).xyz; vN = normalMatrix * normal; vec4 mv = viewMatrix * w; vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} uniform sampler2D uMapa; uniform vec3 uCentro; varying vec3 vH; varying vec3 vCam; varying vec2 vL; varying vec3 vN; varying vec3 vV;
        vec2 hoja(vec3 o, vec3 d) { return (o + d * (0.025 - o.z) / d.z).xy; }
        void main() {
          vec3 n = normalize(vN), v = normalize(vV), d = normalize(vH - vCam); float r = length(vL), borde = pow(r, 5.0);
          vec2 eje = hoja(uCentro, normalize(uCentro - vCam)), q = hoja(vH, d); float a = mix(1.0 / ${AUMENTO}, 0.86, borde), ab = 0.02 * r * r;
          vec2 M2 = vec2(${ANCHO}, ${ALTO}), p = eje + (q - eje) * a; vec3 c = vec3(texture2D(uMapa, (eje + (p - eje) * (1.0 + ab)) / M2 + 0.5).r, texture2D(uMapa, p / M2 + 0.5).g, texture2D(uMapa, (eje + (p - eje) * (1.0 - ab)) / M2 + 0.5).b);
          vec2 f = abs(p) / M2; float dentro = step(max(f.x, f.y), 0.5);
          c = mix(vec3(0.01, 0.015, 0.02), c * 1.08, dentro) * (1.0 - 0.55 * smoothstep(0.82, 1.0, r)) * vec3(0.96, 1.0, 1.0);
          float fr = 0.035 + 0.5 * pow(1.0 - max(dot(n, v), 0.0), 3.0); vec2 b = (vL - vec2(-0.45, 0.5)) * mat2(0.75, -0.66, 0.66, 0.75); float brillo = smoothstep(0.42, 0.36, abs(b.x)) * smoothstep(0.1, 0.05, abs(b.y + 0.35 * b.x * b.x));
          gl_FragColor = vec4(c + estudio(reflect(-v, n), 0.05) * fr + vec3(0.55, 0.62, 0.7) * brillo * 0.55, 1.0);
        }`,
    });
    const malla = new THREE.Mesh(g, material);
    malla.onBeforeRender = () => { inversa.copy(ficha.matrixWorld).invert(); centro.setFromMatrixPosition(malla.matrixWorld).applyMatrix4(inversa); };
    return malla;
  }

  function crearMontura() {
    const g = new THREE.Group(), LATON = M.metal({ color: 0xc9973f, rugosidad: 0.16 }), NOGAL = M.madera({ color: 0x7a4426, oscuro: 0x2a1108, barniz: 0.7 });
    const aro = torneado([[RL - 0.02, -0.13], [RL + 0.05, -0.15], [RL + 0.12, -0.1], [RL + 0.1, -0.03], [RL + 0.13, 0.03], [RL + 0.12, 0.11], [RL + 0.05, 0.16], [RL - 0.02, 0.13], [RL - 0.03, 0], [RL - 0.02, -0.13]], LATON); aro.rotation.x = Math.PI / 2;
    const N = 120, moleta = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.014, 0.014, 0.1, 8).rotateX(Math.PI / 2), LATON, N), o = new THREE.Object3D();
    for (let i = 0; i < N; i++) { const a = i / N * Math.PI * 2; o.position.set(Math.cos(a) * (RL + 0.125), Math.sin(a) * (RL + 0.125), 0.02); o.updateMatrix(); moleta.setMatrixAt(i, o.matrix); }
    const mango = new THREE.Group();
    mango.add(torneado([[0, -1.08], [0.12, -1.09], [0.15, -1.16], [0.09, -1.22], [0.08, -1.34], [0.13, -1.38], [0.15, -1.45], [0.13, -1.5], [0, -1.5]], LATON), torneado([[0, -1.49], [0.125, -1.5], [0.15, -1.62], [0.135, -1.85], [0.17, -2.3], [0.21, -2.75], [0.2, -3.0], [0.16, -3.1], [0, -3.11]], NOGAL), torneado([[0, -3.08], [0.165, -3.09], [0.18, -3.15], [0.15, -3.22], [0.06, -3.27], [0, -3.28]], LATON));
    mango.rotation.z = Math.atan2(uMango.value.x, -uMango.value.y);
    g.add(aro, moleta, mango);
    return g;
  }

  function recorrido(t) { return [-0.62 + 1.05 * Math.sin(t * 0.42), 0.12 + 0.62 * Math.sin(t * 0.63 + 0.9)]; }

  const ficha = crearFicha(), lupa = new THREE.Group(), mesa = new THREE.Group(), grupo = new THREE.Group();
  lupa.add(crearLente(ficha), crearMontura());
  mesa.add(ficha, lupa);
  mesa.position.y = 0.1;
  const halo = M.halo({ color: 0x9a7436, radio: 4.8, intensidad: 0.36 });
  grupo.add(halo, mesa);
  escena.add(grupo);

  return {
    actualizar(t) {
      const [x, y] = recorrido(t);
      uLente.value.set(x, y);
      lupa.position.set(x, y, ALTURA + 0.05 * Math.sin(t * 0.9));
      lupa.rotation.set(0.08 * Math.sin(t * 0.7), 0.08 * Math.cos(t * 0.5), 0);
      mesa.rotation.set(-0.3 + 0.04 * Math.sin(t * 0.4), 0.28 * Math.sin(t * 0.3), 0.06);
      halo.material.uniforms.uT.value = t;
    },
  };
}
