# Paso 2: banco de composición — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que un modelo, a partir de un plan en texto, elija la dirección de arte y las piezas, edite las piezas de verdad y escriba la lógica propia de la página, y que un evaluador la juzgue con los criterios del usuario; medirlo con Nemotron, gpt-oss y Gemini.

**Architecture:** `prototipos/coder-piezas/componer.py` reutiliza la infraestructura del banco de figuras (`prototipos/figura-generada/probar.py`: proveedores fijos, `llamar`, `_vision`, contador y tope de peticiones, parches BUSCAR/REEMPLAZAR) y el ensamblador del paso 1. Tres fases por ronda: componer (JSON de web) → editar (parches a copias de las piezas y un `propio.js` opcional) → ensamblar, verificar en modo normal y en modo captura, y evaluar.

**Tech Stack:** Python 3.12, el ensamblador y las piezas del paso 1, Electron oculto para capturas.

**Spec:** `docs/superpowers/specs/2026-12-09-coder-piezas-design.md` (secciones 2-4 y paso 2 del orden de construcción).

## Global Constraints

- Lo mismo que el plan del paso 1 (doble clic, dos colores, una esquina, movimiento solo por `DARK.vida`, español, sin commit).
- Las tarjetas siempre en vertical; `galeria-horizontal` no se ofrece al modelo para tarjetas (su `pieza.json` lo dice).
- Aprobación visual: media ≥ 7/10 en los seis criterios y ninguno < 5. Como máximo 3 rondas visuales; las reparaciones técnicas no cuentan para el tope de peticiones (como en el banco de figuras). Sin ninguna ronda técnica válida, se queda la última que funcionaba.
- La verificación técnica incluye el **modo normal con scroll real** (lección del paso 1: en modo captura todo aparece y ocultó que las tarjetas nunca se revelaban).
- Modelos gratuitos; NVIDIA solo con la clave del Administrador de credenciales (`clave_de("nvidia")`).

## Review Focus

- Una pieza editada que rompe el JS de otras (mismo `pagina.js`): el error debe localizarse en la pieza y volver al modelo como reparación técnica. Prueba en la Task 2.
- El modelo pide una pieza que no existe o un campo de contenido que no está: error claro y reintento, no excepción. Prueba en la Task 2.
- Parches que no casan (texto BUSCAR inexistente o repetido): todo o nada por archivo, con el motivo al modelo. Prueba en la Task 2.
- Página que en modo normal deja elementos con opacidad 0 tras recorrerla: fallo técnico. Prueba en la Task 1.
- Página demasiado lenta: fallo técnico si los fps medidos al recorrerla bajan del umbral. Prueba en la Task 1.

---

### Task 1: Rendimiento y verificación en modo normal

**Files:**
- Modify: `prototipos/coder-piezas/tres/escena.js`, `prototipos/coder-piezas/piezas/{tarjetas-escenario,portada-objeto}/pieza.js`, `prototipos/coder-piezas/capturar.py`
- Create: `prototipos/coder-piezas/verificar.py` (+ `pruebas/test_verificar.py`)

**Interfaces:**
- Produces: `verificar(carpeta_web) -> dict` con `{"errores_consola": [...], "ocultos": [selectores con opacidad 0 tras recorrer], "fps": {"portada": n, "tarjetas": n}}`. Recorre la página en modo normal (sin `captura=1`) desde Electron, haciendo scroll real por pasos, y mide fps contando cuadros durante 2 s en la portada y en el bloque de tarjetas. En Electron oculto `requestAnimationFrame` no corre: comprobar qué funciona en esta máquina (ventana fuera de pantalla, `backgroundThrottling: false`, `setFrameRate`) y dejarlo documentado.
- Rendimiento: un solo `WebGLRenderer` compartido por todas las escenas de figura de la página (dibujar cada escena en su rectángulo con `setScissor`/`setViewport` sobre un lienzo fijo detrás del contenido, o en el renderer compartido y copiar a su canvas con `drawImage`: elegir la que dé más fps y documentarlo); escenas fuera de pantalla no se dibujan; `devicePixelRatio` tope 1,25; bloom a media resolución; el grano de las tarjetas procedurales se genera una vez y se reutiliza (no ruido por cuadro).

- [ ] **Step 1:** Test `test_verificar.py` sobre una web de prueba con un elemento que nunca se revela → `ocultos` no vacío; sobre `salida/rio` → `ocultos == []` y `errores_consola == []`.
- [ ] **Step 2:** Medir fps de `umbral` y `rio` antes de tocar nada (anotar).
- [ ] **Step 3:** Implementar el renderer compartido y el resto de recortes; reensamblar; medir otra vez. Objetivo: `umbral` ≥ 2× los fps de antes y sin cambios visibles en las capturas de 1440 (comparar a ojo `av020`, `av025`, `av050`).
- [ ] **Step 4:** Pruebas existentes (`node --test pruebas/*.test.mjs`, unittest) en verde.

### Task 2: Componer y editar con el modelo

