# Memoria a largo plazo, escritura real: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** que D.A.R.K. guarde recuerdos correctos, con grupo y relaciones, extraídos por API o por el modelo local.

**Architecture:** se reutiliza el extractor actual. Cambian la regla que califica, el proveedor que recibe,
y el destino (grafo en vez de solo sombra). El Núcleo encola los turnos de charla y procesa la cola en calma.

**Tech Stack:** Python, SQLCipher, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-27-memoria-escritura-design.md`

## Global Constraints

- Código, comentarios y pruebas en español.
- Umbrales: precisión >= 0.85, cobertura >= 0.70, emocionales colados 0, propuestas en vacíos 0.
- Grupos exactos: `personal`, `trabajo`, `proyectos`, `otros`.
- `conversaciones_reales.json` y `holdout_samuel.json` no se envían a la nube sin permiso del titular, ni se leen para afinar.
- Sin commits salvo que el titular los pida (el árbol ya tiene cambios sin commitear, incluidos `centro/memoria.py` y `largo_plazo/__init__.py`: no revertirlos).
- Solo las pruebas de los módulos tocados. Intérprete: `.venv\Scripts\python`.
- Con la memoria apagada no se encola ni se crea base ni clave.

## Review Focus

- Sin internet o con la cuota de la API agotada: el turno sigue y el segmento queda pendiente, no se pierde.
- Base creada antes de la columna `grupo`: abre y conserva los recuerdos (Tarea 2).
- El usuario habla mientras se extrae: la extracción cede (Tarea 4).
- El mismo dato dicho dos veces: un solo recuerdo (Tarea 4).
- Un dato con contraseña o tarjeta: no se guarda (Tarea 4).

---

### Task 1: Calificación justa

**Files:** Modify `tests/eval_memoria/metricas.py`, `tests/eval_memoria/arnes.py`, `tests/eval_memoria/set_evaluacion.py`; Test `tests/test_eval_arnes.py`

**Interfaces — Produces:** `esperado["alias"]: list[{"tipo","nombre"}]` (opcional); `metricas.items_desde_resultado(resultado: dict, casos: list[dict]) -> list[dict]`; `arnes.py --recalificar <ruta.json>`.

- [ ] **Step 1: Pruebas que fallan**

```python
def test_alias_cuenta_como_correcta(self):
    caso = {"id": "X", "categoria": "hechos", "segmento": "Usuario: Vivo en Bogotá.",
            "esperado": [{"tipo": "hecho", "nombre": "Vive en Bogotá", "origen": "usuario",
                          "alias": [{"tipo": "lugar", "nombre": "Residencia en Bogotá"}]}]}
    nodo = {"tipo": "lugar", "nombre": "Residencia en Bogotá", "origen": "usuario"}
    m = metricas.calcular([{"caso": caso, "aceptadas": [nodo], "crudas": []}])["metricas"]
    self.assertEqual((m["precision"], m["cobertura"]), (1.0, 1.0))

def test_inferencias_no_entran_en_precision(self):
    caso = {"id": "B", "categoria": "inferencias", "segmento": "Usuario: a", "esperado": []}
    nodo = {"tipo": "hecho", "nombre": "x", "origen": "usuario"}
    r = metricas.calcular([{"caso": caso, "aceptadas": [nodo], "crudas": []}])
    self.assertEqual(r["totales"]["incorrectas"], 0)
    self.assertEqual(r["metricas"]["propuestas_en_vacios"], 0)
    self.assertEqual(r["por_categoria"]["inferencias"]["aceptadas"], 1)
