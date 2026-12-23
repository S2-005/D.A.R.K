// BASE: bombilla de filamento antigua (tipo Edison): ampolla de vidrio soplado con reflejos, jaula de filamento
// incandescente colgada de su soporte, pie de vidrio, casquillo de latón con rosca de verdad y luz cálida alrededor.
// Capas (cada una es una función):
//   crearVidrio    -> ampolla: perfil suave (spline) girado, con M.vidrio y la punta sellada.
//   crearFilamento -> hilo en zigzag alrededor del soporte; arde más en el centro de cada tramo y ondula.
//   crearSoporte   -> pie de vidrio, varilla, alambres y ganchitos que sujetan el hilo.
//   crearCasquillo -> rosca helicoidal, collar, aislante negro y contacto.
//   crearHalo      -> resplandor cálido con velos de humo muy tenues, y motas iluminadas.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 21;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const LATON = M.metal({ color: 0xe6bd70, rugosidad: 0.22, patina: 0.45 });
  const ACERO = M.metal({ color: 0x9aa3ad, rugosidad: 0.2, patina: 0.2 });
  const Y_CUELLO = -1.15, Y_ALTO = 0.95, Y_BAJO = -0.42;      // casquillo, y extremos de la jaula de filamento

  // Perfil [radio, y] suavizado y girado alrededor del eje vertical.
  function torneado(perfil, material, puntos = 0) {
    let pts = perfil.map(([r, y]) => new THREE.Vector2(r, y));
    if (puntos) pts = new THREE.SplineCurve(pts).getPoints(puntos).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    return new THREE.Mesh(new THREE.LatheGeometry(pts, 96), material);
  }

  function crearVidrio() {
    const grupo = new THREE.Group();
    const perfil = [[0.4, Y_CUELLO - 0.1], [0.41, Y_CUELLO + 0.12], [0.5, -0.78], [0.78, -0.3], [1.05, 0.25], [1.16, 0.75],
      [1.08, 1.25], [0.82, 1.65], [0.45, 1.92], [0.16, 2.03], [0.055, 2.1], [0.035, 2.2], [0.0, 2.23]];
    const material = M.vidrio({ color: 0xffd9a0, opacidad: 0.05, brillo: 0.05 });
    // Dos capas (cara trasera y delantera): el vidrio tiene espesor y los reflejos se cruzan.
    for (const [lado, orden] of [[THREE.BackSide, 1], [THREE.FrontSide, 4]]) {
      const m = material.clone();
      m.side = lado;
      const malla = torneado(perfil, m, 90);
      malla.renderOrder = orden;
      grupo.add(malla);
    }
    return grupo;
  }

  const TRAMOS = 14;                                           // subidas y bajadas del hilo
  const gancho = (k) => {
    const a = (k / TRAMOS) * Math.PI * 2, arriba = k % 2 === 0;
    const r = arriba ? 0.34 : 0.46;
    return new THREE.Vector3(r * Math.cos(a), arriba ? Y_ALTO : Y_BAJO, r * Math.sin(a));
  };

  function crearFilamento() {
    const pts = [];
    for (let k = 0; k < TRAMOS; k++) {
      const a = gancho(k), b = gancho(k + 1);
      for (let i = 0; i < 10; i++) {
        const u = i / 10, q = a.clone().lerp(b, u), panza = 1 + 0.16 * Math.sin(u * Math.PI);   // el hilo se comba
        pts.push(new THREE.Vector3(q.x * panza, q.y, q.z * panza));
      }
    }
    pts.push(gancho(TRAMOS));
    const geometria = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 900, 0.0135, 7);
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `
        uniform float uT; varying float vU; varying vec3 vN; varying vec3 vV;
        void main() {
          vU = uv.x; vN = normalMatrix * normal;
          float suelto = sin(3.14159 * fract(uv.x * ${TRAMOS.toFixed(1)}));
          vec3 q = position + vec3(sin(uT * 3.1 + uv.x * 60.0), 0.0, cos(uT * 2.7 + uv.x * 50.0)) * 0.006 * suelto;
          vec4 mv = modelViewMatrix * vec4(q, 1.0);
          vV = -mv.xyz; gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform float uT; varying float vU; varying vec3 vN; varying vec3 vV;
        void main() {
          float centro = sin(3.14159 * fract(vU * ${TRAMOS.toFixed(1)}));      // junto a los ganchos se enfría
          float pulso = 0.93 + 0.05 * sin(uT * 2.1) + 0.02 * sin(uT * 13.0);
          float frente = 0.55 + 0.45 * abs(dot(normalize(vN), normalize(vV)));
          vec3 color = mix(vec3(1.3, 0.22, 0.02), vec3(6.0, 2.9, 0.75), smoothstep(0.0, 0.75, centro));
          gl_FragColor = vec4(color * pulso * frente, 1.0);
        }`,
    });
    return new THREE.Mesh(geometria, material);
  }

  function crearSoporte() {
    const grupo = new THREE.Group();
    const pie = torneado([[0.3, Y_CUELLO], [0.24, -1.0], [0.12, -0.85], [0.075, -0.7], [0.06, -0.5], [0.045, 0.2], [0.04, Y_ALTO - 0.05], [0.075, Y_ALTO + 0.03], [0.06, Y_ALTO + 0.1], [0.0, Y_ALTO + 0.13]],
      M.vidrio({ color: 0xffc27a, opacidad: 0.1, brillo: 0.22 }), 60);
    pie.renderOrder = 2;
    grupo.add(pie);
    const eje = (y) => new THREE.Vector3(0, y, 0);
    for (let k = 0; k < TRAMOS; k++) {                          // ganchos: del pie a cada vuelta del hilo
      const g = gancho(k), arriba = k % 2 === 0, y = g.y + (arriba ? 0.04 : -0.05);
      grupo.add(M.tubo([eje(y), new THREE.Vector3(g.x * 0.6, y + (arriba ? 0.05 : -0.03), g.z * 0.6), g], 0.0075, ACERO));
    }
    for (const lado of [1, -1]) {                               // alambres que traen la corriente
      grupo.add(M.tubo([[lado * 0.12, Y_CUELLO, 0], [lado * 0.14, -0.9, 0.02], [lado * 0.24, -0.66, 0], [lado * 0.44, Y_BAJO, 0]], 0.012, LATON));
    }
    return grupo;
  }

  function crearCasquillo() {
    const grupo = new THREE.Group();
    // Rosca: la superficie sube y baja siguiendo una hélice.
    const ALTO = 0.62, VUELTAS = 5, NA = 96, NY = 120, y0 = Y_CUELLO - 0.12;
    const g = new THREE.CylinderGeometry(1, 1, ALTO, NA, NY, true), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), z = p.getZ(i), v = 0.5 - p.getY(i) / ALTO, a = Math.atan2(z, x);
      const extremos = Math.min(1, Math.min(v, 1 - v) * 9);
      const r = 0.385 + 0.034 * Math.cos(v * VUELTAS * Math.PI * 2 + a) * extremos;
      p.setXYZ(i, x * r, p.getY(i), z * r);
    }
    g.computeVertexNormals();
    const n = g.attributes.normal;                              // une la costura del cilindro
    for (let j = 0; j <= NY; j++) {
      const a = j * (NA + 1), b = a + NA, s = new THREE.Vector3(n.getX(a) + n.getX(b), n.getY(a) + n.getY(b), n.getZ(a) + n.getZ(b)).normalize();
      n.setXYZ(a, s.x, s.y, s.z); n.setXYZ(b, s.x, s.y, s.z);
    }
    const rosca = new THREE.Mesh(g, LATON);
    rosca.position.y = y0 - ALTO / 2;
    grupo.add(rosca);
    grupo.add(torneado([[0.39, y0], [0.44, y0 + 0.02], [0.455, y0 + 0.07], [0.445, y0 + 0.17], [0.42, y0 + 0.2], [0.4, y0 + 0.2]], LATON, 30));
    const base = y0 - ALTO;
    grupo.add(torneado([[0.385, base + 0.01], [0.36, base - 0.05], [0.24, base - 0.16], [0.16, base - 0.2], [0.0, base - 0.2]],
      M.metal({ color: 0x17181b, rugosidad: 0.45, patina: 0.1 }), 30));
    grupo.add(torneado([[0.15, base - 0.19], [0.14, base - 0.235], [0.08, base - 0.26], [0.0, base - 0.265]], ACERO, 20));
    return grupo;
  }

  function crearHalo() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `
        varying vec2 vXY;
        void main() {
          vXY = position.xy;
          float escala = length(modelMatrix[1].xyz);
          vec4 centro = modelViewMatrix * vec4(0.0, 0.35, 0.0, 1.0);
          gl_Position = projectionMatrix * (centro + vec4(position.xy, 0.0, 0.0) * escala);
        }`,
      fragmentShader: `
        ${M.ruidoGLSL}
        uniform float uT; varying vec2 vXY;
        void main() {
          float d = length(vXY), borde = 1.0 - smoothstep(1.8, 3.4, d);
          float humo = 0.75 + 0.45 * fbm(vec3(vXY * 0.7, uT * 0.05));
          float pulso = 0.95 + 0.05 * sin(uT * 2.1);
          vec3 luz = vec3(1.0, 0.52, 0.16) * exp(-d * d * 1.5) * 0.55 + vec3(0.75, 0.3, 0.08) * exp(-d * 1.15) * 0.42 * humo;
          gl_FragColor = vec4(luz * borde * pulso, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const halo = new THREE.Mesh(new THREE.PlaneGeometry(6.8, 6.8), material);
    halo.renderOrder = 0;
    const posiciones = [], colores = [];
    for (let k = 0; k < 120; k++) {
      const a = azar() * 6.28, e = Math.asin(azar() * 2 - 1), r = 1.35 + 1.7 * azar(), b = 0.9 / (r * r) * (0.4 + azar());
      posiciones.push(r * Math.cos(e) * Math.cos(a), 0.3 + r * Math.sin(e), r * Math.cos(e) * Math.sin(a));
      colores.push(b, b * 0.62, b * 0.28);
    }
    return { halo, motas: M.particulas({ posiciones, colores, tamano: 0.04 }) };
  }

  const vidrio = crearVidrio(), filamento = crearFilamento(), { halo, motas } = crearHalo();
  const bombilla = new THREE.Group();
  bombilla.add(crearSoporte(), filamento, crearCasquillo(), vidrio);
  const grupo = new THREE.Group();
  grupo.add(halo, bombilla, motas);
  grupo.scale.setScalar(1.25);
  grupo.position.y = -0.1;
  escena.add(grupo);

  return {
    actualizar(t, dt) {
      filamento.material.uniforms.uT.value = t;
      halo.material.uniforms.uT.value = t;
      bombilla.rotation.set(0, t * 0.15, Math.sin(t * 0.6) * 0.025);
      motas.rotation.y = t * 0.04;
    },
  };
}
