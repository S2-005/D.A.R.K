// BASE: galaxia espiral de gran diseño: disco de gas con dos brazos mayores y espolones, vetas de polvo oscuro por
// dentro de cada brazo, regiones rosas donde nacen estrellas, cúmulos azules, bulbo dorado y miles de estrellas.
// Capas (cada una es una función; ENROLLE cambia lo cerrada que es la espiral):
//   crearGas      -> láminas del disco: el shader dibuja brazos, filamentos, polvo que tapa la luz y nebulosas rosas.
//   crearEstrellas -> estrellas sueltas sobre los brazos, entre ellos y en el halo.
//   crearBulbo    -> resplandor dorado del centro, aplastado como el disco.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const R = 4.3, ENROLLE = 2.5;
  let semilla = 77;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const gauss = () => (azar() + azar() + azar() - 1.5) * 0.8;

  function crearGas() {
    const grupo = new THREE.Group(), CAPAS = 3;
    for (let k = 0; k < CAPAS; k++) {
      const material = new THREE.ShaderMaterial({
        uniforms: { uCapa: { value: k } },
        vertexShader: `varying vec2 vXY; void main() { vXY = vec2(position.x, -position.z); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
        fragmentShader: `${M.ruidoGLSL}
          uniform float uCapa; varying vec2 vXY;
          void main() {
            float r = length(vXY), l = log(max(r, 0.12));
            if (r > ${(R * 1.12).toFixed(2)}) discard;
            float giro = atan(vXY.y, vXY.x) - ${ENROLLE.toFixed(2)} * l;                 // ángulo «desenrollado»: constante a lo largo de un brazo
            vec3 q = vec3(cos(giro), sin(giro), l * 0.9);                                // así el ruido se estira siguiendo la espiral
            float n1 = fbm(q * 1.7 + 3.0), n2 = fbm(vec3(q.xy * 4.5, l * 3.6) + 11.0), grumo = fbm(vec3(vXY * 2.6, uCapa * 3.0));
            float fase = 2.0 * giro + n1 * 1.5;
            float brazo = pow(0.5 + 0.5 * cos(fase), 2.4), espolon = pow(0.5 + 0.5 * cos(fase * 2.0 + 1.9 + n2 * 2.0), 4.0) * 0.35;
            float disco = exp(-r * 0.52) * (1.0 - smoothstep(${(R * 0.62).toFixed(2)}, ${(R * 1.1).toFixed(2)}, r + n1 * 0.9));
            float luz = (brazo + espolon) * (0.45 + 0.9 * max(n2 + 0.35, 0.0)) + 0.1;
            vec3 tono = mix(vec3(1.0, 0.78, 0.52), vec3(0.42, 0.62, 1.0), smoothstep(0.5, 2.1, r));
            vec3 c = tono * luz * disco * 1.05;
            // Nebulosas rosas y cúmulos azules, en nudos sobre los brazos.
            float nudo = smoothstep(0.42, 0.75, snoise(vec3(vXY * 3.1, 5.0 + uCapa))) * brazo * smoothstep(0.7, 1.3, r) * (1.0 - smoothstep(3.0, 4.2, r));
            c += vec3(1.0, 0.24, 0.42) * nudo * (0.5 + grumo) * 0.42;
            float cumulo = smoothstep(0.55, 0.85, snoise(vec3(vXY * 4.3, 19.0 + uCapa))) * brazo * smoothstep(1.0, 1.8, r) * disco;
            c += vec3(0.5, 0.75, 1.0) * cumulo * 1.6;
            // Polvo: corre por el borde interior del brazo y tapa lo que hay detrás.
            float veta = pow(0.5 + 0.5 * cos(fase + 1.15), 5.0) * smoothstep(-0.25, 0.35, n2 + 0.4 * grumo) * smoothstep(0.35, 0.8, r) * (1.0 - smoothstep(2.6, 4.0, r));
            c *= 1.0 - 0.85 * veta;
            c += vec3(0.09, 0.03, 0.012) * veta * disco;
            float borde = 1.0 - smoothstep(${(R * 0.95).toFixed(2)}, ${(R * 1.12).toFixed(2)}, r);
            gl_FragColor = vec4(c * borde * 0.62, veta * 0.6 * borde);
          }`,
        transparent: true, depthWrite: false, side: THREE.DoubleSide,
        blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
      });
      const lamina = new THREE.Mesh(new THREE.PlaneGeometry(R * 2.3, R * 2.3).rotateX(-Math.PI / 2), material);
      lamina.position.y = (k - (CAPAS - 1) / 2) * 0.07;
      lamina.renderOrder = k;
      grupo.add(lamina);
    }
    return grupo;
  }

  function crearEstrellas() {
    const finas = { p: [], c: [] }, vivas = { p: [], c: [] };
    const poner = (d, x, y, z, c, f) => { d.p.push(x, y, z); d.c.push(c[0] * f, c[1] * f, c[2] * f); };
    for (let i = 0; i < 15000; i++) {
      const r = 0.35 + (R * 1.02 - 0.35) * azar() ** 0.8, suelta = azar() < 0.35;
      const a = suelta ? azar() * 6.283 : (i % 2) * Math.PI + gauss() * 0.62;
      const th = -(a + ENROLLE * Math.log(r)), k = Math.min(1, r / 2.2), y = gauss() * (0.1 + 0.22 * Math.exp(-r * 1.4));   // el plano mira hacia +y: el ángulo se invierte
      const c = [1 - 0.42 * k, 0.8 - 0.04 * k, 0.55 + 0.45 * k], brillo = (0.1 + 0.5 * azar() ** 3) * (suelta ? 0.55 : 1) * (1.15 - r / R * 0.6);
      poner(finas, r * Math.cos(th), y, r * Math.sin(th), c, brillo);
      if (i % 60 === 0) poner(vivas, r * Math.cos(th), y, r * Math.sin(th), suelta ? [1, 0.8, 0.6] : [0.6, 0.8, 1], 0.35 + 0.9 * azar());
    }
    for (let i = 0; i < 500; i++) {                             // halo de estrellas viejas
      const d = new THREE.Vector3(gauss(), gauss(), gauss()).normalize().multiplyScalar(0.6 + 3.6 * azar() ** 1.5);
      poner(finas, d.x, d.y * 0.6, d.z, [1, 0.8, 0.62], 0.1 + 0.25 * azar());
    }
    const grupo = new THREE.Group();
    for (const [d, tamano] of [[finas, 0.028], [vivas, 0.075]]) {
      const puntos = M.particulas({ posiciones: d.p, colores: d.c, tamano });
      puntos.renderOrder = 5;
      grupo.add(puntos);
    }
    return grupo;
  }

  function crearBulbo() {
    const material = new THREE.ShaderMaterial({
      vertexShader: `varying vec2 vXY; varying float vAlto;
        void main() {
          vXY = position.xy; float k = length(modelMatrix[1].xyz);
          vec3 eje = (modelViewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz / k;            // normal del disco vista desde la cámara
          vec2 arriba = normalize(eje.xy + vec2(1e-4, 1e-4)); vAlto = mix(0.5, 1.0, abs(eje.z));  // de canto se ve más chato
          vec2 giro = vec2(position.x * arriba.y + position.y * arriba.x, -position.x * arriba.x + position.y * arriba.y);
          gl_Position = projectionMatrix * (modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0) + vec4(giro, 0.0, 0.0) * k);
        }`,
      fragmentShader: `varying vec2 vXY; varying float vAlto;
        void main() {
          float r = length(vec2(vXY.x, vXY.y / vAlto));
          vec3 c = vec3(1.0, 0.93, 0.8) * exp(-r * r * 34.0) * 1.5 + vec3(1.0, 0.74, 0.42) * exp(-r * 3.4) * 0.95 + vec3(0.8, 0.45, 0.2) * exp(-r * 1.5) * 0.12;
          gl_FragColor = vec4(c * (1.0 - smoothstep(1.4, 2.4, r)), 1.0);
        }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const malla = new THREE.Mesh(new THREE.PlaneGeometry(5, 5), material);
    malla.renderOrder = 4;
    return malla;
  }

  const disco = new THREE.Group(), galaxia = new THREE.Group();
  disco.add(crearGas(), crearEstrellas());
  galaxia.add(disco, crearBulbo());
  galaxia.scale.setScalar(0.8);
  escena.add(galaxia);

  return {
    actualizar(t) {
      disco.rotation.y = t * 0.05;
      galaxia.rotation.set(0.62 + Math.sin(t * 0.15) * 0.08, 0, -0.3 + Math.sin(t * 0.11) * 0.05);
    },
  };
}
