/**
 * La envolvente de habla y su cableado en las dos figuras.
 *
 *   node --test dark_frontend/src/lib/voz/envolvente.test.mjs
 *
 * De la envolvente importa que en la pausa valga 0 (la figura vuelve a su forma
 * natural), que en la frase fluctúe y que nunca salga de [0, 1]. Del cableado
 * importa que el teseracto y el núcleo de la nebulosa la consuman SOLO al hablar
 * (`speaking`): en reposo la figura no se modula.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  INTENSIDAD_VOZ,
  REACCION_REPOSO,
  envolventeHabla,
  nivelDeMensaje,
  nivelVoz,
  publicarNivelVoz,
  reaccionarAVoz,
  seguir,
} from "./envolvente.ts";

const leer = (rel) =>
  readFileSync(fileURLToPath(new URL(rel, import.meta.url)), "utf8");

test("el ritmo es intermitente: ráfagas irregulares y pausas exactas a cero", () => {
  const rafagas = [];
  const pausas = [];
  let actual = null;
  for (let t = 0.05; t <= 60; t += 0.01) {
    const v = envolventeHabla(t);
    assert.ok(v >= 0 && v <= 1, `fuera de rango en t=${t}: ${v}`);
    const tipo = v === 0 ? "pausa" : "rafaga";
    if (!actual || actual.tipo !== tipo) {
      if (actual) {
        (actual.tipo === "rafaga" ? rafagas : pausas).push(t - actual.ini);
      }
      actual = { tipo, ini: t };
    }
  }
  assert.ok(rafagas.length >= 10, `pocas ráfagas: ${rafagas.length}`);
  assert.ok(pausas.length >= 10, `pocas pausas: ${pausas.length}`);
  const anchos = new Set(rafagas.map((x) => x.toFixed(2)));
  assert.ok(anchos.size >= 6, "las ráfagas duran todas lo mismo: metrónomo");
  const anchosPausa = new Set(pausas.map((x) => x.toFixed(2)));
  assert.ok(anchosPausa.size >= 6, "las pausas duran todas lo mismo");
  assert.ok(
    Math.min(...pausas) > 0.2,
    "hay pausas demasiado cortas para que la figura se relaje",
  );
});

test("el calendario es determinista aunque se consulte fuera de orden", () => {
  const a = envolventeHabla(37.31);
  for (let t = 0; t <= 40; t += 0.05) envolventeHabla(t);
  assert.equal(envolventeHabla(37.31), a);
});

test("en la frase la envolvente sube y fluctúa, acotada a [0, 1]", () => {
  let max = 0;
  const vistos = new Set();
  for (let t = 0; t <= 20; t += 0.01) {
    const v = envolventeHabla(t);
    assert.ok(v >= 0 && v <= 1, `fuera de rango en t=${t}: ${v}`);
    max = Math.max(max, v);
    vistos.add(v.toFixed(3));
  }
  assert.ok(max > 0.3, `la frase apenas sube: ${max}`);
  assert.ok(vistos.size > 10, "la envolvente no fluctúa");
});

test("entradas inválidas no modulan la figura", () => {
  assert.equal(envolventeHabla(-1), 0);
  assert.equal(envolventeHabla(NaN), 0);
  assert.equal(envolventeHabla(Infinity), 0);
});

test("seguir sube rápido y se relaja con calma hasta cero", () => {
  assert.ok(seguir(0, 1, 0.1) > 0.5, "el ataque debe ser rápido");
  let v = 1;
  for (let i = 0; i < 120; i += 1) v = seguir(v, 0, 1 / 60);
  assert.ok(v < 0.05, `no se relaja a natural: ${v}`);
  assert.equal(seguir(0.4, 0.9, 0), 0.4, "dt=0 no mueve nada");
});

test("el núcleo de la nebulosa ensancha su centro con u_voz", () => {
  const gl = leer("../interfaces/nebulosa-gl.ts");
  assert.ok(gl.includes("uniform float u_voz;"), "falta el uniforme u_voz");
  assert.ok(gl.includes('"u_voz"'), "u_voz no está en UNIFORMS");
  assert.ok(
    gl.includes("16.0 / (1.0 + 0.9 * u_voz)"),
    "el centro brillante no se ensancha con la voz",
  );
  assert.ok(
    gl.includes("(0.85 + 0.5 * u_voz)"),
    "el centro brillante no se enciende con la voz",
  );
});

test("el teseracto crece y engrosa con la voz, y se recoge al tomar aire", () => {
  const teseracto = leer("../../components/TesseractCore.tsx");
  assert.ok(
    teseracto.includes("RADIO * (1 + 0.09 * v + 0.025 * p - 0.03 * pausa)"),
    "la figura no crece al hablar ni se recoge en la pausa",
  );
  assert.ok(
    teseracto.includes("(1 + 0.6 * v + 0.7 * p * frente)"),
    "las aristas no se engrosan con la voz ni con la sílaba",
  );
  assert.ok(
    /\[giro, tumble, radio\b/.test(teseracto),
    "el memo de vértices no depende de la voz",
  );
  assert.ok(teseracto.includes("r.voz * INTENSIDAD_VOZ"), "falta la intensidad elegida");
});

test("el brillo de la voz va al trazo nítido, no al halo que lava la línea", () => {
  const teseracto = leer("../../components/TesseractCore.tsx");
  assert.ok(
    teseracto.includes("mezclarRgb(base, BLANCO, Math.min(0.55, v * 0.3 + p * 0.18))"),
    "el color no se aclara con la voz en el trazo",
  );
  assert.ok(
    teseracto.includes("glowBase + v * 8 + p * 6 - pausa * 10"),
    "el halo debe subir poco con la voz",
  );
  assert.ok(
    !teseracto.includes("voz * 22"),
    "el halo viejo (offset 0, blur 8px) copiaba la arista borrosa sobre sí misma",
  );
});

test("la voz no toca el campo abierto ni el movimiento reducido", () => {
  const lienzo = leer("../../components/interfaces/LienzoNebulosa.tsx");
  assert.ok(
    lienzo.includes('datos.modo === "nucleo"'),
    "el campo abierto no debe modularse con la voz",
  );
  assert.ok(
    lienzo.includes("v.voz = 0"),
    "movimiento reducido debe dejar la voz en cero",
  );
});

test("las dos figuras consumen la envolvente solo al hablar", () => {
  const teseracto = leer("../../components/TesseractCore.tsx");
  assert.ok(teseracto.includes("envolventeHabla"), "el teseracto no la usa");
  assert.ok(teseracto.includes("nivelVoz(now)"), "el teseracto no lee la voz real");
  assert.ok(!teseracto.includes("1000 / 18"), "el dibujo va a la frecuencia de la pantalla");
  assert.ok(teseracto.includes('"speaking"'), "el teseracto no la gatea");
  const lienzo = leer("../../components/interfaces/LienzoNebulosa.tsx");
  assert.ok(lienzo.includes("envolventeHabla"), "el lienzo no la usa");
  assert.ok(lienzo.includes("u_voz"), "el lienzo no escribe u_voz");
  assert.ok(lienzo.includes('"speaking"'), "el lienzo no la gatea");
});

// ---------------------------------------------------------------------------
// Voz real (prototipos/voz-figura, elegido el 2026-12-03: todas las capas,
// intensidad 1,80, dibujo a la frecuencia de la pantalla).
// ---------------------------------------------------------------------------

/** Pasa `segundos` de un nivel por la reacción, a 60 cuadros por segundo. */
function correr(r, nivel, segundos, hablando = true) {
  let golpes = 0;
  let ondas = 0;
  for (let i = 0; i < Math.round(segundos * 60); i++) {
    const paso = reaccionarAVoz(r, typeof nivel === "function" ? nivel(i / 60) : nivel, 1 / 60, hablando);
    r = paso.reaccion;
    if (paso.golpe) golpes++;
    if (paso.onda) ondas++;
  }
  return { r, golpes, ondas };
}

