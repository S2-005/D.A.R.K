# Prototipo del coder con piezas — plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hacer, sin tocar el coder, el lenguaje de movimiento, 6 piezas y dos webs hechas con ellas a partir de un JSON (una tipo River sin 3D y otra tipo Zentry con portada 3D que se agarra y una galería horizontal) para que el usuario las juzgue.

**Architecture:** Todo vive en `prototipos/coder-piezas/`. Cada pieza es una carpeta (`pieza.json`, `pieza.html`, `pieza.css`, `pieza.js`) que solo usa las variables CSS de la dirección de arte y el lenguaje de movimiento `DARK.vida`. `ensamblar.py` lee el JSON de una web (dirección + secuencia de piezas + contenido), copia las piezas y escribe una página que se abre con doble clic. Es el embrión del compositor: en el paso 2, ese JSON y las ediciones las hará el modelo.

**Tech Stack:** HTML, CSS y JS en scripts clásicos (sin módulos: `file://`); Three.js 0.170 empaquetado con esbuild como script clásico solo para la web 3D; Python 3.12 para ensamblar y capturar; `node --test` y `unittest`; capturas con `revisor_visual.capturar_pantallas` (Electron oculto).

**Spec:** `docs/superpowers/specs/2026-12-09-coder-piezas-design.md`

## Global Constraints

- La web entregada abre con doble clic (`file://`): sin `import`, `import()`, `fetch` ni CDN; todo va dentro de la carpeta de salida.
- Colores: solo dos en contraste (`--fondo`, `--figura`), matices solo por opacidad (`color-mix(... transparent)`), un `--acento` opcional; contraste texto/fondo ≥ 4,5:1; el acento difiere en tono (≥ 25° de matiz) de los dos colores.
- Una sola esquina (`--radio`) para todo; tarjetas solo pocas (máx. 4 por bloque), grandes y con arte propio; nada de bordes marcados ni sombras de molde.
- Todo el movimiento pasa por `DARK.vida`, con el juego de la dirección; ninguna pieza define sus propias curvas ni duraciones. `prefers-reduced-motion` deja todo en su estado final sin animar.
- Las capturas usan `?captura=1&avance=<0..1>&t=<segundos>`: estados finales de aparición, scroll en esa fracción y la vida sutil congelada en el instante `t` (en Electron oculto `requestAnimationFrame` no corre).
- Español en código, comentarios y textos; los textos de las webs no son de relleno («Bienvenido a…» prohibido).
- Fuentes: las del kit (`dark_python/especialistas/kit/fuentes/`) más **Anton** (OFL, `@fontsource/anton`) para la portada tipográfica, copiada con su licencia.
- Sin commit: el usuario no lo ha pedido (`prototipos/` está sin seguimiento).

## Review Focus

- Ventana estrecha (390 px de ancho): la portada tipográfica no debe desbordarse y la galería horizontal debe seguir funcionando (con scroll vertical normal en móvil). Prueba: captura a 390×844 en la tarea 4 y en la 5.
- Sin WebGL: la web 3D debe mostrar el texto y una imagen de respaldo, no quedarse negra. Prueba: `?sinwebgl=1` fuerza el camino sin WebGL; captura en la tarea 5.
- Movimiento reducido: con `prefers-reduced-motion`, nada se queda oculto esperando una animación. Prueba: `?reducido=1` simula la preferencia; test en la tarea 1 y captura en la tarea 4.
- Contenido largo (titular de 60 caracteres, tarjeta con texto de 300): no rompe la composición. Prueba: una variante `rio-largo.json` ensamblada y capturada en la tarea 4.
- Arrastrar la figura sin soltar fuera de la ventana o con el dedo: el giro no se queda «pegado». Prueba: test de lógica de arrastre en la tarea 5 (eventos `pointerdown`/`pointerup`/`pointercancel`/`lostpointercapture`).

---

### Task 1: Dirección de arte y lenguaje de movimiento

**Files:**
- Create: `prototipos/coder-piezas/nucleo/direccion.js`, `prototipos/coder-piezas/nucleo/vida.js`
- Test: `prototipos/coder-piezas/pruebas/direccion.test.mjs`, `prototipos/coder-piezas/pruebas/vida.test.mjs`

