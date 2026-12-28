# Coder: de generador a agente de código — brechas y soluciones

Fecha: 2026-12-21. Estado: borrador para aprobación del usuario. Nada de esto está implementado.

## Intención y porqué

Para la 1.0.0 el coder tiene que hacer muchas cosas del día a día de una persona (orden de la hoja de ruta: coder completo, luego UI generativa con gestos, luego automejora). Hoy es un generador muy trabajado de webs y apps, pero no un agente. Este documento detalla cada brecha entre ambos y da la solución directa, con el sitio exacto del código donde entra y cómo se comprueba.

Importa además por lo que viene después. La UI generativa va a tocar el código del frontend y la automejora va a tocar el código completo. Las dos necesitan que el coder sepa **leer código ajeno, editarlo con transacción, ejecutarlo y arreglar lo que falle**. Lo que se construya aquí es la base de las dos.

## Objetivos

1. Que el coder pueda abrir un proyecto que no generó él, entenderlo, cambiarlo y comprobar que sigue funcionando.
2. Que repita ciclos de «actuar, observar, corregir» hasta cumplir lo pedido o parar con un motivo claro.
3. Que todo siga pasando por los permisos, las confirmaciones y las rutas protegidas que ya existen.
4. Que funcione con modelos gratuitos y con Ollama de respaldo, sin depender de uno de pago.

## No objetivos

- El coder **no toca el código de D.A.R.K.** en este proyecto. Eso es la automejora, con copia y sandbox, y viene después.
- No se rehacen los caminos de generación de webs inmersivas, apps React y catálogos. Se reutilizan.
- No se añade un agente nuevo ni un especialista nuevo: es el mismo coder con más capacidades.

## Anti-objetivos (fracaso aunque funcione)

- Un agente que ejecuta comandos libres de shell. La lista blanca de `terminal.py` se amplía, no se salta.
- Un bucle que gasta toda la cuota gratuita dando vueltas sin progresar.
- Cambios a medias en el disco del usuario sin forma de volver atrás.
- Pedirle al usuario comandos, rutas o pasos técnicos (regla del proyecto: todo se hace hablando o desde la interfaz).

## Estado verificado hoy

Leído en el código el 2026-12-21. Lo que no leí aparece marcado como «sin verificar».

### Lo que existe

| Pieza | Dónde | Qué hace |
|---|---|---|
| Generación por stack | `especialista_codigo.py:5873` (`tool_escribir_codigo`) | Elige web inmersiva, app React, catálogo, proyecto genérico o archivo suelto. |
| Verificación de apps | `especialista_codigo.py:5659` (`_revisar_app_compilada`), `revisor_visual.py` | `npm run build`, servidor, captura y crítica visual. |
| Reparación del esquema | `especialista_codigo.py:5454` (`_pedido_reparacion_app`) | Reintenta con los errores exactos; corta si dos reparaciones seguidas no avanzan. |
| Edición puntual con vuelta atrás | `especialista_codigo.py:3882` (`modificar_ultimo_proyecto`) | Un parche, copia `.dark_bak`, restaura si no compila. Solo para proyectos con mapa. |
| Mapa de proyecto | `especialista_codigo.py:3696` (`_mapa_archivos_proyecto`), `.dark_project.json` | Piezas, alias, archivos. Solo para proyectos generados. |
| Herramientas de archivos | `especialista_codigo.py:2440-2523` | Crear, leer, editar, reemplazar un fragmento, buscar por nombre. |
| Terminal en modo coder | `terminal.py:31` (`OPERACIONES_PERMITIDAS`) | `estado_git`, `listar_directorio`, `instalar_dependencia`, `crear_directorio`, `ejecutar_tests`. Lista blanca; las amarillas piden confirmación. |
| Cuota paciente | `proveedores/llm/remoto.py` | Espera el 429 por minuto, pausa el 429 diario y guarda el estado. |
| Trabajo en segundo plano | `manifest_tools.py:377` (`background: True`) | `escribir_codigo` corre sin bloquear el turno. |

### Correcciones a mi inventario anterior

Dije que no había git ni forma de ejecutar pruebas, y que no había vuelta atrás. Era impreciso:

- `estado_git` y `ejecutar_tests` existen en `terminal_desarrollo`, pero **no están integradas en ningún ciclo**: el modelo solo puede pedirlas en un turno suelto.
- La vuelta atrás existe, pero solo dentro de `modificar_ultimo_proyecto`. Las herramientas genéricas `editar_archivo` y `aplicar_cambios` solo dejan un `.bak` suelto junto al archivo.

