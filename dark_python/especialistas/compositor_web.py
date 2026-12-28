"""Compositor de webs con piezas: un modelo elige la dirección de arte y las piezas, las edita de verdad con
parches BUSCAR/REEMPLAZAR y escribe la lógica propia de la página; un evaluador juzga el resultado.

Viene del banco `prototipos/coder-piezas/componer.py` (29 ejecuciones medidas; la última, aprobada con 8,11 de
media). Tres fases por ronda: componer (el JSON de la web, una vez) -> editar (parches sobre copias de las piezas
y `propio.js`) -> ensamblar, verificar en modo normal y evaluar. Las reparaciones técnicas (errores de consola,
elementos que no se revelan) no cuentan para el tope de peticiones. Si ninguna ronda pasa verificación técnica y
visual, se entrega la mejor que funcionaba; nunca se entrega una web rota.

El modelo entra como función `llm(system, user, json_=False, max_tokens=None) -> (ok, texto)`; el especialista la
construye sobre `_llamar_online` (modo paciente, cuota diaria, respaldo local). La visión, igual: `vision(pregunta,
ruta_png) -> (ok, texto)`.
"""
import difflib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

from especialistas import evaluador_web, figuras_kit, piezas_kit
from especialistas.piezas_kit import (ARCHIVOS_PIEZA, PIEZAS, copiar_piezas, ensamblar_web, fuentes_disponibles,
                                      piezas_de, repite_variantes, texto_catalogo, validar_web, variantes_de)

ARCHIVOS_EDITABLES = ("pieza.js", "pieza.html", "pieza.css")   # por orden de interés para quien edita
MAX_REPARACIONES = 3        # reparaciones técnicas por ronda (exentas del tope de peticiones)
MAX_REINTENTOS_WEB = 2      # reintentos de la fase componer
RONDAS = 3
MAX_PETICIONES = 12         # del escritor, sin contar las reparaciones técnicas
PRESUPUESTO_CODIGO = 24000  # tokens aproximados de código de piezas que se enseñan al editar
SALIDA_JSON = 2600
SALIDA_PARCHE = 5000
PAUSA_REINTENTO = 20        # segundos antes de repetir una petición que llegó vacía o cortada


class LimitePeticiones(Exception):
    pass


class ErrorModelo(Exception):
    """El modelo no respondió (cuota, clave, red) también tras el reintento."""


def _tok(texto):
    return len(texto) // 3 + 1


def _numerar(codigo):
    return "\n".join(f"{i + 1:4d}| {l}" for i, l in enumerate(codigo.rstrip("\n").split("\n"))) + "\n"


def _leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


def _escribir(ruta, texto):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)


def quitar_enlaces_inventados(web, plan):
    """Vacía el «enlace» de un botón si su destino (teléfono, WhatsApp, correo, dirección web) no consta en el plan:
    un número inventado en un botón es peor que un botón sin destino. Devuelve los destinos quitados."""
    quitados = []
    plan_texto = plan or ""
    solo_digitos = re.sub(r"\D", "", plan_texto)
    for bloque in (web.get("bloques") if isinstance(web, dict) else None) or []:
        contenido = bloque.get("contenido") if isinstance(bloque, dict) else None
        enlace = str((contenido or {}).get("enlace") or "").strip()
        if not enlace or enlace.startswith("#"):
            continue
        digitos = re.sub(r"\D", "", enlace)
        if enlace.startswith(("tel:", "https://wa.me/", "http://wa.me/")):
            consta = bool(digitos) and digitos in solo_digitos
        else:
            consta = enlace.replace("mailto:", "") in plan_texto
        if not consta:
            quitados.append(enlace)
            contenido["enlace"] = ""
    return quitados


