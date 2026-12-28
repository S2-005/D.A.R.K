// BASE: mano articulada de androide: carcasas de porcelana, nudillos de metal con anillos de luz, tendones a la vista,
// yemas de goma y un núcleo luminoso en la palma; saluda moviendo los dedos en ola.
// Capas (cada una es una función):
//   torneado      -> sólido de revolución a partir de un perfil suave.
//   crearFalange  -> un tramo de dedo: carcasa, nudillo, anillo de luz y, si es la última, yema.
//   crearDedo     -> cadena de falanges que se dobla desde la base.
//   crearPalma    -> palma con placas, tendones y almohadilla del pulgar.
//   crearNucleo   -> emisor de luz en el centro de la palma.
//   crearMuneca   -> anillos y puño.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const PORCELANA = M.solido({ color: 0xbfc6cf, rugosidad: 0.16 }), METAL = M.metal({ color: 0x8b939e, rugosidad: 0.2 }), OSCURO = M.metal({ color: 0x2b3038, rugosidad: 0.3 }), GOMA = M.solido({ color: 0x1a1d24, rugosidad: 0.6, grano: 0.3, escala: 40 });
  const LUZ = new THREE.MeshBasicMaterial({ color: 0xffffff });
  // [x, y del nudillo, inclinación, largo de cada falange, radio]
  const DEDOS = [[-0.74, 0.93, 0.13, [0.82, 0.56, 0.46], 0.2], [-0.25, 1.05, 0.03, [0.94, 0.64, 0.5], 0.21], [0.25, 1.0, -0.06, [0.86, 0.6, 0.48], 0.2], [0.72, 0.82, -0.17, [0.66, 0.45, 0.4], 0.175]];

  function torneado(puntos, material, lados = 48) {
    const c = new THREE.SplineCurve(puntos.map(([x, y]) => new THREE.Vector2(x, y)));
    return new THREE.Mesh(new THREE.LatheGeometry(c.getPoints(puntos.length * 8).map((p) => new THREE.Vector2(Math.max(p.x, 0.0001), p.y)), lados), material);
  }

  function crearFalange(largo, r, ultima) {
    const g = new THREE.Group(), r2 = r * 0.93, techo = ultima ? largo : largo - r * 0.75;
    const carcasa = torneado(ultima
      ? [[0, r * 0.55], [r * 0.72, r * 0.57], [r * 0.93, r * 0.75], [r * 0.98, largo * 0.45], [r * 0.93, largo * 0.68], [r * 0.7, largo * 0.88], [r * 0.32, largo * 0.985], [0, largo]]
      : [[0, r * 0.55], [r * 0.74, r * 0.57], [r * 0.95, r * 0.78], [r * 1.0, largo * 0.4], [r2 * 0.95, techo - 0.06], [r2 * 0.78, techo - 0.01], [0, techo]], PORCELANA);
    carcasa.scale.z = 0.94;
    const eje = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.62, r * 0.62, r * 1.62, 40).rotateZ(Math.PI / 2), METAL), hueso = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.42, r * 0.42, r * 1.5, 24), OSCURO);
    g.add(carcasa, eje, hueso);
    for (const s of [1, -1]) {
      const aro = new THREE.Mesh(new THREE.TorusGeometry(r * 0.4, 0.014, 10, 40).rotateY(Math.PI / 2), LUZ), tapa = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.24, r * 0.28, 0.03, 24).rotateZ(Math.PI / 2), OSCURO);
      aro.position.x = s * r * 0.82; tapa.position.x = s * r * 0.83; g.add(aro, tapa);
    }
    const costura = new THREE.Mesh(new THREE.TorusGeometry(r * 1.0, 0.009, 8, 60).rotateX(Math.PI / 2), OSCURO); costura.position.y = largo * 0.42; costura.scale.z = 0.94; g.add(costura);
    if (ultima) { const yema = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 24).scale(r * 0.66, largo * 0.27, r * 0.4), GOMA); yema.position.set(0, largo * 0.63, r * 0.66); yema.rotation.x = -0.12; g.add(yema); }
    return g;
  }

  function crearDedo(largos, r) {
    const base = new THREE.Group(), tramos = [];
    let padre = base;
    largos.forEach((l, i) => { const f = crearFalange(l, r * (1 - 0.07 * i), i === largos.length - 1); if (i) f.position.y = largos[i - 1]; padre.add(f); padre = f; tramos.push(f); });
    return { base, tramos };
  }

  function placa(puntos, fondo, bisel, material) {
    const s = new THREE.Shape(), v = puntos.map(([x, y]) => new THREE.Vector2(x, y)), n = v.length, medio = (a, b) => a.clone().add(b).multiplyScalar(0.5), m0 = medio(v[n - 1], v[0]);
    s.moveTo(m0.x, m0.y); v.forEach((p, i) => { const m = medio(p, v[(i + 1) % n]); s.quadraticCurveTo(p.x, p.y, m.x, m.y); });
    const g = new THREE.ExtrudeGeometry(s, { depth: fondo, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 12, curveSegments: 20 }); g.translate(0, 0, -fondo / 2);
    return new THREE.Mesh(g, material);
  }

  function crearPalma() {
    const g = new THREE.Group();
    g.add(placa([[-0.42, -1.12], [0.42, -1.12], [0.7, -0.5], [0.78, 0.35], [0.68, 0.62], [0.1, 0.86], [-0.45, 0.8], [-0.82, 0.66], [-0.78, 0.0], [-0.62, -0.6]], 0.2, 0.17, PORCELANA));
    const interior = placa([[-0.3, -0.85], [0.3, -0.85], [0.52, -0.4], [0.58, 0.3], [0.45, 0.5], [0, 0.62], [-0.45, 0.56], [-0.6, 0.35], [-0.55, -0.2]], 0.06, 0.05, OSCURO); interior.position.z = 0.25; g.add(interior);
    for (const [x, y, , , r] of DEDOS) {
      const soporte = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.72, r * 0.95, 0.34, 32), OSCURO); soporte.position.set(x * 0.98, y - 0.16, 0); g.add(soporte);
      const c = new THREE.CatmullRomCurve3([[x, y - 0.08, 0.17], [x * 0.92, y - 0.32, 0.32], [x * 0.62, 0.28, 0.335], [x * 0.4, 0.05, 0.32]].map((p) => new THREE.Vector3(...p))); g.add(new THREE.Mesh(new THREE.TubeGeometry(c, 40, 0.028, 10), METAL));
    }
    const tenar = new THREE.Mesh(new THREE.SphereGeometry(1, 60, 40).scale(0.36, 0.62, 0.27), PORCELANA); tenar.position.set(-0.55, -0.48, 0.2); tenar.rotation.z = 0.42; g.add(tenar);
    const canto = new THREE.Mesh(new THREE.SphereGeometry(1, 60, 40).scale(0.25, 0.62, 0.22), PORCELANA); canto.position.set(0.55, -0.42, 0.18); canto.rotation.z = -0.1; g.add(canto);
    for (const [x, y] of [[-0.18, -0.98], [0.18, -0.98], [0.66, 0.42], [-0.7, 0.42]]) { const t = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.03, 20).rotateX(Math.PI / 2), METAL); t.position.set(x, y, 0.27); g.add(t); }
    return g;
  }

  function crearNucleo() {
    const g = new THREE.Group(), material = new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 }, uK: { value: 1 } },
      vertexShader: `varying vec2 vXY; void main() { vXY = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform float uT; uniform float uK; varying vec2 vXY;
        void main() { float r = length(vXY) / 0.25, a = atan(vXY.y, vXY.x); float sectores = smoothstep(0.1, 0.16, abs(fract(a * 10.0 / 6.2832 + uT * 0.1) - 0.5)), anillo = smoothstep(0.52, 0.57, r) * smoothstep(0.9, 0.85, r) * sectores;
          gl_FragColor = vec4(vec3(0.005, 0.015, 0.025) + vec3(0.2, 0.95, 1.6) * (anillo * 0.9 + 1.5 * exp(-r * r * 9.0)) * uK + vec3(1.0) * exp(-r * r * 30.0) * uK, 1.0); }`,
    });
    const disco = new THREE.Mesh(new THREE.CircleGeometry(0.25, 64), material); disco.position.z = 0.015;
    g.add(disco, new THREE.Mesh(new THREE.TorusGeometry(0.27, 0.035, 20, 80), METAL)); g.position.set(0, -0.08, 0.345);
    return { grupo: g, material };
  }

  function crearMuneca() {
    const g = new THREE.Group();
    g.add(torneado([[0, -1.25], [0.36, -1.24], [0.4, -1.3], [0.36, -1.38], [0.4, -1.45], [0.36, -1.52], [0.4, -1.59], [0.36, -1.66], [0, -1.68]], OSCURO, 72), torneado([[0, -1.64], [0.46, -1.65], [0.56, -1.72], [0.6, -2.1], [0.64, -2.55], [0.6, -2.66], [0.48, -2.68], [0, -2.68]], PORCELANA, 72));
    for (const [y, r, m] of [[-1.82, 0.585, LUZ], [-2.42, 0.632, METAL], [-1.22, 0.4, METAL]]) { const a = new THREE.Mesh(new THREE.TorusGeometry(r, m === LUZ ? 0.014 : 0.03, 12, 100).rotateX(Math.PI / 2), m); a.position.y = y; g.add(a); }
    g.scale.z = 0.82;
    return g;
  }

  const mano = new THREE.Group(), nucleo = crearNucleo(), dedos = DEDOS.map(([x, y, giro, largos, r]) => { const d = crearDedo(largos, r); d.base.position.set(x, y, 0); d.base.rotation.z = giro; mano.add(d.base); return d; });
  const pulgar = crearDedo([0.74, 0.62], 0.235), giroPulgar = new THREE.Group();
  giroPulgar.position.set(-0.72, -0.42, 0.14); giroPulgar.rotation.set(0.15, 0.75, 0.82); giroPulgar.add(pulgar.base);
  mano.add(crearPalma(), crearMuneca(), nucleo.grupo, giroPulgar);
  mano.position.y = -0.1;
  const oscilar = new THREE.Group(), grupo = new THREE.Group();
  oscilar.add(mano);
  const halo = M.halo({ color: 0x2a86b8, radio: 4.4, intensidad: 0.42 });
  grupo.add(halo, oscilar);
  grupo.scale.setScalar(1.05);
  escena.add(grupo);

  return {
    actualizar(t) {
      // Los dedos se cierran uno tras otro y vuelven a abrirse.
      dedos.forEach((d, i) => { const k = Math.pow(0.5 + 0.5 * Math.sin(t * 1.3 - i * 0.55), 2.2); d.tramos.forEach((f, j) => { f.rotation.x = 0.08 + k * [0.55, 0.8, 0.5][j]; }); });
      const kp = Math.pow(0.5 + 0.5 * Math.sin(t * 1.3 + 0.6), 2);
      pulgar.tramos[0].rotation.x = 0.05 + kp * 0.25; pulgar.tramos[1].rotation.x = 0.1 + kp * 0.5;
      const k = 0.85 + 0.25 * Math.sin(t * 2.6);
      LUZ.color.setRGB(0.35 * k, 1.35 * k, 2.1 * k);
      nucleo.material.uniforms.uK.value = k; nucleo.material.uniforms.uT.value = t;
      oscilar.rotation.set(0.02, -0.35 + 0.4 * Math.sin(t * 0.45), 0.05 * Math.sin(t * 0.6));
      halo.material.uniforms.uT.value = t;
    },
  };
}
