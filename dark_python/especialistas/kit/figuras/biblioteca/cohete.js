// BASE: cohete clásico de porcelana blanca y esmalte rojo: ojo de buey con cristal, paneles con remaches, tres aletas,
// tobera al rojo, llama con rombos de choque que ondula y una estela de brasas. Sube temblando un poco.
// Capas (cada una es una función):
//   torneado     -> perfil [radio, y] suavizado y girado alrededor del eje vertical.
//   radioEn      -> radio del fuselaje a cada altura (PERFIL), para apoyar cosas sobre él.
//   crearCuerpo  -> fuselaje, cofia, bandas, remaches, ojo de buey y tobera.
//   crearAletas  -> tres aletas de canto redondeado con su puntera.
//   crearLlama   -> dos capas de fuego con shader y el resplandor de la tobera.
//   crearBrasas  -> chispas y humo caliente que caen y se abren.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 5;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const PERFIL = [[0.52, -1.75], [0.66, -1.35], [0.8, -0.7], [0.86, 0.0], [0.82, 0.75], [0.68, 1.45], [0.45, 2.1], [0.2, 2.62], [0, 2.9]];
  const curva = new THREE.SplineCurve(PERFIL.map((q) => new THREE.Vector2(...q))).getPoints(200), COFIA = 1.35;
  const BLANCO = M.solido({ color: 0xbfc6cf, rugosidad: 0.12 }), ROJO = M.solido({ color: 0xb3201b, rugosidad: 0.1 });
  const ACERO = M.metal({ color: 0xc6cdd6, rugosidad: 0.14, patina: 0.1 }), OSCURO = M.metal({ color: 0x5b616b, rugosidad: 0.32, patina: 0.35 });

  function torneado(perfil, material, puntos = 120) {
    const pts = new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(puntos).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y));
    return new THREE.Mesh(new THREE.LatheGeometry(pts, 96), material);
  }
  function radioEn(y) {
    for (let i = 1; i < curva.length; i++) if (curva[i].y >= y) { const a = curva[i - 1], b = curva[i]; return a.x + (b.x - a.x) * (y - a.y) / Math.max(b.y - a.y, 1e-6); }
    return 0;
  }

  function crearCuerpo() {
    const grupo = new THREE.Group(), tramo = (a, b, material) => grupo.add(new THREE.Mesh(new THREE.LatheGeometry(curva.filter((q) => q.y >= a && q.y <= b).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y)), 96), material));
    tramo(-1.8, -1.22, ROJO); tramo(-1.26, COFIA, BLANCO); tramo(COFIA - 0.02, 3, ROJO);
    for (const [y, r, m] of [[COFIA, 0.035, ACERO], [-1.24, 0.035, ACERO], [-0.62, 0.011, OSCURO], [0.02, 0.011, OSCURO]]) { const aro = new THREE.Mesh(new THREE.TorusGeometry(radioEn(y), r, 12, 120).rotateX(Math.PI / 2), m); aro.position.y = y; grupo.add(aro); }
    const filas = [-1.13, -0.71, -0.53, 1.24], N = 30, remaches = new THREE.InstancedMesh(new THREE.SphereGeometry(0.02, 12, 8), ACERO, filas.length * N), mz = new THREE.Matrix4();
    filas.forEach((y, k) => { for (let i = 0; i < N; i++) { const a = i / N * Math.PI * 2, r = radioEn(y); remaches.setMatrixAt(k * N + i, mz.makeTranslation(Math.cos(a) * r, y, Math.sin(a) * r)); } });
    grupo.add(remaches, torneado([[0, 2.86], [0.05, 2.87], [0.045, 2.95], [0.02, 3.1], [0.012, 3.35], [0, 3.37]], ACERO, 40));
    // Ojo de buey: marco atornillado, cristal con cielo y destello.
    const ojo = new THREE.Group(), marco = new THREE.Mesh(new THREE.TorusGeometry(0.34, 0.075, 20, 72), ACERO);
    const cristal = new THREE.Mesh(new THREE.SphereGeometry(0.5, 48, 24, 0, Math.PI * 2, 0, 0.76).rotateX(Math.PI / 2).translate(0, 0, -0.36), new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vN; varying vec3 vV; varying vec3 vP; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} varying vec3 vN; varying vec3 vV; varying vec3 vP;
        void main() { vec3 n = normalize(vN), v = normalize(vV); float f = 0.06 + 0.9 * pow(1.0 - max(dot(n, v), 0.0), 4.0);
          vec3 c = mix(vec3(0.02, 0.07, 0.16), vec3(0.1, 0.42, 0.62), smoothstep(-0.3, 0.35, vP.y)); gl_FragColor = vec4(c + estudio(reflect(-v, n), 0.03) * f, 1.0); }`,
    }));
    ojo.add(marco, cristal);
    for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4 + 0.4, p = new THREE.Mesh(new THREE.SphereGeometry(0.026, 14, 10), OSCURO); p.position.set(Math.cos(a) * 0.34, Math.sin(a) * 0.34, 0.07); ojo.add(p); }
    ojo.position.set(0, 0.62, radioEn(0.62) - 0.02); ojo.rotation.x = -0.1;
    grupo.add(ojo, torneado([[0.3, -1.7], [0.34, -1.8], [0.3, -1.88], [0.36, -2.0], [0.47, -2.2], [0.5, -2.24], [0.47, -2.25], [0.36, -2.08], [0.2, -1.9]], OSCURO));
    return grupo;
  }

  function crearAletas() {
    const grupo = new THREE.Group(), s = new THREE.Shape();
    s.moveTo(0.6, -0.35); s.bezierCurveTo(1.0, -0.6, 1.5, -1.15, 1.62, -1.95); s.quadraticCurveTo(1.66, -2.35, 1.6, -2.62); s.bezierCurveTo(1.4, -2.15, 1.05, -1.8, 0.45, -1.62); s.closePath();
    const g = new THREE.ExtrudeGeometry(s, { depth: 0.05, bevelEnabled: true, bevelThickness: 0.055, bevelSize: 0.05, bevelSegments: 8, curveSegments: 40 }).translate(0, 0, -0.025);
    for (let k = 0; k < 3; k++) {
      const a = new THREE.Group(), punta = new THREE.Mesh(new THREE.CapsuleGeometry(0.05, 0.3, 8, 16), ACERO);
      punta.position.set(1.64, -2.52, 0);
      a.add(new THREE.Mesh(g, ROJO), punta);
      a.rotation.y = -Math.PI / 6 + k * Math.PI * 2 / 3;
      grupo.add(a);
    }
    return grupo;
  }

  function crearLlama() {
    const grupo = new THREE.Group(), materiales = [];
    for (const [radio, largo, dentro] of [[0.5, 2.7, 0], [0.27, 1.5, 1]]) {
      const material = new THREE.ShaderMaterial({
        uniforms: { uT: { value: 0 } },
        vertexShader: `${M.ruidoGLSL} uniform float uT; varying float vK; varying vec3 vN; varying vec3 vV; varying vec3 vP;
          void main() { vec3 p = position; vK = -p.y / ${largo.toFixed(2)}; float a = vK * vK * 0.24;
            p.xz *= 1.0 + 0.13 * snoise(vec3(p.x * 2.0, p.y * 1.7 + uT * 6.0, p.z * 2.0)) * vK;
            p.x += a * snoise(vec3(0.0, p.y * 0.9 + uT * 3.6, uT)); p.z += a * snoise(vec3(7.0, p.y * 0.9 + uT * 3.6, uT));
            vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(p, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
        fragmentShader: `${M.ruidoGLSL} uniform float uT; varying float vK; varying vec3 vN; varying vec3 vV; varying vec3 vP;
          void main() { float n = abs(dot(normalize(vN), normalize(vV))), r = snoise(vec3(vP.x * 3.0, vP.y * 1.8 + uT * 7.0, vP.z * 3.0));
            float cuerpo = pow(n, 1.6) * smoothstep(1.0, 0.25, vK + 0.2 * r), rombos = 0.75 + 0.45 * cos(vP.y * 13.0) * exp(-vK * 3.0);
            vec3 c = ${dentro ? "mix(vec3(2.2, 1.9, 1.4), vec3(1.8, 0.8, 0.2), vK) * rombos" : "mix(vec3(1.3, 0.5, 0.1), vec3(0.75, 0.1, 0.02), vK)"};
            gl_FragColor = vec4(c * cuerpo * smoothstep(0.0, 0.05, vK + 0.02), 1.0); }`,
        transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
      });
      const pts = [];
      for (let i = 0; i <= 40; i++) { const k = i / 40; pts.push(new THREE.Vector2(radio * (0.72 + 1.3 * k) * Math.pow(1 - k, 0.8) + 0.001, -k * largo)); }
      const malla = new THREE.Mesh(new THREE.LatheGeometry(pts, 48), material);
      malla.position.y = -2.18;
      grupo.add(malla); materiales.push(material);
    }
    const brillo = M.halo({ color: 0xd06a20, radio: 2.4, intensidad: 0.8 });
    brillo.position.y = -2.6;
    grupo.add(brillo); materiales.push(brillo.material);
    return { grupo, materiales };
  }

  function crearBrasas() {
    const N = 170, base = Array.from({ length: N }, () => [azar(), azar() * 6.28, azar(), 0.5 + 0.5 * azar()]);
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3).fill(1), tamano: 0.09 });
    const p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    function mover(t) {
      base.forEach(([f, a, b, v], i) => {
        const u = (f + t * 0.55 * v) % 1, r = 0.12 + u * u * (0.3 + 0.9 * b), k = (1 - u) ** 1.6 * Math.min(1, u * 8) * (0.3 + 0.7 * b);
        p.setXYZ(i, Math.cos(a) * r, -2.5 - u * 2.6, Math.sin(a) * r);
        c.setXYZ(i, k * 1.3, k * 0.55 * (1 - 0.5 * u), k * 0.16);
      });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const cohete = new THREE.Group(), llama = crearLlama(), brasas = crearBrasas(), grupo = new THREE.Group();
  cohete.add(crearCuerpo(), crearAletas(), llama.grupo, brasas.puntos);
  cohete.position.y = 0.75;
  const halo = M.halo({ color: 0x274a7a, radio: 4.8, intensidad: 0.3 }), giro = new THREE.Group();
  giro.add(cohete);
  grupo.add(halo, giro);
  grupo.scale.setScalar(0.98);
  escena.add(grupo);

  return {
    actualizar(t) {
      for (const m of [...llama.materiales, halo.material]) m.uniforms.uT.value = t;
      brasas.mover(t);
      cohete.rotation.y = 0.25 + t * 0.3;
      cohete.position.x = Math.sin(t * 31) * 0.006;
      giro.rotation.z = -0.38 + Math.sin(t * 0.5) * 0.04;
      giro.position.y = Math.sin(t * 0.9) * 0.1;
    },
  };
}
