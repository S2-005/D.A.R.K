// BASE: taza de café recién servida: porcelana esmaltada con bandas azules y filo dorado, asa de oreja, crema que gira,
// vapor que sube en velos, cucharilla de acero y granos tostados sobre el plato.
// Capas (cada una es una función):
//   torneado     -> perfil [radio, y] suavizado y girado; `pintar` le da color por zonas.
//   crearTaza    -> cuerpo de porcelana con bandas, filo dorado y asa.
//   crearPlato   -> plato con hondo, filo dorado y la sombra de la taza.
//   crearCafe    -> café con crema en remolino, burbujas en el borde y reflejo líquido.
//   crearVapor   -> velos de vapor que se retuercen y se deshacen.
//   crearDetalles -> cucharilla y granos de café.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 9;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const PORCELANA = M.solido({ color: 0xc9c1b4, rugosidad: 0.08, colores: true });
  const ORO = M.metal({ color: 0xe8c078, rugosidad: 0.16, patina: 0.15 });
  const ACERO = M.metal({ color: 0xc9d0d8, rugosidad: 0.12, patina: 0.1 });
  const AZUL = new THREE.Color(0x173a7a), BLANCO = new THREE.Color(1, 1, 1);
  const suave = (a, b, x) => { const k = Math.min(1, Math.max(0, (x - a) / (b - a))); return k * k * (3 - 2 * k); };

  function torneado(perfil, material, puntos = 160) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(puntos).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    return new THREE.Mesh(new THREE.LatheGeometry(pts, 128), material);
  }
  // Color por vértice: `f(radio, y, i)` devuelve [color, sombra 0-1].
  function pintar(malla, f) {
    const p = malla.geometry.attributes.position, col = [];
    for (let i = 0; i < p.count; i++) {
      const [c, s] = f(Math.hypot(p.getX(i), p.getZ(i)), p.getY(i), malla.geometry.attributes.uv.getY(i));
      col.push(c.r * s, c.g * s, c.b * s);
    }
    malla.geometry.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
    return malla;
  }

  function crearTaza() {
    const grupo = new THREE.Group();
    // De la base por fuera hasta el borde (v < 0,5) y de vuelta por dentro.
    grupo.add(pintar(torneado([[0.0, 0.06], [0.4, 0.06], [0.5, 0.0], [0.56, 0.02], [0.55, 0.1], [0.7, 0.24], [0.9, 0.55], [1.01, 0.95], [1.06, 1.24],
      [1.05, 1.27], [1.02, 1.25], [0.96, 0.95], [0.84, 0.55], [0.6, 0.3], [0.0, 0.24]], PORCELANA, 280), (r, y, v) => {
      const fuera = v < 0.63, banda = fuera && ((y > 1.0 && y < 1.12) || (y > 0.945 && y < 0.965)) ? 1 : 0;
      return [BLANCO.clone().lerp(AZUL, banda), fuera ? 0.55 + 0.45 * suave(0.0, 0.35, y) : 0.5 + 0.5 * suave(0.95, 1.22, y)];
    }));
    const filo = new THREE.Mesh(new THREE.TorusGeometry(1.045, 0.017, 12, 128), ORO);
    filo.rotation.x = Math.PI / 2; filo.position.y = 1.262;
    grupo.add(filo);
    // Asa: oreja que se engrosa donde toca la taza.
    const curva = new THREE.CatmullRomCurve3([[0.98, 1.02], [1.25, 1.12], [1.52, 1.0], [1.56, 0.74], [1.36, 0.5], [1.1, 0.4], [0.8, 0.42]].map(([x, y]) => new THREE.Vector3(x, y, 0)));
    const N = 90, K = 20, g = new THREE.TubeGeometry(curva, N, 1, K), p = g.attributes.position, n = g.attributes.normal;
    for (let i = 0; i <= N; i++) {
      const u = i / N, c = curva.getPointAt(u), e = 0.062 + 0.075 * Math.pow(Math.abs(u * 2 - 1), 5);
      for (let j = 0; j <= K; j++) { const k = i * (K + 1) + j; p.setXYZ(k, c.x + n.getX(k) * e, c.y + n.getY(k) * e, n.getZ(k) * e * 1.7); }
    }
    g.computeVertexNormals();
    grupo.add(pintar(new THREE.Mesh(g, PORCELANA), () => [BLANCO, 1]));
    return grupo;
  }

  function crearPlato() {
    const grupo = new THREE.Group();
    grupo.add(pintar(torneado([[0.0, 0.06], [0.55, 0.06], [0.72, 0.08], [0.8, 0.13], [1.2, 0.19], [1.7, 0.3], [2.0, 0.42], [2.04, 0.43], [2.03, 0.4],
      [1.7, 0.24], [1.0, 0.07], [0.85, 0.0], [0.7, 0.02], [0.0, 0.03]], PORCELANA, 240), (r, y, v) => {
      const arriba = v < 0.6, banda = arriba && r > 1.8 && r < 1.92 ? 1 : 0;
      return [BLANCO.clone().lerp(AZUL, banda), arriba ? 0.32 + 0.68 * suave(0.55, 1.25, r) : 0.7];      // sombra bajo la taza
    }));
    const filo = new THREE.Mesh(new THREE.TorusGeometry(2.03, 0.015, 10, 160), ORO);
    filo.rotation.x = Math.PI / 2; filo.position.y = 0.428;
    grupo.add(filo);
    return grupo;
  }

  function crearCafe() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec2 vQ; varying vec3 vN; varying vec3 vV;
        void main() { vQ = position.xy; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL}
        uniform float uT; varying vec2 vQ; varying vec3 vN; varying vec3 vV;
        void main() {
          float r = length(vQ), g = uT * 0.12 + 5.0 * exp(-r * 2.6);                  // más vueltas en el centro
          vec2 q = mat2(cos(g), -sin(g), sin(g), cos(g)) * vQ;
          float n1 = fbm(vec3(q * 2.2, 1.0)), veta = fbm(vec3(q * 3.2 + n1 * 1.6, uT * 0.03));
          float crema = smoothstep(-0.12, 0.42, veta + 0.55 * (r - 0.45));
          vec3 c = mix(vec3(0.05, 0.018, 0.006), vec3(0.5, 0.23, 0.075), crema);
          c = mix(c, vec3(0.82, 0.55, 0.28), smoothstep(0.35, 0.8, veta) * 0.8);
          float burbujas = smoothstep(0.45, 0.75, snoise(vec3(q * 34.0, 2.0))) * smoothstep(0.8, 0.95, r);
          c += vec3(0.35, 0.22, 0.12) * burbujas;
          vec3 n = normalize(normalize(vN) + vec3(0.02 * veta, 0.0, 0.03 * n1)), v = normalize(vV);
          c = c * 1.35 + estudio(reflect(-v, n), 0.08) * (0.05 + 0.7 * pow(1.0 - max(dot(n, v), 0.0), 5.0));
          gl_FragColor = vec4(c * (1.0 - 0.55 * smoothstep(0.93, 0.99, r)), 1.0);
        }`,
    });
    const malla = new THREE.Mesh(new THREE.CircleGeometry(1.0, 96).rotateX(0), material);
    malla.rotation.x = -Math.PI / 2;
    malla.position.y = 1.08;
    return malla;
  }

  function crearVapor() {
    const ANCHO = 2.6, ALTO = 2.7;
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec2 vUv;
        void main() {                                                                // gira sobre su eje vertical hacia la cámara
          vUv = uv; vec4 base = modelMatrix * vec4(0.0, position.y, 0.0, 1.0);
          vec3 mira = cameraPosition - base.xyz, lado = normalize(vec3(mira.z, 0.0, -mira.x));
          base.xyz += lado * position.x * length(modelMatrix[1].xyz);
          gl_Position = projectionMatrix * viewMatrix * base;
        }`,
      fragmentShader: `${M.ruidoGLSL}
        uniform float uT; varying vec2 vUv;
        float velo(vec2 q, float s) {                                                // cinta de humo: cresta de un ruido deformado
          q.x += (0.16 * snoise(vec3(q.y * 0.9 - uT * 0.35, s, uT * 0.08)) + 0.07 * snoise(vec3(q.y * 2.3 - uT * 0.6, s + 4.0, 0.0))) * smoothstep(0.0, 1.6, q.y);
          float w = fbm(vec3(q.x * 1.6, q.y * 0.55 - uT * 0.3, s));
          float cresta = pow(1.0 - abs(snoise(vec3(q.x * 1.9 + w * 1.1, q.y * 0.42 - uT * 0.26, s))), 2.6);
          return cresta * (0.6 + 0.7 * w);
        }
        void main() {
          vec2 q = vec2((vUv.x - 0.5) * ${ANCHO.toFixed(1)}, vUv.y * ${ALTO.toFixed(1)});
          float ancho = 0.42 + 0.2 * q.y, x = q.x / ancho;
          float d = velo(q, 1.0) + 0.7 * velo(q * 1.25 + 3.0, 7.0) + 0.14;
          d *= exp(-x * x * 1.7) * smoothstep(0.0, 0.35, q.y) * pow(1.0 - vUv.y, 1.3) * (1.0 - smoothstep(0.8, 1.0, abs(vUv.x - 0.5) * 2.0));
          float a = clamp(d * 0.3, 0.0, 0.5);
          gl_FragColor = vec4(vec3(1.0, 0.95, 0.9) * a * 1.05, a * 0.7);
        }`,
      transparent: true, depthWrite: false, side: THREE.DoubleSide,
      blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    const malla = new THREE.Mesh(new THREE.PlaneGeometry(ANCHO, ALTO, 1, 12).translate(0, ALTO / 2, 0), material);
    malla.position.y = 1.08;
    malla.renderOrder = 2;
    return malla;
  }

  function crearDetalles() {
    const grupo = new THREE.Group();
    // Cucharilla: mango que se ensancha y pala cóncava.
    const g = new THREE.PlaneGeometry(1, 1, 80, 16), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const u = p.getX(i) + 0.5, w = p.getY(i) * 2, pala = suave(0.66, 0.78, u);
      const ancho = (0.035 + 0.03 * suave(0.35, 0.0, u)) * (1 - pala) + 0.17 * Math.sqrt(Math.max(0, 1 - ((u - 0.85) / 0.152) ** 2)) * pala;
      p.setXYZ(i, u * 2.1, 0.16 * Math.sin(u * Math.PI) * (1 - u) + (pala * 0.09 + 0.012) * (w * w - 1) - 0.02 * pala, w * Math.min(ancho, 1) * (u > 0.995 || u < 0.003 ? 0.6 : 1));
    }
    g.computeVertexNormals();
    ACERO.side = THREE.DoubleSide;
    const cuchara = new THREE.Mesh(g, ACERO);
    cuchara.position.set(-1.25, 0.42, 1.32);
    cuchara.rotation.set(0, 0.12, 0);
    grupo.add(cuchara);
    // Granos: medio elipsoide con su surco.
    const grano = new THREE.SphereGeometry(1, 40, 28), q = grano.attributes.position;
    for (let i = 0; i < q.count; i++) {
      const x = q.getX(i), y = q.getY(i), z = q.getZ(i), surco = y > 0 ? 0.55 * Math.exp(-(((z - 0.12 * Math.sin(x * 3)) / 0.13) ** 2)) * (1 - x * x) : 0;
      q.setXYZ(i, x * 0.15, (y > 0 ? y * 0.55 - surco : y) * 0.085, z * 0.105);
    }
    grano.computeVertexNormals();
    const tostado = M.solido({ color: 0x4a2412, rugosidad: 0.3, grano: 0.12, escala: 40 });
    for (const [a, r, giro] of [[-0.35, 1.5, 0.4], [-0.55, 1.42, 1.9], [-0.42, 1.24, 2.7], [-0.72, 1.58, 0.9], [2.5, 1.46, 2.2]]) {
      const m = new THREE.Mesh(grano, tostado);
      m.position.set(r * Math.cos(a), 0.2 + 0.24 * (r - 1.1), -r * Math.sin(a));
      m.rotation.set(0.25 * (azar() - 0.5), giro, 0.2);
      grupo.add(m);
    }
    return grupo;
  }

  const cafe = crearCafe(), vapor = crearVapor(), taza = new THREE.Group(), servicio = new THREE.Group();
  taza.add(crearTaza(), cafe, vapor);
  taza.position.y = 0.08;
  servicio.add(crearPlato(), taza, crearDetalles());
  servicio.scale.setScalar(1.24);
  servicio.position.y = -1.45;
  const halo = M.halo({ color: 0x9a5a28, radio: 4.6, intensidad: 0.36 }), grupo = new THREE.Group();
  grupo.add(halo, servicio);
  grupo.rotation.x = 0.24;                                      // se inclina para enseñar el café
  escena.add(grupo);

  return {
    actualizar(t) {
      cafe.material.uniforms.uT.value = t;
      vapor.material.uniforms.uT.value = t;
      halo.material.uniforms.uT.value = t;
      servicio.rotation.y = -0.35 + Math.sin(t * 0.18) * 0.7;
    },
  };
}
