// BASE: libro antiguo abierto, encuadernado en piel granate con filetes dorados: páginas curvas con texto de verdad,
// capital iluminada y un grabado, canto de hojas, cinta de seda y una página que se pasa sola doblándose.
// Capas (cada una es una función):
//   curvaHoja      -> perfil de una hoja: con `pasa` 0 descansa a la derecha, con 1 a la izquierda.
//   dibujarTexto   -> lienzo de la página derecha: TITULO, capital y TEXTO justificado.
//   dibujarLamina  -> lienzo de la página izquierda: grabado de un molino con su marco.
//   crearHoja      -> malla de una hoja; doblar(u) la pasa de derecha a izquierda.
//   crearBloque    -> taco de hojas bajo cada mitad.
//   crearTapas     -> tapas de piel, filete dorado y lomo.
//   crearCinta     -> marcapáginas de seda.
//   crearMotas     -> polvo dorado que sube desde las páginas.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const W = 2.05, H = 2.95, Y0 = 0.16, PASOS = 48;
  const TITULO = "Capítulo primero";
  const TEXTO = "n un lugar de la Mancha, de cuyo nombre no quiero acordarme, no ha mucho tiempo que vivía un hidalgo de los de lanza en astillero, adarga antigua, rocín flaco y galgo corredor. Una olla de algo más vaca que carnero, salpicón las más noches, duelos y quebrantos los sábados, lantejas los viernes, algún palomino de añadidura los domingos, consumían las tres partes de su hacienda. El resto della concluían sayo de velarte, calzas de velludo para las fiestas, con sus pantuflos de lo mesmo, y los días de entresemana se honraba con su vellorí de lo más fino.";
  let semilla = 61;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const sat = (x) => Math.min(1, Math.max(0, x)), suave = (x) => { const k = sat(x); return k * k * (3 - 2 * k); };

  // Recorre la hoja desde el lomo sumando pasos: así se dobla sin estirarse. Devuelve [x, y, ángulo] por paso.
  function curvaHoja(pasa) {
    const puntos = [];
    let x = 0, y = Y0;
    for (let i = 0; i <= PASOS; i++) {
      const s = i / PASOS, reposo = 1.15 * Math.exp(-s * W * 3.4) - 0.2 * s;       // ángulo de la hoja en reposo
      const k = suave(pasa * 1.55 - 0.55 * s), a = reposo + (Math.PI - 2 * reposo) * k;  // la punta va con retraso
      puntos.push([x, y, a]);
      x += Math.cos(a) * W / PASOS; y += Math.sin(a) * W / PASOS;
    }
    return puntos;
  }

  function lienzo(dibujar) {
    const A = 1000, B = 1440, c = document.createElement("canvas");
    c.width = A; c.height = B;
    const g = c.getContext("2d");
    g.fillStyle = "#efe2c3"; g.fillRect(0, 0, A, B);
    for (let i = 0; i < 2600; i++) { g.fillStyle = `rgba(110,75,30,${0.05 * azar()})`; g.fillRect(azar() * A, azar() * B, 1 + azar() * 7, 1 + azar() * 2); }   // fibras del papel
    g.textBaseline = "alphabetic";
    dibujar(g, A, B);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 16;
    return t;
  }
  const TINTA = "#2c1d10", ROJO = "#8f2018", ORO = "#b5862c", FUENTE = "Georgia, 'Times New Roman', serif";
  function adorno(g, x, y, ancho) {
    g.strokeStyle = ORO; g.lineWidth = 4;
    g.beginPath(); g.moveTo(x - ancho, y); g.lineTo(x - 26, y); g.moveTo(x + 26, y); g.lineTo(x + ancho, y); g.stroke();
    g.fillStyle = ROJO; g.beginPath(); g.moveTo(x, y - 15); g.lineTo(x + 15, y); g.lineTo(x, y + 15); g.lineTo(x - 15, y); g.fill();
  }

  function dibujarTexto() {
    return lienzo((g, A, B) => {
      const X = 120, ANCHO = A - 230, PASO = 58;
      g.fillStyle = ROJO; g.textAlign = "center"; g.font = `italic 66px ${FUENTE}`; g.fillText(TITULO, A / 2 + 5, 180);
      adorno(g, A / 2 + 5, 232, 210);
      // Capital iluminada.
      g.fillStyle = ROJO; g.fillRect(X, 296, 210, 210); g.strokeStyle = ORO; g.lineWidth = 7; g.strokeRect(X + 8, 304, 194, 194);
      g.lineWidth = 3;
      for (let k = 0; k < 4; k++) for (const s of [1, -1]) { g.beginPath(); g.arc(X + 105 + s * (44 + k * 9), 328 + k * 48, 20, s > 0 ? -1.5 : 1.6, s > 0 ? 2.4 : 5.5); g.stroke(); }
      g.fillStyle = "#f6e6bd"; g.font = `bold 190px ${FUENTE}`; g.fillText("E", X + 105, 468);
      // Texto justificado.
      g.fillStyle = TINTA; g.textAlign = "left"; g.font = `40px ${FUENTE}`;
      let y = 334, linea = [];
      const caben = () => (y < 520 ? ANCHO - 236 : ANCHO), poner = (fin) => {
        const x0 = y < 520 ? X + 236 : X, total = linea.reduce((s, p) => s + g.measureText(p).width, 0), hueco = fin ? 11 : (caben() - total) / Math.max(1, linea.length - 1);
        let x = x0;
        for (const p of linea) { g.fillText(p, x, y); x += g.measureText(p).width + hueco; }
        y += PASO; linea = [];
      };
      for (const palabra of TEXTO.split(" ")) {
        if (g.measureText([...linea, palabra].join(" ")).width > caben()) poner(false);
        linea.push(palabra);
      }
      poner(true);
      adorno(g, A / 2 + 5, Math.min(y + 20, B - 170), 90);
      g.textAlign = "center"; g.fillStyle = TINTA; g.font = `34px ${FUENTE}`; g.fillText("1", A / 2 + 5, B - 84);
    });
  }

  function dibujarLamina() {
    return lienzo((g, A, B) => {
      g.strokeStyle = TINTA; g.lineWidth = 7; g.strokeRect(110, 170, 780, 930); g.lineWidth = 2; g.strokeRect(126, 186, 748, 898);
      g.save(); g.beginPath(); g.rect(126, 186, 748, 898); g.clip();
      const trazo = (x0, y0, x1, y1, w = 2.4) => { g.lineWidth = w; g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1); g.stroke(); };
      for (let y = 200; y < 780; y += 11) {                                       // cielo rayado con el sol en blanco
        const d = Math.abs(y - 360), m = d < 92 ? Math.sqrt(92 * 92 - d * d) : 0, claro = 0.35 + 0.4 * (1 - (y - 200) / 580);
        g.globalAlpha = claro;
        if (m) { trazo(126, y, 700 - m, y); trazo(700 + m, y, 874, y); } else trazo(126, y, 874, y);
      }
      g.globalAlpha = 1; g.lineWidth = 3; g.beginPath(); g.arc(700, 360, 90, 0, 7); g.stroke();
      const loma = (base, alto, fase, paso) => {
        const f = (x) => base - alto * Math.sin((x - 126) / 748 * Math.PI + fase);
        g.fillStyle = "#efe2c3"; g.beginPath(); g.moveTo(126, 1084);
        for (let x = 126; x <= 874; x += 8) g.lineTo(x, f(x));
        g.lineTo(874, 1084); g.fill(); g.lineWidth = 4; g.stroke();
        for (let x = 60; x < 900; x += paso) trazo(x, f(x) + 8, x + 60 + 30 * azar(), f(x) + 100 + 130 * azar(), 2);
      };
      loma(770, 60, 0.9, 17);
      const molino = (x, y, e, giro) => {
        g.save(); g.translate(x, y); g.scale(e, e);
        g.fillStyle = "#efe2c3"; g.beginPath(); g.moveTo(-72, 0); g.lineTo(-52, -240); g.lineTo(52, -240); g.lineTo(72, 0); g.closePath(); g.fill(); g.lineWidth = 6; g.stroke();
        for (let k = 0; k < 13; k++) trazo(12 + k * 4.4, -236, 14 + k * 4.4 + k * 0.3, -4, 2.6);
        g.fillStyle = TINTA; g.beginPath(); g.moveTo(-64, -238); g.lineTo(0, -330); g.lineTo(64, -238); g.fill();
        g.fillRect(-20, -62, 40, 62); g.fillRect(-13, -178, 26, 32);
        g.translate(0, -256);
        for (let k = 0; k < 4; k++) {
          g.save(); g.rotate(giro + k * Math.PI / 2);
          trazo(0, 0, 0, -238, 8); g.fillStyle = "rgba(239,226,195,0.9)"; g.fillRect(4, -232, 50, 176); g.lineWidth = 4; g.strokeRect(4, -232, 50, 176);
          for (let j = 1; j < 8; j++) trazo(4, -232 + j * 22, 54, -232 + j * 22, 3);
          trazo(29, -232, 29, -56, 3); g.restore();
        }
        g.restore();
      };
      molino(250, 800, 0.62, 0.35); molino(560, 860, 1.12, 0.6);
      loma(930, 70, 0.2, 13);
      g.restore();
      g.fillStyle = TINTA; g.textAlign = "center"; g.font = `italic 42px ${FUENTE}`; g.fillText("Los molinos de la Mancha", A / 2, 1190);
      adorno(g, A / 2, 1250, 130);
    });
  }

  // Un solo papel para todas las hojas: por el haz enseña el texto y por el envés la lámina.
  function crearPapel() {
    return new THREE.ShaderMaterial({
      uniforms: { uHaz: { value: dibujarTexto() }, uEnves: { value: dibujarLamina() } },
      vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `uniform sampler2D uHaz; uniform sampler2D uEnves; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV); bool haz = dot(n, v) > 0.0; if (!haz) n = -n;
          vec3 c = haz ? texture2D(uHaz, vUv).rgb : texture2D(uEnves, vec2(1.0 - vUv.x, vUv.y)).rgb;
          vec2 b = min(vUv, 1.0 - vUv); c *= mix(vec3(0.8, 0.68, 0.5), vec3(1.0), smoothstep(0.0, 0.1, min(b.y, 1.0 - vUv.x) + 0.02));   // bordes tostados
          float l = dot(n, normalize(vec3(-0.45, 0.75, 0.5)));
          vec3 luz = vec3(1.32, 1.22, 1.05) * max((l + 0.25) / 1.25, 0.0) + vec3(0.2, 0.2, 0.24) + vec3(0.5, 0.3, 0.12) * max(-l, 0.0);
          luz *= mix(0.4, 1.0, smoothstep(0.0, 0.16, vUv.x));                      // sombra del lomo
          gl_FragColor = vec4(c * luz, 1.0);
        }`,
      side: THREE.DoubleSide,
    });
  }
  function crearHoja(papel) {
    const g = new THREE.PlaneGeometry(1, 1, PASOS, 1), p = g.attributes.position, nor = g.attributes.normal;
    const malla = new THREE.Mesh(g, papel);
    malla.frustumCulled = false;
    function doblar(pasa, alza = 0) {
      const c = curvaHoja(pasa);
      for (let i = 0; i <= PASOS; i++) for (const f of [0, 1]) {
        const [x, y, a] = c[i], j = f * (PASOS + 1) + i;
        p.setXYZ(j, x - Math.sin(a) * alza * 0.2, y + alza, f ? H / 2 : -H / 2); nor.setXYZ(j, -Math.sin(a), Math.cos(a), 0);
      }
      p.needsUpdate = true; nor.needsUpdate = true;
    }
    return { malla, doblar };
  }

  function crearBloque() {
    const c = curvaHoja(0), s = new THREE.Shape();
    s.moveTo(0, 0.07); s.lineTo(W * 0.99, 0.07);
    for (let i = PASOS; i >= 0; i--) s.lineTo(c[i][0] * 0.995, c[i][1] - 0.008);
    const g = new THREE.ExtrudeGeometry(s, { depth: H - 0.02, bevelEnabled: false }).translate(0, 0, -(H - 0.02) / 2);
    const canto = new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vP; varying vec3 vN; void main() { vP = position; vN = normalMatrix * normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL} varying vec3 vP; varying vec3 vN;
        void main() {
          vec3 n = normalize(vN); if (n.z < 0.0) n = -n;
          float largo = abs(vP.z) > ${(H / 2 - 0.02).toFixed(3)} ? vP.x : vP.z, hojas = snoise(vec3(vP.y * 75.0, largo * 0.8, 1.0)) * 0.6 + snoise(vec3(vP.y * 30.0, largo * 0.5, 5.0)) * 0.4;
          vec3 c = mix(vec3(0.42, 0.3, 0.16), vec3(0.86, 0.74, 0.52), 0.62 + 0.38 * hojas);
          float l = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.3) / 1.3, 0.0);
          gl_FragColor = vec4(c * (vec3(1.2, 1.1, 0.95) * l + vec3(0.5, 0.45, 0.4)) * smoothstep(-0.1, 0.22, vP.y), 1.0);
        }`,
      side: THREE.DoubleSide,
    });
    const grupo = new THREE.Group();
    for (const lado of [1, -1]) { const m = new THREE.Mesh(g, canto); m.scale.x = lado; grupo.add(m); }
    return grupo;
  }

  function crearTapas() {
    const grupo = new THREE.Group(), PIEL = M.solido({ color: 0x6a1a1c, rugosidad: 0.55, grano: 0.6, escala: 18 }), DORADO = M.metal({ color: 0xe0ac4c, rugosidad: 0.25, patina: 0.2 });
    const forma = (w, h, r) => {
      const s = new THREE.Shape();
      s.moveTo(0, -h / 2); s.lineTo(w - r, -h / 2); s.absarc(w - r, -h / 2 + r, r, -Math.PI / 2, 0); s.lineTo(w, h / 2 - r); s.absarc(w - r, h / 2 - r, r, 0, Math.PI / 2); s.lineTo(0, h / 2); s.closePath();
      return s;
    };
    const tapa = new THREE.ExtrudeGeometry(forma(W + 0.14, H + 0.24, 0.07), { depth: 0.05, bevelEnabled: true, bevelThickness: 0.025, bevelSize: 0.025, bevelSegments: 5 }).rotateX(-Math.PI / 2).translate(0, -0.03, 0);
    const marco = forma(W + 0.125, H + 0.21, 0.06), hueco = forma(W + 0.085, H + 0.13, 0.05);
    marco.holes.push(hueco);
    const filete = new THREE.ShapeGeometry(marco, 10).rotateX(-Math.PI / 2).translate(0, 0.049, 0);
    for (const lado of [1, -1]) for (const [g, m] of [[tapa, PIEL], [filete, DORADO]]) { const p = new THREE.Mesh(g, m); p.scale.x = lado; grupo.add(p); }
    const lomo = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, H + 0.27, 40).scale(1, 1, 0.42).rotateX(Math.PI / 2), PIEL);
    lomo.position.y = -0.01;
    grupo.add(lomo);
    return grupo;
  }

  function crearCinta() {
    const N = 60, x = 0.1, c = curvaHoja(0), alto = c.find((q) => q[0] >= x)[1] + 0.02, g = new THREE.PlaneGeometry(0.1, 1, 4, N), p = g.attributes.position;
    const curva = new THREE.CatmullRomCurve3([[x, alto, -H / 2], [x + 0.03, alto + 0.005, 0], [x + 0.05, alto, H / 2 - 0.1], [x + 0.06, alto - 0.04, H / 2 + 0.05], [x + 0.12, -0.02, H / 2 + 0.2], [x + 0.22, -0.4, H / 2 + 0.24]].map((q) => new THREE.Vector3(...q)));
    for (let i = 0; i < p.count; i++) {
      const u = 0.5 - p.getY(i), q = curva.getPointAt(u), l = p.getX(i), pico = u > 0.985 ? 0.05 * Math.abs(l) * 20 : 0;
      p.setXYZ(i, q.x + l, q.y + (u < 0.8 ? l * 0.9 : l * 0.3) - pico, q.z);
    }
    g.computeVertexNormals();
    return new THREE.Mesh(g, M.solido({ color: 0xa81a26, rugosidad: 0.35 }));
  }

  function crearMotas() {
    const N = 90, base = [];
    for (let i = 0; i < N; i++) base.push([(azar() - 0.5) * 4, azar(), (azar() - 0.5) * 2.6, azar() * 6.28, 0.3 + 0.7 * azar()]);
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3).fill(1), tamano: 0.06 });
    const p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    puntos.frustumCulled = false;
    function mover(t) {
      base.forEach(([x, f, z, ph, b], i) => {
        const u = (t * 0.07 + f) % 1, a = Math.sin(Math.PI * u) * b;
        p.setXYZ(i, x * (1 + u * 0.3) + Math.sin(t * 0.5 + ph) * 0.25, 0.45 + u * 3.4, z + Math.cos(t * 0.4 + ph) * 0.25);
        c.setXYZ(i, a, a * 0.72, a * 0.3);
      });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const libro = new THREE.Group(), papel = crearPapel(), derecha = crearHoja(papel), izquierda = crearHoja(papel), hoja = crearHoja(papel), motas = crearMotas();
  derecha.doblar(0); izquierda.doblar(1);
  libro.add(crearTapas(), crearBloque(), derecha.malla, izquierda.malla, hoja.malla, crearCinta(), motas.puntos);
  libro.scale.setScalar(1.32);
  const inclinado = new THREE.Group(), grupo = new THREE.Group(), halo = M.halo({ color: 0xb0702a, radio: 4.8, intensidad: 0.4 });
  inclinado.add(libro);
  inclinado.rotation.x = 0.62;
  inclinado.position.y = -0.55;
  grupo.add(halo, inclinado);
  escena.add(grupo);

  return {
    actualizar(t) {
      const u = (t % 7 - 3.5) / 2.6;                                             // cada 7 s pasa una hoja
      hoja.malla.visible = u > 0 && u < 1;
      if (hoja.malla.visible) hoja.doblar(u, 0.012);
      motas.mover(t);
      halo.material.uniforms.uT.value = t;
      libro.rotation.y = Math.sin(t * 0.3) * 0.32;
      inclinado.position.y = -0.55 + Math.sin(t * 0.8) * 0.06;
    },
  };
}
