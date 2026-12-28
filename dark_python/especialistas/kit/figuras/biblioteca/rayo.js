// BASE: tormenta con rayo: nube oscura volumétrica que se enciende por dentro, descarga ramificada que parpadea y cambia
// de camino con cada golpe, y el impacto en el suelo con su charco de plasma y chispas.
// Capas (cada una es una función):
//   crearRuido     -> ruido suave en CPU, para el horneado.
//   hornearVolumen -> textura 3D de la nube: densidad (BOLAS + ruido) y luz tenue desde SOL.
//   crearNube      -> caja cuyo shader recorre el volumen y suma el fogonazo interior.
//   camino         -> línea quebrada entre dos puntos por desplazamiento del punto medio.
//   crearRayo      -> un golpe: tronco y ramas, con alma blanca y vaina azul.
//   crearImpacto   -> plasma en el suelo y chispas.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 29;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const CAJA = [2.9, 1.45, 1.5], REJILLA = [68, 38, 37], BASE = -0.72, SOMBRA = 8, SOL = [-0.35, 0.85, 0.4], ALTURA = 2.05, SUELO = -2.95, GOLPES = 5, PERIODO = 2.6;
  const BOLAS = [[0, -0.05, 0, 1.05], [-1.2, -0.2, 0.1, 0.95], [1.2, -0.2, 0, 1.0], [0.5, 0.35, 0.1, 0.75], [-0.5, 0.3, -0.1, 0.8], [2.05, -0.35, 0.1, 0.7], [-2.05, -0.35, 0, 0.68], [0.1, -0.25, 0.7, 0.8], [-0.2, -0.25, -0.7, 0.8]];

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
      uniforms: { uVol: { value: hornearVolumen() }, uT: { value: 0 }, uFogonazo: { value: 0 }, uFoco: { value: new THREE.Vector3() }, uCaja: { value: new THREE.Vector3(...CAJA) } },
      vertexShader: `varying vec3 vP; varying vec3 vCam; void main() { vP = position; vCam = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `precision highp sampler3D; uniform sampler3D uVol; uniform vec3 uCaja; uniform vec3 uFoco; uniform float uT; uniform float uFogonazo; varying vec3 vP; varying vec3 vCam;
        void main() {
          vec3 d = normalize(vP - vCam), a = (-uCaja - vCam) / d, b = (uCaja - vCam) / d, mn = min(a, b), mx = max(a, b);
          float t0 = max(max(mn.x, mn.y), max(mn.z, 0.0)), t1 = min(mx.x, min(mx.y, mx.z)), paso = 0.085;
          float s = t0 + paso * fract(52.9829 * fract(dot(gl_FragCoord.xy, vec2(0.06711, 0.00584)))), T = 1.0; vec3 c = vec3(0.0);
          for (int i = 0; i < 56; i++) {
            if (s > t1 || T < 0.02) break;
            vec3 p = vCam + d * s, q = p + 0.05 * sin(p.yzx * 3.1 + uT * vec3(0.6, 0.4, 0.5)); vec2 m = texture(uVol, q / uCaja * 0.5 + 0.5).rg;
            if (m.r > 0.01) {
              vec3 f = p - uFoco; float dentro = uFogonazo / (0.12 + dot(f, f) * 1.5);
              vec3 luz = vec3(0.3, 0.35, 0.5) * m.g + vec3(0.02, 0.026, 0.055) + vec3(0.42, 0.55, 1.2) * dentro * (1.15 - 0.6 * m.r);
              float k = 1.0 - exp(-m.r * paso * 9.0); c += T * k * luz; T *= 1.0 - k;
            }
            s += m.r > 0.01 ? paso : paso * 1.4;
          }
          gl_FragColor = vec4(c, 1.0 - T);
        }`,
      transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    });
    const malla = new THREE.Mesh(new THREE.BoxGeometry(CAJA[0] * 2, CAJA[1] * 2, CAJA[2] * 2), material);
    malla.position.y = ALTURA; malla.renderOrder = 3;
    return { malla, material };
  }

  function camino(a, b, desvio, vueltas) {
    let pts = [a, b];
    for (let v = 0; v < vueltas; v++) {
      pts = pts.flatMap((p, i) => { if (!i) return [p]; const m = pts[i - 1].clone().lerp(p, 0.42 + 0.16 * azar()); m.x += (azar() - 0.5) * desvio; m.y += (azar() - 0.5) * desvio * 0.35; m.z += (azar() - 0.5) * desvio * 0.7; return [m, p]; });
      desvio *= 0.54;
    }
    return pts;
  }

  function crearRayo(alma, vaina) {
    const grupo = new THREE.Group(), xa = (azar() - 0.5) * 1.1, xb = (azar() - 0.5) * 0.7;
    const tramo = (pts, r) => {
      // Tubo que se afina, con esquinas vivas: un punto por quiebro.
      const K = 7, geo = (radio, final) => { const pos = [], nor = [], uv = [], ind = []; pts.forEach((p, i) => { const u = i / (pts.length - 1), d = pts[Math.min(i + 1, pts.length - 1)].clone().sub(pts[Math.max(i - 1, 0)]).normalize(), n = new THREE.Vector3(0, 0, 1).cross(d).normalize(), b = d.clone().cross(n), q = radio * (1 - (1 - final) * u); for (let k = 0; k <= K; k++) { const a = k / K * Math.PI * 2, v = n.clone().multiplyScalar(Math.cos(a)).addScaledVector(b, Math.sin(a)); pos.push(p.x + v.x * q, p.y + v.y * q, p.z + v.z * q); nor.push(v.x, v.y, v.z); uv.push(u, k / K); if (i && k) { const j = i * (K + 1) + k; ind.push(j, j - 1, j - K - 2, j, j - K - 2, j - K - 1); } } }); const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(ind); return g; };
      grupo.add(new THREE.Mesh(geo(r, 0.35), alma), new THREE.Mesh(geo(r * 6 + 0.03, 0.5), vaina));
    };
    const tronco = camino(new THREE.Vector3(xa, ALTURA - 0.35, 0), new THREE.Vector3(xb, SUELO, 0), 1.35, 6);
    tramo(tronco, 0.036);
    const ramifica = (origen, dir, largo, r, nivel) => {
      const fin = origen.clone().addScaledVector(dir, largo), pts = camino(origen, fin, largo * 0.38, nivel ? 3 : 4);
      tramo(pts, r);
      if (nivel < 2) for (let i = 0; i < 2 + (nivel ? 0 : 1); i++) { const p = pts[Math.floor(pts.length * (0.25 + 0.6 * azar()))]; ramifica(p, dir.clone().add(new THREE.Vector3((azar() - 0.5) * 1.6, -0.3 * azar(), (azar() - 0.5) * 1.0)).normalize(), largo * (0.35 + 0.25 * azar()), r * 0.55, nivel + 1); }
    };
    for (let i = 0; i < 7; i++) { const p = tronco[Math.floor(tronco.length * (0.1 + 0.68 * (i + azar() * 0.7) / 7))], s = i % 2 ? 1 : -1; ramifica(p, new THREE.Vector3(s * (0.55 + 0.6 * azar()), -0.75, (azar() - 0.5) * 0.7).normalize(), 0.9 + 1.0 * azar(), 0.018, 0); }
    return { grupo, xa, xb };
  }

  function crearImpacto() {
    const grupo = new THREE.Group(), material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uK: { value: 0 } },
      vertexShader: `varying vec2 vXY; void main() { vXY = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `${M.ruidoGLSL} uniform float uT; uniform float uK; varying vec2 vXY;
        void main() { float r = length(vXY), a = atan(vXY.y, vXY.x); vec2 e = vXY / max(r, 0.01);
          float red = pow(1.0 - abs(snoise(vec3(e * 2.2, r * 1.6 - uT * 0.5))), 13.0) * smoothstep(2.6, 0.2, r);
          gl_FragColor = vec4((vec3(0.3, 0.45, 1.1) * exp(-r * r * 0.9) + vec3(0.55, 0.75, 1.5) * red * 0.9 + vec3(1.3, 1.4, 1.6) * exp(-r * r * 14.0)) * uK * smoothstep(2.9, 1.9, r), 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    grupo.add(new THREE.Mesh(new THREE.PlaneGeometry(6, 6).rotateX(-Math.PI / 2), material));
    const N = 90, base = Array.from({ length: N }, () => [azar() * 6.28, 0.4 + azar() * 1.5, 1.2 + azar() * 2.4, azar()]), puntos = M.particulas({ posiciones: new Float32Array(N * 3), colores: new Float32Array(N * 3), tamano: 0.07 }), p = puntos.geometry.attributes.position, c = puntos.geometry.attributes.aColor;
    grupo.add(puntos); grupo.position.y = SUELO;
    function mover(t, s, k) {
      material.uniforms.uT.value = t; material.uniforms.uK.value = 0.25 + 0.9 * k;
      base.forEach(([a, v, w, b], i) => { const e = Math.max(0, 1 - s / (0.7 + b)) * (0.5 + b); p.setXYZ(i, Math.cos(a) * v * s, Math.abs(w * s - 3.2 * s * s) * (s < w / 3.2 ? 1 : 0.35), Math.sin(a) * v * s); c.setXYZ(i, e * 0.8, e, e * 1.6); });
      p.needsUpdate = true; c.needsUpdate = true;
    }
    return { grupo, mover };
  }

  const alma = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const vaina = new THREE.ShaderMaterial({
    uniforms: { uK: { value: 1 } },
    vertexShader: `varying vec3 vN; varying vec3 vV; void main() { vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform float uK; varying vec3 vN; varying vec3 vV; void main() { float n = abs(dot(normalize(vN), normalize(vV))); gl_FragColor = vec4(vec3(0.22, 0.38, 1.25) * pow(n, 3.0) * uK * 0.55, 1.0); }`,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  });
  const nube = crearNube(), impacto = crearImpacto(), golpes = Array.from({ length: GOLPES }, () => crearRayo(alma, vaina)), tormenta = new THREE.Group(), grupo = new THREE.Group();
  tormenta.add(nube.malla, impacto.grupo, ...golpes.map((g) => g.grupo));
  const halo = M.halo({ color: 0x3350c0, radio: 4.8, intensidad: 0.4 });
  tormenta.scale.setScalar(0.88); tormenta.position.y = 0.12;
  grupo.add(halo, tormenta);
  escena.add(grupo);

  return {
    actualizar(t) {
      // Cada golpe: fogonazo, dos rebotes y una brasa que tiembla hasta el siguiente.
      const n = Math.floor(t / PERIODO), s = t - n * PERIODO, golpe = golpes[n % GOLPES];
      const pulso = (a, k) => (s > a ? k * Math.exp(-(s - a) * 9) : 0), k = pulso(0, 1) + pulso(0.13, 0.75) + pulso(0.34, 0.9) + 0.3 + 0.06 * Math.sin(t * 47) * Math.sin(t * 29);
      golpes.forEach((g, i) => { g.grupo.visible = i === n % GOLPES; });
      alma.color.setRGB(1.1 + 1.7 * k, 1.25 + 1.9 * k, 1.8 + 2.4 * k);
      vaina.uniforms.uK.value = 0.35 + 1.1 * k;
      nube.material.uniforms.uFogonazo.value = 0.05 + 0.34 * k;
      nube.material.uniforms.uFoco.value.set(golpe.xa, -0.35, 0.1);
      nube.material.uniforms.uT.value = t;
      impacto.grupo.position.x = golpe.xb;
      impacto.mover(t, s, k);
      halo.material.uniforms.uT.value = t; halo.material.uniforms.uInt.value = 0.25 + 0.3 * Math.min(k, 1);
      tormenta.rotation.y = Math.sin(t * 0.2) * 0.35;
    },
  };
}
