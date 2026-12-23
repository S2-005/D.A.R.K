// BASE: maquinaria de reloj. Ruedas de latón, acero y cobre en tres planos que engranan de verdad (mismo módulo de
// diente, giro a su proporción exacta), con radios calados, ejes con rubí, un volante que late y un aro exterior.
// Capas (cada una es una función; para otra máquina cambia RUEDAS):
//   RUEDAS         -> datos: dientes, material y con quién engrana (o con quién comparte eje) cada rueda.
//   formaRueda     -> perfil 2D: dientes de flanco curvo, ventanas entre radios y agujero del eje.
//   crearRueda     -> rueda extruida con bisel, cubo torneado, eje, tornillos y rubí.
//   crearVolante   -> volante con espiral que oscila: el latido del mecanismo.
//   crearAro       -> aro exterior con marcas de minuto y puentes que sujetan los ejes.
//   crearAmbiente  -> resplandor cálido detrás y motas de polvo dorado.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const MODULO = 0.09;                       // tamaño del diente: igual en todas o no engranarían
  const PLANO = 0.4;                         // separación entre planos de ruedas
  const radioDe = (dientes) => dientes * MODULO / 2;

  let semilla = 5;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);

  const METALES = {
    laton: M.metal({ color: 0xe9c277, rugosidad: 0.24, cepillado: 0.8, patina: 0.35 }),
    acero: M.metal({ color: 0xc3ccd8, rugosidad: 0.16, cepillado: 0.6, patina: 0.15 }),
    cobre: M.metal({ color: 0xe79d7c, rugosidad: 0.26, cepillado: 0.8, patina: 0.4 }),
    oscuro: M.metal({ color: 0x7c8492, rugosidad: 0.3, cepillado: 0.4, patina: 0.3 }),
  };

  // `engrana`: índice de la rueda que la mueve, hacia el ángulo `hacia`. `eje`: comparte eje (y giro) con esa rueda.
  const RUEDAS = [
    { dientes: 36, metal: "laton", radios: 6, x: -0.75, y: -0.4, plano: 0 },
    { dientes: 16, metal: "acero", radios: 0, engrana: 0, hacia: 0.62 },
    { dientes: 26, metal: "cobre", radios: 5, eje: 1, plano: -1 },
    { dientes: 12, metal: "acero", radios: 0, engrana: 2, hacia: -1.4 },
    { dientes: 18, metal: "laton", radios: 4, eje: 3, plano: 1 },
    { dientes: 14, metal: "oscuro", radios: 0, eje: 0, plano: 1 },
    { dientes: 20, metal: "cobre", radios: 5, engrana: 5, hacia: 2.25 },
  ];
  // Posición de cada rueda a partir de la que la mueve.
  for (const r of RUEDAS) {
    r.radio = radioDe(r.dientes);
    if (r.engrana !== undefined) {
      const a = RUEDAS[r.engrana], d = a.radio + r.radio;
      Object.assign(r, { x: a.x + d * Math.cos(r.hacia), y: a.y + d * Math.sin(r.hacia), plano: a.plano });
    } else if (r.eje !== undefined) Object.assign(r, { x: RUEDAS[r.eje].x, y: RUEDAS[r.eje].y });
  }
  // Giro de cada rueda en el instante t: el diente de una cae siempre en el hueco de la otra.
  function giros(t) {
    const g = [];
    RUEDAS.forEach((r, i) => {
      if (r.engrana !== undefined) {
        const a = RUEDAS[r.engrana];
        g[i] = r.hacia + Math.PI - Math.PI / r.dientes + (r.hacia - g[r.engrana]) * a.dientes / r.dientes;
      } else g[i] = r.eje !== undefined ? g[r.eje] : t * 0.22;
    });
    return g;
  }

  // ---- Rueda ---------------------------------------------------------------------------------------------
  function formaRueda(r) {
    const forma = new THREE.Shape(), paso = Math.PI * 2 / r.dientes;
    // Medio ancho del diente (en fracción de paso) según la altura: flanco curvo, punta estrecha.
    const FLANCO = [[-1.15, 0.31], [-0.6, 0.27], [0, 0.232], [0.5, 0.175], [0.92, 0.10]];
    for (let k = 0; k < r.dientes; k++) {
      const poner = (h, w) => {
        const a = (k + w) * paso, rr = r.radio + h * MODULO;
        if (k === 0 && h === FLANCO[0][0] && w < 0) forma.moveTo(rr * Math.cos(a), rr * Math.sin(a));
        else forma.lineTo(rr * Math.cos(a), rr * Math.sin(a));
      };
      for (const [h, w] of FLANCO) poner(h, -w);
      for (const [h, w] of [...FLANCO].reverse()) poner(h, w);
    }
    // Ventanas: sectores entre radios, con las esquinas redondeadas.
    const dentro = r.radio * 0.36, fuera = r.radio - MODULO * 3.2;
    for (let k = 0; k < r.radios; k++) {
      const medio = Math.PI / r.radios, ancho = 0.055 + r.radio * 0.03, c = (k + 0.5) * medio * 2, hueco = new THREE.Path();
      const a1 = medio - ancho / dentro, a2 = medio - ancho / fuera, q = 0.16;
      const pt = (rr, a) => [rr * Math.cos(c + a), rr * Math.sin(c + a)];
      const N = 14, ir = fuera - dentro;
      hueco.moveTo(...pt(dentro + ir * q, -a1));
      hueco.lineTo(...pt(fuera - ir * q, -a2));
      hueco.quadraticCurveTo(...pt(fuera, -a2), ...pt(fuera, -a2 * (1 - q)));
      for (let i = 1; i <= N; i++) hueco.lineTo(...pt(fuera, a2 * (1 - q) * (2 * i / N - 1)));
      hueco.quadraticCurveTo(...pt(fuera, a2), ...pt(fuera - ir * q, a2));
      hueco.lineTo(...pt(dentro + ir * q, a1));
      hueco.quadraticCurveTo(...pt(dentro, a1), ...pt(dentro, a1 * (1 - q)));
      for (let i = 1; i <= N; i++) hueco.lineTo(...pt(dentro, a1 * (1 - q) * (1 - 2 * i / N)));
      hueco.quadraticCurveTo(...pt(dentro, -a1), ...pt(dentro + ir * q, -a1));
      forma.holes.push(hueco);
    }
    return forma;
  }

  // Pieza torneada: perfil [radio, z] girado alrededor del eje z.
  function torneado(perfil, material) {
    const g = new THREE.LatheGeometry(perfil.map(([r, z]) => new THREE.Vector2(r, z)), 48);
    g.rotateX(Math.PI / 2);
    return new THREE.Mesh(g, material);
  }

  function crearRubi(radio) {
    const material = new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vN; varying vec3 vV;
        void main() { vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} varying vec3 vN; varying vec3 vV;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV);
          float f = max(dot(n, v), 0.0);
          vec3 color = mix(vec3(0.95, 0.05, 0.16), vec3(0.28, 0.0, 0.05), f) + vec3(1.1, 0.12, 0.2) * pow(f, 10.0);
          gl_FragColor = vec4(color + 0.35 * estudio(reflect(-v, n), 0.03), 1.0);
        }`,
    });
    const g = new THREE.SphereGeometry(radio, 32, 16);
    g.scale(1, 1, 0.55);
    return new THREE.Mesh(g, material);
  }

  function crearRueda(r) {
    const grupo = new THREE.Group(), grosor = r.radios ? 0.12 : 0.2;
    const g = new THREE.ExtrudeGeometry(formaRueda(r), {
      depth: grosor, bevelEnabled: true, bevelThickness: 0.016, bevelSize: 0.012, bevelOffset: -0.012, bevelSegments: 2,
    });
    g.translate(0, 0, -grosor / 2);
    grupo.add(new THREE.Mesh(g, METALES[r.metal]));
    const h = grosor / 2 + 0.016, c = Math.min(r.radio * 0.27, 0.3);
    // Resalte junto al borde y cubo central, por las dos caras.
    for (const cara of [1, -1]) {
      const cubo = torneado([[c, h - 0.01], [c, h + 0.03], [c * 0.9, h + 0.05], [c * 0.62, h + 0.05], [c * 0.55, h + 0.085], [0.001, h + 0.09]],
        METALES[r.metal === "acero" ? "laton" : "acero"]);
      if (cara < 0) cubo.rotation.y = Math.PI;
      grupo.add(cubo);
      const rubi = crearRubi(c * 0.36);
      rubi.position.z = cara * (h + 0.09);
      grupo.add(rubi);
      if (r.radios) for (let k = 0; k < 3; k++) {              // tornillos del cubo
        const a = k * 2.0944, t = torneado([[0.034, 0], [0.034, 0.02], [0.024, 0.03], [0.001, 0.03]], METALES.oscuro);
        t.position.set(c * 0.77 * Math.cos(a), c * 0.77 * Math.sin(a), cara * (h + 0.05));
        if (cara < 0) t.rotation.y = Math.PI;
        grupo.add(t);
      }
    }
    grupo.position.set(r.x, r.y, r.plano * PLANO);
    return grupo;
  }

  // ---- Volante, aro y ambiente ---------------------------------------------------------------------------
  function crearVolante() {
    const fijo = new THREE.Group(), gira = new THREE.Group(), R = 0.6;
    gira.add(new THREE.Mesh(new THREE.TorusGeometry(R, 0.045, 12, 96), METALES.laton));
    for (let k = 0; k < 3; k++) {
      const brazo = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.034, R, 12).translate(0, R / 2, 0), METALES.laton);
      brazo.rotation.z = k * 2.0944;
      gira.add(brazo);
    }
    for (let k = 0; k < 12; k++) {                              // pesas de ajuste
      const pesa = new THREE.Mesh(new THREE.CylinderGeometry(0.026, 0.026, 0.07, 12), METALES.acero);
      pesa.position.set((R + 0.06) * Math.cos(k * 0.5236), (R + 0.06) * Math.sin(k * 0.5236), 0);
      pesa.rotation.z = k * 0.5236 - Math.PI / 2;
      gira.add(pesa);
    }
    const espiral = [];
    for (let i = 0; i <= 160; i++) {
      const u = i / 160, a = u * 6 * Math.PI * 2, r = 0.09 + 0.33 * u;
      espiral.push(new THREE.Vector3(r * Math.cos(a), r * Math.sin(a), 0.09));
    }
    const muelle = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(espiral), 420, 0.0075, 5), METALES.acero);
    const centro = crearRubi(0.075);
    centro.position.z = 0.12;
    fijo.add(gira, muelle, centro);
    fijo.position.set(0.0, 1.85, PLANO * 0.9);
    return { fijo, gira, muelle };
  }

  function crearAro() {
    const grupo = new THREE.Group(), R = 2.95;
    grupo.add(torneado([[R - 0.13, -0.1], [R - 0.13, 0.1], [R - 0.1, 0.13], [R + 0.1, 0.13], [R + 0.13, 0.1], [R + 0.13, -0.1], [R + 0.1, -0.13], [R - 0.1, -0.13], [R - 0.13, -0.1]], METALES.oscuro));
    grupo.add(new THREE.Mesh(new THREE.TorusGeometry(R - 0.14, 0.022, 8, 160), METALES.laton));
    const marcas = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 0.03), METALES.laton, 60);
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), z = new THREE.Vector3(0, 0, 1);
    for (let k = 0; k < 60; k++) {
      const a = k * Math.PI / 30, hora = k % 5 === 0;
      m.compose(new THREE.Vector3(R * Math.cos(a), R * Math.sin(a), 0.14), q.setFromAxisAngle(z, a), new THREE.Vector3(hora ? 0.17 : 0.08, hora ? 0.045 : 0.018, 1));
      marcas.setMatrixAt(k, m);
    }
    grupo.add(marcas);
    // Puentes: de cada eje al punto más cercano del aro, por detrás de las ruedas.
    for (const i of [0, 1, 3, 6]) {
      const r = RUEDAS[i], a = Math.atan2(r.y, r.x), z0 = -PLANO * 1.75;
      const desde = new THREE.Vector3(r.x, r.y, z0), hasta = new THREE.Vector3(R * Math.cos(a), R * Math.sin(a), z0 * 0.2);
      const puente = new THREE.Mesh(new THREE.CapsuleGeometry(0.075, desde.distanceTo(hasta), 8, 16), METALES.oscuro);
      puente.position.lerpVectors(desde, hasta, 0.5);
      puente.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), hasta.clone().sub(desde).normalize());
      const eje = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, PLANO * 3.1, 20).rotateX(Math.PI / 2), METALES.acero);
      eje.position.set(r.x, r.y, -PLANO * 0.2);
      grupo.add(puente, eje);
    }
    return grupo;
  }

  function crearAmbiente() {
    const material = new THREE.ShaderMaterial({
      vertexShader: `varying vec2 vXY;
        void main() {
          vXY = position.xy;
          float escala = length(modelMatrix[1].xyz);
          vec4 centro = modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0);
          gl_Position = projectionMatrix * (centro + vec4(position.xy, -2.0, 0.0) * escala);
        }`,
      fragmentShader: `varying vec2 vXY;
        void main() {
          float d = length(vXY) / 4.6;
          float luz = pow(max(1.0 - d, 0.0), 2.4);
          gl_FragColor = vec4(vec3(0.34, 0.17, 0.055) * luz, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const brillo = new THREE.Mesh(new THREE.PlaneGeometry(9.2, 9.2), material);
    brillo.renderOrder = -1;
    const posiciones = [], colores = [];
    for (let k = 0; k < 130; k++) {
      const a = azar() * 6.28, r = 3.4 * Math.sqrt(azar()), b = 0.15 + 0.6 * azar();
      posiciones.push(r * Math.cos(a), r * Math.sin(a), (azar() - 0.5) * 3);
      colores.push(b, b * 0.72, b * 0.36);
    }
    return { brillo, polvo: M.particulas({ posiciones, colores, tamano: 0.035 }) };
  }

  // ---- Montaje -------------------------------------------------------------------------------------------
  const ruedas = RUEDAS.map(crearRueda), volante = crearVolante(), { brillo, polvo } = crearAmbiente();
  const maquina = new THREE.Group();
  maquina.add(crearAro(), ...ruedas, volante.fijo);
  const grupo = new THREE.Group();
  grupo.add(brillo, maquina, polvo);
  grupo.scale.setScalar(0.95);
  escena.add(grupo);

  return {
    actualizar(t, dt) {
      giros(t).forEach((g, i) => { ruedas[i].rotation.z = g; });
      const latido = Math.sin(t * 5.0);
      volante.gira.rotation.z = latido * 1.9;
      volante.muelle.scale.setScalar(1 + latido * 0.09);        // la espiral respira con el volante
      maquina.rotation.set(-0.1 + Math.sin(t * 0.23) * 0.05, 0.1 + Math.sin(t * 0.17) * 0.22, 0);
      polvo.rotation.z = t * 0.02;
    },
  };
}
