// BASE: corona real de oro: aro con rubíes y zafiros engastados, perlas, cruces y flores de lis, cuatro diademas que
// suben hasta el orbe, bonete de terciopelo carmesí y destellos que saltan de piedra en piedra.
// Capas (cada una es una función):
//   torneado        -> sólido de revolución a partir de un perfil suave.
//   materialGema    -> piedra tallada: facetas planas con luz que entra y rebota.
//   crearAro        -> aro de oro con molduras, hileras de perlas y piedras engastadas.
//   crearFlorones   -> cruces y flores de lis alternadas sobre el aro.
//   crearDiademas   -> arcos con perlas, orbe y cruz.
//   crearBonete     -> terciopelo abullonado.
//   crearDestellos  -> estrellas de luz en las piedras.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const ORO = M.metal({ color: 0xd9a032, rugosidad: 0.13 }), PERLA = M.solido({ color: 0xc9c2b8, rugosidad: 0.14 }), R = 1.72, BASE = -1.45, o = new THREE.Object3D(), brillos = [];
  const alrededor = (a, r, y) => [Math.sin(a) * r, y, Math.cos(a) * r];

  function torneado(puntos, material) {
    const c = new THREE.SplineCurve(puntos.map(([x, y]) => new THREE.Vector2(x, y)));
    return new THREE.Mesh(new THREE.LatheGeometry(c.getPoints(puntos.length * 10).map((p) => new THREE.Vector2(Math.max(p.x, 0.0001), p.y)), 160), material);
  }

  function materialGema(r, g, b) {
    return new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Vector3(r, g, b) } },
      vertexShader: `varying vec3 vP; varying vec3 vL; void main() { vec4 p = vec4(position, 1.0); vL = position;
        #ifdef USE_INSTANCING
          p = instanceMatrix * p;
        #endif
        vec4 mv = modelViewMatrix * p; vP = mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} uniform vec3 uColor; varying vec3 vP; varying vec3 vL;
        void main() {
          vec3 n = normalize(cross(dFdx(vP), dFdy(vP))), v = normalize(-vP), re = reflect(-v, n), den = refract(-v, n, 0.58); if (dot(n, v) < 0.0) n = -n;
          vec3 celda = floor((den + vL * 0.6) * 4.5), h = fract(sin(vec3(dot(celda, vec3(12.9, 78.2, 37.7)), dot(celda, vec3(39.3, 11.1, 83.1)), dot(celda, vec3(73.1, 52.2, 9.1)))) * 43758.5);   // facetas del fondo vistas a través
          float fuego = 0.18 + 1.1 * pow(h.x, 2.5) * (0.4 + 0.6 * max(dot(n, normalize(vec3(-0.3, 0.6, 0.7))), 0.0)); float f = 0.06 + 0.7 * pow(1.0 - max(dot(n, v), 0.0), 4.0);
          gl_FragColor = vec4(uColor * fuego + (uColor * 0.5 + 0.12) * smoothstep(0.93, 0.98, h.y) * 1.5 + estudio(re, 0.03) * (f + 0.1), 1.0);
        }`,
    });
  }
  const RUBI = materialGema(1.25, 0.02, 0.07), ZAFIRO = materialGema(0.03, 0.16, 1.3), DIAMANTE = materialGema(0.85, 0.95, 1.1), ESMERALDA = materialGema(0.02, 0.85, 0.28);

  // Talla: mesa, corona y pabellón, con `lados` facetas; mira hacia +z.
  function talla(lados, ancho, alto) {
    const g = new THREE.LatheGeometry([[0.0001, 0.5], [0.58, 0.5], [0.88, 0.28], [1, 0.08], [0.92, -0.05], [0.3, -0.4]].map(([x, y]) => new THREE.Vector2(x, y)), lados); return g.rotateX(Math.PI / 2).scale(ancho, alto, Math.min(ancho, alto) * 0.75);
  }

  function engastar(grupo, a, r, y, ancho, alto, gema, lados = 10) {
    const g = new THREE.Group(), aro = new THREE.Mesh(new THREE.TorusGeometry(1, 0.13, 14, 60).scale(ancho * 1.08, alto * 1.08, Math.min(ancho, alto)), ORO); g.add(new THREE.Mesh(talla(lados, ancho, alto), gema), aro);
    for (let i = 0; i < 4; i++) { const u = new THREE.Mesh(new THREE.SphereGeometry(0.03, 14, 10).scale(1, 1, 1.5), ORO), b = Math.PI / 4 + i * Math.PI / 2; u.position.set(Math.cos(b) * ancho * 1.02, Math.sin(b) * alto * 1.02, 0.07); g.add(u); }
    g.position.set(...alrededor(a, r, y)); g.rotation.y = a; grupo.add(g); brillos.push([a, r + 0.15, y]);
  }

  function hileraPerlas(n, r, y, radio) { const m = new THREE.InstancedMesh(new THREE.SphereGeometry(radio, 20, 16), PERLA, n); for (let i = 0; i < n; i++) { o.position.set(...alrededor(i / n * Math.PI * 2, r, y)); o.rotation.set(0, 0, 0); o.scale.setScalar(1); o.updateMatrix(); m.setMatrixAt(i, o.matrix); } return m; }

  function crearAro() {
    const g = new THREE.Group();
    g.add(torneado([[R - 0.1, BASE], [R + 0.02, BASE - 0.03], [R + 0.13, BASE + 0.02], [R + 0.13, BASE + 0.09], [R + 0.03, BASE + 0.13], [R + 0.01, BASE + 0.35], [R + 0.03, BASE + 0.6], [R + 0.14, BASE + 0.65], [R + 0.14, BASE + 0.72], [R + 0.03, BASE + 0.77], [R - 0.08, BASE + 0.74], [R - 0.1, BASE + 0.35], [R - 0.1, BASE]], ORO), hileraPerlas(84, R + 0.12, BASE + 0.155, 0.055), hileraPerlas(84, R + 0.12, BASE + 0.585, 0.055));
    for (let i = 0; i < 16; i++) { const a = i / 16 * Math.PI * 2; if (i % 2) engastar(g, a, R + 0.07, BASE + 0.37, 0.11, 0.11, i % 4 === 1 ? DIAMANTE : ESMERALDA, 8); else engastar(g, a, R + 0.08, BASE + 0.37, 0.2, 0.15, i % 4 ? ZAFIRO : RUBI, 12); }
    return g;
  }

  function crearFlorones() {
    const g = new THREE.Group(), op = { depth: 0.07, bevelEnabled: true, bevelThickness: 0.035, bevelSize: 0.03, bevelSegments: 6, curveSegments: 24 };
    const cruz = new THREE.Shape(); cruz.moveTo(-0.13, 0);
    [[-0.07, 0.3, -0.05, 0.42], [-0.17, 0.4, -0.37, 0.3], [-0.42, 0.5, -0.37, 0.7], [-0.17, 0.6, -0.06, 0.58], [-0.08, 0.7, -0.2, 0.92], [0, 0.98, 0.2, 0.92], [0.08, 0.7, 0.06, 0.58], [0.17, 0.6, 0.37, 0.7], [0.42, 0.5, 0.37, 0.3], [0.17, 0.4, 0.05, 0.42], [0.07, 0.3, 0.13, 0]].forEach((c) => cruz.quadraticCurveTo(...c));
    const lis = new THREE.Shape(); lis.moveTo(-0.12, 0);
    lis.bezierCurveTo(-0.05, 0.12, -0.05, 0.2, -0.1, 0.27); lis.bezierCurveTo(-0.2, 0.17, -0.38, 0.2, -0.36, 0.38); lis.bezierCurveTo(-0.34, 0.5, -0.2, 0.47, -0.21, 0.37); lis.bezierCurveTo(-0.13, 0.4, -0.1, 0.45, -0.12, 0.52); lis.bezierCurveTo(-0.16, 0.66, -0.06, 0.76, 0, 0.9); lis.bezierCurveTo(0.06, 0.76, 0.16, 0.66, 0.12, 0.52); lis.bezierCurveTo(0.1, 0.45, 0.13, 0.4, 0.21, 0.37); lis.bezierCurveTo(0.2, 0.47, 0.34, 0.5, 0.36, 0.38); lis.bezierCurveTo(0.38, 0.2, 0.2, 0.17, 0.1, 0.27); lis.bezierCurveTo(0.05, 0.2, 0.05, 0.12, 0.12, 0);
    for (let i = 0; i < 8; i++) {
      const a = i / 8 * Math.PI * 2, f = new THREE.Group(), y = i % 2 ? 0.5 : 0.5; f.add(new THREE.Mesh(new THREE.ExtrudeGeometry(i % 2 ? lis : cruz, op).translate(0, 0, -0.035), ORO));
      const gema = new THREE.Mesh(talla(10, i % 2 ? 0.07 : 0.1, i % 2 ? 0.13 : 0.1), i % 2 ? ZAFIRO : RUBI); gema.position.set(0, i % 2 ? 0.58 : y, 0.09); f.add(gema);
      if (!(i % 2)) for (const [x, h] of [[-0.29, 0.5], [0.29, 0.5], [0, 0.82]]) { const p = new THREE.Mesh(new THREE.SphereGeometry(0.055, 20, 16), PERLA); p.position.set(x, h, 0.09); f.add(p); }
      f.position.set(...alrededor(a, R + 0.02, BASE + 0.74)); f.rotation.set(0.1, a, 0, "YXZ"); g.add(f); brillos.push([a, R + 0.25, BASE + 1.28]);
    }
    return g;
  }

  function crearDiademas() {
    const g = new THREE.Group(), perfil = [[R + 0.02, BASE + 1.5], [R + 0.08, BASE + 1.95], [R - 0.2, BASE + 2.5], [R - 0.75, BASE + 2.8], [0.45, BASE + 2.72], [0, BASE + 2.6]], N = 15, perlas = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 20, 16), PERLA, N * 4);
    for (let i = 0; i < 4; i++) {
      const a = i / 4 * Math.PI * 2, c = new THREE.CatmullRomCurve3(perfil.map(([r, y]) => new THREE.Vector3(0, y, r))), t = new THREE.TubeGeometry(c, 100, 0.06, 20), p = t.attributes.position; for (let k = 0; k < p.count; k++) p.setX(k, p.getX(k) * 1.9); t.computeVertexNormals();
      const m = new THREE.Mesh(t, ORO); m.rotation.y = a; g.add(m);
      for (let k = 0; k < N; k++) { const u = (k + 0.7) / (N + 0.6), q = c.getPointAt(u), d = c.getTangentAt(u); o.position.set(...alrededor(a, q.z + d.y * 0.075, q.y - d.z * 0.075)); o.scale.setScalar(0.068 + 0.03 * Math.sin(u * Math.PI)); o.updateMatrix(); perlas.setMatrixAt(i * N + k, o.matrix); }
    }
    const y = BASE + 2.88, orbe = new THREE.Mesh(new THREE.SphereGeometry(0.25, 60, 40), ORO); orbe.position.y = y; g.add(perlas, orbe);
    const banda = new THREE.Mesh(new THREE.TorusGeometry(0.252, 0.026, 12, 80).rotateX(Math.PI / 2), PERLA), media = new THREE.Mesh(new THREE.TorusGeometry(0.252, 0.026, 12, 60, Math.PI), PERLA); banda.position.y = media.position.y = y; g.add(banda, media);
    const s = new THREE.Shape(); s.moveTo(-0.05, 0); [[-0.03, 0.12, -0.03, 0.17], [-0.08, 0.16, -0.17, 0.11], [-0.2, 0.2, -0.17, 0.29], [-0.08, 0.24, -0.03, 0.23], [-0.03, 0.3, -0.09, 0.42], [0, 0.46, 0.09, 0.42], [0.03, 0.3, 0.03, 0.23], [0.08, 0.24, 0.17, 0.29], [0.2, 0.2, 0.17, 0.11], [0.08, 0.16, 0.03, 0.17], [0.03, 0.12, 0.05, 0]].forEach((q) => s.quadraticCurveTo(...q));
    const cruz = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: 0.04, bevelEnabled: true, bevelThickness: 0.02, bevelSize: 0.015, bevelSegments: 5 }).translate(0, 0, -0.02), ORO), gema = new THREE.Mesh(talla(8, 0.045, 0.045), DIAMANTE); cruz.position.y = y + 0.24; gema.position.set(0, y + 0.44, 0.045); g.add(cruz, gema); brillos.push([0, 0.08, y + 0.44]);
    return g;
  }

  function crearBonete() {
    const g = new THREE.SphereGeometry(1, 220, 90, 0, Math.PI * 2, 0, Math.PI / 2), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), a = Math.atan2(x, z), h = Math.hypot(x, z), hueco = Math.pow(Math.abs(Math.cos(a * 2)), 14), pliegue = 0.02 * Math.sin(a * 32) * h * (1 - y), k = 1.52 * (1 - 0.13 * hueco * y + pliegue); p.setXYZ(i, x * k, BASE + 0.62 + Math.pow(y, 0.85) * 1.82 * (1 - 0.06 * hueco) - 0.12 * Math.exp(-h * h * 18), z * k); }
    g.computeVertexNormals();
    return new THREE.Mesh(g, new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vV; void main() { vP = position; vN = normalMatrix * normal; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.ruidoGLSL} varying vec3 vP; varying vec3 vN; varying vec3 vV;
        void main() { vec3 n = normalize(vN + 0.12 * vec3(snoise(vP * 5.0), snoise(vP * 5.0 + 4.0), snoise(vP * 5.0 + 8.0))), v = normalize(vV); float d = max((dot(n, normalize(vec3(-0.45, 0.75, 0.5))) + 0.25) / 1.25, 0.0), pelo = pow(1.0 - max(dot(n, v), 0.0), 2.2);
          gl_FragColor = vec4(vec3(0.36, 0.008, 0.03) * (d * 1.25 + 0.14) * (0.9 + 0.14 * snoise(vP * 60.0)) + vec3(0.85, 0.09, 0.13) * pelo * (0.2 + 0.7 * d), 1.0); }`,
    }));
  }

  function crearDestellos() {
    const grupo = new THREE.Group(), lista = Array.from({ length: 6 }, (_, i) => {
      const material = new THREE.ShaderMaterial({
        uniforms: { uK: { value: 0 } },
        vertexShader: `varying vec2 vXY; void main() { vXY = position.xy; vec4 c = modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0); c.xy += position.xy * length(modelMatrix[1].xyz); c.z += 0.25; gl_Position = projectionMatrix * c; }`,
        fragmentShader: `uniform float uK; varying vec2 vXY; void main() { vec2 a = abs(vXY) / 0.42; float e = exp(-a.x * 6.0 - a.y * 60.0) + exp(-a.y * 6.0 - a.x * 60.0) + 0.7 * exp(-dot(a, a) * 60.0); gl_FragColor = vec4(vec3(1.5, 1.35, 1.1) * e * uK * smoothstep(1.0, 0.6, max(a.x, a.y)), 1.0); }`,
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      }), m = new THREE.Mesh(new THREE.PlaneGeometry(0.84, 0.84), material); m.frustumCulled = false; grupo.add(m); return [m, material, i];
    });
    function mover(t, giro) {
      for (const [m, material, i] of lista) { const s = t * 0.62 + i / 6, n = Math.floor(s), u = s - n; let k = (n * 7 + i * 5) % brillos.length; for (let j = 0; j < brillos.length && Math.cos(brillos[k][0] + giro) < 0.35; j++) k = (k + 1) % brillos.length; m.position.set(...alrededor(brillos[k][0], brillos[k][1], brillos[k][2])); material.uniforms.uK.value = Math.pow(Math.sin(Math.PI * u), 3); }
    }
    return { grupo, mover };
  }

  const corona = new THREE.Group(), destellos = crearDestellos(), inclinada = new THREE.Group(), grupo = new THREE.Group();
  corona.add(crearAro(), crearFlorones(), crearDiademas(), crearBonete(), destellos.grupo);
  inclinada.add(corona); inclinada.rotation.x = 0.06;
  const halo = M.halo({ color: 0xa8741c, radio: 4.4, intensidad: 0.42 });
  grupo.add(halo, inclinada);
  grupo.scale.setScalar(1.08);
  escena.add(grupo);

  return {
    actualizar(t) {
      const giro = 0.3 + t * 0.25;
      corona.rotation.y = giro;
      inclinada.position.y = -0.05 + 0.06 * Math.sin(t * 0.7);
      destellos.mover(t, giro);
      halo.material.uniforms.uT.value = t;
    },
  };
}
