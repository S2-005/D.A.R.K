# Conversar con D.A.R.K. en inglés y urdu

Estado: propuesta, pendiente de aprobación. Fecha: 28-12-2026.

## Para qué

Le han pedido al titular que se pueda hablar con D.A.R.K. en más idiomas, sobre todo inglés y urdu. La beta 0.1.3 espera a esto.

**Éxito:** con el idioma puesto en inglés o urdu, la persona habla o escribe en ese idioma, D.A.R.K. hace lo que le pide y contesta, con voz y texto, en el mismo idioma. En español todo sigue igual.

## Qué no entra

- Traducir la interfaz, el Centro, el primer arranque ni el instalador.
- Cambiar de idioma solo, según lo que se oiga.
- Patrones de órdenes propios en inglés o urdu.
- Que el coder escriba páginas en otro idioma.

## Enfoques

| | Cómo | Cuesta |
|---|---|---|
| **A (elegido)** | El español usa los patrones de siempre. En otro idioma se saltan y el modelo elige la herramienta o conversa | Órdenes simples más lentas; el modelo local puede fallar más |
| B | Traducir a español, usar los patrones y traducir la respuesta | Un error de traducción puede ejecutar otra orden |
| C | Patrones por idioma | Repetir un intérprete de unas 4700 líneas por idioma |

## Diseño

**Idioma de conversación.** Una preferencia: `es` (por defecto), `en` o `ur`. Se cambia en el Centro, en la sección de voz, o diciéndolo («habla en inglés», "speak Spanish", «اردو میں بات کرو»). Decisión propia: es manual porque detectar el idioma en órdenes de dos o tres palabras falla mucho.

**Oír.** El idioma elegido llega al reconocedor en lugar del `es` fijo. Con Whisper basta pasar `language`. El reconocedor de Windows solo sirve si el equipo tiene instalado ese idioma; si no, D.A.R.K. lo dice y ofrece descargar Whisper, con consentimiento, como hoy. Para urdu se da por hecho que hará falta Whisper.

**Entender.** En `en` y `ur` el turno no pasa por `GestorIntenciones` ni por la caché de frases. Va al modelo, que elige una herramienta del manifiesto (`_llm_elegir_tool`) o conversa. No se usa el filtro de verbos en español que hoy decide si vale la pena preguntarle.

**Seguridad.** Las confirmaciones de herramientas se mantienen, con sus palabras de sí y no en cada idioma. El bloqueo de órdenes destructivas de terminal, que hoy reconoce frases en español, debe cubrir también inglés y urdu antes de publicar. Callar y cancelar deben funcionar en los tres.

**Contestar.** El modelo recibe la instrucción de responder en el idioma elegido, con trato formal (en urdu, «آپ»). Las frases fijas que dice el Núcleo en una conversación normal (acuses, errores, confirmaciones) se escriben en los tres. Las que solo salen en flujos españoles (correo, calendario y similares) las redacta el modelo en el idioma elegido a partir del resultado. La guardia de habla, pensada para el español, no se aplica a los otros dos salvo lo que protege datos.

**Hablar.** El catálogo de voces gana voces de Piper en inglés y urdu, que se descargan al elegirlas, con consentimiento, como las españolas. Repositorio oficial: hay varias en inglés y dos `ur_PK`. Falta comprobar su licencia y que el motor empaquetado las cargue.

**Verse.** El texto del overlay detecta la dirección (`dir="auto"`) para que el urdu se lea de derecha a izquierda, con una fuente de respaldo que tenga la escritura árabe.

**La palabra de activación** sigue siendo «Dark».

## Orden

1. Inglés completo: idioma, oído, turno, seguridad, voz.
2. Urdu sobre lo anterior: escritura de derecha a izquierda, voces y mediciones.

## Cómo se comprueba

- Pruebas de cada pieza, y que en `es` nada cambie.
- Con el modelo real, de nube y local: unas 30 órdenes y 10 charlas por idioma, contando herramienta correcta, respuesta en el idioma y tiempo. El urdu lo debe revisar alguien que lo hable.
- Reconocimiento y voz en urdu, probados de viva voz antes de anunciarlo.

## Riesgos sin medir

- Precisión de Whisper `small` en urdu.
- Elección de herramienta del modelo local en urdu.
- Tiempo de respuesta de las órdenes simples al pasar por el modelo.
