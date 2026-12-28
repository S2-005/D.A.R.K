# Segunda tele LG webOS — Plan de implementación

**Objetivo:** controlar a la vez la tele VIDAA y una LG webOS por voz, con rastreo de IP y mando.

**Arquitectura:** un `WebOsDriver` con la misma interfaz que `VidaaDriver`; `EmbeddedTvBridge`
guarda un driver por tele; las compuertas del ejecutor eligen tele por nombre.

**Stack:** Python, `aiowebostv`, `vidaa-control`, SSDP con `socket`, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-14-tv-lg-webos-design.md` (leerla entera primero).

## Restricciones globales

- Todo en español y con el estilo del código vecino.
- **No hacer commit.** El árbol tiene cambios ajenos sin confirmar (`dark_nucleo.py`, entre
  otros): no revertirlos ni reformatear.
- Importar `aiowebostv` y `vidaa` solo al usarlas: sin ellas el Núcleo arranca igual.
- La clave de la LG va en `config/tv_claves.json`, nunca en `tv_bridge.json`.
- Python de `.venv` en la raíz. Ejecutar solo las pruebas que tocan el cambio.
- Antes de usar un método de `aiowebostv`, comprobarlo en el paquete instalado en `.venv`.
- La LG del usuario: webOS 4.1.0, respondió por SSDP en la red local.

## Qué vigilar

1. LG apagada o sin librería: mensaje claro, sin excepción ni bloqueo del turno (timeouts cortos).
2. Orden para la LG que acaba en la VIDAA por el Hub.
3. «derecha», «abajo», «ok», «atrás» sin contexto de tele capturados por error.
4. «3 veces abajo» y «abajo 3 veces»; número mayor de 15; cadena con una palabra que no es de mando
   (no se ejecuta nada).
5. Grabando una ruta, «abajo» sigue siendo un paso de ruta, no mando.

---

### Tarea 1: Driver LG

**Archivos:** crear `dark_python/modulos/tv/webos.py` y `tests/test_tv_lg.py`; modificar
`dark_python/modulos/tv/modulo.py` (`VidaaDriver`) y `dark_python/requirements-modulos.txt`.

**Produce:**
- `WebOsDriver(host, mac_address=None, mock=False, client_key=None, al_emparejar=None, cliente_factory=None)`;
  `al_emparejar(clave: str)` se llama cuando la tele entrega una clave.
- Mismos métodos públicos y firmas que `VidaaDriver`: `connect, connect_with_wake, disconnect,
  ensure, power, volume, open_app, source, media_control, channel, status, send_key`.
- En **los dos** drivers: atributo `tipo` (`"vidaa"` / `"webos"`) y `pulsar(tecla: str) -> bool`
  (`True` solo si la tele aceptó; acepta `KEY_UP/DOWN/LEFT/RIGHT/OK/BACK/HOME/MENU/EXIT`).
- `rastrear_lg(timeout: float = 4.0) -> list[dict]` con `{"host", "id", "nombre"}`; `id` es el uuid
  del USN de SSDP; busca en todas las interfaces no loopback el servicio
  `urn:lge-com:service:webos-second-screen:1`.

**Pasos:**
- [ ] Instalar `aiowebostv` en `.venv` y añadirla a `requirements-modulos.txt`.
- [ ] Pruebas con cliente falso: `pulsar("KEY_RIGHT")` envía el botón `RIGHT`; `KEY_OK` → `ENTER`;
  `KEY_BACK` → `BACK`; `open_app("youtube")` lanza el id cuyo título instalado es «YouTube»;
  app no instalada → mensaje «No pude abrir …»; `source("hdmi1")` elige la entrada `HDMI_1`;
  cliente que falla al conectar → `power("off")` empieza por `Error:`; sin paquete, `connect()`
  devuelve `False`; la respuesta SSDP de muestra se traduce a host e id.
- [ ] Verlas fallar, implementar, verlas pasar. El driver corre su bucle asyncio en un hilo daemon
  y cada llamada tiene timeout (≤ 8 s).

Encendido: Wake-on-LAN con `WakeOnLan` (importarlo dentro del método para no crear ciclo).

### Tarea 2: Varias teles, claves, rastreo y CLI

**Archivos:** `dark_python/modulos/tv/modulo.py`, `.gitignore`, `tests/test_tv_lg.py`.

**Formato:** las claves planas actuales de `tv_bridge.json` siguen siendo la VIDAA (nada existente
cambia); se añaden `"nombre"` (por defecto `"sala"`), `"principal"` y `"teles_extra": [{"nombre",
"driver", "host", "mac_address", "id"}]`. Claves en `config/tv_claves.json` por `id` de tele.

**Produce:**
- `listar_teles() -> list[dict]`, `nombre_principal() -> str`, `guardar_tele(nombre, **campos)`,
  `renombrar_tele(actual, nuevo) -> tuple[bool, str]`, `fijar_principal(nombre) -> tuple[bool, str]`.
- `EmbeddedTvBridge`: `teles() -> list[dict]`, `principal -> str`, `tipo_de(nombre) -> str`,
  `driver_de(nombre: str | None = None)`, `recordar_tele(nombre, ahora=None)`,
  `tele_reciente(ahora=None) -> str | None` (caduca a los 120 s), `olvidar_tele()`.
  `.driver` es el de la principal. El `TvBridge` del Hub queda atado al driver VIDAA; sin VIDAA no
  se registra en el Hub.
- `start_embedded` arranca si hay al menos una tele, sin bloquear por una apagada.
- Rastreo: si `connect` falla, se rastrea (LG: `rastrear_lg` por `id`; VIDAA: `vidaa.discover_all`
  por MAC), se guarda la IP nueva y se reintenta una vez. Con varias candidatas sin coincidencia no
  se elige.
- CLI: `pair --driver {vidaa,webos} [--host IP] [--nombre N]`; con `webos` sin `--host` rastrea; si
  halla una la usa, si varias las enumera; guarda clave, id y MAC (la MAC que dé la tele o la tabla
  ARP). `discover` lista también las LG.

**Pasos:**
- [ ] Pruebas con `TV_CONFIG_PATH` temporal: config plana → una tele `sala` principal; añadir LG no
  cambia las claves planas; la clave no aparece en `tv_bridge.json`; renombrar a un nombre ya usado
  → `(False, …)`; `tele_reciente` a los 119 s devuelve el nombre y a los 121 s `None`; IP caída +
  rastreo con el mismo `id` → host actualizado.
- [ ] Implementar y pasar. Añadir `config/tv_claves.json` a `.gitignore`.

### Tarea 3: Elegir tele en las compuertas

**Archivos:** `dark_python/modulos/tv/modulo.py`, `dark_python/herramientas/internas/ejecutor.py`,
`dark_python/nucleo/dark_nucleo.py`, `tests/test_tv_lg.py`, `tests/test_compuertas_tv.py`.

**Produce:** `separar_tele(texto: str, teles: list[dict]) -> tuple[str | None, str, str | None]`
= (nombre, texto sin el nombre pero conservando «la tele», nombre desconocido). Reconoce «(la) tele
del/de la X», «tele X», «tv X» y la marca («la tele LG»). Desconocido solo con «tele de la/del X».

**Reglas** (spec, «Elegir la tele» y «Lo que solo tiene la VIDAA»):
- Sin nombre: principal; en modo televisor, la VIDAA.
- Nombre desconocido: responde qué teles hay y no actúa.
- En la LG: Netflix solo abre la app; perfil, «continúa», búsqueda, rutas y modo televisor responden
  que eso por ahora es de la otra tele; `ejecutar_tv_control` no llama a `presentar_interfaz_tv`
  si `driver.tipo == "webos"`.
- La compuerta de control reconoce además «abre <app> en la tele» y «cómo está la tele» cuando la
  tele elegida es la LG.
- Si la tele elegida es la LG y ninguna compuerta resolvió una frase que menciona la tele, se
  responde que no se puede y no sigue al Gestor/Hub. Las órdenes a la VIDAA van como hoy.
- Config por voz: «la tele del X ahora se llama Y», «la tele del X es la principal», «busca las teles».
- Toda orden de tele atendida llama a `recordar_tele(nombre)`.
- Con un puente falso sin `teles()` (las pruebas actuales) el comportamiento es el de hoy.

**Pasos:**
- [ ] Pruebas con dos drivers falsos: «sube el volumen de la tele del cuarto» actúa solo en la LG;
  sin nombre, solo en la principal; «apaga la tele de la cocina» no toca ninguno y la respuesta
  contiene «sala» y «cuarto»; «abre youtube en la tele del cuarto» → `open_app("youtube")` en la LG;
  «continúa la serie en la tele del cuarto» no envía teclas.
- [ ] Implementar y pasar junto con `tests.test_compuertas_tv`.

### Tarea 4: Mando por voz

**Archivos:** `dark_python/modulos/tv/rutas.py`, `ejecutor.py`, `dark_nucleo.py`, pruebas.

**Produce:**
- `rutas.parse_mando(texto: str) -> list[tuple[str, int]] | None` (tecla, veces ≤ 15). `None` si
  **algo** de la frase no es de mando. Ignora «Dark», «muévete/mueve/muevete», «a la», «hacia»,
  «en la tele». `sube`/`baja` solo valen precedidos de «mueve/muévete».
- `EjecutorHerramientas._manejar_mando_tv(texto) -> str | None`: `None` no es suya, `""` hecho
  (silencio), otro texto = fallo.

**Reglas:** spec, «Mando por voz». Va después de config/destino y antes de Netflix; cede si
`rutas.sesion_activa()`. Teclas con las pausas de `_enviar_tecla`, usando `driver.pulsar`. No
presenta la interfaz. El Núcleo no llama a `speak` si la respuesta es `""`. La despedida llama a
`olvidar_tele()`.

**Pasos:**
- [ ] Pruebas:
  `parse_mando("derecha") == [("KEY_RIGHT", 1)]`;
  `parse_mando("3 veces abajo") == [("KEY_DOWN", 3)]`;
  `parse_mando("4 veces a la derecha") == [("KEY_RIGHT", 4)]`;
  `parse_mando("derecha, derecha, abajo, aceptar")` da las cuatro en orden;
  `parse_mando("3 abajo y 2 a la derecha") == [("KEY_DOWN", 3), ("KEY_RIGHT", 2)]`;
  `parse_mando("40 veces abajo") == [("KEY_DOWN", 15)]`;
  `parse_mando("baja")`, `parse_mando("derecha de la foto")` → `None`;
  compuerta: «derecha» sin tele reciente → `None`; tras una orden a la LG → `""` y va a la LG;
  «muévete a la derecha en la tele del cuarto» funciona sin contexto.
- [ ] Implementar, ajustar el orden de compuertas en `test_compuertas_tv` y pasar ambos ficheros:
  `.venv/Scripts/python.exe -m unittest tests.test_tv_lg tests.test_compuertas_tv`