**Interfaces:**
- Produces (`direccion.js`, script clásico que también exporta para Node con `if (typeof module !== "undefined") module.exports = ...`):
  - `contraste(a: string, b: string) -> number` (relación WCAG, colores `#rrggbb`).
  - `validarDireccion(dir) -> string[]` (errores en español; vacío = válida). `dir = { fondo, figura, acento?, letras: { titular, texto }, radio: number (px), escala: "contenida" | "amplia", juego: "sereno" | "enfatico" }`.
  - `aplicarDireccion(dir, raiz = document.documentElement)`: escribe `--fondo --figura --acento --radio --letra-titular --letra-texto` y las 6 variables de escala `--t-0 … --t-5` (rem).
- Produces (`vida.js`): `DARK.vida = { JUEGOS, iniciar(juego), retardo(i) -> ms, aparecer(el), revelar(el), abrirPanel(el, abierto), barridoLuz(el), respirar(el), modo -> "normal" | "captura" | "reducido" }`. Las piezas marcan elementos con `data-vida="aparecer|revelar|barrido|respirar"` y `iniciar` los engancha con `IntersectionObserver`. `JUEGOS = { sereno: { curva: "cubic-bezier(.22,1,.36,1)", duracion: 900, escalon: 80 }, enfatico: { curva: "cubic-bezier(.7,0,.2,1)", duracion: 1100, escalon: 60 } }`. `retardo(i) = min(i, 8) * escalon`.

- [ ] **Step 1: Write the failing tests**

```js
// direccion.test.mjs
test("contraste negro/blanco ≈ 21", () => assert.ok(Math.abs(contraste("#000000", "#ffffff") - 21) < 0.01));
test("rechaza contraste < 4,5", () => assert.match(validarDireccion({ ...base, fondo: "#777777", figura: "#888888" }).join(), /contraste/));
test("rechaza acento con el mismo matiz que la figura", () => assert.match(validarDireccion({ ...base, figura: "#e8d9c0", acento: "#c9b48f" }).join(), /acento/));
test("acepta negro y café clarísimo", () => assert.deepEqual(validarDireccion({ ...base, fondo: "#0b0a09", figura: "#e8d9c0" }), []));
// vida.test.mjs
test("retardo escalonado con tope en 8", () => { iniciarSinDom("sereno"); assert.equal(retardo(3), 240); assert.equal(retardo(20), 640); });
test("modo reducido con ?reducido=1", () => assert.equal(modoDesde("?reducido=1", false), "reducido"));
test("modo captura con ?captura=1", () => assert.equal(modoDesde("?captura=1", false), "captura"));
test("prefers-reduced-motion manda", () => assert.equal(modoDesde("", true), "reducido"));
```
(`base` es una dirección válida definida en el test; `modoDesde(busqueda, prefiereReducido)` e `iniciarSinDom(juego)` se exportan para Node.)

- [ ] **Step 2:** Run `node --test prototipos/coder-piezas/pruebas/` → FAIL (módulos no existen).
- [ ] **Step 3:** Implementar `direccion.js` y `vida.js`. En modo `captura` y `reducido`, `aparecer`/`revelar` ponen el estado final sin transición; en `captura`, `barridoLuz` y `respirar` fijan su fase con `t` de la URL (`fase = (t % periodo) / periodo`) en vez de animar.
- [ ] **Step 4:** Run `node --test prototipos/coder-piezas/pruebas/` → PASS.

### Task 2: Ensamblador y página base

**Files:**
- Create: `prototipos/coder-piezas/ensamblar.py`, `prototipos/coder-piezas/nucleo/base.html`, `prototipos/coder-piezas/nucleo/base.css`, `prototipos/coder-piezas/fuentes/` (Anton 400 woff2 + licencia), `prototipos/coder-piezas/piezas/_prueba/` (pieza mínima para el test)
- Test: `prototipos/coder-piezas/pruebas/test_ensamblar.py`

**Interfaces:**
- Consumes: `direccion.js`, `vida.js` (Task 1).
- Produces: `ensamblar(ruta_json: str, salida: str) -> str` (ruta del `index.html`). JSON de una web: `{ "titulo", "direccion": {…Task 1…}, "bloques": [ { "pieza": "<carpeta>", "contenido": { clave: valor | [ … ] } } ] }`. Contrato de pieza: `pieza.json = { nombre, categoria, frase, usar_cuando, consume: [variables], edicion: [puntos], contenido: { clave: "texto" | "lista" } }`; `pieza.html` con huecos `{{clave}}` y bloques repetidos `{{#lista}}…{{/lista}}`; `pieza.css` con selectores bajo `[data-pieza="<nombre>"]`; `pieza.js` registra `DARK.piezas["<nombre>"] = { iniciar(raiz, direccion) }`.
- Salida: `index.html`, `estilos.css` (base + piezas), `pagina.js` (direccion + vida + piezas, en ese orden), `fuentes/`, `arte/`. Escapa HTML en el contenido; aborta si falta una clave de contenido que la pieza exige o si `validarDireccion` (vía `node`) devuelve errores.

