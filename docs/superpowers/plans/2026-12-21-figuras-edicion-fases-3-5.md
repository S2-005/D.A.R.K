# Figuras editables: fases 3 a 5 — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que el coder de D.A.R.K. pueda meter en una web inmersiva una figura 3D de la biblioteca editada a la medida del plan (no solo la base tal cual), que la edición la haga Nemotron (NVIDIA) en segundo plano sin retrasar la entrega de la web, que un evaluador visual decida si la edición vale la pena, y que todo esto viva en el flujo real del usuario con sus pruebas.

**Architecture:** Fases 1-2 ya están hechas y sin comitear: catálogo de bases (`kit/figuras/catalogo.json`), envoltorio a script clásico (`figuras_kit.py`), runtime de recarga en vivo en el cliente (`kit/figuras/runtime.js`, ya sondea `estado.js` y sustituye la figura sin recargar) y el contrato acepta `{"tipo": "figura", "base": ..., "pedido": ...}` en una estación (`validar_mundo`). Lo que falta (fases 3-5, en este plan):

1. Que el modelo que compone el mundo (`_FORMA_MUNDO`/`_SYSTEM_MUNDO`) sepa que «figura» existe y cuándo pedirla con qué «pedido» (hoy esto pide un `tipo in OBJETOS_INMERSIVOS` sin ver «figura» en su catálogo: `tests/test_coder.py::test_el_catalogo_que_ve_el_modelo_nombra_cada_variante` ya la salta con el comentario «fase 3 de las figuras editables»).
2. Un rol de proveedor remoto nuevo (`"figura"`) en `proveedores/llm/remoto.py`, apuntando a Nemotron vía NVIDIA (`clave_de("nvidia")`), reusando el patrón ya existente de `online_coder.json` (sin inventar un cliente HTTP nuevo: ya es genérico por `base_url`+`api_key`+`<rol>_model`).
3. Un editor de figuras en segundo plano: cuando una estación trae `pedido`, tras entregar la web (v1 ya se ve y el runtime ya sondea), un hilo aparte pide a Nemotron que edite el código base con parches BUSCAR/REEMPLAZAR (mismo formato que ya usa el banco de pruebas en `prototipos/figura-generada/probar.py::ejecutar_edicion`, adaptado para no depender de ese prototipo), repara técnicamente si hace falta, y publica la v2 con `figuras_kit.escribir_figura`/`escribir_estado` solo si pasa el evaluador visual. Si todo falla, se queda la v1 (ya buena) y `estado.js` se marca `terminado=True` igualmente: el runtime nunca debe sondear para siempre.
4. El evaluador visual de una figura sola reutiliza tal cual `especialistas/revisor_visual.revisar_url` (captura con Electron oculto + crítica con el rol «vision» ya configurado) contra una página de vista previa nueva (`kit/figuras/vista.html`, adaptada caso por caso de `prototipos/figura-generada/pagina.html` + el `materiales.js` que ya vive en `kit/figuras/`), con una dirección visual y unos criterios de aceptación propios del pedido. No hace falta el detector de «copia sin más» del banco de pruebas de la biblioteca (eso probaba que un modelo editaba de verdad para decidir si una base entraba al catálogo; aquí el catálogo ya es de confianza, solo se juzga si la edición cumple el pedido).
5. Aviso al usuario y al estado del proyecto de que las figuras se siguen puliendo solas, y las pruebas/documentación que faltan.
6. Ampliar muchísimo el catálogo de bases de la biblioteca (hoy solo 4: planeta, agujero_negro, estrella, nebulosa): el mismo proceso ya probado en `prototipos/figura-generada` (Gemini genera desde cero, capturas, el usuario juzga a ciegas, si gusta entra en `kit/figuras/biblioteca/`), no algo que el coder haga solo.

**Tech Stack:** Python 3.12 (`dark_python/especialistas/`, `dark_python/proveedores/llm/`), JavaScript clásico sin build (figuras y runtime), Electron oculto ya existente (`revisor_visual`), unittest (`tests/`) y pytest donde ya se use ese patrón en `dark_python/`.

