# Permiso de recuerdos en la nube: plan

**Objetivo:** ningún recuerdo guardado sale del equipo sin un «sí» de la persona.
**Diseño:** `docs/superpowers/specs/2026-12-29-permiso-recuerdos-nube-design.md`.
**Arquitectura:** el mensaje con recuerdos va marcado `privado`; `remoto.py` (único envío a la nube)
lo quita sin permiso y quita la marca con él; los motores locales quitan solo la marca. Sin permiso,
la extracción usa el motor local.

## Reglas globales

- `ajustes.memoriaNube`: `""` | `"aceptada"` | `"solo_local"`; solo `"aceptada"` deja salir.
- Sin preferencias o ilegibles: no sale.
- Código y textos en español; cada texto nuevo también en inglés y urdu.
- Sin commit hasta que el usuario lo pida.

## Fallos a vigilar

1. La nube rechaza la marca `privado` (400): se quita siempre antes de enviar.
2. La nube falla a mitad y contesta el local: el local debe recibir los recuerdos.
3. Anthropic y reintentos: pasan todos por `_post`.
4. El recorte de contexto reconstruye mensajes y pierde la marca.
5. Sin motor local y sin permiso: los turnos esperan en la cola, no se suben.

## Tareas

### 1. Filtro (`tests/test_permiso_recuerdos.py`)
`contrato.py`: `MARCA_PRIVADA = "privado"`, `PERMISO_NUBE = "ajustes.memoriaNube"`,
`sin_marcas(mensajes) -> list`. `remoto.py::_post` filtra; `ollama.py` y `llamacpp.py` usan
`sin_marcas`; el especialista marca el bloque de recuerdos; `preferencias.py` añade `memoriaNube: ""`.

### 2. Extracción
`DarkNucleo._proveedor_de_extraccion(chat)`: con permiso, `chat`; sin él, `chat.respaldo` o `chat`.

### 3. Primer arranque y Centro
`centro/memoria.py`: `elegir_permiso(prefs, eleccion)` con `aceptada | solo_local | apagada`;
interruptor `memoria_nube`. Paso `recuerdos` entre `prueba` y `resumen` (`WIZARD_VERSION = "3"`),
operación `recuerdos_elegir {eleccion}`, «Siguiente» exige elegir u omitir.
`PrimerArranque.tsx`: Aceptar / No → Solo en este equipo | Apagar la memoria.

### 4. Verificación
Pruebas tocadas, `tsc --noEmit`, build del frontend, modelo real con datos inventados y el paso visto
en pantalla.
