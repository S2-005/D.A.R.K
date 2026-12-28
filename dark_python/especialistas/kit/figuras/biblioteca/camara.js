// BASE: cámara réflex: cuerpo negro con cuero granulado, objetivo con aros moleteados y escala grabada, lente con
// tratamiento de color, diafragma de siete palas que se abre y se cierra, diales de metal y disparo con flash.
// Capas (cada una es una función):
//   torneado       -> sólido de revolución a partir de un perfil suave.
//   placa          -> prisma con esquinas redondas y canto biselado.
//   crearCuerpo    -> caja, cuero, empuñadura, pentaprisma y zapata.
//   crearControles -> diales moleteados, disparador, palanca y anillas.
//   crearObjetivo  -> barril con aros, escala y anillo rojo.
//   crearLente     -> cristal con el diafragma dentro.
//   crearFlash     -> destello del disparo.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const NEGRO = M.solido({ color: 0x1b1e24, rugosidad: 0.3 }), CUERO = M.solido({ color: 0x101216, rugosidad: 0.55, grano: 1, escala: 30 }), ACERO = M.metal({ color: 0xa3abb5, rugosidad: 0.2 }), GOMA = M.solido({ color: 0x0e1014, rugosidad: 0.7 }), ROJO = M.solido({ color: 0xa3101a, rugosidad: 0.2 }), o = new THREE.Object3D();

  function torneado(puntos, material, lados = 128) {
    const pts = puntos.map(([x, y]) => new THREE.Vector2(Math.max(x, 0.0001), y)), m = new THREE.Mesh(new THREE.LatheGeometry(pts, lados), material); return m;
  }
  function placa(w, h, r, fondo, bisel, material) {
    const s = new THREE.Shape(), a = w / 2, b = h / 2; s.moveTo(-a + r, -b); s.lineTo(a - r, -b); s.quadraticCurveTo(a, -b, a, -b + r); s.lineTo(a, b - r); s.quadraticCurveTo(a, b, a - r, b); s.lineTo(-a + r, b); s.quadraticCurveTo(-a, b, -a, b - r); s.lineTo(-a, -b + r); s.quadraticCurveTo(-a, -b, -a + r, -b);
    return new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: fondo - 2 * bisel, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 7, curveSegments: 20 }).translate(0, 0, -fondo / 2 + bisel), material);
  }
  function moleta(r, alto, n, material, grosor = 0.016) { const m = new THREE.InstancedMesh(new THREE.CylinderGeometry(grosor, grosor, alto, 8), material, n); for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 2; o.position.set(Math.cos(a) * r, 0, Math.sin(a) * r); o.updateMatrix(); m.setMatrixAt(i, o.matrix); } return m; }

  function crearCuerpo() {
    const g = new THREE.Group(), pon = (m, x, y, z) => { m.position.set(x, y, z); g.add(m); return m; };
    pon(placa(3.5, 1.98, 0.26, 0.92, 0.07, NEGRO), 0, -0.1, 0); pon(placa(3.42, 1.22, 0.16, 0.99, 0.03, CUERO), 0, -0.18, 0);
    pon(placa(3.44, 0.32, 0.14, 0.9, 0.05, ACERO), 0, 0.82, 0); pon(placa(3.36, 0.1, 0.05, 0.86, 0.03, ACERO), 0, -1.12, 0);
    const mango = new THREE.CapsuleGeometry(0.34, 1.05, 16, 40); mango.scale(0.95, 1, 0.8); pon(new THREE.Mesh(mango, CUERO), -1.43, -0.2, 0.42);
    const s = new THREE.Shape(); s.moveTo(-0.72, 0); s.lineTo(0.72, 0); s.lineTo(0.5, 0.46); s.quadraticCurveTo(0.44, 0.56, 0.32, 0.57); s.lineTo(-0.32, 0.57); s.quadraticCurveTo(-0.44, 0.56, -0.5, 0.46); s.closePath();
    pon(new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: 0.72, bevelEnabled: true, bevelThickness: 0.07, bevelSize: 0.05, bevelSegments: 7 }).translate(0, 0, -0.33), NEGRO), 0, 0.94, 0);
    pon(new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.05, 0.42), ACERO), 0, 1.58, -0.05); for (const x of [-0.2, 0.2]) pon(new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.07, 0.42), ACERO), x, 1.63, -0.05);
    const l = document.createElement("canvas"), x = l.getContext("2d"); l.width = 512; l.height = 128; x.font = "bold 88px Georgia, serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillStyle = "#fff"; x.fillText("D·A·R·K", 256, 66); const t = new THREE.CanvasTexture(l); t.anisotropy = 16;
    pon(new THREE.Mesh(new THREE.PlaneGeometry(0.84, 0.21), new THREE.MeshBasicMaterial({ map: t, color: 0xb9c0c8, transparent: true })), 0, 1.24, 0.463);
    pon(new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.03, 32).rotateX(Math.PI / 2), M.solido({ color: 0x5a1a10, rugosidad: 0.1 })), 1.35, 0.5, 0.5);
    return g;
  }

  function crearControles() {
    const g = new THREE.Group(), dial = (x, r, alto, m) => { const d = new THREE.Group(); d.add(torneado([[0, -alto / 2], [r, -alto / 2], [r, alto / 2 - 0.02], [r - 0.03, alto / 2], [0, alto / 2]], m, 72), moleta(r, alto * 0.85, 46, m, 0.012)); d.position.set(x, 1.02 + alto / 2, 0); g.add(d); return d; };
    const modo = dial(1.15, 0.27, 0.2, NEGRO), velocidad = dial(-0.98, 0.2, 0.15, ACERO); const marca = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.012, 0.18), new THREE.MeshBasicMaterial({ color: 0xd8dde3 })); marca.position.set(0, 0.105, 0.13); modo.add(marca);
    const boton = torneado([[0, 0], [0.14, 0], [0.14, 0.05], [0.09, 0.06], [0.09, 0.13], [0.07, 0.145], [0, 0.135]], ACERO, 48); boton.position.set(-1.42, 1.0, 0.26); g.add(boton);
    for (const s of [1, -1]) { const a = new THREE.Mesh(new THREE.TorusGeometry(0.09, 0.02, 12, 36), ACERO); a.position.set(s * 1.83, 0.62, 0); a.rotation.y = Math.PI / 2; g.add(a); }
    return { grupo: g, boton, velocidad };
  }

  function crearObjetivo() {
    const g = new THREE.Group(), aros = new THREE.Group();
    g.add(torneado([[0.7, 0], [0.98, 0], [1.0, 0.03], [1.0, 0.1], [0.94, 0.13], [0.94, 0.2]], ACERO), torneado([[0.94, 0.13], [0.94, 0.72], [0.97, 0.75], [0.97, 0.92], [0.94, 0.95], [0.94, 1.32], [0.98, 1.36], [0.98, 1.56], [0.94, 1.6], [0.86, 1.6], [0.84, 1.55], [0.76, 1.3], [0.7, 1.2]], NEGRO));
    const zoom = new THREE.Group(), foco = new THREE.Group(); zoom.add(torneado([[0.93, -0.2], [0.985, -0.19], [0.985, 0.19], [0.93, 0.2]], GOMA), moleta(0.985, 0.36, 76, GOMA, 0.021)); zoom.position.y = 0.42; foco.add(torneado([[0.93, -0.14], [0.98, -0.13], [0.98, 0.13], [0.93, 0.14]], GOMA), moleta(0.98, 0.24, 110, GOMA, 0.014)); foco.position.y = 1.14; aros.add(zoom, foco); g.add(aros);
    const rojo = new THREE.Mesh(new THREE.TorusGeometry(0.985, 0.02, 14, 140).rotateX(Math.PI / 2), ROJO); rojo.position.y = 1.4; g.add(rojo);
    const l = document.createElement("canvas"), x = l.getContext("2d"); l.width = 2048; l.height = 96; x.fillStyle = "#fff"; x.font = "bold 52px Arial, sans-serif"; x.textAlign = "center"; ["24", "35", "50", "70", "85", "105"].forEach((n, i) => { const u = 100 + i * 340; x.fillText(n, u, 78); x.fillRect(u - 3, 4, 6, 24); for (let k = 1; k < 5; k++) x.fillRect(u + k * 68 - 2, 4, 4, 13); }); const t = new THREE.CanvasTexture(l); t.anisotropy = 16;
    const escala = new THREE.Mesh(new THREE.CylinderGeometry(0.975, 0.975, 0.15, 128, 1, true, -Math.PI / 2, Math.PI), new THREE.MeshBasicMaterial({ map: t, color: 0xaab2bb, transparent: true })); escala.position.y = 0.835; escala.rotation.y = 0; g.add(escala);
    const rosca = torneado([[0.93, 1.6], [0.9, 1.605], [0.86, 1.59]], ACERO); g.add(rosca);
    g.rotation.x = Math.PI / 2; g.position.set(0.12, -0.12, 0.46);
    return { grupo: g, zoom, foco };
  }

  function crearLente() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uPala: { value: 0.5 }, uDisparo: { value: 0 } },
      vertexShader: `varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; varying vec3 vCam; void main() { vP = position; vNo = normal; vN = normalMatrix * normal; vCam = (inverse(modelMatrix) * vec4(cameraPosition, 1.0)).xyz; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} uniform float uPala; uniform float uDisparo; varying vec3 vP; varying vec3 vNo; varying vec3 vN; varying vec3 vV; varying vec3 vCam;
        void main() {
          vec3 n = normalize(vN), v = normalize(vV), d = refract(normalize(vP - vCam), normalize(vNo), 0.7); vec2 k = d.xy / max(-d.z, 0.3); float r0 = length(vP.xy) / 0.78; vec3 c = vec3(0.004, 0.005, 0.008);
          vec2 q = vP.xy + k * 0.62; float r = length(q) / 0.6, a = atan(q.y, q.x), S = 6.2831853 / 7.0;                     // plano del diafragma
          float b = mod(a + r * 0.55, S) - S * 0.5, lado = r * cos(b); float pala = smoothstep(uPala - 0.01, uPala + 0.01, lado); vec3 metal = vec3(0.1, 0.105, 0.12) * (0.55 + 0.9 * abs(b) / S * 2.0) * (0.7 + 0.5 * cos(a - 2.2)); metal *= 1.0 - 0.7 * smoothstep(0.03, 0.0, abs(abs(b) - S * 0.5) * r);
          c = mix(c + vec3(0.05, 0.03, 0.09) * exp(-r * r * 6.0), metal, pala * smoothstep(1.35, 1.0, r)); c = mix(c, vec3(0.008), smoothstep(1.0, 1.06, r));
          for (int i = 1; i < 4; i++) { float f = float(i), g = length(vP.xy + k * 0.17 * f) / (0.74 - 0.05 * f); c += vec3(0.1, 0.11, 0.14) * smoothstep(0.03, 0.0, abs(g - 1.0)) * 0.5; }
          vec3 re = reflect(-v, n); vec2 m = re.xy / (1.0 + max(re.z, 0.0));      // reflejos de color en cada cristal
          for (int i = 0; i < 4; i++) { float f = float(i); vec2 u = m * (1.0 + f * 0.55) * (i == 1 || i == 3 ? -1.0 : 1.0) - vec2(-0.3, 0.42); u *= vec2(1.0, 1.0 + 0.25 * f); float luz = smoothstep(0.24, 0.17, max(abs(u.x), abs(u.y) * 1.35)); c += (i == 0 ? vec3(0.5, 0.42, 0.85) : i == 1 ? vec3(0.12, 0.55, 0.32) : i == 2 ? vec3(0.6, 0.3, 0.08) : vec3(0.1, 0.25, 0.6)) * luz * (0.75 - 0.12 * f); }
          float fr = pow(max(1.0 - dot(n, v), 0.0), 3.0); c += estudio(re, 0.03) * (0.02 + 0.45 * fr) * vec3(0.75, 0.7, 1.0) + vec3(0.25, 0.1, 0.5) * fr * 0.35 + vec3(1.2, 1.3, 1.5) * uDisparo * exp(-r * r * 3.0) * 0.4;
          gl_FragColor = vec4(c * smoothstep(1.04, 0.97, r0), 1.0);
        }`,
    });
    const g = new THREE.SphereGeometry(1.15, 72, 40, 0, Math.PI * 2, 0, 0.75).rotateX(Math.PI / 2).translate(0, 0, -0.84);
    const malla = new THREE.Mesh(g, material); malla.position.set(0.12, -0.12, 1.62);
    return { malla, material };
  }

  function crearFlash() {
    const material = new THREE.ShaderMaterial({
      uniforms: { uK: { value: 0 } },
      vertexShader: `varying vec2 vXY; void main() { vXY = position.xy; vec4 c = modelViewMatrix * vec4(0.0, 0.0, 0.0, 1.0); c.xy += position.xy * length(modelMatrix[1].xyz); c.z += 0.4; gl_Position = projectionMatrix * c; }`,
      fragmentShader: `uniform float uK; varying vec2 vXY; void main() { float r = length(vXY); vec2 a = abs(vXY); float e = exp(-r * r * 22.0) * 1.4 + exp(-r * 2.6) * 0.35 + exp(-a.y * 40.0 - a.x * 1.5) * 0.8 + exp(-a.x * 40.0 - a.y * 3.0) * 0.5; gl_FragColor = vec4(vec3(1.0, 1.1, 1.3) * e * uK * smoothstep(2.0, 1.0, r), 1.0); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const g = new THREE.Group(), foco = new THREE.Mesh(new THREE.PlaneGeometry(4, 4), material), lampara = placa(0.95, 0.42, 0.08, 0.34, 0.04, NEGRO), difusor = new THREE.MeshBasicMaterial({ color: 0x8f98a4 }), d = new THREE.Mesh(new THREE.PlaneGeometry(0.82, 0.3), difusor);
    d.position.z = 0.172; foco.frustumCulled = false; foco.position.z = 0.2; g.add(lampara, d, foco); g.position.set(0, 1.9, 0);
    return { grupo: g, material, difusor };
  }

  const cam = new THREE.Group(), controles = crearControles(), objetivo = crearObjetivo(), lente = crearLente(), flash = crearFlash(), grupo = new THREE.Group();
  cam.add(crearCuerpo(), controles.grupo, objetivo.grupo, lente.malla, flash.grupo);
  cam.position.y = -0.25;
  const halo = M.halo({ color: 0x4a5f8c, radio: 4.4, intensidad: 0.42 });
  grupo.add(halo, cam);
  grupo.scale.setScalar(1.08);
  escena.add(grupo);

  return {
    actualizar(t) {
      // Enfoca, cierra el diafragma, dispara y vuelve a abrir.
      const s = (t + 1) % 5.5, paso = (a, b) => { const k = Math.min(1, Math.max(0, (s - a) / (b - a))); return k * k * (3 - 2 * k); }, k = s > 3.5 ? Math.exp(-(s - 3.5) * 7) : 0;
      lente.material.uniforms.uPala.value = 0.82 - 0.6 * paso(2.6, 3.3) + 0.6 * paso(3.9, 4.8);
      lente.material.uniforms.uDisparo.value = k; flash.material.uniforms.uK.value = k * 1.2; flash.difusor.color.setScalar(0.3 + 2.2 * k);
      objetivo.zoom.rotation.y = 0.9 * paso(0.4, 1.6) - 0.9 * paso(4.6, 5.5); objetivo.foco.rotation.y = -0.6 * paso(1.5, 2.4) + 0.6 * paso(4.6, 5.5);
      controles.boton.position.y = 1.0 - 0.035 * paso(3.3, 3.45) + 0.035 * paso(3.7, 3.9);
      cam.rotation.set(0.1 + 0.04 * Math.sin(t * 0.5), 0.45 * Math.sin(t * 0.33) + 0.12, 0.02 * Math.sin(t * 0.7));
      halo.material.uniforms.uT.value = t;
    },
  };
}
