// Galería horizontal: el scroll vertical de la sección fija desplaza la pista en horizontal. Cada panel
// monta su escena 3D solo cuando entra en pantalla y solo se pinta mientras se ve.
DARK.piezas = DARK.piezas || {};
DARK.piezas["galeria-horizontal"] = (function () {
  var ESCALAS = { estrella: 0.85, planeta: 0.95, agujero_negro: 0.9, nebulosa: 0.9 };

  return {
    iniciar: function (raiz, dir) {
      var escena = raiz.querySelector(".galeria-escena"), pista = raiz.querySelector(".galeria-pista");
      var barra = raiz.querySelector(".galeria-progreso i");
      var paneles = Array.prototype.slice.call(raiz.querySelectorAll(".galeria-panel"));
      var con3d = !!window.DARK_TRES && DARK.vida.hayWebGL();
      var previo = null, simulado = 0;
      if (!con3d) paneles.forEach(function (p) { p.classList.add("sin-webgl"); });

      function crearEscena(panel) {
        var base = panel.getAttribute("data-figura");
        if (!con3d || !base) return;
        try {
          panel.escena = DARK_TRES.crearEscenaFigura({ canvas: panel.querySelector("canvas"), base: base,
                                                       exposicion: 0.6, fuerzaBloom: 0.25 });
          panel.escena.escalar(ESCALAS[base] || 0.85);
        } catch (e) { panel.classList.add("sin-webgl"); }
      }

      // La altura de la sección (= recorrido horizontal + una pantalla) hace falta ya al iniciar:
      // en captura la página salta a ?avance= justo después.
      function medir() {
        var apilada = window.innerWidth < 700 || DARK.vida.modo === "reducido";
        raiz.classList.toggle("apilada", apilada);
        if (apilada) raiz.style.height = "";
        else raiz.style.height = (Math.max(0, pista.scrollWidth - window.innerWidth) + window.innerHeight) + "px";
        return apilada;
      }
      medir();
      window.addEventListener("resize", medir);

      function cuadro(t) {
        var apilada = medir();
        var dt = previo === null ? 0.016 : Math.max(0, Math.min(t - previo, 0.1));
        previo = t;
        var progreso = 0;
        if (apilada) { pista.style.transform = ""; }
        else {
          var recorrido = Math.max(0, pista.scrollWidth - window.innerWidth);
          var alto = raiz.offsetHeight - window.innerHeight;
          var arriba = raiz.getBoundingClientRect().top;
          progreso = alto > 0 ? Math.max(0, Math.min(1, -arriba / alto)) : 0;
          pista.style.transform = "translate3d(" + (-progreso * recorrido).toFixed(1) + "px,0,0)";
        }
        barra.style.transform = "scaleX(" + progreso.toFixed(3) + ")";
        paneles.forEach(function (panel, i) {
          var r = panel.getBoundingClientRect();
          var visible = r.right > 0 && r.left < window.innerWidth && r.bottom > 0 && r.top < window.innerHeight;
          // La deriva del número (parallax suave): se mueve un poco más lento que el panel.
          panel.querySelector(".galeria-numero").style.setProperty("--deriva", (apilada ? 0 : (r.left * 0.12)).toFixed(1) + "px");
          if (!visible) return;
          if (!panel.escena && !panel.fallida) crearEscena(panel);
          var e = panel.escena;
          if (!e) return;
          var cv = panel.querySelector("canvas"), w = cv.clientWidth, h = cv.clientHeight;
          if (!w || !h) return;
          e.tamano(w, h, Math.min(window.devicePixelRatio || 1, 1.5));
          if (DARK.vida.modo === "normal") {
            e.grupo.rotation.y = t * 0.12 + i;
            e.avanzar(t, dt);
          } else {
            e.grupo.rotation.y = t * 0.12 + i;
            e.avanzar(t, 1 / 30);
          }
          e.dibujar();
        });
      }
      DARK.vida.bucle(raiz, cuadro);
    }
  };
})();