**Spec:** No hay documento de diseño propio: la arquitectura ya estaba decidida y en parte comiteada en `dark_python/contratos/especialista.py` (`BASES_FIGURA`, `validar_mundo`) y probada en `prototipos/figura-generada/` (memoria `figuras-coder-biblioteca-editable`); este plan solo conecta las piezas que ya existen. Relacionado: `docs/superpowers/specs/2026-12-09-coder-piezas-design.md` (apartado de figuras del coder de piezas, un sistema hermano distinto del mundo inmersivo).

## Global Constraints

- Español en código, comentarios, textos y documentación; sin comentarios que expliquen el qué, solo el porqué cuando no sea obvio.
- Sin commit durante la implementación salvo que el usuario lo pida explícitamente (como en el resto de este prototipo).
- Modelos gratuitos por defecto; NVIDIA solo con la clave del Administrador de credenciales (`clave_de("nvidia")`), nunca en claro, nunca repetida en logs.
- Ninguna figura rota puede impedir la entrega de la web: la v1 (base sin editar) ya es válida y se entrega siempre; la edición es una mejora que puede no llegar.
- `kit/figuras/estado.js` debe terminar siempre con `terminado=True` para los ids que tuvo, pase lo que pase en la edición (si no, `runtime.js` sondea cada 4 s para siempre).
- Nunca llamar directamente a `requests`/una URL del proveedor fuera de `proveedores/llm/`: todo pasa por `crear_proveedor_trabajo`/`RemotoChatProvider`, como ya hace el resto de `especialista_codigo.py`.
- Las pruebas que ya pasan (`tests/test_coder.py`, `tests/test_especialista_contrato.py`) siguen en verde en todo momento.

## Review Focus

- El objeto `tipo: "figura"` con base `nebulosa` puede confundirse con el objeto `tipo: "nebulosa"` que ya existe (dos cosas con el mismo nombre, una la base de una figura y otra un objeto del catálogo de siempre): el texto del catálogo debe distinguirlos explícitamente. Prueba en la Task 1.
- Un pedido vacío o ausente no debe lanzar ningún hilo de edición ni gastar ninguna petición: coste cero cuando el usuario no pidió nada especial. Prueba en la Task 3.
- Si Nemotron no está configurado, la cuota está agotada o el hilo lanza una excepción no prevista, `estado.js` debe terminar en `terminado=True` igualmente (ver arriba). Prueba en la Task 3.
- Dos estaciones con figura en la misma web no deben compartir código de edición de forma que un fallo en una tire la otra, ni mezclar sus ids/versiones. Prueba en la Task 3.
- Una web con varias figuras y sin Electron disponible en la máquina (revisor visual degradado) debe seguir publicando v1 de todas sin colgarse ni lanzar. Prueba en la Task 4.

---

### Task 0: ampliar el catálogo de bases de la biblioteca

**Files:**
- Create: `prototipos/figura-generada/salida/edicion/.../figura.js` (generaciones, no se comitean: ya están fuera de git)
- Modify: `dark_python/especialistas/kit/figuras/biblioteca/<nombre>.js` (una por base aprobada)
- Modify: `dark_python/especialistas/kit/figuras/catalogo.json` (una entrada por base aprobada, con su `descripcion` y `capas`)
- Modify: `dark_python/contratos/especialista.py` (`BASES_FIGURA`, añade los nombres aprobados)
- Test: ampliar `tests/test_especialista_contrato.py` si ya comprueba que `BASES_FIGURA` coincide con el catálogo (si no existe esa prueba, créala: es la que el comentario de `figuras_kit.py` pide — «una prueba verifica que esta lista coincide con el catálogo»)

**Interfaces:**
- Consumes: `prototipos/figura-generada/probar.py::ejecutar(figura, rondas, modelo_nombre="gemini", ...)` (genera una base desde cero con capturas y juicio por visión; ya probado, no se reinventa).
- Produces: nuevas entradas en `BASES_FIGURA`/`VARIANTES["figura"]`/`catalogo.json`/`kit/figuras/biblioteca/`, que las Tasks 1-5 ya consumen tal cual (no les importa cuántas bases haya).

