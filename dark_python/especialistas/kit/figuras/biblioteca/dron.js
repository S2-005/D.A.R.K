// BASE: dron cuadricóptero de cámara: carcasa aerodinámica clara sobre vientre oscuro, brazos curvos que se afilan,
// motores de aluminio con bobinado de cobre, hélices torcidas con punta naranja, cámara en cardán y patines.
// Capas (cada una es una función):
//   crearCuerpo   -> carcasa, vientre, sensores delanteros, rejillas y piloto de estado.
//   crearCamara   -> cardán de tres piezas con la cámara y su lente tratada.
//   crearBrazo    -> brazo afilado, motor, hélice (aspas y estela de giro) y luz de posición.
//   crearPatines  -> dos patines curvados con sus soportes.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const BLANCO = M.solido({ color: 0xbfc6cf, rugosidad: 0.35 });
  const GRAFITO = M.solido({ color: 0x23272e, rugosidad: 0.45 });
  const NEGRO = M.solido({ color: 0x0b0d10, rugosidad: 0.12 });
  const ALUMINIO = M.metal({ color: 0xc4ccd6, rugosidad: 0.18, cepillado: 0.4, patina: 0.1 });
  const COBRE = M.metal({ color: 0xe39256, rugosidad: 0.3, patina: 0.2 });
  const luz = (r, g, b) => new THREE.MeshBasicMaterial({ color: new THREE.Color(r, g, b) });

  function pieza(padre, geometria, material, x = 0, y = 0, z = 0) {
    const m = new THREE.Mesh(geometria, material);
    m.position.set(x, y, z);
    padre.add(m);
    return m;
  }
  // Caja de esquinas muy redondeadas (superelipsoide): `e` menor = más cuadrada.
  function bloque(ancho, alto, largo, e = 0.55) {
    const g = new THREE.SphereGeometry(1, 64, 40), p = g.attributes.position;
    const f = (v) => Math.sign(v) * Math.pow(Math.abs(v), e);
    for (let i = 0; i < p.count; i++) p.setXYZ(i, f(p.getX(i)) * ancho, f(p.getY(i)) * alto, f(p.getZ(i)) * largo);
    g.computeVertexNormals();
    return g;
  }
  // Tubo que cambia de grosor de r0 a r1 y se aplana en vertical.
  function afilado(puntos, r0, r1, plano, material) {
    const curva = new THREE.CatmullRomCurve3(puntos.map((q) => new THREE.Vector3(...q))), N = 48, K = 20;
    const g = new THREE.TubeGeometry(curva, N, 1, K), p = g.attributes.position, n = g.attributes.normal;
    for (let i = 0; i <= N; i++) {
      const c = curva.getPointAt(i / N), r = r0 + (r1 - r0) * i / N;
      for (let j = 0; j <= K; j++) {
        const k = i * (K + 1) + j, nx = n.getX(k), ny = n.getY(k), nz = n.getZ(k);
        p.setXYZ(k, c.x + nx * r, c.y + ny * r * plano, c.z + nz * r);
        const v = new THREE.Vector3(nx, ny / plano, nz).normalize();
        n.setXYZ(k, v.x, v.y, v.z);
      }
    }
    return new THREE.Mesh(g, material);
  }

  function crearCuerpo() {
    const grupo = new THREE.Group();
    // Carcasa: el morro baja y la cola se estrecha.
    const tapa = bloque(0.56, 0.32, 1.2, 0.72), p = tapa.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const z = p.getZ(i), y = p.getY(i);
      p.setXYZ(i, p.getX(i) * (1 - 0.16 * Math.max(-z, 0)), y > 0 ? y * (1 - 0.22 * Math.max(z, 0) ** 2) : y * 0.55, z);
    }
    tapa.computeVertexNormals();
    pieza(grupo, tapa, BLANCO, 0, 0.06, 0);
    pieza(grupo, bloque(0.5, 0.22, 1.12, 0.7), GRAFITO, 0, -0.1, 0);
    pieza(grupo, bloque(0.3, 0.05, 0.44, 0.45), GRAFITO, 0, 0.35, -0.22);          // tapa de la batería
    for (let k = 0; k < 4; k++) pieza(grupo, bloque(0.035, 0.03, 0.035), luz(0.3, 2.2, 1.3), -0.12 + k * 0.08, 0.395, -0.05);
    for (const s of [1, -1]) {
      const ojo = pieza(grupo, new THREE.CylinderGeometry(0.115, 0.135, 0.1, 40).rotateX(Math.PI / 2), GRAFITO, s * 0.27, 0.05, 1.13);
      ojo.rotation.y = s * 0.2;
      pieza(ojo, new THREE.SphereGeometry(0.095, 32, 16).scale(1, 1, 0.4), NEGRO, 0, 0, 0.045);
      for (let k = 0; k < 5; k++) pieza(grupo, bloque(0.02, 0.05, 0.05, 0.4), GRAFITO, s * 0.535, 0.09, -0.3 + k * 0.13);   // rejillas
    }
    return grupo;
  }

  function crearCamara() {
    const fijo = new THREE.Group(), cabeceo = new THREE.Group();
    pieza(fijo, new THREE.CylinderGeometry(0.15, 0.17, 0.12, 40), ALUMINIO, 0, 0.36, 0);
    fijo.add(afilado([[0, 0.33, -0.02], [0.3, 0.3, -0.04], [0.42, 0.12, 0], [0.4, 0, 0]], 0.06, 0.075, 1, GRAFITO));
    pieza(fijo, new THREE.CylinderGeometry(0.13, 0.13, 0.12, 40).rotateZ(Math.PI / 2), ALUMINIO, 0.36, 0, 0);
    pieza(cabeceo, bloque(0.29, 0.23, 0.25, 0.5), GRAFITO);
    const objetivo = (r, l, z, m) => pieza(cabeceo, new THREE.CylinderGeometry(r, r, l, 56).rotateX(Math.PI / 2), m, 0, 0, z);
    objetivo(0.2, 0.16, 0.28, NEGRO);
    pieza(cabeceo, new THREE.TorusGeometry(0.19, 0.018, 12, 64), ALUMINIO, 0, 0, 0.365);
    pieza(cabeceo, new THREE.TorusGeometry(0.135, 0.012, 12, 64), GRAFITO, 0, 0, 0.365);
    const lente = new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vN; varying vec3 vV; varying vec2 vXY;
        void main() { vXY = position.xy; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} varying vec3 vN; varying vec3 vV; varying vec2 vXY;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV), r = reflect(-v, n);
          float d = length(vXY) / 0.17;
          vec3 c = vec3(0.01, 0.015, 0.03) + vec3(0.25, 0.1, 0.55) * smoothstep(0.35, 0.9, d) * 0.5;       // tratamiento violeta
          c += vec3(0.1, 0.35, 0.5) * smoothstep(0.32, 0.28, length(vXY / 0.17 + v.xy * 0.3)) * 0.5;       // pupila al fondo
          gl_FragColor = vec4(c + estudio(r, 0.03) * vec3(0.45, 0.4, 0.75) * 0.5, 1.0);
        }`,
    });
    pieza(cabeceo, new THREE.SphereGeometry(0.17, 40, 20).scale(1, 1, 0.45), lente, 0, 0, 0.35);
    fijo.add(cabeceo);
    fijo.position.set(0, -0.62, 0.72);
    return { fijo, cabeceo };
  }

  const LARGO = 0.92;                                          // aspa
  function geometriaAspa() {
    const g = new THREE.PlaneGeometry(1, 1, 40, 6), p = g.attributes.position, color = new Float32Array(p.count * 3);
    for (let i = 0; i < p.count; i++) {
      const u = p.getX(i) + 0.5, w = p.getY(i), cuerda = 0.07 + 0.15 * Math.sin(Math.PI * Math.min(1, 0.18 + u * 0.72)) * (1 - 0.55 * u * u);
      const giro = 0.55 - 0.42 * u, z = w * cuerda;
      p.setXYZ(i, u * LARGO, -z * Math.sin(giro) + 0.05 * u * u + 0.02 * (0.25 - w * w), z * Math.cos(giro) - 0.05 * u * u);
      color.set(u > 0.86 ? [6, 1.6, 0.2] : [1, 1, 1], i * 3);     // punta naranja
    }
    g.setAttribute("color", new THREE.BufferAttribute(color, 3));
    g.computeVertexNormals();
    return g;
  }
  const ASPA = geometriaAspa(), MAT_ASPA = M.solido({ color: 0x2b3038, rugosidad: 0.4, colores: true });

  function crearBrazo(x, z) {
    const grupo = new THREE.Group(), sx = Math.sign(x), sz = Math.sign(z);
    grupo.add(afilado([[sx * 0.3, 0.02, sz * 0.5], [sx * 0.75, 0.12, sz * 0.72], [x * 0.8, 0.13, z * 0.86], [x, 0.08, z]], 0.17, 0.1, 0.62, BLANCO));
    pieza(grupo, new THREE.CylinderGeometry(0.2, 0.15, 0.17, 48), GRAFITO, x, 0.09, z);
    pieza(grupo, new THREE.CylinderGeometry(0.155, 0.155, 0.12, 40), COBRE, x, 0.21, z);
    for (let k = 0; k < 12; k++) {                              // imanes: dejan ver el cobre entre ellos
      const a = k * Math.PI / 6;
      pieza(grupo, new THREE.BoxGeometry(0.03, 0.12, 0.055), ALUMINIO, x + 0.175 * Math.cos(a), 0.21, z + 0.175 * Math.sin(a)).rotation.y = -a;
    }
    const perfil = [[0.2, 0], [0.205, 0.05], [0.17, 0.09], [0.07, 0.11], [0.06, 0.17], [0.03, 0.2], [0.0005, 0.205]];
    pieza(grupo, new THREE.LatheGeometry(perfil.map((q) => new THREE.Vector2(...q)), 48), ALUMINIO, x, 0.26, z);
    const helice = new THREE.Group();
    helice.position.set(x, 0.4, z);
    for (const a of [0, Math.PI]) pieza(helice, ASPA, MAT_ASPA).rotation.y = a;
    grupo.add(helice);
    const estela = pieza(grupo, new THREE.CircleGeometry(LARGO, 72).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({
      uniforms: { uGiro: { value: 0 } },
      vertexShader: `varying vec2 vXZ; void main() { vXZ = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform float uGiro; varying vec2 vXZ;
        void main() {
          float r = length(vXZ) / ${LARGO.toFixed(2)}, a = atan(-vXZ.y, vXZ.x) - uGiro;
          float cola = pow(0.5 + 0.5 * cos(a * 2.0), 3.0);                        // más densa junto a cada aspa
          float velo = smoothstep(0.16, 0.4, r) * (1.0 - smoothstep(0.97, 1.0, r)) * (0.05 + 0.14 * cola);
          float punta = smoothstep(0.86, 0.9, r) * (1.0 - smoothstep(0.97, 1.0, r));
          gl_FragColor = vec4(mix(vec3(0.5, 0.6, 0.72), vec3(1.5, 0.45, 0.08), punta) * velo, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    }), x, 0.43, z);
    const piloto = pieza(grupo, bloque(0.075, 0.03, 0.075, 0.8), sz > 0 ? luz(3, 0.25, 0.25) : luz(0.25, 2.6, 0.9), x, -0.01, z);
    return { grupo, helice, estela, piloto };
  }

  function crearPatines() {
    const grupo = new THREE.Group();
    for (const s of [1, -1]) {
      grupo.add(M.tubo([[s * 0.78, -0.92, 0.95], [s * 0.78, -1.0, 0.75], [s * 0.78, -1.0, 0], [s * 0.78, -1.0, -0.75], [s * 0.78, -0.92, -0.95]], 0.045, GRAFITO));
      for (const z of [0.42, -0.42]) grupo.add(afilado([[s * 0.36, -0.2, z * 0.8], [s * 0.58, -0.42, z], [s * 0.74, -0.75, z], [s * 0.78, -1.0, z]], 0.075, 0.045, 1, GRAFITO));
    }
    return grupo;
  }

  const dron = new THREE.Group(), camaraDron = crearCamara();
  const brazos = [[1.42, 1.15], [-1.42, 1.15], [1.42, -1.15], [-1.42, -1.15]].map(([x, z]) => crearBrazo(x, z));
  dron.add(crearCuerpo(), camaraDron.fijo, crearPatines(), ...brazos.map((b) => b.grupo));
  dron.scale.setScalar(1.45);
  const halo = M.halo({ color: 0x3f6fa8, radio: 4.6, intensidad: 0.32 }), grupo = new THREE.Group();
  grupo.add(halo, dron);
  escena.add(grupo);

  return {
    actualizar(t) {
      brazos.forEach((b, i) => {
        const giro = t * 27 * (i === 0 || i === 3 ? 1 : -1);     // cada hélice gira al revés que sus vecinas
        b.helice.rotation.y = giro;
        b.estela.material.uniforms.uGiro.value = giro;
        b.piloto.visible = (t * 1.1 + (i > 1 ? 0.5 : 0)) % 1 < 0.7;
      });
      halo.material.uniforms.uT.value = t;
      dron.position.set(Math.sin(t * 0.7) * 0.12, 0.15 + Math.sin(t * 1.2) * 0.14, 0);
      dron.rotation.set(0.2 + Math.sin(t * 0.8) * 0.05, 0.45 + t * 0.2, -Math.cos(t * 0.7) * 0.07);
      camaraDron.cabeceo.rotation.x = -dron.rotation.x + 0.1 + Math.sin(t * 0.5) * 0.2;       // el cardán compensa el balanceo
    },
  };
}