**Files:**
- Create: `prototipos/coder-piezas/componer.py`, `prototipos/coder-piezas/pruebas/test_componer.py`
- Modify: `prototipos/coder-piezas/ensamblar.py` (admitir `piezas_editadas/` y `propio.js`)

**Interfaces:**
- Consumes: de `prototipos/figura-generada/probar.py` (importado vía `sys.path`): `crear_proveedor`, `llamar`, `_vision`, `PETICIONES`, `EXENTAS`, `LimitePeticiones`, `CuotaAgotada`, `NoCabe`, `aplicar_parches`, `extraer_json`, `numerar`. De Task 1: `verificar`. Del paso 1: `ensamblar(ruta_json, salida, piezas_editadas=None)`.
- Produces: `componer(plan: str, modelo: str, rondas=3, max_peticiones=12, carpeta=None) -> dict` (informe en `salida/composicion/<marca>-<modelo>/informe.json`) y CLI `python componer.py --plan planes/<nombre>.md --modelo nemotron|gpt-oss|gemini`.
- Fase **componer**: el modelo recibe el plan, el catálogo (resumen de cada `pieza.json`: nombre, frase, usar_cuando, contenido que pide), las bases de figura del catálogo del kit, los seis criterios del usuario (textuales del spec) y el historial de direcciones ya usadas (`salida/composicion/historial.json`); devuelve el JSON de web del paso 1. Se valida con `validarDireccion` y con las comprobaciones de `ensamblar`; errores → reintento (máx. 2).
- Fase **editar**: el modelo recibe el JSON aprobado y, numerado, el código de las piezas elegidas; devuelve PLAN + grupos `ARCHIVO: piezas/<pieza>/<archivo>` seguidos de bloques `<<<BUSCAR … === … >>>REEMPLAZAR`, y opcionalmente `ARCHIVO: propio.js` con un bloque ```js``` con la lógica propia de la página (se carga al final de `pagina.js`; puede usar `DARK.vida` y `DARK.piezas`). Las ediciones se aplican a copias en `salida/<web>/piezas_editadas/`; todo o nada por archivo.
- Fase **verificar y evaluar**: `ensamblar` → `verificar` (errores, ocultos, fps) → si hay fallo técnico, reparación con el error y las líneas numeradas del archivo culpable (máx. 3 por ronda, exentas del tope) → `capturar` (avances 0, .25, .5, .75, 1 a 1440 y 0,5 a 390) → visión: por cada captura, puntuación 0-10 de los seis criterios (vida sutil, movimiento coherente, contraste de dos colores, coherencia visual, espacio y escala, tarjetas de escenario y no de relleno) con defectos concretos; media por criterio. Aprobada con media ≥ 7 y ningún criterio < 5. Si no, la siguiente ronda vuelve a «editar» con los defectos.
- Métrica de edición real (como el banco de figuras): % de líneas tocadas en las piezas y tamaño de `propio.js`, en el informe.

- [ ] **Step 1: Write the failing tests** (sin red, con proveedores falsos como `probar.prueba_edicion`): `test_pieza_inexistente_reintenta` (el primer JSON pide la pieza `no-existe`, el segundo es válido → 2 peticiones y web ensamblada); `test_parche_que_no_casa_no_toca_el_archivo`; `test_error_en_pieza_editada_vuelve_como_reparacion` (un parche introduce `throw` en `cierre/pieza.js` → la siguiente petición nombra `cierre/pieza.js` y la línea); `test_aprobacion_por_criterios` (medias 8,8,7,7,9,6 → aprobada; 9,9,9,9,9,4 → no).
- [ ] **Step 2:** Run `python -m unittest discover -s prototipos/coder-piezas/pruebas` → FAIL.
- [ ] **Step 3:** Implementar `componer.py` y el cambio de `ensamblar.py`.
- [ ] **Step 4:** Run → PASS (y las de Node siguen en verde).

### Task 3: Medir con los modelos

**Files:**
- Create: `prototipos/coder-piezas/planes/{barberia,fotografa,finanzas,espacio}.md`

- [ ] **Step 1:** Escribir cuatro planes cortos al estilo de lo que produce Tareas (qué es, para quién, qué debe mostrar, tono): la Barbería La Zona (para comparar con la web hecha a mano), el portfolio de una fotógrafa de montaña (sin 3D), la landing de una app de finanzas personales con cifras vivas, y «una página inmersiva sobre el espacio, con estrellas, agujeros negros y cuerpos celestes» (el pedido original del usuario).
- [ ] **Step 2:** Ejecutar cada plan con Nemotron; los dos primeros también con gpt-oss y Gemini (si hay cuota; si no, anotarlo). Log en `salida/composicion/log.txt` (salida con `python -u`).
- [ ] **Step 3:** Mosaico `salida/composicion/mosaico.png`: una fila por plan, columna por modelo, mejor ronda en `av000` y `av050`, con nota media, aprobada sí/no, % de edición y tamaño de `propio.js`.
- [ ] **Step 4:** Informe con las cifras reales y las rutas de las webs para que el usuario las abra.
