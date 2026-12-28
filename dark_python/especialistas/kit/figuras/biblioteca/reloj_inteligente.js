// BASE: reloj inteligente: caja de aluminio con canto pulido, pantalla que da la hora de verdad con anillos de
// actividad y pulso en movimiento, corona con aro naranja, correa de silicona y luz verde del sensor por detrás.
// Capas (cada una es una función):
//   contorno      -> rectángulo de esquinas redondas para la caja y el cristal.
//   dibujarHora   -> lienzo con la hora, la fecha y los datos; se repinta cada minuto.
//   crearCaja     -> cuerpo, corona, botón y sensor.
//   crearPantalla -> cristal: anillos, latido y textos, con reflejo por encima.
//   crearCorrea   -> dos tramos curvos con orificios, hebilla y pasador.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const ALU = M.metal({ color: 0x5b626d, rugosidad: 0.22 }), PULIDO = M.metal({ color: 0xaeb6c0, rugosidad: 0.08 }), SILICONA = M.solido({ color: 0x18233a, rugosidad: 0.5 }), NARANJA = M.solido({ color: 0xd2500e, rugosidad: 0.25 }), W = 2.3, H = 2.76, RADIO = 0.66;

  function contorno(w, h, r) { const s = new THREE.Shape(), a = w / 2, b = h / 2, k = r * 0.32; s.moveTo(-a + r, -b); s.lineTo(a - r, -b); s.bezierCurveTo(a - k, -b, a, -b + k, a, -b + r); s.lineTo(a, b - r); s.bezierCurveTo(a, b - k, a - k, b, a - r, b); s.lineTo(-a + r, b); s.bezierCurveTo(-a + k, b, -a, b - k, -a, b - r); s.lineTo(-a, -b + r); s.bezierCurveTo(-a, -b + k, -a + k, -b, -a + r, -b); return s; }
  function pieza(w, h, r, fondo, bisel, material) { return new THREE.Mesh(new THREE.ExtrudeGeometry(contorno(w - 2 * bisel, h - 2 * bisel, r - bisel), { depth: fondo - 2 * bisel, bevelEnabled: true, bevelThickness: bisel, bevelSize: bisel, bevelSegments: 10, curveSegments: 28 }).translate(0, 0, -fondo / 2 + bisel), material); }

  const lienzo = document.createElement("canvas"), textura = new THREE.CanvasTexture(lienzo); lienzo.width = 1024; lienzo.height = 1229; textura.colorSpace = THREE.SRGBColorSpace; textura.anisotropy = 16;
  let minuto = -1;
  function dibujarHora() {
    const d = new Date(), x = lienzo.getContext("2d"), dos = (n) => String(n).padStart(2, "0"); if (d.getMinutes() === minuto) return; minuto = d.getMinutes();
    x.fillStyle = "#000"; x.fillRect(0, 0, 1024, 1229); x.textBaseline = "alphabetic";
    x.fillStyle = "#ffffff"; x.font = "600 232px 'Segoe UI', Arial, sans-serif"; x.textAlign = "right"; x.fillText(`${d.getHours()}:${dos(minuto)}`, 905, 292);
    x.fillStyle = "#ff8a3c"; x.font = "600 62px 'Segoe UI', Arial, sans-serif"; x.textAlign = "left"; x.fillText(["DOM", "LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB"][d.getDay()], 118, 190); x.fillStyle = "#cfd6de"; x.fillText(String(d.getDate()), 118, 262);
    [["#ff2d5e", "482", "KCAL"], ["#7dff3a", "36", "MIN"], ["#22d9ff", "9", "HORAS"]].forEach(([c, n, u], i) => { const y = 505 + i * 128; x.fillStyle = c; x.font = "700 92px 'Segoe UI', Arial, sans-serif"; x.fillText(n, 640, y); const w = x.measureText(n).width; x.font = "600 42px 'Segoe UI', Arial, sans-serif"; x.fillText(u, 652 + w, y); });
    x.fillStyle = "#ff4a55"; x.font = "700 104px 'Segoe UI', Arial, sans-serif"; x.fillText("72", 128, 1062); x.fillStyle = "#9aa3ad"; x.font = "600 42px 'Segoe UI', Arial, sans-serif"; x.fillText("LPM", 252, 1062);
    textura.needsUpdate = true;
  }

  function crearCaja() {
    const g = new THREE.Group(), corona = new THREE.Group(), radios = 40, o = new THREE.Object3D();
    g.add(pieza(W, H, RADIO, 0.62, 0.2, ALU)); const marco = pieza(W - 0.13, H - 0.13, RADIO - 0.06, 0.1, 0.045, PULIDO); marco.position.z = 0.29; g.add(marco);
    corona.add(new THREE.Mesh(new THREE.CylinderGeometry(0.21, 0.21, 0.14, 56).rotateZ(Math.PI / 2), ALU)); const est = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.012, 0.012, 0.14, 6).rotateZ(Math.PI / 2), PULIDO, radios); for (let i = 0; i < radios; i++) { const a = i / radios * 6.283; o.position.set(0, Math.cos(a) * 0.21, Math.sin(a) * 0.21); o.updateMatrix(); est.setMatrixAt(i, o.matrix); } const aro = new THREE.Mesh(new THREE.TorusGeometry(0.155, 0.022, 14, 56).rotateY(Math.PI / 2), NARANJA); aro.position.x = 0.072; corona.add(est, aro); corona.position.set(W / 2 + 0.06, 0.52, 0); g.add(corona);
    const boton = new THREE.Mesh(new THREE.CapsuleGeometry(0.075, 0.46, 10, 24).scale(0.55, 1, 1), ALU); boton.position.set(W / 2 + 0.005, -0.42, 0); g.add(boton);
    const sensor = new THREE.Mesh(new THREE.SphereGeometry(0.72, 48, 24).scale(1, 1, 0.16), M.solido({ color: 0x0b0d12, rugosidad: 0.06 })), led = new THREE.MeshBasicMaterial({ color: 0x20ff60 }); sensor.position.z = -0.3; g.add(sensor); for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2 + 0.785, l = new THREE.Mesh(new THREE.SphereGeometry(0.09, 20, 14).scale(1, 1, 0.3), led); l.position.set(Math.cos(a) * 0.36, Math.sin(a) * 0.36, -0.4); g.add(l); }
    return { grupo: g, corona, led };
  }

  function crearPantalla() {
    const w = W - 0.2, h = H - 0.2, g = new THREE.ShapeGeometry(contorno(w, h, RADIO - 0.09), 32), p = g.attributes.position; g.setAttribute("uv", new THREE.Float32BufferAttribute(Array.from({ length: p.count }, (_, i) => [p.getX(i) / w + 0.5, p.getY(i) / h + 0.5]).flat(), 2));
    const material = new THREE.ShaderMaterial({
      uniforms: { uMapa: { value: textura }, uT: { value: 0 } },
      vertexShader: `varying vec2 vUv; varying vec3 vP; varying vec3 vV; varying vec3 vX; varying vec3 vY; varying vec3 vZ; void main() { vUv = uv; vP = position; vX = normalMatrix * vec3(1.0, 0.0, 0.0); vY = normalMatrix * vec3(0.0, 1.0, 0.0); vZ = normalMatrix * vec3(0.0, 0.0, 1.0); vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = -mv.xyz; gl_Position = projectionMatrix * mv; }`,
      fragmentShader: `${M.estudioGLSL} uniform sampler2D uMapa; uniform float uT; varying vec2 vUv; varying vec3 vP; varying vec3 vV; varying vec3 vX; varying vec3 vY; varying vec3 vZ;
        vec3 anillo(vec2 p, float r, float lleno, vec3 c) { float d = abs(length(p) - r), a = fract(atan(p.x, p.y) / 6.2831853); vec2 f = r * vec2(sin(lleno * 6.2831853), cos(lleno * 6.2831853)); float g = 0.052, arco = smoothstep(g, g - 0.008, d) * step(a, lleno), punta = smoothstep(g, g - 0.008, length(p - f)), raiz = smoothstep(g, g - 0.008, length(p - vec2(0.0, r))); float m = max(arco, max(punta, raiz)); return mix(c * 0.13 * smoothstep(g, g - 0.008, d), c * (0.65 + 0.5 * a / max(lleno, 0.01)), m) + vec3(0.35) * punta * smoothstep(0.02, 0.0, length(p - f)); }
        float latido(float x) { x = fract(x); return 0.1 * exp(-pow((x - 0.2) * 22.0, 2.0)) - 0.16 * exp(-pow((x - 0.34) * 55.0, 2.0)) + exp(-pow((x - 0.38) * 48.0, 2.0)) - 0.26 * exp(-pow((x - 0.42) * 48.0, 2.0)) + 0.2 * exp(-pow((x - 0.62) * 16.0, 2.0)); }
        void main() {
          vec3 c = texture2D(uMapa, vUv).rgb; vec2 p = vP.xy - vec2(-0.47, 0.02); float s = 0.5 + 0.5 * sin(uT * 0.45);
          c += anillo(p, 0.47, 0.62 + 0.3 * s, vec3(1.3, 0.1, 0.28)) + anillo(p, 0.345, 0.5 + 0.35 * sin(uT * 0.35 + 1.0) * 0.8 + 0.1, vec3(0.4, 1.2, 0.12)) + anillo(p, 0.22, 0.45 + 0.3 * sin(uT * 0.5 + 2.0), vec3(0.08, 0.9, 1.25));
          vec2 e = (vP.xy - vec2(0.33, -0.86)) / vec2(0.58, 0.2); if (abs(e.x) < 1.0) { float u = e.x * 0.95, frente = fract(uT * 0.4) * 2.4 - 1.2, atras = mod(frente - e.x, 2.4), y = latido(u * 1.3 + 0.1) - 0.15, y2 = latido((e.x + 0.02) * 0.95 * 1.3 + 0.1) - 0.15, d = abs(e.y - y) / sqrt(1.0 + pow((y2 - y) / 0.02 * 0.35, 2.0)); c += vec3(1.5, 0.2, 0.25) * (smoothstep(0.09, 0.03, d) + 0.25 * exp(-d * 9.0)) * exp(-atras * 1.5) * smoothstep(1.0, 0.85, abs(e.x)); }
          vec2 q = abs(vP.xy) - vec2(${(w / 2 - 0.5).toFixed(3)}, ${(h / 2 - 0.5).toFixed(3)}); float orilla = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - 0.5, b = smoothstep(-0.14, 0.0, orilla); vec3 n = normalize(normalize(vZ) + (normalize(vX) * sign(vP.x) * smoothstep(0.0, 0.5, max(q.x, 0.0)) + normalize(vY) * sign(vP.y) * smoothstep(0.0, 0.5, max(q.y, 0.0))) * b * 1.1), v = normalize(vV);
          float f = 0.035 + 0.6 * pow(max(1.0 - dot(n, v), 0.0), 4.0); gl_FragColor = vec4(c * 1.05 * (1.0 - 0.9 * smoothstep(-0.03, 0.0, orilla)) + estudio(reflect(-v, n), 0.03) * f, 1.0);
        }`,
    });
    const m = new THREE.Mesh(g, material); m.position.z = 0.345;
    return { malla: m, material };
  }

  function crearCorrea() {
    const g = new THREE.Group(), tramo = (puntos, a0, a1) => { const c = new THREE.CatmullRomCurve3(puntos.map(([y, z]) => new THREE.Vector3(0, y, z))), N = 110, t = new THREE.TubeGeometry(c, N, 1, 36), p = t.attributes.position; for (let i = 0; i < p.count; i++) { const u = Math.floor(i / 37) / N, q = c.getPointAt(u), an = a0 + (a1 - a0) * u, dx = p.getX(i), dy = p.getY(i) - q.y, dz = p.getZ(i) - q.z, e = (v) => Math.sign(v) * Math.pow(Math.abs(v), 0.35); const m = Math.hypot(dy, dz) || 1; p.setXYZ(i, e(dx) * an, q.y + dy / m * e(m) * 0.085, q.z + dz / m * e(m) * 0.085); } t.computeVertexNormals(); g.add(new THREE.Mesh(t, SILICONA)); return c; };
    const arriba = tramo([[H / 2 - 0.12, -0.02], [H / 2 + 0.22, -0.12], [H / 2 + 0.42, -0.6], [H / 2 + 0.3, -1.3], [0.95, -1.95], [0.1, -2.28], [-0.2, -2.32]], 0.88, 0.66), abajo = tramo([[-H / 2 + 0.12, -0.02], [-H / 2 - 0.22, -0.12], [-H / 2 - 0.42, -0.6], [-H / 2 - 0.3, -1.3], [-0.95, -1.98], [-0.1, -2.44], [0.4, -2.42]], 0.88, 0.66);
    const hoyo = M.solido({ color: 0x05070c, rugosidad: 0.9 }); for (let i = 0; i < 7; i++) { const u = 0.45 + i * 0.065, q = abajo.getPointAt(u), d = abajo.getTangentAt(u), m = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.2, 24), hoyo); m.position.copy(q); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, -d.z, d.y)); g.add(m); }
    const hebilla = pieza(1.56, 0.42, 0.14, 0.1, 0.04, PULIDO); hebilla.position.set(0, 0.05, -2.52); g.add(hebilla); for (const s of [1, -1]) { const b = new THREE.Mesh(new THREE.BoxGeometry(1.72, 0.13, 0.3), ALU); b.position.set(0, s * (H / 2 + 0.0), -0.06); g.add(b); }
    return { grupo: g, arriba };
  }

  const caja = crearCaja(), pantalla = crearPantalla(), reloj = new THREE.Group(), grupo = new THREE.Group();
  reloj.add(caja.grupo, pantalla.malla, crearCorrea().grupo);
  for (const m of reloj.children) m.position.z += 0.85;
  dibujarHora();
  const halo = M.halo({ color: 0x35518f, radio: 3.6, intensidad: 0.42 });
  grupo.add(halo, reloj);
  grupo.scale.setScalar(1.3);
  escena.add(grupo);

  return {
    actualizar(t) {
      dibujarHora();
      pantalla.material.uniforms.uT.value = t;
      caja.corona.rotation.x = t * 0.5;
      caja.led.color.setRGB(0.1, 0.5 + 1.3 * Math.pow(0.5 + 0.5 * Math.sin(t * 7.5), 4), 0.25);
      reloj.rotation.set(0.12 + 0.05 * Math.sin(t * 0.5), 0.55 * Math.sin(t * 0.36) - 0.1, 0.03 * Math.sin(t * 0.6));
      halo.material.uniforms.uT.value = t;
    },
  };
}
