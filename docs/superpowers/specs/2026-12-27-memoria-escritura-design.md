# Terminar la memoria a largo plazo: escritura real

Fecha: 27/12/2026. Estado: **aprobado**.

**Añadido tras la aprobación** (lo necesita `2026-12-27-espacio-recuerdos-design.md`): cada recuerdo se
guarda con un grupo (personal, trabajo, proyectos u otros) y con las relaciones que tenga con otros
recuerdos (tabla `aristas`, que hoy nadie llena).

**Decisiones del titular al revisar resultados:** no se pierde ningún dato concreto (cantidades, nombres,
lugares, fechas) y el título lo dice; un proyecto es **varios recuerdos conectados**, no uno solo.

## Qué se quiere y por qué

D.A.R.K. ya consulta recuerdos, pero no guarda nuevos. Falta que escriba, y que lo que escriba
sea correcto. Medirlo con el modelo local tarda demasiado en el equipo del titular.

## Cómo está hoy

- El extractor (`nucleo/memoria/largo_plazo/extractor.py`) solo lo llama la evaluación, en modo sombra.
- Nada en el Núcleo encola turnos (`ColaExtraccion.encolar`).
- Última medición con los 70 casos (16/11): precisión 0,32 (mínimo 0,85), cobertura 0,42 (mínimo 0,70).
- Parte del mal resultado es de la regla que empareja nombres («Residencia en Bogotá» no cuenta como
  «Vive en Bogotá») y de 9 casos que esperan inferencias que el prompt prohíbe.
- Errores reales vistos: guarda un hipotético y convierte «ya no vivo en Madrid» en «No vive en Madrid».
- El Centro ya tiene interruptor, ver y borrar recuerdos (`centro/memoria.py`).

## Objetivos

1. Una nota que refleje la calidad real.
2. Extraer con el mismo proveedor que usa el chat: API si el usuario la usa, local si no o si la API falla.
3. Avisar en la configuración de que el modelo local puede cometer más errores al guardar.
4. Conectar la escritura al Núcleo.

**No entra:** corregir recuerdos contradichos («ya no…», etapa 6), inferencias, temas web, otro modelo local.

## Enfoques considerados

| Enfoque | A favor | En contra |
|---|---|---|
| Solo local, medido en una GPU prestada | Nada sale del equipo | Un 4B quizá no llegue al umbral; montar el entorno |
| **API con local de respaldo, y aviso (elegido)** | Más acierto esperado, pruebas en minutos, sirve a quien solo tiene local | Con API, los fragmentos salen a la nube; dos calidades que medir |
| Solo API | Una sola calidad | Sin API no hay memoria |

## Diseño

**1. Calificación.** Los nombres equivalentes se aceptan como alias explícitos de cada caso del set; el
titular revisa la lista antes de usarla. Los casos de inferencia salen de la nota y se reportan aparte.
Se recalifica lo ya guardado en `resultado_faseB_vuelta1.json`, sin correr modelos.

**2. Proveedor.** La extracción usa el proveedor del chat (`proveedores/llm/fabrica.py`). Solo se carga y
descarga el modelo local cuando la petición va a correr en local. Cada propuesta registra qué la extrajo.

**3. Medición.** Primero la API con el set sintético. Las conversaciones reales y el holdout del titular
no se envían a la nube sin que él lo autorice. El local se mide una vez, de noche.

**4. Escritura.** El Núcleo encola los turnos cuando la memoria está activa y procesa la cola en calma.
Pasa de sombra a escritura real cuando el reporte de la API cumpla los umbrales y el titular lo apruebe.
Con la memoria apagada no se encola nada. Respeta los dos modos de ejecución (desarrollo y Supervisor).

**5. Aviso.** En Centro → Memoria, fijo bajo el interruptor (la memoria viene encendida, así que un aviso
al activarla casi nadie lo vería), según cómo esté configurado el chat:

- Solo local: «El modelo local puede cometer más errores que el de la nube al guardar recuerdos.
  Revíselos en “Ver mis recuerdos”.»
- Con API: «Para guardar recuerdos, fragmentos de la conversación se envían al proveedor de nube. Si no
  responde, uso el modelo local, que puede cometer más errores.»

Se actualizan también el texto «qué se guarda» y `docs/installer/PRIVACIDAD_HECHOS_VERIFICADOS.md`.

## Riesgo abierto

La precisión local medida es baja. El aviso informa, pero no evita que se guarden cosas falsas. Tras
recalificar, si el local sigue lejos del umbral, se vuelve a consultar al titular antes de dejarlo escribir.

## Queda a criterio de quien implemente

Formato de los alias, dónde se llama a `encolar`, y cómo saber si una petición terminó en local.
