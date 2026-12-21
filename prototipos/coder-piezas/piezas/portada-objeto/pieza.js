// Portada con figura 3D de la biblioteca (escena de tres/escena.js). La figura se agarra y se gira con el
// puntero: el giro tiene inercia que se amortigua y, al soltar, vuelve sola a girar despacio.

// Lógica de arrastre pura (sin DOM, para probarla en Node). Las coordenadas son píxeles de pantalla.
function crearArrastre(opciones) {
  var o = opciones || {};
  var amortiguacion = o.amortiguacion === undefined ? 3.2 : o.amortiguacion;   // 1/s con que decae la inercia
  var sensibilidad = o.sensibilidad === undefined ? 0.008 : o.sensibilidad;    // rad por píxel
  var giroBase = o.giroBase === undefined ? 0.12 : o.giroBase;                 // rad/s al soltar
  var VMAX = 14;                                                               // rad/s: tope de la inercia
  var activo = false, ult = { x: 0, y: 0 }, pend = { x: 0, y: 0 };
  var rotX = 0, rotY = 0, vX = 0, vY = 0;
  function tope(v, m) { return Math.max(-m, Math.min(m, v)); }
  return {
    bajar: function (x, y) { activo = true; ult = { x: x, y: y }; pend = { x: 0, y: 0 }; vX = 0; vY = 0; },
    mover: function (x, y) {
      if (!activo) return;
      pend.x += x - ult.x; pend.y += y - ult.y; ult = { x: x, y: y };
    },
    soltar: function () { activo = false; pend = { x: 0, y: 0 }; },
    velocidad: function () { return Math.hypot(vX, vY); },
    paso: function (dt) {
      if (activo) {
        var dY = pend.x * sensibilidad, dX = pend.y * sensibilidad;
        pend = { x: 0, y: 0 };
        rotY += dY; rotX = tope(rotX + dX, 0.7);
        if (dt > 0) {   // con el dedo quieto la velocidad cae a 0 enseguida: sin inercia fantasma al soltar
          vY = dY === 0 ? vY * 0.25 : 0.6 * vY + 0.4 * tope(dY / dt, VMAX);
          vX = dX === 0 ? vX * 0.25 : 0.6 * vX + 0.4 * tope(dX / dt, VMAX);
        }
      } else {
        var f = Math.exp(-amortiguacion * dt);
        rotY += vY * dt + giroBase * dt; rotX += vX * dt;
        vY *= f; vX *= f;
        rotX *= Math.exp(-1.2 * dt);   // la inclinación vuelve sola a cero
        if (Math.abs(vX) < 1e-4) vX = 0;
        if (Math.abs(vY) < 1e-4) vY = 0;
      }
      return { rotX: rotX, rotY: rotY };
    }
  };
}

if (typeof module !== "undefined") module.exports = { crearArrastre: crearArrastre };

if (typeof DARK !== "undefined") {
  DARK.piezas = DARK.piezas || {};
  DARK.piezas["portada-objeto"] = (function () {
    // Cuánto se escala cada base para que quepa en la portada (las bases miden distinto).
    var ESCALAS = { estrella: 0.8, planeta: 0.9, agujero_negro: 0.7, nebulosa: 0.75 };

    function palabras(raiz) {
      var indice = 0;
      Array.prototype.forEach.call(raiz.querySelectorAll(".objeto-linea"), function (linea) {
        var ps = linea.textContent.trim().split(/\s+/);
        linea.textContent = "";
        ps.forEach(function (texto, k) {
          var span = document.createElement("span");
          span.className = "objeto-palabra";
          span.setAttribute("data-vida", "aparecer");
          span.style.setProperty("--i", String(indice++));
          span.textContent = texto;
          linea.appendChild(span);
          if (k < ps.length - 1) linea.appendChild(document.createTextNode(" "));
        });
      });
      raiz.querySelector(".objeto-bajada").style.setProperty("--i", String(indice));
    }

    function conRespaldo(raiz, base) {
      raiz.classList.add("sin-webgl");
      var img = new Image();   // la captura de la figura, si existe; si no, queda el resplandor del CSS
      img.alt = "";
      img.onload = function () { raiz.querySelector(".objeto-respaldo").appendChild(img); };
      img.src = "arte/" + base + ".png";
    }

    return {
      iniciar: function (raiz, dir) {
        palabras(raiz);
        var lienzo = raiz.querySelector(".objeto-lienzo"), base = lienzo.getAttribute("data-figura");
        if (!window.DARK_TRES || !DARK.vida.hayWebGL()) return conRespaldo(raiz, base);
        var escena;
        try {
          escena = DARK_TRES.crearEscenaFigura({ canvas: lienzo, base: base, colorEstrellas: dir.figura,
                                                 exposicion: 0.6, fuerzaBloom: 0.25 });
        } catch (e) { return conRespaldo(raiz, base); }

        var arrastre = crearArrastre({ amortiguacion: 3.2 });
        function posicion(e) { return e; }
        lienzo.addEventListener("pointerdown", function (e) {
          if (e.pointerType === "mouse" && e.button !== 0) return;
          try { lienzo.setPointerCapture(e.pointerId); } catch (_) {}
          arrastre.bajar(e.clientX, e.clientY);
        });
        lienzo.addEventListener("pointermove", function (e) { arrastre.mover(e.clientX, e.clientY); });
        ["pointerup", "pointercancel", "lostpointercapture"].forEach(function (nombre) {
          lienzo.addEventListener(nombre, function () { arrastre.soltar(); });
        });
        window.addEventListener("blur", function () { arrastre.soltar(); });

        var escala = ESCALAS[base] || 0.85, previo = null, simulado = 0;
        function colocar() {
          var w = lienzo.clientWidth, h = lienzo.clientHeight;
          if (!w || !h) return false;
          escena.tamano(w, h, Math.min(window.devicePixelRatio || 1, 1.25));
          // La figura se queda en el origen y se desplaza la imagen (setViewOffset): sin deformar los billboards.
          if (w / h >= 1.2) { escena.desplazar(w * 0.23, 0); escena.escalar(escala); }
          else { escena.desplazar(0, 0); escena.escalar(escala * 0.55); }
          return true;
        }
        function cuadro(t) {
          if (!colocar()) return;
          var dt = previo === null ? 0.016 : Math.max(0, Math.min(t - previo, 0.1));
          previo = t;
          var modo = DARK.vida.modo;
          if (modo === "normal") {
            var r = arrastre.paso(dt);
            escena.grupo.rotation.set(r.rotX, r.rotY, 0);
            escena.avanzar(t, dt);
          } else {   // captura y reducido: el instante manda, sin arrastre ni giro propio
            while (simulado + 1 / 30 < t) { simulado += 1 / 30; escena.avanzar(simulado, 1 / 30); }
            escena.avanzar(t, 1 / 30);
          }
          escena.dibujar();
        }
        DARK.vida.bucle(raiz, cuadro);
      }
    };
  })();
}
