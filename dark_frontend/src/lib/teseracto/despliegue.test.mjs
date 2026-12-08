/**
 * El despliegue: un resultado nace de un vértice del teseracto. Sus aristas se
 * sueltan, el punto sale flotando hasta su sitio y, al terminar, vuelve y se
 * reenlaza. Decidido en `prototipos/overlay-conectado/`.
 *
 *   node --test dark_frontend/src/lib/teseracto/despliegue.test.mjs
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import {
  DUR_DESENLACE_MS,
  DUR_VIAJE_MS,
  ESCALON_MS,
  crearDespliegue,
  elegirVertice,
  enlaceEn,
  faseEn,
  llegadaEn,
  posicionEn,
} from "./despliegue.ts";

const PROF = [0.9, 0.2, 0.8, 0.1, 0.7, 0.6, 0.5, 0.4, 0.95, 0.3, 0.85, 0.75, 0.65, 0.55, 0.45, 0.35];
const puntos = PROF.map((_, i) => ({ x: i * 10, y: 0 }));

test("sale el vértice más interior que esté libre", () => {
  assert.equal(elegirVertice(PROF, new Set()), 3);
  assert.equal(elegirVertice(PROF, new Set([3])), 1);
  assert.equal(elegirVertice(PROF, new Set(PROF.map((_, i) => i))), -1);
});

test("las fases van por tiempo: desenlace, salida, fuera, vuelta", () => {
  const n = { vertice: 3, inicio: 1000, vuelta: null, desde: null };
  assert.equal(faseEn(n, 1000), "desenlace");
  assert.equal(faseEn(n, 1000 + DUR_DESENLACE_MS + 1), "saliendo");
  assert.equal(faseEn(n, 1000 + DUR_DESENLACE_MS + DUR_VIAJE_MS + 1), "fuera");
  assert.equal(llegadaEn(n), 1000 + DUR_DESENLACE_MS + DUR_VIAJE_MS);
  const v = { ...n, vuelta: 5000, desde: { x: 300, y: 0 } };
  assert.equal(faseEn(v, 5000 + DUR_VIAJE_MS / 2), "volviendo");
  assert.equal(faseEn(v, 5000 + DUR_VIAJE_MS + 1), "dentro");
});

test("las aristas se sueltan antes de salir y se reenlazan al final de la vuelta", () => {
  const n = { vertice: 3, inicio: 0, vuelta: null, desde: null };
  assert.equal(enlaceEn(n, 0), 1);
  assert.ok(enlaceEn(n, DUR_DESENLACE_MS / 2) < 1 && enlaceEn(n, DUR_DESENLACE_MS / 2) > 0);
  assert.equal(enlaceEn(n, DUR_DESENLACE_MS), 0);
  assert.equal(enlaceEn(n, 9000), 0);
  const v = { ...n, vuelta: 10000, desde: { x: 0, y: 0 } };
  assert.equal(enlaceEn(v, 10000 + DUR_VIAJE_MS * 0.5), 0, "no se reenlaza a medio camino");
  assert.equal(enlaceEn(v, 10000 + DUR_VIAJE_MS), 1);
});

test("el punto viaja del vértice a su destino y vuelve desde donde estaba", () => {
  const n = { vertice: 3, inicio: 0, vuelta: null, desde: null };
  const vert = { x: 0, y: 0 };
  const dest = { x: 100, y: 50 };
  assert.equal(posicionEn(n, DUR_DESENLACE_MS / 2, vert, dest), null, "en el desenlace lo pinta la figura");
  const medio = posicionEn(n, DUR_DESENLACE_MS + DUR_VIAJE_MS / 2, vert, dest);
  assert.ok(medio.x > 20 && medio.x < 80, `a medio camino: ${medio.x}`);
  assert.deepEqual(posicionEn(n, 99999, vert, dest), dest);
  const v = { ...n, vuelta: 100000, desde: { x: 100, y: 50 } };
  assert.deepEqual(posicionEn(v, 100000, vert, dest), { x: 100, y: 50 });
  const casi = posicionEn(v, 100000 + DUR_VIAJE_MS - 1, vert, dest);
  assert.ok(Math.hypot(casi.x, casi.y) < 0.5, "llega a su vértice");
  assert.equal(posicionEn(v, 100000 + DUR_VIAJE_MS, vert, dest), null, "ya de vuelta lo pinta la figura");
});

test("sin teseracto en pantalla (otra interfaz) el punto aparece ya en su sitio", () => {
  const d = crearDespliegue();
  const llegada = d.sacar("a", () => ({ x: 5, y: 5 }), 100);
  assert.equal(llegada, 100);
  const [r] = d.registros();
  assert.equal(r.nodo.vertice, -1);
  assert.equal(faseEn(r.nodo, 100), "fuera");
});

test("el almacén reparte vértices distintos y libera el suyo al volver", () => {
  const d = crearDespliegue();
  d.publicarFigura(() => ({ puntos, profundidades: PROF }));
  d.sacar("a", () => ({ x: 0, y: 0 }), 0);
  d.sacar("b", () => ({ x: 0, y: 0 }), 0);
  const usados = d.registros().map((r) => r.nodo.vertice);
  assert.deepEqual(usados, [3, 1]);
  assert.equal(d.enlace(3, DUR_DESENLACE_MS), 0);
  assert.equal(d.enlace(0, DUR_DESENLACE_MS), 1, "un vértice sin nodo sigue enlazado");
  assert.equal(d.verticeFuera(3, DUR_DESENLACE_MS + 10), true);
  assert.equal(d.verticeFuera(3, 10), false, "en el desenlace el punto sigue en la figura");

  d.recoger("a", 5000);
  d.purgar(5000 + DUR_VIAJE_MS + 1);
  assert.deepEqual(d.registros().map((r) => r.nodo.vertice), [1]);
  d.sacar("c", () => ({ x: 0, y: 0 }), 6000);
  assert.deepEqual(d.registros().map((r) => r.nodo.vertice), [1, 3], "el vértice liberado se reutiliza");
});

test("sacar dos veces lo mismo no gasta otro vértice; recoger avisa a quien escucha", () => {
  const d = crearDespliegue();
  d.publicarFigura(() => ({ puntos, profundidades: PROF }));
  let avisos = 0;
  const quitar = d.suscribir(() => avisos++);
  const l1 = d.sacar("a", () => null, 0);
  const l2 = d.sacar("a", () => null, 300);
  assert.equal(l1, l2);
  assert.equal(d.registros().length, 1);
  d.recoger("a", 1000);
  assert.ok(avisos >= 2);
  quitar();
  d.recoger("nada", 1000);
});

test("al buscar se sueltan los ocho puntos interiores y esperan flotando", () => {
  const d = crearDespliegue();
  // El cubo w = -1 (vértices 0..7) es el interior.
  const prof = Array.from({ length: 16 }, (_, i) => (i & 8 ? 1 : -1));
  d.publicarFigura(() => ({ puntos, profundidades: prof }));
  assert.equal(d.soltura(0, 0), 0);
  d.buscar(1000);
  assert.equal(d.enlace(0, 1000), 1);
  for (const t of [4000, 60000]) {
    for (let v = 0; v < 8; v++) assert.equal(d.enlace(v, t), 0, "suelto mientras busque");
    for (let v = 8; v < 16; v++) assert.equal(d.enlace(v, t), 1, "el cubo exterior sigue");
  }
  assert.equal(d.verticeFuera(0, 4000), false, "flotan DENTRO de la figura");
});

test("al llegar los resultados salen los que ya flotaban, sin soltarse otra vez", () => {
  const d = crearDespliegue();
  const prof = Array.from({ length: 16 }, (_, i) => (i & 8 ? 1 : -1));
  d.publicarFigura(() => ({ puntos, profundidades: prof }));
  d.buscar(0);
  d.terminarBusqueda(5000);
  // El giro ya puso delante otro cubo: salen igualmente los sueltos.
  d.publicarFigura(() => ({ puntos, profundidades: prof.map((p) => -p) }));
  const llegada = d.sacar("a", () => ({ x: 0, y: 0 }), 5000);
  assert.ok(d.registros()[0].nodo.vertice < 8);
  assert.equal(llegada, 5000 + DUR_VIAJE_MS);
  d.sacar("b", () => ({ x: 0, y: 0 }), 5000 + 2 * ESCALON_MS);
  assert.ok(d.registros()[1].nodo.vertice < 8, "el tercero también encuentra uno suelto");
  assert.equal(d.enlace(7, 20000), 1, "los que no salieron se reenlazan");
  assert.equal(d.buscando(20000), false);
});

test("una figura que se desmonta no borra la que se publicó después", () => {
  const d = crearDespliegue();
  const vieja = () => ({ puntos, profundidades: PROF });
  const nueva = () => ({ puntos, profundidades: PROF });
  d.publicarFigura(vieja);
  d.publicarFigura(nueva);
  d.retirarFigura(vieja);
  assert.deepEqual(d.verticeEnPantalla(2), { x: 20, y: 0 });
  d.retirarFigura(nueva);
  assert.equal(d.verticeEnPantalla(2), null);
});

test("solo se despliega la figura central: no la del centinela ni las del hub", () => {
  const leer = (f) =>
    readFileSync(new URL(`../../components/${f}`, import.meta.url), "utf-8");
  const teseracto = leer("TesseractCore.tsx");
  assert.match(teseracto, /const principal = !sinHud;/);
  assert.match(teseracto, /if \(!principal\) return;/);
  assert.match(teseracto, /principal && cuadro && despliegue\.verticeFuera/);
  const montaje = (fuente, etiqueta) => {
    const i = fuente.indexOf(`<${etiqueta}\n`);
    return fuente.replaceAll("\r", "").slice(i, i + 700).split("/>")[0];
  };
  const limpio = (f) => leer(f).replaceAll("\r", "");
  assert.match(montaje(limpio("Centinela.tsx"), "Entidad"), /sinHud/);
  assert.match(montaje(limpio("interfaces/SpecialistsHub.tsx"), "EntityComponent"), /sinHud/);
  assert.doesNotMatch(montaje(limpio("DarkOverlay.tsx"), "EntityComponent"), /sinHud/);
});