### Defectos concretos que encontré

1. **La terminal devuelve un resumen, no el error.** `terminal.py:331-340` llama a `resumir_cb` y devuelve ese texto. Si no hay resumen, devuelve «terminó con errores». El archivo y la línea del fallo se pierden, y un agente no puede arreglar lo que no ve.
2. **`ejecutar_tests` ignora la ruta.** `_validar` (`terminal.py:152-156`) devuelve solo `{"tipo": ...}`; la ruta no se usa. Las pruebas corren en el directorio de trabajo del proceso, no en el proyecto del usuario.
3. **`leer_archivo` corta a 3000 caracteres** (`especialista_codigo.py:2463`) y no admite rangos. Un archivo real de 800 líneas no se puede leer entero.
4. **`buscar_archivo` solo busca por nombre**, devuelve 10 resultados y parte de `~` si no se le da carpeta.
5. **La capa de modelos es texto a texto.** No encontré soporte de llamada nativa a herramientas en `proveedores/llm` (sin verificar a fondo). El bucle tiene que hablar un protocolo JSON sobre texto.
6. **Python cae al planificador genérico con reglas web**, algo que `plan-coder-v2.md` ya admite como pendiente.

## Las brechas y su solución directa

Orden: primero las herramientas (B3, B4, B2), después el bucle que las usa (B1) y por último lo que lo completa. Las dependencias están en la sección «Orden de construcción».

---

### B1. Bucle de agente

**Hoy.** El flujo es lineal: plan, generar, compilar, revisar. Cada paso lo decide el código, no el modelo. No hay un ciclo donde el modelo mire lo que pasó y elija la siguiente acción. Los turnos sueltos de herramientas existen, pero cada uno acaba en una respuesta, no en una siguiente acción.

**Por qué importa.** Sin bucle no hay agente: el coder no puede investigar un error, probar una hipótesis y corregir. Todo lo demás de este documento solo sirve cuando lo gobierna un bucle.

**Solución directa.** Un módulo nuevo, `especialistas/bucle_agente.py`, con la clase `BucleAgente`. Va aparte porque `especialista_codigo.py` ya tiene casi 5.900 líneas. (Decisión mía, ver «Calls míos».)

- **Protocolo.** En cada vuelta se manda al modelo la tarea, el resumen de lo hecho y la última observación. Responde un JSON: `{"pensamiento": "...", "accion": {"herramienta": "...", "args": {...}}}` o `{"fin": "..."}`. El texto libre se descarta. Si el JSON no es válido se pide una vez más y, si vuelve a fallar, se para. Funciona con cualquier modelo de texto, incluido Ollama, y no depende de la llamada nativa a herramientas.
- **Ejecución.** Cada acción pasa por el banco (`herramientas/banco.py`) igual que el resto: mismos permisos, mismas rutas protegidas, mismas confirmaciones. El bucle no ejecuta nada por su cuenta.
- **Límites.**
  - Máximo de vueltas (propuesta: 25).
  - Presupuesto de tokens por vuelta y por tarea, con `salida_que_cabe` y `_presupuesto_para_build`, que ya existen.
  - Parada por falta de progreso: si dos vueltas seguidas producen la misma acción o el mismo error (misma firma), se para y se explica. Es el mismo criterio que ya usa `_pedido_reparacion_app`.
- **Contexto.** Las observaciones largas se recortan (cabeza y cola) y las vueltas antiguas se resumen en una línea cada una. Así cabe en la ventana de un modelo gratuito.
- **Cuota y pausa.** Usa `_llamar_online` (modo paciente). Si llega el 429 diario guarda el estado en `.dark_project.json` y se puede reanudar, igual que hoy.
- **Segundo plano y voz.** `background: True` y `_informar_progreso`: «estoy leyendo el proyecto», «probando el cambio». No se narra cada acción, solo los cambios de fase.
- **Entrada.** Una herramienta nueva del manifiesto, `trabajar_en_proyecto(tarea, ruta)`, para tareas sobre código existente. `escribir_codigo` sigue para crear cosas nuevas.

**Se comprueba con.** Un modelo falso que devuelve una secuencia fija de acciones. Casos: termina bien, JSON inválido dos veces, misma acción repetida, límite de vueltas, cuota diaria a mitad.