test("el mensaje ligero del puente se reconoce sin confundirlo con un estado", () => {
  assert.equal(nivelDeMensaje('{"level":0.53}'), 0.53);
  assert.equal(nivelDeMensaje('{"level":1.70}'), 1, "se recorta a [0, 1]");
  assert.equal(nivelDeMensaje('{"level":-1}'), 0);
  assert.equal(nivelDeMensaje('{"level":"x"}'), null);
  assert.equal(nivelDeMensaje('{"state":"speaking","level":0.5}'), null);
  assert.equal(nivelDeMensaje('{"type":"pong"}'), null);
});

test("sin mensajes recientes no hay voz real y la figura vuelve a la sintética", () => {
  publicarNivelVoz(0.4, 1000);
  assert.equal(nivelVoz(1100), 0.4);
  // Entre dos frases el Núcleo calla un rato: sigue siendo voz real, a cero.
  publicarNivelVoz(0, 1200);
  assert.equal(nivelVoz(2500), 0);
  // Un motor sin audio medible (MP3 por VLC) no manda nada.
  assert.equal(nivelVoz(1200 + 3001), null);
});

test("respira: la envolvente sigue al volumen y vuelve a cero al callar", () => {
  let { r } = correr(REACCION_REPOSO, 0.65, 0.5);
  assert.ok(r.voz > 0.6 && r.voz <= 0.65, `voz=${r.voz}`);
  ({ r } = correr(r, 0, 1.2, false));
  assert.ok(r.voz < 0.01, `voz=${r.voz}`);
});

