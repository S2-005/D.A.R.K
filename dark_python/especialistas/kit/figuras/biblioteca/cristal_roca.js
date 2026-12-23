// BASE: racimo de amatista creciendo de una roca partida: prismas de seis caras desiguales con punta, luz que entra y
// se tiñe dentro, velos e inclusiones, aristas que brillan y una costra de cristalitos sobre la piedra.
// Capas (cada una es una función):
//   crearMaterialCristal -> shader: reflejo, luz refractada y teñida, velos interiores, aristas y destellos.
//   geometriaCristales   -> une muchos prismas desiguales en una sola malla (rápida de dibujar).
//   crearRoca            -> base irregular de basalto con vetas.
//   crearRacimo          -> coloca los cristales grandes, los medianos y la costra pequeña.
//   crearBrillos         -> motas violetas que flotan alrededor.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  let semilla = 52;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);

  // Tonos [base, punta]: amatista profunda, lila y cuarzo casi transparente.
  const TONOS = [[0x2a0a66, 0xb06cff], [0x4b1c96, 0xd9a4ff], [0x554a90, 0xd6ccf5]];

  // `lista`: { pos, dir, alto, radio, tono }. Cada vértice lleva su altura, su sitio en la cara y la semilla del cristal.
  function geometriaCristales(lista) {
    const pos = [], uvs = [], alt = [], base = [], punta = [];
    const q = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0);
    for (const c of lista) {
      q.setFromUnitVectors(Y, c.dir);
      const sem = azar() * 50, giro = azar() * 6.28, hombro = [], pie = [], codo = c.alto * (0.7 + 0.12 * azar());
      const cima = new THREE.Vector3((azar() - 0.5) * c.radio * 0.7, c.alto, (azar() - 0.5) * c.radio * 0.7);
      for (let k = 0; k < 6; k++) {
        const a = giro + k * Math.PI / 3 + (azar() - 0.5) * 0.3, r = c.radio * (0.85 + 0.3 * azar());
        pie.push(new THREE.Vector3(r * 0.86 * Math.cos(a), 0, r * 0.86 * Math.sin(a)));
        hombro.push(new THREE.Vector3(r * Math.cos(a), codo + (azar() - 0.5) * c.radio * 0.9, r * Math.sin(a)));
      }
      const b = new THREE.Color(TONOS[c.tono][0]), p = new THREE.Color(TONOS[c.tono][1]);
      // uv.x: -1..1 a lo ancho de la cara; uv.y: distancia a la arista horizontal del hombro.
      const poner = (v, u, w) => {
        const m = v.clone().applyQuaternion(q).add(c.pos);
        pos.push(m.x, m.y, m.z); uvs.push(u, w); alt.push(v.y / c.alto, sem);
        base.push(b.r, b.g, b.b); punta.push(p.r, p.g, p.b);
      };
      for (let k = 0; k < 6; k++) {
        const j = (k + 1) % 6;
        poner(pie[j], 1, 1); poner(pie[k], -1, 1); poner(hombro[k], -1, 0);
        poner(pie[j], 1, 1); poner(hombro[k], -1, 0); poner(hombro[j], 1, 0);
        poner(hombro[j], 1, 0); poner(hombro[k], -1, 0); poner(cima, 0, 1);
      }
    }
    const g = new THREE.BufferGeometry(), at = (n, d, k) => g.setAttribute(n, new THREE.Float32BufferAttribute(d, k));
    at("position", pos, 3); at("uv", uvs, 2); at("aAlt", alt, 2); at("aBase", base, 3); at("aPunta", punta, 3);
    g.computeVertexNormals();                                   // sin índices: una normal por cara, facetas limpias
    return g;
  }

  function crearMaterialCristal() {
    return new THREE.ShaderMaterial({
      uniforms: { uT: { value: 0 } },
      vertexShader: `
        attribute vec2 aAlt; attribute vec3 aBase; attribute vec3 aPunta;
        varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec2 vUv; varying vec2 vAlt; varying vec3 vBase; varying vec3 vPunta;
        void main() {
          vP = position; vN = normalMatrix * normal; vUv = uv; vAlt = aAlt; vBase = aBase; vPunta = aPunta;
          vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `${M.ruidoGLSL}${M.estudioGLSL}
        uniform float uT;
        varying vec3 vP; varying vec3 vN; varying vec3 vV; varying vec2 vUv; varying vec2 vAlt; varying vec3 vBase; varying vec3 vPunta;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV); if (dot(n, v) < 0.0) n = -n;
          float h = vAlt.x, f = 0.05 + 0.95 * pow(1.0 - max(dot(n, v), 0.0), 4.0);
          vec3 dentro = refract(-v, n, 0.66);
          // Dentro: la mirada sigue un tramo dentro del cristal y cruza velos lechosos y fracturas.
          vec3 q = vP - v * 0.0 + dentro * 0.25;
          float velo = fbm(q * 2.4 + vAlt.y), grieta = pow(1.0 - abs(snoise(q * vec3(3.0, 5.5, 3.0) + vAlt.y)), 9.0);
          vec3 tinte = mix(vBase, vPunta, smoothstep(0.05, 0.95, h + 0.22 * velo));
          vec3 luz = estudio(vec3(dentro.xy * 1.5, -dentro.z), 0.25) * 0.75 + estudio(reflect(dentro, normalize(n + vec3(0.6, 0.3, 0.0))), 0.12) * 0.55;
          vec3 c = tinte * (0.12 + luz * 1.25) * (0.95 + 0.22 * velo) + vPunta * grieta * 0.13 * smoothstep(0.1, 0.6, h);
          c += vPunta * 0.4 * pow(h, 3.0);                                        // la punta recoge la luz
          c += estudio(reflect(-v, n), 0.04) * f * 0.95;
          // Aristas: líneas finas y claras en los cantos de cada cara.
          float ancho = fwidth(vUv.x) * 1.3, arista = smoothstep(1.0 - ancho - 0.05, 1.0, abs(vUv.x)) * step(vAlt.x, 0.86);
          arista += smoothstep(0.04 + fwidth(vUv.y), 0.0, vUv.y);
          c += (vPunta * 0.45 + 0.12) * min(arista, 1.0) * (0.35 + 0.65 * h);
          float destello = pow(0.5 + 0.5 * sin(uT * 0.8 + vAlt.y * 9.0 + dot(n, vec3(9.0, 5.0, 3.0))), 40.0);
          c += vPunta * destello * 0.55 * smoothstep(0.2, 0.9, h);
          gl_FragColor = vec4(c * mix(0.3, 1.0, smoothstep(0.0, 0.3, h)), 1.0);   // sombra donde nace de la roca
        }`,
    });
  }

  // Altura de la roca: domo aplastado e irregular. La comparten la piedra y el sitio donde nace cada cristal.
  const bulto = (x, y, z) => 1 + 0.16 * Math.sin(x * 2.9 + 1) * Math.sin(z * 2.6 + 2) + 0.08 * Math.sin(x * 6.3 + y * 5 + z * 4) + 0.04 * Math.sin(z * 13 + x * 9);
  const enRoca = (d) => { const r = bulto(d.x, d.y, d.z); return new THREE.Vector3(d.x * r * 1.75, d.y * r * (d.y > 0 ? 0.62 : 0.8), d.z * r * 1.45); };

  function crearRoca() {
    const g = new THREE.IcosahedronGeometry(1, 24), p = g.attributes.position, color = [];
    const v = new THREE.Vector3();
    for (let i = 0; i < p.count; i++) {
      v.fromBufferAttribute(p, i).normalize();
      const m = enRoca(v), corte = 0.05 * Math.round(Math.sin(v.x * 9 + v.y * 7) * 2 + Math.sin(v.z * 11));   // lajas
      p.setXYZ(i, m.x * (1 + corte), m.y, m.z * (1 + corte));
      const veta = Math.max(0, 1 - Math.abs(Math.sin(v.x * 4 + v.y * 9 + Math.sin(v.z * 6))) * 7);
      color.push(1 + veta * 1.6, 1 + veta * 0.9, 1 + veta * 2.2);
    }
    g.setAttribute("color", new THREE.Float32BufferAttribute(color, 3));
    g.computeVertexNormals();
    return new THREE.Mesh(g, M.solido({ color: 0x35303c, rugosidad: 0.8, grano: 0.9, escala: 6, colores: true }));
  }

  function crearRacimo(material) {
    const lista = [], poner = (d, alto, radio, tono, abre) => {
      d.normalize();
      const dir = new THREE.Vector3(d.x * abre, 1, d.z * abre).normalize();
      lista.push({ pos: enRoca(d).multiplyScalar(0.9), dir, alto, radio, tono });
    };
    poner(new THREE.Vector3(0.05, 1, 0), 3.5, 0.42, 0, 0.6);
    for (let k = 0; k < 15; k++) {                               // grandes, alrededor del central
      const a = k * 2.4 + 0.4 * azar(), r = 0.28 + 0.1 * (k % 4);
      poner(new THREE.Vector3(Math.cos(a) * r, 0.9, Math.sin(a) * r), 2.7 - r * 2.0 + azar() * 0.7, 0.2 + 0.12 * azar(), k % 4 === 3 ? 2 : k % 2, 1.5);
    }
    for (let k = 0; k < 26; k++) {                              // medianos, más abiertos
      const a = azar() * 6.28, r = 0.4 + 0.45 * azar();
      poner(new THREE.Vector3(Math.cos(a) * r, 0.75, Math.sin(a) * r), 0.55 + 0.75 * azar(), 0.08 + 0.09 * azar(), azar() < 0.2 ? 2 : k % 2, 1.6);
    }
    for (let k = 0; k < 620; k++) {                             // costra
      const a = azar() * 6.28, r = Math.sqrt(azar()) * 1.4, d = new THREE.Vector3(Math.cos(a) * r, 0.7, Math.sin(a) * r);
      poner(d, 0.14 + 0.22 * azar(), 0.035 + 0.045 * azar(), azar() < 0.15 ? 2 : k % 2, 1.8 + azar());
    }
    return new THREE.Mesh(geometriaCristales(lista), material);
  }

  function crearBrillos() {
    const posiciones = [], colores = [];
    for (let k = 0; k < 110; k++) {
      const a = azar() * 6.28, r = 0.8 + 2.2 * azar(), b = 0.15 + 0.8 * azar() ** 3;
      posiciones.push(r * Math.cos(a), 0.2 + 3.8 * azar(), r * Math.sin(a));
      colores.push(b * 0.8, b * 0.55, b);
    }
    return M.particulas({ posiciones, colores, tamano: 0.045 });
  }

  const material = crearMaterialCristal(), brillos = crearBrillos();
  const piedra = new THREE.Group();
  piedra.add(crearRoca(), crearRacimo(material), brillos);
  piedra.position.y = -1.65;
  piedra.scale.setScalar(1.12);
  const halo = M.halo({ color: 0x6a2fd0, radio: 4.8, intensidad: 0.42 }), grupo = new THREE.Group();
  grupo.add(halo, piedra);
  grupo.rotation.x = 0.1;
  escena.add(grupo);

  return {
    actualizar(t) {
      material.uniforms.uT.value = t;
      halo.material.uniforms.uT.value = t;
      piedra.rotation.y = t * 0.15;
      brillos.rotation.y = -t * 0.21;
      brillos.position.y = Math.sin(t * 0.4) * 0.1;
    },
  };
}
