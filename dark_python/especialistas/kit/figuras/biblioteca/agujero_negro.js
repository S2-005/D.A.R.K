// BASE: agujero negro con disco de acreción, arco lenteado, anillo de fotones y chispas.
// Capas (cada una es una función; para cambiar la figura edita o borra capas, no añadas opciones):
//   crearHorizonte -> esfera negra opaca (la sombra). Nada aditivo debe pintarse dentro de su radio.
//   crearDisco     -> anillo plano de plasma con turbulencia, gradiente térmico y efecto Doppler.
//   crearArco      -> la luz del disco trasero curvada por encima y por debajo de la sombra (billboard).
//   crearAnilloFotones -> círculo finísimo y muy brillante pegado a la sombra (billboard).
//   crearHalo      -> resplandor tenue fuera de la sombra (billboard).
//   crearChispas   -> partículas que orbitan en el disco.
// «Billboard» = malla que mira siempre a la cámara; se logra en el vertex shader (no hace falta JS).
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const RADIO_SOMBRA = 1.3;      // radio de la esfera negra
  const RADIO_DISCO_INT = 1.5;   // borde interior del disco
  const RADIO_DISCO_EXT = 4.2;   // borde exterior del disco
  const INCLINACION = 0.2;       // rad: cuánto se abre el disco hacia la cámara
  const NORMAL_DISCO = new THREE.Vector3(0, 1, 0).applyEuler(new THREE.Euler(INCLINACION, 0, 0));

  // ---- GLSL compartido -------------------------------------------------------------------------------
  // Color por temperatura: k=1 muy caliente (blanco azulado, borde interior), k=0 frío (rojo oscuro).
  // Los valores pasan de 1 a propósito: así brillan con el bloom de la página.
  const GLSL_PLASMA = `
    ${M.ruidoGLSL}
    vec3 temperatura(float k) {
      vec3 frio = vec3(0.9, 0.12, 0.02);
      vec3 ambar = vec3(1.9, 0.75, 0.15);
      vec3 caliente = vec3(2.5, 2.0, 1.4);
      return mix(mix(frio, ambar, smoothstep(0.0, 0.55, k)), caliente, smoothstep(0.7, 1.0, k));
    }
    // Plasma del disco en el radio r (de disco) y el ángulo phi. Devuelve rgb ya con su intensidad.
    // El disco gira más rápido por dentro (kepleriano): el patrón se corta en espirales con el tiempo.
    vec3 plasma(float r, float phi, float t) {
      float k = pow(clamp(1.0 - (r - ${RADIO_DISCO_INT.toFixed(2)}) / ${(RADIO_DISCO_EXT - RADIO_DISCO_INT).toFixed(2)}, 0.0, 1.0), 1.7);
      float fase = phi - t * 0.9 / pow(r, 1.5);
      // Ruido estirado: poca frecuencia a lo largo del azimut, mucha en el radio -> vetas casi circulares.
      float vetas = fbm(vec3(cos(fase) * 2.0, sin(fase) * 2.0, r * 6.0 - t * 0.15));
      float finas = snoise(vec3(cos(fase) * 5.0, sin(fase) * 5.0, r * 16.0));
      float brillo = smoothstep(-0.3, 0.45, vetas + 0.25 * finas) * 1.3 + 0.2;
      return temperatura(k) * brillo * (0.2 + 0.9 * k) * 0.7;
    }
  `;

  // ---- Billboards: vértice que coloca el anillo en el plano de la pantalla ---------------------------
  // vRho/vAng: radio y ángulo en pantalla. vEje: ángulo en pantalla de la normal del disco; vAbierto: lo
  // frontal que se ve el disco (0 = de canto, 1 = de frente). Sirven para saber dónde se curva la luz.
  const VERTEX_BILLBOARD = `
    uniform vec3 uNormalDisco;
    varying vec2 vXY; varying float vEje; varying float vAbierto;
    void main() {
      vXY = position.xy;
      vec2 n = (viewMatrix * vec4(uNormalDisco, 0.0)).xy;
      vEje = atan(n.y, n.x);
      vAbierto = abs((viewMatrix * vec4(uNormalDisco, 0.0)).z);
      vec4 centro = modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0);
      gl_Position = projectionMatrix * (centro + vec4(position.xy, 0.0, 0.0));
    }
  `;
  const VARYINGS_BILLBOARD = `varying vec2 vXY; varying float vEje; varying float vAbierto;`;

  function materialBillboard(fragmento) {
    return new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uNormalDisco: { value: NORMAL_DISCO } },
      vertexShader: VERTEX_BILLBOARD,
      fragmentShader: `uniform float uT; ${VARYINGS_BILLBOARD} ${GLSL_PLASMA} ${fragmento}`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    });
  }

  // ---- Capas -----------------------------------------------------------------------------------------
  function crearHorizonte() {
    const malla = new THREE.Mesh(
      new THREE.SphereGeometry(RADIO_SOMBRA, 64, 64),
      new THREE.MeshBasicMaterial({ color: 0x000000 }));
    return malla;
  }

  function crearDisco() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `
        varying vec2 vXY; varying vec3 vMundo; varying vec3 vGiro;
        void main() {
          vXY = position.xy;
          vGiro = mat3(modelMatrix) * vec3(-position.y, position.x, 0.0);   // sentido de giro en el mundo
          vMundo = (modelMatrix * vec4(position, 1.0)).xyz;
          gl_Position = projectionMatrix * viewMatrix * vec4(vMundo, 1.0);
        }`,
      fragmentShader: `
        uniform float uT; varying vec2 vXY; varying vec3 vMundo; varying vec3 vGiro;
        ${GLSL_PLASMA}
        void main() {
          float r = length(vXY);
          vec3 color = plasma(r, atan(vXY.y, vXY.x), uT);
          // Doppler: la parte que gira hacia la cámara brilla más; la que se aleja, menos.
          float acerca = dot(normalize(vGiro), normalize(cameraPosition - vMundo));
          color *= pow(1.0 + 0.6 * acerca, 2.5);
          // Bordes suaves: sin corte seco ni por dentro ni por fuera.
          float borde = smoothstep(${RADIO_DISCO_INT.toFixed(2)}, ${(RADIO_DISCO_INT + 0.35).toFixed(2)}, r)
                      * (1.0 - smoothstep(${(RADIO_DISCO_EXT - 1.1).toFixed(2)}, ${RADIO_DISCO_EXT.toFixed(2)}, r));
          gl_FragColor = vec4(color * borde, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    });
    const malla = new THREE.Mesh(new THREE.RingGeometry(RADIO_DISCO_INT, RADIO_DISCO_EXT, 256, 64), material);
    malla.rotation.x = -Math.PI / 2;   // el anillo nace en XY; aquí se tumba al plano XZ
    return malla;
  }

  function crearArco() {
    // La luz del disco que queda detrás de la sombra llega curvada: se ve como un arco por arriba y otro por abajo.
    const fragmento = `
      void main() {
        float rho = length(vXY);
        float ang = atan(vXY.y, vXY.x);
        float t = clamp((rho - ${RADIO_SOMBRA.toFixed(2)}) / 1.5, 0.0, 1.0);   // 0 pegado a la sombra, 1 lejos
        // Dónde se concentra el arco: cerca del eje del disco; si se mira de frente, forma un anillo completo.
        float eje = pow(abs(sin(ang - vEje + 1.5708)), 1.3);
        float peso = mix(eje, 1.0, smoothstep(0.1, 0.8, vAbierto));
        // Muestrea el mismo plasma que el disco, a un radio de disco que crece con la distancia a la sombra.
        vec3 color = plasma(mix(1.6, 3.3, t), ang, uT) * 0.8;
        float caida = exp(-t * 3.0) * (1.0 - smoothstep(0.8, 1.0, t));
        color *= pow(1.0 + 0.5 * -cos(ang), 2.0);   // lado izquierdo (se acerca) más brillante
        gl_FragColor = vec4(color * peso * caida * smoothstep(0.0, 0.03, t), 1.0);
      }`;
    return new THREE.Mesh(new THREE.RingGeometry(RADIO_SOMBRA + 0.02, RADIO_SOMBRA + 1.8, 192, 40),
      materialBillboard(fragmento));
  }

  function crearAnilloFotones() {
    const fragmento = `
      void main() {
        float d = abs(length(vXY) - ${(RADIO_SOMBRA + 0.035).toFixed(3)});
        float anillo = exp(-d * 75.0) + 0.35 * exp(-d * 18.0);
        float lado = 1.0 - 0.4 * cos(atan(vXY.y, vXY.x));   // más brillante a la izquierda
        gl_FragColor = vec4(vec3(4.0, 3.2, 2.2) * anillo * lado * 0.55, 1.0);
      }`;
    return new THREE.Mesh(new THREE.RingGeometry(RADIO_SOMBRA + 0.005, RADIO_SOMBRA + 0.5, 192, 4),
      materialBillboard(fragmento));
  }

  function crearHalo() {
    const fragmento = `
      void main() {
        float rho = length(vXY);
        float luz = exp(-(rho - ${RADIO_SOMBRA.toFixed(2)}) * 1.6) * smoothstep(${RADIO_SOMBRA.toFixed(2)}, ${(RADIO_SOMBRA + 0.15).toFixed(2)}, rho);
        gl_FragColor = vec4(vec3(1.2, 0.5, 0.15) * luz * 0.12, 1.0);
      }`;
    return new THREE.Mesh(new THREE.RingGeometry(RADIO_SOMBRA, 5.5, 96, 24), materialBillboard(fragmento));
  }

  const N_CHISPAS = 900;
  const chispas = { radio: new Float32Array(N_CHISPAS), fase: new Float32Array(N_CHISPAS),
                    altura: new Float32Array(N_CHISPAS), vel: new Float32Array(N_CHISPAS) };
  function crearChispas() {
    // Posiciones iniciales pseudoaleatorias deterministas (la animación solo depende de t).
    let semilla = 7;
    const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
    const colores = new Float32Array(N_CHISPAS * 3);
    for (let i = 0; i < N_CHISPAS; i++) {
      const f = Math.pow(azar(), 1.5);
      const r = RADIO_DISCO_INT + f * (RADIO_DISCO_EXT - 1.0 - RADIO_DISCO_INT);
      chispas.radio[i] = r;
      chispas.fase[i] = azar() * Math.PI * 2;
      chispas.altura[i] = (azar() - 0.5) * 0.25 * (r / RADIO_DISCO_EXT);
      chispas.vel[i] = 0.9 / Math.pow(r, 1.5) * (0.9 + azar() * 0.2);   // misma ley que el plasma
      colores.set([THREE.MathUtils.lerp(2.4, 1.3, f), THREE.MathUtils.lerp(1.9, 0.4, f), THREE.MathUtils.lerp(1.3, 0.08, f)], i * 3);
    }
    return M.particulas({ posiciones: new Float32Array(N_CHISPAS * 3), colores, tamano: 0.05 });
  }

  // ---- Montaje ---------------------------------------------------------------------------------------
  const grupo = new THREE.Group();
  const discoGrupo = new THREE.Group();          // lo que se inclina: disco y chispas
  discoGrupo.rotation.x = INCLINACION;
  const horizonte = crearHorizonte();
  const disco = crearDisco();
  const arco = crearArco();
  const anillo = crearAnilloFotones();
  const halo = crearHalo();
  const puntos = crearChispas();
  discoGrupo.add(disco, puntos);
  grupo.add(halo, arco, horizonte, discoGrupo, anillo);
  escena.add(grupo);

  const materialesTiempo = [disco.material, arco.material, anillo.material, halo.material];
  const lente = M.distorsion({ centro: new THREE.Vector3(0, 0, 0), radio: 3.2, fuerza: 0.8 });

  function moverChispas(t) {
    const pos = puntos.geometry.attributes.position.array;
    for (let i = 0; i < N_CHISPAS; i++) {
      const a = chispas.fase[i] + t * chispas.vel[i];   // antihorario visto desde arriba, como el disco
      pos[i * 3] = Math.cos(a) * chispas.radio[i];
      pos[i * 3 + 1] = chispas.altura[i];
      pos[i * 3 + 2] = -Math.sin(a) * chispas.radio[i];
    }
    puntos.geometry.attributes.position.needsUpdate = true;
  }

  return {
    actualizar(t, dt) {
      for (const m of materialesTiempo) m.uniforms.uT.value = t;
      moverChispas(t);
      lente.radio = 3.2 + Math.sin(t * 0.7) * 0.05;
    },
  };
}
