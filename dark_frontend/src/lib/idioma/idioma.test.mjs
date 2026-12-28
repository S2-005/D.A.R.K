import assert from "node:assert/strict";
import test from "node:test";

import { direccion, normalizarIdioma } from "./idioma.ts";

test("un idioma desconocido o ausente es español", () => {
  for (const valor of ["fr", "", undefined, null, 3]) assert.equal(normalizarIdioma(valor), "es");
  assert.equal(normalizarIdioma("en"), "en");
});

test("solo el urdu va de derecha a izquierda", () => {
  assert.deepEqual(["es", "en", "ur"].map(direccion), ["ltr", "ltr", "rtl"]);
});
