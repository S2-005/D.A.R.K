# Segunda tele (LG webOS) junto a la VIDAA — diseño

## Intención

El usuario quiere usar a la vez la tele actual (Caixun con VIDAA) y una LG nueva, controlando
las dos por voz con D.A.R.K.

## Objetivos

- Dos teles configuradas a la vez, cada una con un nombre propio y una marcada como principal.
- «… en la tele del cuarto» actúa sobre esa tele; sin nombre, sobre la principal.
- En la LG: encender, apagar, volumen y silencio, canales, fuente HDMI, abrir apps,
  reproducir/pausar/parar, estado y teclas sueltas. Netflix se abre y se controla con esas órdenes.
- La VIDAA sigue funcionando como hoy.
- D.A.R.K. rastrea la IP de las teles en la red: no hace falta escribirla al emparejar, y si
  cambia la vuelve a encontrar sola.

- Manejar el cursor de cualquiera de las dos teles por voz, como con el mando: órdenes sueltas,
  repetidas y en cadena.

## Fuera de esta versión

- Interfaz de D.A.R.K. en la pantalla de la LG («modo televisor»).
- En la LG: elegir perfil de Netflix, «continúa X», búsqueda y rutas grabadas por voz.
- Una abstracción general para más marcas (contrato/fábrica/fachada).
- La app `android-dark` y el control de la LG a través del Hub.

## Sería un fracaso si

- Una orden dirigida a una tele actuara sobre la otra.
- La VIDAA dejara de funcionar, o el Núcleo no arrancara porque falta la librería de la LG.
- La clave de emparejamiento de la LG acabara en git.

## Estado actual

- Todo el control está en `dark_python/modulos/tv/modulo.py` (`VidaaDriver`, `TvBridge`,
  `EmbeddedTvBridge`, `start_embedded`, CLI `pair`).
- Las compuertas por voz están en `dark_python/herramientas/internas/ejecutor.py`
  (`_manejar_config_tv`, `_manejar_destino_ui`, `_manejar_netflix_tv`, `_manejar_control_tv`)
  y usan `self._tv_bridge.driver`.
- `config/tv_bridge.json` describe una sola tele y **está versionado en git**.
- No hay contrato ni fábrica para la TV.

## Enfoques

| Enfoque | A favor | En contra |
|---|---|---|
| **A. Driver LG dentro del módulo actual (elegido)** | Toca poco lo que funciona | `modulo.py` sigue grande |
| B. Contrato/fábrica/fachada | Limpio para una tercera marca | Obliga a mover el código VIDAA |
| C. LG como módulo Hive aparte | No toca la VIDAA | El control directo por voz no pasa por el Hub |

El usuario eligió A.

## Diseño

### Driver

- Archivo nuevo `dark_python/modulos/tv/webos.py` con `WebOsDriver`: los mismos métodos públicos
  que `VidaaDriver`, con las mismas firmas y respuestas habladas en español.
- Usa `aiowebostv`, importada solo al conectar. Es asíncrona y el resto del módulo es síncrono:
  el driver lleva su propio bucle en un hilo.
- Los identificadores de apps se buscan entre las instaladas en la tele, por nombre.
- Encendido por Wake-on-LAN (reutiliza `WakeOnLan`); requiere la MAC y activar en la LG el
  encendido por red. Si no despierta, lo dice.
- Se añade `aiowebostv` a `dark_python/requirements-modulos.txt`.

### Configuración

- `config/tv_bridge.json` pasa a tener una lista de teles (nombre, driver, host, MAC) y cuál es la
  principal. El formato plano actual se sigue leyendo como una única tele VIDAA principal.
- La clave de la LG va en un archivo aparte, `config/tv_claves.json`, añadido a `.gitignore`.
- Emparejamiento: `python -m modulos.tv.modulo pair --driver webos --nombre cuarto`, y aceptar
  el aviso en la tele. `--host` es opcional.

### Conectar una tele sin comandos (sustituye al emparejamiento por terminal)

El usuario nunca ejecuta comandos. «Conecta una tele», «empareja la tele», «añade una tele»
(hablado o escrito) inicia una conversación guiada: D.A.R.K. rastrea la red, dice qué encontró
(si hay varias, pregunta cuál), guía la autorización (LG: aceptar el aviso en la tele; VIDAA:
dictar el PIN), pregunta el nombre y deja la tele lista **sin reiniciar**. «Cancela» sale en
cualquier paso. Las esperas largas no bloquean otras órdenes. Ningún mensaje al usuario menciona
comandos ni archivos. El CLI queda solo como herramienta interna.

