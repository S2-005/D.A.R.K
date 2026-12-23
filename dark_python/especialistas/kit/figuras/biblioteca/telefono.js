// BASE: teléfono móvil de marco metálico y cristal: pantalla con aurora viva, reloj, tarjetas, aplicaciones con sus
// dibujos y barra inferior; por detrás cristal mate, logotipo y tres cámaras con lentes de verdad. Enseña las dos caras.
// Capas (cada una es una función):
//   rectRedondeado  -> forma 2D con esquinas redondeadas, para cuerpo, pantalla y módulo.
//   dibujarInterfaz -> lienzo transparente con hora, tarjetas y aplicaciones (lista APPS).
//   crearCuerpo     -> marco, botones, antenas, altavoz y conector.
//   crearPantalla   -> cristal frontal: aurora de fondo, interfaz y reflejo.
//   crearLente      -> objetivo con anillos en profundidad y reflejos de color.
//   crearTrasera    -> tapa, logotipo, módulo de cámaras y flash.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const ANCHO = 1.74, ALTO = 3.62, PROF = 0.19, BISEL = 0.055, R = 0.3;
  const MARCO = M.metal({ color: 0xaeb9ca, rugosidad: 0.16, patina: 0 });
  const NEGRO = M.solido({ color: 0x07080b, rugosidad: 0.3 });

  function rectRedondeado(w, h, r) {
    const s = new THREE.Shape(), x = -w / 2, y = -h / 2;
    s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.absarc(x + w - r, y + r, r, -Math.PI / 2, 0);
    s.lineTo(x + w, y + h - r); s.absarc(x + w - r, y + h - r, r, 0, Math.PI / 2);
    s.lineTo(x + r, y + h); s.absarc(x + r, y + h - r, r, Math.PI / 2, Math.PI);
    s.lineTo(x, y + r); s.absarc(x + r, y + r, r, Math.PI, Math.PI * 1.5);
    return s;
  }
  function pieza(padre, geometria, material, x = 0, y = 0, z = 0) {
    const m = new THREE.Mesh(geometria, material);
    m.position.set(x, y, z);
    padre.add(m);
    return m;
  }

  // Aplicaciones: nombre, dos colores del degradado y dibujo (trazo SVG de 24 x 24). Las cuatro últimas van en la barra.
  const APPS = [
    ["Cámara", "#8b95a5", "#3d4553", "M8 5l1.5-2h5L16 5h4a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM12 8a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9z"],
    ["Mapas", "#3ddc97", "#0f9d6b", "M12 2a7 7 0 0 1 7 7c0 5-7 13-7 13S5 14 5 9a7 7 0 0 1 7-7zM12 6.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z"],
    ["Tiempo", "#5cc8ff", "#1f6feb", "M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM11 1h2v4h-2zM11 19h2v4h-2zM1 11h4v2H1zM19 11h4v2h-4z"],
    ["Salud", "#ff7a9c", "#e11d48", "M12 21C5 16 2 12 2 8a5 5 0 0 1 10-2 5 5 0 0 1 10 2c0 4-3 8-10 13z"],
    ["Vídeo", "#ff8a5b", "#d9480f", "M7 4l13 8-13 8z"],
    ["Notas", "#ffd666", "#e8960c", "M5 3h14v18H5zM8 7v2h8V7zM8 11v2h8v-2zM8 15v2h5v-2z"],
    ["Bolsa", "#3b4252", "#12151c", "M4 13h4v8H4zM10 8h4v13h-4zM16 3h4v18h-4z"],
    ["Casa", "#b794f6", "#6d3fd4", "M12 3l10 9h-3v9h-5v-6h-4v6H5v-9H2z"],
    ["", "#5ee27a", "#12a150", "M7 3l3 5-2 2c1 3 3 5 6 6l2-2 5 3c0 3-2 4-4 4C9 21 3 14 3 7c0-2 1-4 4-4z"],
    ["", "#4fd1ff", "#1677e0", "M4 5h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-9l-5 4v-4H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z"],
    ["", "#7db4ff", "#3a5bf0", "M2 5h20v14H2zM4 7l8 6 8-6z"],
    ["", "#ff7ac0", "#d6246e", "M9 4l11-2v13a3.2 3.2 0 1 1-2-3V6l-7 1.4V18a3.2 3.2 0 1 1-2-3z"],
  ];

  function dibujarInterfaz() {
    const W = 1000, H = 2140, c = document.createElement("canvas");
    c.width = W; c.height = H;
    const g = c.getContext("2d"), LETRA = '"Segoe UI", Arial, sans-serif';
    const caja = (x, y, w, h, r, color) => { g.fillStyle = color; g.beginPath(); g.roundRect(x, y, w, h, r); g.fill(); };
    const texto = (t, x, y, px, peso = 400, color = "#fff", lado = "left") => { g.font = `${peso} ${px}px ${LETRA}`; g.textAlign = lado; g.fillStyle = color; g.fillText(t, x, y); };
    g.textBaseline = "middle";
    caja(W / 2 - 130, 44, 260, 74, 37, "#000");                                  // isla de la cámara
    texto("9:41", 110, 82, 46, 600);
    for (let i = 0; i < 4; i++) caja(748 + i * 15, 92 - i * 8, 10, 10 + i * 8, 3, "#fff");
    g.strokeStyle = "rgba(255,255,255,0.6)"; g.lineWidth = 4; g.beginPath(); g.roundRect(832, 64, 66, 34, 10); g.stroke(); caja(838, 70, 44, 22, 5, "#fff");
    texto("martes, 22 de diciembre", W / 2, 260, 50, 600, "rgba(255,255,255,0.9)", "center");
    texto("9:41", W / 2, 420, 270, 300, "#fff", "center");
    const tarjeta = (x, y, w, h) => { caja(x, y, w, h, 56, "rgba(255,255,255,0.17)"); g.strokeStyle = "rgba(255,255,255,0.28)"; g.lineWidth = 2; g.stroke(); };
    tarjeta(64, 610, 424, 330); tarjeta(512, 610, 424, 330);
    texto("Tiempo", 108, 668, 34, 600, "rgba(255,255,255,0.75)"); texto("21°", 104, 768, 130, 300); texto("Despejado", 108, 872, 38);
    g.fillStyle = "#ffd257"; g.beginPath(); g.arc(405, 745, 44, 0, 7); g.fill();
    texto("Hoy", 556, 668, 34, 600, "rgba(255,255,255,0.75)");
    [["#4fd1ff", "Reunión", "10:30"], ["#ff7ac0", "Comida", "14:00"], ["#ffd257", "Gimnasio", "19:00"]].forEach(([col, a, b], i) => {
      caja(556, 716 + i * 70, 8, 48, 4, col); texto(a, 582, 740 + i * 70, 36, 600); texto(b, 896, 740 + i * 70, 32, 400, "rgba(255,255,255,0.75)", "right");
    });
    const app = ([nombre, a, b, trazo], x, y) => {
      const d = g.createLinearGradient(x, y, x + 60, y + 164);
      d.addColorStop(0, a); d.addColorStop(1, b);
      caja(x, y, 164, 164, 42, d);
      g.save(); g.translate(x + 34, y + 34); g.scale(4, 4); g.fillStyle = "#fff"; g.fill(new Path2D(trazo), "evenodd"); g.restore();
      if (nombre) texto(nombre, x + 82, y + 200, 34, 500, "#fff", "center");
    };
    APPS.slice(0, 8).forEach((q, i) => app(q, 74 + (i % 4) * 229, 1030 + Math.floor(i / 4) * 290));
    for (let i = 0; i < 3; i++) { g.fillStyle = i ? "rgba(255,255,255,0.4)" : "#fff"; g.beginPath(); g.arc(460 + i * 40, 1690, 9, 0, 7); g.fill(); }
    caja(36, 1790, W - 72, 244, 84, "rgba(255,255,255,0.2)");
    APPS.slice(8).forEach((q, i) => app(q, 82 + i * 224, 1830));
    caja(W / 2 - 160, 2082, 320, 12, 6, "#fff");
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 8;
    return t;
  }

  function crearCuerpo() {
    const grupo = new THREE.Group();
    const g = new THREE.ExtrudeGeometry(rectRedondeado(ANCHO - BISEL * 2, ALTO - BISEL * 2, R - BISEL), { depth: PROF - BISEL * 2, bevelEnabled: true, bevelThickness: BISEL, bevelSize: BISEL, bevelSegments: 8, curveSegments: 24 });
    pieza(grupo, g.translate(0, 0, -(PROF - BISEL * 2) / 2), MARCO);
    const boton = (x, y, largo) => pieza(grupo, new THREE.CapsuleGeometry(0.03, largo, 8, 16).scale(0.6, 1, 1.1), MARCO, x, y, 0);
    boton(ANCHO / 2 + 0.004, 0.55, 0.36); boton(-ANCHO / 2 - 0.004, 0.78, 0.2); boton(-ANCHO / 2 - 0.004, 0.44, 0.2); boton(-ANCHO / 2 - 0.004, 1.1, 0.06);
    const raya = M.solido({ color: 0x59616e, rugosidad: 0.6 });                  // antenas
    for (const s of [1, -1]) for (const y of [1.3, -1.3]) pieza(grupo, new THREE.BoxGeometry(0.004, 0.022, PROF - BISEL * 2), raya, s * (ANCHO / 2), y, 0);
    pieza(grupo, new THREE.CapsuleGeometry(0.026, 0.13, 6, 14).rotateZ(Math.PI / 2), NEGRO, 0, -ALTO / 2 + 0.018, 0);
    for (const s of [1, -1]) for (let k = 0; k < 5; k++) pieza(grupo, new THREE.SphereGeometry(0.018, 12, 8), NEGRO, s * (0.24 + k * 0.06), -ALTO / 2 + 0.01, 0);
    return grupo;
  }

  function crearPantalla() {
    const w = ANCHO - 0.09, h = ALTO - 0.09, medio = (x) => (x / 2).toFixed(4);
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uTex: { value: dibujarInterfaz() } },
      vertexShader: `varying vec2 vP; varying vec3 vN; varying vec3 vV;
        void main() { vP = position.xy; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL}
        uniform float uT; uniform sampler2D uTex; varying vec2 vP; varying vec3 vN; varying vec3 vV;
        void main() {
          vec2 m = vec2(${medio(w - 0.07)}, ${medio(h - 0.07)}), q = abs(vP) - m + 0.2, uv = vP / m * 0.5 + 0.5;
          float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - 0.2;                    // borde negro alrededor de la imagen
          vec2 a = uv + 0.18 * vec2(snoise(vec3(uv * 1.3, uT * 0.08)), snoise(vec3(uv * 1.3 + 5.0, uT * 0.08)));
          vec3 c = mix(vec3(0.01, 0.02, 0.09), vec3(0.05, 0.03, 0.2), uv.y);                 // aurora: cortinas que ondulan
          c += vec3(0.05, 0.75, 0.75) * exp(-pow((a.y - 0.36 - 0.16 * sin(a.x * 3.0 + uT * 0.2)) * 5.0, 2.0)) * 0.6;
          c += vec3(0.6, 0.16, 0.85) * exp(-pow((a.y - 0.66 - 0.14 * sin(a.x * 2.4 + 2.0 - uT * 0.16)) * 4.6, 2.0)) * 0.6;
          c += vec3(0.98, 0.32, 0.4) * exp(-pow((a.y - 0.95 + 0.1 * a.x) * 5.5, 2.0)) * 0.4;
          c *= 0.85 + 0.25 * snoise(vec3(a.x * 9.0, a.y * 1.2, uT * 0.12));
          vec4 o = texture2D(uTex, uv);
          c = mix(c, o.rgb, o.a) * 1.3 * smoothstep(0.004, -0.004, d);
          vec3 n = normalize(vN), v = normalize(vV);
          c += estudio(reflect(-v, n), 0.03) * (0.025 + 0.6 * pow(1.0 - max(dot(n, v), 0.0), 5.0));
          gl_FragColor = vec4(c, 1.0);
        }`,
    });
    const malla = new THREE.Mesh(new THREE.ShapeGeometry(rectRedondeado(w, h, R - 0.045), 24), material);
    malla.position.z = PROF / 2 + 0.002;
    return malla;
  }

  // Objetivo mirando a +z. Los anillos se dibujan a distinta profundidad, así que se mueven al girar.
  const CRISTAL = new THREE.ShaderMaterial({
    vertexShader: `varying vec2 vP; varying vec3 vL; varying vec3 vN; varying vec3 vV;
      void main() { vP = uv * 2.0 - 1.0; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; vN = normalMatrix * normal; vL = transpose(mat3(modelViewMatrix)) * vV; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `${M.estudioGLSL}
      varying vec2 vP; varying vec3 vL; varying vec3 vN; varying vec3 vV;
      void main() {
        vec2 fuga = -vL.xy / max(vL.z, 0.2); vec3 c = vec3(0.004, 0.005, 0.01);
        for (int i = 0; i < 4; i++) {
          float k = float(i), r = length(vP + fuga * k * 0.16) * (1.0 + k * 0.1), radio = 0.92 - k * 0.2;
          c = mix(c, vec3(0.03, 0.035, 0.05) * (1.0 - k * 0.2), smoothstep(radio + 0.02, radio, r) * 0.5);
          c += vec3(0.16, 0.2, 0.28) * smoothstep(0.035, 0.0, abs(r - radio)) * (1.0 - k * 0.2);
        }
        vec2 p = vP + fuga * 0.35;
        c += vec3(0.35, 0.12, 0.75) * exp(-dot(p - vec2(-0.2, 0.25), p - vec2(-0.2, 0.25)) * 9.0) * 0.7;      // tratamiento antirreflejos
        c += vec3(0.05, 0.55, 0.5) * exp(-dot(p - vec2(0.25, -0.22), p - vec2(0.25, -0.22)) * 14.0) * 0.6;
        c += vec3(1.3) * smoothstep(0.1, 0.05, length(vP - vec2(-0.38, 0.42)));
        vec3 n = normalize(normalize(vN) + 0.25 * vec3(vP, 0.0)), v = normalize(vV);
        gl_FragColor = vec4(c + estudio(reflect(-v, n), 0.04) * 0.07, 1.0);
      }`,
  });
  function crearLente(r) {
    const grupo = new THREE.Group();
    const perfil = [[r * 0.82, 0.0], [r * 0.84, 0.07], [r * 0.9, 0.085], [r * 0.97, 0.08], [r, 0.06], [r, 0.0]].map((q) => new THREE.Vector2(...q));
    pieza(grupo, new THREE.LatheGeometry(perfil, 64).rotateX(Math.PI / 2), MARCO);
    pieza(grupo, new THREE.CircleGeometry(r * 0.84, 48), CRISTAL, 0, 0, 0.055);
    return grupo;
  }

  function crearTrasera() {
    const grupo = new THREE.Group(), LOGO = M.solido({ color: 0xa9bad6, rugosidad: 0.15 });
    pieza(grupo, new THREE.ShapeGeometry(rectRedondeado(ANCHO - 0.09, ALTO - 0.09, R - 0.045), 24), M.solido({ color: 0x33466b, rugosidad: 0.35 }));
    pieza(grupo, new THREE.ExtrudeGeometry(rectRedondeado(0.86, 0.9, 0.2), { depth: 0.03, bevelEnabled: true, bevelThickness: 0.022, bevelSize: 0.022, bevelSegments: 6, curveSegments: 20 }), M.solido({ color: 0x3d527c, rugosidad: 0.12 }), -0.32, 1.23, 0);
    for (const [x, y] of [[-0.52, 1.44], [-0.52, 1.02], [-0.13, 1.23]]) { const l = crearLente(0.19); l.position.set(x, y, 0.05); grupo.add(l); }
    pieza(grupo, new THREE.CircleGeometry(0.052, 24), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.1, 0.95, 0.7) }), -0.1, 1.55, 0.054);
    pieza(grupo, new THREE.CircleGeometry(0.018, 16), NEGRO, -0.1, 0.92, 0.054);
    pieza(grupo, new THREE.RingGeometry(0.155, 0.185, 6), LOGO, 0, 0, 0.003).rotation.z = Math.PI / 6;
    pieza(grupo, new THREE.CircleGeometry(0.07, 6), LOGO, 0, 0, 0.003).rotation.z = Math.PI / 6;
    grupo.rotation.y = Math.PI;
    grupo.position.z = -PROF / 2 - 0.002;
    return grupo;
  }

  const movil = new THREE.Group(), pantalla = crearPantalla();
  movil.add(crearCuerpo(), pantalla, crearTrasera());
  movil.scale.setScalar(1.42);
  const halo = M.halo({ color: 0x4a5fd0, radio: 4.8, intensidad: 0.42 }), grupo = new THREE.Group();
  grupo.add(halo, movil);
  escena.add(grupo);

  const suave = (x) => { const k = Math.min(1, Math.max(0, x)); return k * k * (3 - 2 * k); };
  return {
    actualizar(t) {
      pantalla.material.uniforms.uT.value = t;
      halo.material.uniforms.uT.value = t;
      const CARA = 7;                                                            // segundos que enseña cada cara
      movil.rotation.y = Math.PI * (Math.floor(t / CARA) + suave((t % CARA - 5.2) / 1.8)) - 0.42 + Math.sin(t * 0.45) * 0.3;
      movil.rotation.x = 0.06 + Math.sin(t * 0.5) * 0.06;
      movil.rotation.z = -0.07 + Math.sin(t * 0.35) * 0.03;
      movil.position.y = Math.sin(t * 0.9) * 0.08;
    },
  };
}
