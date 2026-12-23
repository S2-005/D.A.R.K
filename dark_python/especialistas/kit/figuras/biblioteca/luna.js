// BASE: luna con relieve de verdad. Los cráteres tienen suelo hundido, borde levantado y sombra propia, más marcada
// cerca del terminador; mares de lava oscuros, cráteres jóvenes con rayos claros y luz cenicienta en la noche.
// Capas (cada una es una función; para otra luna cambia CRATERES_JOVENES, los colores o las escalas de `crateres`):
//   CRATERES_JOVENES -> dirección, tamaño y alcance de los rayos de los cráteres grandes y claros.
//   crearSuperficie  -> esfera cuyo shader suma alturas y su pendiente, y la ilumina con el sol.
//   crearHalo        -> resplandor frío muy tenue por el lado iluminado.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const RADIO = 2.35;
  // Sol en espacio de cámara: la fase se ve bien desde cualquier ángulo. z más alto = más llena.
  const SOL = new THREE.Vector3(-0.8, 0.36, 0.42).normalize();

  const CRATERES_JOVENES = [
    { dir: [-0.15, -0.62, 0.77], radio: 0.075, rayos: 1.0 },
    { dir: [-0.62, 0.22, 0.75], radio: 0.085, rayos: 0.6 },
    { dir: [0.35, 0.55, 0.75], radio: 0.06, rayos: 0.45 },
    { dir: [0.55, -0.3, -0.78], radio: 0.09, rayos: 0.9 },
    { dir: [-0.85, 0.1, -0.5], radio: 0.07, rayos: 0.6 },
  ];

  function crearSuperficie() {
    const J = CRATERES_JOVENES.length;
    const material = new THREE.ShaderMaterial({
      uniforms: {
        uSol: { value: SOL },
        uJoven: { value: CRATERES_JOVENES.map((c) => new THREE.Vector4(...new THREE.Vector3(...c.dir).normalize().toArray(), c.radio)) },
        uRayos: { value: CRATERES_JOVENES.map((c) => c.rayos) },
      },
      vertexShader: `
        varying vec3 vP; varying vec3 vV; varying mat3 vM;
        void main() {
          vP = position; vM = normalMatrix;
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          vV = -mv.xyz; gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        ${M.ruidoGLSL}
        uniform vec3 uSol; uniform vec4 uJoven[${J}]; uniform float uRayos[${J}];
        varying vec3 vP; varying vec3 vV; varying mat3 vM;

        vec4 azar4(vec3 c) {
          vec4 q = vec4(dot(c, vec3(127.1, 311.7, 74.7)), dot(c, vec3(269.5, 183.3, 246.1)),
                        dot(c, vec3(113.5, 271.9, 124.6)), dot(c, vec3(39.3, 91.7, 201.2)));
          return fract(sin(q) * 43758.5453);
        }
        // Perfil de un cráter a la distancia x (1 = borde): (altura, pendiente). Cuenco con suelo plano y borde levantado.
        vec2 perfil(float x) {
          float b = (x - 1.0) / 0.2, borde = exp(-b * b);
          vec2 r = vec2(0.42 * borde, -2.0 * b / 0.2 * 0.42 * borde);
          if (x < 1.0) { float k = 1.0 - x * x * x; r += vec2(-k * k, 6.0 * x * x * k); }
          return r;
        }
        // Cráteres repartidos por celdas: devuelve (pendiente xyz, altura). La pendiente sale exacta, sin repetir el cálculo.
        vec4 crateres(vec3 p, float escala, float cuantos) {
          vec3 q = p * escala, c = floor(q), f = fract(q);
          vec4 s = vec4(0.0);
          for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) for (int z = -1; z <= 1; z++) {
            vec3 g = vec3(float(x), float(y), float(z));
            vec4 h = azar4(c + g + escala);
            if (h.w > cuantos) continue;
            float radio = 0.16 + 0.36 * pow(h.w / cuantos, 3.0);        // muchos pequeños, pocos grandes
            vec3 r = f - g - h.xyz;
            float d = length(r) / radio;
            if (d > 1.7) continue;
            vec2 a = perfil(d) * (0.5 + 0.5 * h.x);                      // unos más gastados que otros
            s += vec4(r / max(d * radio, 1e-3) * a.y, a.x * radio);
          }
          return s;
        }

        void main() {
          vec3 p = normalize(vP);
          float mar = smoothstep(-0.08, 0.34, fbm(p * 1.25 + vec3(4.0, 1.0, 2.5)) + 0.1 * fbm(p * 5.0));
          float tierra = 1.0 - 0.8 * mar;                                // la lava tapó los cráteres viejos de los mares

          vec4 s = crateres(p, 3.2, 0.6) * 0.62 * tierra + crateres(p, 7.5, 0.6) * 0.5 * mix(0.35, 1.0, tierra)
                 + crateres(p, 17.0, 0.6) * 0.42 + crateres(p, 38.0, 0.55) * 0.3;
          // Ondulación del terreno: diferencias finitas de un ruido suave.
          float e = 0.012, n0 = snoise(p * 9.0) + 0.5 * snoise(p * 23.0);
          vec3 ondas = vec3(snoise((p + vec3(e, 0, 0)) * 9.0) + 0.5 * snoise((p + vec3(e, 0, 0)) * 23.0),
                            snoise((p + vec3(0, e, 0)) * 9.0) + 0.5 * snoise((p + vec3(0, e, 0)) * 23.0),
                            snoise((p + vec3(0, 0, e)) * 9.0) + 0.5 * snoise((p + vec3(0, 0, e)) * 23.0)) - n0;
          vec3 pendiente = s.xyz * 0.62 + ondas / e * 0.011 * (0.35 + 0.65 * tierra);

          // Cráteres jóvenes: hondos, claros y con rayos de material expulsado.
          float claro = 0.0;
          for (int i = 0; i < ${J}; i++) {
            vec3 c = uJoven[i].xyz, r = p - c;
            float d = length(r), x = d / uJoven[i].w;
            if (x < 1.8) pendiente += r / max(d, 1e-3) * perfil(x).y * 0.55;
            vec3 lado = normalize(cross(c, vec3(0.31, 0.9, 0.2))), otro = cross(c, lado);
            vec2 v = normalize(vec2(dot(r, lado), dot(r, otro)) + 1e-5);  // dirección del rayo alrededor del cráter
            float raya = smoothstep(0.1, 0.8, snoise(vec3(v * 3.2, float(i) * 7.0)) * 0.7 + 0.5 * snoise(vec3(v * 9.0, float(i))));
            float corona = exp(-pow(max(x - 0.6, 0.0) / 1.5, 1.2));
            claro += uRayos[i] * (0.8 * corona + raya * exp(-d * 2.4) * smoothstep(0.7, 2.0, x) * (0.65 + 0.35 * snoise(p * 26.0)));
          }

          vec3 n = normalize(p - (pendiente - p * dot(p, pendiente)));   // solo cuenta la pendiente sobre la superficie
          vec3 N = normalize(vM * n), L = normalize(vM * p);
          float dia = dot(L, uSol);
          float luz = max(dot(N, uSol), 0.0) * smoothstep(-0.06, 0.1, dia);
          // Superficie polvorienta: casi no se apaga hacia el borde (como la luna llena real).
          luz = mix(luz, pow(luz, 0.75), 0.4);

          float albedo = mix(0.60, 0.2, mar) + 0.3 * s.w + 0.13 * fbm(p * 3.1 + 9.0) + 0.07 * fbm(p * 14.0) + 0.03 * snoise(p * 70.0);
          albedo = clamp(albedo + claro * 0.75 * (1.0 - albedo), 0.08, 1.15);
          vec3 tono = mix(vec3(1.0, 0.95, 0.88), vec3(0.86, 0.92, 1.0), mar);
          vec3 color = tono * albedo * luz * 1.65;
          color += vec3(0.05, 0.075, 0.12) * albedo * (0.35 + 0.65 * max(dot(N, normalize(vV)), 0.0)) * (1.0 - smoothstep(-0.1, 0.2, dia)) * 0.5;
          gl_FragColor = vec4(color, 1.0);
        }`,
    });
    return new THREE.Mesh(new THREE.SphereGeometry(RADIO, 128, 96), material);
  }

  function crearHalo() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uSol: { value: SOL } },
      vertexShader: `
        varying vec2 vXY;
        void main() {
          vXY = position.xy;
          float escala = length(modelMatrix[1].xyz);
          gl_Position = projectionMatrix * (modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0) + vec4(position.xy, 0.0, 0.0) * escala);
        }`,
      fragmentShader: `
        uniform vec3 uSol; varying vec2 vXY;
        void main() {
          float d = length(vXY) / ${RADIO.toFixed(2)};
          float lado = 0.5 + 0.5 * dot(vXY / max(length(vXY), 1e-3), normalize(uSol.xy));
          float luz = exp(-max(d - 0.97, 0.0) * 6.5) * lado * lado * (1.0 - smoothstep(1.35, 1.75, d));
          gl_FragColor = vec4(vec3(0.34, 0.42, 0.58) * luz * 0.42, 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const halo = new THREE.Mesh(new THREE.PlaneGeometry(RADIO * 3.5, RADIO * 3.5), material);
    halo.renderOrder = -1;
    return halo;
  }

  const superficie = crearSuperficie(), grupo = new THREE.Group();
  superficie.rotation.z = 0.1;
  grupo.add(crearHalo(), superficie);
  escena.add(grupo);

  return {
    actualizar(t, dt) {
      superficie.rotation.y = t * 0.03;
    },
  };
}