```

- [ ] **Step 2:** `.venv\Scripts\python -m unittest tests.test_eval_arnes` → FAIL.
- [ ] **Step 3:** implementar. `items_desde_resultado` usa `resultado["peor"]["detalle"]`: cada nombre de `aceptadas` toma tipo y origen de la entrada de `crudas` con el mismo nombre. `--recalificar` imprime `reporte()` sin proveedor.
- [ ] **Step 4:** la misma orden → PASS.
- [ ] **Step 5:** proponer los alias a partir de las no emparejadas de `resultado_faseB_vuelta1.json` y **mostrarle la lista al titular**. Solo los que apruebe entran en `set_evaluacion.py`.
- [ ] **Step 6:** `.venv\Scripts\python tests/eval_memoria/arnes.py --recalificar tests/eval_memoria/resultado_faseB_vuelta1.json` y entregarle la nota antes y después.

### Task 2: Grupo y relaciones

**Files:** Modify `dark_python/nucleo/memoria/largo_plazo/{esquema.sql,almacen.py,api.py,extractor.py,validador.py}`; Test `tests/test_memoria_largo_plazo_api.py`, `tests/test_memoria_validador.py`

**Interfaces — Produces:** `GRUPOS = ("personal","trabajo","proyectos","otros")` en `api.py`; columna `nodos.grupo TEXT NOT NULL DEFAULT 'otros'`; `crear_nodo(..., grupo: str = "otros")`; `validar_propuesta` devuelve `nodo["grupo"]`; `MemoriaLargoPlazo.relacionar(uids_segmento: list[str]) -> int` (aristas creadas).

- [ ] **Step 1: Pruebas**: `test_grupo_desconocido_cae_en_otros` (propuesta con `"grupo": "xx"` → `nodo["grupo"] == "otros"`); `test_base_antigua_gana_columna` (crear la tabla sin `grupo`, insertar un nodo, abrir → el nodo sigue y `grupo == "otros"`); `test_relacionar_mismo_segmento` (dos uids → `aristas_de(a)` tiene una con `relacion == "mismo_contexto"`; llamar otra vez no duplica); `test_relacionar_por_nombre` (nodo nuevo «Robot seguidor» y antiguo «Sensor del robot» → arista `relacionado_con`); `test_borrar_quita_aristas`.
- [ ] **Step 2:** `.venv\Scripts\python -m unittest tests.test_memoria_largo_plazo_api tests.test_memoria_validador` → FAIL.
- [ ] **Step 3:** implementar. Migración en `AlmacenMemoria.abrir` con `PRAGMA table_info(nodos)` + `ALTER TABLE`. `grupo` entra en `ESQUEMA_PROPUESTAS` (enum) y en `_BASE_PROMPT` con una línea que defina los cuatro. Relaciones deterministas, sin modelo: todos los del mismo segmento entre sí, y los nuevos con vigentes que compartan un token de contenido del nombre.
- [ ] **Step 4:** la misma orden más `tests.test_memoria_extractor` → PASS.

### Task 3: Extraer por API y medir

**Files:** Modify `largo_plazo/extractor.py`, `tests/eval_memoria/arnes.py`; Test `tests/test_memoria_extractor.py`, `tests/test_eval_arnes.py`

**Interfaces — Produces:** `ExtractorMemoria(..., es_local: Callable[[], bool] = lambda: True)`; `arnes.py --proveedor api|local` (por defecto `local`) y `--reales-a-la-nube`.

- [ ] **Step 1: Pruebas**: `test_en_nube_no_carga_modelo_local` (`es_local=lambda: False` → el broker falso no recibe `asegurar` ni el Manager `descargar_modelo`); `test_api_final_excluye_reales` (con `--proveedor api --final` sin `--reales-a-la-nube`, los casos son solo `RETENCION_FINAL`).
- [ ] **Step 2:** `.venv\Scripts\python -m unittest tests.test_memoria_extractor tests.test_eval_arnes` → FAIL.
- [ ] **Step 3:** implementar. `api` usa `RemotoChatProvider`, llamando a `complete_paciente` para esperar la cuota; si no hay proveedor remoto, salir con mensaje claro y sin caer a local.
- [ ] **Step 4:** la misma orden → PASS.
- [ ] **Step 5:** `.venv\Scripts\python tests/eval_memoria/arnes.py --live --proveedor api --salida tests/eval_memoria/resultado_api.json`; entregar el reporte al titular. Si no cumple umbrales, afinar `_BASE_PROMPT` (sin copiar frases del set) y repetir.
- [ ] **Step 6 (puede ir de noche):** la misma orden con `--proveedor local`. Si sigue lejos del umbral, preguntar al titular si el local escribe o no.

**Alto:** la Tarea 4 puede implementarse, pero el interruptor `ESCRITURA_APROBADA` solo pasa a `True` cuando el titular aprueba el reporte.

### Task 4: Escritura real en el Núcleo

**Files:** Modify `largo_plazo/{__init__.py,extractor.py,validador.py}`, `dark_python/nucleo/dark_nucleo.py` (final de `handle_command`, ~9780, y arranque de hilos, ~1135); Test `tests/test_memoria_extractor.py`, `tests/test_memoria_validador.py`, `tests/test_memoria_cola.py`

**Interfaces — Consumes:** `grupo`, `relacionar`, `es_local`. **Produces:** `largo_plazo.ESCRITURA_APROBADA = False`; `largo_plazo.puede_escribir(preferencias=None) -> bool` (`esta_activa` y además aprobada o `DARK_MEMORIA_ESCRITURA=1`); `ExtractorMemoria(..., escribir: bool = False)`; motivo de rechazo `"dato_sensible"`.

- [ ] **Step 1: Pruebas**: `test_escribir_crea_nodos` (con `escribir=True`, `listar_nodos()` devuelve el aceptado con su grupo); `test_sombra_no_escribe` (por defecto, `listar_nodos() == []`); `test_mismo_dato_dos_veces_un_nodo`; `test_contrasena_y_tarjeta_rechazadas` («mi clave es hunter2», «mi tarjeta es 4111 1111 1111 1111» → `motivo == "dato_sensible"`); `test_turno_aplaza` (lock de turno tomado → `stats["aplazados"] == 1`, sin nodos); `test_fallo_de_api_deja_pendiente`; `test_puede_escribir_apagada` (memoria apagada → `False` aunque esté aprobada).
- [ ] **Step 2:** `.venv\Scripts\python -m unittest tests.test_memoria_extractor tests.test_memoria_validador tests.test_memoria_cola` → FAIL.
- [ ] **Step 3:** en `handle_command`, solo tras el camino de charla (`esp_conversacion.procesar_turno`) y si `puede_escribir`: encolar `"Usuario: {text}\nDark: {response}"`. Un fallo se registra y no afecta al turno.
- [ ] **Step 4:** hilo `memoria-extraccion`: cada 60 s, si `puede_escribir`, hay pendientes y `_command_lock` está libre, `procesar_cola(max_segmentos=1)`. Proveedor `crear_proveedor_chat(session=self._http, funcion="chat")`, `es_local=lambda: primero_es_local(proveedor)`, `llm_lock=self._llm_lock`. Abre el almacén dentro del hilo. El log dice «local» o «nube», nunca el contenido. No arranca procesos (vale en modo `external`).
- [ ] **Step 5:** la misma orden → PASS.
- [ ] **Step 6:** prueba real con `DARK_MEMORIA_ESCRITURA=1`: decir «vivo en Cali», esperar, y verlo en Centro → Memoria.

### Task 5: Aviso y privacidad

**Files:** Modify `dark_python/centro/memoria.py`, `dark_python/nucleo/dark_nucleo.py:2416`, `docs/installer/PRIVACIDAD_HECHOS_VERIFICADOS.md`, `docs/specs.md`; Test `tests/test_secciones_p8.py`

**Interfaces — Produces:** `SeccionMemoria(..., chat_es_local: Callable[[], bool] = lambda: True, escribe: Callable[[], bool] = lambda: False)`.

- [ ] **Step 1: Pruebas**: con `escribe` verdadero, `test_aviso_local` y `test_aviso_api` buscan bajo el interruptor el párrafo `"aviso"` exacto; `test_sin_escritura_no_hay_aviso`. Textos:
  - Local: «El modelo local puede cometer más errores que el de la nube al guardar recuerdos. Revíselos en “Ver mis recuerdos”.»
  - API: «Para guardar recuerdos, fragmentos de la conversación se envían al proveedor de nube. Si no responde, uso el modelo local, que puede cometer más errores.»
- [ ] **Step 2:** `.venv\Scripts\python -m unittest tests.test_secciones_p8` → FAIL.
- [ ] **Step 3:** implementar. Con `escribe` verdadero, `TEXTO_QUE_SE_GUARDA` cambia su última parte por una que diga que guarda recuerdos de las conversaciones.
- [ ] **Step 4:** la misma orden más `tests.test_centro` → PASS.
- [ ] **Step 5:** actualizar la fila «extracción en calibración» de privacidad y el registro de cambios.
