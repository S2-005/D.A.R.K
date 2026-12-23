// BASE: cristal de nieve de seis brazos tallado en hielo: tallos y ramas facetadas con su arista central, placas
// hexagonales en el centro y en las puntas, luz fría que entra y se parte en colores, y copos que caen alrededor.
// Capas (cada una es una función):
//   piezasBrazo  -> datos de UN brazo: tallo, ramas a 60° y ramitas, con largo y ancho de cada pieza.
//   crearCopo    -> talla cada pieza como una gema, repite el brazo seis veces y lo une en una sola malla.
//   crearHielo   -> shader: facetas, refracción teñida, iridiscencia, aristas y destellos.
//   crearNieve   -> copos pequeños de seis puntas que caen, unos nítidos y otros desenfocados.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 6;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const G60 = Math.PI / 3, LARGO = 3.05;

  // Cada pieza: { x, y, a, largo, w0, w1, h }: origen, ángulo, largo, medio ancho al empezar y al acabar, relieve.
  function piezasBrazo() {
    const lista = [{ x: 0.3, y: 0, a: 0, largo: LARGO - 0.3, w0: 0.1, w1: 0.075, h: 0.13 }];
    for (let k = 0; k < 9; k++) {
      const s = 0.85 + k * 0.23, u = (s - 0.6) / (LARGO - 0.6);
      const largo = 1.12 * Math.sin(Math.PI * Math.pow(u, 0.8)) * (k % 2 ? 0.52 : 1) * (0.94 + 0.12 * azar());
      for (const l of [1, -1]) {
        const a = l * G60, w = k % 2 ? 0.038 : 0.058;
        lista.push({ x: s, y: 0, a, largo, w0: w * 0.8, w1: w, h: 0.075 });
        if (k % 2 === 0 && largo > 0.5) for (const q of [0.5, 0.78]) for (const m of [1, -1]) {
          lista.push({ x: s + Math.cos(a) * largo * q, y: Math.sin(a) * largo * q, a: a + m * G60, largo: largo * 0.36 * (1.15 - q), w0: 0.02, w1: 0.028, h: 0.045 });
        }
      }
    }
    lista.push({ x: LARGO - 0.5, y: 0, a: 0, largo: 0.62, w0: 0.03, w1: 0.17, h: 0.1 });       // placa de la punta
    lista.push({ x: 0.0, y: 0, a: 0, largo: 0.86, w0: 0.02, w1: 0.3, h: 0.16 });               // estrella central
    lista.push({ x: 0.0, y: 0, a: G60 / 2, largo: 0.6, w0: 0.02, w1: 0.2, h: 0.1 });
    return lista;
  }

  function crearCopo(material) {
    const pos = [], uv = [], sem = [];
    const brazo = piezasBrazo(), CANTO = 0.025;
    const tri = (f, id, ...v) => { for (const [x, y, z, u] of v) { const p = f(x, y); pos.push(p[0], p[1], z); uv.push(u, x); sem.push(id); } };
    for (let k = 0; k < 6; k++) for (const g of brazo) {
      const b = k * G60, X = g.x * Math.cos(b) - g.y * Math.sin(b), Y = g.x * Math.sin(b) + g.y * Math.cos(b), a = g.a + b;
      const f = (x, y) => [X + x * Math.cos(a) - y * Math.sin(a), Y + x * Math.sin(a) + y * Math.cos(a)], id = azar();
      const xh = Math.max(g.largo - g.w1 * 1.73, g.largo * 0.3), xc = xh + (g.largo - xh) * 0.25;          // punta a 60°
      for (const c of [1, -1]) for (const l of [1, -1]) {                                                // c: cara, l: lado; u = 0 en la arista, 1 en el borde
        const r0 = [0, l * g.w0, c * CANTO, 1], r1 = [xh, l * g.w1, c * CANTO, 1], p = [g.largo, 0, c * CANTO, 1], c0 = [0, 0, c * g.h, 0], c1 = [xc, 0, c * g.h, 0];
        tri(f, id, r0, r1, c1); tri(f, id, r0, c1, c0); tri(f, id, r1, p, c1);
        if (c > 0) {
          const baja = (q) => [q[0], q[1], -CANTO, 1];
          tri(f, id, r0, r1, baja(r1)); tri(f, id, r0, baja(r1), baja(r0)); tri(f, id, r1, p, baja(p)); tri(f, id, r1, baja(p), baja(r1));
        }
      }
    }
    // Placa hexagonal del centro, con un escalón.
    for (const [r, z] of [[0.72, 0.045], [0.5, 0.085]]) for (let k = 0; k < 6; k++) for (const c of [1, -1]) {
      const a = k * G60, d = a + G60, q = (rr, an, zz, u) => [rr * Math.cos(an), rr * Math.sin(an), zz, u], id = 0.1 * k;
      tri((x, y) => [x, y], id, q(r * 0.86, a, c * z, 0.4), q(r * 0.86, d, c * z, 0.4), [0, 0, c * z, 0.4]);
      tri((x, y) => [x, y], id, q(r, a, 0, 1), q(r, d, 0, 1), q(r * 0.86, d, c * z, 0));
      tri((x, y) => [x, y], id, q(r, a, 0, 1), q(r * 0.86, d, c * z, 0), q(r * 0.86, a, c * z, 0));
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setAttribute("aSem", new THREE.Float32BufferAttribute(sem, 1));
    g.computeVertexNormals();
    return new THREE.Mesh(g, material);
  }

  function crearHielo() {
    return new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `attribute float aSem; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec2 vUv; varying float vSem;
        void main() { vP = position; vN = normalMatrix * normal; vUv = uv; vSem = aSem; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL}
        uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec2 vUv; varying float vSem;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV); if (dot(n, v) < 0.0) n = -n;
          n = normalize(n + 0.05 * vec3(snoise(vP * 9.0), snoise(vP * 9.0 + 7.0), 0.0));
          float f = 0.05 + 0.95 * pow(1.0 - max(dot(n, v), 0.0), 3.0), r = length(vP.xy) / ${LARGO.toFixed(2)};
          vec3 dentro = refract(-v, n, 0.76);
          float luz = dot(estudio(vec3(dentro.xy * 2.4, -dentro.z), 0.2), vec3(0.33)), aire = fbm(vP * 3.5);
          vec3 c = mix(vec3(0.012, 0.06, 0.2), vec3(0.32, 0.66, 1.0), clamp(-0.02 + luz * 0.5 + 0.45 * aire, 0.0, 1.0)) * 0.75;
          c += vec3(0.2, 0.5, 0.95) * exp(-r * 3.2) * 0.75;                                        // luz fría en el corazón
          c += estudio(reflect(-v, n), 0.05) * (0.07 + f * 0.9) * vec3(0.8, 0.93, 1.0);
          vec3 arcoiris = 0.5 + 0.5 * cos(6.283 * (dot(n, vec3(0.9, 0.7, 0.4)) * 1.3 + r * 0.7 + vec3(0.0, 0.33, 0.67)));
          c += arcoiris * f * 0.35;
          float w = fwidth(vUv.x);
          float arista = smoothstep(w * 1.6, 0.0, vUv.x) + smoothstep(1.0 - w * 1.6, 1.0, vUv.x) * 0.6;
          c += vec3(0.65, 0.88, 1.0) * arista * 0.38;
          c += vec3(1.0) * pow(0.5 + 0.5 * sin(uT * 1.1 + vSem * 43.0 + dot(n, vec3(11.0, 7.0, 5.0))), 60.0) * 1.8;
          gl_FragColor = vec4(c, 1.0);
        }`,
      side: THREE.DoubleSide,
    });
  }

  function crearNieve() {
    const N = 170, base = [], colores = [];
    for (let i = 0; i < N; i++) {
      base.push({ x: (azar() - 0.5) * 10.5, y: azar() * 9, z: (azar() - 0.5) * 6, v: 0.22 + 0.3 * azar(), f: azar() * 6.28 });
      const b = 0.12 + 0.6 * azar() ** 2;
      colores.push(b * 0.75, b * 0.9, b);
    }
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores, tamano: 0.15 });
    puntos.material.fragmentShader = `varying vec3 vC;
      void main() {                                             // copo de seis puntas; los tenues salen desenfocados
        vec2 q = gl_PointCoord * 2.0 - 1.0; float r = length(q), a = atan(q.y, q.x) + vC.r * 40.0;
        float punta = pow(abs(cos(a * 3.0)), 14.0) * smoothstep(1.0, 0.2, r), nitido = smoothstep(0.2, 0.4, vC.b);
        float copo = mix(exp(-r * r * 3.5) * 0.55, punta + exp(-r * r * 26.0), nitido);
        gl_FragColor = vec4(vC * copo * (1.0 - smoothstep(0.85, 1.0, r)), 1.0);
      }`;
    const p = puntos.geometry.attributes.position;
    puntos.frustumCulled = false;
    function mover(t) {
      base.forEach((b, i) => p.setXYZ(i, b.x + Math.sin(t * 0.6 + b.f) * 0.3, (((b.y - t * b.v) % 9) + 9) % 9 - 4.5, b.z + Math.cos(t * 0.5 + b.f) * 0.3));
      p.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const hielo = crearHielo(), copo = crearCopo(hielo), nieve = crearNieve();
  const halo = M.halo({ color: 0x3f86d8, radio: 4.8, intensidad: 0.4 }), grupo = new THREE.Group();
  grupo.add(halo, copo, nieve.puntos);
  escena.add(grupo);

  return {
    actualizar(t) {
      hielo.uniforms.uT.value = t;
      halo.material.uniforms.uT.value = t;
      copo.rotation.set(Math.sin(t * 0.4) * 0.3, 0.25 + Math.sin(t * 0.3) * 0.5, t * 0.08, "XYZ");
      nieve.mover(t);
    },
  };
}
