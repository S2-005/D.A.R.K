// BASE: ojo humano con profundidad real: el iris está dentro y se ve refractado por la córnea, sus fibras se tensan al
// cambiar la pupila, hay venas finas, brillo húmedo con reflejo de ventana y una mira de luz que lo escanea.
// Capas (cada una es una función):
//   crearGlobo -> globo con córnea abultada; el shader pinta esclerótica, venas, iris, pupila y reflejos.
//   crearMira  -> arcos y marcas de luz alrededor, con una línea que barre.
//   mirada     -> hacia dónde mira en cada momento: fija la vista y salta.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const R = 2.05;

  function crearGlobo() {
    const g = new THREE.SphereGeometry(R, 220, 160), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const x = p.getX(i) / R, y = p.getY(i) / R, z = p.getZ(i); if (z > 0) p.setZ(i, z + R * 0.13 * Math.exp(-Math.pow((x * x + y * y) / 0.24, 2))); }
    g.computeVertexNormals();
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uPupila: { value: 0.36 } },
      vertexShader: `varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; varying vec3 vCam;
        void main() { vP = position / ${R}; vNo = normal; vN = normalMatrix * normal; vCam = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz / ${R}; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; uniform float uPupila; varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; varying vec3 vCam;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV), no = normalize(vNo), sol = normalize(vec3(-0.45, 0.75, 0.5));
          float dif = max((dot(n, sol) + 0.45) / 1.45, 0.0), rr = length(vP.xy), fren = pow(1.0 - max(dot(n, v), 0.0), 4.0);
          // Esclerótica: marfil, rosada hacia los bordes, con venas que nacen atrás y se afinan.
          vec3 q = vP + 0.07 * vec3(snoise(vP * 4.0), snoise(vP * 4.0 + 7.0), 0.0);
          float vena = pow(1.0 - abs(snoise(vec3(normalize(q.xy + 0.001) * 3.4, rr * 1.5))), 26.0) + 0.6 * pow(1.0 - abs(snoise(vec3(normalize(q.xy + 0.001) * 7.0, rr * 3.4 + 5.0))), 24.0);
          vena *= smoothstep(0.52, 1.0, rr) * smoothstep(0.95, 0.1, abs(normalize(vP.xy + 0.001).y)) + 0.35 * smoothstep(0.75, 1.0, rr);
          vec3 c = mix(vec3(0.8, 0.78, 0.74), vec3(0.72, 0.5, 0.46), smoothstep(0.62, 1.05, rr) * 0.65) * (0.97 + 0.03 * snoise(vP * 9.0)); c = mix(c, vec3(0.55, 0.05, 0.05), clamp(vena, 0.0, 1.0) * 0.75);
          vec3 luz = c * (vec3(1.28, 1.24, 1.2) * dif + vec3(0.16, 0.18, 0.24));
          // Iris: el rayo se refracta en la córnea y se corta con un plano interior.
          if (vP.z > 0.0 && rr < 0.6) {
            vec3 d = refract(normalize(vP - vCam), no, 1.0 / 1.34); vec2 e = vP.xy + d.xy / min(d.z, -0.05) * (0.83 - vP.z); float r = length(e) / 0.455; vec2 u = e / max(length(e), 0.001);
            float s = clamp((r - uPupila) / (1.0 - uPupila), 0.0, 1.0), f1 = snoise(vec3(u * 11.0, s * 1.6)), f2 = snoise(vec3(u * 27.0, s * 2.4 + 3.0)), f3 = snoise(vec3(u * 4.0, s * 3.0 + 9.0));
            float fibra = 0.5 + 0.32 * f1 + 0.24 * f2, collar = 0.27 + 0.05 * f3 + 0.03 * f1, cripta = smoothstep(0.45, 0.8, snoise(vec3(u * 5.0, s * 4.0 + 2.0))) * smoothstep(0.2, 0.4, s) * smoothstep(0.95, 0.6, s);
            vec3 fuera = mix(vec3(0.01, 0.1, 0.17), vec3(0.16, 0.62, 0.72), fibra), dentro = mix(vec3(0.22, 0.07, 0.01), vec3(0.95, 0.5, 0.1), fibra);
            vec3 ir = mix(dentro, fuera, smoothstep(collar - 0.1, collar + 0.16, s)); ir *= 1.0 + 0.5 * smoothstep(0.06, 0.0, abs(s - collar)) * fibra; ir *= 1.0 - 0.6 * cripta;
            ir *= smoothstep(1.06, 0.8, r) * 0.92 + 0.08; ir *= 0.55 + 0.45 * smoothstep(0.0, 0.1, s);
            float caustica = 0.45 + 1.25 * smoothstep(-0.7, 0.9, dot(u * r, normalize(vec2(0.5, -0.8)))) + 0.3 * smoothstep(0.02, 0.0, abs(fract(uT * 0.16) * 2.6 - 1.3 - e.y / 0.455));
            ir *= caustica * 1.25; ir *= smoothstep(uPupila - 0.015, uPupila + 0.03, r + 0.012 * f1);
            luz = mix(luz, ir, smoothstep(1.08, 0.95, r + 0.02 * f3));
          }
          // Película húmeda: reflejo de estudio y ventana de cuatro cristales.
          vec3 re = reflect(-v, n); vec2 w = (re.xy / (1.0 + abs(re.z)) - vec2(-0.36, 0.42)) * mat2(0.97, 0.22, -0.22, 0.97) / vec2(0.15, 0.19), a = abs(w);
          float ventana = re.z > -0.2 ? smoothstep(1.0, 0.94, max(a.x, a.y)) * smoothstep(0.045, 0.085, min(a.x, a.y)) : 0.0;
          luz += estudio(re, 0.04) * (0.03 + 0.6 * fren) + vec3(1.6, 1.75, 1.95) * ventana * 0.85 + vec3(0.7) * pow(max(dot(re, normalize(vec3(0.6, -0.45, 0.7))), 0.0), 90.0) * 0.35;
          gl_FragColor = vec4(luz, 1.0);
        }`,
    });
    return { malla: new THREE.Mesh(g, material), material };
  }

  function crearMira() {
    const grupo = new THREE.Group(), anillos = [];
    const luz = (k) => new THREE.MeshBasicMaterial({ color: new THREE.Color(0.25, 1.0, 1.5).multiplyScalar(k), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false });
    for (const [r, grosor, arcos, largo, giro, k] of [[2.62, 0.012, 3, 1.7, 0.22, 0.9], [2.8, 0.03, 2, 0.75, -0.35, 1.1], [2.98, 0.008, 1, 6.283, 0.05, 0.4]]) {
      const a = new THREE.Group();
      for (let i = 0; i < arcos; i++) { const m = new THREE.Mesh(new THREE.TorusGeometry(r, grosor, 10, 160, largo), luz(k)); m.rotation.z = i / arcos * Math.PI * 2; a.add(m); }
      a.userData.giro = giro; anillos.push(a); grupo.add(a);
    }
    const marcas = new THREE.InstancedMesh(new THREE.BoxGeometry(0.012, 0.09, 0.01), luz(0.55), 72), o = new THREE.Object3D();
    for (let i = 0; i < 72; i++) { const a = i / 72 * Math.PI * 2; o.position.set(Math.cos(a) * 2.98, Math.sin(a) * 2.98, 0); o.rotation.z = a - Math.PI / 2; o.scale.y = i % 6 ? 0.6 : 1.8; o.updateMatrix(); marcas.setMatrixAt(i, o.matrix); }
    anillos[2].add(marcas);
    return { grupo, anillos };
  }

  // Se detiene en un punto y salta al siguiente, como un ojo de verdad.
  function mirada(t) {
    const PUNTOS = [[0.05, -0.02], [-0.42, 0.1], [0.34, 0.16], [0.1, -0.24], [-0.2, -0.1], [0.45, -0.05]], n = Math.floor(t / 1.7), s = Math.min(1, (t - n * 1.7) / 0.16), k = s * s * (3 - 2 * s), a = PUNTOS[(n + 5) % 6], b = PUNTOS[n % 6];
    return [a[0] + (b[0] - a[0]) * k + 0.008 * Math.sin(t * 9), a[1] + (b[1] - a[1]) * k + 0.006 * Math.sin(t * 7.3)];
  }

  const globo = crearGlobo(), mira = crearMira(), ojo = new THREE.Group(), grupo = new THREE.Group();
  ojo.add(globo.malla, mira.grupo);
  ojo.rotation.set(-0.1, 0, 0);
  const halo = M.halo({ color: 0x1f7f9c, radio: 4.8, intensidad: 0.4 });
  grupo.add(halo, ojo);
  escena.add(grupo);

  return {
    actualizar(t) {
      const [x, y] = mirada(t);
      globo.malla.rotation.set(-y, x, 0);
      globo.material.uniforms.uT.value = t;
      globo.material.uniforms.uPupila.value = 0.36 + 0.07 * Math.sin(t * 0.7) + 0.02 * Math.sin(t * 2.3);
      for (const a of mira.anillos) a.rotation.z = t * a.userData.giro;
      mira.grupo.rotation.set(-y * 0.35, x * 0.35, 0);
      halo.material.uniforms.uT.value = t;
    },
  };
}
