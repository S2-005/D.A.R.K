/**
 * La ignición: el despertar del centinela reutiliza la del arranque sin
 * cambiarla.
 *
 *   node --test dark_frontend/src/lib/presencia/ignicion.test.mjs
 */
import assert from "node:assert/strict";
import test from "node:test";

import {
  FIGURAS,
  GUION_DESPERTAR_FIGURA,
  GUION_DESPERTAR_NEBULOSA,
  GUION_FIGURA,
  agendaIgnicion,
  avanceChispa,
  crearPolvo,
  guionDespertarDe,
  nodoCompleto,
  posicionesDeOrden,
  puntoArco,
  retardoDe,
} from "./ignicion.ts";

const f = FIGURAS.teseracto;

test("el arranque sigue igual: retardo de la figura y holgura de 0,25 s", () => {
  assert.equal(retardoDe(f, GUION_FIGURA), f.retardo);
  assert.equal(nodoCompleto(0, f, GUION_FIGURA), GUION_FIGURA.vueloFin + 0.25 + GUION_FIGURA.convergeDur[1]);
  assert.equal(avanceChispa(0, GUION_FIGURA), 1);
});

test("el despertar reparte todos los puntos en su ventana", () => {
  const g = GUION_DESPERTAR_FIGURA;
  assert.ok(Math.abs(retardoDe(f, g) * f.n - g.repartir) < 1e-9);
  for (const figura of Object.values(FIGURAS)) {
    const ultimo = Math.max(...posicionesDeOrden(figura));
    // Todos los puntos están llenos antes del destello.
    assert.ok(nodoCompleto(ultimo, figura, g) <= g.destello, `${figura.n} puntos`);
  }
});

test("el polvo del despertar sale tras el vuelo y dentro de la holgura", () => {
  const g = GUION_DESPERTAR_FIGURA;
  const polvo = crearPolvo(400, f, g);
  const tope = g.vueloFin + g.repartir + g.holgura;
  for (const p of polvo) {
    assert.ok(p.ini >= g.vueloFin && p.ini <= tope);
  }
  const lento = crearPolvo(50, f, GUION_FIGURA);
  assert.ok(Math.hypot(polvo[0].vx, polvo[0].vy) < Math.hypot(lento[0].vx, lento[0].vy));
});

test("la chispa se encoge, salta y llega justo en la ignición", () => {
  const g = GUION_DESPERTAR_FIGURA;
  assert.equal(avanceChispa(0, g), 0);
  assert.equal(avanceChispa(g.chispa.comprime, g), 0);
  assert.equal(avanceChispa(g.chispa.viaje, g), 1);
  assert.equal(g.chispa.viaje, g.ignicion);
  const mitad = avanceChispa((g.chispa.comprime + g.chispa.viaje) / 2, g);
  assert.ok(mitad > 0.5, "arranca rápido y frena al llegar");
});

test("el arco sale del centinela, sube y cae en el centro", () => {
  const desde = { x: 1866, y: 992 };
  const hasta = { x: 960, y: 540 };
  assert.deepEqual(puntoArco(0, desde, hasta, 1080), desde);
  assert.deepEqual(puntoArco(1, desde, hasta, 1080), hasta);
  let alto = Infinity;
  for (let k = 0; k <= 1; k += 0.05) alto = Math.min(alto, puntoArco(k, desde, hasta, 1080).y);
  assert.ok(alto < hasta.y, "pasa por encima del centro antes de caer");
});

test("el despertar es corto: sin latido, sin rojo, entrega antes del fin", () => {
  for (const g of [GUION_DESPERTAR_FIGURA, GUION_DESPERTAR_NEBULOSA]) {
    assert.equal(g.latidoInicio, Infinity);
    assert.equal(g.rojoInicio, Infinity);
    assert.ok(g.marca <= g.entrega && g.entrega < g.fin && g.fin <= 2.5);
    const fases = agendaIgnicion(g).map((a) => a.fase);
    assert.deepEqual(fases, ["marca", "entrega", "fin"]);
  }
  assert.equal(guionDespertarDe("nebulosa"), GUION_DESPERTAR_NEBULOSA);
  assert.equal(guionDespertarDe("orbe"), GUION_DESPERTAR_FIGURA);
});

test("la transformación: cada punto viejo sale y cada nuevo se llena", async () => {
  const { planTransformacion, T_TRANSFORMACION: T } = await import("./ignicion.ts");
  const centro = { x: 0, y: 0 };
  const anillo = (n, r) =>
    Array.from({ length: n }, (_, i) => ({ x: Math.cos((i / n) * 6.283) * r, y: Math.sin((i / n) * 6.283) * r }));
  for (const [nO, nD] of [[16, 150], [150, 16], [40, 40]]) {
    const plan = planTransformacion(anillo(nO, 100), anillo(nD, 200), centro);
    assert.equal(plan.viajes.length, Math.max(nO, nD));
    assert.ok(plan.salen.every((n) => n >= 1), "nadie se queda atrás");
    assert.ok(plan.llegan.every((n) => n >= 1), "ningún punto nuevo vacío");
    for (const v of plan.viajes) {
      assert.ok(v.ini >= T.viaje && v.ini <= T.viaje + T.reparte + 0.05);
      assert.ok(v.ini + v.dur <= T.destello, "todo llega antes del destello");
    }
    // Un solo destello por punto que se parte.
    const abren = plan.viajes.filter((v) => v.abre).length;
    assert.equal(abren, plan.salen.filter((n) => n > 1).length);
  }
});

test("la transformación empareja cada punto con uno de su lado", async () => {
  const { planTransformacion } = await import("./ignicion.ts");
  const izq = [{ x: -100, y: 0 }, { x: 100, y: 0 }];
  const plan = planTransformacion(izq, [{ x: 90, y: 5 }, { x: -90, y: 5 }], { x: 0, y: 0 });
  for (const v of plan.viajes) assert.equal(Math.sign(izq[v.o].x), v.d === 0 ? 1 : -1);
});
