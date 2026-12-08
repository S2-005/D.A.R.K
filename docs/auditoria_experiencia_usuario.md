# Auditoría de experiencia de uso (2026-12-02)

Revisión del producto desde quien lo usa: qué se siente al hablarle o escribirle a D.A.R.K., si se entiende qué está haciendo y qué pasa cuando algo falla. Cada hallazgo cita el código que lo produce. Las referencias son a funciones (los números de línea cambian): búsquese por nombre.

## Alcance y método

- **Recorrido:** voz (`_worker_turnos` → `_procesar_turno` → `handle_command`), texto del overlay (`_encolar_texto_manual` → `_text_queue` → `_procesar_cola_texto` → `handle_command`), habla (`speak` → cola FIFO → `_consumir_cola_habla` → `_speak_sync`), política de pintado (`overlay/fachada.py`), puente (`modulos/dark_overlay_bridge.py`) y frontend (`useDarkBridge.ts`, `dark-state.ts`, `routes/index.tsx`, `DarkOverlay.tsx`, `DarkTextInput.tsx`, `DarkFilesMenu.tsx`).
- **Qué se pudo ejecutar:** las suites de Python y de Node, y el andamio de navegador del frontend (`npm run dev`) **sin Núcleo**, que es justo el escenario «sin puente» (UX-02a, UX-05).
- **Qué no se pudo ejecutar:** la conversación por voz real (micrófono, Wyoming, LLM local y Electron). Los hallazgos de voz están **confirmados por lectura de código** (el camino es determinista), pero no se reprodujeron con audio.

Notación: **[C]** confirmado (por código o en la interfaz), **[H]** hipótesis que hay que medir.

## 1. Críticos

### UX-01 · «Para» o «silencio» no callan a D.A.R.K. con la voz principal [C, por código]

- **Categoría:** conversación / interrupción.
- **Evidencia:** al escribir o decir una palabra de `INTERRUPT_WORDS`, `_encolar_texto_manual` y `_procesar_turno` (`nucleo/dark_nucleo.py`) solo levantaban `_interrupt_flag`, `_filler_cancel` y `_tarea_bg_cancel`. La voz Wyoming (`self._tts_voz.hablar(text, parar=parar, …)` en `_speak_sync`) solo se detiene con `parar` (`_tts_parar`) o `_tts_voz.cortar()`, y eso solo lo hace `_interrumpir_habla`. `_interrupt_flag` lo miran el respaldo edge-tts (`_tts_respaldo`) y el reproductor mp3 de las muletillas, nada más. Además la cola FIFO de habla seguía llena: las frases siguientes de una respuesta en streaming sonaban igual, y cada `speak()` vuelve a bajar `_interrupt_flag`.
- **Impacto:** el usuario pide silencio y D.A.R.K. sigue hablando hasta acabar.
- **Frecuencia:** siempre que la voz sea Wyoming/Piper (la configuración por defecto) y la interrupción llegue escrita o como turno de voz. El *barge-in* acústico de la ventana de conversación sí usa `_interrumpir_habla` y funciona.
- **Solución:** que las dos entradas usen el mismo `_interrumpir_habla()` que el barge-in.

### UX-02 · Lo escrito se pierde sin avisar [C]

- **Categoría:** funcional / pérdida de entrada.
- **(a) Sin puente:** `handleSubmit` (`routes/index.tsx`) llamaba `bridge.sendText(text)` e ignoraba el `false` que devuelve cuando el WebSocket no está abierto; `DarkTextInput.enviar()` borraba el valor y cerraba el campo igualmente. Lo mismo hacía `DarkFilesMenu.send()` con los archivos.
- **(b) Núcleo ocupado:** `handle_command` espera el `_command_lock` 8 s; si no lo obtiene dice «Estoy ocupado con otra cosa, un momento.» y **descarta** el texto. Un turno con LLM local supera a menudo 8 s, así que escribir mientras D.A.R.K. responde perdía el mensaje.
- **Impacto:** hay que volver a escribirlo, y en (a) ni siquiera se sabe que no llegó.
- **Solución:** (a) el campo conserva el texto y dice que no se envió; (b) la cola de texto espera su turno en vez de rendirse a los 8 s.

## 2. Importantes

### UX-03 · Un texto escrito no da acuse de recibo [C, por código]

