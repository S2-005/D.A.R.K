// Parte cada línea del titular en palabras que aparecen escalonadas (retardo por --i) y pinta detrás un arte
// de luz tenue. La sección trae data-disposicion (dónde va el texto) y data-arte (qué se pinta); el arte se ancla
// en el hueco que deja la disposición. Todo el arte usa solo --figura, con poca opacidad: la tipografía manda.
DARK.piezas = DARK.piezas || {};
DARK.piezas["portada-tipografica"] = (function () {
  function rgba(hex, a) {
    var v = [1, 3, 5].map(function (i) { return parseInt(hex.slice(i, i + 2), 16); });
    return "rgba(" + v[0] + "," + v[1] + "," + v[2] + "," + Math.max(0, Math.min(1, a)) + ")";
  }
  function fract(x) { return x - Math.floor(x); }
  function semilla(s) { return function () { s = (s * 16807) % 2147483647; return s / 2147483647; }; }

  // Ancla del arte (fracción del ancho y del alto) y su escala, según dónde deja hueco el texto.
  var ANCLAS = {
    esquinas: { x: 0.88, y: 0.52, e: 1 },
    centro: { x: 0.5, y: 0.5, e: 0.8 },
    partida: { x: 0.74, y: 0.5, e: 0.8 },
    escalera: { x: 0.82, y: 0.4, e: 0.9 },
    pie: { x: 0.7, y: 0.3, e: 0.8 }
  };

  // Arcos de luz grandes que giran muy despacio; un punto los recorre y un destello con cola pasa por dos anillos.
  function arcos(ctx, w, h, dir, t, a) {
    var cx = w * a.x, cy = h * a.y, R = Math.max(h * 0.95, w * 0.42) * a.e;
    var halo = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.8);
    halo.addColorStop(0, rgba(dir.figura, 0.1 * (1 + 0.15 * Math.sin(t * 1.05)))); halo.addColorStop(1, rgba(dir.figura, 0));
    ctx.fillStyle = halo; ctx.fillRect(0, 0, w, h);
    var azar = semilla(5);
    for (var i = 0; i < 10; i++) {
      var r = R * (0.2 + i * 0.09), a0 = azar() * Math.PI * 2, largo = 1.4 + azar() * 3.2;
      var alfa = 0.08 + azar() * 0.18, u0 = azar(), sentido = i % 2 ? 1 : -1;
      var ini = a0 + sentido * t * (0.015 + 0.009 * (i % 4));
      ctx.beginPath(); ctx.arc(cx, cy, r, ini, ini + largo);
      ctx.strokeStyle = rgba(dir.figura, alfa); ctx.lineWidth = 1; ctx.stroke();
      var u = fract(t * (0.04 + 0.008 * (i % 3)) + u0), ang = ini + largo * u;
      ctx.save(); ctx.shadowColor = rgba(dir.figura, 0.8); ctx.shadowBlur = 8;
      ctx.beginPath(); ctx.arc(cx + Math.cos(ang) * r, cy + Math.sin(ang) * r, 2, 0, Math.PI * 2);
      ctx.fillStyle = rgba(dir.figura, 0.7 * Math.sin(u * Math.PI)); ctx.fill(); ctx.restore();
      if (i === 3 || i === 7) {
        var g = t * (Math.PI * 2 / (i === 3 ? 11 : 15)) + i;
        ctx.save(); ctx.lineWidth = 2; ctx.shadowColor = rgba(dir.figura, 0.7); ctx.shadowBlur = 8;
        for (var k = 0; k < 14; k++) {
          ctx.strokeStyle = rgba(dir.figura, 0.55 * (1 - k / 14));
          ctx.beginPath(); ctx.arc(cx, cy, r, g - (k + 1) * 0.035, g - k * 0.035); ctx.stroke();
        }
        ctx.restore();
      }
    }
  }

  // Líneas horizontales que ondulan como un mapa de relieve; más altas y visibles cerca del ancla. Por tres de
  // ellas corre una luz.
  function ondas(ctx, w, h, dir, t, a) {
    var n = 24, ay = h * a.y, ax = w * a.x;
    for (var i = 0; i < n; i++) {
      var y0 = h * (0.06 + 0.88 * i / (n - 1)), d = (y0 - ay) / h, peso = Math.exp(-d * d * 7);
      var amp = 5 + 42 * peso * a.e;
      ctx.beginPath();
      for (var x = 0; x <= w + 10; x += 10) {
        var dx = (x - ax) / w, foco = 0.35 + 0.65 * Math.exp(-dx * dx * 5);
        var y = y0 + amp * foco * Math.sin(x * 0.006 + i * 0.7 + t * 0.32) + amp * 0.35 * Math.sin(x * 0.013 - t * 0.21 + i);
        if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = rgba(dir.figura, 0.05 + 0.17 * peso); ctx.lineWidth = 1; ctx.stroke();
      if (i % 8 === 4) {
        var px = fract(t * 0.045 + i * 0.29) * (w + 400) - 200;
        var luz = ctx.createLinearGradient(px - 180, 0, px + 180, 0);
        luz.addColorStop(0, rgba(dir.figura, 0)); luz.addColorStop(0.5, rgba(dir.figura, 0.75)); luz.addColorStop(1, rgba(dir.figura, 0));
        ctx.save(); ctx.strokeStyle = luz; ctx.lineWidth = 1.6; ctx.shadowColor = rgba(dir.figura, 0.6); ctx.shadowBlur = 6;
        ctx.stroke(); ctx.restore();
      }
    }
  }

  // Retícula fina de puntos; una luz la recorre despacio alrededor del ancla y los puntos cercanos se encienden
  // y se vuelven cruces.
  function rejilla(ctx, w, h, dir, t, a) {
    var paso = 34, lx = w * a.x + w * 0.2 * Math.sin(t * 0.21), ly = h * a.y + h * 0.22 * Math.sin(t * 0.17 + 1);
    var R = Math.min(w, h) * 0.42 * a.e;
    var halo = ctx.createRadialGradient(lx, ly, 0, lx, ly, R);
    halo.addColorStop(0, rgba(dir.figura, 0.07)); halo.addColorStop(1, rgba(dir.figura, 0));
    ctx.fillStyle = halo; ctx.fillRect(0, 0, w, h);
    for (var y = paso / 2; y < h; y += paso) {
      for (var x = paso / 2; x < w; x += paso) {
        var d = Math.hypot(x - lx, y - ly), k = Math.max(0, 1 - d / R);
        ctx.fillStyle = ctx.strokeStyle = rgba(dir.figura, 0.08 + 0.5 * k * k);
        if (k > 0.4) {
          var s = 2 + 3 * k;
          ctx.lineWidth = 1; ctx.beginPath();
          ctx.moveTo(x - s, y); ctx.lineTo(x + s, y); ctx.moveTo(x, y - s); ctx.lineTo(x, y + s); ctx.stroke();
        } else {
          ctx.fillRect(x - 0.6, y - 0.6, 1.2, 1.2);
        }
      }
    }
  }

  // Puntos dispersos alrededor del ancla que derivan despacio; los cercanos se unen con líneas que se encienden
  // y se apagan cada una a su ritmo.
  var CONSTELACION = (function () {
    var azar = semilla(11), puntos = [];
    for (var i = 0; i < 72; i++) {
      var g1 = (azar() + azar() + azar()) / 3 - 0.5, g2 = (azar() + azar() + azar()) / 3 - 0.5;
      puntos.push({ x: g1 * 2.1, y: g2 * 2.1, f: azar() * 6.28, v: 0.08 + azar() * 0.1 });
    }
    return puntos;
  })();
  function constelacion(ctx, w, h, dir, t, a) {
    var ex = w * 0.55 * a.e, ey = h * 0.65 * a.e, lim = 150, p = [];
    CONSTELACION.forEach(function (q) {
      p.push({ x: w * a.x + q.x * ex + 16 * Math.sin(t * q.v + q.f), y: h * a.y + q.y * ey + 12 * Math.cos(t * q.v * 0.8 + q.f), f: q.f });
    });
    ctx.lineWidth = 1;
    for (var i = 0; i < p.length; i++) {
      for (var j = i + 1; j < p.length; j++) {
        var d = Math.hypot(p[i].x - p[j].x, p[i].y - p[j].y);
        if (d > lim) continue;
        var latido = Math.max(0, Math.sin(t * 0.45 + (i * 7 + j * 13) % 17));
        ctx.strokeStyle = rgba(dir.figura, (1 - d / lim) * (0.05 + 0.22 * latido));
        ctx.beginPath(); ctx.moveTo(p[i].x, p[i].y); ctx.lineTo(p[j].x, p[j].y); ctx.stroke();
      }
    }
    p.forEach(function (q, i) {
      ctx.fillStyle = rgba(dir.figura, 0.3 + 0.35 * Math.max(0, Math.sin(t * 0.7 + q.f)));
      ctx.beginPath(); ctx.arc(q.x, q.y, i % 9 === 0 ? 2.2 : 1.3, 0, Math.PI * 2); ctx.fill();
    });
  }

  // Sin dibujo: un grano fijo que respira (solo cambia su opacidad, muy poco) y una mancha de luz grande que se
  // desplaza despacio. El grano se pinta una vez por color y se reutiliza.
  var granos = {};
  function grano(ctx, w, h, dir, t, a) {
    if (!granos[dir.figura]) {
      var tesela = document.createElement("canvas"); tesela.width = tesela.height = 180;
      var c = tesela.getContext("2d"), azar = semilla(23);
      for (var n = 0; n < 180 * 180 * 0.32; n++) {
        c.fillStyle = rgba(dir.figura, 0.25 + azar() * 0.75);
        c.fillRect(Math.floor(azar() * 180), Math.floor(azar() * 180), 1, 1);
      }
      granos[dir.figura] = tesela;
    }
    var lx = w * a.x + w * 0.22 * Math.sin(t * 0.19), ly = h * a.y + h * 0.18 * Math.cos(t * 0.15), R = Math.max(w, h) * 0.42 * a.e;
    var luz = ctx.createRadialGradient(lx, ly, 0, lx, ly, R);
    luz.addColorStop(0, rgba(dir.figura, 0.2)); luz.addColorStop(0.45, rgba(dir.figura, 0.06)); luz.addColorStop(1, rgba(dir.figura, 0));
    ctx.fillStyle = luz; ctx.fillRect(0, 0, w, h);
    ctx.save();
    ctx.globalAlpha = 0.055 * (1 + 0.15 * Math.sin(t * 1.1));
    ctx.fillStyle = ctx.createPattern(granos[dir.figura], "repeat"); ctx.fillRect(0, 0, w, h);
    ctx.restore();
  }

  // Sin forma: un brillo grande de fondo que late con ritmo de corazón (dos golpes y pausa). Cada golpe sube
  // rápido y se apaga despacio; el brillo crece un poco con él.
  function golpe(edad) { return edad < 0 ? 0 : edad < 0.08 ? edad / 0.08 : Math.exp(-(edad - 0.08) * 4); }
  function palpitacion(ctx, w, h, dir, t, a) {
    // +0,28 s: que el instante 0 no caiga en la pausa entre latidos (la página abre ya latiendo).
    var periodo = 1.7, fase = (t + 0.28) % periodo, b = 0;
    [0, 0.28].forEach(function (desfase, k) {
      var edad = fase - desfase * periodo;
      if (edad < 0) edad += periodo;   // el golpe del ciclo anterior aún se está apagando
      b += golpe(edad) * (k ? 0.65 : 1);
    });
    b = Math.min(1, b);
    var cx = w * a.x, cy = h * a.y, R = Math.max(w, h) * 0.5 * a.e * (1 + 0.05 * b);
    var luz = ctx.createRadialGradient(cx, cy, 0, cx, cy, R);
    luz.addColorStop(0, rgba(dir.figura, 0.08 + 0.13 * b));
    luz.addColorStop(0.4, rgba(dir.figura, 0.03 + 0.03 * b));
    luz.addColorStop(1, rgba(dir.figura, 0));
    ctx.fillStyle = luz; ctx.fillRect(0, 0, w, h);
  }

  var ARTES = { arcos: arcos, ondas: ondas, rejilla: rejilla, constelacion: constelacion, grano: grano, palpitacion: palpitacion };

  function pintar(lienzo, raiz, dir, t) {
    var w = raiz.clientWidth, h = raiz.clientHeight, dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (!w || !h) return;
    var pw = Math.round(w * dpr), ph = Math.round(h * dpr);
    if (lienzo.width !== pw || lienzo.height !== ph) { lienzo.width = pw; lienzo.height = ph; }
    var ctx = lienzo.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    var ancla = ANCLAS[raiz.getAttribute("data-disposicion")] || ANCLAS.esquinas;
    if (w <= 700) ancla = { x: 0.7, y: 0.32, e: ancla.e * 0.9 };   // en móvil el texto ocupa el ancho: arte arriba
    (ARTES[raiz.getAttribute("data-arte")] || arcos)(ctx, w, h, dir, t, ancla);
  }

  return {
    iniciar: function (raiz, dir) {
      var lienzo = document.createElement("canvas");
      lienzo.className = "portada-arte"; lienzo.setAttribute("aria-hidden", "true");
      raiz.insertBefore(lienzo, raiz.firstChild);
      DARK.vida.vivo(raiz, function (t) { pintar(lienzo, raiz, dir, t); });

      var escalera = raiz.getAttribute("data-disposicion") === "escalera", indice = 0;
      Array.prototype.forEach.call(raiz.querySelectorAll(".portada-linea"), function (linea) {
        var palabras = linea.textContent.trim().split(/\s+/);
        linea.textContent = "";
        palabras.forEach(function (texto, k) {
          var span = document.createElement("span");
          span.className = "portada-palabra";
          span.setAttribute("data-vida", "aparecer");
          span.style.setProperty("--i", String(indice));
          if (escalera) span.style.setProperty("--peldano", String(indice));   // cada palabra, un peldaño más
          indice++;
          span.textContent = texto;
          linea.appendChild(span);
          if (k < palabras.length - 1) linea.appendChild(document.createTextNode(" "));
        });
      });
      raiz.querySelector(".portada-bajada").style.setProperty("--i", String(indice));
    }
  };
})();