Propuesta de temas nuevos (mi criterio, a corregir): `luna` (cráteres, fases, una sonda en órbita), `cometa` (núcleo + cola de gas y polvo que reacciona al viento solar), `galaxia` (espiral con núcleo brillante y brazos), `estacion_espacial` (anillos que rotan, paneles solares — cubre lo técnico sin chocar con «hipercubo»), `portal` (anillo con un vórtice/lente — cubre transformación/conexión), `supernova` (onda de choque en expansión). Se evitan nombres que ya usa `OBJETOS_INMERSIVOS` (nucleo, hipercubo, cristal, anillos, terreno) para no repetir la ambigüedad de «nebulosa» que ya tiene la base actual.

- [ ] **Step 1:** Confirma con el usuario (o ajusta) la lista de temas antes de gastar peticiones: enséñale el plan de esta task, no generes a ciegas.
- [ ] **Step 2:** Por cada tema aprobado, ejecuta `prototipos/figura-generada/probar.py::ejecutar(tema, rondas=4, modelo_nombre="gemini")` (gemini es el que mejor generó desde cero en las pruebas del 2026-12-08, ver memoria `figuras-coder-biblioteca-editable`); si la cuota de Gemini se agota a mitad, sigue con `gpt-oss` y repite luego los que salieron flojos.
- [ ] **Step 3:** Con el mosaico (`mosaico(...)` o las capturas de la mejor ronda de cada tema), enseña los candidatos al usuario (como ya se hizo con el agujero negro → agujero blanco) y que elija cuáles entran, a ciegas si hace falta para no sesgar el juicio.
- [ ] **Step 4:** Por cada candidato aprobado: copia su `figura.js` a `kit/figuras/biblioteca/<nombre>.js` (código `export function crearFigura(...)`, el mismo formato que las 4 bases actuales), añade su entrada a `catalogo.json` (nombre, descripción, capas — mira cómo están descritas las 4 actuales para el tono) y añade `<nombre>` a `BASES_FIGURA` en `contratos/especialista.py`.
- [ ] **Step 5:** Ejecuta `node --check` sobre cada `biblioteca/<nombre>.js` nuevo (o reusa `figuras_kit._comprobar_sintaxis` en una prueba) y la prueba que verifica `BASES_FIGURA` contra el catálogo; confirma verde antes de seguir con la Task 1 (su catálogo de prompt listará las bases que haya en ese momento).

### Task 1: «figura» entra en el catálogo que ve el modelo

**Files:**
- Modify: `dark_python/especialistas/especialista_codigo.py` (constante `_FORMA_MUNDO`, línea ~2190 en adelante)
- Modify: `tests/test_coder.py` (`test_el_catalogo_que_ve_el_modelo_nombra_cada_variante`, línea ~598)

**Interfaces:**
- Consumes: `contratos.especialista.VARIANTES["figura"]` (ya existe, == `BASES_FIGURA`), `contratos.especialista.BASES_FIGURA`.
- Produces: nada nuevo; solo texto que las fases siguientes (el editor) leerán indirectamente a través de lo que el modelo escriba en `estacion["objeto"]["pedido"]`.