- **Evidencia:** la ruta de voz pinta `thinking` con lo entendido antes de `handle_command` (`_procesar_turno`). La de texto (`_procesar_cola_texto`) no pintaba nada: solo el especialista conversacional pinta `thinking` al llamar al LLM. Una orden resuelta por intención (abrir una app, una herramienta que tarda) no mostraba nada hasta que D.A.R.K. hablaba.
- **Impacto:** tras pulsar Enter el campo se cierra y el overlay no reacciona; no se sabe si se recibió.
- **Solución:** la ruta de texto hace lo mismo que la de voz y, al terminar, si nadie habló, el overlay vuelve a escuchar en vez de quedarse «procesando» hasta el guardián de 60 s.

### UX-04 · Un fallo inesperado se calla [C, por código]

- **Evidencia:** `_procesar_cola_texto` capturaba la excepción y solo hacía `print`; `_worker_turnos` volvía a `listening` sin decir nada. El overlay se quedaba en el último estado (p. ej. `thinking`) hasta que el guardián de la fachada (`_expira_pensamiento`, 60 s) lo apagaba sin explicación.
- **Impacto:** el usuario espera una respuesta que no va a llegar.
- **Solución:** un único `_recuperar_turno_fallido()` para las dos rutas: dice en una frase que algo falló y deja el overlay escuchando.

### UX-05 · Sin puente, la interfaz miente [C, reproducido sin Núcleo]

- **Evidencia:** al cerrarse el WebSocket, `useDarkBridge` solo hacía `setConnected(false)`; el `state` se conservaba. Si el Núcleo cae a mitad de un turno, el overlay seguía en «Procesando» o «Respondiendo» indefinidamente. Con el campo abierto, la cabecera decía «Listo» (`rotuloDeBarra`) sin nadie al otro lado. El único indicio era un punto de 1,5 px (`dark-status-dot[data-connected]`).
- **Impacto:** se habla o se escribe a una interfaz que parece viva y no lo está.
- **Solución:** al perder el puente se sueltan los estados de trabajo (el puente reenvía el estado completo al reconectar, `_estado_para_nuevo_cliente`) y la cabecera dice «SIN CONEXIÓN · Reconectando con el Núcleo…».

### UX-06 · La interrupción solo valía escrita exacta [C, por código]

- **Evidencia:** la comparación era `texto in INTERRUPT_WORDS`. El STT devuelve puntuación (`_corregir_difuso` solo la quita para comparar y, si no encuentra un comando conocido, devuelve el texto original): «Para.», «¡Silencio!» o «Dark, para» no coincidían y entraban como orden normal al intérprete o al LLM.
- **Solución:** normalizar puntuación, tildes y el vocativo «Dark» antes de comparar.

## 3. Moderados

### UX-07 · Pedir silencio cancelaba también el trabajo de fondo [C, por código]

- **Evidencia:** las mismas ramas de UX-01 hacían `_tarea_bg_cancel.set()` con cualquier palabra de interrupción: «silencio» o «cállate» abortaban también una acción larga en curso (`_worker_tareas_bg`).
- **Solución:** separar «callar» (silencio, cállate) de «detener» (para, detente, alto): la primera solo corta la voz.

### UX-08 · El guardián de 60 s puede esconder un trabajo vivo [H]

- **Evidencia:** `FachadaOverlay._expira_pensamiento` pinta `idle` tras 60 s en `thinking` aunque el turno siga. Con un modelo local cargándose en frío es posible.
- **Propuesta:** medir con `DARK_DIAGNOSTICS=1` (traza `overlay_state`) antes de tocarlo. No se cambia en esta pasada.

### UX-09 · La voz también descarta si el turno está ocupado [C, por código]

- **Evidencia:** `_procesar_turno` espera `ESPERA_STT_TURNO_SEGUNDOS` y luego `handle_command` aplica sus 8 s; si un módulo o un plan retiene el lock, la frase dicha se responde con «Estoy ocupado» y se pierde.
- **Propuesta:** aplicar la misma espera que la cola de texto tras medir cuánto retienen el lock los módulos. Pendiente.

### UX-10 · «No entendí» solo existe en la consola [C, por código]

- **Evidencia:** si el STT devuelve vacío, `_procesar_turno` imprime «No entendí, sigo esperando...» y vuelve a `listening`.
- **Decisión:** no se cambia todavía. Ese camino también descarta ruido ambiental y ecos del TTS; decir «no le entendí» en cada falso disparo sería peor. Lo correcto sería un earcon discreto solo cuando hubo voz y el texto salió vacío, y antes hay que medir cuántos falsos disparos hay.

### UX-11 · `acting` no tiene guardián [C, por código]

- **Evidencia:** la fachada arma temporales para `listening` y `thinking`, no para `acting`. Una acción que muere sin pintar otro estado deja «Actuando» en pantalla. Con UX-04 resuelto, el caso más común (una excepción) ya vuelve a escuchar. Pendiente.

