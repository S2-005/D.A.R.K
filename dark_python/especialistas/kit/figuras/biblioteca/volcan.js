// BASE: volcán en erupción: cono de roca con cárcavas y ceniza, cráter que hierve, ríos de lava que bajan enfriándose,
// surtidor de bombas incandescentes y columna de humo volumétrica encendida desde abajo.
// Capas (cada una es una función):
//   crearRuido   -> ruido suave en CPU que se repite cada PERIODO_RUIDO celdas.
//   alturaEn     -> perfil del cono con cárcavas y cráter.
//   crearMonte   -> malla del terreno; el shader pinta roca, ceniza y lava.
//   crearHumo    -> columna de humo que sube, atravesada rayo a rayo.
//   crearBombas  -> trozos de lava en tiro parabólico y pavesas.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 37;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const PERIODO_RUIDO = 8, R = 3.4, BOCA = 0.42, CIMA = 0.55, SUELO = -2.35;

  function crearRuido() {
    const N = PERIODO_RUIDO, v = Array.from({ length: N * N * N }, () => { const a = azar() * 6.283, z = azar() * 2 - 1, r = Math.sqrt(1 - z * z); return [Math.cos(a) * r, Math.sin(a) * r, z]; });
    const m = (a) => ((a % N) + N) % N, s = (t) => t * t * t * (t * (t * 6 - 15) + 10), l = (a, b, t) => a + (b - a) * t;
    return (x, y, z) => {
      const X = Math.floor(x), Y = Math.floor(y), Z = Math.floor(z), a = x - X, b = y - Y, c = z - Z, u = s(a), w = s(b), q = s(c);
      const f = (i, j, k) => { const g = v[m(X + i) + N * (m(Y + j) + N * m(Z + k))]; return g[0] * (a - i) + g[1] * (b - j) + g[2] * (c - k); };
      return l(l(l(f(0, 0, 0), f(1, 0, 0), u), l(f(0, 1, 0), f(1, 1, 0), u), w), l(l(f(0, 0, 1), f(1, 0, 1), u), l(f(0, 1, 1), f(1, 1, 1), u), w), q);
    };
  }
  const ruido = crearRuido();

  function alturaEn(x, z) {
    const r = Math.hypot(x, z), a = Math.atan2(z, x), e = Math.min(1, r / 1.4), n = ruido(Math.cos(a) * 2.6 + 3, r * 0.5, Math.sin(a) * 2.6), n2 = ruido(Math.cos(a) * 6.2, r * 1.3, Math.sin(a) * 6.2 + 5);
    const cono = (CIMA - SUELO) * Math.pow(Math.max(0, 1 - (r - BOCA) / (R - BOCA)), 1.9), borde = 1 + 0.07 * Math.sin(a * 3 + 1) + 0.05 * Math.sin(a * 7);
    if (r < BOCA * borde) return CIMA - 0.5 * (1 - (r / (BOCA * borde)) ** 3) - 0.02;
    return SUELO + cono * borde - (Math.abs(n) * 0.95 + Math.abs(n2) * 0.5) * e * Math.min(1, cono * 1.4) + ruido(x * 3.1, 0, z * 3.1) * 0.13 * Math.min(1, cono);
  }

  function crearMonte() {
    const NA = 300, NR = 130, pos = [], ind = [];
    for (let i = 0; i <= NR; i++) for (let j = 0; j <= NA; j++) { const r = R * Math.pow(i / NR, 1.35), a = j / NA * Math.PI * 2, x = Math.cos(a) * r, z = Math.sin(a) * r; pos.push(x, alturaEn(x, z), z); if (i && j) { const k = i * (NA + 1) + j; ind.push(k, k - 1, k - NA - 2, k, k - NA - 2, k - NA - 1); } }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(ind); g.computeVertexNormals();
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } }, side: THREE.DoubleSide, transparent: true,
      vertexShader: `varying vec3 vP; varying vec3 vNo; varying vec3 vN; void main() { vP = position; vNo = normal; vN = normalMatrix * normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL} uniform float uT; uniform mat3 normalMatrix; varying vec3 vP; varying vec3 vNo; varying vec3 vN;
        void main() {
          float r = length(vP.xz), a = atan(vP.z, vP.x), baja = (r - ${BOCA}) / ${(R - BOCA).toFixed(2)}; vec2 e = vP.xz / max(r, 0.01);
          vec3 g = vec3(snoise(vP * 7.0), snoise(vP * 7.0 + 9.0), snoise(vP * 7.0 + 21.0)), n = normalize(vN + normalMatrix * g * 0.09);
          float d = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.2) / 1.2, 0.0), estrato = 0.5 + 0.5 * sin(vP.y * 15.0 + 2.5 * g.x);
          vec3 c = mix(vec3(0.06, 0.047, 0.046), vec3(0.19, 0.135, 0.115), estrato * 0.6 + 0.2 * g.y); c = mix(c, vec3(0.13, 0.12, 0.12), smoothstep(0.55, 0.9, vNo.y + 0.12 * g.z) * 0.55);
          vec3 luz = c * (vec3(1.6, 1.48, 1.36) * d * d + vec3(0.12, 0.15, 0.24));
          // Ríos: canales que serpentean cuesta abajo y se estrechan al enfriarse.
          float lejos = 9.0, ancho = 0.075 + 0.05 * baja + 0.025 * snoise(vec3(r * 3.0, a, 2.0));
          for (int i = 0; i < 6; i++) { float k = float(i), giro = k * 1.047 + 0.35 * sin(k * 5.1) + 0.2 * sin(r * 2.3 + k * 2.0) + 0.09 * sin(r * 6.1 + k * 3.7), fin = 0.5 + 0.45 * fract(k * 0.618 + 0.3); float d1 = abs(mod(a - giro + 3.1416, 6.2832) - 3.1416) * r + 0.6 * smoothstep(fin - 0.1, fin + 0.1, baja); lejos = min(lejos, d1); }
          float rio = smoothstep(ancho, ancho * 0.45, lejos) * step(0.0, baja);
          float costra = snoise(vec3(e * 7.0, r * 4.5 - uT * 0.55)) * 0.6 + 0.4 * snoise(vec3(e * 16.0, r * 9.0 - uT * 0.8)), calor = rio * (1.2 - 0.6 * baja) * (0.62 + 0.55 * costra);
          if (r < ${(BOCA * 1.06).toFixed(3)}) calor = max(calor, smoothstep(${(BOCA * 1.08).toFixed(3)}, 0.15, r) * (0.95 + 0.4 * snoise(vec3(vP.xz * 6.0, uT * 0.7))));
          vec3 lava = mix(vec3(0.0), vec3(1.2, 0.09, 0.012), smoothstep(0.08, 0.45, calor)); lava = mix(lava, vec3(2.0, 0.62, 0.08), smoothstep(0.45, 0.85, calor)); lava = mix(lava, vec3(2.7, 1.75, 0.65), smoothstep(0.9, 1.35, calor));
          float cerca = exp(-lejos * 5.0) * smoothstep(1.0, 0.2, baja) * step(0.0, baja);
          luz = luz * (1.0 - smoothstep(0.1, 0.4, calor)) + lava + vec3(0.55, 0.1, 0.02) * (cerca * 0.22 + exp(-max(r - ${BOCA}, 0.0) * 4.0) * 0.35);
          gl_FragColor = vec4(luz, smoothstep(${R.toFixed(2)}, ${(R - 0.9).toFixed(2)}, r + 0.18 * g.x));
        }`,
    });
    return { malla: new THREE.Mesh(g, material), material };
  }

  function crearHumo() {
    const N = 48, datos = new Uint8Array(N * N * N);
    for (let k = 0; k < N; k++) for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) { const f = (e) => Math.abs(ruido(i / N * e, j / N * e, k / N * e)); datos[i + N * (j + N * k)] = Math.min(255, 255 * (f(4) * 1.05 + f(8) * 0.55)); }
    const vol = new THREE.Data3DTexture(datos, N, N, N);
    vol.format = THREE.RedFormat; vol.minFilter = vol.magFilter = THREE.LinearFilter; vol.wrapS = vol.wrapT = vol.wrapR = THREE.RepeatWrapping; vol.unpackAlignment = 1; vol.needsUpdate = true;
    const H = [2.0, 1.75, 1.75], material = new THREE.ShaderMaterial({
      uniforms: { uVol: { value: vol }, uT: { value: 0 }, uFuego: { value: 1 }, uCaja: { value: new THREE.Vector3(...H) } },
      vertexShader: `varying vec3 vP; varying vec3 vCam; void main() { vP = position; vCam = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `precision highp sampler3D; uniform sampler3D uVol; uniform vec3 uCaja; uniform float uT; uniform float uFuego; varying vec3 vP; varying vec3 vCam;
        float humo(vec3 p) {
          float u = (p.y + uCaja.y) / (2.0 * uCaja.y); vec2 eje = vec2(0.55 * u * u + 0.07 * sin(u * 5.0 - uT * 0.7), 0.06 * sin(u * 4.0 + uT * 0.5));
          float ancho = 0.22 + 1.2 * pow(u, 0.9), d = 1.0 - length(p.xz - eje) / ancho; if (d < -0.2) return 0.0;
          vec3 q = vec3(p.x - eje.x, p.y - uT * 0.42, p.z - eje.y) * 0.42; float n = texture(uVol, q).r + 0.45 * texture(uVol, q * 2.3 + 0.3).r;
          return clamp((d * 1.35 + 0.5 - n * 1.5) * 2.4, 0.0, 1.0) * smoothstep(0.88, 0.4, u + 0.25 * n - 0.1) * smoothstep(0.0, 0.06, u);
        }
        void main() {
          vec3 d = normalize(vP - vCam), a = (-uCaja - vCam) / d, b = (uCaja - vCam) / d, mn = min(a, b), mx = max(a, b);
          float t0 = max(max(mn.x, mn.y), max(mn.z, 0.0)), t1 = min(mx.x, min(mx.y, mx.z)), paso = 0.1, s = t0 + paso * fract(52.9829 * fract(dot(gl_FragCoord.xy, vec2(0.06711, 0.00584)))), T = 1.0; vec3 c = vec3(0.0);
          for (int i = 0; i < 44; i++) {
            if (s > t1 || T < 0.03) break;
            vec3 p = vCam + d * s; float m = humo(p);
            if (m > 0.01) {
              float sol = clamp(1.0 - 0.95 * humo(p + vec3(-0.17, 0.27, 0.17)), 0.0, 1.0), u = (p.y + uCaja.y) / (2.0 * uCaja.y);
              vec3 luz = vec3(0.27, 0.24, 0.235) * sol * sol + vec3(0.02, 0.022, 0.032) + vec3(1.7, 0.42, 0.07) * exp(-u * 5.0) * uFuego;
              float k = 1.0 - exp(-m * paso * 8.0); c += T * k * luz; T *= 1.0 - k;
            }
            s += paso;
          }
          gl_FragColor = vec4(c, 1.0 - T);
        }`,
      transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    const malla = new THREE.Mesh(new THREE.BoxGeometry(H[0] * 2, H[1] * 2, H[2] * 2), material);
    malla.position.y = CIMA + H[1] - 0.25; malla.renderOrder = 3;
    return { malla, material };
  }

  function crearBombas() {
    const N = 170, base = Array.from({ length: N }, () => [azar(), azar() * 6.28, 0.25 + 0.95 * azar(), 2.3 + 2.3 * azar(), azar()]), puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3), tamano: 0.1 }), p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    puntos.renderOrder = 4;
    function mover(t) {
      base.forEach(([f, a, v, w, b], i) => {
        const s = ((t * 0.62 + f) % 1) * 1.75, x = Math.cos(a) * v * s, z = Math.sin(a) * v * s, y = CIMA - 0.2 + w * s - 2.6 * s * s, suelo = Math.hypot(x, z) < R ? alturaEn(x, z) : SUELO, k = y > suelo ? Math.max(0, 1 - s / 1.75) * (0.5 + b) * 1.6 : 0;
        p.setXYZ(i, x, Math.max(y, suelo), z); c.setXYZ(i, k * 1.7, k * k * 0.62, k * k * k * 0.16);
      });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { puntos, mover };
  }

  const monte = crearMonte(), humo = crearHumo(), bombas = crearBombas(), volcan = new THREE.Group(), grupo = new THREE.Group();
  volcan.add(monte.malla, humo.malla, bombas.puntos);
  volcan.scale.setScalar(0.86); volcan.position.y = -0.25;
  const halo = M.halo({ color: 0xa83a12, radio: 4.8, intensidad: 0.42 });
  grupo.add(halo, volcan);
  escena.add(grupo);

  return {
    actualizar(t) {
      for (const m of [monte.material, humo.material, halo.material]) m.uniforms.uT.value = t;
      humo.material.uniforms.uFuego.value = 1 + 0.3 * Math.sin(t * 5.3) * Math.sin(t * 3.1);
      bombas.mover(t);
      monte.malla.rotation.y = t * 0.06; bombas.puntos.rotation.y = t * 0.06;
    },
  };
}
