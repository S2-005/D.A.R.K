// Lenguaje de movimiento de las piezas: un único juego de curvas y tiempos por web.
// Ninguna pieza define sus propias curvas ni duraciones. Script clásico (file://)
// que también exporta para Node.
(function (global) {
  "use strict";

  var JUEGOS = {
    sereno: { curva: "cubic-bezier(.22,1,.36,1)", duracion: 900, escalon: 80 },
    enfatico: { curva: "cubic-bezier(.7,0,.2,1)", duracion: 1100, escalon: 60 },
  };
  var PERIODOS = { barrido: 5, respirar: 6 }; // segundos de cada vida sutil

  var juego = JUEGOS.sereno;
  var parametros = new URLSearchParams("");
  var vida = { JUEGOS: JUEGOS, modo: "normal" };

  // "reducido" si el sistema lo pide o ?reducido=1; "captura" con ?captura=1.
  function modoDesde(busqueda, prefiereReducido) {
    var p = new URLSearchParams(busqueda || "");
    if (prefiereReducido || p.get("reducido") === "1") return "reducido";
    if (p.get("captura") === "1") return "captura";
    return "normal";
  }

  // Para las pruebas en Node: fija el juego sin tocar el DOM.
  function iniciarSinDom(nombre) {
    juego = JUEGOS[nombre] || JUEGOS.sereno;
  }

  function retardo(i) {
    return Math.min(i, 8) * juego.escalon;
  }

  function estaticos() { return vida.modo !== "normal"; }

  function indiceEn(el) {
    var v = parseInt(el.style.getPropertyValue("--i"), 10);
    return isNaN(v) ? 0 : v;
  }

  function transicion(propiedades, i) {
    return propiedades.map(function (p) {
      return p + " " + juego.duracion + "ms " + juego.curva + " " + retardo(i) + "ms";
    }).join(", ");
  }

  // Estado final de la aparición (opacidad y posición) sin transición.
  function finalizar(el) {
    el.style.transition = "none";
    el.style.opacity = "1";
    el.style.transform = "none";
    el.style.clipPath = "none";
  }

  function prepararAparecer(el) {
    if (estaticos()) return finalizar(el);
    el.style.opacity = "0";
    el.style.transform = "translateY(1.4rem)";
  }

  function prepararRevelar(el) {
    if (estaticos()) return finalizar(el);
    el.style.opacity = "0";
    el.style.clipPath = "inset(0 0 100% 0 round var(--radio))";
  }

  // Aparece subiendo y encendiéndose, con el retardo escalonado de su índice (--i).
  function aparecer(el) {
    if (estaticos()) return finalizar(el);
    el.style.transition = transicion(["opacity", "transform"], indiceEn(el));
    el.style.opacity = "1";
    el.style.transform = "none";
  }

  // Se descubre de arriba abajo (para tarjetas y artes).
  function revelar(el) {
    if (estaticos()) return finalizar(el);
    el.style.transition = transicion(["opacity", "clip-path"], indiceEn(el));
    el.style.opacity = "1";
    el.style.clipPath = "inset(0 0 0 0 round var(--radio))";
  }

  // Abre o cierra un panel por altura, con la misma curva del juego.
  function abrirPanel(el, abierto) {
    el.setAttribute("aria-hidden", abierto ? "false" : "true");
    if (estaticos()) {
      el.style.transition = "none";
      el.style.maxHeight = abierto ? "none" : "0px";
      return;
    }
    el.style.transition = "max-height " + juego.duracion + "ms " + juego.curva;
    el.style.maxHeight = abierto ? el.scrollHeight + "px" : "0px";
  }

  function tCaptura() {
    var t = parseFloat(parametros.get("t"));
    return isNaN(t) ? 0 : t;
  }

  // Fase 0..1 de una vida sutil; en captura sale del instante ?t=, no del reloj.
  function fase(periodo, desfase) {
    return (((tCaptura() + (desfase || 0)) % periodo) / periodo + 1) % 1;
  }

  // Un reflejo recorre el borde del elemento (variable --fase-luz, 0..1).
  function barridoLuz(el) {
    if (vida.modo === "reducido") return el.style.setProperty("--fase-luz", "0");
    if (vida.modo === "captura") return el.style.setProperty("--fase-luz", String(fase(PERIODOS.barrido)));
    var inicio = global.performance.now();
    (function paso(ahora) {
      el.style.setProperty("--fase-luz", String(((ahora - inicio) / 1000 % PERIODOS.barrido) / PERIODOS.barrido));
      global.requestAnimationFrame(paso);
    })(inicio);
  }

  // Respiración lenta de escala y brillo (variable --fase-resp, 0..1).
  function respirar(el) {
    function poner(f) {
      el.style.setProperty("--fase-resp", f.toFixed(4));
      el.style.transform = "scale(" + (1 + 0.025 * Math.sin(f * Math.PI * 2)).toFixed(4) + ")";
    }
    if (vida.modo === "reducido") return;
    if (vida.modo === "captura") return poner(fase(PERIODOS.respirar));
    var inicio = global.performance.now();
    (function paso(ahora) {
      poner(((ahora - inicio) / 1000 % PERIODOS.respirar) / PERIODOS.respirar);
      global.requestAnimationFrame(paso);
    })(inicio);
  }

  // Valor interpolado (suavizado) de una serie en el instante ms; cada tramo dura `tramo` ms
  // y la serie da la vuelta. Pura: la usan `contar` y las pruebas.
  function valorEn(valores, ms, tramo) {
    var n = valores.length;
    if (n < 2) return n ? valores[0] : 0;
    var pos = Math.max(0, ms) / tramo, base = Math.floor(pos), f = pos - base;
    var s = f * f * f * (f * (f * 6 - 15) + 10);
    var a = valores[base % n], b = valores[(base + 1) % n];
    return a + (b - a) * s;
  }

  // Un número que cambia suavemente entre los valores de data-valores ("9,14,11").
  // Reducido: el primero, quieto. Captura: el valor del instante ?t=. Normal: bucle lento.
  function contar(el) {
    var valores = (el.getAttribute("data-valores") || "0").split(",").map(Number);
    var tramo = juego.duracion * 3;
    function poner(ms) { el.textContent = String(Math.round(valorEn(valores, ms, tramo))); }
    if (vida.modo === "reducido") return poner(0);
    if (vida.modo === "captura") return poner(tCaptura() * 1000);
    var inicio = global.performance.now();
    (function paso(ahora) {
      poner(ahora - inicio);
      global.requestAnimationFrame(paso);
    })(inicio);
  }

  var ACCIONES = { aparecer: aparecer, revelar: revelar, barrido: barridoLuz, respirar: respirar, contar: contar };
  var CONTINUAS = { barrido: true, respirar: true, contar: true };

  // En captura, el scroll se pone en la fracción ?avance= de la altura recorrible.
  function aplicarAvance() {
    var a = parseFloat(parametros.get("avance"));
    if (isNaN(a)) return;
    var doc = global.document.documentElement;
    global.scrollTo(0, a * Math.max(0, doc.scrollHeight - global.innerHeight));
  }

  // Engancha todos los elementos [data-vida] con un IntersectionObserver.
  // Fija juego, parámetros de la URL y modo. Las piezas lo necesitan antes de iniciarse
  // (p. ej. para `vivo`), así que la página lo llama primero; `iniciar` lo repite sin daño.
  function preparar(nombreJuego) {
    iniciarSinDom(nombreJuego);
    parametros = new URLSearchParams(global.location.search);
    vida.modo = modoDesde(global.location.search,
      !!(global.matchMedia && global.matchMedia("(prefers-reduced-motion: reduce)").matches));
  }

  // Llama a fn(t) con el tiempo en segundos mientras `el` es visible. Reducido: una vez con t=0.
  // Captura: una vez con ?t=. Normal: por cuadro solo si el elemento está en pantalla.
  function vivo(el, fn) {
    if (vida.modo === "reducido") return fn(0);
    if (vida.modo === "captura") return fn(tCaptura());
    var visible = !global.IntersectionObserver;
    if (global.IntersectionObserver) {
      new global.IntersectionObserver(function (e) { visible = e[e.length - 1].isIntersecting; }).observe(el);
    }
    (function paso(ahora) {
      if (visible) fn(ahora / 1000);
      global.requestAnimationFrame(paso);
    })(global.performance.now());
  }

  // Como `vivo`, pero para contenido que llega tarde (escenas 3D): en captura y reducido repite
  // fn(t) cada 100 ms (una ventana oculta no repinta sola ni corre requestAnimationFrame).
  function bucle(el, fn) {
    if (vida.modo === "normal") return vivo(el, fn);
    var t = vida.modo === "captura" ? tCaptura() : 0;
    fn(t);
    global.setInterval(function () { fn(t); }, 100);
  }

  // false con ?sinwebgl=1 o si el navegador no da contexto WebGL.
  function hayWebGL() {
    if (parametros.get("sinwebgl") === "1") return false;
    try {
      var c = global.document.createElement("canvas");
      return !!(global.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl")));
    } catch (e) { return false; }
  }

  // Titulares con [data-ajustar]: nunca se parte una palabra; si la más larga no cabe en la caja, se baja el
  // tamaño hasta que quepa. Síncrono (sin parpadeo) al iniciar, al cargar las fuentes y al redimensionar.
  function ajustarTitular(el) {
    el.style.fontSize = "";
    var base = parseFloat(global.getComputedStyle(el).fontSize) || 16;
    var tam = base;
    for (var i = 0; i < 12 && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1; i++) {
      tam = Math.max(base * 0.3, tam * (el.clientWidth / el.scrollWidth) * 0.98);
      el.style.fontSize = tam.toFixed(2) + "px";
    }
  }

  function ajustarTitulares() {
    Array.prototype.forEach.call(global.document.querySelectorAll("[data-ajustar]"), ajustarTitular);
  }

  function vigilarTitulares() {
    ajustarTitulares();
    if (global.document.fonts && global.document.fonts.ready) global.document.fonts.ready.then(ajustarTitulares);
    var pendiente = false;
    global.addEventListener("resize", function () {
      if (pendiente) return;
      pendiente = true;
      global.requestAnimationFrame(function () { pendiente = false; ajustarTitulares(); });
    });
  }

  function iniciar(nombreJuego) {
    preparar(nombreJuego);
    var doc = global.document;
    var elementos = Array.prototype.slice.call(doc.querySelectorAll("[data-vida]"));

    elementos.forEach(function (el) {
      var tipo = el.getAttribute("data-vida");
      if (tipo === "aparecer") prepararAparecer(el);
      else if (tipo === "revelar") prepararRevelar(el);
    });

    if (estaticos() || !global.IntersectionObserver) {
      elementos.forEach(function (el) {
        var accion = ACCIONES[el.getAttribute("data-vida")];
        if (accion) accion(el);
      });
    } else {
      // No con IntersectionObserver: «revelar» empieza con clip-path a altura cero y Chrome
      // calcula la intersección con el área recortada, así que nunca la daba por visible y las
      // tarjetas se quedaban ocultas para siempre. getBoundingClientRect no se ve afectado.
      var pendientes = [];
      elementos.forEach(function (el) {
        var tipo = el.getAttribute("data-vida");
        if (CONTINUAS[tipo]) ACCIONES[tipo](el);
        else pendientes.push(el);
      });
      var programado = false;
      var revisar = function () {
        programado = false;
        var alto = global.innerHeight;
        pendientes = pendientes.filter(function (el) {
          var r = el.getBoundingClientRect();
          if (r.top < alto * 0.88) {   // también lo ya pasado: un scroll rápido no deja huecos ocultos
            var accion = ACCIONES[el.getAttribute("data-vida")];
            if (accion) accion(el);
            return false;
          }
          return true;
        });
        if (!pendientes.length) {
          global.removeEventListener("scroll", alMover);
          global.removeEventListener("resize", alMover);
        }
      };
      var alMover = function () {
        if (programado) return;
        programado = true;
        // Temporizador y no requestAnimationFrame: con la ventana tapada el navegador frena los cuadros
        // y las revelaciones llegaban tarde (o, en la verificación, nunca).
        global.setTimeout(revisar, 60);
      };
      global.addEventListener("scroll", alMover, { passive: true });
      global.addEventListener("resize", alMover);
      revisar();
    }
    vigilarTitulares();
    if (vida.modo === "captura") {
      aplicarAvance();
      // Al llegar la letra cambia la altura de los titulares (y de la página): el mismo avance caía ~130 px más
      // arriba o más abajo según la captura, y la medida de vida comparaba dos pantallas distintas.
      if (global.document.fonts && global.document.fonts.ready) global.document.fonts.ready.then(aplicarAvance);
    }
  }

  vida.iniciar = iniciar;
  vida.preparar = preparar;
  vida.vivo = vivo;
  vida.bucle = bucle;
  vida.hayWebGL = hayWebGL;
  vida.tCaptura = tCaptura;
  vida.retardo = retardo;
  vida.aparecer = aparecer;
  vida.revelar = revelar;
  vida.abrirPanel = abrirPanel;
  vida.barridoLuz = barridoLuz;
  vida.respirar = respirar;
  vida.contar = contar;
  vida.valorEn = valorEn;
  vida.modoDesde = modoDesde;
  vida.iniciarSinDom = iniciarSinDom;
  vida.ajustarTitulares = ajustarTitulares;

  global.DARK = global.DARK || {};
  global.DARK.vida = vida;
  if (typeof module !== "undefined") module.exports = vida;
})(typeof window !== "undefined" ? window : globalThis);
