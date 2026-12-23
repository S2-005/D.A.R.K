// BASE: reloj de arena: dos ampollas de vidrio soplado con cuello de latón, arena que baja de verdad (el nivel de arriba
// desciende en embudo y el montón de abajo crece), hilo de granos que salpica, y marco de nogal con columnas de latón.
// Al vaciarse se voltea, la arena resbala hasta el cuello y empieza otra vez sin que se note el corte.
// Capas (cada una es una función):
//   radioEn/tabla -> radio de las ampollas a cada altura y tablas de volumen acumulado (desde el cuello y desde el fondo).
//   crearVidrio   -> las dos ampollas en una sola pieza, con cara trasera y delantera.
//   crearMarco    -> tapas de nogal molduradas, columnas, pies y collarín del cuello.
//   crearArena    -> dos mallas de revolución cuyos vértices se recalculan cada cuadro según cuánta arena queda.
//   crearHilo     -> chorro fino, granos que caen y salpicadura sobre el montón.
export function crearFigura({ THREE, escena, renderer, camara, M }) {
  const MITAD = 1.72, CUELLO = 0.09;
  let semilla = 41;
  const azar = () => ((semilla = (semilla * 1664525 + 1013904223) >>> 0) / 4294967296);

  // Perfil de la ampolla superior (y de 0 en el cuello a MITAD arriba); la de abajo es su espejo.
  const PERFIL = [[CUELLO, 0.0], [0.11, 0.07], [0.3, 0.38], [0.72, 0.9], [0.97, 1.32], [0.92, 1.58], [0.7, MITAD]];
  const curva = new THREE.SplineCurve(PERFIL.map(([r, y]) => new THREE.Vector2(r, y))).getPoints(80);
  const radioEn = (y) => {                       // radio exterior de la ampolla a la altura y (0..MITAD)
    const yy = Math.min(Math.max(y, 0), MITAD);
    for (let i = 1; i < curva.length; i++) if (curva[i].y >= yy) {
      const a = curva[i - 1], b = curva[i], k = (yy - a.y) / Math.max(b.y - a.y, 1e-6);
      return a.x + (b.x - a.x) * k;
    }
    return curva[curva.length - 1].x;
  };
  // Volumen acumulado a una altura dada, para convertir "fracción de arena" en nivel. Arriba se mide desde el cuello;
  // abajo, desde el fondo (el radio es el espejo).
  const tabla = (radioAt) => {
    const T = []; let v = 0;
    for (let i = 0; i <= 120; i++) { const y = (i / 120) * MITAD, r = radioAt(y) * 0.93; if (i) v += Math.PI * r * r * (MITAD / 120); T.push([y, v]); }
    return T;
  };
  const TABLA = tabla(radioEn), TABLA_BAJO = tabla((y) => radioEn(MITAD - y));
  const VTOTAL = TABLA[TABLA.length - 1][1] * 0.78;     // la ampolla se llena hasta el 78 %
  const nivelEn = (T, fraccion) => {                    // altura a la que el volumen acumulado vale fraccion·VTOTAL
    const objetivo = fraccion * VTOTAL;
    for (let i = 1; i < T.length; i++) if (T[i][1] >= objetivo) {
      const [y0, v0] = T[i - 1], [y1, v1] = T[i];
      return y0 + (y1 - y0) * (objetivo - v0) / Math.max(v1 - v0, 1e-6);
    }
    return MITAD;
  };
  const nivelPara = (fraccion) => nivelEn(TABLA, fraccion);
  const nivelBajo = (fraccion) => nivelEn(TABLA_BAJO, fraccion);

  function crearVidrio() {
    const grupo = new THREE.Group();
    const arriba = curva.map((q) => new THREE.Vector2(q.x, q.y));
    const todo = [...arriba.slice().reverse().map((q) => new THREE.Vector2(q.x, -q.y)), ...arriba.slice(1)];
    const material = M.vidrio({ color: 0xdcecff, opacidad: 0.05, brillo: 0.04 });
    for (const [lado, orden] of [[THREE.BackSide, 1], [THREE.FrontSide, 4]]) {
      const m = material.clone(); m.side = lado;
      const malla = new THREE.Mesh(new THREE.LatheGeometry(todo, 96), m);
      malla.renderOrder = orden;
      grupo.add(malla);
    }
    return grupo;
  }

  function crearMarco() {
    const grupo = new THREE.Group();
    const NOGAL = M.madera({ color: 0x7a4426, oscuro: 0x2a1108, eje: [1, 0, 0], barniz: 0.5 }), LATON = M.metal({ color: 0xd9a54e, rugosidad: 0.15, patina: 0 });
    const torneado = (perfil, material, puntos = 160) => new THREE.LatheGeometry(new THREE.SplineCurve(perfil.map((q) => new THREE.Vector2(...q))).getPoints(puntos).map((q) => new THREE.Vector2(Math.max(q.x, 0.0005), q.y)), 96);
    // La tapa de abajo es la de arriba girada: así, al voltearse, el reloj queda idéntico.
    const tapa = torneado([[0, 0], [1.34, 0], [1.38, 0.02], [1.38, 0.06], [1.46, 0.08], [1.55, 0.12], [1.58, 0.18], [1.55, 0.24], [1.47, 0.27], [1.44, 0.3], [1.36, 0.32], [1.1, 0.33], [0, 0.33]]);
    const filete = new THREE.TorusGeometry(1.445, 0.022, 12, 140).rotateX(Math.PI / 2), asiento = torneado([[0.66, 0.0], [0.86, 0.0], [0.88, -0.03], [0.84, -0.07], [0.74, -0.09], [0.68, -0.06]]);
    const columna = [[0.09, 0], [0.1, 0.04], [0.06, 0.08], [0.055, 0.12], [0.1, 0.18], [0.105, 0.24], [0.06, 0.31], [0.05, 0.36], [0.075, 0.4], [0.05, 0.44], [0.05, 0.55], [0.085, 1.0], [0.092, 1.35], [0.09, 1.6]];
    for (const s of [1, -1]) {
      const lado = new THREE.Group();
      for (const [g, m, y] of [[tapa, NOGAL, 0], [filete, LATON, 0.075], [asiento, LATON, 0]]) { const p = new THREE.Mesh(g, m); p.position.y = MITAD + 0.01 + y; lado.add(p); }
      const media = torneado(columna.map(([r, y]) => [r, MITAD + 0.02 - y * (MITAD + 0.02) / 1.6]), LATON);
      for (let k = 0; k < 3; k++) {
        const a = k * Math.PI * 2 / 3 + Math.PI / 6, x = 1.2 * Math.cos(a), z = 1.2 * Math.sin(a), c = new THREE.Mesh(media, LATON);
        c.position.set(s * x, 0, z);
        const pie = new THREE.Mesh(new THREE.SphereGeometry(0.11, 28, 18).scale(1, 0.6, 1), LATON);
        pie.position.set(s * x, MITAD + 0.36, z);
        lado.add(c, pie);
      }
      lado.rotation.z = s > 0 ? 0 : Math.PI;
      grupo.add(lado);
    }
    grupo.add(new THREE.Mesh(torneado([[0.115, -0.1], [0.16, -0.09], [0.17, -0.05], [0.14, -0.025], [0.2, 0], [0.14, 0.025], [0.17, 0.05], [0.16, 0.09], [0.115, 0.1]]), LATON));
    return grupo;
  }

  // ---- Arena ----------------------------------------------------------------------------------------
  const PASOS_PARED = 26, PASOS_SUP = 16, SEGMENTOS = 64, PUNTOS = PASOS_PARED + PASOS_SUP + 1;
  const ARENA = M.solido({ color: 0xc9964a, rugosidad: 1, grano: 0.75, escala: 42 });

  function mallaArena() {
    const pts = []; for (let i = 0; i < PUNTOS; i++) pts.push(new THREE.Vector2(0.1 + i * 0.01, i * 0.01));
    return new THREE.Mesh(new THREE.LatheGeometry(pts, SEGMENTOS), ARENA);
  }
  // Escribe un perfil [r,y] en la malla de revolución (mismo orden que LatheGeometry).
  function escribirPerfil(malla, perfil) {
    const pos = malla.geometry.attributes.position;
    for (let i = 0; i <= SEGMENTOS; i++) {
      const fi = (i / SEGMENTOS) * Math.PI * 2, s = Math.sin(fi), c = Math.cos(fi);
      for (let j = 0; j < PUNTOS; j++) pos.setXYZ(i * PUNTOS + j, perfil[j][0] * s, perfil[j][1], perfil[j][0] * c);
    }
    pos.needsUpdate = true;
    malla.geometry.computeVertexNormals();
  }
  const pared = (y) => radioEn(y) * 0.93;

  // Arriba: la arena asienta en el cuello y su superficie baja en embudo por el centro.
  function perfilArriba(fraccion) {
    const H = Math.max(nivelPara(Math.max(fraccion, 0.0005)), 0.02);
    const hondo = 0.34 * Math.min(1, fraccion * 6) * Math.min(1, (1 - fraccion) * 7);   // llena, la superficie está lisa
    const p = [];
    for (let i = 0; i <= PASOS_PARED; i++) { const y = (i / PASOS_PARED) * H; p.push([i ? pared(y) : 0.0, y]); }
    const r0 = pared(H);
    for (let i = 1; i <= PASOS_SUP; i++) { const k = i / PASOS_SUP; p.push([r0 * (1 - k), H - hondo * k * k * (1 - 0.15 * k)]); }
    return p;
  }
  // Abajo: el montón crece desde el fondo, con pico en el centro mientras cae arena. `h` es la altura sobre el fondo.
  const picoBajo = (f) => 0.46 * (1 - f * 0.6) * Math.min(1, f * 8) * Math.min(1, (1 - f) * 9);
  function perfilAbajo(fraccion) {
    const H = Math.max(nivelBajo(Math.max(fraccion, 0.0005)), 0.02), pico = picoBajo(fraccion);
    const p = [];
    for (let i = 0; i <= PASOS_PARED; i++) { const h = (i / PASOS_PARED) * H; p.push([i ? pared(MITAD - h) : 0.0, -MITAD + 0.06 + h]); }
    const r0 = pared(MITAD - H);
    for (let i = 1; i <= PASOS_SUP; i++) { const k = i / PASOS_SUP; p.push([r0 * (1 - k), -MITAD + 0.06 + H + pico * (1 - Math.pow(1 - k, 1.6))]); }
    return p;
  }

  // Durante el volteo el montón resbala desde el fondo hasta el cuello, siempre pegado a la pared.
  function perfilResbala(k) {
    const a = perfilAbajo(1), b = perfilArriba(1), p = [];
    for (let i = 0; i <= PASOS_PARED; i++) { const y = a[i][1] + (-b[i][1] - a[i][1]) * k; p.push([i ? pared(-y) : 0, y]); }
    const [r, y] = p[PASOS_PARED];
    for (let i = 1; i <= PASOS_SUP; i++) p.push([r * (1 - i / PASOS_SUP), y]);
    return p;
  }
  function crearArena() {
    const arriba = mallaArena(), abajo = mallaArena();
    for (const m of [arriba, abajo]) m.frustumCulled = false;
    return {
      arriba, abajo,
      actualizar(f, resbala) {
        arriba.visible = f < 0.999;
        escribirPerfil(arriba, perfilArriba(1 - f));
        escribirPerfil(abajo, resbala > 0 ? perfilResbala(resbala) : perfilAbajo(f));
      },
    };
  }

  function crearHilo() {
    const grupo = new THREE.Group(), hilo = new THREE.Mesh(new THREE.CylinderGeometry(0.016, 0.022, 1, 12), ARENA);
    grupo.add(hilo);
    const N = 110, base = Array.from({ length: N }, () => [azar(), azar() * 6.28, azar()]);
    const colores = base.flatMap(([, , b]) => [0.75 * (0.5 + b), 0.52 * (0.5 + b), 0.24 * (0.5 + b)]);
    const granos = M.particulas({ posiciones: new Float32Array(N * 3), colores, tamano: 0.032 }), p = granos.geometry.attributes.position;
    granos.frustumCulled = false;
    grupo.add(granos);
    function mover(t, suelo) {
      hilo.scale.y = Math.max(0.01, 0.1 - suelo);
      hilo.position.y = (0.1 + suelo) / 2;
      base.forEach(([f, a, b], i) => {
        const u = (t * (0.9 + 0.5 * b) + f) % 1;
        if (i % 3) p.setXYZ(i, Math.cos(a) * 0.028 * b, 0.05 + (suelo - 0.05) * u * u, Math.sin(a) * 0.028 * b);
        else p.setXYZ(i, Math.cos(a) * u * (0.1 + 0.2 * b), suelo + 0.02 + (0.32 * u * (1 - u) - 0.16 * u * u) * (0.4 + b), Math.sin(a) * u * (0.1 + 0.2 * b));   // rebotan
      });
      p.needsUpdate = true;
    }
    return { grupo, mover };
  }

  const raiz = new THREE.Group();
  const marco = crearMarco(), vidrio = crearVidrio(), arena = crearArena(), hilo = crearHilo();
  raiz.add(arena.arriba, arena.abajo, hilo.grupo, vidrio, marco);
  const halo = M.halo({ color: 0xa06a2c, radio: 3.8, intensidad: 0.42 }), grupo = new THREE.Group();
  grupo.add(halo, raiz);
  grupo.scale.setScalar(1.24);
  escena.add(grupo);

  const CICLO = 18, VACIAR = 14;
  return {
    actualizar(t) {
      const tc = t % CICLO;
      const f = Math.min(tc / VACIAR, 1);
      // Voltear: media vuelta al terminar. Al acabarla, f vuelve a 0 y la figura es exactamente la misma.
      const giro = Math.min(Math.max((tc - VACIAR - 0.6) / (CICLO - VACIAR - 1.4), 0), 1), cae = f > 0.002 && f < 0.998;
      arena.actualizar(f, Math.min(1, Math.max(0, (giro - 0.45) / 0.55)) ** 2);
      hilo.grupo.visible = cae;
      if (cae) hilo.mover(t, -MITAD + 0.06 + nivelBajo(f) + picoBajo(f));
      raiz.rotation.z = Math.PI * giro * giro * (3 - 2 * giro);
      halo.material.uniforms.uT.value = t;
      grupo.rotation.set(0.06, t * 0.15, 0);
    },
  };
}
