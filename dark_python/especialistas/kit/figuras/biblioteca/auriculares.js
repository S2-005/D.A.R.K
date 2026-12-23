// BASE: auriculares de estudio cerrados: diadema de cuero cosida, horquillas de acero que abrazan cada casco, tapas de
// aluminio cepillado con aro de luz cian, almohadillas con pliegues y ondas de sonido que vibran al salir.
// Capas (cada una es una función):
//   crearDiadema -> banda forrada con costuras, almohadilla interior y brazos deslizantes graduados.
//   crearCasco   -> horquilla, carcasa torneada, tapa cepillada, aro de luz, rejilla y almohadilla.
//   crearOndas   -> anillos que nacen en cada casco, vibran como una onda de audio y se apagan.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const GRAFITO = M.solido({ color: 0x262a31, rugosidad: 0.4 });
  const CUERO = M.solido({ color: 0x3a2f2b, rugosidad: 0.55, grano: 0.35, escala: 26 });
  const HILO = M.solido({ color: 0xc9a27a, rugosidad: 0.7 });
  const ACERO = M.metal({ color: 0xc3ccd8, rugosidad: 0.14, patina: 0.1 });
  const TAPA = M.metal({ color: 0xaeb8c6, rugosidad: 0.2, cepillado: 1, patina: 0.1 });
  const X = 1.42, Y = -0.25, R = 0.95, OVALO = 0.84;            // centro, radio y estrechez de cada casco

  function pieza(padre, geometria, material, x = 0, y = 0, z = 0) {
    const m = new THREE.Mesh(geometria, material);
    m.position.set(x, y, z);
    padre.add(m);
    return m;
  }
  // Arco de la diadema: medio óvalo que baja recto hacia los cascos.
  class Arco extends THREE.Curve {
    constructor(rx, ry, desde) { super(); Object.assign(this, { rx, ry, desde }); }
    getPoint(u, q = new THREE.Vector3()) {
      const a = this.desde + (Math.PI - 2 * this.desde) * u;
      return q.set(this.rx * Math.cos(a), 0.95 + this.ry * Math.sin(a), 0);
    }
  }
  // Banda de sección ovalada: `grueso` hacia fuera, `ancho` hacia los lados, algo más ancha arriba.
  function banda(arco, grueso, ancho, material, acolchado = 0) {
    const N = 140, K = 28, g = new THREE.TubeGeometry(arco, N, 1, K), p = g.attributes.position, n = g.attributes.normal;
    for (let i = 0; i <= N; i++) {
      const u = i / N, c = arco.getPointAt(u), punta = Math.min(1, Math.min(u, 1 - u) * 14 + 0.25);
      const w = ancho * (0.72 + 0.28 * Math.sin(Math.PI * u)) * Math.sqrt(punta);
      const e = grueso * Math.sqrt(punta) * (1 + acolchado * Math.abs(Math.sin(u * Math.PI * 9)));
      for (let j = 0; j <= K; j++) {
        const k = i * (K + 1) + j;
        p.setXYZ(k, c.x + n.getX(k) * e, c.y + n.getY(k) * e, n.getZ(k) * w);
      }
    }
    g.computeVertexNormals();
    return new THREE.Mesh(g, material);
  }

  function crearDiadema() {
    const grupo = new THREE.Group();
    const fuera = new Arco(X + 0.1, 1.5, 0.02);
    grupo.add(banda(fuera, 0.075, 0.3, CUERO), banda(new Arco(X - 0.03, 1.36, 0.62), 0.11, 0.27, CUERO, 0.35));
    // Costuras: puntadas a los dos lados de la banda.
    const N = 74, puntadas = new THREE.InstancedMesh(new THREE.CapsuleGeometry(0.008, 0.03, 4, 8), HILO, N * 2);
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), arriba = new THREE.Vector3(0, 1, 0), uno = new THREE.Vector3(1, 1, 1);
    for (let k = 0; k < N * 2; k++) {
      const u = 0.06 + 0.88 * (k % N) / (N - 1), c = fuera.getPointAt(u), t = fuera.getTangentAt(u), lado = k < N ? 1 : -1;
      const z = lado * 0.3 * (0.72 + 0.28 * Math.sin(Math.PI * u)) * 0.8;
      m.compose(new THREE.Vector3(c.x + t.y * 0.049, c.y - t.x * 0.049, z), q.setFromUnitVectors(arriba, t), uno);
      puntadas.setMatrixAt(k, m);
    }
    grupo.add(puntadas);
    for (const s of [1, -1]) {
      pieza(grupo, new THREE.CapsuleGeometry(0.1, 0.24, 8, 24).scale(0.9, 1, 1.9), GRAFITO, s * (X + 0.1), 0.98, 0);
      pieza(grupo, new THREE.BoxGeometry(0.035, 0.42, 0.17), ACERO, s * (X + 0.1), 0.78, 0);
      for (let k = 0; k < 4; k++) pieza(grupo, new THREE.BoxGeometry(0.04, 0.008, 0.07), GRAFITO, s * (X + 0.1), 0.7 + k * 0.05, 0);
    }
    return grupo;
  }

  // Pieza torneada con el eje hacia fuera del casco (+z local); `ovalo` la estrecha de delante a atrás.
  function torneado(perfil, material) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(60).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    return new THREE.Mesh(new THREE.LatheGeometry(pts, 96).rotateX(Math.PI / 2), material);
  }

  function crearCasco(s) {
    const grupo = new THREE.Group(), cuerpo = new THREE.Group();
    cuerpo.add(torneado([[0.7, -0.2], [0.9, -0.17], [R, -0.02], [0.92, 0.14], [0.8, 0.22], [0.74, 0.235], [0.7, 0.2], [0.66, 0.19]], GRAFITO));
    cuerpo.add(torneado([[0.6, 0.18], [0.585, 0.24], [0.56, 0.255], [0.3, 0.27], [0.0, 0.275]], TAPA));
    pieza(cuerpo, new THREE.TorusGeometry(0.585, 0.012, 10, 96), ACERO, 0, 0, 0.245);
    const luz = new THREE.MeshBasicMaterial();
    pieza(cuerpo, new THREE.TorusGeometry(0.65, 0.021, 12, 128), luz, 0, 0, 0.205);
    for (let k = 0; k < 26; k++) {                              // respiraderos alrededor de la carcasa
      const a = k / 26 * Math.PI * 2;
      pieza(cuerpo, new THREE.CapsuleGeometry(0.012, 0.05, 4, 8), M_NEGRO, 0.862 * Math.cos(a), 0.862 * Math.sin(a), 0.19).rotation.z = a - Math.PI / 2;
    }
    // Almohadilla: rosquilla blanda con pliegues, y la tela del altavoz dentro.
    const g = new THREE.TorusGeometry(0.66, 0.235, 36, 180), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), y = p.getY(i), z = p.getZ(i), a = Math.atan2(y, x), r = Math.hypot(x, y), borde = Math.max(0, (0.66 - r) / 0.235);
      const pliegue = 1 + 0.035 * borde * Math.sin(a * 34 + 2 * Math.sin(a * 5)) + 0.008 * Math.sin(a * 13);
      p.setXYZ(i, x * pliegue, y * pliegue, z * 0.95);
    }
    g.computeVertexNormals();
    pieza(cuerpo, g, CUERO, 0, 0, -0.34);
    pieza(cuerpo, new THREE.CircleGeometry(0.5, 48), M_NEGRO, 0, 0, -0.3);
    cuerpo.scale.x = OVALO;
    // Horquilla: medio aro de acero de delante a atrás por encima, con sus pivotes.
    const horquilla = pieza(grupo, new THREE.TorusGeometry(R + 0.07, 0.045, 16, 80, Math.PI), ACERO);
    horquilla.scale.set(OVALO + 0.02, 1, 1.3);
    for (const d of [1, -1]) {
      pieza(grupo, new THREE.CylinderGeometry(0.08, 0.08, 0.16, 32).rotateZ(Math.PI / 2), ACERO, d * (R + 0.05) * OVALO, 0, 0);
    }
    pieza(grupo, new THREE.CapsuleGeometry(0.075, 0.14, 8, 20), ACERO, 0, R + 0.09, 0);
    grupo.add(cuerpo);
    cuerpo.rotation.x = 0.06;
    grupo.rotation.y = s * Math.PI / 2;
    grupo.position.set(s * (X + 0.1), Y, 0);
    return { grupo, luz };
  }
  const M_NEGRO = M.solido({ color: 0x0a0c0f, rugosidad: 0.85 });

  function crearOndas() {
    const ondas = [];
    for (const s of [1, -1]) for (let i = 0; i < 4; i++) {
      const material = new THREE.ShaderMaterial({
        uniforms: { uT: { value: 0 }, uU: { value: 0 } },
        vertexShader: `uniform float uT; uniform float uU; varying float vA; varying float vR;
          void main() {
            float a = atan(position.y, position.x); vA = a; vR = (length(position.xy) - 0.94) / 0.06;
            float onda = sin(a * 6.0 + uT * 3.0) * sin(a * 2.0 - uT * 1.7) + 0.25 * sin(a * 14.0 - uT * 5.0);
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position.xy * (0.7 + 0.4 * uU), onda * 0.045 * (0.3 + uU), 1.0);
          }`,
        fragmentShader: `uniform float uU; varying float vA; varying float vR;
          void main() {
            float hilo = exp(-vR * vR * 26.0) * 1.3 + exp(-vR * vR * 4.0) * 0.18 * (1.0 - vR * vR);
            gl_FragColor = vec4(vec3(0.1, 0.6, 0.85) * 0.75 * hilo * smoothstep(0.0, 0.15, uU) * pow(1.0 - uU, 1.6), 1.0);
          }`,
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
      });
      const anillo = new THREE.Mesh(new THREE.RingGeometry(0.88, 1.0, 200, 6), material);
      anillo.rotation.y = s * Math.PI / 2;
      ondas.push({ anillo, u: material.uniforms, s, fase: i / 4 });
    }
    return ondas;
  }

  const cascos = [crearCasco(1), crearCasco(-1)], ondas = crearOndas();
  const auriculares = new THREE.Group();
  auriculares.add(crearDiadema(), ...cascos.map((c) => c.grupo), ...ondas.map((o) => o.anillo));
  for (const h of auriculares.children) h.position.y -= 0.65;
  auriculares.scale.setScalar(1.26);
  const halo = M.halo({ color: 0x1f7fa0, radio: 4.6, intensidad: 0.42 }), grupo = new THREE.Group();
  grupo.add(halo, auriculares);
  escena.add(grupo);

  return {
    actualizar(t) {
      const latido = 0.7 + 0.3 * Math.sin(t * 4.2) * Math.sin(t * 1.3);
      for (const c of cascos) c.luz.color.setRGB(0.25 * latido, 1.9 * latido, 2.6 * latido);
      for (const o of ondas) {
        const u = (t * 0.32 + o.fase) % 1;
        o.u.uT.value = t; o.u.uU.value = u;
        o.anillo.position.x = o.s * (X + 0.42 + u * 0.85);
      }
      halo.material.uniforms.uT.value = t;
      auriculares.rotation.set(0.1 + Math.sin(t * 0.5) * 0.06, 0.5 + Math.sin(t * 0.3) * 0.75, Math.sin(t * 0.4) * 0.04);
      auriculares.position.y = Math.sin(t * 0.9) * 0.08;
    },
  };
}