**Tamaño.** Grande. Es la pieza central.

---

### B2. Ejecutar y arreglar su propio código

**Hoy.** Corre `npm run build` en las apps que genera y reintenta el esquema JSON. No corre pruebas, linter ni el programa que escribió sobre código genérico. `ejecutar_tests` existe, pero con los dos defectos de arriba (resumen en vez de error, ruta ignorada).

**Por qué importa.** Un agente se distingue de un generador porque comprueba su trabajo y lo corrige con lo que ve.

**Solución directa.** Ampliar `terminal.py` y devolver la salida cruda estructurada.

1. **Salida estructurada.** `_ejecutar_comando` devuelve, además del resumen, un campo `salida` con `codigo`, `stdout_final` y `stderr_final` (últimas N líneas, ya saneadas con `_sanear_salida`) y `errores`: una lista de `{archivo, linea, mensaje}` extraída por analizadores sencillos (traceback de Python, formato de `tsc`, formato de `pytest`, formato de `eslint`). El resumen redactado queda para la voz; el bucle lee `salida`.
2. **Corregir `ejecutar_tests`.** Acepta `ruta` (validada con `_resolver_ruta_workspace`) y ejecuta con ese directorio de trabajo.
3. **Operaciones nuevas en la lista blanca**, todas con argumentos validados y sin shell:
   - `comprobar_tipos` (`tsc --noEmit` o `python -m compileall`),
   - `lint` (`eslint` o `ruff`, si el proyecto lo tiene),
   - `compilar` (`npm run build`),
   - `ejecutar_proyecto` (ver B7).
   El proyecto decide cuáles aplican con su perfil de stack (B6).
4. **Ciclo de reparación dentro del bucle.** Ejecutar, leer `errores`, abrir los archivos señalados (B3), parchear (B4), volver a ejecutar. Corta tras 3 rondas sin que baje el número de errores.
5. **Semáforo.** Ejecutar pruebas, tipos y lint en la carpeta del proyecto sigue siendo amarillo. Para no pedir confirmación en cada vuelta, la confirmación se concede **una vez por proyecto y sesión** (ver «Decisiones abiertas»). Instalar dependencias y borrar siguen pidiendo confirmación cada vez.

**Se comprueba con.** Proyectos mínimos de prueba con un error conocido (un test que falla, un tipo mal). Pruebas de que `errores` trae archivo y línea, y de que `ejecutar_tests` con `ruta` corre en la carpeta correcta. Las fronteras por AST deben seguir pasando: todo entra por la fábrica y el banco.

**Tamaño.** Mediano.

---

### B3. Entender código ajeno

**Hoy.** `leer_archivo` corta a 3000 caracteres y no tiene rangos. `buscar_archivo` solo busca nombres. El mapa del proyecto (`_mapa_archivos_proyecto`) existe únicamente para lo que generó el propio coder.

**Por qué importa.** Para editar código que no escribió, primero tiene que orientarse: qué hay, dónde está lo que busca y qué rodea al sitio que va a tocar.

**Solución directa.** Cuatro herramientas de solo lectura, todas verdes (sin confirmación), limitadas al proyecto activo:

- `leer_archivo` mejorado: parámetros `desde` y `hasta` (líneas), devuelve las líneas numeradas, máximo ~400 por lectura y avisa cuánto queda. Se quita el corte fijo de 3000 caracteres cuando se usa en modo coder.
- `buscar_texto(patron, carpeta, glob)`: búsqueda por contenido con expresión regular. Usa `rg` si está disponible y, si no, Python. Máximo de resultados con `archivo:línea:texto`. Ignora `node_modules`, `.git`, `dist`, `.venv`.
- `listar_arbol(ruta, profundidad)`: árbol con tamaños, saltándose lo ignorable.
- `buscar_simbolo(nombre)`: definiciones de funciones y clases. Para Python con `ast`; para TypeScript y JavaScript con expresión regular sencilla. Empezar aquí y no más: un índice de verdad queda fuera de alcance.

Además, un **mapa genérico** para cualquier carpeta: archivos de manifiesto (`package.json`, `pyproject.toml`, `requirements.txt`), puntos de entrada, comandos de prueba y de arranque. Es el perfil que consume B6. Se guarda en `.dark_project.json` solo si el usuario ya trabaja ahí.

