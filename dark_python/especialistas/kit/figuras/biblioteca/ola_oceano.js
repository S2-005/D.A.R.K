// BASE: gran ola rompiendo sobre un disco de mar: la pared sube, el labio se enrosca y forma un tubo, el agua se vuelve
// turquesa donde es fina, corren vetas de espuma por la cara y salta rocío de la cresta.
// Capas (cada una es una función):
//   crearAgua    -> lámina continua (lomo, cresta, labio, tubo y valle) calculada en la tarjeta gráfica.
//   crearFondo   -> costado y base del disco de mar.
//   crearRocio   -> gotas que saltan del labio y del golpe.
//   crearBruma   -> velo blanco donde cae el labio.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 131;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);
  const R = 3.05, uT = { value: 0 };
  // Forma compartida: PLANO es el mar en calma y TUBO la ola rota; k mezcla las dos y cambia a lo largo de la cresta.
  const FORMA = `
    const vec2 LOMA[10] = vec2[10](vec2(-1.0, 0.0), vec2(-0.66, 0.12), vec2(-0.4, 0.5), vec2(-0.2, 0.95), vec2(-0.05, 1.12), vec2(0.06, 1.02), vec2(0.17, 0.72), vec2(0.3, 0.32), vec2(0.55, 0.04), vec2(1.0, 0.0));
    const vec2 TUBO[10] = vec2[10](vec2(-1.0, 0.0), vec2(-0.7, 0.22), vec2(-0.42, 0.95), vec2(-0.12, 1.92), vec2(0.27, 2.2), vec2(0.58, 1.62), vec2(0.3, 1.86), vec2(-0.06, 1.12), vec2(0.12, 0.12), vec2(1.0, 0.0));
    float rompe(float z, float t) { return smoothstep(-1.15, 0.75, z * 0.55 + 0.35 + 0.16 * sin(t * 0.5) + 0.07 * sin(z * 4.0 - t * 1.1)); }
    float talla(float z) { float q = clamp(abs(z) / ${R.toFixed(2)}, 0.0, 1.0); return pow(1.0 - q * q, 0.8); }
    vec2 nudo(int i, float k) { return mix(LOMA[i], TUBO[i], k); }
    vec2 perfil(float u, float k) { float f = clamp(u, 0.0, 0.9999) * 9.0; int i = int(f); f -= float(i); vec2 b = nudo(i, k), c = nudo(i + 1, k), a = i > 0 ? nudo(i - 1, k) : 2.0 * b - c, d = i < 8 ? nudo(i + 2, k) : 2.0 * c - b; return 0.5 * (2.0 * b + (c - a) * f + (2.0 * a - 5.0 * b + 4.0 * c - d) * f * f + (3.0 * b - a - 3.0 * c + d) * f * f * f); }
    vec3 agua(float u, float z, float t) { float e = sqrt(max(${(R * R).toFixed(3)} - z * z, 0.0001)), a = talla(z), k = rompe(z, t) * smoothstep(0.0, 0.45, a); vec2 p = perfil(u, k); float mar = 0.05 * sin(p.x * 7.0 + z * 2.3 - t * 1.7) + 0.035 * sin(z * 5.1 + p.x * 3.0 + t * 1.3); return vec3(p.x * e, p.y * a * 1.18 + mar * (1.0 - 0.6 * a) * smoothstep(0.0, 0.3, 1.0 - p.x * p.x) * smoothstep(0.0, 0.25, a), z + 0.12 * a * k * sin(u * 9.0)); }`;

  function crearAgua() {
    const g = new THREE.PlaneGeometry(1, 1, 300, 170), m = new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: { uT }, side: THREE.DoubleSide, vertexShader: `${FORMA} uniform float uT; varying vec2 vU; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying float vK; void main() { float u = position.x + 0.5, z = position.y * 2.0 * ${(R * 0.999).toFixed(4)}; vec3 p = agua(u, z, uT), a = agua(u + 0.003, z, uT) - agua(u - 0.003, z, uT), b = agua(u, z + 0.01, uT) - agua(u, z - 0.01, uT); vU = vec2(u, z); vP = p; vK = rompe(z, uT) * smoothstep(0.0, 0.45, talla(z)); vN = normalMatrix * normalize(cross(b, a)); vec4 mv = modelViewMatrix * vec4(p, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec2 vU; varying vec3 vP; varying vec3 vN; varying vec3 vV; varying float vK; void main() { vec3 v = normalize(vV), n = normalize(vN); if (dot(n, v) < 0.0) n = -n; float u = vU.x, z = vU.y, corre = u * 9.0 + uT * 0.55; n = normalize(n + 0.13 * vec3(snoise(vec3(z * 3.0, corre, uT * 0.2)), snoise(vec3(z * 3.0 + 7.0, corre, uT * 0.2)), 0.0) + 0.05 * vec3(snoise(vec3(z * 11.0, corre * 3.0, uT * 0.4)), snoise(vec3(z * 11.0, corre * 3.0 + 9.0, uT * 0.4)), 0.0));
        float alto = clamp(vP.y / 2.4, 0.0, 1.0), cara = smoothstep(0.3, 0.5, u) * smoothstep(0.96, 0.78, u), fino = alto * alto * (0.35 + 0.65 * cara); vec3 c = mix(vec3(0.004, 0.045, 0.13), vec3(0.01, 0.17, 0.3), smoothstep(-0.1, 0.9, vP.y)); c = mix(c, vec3(0.03, 0.55, 0.55), clamp(fino * 1.35, 0.0, 1.0)); c += vec3(0.05, 0.4, 0.3) * fino * 0.55;
        float d = max(dot(n, normalize(vec3(-0.45, 0.75, 0.5))), 0.0), f = 0.03 + 0.75 * pow(1.0 - max(dot(n, v), 0.0), 4.0); c = c * (0.55 + 0.7 * d) + estudio(reflect(-v, n), 0.06) * f * 0.8;
        // Espuma: labio, vetas que suben por la cara, golpe en el valle y encaje sobre el mar.
        float s1 = snoise(vec3(z * 2.2, corre * 0.9, 1.0)), s2 = snoise(vec3(z * 6.5, corre * 2.2, 4.0)), s3 = snoise(vec3(z * 17.0, corre * 6.0, 8.0)), g = 0.5 * s1 + 0.32 * s2 + 0.22 * s3; float labio = exp(-pow((u - 0.545) / 0.045, 2.0)) * vK * 1.15 + exp(-pow((u - 0.46) / 0.05, 2.0)) * (0.25 + 0.55 * vK) * alto; float vetas = pow(1.0 - abs(snoise(vec3(z * 4.2 + 0.7 * s1, corre * 0.45, 2.0))), 7.0) * smoothstep(0.55, 0.7, u) * smoothstep(0.93, 0.8, u) * 0.85; float golpe = exp(-pow((vP.x - 1.72 * sqrt(max(0.0, 1.0 - z * z / 9.3))) / 0.5, 2.0)) * smoothstep(0.86, 0.93, u) * vK * 1.35;
        float encaje = pow(1.0 - abs(snoise(vec3(vP.xz * 1.7 + 0.35 * s2, uT * 0.12))), 9.0) * 0.6 * smoothstep(0.75, 0.0, vP.y); float e = smoothstep(0.38, 0.95, labio + golpe + vetas + encaje + 0.75 * g * step(0.02, labio + golpe + vetas + encaje)); vec3 blanco = vec3(0.82, 0.92, 0.96) * (0.36 + 0.6 * d + 0.2 * s3 + 0.14 * s2); gl_FragColor = vec4(mix(c, blanco, clamp(e, 0.0, 0.96)), 1.0); }` })); m.frustumCulled = false; return m;
  }

  function crearFondo() { const g = new THREE.Group(), pts = [[0, -1.35], [0.7, -1.32], [1.7, -1.1], [2.55, -0.68], [2.98, -0.2], [R, 0.004]].map(([x, y]) => new THREE.Vector3(x, y, 0)), c = new THREE.CatmullRomCurve3(pts).getPoints(50).map((p) => new THREE.Vector2(Math.max(0.0001, p.x), p.y)); g.add(new THREE.Mesh(new THREE.LatheGeometry(c, 140), new THREE.ShaderMaterial({ uniforms: { uT }, side: THREE.DoubleSide, vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL} uniform float uT; varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vec3 v = normalize(vV), n = normalize(vN); if (dot(n, v) < 0.0) n = -n; float y = smoothstep(-1.35, 0.05, vP.y), a = atan(vP.z, vP.x); float cau = pow(1.0 - abs(snoise(vec3(a * 5.0, vP.y * 3.0 + uT * 0.12, uT * 0.18))), 6.0); vec3 c = mix(vec3(0.002, 0.012, 0.05), vec3(0.01, 0.24, 0.36), y * y) + vec3(0.03, 0.3, 0.32) * cau * y * 0.5; c += estudio(reflect(-v, n), 0.05) * (0.05 + 0.55 * pow(1.0 - max(dot(n, v), 0.0), 3.0)); c += vec3(0.4, 0.75, 0.8) * smoothstep(0.93, 1.0, y) * 0.35; gl_FragColor = vec4(c, 1.0); }` }))); return g; }

  function crearRocio() {
    const N = 900, g = new THREE.BufferGeometry(), a = new Float32Array(N * 4); for (let i = 0; i < N; i++) a.set([azar(), azar(), azar(), azar()], i * 4); g.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array(N * 3), 3)); g.setAttribute("aAzar", new THREE.Float32BufferAttribute(a, 4));
    const m = new THREE.Points(g, new THREE.ShaderMaterial({ uniforms: { uT }, vertexShader: `${FORMA} uniform float uT; attribute vec4 aAzar; varying float vA; void main() { float z = (aAzar.x * 2.0 - 1.0) * 2.5, s = fract(uT * (0.4 + 0.35 * aAzar.y) + aAzar.z), nace = uT - s * 1.6, k = rompe(z, nace) * smoothstep(0.0, 0.45, talla(z)); bool labio = aAzar.w < 0.62; vec3 p, w; if (labio) { p = agua(0.4 + 0.15 * aAzar.y, z, nace); w = vec3(0.5 + 1.1 * aAzar.y, 0.9 + 1.5 * fract(aAzar.w * 17.0), (aAzar.z - 0.5) * 0.9); } else { p = vec3(1.72 * sqrt(max(0.0, 1.0 - z * z / 9.3)), 0.1, z); w = vec3((aAzar.y - 0.35) * 1.8, 1.3 + 1.8 * fract(aAzar.w * 23.0), (aAzar.z - 0.5) * 1.6); } float t = s * 1.25; p += w * t - vec3(0.0, 1.9 * t * t, 0.0); vA = smoothstep(0.25, 0.7, k) * smoothstep(0.0, 0.06, s) * smoothstep(1.0, 0.6, s) * step(0.0, p.y); vec4 mv = modelViewMatrix * vec4(p, 1.0); gl_Position = projectionMatrix * mv; gl_PointSize = (18.0 + 44.0 * pow(fract(aAzar.w * 7.0), 4.0)) / -mv.z; }`, fragmentShader: `varying float vA; void main() { float r = length(gl_PointCoord - 0.5) * 2.0; gl_FragColor = vec4(vec3(0.85, 0.95, 1.0), smoothstep(1.0, 0.3, r) * vA * 0.85); }`, transparent: true, depthWrite: false })); m.frustumCulled = false; m.renderOrder = 4; return m;
  }

  function crearBruma() { const N = 26, m = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({ uniforms: { uT }, vertexShader: `${FORMA} uniform float uT; varying vec2 vUv; varying float vI; varying float vA; void main() { vUv = uv; vI = fract(float(gl_InstanceID) * 0.618); float q = float(gl_InstanceID) / ${N}.0, z = (q * 2.0 - 1.0) * 2.3, s = fract(uT * 0.22 + vI); float k = rompe(z, uT) * smoothstep(0.0, 0.45, talla(z)); vA = smoothstep(0.35, 0.85, k) * sin(3.1416 * s); vec4 mv = modelViewMatrix * vec4(1.72 * sqrt(1.0 - z * z / 9.3) + 0.35 * s, 0.18 + 0.4 * s, z, 1.0); mv.xy += position.xy * (0.75 + 0.7 * s); gl_Position = projectionMatrix * mv; }`, fragmentShader: `${M.ruidoGLSL} uniform float uT; varying vec2 vUv; varying float vI; varying float vA; void main() { vec2 p = (vUv - 0.5) * 2.0; float n = fbm(vec3(p * 1.8 + vI * 30.0, uT * 0.25)); gl_FragColor = vec4(vec3(0.72, 0.86, 0.92), smoothstep(0.1, 0.9, 1.0 - length(p) + 0.6 * n) * vA * 0.34); }`, transparent: true, depthWrite: false }), N); m.frustumCulled = false; m.renderOrder = 3; return m; }

  const mar = new THREE.Group(), grupo = new THREE.Group();
  mar.add(crearAgua(), crearFondo(), crearRocio(), crearBruma()); mar.position.y = -0.75;
  const halo = M.halo({ color: 0x1a7f9c, radio: 4.7, intensidad: 0.42 });
  grupo.add(halo, mar);
  escena.add(grupo);

  return {
    actualizar(t) {
      uT.value = t; halo.material.uniforms.uT.value = t;
      mar.rotation.set(0.05 * Math.sin(t * 0.5), -0.72 + 0.22 * Math.sin(t * 0.24), 0.03 * Math.sin(t * 0.4)); mar.position.y = -0.75 + 0.06 * Math.sin(t * 0.7);
    },
  };
}