- [x] **Step 1:** En `tests/test_coder.py::test_el_catalogo_que_ve_el_modelo_nombra_cada_variante`, quita `"figura"` de la lista que se salta (línea ~603) y deja solo `"ninguno"`; añade una aserción de que `_FORMA_MUNDO` distingue la base `nebulosa` de la figura del objeto `nebulosa` de siempre (por ejemplo, comprobando que el bloque de «figura» menciona la palabra «base» o «biblioteca» junto a «nebulosa»).
- [x] **Step 2:** Ejecuta `python -m unittest tests.test_coder.PruebaMundoInmersivo.test_el_catalogo_que_ve_el_modelo_nombra_cada_variante -v` (ajusta el nombre de la clase al real) y confirma que falla por la línea que falta en `_FORMA_MUNDO`.
- [x] **Step 3:** Añade al catálogo de `_FORMA_MUNDO` (junto a las demás líneas `- tipo (variantes): explicación`) una línea para «figura» con exactamente `figura (planeta | agujero_negro | estrella | nebulosa)` seguida de una frase que diga: es una figura 3D de la biblioteca del coder, más detallada y cara que los objetos de arriba (incluida su propia «nebulosa», que es una base distinta y más elaborada que el objeto «nebulosa» de más arriba); úsala solo cuando el pedido pida una forma concreta y específica que el catálogo de siempre no cubre bien (un planeta real con anillos, una estrella de neutrones, un agujero negro con disco). Añade también que el objeto admite un campo opcional `"pedido"` (hasta unas 120 letras) describiendo QUÉ debe tener de distinto esa figura en concreto (visual, concreto, editable: «con un segundo anillo más fino e inclinado», no «que impresione»).
- [x] **Step 4:** Añade `"base": "una del catálogo de figura"` y `"pedido": "opcional, solo si tipo es figura"` al esqueleto JSON de `_FORMA_MUNDO` (junto a `"ficha"`, `"satelites"`, `"fotos"` que ya están condicionados a su tipo).
- [x] **Step 5:** Ejecuta la prueba de nuevo y confirma que pasa. Ejecuta además `python -m unittest tests.test_coder` completo para confirmar que nada más se rompió (el catálogo lo usan otras pruebas de variedad/repetición).

### Task 2: rol de proveedor «figura» (Nemotron / NVIDIA)

**Files:**
- Modify: `dark_python/proveedores/llm/remoto.py` (`CLAVE_MODELO_POR_ROL`, línea ~119)
- Modify: `config/online_coder.example.json` (nueva entrada de ejemplo)
- Create: `dark_python/proveedores/llm/tests/test_remoto_roles.py` (pytest; primera prueba de este módulo, no existía carpeta `tests/` ahí)

**Interfaces:**
- Consumes: `proveedores.llm.remoto._leer_config`, `proveedores.llm.remoto.CLAVE_MODELO_POR_ROL`, `proveedores.llm.fabrica.crear_proveedor_trabajo`.
- Produces: rol `"figura"` disponible para `crear_proveedor_trabajo("figura", ...)`, que la Task 3 usará.

- [x] **Step 1: Write the failing test** en `dark_python/proveedores/llm/tests/test_remoto_roles.py`. Antes de escribirla, lee `_ruta_config()` en `remoto.py` para usar el mecanismo real de redirección de ruta en pruebas (variable de entorno o parámetro ya previsto) en vez de adivinarlo:
  ```python
  def test_rol_figura_existe_y_lee_su_modelo(monkeypatch, tmp_path):
      cfg = {"enabled": True, "providers": [{
          "name": "nvidia-nemotron", "provider": "nvidia", "api_key": "x",
          "figura_model": "nvidia/nemotron-3-ultra-550b-a55b"}]}
      ruta = tmp_path / "online_coder.json"
      ruta.write_text(json.dumps(cfg), encoding="utf-8")
      # usar aquí el mecanismo real que _ruta_config() ya ofrezca para apuntar a `ruta`
      remoto._cache_config = None
      assert "figura" in remoto.CLAVE_MODELO_POR_ROL
      cfg_leida = remoto._leer_config()
      assert cfg_leida["por_rol"]["figura"][0]["model"] == "nvidia/nemotron-3-ultra-550b-a55b"
  ```
- [x] **Step 2:** Ejecuta `python -m pytest dark_python/proveedores/llm/tests/test_remoto_roles.py -v` y confirma que falla (`"figura"` no está en `CLAVE_MODELO_POR_ROL`).
- [x] **Step 3:** Añade `"figura": "figura_model"` a `CLAVE_MODELO_POR_ROL` en `remoto.py`.
- [x] **Step 4:** Añade a `config/online_coder.example.json` una entrada de ejemplo:
  ```json
  {
    "name": "nvidia-nemotron",
    "provider": "nvidia",
    "base_url": "https://integrate.api.nvidia.com/v1",
    "credencial": "nvidia",
    "figura_model": "nvidia/nemotron-3-ultra-550b-a55b"
  }
  ```
