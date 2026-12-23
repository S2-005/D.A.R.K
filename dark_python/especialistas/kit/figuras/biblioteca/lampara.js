// BASE: lámpara de mesa clásica encendida: pie torneado de latón, pantalla de tela plisada que deja pasar la luz,
// galón dorado, remate, cadenita con tirador, haces suaves hacia arriba y hacia abajo, y polvo flotando en la luz.
// Capas (cada una es una función):
//   torneado      -> perfil [radio, y] suavizado y girado alrededor del eje vertical.
//   crearPie      -> base y columna de latón, con la luz de la bombilla cayéndole encima.
//   crearPantalla -> tela plisada (PLIEGUES) iluminada desde dentro, galones, varillas y remate.
//   crearBombilla -> bombilla y portalámparas.
//   crearLuz      -> haces de luz y charco en la mesa, con la sombra de la base.
//   crearCadena   -> cadenita que se balancea.
//   crearPolvo    -> motas que solo se ven dentro de los haces.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const Y_B = 2.35, Y_A = 3.95, R_B = 1.6, R_A = 0.92, FOCO = 3.05, PLIEGUES = 64;
  const LATON = M.metal({ color: 0xd9a54e, rugosidad: 0.16, patina: 0.1 });
  let semilla = 23;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const PULSO = `float pulso(float t) { return 0.985 + 0.015 * sin(t * 11.0) * sin(t * 4.3); }`;

  function torneado(perfil, material, puntos = 260) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(puntos).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    return new THREE.Mesh(new THREE.LatheGeometry(pts, 96), material);
  }
  const sumaLuz = (vertexShader, fragmentShader, extra = {}) => new THREE.ShaderMaterial({ uniforms: { uT: { value: 0 } }, vertexShader, fragmentShader, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, ...extra });

  function crearPie() {
    const grupo = new THREE.Group();
    const pie = torneado([[0, 0], [1.02, 0], [1.08, 0.03], [1.09, 0.09], [1.04, 0.13], [0.98, 0.14], [0.97, 0.18], [0.9, 0.23], [0.62, 0.3], [0.38, 0.42], [0.24, 0.6], [0.17, 0.74], [0.19, 0.78], [0.25, 0.81], [0.25, 0.86], [0.18, 0.89],
      [0.15, 0.93], [0.2, 1.02], [0.29, 1.16], [0.3, 1.28], [0.22, 1.45], [0.13, 1.6], [0.11, 1.68], [0.17, 1.72], [0.18, 1.77], [0.11, 1.81], [0.085, 1.9], [0.075, 2.2], [0.075, 2.5], [0.13, 2.54], [0.15, 2.6], [0.15, 2.72], [0.1, 2.76]], LATON);
    grupo.add(pie);
    const luz = sumaLuz(`varying vec3 vP; varying vec3 vNo; void main() { vP = position; vNo = normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      `${PULSO} uniform float uT; varying vec3 vP; varying vec3 vNo;
       void main() { vec3 d = vec3(0.0, ${FOCO.toFixed(2)}, 0.0) + vec3(normalize(vP.xz + 1e-4) * 0.3, 0.0).xzy - vP; float l = max(dot(normalize(vNo), normalize(d)), 0.0) / (0.4 + dot(d, d) * 0.3); gl_FragColor = vec4(vec3(1.0, 0.55, 0.2) * l * 0.55 * pulso(uT), 1.0); }`,
      { polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    grupo.add(new THREE.Mesh(pie.geometry, luz));
    return { grupo, luz };
  }

  function crearPantalla() {
    const grupo = new THREE.Group(), pts = [];
    for (let i = 0; i <= 20; i++) { const k = i / 20; pts.push(new THREE.Vector2(R_B + (R_A - R_B) * k - 0.1 * Math.sin(Math.PI * k), Y_B + (Y_A - Y_B) * k)); }
    const g = new THREE.LatheGeometry(pts, PLIEGUES * 8), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const f = 1 + 0.014 * Math.cos(Math.atan2(p.getZ(i), p.getX(i)) * PLIEGUES); p.setX(i, p.getX(i) * f); p.setZ(i, p.getZ(i) * f); }
    g.computeVertexNormals();
    const tela = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec3 vNo;
        void main() { vP = position; vNo = normal; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${PULSO}
        uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec3 vNo;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV), L = vec3(0.0, ${FOCO.toFixed(2)}, 0.0) - vP; if (dot(n, v) < 0.0) n = -n;
          float ang = atan(vP.z, vP.x), pliegue = 0.5 + 0.5 * cos(ang * ${PLIEGUES.toFixed(1)}), d2 = dot(L, L);
          float hilo = snoise(vec3(ang * 90.0, vP.y * 5.0, 1.0)) * 0.05 + snoise(vec3(ang * 14.0, vP.y * 60.0, 4.0)) * 0.04;     // trama
          float entra = 1.35 / (0.35 + d2 * 0.75) * (0.62 + 0.38 * pliegue);                                                  // la luz que atraviesa la tela
          vec3 c = mix(vec3(1.0, 0.36, 0.09), vec3(1.0, 0.72, 0.36), clamp(entra * 0.95, 0.0, 1.0)) * entra * 1.75 * (1.0 + hilo);
          if (!gl_FrontFacing) c = vec3(1.0, 0.8, 0.5) * (0.65 + 0.9 * entra);
          float dif = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.3) / 1.3, 0.0);
          gl_FragColor = vec4(c * pulso(uT) * 0.92 + vec3(0.1, 0.09, 0.08) * dif, 1.0);
        }`,
      side: THREE.DoubleSide,
    });
    grupo.add(new THREE.Mesh(g, tela));
    const GALON = M.solido({ color: 0xa87a34, rugosidad: 0.5, grano: 0.4, escala: 40 });
    for (const [r, y] of [[R_B, Y_B], [R_A, Y_A]]) {
      const banda = new THREE.Mesh(new THREE.TorusGeometry(r + 0.004, 0.034, 14, 160).scale(1, 1, 1.7).rotateX(Math.PI / 2), GALON);
      banda.position.y = y;
      grupo.add(banda);
    }
    // Flecos del borde inferior.
    const N = 150, flecos = new THREE.InstancedMesh(new THREE.CapsuleGeometry(0.015, 0.09, 4, 8), GALON, N), m = new THREE.Matrix4();
    for (let i = 0; i < N; i++) { const a = i / N * Math.PI * 2; flecos.setMatrixAt(i, m.makeTranslation(R_B * Math.cos(a), Y_B - 0.1, R_B * Math.sin(a))); }
    grupo.add(flecos);
    for (let i = 0; i < 3; i++) {
      const a = i * Math.PI * 2 / 3, c = new THREE.QuadraticBezierCurve3(new THREE.Vector3(0, Y_A + 0.1, 0), new THREE.Vector3(Math.cos(a) * 0.5, Y_A + 0.1, Math.sin(a) * 0.5), new THREE.Vector3(Math.cos(a) * R_A, Y_A, Math.sin(a) * R_A));
      grupo.add(new THREE.Mesh(new THREE.TubeGeometry(c, 20, 0.016, 8), LATON));
    }
    grupo.add(torneado([[0, Y_A + 0.04], [0.11, Y_A + 0.05], [0.12, Y_A + 0.1], [0.05, Y_A + 0.14], [0.05, Y_A + 0.18], [0.1, Y_A + 0.24], [0.11, Y_A + 0.3], [0.06, Y_A + 0.38], [0.025, Y_A + 0.43], [0, Y_A + 0.45]], LATON, 80));
    return { grupo, tela };
  }

  function crearBombilla() {
    return torneado([[0.1, 2.74], [0.12, 2.8], [0.2, 2.92], [0.27, 3.08], [0.25, 3.24], [0.14, 3.36], [0, 3.4]], new THREE.MeshBasicMaterial({ color: new THREE.Color(2.4, 1.75, 0.95) }), 60);
  }

  function crearLuz() {
    const grupo = new THREE.Group(), materiales = [];
    for (const [arriba, abajo, y0, y1, sentido] of [[R_B * 0.97, 2.9, 0.0, Y_B, 1], [1.95, R_A * 0.97, Y_A, Y_A + 1.7, -1]]) {
      const m = sumaLuz(`varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main() { vUv = uv; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
        `${M.ruidoGLSL}${PULSO} uniform float uT; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
         void main() {
           float cerca = ${sentido > 0 ? "vUv.y" : "1.0 - vUv.y"}, borde = pow(abs(dot(normalize(vN), normalize(vV))), 2.4);      // sin canto de cono
           float aire = 0.85 + 0.15 * snoise(vec3(vUv.x * 6.0, vUv.y * 2.0 - uT * 0.05, uT * 0.08));
           gl_FragColor = vec4(vec3(1.0, 0.62, 0.28) * pow(cerca, 1.8) * borde * aire * 0.2 * pulso(uT), 1.0);
         }`, { side: THREE.DoubleSide });
      const cono = new THREE.Mesh(new THREE.CylinderGeometry(arriba, abajo, y1 - y0, 96, 1, true), m);
      cono.position.y = (y0 + y1) / 2;
      grupo.add(cono); materiales.push(m);
    }
    const mesa = sumaLuz(`varying vec2 vP; void main() { vP = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      `${M.ruidoGLSL}${PULSO} uniform float uT; varying vec2 vP;
       void main() {
         float r = length(vP), veta = 0.92 + 0.1 * snoise(vec3(vP.x * 1.1, vP.y * 9.0, 2.0));
         float l = exp(-r * r * 0.32) * smoothstep(3.1, 1.6, r) * (1.0 - 0.8 * smoothstep(1.35, 1.0, r)) * veta;               // sombra de la base
         gl_FragColor = vec4(vec3(0.75, 0.4, 0.16) * l * pulso(uT), 1.0);
       }`);
    grupo.add(new THREE.Mesh(new THREE.PlaneGeometry(6.4, 6.4).rotateX(-Math.PI / 2), mesa));
    materiales.push(mesa);
    return { grupo, materiales };
  }

  function crearCadena() {
    const grupo = new THREE.Group(), N = 17, cuentas = new THREE.InstancedMesh(new THREE.SphereGeometry(0.024, 14, 10), LATON, N), m = new THREE.Matrix4();
    for (let i = 0; i < N; i++) cuentas.setMatrixAt(i, m.makeTranslation(0, -i * 0.055, 0));
    const tirador = torneado([[0, 0], [0.035, -0.02], [0.03, -0.06], [0.06, -0.14], [0.065, -0.2], [0.03, -0.26], [0, -0.27]], LATON, 50);
    tirador.position.y = -N * 0.055 + 0.03;
    grupo.add(cuentas, tirador);
    grupo.position.set(0.5, 2.62, 0.55);
    return grupo;
  }

  function crearPolvo() {
    const N = 90, base = [];
    for (let i = 0; i < N; i++) base.push([azar(), azar(), azar() * 6.28, 0.25 + 0.75 * azar() ** 2]);
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3).fill(1), tamano: 0.045 });
    const p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    puntos.frustumCulled = false;
    function mover(t) {
      base.forEach(([a, b, f, s], i) => {
        const alto = i % 3 === 0, u = (b + t * 0.018) % 1, y = alto ? Y_A + 0.1 + u * 1.6 : 0.2 + u * 2.1, radio = (alto ? R_A + u * 0.8 : 2.7 - u * 1.2) * Math.sqrt(a) * 0.9, g = f + t * 0.05;
        p.setXYZ(i, Math.cos(g) * radio, y, Math.sin(g) * radio);
        const k = Math.sin(Math.PI * u) * s * (0.6 + 0.4 * Math.sin(t * 0.9 + f * 5));
        c.setXYZ(i, k, k * 0.68, k * 0.34);
      });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const pie = crearPie(), pantalla = crearPantalla(), luz = crearLuz(), cadena = crearCadena(), polvo = crearPolvo();
  const halo = M.halo({ color: 0xb8702c, radio: 3.6, intensidad: 0.55 });
  halo.position.y = FOCO;
  const lampara = new THREE.Group(), grupo = new THREE.Group();
  lampara.add(halo, luz.grupo, pie.grupo, crearBombilla(), pantalla.grupo, cadena, polvo.puntos);
  lampara.position.y = -2.35;
  grupo.add(lampara);
  grupo.scale.setScalar(1.12);
  grupo.rotation.x = 0.04;
  escena.add(grupo);

  return {
    actualizar(t) {
      for (const m of [pie.luz, pantalla.tela, halo.material, ...luz.materiales]) m.uniforms.uT.value = t;
      cadena.rotation.set(Math.sin(t * 1.3) * 0.05, 0, Math.sin(t * 1.7 + 1) * 0.06);
      polvo.mover(t);
      lampara.rotation.y = t * 0.12;
    },
  };
}
