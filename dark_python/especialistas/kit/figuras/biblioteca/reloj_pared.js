// BASE: reloj de pared con la hora real del equipo: aro de nogal torneado, bisel de latón, esfera esmaltada con números
// romanos y guilloché, agujas Breguet de acero azulado que dan sombra, segundero rojo que avanza a saltos y cristal.
// Capas (cada una es una función):
//   torneado      -> perfil [radio, z] suavizado y girado alrededor del eje que mira a la cámara.
//   dibujarEsfera -> lienzo con el minutero, los números (NUMEROS) y el guilloché.
//   crearEsfera   -> esmalte iluminado, con la sombra del bisel y la de las tres agujas.
//   crearCaja     -> aro de nogal, molduras de latón y tapa trasera.
//   crearAgujas   -> horas, minutos y segundero, cada una en su pivote.
//   crearCristal  -> cúpula de vidrio.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const R = 1.72, NUMEROS = ["XII", "I", "II", "III", "IIII", "V", "VI", "VII", "VIII", "IX", "X", "XI"];
  const LATON = M.metal({ color: 0xd9a54e, rugosidad: 0.14, patina: 0.08 });

  function torneado(perfil, material) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(200).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    return new THREE.Mesh(new THREE.LatheGeometry(pts, 180).rotateX(Math.PI / 2), material);
  }

  function dibujarEsfera() {
    const T = 1600, c = document.createElement("canvas");
    c.width = c.height = T;
    const g = c.getContext("2d"), m = T / 2, TINTA = "#17140f", ORO = "#a67c2c", FUENTE = "Georgia, 'Times New Roman', serif";
    const fondo = g.createRadialGradient(m, m, 60, m, m, m);
    fondo.addColorStop(0, "#f5efdf"); fondo.addColorStop(0.8, "#eee5cf"); fondo.addColorStop(1, "#d6c8a5");
    g.fillStyle = fondo; g.fillRect(0, 0, T, T);
    g.translate(m, m); g.textAlign = "center"; g.textBaseline = "middle";
    const aro = (r, w, col = TINTA) => { g.strokeStyle = col; g.lineWidth = w; g.beginPath(); g.arc(0, 0, r, 0, 7); g.stroke(); };
    // Guilloché: rosetas onduladas que se cruzan.
    g.strokeStyle = "rgba(150,112,44,0.5)"; g.lineWidth = 1.6;
    for (let k = 0; k < 24; k++) {
      g.beginPath();
      for (let i = 0; i <= 720; i++) { const a = i / 720 * Math.PI * 2, r = 212 + 108 * Math.sin(a * 12 + k * Math.PI / 12); g[i ? "lineTo" : "moveTo"](Math.cos(a) * r, Math.sin(a) * r); }
      g.stroke();
    }
    aro(330, 6, ORO); aro(342, 2); aro(100, 5, ORO); aro(776, 4); aro(730, 4); aro(716, 2, ORO);
    for (let i = 0; i < 60; i++) {
      g.save(); g.rotate(i * Math.PI / 30);
      g.fillStyle = TINTA;
      if (i % 5) g.fillRect(-2.5, -774, 5, 42); else { g.fillStyle = ORO; g.beginPath(); g.moveTo(0, -782); g.lineTo(17, -753); g.lineTo(0, -724); g.lineTo(-17, -753); g.fill(); g.strokeStyle = TINTA; g.lineWidth = 2; g.stroke(); }
      if (i % 5 === 0) { g.fillStyle = TINTA; g.font = `bold 176px ${FUENTE}`; g.translate(0, -560); g.scale(0.74, 1.25); g.fillText(NUMEROS[i / 5], 0, 0); }
      g.restore();
    }
    g.fillStyle = "#efe6d0"; g.beginPath(); g.ellipse(0, -395, 128, 34, 0, 0, 7); g.fill();
    g.fillStyle = TINTA; g.font = `italic 50px ${FUENTE}`; g.fillText("D.A.R.K.", 0, -393);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 16;
    return t;
  }

  function crearEsfera() {
    const material = new THREE.ShaderMaterial({
      // Cada aguja en la sombra: x = cola, y = largo, z = medio ancho.
      uniforms: { uTex: { value: dibujarEsfera() }, uAng: { value: [0, 0, 0] }, uForma: { value: [new THREE.Vector3(0.2, 0.92, 0.035), new THREE.Vector3(0.24, 1.42, 0.026), new THREE.Vector3(0.42, 1.5, 0.008)] } },
      vertexShader: `varying vec2 vXY; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() { vXY = position.xy; vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL}
        uniform sampler2D uTex; uniform float uAng[3]; uniform vec3 uForma[3]; varying vec2 vXY; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() {
          vec3 c = texture2D(uTex, vUv).rgb, n = normalize(vN), v = normalize(vV);
          float l = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.45) / 1.45, 0.0), sombra = 0.0;
          for (int i = 0; i < 3; i++) {
            vec2 p = vXY - vec2(0.05, -0.075) * (1.0 + 0.25 * float(i)); float a = uAng[i];
            vec2 q = vec2(cos(a) * p.x + sin(a) * p.y, -sin(a) * p.x + cos(a) * p.y);
            sombra = max(sombra, smoothstep(0.045, -0.02, length(vec2(q.x, q.y - clamp(q.y, -uForma[i].x, uForma[i].y))) - uForma[i].z));
          }
          float bisel = smoothstep(${(R + 0.02).toFixed(2)}, ${(R - 0.32).toFixed(2)}, length(vXY - vec2(0.09, -0.13)));
          c *= (vec3(1.12, 1.07, 0.98) * l + 0.1) * (1.0 - 0.5 * sombra) * mix(0.35, 1.0, bisel);
          gl_FragColor = vec4(c + estudio(reflect(-v, n), 0.2) * (0.02 + 0.3 * pow(1.0 - max(dot(n, v), 0.0), 5.0)), 1.0);
        }`,
    });
    return new THREE.Mesh(new THREE.CircleGeometry(R, 128), material);
  }

  function crearCaja() {
    const grupo = new THREE.Group(), NOGAL = M.madera({ color: 0x7a4426, oscuro: 0x2a1108, eje: [1, 0, 0], barniz: 0.55 });
    grupo.add(torneado([[1.94, 0.26], [1.98, 0.3], [2.04, 0.28], [2.08, 0.22], [2.12, 0.21], [2.2, 0.25], [2.3, 0.24], [2.38, 0.16], [2.42, 0.04], [2.42, -0.1], [2.38, -0.2], [2.3, -0.24], [0, -0.24]], NOGAL));
    grupo.add(torneado([[1.7, 0.0], [1.73, 0.06], [1.75, 0.16], [1.79, 0.28], [1.83, 0.34], [1.89, 0.36], [1.94, 0.33], [1.96, 0.27], [1.95, 0.2]], LATON));
    const filete = new THREE.Mesh(new THREE.TorusGeometry(2.1, 0.022, 14, 180), LATON);
    filete.position.z = 0.215;
    grupo.add(filete);
    return grupo;
  }

  function crearAgujas() {
    const AZUL = M.metal({ color: 0x24407e, rugosidad: 0.12, patina: 0 }), ROJO = M.solido({ color: 0xb51f1a, rugosidad: 0.2 });
    const aguja = (formas, z, material) => {
      const pivote = new THREE.Group();
      for (const s of formas) pivote.add(new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: 0.012, bevelEnabled: true, bevelThickness: 0.012, bevelSize: 0.008, bevelSegments: 4, curveSegments: 32 }), material));
      pivote.position.z = z;
      return pivote;
    };
    const poligono = (pts) => { const s = new THREE.Shape(); pts.forEach((q, i) => (i ? s.lineTo(...q) : s.moveTo(...q))); s.closePath(); return s; };
    const anillo = (y, r, dentro, dy = 0) => { const s = new THREE.Shape(), h = new THREE.Path(); s.absarc(0, y, r, 0, Math.PI * 2, false); h.absarc(0, y + dy, dentro, 0, Math.PI * 2, true); s.holes.push(h); return s; };
    // Breguet: vástago fino, anillo calado («pomme») y punta.
    const breguet = (L, y, r, w) => [poligono([[-w, -0.22], [w, -0.22], [w * 1.25, 0], [w * 0.7, y - r * 0.96], [-w * 0.7, y - r * 0.96], [-w * 1.25, 0]]), anillo(y, r, r * 0.62, r * 0.14), poligono([[-w * 0.9, y + r * 0.93], [w * 0.9, y + r * 0.93], [0, L]])];
    const horas = aguja(breguet(0.95, 0.66, 0.095, 0.04), 0.07, AZUL), minutos = aguja(breguet(1.46, 1.12, 0.075, 0.032), 0.11, AZUL);
    const segundos = aguja([poligono([[-0.013, -0.3], [0.013, -0.3], [0.004, 1.54], [-0.004, 1.54]]), anillo(-0.37, 0.075, 0.042)], 0.15, ROJO);
    const tapon = torneado([[0.11, 0.05], [0.115, 0.14], [0.09, 0.18], [0.05, 0.195], [0.045, 0.21], [0.03, 0.225], [0, 0.23]], LATON);
    return { horas, minutos, segundos, tapon };
  }

  function crearCristal() {
    // Solo suma reflejos: lo de debajo se ve limpio, sin velo.
    const material = new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vN; varying vec3 vV; void main() { vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} varying vec3 vN; varying vec3 vV;
        void main() { vec3 n = normalize(vN), v = normalize(vV); gl_FragColor = vec4(estudio(reflect(-v, n), 0.02) * (0.022 + 0.3 * pow(1.0 - max(dot(n, v), 0.0), 5.0)), 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const malla = torneado([[1.8, 0.29], [1.6, 0.37], [1.2, 0.45], [0.6, 0.5], [0, 0.515]], material);
    malla.renderOrder = 6;
    return malla;
  }

  const reloj = new THREE.Group(), esfera = crearEsfera(), agujas = crearAgujas(), grupo = new THREE.Group();
  reloj.add(crearCaja(), esfera, agujas.horas, agujas.minutos, agujas.segundos, agujas.tapon, crearCristal());
  reloj.scale.setScalar(1.18);
  const halo = M.halo({ color: 0x9a6a34, radio: 4.8, intensidad: 0.45 });
  grupo.add(halo, reloj);
  escena.add(grupo);

  return {
    actualizar(t) {
      const d = new Date(), s = d.getSeconds() + d.getMilliseconds() / 1000, f = s % 1;
      const salto = Math.floor(s) - 1 + Math.min(1, f * 9) + 0.12 * Math.exp(-f * 14) * Math.sin(f * 60);   // salta y rebota un poco
      const min = d.getMinutes() + s / 60, hor = (d.getHours() % 12) + min / 60;
      agujas.segundos.rotation.z = -(salto + 1) * Math.PI / 30;
      agujas.minutos.rotation.z = -min * Math.PI / 30;
      agujas.horas.rotation.z = -hor * Math.PI / 6;
      esfera.material.uniforms.uAng.value = [agujas.horas.rotation.z, agujas.minutos.rotation.z, agujas.segundos.rotation.z];
      halo.material.uniforms.uT.value = t;
      reloj.rotation.set(-0.02 + Math.sin(t * 0.27) * 0.1, -0.12 + Math.sin(t * 0.35) * 0.42, 0);
    },
  };
}