- [x] **Step 5:** Ejecuta la prueba y confirma que pasa; ejecuta el resto de pruebas que toquen `remoto.py` para confirmar que no se rompió nada.

### Task 3: editor de figuras en segundo plano

**Files:**
- Create: `dark_python/especialistas/figuras_edicion.py`
- Modify: `dark_python/especialistas/especialista_codigo.py` (`_ensamblar_inmersivo`, línea ~5195-5206: hoy escribe v1 y marca `terminado=True` siempre; debe marcar `terminado=False` y lanzar el editor cuando haya `pedido`)
- Test: `tests/test_figuras_edicion.py` (nuevo)

**Interfaces:**
- Consumes: `figuras_kit.codigo_base`, `figuras_kit.escribir_figura`, `figuras_kit.escribir_estado` — `proveedores.llm.fabrica.crear_proveedor_trabajo("figura", ...)` — de `prototipos/figura-generada/probar.py`: **no se importa** (vive fuera de `dark_python`, es un prototipo); se portan a `figuras_edicion.py` las partes genéricas que hagan falta (`numerar(codigo)`, el formato de parches BUSCAR/REEMPLAZAR — lee esas funciones en `probar.py` líneas 928-947 antes de escribir las nuevas, son puro texto, sin dependencias del banco).
- Produces: `figuras_edicion.editar_en_segundo_plano(carpeta_kit: str, pedidos: list[dict], log=print) -> threading.Thread | None` donde cada `pedido` es `{"id": str, "base": str, "pedido": str}`. Devuelve `None` sin hacer nada si ningún pedido tiene texto. Si hay al menos uno, lanza un hilo **daemon**, no bloqueante, y lo devuelve (para que las pruebas puedan hacer `.join()`). El hilo nunca propaga una excepción fuera de sí mismo y siempre termina llamando `figuras_kit.escribir_estado(carpeta_kit, versiones, terminado=True)` para los ids que recibió, en un `finally`.
- Dentro del hilo, por cada figura con pedido (secuencialmente, no en paralelo, para no agotar la cuota de una sola clave): pide la edición a Nemotron con el código base numerado y el pedido (prompt adaptado de `probar.py::pedir_edicion`, sin su infraestructura de rondas visuales ciegas: aquí basta 1 intento de edición + hasta 2 reparaciones técnicas si `node --check` falla), valida sintaxis, y si pasa, pide el juicio visual (Task 4) antes de publicar; si no pasa nada de eso, no publica nada (se queda la v1).

- [x] **Step 1: Write the failing tests** en `tests/test_figuras_edicion.py`, con un proveedor y un evaluador falsos (igual que `tests/test_coder.py` ya hace con `coder._llamar_online = Mock(...)`, no con red real):
  - `test_sin_pedido_no_lanza_nada`: `editar_en_segundo_plano(kit, [{"id": "e1", "base": "estrella", "pedido": ""}])` devuelve `None` y no toca `kit/figuras/e1.js` más allá de lo que ya puso la Task previa.
  - `test_edicion_aprobada_publica_v2`: proveedor falso devuelve un parche válido, evaluador falso aprueba → tras `.join()`, `kit/figuras/e1.js` contiene el código editado en v2 y `estado.js` dice `{"e1": 2}` con `terminado: true`.
  - `test_edicion_rechazada_se_queda_en_v1`: evaluador falso rechaza → `e1.js` sigue en v1, `estado.js` dice `{"e1": 1}, terminado: true`.
  - `test_sin_proveedor_nvidia_termina_igual`: `crear_proveedor_trabajo` devuelve `None` (sin clave configurada) → no lanza, `estado.js` termina en `terminado: true` con la v1.
  - `test_dos_figuras_no_se_mezclan`: dos pedidos con ids distintos, uno aprobado y otro rechazado → cada `estado.js`/`<id>.js` refleja lo suyo.