## 4. Mejoras

- **UX-12 · La espera en cola es invisible.** Mientras un texto espera a que acabe el turno anterior no se ve que está en cola. Con UX-02b al menos llega; mostrarlo requeriría una pieza nueva en el estado del puente y todavía no se justifica.
- **UX-13 · El estado de conexión es casi invisible.** El punto de estado mide 1,5 px. UX-05 lo resuelve con el texto de la cabecera, sin tocar el punto.

## 5. Arquitectura de la solución

No hace falta ningún módulo nuevo: lo que faltaba ya existía en alguna parte y solo había que usarlo en las rutas que se lo saltaban.

| Hallazgo | Se reutiliza | Archivos |
|---|---|---|
| UX-01, UX-06, UX-07 | `_interrumpir_habla` (barge-in) | `nucleo/dark_nucleo.py`: un clasificador y una `_atender_interrupcion` usados por texto y voz |
| UX-02b, UX-03, UX-04 | el pintado de la ruta de voz, `_command_lock`, `_habla_pendiente`, el reposo diferido de la fachada | `nucleo/dark_nucleo.py`: `_procesar_cola_texto` y `_worker_turnos` comparten `_recuperar_turno_fallido` |
| UX-02a | el `boolean` que `sendText` ya devuelve y la línea de error que el campo ya pinta | `routes/index.tsx`, `DarkTextInput.tsx`, `DarkFilesMenu.tsx`, `DarkOverlay.tsx` (tipos) |
| UX-05 | el reenvío del estado completo al reconectar y `LineaViva` | `lib/dark-state.ts` (función pura `estadoSinPuente`), `hooks/useDarkBridge.ts`, `DarkOverlay.tsx` |

**Archivos nuevos:** ninguno de código de producto; una prueba (`tests/test_experiencia_turno.py`) y este informe.

**Orden y dependencias**

1. Núcleo: interrupción (UX-01/06/07). Independiente.
2. Núcleo: cola de texto (UX-02b/03/04). Comparte `_recuperar_turno_fallido` con `_worker_turnos`.
3. Frontend: `estadoSinPuente` + `useDarkBridge` + cabecera (UX-05).
4. Frontend: envío que no pierde texto (UX-02a). Depende del tipo de `onSubmit` que cambia en `DarkOverlay`.

**Riesgos de regresión**

- *Pintar `thinking` en la ruta de texto* podría tapar las tarjetas de resultados (el habla solo las restaura si venía de `showing_results`): no se pinta cuando hay resultados en pantalla.
- *Esperar el lock* podría encadenar turnos viejos: la espera está acotada y después se usa el camino de siempre.
- *Soltar estados sin puente* oculta el overlay grande; el centinela ya pinta «sin enlace» y el campo, si está abierto, sigue a la vista con «SIN CONEXIÓN».
- `geometria.test.mjs` lee el código fuente de `DarkOverlay.tsx` y `DarkTextInput.tsx` con expresiones regulares: hay que conservar `rotuloDeBarra(state, escribiendo)` y `onEscribiendo?.(value.length > 0)`.

**Validación**

- Python: pruebas nuevas en `tests/test_experiencia_turno.py` (Núcleo armado con `__new__`, como en `test_acciones_ui.py`) y la suite raíz completa.
- Frontend: pruebas de `estadoSinPuente` en `dark-state.test.mjs`, `node --test` de `src/lib`, `npx tsc --noEmit` y una comprobación en el andamio sin Núcleo.

## 6. Estado tras la implementación

| Hallazgo | Estado | Cómo se comprobó |
|---|---|---|
| UX-01, UX-06, UX-07 | Resuelto | `tests/test_experiencia_turno.py` (clasificador y corte por `_interrumpir_habla`). **Sin probar con audio real.** |
| UX-02a | Resuelto | Andamio sin Núcleo: el texto se conserva, aparece el aviso y se borra al editar. |
| UX-02b, UX-03, UX-04 | Resuelto | Pruebas de `_atender_texto_manual`, `_recuperar_turno_fallido` y `_worker_turnos`. Sin probar con el Núcleo en marcha. |
| UX-05 | Resuelto | `estadoSinPuente` (pruebas de Node) y la cabecera «SIN CONEXIÓN» en el andamio. La caída a mitad de un turno real no se reprodujo. |
| UX-08 a UX-13 | Pendientes | Ver cada hallazgo. |

**La revisión independiente encontró problemas en la propia implementación, ya corregidos:**

