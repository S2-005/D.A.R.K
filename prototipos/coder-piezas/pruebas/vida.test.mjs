// Pruebas del lenguaje de movimiento: escalón de retardo y modo de ejecución.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const { retardo, modoDesde, iniciarSinDom } = createRequire(import.meta.url)("../nucleo/vida.js");

test("retardo escalonado con tope en 8", () => {
  iniciarSinDom("sereno");
  assert.equal(retardo(3), 240);
  assert.equal(retardo(20), 640);
});
test("el juego enfático usa su escalón", () => {
  iniciarSinDom("enfatico");
  assert.equal(retardo(2), 120);
});
test("modo reducido con ?reducido=1", () => assert.equal(modoDesde("?reducido=1", false), "reducido"));
test("modo captura con ?captura=1", () => assert.equal(modoDesde("?captura=1", false), "captura"));
test("prefers-reduced-motion manda", () => assert.equal(modoDesde("", true), "reducido"));
test("sin parámetros el modo es normal", () => assert.equal(modoDesde("", false), "normal"));

const { valorEn } = createRequire(import.meta.url)("../nucleo/vida.js");
test("valorEn interpola entre valores y da la vuelta", () => {
  assert.equal(valorEn([10, 20], 0, 1000), 10);
  assert.equal(valorEn([10, 20], 500, 1000), 15);
  assert.equal(valorEn([10, 20], 1000, 1000), 20);
  assert.equal(valorEn([10, 20], 2000, 1000), 10);
});