- [x] **Step 2:** Ejecuta `python -m unittest tests.test_figuras_edicion -v` y confirma que fallan (el módulo no existe).
- [x] **Step 3:** Implementa `figuras_edicion.py`: el bucle de edición+reparación+evaluación descrito arriba, con los `try/except/finally` que garantizan el `terminado=True` final. Documenta en un comentario por qué va secuencial (una clave, un cooldown compartido) y por qué el hilo es daemon (no debe impedir que el proceso del Núcleo termine).
- [x] **Step 4:** Conecta `_ensamblar_inmersivo` en `especialista_codigo.py`: donde hoy escribe `figuras_kit.escribir_estado(kit, versiones_figuras, terminado=True)` sin condiciones, cambia a `terminado=not any(pedido para alguna estación)` y, si hay pedidos, llama `figuras_edicion.editar_en_segundo_plano(kit, pedidos, log=...)` tras devolver el resultado de `generar_web_inmersiva` (el hilo se lanza antes de que el método retorne, pero no se espera: revisa que no quede atrapado dentro de `@_un_proyecto_a_la_vez`, que es un lock por proceso, no por hilo — el hilo de edición no debe intentar adquirirlo).
- [x] **Step 5:** Ejecuta `python -m unittest tests.test_figuras_edicion` y confirma que pasan; ejecuta `python -m unittest tests.test_coder tests.test_especialista_contrato` completos para confirmar que la generación normal (sin pedidos) no cambió de comportamiento.

### Task 4: evaluador visual de una figura sola

**Files:**
- Create: `dark_python/especialistas/kit/figuras/vista.html` (adaptada de `prototipos/figura-generada/pagina.html`; `materiales.js` ya vive al lado en `kit/figuras/materiales.js`, no hace falta copiarlo)
- Modify: `dark_python/especialistas/figuras_edicion.py` (la llamada al evaluador, dejada pendiente en la Task 3)
- Test: ampliar `tests/test_figuras_edicion.py` con el caso de evaluación real contra un `revisor_visual.revisar_url` simulado

**Interfaces:**
- Consumes: `especialistas.revisor_visual.revisar_url(url, carpeta_salida, direccion_visual, criterios_aceptacion, session=None, log=print) -> dict` (ya existe, sin cambios).
- Produces: `figuras_edicion._juzgar_edicion(ruta_js_candidata, base, pedido, carpeta_tmp) -> tuple[bool, list[str]]` — `(aprobada, hallazgos)`. Construye la URL `file:///.../vista.html?figura=<ruta_js_candidata>&t=2&angulo=35` (tiempo y ángulo fijos, como ya hace `pagina.html`, para que la captura sea reproducible) y llama a `revisar_url` con:
  - `direccion_visual`: f"Una figura 3D de la biblioteca de D.A.R.K. (base «{base}»). Se pidió esta edición: «{pedido}»."
  - `criterios_aceptacion`: "La figura debe reflejar el pedido de forma clara y visible (no un cambio cosmético ni solo de color); debe seguir siendo una escena 3D coherente, sin huecos, formas imposibles ni geometría rota."

- [x] **Step 1:** Copia `prototipos/figura-generada/pagina.html` a `dark_python/especialistas/kit/figuras/vista.html`; cambia el `import("./figura.js")` fijo por uno que lea `?figura=` de la URL (una ruta relativa resoluble desde donde se abra, ya que `vista.html` se abre con `file://` igual que el resto de páginas de D.A.R.K., no una URL http). Quita el `<script type="importmap">` que apunta a `./three.module.js`/`./addons/` del prototipo y apunta a donde ya viva Three.js vendorizado en el kit instalado (revisa `especialistas/kit/inmersivo/` para reusarlo en vez de duplicarlo).
- [x] **Step 2: Write the failing test** en `tests/test_figuras_edicion.py`: con `especialistas.revisor_visual.revisar_url` sustituido por un Mock que devuelve `{"revisado": True, "aprobado": True, "hallazgos": []}`, `_juzgar_edicion(...)` devuelve `(True, [])`; con `aprobado: False, hallazgos: ["no cambió nada"]`, devuelve `(False, ["no cambió nada"])`; con `revisado: False` (sin Electron o sin modelo de visión), devuelve `(False, [...])` con un mensaje que explique que no se pudo juzgar (y la Task 3 debe tratar esto como «no publiques, pero no es un error» — la v1 se queda).
- [x] **Step 3:** Ejecuta la prueba, confirma que falla, implementa `_juzgar_edicion`, confirma que pasa.
- [x] **Step 4 (manual, no automatizable en CI sin Electron):** con Electron disponible en esta máquina, ejecuta una edición real de punta a punta (una base conocida + un pedido concreto) y mira la captura en `carpeta_tmp` a ojo antes de dar la task por buena — mismo criterio que «planear juntos lo visual»: esto lo juzga el usuario, no solo la prueba automática.