- El recuperador de fallos llamaba a `speak` dentro de un `except`: si fallaba la voz, mataba el hilo de la cola de texto o el de turnos. Ahora va protegido.
- «Silencio» dicho con D.A.R.K. callado dejaba `_interrupt_flag` levantada y el stream siguiente contestaba «Detenido.». Es un problema anterior, pero el clasificador lo hacía más fácil de provocar. `handle_command` baja la bandera al empezar cada turno.
- «Detener» vacía la cola de texto, para que una orden que esperaba turno no se ejecute después de «para».
- No se pinta reposo si queda una acción de fondo en marcha (`_tarea_bg_activa`).
- El rótulo enseña el nombre del archivo, no la ruta completa.
- El aviso «No llegó» se borra al editar.
- Corrección propia: la frase de fallo ya no ofrece «¿Lo intento de nuevo?», porque un «sí» no tendría a qué responder.

**Limitaciones conocidas**

- Entre la espera del lock y `handle_command` otro turno puede colarse; en ese caso vuelve el «Estoy ocupado» de antes. La ventana es estrecha.
- En la tele, que funciona por sondeo HTTP, `sendText` no puede enviar (solo hay WebSocket en el PC) y el aviso dice «no hay conexión» aunque la cabecera esté conectada.
- Si D.A.R.K. sigue leyendo en voz alta la respuesta anterior cuando llega un texto, el overlay muestra «Procesando» sobre esa voz hasta la siguiente frase.
- Al reconectar no se reenvía solo lo que no llegó: hay que pulsar Enter.

---

# Segunda ronda: presencia y conversación (2026-12-02)

Esta vez no se buscaban fallos, sino qué hace falta para que estar con D.A.R.K. se sienta como estar con alguien que atiende: cómo habla, cuánto dice «señor», si se interesa por lo que se le cuenta y cómo se ve mientras lo hace.

## Método

- **Cerebro medido con el modelo real, antes y después de cada cambio.** El arnés existente `dark_python/probar_estilo.py` se amplió en lugar de crear otro:
  - `--proveedor real` usa el mismo proveedor de chat que D.A.R.K. (`DARK_LLM_PROVIDER=conmutado`: Groq gpt-oss-120b primero y qwen3 4B local de respaldo).
  - `--conversacion` lanza 8 charlas de 3 o 4 turnos. Cada respuesta pasa por el troceo del stream, la `GuardiaHabla` y el trato del Núcleo, como si se dijera en voz alta.
  - `--esfuerzo` y `--pausa` controlan el razonamiento y la cuota.
  - El arnés anota qué modelo contestó cada respuesta. Una tanda en la que mezclan la API y el local no mide nada.
- **Cuota de la API:** Groq permite 1000 peticiones al día y 8000 tokens por minuto. Cada tanda gasta unas 25 peticiones, con pausas para no agotar la cuota que D.A.R.K. necesita en el día.
- **Lo visual** se diagnosticó leyendo el código. Por el acuerdo vigente (planear juntos, con prototipo aislado antes de integrar), no se implementó.

## Hallazgos

### PR-01 · «Señor» en casi cada frase [C, medido]
- **Modelo:** el 88 % de las respuestas de un turno llevaba «señor». En las charlas, 7 veces en dos piezas habladas seguidas y casi siempre con la misma fórmula: «Comprendo, señor.», «Perfecto, señor.».
- **Banco de frases:** 161 de 201 frases lo llevaban.
- **Forma B:** `personalidad.dar_forma_b` se lo añadía a cada resultado de herramienta.

### PR-02 · Contesta con servicio a quien solo le cuenta algo [C, medido]
- «Hoy me fue bien en la universidad» → «Me alegra, señor. Si necesita algo más, dígamelo.».
- «Al profesor le gustó mucho» → «Qué buena noticia, señor. ¿Desea que le ayude con alguna tarea…?».

Es lo contrario de atender.

### PR-03 · Cierre de contestador [C, medido y por código]
- «Si necesita algo más, dígamelo» o una variante apareció en el 24 % de las respuestas.
- Los prompts de narración de `_narrar_resultado` exigían cerrar con «¿Necesita algo más, señor?».
- `dar_forma_b` lo añadía a todo resultado. `PROB_CIERRE` estaba declarado pero no se usaba.

### PR-04 · Copiaba los ejemplos del prompt [C, medido]
- El 28 % de las respuestas copiaba ejemplos, por ejemplo «Entonces descanse señor, si algo queda pendiente lo retomamos después.» palabra por palabra.

### PR-05 · A un saludo contesta «Dígame» [C, por código]
- `_respuesta_casual_rapida` mandaba «buenos días» y «buenas noches» al banco `saludo_normal`.
- Las claves `saludo_dia`, `saludo_tarde` y `saludo_noche` existían, pero nada las usaba.

