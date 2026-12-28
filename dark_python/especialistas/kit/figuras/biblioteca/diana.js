// BASE: diana de tiro con arco: rollo de paja cosido, cara de lona con los anillos oficiales, caballete de nogal con
// herrajes de latón, dos flechas ya clavadas y otra que llega cada pocos segundos, se clava y vibra.
// Capas (cada una es una función):
//   dibujarDiana   -> lienzo con los anillos, su tinta gastada y los agujeros viejos.
//   crearDiana     -> rollos de paja y cara de lona, con la sombra de las flechas.
//   crearCaballete -> patas, travesaño y herrajes.
//   crearFlecha    -> astil, punta, tres plumas curvas y culatín.
//   crearImpacto   -> astillas de paja y polvo que saltan al clavarse.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 31;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const R = 2.25, CARA = 0.26, CICLO = 7, VUELO = 0.4, FLECHAS = [[0.16, 0.12], [-0.62, -0.3], [0.5, 0.78]];
  const NOGAL = M.madera({ color: 0x7a4426, oscuro: 0x2a1108, barniz: 0.4 }), LATON = M.metal({ color: 0xd9a54e, rugosidad: 0.2, patina: 0.2 });

  function dibujarDiana() {
    const T = 1400, c = document.createElement("canvas");
    c.width = c.height = T;
    const g = c.getContext("2d"), m = T / 2, COLORES = ["#ece6d6", "#ece6d6", "#23221f", "#23221f", "#2f78b4", "#2f78b4", "#c5302a", "#c5302a", "#e9bb35", "#e9bb35"];
    g.fillStyle = "#cdb98c"; g.fillRect(0, 0, T, T);
    COLORES.forEach((col, i) => {
      g.fillStyle = col; g.beginPath(); g.arc(m, m, m * 0.95 * (1 - i / 10), 0, 7); g.fill();
      g.strokeStyle = i === 2 || i === 3 ? "#cfc8b8" : "rgba(20,16,10,0.75)"; g.lineWidth = 3; g.stroke();
    });
    g.strokeStyle = "#23221f"; g.lineWidth = 3; g.beginPath(); g.arc(m, m, 32, 0, 7); g.moveTo(m - 10, m); g.lineTo(m + 10, m); g.moveTo(m, m - 10); g.lineTo(m, m + 10); g.stroke();
    for (let i = 0; i < 9000; i++) { const x = azar() * T, y = azar() * T, v = azar() < 0.5; g.fillStyle = azar() < 0.5 ? "rgba(255,245,220,0.07)" : "rgba(30,18,5,0.08)"; g.fillRect(x, y, v ? 2 : 26, v ? 26 : 2); }   // trama de la lona
    for (let i = 0; i < 26; i++) { const a = azar() * 6.28, r = m * 0.75 * Math.sqrt(azar()), x = m + Math.cos(a) * r, y = m + Math.sin(a) * r; g.fillStyle = "rgba(235,215,165,0.55)"; g.beginPath(); g.arc(x, y, 8, 0, 7); g.fill(); g.fillStyle = "#1a1208"; g.beginPath(); g.arc(x, y, 5, 0, 7); g.fill(); }
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 16;
    return t;
  }

  function crearDiana() {
    const grupo = new THREE.Group(), PAJA = M.solido({ color: 0xb08a45, rugosidad: 0.9, grano: 0.9, escala: 16 }), HILO = M.solido({ color: 0x6b4a22, rugosidad: 0.9 });
    for (let i = 0; i < 4; i++) for (const r of [R + 0.03, R - 0.22]) { const rollo = new THREE.Mesh(new THREE.TorusGeometry(r, 0.105, 16, 160), PAJA); rollo.position.z = -0.32 + i * 0.165; grupo.add(rollo); }
    grupo.add(new THREE.Mesh(new THREE.CircleGeometry(R, 96).rotateY(Math.PI).translate(0, 0, -0.36), PAJA));
    const N = 44, puntadas = new THREE.InstancedMesh(new THREE.TorusGeometry(0.34, 0.014, 8, 28).scale(0.42, 1, 1).rotateY(Math.PI / 2), HILO, N), mz = new THREE.Matrix4();
    for (let i = 0; i < N; i++) { const a = i / N * Math.PI * 2; puntadas.setMatrixAt(i, mz.makeRotationZ(a).multiply(new THREE.Matrix4().makeTranslation(0, R + 0.02, -0.07)).multiply(new THREE.Matrix4().makeRotationX(Math.PI / 2))); }
    grupo.add(puntadas);
    const material = new THREE.ShaderMaterial({
      uniforms: { uTex: { value: dibujarDiana() }, uF: { value: FLECHAS.map(([x, y]) => new THREE.Vector3(x, y, 1)) }, uOnda: { value: 9 } },
      vertexShader: `uniform float uOnda; uniform vec3 uF[3]; varying vec2 vXY; varying vec2 vUv; varying vec3 vN;
        void main() { vXY = position.xy; vUv = uv; vec3 p = position; float d = length(p.xy - uF[2].xy); p.z += 0.05 * exp(-uOnda * 5.0) * cos(d * 7.0 - uOnda * 30.0) * exp(-d); vN = normalMatrix * normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL} uniform sampler2D uTex; uniform vec3 uF[3]; uniform mat3 normalMatrix; varying vec2 vXY; varying vec2 vUv; varying vec3 vN;
        void main() {
          vec3 c = texture2D(uTex, vUv).rgb, g = vec3(snoise(vec3(vXY * 1.8, 1.0)), snoise(vec3(vXY * 1.8, 5.0)), 0.0) * 0.1; float sombra = 0.0, r = length(vXY);
          vec3 n = normalize(vN + normalMatrix * (g + vec3(vXY * 0.03, 0.0)));                                        // la lona no está del todo tensa
          for (int i = 0; i < 3; i++) { vec2 p = vXY - uF[i].xy, d = normalize(vec2(0.62, -0.78)); float a = clamp(dot(p, d), 0.0, 1.5); sombra = max(sombra, uF[i].z * smoothstep(0.05 + a * 0.05, 0.0, length(p - d * a)) * (1.0 - a * 0.45)); }
          float l = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.45) / 1.45, 0.0);
          gl_FragColor = vec4(c * (vec3(1.2, 1.12, 1.0) * l + 0.1) * (1.0 - 0.6 * sombra) * mix(0.6, 1.0, smoothstep(${R.toFixed(2)}, ${(R - 0.3).toFixed(2)}, r)), 1.0);
        }`,
    });
    const cara = new THREE.Mesh(new THREE.CircleGeometry(R, 128), material);
    // Un disco con vértices interiores para que la onda del impacto se vea recorrer la lona.
    cara.geometry = new THREE.RingGeometry(0.001, R - 0.02, 128, 40);
    cara.position.z = CARA;
    grupo.add(cara);
    return { grupo, material };
  }

  function crearCaballete() {
    const grupo = new THREE.Group(), eje = new THREE.Vector3(0, 1, 0);
    const viga = (a, b, grueso) => {
      const va = new THREE.Vector3(...a), vb = new THREE.Vector3(...b), L = va.distanceTo(vb), s = new THREE.Shape(), h = grueso / 2 - 0.03;
      s.moveTo(-h, -h); s.lineTo(h, -h); s.lineTo(h, h); s.lineTo(-h, h); s.closePath();
      const m = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: L - 0.06, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.03, bevelSegments: 4 }).translate(0, 0, -L / 2 + 0.03).rotateX(Math.PI / 2), NOGAL);
      m.position.copy(va).lerp(vb, 0.5); m.quaternion.setFromUnitVectors(eje, vb.sub(va).normalize());
      grupo.add(m);
    };
    viga([-0.42, 2.75, -0.62], [-1.75, -3.3, 0.35], 0.24); viga([0.42, 2.75, -0.62], [1.75, -3.3, 0.35], 0.24); viga([0, 2.7, -0.8], [0, -3.3, -2.3], 0.22);
    viga([-1.72, -2.36, 0.24], [1.72, -2.36, 0.24], 0.2);
    const perno = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 1.3, 24).rotateZ(Math.PI / 2), LATON);
    perno.position.set(0, 2.6, -0.62);
    grupo.add(perno);
    for (const x of [-1.545, 1.545]) { const c = new THREE.Mesh(new THREE.SphereGeometry(0.075, 20, 14).scale(1, 1, 0.5), LATON); c.position.set(x, -2.36, 0.36); grupo.add(c); }
    return grupo;
  }

  function crearFlecha() {
    const pivote = new THREE.Group(), L = 2.0, cilindro = (r1, r2, l, z, m) => { const c = new THREE.Mesh(new THREE.CylinderGeometry(r1, r2, l, 20).rotateX(Math.PI / 2), m); c.position.z = z; pivote.add(c); };
    cilindro(0.032, 0.032, L, L / 2 - 0.12, M.madera({ color: 0xb98046, oscuro: 0x6b3f1c, eje: [0, 0, 1], barniz: 0.4 }));
    cilindro(0.045, 0.036, 0.14, 0.02, LATON); cilindro(0.046, 0.046, 0.12, L - 0.1, M.solido({ color: 0xb3201b, rugosidad: 0.2 })); cilindro(0.036, 0.036, 0.03, L - 0.68, LATON);
    const N = 14, pos = [], uv = [], ind = [];
    for (let i = 0; i <= N; i++) { const k = i / N, alto = 0.21 * Math.pow(k, 0.55) * (1 - 0.35 * k ** 6), z = L - 0.66 + 0.5 * k; for (const j of [0, 0.5, 1]) { pos.push(0.03 * j * j, 0.03 + alto * j, z + 0.1 * j * k); uv.push(k, 0.35 + 0.65 * j); } if (i) { const a = i * 3; for (const o of [0, 1]) ind.push(a + o - 3, a + o, a + o - 2, a + o, a + o + 1, a + o - 2); } }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(ind); g.computeVertexNormals();
    for (let k = 0; k < 3; k++) { const p = new THREE.Mesh(g, M.hoja(k ? { base: 0xe9e2d2, medio: 0xe9e2d2, punta: 0xcfc6b2 } : { base: 0xc22a22, medio: 0xc22a22, punta: 0x8d1712 })); p.rotation.z = k * Math.PI * 2 / 3; pivote.add(p); }
    return pivote;
  }

  function crearImpacto() {
    const N = 60, base = Array.from({ length: N }, () => [azar() * 6.28, 0.3 + azar(), 0.4 + azar() * 1.4, azar()]);
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3), tamano: 0.07 }), p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    function mover(s) {
      puntos.visible = s > 0 && s < 1.6;
      if (!puntos.visible) return;
      const f = 1 - Math.exp(-s * 3.5), k = Math.max(0, 1 - s / 1.6) ** 2;
      base.forEach(([a, v, z, b], i) => { p.setXYZ(i, FLECHAS[2][0] + Math.cos(a) * v * f * 0.9, FLECHAS[2][1] + Math.sin(a) * v * f * 0.9 - s * s * 0.7, CARA + z * f); c.setXYZ(i, k * (0.5 + b), k * 0.7 * (0.5 + b), k * 0.32 * (0.5 + b)); });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const diana = crearDiana(), flechas = FLECHAS.map(crearFlecha), impacto = crearImpacto(), conjunto = new THREE.Group(), blanco = new THREE.Group(), grupo = new THREE.Group();
  blanco.add(diana.grupo, ...flechas, impacto.puntos);
  blanco.position.y = 0.55; blanco.rotation.x = -0.12;
  FLECHAS.forEach(([x, y], i) => { flechas[i].position.set(x, y, CARA); flechas[i].rotation.set(-0.06 - 0.05 * i, 0.07 - 0.09 * i, i * 0.7); });
  conjunto.add(blanco, crearCaballete());
  const halo = M.halo({ color: 0x8a5a2c, radio: 4.8, intensidad: 0.38 });
  grupo.add(halo, conjunto);
  escena.add(grupo);

  return {
    actualizar(t) {
      // La tercera flecha llega, se clava, vibra y se desvanece antes de repetir.
      const s = (t + 5) % CICLO - VUELO, f = flechas[2], vuela = Math.max(0, -s / VUELO), queda = s > 0 ? 1 - Math.min(1, Math.max(0, (s - 5.9) / 0.5)) : 1;
      f.position.set(FLECHAS[2][0] - vuela * 1.2, FLECHAS[2][1] - vuela * vuela * 0.8, CARA + vuela * 5);
      f.rotation.x = -0.16 + (s > 0 ? Math.exp(-s * 3) * Math.sin(s * 55) * 0.09 : 0);
      f.scale.setScalar(Math.max(0.001, queda * Math.min(1, (1 - vuela) * 5)));
      diana.material.uniforms.uF.value[2].z = s > 0 ? queda : 0;
      diana.material.uniforms.uOnda.value = s > 0 ? s : 9;
      impacto.mover(s);
      conjunto.rotation.y = -0.42 + Math.sin(t * 0.35) * 0.3;
      halo.material.uniforms.uT.value = t;
    },
  };
}
