// BASE: cúmulo volumétrico de verdad: el algodón se hornea una vez en una textura 3D (densidad y luz del sol) y el
// shader la atraviesa rayo a rayo. Base plana, copas encendidas, borde de plata y una bandada que pasa.
// Capas (cada una es una función):
//   crearRuido      -> ruido suave en CPU, para el horneado.
//   hornearVolumen  -> textura 3D con densidad (BOLAS + ruido) y luz ya sombreada desde SOL.
//   crearNube       -> caja cuyo shader recorre el volumen; colores de luz y sombra.
//   crearJirones    -> velos finos que se desprenden.
//   crearPajaros    -> bandada que cruza por delante.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 19;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const CAJA = [3.3, 2.3, 1.8], REJILLA = [74, 53, 42], BASE = -1.05, SOMBRA = 9, SOL = [-0.45, 0.78, 0.44];
  const BOLAS = [[0, -0.1, 0, 1.45], [-1.25, -0.45, 0.1, 1.15], [1.3, -0.5, 0, 1.2], [0.45, 0.75, -0.1, 1.05], [-0.55, 0.55, 0.25, 0.95], [2.15, -0.75, 0.15, 0.8], [-2.15, -0.8, -0.05, 0.75], [1.05, 0.25, 0.5, 0.85], [-0.2, -0.5, 0.75, 0.95], [0.6, -0.6, -0.7, 0.95]];

  function crearRuido() {
    const tabla = Array.from({ length: 256 }, (_, i) => i);
    for (let i = 255; i > 0; i--) { const j = Math.floor(azar() * (i + 1)); [tabla[i], tabla[j]] = [tabla[j], tabla[i]]; }
    const h = (x, y, z) => tabla[(tabla[(tabla[x & 255] + y) & 255] + z) & 255];
    const g = (k, x, y, z) => { const c = k & 15, u = c < 8 ? x : y, v = c < 4 ? y : c === 12 || c === 14 ? x : z; return (c & 1 ? -u : u) + (c & 2 ? -v : v); }, s = (t) => t * t * t * (t * (t * 6 - 15) + 10), l = (a, b, t) => a + (b - a) * t;
    return (x, y, z) => {
      const X = Math.floor(x), Y = Math.floor(y), Z = Math.floor(z), a = x - X, b = y - Y, c = z - Z, u = s(a), v = s(b), w = s(c), f = (i, j, k) => g(h(X + i, Y + j, Z + k), a - i, b - j, c - k);
      return l(l(l(f(0, 0, 0), f(1, 0, 0), u), l(f(0, 1, 0), f(1, 1, 0), u), v), l(l(f(0, 0, 1), f(1, 0, 1), u), l(f(0, 1, 1), f(1, 1, 1), u), v), w);
    };
  }

  // Canal rojo: densidad. Canal verde: cuánta luz del sol llega a ese punto.
  function hornearVolumen() {
    const [NX, NY, NZ] = REJILLA, ruido = crearRuido(), dens = new Float32Array(NX * NY * NZ), luz = new Float32Array(NX * NY * NZ), datos = new Uint8Array(NX * NY * NZ * 2), en = (x, y, z) => x + NX * (y + NY * z);
    for (let k = 0; k < NZ; k++) for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) {
      const x = ((i + 0.5) / NX * 2 - 1) * CAJA[0], y = ((j + 0.5) / NY * 2 - 1) * CAJA[1], z = ((k + 0.5) / NZ * 2 - 1) * CAJA[2];
      let d = -1;
      for (const [cx, cy, cz, r] of BOLAS) d = Math.max(d, 1 - Math.hypot(x - cx, y - cy, z - cz) / r);
      if (d < -0.35) continue;
      const n = Math.abs(ruido(x * 1.5, y * 1.5, z * 1.5)) * 0.62 + Math.abs(ruido(x * 3.2 + 9, y * 3.2, z * 3.2)) * 0.34 + Math.abs(ruido(x * 6.7, y * 6.7 + 5, z * 6.7)) * 0.2;     // ruido «algodonoso»
      const suelo = Math.min(1, Math.max(0, (y - BASE - 0.12 * ruido(x * 2, 0, z * 2)) / 0.22));
      dens[en(i, j, k)] = Math.min(1, Math.max(0, (d + 0.3 - n) * 3.2)) * suelo;
    }
    const paso = 2 * CAJA[1] / NY, dx = SOL[0] / SOL[1] * paso / (2 * CAJA[0] / NX), dz = SOL[2] / SOL[1] * paso / (2 * CAJA[2] / NZ);
    for (let j = NY - 1; j >= 0; j--) for (let k = 0; k < NZ; k++) for (let i = 0; i < NX; i++) {
      let l = 1;
      const x = i + dx, z = k + dz, a = Math.floor(x), c = Math.floor(z);
      if (j < NY - 1 && a >= 0 && c >= 0 && a < NX - 1 && c < NZ - 1) {
        const u = x - a, w = z - c, v = (p, q) => luz[en(p, j + 1, q)] * Math.exp(-dens[en(p, j + 1, q)] * paso * SOMBRA);
        l = (v(a, c) * (1 - u) + v(a + 1, c) * u) * (1 - w) + (v(a, c + 1) * (1 - u) + v(a + 1, c + 1) * u) * w;
      }
      luz[en(i, j, k)] = l; datos[en(i, j, k) * 2] = dens[en(i, j, k)] * 255; datos[en(i, j, k) * 2 + 1] = l * 255;
    }
    const t = new THREE.Data3DTexture(datos, NX, NY, NZ);
    t.format = THREE.RGFormat; t.minFilter = t.magFilter = THREE.LinearFilter; t.unpackAlignment = 1; t.needsUpdate = true;
    return t;
  }

  function crearNube() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uVol: { value: hornearVolumen() }, uT: { value: 0 }, uCaja: { value: new THREE.Vector3(...CAJA) }, uSol: { value: new THREE.Vector3(...SOL).normalize() } },
      vertexShader: `varying vec3 vP; varying vec3 vCam; void main() { vP = position; vCam = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `precision highp sampler3D; uniform sampler3D uVol; uniform vec3 uCaja; uniform vec3 uSol; uniform float uT; varying vec3 vP; varying vec3 vCam;
        void main() {
          vec3 d = normalize(vP - vCam), a = (-uCaja - vCam) / d, b = (uCaja - vCam) / d, mn = min(a, b), mx = max(a, b);
          float t0 = max(max(mn.x, mn.y), max(mn.z, 0.0)), t1 = min(mx.x, min(mx.y, mx.z)), paso = 0.085;
          float s = t0 + paso * fract(52.9829 * fract(dot(gl_FragCoord.xy, vec2(0.06711, 0.00584)))), T = 1.0, mira = dot(d, uSol); vec3 c = vec3(0.0);
          float plata = 0.55 + 1.5 * pow(max(mira, 0.0), 6.0);
          for (int i = 0; i < 72; i++) {
            if (s > t1 || T < 0.02) break;
            vec3 p = vCam + d * s, q = p + 0.035 * sin(p.yzx * 3.3 + uT * vec3(0.5, 0.35, 0.42)); vec2 m = texture(uVol, q / uCaja * 0.5 + 0.5).rg;
            if (m.r > 0.01) {
              float alto = smoothstep(-1.1, 1.3, p.y), polvo = 1.0 - exp(-m.r * 5.0);
              vec3 luz = vec3(1.5, 1.26, 0.98) * m.g * (0.55 + 0.45 * polvo) * (0.9 + 0.35 * plata * (1.0 - m.r)) + mix(vec3(0.07, 0.075, 0.14), vec3(0.13, 0.2, 0.34), alto) * (0.55 + 0.45 * m.g) + vec3(0.32, 0.13, 0.08) * (1.0 - alto) * 0.22;
              float k = 1.0 - exp(-m.r * paso * 9.0); c += T * k * luz; T *= 1.0 - k;
            }
            s += m.r > 0.01 ? paso : paso * 1.4;
          }
          gl_FragColor = vec4(c, 1.0 - T);
        }`,
      transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    return { malla: new THREE.Mesh(new THREE.BoxGeometry(CAJA[0] * 2, CAJA[1] * 2, CAJA[2] * 2), material), material };
  }

  function crearJirones() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `varying vec2 vXY; void main() { vXY = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL} uniform float uT; varying vec2 vXY;
        void main() { vec2 q = vXY * vec2(0.55, 1.7); float n = fbm(vec3(q.x - uT * 0.05, q.y, uT * 0.03)); float l = smoothstep(0.05, 0.7, n + 0.25) * smoothstep(4.4, 1.6, abs(vXY.x)) * exp(-vXY.y * vXY.y * 5.0); gl_FragColor = vec4(vec3(0.34, 0.36, 0.44) * l * 0.5, 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const malla = new THREE.Mesh(new THREE.PlaneGeometry(9, 2.2), material);
    malla.position.set(0, -1.25, -0.4);
    return { malla, material };
  }

  function crearPajaros() {
    const N = 7, g = new THREE.BufferGeometry(), p = new THREE.BufferAttribute(new Float32Array(N * 12 * 3), 3), base = Array.from({ length: N }, (_, i) => [Math.ceil(i / 2) * 0.34 + azar() * 0.08, (i % 2 ? 1 : -1) * Math.ceil(i / 2) * 0.17 + azar() * 0.05, azar() * 6.28]);
    g.setAttribute("position", p);
    const malla = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: 0x11141d, side: THREE.DoubleSide })), v = [];
    malla.frustumCulled = false; malla.renderOrder = 4;
    function mover(t) {
      v.length = 0;
      base.forEach(([x, y, f]) => {
        const cx = -4.3 + ((t * 0.42) % 9.4) - x, cy = 0.15 + y + Math.sin(t * 0.5 + f) * 0.05, a = Math.sin(t * 7 + f) * 0.09, w = 0.15;
        for (const s of [1, -1]) v.push(cx + 0.04, cy, 1.9, cx - 0.03, cy, 1.9, cx, cy + a * 0.7 + 0.03, 1.9 + s * w * 0.6, cx + 0.03, cy + a * 0.7 + 0.03, 1.9 + s * w * 0.6, cx - 0.03, cy + a * 0.7 + 0.02, 1.9 + s * w * 0.6, cx - 0.04 - s * 0.05, cy + a * 1.5, 1.9 + s * w * 1.4);
      });
      p.array.set(v); p.needsUpdate = true;
    }
    return { malla, mover };
  }

  const nube = crearNube(), jirones = crearJirones(), pajaros = crearPajaros(), cielo = new THREE.Group(), grupo = new THREE.Group();
  nube.malla.renderOrder = 2;
  cielo.add(jirones.malla, nube.malla);
  const halo = M.halo({ color: 0x3f6fae, radio: 4.5, intensidad: 0.4 });
  grupo.add(halo, cielo, pajaros.malla);
  grupo.scale.setScalar(1.05);
  escena.add(grupo);

  return {
    actualizar(t) {
      for (const m of [nube.material, jirones.material, halo.material]) m.uniforms.uT.value = t;
      nube.malla.rotation.y = Math.sin(t * 0.12) * 0.5;
      cielo.position.y = -0.1 + Math.sin(t * 0.4) * 0.07;
      pajaros.mover(t);
    },
  };
}