### PR-06 · Dos frases para una acción de un segundo [C, por código]
- Al abrir una app se decía «Déjeme ocuparme de eso.» antes de «Listo señor, ya abrí Chrome; si necesita algo más, hágamelo saber.».

### PR-07 · La API devolvía respuestas vacías y contestaba el local [C, medido]
- gpt-oss-120b razona dentro del mismo tope de salida que el chat de voz (100 tokens, más 110 de holgura).
- Con el esfuerzo de razonamiento por defecto, 16 de 25 respuestas llegaron vacías y las contestó el modelo local, más lento y más pobre.
- Con `reasoning_effort: "low"`, 25 de 25 contestadas por la API y sin vacías.
- La medición se hizo con `complete`. El chat real usa `stream` con el mismo motor y las mismas opciones; ahí no se midió.

### PR-08 · El banco contradecía las reglas de la propia voz [C]
- «Con gusto» va contra la regla I-SERVIL de la guardia.
- El vocativo iba sin coma («Listo señor, ya…»), y la coma es la pausa que hace la voz.
- Había «¿desea algo más?» en casi cada frase y «acceder a el sistema» en la petición de contraseña.

### PR-09 · (visual) La figura «habla» con sílabas simuladas [C, por código]
- `TesseractCore` se mueve al hablar con `envolventeHabla`, una envolvente sintética.
- El Núcleo ya mide el nivel real de lo que suena (`nivel_salida`, lo usa el barge-in), pero no lo envía a la figura.
- La boca no va con la voz.

### PR-10 · (visual) Movimiento poco tangible [C, por código]
- El teseracto se redibuja a 18 cuadros por segundo.
- Al cambiar de estado, la velocidad de giro salta al valor nuevo (`STATE_STYLE`) en vez de acelerar o frenar.

### PR-11 · (visual) La figura no «mira» a la persona [H, oportunidad]
- Nada en la figura responde a dónde está la persona (cursor, ventana, quien habla). Es una de las señales de presencia más fuertes que faltan.

## Qué se hizo (cerebro y voz)

| Cambio | Dónde | Resuelve |
|---|---|---|
| `DosisDeTrato`: como mucho un «señor» por frase, nunca en dos frases seguidas (45 s), sin vaciar «¿Señor?» ni tocar «el señor Pérez». Se aplica una vez, al decir la frase, antes del trato elegido (vale igual con «señora» o el nombre). | `identidades/trato.py`; `DarkNucleo._dar_voz` en `speak` y `_decir_filler` | PR-01 |
| Banco de frases reescrito: resultado primero, «señor» en 56 de 195 frases y siempre con coma, sin «con gusto» ni cierres en cada frase. Mismas claves y huecos. | `identidades/frases.py` | PR-01, PR-08 |
| La forma B pone «señor» a veces (35 %) y el cierre solo de vez en cuando (30 %, nunca dos en 10 min). | `personalidad.dar_forma_b` | PR-01, PR-03 |
| Prompt de identidad nuevo: atención a lo que cuenta (una pregunta sobre ello), calidez en lo social, sin ofertas ni cierres, «señor» en una de cada tres respuestas aprox., ejemplos nuevos. **Más corto que el anterior** (~976 tokens frente a ~1103), para no quitarle historial al chat local (`num_ctx` 2048). | `identidades/cerebro.py` | PR-02, PR-03, PR-04 |
| Razonamiento bajo en el chat de voz. | `EspecialistaConversacional._llm_chat` | PR-07 |
| Narración de resultados sin el cierre obligatorio. | `_narrar_resultado` | PR-03 |
| A «buenos días» contesta «Buenos días…» y a «hola», el saludo según la hora. | `_respuesta_casual_rapida` | PR-05 |
| Al abrir una app, «Voy.» solo suena si el resultado tarda más de 1,5 s. | `_anunciar_pre_accion(solo_si_tarda)`, `PRE_ACCION_POR_ACCION` | PR-06 |

## Medición con el modelo real

Cada cambio del prompt se midió antes de aceptarlo. Las tandas de Groq anotan qué modelo contestó, y en todas las de abajo fueron 25/25 o 26/26 de la API.

### Un turno, Groq gpt-oss-120b (25 escenarios)

| | Base | v2 (razonamiento bajo) | v3 (final, compacto) | v4 (descartada) |
|---|---|---|---|---|
| «Señor» | 88 % | 0 % | 20 % | 32 % |
| Copia de los ejemplos | 28 % | 0 % | 4 % | 16 % |
| Cierre de asistente | 24 % | 4 % | 0 % | 0 % |
| Frase repetida | 24 % | 0 % | 0 % | 16 % |
| Fragmentada | 28 % | 0 % | 0 % | 4 % |
| Larga | 16 % | 4 % | 12 % | 4 % |

