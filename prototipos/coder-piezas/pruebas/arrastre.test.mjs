// Pruebas de la lógica de arrastre de la figura de la portada (pura, sin DOM).
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const { crearArrastre } = createRequire(import.meta.url)("../piezas/portada-objeto/pieza.js");

test("arrastrar 100 px en x gira en Y", () => {
  const a = crearArrastre({ amortiguacion: 3.2 });
  a.bajar(0, 0); a.mover(100, 0);
  const { rotX, rotY } = a.paso(0.016);
  assert.ok(rotY > 0);
  assert.equal(rotX, 0);
});

test("al soltar la inercia decae", () => {
  const a = crearArrastre({ amortiguacion: 3.2 });
  a.bajar(0, 0); a.mover(100, 0); a.paso(0.016);
  a.soltar();
  const inicial = a.velocidad();
  assert.ok(inicial > 0);
  for (let i = 0; i < 120; i++) a.paso(0.016);
  assert.ok(a.velocidad() < inicial * 0.01);
});

test("pointercancel suelta: soltar dos veces no lanza y mover sin bajar no gira", () => {
  const a = crearArrastre({ amortiguacion: 3.2 });
  a.bajar(0, 0); a.soltar();
  assert.doesNotThrow(() => { a.soltar(); a.soltar(); });
  const antes = a.paso(0.016).rotY;
  a.mover(300, 0);
  const despues = a.paso(0.016);
  assert.ok(Math.abs(despues.rotY - antes) < 0.01, "solo el giro lento de base");
  assert.equal(a.velocidad(), 0);
});

test("sostener sin mover no deja inercia al soltar", () => {
  const a = crearArrastre({ amortiguacion: 3.2 });
  a.bajar(0, 0); a.mover(100, 0); a.paso(0.016);
  for (let i = 0; i < 10; i++) a.paso(0.016);   // el dedo se queda quieto
  a.soltar();
  assert.ok(a.velocidad() < 0.01);
});
