// Pruebas de la dirección de arte: contraste y validación.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const { contraste, validarDireccion, figuraSecundaria, masContraste } = createRequire(import.meta.url)("../nucleo/direccion.js");

const base = {
  fondo: "#0b0a09", figura: "#e8d9c0", acento: "#5ce1e6",
  letras: { titular: "Anton", texto: "Figtree" },
  radio: 28, escala: "contenida", juego: "sereno",
};

test("contraste negro/blanco ≈ 21", () => assert.ok(Math.abs(contraste("#000000", "#ffffff") - 21) < 0.01));
test("rechaza contraste < 4,5", () => assert.match(validarDireccion({ ...base, fondo: "#777777", figura: "#888888" }).join(), /contraste/));
test("rechaza acento con el mismo matiz que la figura", () => assert.match(validarDireccion({ ...base, figura: "#e8d9c0", acento: "#c9b48f" }).join(), /acento/));
test("acepta negro y café clarísimo", () => assert.deepEqual(validarDireccion({ ...base, fondo: "#0b0a09", figura: "#e8d9c0" }), []));
test("acepta acento cian sobre lavanda", () => assert.deepEqual(validarDireccion({ ...base, fondo: "#050507", figura: "#dfe0f0", acento: "#5ce1e6" }), []));

// El acento ya no es opcional, y tiene que verse vivo, no solo distinto de tono (prototipo salida/contraste-acento).
test("rechaza dirección sin acento", () => {
  const { acento, ...sinAcento } = base;
  assert.match(validarDireccion(sinAcento).join(), /acento/);
});
test("rechaza un acento pastel que ya pasaba el matiz y el contraste de antes", () => {
  // #7A8CA3: 214° de matiz (lejos de fondo 30° y figura 37°) y contraste 5,43:1 contra el fondo — con las
  // reglas viejas pasaba; satura solo 18 %.
  assert.match(validarDireccion({ ...base, acento: "#7A8CA3" }).join(), /satura|apagado/);
});
test("rechaza un acento demasiado claro para destacar, aunque sea saturado", () => {
  assert.match(validarDireccion({ ...base, acento: "#f7baf7" }).join(), /claro/);   // H300 S80 L85
});

// El texto sobre un botón en --acento reusa fondo o figura, el que más contraste dé: ningún tercer tono de letra.
test("masContraste elige el de los dos que más se ve sobre el acento", () => {
  assert.equal(masContraste(base.acento, base.fondo, base.figura), base.fondo);   // cian claro: gana el negro
  assert.equal(masContraste("#1a0033", base.fondo, base.figura), base.figura);    // un acento muy oscuro: gana el claro
});
test("rechaza escala y juego desconocidos", () => {
  const e = validarDireccion({ ...base, escala: "x", juego: "y" }).join();
  assert.match(e, /escala/);
  assert.match(e, /juego/);
});

// Texto secundario: tan tenue como la dirección lo permita sin bajar de 8,23:1 frente al fondo.
test("figuraSecundaria se queda tan tenue como permite el margen de contraste", () => {
  const color = figuraSecundaria(base.fondo, base.figura);   // contraste base 14,24:1, de sobra
  assert.ok(Math.abs(contraste(base.fondo, color) - 8.23) < 0.02);
  assert.notEqual(color.toLowerCase(), base.figura.toLowerCase());
});
test("figuraSecundaria no baja de 8,23:1 nunca", () => {
  // una dirección válida (>= 4,5:1) pero sin margen para los 8,23 que pide figuraSecundaria
  const fondo = "#1a1a2e", figura = "#8d93b0";
  assert.ok(contraste(fondo, figura) > 4.5 && contraste(fondo, figura) < 8.23);   // confirma el caso límite
  assert.equal(figuraSecundaria(fondo, figura).toLowerCase(), figura.toLowerCase());   // sin margen: usa --figura tal cual
});