def _extraer_json(texto):
    m = re.search(r"\{.*\}", texto or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Parches BUSCAR/REEMPLAZAR
# --------------------------------------------------------------------------
PATRON_PARCHE = re.compile(r"<<<BUSCAR\n(.*?)\n===\n?(.*?)\n?>>>REEMPLAZAR", re.S)


def aplicar_parches(codigo, texto):
    """(codigo_nuevo|None, fallos). Todo o nada: cada BUSCAR debe casar exactamente una vez."""
    bloques = PATRON_PARCHE.findall(texto)
    if not bloques:
        return None, ["no hay ningún bloque BUSCAR/REEMPLAZAR válido en la respuesta"]
    nuevo, fallos = codigo, []
    for buscar, reemplazo in bloques:
        n = nuevo.count(buscar)
        if n != 1:
            fallos.append(f"BUSCAR casó {n} veces: «{buscar[:70].strip()}»")
        else:
            nuevo = nuevo.replace(buscar, reemplazo, 1)
    return (None if fallos else nuevo), fallos


def parsear_edicion(texto):
    """(plan, {ruta: cuerpo}) de una respuesta con grupos `ARCHIVO: <ruta>`."""
    # Admite la cabecera como título o en negrita («### ARCHIVO: x», «**ARCHIVO:** `x`»).
    partes = re.split(r"(?m)^[ \t#>*_-]*ARCHIVO\**:\**[ \t]*`?([^\s`*]+)`?[ \t*]*$", texto or "")
    plan = partes[0].strip()
    grupos = {}
    for i in range(1, len(partes) - 1, 2):
        grupos[partes[i].strip().strip("`")] = grupos.get(partes[i].strip().strip("`"), "") + "\n" + partes[i + 1]
    return plan, grupos


_RE_MARCA_BUSCAR = re.compile(r"^[ \t`]*<<<BUSCAR[ \t`]*$")
_RE_MARCA_REEMPLAZAR = re.compile(r"^[ \t`]*>>>?(?:REEMPLAZAR)?[ \t`]*$")   # algunos modelos: «>>>», «>>REEMPLAZAR»
_RE_NUMERO_LINEA = re.compile(r"^[ \t]*\d+\|[ ]?")
_RE_SEPARADOR = re.compile(r"^[ \t]*={3,}[ \t]*$")
_RE_VALLA = re.compile(r"^[ \t]*```[\w+-]*[ \t]*$")


def _quitar_numeros_de_linea(texto):
    """Algunos modelos copian el código con el «N| » con que se les muestra. Solo se quita si TODAS las líneas con
    texto lo llevan (un código real no empieza así en cada línea)."""
    lineas = texto.split("\n")
    con_texto = [l for l in lineas if l.strip()]
    if con_texto and all(_RE_NUMERO_LINEA.match(l) for l in con_texto):
        return "\n".join(_RE_NUMERO_LINEA.sub("", l, count=1) for l in lineas)
    return texto


def normalizar_parches(cuerpo, cerrar_al_final=False):
    """Lleva a la forma canónica lo que los modelos escriben casi bien: CRLF, separadores de 3 o más `=`, marcas con
    espacios o envueltas en vallas ``` y vallas que rodean el grupo. Solo toca las líneas de marca. Un >>>REEMPLAZAR
    que falta solo se repone cuando la respuesta demuestra que siguió (antes del siguiente <<<BUSCAR y, con
    `cerrar_al_final`, al final del grupo). Al final del último grupo sigue sin inventarse."""
    def cerrar():
        while salida and (not salida[-1].strip() or _RE_VALLA.match(salida[-1]) or salida[-1].strip() == "---"):
            salida.pop()
        salida.append(">>>REEMPLAZAR")

    salida, estado, visto_sep = [], "fuera", False
    for linea in cuerpo.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if estado == "reemplazo" and _RE_MARCA_BUSCAR.match(linea):
            cerrar()
            estado = "fuera"
        if estado == "fuera":
            if _RE_MARCA_BUSCAR.match(linea):
                salida.append("<<<BUSCAR")
                estado, visto_sep = "buscar", False
            elif not _RE_VALLA.match(linea):
                salida.append(linea)
        elif estado == "buscar":
            if not visto_sep and _RE_SEPARADOR.match(linea):
                salida.append("===")
                visto_sep, estado = True, "reemplazo"
            else:
                salida.append(linea)
        else:
            if _RE_MARCA_REEMPLAZAR.match(linea):
                salida.append(">>>REEMPLAZAR")
                estado = "fuera"
            else:
                salida.append(linea)
    if estado == "reemplazo" and cerrar_al_final:
        cerrar()
    return re.sub(r"(<<<BUSCAR\n)(.*?)(\n===\n)(.*?)(\n>>>REEMPLAZAR)",
                  lambda m: m.group(1) + _quitar_numeros_de_linea(m.group(2)) + m.group(3)
                  + _quitar_numeros_de_linea(m.group(4)) + m.group(5), "\n".join(salida), flags=re.S)


def lineas_parecidas(actual, buscar, n=3):
    """Hasta `n` líneas del archivo actual parecidas a la primera línea de un BUSCAR que no casó, con su número."""
    primera = next((l.strip() for l in buscar.split("\n") if l.strip()), "")
    if not primera:
        return []
    lineas = actual.split("\n")
    por_texto = {}
    for i, l in enumerate(lineas, 1):
        if l.strip():
            por_texto.setdefault(l.strip(), i)
    return [(por_texto[t], lineas[por_texto[t] - 1]) for t in difflib.get_close_matches(primera, list(por_texto), n=n, cutoff=.5)]


def pistas_de_parches(actual, cuerpo):
    """Texto con las líneas actuales parecidas a cada BUSCAR que no casó ('' si no hay)."""
    pistas = []
    for buscar, _ in PATRON_PARCHE.findall(cuerpo):
        if actual.count(buscar) == 0:
            parecidas = lineas_parecidas(actual, buscar)
            if parecidas:
                pistas.append(f"para «{buscar.strip().split(chr(10))[0][:50]}» lo más parecido que hay ahora: "
                              + " | ".join(f"línea {i}: `{l.strip()[:90]}`" for i, l in parecidas))
    return pistas


def comprobar_sintaxis(codigo):
    """Error de sintaxis de un trozo de JS (con su línea) o None. Usa `node --check`."""
    with tempfile.TemporaryDirectory() as tmp:
        ruta = os.path.join(tmp, "trozo.js")
        _escribir(ruta, codigo)
        try:
            r = subprocess.run(["node", "--check", ruta], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            return None   # sin node no se puede comprobar: ya lo dirá la verificación en el navegador
    if r.returncode == 0:
        return None
    m = re.search(r"trozo\.js:(\d+)", r.stderr)
    detalle = [l for l in r.stderr.splitlines() if "Error" in l]
    return f"error de sintaxis{' en la línea ' + m.group(1) if m else ''}: {detalle[0] if detalle else r.stderr.strip()[-200:]}"


def _destino(editadas, ruta):
    return os.path.join(editadas, "propio.js") if ruta == "propio.js" else os.path.join(editadas, *ruta.split("/")[1:])


def aplicar_edicion(texto, editadas, web, solo=None):
    """Aplica una respuesta de edición sobre las copias. Todo o nada POR ARCHIVO: un archivo cuyos parches no casan
    (BUSCAR inexistente o repetido), con bloque sin cerrar o que deja el JS con error de sintaxis no se toca.
    `solo`: en un reintento, las rutas que fallaron; los demás grupos se ignoran. Devuelve (aplicados, fallos)."""
    permitidas = {f"piezas/{p}/{a}" for p in piezas_de(web) for a in ARCHIVOS_EDITABLES}
    _, grupos = parsear_edicion(texto)
    aplicados, fallos = [], {}
    ultima = list(grupos)[-1] if grupos else None
    for ruta, cuerpo in grupos.items():
        if solo is not None and ruta not in solo:
            continue
        if ruta != "propio.js" and ruta not in permitidas:
            fallos[ruta] = ("archivo no editable: solo se pueden editar piezas/<pieza>/pieza.js|html|css de las "
                            "piezas elegidas y propio.js")
            continue
        destino = _destino(editadas, ruta)
        actual = _leer(destino) if os.path.isfile(destino) else ""
        if "<<<BUSCAR" in cuerpo:
            cuerpo = normalizar_parches(cuerpo, cerrar_al_final=ruta != ultima)
            bloques = re.findall(r"<<<BUSCAR\n(.*?)>>>REEMPLAZAR", cuerpo, re.S)
            if any(len(re.findall(r"(?m)^===$", b)) > 1 for b in bloques):
                fallos[ruta] = ("un bloque tiene más de un separador «===»: cada bloque es <<<BUSCAR / texto actual / "
                                "=== / texto nuevo / >>>REEMPLAZAR; para varios cambios usa varios bloques")
                continue
            if len(PATRON_PARCHE.findall(cuerpo)) != cuerpo.count("<<<BUSCAR"):
                fallos[ruta] = "hay un bloque BUSCAR sin cerrar (¿respuesta cortada?)"
                continue
            nuevo, motivos = aplicar_parches(actual, cuerpo)
            if nuevo is None:
                fallos[ruta] = "; ".join(motivos + pistas_de_parches(actual, cuerpo))
                continue
        else:
            m = re.search(r"```(?:js|javascript)?\s*\n(.*?)```", cuerpo, re.S)
            if ruta != "propio.js" or not m:
                fallos[ruta] = "usa bloques BUSCAR/REEMPLAZAR (o, solo para propio.js, un bloque ```js completo)"
                continue
            nuevo = m.group(1).strip() + "\n"
        if ruta.endswith(".js"):
            error = comprobar_sintaxis(nuevo)
            if error:
                fallos[ruta] = error
                continue
        _escribir(destino, nuevo)
        aplicados.append(ruta)
    return aplicados, fallos


def metricas_edicion(web, editadas):
    """% de líneas tocadas de las piezas elegidas y tamaño de propio.js."""
    originales = tocadas = 0
    for nombre in piezas_de(web):
        for archivo in ARCHIVOS_PIEZA:
            base, copia = os.path.join(PIEZAS, nombre, archivo), os.path.join(editadas, nombre, archivo)
            if not (os.path.isfile(base) and os.path.isfile(copia)):
                continue
            a, b = _leer(base).splitlines(), _leer(copia).splitlines()
            originales += len(a)
            for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
                if op != "equal":
                    tocadas += max(i2 - i1, j2 - j1)
    propio = os.path.join(editadas, "propio.js")
    texto = _leer(propio) if os.path.isfile(propio) else ""
    return {"lineas_originales": originales, "lineas_tocadas": tocadas,
            "pct_tocado": round(100 * tocadas / originales, 1) if originales else 0.0,
            "propio_lineas": len(texto.splitlines()), "propio_bytes": len(texto.encode("utf-8"))}


def localizar_culpable(errores, mapa):
    """(ruta, línea_local) del primer error con `pagina.js:N` que cae dentro de una pieza o de propio.js; si no,
    (ruta|None, None) por el nombre de la pieza en un elemento oculto («[pieza#bloque] …»)."""
    for e in errores:
        m = re.search(r"pagina\.js:(\d+)", e)
        if not m:
            continue
        linea = int(m.group(1))
        for tramo in mapa:
            if tramo["desde"] <= linea <= tramo["hasta"]:
                return tramo["archivo"], linea - tramo["desde"] + 1
    for e in errores:
        m = re.search(r"\[([\w-]+)#\d+\]", e)
        if m:
            return f"piezas/{m.group(1)}/pieza.js", None
    return None, None


def contexto_archivo(ruta, linea, editadas, margen=15):
    """~30 líneas numeradas alrededor de `linea` (o el principio si no hay línea) del archivo `ruta`."""
    destino = _destino(editadas, ruta)
    if not os.path.isfile(destino):
        return ""
    lineas = _leer(destino).rstrip("\n").split("\n")
    centro = (linea - 1) if linea else min(len(lineas) // 2, margen)
    a, b = max(0, centro - margen), min(len(lineas), centro + margen)
    cuerpo = "\n".join(f"{i + 1:4d}| {lineas[i]}" for i in range(a, b))
    return f"(líneas {a + 1}-{b} de {len(lineas)}; el número y «|» NO son parte del código)\n{cuerpo}"


def restaurar(snapshot, destino):
    """Deja `destino` igual que `snapshot` (la última versión que funcionaba)."""
    shutil.rmtree(destino, ignore_errors=True)
    shutil.copytree(snapshot, destino)


def texto_piezas(web, editadas, presupuesto):
    """Código numerado de las piezas elegidas (en su estado actual) bajo un presupuesto de tokens; lo que no cabe
    se nombra pero no se enseña."""
    trozos, gastado = [], 0
    for nombre in piezas_de(web):
        for archivo in ARCHIVOS_EDITABLES:
            ruta = os.path.join(editadas, nombre, archivo)
            if not os.path.isfile(ruta):
                continue
            codigo = _leer(ruta)
            cabecera = f"ARCHIVO: piezas/{nombre}/{archivo}"
            texto = _numerar(codigo)
            if gastado + _tok(texto) > presupuesto:
                trozos.append(f"{cabecera}\n(no incluido por tamaño: {len(codigo.splitlines())} líneas; "
                              "no se puede editar en esta ronda)")
                continue
            gastado += _tok(texto)
            trozos.append(f"{cabecera}\n```\n{texto}```")
    propio = os.path.join(editadas, "propio.js")
    if os.path.isfile(propio):
        trozos.append(f"ARCHIVO: propio.js\n```\n{_numerar(_leer(propio))}```")
    return "\n\n".join(trozos)


def firma_error(errores):
    """Identidad de un fallo para saber si se repite: primera línea de cada error sin números."""
    return " | ".join(re.sub(r"\d+", "N", e.strip().split("\n")[0])[:160] for e in errores)[:400]


# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------
SYS_COMPONER = (
    "Eres director de arte y programador web. A partir del PLAN de una web eliges su dirección de arte y las piezas "
    "de un catálogo que la componen, y escribes el contenido real (textos en español, concretos, sin relleno: nada "
    "de «Bienvenido a…»). Respondes SOLO con un JSON válido:\n"
    '{"titulo": "...", "direccion": {"fondo": "#rrggbb", "figura": "#rrggbb", "acento": "#rrggbb", '
    '"letras": {"titular": "<fuente>", "texto": "<fuente>"}, "radio": <px>, "escala": "contenida"|"amplia", '
    '"juego": "sereno"|"enfatico"}, "bloques": [{"pieza": "<nombre del catálogo>", "contenido": {...}}]}\n'
    "Reglas de la dirección de arte: DOS colores base enfrentados (fondo y figura) con contraste de texto mínimo "
    "4,5:1; los matices del texto y las superficies salen SOLO de su opacidad, nunca de un tercer tono. Además, un "
    "ACENTO obligatorio, vivo de verdad (no un pastel ni un gris con tinte): más de 25° de matiz respecto a fondo y "
    "figura, contraste 3:1 con el fondo, saturación mínima 55 % y luminosidad entre 35 % y 70 %. El acento es para "
    "lo interactivo y lo que debe llamar la atención (el botón principal, un brillo de foco), nunca para texto "
    "largo ni para teñir toda la página: una web con fondo casi negro, figura casi blanca y un acento que de "
    "verdad brille (como el morado sobre blanco y negro de zentry.com) se nota; una con dos tonos apagados y nada "
    "más, no. Una sola esquina (radio) para todo; fuentes solo de la lista. No uses el mismo estilo de siempre: "
    "cada web debe tener identidad propia.\n"
    "Reglas de composición: pocas piezas (3-6), con aire; las tarjetas, pocas, grandes y con arte propio; cada pieza "
    "con TODAS las claves de contenido que pide (las listas son listas de objetos con los campos indicados). Una "
    "figura 3D solo si el tema lo pide de verdad (cuerpos celestes, objetos que merecen verse de cerca); si no, "
    "dejar «figura» vacío donde sea opcional o usar piezas sin 3D.\n"
    "En «tarjetas-escenario»: elige el «arte» de cada tarjeta según el tema (solido por defecto, franjas; arcos, eclipse y "
    "paisaje son escenas de aire espacial: SOLO para cosmos o tecnología, nunca para comida, oficios o comercio). "
    "«boton» y «detalle» van SOLO si el plan da información extra real para mostrar al abrir; si no, no los pongas "
    "(un botón que abre un texto de relleno es peor que ninguno).\n"
    "El botón de «cierre» lleva «enlace» (opcional): https://wa.me/<número>, tel:+<número>, mailto:<correo> o #<id>, "
    "SOLO si el plan da ese número o correo; si no, déjalo vacío.\n"
    "No inventes piezas: solo las del catálogo. Usa el nombre del proyecto del plan como marca y título. NO inventes "
    "datos que el plan no da (direcciones, teléfonos, horarios, precios, cifras, nombres de personas): si el plan "
    "los trae, úsalos exactos; si no, escribe un texto que no los necesite.")

# Lo que el modelo debe saber de las plantillas HTML de las piezas, para no inventar una sintaxis (pasó: {{^boton}}).
NOTA_PLANTILLAS = ("Las plantillas pieza.html solo admiten {{clave}}, {{#lista}}…{{/lista}} (con {{@i}} y {{.}}) y "
                   "{{?clave}}…{{/?clave}} (solo sale si la clave trae texto). Ninguna otra sintaxis: lo demás sale escrito "
                   "tal cual en la página. Un texto fijo (p. ej. el de un botón) se escribe directamente, sin llaves.")


SYS_EDITAR_WEB = (
    "Eres un programador web experto. Tienes una web ya compuesta con piezas (HTML, CSS y JS por pieza, con números "
    "de línea que NO son parte del código) y un PLAN. Edita las piezas DE VERDAD para que esta web no parezca una "
    "plantilla: cambia lo que haga falta de su estructura, su movimiento y su lógica, conservando lo que ya "
    "funciona (las piezas son de calidad; no las sustituyas por algo más simple). Si la web lo pide, añade lógica "
    "propia de la página en `propio.js`.\n"
    "Respuesta: primero «PLAN:» breve (máx. 6 líneas). Después grupos, uno por archivo a cambiar:\n"
    "ARCHIVO: piezas/<pieza>/<archivo>\n<<<BUSCAR\ntexto literal del código actual, SIN números de línea, que "
    "aparezca UNA sola vez\n===\ntexto nuevo\n>>>REEMPLAZAR\n"
    "(varios bloques por archivo si hace falta; todo o nada por archivo: si un BUSCAR no casa, ese archivo no se "
    "toca). Archivos editables: pieza.js, pieza.html y pieza.css de las piezas elegidas. Opcionalmente:\n"
    "ARCHIVO: propio.js\n```js\n// lógica propia de la página\n```\n"
    "(se carga al final de pagina.js, tras iniciar las piezas; puede usar DARK.vida y DARK.piezas). Si no quieres "
    "cambiar nada responde solo «SIN CAMBIOS».\n"
    "Reglas: scripts clásicos (sin imports, sin módulos, sin red, sin fetch); el movimiento va SOLO por DARK.vida "
    "(vivo, bucle, barridoLuz, respirar, contar, aparecer, revelar, abrirPanel): nada de setInterval, "
    "requestAnimationFrame ni transiciones propias; el CSS usa solo las variables de la dirección de arte "
    "(--fondo, --figura, --acento, --radio, --letra-titular, --letra-texto, --t-0..--t-5), sin colores sueltos; "
    "dos colores, una esquina; la vida sutil es obligatoria: si el plan pide algo sobrio, silencioso o «sin "
    "efectos», el arte y el movimiento se vuelven más lentos, tenues y escasos, pero NUNCA se quitan (una página "
    "estática suspende); las tarjetas van siempre en vertical y el detalle se abre con DARK.vida.abrirPanel; "
    "la página debe abrir con doble clic (file://) y degradar bien sin WebGL.")

SYS_REPARAR_WEB = (
    "Eres un programador web experto. Una web hecha con piezas falla al verificarla. Corrige SOLO lo necesario con "
    "bloques en este formato (el texto de BUSCAR, literal y sin los números de línea, debe aparecer UNA sola vez):\n"
    "ARCHIVO: <ruta del archivo>\n<<<BUSCAR\n...\n===\n...\n>>>REEMPLAZAR\n"
    "Sin explicaciones. Scripts clásicos, el movimiento solo por DARK.vida.")


def historial_texto(historial, n=5):
    if not historial:
        return "(ninguno todavía)"
    filas = []
    for h in historial[-n:]:
        d = h.get("direccion", {})
        filas.append(f"- fondo {d.get('fondo')}, figura {d.get('figura')}, acento {d.get('acento')}, letras "
                     f"{(d.get('letras') or {}).get('titular')}/{(d.get('letras') or {}).get('texto')}, "
                     f"radio {d.get('radio')}, juego {d.get('juego')}; piezas: {', '.join(h.get('piezas', []))}"
                     + "".join(f"; {p}: {c}" for p, c in (h.get("variantes") or {}).items()))
    return "\n".join(filas)


def prompt_componer(plan, historial, errores=None):
    figuras = "; ".join(f"{f['nombre']}: {f['descripcion']}" for f in figuras_kit.catalogo())
    user = (f"PLAN de la web:\n{plan.strip()}\n\n"
            f"CATÁLOGO de piezas:\n{texto_catalogo()}\n\n"
            f"Bases de figura 3D (campo «figura» de las piezas que lo admiten, nombre exacto): {figuras}\n\n"
            f"Fuentes disponibles: {', '.join(fuentes_disponibles())}\n\n"
            "Criterios con los que se juzgará la web:\n"
            + "\n".join(f"- {v}" for v in evaluador_web.CRITERIOS.values()) + "\n\n"
            f"Direcciones de arte ya usadas en otros proyectos (NO te repitas):\n{historial_texto(historial)}")
    if errores:
        user += ("\n\nTu respuesta anterior no es válida:\n" + "\n".join(f"- {e}" for e in errores)
                 + "\nCorrígelo y devuelve el JSON completo.")
    return user


def _arreglar_formato(texto, web, aviso):
    """Los modelos cierran «bloques» antes de tiempo (mandan [ {titulo, direccion, bloques}, {pieza, contenido}, … ])
    o meten un bloque como texto JSON entrecomillado. Se recoloca y consta como aviso. Devuelve la web."""
    if texto and web is None:
        try:
            lista = json.loads(texto[texto.index("["):texto.rindex("]") + 1])
        except ValueError:
            lista = None
        if (isinstance(lista, list) and lista and isinstance(lista[0], dict) and "bloques" in lista[0]
                and all(isinstance(x, dict) and "pieza" in x for x in lista[1:])):
            web = lista[0]
            if lista[1:]:
                web["bloques"] = list(web.get("bloques") or []) + lista[1:]
                aviso(f"{len(lista) - 1} bloque(s) fuera de «bloques»; se reubicaron")
    if isinstance(web, dict) and isinstance(web.get("bloques"), list):
        n_texto = 0
        for i, b in enumerate(web["bloques"]):
            if isinstance(b, str):
                try:
                    dentro = json.loads(b)
                except ValueError:
                    continue
                if isinstance(dentro, dict):
                    web["bloques"][i], n_texto = dentro, n_texto + 1
        if n_texto:
            aviso(f"{n_texto} bloque(s) venían como texto JSON; se desempaquetaron")
    # Un acento null o "" quiere decir «sin acento»: es lo mismo que omitirlo.
    if isinstance(web, dict) and isinstance(web.get("direccion"), dict) and not web["direccion"].get("acento"):
        web["direccion"].pop("acento", None)
    return web


# --------------------------------------------------------------------------
# El compositor
# --------------------------------------------------------------------------
class CompositorWeb:
    """`llm(system, user, json_=False, max_tokens=None) -> (ok, texto)`, `vision(pregunta, ruta_png) -> (ok, texto)`
    (opcional: sin ella se usa el rol «vision» de online_coder.json) y `historial_ruta` (JSON con las direcciones de
    arte de las webs anteriores, para no repetirse)."""

    def __init__(self, llm, vision=None, historial_ruta=None, rondas=RONDAS, max_peticiones=MAX_PETICIONES,
                 log=print, esperar=time.sleep):
        self.llm, self.vision, self.historial_ruta = llm, vision, historial_ruta
        self.rondas, self.max_peticiones, self.log, self.esperar = rondas, max_peticiones, log, esperar
        self.peticiones = self.reparaciones = 0
        self.firmas = {}
        self.avisos = []
        self.carpeta = self.editadas = None
        self.informe = {"fase_componer": {"llamadas": []}}

    # --- peticiones
    def _pedir(self, ronda, tipo, system, user, exenta=False, json_=False):
        if not exenta and self.peticiones >= self.max_peticiones:
            raise LimitePeticiones(f"tope de {self.max_peticiones} peticiones del escritor alcanzado")
        for intento in range(2):   # una repetición tras una pausa si la respuesta llegó vacía o cortada
            ok, texto = self.llm(system, user, json_=json_, max_tokens=SALIDA_JSON if json_ else SALIDA_PARCHE)
            if ok and (texto or "").strip():
                break
            if intento == 0:
                self.log(f"   [reintento] {tipo}: {str(texto)[:100]}; nuevo intento en {PAUSA_REINTENTO} s")
                self.esperar(PAUSA_REINTENTO)
        else:
            raise ErrorModelo(str(texto)[:300])
        if exenta:
            self.reparaciones += 1
        else:
            self.peticiones += 1
        ronda.setdefault("llamadas", []).append(tipo)
        self._guardar_respuesta(ronda, tipo, texto)
        return texto

    def _guardar_respuesta(self, ronda, tipo, texto):
        if not self.carpeta:
            return
        destino = os.path.join(self.carpeta, f"ronda_{ronda['n']}" if "n" in ronda else "fase_componer", "respuestas")
        nombre, k = tipo, 1
        while os.path.exists(os.path.join(destino, f"{nombre}.txt")):
            k += 1
            nombre = f"{tipo}-{k}"
        _escribir(os.path.join(destino, f"{nombre}.txt"), texto or "")

    # --- fases
    def fase_componer(self, plan, historial):
        """(web|None, errores). Hasta 1 + MAX_REINTENTOS_WEB peticiones: la respuesta inválida vuelve con sus errores."""
        ronda, errores = self.informe["fase_componer"], None
        for intento in range(1 + MAX_REINTENTOS_WEB):
            texto = self._pedir(ronda, f"componer#{intento + 1}", SYS_COMPONER,
                                prompt_componer(plan, historial, errores), json_=True)
            web = _arreglar_formato(texto, _extraer_json(texto),
                                    lambda m, i=intento: self.avisos.append(f"componer#{i + 1}: {m}"))
            for quitado in quitar_enlaces_inventados(web, plan):
                self.avisos.append(f"componer#{intento + 1}: enlace que el plan no da, quitado ({quitado[:40]})")
            errores = validar_web(web) or repite_variantes(web, historial)
            if not errores:
                return web, []
            self.log(f"   composición inválida (componer#{intento + 1}): {errores}")
        return None, errores

    def fase_editar(self, ronda, web, plan, defectos=None):
        """Una edición con un reintento sobre los archivos que no se pudieron aplicar. Devuelve un resumen."""
        editadas = self.editadas

        def armar_user():
            """Se rearma en cada intento: el código numerado debe ser el de ahora, con los parches ya aplicados."""
            user = (f"PLAN de la web:\n{plan.strip()}\n\nWeb compuesta (JSON):\n```json\n"
                    f"{json.dumps(web, ensure_ascii=False, indent=1)}\n```\n\n"
                    f"Código actual de las piezas elegidas:\n\n{texto_piezas(web, editadas, PRESUPUESTO_CODIGO)}")
            if defectos:
                user += ("\n\nEl evaluador visual encontró estos defectos en la ronda anterior; corrígelos con tus "
                         "ediciones:\n" + "\n".join(f"- {d}" for d in defectos))
            return user

        resumen = {"aplicados": [], "fallos": {}, "sin_cambios": False}
        ultimo, pendientes = armar_user(), None   # en el reintento, solo los archivos que fallaron
        for intento in range(2):
            texto = self._pedir(ronda, f"editar#{intento + 1}", SYS_EDITAR_WEB + "\n" + NOTA_PLANTILLAS, ultimo)
            plan_modelo, grupos = parsear_edicion(texto)
            if plan_modelo:
                ronda.setdefault("planes", []).append(plan_modelo[:600])
            if not grupos:
                if "SIN CAMBIOS" in (texto or "").upper():
                    resumen["sin_cambios"] = True
                    return resumen
                ultimo = (armar_user() + "\n\nTu respuesta anterior no tenía ningún «ARCHIVO: <ruta>». Usa ese "
                          "formato, o responde «SIN CAMBIOS».")
                continue
            aplicados, fallos = aplicar_edicion(texto, editadas, web, solo=pendientes)
            resumen["aplicados"] += aplicados
            resumen["fallos"] = fallos
            if not fallos:
                return resumen
            ronda["parches_no_casaron"] = ronda.get("parches_no_casaron", 0) + len(fallos)
            self.log(f"   edición con fallos ({intento + 1}): {fallos}")
            pendientes = set(fallos)
            ultimo = (armar_user() + "\n\nEstos archivos NO se tocaron (todo o nada por archivo):\n"
                      + "\n".join(f"- {r}: {m}" for r, m in fallos.items())
                      + "\nVuelve a enviar SOLO esos archivos, con el texto de BUSCAR copiado literal del código "
                      "actual (sin los números de línea), y con el MISMO plan de antes. Cualquier otro archivo se "
                      "ignorará.")
        return resumen

    def reparar(self, ronda, web, errores, mapa):
        """Reparación técnica: el error y las líneas numeradas del archivo culpable; solo parches. Exenta del tope."""
        ruta, linea = localizar_culpable(errores, mapa)
        detalle = "\n".join("- " + e.replace("\n", "\n  ") for e in errores[:6])
        if ruta:
            donde = f"Error en {ruta}" + (f", línea {linea}" if linea else "")
            codigo = contexto_archivo(ruta, linea, self.editadas)
            user = (f"{donde}.\nFallos de la verificación:\n{detalle}\n\nCódigo alrededor del fallo de {ruta} {codigo}\n\n"
                    f"Corrige solo lo necesario con ARCHIVO: {ruta} y bloques BUSCAR/REEMPLAZAR.")
        else:
            user = (f"Fallos de la verificación (no pude localizar el archivo):\n{detalle}\n\nCódigo de las piezas:\n\n"
                    f"{texto_piezas(web, self.editadas, PRESUPUESTO_CODIGO)}\n\n"
                    "Corrige solo lo necesario con ARCHIVO: <ruta> y bloques BUSCAR/REEMPLAZAR.")
        firma = firma_error(errores)
        self.firmas[firma] = self.firmas.get(firma, 0) + 1
        if self.firmas[firma] >= 2:
            user += "\nEste mismo fallo SIGUE ocurriendo tras un intento de arreglo: cambia de enfoque."
        texto = self._pedir(ronda, "reparar_tecnico", SYS_REPARAR_WEB + "\n" + NOTA_PLANTILLAS, user, exenta=True)
        aplicados, fallos = aplicar_edicion(texto, self.editadas, web)
        ronda.setdefault("reparaciones", []).append({"archivo": ruta, "linea": linea, "aplicados": aplicados,
                                                     "fallos": fallos})
        return bool(aplicados)

    # --- ensamblar + verificar
    def _ensamblar_y_verificar(self, web, salida, editadas):
        """(errores_técnicos, mapa): ensambla (con las piezas editadas) y verifica en modo normal."""
        try:
            ensamblar_web(web, salida, piezas_editadas=editadas)
        except (ValueError, KeyError) as e:
            return [f"no se pudo ensamblar: {e}"], []
        informe = evaluador_web.verificar(salida)
        # Dónde cae cada bloque: defectos_de_vida lo usa para nombrar la pieza de cada pantalla quieta.
        _escribir(os.path.join(salida, "pagina.bloques.json"), json.dumps(
            {"bloques": informe.get("bloques", []), "recorrible": informe.get("recorrible")}, ensure_ascii=False))
        ruta_mapa = os.path.join(salida, "pagina.mapa.json")
        mapa = json.loads(_leer(ruta_mapa)) if os.path.isfile(ruta_mapa) else []
        return evaluador_web.fallos_tecnicos(informe), mapa

    def _historial(self):
        try:
            return json.loads(_leer(self.historial_ruta)) if self.historial_ruta else []
        except (OSError, ValueError):
            return []

    def _guardar_informe(self):
        _escribir(os.path.join(self.carpeta, "informe.json"), json.dumps(self.informe, ensure_ascii=False, indent=1))

    # --- orquestación
    def componer(self, plan, destino):
        """Compone y edita una web a partir de `plan` en `destino`. Devuelve el informe (también en
        `<destino>/informe.json`): `parada` (APROBADA, RONDAS_AGOTADAS, LIMITE_PETICIONES, COMPOSICION_INVALIDA,
        SIN_VISION, ERROR_MODELO), `entrega` (carpeta de la web a entregar o None), `rondas`, `peticiones`, `avisos`."""
        self.carpeta = os.path.abspath(destino)
        os.makedirs(self.carpeta, exist_ok=True)
        self.editadas = os.path.join(self.carpeta, "piezas_editadas")
        self.peticiones = self.reparaciones = 0
        self.firmas, self.avisos = {}, []
        self.informe = {"plan": plan, "rondas": [], "parada": None, "entrega": None, "peticiones": {},
                        "avisos": self.avisos, "fase_componer": {"llamadas": []}}
        historial = self._historial()
        estado = {"web": None, "mejor": None, "ultima_valida": None}

        def cierre(parada):
            inf = self.informe
            inf["parada"] = parada
            inf["peticiones"] = {"escritor": self.peticiones, "reparaciones_tecnicas": self.reparaciones}
            if estado["mejor"] is not None:
                inf["entrega"] = estado["mejor"]["web"]
                inf["edicion"] = metricas_edicion(estado["web"], estado["mejor"]["editadas"])
            elif estado["ultima_valida"] is not None:
                inf["entrega"] = estado["ultima_valida"]
                self.avisos.append("ninguna ronda pasó la verificación técnica y la visual: se entrega la última "
                                   "versión que funcionaba")
            else:
                self.avisos.append("ninguna versión pasó la verificación técnica")
            inf["rondas_validas"] = len([r for r in inf["rondas"] if r.get("tecnica_ok") and r.get("evaluacion")
                                         and r["evaluacion"].get("media") is not None])
            web = estado["web"]
            if web and self.historial_ruta:
                historial.append({"plan": plan[:120], "direccion": web["direccion"], "piezas": piezas_de(web),
                                  "variantes": variantes_de(web)})
                _escribir(self.historial_ruta, json.dumps(historial[-30:], ensure_ascii=False, indent=1))
            self._guardar_informe()
            return inf

        try:
            web, errores = self.fase_componer(plan, historial)
            if web is None:
                self.avisos += errores
                return cierre("COMPOSICION_INVALIDA")
            estado["web"] = web
            _escribir(os.path.join(self.carpeta, "web.json"), json.dumps(web, ensure_ascii=False, indent=1))
            # La versión sin editar es la que se entrega si ninguna edición funciona.
            base = os.path.join(self.carpeta, "base")
            errores_base, _ = self._ensamblar_y_verificar(web, base, None)
            self.informe["base"] = {"web": base, "errores_tecnicos": errores_base}
            if not errores_base:
                estado["ultima_valida"] = base
            copiar_piezas(web, self.editadas)
            snapshot = os.path.join(self.carpeta, "ultima_valida_editadas")
            shutil.copytree(self.editadas, snapshot)   # parte de las piezas originales
            defectos = None
            for n in range(1, self.rondas + 1):
                self._guardar_informe()   # si algo tumba la ejecución, queda lo hecho hasta aquí
                ronda = {"n": n, "llamadas": [], "tecnica_ok": False}
                self.informe["rondas"].append(ronda)
                self.fase_editar(ronda, web, plan, defectos)
                salida = os.path.join(self.carpeta, f"ronda_{n}", "web")
                errores_tec, mapa = self._ensamblar_y_verificar(web, salida, self.editadas)
                for _ in range(MAX_REPARACIONES):
                    if not errores_tec:
                        break
                    self.log(f"   ronda {n}: fallo técnico: {errores_tec[:3]}")
                    self.reparar(ronda, web, errores_tec, mapa)
                    errores_tec, mapa = self._ensamblar_y_verificar(web, salida, self.editadas)
                ronda["errores_tecnicos"] = errores_tec
                if errores_tec:   # esta edición no funciona: la siguiente ronda parte de la última que sí
                    restaurar(snapshot, self.editadas)
                    defectos = ["la edición anterior dejaba la web con errores y se descartó: " + "; ".join(errores_tec[:3])]
                    continue
                ronda["tecnica_ok"] = True
                estado["ultima_valida"] = salida
                restaurar(self.editadas, snapshot)
                ronda["editadas"] = os.path.join(self.carpeta, f"ronda_{n}", "piezas_editadas")
                shutil.copytree(self.editadas, ronda["editadas"])
                errores_cap = []
                pngs = evaluador_web.capturar_web(salida, os.path.join(self.carpeta, f"ronda_{n}", "capturas"), errores_cap)
                ronda["errores_captura"] = errores_cap
                ronda["evaluacion"] = (evaluador_web.evaluar_visual(pngs, salida, self.vision) if pngs else
                                       {"medias": {}, "media": None, "aprobada": False, "defectos": [],
                                        "sin_juzgar": ["sin capturas"]})
                ev = ronda["evaluacion"]
                self.log(f"   ronda {n}: media {ev['media']} aprobada={ev['aprobada']}")
                mejor = estado["mejor"]
                if ev["aprobada"]:
                    if mejor is None or ev["media"] > mejor["media"]:
                        estado["mejor"] = {"web": salida, "media": ev["media"], "editadas": ronda["editadas"], "n": n}
                    return cierre("APROBADA")
                if ev["media"] is None:
                    self.avisos.append("sin evaluación visual (sin modelo de visión o sin cuota): solo verificación técnica")
                    return cierre("SIN_VISION")
                defectos_ronda = ev["defectos"] or [f"criterios por debajo de lo exigido: {ev['medias']}"]
                if mejor is None or ev["media"] > mejor["media"]:
                    estado["mejor"] = {"web": salida, "media": ev["media"], "editadas": ronda["editadas"], "n": n,
                                       "defectos": defectos_ronda}
                    defectos = defectos_ronda
                else:
                    # Empeoró: se descarta y la siguiente ronda parte otra vez de la mejor.
                    restaurar(mejor["editadas"], self.editadas)
                    restaurar(mejor["editadas"], snapshot)
                    ronda["descartada"] = f"bajó de {mejor['media']} a {ev['media']}: se vuelve a la ronda {mejor.get('n')}"
                    self.log(f"   ronda {n}: {ronda['descartada']}")
                    defectos = ([f"tu edición anterior BAJÓ la nota ({ev['media']} frente a {mejor['media']}) y se "
                                 f"descartó: partes otra vez de la versión de la ronda {mejor.get('n')}. No repitas "
                                 "ese cambio; corrige estos defectos de esa versión:"] + mejor.get("defectos", []))
            return cierre("RONDAS_AGOTADAS")
        except LimitePeticiones as e:
            self.avisos.append(str(e))
            return cierre("LIMITE_PETICIONES")
        except ErrorModelo as e:
            self.avisos.append(f"el modelo no respondió: {e}")
            return cierre("ERROR_MODELO")
