// BASE: mariposa morfo azul: alas iridiscentes que cambian de color según el ángulo, con nervios, borde negro y lunares,
// cuerpo aterciopelado con antenas, aleteo que dobla el ala y un rastro de polvo brillante.
// Capas (cada una es una función):
//   geometriaAla  -> abanico desde la raíz hasta el contorno (uv: u a lo largo del borde, v de la raíz al borde).
//   materialAla   -> escamas iridiscentes, nervios, borde y lunares; el aleteo se dobla en el vértice.
//   crearAlas     -> dos alas delanteras y dos traseras.
//   crearCuerpo   -> tórax, abdomen anillado, cabeza, ojos, antenas y patas.
//   crearPolvo    -> escamas de luz que quedan atrás.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 61;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const DELANTERA = [[0.05, 0.42], [0.5, 1.0], [1.2, 1.75], [2.0, 2.3], [2.6, 2.42], [2.86, 2.15], [2.72, 1.55], [2.5, 0.95], [2.3, 0.45], [1.85, 0.12], [1.0, 0.0], [0.05, 0.02]];
  const TRASERA = [[0.05, 0.14], [0.9, 0.2], [1.7, 0.18], [2.12, -0.2], [2.16, -0.8], [1.9, -1.4], [1.5, -1.85], [1.12, -2.1], [0.85, -1.85], [0.55, -1.2], [0.25, -0.6], [0.05, -0.3]];

  function geometriaAla(contorno, lado) {
    const curva = new THREE.CatmullRomCurve3(contorno.map(([x, y]) => new THREE.Vector3(x, y, 0))), NU = 120, NV = 28, pos = [], uv = [], ind = [], raiz = new THREE.Vector3(0.05, contorno === DELANTERA ? 0.2 : 0, 0);
    for (let i = 0; i <= NU; i++) {
      const p = curva.getPoint(i / NU), onda = 1 + 0.012 * Math.sin(i / NU * Math.PI * 26);
      for (let j = 0; j <= NV; j++) {
        const v = j / NV, k = v * (v > 0.9 ? onda : 1);
        pos.push((raiz.x + (p.x - raiz.x) * k) * lado, raiz.y + (p.y - raiz.y) * k, 0.1 * Math.sin(v * 2.6)); uv.push(i / NU, v);
        if (i && j) { const a = i * (NV + 1) + j; ind.push(a, a - 1, a - NV - 2, a, a - NV - 2, a - NV - 1); }
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(ind);
    return g;
  }

  function materialAla(delantera) {
    return new THREE.ShaderMaterial({
      uniforms: { uAngulo: { value: 0 }, uT: { value: 0 } }, side: THREE.DoubleSide,
      vertexShader: `uniform float uAngulo; varying vec2 vUv; varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() {
          vUv = uv; vP = position; float lado = sign(position.x), x = abs(position.x), a = uAngulo - 0.13 * x * cos(uAngulo * 1.4);   // la punta va con retraso
          vec3 p = vec3(lado * x * cos(a), position.y, position.z + x * sin(a)); vN = normalMatrix * vec3(-lado * sin(a), 0.0, cos(a));
          vec4 mv = modelViewMatrix * vec4(p, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} varying vec2 vUv; varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() {
          float u = vUv.x, v = vUv.y; vec3 n = normalize(vN), w = normalize(vV); bool dorso = dot(n, w) > 0.0; if (!dorso) n = -n;
          float ruido = snoise(vP * 3.0), escama = snoise(vec3(u * 260.0, v * 90.0, 1.0));
          float nervio = abs(fract(u * 9.0 + 0.06 * sin(v * 9.0)) - 0.5) * 2.0, linea = smoothstep(0.95 - 0.02 * v, 0.995, nervio) * smoothstep(0.05, 0.3, v);
          float celda = smoothstep(0.018, 0.0, abs(v - 0.42 - 0.05 * sin(u * 30.0)));
          float borde = smoothstep(${delantera ? "0.70" : "0.76"}, ${delantera ? "0.84" : "0.88"}, v + 0.05 * ruido + 0.05 * sin(u * 56.0) + ${delantera ? "0.16 * smoothstep(0.45, 0.2, abs(u - 0.42)) * v" : "0.0"});
          float cara = max(dot(n, w), 0.0);
          vec3 iris = mix(vec3(0.16, 0.05, 0.62), vec3(0.0, 0.3, 0.95), smoothstep(0.1, 0.6, cara)); iris = mix(iris, vec3(0.04, 0.72, 0.95), smoothstep(0.72, 1.12, cara + 0.14 * ruido));
          vec3 c = iris * (0.62 + 0.38 * smoothstep(0.0, 0.5, v)) * (1.0 + 0.16 * escama);
          if (!dorso) c = mix(vec3(0.2, 0.12, 0.06), vec3(0.42, 0.28, 0.15), 0.5 + 0.5 * sin(v * 22.0 + 2.0 * ruido)) * (1.0 + 0.1 * escama);          // envés pardo
          c = mix(c, c * 0.18, max(linea, celda * 0.7)); c = mix(c, vec3(0.012, 0.012, 0.022), borde);
          vec2 q = vec2(fract(u * 18.0) - 0.5, (v - 0.925) * 9.0); float lunar = smoothstep(0.24, 0.14, length(q));
          c = mix(c, vec3(0.82, 0.88, 0.95), lunar * borde);
          float d = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.35) / 1.35, 0.0), brillo = pow(max(dot(normalize(normalize(vec3(-0.45, 0.75, 0.5)) + w), n), 0.0), 18.0);
          vec3 luz = vec3(1.45, 1.4, 1.3) * d + vec3(0.35, 0.4, 0.5);
          gl_FragColor = vec4(c * luz + iris * brillo * (1.0 - borde) * (dorso ? 1.1 : 0.0) * (0.8 + 0.5 * escama) + 0.05 * estudio(reflect(-w, n), 0.5), 1.0);
        }`,
    });
  }

  function crearAlas() {
    const grupo = new THREE.Group(), del = materialAla(true), tras = materialAla(false);
    for (const s of [1, -1]) {
      const d = new THREE.Mesh(geometriaAla(DELANTERA, s), del), a = new THREE.Mesh(geometriaAla(TRASERA, s), tras);
      d.position.z = 0.05; d.frustumCulled = a.frustumCulled = false;
      grupo.add(a, d);
    }
    return { grupo, materiales: [del, tras] };
  }

  function crearCuerpo() {
    const grupo = new THREE.Group(), PELO = M.solido({ color: 0x1b1c2a, rugosidad: 0.8, grano: 0.9, escala: 34 }), NEGRO = M.solido({ color: 0x0c0d14, rugosidad: 0.15 });
    const poner = (g, m, x, y, z) => { const p = new THREE.Mesh(g, m); p.position.set(x, y, z); grupo.add(p); return p; };
    const abdomen = new THREE.SphereGeometry(1, 40, 64).scale(0.125, 0.85, 0.125), p = abdomen.attributes.position;
    for (let i = 0; i < p.count; i++) { const f = 1 + 0.07 * Math.sin(p.getY(i) * 34); p.setX(i, p.getX(i) * f); p.setZ(i, p.getZ(i) * f - 0.06 * p.getY(i) ** 2); }
    abdomen.computeVertexNormals();
    poner(abdomen, PELO, 0, -0.72, 0.02); poner(new THREE.SphereGeometry(1, 40, 28).scale(0.19, 0.4, 0.19), PELO, 0, 0.18, 0.06); poner(new THREE.SphereGeometry(0.145, 32, 24), PELO, 0, 0.66, 0.08);
    for (const s of [1, -1]) {
      poner(new THREE.SphereGeometry(0.075, 24, 18), M.metal({ color: 0x3a2a1c, rugosidad: 0.05, patina: 0 }), s * 0.1, 0.7, 0.13);
      const c = new THREE.CatmullRomCurve3([[0.05, 0.76, 0.1], [0.22, 1.15, 0.24], [0.5, 1.6, 0.3], [0.78, 1.92, 0.24]].map(([x, y, z]) => new THREE.Vector3(s * x, y, z)));
      grupo.add(new THREE.Mesh(new THREE.TubeGeometry(c, 50, 0.012, 8), NEGRO));
      const maza = poner(new THREE.SphereGeometry(0.035, 16, 12).scale(1, 2.4, 1), NEGRO, s * 0.79, 1.94, 0.24); maza.rotation.z = -s * 0.7;
    }
    grupo.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(Array.from({ length: 30 }, (_, i) => { const a = i / 29 * 11, r = 0.09 * (1 - i / 38); return new THREE.Vector3(0, 0.85 + Math.cos(a) * r - 0.05, 0.16 + Math.sin(a) * r); })), 90, 0.01, 6), NEGRO));
    return grupo;
  }

  function crearPolvo() {
    const N = 170, base = Array.from({ length: N }, () => [azar(), (azar() - 0.5) * 4.6, azar() * 6.28, azar()]);
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3), tamano: 0.065 }), p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    function mover(t) {
      base.forEach(([f, x, a, b], i) => {
        const u = (f + t * 0.13) % 1, k = Math.sin(Math.PI * u) * b ** 2 * (0.5 + 0.5 * Math.sin(t * 5 + a * 7)) * 1.4;
        p.setXYZ(i, x * (1 + 0.3 * u) + Math.sin(t * 0.7 + a) * 0.2, 0.9 - u * 3.6 + Math.sin(a * 5) * 0.8, (Math.cos(a) - 0.8) * 0.6); c.setXYZ(i, k * 0.25, k * 0.7, k * 1.2);
      });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const alas = crearAlas(), polvo = crearPolvo(), mariposa = new THREE.Group(), vuelo = new THREE.Group(), grupo = new THREE.Group();
  mariposa.add(alas.grupo, crearCuerpo());
  vuelo.add(mariposa, polvo.puntos);
  const halo = M.halo({ color: 0x1f5fae, radio: 4.4, intensidad: 0.42 });
  grupo.add(halo, vuelo);
  grupo.scale.setScalar(1.08);
  escena.add(grupo);

  return {
    actualizar(t) {
      // Aletea a ráfagas y planea entre medias.
      const rafaga = 0.5 + 0.5 * Math.sin(t * 0.8), a = 0.5 + (0.12 + 0.5 * rafaga) * Math.sin(t * 5.5 + 0.6 * Math.sin(t * 0.8));
      for (const m of alas.materiales) m.uniforms.uAngulo.value = a;
      alas.materiales[1].uniforms.uAngulo.value = a * 0.92 - 0.03;
      mariposa.position.set(0, 0.1 - Math.cos(t * 5.5) * 0.05 * rafaga, 0);
      mariposa.rotation.set(-0.5 + Math.sin(t * 0.6) * 0.1, 0.25 * Math.sin(t * 0.4), -0.32 + Math.sin(t * 0.5) * 0.1);
      polvo.mover(t);
      halo.material.uniforms.uT.value = t;
    },
  };
}