- **v2** dejó «señor» en cero y lo social sonaba a máquina («Me encuentro operativo.», «Agradezco su comentario.»). La v3 pide «señor» en una de cada tres respuestas y calidez en lo social. Ahora contesta «Todo en orden, gracias.» y «Un placer, aquí estaré.».
- **v4** añadía un ejemplo para quitar el «Comprendo…» inicial y una prohibición más fuerte. Salió peor: el ejemplo se copió dos veces palabra por palabra y «Comprendo» solo pasó a ser «Entiendo». Se descartó. De ella se conservó solo la regla de frases cortas, porque bajó las respuestas largas de 3 a 1.
- **Lección para el futuro:** con este modelo los ejemplos se copian y las prohibiciones apenas cambian algo. Conviene pocos ejemplos, muy distintos entre sí y de temas que no se repitan en la conversación real.

### Charlas por el camino real del Núcleo, Groq (8 charlas, 26 respuestas)

Cada respuesta pasa por el troceo del stream, la guardia y la dosis de «señor», como al decirse en voz alta.

| | Base | Final |
|---|---|---|
| Piezas habladas con «señor» | 42 % | 19 % |
| «Señor» en dos piezas seguidas | 7 | 0 |
| Dos «señor» en una pieza | 0 | 0 |
| Respuestas que cierran con «¿algo más?» | 3/26 | 1/26 (falso positivo: «¿Prefiere algo más rápido…?») |

La atención mejoró:

- «Hoy me fue bien en la universidad» → «Me alegra saberlo. ¿Qué asignatura le trajo ese buen resultado?».
- «Fui a almorzar» → «Qué bueno. ¿Disfrutó el almuerzo?».
- «Gracias, ya lo encontré» → «Excelente, señor. Me alegra que haya resuelto el problema.».

### Respaldo local, qwen3 4B (25 escenarios)

| | Prompt anterior | Prompt final |
|---|---|---|
| «Señor» | 76 % | 24 % |
| Larga | 40 % | 20 % |
| Cortada | 24 % | 12 % |
| Fragmentada | 20 % | 12 % |
| Copia de los ejemplos | 20 % | 12 % |
| Frase repetida | 8 % | 0 % |

### Lo que queda

- **Apertura con «Entiendo» o «Comprendo»** (unas 5 de 25 en la API, más en el local). Ningún ajuste del prompt lo corrigió sin empeorar otra cosa.
- **El local inventa anécdotas y datos** («Hace unos años observé…», un gol de Messi «en el minuto 33»). La guardia I-VIDA cubre parte de lo primero; lo segundo ya ocurría antes de este cambio.
- **[C, nuevo] Matemáticas dichas como LaTeX.** «¿Me ayudas a repasar derivadas?» produjo `\(f(x)=x^n\)`. La guardia descartó dos frases, pero otras pasaron y la voz las leería con barras. Queda pendiente: pide decidir cómo se dicen las fórmulas («equis a la ene»).
- **[C, nuevo] Saludo con la hora equivocada.** Alguna vez saluda «buenas noches» con el contexto en las 8:10 de la mañana.

### Arreglo encontrado al medir

`GuardiaHabla` «reparaba» como tuteo un usted correcto dentro de una pregunta: «¿Recuerda el nombre…?» se decía «¿Recuerde el nombre…?», igual que «¿Sigue…?» o «¿Toma…?». Tras «¿», esos verbos ambiguos ya no se tocan; tras «¡» se siguen reparando («¡Mira…!» → «¡Mire…!»). Lo cubre `test_guardia_no_convierte_en_imperativo_una_pregunta_de_usted`.

## Revisión independiente (code-reviewer)

Sin hallazgos críticos. Se corrigieron:

- **El aviso diferido gastaba el «señor» aunque no llegara a sonar.** Ahora se dosifica dentro del hilo, cuando ya va a sonar.
- **Con la voz de Edge, una frase cambiada por la dosis no tenía audio en caché.** Se pregenera también la variante sin «señor».
- **Al quitar el vocativo se rompía «al señor» que no lo era.** «Dígaselo al señor.» quedaba en «Dígaselo al.».
- **No se limpiaba «¿Señor, está ahí?».**
- **La mayúscula se reponía en todo el texto** («p. ej. Algo»). Ahora solo donde se quitó el vocativo.
- **Una frase descartada en modo bloqueado contaba como dicha.**

Todos están cubiertos en `tests/test_trato.py`.

Hallazgos que no requieren cambio:

