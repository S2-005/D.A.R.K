# Paso 3: integración del compositor de piezas en el coder — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que `tool_escribir_codigo` pueda componer webs con las piezas del prototipo (dirección de arte propia, con o sin 3D, lógica distinta por página) en vez de pasar siempre por la plantilla inmersiva, sin romper el camino actual.

**Architecture:** Las piezas y el ensamblador salen de `prototipos/coder-piezas/` a `dark_python/especialistas/kit/piezas/`. Un módulo nuevo `especialistas/compositor_web.py` porta las fases de `componer.py` (componer, editar con parches BUSCAR/REEMPLAZAR, reparar) pero llama a los modelos por la cadena de proveedores que ya existe (roles `codigo`, `texto`, `vision`), no por proveedores fijos. Una opción de configuración, apagada por defecto, decide qué camino toma una web; si el compositor falla, cae al camino actual.

**Tech Stack:** Python 3.12, `unittest`, Electron oculto para capturas (`revisor_visual.py`), JS clásico de las piezas.

**Spec:** `docs/superpowers/specs/2026-12-09-coder-piezas-design.md` (secciones 3-5 y paso 3 del orden de construcción). Prototipo y banco: `docs/superpowers/plans/2026-12-09-prototipo-coder-piezas.md` y `2026-12-09-banco-composicion.md`.

## Global Constraints

- Código, comentarios y documentación en español; el estilo del código que rodea al cambio.
- El camino actual (`generar_web_inmersiva`, `validar_mundo`, generador `vanilla`) **sigue funcionando y sigue siendo el predeterminado**. Los tests actuales siguen pasando (`tests.test_coder`, `tests.test_especialista_contrato`, `tests.test_figuras_edicion`).
- Modelos gratuitos primero; ningún camino nuevo puede depender de uno de pago. El 429 por minuto no rompe el trabajo (modo paciente que ya existe en `proveedores/llm/remoto.py`).
- Aprobación visual: media ≥ 7/10 en los seis criterios y ninguno < 5 (o ≥ la de `referencia.json` − 0,3, como en el banco). Como máximo 3 rondas visuales; las reparaciones técnicas no cuentan para ese tope.
- Sin ronda técnica válida: se entrega la última versión que funcionaba y se avisa. Sin modelo de visión: solo verificación técnica y se avisa.
- Contraste mínimo 4,5:1 entre texto y fondo; el acento se distingue por tono.
- Ningún consumidor escribe URLs ni llama a `requests`: el patrón contrato/fábrica/fachada se respeta (los tests de frontera por AST no deben romperse).
- No se pide al usuario comandos ni rutas. Sin commit hasta que el usuario lo pida.

## Review Focus

- Una pieza editada por el modelo rompe el JS de otra (mismo `pagina.js`): el error se localiza en la pieza y vuelve al modelo como reparación técnica. Prueba en la Task 2.
- El modelo pide una pieza o una figura que no existe, o un campo de contenido ausente: error claro y reintento, no excepción. Prueba en la Task 2.
- Parches que no casan (BUSCAR inexistente o repetido): todo o nada por archivo, con el motivo al modelo. Prueba en la Task 2.
- Con la opción apagada, `tool_escribir_codigo` se comporta exactamente como hoy. Prueba en la Task 4.
- El compositor falla o se queda sin cuota a mitad: no queda una carpeta a medias; se cae al camino actual y se dice. Prueba en la Task 4.
- La web abre con doble clic en Electron (`file://`), sin recursos externos. Prueba en la Task 1 y comprobación en la Task 6.

---

### Task 1: Kit de piezas dentro de `dark_python`

**Files:**
- Create: `dark_python/especialistas/kit/piezas/` (copia de `prototipos/coder-piezas/{piezas,nucleo,tres,fuentes}` con sus `pieza.json`), `dark_python/especialistas/piezas_kit.py`
- Test: `tests/test_piezas_kit.py`

