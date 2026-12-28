# D.A.R.K. completo en inglés y urdu

Estado: aprobado por el titular. Fecha: 28-12-2026.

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

1. **Base.** Una preferencia de idioma (`es`, `en`, `ur`) que comparten instalador, interfaz y Núcleo, con dos sitios para elegirla: el instalador, desde el principio, y una sección del Centro para cambiarla después. Catálogo de textos por idioma, con el español como está hoy y una prueba que falle si a un idioma le falta un texto. Escritura de derecha a izquierda (`dir="auto"` y fuente de respaldo).
2. **Lo que se ve primero.** Textos del instalador y del primer arranque en el idioma elegido al instalar. Condiciones y avisos de privacidad incluidos.
3. **Interfaz y Centro.**
4. **Voz.** El reconocedor recibe el idioma en lugar del `es` fijo; si Windows no lo tiene, se ofrece Whisper con consentimiento. Voces de Piper en inglés y urdu. **Detección automática:** solo cambia de idioma con confianza alta y una frase de varias palabras; el selector manual manda y la detección se puede apagar.
5. **Órdenes y respuestas.** Patrones por idioma en archivos aparte del gestor español. Lo que no coincida lo resuelve el modelo (`_llm_elegir_tool`), sin el filtro de verbos en español. El modelo responde en el idioma elegido, con trato formal («آپ» en urdu). Frases fijas del Núcleo en los tres.
6. **Coder.** Las páginas y sus textos, moneda y ejemplos salen en el idioma pedido; las comprobaciones que hoy esperan español lo aceptan; en urdu, maquetación de derecha a izquierda.

**La palabra de activación** sigue siendo «Dark».

**Decidido al hacer la parte 4** (28-12-2026):

- Elegir el idioma a mano apaga la detección; se vuelve a encender en el Centro.
- La voz sigue el idioma de cada frase, no el elegido: hasta la parte 5 las respuestas salen en español.
- Solo Whisper local detecta al oír; el reconocedor de Windows no sabe. El texto escrito se detecta siempre.
- Pendiente: voces de Piper en inglés y urdu en el catálogo (falta decidir las licencias).

**Estado de la parte 5** (28-12-2026):

- Hecho: sí, no, parar y bloqueo destructivo; el modelo contesta en el idioma y elige herramienta; órdenes habituales (hora, fecha, abrir, cerrar, volumen, música, buscar) y las frases fijas más oídas.
- Completado después: frases de herramientas, especialistas, módulos y avisos; frases neutras en lugar de las de personalidad; filtros de la memoria en los tres idiomas; más órdenes (correo, agenda, archivos, imágenes, navegador).
- Televisor: las órdenes en inglés y urdu se convierten a la orden española antes de sus analizadores (`patrones_idiomas.orden_de_tele`).
- Pendiente: despedida, orden no reconocida y las opciones de cuota («local», «esperar», «cancelar»), que van con el coder.
- Probado con el modelo de la nube; falta el local.

**Estado de la parte 6** (28-12-2026):

- Hecho: pedidos de código en inglés y urdu (crear, cambiar, continuar, deshacer); cada llamada al programador lleva la instrucción de idioma; `lang`/`dir` de las páginas copiadas; catálogo con rótulos, categorías y productos en el idioma; opciones de cuota y despedida.
- Probado con el modelo de la nube: catálogo en urdu e inglés. También una web completa en urdu con el coder real, revisada en el navegador; se corrigieron las etiquetas fijas de los ejemplares, la alineación a la derecha, la moneda de países nuevos y los avisos hablados. Falta el modelo local.
- Pendiente: revisar visualmente la maquetación de derecha a izquierda; las voces del progreso del programador que no estén en el catálogo salen en español.

## Voz

Investigado el 28-12-2026.

| | Inglés | Urdu |
|---|---|---|
| Oír en este equipo | Windows solo si el idioma está instalado; si no, Whisper | Whisper. No se encontró un reconocedor de Windows para urdu |
| Oír en la nube | Groq `whisper-large-v3` | El mismo, con `language="ur"` |
| Hablar en línea | `edge-tts` (`en-US-*`) | `edge-tts`: `ur-PK-AsadNeural`, `ur-PK-UzmaNeural` |
| Hablar en el equipo | Voces de Piper | Piper `ur_PK`: `fasih` y `aegis_female` |

- Las fichas de las dos voces `ur_PK` dicen licencia MIT, pero `aegis_female` no declara de dónde salen sus datos y `fasih` no da la licencia de los que usó de base. Hay que decidirlo antes de incluirlas en el catálogo.
- `edge-tts` usa el servicio de voz en línea de Edge sin clave; por lo leído no es una API contratada y puede dejar de funcionar. La voz local sigue siendo el respaldo.
- Groq no ofrece voz en urdu.
- La nube solo se usa si la persona lo tiene activado, como hoy.

## Derecha a izquierda

- **Interfaz (overlay y Centro):** `lang` y `dir` en la raíz según el idioma; en el CSS, propiedades lógicas (`margin-inline-start`, `text-align: start`) en vez de `left`/`right`; `dir="auto"` en texto que escribe o dice la persona. Las figuras y el espacio 3D no se reflejan.
- **Instalador en HTML:** igual que la interfaz. **Ventanas WinForms:** `RightToLeft` y `RightToLeftLayout`.
- **Fuente:** respaldo con escritura árabe del sistema, sin descargar nada. Se elige probándolo en pantalla.

## Seguridad

Antes de publicar, en los tres idiomas: confirmaciones de herramientas con sus palabras de sí y no, bloqueo de órdenes destructivas de terminal (hoy reconoce frases en español), callar y cancelar. Los filtros que protegen datos, como los de la memoria, deben funcionar igual en inglés y urdu.

## Cómo se comprueba

- Pruebas de cada parte, y que en `es` nada cambie.
- Recorrido completo en cada idioma, desde el instalador, buscando texto en español.
- Con el modelo real, de nube y local: órdenes, charlas y páginas por idioma, contando herramienta correcta, idioma de la respuesta y tiempo.
- El urdu (textos, voz y trato) lo revisa una persona que lo hable. Sin esa revisión no se publica en urdu.

## Sin comprobar

- Precisión de Whisper en urdu (`small` local y `large-v3` en la nube) y acierto de la detección automática. No se encontró una cifra publicada para urdu.
- Límites del plan gratuito de Groq para audio.
- Que el instalador (WinForms y HTML) muestre bien la escritura de derecha a izquierda.
- Que el motor de Piper empaquetado cargue las voces `ur_PK`.
- Elección de herramienta y calidad de páginas del modelo local en urdu.