- Con el trato «ninguno» la dosis cuenta un «señor» que nunca se oye, y no tiene efecto audible.
- «Tiene 1 tareas pendientes» no puede salir: el comentario solo aparece con 3 o más.

## Pruebas

- **Nuevas:**
  - `tests/test_trato.py`: dosis y uso desde el Núcleo.
  - `tests/test_identidad.py`: forma B y saludo de vuelta.
  - `tests/test_experiencia_hibrida.py`: aviso solo si tarda.
  - `tests/test_consolidacion_historial.py`: el chat pide razonamiento bajo.
  - `tests/test_identidad.py`: la guardia no convierte en imperativo una pregunta de usted.
- **Suite completa tras la primera tanda de cambios:** 2722 pruebas.
  - `test_conmutar_investigar_imagenes` fallaba porque la prueba por AST prohíbe una rama `action == "investigar"` en el despacho. Se corrigió y vuelve a pasar.
  - `test_plataforma` falló una vez y pasa al correrla sola. Pertenece al trabajo de plataforma de otra sesión.
- **Suite completa con todos los cambios:** 2747 pruebas, OK (13 omitidas, 1 fallo esperado).

## Propuestas visuales (para decidir juntos)

Siguiendo el acuerdo de planear lo visual en conjunto (preguntas, guion y prototipo aislado en `prototipos/`, e integrar solo con el visto bueno), estas son las candidatas:

1. **Voz real en la figura (PR-09).** El Núcleo envía el nivel real de lo que suena por un mensaje ligero del puente, y la figura crece, brilla y late con la voz de verdad. Las sílabas simuladas se quedan solo como respaldo sin puente.
   **Elegida. Prototipo en `prototipos/voz-figura/`**, pendiente del visto bueno; todavía no toca D.A.R.K. Usa la figura copiada tal cual y la alimenta con las muestras Piper de `dark_python/voz/muestras/`, con el nivel calculado como el reproductor (RMS por bloques de 23 ms) y un puente simulado (mensajes por segundo y retardo). La reacción tiene capas que se encienden o apagan para compararlas con «Hoy»:
   - **Respira:** crece y brilla con el volumen.
   - **Sílabas:** cada golpe de voz enciende las aristas del frente; unas 5,5 por segundo.
   - **Pausas:** en comas y puntos la figura se recoge, frena el giro y baja el halo.
   - **Ondas:** en los acentos fuertes sale un anillo de la órbita.

   La escala se calibró con las muestras: mediana −20 dBFS, percentil 90 −12 y pico −6,5 dBFS, mapeados de −42 a −8 dBFS. Para verlo, desde la raíz del repo: `python -m http.server 8000` y abrir `http://localhost:8000/prototipos/voz-figura/`.

   **Integrada (2026-12-03), con la configuración elegida:** todas las capas, voz real, intensidad 1,80 y dibujo a la frecuencia de la pantalla. El retardo de 40 ms del prototipo es la latencia que no hay que superar; no se añade a propósito.
   - **Núcleo.** El hilo `voz-figura` (`DarkNucleo._seguir_voz_con_la_figura`) manda unas 30 veces por segundo, mientras suena la voz, el nivel del bloque que suena (`nivel_voz_para_figura`). Al callar manda un cero.
   - **Motores de voz.** El nivel sale de `nivel_voz`, que es el bloque actual, sin el retraso de 150 ms que `nivel_salida` lleva a propósito para el barge-in. Lo tienen `ReproductorPCM`, `TtsWyoming` y `TtsPorCadena`. Un motor sin él usa `nivel_salida`; uno sin audio medible (MP3 por VLC) no publica nada.
   - **Puente.** `level()` ya no difunde la instantánea completa: manda `{"level":0.53}`. El valor queda en el estado para la tele y `/state`. Una interfaz antigua ignora ese mensaje.
   - **Interfaz.** `useDarkBridge` lo atiende aparte, sin estado de React. `lib/voz/envolvente.ts` guarda el nivel y calcula las capas (`reaccionarAVoz`).
   - **Teseracto.** `TesseractCore` las dibuja a la frecuencia de la pantalla, con ondas incluidas. Color, halo y velocidad pasan de un estado a otro con un muelle de ~0,35 s en vez de saltar (las transiciones CSS de color y halo se quitaron porque se comían las sílabas).
   - **Nebulosas.** Respiran con la voz real (solo esa capa). Además se corrigió un fallo previo de la nebulosa v2: pasaba `level` como si fuera el tiempo y nunca se movía con la voz.
   - **Sin nivel durante 3 s.** Las figuras vuelven a la envolvente sintética.

   **Verificación de punta a punta:** puente real, el método real del Núcleo y la interfaz de desarrollo, con una muestra Piper sonando a su ritmo.
   - Unos 130 niveles en 4,5 s (≈29 por segundo).
   - Figura a 60 cuadros por segundo (antes 18).
   - Halo entre 44 % y 68 % con la voz, 33 tonos de color en 3 s y ondas en los acentos.

   **Revisión independiente (code-reviewer): aprobada, sin hallazgos críticos.** Se aplicaron dos arreglos:
   - **Silencio en «hablando».** Con el estado en «hablando» y nada sonando todavía (el modelo prepara la frase siguiente), a los 3 s la figura caía a la envolvente sintética e inventaba sílabas. Ahora, si el motor de voz es medible, el Núcleo manda un cero por segundo en ese caso (`_hablando_en_silencio`). Un motor sin medición sigue sin mandar nada y conserva la sintética.
   - **Coste en reposo.** Fuera de la voz, el bucle va a 30 cuadros por segundo en lugar de a la frecuencia de la pantalla, porque el overlay está siempre encendido. Medido: 61 cuadros por segundo hablando y 26 escuchando.

   Sin cambio: con «reducir movimiento» el teseracto no anima, como antes, y la nebulosa v2 sí respira con la voz. Hay que decidirlo si se quiere unificar.

   **Pendiente:** probarlo con la voz real dentro de la app de escritorio (Electron).
