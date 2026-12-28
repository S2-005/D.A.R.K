// BASE: corazón de laca roja con volumen de verdad: capa de barniz que refleja el estudio, brillo de rubí por dentro,
// escarcha fina, y un latido de dos golpes (lub-dub) que lo hincha y lanza ondas de luz.
// Capas (cada una es una función):
//   latido       -> cuánto se hincha en cada instante (0-1): dos golpes por PERIODO.
//   crearCorazon -> esfera moldeada con la fórmula del corazón y su laca.
//   crearOndas   -> ondas que salen con cada latido, siempre de cara a la cámara.
//   crearMotas   -> chispas rosadas que suben alrededor.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 77;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const PERIODO = 1.35, TAM = 2.25;

  function latido(t) {
    const c = ((t % PERIODO) + PERIODO) % PERIODO, golpe = (x, a) => (x > 0 ? a * Math.min(1, x * 16) * Math.exp(-x * 7.5) * 1.6 : 0);
    return golpe(c, 1) + golpe(c - 0.3, 0.6);
  }

  function crearCorazon() {
    const g = new THREE.SphereGeometry(15, 256, 160).rotateX(Math.PI / 2), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      // El pliegue es marcado arriba y se funde hacia el pecho del corazón.
      const y = p.getY(i), z = p.getZ(i), x = Math.min(19, Math.hypot(p.getX(i), 0.3 + 3 * Math.min(1, Math.abs(z) / 12)));
      p.setXYZ(i, p.getX(i) / 15 * TAM, ((y - 4 + x * Math.sqrt((20 - x) / 15)) / 1.2 + 2.4) / 15 * TAM, z / (2 - y / 15) * 1.12 / 15 * TAM);
    }
    g.computeVertexNormals();
    const material = new THREE.ShaderMaterial({
      uniforms: { uLat: { value: 0 } },
      vertexShader: `uniform float uLat; varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() { vP = position; vec3 p = position + normal * uLat * 0.13; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(p, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uLat; uniform mat3 normalMatrix; varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV); if (dot(n, v) < 0.0) n = -n;
          float frente = max(dot(n, v), 0.0), dif = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.35) / 1.35, 0.0);
          vec3 c = mix(vec3(0.2, 0.0, 0.015), vec3(0.72, 0.012, 0.03), dif) * (0.45 + 0.75 * frente);                  // laca: honda en los bordes
          c += vec3(0.55, 0.03, 0.05) * pow(frente, 3.0) * (0.16 + 0.8 * uLat);                                       // luz de dentro, con el latido
          vec3 q = vP * 34.0, chispa = vec3(snoise(q), snoise(q + 11.0), snoise(q + 23.0));                            // escarcha bajo el barniz
          c += vec3(1.0, 0.25, 0.22) * pow(max(dot(normalize(n + chispa * 0.7), normalize(vec3(-0.35, 0.6, 0.75))), 0.0), 24.0) * 0.28;
          float f = 0.05 + 0.95 * pow(1.0 - frente, 5.0);
          gl_FragColor = vec4(c + estudio(reflect(-v, n), 0.03) * f * 1.25 + vec3(0.55, 0.05, 0.12) * pow(1.0 - frente, 3.0) * 0.5, 1.0);
        }`,
    });
    return { malla: new THREE.Mesh(g, material), material };
  }

  function crearOndas() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uFase: { value: 0 } },
      vertexShader: `varying vec2 vXY; void main() { vXY = position.xy; float k = length(modelMatrix[1].xyz);
        gl_Position = projectionMatrix * (modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0) + vec4(position.xy, 0.0, 0.0) * k); gl_Position.z = gl_Position.w * 0.99998; }`,
      fragmentShader: `uniform float uFase; varying vec2 vXY;
        void main() { float r = length(vXY), l = 0.0;
          for (int i = 0; i < 2; i++) { float u = uFase + float(i), R = 1.7 + 1.65 * u, d = r - R; l += (d < 0.0 ? exp(d * 4.5) : exp(-d * d * 60.0)) * smoothstep(1.7, 0.2, u) * smoothstep(0.0, 0.15, u); }
          gl_FragColor = vec4(vec3(0.75, 0.07, 0.16) * l * 0.26 * smoothstep(4.9, 3.6, r), 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    return { malla: new THREE.Mesh(new THREE.PlaneGeometry(9.8, 9.8), material), material };
  }

  function crearMotas() {
    const N = 110, base = Array.from({ length: N }, () => [azar(), azar() * 6.28, 1.4 + 2.2 * azar(), 0.2 + 0.8 * azar() ** 3]);
    const puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3).fill(1), tamano: 0.075 });
    const p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    function mover(t) {
      base.forEach(([f, a, r, b], i) => {
        const u = (f + t * 0.06) % 1, k = Math.sin(Math.PI * u) * b * (0.6 + 0.4 * Math.sin(t * 2 + a * 5));
        p.setXYZ(i, Math.cos(a + t * 0.1) * r, -3 + u * 6.2, Math.sin(a + t * 0.1) * r);
        c.setXYZ(i, k * 1.2, k * 0.35, k * 0.45);
      });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const corazon = crearCorazon(), ondas = crearOndas(), motas = crearMotas(), grupo = new THREE.Group();
  const halo = M.halo({ color: 0xa01830, radio: 4.8, intensidad: 0.45 });
  grupo.add(halo, ondas.malla, corazon.malla, motas.puntos);
  escena.add(grupo);

  return {
    actualizar(t) {
      const l = latido(t);
      corazon.material.uniforms.uLat.value = l;
      corazon.malla.scale.setScalar(1 + 0.035 * l);
      corazon.malla.rotation.set(0.05, Math.sin(t * 0.4) * 0.55, 0);
      corazon.malla.position.y = Math.sin(t * 0.7) * 0.05;
      ondas.material.uniforms.uFase.value = (t % PERIODO) / PERIODO;
      halo.material.uniforms.uT.value = t;
      motas.mover(t);
    },
  };
}
