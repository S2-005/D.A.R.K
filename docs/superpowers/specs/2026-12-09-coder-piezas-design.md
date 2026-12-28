# Coder nuevo: webs compuestas con piezas editables — diseño

Fecha: 2026-12-09. Estado: borrador para aprobación del usuario.

## Intención y porqué

Hoy toda web que pide «mostrar algo» sale del mismo molde: el planificador de Tareas la manda al stack `inmersivo`
(`especialista_tareas.py:968`), el modelo solo rellena un JSON (`_SYSTEM_MUNDO`, `validar_mundo`) y un motor fijo
(`kit/inmersivo/motor.js`) dibuja siempre lo mismo: un viaje 3D con scroll hacia dentro, estaciones de texto, fichas al
pasar el cursor. Las páginas son idénticas entre sí y no pueden tener lógica propia. Las webs `vanilla` siguen con el
generador antiguo.

El usuario quiere:
- que cada página tenga **su propia lógica**: agarrar y girar objetos, scroll horizontal, que un clic lleve a otra
  página (sitios de varias páginas), no solo scroll hacia dentro y fichas;
- que no todas sean mundos 3D: también **páginas sencillas sin 3D que no se vean genéricas**;
- que «no parezcan hechas por una IA», con sus criterios (referencias: river.com y zentry.com):
  - **vida sutil**: todo respira un poco (la luz que recorre el teléfono de River), no adorno;
  - **movimiento coherente**: animaciones elaboradas de una misma familia (texto grande que aparece, paneles que se
    abren, transiciones de Zentry);
  - **contraste, no tonos**: dos colores enfrentados (café clarísimo contra negro), nunca tres matices del mismo color;
  - **coherencia visual**: todo del mismo mundo; la misma esquina suave en todo;
  - **espacio y escala**: pocas cosas por bloque, mucho aire, letra grande sin ser descomunal;
  - **tarjetas sí, pero pocas, grandes y con arte propio** (como River); nunca tarjetas como molde de relleno (muchas
    cajas pequeñas iguales con borde/sombra).

Lección que lo condiciona (pruebas de figuras, 2026-12-08/09): los modelos gratuitos no crean de cero piezas visuales
de calidad, pero **sí editan de verdad** una base de calidad (Nemotron: 45-92 % del código, capas nuevas, el «agujero
blanco» que el usuario aprobó). D.A.R.K. nunca debe depender de un modelo de pago.

## Objetivos

1. El coder compone cada web con **piezas de calidad** (estructuras, interacciones, movimiento, arte) que **elige y
   edita** el modelo, escribiendo los archivos reales de la página (HTML/CSS/JS), no un JSON para un motor fijo.
2. Un paso de **dirección de arte** previo fija la identidad de la página (dos colores en contraste, letra, esquina,
   escala, carácter del movimiento) y todo lo demás obedece a ella.
3. Webs **de una o varias páginas**, con o sin 3D.
4. **Verificación visual** con los criterios del usuario, en rondas de corrección.
5. Variedad real entre proyectos.

## No objetivos (de este proyecto)

- La conversación de Tareas (que hable con sus propias palabras y ayude a madurar la idea): proyecto siguiente.
- Apps de escritorio reales: proyecto posterior.
- Las apps React (`generar_app_react`, `kit/apps/`) no cambian aquí.
- No se generan piezas nuevas de cero con el modelo dentro del flujo del usuario; la biblioteca la amplía el equipo
  (o Gemini/Claude fuera de línea, con aprobación del usuario), como con las figuras.

## Anti-objetivos (fracaso aunque funcione)

- Que las webs sigan reconociéndose como «la misma plantilla con otro color».
- Paletas de tres tonos del mismo color, degradados morados, emojis como iconos, rejillas de tres tarjetas iguales,
  «Bienvenido a…», textos de relleno.
- Animaciones que cada una va por su lado, o que llaman la atención en vez de dar vida.
- Una web rota o en blanco: siempre debe abrirse con doble clic y degradar bien sin WebGL o con movimiento reducido.
- Depender de un modelo de pago para que el resultado sea aceptable.

## Restricciones

- Windows; la web se abre con **doble clic** (`file://`): sin módulos ES ni `fetch` en la página entregada; scripts
  clásicos (lo que ya hace `inmersivo.min.js`).
- Sin red al abrirla: fuentes, scripts e imágenes van dentro del proyecto (`kit/fuentes` ya existe).
- Modelos gratuitos por defecto (Groq gpt-oss, Gemini, NVIDIA Nemotron si hay clave); si el usuario configuró otros
  (OpenAI, Anthropic…), se usan también. Visión solo con modelos gratuitos o configurados.
- El modo instalado y el de desarrollo del Núcleo no cambian.
- Español en código, comentarios, textos y documentación.
- Patrón del repo: contrato en `contratos/`, la lógica en `especialistas/`; los tests de frontera por AST deben seguir
  pasando.