**Interfaces:**
- Produces: `catalogo_piezas() -> list[dict]` (nombre, descripción, campos de contenido, variantes), `validar_web(web: dict) -> list[str]` (errores; lista vacía = válida), `ensamblar_web(web: dict, destino: str) -> str` (devuelve la ruta de `index.html`; escapa el contenido; no deja `{{`), `texto_catalogo() -> str` (lo que ve el modelo).
- Consumes: ninguna.

- [ ] **Step 1: Tests** — `test_el_catalogo_lista_las_piezas_del_prototipo`, `test_validar_web_nombra_la_pieza_inexistente`, `test_validar_web_nombra_el_campo_que_falta`, `test_ensamblar_escapa_html_del_contenido` (`<b>` sale como `&lt;b&gt;`), `test_ensamblar_no_deja_llaves_sin_resolver`, `test_el_ensamblado_no_usa_recursos_externos` (ningún `http://` ni `https://` en `index.html`, `estilos.css`, `pagina.js`).
- [ ] **Step 2:** `python -m unittest tests.test_piezas_kit` → FAIL.
- [ ] **Step 3:** Copiar (sin borrar el prototipo) las piezas y portar `ensamblar.py`, `validar_web` y `catalogo_piezas` de `componer.py` a `piezas_kit.py`. Las figuras 3D se resuelven con `figuras_kit.py`, que ya existe; no se duplican.
- [ ] **Step 4:** el mismo comando → PASS.

### Task 2: Compositor `compositor_web.py`

**Files:**
- Create: `dark_python/especialistas/compositor_web.py`
- Test: `tests/test_compositor_web.py`

**Interfaces:**
- Consumes: `piezas_kit.validar_web/ensamblar_web/texto_catalogo`; la fachada de LLM del especialista (`preguntar` por rol `codigo`/`texto`) inyectada como parámetro, no importada directamente.
- Produces: `class CompositorWeb(llm, historial_ruta)` con `componer(plan: str, destino: str) -> InformeComposicion` (campos: `parada`, `entrega`, `rondas`, `peticiones`, `avisos`), y funciones puras `parsear_edicion`, `aplicar_edicion`, `localizar_culpable` portadas tal cual de `componer.py` (con las pruebas de `prototipos/coder-piezas/pruebas/test_componer.py` adaptadas).

- [ ] **Step 1: Tests** — con un `llm` falso que devuelve respuestas guionadas: `test_compone_una_web_valida_a_la_primera`, `test_pieza_inexistente_se_devuelve_al_modelo_y_se_reintenta`, `test_parche_que_no_casa_no_toca_el_archivo` (todo o nada), `test_error_de_js_se_atribuye_a_la_pieza_culpable`, `test_sin_ronda_tecnica_valida_entrega_la_ultima_que_funcionaba`, `test_las_reparaciones_tecnicas_no_cuentan_para_el_tope`.
- [ ] **Step 2:** `python -m unittest tests.test_compositor_web` → FAIL.
- [ ] **Step 3:** Portar `fase_componer`, `fase_editar`, `reparar` y el bucle de rondas de `componer()`. Sustituir `pedir_modelo`/`llamar` por `self.llm.preguntar(rol, system, user)`, conservando la pausa y el reintento ante respuesta vacía. Los contadores globales `PETICIONES`/`EXENTAS` del banco pasan a atributos de la instancia.
- [ ] **Step 4:** el mismo comando → PASS.

### Task 3: Verificación técnica y evaluación visual

**Files:**
- Modify: `dark_python/especialistas/revisor_visual.py` (recorrido con scroll real y medición de fps, si no existe)
- Create: `dark_python/especialistas/evaluador_web.py`
- Test: `tests/test_evaluador_web.py`

**Interfaces:**
- Produces: `verificar_tecnica(carpeta_web) -> dict` con `{"errores_consola": [...], "ocultos": [...], "fps": {...}}` (como `prototipos/coder-piezas/verificar.py`), y `evaluar_visual(pngs, llm_vision) -> dict` con las seis medias y `aprobada: bool` (usa `preguntar_sobre_imagen` de `proveedores/llm/fabrica.py`).
- Consumes: capturas de `revisor_visual.py`; `referencia.json` copiado a `kit/piezas/`.

