// Dirección de arte de una web hecha con piezas: dos colores, matices por opacidad,
// un acento opcional, una sola esquina y una escala tipográfica. Script clásico
// (file://) que también exporta para Node.
(function (global) {
  "use strict";

  var ESCALAS = {
    contenida: [0.8, 1, 1.25, 1.6, 2.4, 3.6],
    amplia: [0.85, 1.1, 1.5, 2.2, 3.6, 6],
  };
  var JUEGOS = ["sereno", "enfatico"];
  var HEX = /^#[0-9a-fA-F]{6}$/;

  function rgb(hex) {
    return [1, 3, 5].map(function (i) { return parseInt(hex.slice(i, i + 2), 16); });
  }

  function luminancia(hex) {
    var c = rgb(hex).map(function (v) {
      v /= 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  }

  // Relación de contraste WCAG entre dos colores #rrggbb.
  function contraste(a, b) {
    var la = luminancia(a), lb = luminancia(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
  }

  // Matiz en grados, o null si el color es casi gris (el matiz no significa nada).
  function matiz(hex) {
    var c = rgb(hex).map(function (v) { return v / 255; });
    var max = Math.max.apply(null, c), min = Math.min.apply(null, c), d = max - min;
    if (d < 0.05) return null;
    var h;
    if (max === c[0]) h = ((c[1] - c[2]) / d) % 6;
    else if (max === c[1]) h = (c[2] - c[0]) / d + 2;
    else h = (c[0] - c[1]) / d + 4;
    return (h * 60 + 360) % 360;
  }

  function distanciaMatiz(a, b) {
    var d = Math.abs(a - b) % 360;
    return d > 180 ? 360 - d : d;
  }

  // Mezcla de dos colores en sRGB, la misma cuenta que hace CSS color-mix(in srgb, a p%, b); arreglos [r,g,b].
  function mezclar(a, b, p) {
    return a.map(function (v, i) { return Math.round(v * p + b[i] * (1 - p)); });
  }
  function aHex(c) {
    return "#" + c.map(function (v) { return v.toString(16).padStart(2, "0"); }).join("");
  }

  // El contraste que se juzgó y se aprobó en el prototipo prototipos/coder-piezas/salida/texto-secundario:
  // el texto secundario (notas, pies, etiquetas) se queda tan tenue como la dirección lo permita sin bajar
  // de este número frente al fondo.
  var OBJETIVO_SECUNDARIO = 8.23;

  // Color de letra para texto secundario: tan tenue como el margen de la dirección deje sin bajar de
  // OBJETIVO_SECUNDARIO. Si la dirección no da para tanto ni a opacidad plena (caso límite: 4,5:1, el mínimo
  // que admite validarDireccion), se usa --figura tal cual: sigue siendo legible, solo que ya no se atenúa.
  function figuraSecundaria(fondoHex, figuraHex) {
    // OJO: contraste() toma colores #rrggbb, no arreglos [r,g,b] (los convierte ella misma); mezclar() es al revés.
    if (contraste(fondoHex, figuraHex) <= OBJETIVO_SECUNDARIO) return figuraHex;
    var fondo = rgb(fondoHex), figura = rgb(figuraHex), lo = 0, hi = 1;   // p de figura en la mezcla
    for (var i = 0; i < 40; i++) {
      var mid = (lo + hi) / 2;
      if (contraste(fondoHex, aHex(mezclar(figura, fondo, mid))) < OBJETIVO_SECUNDARIO) lo = mid; else hi = mid;
    }
    return aHex(mezclar(figura, fondo, hi));
  }

  // Errores en español; lista vacía = dirección válida.
  function validarDireccion(dir) {
    var errores = [];
    if (!dir || typeof dir !== "object") return ["la dirección falta o no es un objeto"];
    ["fondo", "figura"].forEach(function (k) {
      if (!HEX.test(dir[k] || "")) errores.push("«" + k + "» debe ser un color #rrggbb");
    });
    if (dir.acento !== undefined && !HEX.test(dir.acento)) errores.push("«acento» debe ser un color #rrggbb");
    if (!dir.letras || !dir.letras.titular || !dir.letras.texto) errores.push("faltan «letras.titular» y «letras.texto»");
    if (typeof dir.radio !== "number" || dir.radio < 0) errores.push("«radio» debe ser un número de px");
    if (!ESCALAS[dir.escala]) errores.push("«escala» debe ser contenida o amplia");
    if (JUEGOS.indexOf(dir.juego) < 0) errores.push("«juego» debe ser sereno o enfatico");
    if (errores.length) return errores;

    var c = contraste(dir.fondo, dir.figura);
    if (c < 4.5) errores.push("contraste texto/fondo " + c.toFixed(2) + ":1, mínimo 4,5:1");
    if (dir.acento) {
      var ha = matiz(dir.acento);
      [["fondo", dir.fondo], ["figura", dir.figura]].forEach(function (par) {
        var h = matiz(par[1]);
        if (ha !== null && h !== null && distanciaMatiz(ha, h) < 25)
          errores.push("el acento se parece demasiado a «" + par[0] + "» (menos de 25° de matiz)");
      });
      if (contraste(dir.acento, dir.fondo) < 3)
        errores.push("el acento no se distingue del fondo (contraste < 3:1)");
    }
    return errores;
  }

  // Escribe las variables CSS de la dirección en la raíz.
  function aplicarDireccion(dir, raiz) {
    raiz = raiz || global.document.documentElement;
    var s = raiz.style;
    s.setProperty("--fondo", dir.fondo);
    s.setProperty("--figura", dir.figura);
    s.setProperty("--acento", dir.acento || dir.figura);
    s.setProperty("--radio", dir.radio + "px");
    s.setProperty("--letra-titular", '"' + dir.letras.titular + '", sans-serif');
    s.setProperty("--letra-texto", '"' + dir.letras.texto + '", sans-serif');
    s.setProperty("--figura-secundaria", figuraSecundaria(dir.fondo, dir.figura));
    ESCALAS[dir.escala].forEach(function (v, i) { s.setProperty("--t-" + i, v + "rem"); });
  }

  var api = { contraste: contraste, validarDireccion: validarDireccion, aplicarDireccion: aplicarDireccion,
             figuraSecundaria: figuraSecundaria, ESCALAS: ESCALAS };
  global.DARK = global.DARK || {};
  global.DARK.direccion = api;
  if (typeof module !== "undefined") module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