## Enfoques considerados

- **A. Kit de piezas que el modelo combina y edita (elegido).** Biblioteca de piezas de calidad pensadas para editarse;
  el modelo elige, edita con parches y escribe el pegamento y el contenido; dirección de arte previa; revisión visual.
  A favor: variedad y lógica propia con modelos gratuitos; aprovecha lo que funcionó con las figuras. En contra: hay que
  construir y cuidar la biblioteca; el techo de calidad lo ponen las piezas.
- **B. Ampliar el motor JSON con más opciones.** Fiable y barato, pero el modelo nunca escribe lógica y todo sigue
  pareciendo de la misma familia. Descartado.
- **C. Código libre de cero con un modelo potente.** Máxima libertad, pero con modelos gratuitos sale pobre y genérico
  (como las figuras); solo funcionaría con modelos de pago. Descartado.

El usuario eligió A el 2026-12-09.

## Diseño

### 1. Piezas (`dark_python/especialistas/kit/piezas/`)

Cada pieza es una carpeta autocontenida y editable:
- `pieza.json`: nombre, categoría, qué hace en una frase, cuándo usarla, qué parámetros de la dirección de arte
  consume, y sus **puntos de edición** (qué partes están pensadas para cambiarse).
- su HTML (fragmento con marcadores claros), su CSS (solo variables de la dirección de arte, nada de colores sueltos) y
  su JS (script clásico que se registra en un espacio común, p. ej. `DARK.piezas.<nombre>`).

Categorías y primer lote (unas 10-12 piezas; se amplía con el tiempo):
- **Estructuras**: portada tipográfica (texto enorme en composición, estilo Zentry); portada con objeto central (una
  figura o arte en el centro); tarjetas de escenario (pocas, grandes, con arte propio, estilo River); galería horizontal;
  panel que se abre; cifras o datos vivos (el precio que se mueve de River); cierre.
- **Interacciones**: recorrido por scroll hacia dentro (el motor actual pasa a ser esta pieza, sin perder nada);
  scroll horizontal; objeto que se agarra y se gira; clic que navega a otra página.
- **Lenguaje de movimiento** (`kit/piezas/movimiento/`, común a todas): apariciones de texto, revelado con máscara,
  apertura de paneles, transición entre páginas y **vida sutil** (barridos de luz, respiración, reacción al cursor).
  Un solo juego de tiempos y curvas por página, elegido por la dirección de arte; ninguna pieza anima por su cuenta
  fuera de este lenguaje. Respeta `prefers-reduced-motion`.
- **Arte**: las figuras de la biblioteca (`kit/figuras/`, ya integradas con recarga en vivo) como arte de una tarjeta
  o centro de una portada, y fondos procedurales 2D (luz, grano, arcos) para páginas sin 3D.

### 2. Dirección de arte

Primer paso de la composición: el modelo, a partir del plan de Tareas, produce un JSON de dirección validado por un
contrato nuevo (`validar_direccion` en `contratos/especialista.py`):
- dos colores en contraste (fondo y figura) con contraste mínimo comprobado; matices solo por opacidad; un acento
  opcional que no sea un tercer tono del mismo color;
- pareja de letras de las fuentes incluidas, escala tipográfica (grande sin ser descomunal), radio de esquina único;
- carácter del movimiento (uno de los juegos del lenguaje de movimiento);
- estructura: páginas, y para cada una, la secuencia de piezas y la interacción principal;
- qué arte lleva cada bloque (figura de la biblioteca con su pedido de edición, fondo procedural o ninguno).

Esto sustituye a la paleta libre de hoy y concentra las decisiones que hacen única la web.

### 3. Composición y edición

Con la dirección aprobada por el contrato, el coder copia las piezas elegidas al proyecto y el modelo escribe la web
de verdad: rellena el contenido, edita las piezas con parches BUSCAR/REEMPLAZAR (el mismo formato y reglas que ya
funcionan en el editor de figuras) y escribe el pegamento propio de esa página (la «lógica diferente»). Las páginas
de un sitio comparten la dirección de arte y la transición entre páginas.

Las figuras con pedido de edición siguen el flujo ya planeado: la web se abre con la figura base y la versión editada
la sustituye en vivo cuando se aprueba (`kit/figuras/runtime.js`, `figuras_kit.py`).

### 4. Verificación

- Técnica: sin errores de consola, todos los archivos presentes, abre con doble clic, captura en escritorio y móvil,
  respaldo sin WebGL.
- Visual (rondas, como el banco de figuras): capturas en varios puntos del recorrido y en dos instantes para ver la
  vida y el movimiento; el evaluador puntúa los criterios del usuario (vida sutil, coherencia del movimiento, contraste
  de dos colores, coherencia visual, espacio y escala, tarjetas de escenario y no de relleno) y devuelve defectos
  concretos que vuelven al modelo como correcciones.