- [ ] **Step 1: Write the failing tests** — `test_ensambla_pieza_de_prueba` (existen los 3 archivos y no queda `{{` en `index.html`), `test_escapa_html_del_contenido` (`<b>` sale como `&lt;b&gt;`), `test_falta_contenido_aborta` (`ValueError` que nombra la clave), `test_direccion_invalida_aborta` (`ValueError` con «contraste»).
- [ ] **Step 2:** Run `python -m unittest discover -s prototipos/coder-piezas/pruebas` → FAIL.
- [ ] **Step 3:** Implementar `ensamblar.py` (CLI: `python ensamblar.py webs/<web>.json salida/<web>`), `base.html` (lienzo, `<main>`, carga de `estilos.css` y `pagina.js`) y `base.css` (reset, `@font-face` locales, cuerpo con `--fondo`/`--figura`, escala `--t-*`).
- [ ] **Step 4:** Run lo mismo → PASS.

### Task 3: Captura y mosaico

**Files:**
- Create: `prototipos/coder-piezas/capturar.py`

**Interfaces:**
- Consumes: `revisor_visual.capturar_pantallas(url, carpeta, anchos=..., espera_ms=..., log=...)` (mismo uso que `prototipos/figura-generada/probar.py:capturar_vistas`, con `dark_python` en `sys.path`).
- Produces: `capturar(carpeta_web: str, avances=(0, .25, .5, .75, 1), instantes=(0, 1.5), anchos=((1440, 900), (390, 844)), extra="") -> list[str]` y `mosaico(pngs, destino) -> str`. CLI: `python capturar.py salida/<web> [--extra "sinwebgl=1"]` deja `salida/<web>/capturas/` y `salida/<web>/mosaico.png`, e imprime los errores de consola (debe ser una lista vacía).

- [ ] **Step 1:** Implementar y probar con la web de `_prueba` de la Task 2: el mosaico existe y los errores de consola son `[]`.

### Task 4: Piezas sin 3D y web «río» (tipo River)

**Files:**
- Create: `prototipos/coder-piezas/piezas/{portada-tipografica,tarjetas-escenario,cifra-viva,cierre}/` (los 4 archivos cada una), `prototipos/coder-piezas/webs/rio.json`, `prototipos/coder-piezas/webs/rio-largo.json`

**Interfaces:**
- Consumes: Tasks 1-3.
- Piezas:
  - `portada-tipografica`: titular enorme partido en dos líneas en esquinas opuestas (como Zentry), bajada en monoespaciada, aparición por palabras con `retardo(i)`; `--t-5` como máximo (nunca más de 9vw).
  - `tarjetas-escenario`: 2-4 tarjetas grandes, sin borde, con `--radio`, cada una con su arte procedural (arcos de luz y grano dibujados en `<canvas>` con `--figura`/`--acento`), titular, texto corto y botón; `data-vida="revelar"`; al hacer clic se expande (`abrirPanel`).
  - `cifra-viva`: un número que cambia suavemente (valores del contenido, interpolados) en una cápsula con `barridoLuz` que recorre su borde, como el teléfono de River.
  - `cierre`: frase final grande y llamada a la acción con `respirar`.
- `rio.json`: «Barbería La Zona» (negro `#0b0a09` y café clarísimo `#e8d9c0`, Figtree + Anton, `radio` 28, `escala` contenida, juego `sereno`): portada-tipografica → cifra-viva (turnos de hoy, espera en minutos) → tarjetas-escenario (3: corte, barba, ritual) → cierre (reservar). Textos reales y concretos, en español.

- [ ] **Step 1:** Escribir las 4 piezas y `rio.json`; `python ensamblar.py webs/rio.json salida/rio` sin errores.
- [ ] **Step 2:** `python capturar.py salida/rio` y `python capturar.py salida/rio --extra "reducido=1"` → errores de consola `[]`. Ensamblar y capturar también `rio-largo.json` (titular de 60 caracteres, tarjeta de 300).
- [ ] **Step 3:** Revisar el mosaico con los criterios del spec (vida sutil visible entre `t=0` y `t=1.5`, dos colores, una esquina, aire, nada desbordado a 390 px) y corregir hasta que se cumplan. Anotar en el informe qué se corrigió.