- [ ] **Step 1: Tests** — `test_elementos_con_opacidad_cero_tras_recorrer_son_fallo`, `test_fps_bajo_el_umbral_es_fallo_tecnico`, `test_sin_modelo_de_vision_solo_hay_verificacion_tecnica_y_se_avisa`, `test_aprobada_exige_media_y_minimo`.
- [ ] **Step 2:** `python -m unittest tests.test_evaluador_web` → FAIL.
- [ ] **Step 3:** Portar `verificar.py`, `medir_vida`/`evaluar_vida` y `evaluar_visual` de `componer.py`. La verificación se hace en modo normal con scroll real, no en modo captura.
- [ ] **Step 4:** el mismo comando → PASS.

### Task 4: Enganche con opción de configuración

**Files:**
- Modify: `dark_python/especialistas/especialista_codigo.py` (`tool_escribir_codigo`, ~línea 5915), `config/online_coder.example.json`, `dark_python/contratos/especialista.py` (clave de la opción)
- Test: `tests/test_coder.py` (clase nueva `PruebasCompositorWeb`)

**Interfaces:**
- Produces: opción `compositor_piezas` en `online_coder.json` (`"apagado"` por defecto; `"webs"` lo enciende para webs inmersivas y vanilla); `EspecialistaCodigo.generar_web_compuesta(esp, ruta_contenido, destino) -> dict` con la misma forma de resultado que `generar_web_inmersiva`.
- Consumes: `CompositorWeb`, `evaluar_visual`, `verificar_tecnica`.

- [ ] **Step 1: Tests** — `test_con_la_opcion_apagada_se_usa_el_camino_actual` (mock de `generar_web_inmersiva` llamado, `generar_web_compuesta` no), `test_con_la_opcion_encendida_las_webs_van_al_compositor`, `test_si_el_compositor_falla_cae_al_camino_actual_y_lo_dice`, `test_una_app_react_nunca_va_al_compositor`.
- [ ] **Step 2:** `python -m unittest tests.test_coder.PruebasCompositorWeb` → FAIL.
- [ ] **Step 3:** En `tool_escribir_codigo`, antes de la rama `inmersivo`, leer la opción; si procede, llamar a `generar_web_compuesta` y, ante fallo del compositor, seguir por el camino actual con un aviso en el resultado. El estado del proyecto (`.dark_project.json`, mapa de piezas, huella) se escribe igual que hoy para que `modificar_ultimo_proyecto` siga funcionando.
- [ ] **Step 4:** el mismo comando y luego `python -m unittest tests.test_especialista_contrato tests.test_figuras_edicion tests.test_coder` → PASS.

### Task 5: Variedad, edición posterior y documentación

**Files:**
- Modify: `dark_python/especialistas/compositor_web.py` (historial en `~/.dark_cache/piezas_variedad.json`), `docs/specs.md` (registro de cambios)
- Test: `tests/test_compositor_web.py`

- [ ] **Step 1: Tests** — `test_el_historial_evita_repetir_variantes_entre_proyectos`, `test_el_mapa_de_piezas_permite_editar_una_pieza_despues`.
- [ ] **Step 2:** `python -m unittest tests.test_compositor_web` → FAIL.
- [ ] **Step 3:** Guardar dirección de arte y piezas usadas por proyecto y pasárselas a la fase de dirección. Anotar el cambio en el registro de versiones de `docs/specs.md`.
- [ ] **Step 4:** el mismo comando → PASS.

### Task 6: Comprobación de punta a punta con el modelo real

- [ ] **Step 1:** Con la opción encendida, pedir cuatro webs distintas por el flujo real (Tareas → Coder): barbería, finanzas, fotógrafa y espacio (los planes de `prototipos/coder-piezas/planes/`). Para cada una: abre con doble clic, errores de consola `[]`, media visual ≥ 7 o aviso claro de qué criterio falla.
- [ ] **Step 2:** Informar al usuario con las rutas y los mosaicos. Su aprobación decide si la opción pasa a encendida por defecto; el camino viejo se retira solo tras esa decisión (fuera de este plan).