- La web se entrega cuando pasa la verificación técnica y la mejor ronda visual; las figuras siguen mejorando en vivo.

### 5. Flujo y variedad

- Tareas sigue eligiendo el stack; `inmersivo` y `vanilla` (webs) van al compositor nuevo. Que una web sea 3D pasa a
  ser una decisión de la dirección de arte, no un camino aparte.
- Variedad entre proyectos: historial de direcciones y piezas usadas por proyecto (como hoy
  `~/.dark_cache/inmersivo_variedad.json`), que el paso de dirección de arte recibe para no repetirse.

### 6. Orden de construcción

1. **Prototipo aislado** en `prototipos/coder-piezas/`, sin tocar el coder: el lenguaje de movimiento, 5-6 piezas y
   dos webs hechas a mano con ellas y direcciones de arte opuestas (una sencilla sin 3D tipo River, una con portada 3D
   y scroll horizontal tipo Zentry). El usuario las ve y las juzga antes de seguir.
2. Banco de composición: el modelo compone y edita una web con esas piezas a partir de un plan (como `probar.py`), con
   el evaluador de criterios; medir con Nemotron, gpt-oss y Gemini.
3. Integración en el coder: contrato de dirección, compositor, verificación, enganche en `tool_escribir_codigo`;
   el motor inmersivo actual queda como pieza.
4. Resto de piezas del primer lote y varias páginas.

## Decidido por el usuario

- Enfoque A (2026-12-09).
- Los criterios de «no genérica» y la regla de tarjetas (pocas, grandes, con arte propio).
- Figuras: la web se abre con las bases y muestra en vivo cada figura editada; con los modelos que haya configurados.

## Llamadas mías (corregibles)

- Primer lote de unas 10-12 piezas; el prototipo con 5-6.
- El motor inmersivo actual no se tira: pasa a ser la pieza «recorrido hacia dentro».
- Las piezas no las genera el modelo para el usuario dentro del flujo (ver abajo quién las escribe).
- La dirección de arte la decide el coder a partir del plan; cuando se rediseñe Tareas podrá proponerla.

- **Quién escribe las piezas:** Claude en sesión con el usuario, como las figuras. Cada pieza se pule con capturas
  y el usuario juzga el resultado.
- **Puerta del prototipo (paso 1 → 2):** el usuario tiene que aprobar las dos webs del prototipo. Si no le gustan, se
  rehacen las piezas con sus correcciones; no se vuelve a B ni a C.
- **Rondas y respaldo:** como máximo 3 rondas visuales, más las reparaciones técnicas, que no cuentan para ese tope
  (igual que en el banco de figuras). Se entrega la mejor ronda que pase la verificación técnica. La aprobación visual
  es una puntuación media de al menos 7 sobre 10 en los criterios del usuario y ningún criterio por debajo de 5. Si
  ninguna ronda la alcanza, se entrega la mejor igualmente y DARK dice qué criterios fallan. Si ninguna ronda pasa la
  verificación técnica, se entrega la versión anterior que sí funcionaba (sin edición) y se avisa.
- **Evaluador:** el rol `vision` que ya existe (Gemini y lo que haya configurado) para las capturas, y el rol de texto
  para las decisiones, como en el banco. Sin ningún modelo de visión, solo hay verificación técnica y DARK lo avisa.
- **Convivencia con lo actual:** el compositor nuevo y el camino actual (`generar_web_inmersiva`, `validar_mundo`,
  generador `vanilla`) conviven tras una opción de configuración hasta que el nuevo los supere en el banco del paso 2
  con los mismos pedidos. Después se retira el camino actual y su motor pasa a ser la pieza «recorrido hacia dentro».
  Los tests actuales siguen pasando mientras convivan.
- **Varias páginas:** archivos HTML reales (`index.html`, `servicios.html`…), que funcionan con `file://`, con el
  botón Atrás y con enlaces directos. La continuidad la da una transición de salida y entrada del lenguaje de
  movimiento; la escena 3D se vuelve a crear en cada página.
- **Contraste mínimo:** 4,5:1 (WCAG AA) entre el texto y su fondo. El acento, si lo hay, debe distinguirse de los dos
  colores por tono, no solo por claridad.

## Lo que queda al constructor

- El formato exacto de `pieza.json` y del espacio `DARK.piezas`, y cómo se empaqueta Three.js para las piezas 3D
  como script clásico (hoy va dentro de `inmersivo.min.js`).
- Cuántos puntos de captura y qué escala del evaluador.
- Cómo se reparte el contexto del modelo cuando la página tiene muchas piezas (qué piezas van completas y cuáles
  resumidas).
