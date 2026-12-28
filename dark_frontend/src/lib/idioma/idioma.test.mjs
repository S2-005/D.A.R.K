import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";

import { descifrarTexto } from "../primer-arranque.ts";

import { direccion, normalizarIdioma, traducir } from "./idioma.ts";

test("un idioma desconocido o ausente es español", () => {
  for (const valor of ["fr", "", undefined, null, 3]) assert.equal(normalizarIdioma(valor), "es");
  assert.equal(normalizarIdioma("en"), "en");
});

test("solo el urdu va de derecha a izquierda", () => {
  assert.deepEqual(["es", "en", "ur"].map(direccion), ["ltr", "ltr", "rtl"]);
});

test("cada frase del primer arranque está en inglés y urdu, con los mismos huecos", () => {
  const codigo = readFileSync(new URL("../../components/PrimerArranque.tsx", import.meta.url), "utf8");
  const frases = [...codigo.matchAll(/\btr\(\s*"((?:[^"\\]|\\.)*)"/g)].map((m) => m[1]);
  assert.ok(frases.length > 40, `solo ${frases.length} frases marcadas`);
  const huecos = (t) => (t.match(/\{\d\}/g) ?? []).sort();
  for (const es of frases) {
    for (const idioma of ["en", "ur"]) {
      assert.notEqual(traducir(es, idioma), es, `${idioma}: ${es}`);
      assert.deepEqual(huecos(traducir(es, idioma)), huecos(es), es);
    }
  }
  assert.equal(traducir("Atrás", "es"), "Atrás");
  assert.equal(traducir("Falta · {0}", "en", "Piper"), "Missing · Piper");
});

test("el urdu no se descifra letra a letra: las letras árabes se desligarían", () => {
  assert.equal(descifrarTexto("آگے بڑھیں", 0.2), "آگے بڑھیں");
});