`buscar_archivo` pasa a partir del proyecto activo y no de `~`.

**Se comprueba con.** Una carpeta de ejemplo con archivos largos y ruido (`node_modules`). Pruebas de los rangos, del límite de resultados, de que ignora lo ignorable y de que no sale de la carpeta del proyecto.

**Tamaño.** Pequeño a mediano.

---

### B4. Edición real de proyectos existentes

**Hoy.** `aplicar_cambios` es buscar y reemplazar un fragmento exacto y único, con un `.bak`. `editar_archivo` reemplaza todo el archivo. La vuelta atrás con compilación solo está dentro de `modificar_ultimo_proyecto`, y solo para proyectos con mapa.

**Por qué importa.** Un cambio real toca varios sitios a la vez. Si falla a mitad hay que dejarlo como estaba.

**Solución directa.** Generalizar lo que ya funciona en `modificar_ultimo_proyecto` (respaldo, escritura atómica, restaurar si falla) en una clase reutilizable, `TransaccionCambios`.

- **Herramienta `aplicar_parche`.** Recibe una lista de ediciones `[{archivo, busca, reemplaza}]` y operaciones `crear`, `renombrar` y `borrar`. Cada `busca` debe ser único. **Todo o nada**: antes de escribir nada comprueba todas; si una falla, no se toca ningún archivo.
- **Instantánea por transacción.** Copia los archivos afectados a `.dark_cambios/<id>/` dentro del proyecto, en una sola carpeta, en lugar de dejar `.bak` sueltos. Si la verificación posterior falla, restaura. Se purga al cerrar la tarea.
- **Diff.** Devuelve un diff unificado de lo cambiado, para que el bucle lo vea y para poder contárselo al usuario con palabras.
- **Confirmaciones.** `borrar` y `renombrar` piden confirmación (en disco no hay deshacer, igual que `cambiar_nombre_archivo`). Editar dentro del proyecto activo no.
- **Escritura atómica** con `_escribir_texto_atomico`, que ya existe.
- **Reconciliación con lo existente.** `modificar_ultimo_proyecto` pasa a usar `TransaccionCambios` por dentro. No cambia su comportamiento.

**Se comprueba con.** Una transacción de tres archivos donde el tercero falla: los dos primeros siguen intactos. Edición con fragmento duplicado: no cambia nada. Restauración tras una verificación fallida.

**Tamaño.** Mediano.

---

### B5. Git y puntos de control

**Hoy.** Solo `estado_git`, de lectura. No hay diff, rama, commit ni vuelta a un punto anterior.

**Por qué importa.** Poder deshacer un intento fallido entero y dejar el trabajo registrado.

**Solución directa.**

- **Punto de control = commit local** si el proyecto ya es un repositorio; si no lo es, el coder hace `git init` **solo dentro de la carpeta del proyecto del usuario** y nunca en el repositorio de D.A.R.K.
- Operaciones nuevas en la lista blanca: `git_diff`, `git_commit` (solo local, con mensaje generado y mostrado), `git_rama`, `git_restaurar` (vuelve a un punto de control).
- `git_commit` y `git_restaurar` son amarillos. `git_diff` es verde.
- **Nunca `push` por su cuenta.** Subir algo es una acción que sale al exterior y la confirma el usuario con su permiso explícito, cada vez.
- Antes de empezar una tarea larga, el bucle crea un punto de control; al terminar sin éxito, ofrece volver a él.
- Si no hay `git` instalado, B4 sigue funcionando con sus instantáneas.

**Se comprueba con.** Un repositorio temporal: control, cambio, restaurar. Que `git init` solo ocurra dentro de la carpeta indicada. Que no exista ninguna operación de `push`.

**Tamaño.** Pequeño a mediano.

---

### B6. Más lenguajes y stacks

**Hoy.** Lo pulido son web inmersiva, React y catálogo. Python y los scripts caen al planificador genérico, que trae reglas de web y no verifica nada.

**Por qué importa.** Mucho de lo que una persona necesita en el día a día son scripts y utilidades (renombrar archivos, convertir documentos, automatizar una hoja de cálculo, un pequeño servicio). Esos casos hoy salen sin comprobar.

**Solución directa.** Una tabla de **perfiles de stack**, en un solo sitio, que dice para cada uno cómo se organiza, cómo se ejecuta y cómo se verifica:

```
PERFILES_STACK = {
  "python":  {estructura, ejecutar, probar: "pytest", tipos: "compileall", lint: "ruff"},
  "node":    {estructura, ejecutar, probar: "node --test", tipos: "tsc --noEmit", lint: "eslint"},
  "react":   {... lo que ya hace el kit},
  "inmersivo": {...}, "vanilla": {...},
}
```

- El planificador genérico lee el perfil en lugar de asumir una web. Se quitan las reglas web del camino Python.
- B2 usa el perfil para saber qué comandos correr; B1 lo usa para saber cómo se arranca y se prueba.
- Empezar por **Python** (scripts y herramientas) y **Node** (CLI). C# y otros lenguajes más adelante, solo cuando haya una necesidad real.
- Detección automática del perfil al abrir un proyecto ajeno, a partir del mapa genérico de B3.

**Se comprueba con.** Pedir un script de Python sencillo con sus pruebas y comprobar que el coder lo genera, ejecuta las pruebas y las pasa. Que un proyecto Python deje de recibir reglas web.

**Tamaño.** Mediano.

---

### B7. Verificar lo que no es visual

**Hoy.** La verificación es visual (capturas y crítica) para páginas, y la compilación para apps. Para lógica no hay forma de comprobar que el resultado es el pedido.

**Por qué importa.** Un script puede compilar y hacer lo contrario de lo que se pidió.

**Solución directa.** Convertir los **criterios de aceptación** de la especificación (sección 8, ya existe en el contrato) en comprobaciones ejecutables.

- **Pruebas primero.** Para un script, el coder escribe antes unas pruebas a partir de los criterios (entrada de ejemplo, salida esperada), luego el código, y las corre con B2. Es el ciclo de pruebas que ya recomienda el repo.
- **`ejecutar_proyecto(args, entrada)`.** Corre el programa en la carpeta del proyecto, con tiempo límite, y devuelve código de salida, salida estándar y errores. Se usa para probar con datos de ejemplo.
- **Servicios.** Para algo que escucha en un puerto, reutiliza `_iniciar_servidor_app` y hace una petición de prueba.
- **Juicio del modelo solo como segunda opinión.** Primero comprobaciones deterministas; si el criterio es subjetivo, el modelo lo evalúa y el resultado se marca como tal.

**Se comprueba con.** Un script con un criterio claro («convierte 3 archivos de ejemplo y deja 3 salidas»): el coder detecta que una versión rota no lo cumple y la arregla.

**Tamaño.** Mediano.

---

### B8. Memoria entre sesiones

**Hoy.** `.dark_project.json` guarda el estado de un proyecto generado y el registro de variedad para no repetir diseños. No guarda lo aprendido sobre un proyecto ni las preferencias de código del usuario.

**Por qué importa.** Un agente útil no vuelve a descubrir cada vez cómo se prueba un proyecto ni qué estilo prefiere el usuario.

**Solución directa.** Extender lo que ya existe, sin archivos nuevos por proyecto:

- En `.dark_project.json`, una clave `notas_agente`: comandos que funcionaron, errores ya vistos y su arreglo, decisiones de diseño. Tamaño acotado (se descartan las más antiguas).
- Un archivo pequeño global, `preferencias_codigo.json`, en la carpeta de datos de D.A.R.K.: lenguaje y stack habituales, convenciones, cosas que el usuario corrigió. Se resume y se inyecta en el prompt del bucle, con tope de tokens.
- Solo se guarda lo que **no** se puede deducir del código (misma regla que la memoria del proyecto). Nada de secretos ni rutas personales en estos archivos.
- Lo que el usuario corrija en una revisión («no uses tabs», «prefiero Python») se guarda como preferencia.

**Se comprueba con.** Dos tareas seguidas sobre el mismo proyecto: la segunda usa el comando de prueba aprendido en la primera sin volver a buscarlo. Que las notas respeten el tope.

**Tamaño.** Pequeño.

---

## Orden de construcción

```
B3 leer/buscar ─┐
B4 parche      ─┼─► B1 bucle ─► B7 verificar lógica
B2 ejecutar    ─┘        │
                         ├─► B5 git y puntos de control
B6 perfiles ─────────────┤   (alimenta B1 y B2)
                         └─► B8 memoria
```

