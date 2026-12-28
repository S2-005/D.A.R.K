// BASE: moneda de oro acuñada: relieve de verdad calculado desde un mapa de alturas (rosa de los vientos con laurel en
// la cara, el valor en la cruz), listel perlado, canto estriado y destellos que saltan al girar.
// Capas (cada una es una función):
//   dibujarRelieve -> lienzo de alturas (negro hondo, blanco alto) de la cara o de la cruz.
//   crearCara      -> disco cuyo shader convierte las alturas en inclinación del metal.
//   crearCanto     -> listel, borde y ESTRIAS.
//   crearDestellos -> estrellas de luz y polvo de oro.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 13;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const R = 2.35, GROSOR = 0.36, ESTRIAS = 150, COLOR = 0xeeb23c, ORO = M.metal({ color: COLOR, rugosidad: 0.1, patina: 0.04 });

  function dibujarRelieve(cruz) {
    const T = 1400, c = document.createElement("canvas");
    c.width = c.height = T;
    const g = c.getContext("2d"), m = T / 2, FUENTE = "Georgia, 'Times New Roman', serif", gris = (v) => `rgb(${v},${v},${v})`;
    g.fillStyle = gris(70); g.fillRect(0, 0, T, T);
    g.translate(m, m); g.textAlign = "center"; g.textBaseline = "middle";
    // Cada forma se pinta varias veces, más pequeña y más clara: así sube en talud y no como un escalón.
    const talud = (pinta, desde, hasta, ancho) => { for (let i = 0; i <= 7; i++) { g.fillStyle = g.strokeStyle = gris(Math.round(desde + (hasta - desde) * i / 7)); pinta(ancho * (1 - i / 7)); } };
    const hoja = (x, y, a, l, w) => { g.save(); g.translate(x, y); g.rotate(a); talud((e) => { g.beginPath(); g.moveTo(0, -l - e); g.quadraticCurveTo(w + e, -l * 0.35, 0, e); g.quadraticCurveTo(-w - e, -l * 0.35, 0, -l - e); g.fill(); }, 80, 190, 7); g.strokeStyle = gris(110); g.lineWidth = 3; g.beginPath(); g.moveTo(0, -l * 0.85); g.lineTo(0, 0); g.stroke(); g.restore(); };
    for (let i = 0; i < 90; i++) { const a = i / 90 * Math.PI * 2; talud((e) => { g.beginPath(); g.arc(Math.cos(a) * 640, Math.sin(a) * 640, 11 + e, 0, 7); g.fill(); }, 80, 200, 6); }
    const leyenda = (texto, radio, centro, paso, arriba) => { g.font = `bold 84px ${FUENTE}`; [...texto].forEach((l, i) => { const a = centro + (i - (texto.length - 1) / 2) * paso * (arriba ? 1 : -1); g.save(); g.rotate(a); g.translate(0, arriba ? -radio : radio); talud((e) => { g.lineWidth = Math.max(e, 0.1); g.lineJoin = "round"; g.fillText(l, 0, 0); g.strokeText(l, 0, 0); }, 90, 205, 7); g.restore(); }); };
    if (!cruz) {
      leyenda("D·A·R·K", 545, 0, 0.155, true); leyenda("MMXXVI", 545, 0, 0.15, false);
      for (const s of [1, -1]) for (let i = 0; i < 9; i++) { const a = s * (0.72 + i * 0.185) + Math.PI / 2 * 0, x = Math.sin(a) * 535, y = -Math.cos(a) * 535; for (const d of [0.55, -0.55]) hoja(x, y, a - s * Math.PI / 2 + Math.PI * (s > 0 ? 0 : 0) + d * 0.9, 74, 24); }
      const punta = (a, l, w, alto) => { g.save(); g.rotate(a); for (const [k, v] of [[1, alto], [-1, alto - 75]]) { g.fillStyle = gris(v); g.beginPath(); g.moveTo(0, -l); g.lineTo(k * w, -w * 1.2); g.lineTo(0, 0); g.fill(); } g.restore(); };
      talud((e) => { g.lineWidth = 12 + e * 2; g.beginPath(); g.arc(0, 0, 300, 0, 7); g.stroke(); }, 85, 170, 6);
      for (let i = 0; i < 8; i++) punta(i * Math.PI / 4 + Math.PI / 8, 250, 34, 170);
      for (let i = 0; i < 4; i++) punta(i * Math.PI / 2 + Math.PI / 4, 330, 58, 205);
      for (let i = 0; i < 4; i++) punta(i * Math.PI / 2, 430, 78, 245);
      talud((e) => { g.beginPath(); g.arc(0, 0, 34 + e, 0, 7); g.fill(); }, 150, 250, 14);
    } else {
      g.lineWidth = 3; for (let i = 0; i < 120; i++) { g.save(); g.rotate(i * Math.PI / 60); g.strokeStyle = gris(i % 2 ? 60 : 96); g.beginPath(); g.moveTo(0, -330); g.lineTo(0, -(i % 2 ? 470 : 520)); g.stroke(); g.restore(); }
      talud((e) => { g.lineWidth = 14 + e * 2; g.beginPath(); g.arc(0, 0, 330, 0, 7); g.stroke(); }, 85, 185, 7);
      g.font = `bold 470px ${FUENTE}`; talud((e) => { g.lineWidth = Math.max(e * 1.6, 0.1); g.lineJoin = "round"; g.fillText("1", 0, 14); g.strokeText("1", 0, 14); }, 80, 235, 15);
      leyenda("UNO", 570, 0, 0.16, true); leyenda("VALOR", 570, 0, 0.155, false);
    }
    const t = new THREE.CanvasTexture(c);
    t.anisotropy = 16;
    return t;
  }

  function crearCara(cruz) {
    const material = new THREE.ShaderMaterial({
      uniforms: { uAlt: { value: dibujarRelieve(cruz) }, uColor: { value: new THREE.Color(COLOR) } },
      vertexShader: `varying vec2 vUv; varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform sampler2D uAlt; uniform vec3 uColor; uniform mat3 normalMatrix; varying vec2 vUv; varying vec3 vP; varying vec3 vN; varying vec3 vV;
        float alto(vec2 p) { return texture2D(uAlt, p).r; }
        void main() {
          float e = 1.6 / 1400.0, h = alto(vUv), campo = smoothstep(0.32, 0.45, h);
          vec2 d = vec2(alto(vUv + vec2(e, 0.0)) - alto(vUv - vec2(e, 0.0)), alto(vUv + vec2(0.0, e)) - alto(vUv - vec2(0.0, e)));
          vec2 roce = vec2(snoise(vec3(vP.xy * 1.2, 1.0)), snoise(vec3(vP.xy * 1.2, 8.0))) * 0.035 + vP.xy * 0.025;             // el campo no es un espejo perfecto
          vec3 n = normalize(vN + normalMatrix * vec3(roce - d * 4.2, 0.0)), v = normalize(vV);
          float hondo = 1.0 - 0.45 * smoothstep(0.02, 0.2, length(d)) * (1.0 - campo), f = pow(1.0 - max(dot(n, v), 0.0), 5.0);
          vec3 luz = estudio(reflect(-v, n), mix(0.12, 0.3, campo)) + 0.42 * estudio(n, 1.0);
          gl_FragColor = vec4(mix(uColor, vec3(1.0), f * 0.8) * luz * hondo, 1.0);
        }`,
    });
    const cara = new THREE.Mesh(new THREE.CircleGeometry(R - 0.12, 160), material);
    cara.position.z = (cruz ? -1 : 1) * (GROSOR / 2 - 0.05);
    cara.rotation.y = cruz ? Math.PI : 0;
    return cara;
  }

  function crearCanto() {
    const h = GROSOR / 2, pts = [[R - 0.14, h - 0.06], [R - 0.12, h - 0.01], [R - 0.08, h + 0.02], [R - 0.03, h], [R, h - 0.04], [R, 0], [R, -h + 0.04], [R - 0.03, -h], [R - 0.08, -h - 0.02], [R - 0.12, -h + 0.01], [R - 0.14, -h + 0.06]].map((q) => new THREE.Vector2(...q));
    const fino = pts.flatMap((a, i) => (i ? [0.25, 0.5, 0.75, 1].map((k) => pts[i - 1].clone().lerp(a, k)) : [a]));
    const g = new THREE.LatheGeometry(fino, ESTRIAS * 8), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const f = Math.abs(p.getY(i)) < h - 0.05 ? 1 - 0.0075 * (1 + Math.cos(Math.atan2(p.getZ(i), p.getX(i)) * ESTRIAS)) : 1; p.setX(i, p.getX(i) * f); p.setZ(i, p.getZ(i) * f); }
    g.computeVertexNormals();
    return new THREE.Mesh(g.rotateX(Math.PI / 2), ORO);
  }

  function crearDestellos() {
    const N = 120, base = Array.from({ length: N }, () => [2.5 + 1.3 * azar(), azar() * 6.28, (azar() - 0.5) * 1.6, azar()]);
    const polvo = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3), tamano: 0.06 }), p = polvo.geometry.attributes.position, c = polvo.geometry.attributes.aColor;
    const material = new THREE.ShaderMaterial({
      uniforms: { uK: { value: 0 } },
      vertexShader: `varying vec2 vXY; void main() { vXY = position.xy; float k = length(modelMatrix[1].xyz); gl_Position = projectionMatrix * (modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0) + vec4(position.xy, 0.0, 0.0) * k); }`,
      fragmentShader: `uniform float uK; varying vec2 vXY; void main() { vec2 q = abs(vXY); float l = 0.012 / (q.x * 9.0 + q.y * 0.5 + 0.02) + 0.012 / (q.y * 9.0 + q.x * 0.5 + 0.02); l *= smoothstep(0.75, 0.0, length(vXY)); gl_FragColor = vec4(vec3(1.5, 1.2, 0.75) * l * l * uK * 2.2, 1.0); }`,
      transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
    });
    const estrella = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 1.5), material), grupo = new THREE.Group();
    estrella.renderOrder = 5;
    grupo.add(polvo, estrella);
    function mover(t, giro) {
      base.forEach(([r, a, z, b], i) => { const k = 1.3 * b ** 3 * (0.4 + 0.6 * Math.sin(t * 2.2 + a * 9) ** 2); p.setXYZ(i, Math.cos(a + t * 0.09) * r, Math.sin(a + t * 0.09) * r, z); c.setXYZ(i, k, k * 0.72, k * 0.28); });
      p.needsUpdate = true; c.needsUpdate = true;
      material.uniforms.uK.value = Math.max(0, Math.cos(giro * 2 + 0.9)) ** 14;                                    // un destello en cada media vuelta
      estrella.position.set(-Math.cos(giro) * R * 0.66, R * 0.72, 0.2);
    }
    return { grupo, mover };
  }

  const moneda = new THREE.Group(), inclinada = new THREE.Group(), destellos = crearDestellos(), grupo = new THREE.Group();
  moneda.add(crearCara(false), crearCara(true), crearCanto());
  inclinada.add(moneda);
  inclinada.rotation.z = -0.16;
  const halo = M.halo({ color: 0xb07a24, radio: 4.8, intensidad: 0.45 });
  grupo.add(halo, inclinada, destellos.grupo);
  escena.add(grupo);

  return {
    actualizar(t) {
      // Se detiene un instante en cada cara y pasa deprisa por el canto.
      const giro = -0.35 + t * 0.7 - 0.32 * Math.sin(2 * t * 0.7);
      moneda.rotation.y = giro;
      inclinada.position.y = Math.sin(t * 0.9) * 0.08;
      destellos.mover(t, giro);
      halo.material.uniforms.uT.value = t;
    },
  };
}
