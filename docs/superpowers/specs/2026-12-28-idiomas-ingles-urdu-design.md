# D.A.R.K. completo en inglés y urdu

Estado: propuesta, pendiente de aprobación. Fecha: 28-12-2026.

## Para qué

Le han pedido al titular que D.A.R.K. sirva a más idiomas, sobre todo inglés y urdu. La beta 0.1.3 espera al inglés y al urdu juntos. Decisión del titular: a una comunidad de otro idioma no se le entrega una versión incompleta.

**Éxito:** una persona que solo hable inglés o solo urdu instala D.A.R.K., pasa el primer arranque, usa todas las pantallas, habla o escribe en su idioma y pide páginas, sin encontrarse español. En español todo sigue igual.

## Alcance

Entra todo: conversación, instalador, primer arranque, interfaz, Centro, detección automática del idioma, patrones de órdenes propios y coder.

Tamaño aproximado de los textos en español, contados de forma automática (incluye textos que la persona no ve, como registros e instrucciones al modelo):

| Parte | Textos | Archivos |
|---|---|---|
| Resto del Núcleo | ~3900 | 123 |
| Coder | ~1000 | 6 |
| Centro | ~500 | 21 |
| Instalador | ~370 | 22 |
| Interfaz | ~160 | 31 |

## Enfoques para las órdenes

| | Cómo | Cuesta |
|---|---|---|
| A | El modelo elige la herramienta en inglés y urdu | Órdenes simples más lentas |
| B | Traducir a español y de vuelta | Un error de traducción puede ejecutar otra orden |
| **C sobre A (elegido)** | Patrones propios para las órdenes en cada idioma; lo que no coincida va al modelo | Escribir y probar los patrones de cada idioma |

## Partes, en orden

Cada una tiene su propio plan y se puede probar sola. En todas se hace primero el inglés y luego el urdu.

1. **Base.** Una preferencia de idioma (`es`, `en`, `ur`) que comparten instalador, interfaz y Núcleo. Catálogo de textos por idioma, con el español como está hoy y una prueba que falle si a un idioma le falta un texto. Escritura de derecha a izquierda (`dir="auto"` y fuente de respaldo).
2. **Lo que se ve primero.** Instalador y primer arranque, con el idioma como primera pregunta. Condiciones y avisos de privacidad incluidos.
3. **Interfaz y Centro.**
4. **Voz.** El reconocedor recibe el idioma en lugar del `es` fijo; si Windows no lo tiene, se ofrece Whisper con consentimiento. Voces de Piper en inglés y urdu. **Detección automática:** solo cambia de idioma con confianza alta y una frase de varias palabras; el selector manual manda y la detección se puede apagar.
5. **Órdenes y respuestas.** Patrones por idioma en archivos aparte del gestor español. Lo que no coincida lo resuelve el modelo (`_llm_elegir_tool`), sin el filtro de verbos en español. El modelo responde en el idioma elegido, con trato formal («آپ» en urdu). Frases fijas del Núcleo en los tres.
6. **Coder.** Las páginas y sus textos, moneda y ejemplos salen en el idioma pedido; las comprobaciones que hoy esperan español lo aceptan; en urdu, maquetación de derecha a izquierda.

**La palabra de activación** sigue siendo «Dark».

## Seguridad

Antes de publicar, en los tres idiomas: confirmaciones de herramientas con sus palabras de sí y no, bloqueo de órdenes destructivas de terminal (hoy reconoce frases en español), callar y cancelar. Los filtros que protegen datos, como los de la memoria, deben funcionar igual en inglés y urdu.

## Cómo se comprueba

- Pruebas de cada parte, y que en `es` nada cambie.
- Recorrido completo en cada idioma, desde el instalador, buscando texto en español.
- Con el modelo real, de nube y local: órdenes, charlas y páginas por idioma, contando herramienta correcta, idioma de la respuesta y tiempo.
- El urdu (textos, voz y trato) lo revisa una persona que lo hable. Sin esa revisión no se publica en urdu.

## Sin comprobar

- Precisión de Whisper `small` en urdu y acierto de la detección automática.
- Que el instalador (WinForms y HTML) muestre bien la escritura de derecha a izquierda.
- Licencia de las voces `ur_PK` y que el motor empaquetado las cargue.
- Elección de herramienta y calidad de páginas del modelo local en urdu.
