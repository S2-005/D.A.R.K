// BASE: estrella con superficie granulada que hierve, manchas, corona con rayos y llamaradas en arco.
// Capas (cada una es una función):
//   crearSuperficie -> esfera con granulación celular (Worley), manchas con umbra y penumbra, y oscurecimiento del limbo; brilla en HDR.
//   crearCorona     -> plano que mira a la cámara (billboard): aro caliente, serpentinas suaves y halo; la esfera lo tapa por delante.
//   crearLlamarada  -> un arco de plasma que nace en un punto de la superficie, sube y cae en otro; se repite por ciclos.
// Las llamaradas son hijas del grupo que gira con la estrella.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const RADIO = 2.2;
  const RADIO_CORONA_PLANO = 5.8;   // semilado del plano de la corona

  // ---- Capas -----------------------------------------------------------------------------------------
  function crearSuperficie() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `
        varying vec3 vP; varying vec3 vN; varying vec3 vVista;
        void main() {
          vP = position;
          vN = normalize(normalMatrix * normal);
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          vVista = -mv.xyz;
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        ${M.ruidoGLSL}
        uniform float uT;
        varying vec3 vP; varying vec3 vN; varying vec3 vVista;

        // Rampa de color por «temperatura» (0 frío/oscuro ... 1 muy caliente).
        vec3 temperatura(float k) {
          vec3 oscuro = vec3(0.5, 0.09, 0.01);
          vec3 naranja = vec3(1.0, 0.42, 0.06);
          vec3 amarillo = vec3(1.0, 0.78, 0.32);
          vec3 blanco = vec3(1.0, 0.96, 0.85);
          vec3 c = mix(oscuro, naranja, smoothstep(0.0, 0.35, k));
          c = mix(c, amarillo, smoothstep(0.35, 0.7, k));
          return mix(c, blanco, smoothstep(0.7, 1.0, k));
        }

        // Ruido celular (Worley): distancia al centro de celda más cercano (x) y al segundo (y).
        // Los centros se mueven despacio con el tiempo, así los granos cambian de forma sin parpadear.
        vec3 azar3(vec3 c) {
          return fract(sin(vec3(dot(c, vec3(127.1, 311.7, 74.7)), dot(c, vec3(269.5, 183.3, 246.1)),
                                dot(c, vec3(113.5, 271.9, 124.6)))) * 43758.5453);
        }
        vec2 celdas(vec3 p, float t) {
          vec3 i = floor(p), f = fract(p);
          float d1 = 8.0, d2 = 8.0;
          for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) for (int z = -1; z <= 1; z++) {
            vec3 g = vec3(float(x), float(y), float(z));
            vec3 o = 0.5 + 0.45 * sin(t + 6.2831 * azar3(i + g));
            vec3 r = g + o - f;
            float d = dot(r, r);
            if (d < d1) { d2 = d1; d1 = d; } else if (d < d2) { d2 = d; }
          }
          return sqrt(vec2(d1, d2));
        }

        // Granulación: granos brillantes con el centro más caliente y carriles oscuros FINOS entre ellos.
        float granulos(vec3 p, float escala, float t) {
          vec2 d = celdas(p * escala, t);
          float borde = 0.35 + 0.65 * smoothstep(0.0, 0.28, d.y - d.x);   // carril oscuro suave, no una línea dura
          float centro = 1.0 - smoothstep(0.0, 0.85, d.x);
          return borde * (0.65 + 0.35 * centro);
        }

        void main() {
          vec3 p = normalize(vP);
          // Dos escalas de granos (la fina, más tenue) y supergranulación suave de fondo.
          float g = 0.6 * granulos(p, 34.0, uT * 0.35) + 0.4 * granulos(p, 78.0, uT * 0.6 + 3.0);
          float superg = 0.5 + 0.5 * snoise(p * 3.0 + vec3(0.0, uT * 0.02, 0.0));
          float k = 0.22 + 0.55 * g + 0.13 * superg;
          // Manchas solares: umbra oscura con penumbra, solo en una franja cercana al ecuador.
          float m = fbm(p * 1.7 + 7.0) * (1.0 - smoothstep(0.3, 0.65, abs(p.y)));
          float penumbra = smoothstep(0.42, 0.52, m);
          float umbra = smoothstep(0.52, 0.6, m);
          k = mix(k, 0.28, penumbra * 0.7);
          k = mix(k, 0.05, umbra);

          // Oscurecimiento del borde (limbo): menos luz y más roja hacia el borde.
          float mu = max(dot(normalize(vN), normalize(vVista)), 0.0);
          float limbo = max(1.0 - 0.75 * (1.0 - mu) - 0.2 * (1.0 - mu) * (1.0 - mu), 0.32);   // sin borde negro
          vec3 color = temperatura(k * mix(0.55, 1.0, pow(mu, 0.7)));   // el limbo además se enfría (más rojo)
          // HDR: el centro supera el umbral del bloom (~1.2) y la estrella brilla como fuente de luz.
          color *= 1.5 * limbo;
          gl_FragColor = vec4(color, 1.0);
        }`,
    });
    return new THREE.Mesh(new THREE.SphereGeometry(RADIO, 128, 96), material);
  }

  function crearCorona() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `
        varying vec2 vXY;
        void main() {
          vXY = position.xy;
          vec4 centro = modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0);
          gl_Position = projectionMatrix * (centro + vec4(position.xy, 0.0, 0.0));   // billboard
        }`,
      fragmentShader: `
        ${M.ruidoGLSL}
        uniform float uT; varying vec2 vXY;
        void main() {
          float x = length(vXY) / ${(RADIO).toFixed(3)};   // 1 = borde de la estrella
          float ang = atan(vXY.y, vXY.x);
          if (x < 0.985) discard;   // solapa un poco con la esfera: sin rendija oscura en el borde
          // Serpentinas: pocas, anchas y suaves (no «pelo»); se estiran hacia fuera y cambian despacio.
          float s = snoise(vec3(cos(ang) * 3.0, sin(ang) * 3.0, uT * 0.04));
          float sFina = snoise(vec3(cos(ang) * 9.0, sin(ang) * 9.0, x * 0.8 - uT * 0.06));
          float serpentinas = 0.75 + 0.35 * s + 0.12 * sFina;
          float largo = mix(1.5, 2.4, 0.5 + 0.5 * s);                // unas llegan más lejos que otras
          // Brillo: aro caliente pegado al limbo + corona que cae rápido + halo amplio muy tenue.
          float aro = exp(-max(x - 1.0, 0.0) * 28.0);
          float corona = exp(-(x - 1.0) * 3.2) * serpentinas * (1.0 - smoothstep(largo * 0.7, largo, x));
          float halo = exp(-(x - 1.0) * 1.4) * 0.07 * (1.0 - smoothstep(1.8, 2.45, x));   // se apaga antes del borde del plano
          vec3 caliente = vec3(1.0, 0.72, 0.38);
          vec3 tibio = vec3(1.0, 0.38, 0.08);
          vec3 color = mix(caliente, tibio, smoothstep(1.0, 1.8, x)) * corona * 0.55;
          color += vec3(1.0, 0.7, 0.4) * aro * 1.2;                // supera el umbral: el bloom lo abre en resplandor
          color += vec3(1.0, 0.5, 0.2) * halo;
          gl_FragColor = vec4(color, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    return new THREE.Mesh(new THREE.PlaneGeometry(RADIO_CORONA_PLANO * 2, RADIO_CORONA_PLANO * 2), material);
  }

  // Punto de la superficie (o a cierta altura) para latitud y longitud dadas, en radianes.
  function punto(lat, lon, altura) {
    const r = RADIO * (1 + altura);
    return new THREE.Vector3(r * Math.cos(lat) * Math.cos(lon), r * Math.sin(lat), r * Math.cos(lat) * Math.sin(lon));
  }

  function crearLlamarada({ lat, lon, ancho, altura, fase }) {
    // Arco: pie, dos puntos altos y el otro pie. M.tubo suaviza la curva y da la coordenada u (0..1) a lo largo.
    const lonB = lon + ancho;
    const camino = [punto(lat, lon, -0.02), punto(lat + 0.06, lon + ancho * 0.2, altura * 0.7),
                    punto(lat + 0.1, lon + ancho * 0.5, altura), punto(lat + 0.06, lon + ancho * 0.8, altura * 0.7),
                    punto(lat, lonB, -0.02)];
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uFase: { value: fase } },
      vertexShader: `
        varying vec2 vUv; varying vec3 vN; varying vec3 vVista;
        void main() {
          vUv = uv;
          vN = normalize(normalMatrix * normal);
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          vVista = -mv.xyz;
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform float uT; uniform float uFase;
        varying vec2 vUv; varying vec3 vN; varying vec3 vVista;
        void main() {
          // Ciclo de 9 s: el plasma sube desde un pie (cabeza), llena el arco y se apaga por el otro extremo.
          float vida = fract((uT + uFase) / 9.0);
          float cabeza = vida * 1.5;
          float visible = smoothstep(cabeza, cabeza - 0.08, vUv.x) * smoothstep(cabeza - 0.7, cabeza - 0.3, vUv.x);
          float centro = max(dot(normalize(vN), normalize(vVista)), 0.0);
          float nucleo = pow(centro, 6.0);                       // hilo central muy caliente
          float vaina = pow(centro, 1.2);                        // plasma más frío alrededor
          float apagado = 1.0 - smoothstep(0.75, 1.0, vida);
          float hebras = 0.7 + 0.3 * sin(vUv.x * 60.0 - uT * 5.0 + vUv.y * 12.0);   // filamentos retorcidos
          vec3 rojo = vec3(1.0, 0.22, 0.04), blanco = vec3(1.0, 0.85, 0.6);
          vec3 color = rojo * vaina * 1.6 + blanco * nucleo * 3.0;
          color *= mix(0.6, 1.0, sin(vUv.x * 3.14159));          // los pies más tenues que la cima
          gl_FragColor = vec4(color * visible * apagado * hebras, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    return M.tubo(camino, 0.07, material);
  }

  // ---- Montaje ---------------------------------------------------------------------------------------
  const superficie = crearSuperficie();
  const corona = crearCorona();
  const llamaradas = [
    { lat: 0.15, lon: 0.0, ancho: 0.7, altura: 0.6, fase: 0 },
    { lat: -0.3, lon: 1.6, ancho: 0.6, altura: 0.5, fase: 3 },
    { lat: 0.4, lon: 2.9, ancho: 0.8, altura: 0.7, fase: 6 },
    { lat: -0.1, lon: 4.2, ancho: 0.65, altura: 0.55, fase: 1.5 },
    { lat: 0.25, lon: 5.4, ancho: 0.55, altura: 0.45, fase: 4.5 },
  ].map(crearLlamarada);

  const cuerpo = new THREE.Group();   // lo que gira junto: superficie y llamaradas
  cuerpo.add(superficie, ...llamaradas);
  cuerpo.rotation.z = 0.12;
  const grupo = new THREE.Group();
  grupo.add(cuerpo, corona);
  escena.add(grupo);

  const materiales = [superficie.material, corona.material, ...llamaradas.map((l) => l.material)];
  return {
    actualizar(t, dt) {
      for (const m of materiales) m.uniforms.uT.value = t;
      superficie.rotation.y = t * 0.03;
      for (const l of llamaradas) l.rotation.y = t * 0.03;
    },
  };
}
