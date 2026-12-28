# Idiomas, parte 1: la base — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** La persona elige español, inglés o urdu al instalar, puede cambiarlo en el Centro, y el Núcleo y la interfaz saben en qué idioma están.

**Architecture:** El instalador deja la elección en `setup/idioma.json`. `centro/idiomas.py` es el único sitio que decide el idioma vigente. El Núcleo lo publica en el estado del overlay y el frontend pone `lang` y `dir`.

**Tech Stack:** Python (`unittest`), React/TypeScript (`node --test`), .NET 10, HTML del instalador.

**Spec:** `docs/superpowers/specs/2026-12-28-idiomas-ingles-urdu-design.md`

## Global Constraints

- Idiomas: `es` (por defecto), `en`, `ur`. Solo `ur` es de derecha a izquierda.
- En `es` nada cambia de texto ni de comportamiento.
- Cada nombre de idioma se muestra en su propio idioma: «Español», «English», «اردو».
- No se descarga nada.
- Pruebas: solo los módulos que tocan lo cambiado.

## Fuera de esta parte

Traducir pantallas (partes 2 y 3), voz (4), órdenes (5) y coder (6). Convertir el CSS a propiedades lógicas va en la parte 3, cuando haya texto en urdu con el que verlo.

## Review Focus

- `idioma.json` o la preferencia con un valor desconocido o ilegible: queda `es`, sin error.
- `preferences.json` de una versión anterior, sin `ajustes.idioma`: carga y no se aparta como inválido.
- Reparar o actualizar no pisa lo que la persona eligió después en el Centro.
- Texto en urdu con nombres latinos (D.A.R.K., rutas): conserva el orden.
- Cambiar de idioma con el Centro abierto: la pantalla se redibuja sin reiniciar.

---

### Task 1: El idioma vigente

**Files:**
- Create: `dark_python/centro/idiomas.py`
- Modify: `dark_python/centro/preferencias.py` (`_POR_DEFECTO["ajustes"]`, `validar`), `dark_python/centro/rutas.py`
- Test: `tests/test_idiomas.py`

**Interfaces:**
- Produces: `IDIOMAS: tuple[str, ...]`; `NOMBRES: dict[str, str]`; `es_rtl(idioma: str) -> bool`; `idioma_vigente(preferencias: Preferencias | None) -> str`; `rutas.ruta_idioma_instalador() -> Path` (`dir_setup() / "idioma.json"`, formato `{"idioma": "en"}`); preferencia `ajustes.idioma` con valor por defecto `None`.

- [ ] **Step 1: Pruebas que fallan**, una por caso: sin nada → `"es"`; solo instalador `en` → `"en"`; preferencia `ur` e instalador `en` → `"ur"`; instalador con `"fr"`, JSON roto o ausente → `"es"`; `establecer("ajustes.idioma", "fr")` lanza `ValueError`; un `preferences.json` sin la clave carga con `errores_de_carga == []`; `es_rtl("ur")` y no `es_rtl("en")`.
- [ ] **Step 2:** `python -m unittest tests.test_idiomas` → FAIL (no existe `centro.idiomas`).
- [ ] **Step 3: Implementar.** `idioma_vigente` mira la preferencia, luego el archivo del instalador, y si no, `es`.
- [ ] **Step 4:** `python -m unittest tests.test_idiomas tests.test_secciones_p8` → PASS.
- [ ] **Step 5:** Commit «Idiomas: preferencia y elección del instalador».

### Task 2: Catálogo de textos del Núcleo

**Files:**
- Modify: `dark_python/centro/idiomas.py`
- Test: `tests/test_idiomas.py`

**Interfaces:**
- Produces: `TEXTOS: dict[str, dict[str, str]]` (clave → idioma → texto); `texto(clave: str, idioma: str, **datos) -> str`. Claves iniciales: `idioma.titulo`, `idioma.guia`, `idioma.actual`, `idioma.cambiado`.

- [ ] **Step 1: Pruebas que fallan:** toda clave tiene los tres idiomas y ninguno vacío; los marcadores `{…}` coinciden entre idiomas; clave inexistente lanza `KeyError`.
- [ ] **Step 2:** `python -m unittest tests.test_idiomas` → FAIL.
- [ ] **Step 3: Implementar** con `str.format`.
- [ ] **Step 4:** Mismo comando → PASS.
- [ ] **Step 5:** Commit «Idiomas: catálogo de textos».

Las partes siguientes añaden sus claves aquí; si el archivo pasa de unas 600 líneas, se divide por sección.

### Task 3: Sección «Idioma» del Centro

**Files:**
- Modify: `dark_python/centro/idiomas.py`, `dark_python/centro/director.py` (`ORDEN_GUIADO`, primera posición), `dark_python/nucleo/dark_nucleo.py` (`_secciones_del_centro`)
- Test: `tests/test_idiomas.py`

