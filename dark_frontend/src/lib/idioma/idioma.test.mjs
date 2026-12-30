import assert from "node:assert/strict";
import test from "node:test";
import { readdirSync, readFileSync } from "node:fs";

import { descifrarTexto } from "../primer-arranque.ts";

import { direccion, normalizarIdioma, tr, traducir } from "./idioma.ts";

// Nombres propios o técnicos que se escriben igual en inglés.
const IGUALES = new Set(["Coder", "Jarvis", "D.A.R.K.", "No", "Personal", "Ollama", "CPU"]);

test("un idioma desconocido o ausente es español", () => {
  for (const valor of ["fr", "", undefined, null, 3]) assert.equal(normalizarIdioma(valor), "es");
  assert.equal(normalizarIdioma("en"), "en");
});

test("solo el urdu va de derecha a izquierda", () => {
  assert.deepEqual(["es", "en", "ur"].map(direccion), ["ltr", "ltr", "rtl"]);
});

test("en urdu las cajas donde se escribe arrancan por la derecha, aun vacías", () => {
  const css = readFileSync(new URL("../../styles.css", import.meta.url), "utf8").replace(/\r/g, "");
  // Sin letras, `dir="auto"` cae a la izquierda: lo tiene que decir el estilo.
  assert.match(css, /html\[dir="rtl"\] textarea \{[^}]*text-align: match-parent;/);
  assert.match(css, /html\[dir="rtl"\] textarea:placeholder-shown \{[^}]*direction: rtl;/);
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

test("una frase con huecos ya rellenos también se traduce", () => {
  assert.equal(traducir("3 sistemas requieren atención", "en"), "3 systems need attention");
  assert.equal(traducir("3 sistemas requieren atención", "es"), "3 sistemas requieren atención");
});

test("sin documento (SSR) tr devuelve el español", () => {
  assert.equal(tr("Cerrar"), "Cerrar");
});

test("cada texto que la interfaz pide con tr() está en la tabla", () => {
  const raiz = new URL("../../", import.meta.url);
  const faltan = new Set();
  for (const nombre of readdirSync(raiz, { recursive: true })) {
    if (!/\.tsx?$/.test(nombre)) continue;
    const fuente = readFileSync(new URL(nombre.replace(/\\/g, "/"), raiz), "utf8");
    for (const [, literal] of fuente.matchAll(/\btr\(\s*("(?:[^"\\\n]|\\.)*")/g)) {
      const es = JSON.parse(literal);
      if (/\p{L}{2}/u.test(es) && traducir(es, "en") === es && !IGUALES.has(es)) faltan.add(es);
    }
  }
  assert.deepEqual([...faltan], []);
});

test("los márgenes, bordes y alineaciones siguen el sentido de la escritura", () => {
  const css = readFileSync(new URL("../../styles.css", import.meta.url), "utf8");
  const fisicos = css.match(/^\s*(margin-(left|right)|border-(left|right)(-color)?|text-align:\s*(left|right))\b.*$/gm);
  assert.deepEqual(fisicos ?? [], []);
});

test("las etiquetas de estado y los nombres de interfaz están en la tabla", () => {
  const estados = readFileSync(new URL("../dark-state.ts", import.meta.url), "utf8").match(/STATE_LABEL[^{]*\{([^}]*)\}/)[1];
  const etiquetas = [...estados.matchAll(/: "([^"]+)"/g)].map((m) => m[1]);
  assert.equal(etiquetas.length, 8);
  const nombres = [...readFileSync(new URL("../interfaces/registry.ts", import.meta.url), "utf8").matchAll(/name: "([^"]+)"/g)].map((m) => m[1]);
  assert.equal(nombres.length, 5);
  for (const es of [...etiquetas, ...nombres])
    if (!IGUALES.has(es)) assert.notEqual(traducir(es, "en"), es, es);
});

test("el urdu habla de conexión y no de un puente, y se dibuja con una letra árabe clara", () => {
  for (const es of ["Puente de interfaz", "Sin puente: no se envió nada.", "Conectado al puente de D.A.R.K."])
    assert.doesNotMatch(traducir(es, "ur"), /(?<![\u0600-\u06ff])پل(?![\u0600-\u06ff])/, es);
  for (const ruta of ["../../styles.css", "../../../../DarkInstaller/ui/instalador.html"])
    assert.match(readFileSync(new URL(ruta, import.meta.url), "utf8"), /unicode-range:\s*U\+0600-06FF/, ruta);
});

test("el centinela, la nebulosa y los rótulos sueltos tienen traducción", async () => {
  const { telemetria } = await import("../presencia/centinela.ts");
  const lineas = [1, 3].flatMap((n) =>
    telemetria({ ahora: new Date(2026, 11, 28, 10, 5), conectado: true, pendientes: n, pulso: null, avisos: n }),
  );
  const sueltos = [
    "Sistemas en orden", "Gestor de recursos", "Reconocimiento de voz", "Voz de salida", "Modelo local",
    "Visión y gestos", "Solo local", "Solo nube", "Falta algo", "Buscando en internet", "Desarrollo y Fases",
    "Razonamiento Profundo", "Respuestas en resonancia", "Escuchando solicitud...", "Ejecutando comando...",
    "Pensando", "Hablando", "instrucción", "archivo", "enviar",
  ];
  for (const frase of [...lineas, ...sueltos])
    for (const idioma of ["en", "ur"]) assert.notEqual(traducir(frase, idioma), frase, `${idioma}: ${frase}`);
});

test("la pantalla de arranque y el selector de archivos no dejan nada en español", async () => {
  const { veredicto } = await import("../presencia/arranque.ts");
  const frases = [
    "CARGANDO", "EN ESPERA", "EN LÍNEA", "SIN RESPUESTA",
    "Documentos", "Imágenes", "Código", "Todos los archivos",
    veredicto([{ nivel: "error" }, { nivel: "atencion" }, { nivel: "atencion" }]).texto,
    "Respuestas con IA", "Voz de salida", "Voz de entrada", "Cámara y gestos",
    "Memoria a largo plazo", "Búsqueda web",
  ];
  for (const frase of frases)
    for (const idioma of ["en", "ur"]) assert.notEqual(traducir(frase, idioma), frase, `${idioma}: ${frase}`);
});

test("los rótulos sueltos que encontraron los agentes tienen traducción", () => {
  for (const frase of ["CÓDIGO", "Paso 2/5", "3 intentos"])
    for (const idioma of ["en", "ur"]) assert.notEqual(traducir(frase, idioma), frase, `${idioma}: ${frase}`);
});
