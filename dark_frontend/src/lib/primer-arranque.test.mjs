/**
 * El recorrido inmersivo del primer arranque: poses, progreso y texto descifrado.
 *
 *   node --test dark_frontend/src/lib/primer-arranque.test.mjs
 */
import assert from "node:assert/strict";
import test from "node:test";

import {
  claveDeEscena,
  descifrarTexto,
  duracionDeHabla,
  poseDeEscena,
  posicionDeNucleo,
  puntosDeProgreso,
} from "./primer-arranque.ts";

test("la bienvenida es el núcleo solo; elegir la ruta lo sube; lo demás lo aparta", () => {
  assert.equal(poseDeEscena("bienvenida", ""), "centro");
  assert.equal(poseDeEscena("ruta", ""), "arriba");
  for (const [paso, seccion] of [
    ["equipo", ""],
    ["ruta", "claves"],
    ["ruta", "trato"],
    ["prueba", ""],
    ["resumen", ""],
  ]) {
    assert.equal(poseDeEscena(paso, seccion), "lado", `${paso}:${seccion}`);
  }
});

test("cada pantalla del recorrido tiene su clave y la ruta con sección no choca con la ruta sola", () => {
  assert.notEqual(claveDeEscena("ruta", ""), claveDeEscena("ruta", "claves"));
  assert.equal(claveDeEscena("equipo", ""), "equipo:");
});

test("el progreso marca lo hecho, lo actual y lo pendiente", () => {
  assert.deepEqual(puntosDeProgreso(4, 1), ["hecho", "actual", "pendiente", "pendiente"]);
  assert.deepEqual(puntosDeProgreso(3, 0), ["actual", "pendiente", "pendiente"]);
  assert.deepEqual(puntosDeProgreso(0, 0), []);
});

test("descifrar: con 1 es el texto, con 0 todo glifos menos los signos, y avanza de izquierda a derecha", () => {
  const texto = "Hola, señor. ¿Listo?";
  assert.equal(descifrarTexto(texto, 1), texto);
  assert.equal(descifrarTexto(texto, 5), texto, "más de 1 se queda en el texto");
  const azar = () => 0;
  const medio = descifrarTexto(texto, 0.5, azar);
  assert.ok(medio.startsWith(texto.slice(0, 10)), "la mitad ya fijada");
  assert.ok(medio.length <= texto.length);
  const cero = descifrarTexto("Hola, ya", 0, () => 0);
  assert.equal(cero.slice(4, 5), ",", "las comas no se cifran");
});

test("la duración de habla tiene un mínimo y crece con el texto", () => {
  assert.equal(duracionDeHabla("Hola."), 1200);
  assert.ok(duracionDeHabla("x".repeat(200)) > duracionDeHabla("x".repeat(100)));
});

test("el núcleo cae en su sitio: centro, arriba o a un lado, siempre dentro de la pantalla", () => {
  const c = posicionDeNucleo("centro", 1000, 800);
  const a = posicionDeNucleo("arriba", 1000, 800);
  const l = posicionDeNucleo("lado", 1000, 800);
  assert.equal(c.x, 500);
  assert.equal(a.x, 500);
  assert.ok(a.y < c.y, "arriba está más arriba que el centro");
  assert.ok(l.x < 500, "el lado deja la derecha al menú");
  assert.ok(a.s < c.s && l.s < c.s, "aparte se encoge");
  for (const p of [c, a, l]) assert.ok(p.x > 0 && p.x < 1000 && p.y > 0 && p.y < 800);
});
