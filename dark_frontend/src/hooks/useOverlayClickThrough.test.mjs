import assert from "node:assert/strict";
import test from "node:test";

import { crearSincronizador } from "./useOverlayClickThrough.ts";

test("tras cerrar una superficie, vuelve a decir que el cursor sigue sobre algo pulsable", () => {
  const enviado = [];
  const s = crearSincronizador((v) => enviado.push(v));
  s.mirar(true);
  s.mirar(true);
  assert.deepEqual(enviado, [true]);
  s.olvidar(); // el main puso la ventana a dejar pasar clics por su cuenta
  s.mirar(true);
  assert.deepEqual(enviado, [true, true]);
});

test("tras olvidar, también reenvía que no hay nada pulsable", () => {
  const enviado = [];
  const s = crearSincronizador((v) => enviado.push(v));
  s.olvidar();
  s.mirar(false);
  assert.deepEqual(enviado, [false]);
});