### Task 5: integrarlo en el flujo real y avisar al usuario

**Files:**
- Modify: `dark_python/especialistas/especialista_codigo.py` (`generar_web_inmersiva`, mensaje de entrega ~línea 5320-5330; `estado` del proyecto)
- Test: ampliar `tests/test_coder.py`

**Interfaces:**
- Produces: cuando la web entregada tiene alguna figura con `pedido`, el mensaje final de `generar_web_inmersiva` añade una frase («la figura de [estación] se va a seguir puliendo sola en segundo plano, ábrela de nuevo en un rato si quieres verla mejorada» o similar, en el tono de D.A.R.K.); `estado["figuras_en_edicion"] = [ids...]` en `.dark_project.json` mientras el hilo siga vivo (para que una consulta posterior del Núcleo pueda saber si ya terminó, sin tener que leer `kit/figuras/estado.js` directamente desde Python — igual de sencillo: lee ese mismo `estado.js` con `json`, pero documenta la decisión que tomes).

- [x] **Step 1: Write the failing test**: `test_entrega_avisa_de_figuras_en_edicion` — un mundo con una estación `tipo: figura` con `pedido` nunca aprobado por el editor falso (mock) → el mensaje de `generar_web_inmersiva` contiene la frase de aviso; un mundo sin ninguna figura con pedido → el mensaje no la contiene (no hay que mencionar algo que no está pasando).
- [x] **Step 2:** Ejecuta la prueba, confirma que falla.
- [x] **Step 3:** Implementa el aviso y el campo de estado.
- [x] **Step 4:** Ejecuta la prueba y el resto de `tests.test_coder` para confirmar que el mensaje de entrega sigue teniendo todo lo que ya tenía (avisos de estilo, de fotos, etc. — revisa que el nuevo trozo no pise el orden que otras pruebas ya comprueban con `assertIn`).

### Task 6: pruebas de extremo a extremo y documentación

**Files:**
- Modify: `docs/specs.md` (registro de cambios)
- Test: una prueba de integración en `tests/test_coder.py` o un nuevo `tests/test_figuras_fin_a_fin.py` que encadene las Tasks 1-5 con todo simulado (sin red, sin Electron) para probar el camino completo: plan → `_componer_mundo` (con un `_llamar_online` falso que ya elige `tipo: figura`) → `_ensamblar_inmersivo` → hilo de edición → mensaje final con el aviso.

- [x] **Step 1:** Escribe la prueba de extremo a extremo con todo simulado (reutiliza los Mocks de las tasks anteriores); confirma que falla donde corresponda si algo quedó mal conectado entre tasks.
- [x] **Step 2:** Corrige lo que haga falta para que pase.
- [x] **Step 3:** Añade una entrada en `docs/specs.md` (siguiendo el formato que ya usa ese archivo) describiendo: qué hace «figura» en el mundo inmersivo, qué rol de modelo usa, y que la edición es asíncrona (la web ya entregada puede mejorar sola).
- [x] **Step 4:** Ejecuta toda la suite relevante una última vez: `python -m unittest tests.test_coder tests.test_especialista_contrato tests.test_figuras_edicion` y las pruebas de `dark_python/proveedores/llm/tests`; confirma todo en verde.