### Task 5: Piezas 3D y web «umbral» (tipo Zentry)

**Files:**
- Create: `prototipos/coder-piezas/tres/entrada.js` → `prototipos/coder-piezas/tres/tres.min.js` (esbuild, `--format=iife`), `prototipos/coder-piezas/piezas/{portada-objeto,galeria-horizontal}/`, `prototipos/coder-piezas/webs/umbral.json`
- Test: `prototipos/coder-piezas/pruebas/arrastre.test.mjs`

**Interfaces:**
- Consumes: Tasks 1-4; `dark_python/especialistas/kit/figuras/{materiales.js,runtime.js,biblioteca/*.js}` (contrato `crearFigura({THREE, escena, renderer, camara, M}) -> {actualizar(t, dt)}`); `figuras_kit.envolver_figura(codigo, id, version)`.
- `tres.min.js` expone `window.DARK_TRES = { THREE, EffectComposer, RenderPass, UnrealBloomPass, OutputPass, crearMateriales, crearGestorFiguras }`; `ensamblar.py` lo copia solo si alguna pieza tiene `"necesita_3d": true` en su `pieza.json`. Comando: `npx esbuild@0.24.0 tres/entrada.js --bundle --minify --format=iife --legal-comments=eof --outfile=tres/tres.min.js` (con `three@0.170.0` resoluble vía `NODE_PATH`).
- `portada-objeto`: lienzo WebGL con una figura de la biblioteca (contenido `figura: "<base>"`) a un lado y el titular enorme al otro; la figura **se agarra y se gira** con el puntero (inercia que se amortigua; vuelve sola a girar despacio al soltar). La lógica de arrastre va en una función pura `crearArrastre({ amortiguacion }) -> { bajar(x, y), mover(x, y), soltar(), paso(dt) -> { rotX, rotY } }` exportada para Node. Sin WebGL (o con `?sinwebgl=1`): imagen de respaldo `arte/<base>.png` (captura de la figura generada al ensamblar con `capturar.py`; si no existe, un degradado radial de `--figura`).
- `galeria-horizontal`: sección fija (`position: sticky`) cuyo scroll vertical desplaza en horizontal 3-5 paneles a pantalla casi completa, cada uno con una figura de la biblioteca o arte procedural, número grande y texto corto; en anchos < 700 px pasa a scroll vertical normal.
- `umbral.json`: «Observatorio Umbral» (negro `#050507` y lavanda claro `#dfe0f0`, acento cian `#5ce1e6`, Anton + IBM Plex Mono, `radio` 18, `escala` amplia, juego `enfatico`): portada-objeto (estrella) → galeria-horizontal (agujero negro, planeta, nebulosa) → tarjetas-escenario (2) → cierre.

- [ ] **Step 1: Write the failing test** — `arrastre.test.mjs`: `test("arrastrar 100 px en x gira en Y")` (tras `bajar(0,0); mover(100,0); paso(0.016)`, `rotY > 0` y `rotX == 0`); `test("al soltar la inercia decae")` (tras `soltar()`, 120 pasos de 0.016 dejan la velocidad < 1 % de la inicial); `test("pointercancel suelta")` (`soltar()` dos veces seguidas no lanza y `mover` sin `bajar` no gira).
- [ ] **Step 2:** Run `node --test prototipos/coder-piezas/pruebas/arrastre.test.mjs` → FAIL.
- [ ] **Step 3:** Implementar `tres/`, las dos piezas y `umbral.json`; ensamblar.
- [ ] **Step 4:** Run el test → PASS. `python capturar.py salida/umbral`, `--extra "sinwebgl=1"` y a 390 px → errores de consola `[]`.
- [ ] **Step 5:** Revisar el mosaico con los criterios del spec (la galería se ve desplazada en horizontal en los avances intermedios; la figura no se quema con el bloom; el titular no tapa la figura) y corregir. Anotar las correcciones.

### Task 6: Entrega al usuario

- [ ] **Step 1:** Comprobar que `salida/rio/index.html` y `salida/umbral/index.html` abren con doble clic (ruta `file://` en Electron, errores `[]`).
- [ ] **Step 2:** Enviar al usuario las rutas de las dos webs para que las abra, y los dos mosaicos. Su aprobación es la puerta al paso 2 del spec; si pide cambios, se corrigen las piezas (no el enfoque).