2. **Mirada (PR-11).** La figura se inclina y gira levemente hacia donde está la persona (cursor o lado de la ventana) y, al escuchar, se orienta y se concentra hacia ella.
3. **Estados que fluyen (PR-10).** Velocidad, color y tamaño pasan de un estado a otro con muelles, en lugar de cambiar de golpe, y el dibujo se hace a la frecuencia de la pantalla. Pensar se lee como recogerse hacia dentro y hablar, como irradiar hacia fuera.
4. **Profundidad.** Capas con paralaje (partículas, retícula y halo a distintas profundidades) que reaccionan a la mirada y a la voz, para que la figura se sienta dentro de un espacio y no pintada sobre él.

## Limitaciones

- Nada de esto se probó con la voz real (micrófono, Wyoming/Piper) ni en Electron.
- Las charlas del arnés usan `complete`, no `stream`.
- El historial del chat guarda lo que dejó pasar la guardia, no lo que dejó la dosis. El modelo ve en sus respuestas anteriores algún «señor» que no llegó a decirse. Como el prompt ya pide pocos, el efecto debería ser menor, pero no se midió.

### Overlay conectado (prototipo `prototipos/overlay-conectado/`, aprobado)

- **Figura** (`TesseractCore.tsx`): un solo cian (el bloqueo sigue en rojo), halo que ilumina el espacio, chispas en los vértices, paquetes de energía por las aristas al pensar, actuar o transcribir, y un latido en cada cambio de estado. Las capas de la voz no cambian.
- **Resultados** (`ResultsCards.tsx`, `lib/teseracto/despliegue.ts`): cada uno sale de un vértice interior, flota a la derecha y vuelve al terminar. Sin teseracto en pantalla, el punto aparece ya en su sitio. El carrusel no cambia.
- **Revisión independiente:** aprobada con cambios. Aplicados: la posición de los vértices solo se lee mientras hay resultados; la etiqueta no se pulsa ni se anuncia hasta que llega su punto; con movimiento reducido hay un punto fijo.
- **Límite conocido:** con la figura inactiva o con movimiento reducido no se sueltan sus aristas.
- **Fallos que no son de este cambio:** cuatro pruebas de `geometria.test.mjs` sobre la hoja de estilos.
- **Comprobado en el navegador (7-12-2026), con el puente real:** la figura sigue todos los estados; los puntos salen de la figura central y vuelven a ella, y el clic abre la imagen. Apareció un fallo: los puntos salían del teseracto del centinela, en la esquina, porque su registro pisaba al central. Corregido con prueba: solo se publica la figura sin `sinHud`.
- **Pendiente:** probar en Electron con el Núcleo, incluido Escape (lo atiende el Núcleo). Al pasar a reposo la figura se oculta, así que los puntos vuelven hacia un centro vacío.
- **Al buscar en internet:** las aristas del cubo interior se sueltan y sus ocho puntos flotan dentro hasta que llegan los resultados, que salen de entre ellos. La señal es `buscando` (puente del overlay), abierta por `investigar`, `buscar_imagenes_texto` y `_ampliar_imagenes`; no la borra el habla y aplaza el reposo, que antes ocultaba la figura 4 s después del «Enseguida.».
