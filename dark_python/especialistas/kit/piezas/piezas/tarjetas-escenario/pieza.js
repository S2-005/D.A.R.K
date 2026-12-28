// Arte procedural de cada tarjeta (canvas, solo --figura sobre --fondo y grano fino) con vida sutil
// por DARK.vida.vivo (solo se repinta mientras la tarjeta se ve) y apertura del detalle con
// DARK.vida.abrirPanel. Tres composiciones: arcos de luz, eclipse y paisaje.
DARK.piezas = DARK.piezas || {};
DARK.piezas["tarjetas-escenario"] = (function () {
  function semilla(n) {
    return function () {
      n |= 0; n = (n + 0x6D2B79F5) | 0;
      var t = Math.imul(n ^ (n >>> 15), 1 | n);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function rgba(hex, a) {
    var v = [1, 3, 5].map(function (i) { return parseInt(hex.slice(i, i + 2), 16); });
    return "rgba(" + v[0] + "," + v[1] + "," + v[2] + "," + a + ")";
  }

  function fondo(ctx, w, h, dir) {
    ctx.fillStyle = dir.fondo; ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = rgba(dir.figura, 0.07); ctx.fillRect(0, 0, w, h);
  }

  function fract(x) { return x - Math.floor(x); }

  // Arcos concéntricos que giran muy despacio; un punto de luz recorre cada arco y el halo respira.
  function arcos(ctx, w, h, dir, azar, t) {
    var cx = w * 0.7, cy = h * 0.4, R = Math.min(w * 0.55, h * 0.8);
    var halo = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.9);
    halo.addColorStop(0, rgba(dir.figura, 0.26 * (1 + 0.12 * Math.sin(t * 1.05)))); halo.addColorStop(1, rgba(dir.figura, 0));
    ctx.fillStyle = halo; ctx.fillRect(0, 0, w, h);
    for (var i = 0; i < 11; i++) {
      var r = R * (0.16 + i * 0.075), a0 = azar() * Math.PI * 2, largo = 1.1 + azar() * 3.6;
      var alfa = 0.16 + azar() * 0.6, u0 = azar(), sentido = i % 2 ? 1 : -1;
      var ini = a0 + sentido * t * (0.02 + 0.012 * (i % 4));
      ctx.beginPath(); ctx.arc(cx, cy, r, ini, ini + largo);
      ctx.strokeStyle = rgba(dir.figura, alfa); ctx.lineWidth = 1 + (i % 3) * 0.8; ctx.stroke();
      var u = fract(t * (0.045 + 0.01 * (i % 3)) + u0), ang = ini + largo * u;
      ctx.save();
      var luz = dir.acento || dir.figura;
      ctx.shadowColor = rgba(luz, 0.9); ctx.shadowBlur = 10;
      ctx.beginPath(); ctx.arc(cx + Math.cos(ang) * r, cy + Math.sin(ang) * r, 2.4, 0, Math.PI * 2);
      ctx.fillStyle = rgba(luz, 0.95 * Math.sin(u * Math.PI)); ctx.fill();
      ctx.restore();
    }
  }

  // Eclipse: un destello recorre el anillo (como el reflejo del teléfono) y el halo respira.
  function eclipse(ctx, w, h, dir, azar, t) {
    var cx = w * 0.7, cy = h * 0.42, r = Math.min(w * 0.2, h * 0.27);
    var halo = ctx.createRadialGradient(cx, cy, r * 0.8, cx, cy, r * 3);
    halo.addColorStop(0, rgba(dir.figura, 0.34 * (1 + 0.1 * Math.sin(t * 1.0)))); halo.addColorStop(1, rgba(dir.figura, 0));
    ctx.fillStyle = halo; ctx.fillRect(0, 0, w, h);
    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2);   // el disco oscuro tapa el centro del halo
    ctx.fillStyle = dir.fondo; ctx.fill();
    ctx.save();
    var luz = dir.acento || dir.figura;
    ctx.shadowColor = rgba(luz, 0.9); ctx.shadowBlur = r * 0.35;
    ctx.strokeStyle = rgba(dir.figura, 0.55); ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.stroke();
    var g = t * (Math.PI * 2 / 9);                          // cabeza del destello, con cola que se apaga
    ctx.lineWidth = 4;
    for (var k = 0; k < 16; k++) {
      ctx.strokeStyle = rgba(luz, 0.95 * (1 - k / 16));
      ctx.beginPath(); ctx.arc(cx, cy, r, g - (k + 1) * 0.05, g - k * 0.05); ctx.stroke();
    }
    ctx.restore();
    [1.5, 2.1].forEach(function (m, i) {
      ctx.beginPath(); ctx.arc(cx, cy, r * m, 0, Math.PI * 2);
      ctx.strokeStyle = rgba(dir.figura, 0.13 - i * 0.05); ctx.lineWidth = 1; ctx.stroke();
    });
  }

  // Líneas de paisaje cuyas ondas derivan despacio; se desvanecen hacia la zona del texto (abajo-izquierda).
  function paisaje(ctx, w, h, dir, azar, t) {
    var n = 30;
    for (var i = 0; i < n; i++) {
      var prof = i / (n - 1), base = h * (0.03 + prof * 0.30), amp = 5 + prof * h * 0.05, fase = azar() * 6;
      var f1 = 0.004 + azar() * 0.003, f2 = 0.011 + azar() * 0.006, d = t * (0.06 + prof * 0.12);
      var ys = [];
      for (var x = 0; x <= w; x += 6) {
        ys.push(base + Math.sin(x * f1 + fase + d) * amp + Math.sin(x * f2 + fase * 2 - d * 1.3) * amp * 0.35);
      }
      ctx.beginPath(); ctx.moveTo(0, ys[0]);
      ys.forEach(function (y, k) { ctx.lineTo(k * 6, y); });
      ctx.lineTo(w, h); ctx.lineTo(0, h); ctx.closePath();
      ctx.save(); ctx.clip(); fondo(ctx, w, h, dir); ctx.restore();   // tapa lo de detrás
      ctx.beginPath(); ctx.moveTo(0, ys[0]);
      ys.forEach(function (y, k) { ctx.lineTo(k * 6, y); });
      var alfa = 0.12 + prof * 0.7, gr = ctx.createLinearGradient(0, 0, w, 0);
      gr.addColorStop(0, rgba(dir.figura, alfa * 0.25)); gr.addColorStop(0.5, rgba(dir.figura, alfa * 0.6)); gr.addColorStop(0.75, rgba(dir.figura, alfa));
      ctx.strokeStyle = gr; ctx.lineWidth = 1; ctx.stroke();
    }
  }

  // El grano es una baldosa de ruido que se genera una sola vez (por color) y se reutiliza: repintarlo con
  // ruido nuevo en cada cuadro costaba más que el arte entero. El patrón se guarda en el propio lienzo.
  var BALDOSAS = {};
  function grano(ctx, w, h, dir) {
    var lienzo = ctx.canvas;
    if (!lienzo._grano || lienzo._granoColor !== dir.figura) {
      var t = BALDOSAS[dir.figura];
      if (!t) {
        t = BALDOSAS[dir.figura] = document.createElement("canvas"); t.width = t.height = 128;
        var c = t.getContext("2d"), im = c.createImageData(128, 128), azar = semilla(7);
        var v = [1, 3, 5].map(function (i) { return parseInt(dir.figura.slice(i, i + 2), 16); });
        for (var i = 0; i < im.data.length; i += 4) {
          im.data[i] = v[0]; im.data[i + 1] = v[1]; im.data[i + 2] = v[2]; im.data[i + 3] = azar() * 26;
        }
        c.putImageData(im, 0, 0);
      }
      lienzo._grano = ctx.createPattern(t, "repeat"); lienzo._granoColor = dir.figura;
    }
    ctx.fillStyle = lienzo._grano; ctx.fillRect(0, 0, w, h);
  }

  // Sólido: solo el color de la figura sobre el fondo (más el grano). Neutro: sirve para cualquier tema.
  function solido() {}

  // Franjas diagonales de color sólido que se desplazan muy despacio: sin degradados ni nada «cósmico».
  function franjas(ctx, w, h, dir, azar, t) {
    var ancho = Math.max(40, w / 14), paso = ancho * 2, desp = (t * 6) % paso;
    ctx.save(); ctx.globalAlpha = 0.16; ctx.fillStyle = dir.acento || dir.figura;
    for (var x = -h - paso + desp; x < w + h; x += paso) {
      ctx.beginPath(); ctx.moveTo(x, h); ctx.lineTo(x + ancho, h); ctx.lineTo(x + ancho + h, 0); ctx.lineTo(x + h, 0); ctx.closePath(); ctx.fill();
    }
    ctx.restore();
  }

  // Los tres primeros son escenas abstractas de aire espacial (órbitas, eclipse, relieve): solo para temas que las pidan.
  var ARTES = { solido: solido, franjas: franjas, arcos: arcos, eclipse: eclipse, paisaje: paisaje };

  function dibujar(tarjeta, dir, t) {
    var lienzo = tarjeta.querySelector("canvas"), ctx = lienzo.getContext("2d");
    var w = tarjeta.clientWidth, h = tarjeta.clientHeight, dpr = Math.min(window.devicePixelRatio || 1, 1.25);
    if (!w || !h) return;
    var pw = Math.round(w * dpr), ph = Math.round(h * dpr);
    if (lienzo.width !== pw || lienzo.height !== ph) { lienzo.width = pw; lienzo.height = ph; }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var nombre = tarjeta.getAttribute("data-arte"), i = Array.prototype.indexOf.call(tarjeta.parentNode.children, tarjeta);
    fondo(ctx, w, h, dir);
    (ARTES[nombre] || solido)(ctx, w, h, dir, semilla(11 + i * 97), t);
    grano(ctx, w, h, dir);
  }

  // Medio ancho (unidades) de cada base y escala con que cabe entera en la tarjeta (se ve completa, sin recortes).
  var EXTENSION = { estrella: 3.6, planeta: 3.0, agujero_negro: 4.5, nebulosa: 4.6 };
  var ESCALAS = { estrella: 0.8, planeta: 1.0, agujero_negro: 0.85, nebulosa: 0.9 };

  // Figura de la biblioteca como arte de la tarjeta: una escena por tarjeta, creada al verse por primera vez
  // y pausada fuera de pantalla (DARK.vida.bucle solo llama mientras la tarjeta es visible).
  function conFigura(tarjeta, dir, base) {
    var lienzo = tarjeta.querySelector("canvas"), escena = null, previo = null, simulado = 0, fallo = false;
    function sinWebgl() {
      fallo = true;
      tarjeta.classList.add("sin-webgl");
      var img = new Image(); img.alt = "";
      img.onload = function () { tarjeta.querySelector(".tarjeta-respaldo").appendChild(img); };
      img.src = "arte/" + base + ".png";
    }
    if (!window.DARK_TRES || !DARK.vida.hayWebGL()) return sinWebgl();
    DARK.vida.bucle(tarjeta, function (t) {
      if (fallo) return;
      var r = tarjeta.getBoundingClientRect();
      if (r.bottom < 0 || r.top > window.innerHeight) return;
      if (!escena) {
        try { escena = DARK_TRES.crearEscenaFigura({ canvas: lienzo, base: base, exposicion: 0.6, fuerzaBloom: 0.25 }); }
        catch (e) { return sinWebgl(); }
      }
      var w = tarjeta.clientWidth, h = tarjeta.clientHeight;
      if (!w || !h) return;
      escena.tamano(w, h, Math.min(window.devicePixelRatio || 1, 1.25));
      var aspecto = w / h, ancho = 4.2 * aspecto, ext = EXTENSION[base] || 4;   // medio ancho visible a la distancia de la figura
      var k = Math.min(ESCALAS[base] || 0.85, 0.9 * ancho / ext);
      if (window.innerWidth > 700) {                              // escritorio: en la mitad derecha, el texto a la izquierda (CSS: 46 %)
        // Radio en píxeles = ext·k/ancho · w/2; con k ≤ 0,42·ancho/ext no pasa de 0,21·w y,
        // centrada al 73 % del ancho, nunca entra en la columna del texto.
        k = Math.min(k, 0.42 * ancho / ext);
        escena.desplazar(w * 0.23, 0);
      } else {                                                      // estrecha: en un cuadro reservado arriba (padding del CSS), el texto abajo
        var zona = Math.min(0.8 * w, h * 0.6);
        k = Math.min(k, 0.78 * 4.2 * (zona / h) / (ext * 0.8));
        escena.desplazar(0, -(h / 2 - zona / 2));
      }
      escena.escalar(k);
      var dt = previo === null ? 0.016 : Math.max(0, Math.min(t - previo, 0.1));
      previo = t;
      escena.grupo.rotation.y = t * 0.1;
      if (DARK.vida.modo === "normal") escena.avanzar(t, dt);
      else { while (simulado + 1 / 30 < t) { simulado += 1 / 30; escena.avanzar(simulado, 1 / 30); } escena.avanzar(t, 1 / 30); }
      escena.dibujar();
    });
  }

  return {
    iniciar: function (raiz, dir) {
      Array.prototype.forEach.call(raiz.querySelectorAll(".tarjeta"), function (tarjeta) {
        var boton = tarjeta.querySelector(".tarjeta-boton"), panel = tarjeta.querySelector(".tarjeta-panel");
        var rotulo = boton ? boton.textContent : "";
        if (boton && panel) boton.addEventListener("click", function () {
          var abrir = boton.getAttribute("aria-expanded") !== "true";
          boton.setAttribute("aria-expanded", abrir ? "true" : "false");
          boton.textContent = abrir ? "Cerrar" : rotulo;
          DARK.vida.abrirPanel(panel, abrir);
        });
        var figura = tarjeta.getAttribute("data-figura");
        if (figura) return conFigura(tarjeta, dir, figura);
        var tUltimo = 0;
        DARK.vida.vivo(tarjeta, function (t) { tUltimo = t; dibujar(tarjeta, dir, t); });
        if (window.ResizeObserver) {   // si la tarjeta cambia de tamaño (p. ej. abre el detalle), repinta en el último instante
          var ultimo = tarjeta.clientWidth + "x" + tarjeta.clientHeight;
          new ResizeObserver(function () {
            var ahora = tarjeta.clientWidth + "x" + tarjeta.clientHeight;
            if (ahora !== ultimo) { ultimo = ahora; dibujar(tarjeta, dir, tUltimo); }
          }).observe(tarjeta);
        }
      });
    }
  };
})();
