// BASE: portátil abierto de aluminio: cuerpo de cantos finos, teclado con letras retroiluminadas, trackpad, bisagra,
// pantalla con un editor de código de verdad que avanza línea a línea, y logotipo encendido en la tapa.
// Capas (cada una es una función):
//   rectRedondeado / placa -> forma 2D con esquinas y su versión con grosor y canto suave.
//   crearTeclado   -> teclas por filas (FILAS), sus letras y la luz que escapa por debajo.
//   crearBase      -> chasis, trackpad, puertos y bisagra.
//   dibujarEditor / dibujarCodigo -> los dos lienzos de la pantalla: el marco fijo y el código que se desplaza.
//   crearTapa      -> tapa, marco negro, pantalla y logotipo.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const W = 3.6, D = 2.45, ALTO = 0.11, PANT = [3.42, 2.14];
  const ALUMINIO = M.metal({ color: 0xc4cad3, rugosidad: 0.3, patina: 0.05 });
  const CANTO = M.metal({ color: 0xc6ced9, rugosidad: 0.14, patina: 0 });
  const NEGRO = M.solido({ color: 0x0c0e12, rugosidad: 0.35 });
  const TECLA = M.solido({ color: 0x1b1e24, rugosidad: 0.6 });

  function rectRedondeado(w, h, r, cx = 0, cy = 0) {
    const s = new THREE.Shape(), x = cx - w / 2, y = cy - h / 2;
    s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.absarc(x + w - r, y + r, r, -Math.PI / 2, 0);
    s.lineTo(x + w, y + h - r); s.absarc(x + w - r, y + h - r, r, 0, Math.PI / 2);
    s.lineTo(x + r, y + h); s.absarc(x + r, y + h - r, r, Math.PI / 2, Math.PI);
    s.lineTo(x, y + r); s.absarc(x + r, y + r, r, Math.PI, Math.PI * 1.5);
    return s;
  }
  // Placa tumbada: ancho en x, fondo en z, apoyada en y = 0.
  function placa(w, h, r, alto, canto, cx = 0, cz = 0) {
    const g = new THREE.ExtrudeGeometry(rectRedondeado(w - canto * 2, h - canto * 2, r, cx, -cz), { depth: alto - canto * 2, bevelEnabled: true, bevelThickness: canto, bevelSize: canto, bevelSegments: 4, curveSegments: 10 });
    return g.rotateX(-Math.PI / 2).translate(0, canto, 0);
  }
  function pieza(padre, geometria, material, x = 0, y = 0, z = 0) {
    const m = new THREE.Mesh(geometria, material);
    m.position.set(x, y, z);
    padre.add(m);
    return m;
  }
  function lienzo(w, h, dibujar) {
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    dibujar(c.getContext("2d"), w, h);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 8;
    return t;
  }

  // Cada tecla: letra o [letra, ancho]. Todas las filas miden 14,5 unidades.
  const FILAS = [
    ["esc", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", ["", 1.5]],
    ["º", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "?", "¡", ["borrar", 1.5]],
    [["tab", 1.5], "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "^", "+", "ç"],
    [["mayús", 1.75], "A", "S", "D", "F", "G", "H", "J", "K", "L", "Ñ", "{", ["intro", 1.75]],
    [["shift", 2.25], "Z", "X", "C", "V", "B", "N", "M", ",", ".", "-", ["shift", 2.25]],
    ["fn", "ctrl", "alt", ["cmd", 1.25], ["", 5.5], ["cmd", 1.25], "alt", "<", "^", ["> ", 0.5 + 0.0]],
  ];

  function crearTeclado() {
    const grupo = new THREE.Group(), ANCHO = 3.12, FONDO = 1.18, u = ANCHO / 14.5, v = FONDO / FILAS.length, Z = -0.42;
    const teclas = [], letras = [];
    FILAS.forEach((fila, f) => {
      let x = -ANCHO / 2;
      const total = fila.reduce((s, k) => s + (Array.isArray(k) ? k[1] : 1), 0), esc = 14.5 / total;
      for (const k of fila) {
        const [letra, w] = Array.isArray(k) ? k : [k, 1], ancho = w * esc * u, z = Z + (f - (FILAS.length - 1) / 2) * v;
        teclas.push(placa(ancho - 0.026, v - 0.026, 0.02, 0.034, 0.008, x + ancho / 2, z));
        letras.push([letra.trim(), (x + ancho / 2 + ANCHO / 2) / ANCHO, (z - Z + FONDO / 2) / FONDO]);
        x += ancho;
      }
    });
    // Todas las teclas en una sola malla.
    const pos = [], nor = [];
    for (const g of teclas) { const q = g.index ? g.toNonIndexed() : g; for (const x of q.attributes.position.array) pos.push(x); for (const x of q.attributes.normal.array) nor.push(x); }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3));
    pieza(grupo, g, TECLA, 0, ALTO - 0.012, 0);
    pieza(grupo, placa(ANCHO + 0.05, FONDO + 0.05, 0.04, 0.004, 0.001, 0, Z), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.07, 0.16, 0.34) }), 0, ALTO - 0.001, 0);
    const textura = lienzo(2048, 776, (c, w, h) => {
      c.fillStyle = "#fff"; c.textAlign = "center"; c.textBaseline = "middle";
      for (const [t, x, y] of letras) { c.font = `${t.length > 1 ? 30 : 52}px "Segoe UI", sans-serif`; c.fillText(t, x * w, y * h); }
    });
    pieza(grupo, new THREE.PlaneGeometry(ANCHO, FONDO).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ map: textura, color: new THREE.Color(0.75, 1.15, 1.7), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }), 0, ALTO + 0.024, Z);
    return grupo;
  }

  function crearBase() {
    const grupo = new THREE.Group();
    pieza(grupo, placa(W, D, 0.15, ALTO, 0.022), ALUMINIO);
    pieza(grupo, placa(1.36, 0.8, 0.05, 0.006, 0.002, 0, 0.72), CANTO, 0, ALTO - 0.003, 0);
    pieza(grupo, placa(1.335, 0.775, 0.045, 0.008, 0.002, 0, 0.72), M.metal({ color: 0xb2b9c4, rugosidad: 0.4, patina: 0 }), 0, ALTO - 0.003, 0);
    pieza(grupo, placa(0.5, 0.05, 0.02, 0.03, 0.006, 0, D / 2 - 0.018), NEGRO, 0, ALTO - 0.022, 0);                // muesca para abrirlo
    for (const s of [1, -1]) {
      for (let k = 0; k < 3; k++) pieza(grupo, new THREE.CapsuleGeometry(0.016, 0.1, 6, 12).rotateX(Math.PI / 2), NEGRO, s * (W / 2 - 0.008), ALTO / 2, -0.75 + k * 0.24);
      for (let k = 0; k < 22; k++) for (let f = 0; f < 2; f++) pieza(grupo, new THREE.CircleGeometry(0.008, 8).rotateX(-Math.PI / 2), NEGRO, s * (1.66 + f * 0.035), ALTO + 0.001, -0.95 + k * 0.05);   // altavoces
    }
    pieza(grupo, new THREE.CylinderGeometry(0.05, 0.05, W * 0.78, 32).rotateZ(Math.PI / 2), NEGRO, 0, ALTO + 0.01, -D / 2 + 0.05);
    return grupo;
  }

  // ---- Pantalla ------------------------------------------------------------------------------------------
  const COLOR = { k: "#c792ea", f: "#82aaff", s: "#c3e88d", n: "#f78c6c", c: "#637196", t: "#d6deeb", v: "#7fdbca" };
  // Cada línea: sangría y trozos «tipo:texto» separados por «|».
  const CODIGO = `0k:class |v:Asistente|t::
1c:# Escucha, piensa y responde.
1k:def |f:__init__|t:(self, voz, memoria):
2t:self.voz = voz
2t:self.memoria = memoria
2t:self.activo = |n:True
0t:
1k:async def |f:escuchar|t:(self):
2k:async for |t:frase |k:in |t:self.voz.|f:microfono|t:():
3k:if not |t:frase:
4k:continue
3t:intencion = |f:interpretar|t:(frase)
3k:await |t:self.|f:responder|t:(intencion)
0t:
1k:async def |f:responder|t:(self, intencion):
2t:contexto = self.memoria.|f:buscar|t:(intencion, |n:8|t:)
2k:match |t:intencion.tipo:
3k:case |s:"luz"|t::
4k:await |f:encender|t:(intencion.sala)
3k:case |s:"musica"|t::
4k:await |f:reproducir|t:(intencion.tema)
3k:case |t:_:
4t:texto = |k:await |f:pensar|t:(contexto)
4k:await |t:self.voz.|f:decir|t:(texto)
0t:
0k:def |f:suavizar|t:(a, b, paso=|n:0.12|t:):
1c:# Acerca un valor a otro sin saltos.
1k:return |t:a + (b - a) * paso
0t:
0k:if |v:__name__ |t:== |s:"__main__"|t::
1t:asistente = |v:Asistente|t:(|f:Voz|t:(), |f:Memoria|t:())
1f:iniciar|t:(asistente.|f:escuchar|t:())
0t:`.split("\n");

  function dibujarCodigo() {
    const PASO = 42;
    return lienzo(1160, PASO * CODIGO.length, (c) => {
      c.textBaseline = "middle"; c.font = '27px Consolas, "Cascadia Code", monospace';
      CODIGO.forEach((linea, i) => {
        const y = (i + 0.5) * PASO;
        c.fillStyle = "#46516f"; c.textAlign = "right"; c.fillText(String(i + 1), 56, y); c.textAlign = "left";
        let x = 92 + Number(linea[0]) * 58;
        for (const trozo of linea.slice(1).split("|")) { c.fillStyle = COLOR[trozo[0]]; const t = trozo.slice(2); c.fillText(t, x, y); x += c.measureText(t).width; }
      });
    });
  }
  // Marco fijo del editor; el hueco del código (x 330-1490, y 84-926) queda transparente.
  function dibujarEditor() {
    return lienzo(1600, 1000, (c, w, h) => {
      const caja = (x, y, a, b, col) => { c.fillStyle = col; c.fillRect(x, y, a, b); };
      const texto = (t, x, y, col, px = 22) => { c.fillStyle = col; c.font = `${px}px "Segoe UI", sans-serif`; c.fillText(t, x, y); };
      c.textBaseline = "middle";
      caja(0, 0, w, 40, "#0a0f1c"); caja(0, 40, 64, h - 40, "#0a0f1c"); caja(64, 40, 266, h - 40, "#0d1424"); caja(330, 40, w - 330, 44, "#0a0f1c"); caja(330, 40, 230, 44, "#121a2e"); caja(330, 40, 230, 3, "#38bdf8");
      ["#ff5f57", "#febc2e", "#28c840"].forEach((q, i) => { c.fillStyle = q; c.beginPath(); c.arc(26 + i * 26, 20, 7.5, 0, 7); c.fill(); });
      texto("asistente.py", 372, 62, "#d6deeb"); texto("voz.py", 590, 62, "#5f6e92"); texto("memoria.py", 700, 62, "#5f6e92");
      texto("PROYECTO", 86, 74, "#5f6e92", 18);
      ["▾ nucleo", "asistente.py", "memoria.py", "voz.py", "▾ interfaz", "teseracto.ts", "ventana.ts", "▸ pruebas", "ajustes.json"].forEach((t, i) => {
        const y = 112 + i * 38, dentro = !/[▾▸]/.test(t) && i < 8;
        if (i === 1) caja(64, y - 18, 266, 36, "#1b2744");
        texto(t, dentro ? 122 : 92, y, i === 1 ? "#e6edf7" : "#8391b3");
      });
      for (let i = 0; i < 5; i++) { c.strokeStyle = i ? "#46516f" : "#38bdf8"; c.lineWidth = 3; c.strokeRect(20, 72 + i * 62, 24, 24); }
      caja(1490, 84, 110, 842, "#0c1322");
      CODIGO.forEach((l, i) => { let x = 1502 + Number(l[0]) * 6; for (const q of l.slice(1).split("|")) { const a = (q.length - 2) * 1.9; c.globalAlpha = 0.6; caja(x, 98 + i * 9, a, 4, COLOR[q[0]]); x += a + 2; } });
      c.globalAlpha = 1; caja(0, 962, w, 38, "#0e7490"); texto("main    0 errores", 26, 981, "#e6fbff", 20); texto("Python    UTF-8    D.A.R.K.", 1300, 981, "#e6fbff", 20);
      caja(330, 926, 1270, 36, "#0d1424"); texto("✓ 128 pruebas correctas", 356, 944, "#7ee787", 20);
    });
  }

  function crearTapa() {
    const grupo = new THREE.Group(), de_pie = (g) => g.rotateX(Math.PI / 2).translate(0, D / 2, 0);
    pieza(grupo, de_pie(placa(W, D, 0.15, 0.06, 0.016)), ALUMINIO, 0, 0, -0.06);
    pieza(grupo, new THREE.ShapeGeometry(rectRedondeado(W - 0.06, D - 0.06, 0.125), 12), NEGRO, 0, D / 2, 0.002);
    const pantalla = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uMarco: { value: dibujarEditor() }, uCodigo: { value: dibujarCodigo() }, uLineas: { value: CODIGO.length } },
      vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL}
        uniform float uT; uniform sampler2D uMarco; uniform sampler2D uCodigo; uniform float uLineas; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() {
          vec2 px = vec2(vUv.x, 1.0 - vUv.y) * vec2(1600.0, 1000.0);
          vec3 c = vec3(0.006, 0.01, 0.022);
          vec2 z = px - vec2(330.0, 84.0);                                                  // zona del código
          float salto = floor(uT * 0.7) + smoothstep(0.0, 0.35, fract(uT * 0.7));           // sube de línea en línea
          float fila = z.y / 42.0 + salto, activa = floor(salto + 0.5) + 11.0;
          vec2 uv = vec2(z.x / 1160.0, 1.0 - fract(fila / uLineas));
          vec4 k = textureGrad(uCodigo, uv, dFdx(vUv) * vec2(1.38, 0.0), dFdy(vUv) * vec2(0.0, 0.7));
          c = mix(c, k.rgb, k.a);
          float aqui = step(activa, fila) * step(fila, activa + 1.0) * step(80.0, z.x);
          c += vec3(0.012, 0.025, 0.055) * aqui;
          c += vec3(0.3, 0.8, 1.0) * aqui * step(abs(z.x - 640.0), 1.6) * step(0.5, fract(uT * 1.1));   // cursor
          vec4 m = texture2D(uMarco, vUv);
          c = mix(c, m.rgb, m.a) * 2.3;
          vec3 n = normalize(vN), v = normalize(vV);
          c += estudio(reflect(-v, n), 0.12) * (0.012 + 0.4 * pow(1.0 - max(dot(n, v), 0.0), 5.0));
          gl_FragColor = vec4(c, 1.0);
        }`,
    });
    pieza(grupo, new THREE.PlaneGeometry(...PANT), pantalla, 0, D / 2 + 0.05, 0.005);
    pieza(grupo, new THREE.CircleGeometry(0.014, 20), M.solido({ color: 0x223355, rugosidad: 0.1 }), 0, D - 0.055, 0.006);
    // Logotipo de la tapa: hexágono encendido.
    pieza(grupo, new THREE.RingGeometry(0.17, 0.205, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.5, 1.5, 2.1), side: THREE.DoubleSide }), 0, D / 2, -0.063).rotation.z = Math.PI / 6;
    pieza(grupo, new THREE.CircleGeometry(0.075, 6), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.5, 1.5, 2.1), side: THREE.DoubleSide }), 0, D / 2, -0.063).rotation.z = Math.PI / 6;
    grupo.position.set(0, ALTO + 0.025, -D / 2 + 0.05);
    grupo.rotation.x = -0.3;
    return { grupo, pantalla };
  }

  // Luz de la pantalla sobre el teclado.
  function crearReflejo() {
    const material = new THREE.ShaderMaterial({
      vertexShader: `varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `varying vec2 vUv;
        void main() { float x = abs(vUv.x - 0.5) * 2.0; gl_FragColor = vec4(vec3(0.06, 0.13, 0.24) * pow(vUv.y, 1.6) * (1.0 - x * x * x), 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    return new THREE.Mesh(new THREE.PlaneGeometry(W - 0.1, D - 0.2).rotateX(-Math.PI / 2).translate(0, ALTO + 0.03, 0), material);
  }

  const portatil = new THREE.Group(), tapa = crearTapa();
  portatil.add(crearBase(), crearTeclado(), tapa.grupo, crearReflejo());
  portatil.scale.setScalar(1.32);
  const halo = M.halo({ color: 0x2f6fc4, radio: 4.8, intensidad: 0.42 }), grupo = new THREE.Group();
  grupo.add(halo, portatil);
  grupo.rotation.x = 0.3;
  escena.add(grupo);

  return {
    actualizar(t) {
      tapa.pantalla.uniforms.uT.value = t;
      halo.material.uniforms.uT.value = t;
      portatil.rotation.y = -0.35 + Math.sin(t * 0.3) * 0.5;
      portatil.position.y = -1.35 + Math.sin(t * 0.8) * 0.06;
    },
  };
}