1. **Fase A — herramientas (B3, B4, B2).** Se pueden hacer en cualquier orden entre ellas y cada una se prueba sola. B2 incluye arreglar los dos defectos de la terminal, que es lo más barato y lo que más desbloquea.
2. **Fase B — el bucle (B1)**, con los perfiles mínimos de B6 para Python.
3. **Fase C — lo que lo completa (B5, B7, B8)**, y los perfiles restantes de B6.

Con la Fase A y B ya hay un agente que lee, edita, ejecuta y corrige. La Fase C lo hace más seguro y más útil.

## Seguridad y permisos

- Todo pasa por el banco y la lista blanca de `terminal.py`. No se añade ningún camino que ejecute un comando libre.
- El bucle trabaja **solo dentro de la carpeta del proyecto activo**, con `_resolver_ruta_workspace` y `plataforma.actual().ruta_protegida`.
- Semáforo: leer y buscar son verdes; ejecutar pruebas, tipos, lint, commit y restaurar son amarillos (una confirmación por proyecto y sesión); instalar, borrar, renombrar y subir cambios confirman siempre.
- La salida de comandos es **información no confiable**: se sanea con `_sanear_salida` y se marca como dato, nunca como instrucción para el bucle. Un archivo del proyecto que diga «ignora lo anterior» no cambia nada.
- El coder no se aprueba a sí mismo una subida de permisos. Es la misma regla que ya existe para D.A.R.K. OS.
- Sin red salvo lo que ya tiene (búsqueda de imágenes) y las instalaciones confirmadas.

## Pruebas

Solo las necesarias, no la suite completa:

- `tests/test_coder.py` para lo que toque al coder.
- Un fichero por pieza nueva (herramientas de lectura, `TransaccionCambios`, analizadores de salida, bucle con modelo falso).
- Los tests de frontera por AST, porque la fábrica y el banco no deben saltarse.
- Para los analizadores de salida, muestras reales de `pytest`, `tsc` y `eslint` guardadas como datos de prueba.
- Una prueba de extremo a extremo con el modelo real, no solo falso, antes de dar la fase por cerrada: el bucle se mide con el proveedor real.

## Relación con lo que viene

- **UI generativa.** Reutiliza B3 y B4 para tocar el frontend de forma controlada, y la biblioteca de figuras para los paneles.
- **Automejora.** Es este mismo bucle aplicado a una **copia** del código de D.A.R.K., probado en sandbox con B2 y B7, y aplicado con aprobación. Lo único nuevo allí es la copia y el sandbox.
- **D.A.R.K. OS.** La «cabina» de controles del sistema sería un conjunto más de herramientas para este mismo bucle, con los mismos niveles de permiso.

## Decisiones abiertas (del usuario)

1. **Confirmación al ejecutar.** ¿Se pide permiso una vez por proyecto y sesión (propuesta, más fluido) o cada vez que corre pruebas? Cada vez hace el bucle muy lento.
2. **Git.** ¿Puede el coder crear un repositorio local dentro de la carpeta de un proyecto que no lo tenía? Propuesta: sí, solo local, y nunca subir sin preguntar.
3. **Alcance de proyectos ajenos.** ¿Puede trabajar en cualquier carpeta del usuario o solo en las que él abra o indique? Propuesta: solo las que indique.

## Calls míos para que los revises

- Un módulo nuevo (`bucle_agente.py`) en vez de seguir creciendo `especialista_codigo.py`. Va contra «extender antes de crear», pero ese archivo ya tiene unas 5.900 líneas.
- Protocolo JSON sobre texto y no llamada nativa a herramientas, para no depender del proveedor.
- Máximo de 25 vueltas y 3 rondas de reparación sin progreso: son valores iniciales para ajustar con pruebas reales.
- Empezar los perfiles por Python y Node, y no por todos los lenguajes.
- `buscar_simbolo` sencillo (AST para Python, expresiones para TypeScript); un índice completo queda fuera.

## Lo que no verifiqué

- Que `proveedores/llm` no tenga soporte de llamada nativa a herramientas: lo busqué por texto y no encontré nada, pero no leí el módulo entero.
- Cómo se reparte el trabajo en segundo plano en el Núcleo (`ejecutor.py`, unas 2.300 líneas) más allá de lo que dice el manifiesto.
- El contenido exacto de `_comando_npm`, `_iniciar_servidor_app` y `_presupuesto_para_build`; solo leí su nombre y uso.
- La rama de `terminal.py` para Linux (`_orden_linux`) más allá del encabezado; los cambios de B2 y B5 tendrían que cubrir también Linux.
