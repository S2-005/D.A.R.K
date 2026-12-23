// BASE: robot ayudante que flota: casco blanco redondeado, visera de cristal negro con ojos que miran, parpadean y
// sonríen, orejas con aro de luz, antena, pecho con ecualizador, manos con dedos que saludan y propulsor cian.
// Capas (cada una es una función):
//   volumen / parche -> cuerpo de esquinas redondas y una lámina pegada a su superficie (visera, pantalla).
//   crearCabeza  -> casco, visera con la cara dibujada en el shader, orejas y antena.
//   crearCuerpo  -> torso, juntas, cuello articulado y pantalla del pecho.
//   crearMano    -> palma, tres dedos y pulgar articulados.
//   crearPropulsor -> tobera, chorro de luz y su reflejo en el suelo.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const BLANCO = M.solido({ color: 0xc3cad3, rugosidad: 0.15 });
  const GRAFITO = M.solido({ color: 0x20242b, rugosidad: 0.4 });
  const ACERO = M.metal({ color: 0xc3ccd8, rugosidad: 0.16, patina: 0.1 });
  const LUZ = new THREE.MeshBasicMaterial({ color: new THREE.Color(0.3, 2.1, 2.7) });
  const CORAL = new THREE.MeshBasicMaterial();

  function pieza(padre, geometria, material, x = 0, y = 0, z = 0) {
    const m = new THREE.Mesh(geometria, material);
    m.position.set(x, y, z);
    padre.add(m);
    return m;
  }
  // Volumen { a, b, c, e, afina }: semiejes, cuadratura (1 = esfera) y cuánto se estrecha hacia abajo.
  const estrecha = (v, y) => 1 - v.afina * (0.5 - 0.5 * y / v.b);
  function volumen(v) {
    const g = new THREE.SphereGeometry(1, 80, 56), p = g.attributes.position, f = (x) => Math.sign(x) * Math.abs(x) ** v.e;
    for (let i = 0; i < p.count; i++) {
      const y = f(p.getY(i)) * v.b, k = estrecha(v, y);
      p.setXYZ(i, f(p.getX(i)) * v.a * k, y, f(p.getZ(i)) * v.c * k);
    }
    g.computeVertexNormals();
    return g;
  }
  // Lámina de ancho x alto centrada en (0, cy), pegada a la cara delantera del volumen y separada `sale`.
  function parche(v, ancho, alto, cy, sale) {
    const g = new THREE.PlaneGeometry(ancho, alto, 48, 32), p = g.attributes.position, q = 2 / v.e;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), y = p.getY(i) + cy, k = estrecha(v, y);
      p.setXYZ(i, x, y, v.c * k * Math.max(1 - Math.abs(x / v.a / k) ** q - Math.abs(y / v.b) ** q, 0) ** (1 / q) + sale);
    }
    g.computeVertexNormals();
    return g;
  }
  // Cristal con una imagen dentro: `dibujo` es GLSL que recibe `p` (en unidades reales) y suma luz a `c`.
  function cristal(ancho, alto, esquina, dibujo) {
    return new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uMira: { value: new THREE.Vector2() }, uCierre: { value: 0 }, uFeliz: { value: 0 } },
      vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL}
        uniform float uT; uniform vec2 uMira; uniform float uCierre; uniform float uFeliz; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        float caja(vec2 p, vec2 m, float r) { vec2 d = abs(p) - m + r; return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - r; }
        void main() {
          vec2 p = (vUv - 0.5) * vec2(${ancho.toFixed(3)}, ${alto.toFixed(3)});
          float d = caja(p, vec2(${(ancho / 2).toFixed(3)}, ${(alto / 2).toFixed(3)}), ${esquina.toFixed(3)});
          if (d > 0.0) discard;
          vec3 n = normalize(vN), v = normalize(vV), c = vec3(0.006, 0.01, 0.018);
          ${dibujo}
          c += estudio(reflect(-v, n), 0.03) * (0.05 + 0.6 * pow(1.0 - max(dot(n, v), 0.0), 4.0));
          c = mix(c, vec3(0.05, 0.06, 0.075), smoothstep(-0.035, -0.02, d));                      // junta de goma
          gl_FragColor = vec4(c, 1.0);
        }`,
    });
  }

  const CASCO = { a: 1.12, b: 0.86, c: 0.92, e: 0.74, afina: 0.06 }, TORSO = { a: 0.8, b: 0.88, c: 0.68, e: 0.86, afina: 0.36 };

  function crearCabeza() {
    const grupo = new THREE.Group();
    pieza(grupo, volumen(CASCO), BLANCO);
    const cara = cristal(1.72, 1.06, 0.42, `
          float barrido = 0.82 + 0.18 * sin(p.y * 170.0);
          for (int i = 0; i < 2; i++) {
            float s = i == 0 ? -1.0 : 1.0;
            vec2 q = p - vec2(s * 0.38, 0.05) - uMira;
            float ojo = caja(q, vec2(0.135, max(0.215 * (1.0 - uCierre), 0.016)), min(0.135, max(0.215 * (1.0 - uCierre), 0.016)));
            float arco = abs(length(q + vec2(0.0, 0.1)) - 0.17) - 0.042; arco = max(arco, -(q.y + 0.06));   // ojo contento: ^
            float dd = mix(ojo, arco, uFeliz);
            c += vec3(0.16, 1.5, 2.0) * smoothstep(0.008, -0.012, dd) * barrido * (0.8 + 0.9 * smoothstep(-0.15, 0.2, q.y));
            c += vec3(0.03, 0.45, 0.62) * exp(-max(dd, 0.0) * 11.0) * 0.4;
          }
          float boca = max(abs(length(p - vec2(uMira.x, -0.12 + uMira.y)) - 0.17) - 0.017, p.y + 0.24 - uMira.y);
          c += vec3(0.16, 1.5, 2.0) * smoothstep(0.006, -0.006, boca) * barrido + vec3(0.03, 0.45, 0.62) * exp(-max(boca, 0.0) * 22.0) * 0.2;`);
    pieza(grupo, parche(CASCO, 1.72, 1.06, -0.02, 0.012), cara);
    for (const s of [1, -1]) {
      const oreja = new THREE.Group();
      const perfil = [[0.36, -0.12], [0.38, 0.0], [0.34, 0.09], [0.26, 0.12], [0.24, 0.09], [0.0005, 0.09]].map((q) => new THREE.Vector2(...q));
      pieza(oreja, new THREE.LatheGeometry(perfil, 56), GRAFITO);
      pieza(oreja, new THREE.TorusGeometry(0.29, 0.022, 12, 64).rotateX(Math.PI / 2), LUZ, 0, 0.115, 0);
      pieza(oreja, new THREE.CylinderGeometry(0.17, 0.2, 0.07, 48), ACERO, 0, 0.11, 0);
      oreja.rotation.z = -s * Math.PI / 2;
      oreja.position.set(s * 1.1, 0, -0.05);
      grupo.add(oreja);
    }
    pieza(grupo, new THREE.CylinderGeometry(0.09, 0.15, 0.1, 40), GRAFITO, 0, 0.87, -0.05);
    pieza(grupo, new THREE.CylinderGeometry(0.018, 0.028, 0.38, 16), ACERO, 0, 1.08, -0.05);
    pieza(grupo, new THREE.SphereGeometry(0.075, 32, 24), CORAL, 0, 1.3, -0.05);
    return { grupo, cara };
  }

  function crearCuerpo() {
    const grupo = new THREE.Group();
    pieza(grupo, volumen(TORSO), BLANCO);
    for (let k = 0; k < 3; k++) pieza(grupo, new THREE.TorusGeometry(0.27 - 0.025 * k, 0.05, 14, 56).rotateX(Math.PI / 2), GRAFITO, 0, 0.88 + k * 0.075, 0);   // cuello
    const pecho = cristal(0.78, 0.5, 0.16, `
          float barraN = floor((p.x + 0.39) * 14.0), fx = fract((p.x + 0.39) * 14.0);
          float h = 0.05 + 0.27 * abs(sin(uT * 2.3 + barraN * 1.7) * sin(uT * 1.1 + barraN * 0.6)) * (1.0 - 0.8 * pow(abs(p.x) / 0.39, 2.0));
          float barra = smoothstep(0.08, 0.16, fx) * smoothstep(0.92, 0.84, fx) * step(abs(p.x), 0.31) * step(abs(p.y), h) * step(0.25, fract(p.y * 34.0));
          c += mix(vec3(0.1, 1.2, 1.7), vec3(0.6, 0.5, 2.2), smoothstep(0.0, 0.2, abs(p.y))) * barra;`);
    pieza(grupo, parche(TORSO, 0.78, 0.5, 0.2, 0.012), pecho);
    for (const s of [1, -1]) {                                  // hombreras: de ahí «cuelgan» las manos flotantes
      const h = pieza(grupo, new THREE.SphereGeometry(0.2, 40, 24).scale(0.55, 1, 1), GRAFITO, s * 0.76, 0.4, 0);
      pieza(h, new THREE.TorusGeometry(0.13, 0.018, 12, 48).rotateY(Math.PI / 2), LUZ, s * 0.09, 0, 0);
    }
    return { grupo, pecho };
  }

  // Mano con los dedos hacia +y y la palma hacia +z. `s`: 1 derecha, -1 izquierda.
  function crearMano(s) {
    const grupo = new THREE.Group(), dedos = [];
    pieza(grupo, volumen({ a: 0.25, b: 0.25, c: 0.15, e: 0.75, afina: 0.25 }), BLANCO);
    pieza(grupo, new THREE.TorusGeometry(0.15, 0.045, 14, 48).rotateX(Math.PI / 2), GRAFITO, 0, -0.26, 0);
    pieza(grupo, new THREE.TorusGeometry(0.12, 0.016, 10, 48).rotateX(Math.PI / 2), LUZ, 0, -0.32, 0);
    const dedo = (x, y, giro) => {
      const base = new THREE.Group(), punta = new THREE.Group();
      base.position.set(x, y, 0); base.rotation.z = giro;
      pieza(base, new THREE.SphereGeometry(0.066, 24, 16), GRAFITO);
      pieza(base, new THREE.CapsuleGeometry(0.064, 0.09, 8, 24), BLANCO, 0, 0.1, 0);
      punta.position.y = 0.2;
      pieza(punta, new THREE.SphereGeometry(0.058, 24, 16), GRAFITO);
      pieza(punta, new THREE.CapsuleGeometry(0.059, 0.08, 8, 24), BLANCO, 0, 0.08, 0);
      base.add(punta); grupo.add(base);
      dedos.push({ base, punta });
    };
    dedo(-0.16, 0.24, 0.14); dedo(0, 0.28, 0); dedo(0.16, 0.24, -0.14); dedo(-s * 0.25, -0.02, s * 1.0);
    grupo.scale.setScalar(1.1);
    return { grupo, dedos, s };
  }

  function crearPropulsor() {
    const grupo = new THREE.Group();
    const perfil = [[0.2, 0.16], [0.36, 0.1], [0.4, 0.0], [0.34, -0.1], [0.28, -0.1], [0.24, 0.0]].map((q) => new THREE.Vector2(...q));
    pieza(grupo, new THREE.LatheGeometry(perfil, 64), GRAFITO, 0, -0.86, 0);
    pieza(grupo, new THREE.TorusGeometry(0.31, 0.02, 12, 64).rotateX(Math.PI / 2), LUZ, 0, -0.97, 0);
    const chorro = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}
        uniform float uT; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() {
          float suave = pow(abs(dot(normalize(vN), normalize(vV))), 1.6), y = vUv.y;               // sin borde de cono
          float onda = 0.75 + 0.25 * sin(y * 34.0 + uT * 9.0), gas = 0.75 + 0.5 * snoise(vec3(vUv.x * 9.0, y * 3.0 + uT * 1.6, 1.0));
          gl_FragColor = vec4(vec3(0.1, 0.75, 1.0) * suave * pow(y, 1.7) * onda * gas * 0.65, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    });
    pieza(grupo, new THREE.CylinderGeometry(0.27, 0.62, 0.95, 64, 1, true), chorro, 0, -1.45, 0);
    return { grupo, chorro };
  }

  function crearSuelo() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uAlto: { value: 0 } },
      vertexShader: `varying vec2 vXZ; void main() { vXZ = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform float uT; uniform float uAlto; varying vec2 vXZ;
        void main() {
          float r = length(vXZ), onda = exp(-pow((r - fract(uT * 0.45) * 1.9) * 7.0, 2.0)) * (1.0 - fract(uT * 0.45)) * 0.3;
          float l = (exp(-r * r * 2.2) * (0.55 - uAlto) + exp(-r * 1.9) * 0.16 + onda) * (1.0 - smoothstep(1.4, 2.3, r));
          gl_FragColor = vec4(vec3(0.08, 0.62, 0.85) * l, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    return new THREE.Mesh(new THREE.PlaneGeometry(4.6, 4.6).rotateX(-Math.PI / 2), material);
  }

  const cabeza = crearCabeza(), cuerpo = crearCuerpo(), manos = [crearMano(1), crearMano(-1)], propulsor = crearPropulsor(), suelo = crearSuelo();
  const robot = new THREE.Group(), grupo = new THREE.Group();
  cabeza.grupo.position.y = 1.87;
  robot.add(cabeza.grupo, cuerpo.grupo, propulsor.grupo, ...manos.map((m) => m.grupo));
  suelo.position.y = -2.1;
  const halo = M.halo({ color: 0x2a7fa8, radio: 4.6, intensidad: 0.36 });
  grupo.add(halo, suelo, robot);
  grupo.scale.setScalar(1.08);
  grupo.position.y = -0.55;
  escena.add(grupo);

  const suave = (a, b, x) => { const k = Math.min(1, Math.max(0, (x - a) / (b - a))); return k * k * (3 - 2 * k); };
  return {
    actualizar(t) {
      const ciclo = t % 9, saluda = suave(0.6, 1.4, ciclo) * suave(5.2, 4.3, ciclo);              // saluda al empezar cada ciclo
      const cara = cabeza.cara.uniforms, guiño = t % 3.7;
      cara.uT.value = t;
      cara.uFeliz.value = suave(0.5, 1, saluda);
      cara.uCierre.value = Math.max(0, 1 - Math.abs(guiño - 3.5) / 0.09);
      cara.uMira.value.set(0.09 * Math.sin(t * 0.6) * (1 - saluda), 0.03 * Math.sin(t * 0.9));
      cuerpo.pecho.uniforms.uT.value = t; propulsor.chorro.uniforms.uT.value = t; suelo.material.uniforms.uT.value = t; halo.material.uniforms.uT.value = t;
      const sube = Math.sin(t * 1.2) * 0.11;
      suelo.material.uniforms.uAlto.value = sube;
      robot.position.y = sube;
      robot.rotation.z = Math.sin(t * 0.7) * 0.03;
      cabeza.grupo.rotation.set(Math.sin(t * 0.5) * 0.05, Math.sin(t * 0.6) * 0.28 * (1 - saluda), 0.14 * saluda + Math.sin(t * 0.45) * 0.04);
      for (const m of manos) {
        const k = m.s < 0 ? saluda : 0;                          // la izquierda es la que saluda
        m.grupo.position.set(m.s * (1.2 + 0.18 * k), -0.12 + Math.sin(t * 1.3 + m.s) * 0.07 + 0.95 * k, 0.28);
        m.grupo.rotation.set(-0.35 * (1 - k), 0, (1 - k) * (Math.PI + m.s * 0.25) * m.s + k * Math.sin(t * 7.5) * 0.35);
        for (const d of m.dedos) { d.base.rotation.x = 0.35 * (1 - k); d.punta.rotation.x = 0.55 * (1 - k); }
      }
      CORAL.color.setRGB(1.6 + 1.1 * Math.sin(t * 4), 0.35, 0.3);
      grupo.rotation.y = Math.sin(t * 0.25) * 0.4;
    },
  };
}