**Interfaces:**
- Produces: `SeccionIdioma(preferencias, al_cambiar: Callable[[str], None])` que cumple `SeccionBloques` (`id="idioma"`, `prefijo="idioma"`); operación `idioma_elegir` con `{"idioma": "en"}`.
- Consumes: `secciones.parrafo`, `secciones.acciones`, `secciones.accion`, `ErrorSeccion`.

- [ ] **Step 1: Pruebas que fallan:** `bloques()` ofrece un botón por idioma con su nombre de `NOMBRES`; `operar("idioma_elegir", {"idioma": "ur"})` guarda la preferencia, llama `al_cambiar("ur")` y devuelve `texto("idioma.cambiado", "ur")`; un idioma desconocido lanza `ErrorSeccion`; `titulo` y `guia` salen en el idioma vigente.
- [ ] **Step 2:** `python -m unittest tests.test_idiomas` → FAIL.
- [ ] **Step 3: Implementar.** `al_cambiar` en el Núcleo republica el estado del overlay.
- [ ] **Step 4:** `python -m unittest tests.test_idiomas tests.test_secciones_p8` → PASS.
- [ ] **Step 5:** Commit «Centro: sección para elegir idioma».

### Task 4: La interfaz sabe su idioma

**Files:**
- Modify: `dark_python/nucleo/dark_nucleo.py` (`_menu_payload`), `tests/test_abrir_pagina_sitios.py` (claves del payload), `dark_frontend/src/lib/dark-state.ts`, `dark_frontend/src/routes/index.tsx`, `dark_frontend/src/styles.css`
- Create: `dark_frontend/src/lib/idioma/idioma.ts`, `dark_frontend/src/lib/idioma/idioma.test.mjs`

**Interfaces:**
- Produces: campo `idioma` en el estado del overlay; `type Idioma = "es" | "en" | "ur"`; `normalizarIdioma(v: unknown): Idioma`; `direccion(i: Idioma): "ltr" | "rtl"`.

- [ ] **Step 1: Pruebas que fallan:** `normalizarIdioma("fr")` y `normalizarIdioma(undefined)` dan `"es"`; `direccion("ur") === "rtl"`; en Python, `_menu_payload()` lleva `idioma`.
- [ ] **Step 2:** `node --test dark_frontend/src/lib/idioma/idioma.test.mjs` y `python -m unittest tests.test_abrir_pagina_sitios` → FAIL.
- [ ] **Step 3: Implementar.** La ruta raíz asigna `document.documentElement.lang` y `.dir`. Los textos que escribe o dice la persona y las respuestas llevan `dir="auto"`. La pila de fuentes existente gana como respaldo una fuente de Windows con escritura árabe, en la misma variable (hay una prueba que exige una sola familia).
- [ ] **Step 4:** Las dos pruebas → PASS; `npx tsc --noEmit` → sin errores.
- [ ] **Step 5: Ver** en el navegador integrado, con `idioma="ur"`, que una frase urdu con «D.A.R.K.» se lee bien.
- [ ] **Step 6:** Commit «Interfaz: idioma y escritura de derecha a izquierda».

El catálogo de textos de la interfaz se crea en la parte 3, con las primeras pantallas traducidas.

### Task 5: Elegirlo al instalar

**Files:**
- Modify: `DarkInstaller/ui/instalador.html`, `DarkSetup/Instalacion/SesionInstalador.cs` (op `instalar`), `DarkSetup/Instalacion/PasosInstalacion.cs`, `tests/DarkSetup.Validation`

**Interfaces:**
- Produces: campo `idioma` en el mensaje `instalar`; `PasosInstalacion.SaveLanguageAsync(string? idioma, CancellationToken)` que escribe `CarpetaDatos/setup/idioma.json`; no hace nada si es `null` o no está en `es`, `en`, `ur`.

- [ ] **Step 1: Validaciones que fallan:** guarda `ur`; con `null` o `fr` no crea ni pisa el archivo.
- [ ] **Step 2:** `dotnet run --project tests/DarkSetup.Validation` → FAIL (no existe el método).
- [ ] **Step 3: Implementar.** En la primera escena del instalador, tres botones con los nombres en su idioma, marcado `es`; la elección pone `lang` y `dir` en el `<html>`. El flujo de reparar no envía `idioma`.
- [ ] **Step 4:** Mismo comando → 0 fallos.
- [ ] **Step 5: Ver** `instalador.html` en el navegador integrado: los tres botones, y `dir="rtl"` al elegir urdu sin que se rompa la escena.
- [ ] **Step 6:** Commit «Instalador: elegir idioma desde el principio».

## Cambios sobre este plan

- El idioma viaja como campo `idioma` del estado del overlay, no en `menuData`: los menús solo viajan con un panel abierto.
- No hay preferencia `ajustes.idioma`: el instalador y el Centro escriben el mismo `setup/idioma.json` y manda lo último elegido.