### Rastreo de la IP

- LG: búsqueda SSDP en todas las interfaces de red del PC (servicio
  `urn:lge-com:service:webos-second-screen:1`), sin dependencias nuevas. Comprobado el
  2026-12-14: la LG del usuario respondió (webOS 4.1).
- VIDAA: se usa `discover_all` de `vidaa-control`, que ya está en el módulo.
- Cada tele guarda un identificador estable (MAC o id del equipo). Si la IP guardada no
  responde, se rastrea, se reconoce la tele por ese identificador y se guarda la IP nueva.
- Si hay varias candidatas y no puede distinguirlas, no elige: las enumera.
- También por voz: «busca las teles».

### Elegir la tele

- El puente embebido guarda un driver por tele. El registro en el Hub queda fijo en la VIDAA,
  aunque la principal sea otra (criterio del diseñador).
- Ninguna orden que nombre una tele, ni ninguna orden sin nombre cuando la principal es la LG,
  puede llegar al Hub: las resuelven las compuertas del ejecutor. Para eso la compuerta de
  control aprende a reconocer abrir apps, estado y teclas básicas (inicio, atrás, aceptar,
  flechas, salir) (criterio del diseñador).
- Una función única saca el nombre de la frase («en la tele del cuarto», «la tele LG») y entrega
  a las compuertas el driver y la frase sin el nombre.
- Sin nombre: la principal. En «modo televisor», la que está mostrando la interfaz de D.A.R.K.
- Con un nombre que no existe («la tele de la cocina»): no hace nada y dice qué teles hay.
- Se exige decir «tele» o «tv» junto al nombre; «en la del cuarto» no se reconoce.
- Por voz se puede renombrar una tele y cambiar la principal.

### Mando por voz (las dos teles)

Frases que entiende:

- Con tele nombrada, en cualquier momento: «muévete a la derecha en la tele del cuarto».
- De seguimiento, tras una orden de tele: «mueve a la derecha», «derecha», «abajo».
- Repetidas, con el número delante o detrás: «3 veces abajo», «4 veces a la derecha», «abajo tres
  veces».
- En cadena, en orden: «derecha, derecha, abajo, aceptar», «3 abajo y 2 a la derecha».
- Teclas: arriba, abajo, izquierda, derecha, aceptar/ok, atrás, inicio.

Reglas:

- Sin nombrar tele, el seguimiento solo vale si **toda la frase** es de mando y hubo una orden de
  tele hace menos de 2 minutos (cada orden renueva el plazo; despedirse lo corta). Si no, la
  frase sigue su camino normal.
- El seguimiento va a la tele de la última orden, no a la principal. Esto aplica solo al mando.
- «sube» y «baja» sueltos siguen siendo volumen; para moverse, «arriba» y «abajo».
- Máximo 15 repeticiones por tecla (límite que ya usan las rutas).
- Si sale bien, D.A.R.K. **no contesta**: hablar pausa el micrófono y estorbaría la siguiente
  orden. Solo habla si falla (criterio del diseñador).
- Mover el cursor no abre la interfaz de D.A.R.K. en la tele (la VIDAA cambiaría de pantalla).
- Se reutilizan `_KEY_MAP` y el envío con pausas de `rutas.py`; la grabación de rutas sigue igual.
- Riesgo a comprobar con el micrófono real: que se reconozcan bien órdenes de una sola palabra.

### Lo que solo tiene la VIDAA

Si se pide en la LG la interfaz de D.A.R.K., el perfil o «continúa X» de Netflix, o una ruta
grabada, D.A.R.K. responde que por ahora eso es solo de la otra tele. `ejecutar_tv_control` no
intenta mostrar la interfaz antes de actuar en la LG.

## Comprobación

- Ampliar `tests/test_compuertas_tv.py`: elección de tele por nombre, nombre desconocido, formato
  antiguo de configuración y límites de la LG, con drivers falsos.
- Pruebas del `WebOsDriver` con un cliente falso.
- Pruebas del mando por voz: repeticiones, cadenas, plazo de seguimiento y que «derecha» sin
  contexto de tele no se capture.
- Prueba manual con la LG encendida: emparejar y repasar cada orden de la lista de objetivos.

## Queda a criterio de quien lo construya

Los nombres internos, las frases exactas para renombrar y cambiar la principal, y el mapa de
teclas `KEY_*` a botones de webOS.