test("sílabas: cada golpe de voz da un pulso, el sostenido no", () => {
  // Una voz plana solo marca su ataque; sostenida, deja de articular.
  const ataque = correr(REACCION_REPOSO, 0.6, 0.6);
  assert.ok(ataque.golpes >= 1 && ataque.golpes <= 5, `golpes=${ataque.golpes}`);
  const sostenida = correr(ataque.r, 0.6, 1);
  assert.equal(sostenida.golpes, 0);
  // Cinco sílabas por segundo: subidas y caídas de 0,2 a 0,8.
  const habla = correr(REACCION_REPOSO, (t) => (Math.floor(t * 10) % 2 ? 0.2 : 0.8), 2);
  assert.ok(habla.golpes >= 8 && habla.golpes <= 11, `golpes=${habla.golpes}`);
  assert.ok(habla.r.pulso >= 0 && habla.r.pulso <= 1);
});

test("pausas: tras ~160 ms de silencio hablando, toma aire; al volver, lo suelta", () => {
  let { r } = correr(REACCION_REPOSO, 0.6, 0.5);
  ({ r } = correr(r, 0.1, 0.1));
  assert.ok(r.pausa < 0.05, `una sílaba suave no es pausa (${r.pausa})`);
  ({ r } = correr(r, 0, 0.6));
  assert.ok(r.pausa > 0.8, `pausa=${r.pausa}`);
  ({ r } = correr(r, 0.6, 0.4));
  assert.ok(r.pausa < 0.1, `pausa=${r.pausa}`);
  // Fuera de speaking no se toma aire: es silencio, no una coma.
  ({ r } = correr(REACCION_REPOSO, 0, 1, false));
  assert.equal(r.pausa, 0);
});

test("ondas: solo los acentos fuertes irradian", () => {
  const suave = correr(REACCION_REPOSO, (t) => (Math.floor(t * 10) % 2 ? 0.1 : 0.45), 2);
  assert.equal(suave.ondas, 0);
  const fuerte = correr(REACCION_REPOSO, (t) => (Math.floor(t * 10) % 2 ? 0.2 : 0.9), 2);
  assert.ok(fuerte.ondas >= 5, `ondas=${fuerte.ondas}`);
});

test("la intensidad elegida es 1,80", () => {
  assert.equal(INTENSIDAD_VOZ, 1.8);
});
