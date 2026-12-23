// BASE: planeta rocoso con océanos, nubes animadas en una capa aparte y atmósfera con dispersión en el borde.
// Capas (cada una es una función; para cambiar el planeta edita los shaders o añade/quita capas):
//   crearCuerpo      -> esfera con relieve procedural: océano, costa, tierra, roca y hielo, relieve y brillo del mar.
//   crearNubes       -> esfera algo mayor, transparente, con su propio giro; proyecta sombra sobre el cuerpo.
//   crearAtmosfera   -> cáscara aditiva que calcula cuánto aire atraviesa cada rayo (borde azul, atardecer rojizo).
// La luz está atada a la cámara (así siempre se ve el terminador). Para una luz fija en el mundo, sustituye
// actualizarLuz por un vector constante.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const RADIO = 2.6;               // planeta
  const RADIO_NUBES = RADIO * 1.014;
  const RADIO_ATMOSFERA = RADIO * 1.085;
  const NIVEL_MAR = 0.04;          // altura del terreno (ruido) por debajo de la cual hay agua

  const uLuz = { value: new THREE.Vector3(-0.8, 0.3, 0.5).normalize() };   // dirección hacia el sol, en el mundo
  const uT = { value: 0 };
  const uDifGiro = { value: 0 };   // giro del cuerpo menos giro de las nubes (para la sombra de las nubes)

  // ---- GLSL compartido -------------------------------------------------------------------------------
  const GLSL_COMUN = `
    ${M.ruidoGLSL}
    uniform float uT;
    uniform float uDifGiro;
    vec3 rotY(vec3 p, float a) { return vec3(cos(a) * p.x + sin(a) * p.z, p.y, -sin(a) * p.x + cos(a) * p.z); }

    // Altura del terreno en un punto de la esfera unidad (p normalizado). Deformar el dominio rompe la
    // regularidad del ruido y da costas con forma de costa, no de mancha.
    float altura(vec3 p) {
      vec3 q = p * 1.3 + vec3(4.0, 1.0, 2.0);
      vec3 aviso = vec3(snoise(q * 0.8), snoise(q * 0.8 + 7.1), snoise(q * 0.8 + 13.3));
      float continentes = fbm(q + aviso * 0.25);
      float cresta = snoise(q * 2.6 + aviso);
      float cordilleras = 1.0 - sqrt(cresta * cresta + 0.02);     // como 1-abs(), pero sin arista viva       // cresta: 1 en la línea de la cordillera
      return continentes + 0.09 * cordilleras * smoothstep(0.0, 0.3, continentes) + 0.025 * snoise(q * 9.0);
    }

    // Densidad de nubes (0..1) en el punto p, en el sistema de la capa de nubes.
    float nubes(vec3 p) {
      vec3 q = p * 1.7 + vec3(0.0, 0.0, uT * 0.02);
      q += 0.22 * vec3(snoise(q * 1.2 + 3.0), snoise(q * 1.2 + 9.0), snoise(q * 1.2 + 15.0));
      float c = fbm(q) + 0.12 * snoise(q * 6.0);
      return smoothstep(0.1, 0.5, c);
    }
  `;
  // Todo se calcula en el espacio del objeto (el cuerpo y las nubes giran cada uno por su lado).
  const VERTEX_OBJETO = `
    uniform vec3 uLuz;
    varying vec3 vP; varying vec3 vLuzObj; varying vec3 vVistaObj;
    void main() {
      vP = position;
      vec4 mundo = modelMatrix * vec4(position, 1.0);
      vLuzObj = uLuz * mat3(modelMatrix);                         // vector * matriz = traspuesta: mundo -> objeto
      vVistaObj = (cameraPosition - mundo.xyz) * mat3(modelMatrix);
      gl_Position = projectionMatrix * viewMatrix * mundo;
    }
  `;

  // ---- Capas -----------------------------------------------------------------------------------------
  function crearCuerpo() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uLuz, uT, uDifGiro },
      vertexShader: VERTEX_OBJETO,
      fragmentShader: `
        varying vec3 vP; varying vec3 vLuzObj; varying vec3 vVistaObj;
        ${GLSL_COMUN}
        const float MAR = ${NIVEL_MAR.toFixed(3)};

        // Albedo (color sin luz) y rugosidad del terreno en p. x de salida: cuánto es tierra (0 mar, 1 tierra).
        vec3 albedo(vec3 p, float h, out float tierra) {
          tierra = smoothstep(MAR - 0.01, MAR + 0.012, h);
          float prof = clamp((MAR - h) / 0.4, 0.0, 1.0);
          vec3 mar = mix(vec3(0.02, 0.17, 0.28), vec3(0.003, 0.02, 0.09), pow(prof, 0.6));
          mar = mix(mar, vec3(0.2, 0.55, 0.55), smoothstep(0.12, 0.0, MAR - h) * 0.35);   // aguas someras
          float humedad = snoise(p * 2.2 + 11.0) * 0.5 + 0.7 - abs(p.y) * 0.5;
          vec3 suelo = mix(vec3(0.42, 0.33, 0.18), vec3(0.11, 0.25, 0.07), smoothstep(0.25, 0.6, humedad));
          suelo *= 0.88 + 0.24 * snoise(p * 22.0) * 0.5 + 0.12 * snoise(p * 9.0);   // grano fino del suelo
          suelo = mix(suelo, vec3(0.3, 0.26, 0.23), smoothstep(MAR + 0.2, MAR + 0.5, h));   // roca en las alturas
          float hielo = smoothstep(0.78, 0.9, abs(p.y) + 0.07 * snoise(p * 5.0)) + smoothstep(MAR + 0.5, MAR + 0.7, h);
          suelo = mix(suelo, vec3(0.9, 0.93, 0.97), clamp(hielo, 0.0, 1.0));
          return mix(mar, suelo, tierra);
        }

        void main() {
          vec3 p = normalize(vP);
          vec3 luz = normalize(vLuzObj);
          vec3 vista = normalize(vVistaObj);
          float h = altura(p);
          float tierra;
          vec3 color = albedo(p, h, tierra);

          // Relieve: gradiente de la altura proyectado sobre la superficie, solo en tierra.
          float e = 0.01;
          vec3 g = vec3(altura(normalize(p + vec3(e, 0.0, 0.0))) - h,
                        altura(normalize(p + vec3(0.0, e, 0.0))) - h,
                        altura(normalize(p + vec3(0.0, 0.0, e))) - h) / e;
          g -= p * dot(g, p);
          vec3 n = normalize(p - g * 0.06 * tierra);

          // Sombra de las nubes: se mira la densidad un poco hacia el sol.
          float sombra = nubes(rotY(normalize(p + luz * 0.03), uDifGiro));
          float d = dot(n, luz);
          float dia = smoothstep(-0.12, 0.55, d);                   // terminador suave
          float luzSuelo = dia * (1.0 - 0.6 * sombra);

          vec3 sol = vec3(1.0, 0.96, 0.9) * 2.0;
          vec3 salida = color * (sol * luzSuelo + vec3(0.05, 0.07, 0.12));   // el lado oscuro no es negro puro

          // Brillo especular del sol sobre el mar (reflejo), tapado por las nubes.
          vec3 medio = normalize(luz + vista);
          float espejo = pow(max(dot(p, medio), 0.0), 140.0) * (1.0 - tierra) * dia * (1.0 - sombra);
          salida += vec3(1.0, 0.9, 0.75) * espejo * 2.2;

          // Atardecer en el terminador y dispersión azul en el borde del disco.
          salida += vec3(1.0, 0.4, 0.15) * exp(-pow((d - 0.03) / 0.1, 2.0)) * 0.22 * color;
          float borde = pow(1.0 - max(dot(p, vista), 0.0), 3.0);
          salida += vec3(0.2, 0.45, 1.0) * borde * smoothstep(-0.2, 0.6, d) * 0.5;
          gl_FragColor = vec4(salida, 1.0);
        }`,
    });
    return new THREE.Mesh(new THREE.SphereGeometry(RADIO, 160, 120), material);
  }

  function crearNubes() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uLuz, uT, uDifGiro },
      vertexShader: VERTEX_OBJETO,
      fragmentShader: `
        varying vec3 vP; varying vec3 vLuzObj; varying vec3 vVistaObj;
        ${GLSL_COMUN}
        void main() {
          vec3 p = normalize(vP);
          vec3 luz = normalize(vLuzObj);
          float densidad = nubes(p);
          float d = dot(p, luz);
          float dia = smoothstep(-0.1, 0.5, d);
          // Más densa = más blanca arriba y más gris por debajo.
          vec3 color = mix(vec3(0.55, 0.6, 0.7), vec3(1.0), smoothstep(0.2, 1.0, densidad));
          vec3 salida = color * (vec3(1.0, 0.97, 0.92) * 2.0 * dia + 0.02);
          salida += vec3(1.0, 0.4, 0.15) * exp(-pow((d - 0.03) / 0.1, 2.0)) * 0.25;   // atardecer en las nubes
          gl_FragColor = vec4(salida, densidad * 0.92);
        }`,
      transparent: true, depthWrite: false,
    });
    return new THREE.Mesh(new THREE.SphereGeometry(RADIO_NUBES, 128, 96), material);
  }

  function crearAtmosfera() {
    // Para cada píxel se calcula cuánto aire atraviesa el rayo de la cámara (cuerda dentro de la cáscara,
    // menos la parte tapada por el planeta). Como se anula en el borde de la cáscara, no hay contorno duro.
    const material = new THREE.ShaderMaterial({
      uniforms: { uLuz },
      vertexShader: `varying vec3 vMundo; void main() { vec4 m = modelMatrix * vec4(position, 1.0); vMundo = m.xyz; gl_Position = projectionMatrix * viewMatrix * m; }`,
      fragmentShader: `
        uniform vec3 uLuz; varying vec3 vMundo;
        const float R = ${RADIO.toFixed(3)};
        const float RA = ${RADIO_ATMOSFERA.toFixed(3)};
        void main() {
          vec3 origen = cameraPosition;
          vec3 rayo = normalize(vMundo - origen);
          float tc = dot(-origen, rayo);              // el planeta está en el origen: punto del rayo más cercano a él
          vec3 q = origen + rayo * tc;
          float d = length(q);                        // distancia mínima del rayo al centro
          float cuerdaAire = 2.0 * sqrt(max(RA * RA - d * d, 0.0));
          float cuerdaRoca = d < R ? 2.0 * sqrt(R * R - d * d) : 0.0;
          float camino = d < R ? 0.5 * (cuerdaAire - cuerdaRoca) : cuerdaAire;
          float altitud = max(d - R, 0.0) / (RA - R);
          float espesor = camino * exp(-altitud * 2.6) * (d < R ? 0.4 : 1.0);   // sobre el disco, menos aire visible   // el aire es más denso cerca del suelo
          float cantidad = 1.0 - exp(-espesor * 0.9);
          // Dónde le da el sol al tramo más bajo del rayo decide el color: azul de día, rojizo hacia el terminador.
          vec3 punto = d < R ? origen + rayo * (tc - sqrt(R * R - d * d)) : q;
          float sol = dot(normalize(punto), normalize(uLuz));
          vec3 color = mix(vec3(1.0, 0.38, 0.12), vec3(0.22, 0.5, 1.0), smoothstep(0.05, 0.5, sol));
          float luz = smoothstep(-0.1, 0.3, sol);
          gl_FragColor = vec4(color * cantidad * luz * 1.1, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    return new THREE.Mesh(new THREE.SphereGeometry(RADIO_ATMOSFERA, 96, 64), material);
  }

  // ---- Montaje ---------------------------------------------------------------------------------------
  const cuerpo = crearCuerpo();
  const capaNubes = crearNubes();
  const atmosfera = crearAtmosfera();
  const inclinado = new THREE.Group();   // el eje de giro va inclinado; cuerpo y nubes giran dentro de este grupo
  inclinado.rotation.z = 0.2;
  inclinado.add(cuerpo, capaNubes);
  const grupo = new THREE.Group();
  grupo.add(inclinado, atmosfera);
  escena.add(grupo);

  // Luz anclada a la cámara: llega desde la izquierda, algo por arriba y por detrás del observador.
  cuerpo.onBeforeRender = (rend, esc, cam) => {
    const m = cam.matrixWorld.elements;
    uLuz.value.set(-0.85 * m[0] + 0.3 * m[4] + 0.55 * m[8],
                   -0.85 * m[1] + 0.3 * m[5] + 0.55 * m[9],
                   -0.85 * m[2] + 0.3 * m[6] + 0.55 * m[10]).normalize();
  };

  return {
    actualizar(t, dt) {
      uT.value = t;
      cuerpo.rotation.y = t * 0.03;
      capaNubes.rotation.y = t * 0.05;
      uDifGiro.value = cuerpo.rotation.y - capaNubes.rotation.y;
    },
  };
}
