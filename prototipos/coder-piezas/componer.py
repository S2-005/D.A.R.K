"""Banco de composición: un modelo, a partir de un plan en texto, elige la dirección de arte y las piezas,
las edita de verdad (parches BUSCAR/REEMPLAZAR sobre copias) y escribe la lógica propia de la página
(`propio.js`); un evaluador juzga las capturas con los criterios del usuario.

Uso: python -u componer.py --plan planes/<nombre>.md --modelo nemotron|gpt-oss|gemini [--rondas 3] [--max-peticiones 12]

Tres fases por ronda: componer (JSON de web, una vez) -> editar (parches a copias de las piezas y `propio.js`)
-> ensamblar, verificar en modo normal con scroll real (errores, elementos que no se revelan, fps) y en modo
captura, y evaluar. Reutiliza la infraestructura del banco de figuras (`prototipos/figura-generada/probar.py`:
proveedores fijos, contador y tope de peticiones, parches, visión). Las reparaciones técnicas no cuentan para
el tope de peticiones. Todo va a salida/composicion/<marca>-<modelo>/ (informe.json).
"""
import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
# Al final: figura-generada tiene su propio componer.py y no debe taparse con este.
sys.path.append(os.path.join(os.path.dirname(AQUI), "figura-generada"))

import probar  # noqa: E402
from probar import (EXENTAS, MODELOS, PETICIONES, CuotaAgotada, LimitePeticiones, NoCabe,  # noqa: E402,F401
                    _vision, aplicar_parches, crear_proveedor, extraer_json, llamar, numerar,
                    registrar, salida_para, tok, verificar_cabe)
from probar import ErrorRemoto  # noqa: E402

PAUSA_REINTENTO_REMOTO = 20   # segundos antes de repetir una petición que el proveedor devolvió vacía o cortada
from capturar import capturar  # noqa: E402
from ensamblar import ARCHIVOS_PIEZA, FUENTES_KIT, FUENTES_PROPIAS, PIEZAS, ensamblar  # noqa: E402
from verificar import fallos_tecnicos, verificar  # noqa: E402

SALIDA = os.path.join(AQUI, "salida", "composicion")
UMBRAL_MEDIA = 7.0       # media de los seis criterios para aprobar si no hay referencia.json (umbral antiguo)
UMBRAL_MINIMO = 5.0      # ningún criterio por debajo
MARGEN_REFERENCIA = 0.3  # aprobada si la media >= la de la web de referencia - este margen
REFERENCIA = os.path.join(AQUI, "referencia.json")
MAX_REPARACIONES = 3     # reparaciones técnicas por ronda (exentas del tope de peticiones)
MAX_REINTENTOS_WEB = 2   # reintentos de la fase componer
AVANCES = (0, .25, .5, .75, 1)

# Los seis criterios del usuario (textuales del spec 2026-12-09-coder-piezas-design.md). Los dos primeros se miden
# por píxeles (medir_vida: un modelo de visión no sabe juzgar movimiento comparando dos fotos); el resto los juzga la visión.
CRITERIOS_VIDA = {
    "vida_sutil": "vida sutil: todo respira un poco (la luz que recorre el teléfono de River), no adorno",
    "movimiento": "movimiento coherente: animaciones elaboradas de una misma familia (texto grande que aparece, "
                  "paneles que se abren, transiciones de Zentry)",
}
CRITERIOS_VISION = {
    "contraste": "dos colores base enfrentados (nunca tres matices del mismo color) MÁS un acento que de verdad "
                 "llame la atención en lo interactivo (botón, foco, brillo): un café clarísimo contra negro sin "
                 "ningún acento visible, o con uno que apenas se note, no basta: se nota el esquema de plantilla. "
                 "El acento, cuando aparece, debe verse vivo (saturado), no un pastel más",
    "coherencia": "coherencia visual: todo del mismo mundo; la misma esquina suave en todo",
    "espacio_escala": "espacio y escala: pocas cosas por bloque, mucho aire, letra grande sin ser descomunal",
    "tarjetas": "tarjetas sí, pero pocas, grandes y con arte propio (como River); nunca tarjetas como molde de "
                "relleno (muchas cajas pequeñas iguales con borde/sombra)",
}
CRITERIOS = {**CRITERIOS_VIDA, **CRITERIOS_VISION}
CRITERIOS = {**CRITERIOS_VIDA, **CRITERIOS_VISION}
ARCHIVOS_EDITABLES = ("pieza.js", "pieza.html", "pieza.css")   # por orden de interés para quien edita


# --------------------------------------------------------------------------
# Catálogo de piezas y validación de la web
# --------------------------------------------------------------------------
def _leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


def _escribir(ruta, texto):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)


def catalogo_piezas():
    """Resumen de cada pieza que se ofrece al modelo: las de prueba (`_x`) y las que su `pieza.json` marca
    con «NO usar» (galería horizontal: las tarjetas van siempre en vertical) no se ofrecen."""
    piezas = []
    for nombre in sorted(os.listdir(PIEZAS)):
        ruta = os.path.join(PIEZAS, nombre, "pieza.json")
        if nombre.startswith("_") or not os.path.isfile(ruta):
            continue
        meta = json.loads(_leer(ruta))
        if str(meta.get("usar_cuando", "")).startswith("NO usar"):
            continue
        piezas.append(meta)
    return piezas


def catalogo_figuras():
    from especialistas import figuras_kit
    return figuras_kit.catalogo()


def fuentes_disponibles():
    nombres = set()
    for carpeta in (FUENTES_KIT, FUENTES_PROPIAS):
        for archivo in os.listdir(carpeta):
            if archivo.endswith(".woff2"):
                nombres.add(re.sub(r"-latin-.*$", "", archivo).replace("-", " ").title().replace("Ibm", "IBM"))
    return sorted(nombres)


def texto_catalogo():
    lineas = []
    for p in catalogo_piezas():
        lineas.append(f"- {p['nombre']} ({p.get('categoria', '')}): {p['frase']}\n"
                      f"    Úsala cuando: {p['usar_cuando']}\n"
                      f"    Contenido que pide (todas las claves obligatorias): {json.dumps(p['contenido'], ensure_ascii=False)}\n"
                      f"    Campos editables / de las listas: {'; '.join(p.get('edicion', []))}"
                      + "".join(f"\n    Opción «{clave}» (clave dentro de «contenido»; sin ella va «{op['defecto']}»): "
                                f"{op['frase']}" for clave, op in p.get("opciones", {}).items())
                      + (f"\n    Figuras 3D (campo {', '.join(p['figuras_de'])}): solo si encaja con el tema"
                         if p.get("figuras_de") else ""))
    return "\n".join(lineas)


def validar_web(web, ofrecidas=None):
    """Errores en español de un JSON de web (lista vacía = válida): estructura, piezas que existen, campos de
    contenido que faltan y, por último, lo que objete el propio ensamblador (dirección de arte, figuras)."""
    if not isinstance(web, dict):
        return ["la respuesta no es un objeto JSON con «titulo», «direccion» y «bloques»"]
    ofrecidas = {p["nombre"]: p for p in (ofrecidas or catalogo_piezas())}
    bloques = web.get("bloques")
    if not isinstance(web.get("direccion"), dict):
        return ["falta «direccion» (objeto con fondo, figura, letras, radio, escala, juego)"]
    if not isinstance(bloques, list) or not bloques:
        return ["«bloques» debe ser una lista con al menos una pieza"]
    errores = []
    # Una letra que no está en el kit sale en la de reserva del navegador (Arial): pasó con «Space Grotesk».
    disponibles = fuentes_disponibles()
    letras = web["direccion"].get("letras") or {}
    for papel, nombre_letra in (letras.items() if isinstance(letras, dict) else []):
        if nombre_letra not in disponibles:
            errores.append(f"la letra «{nombre_letra}» ({papel}) no está en el kit; elige una de: " + ", ".join(disponibles))
    for i, bloque in enumerate(bloques):
        nombre = bloque.get("pieza") if isinstance(bloque, dict) else None
        if nombre not in ofrecidas:
            errores.append(f"el bloque {i} pide la pieza «{nombre}», que no existe. Piezas disponibles: "
                           + ", ".join(sorted(ofrecidas)))
            continue
        contenido = bloque.get("contenido")
        if not isinstance(contenido, dict):
            errores.append(f"al bloque {i} ({nombre}) le falta «contenido» (objeto)")
            continue
        faltan = [k for k in ofrecidas[nombre].get("contenido", {}) if k not in contenido]
        if faltan:
            errores.append(f"al bloque {i} ({nombre}) le falta el campo de contenido: " + ", ".join(faltan))
    if errores:
        return errores
    with tempfile.TemporaryDirectory() as tmp:   # lo que objeta el ensamblador: dirección inválida, figura inexistente
        ruta = os.path.join(tmp, "web.json")
        _escribir(ruta, json.dumps(web, ensure_ascii=False))
        try:
            ensamblar(ruta, os.path.join(tmp, "salida"))
        except (ValueError, KeyError) as e:
            errores.append(str(e))
    return errores


# --------------------------------------------------------------------------
# Edición: copias de las piezas, parches por archivo y propio.js
# --------------------------------------------------------------------------
def piezas_de(web):
    vistas = []
    for b in web.get("bloques", []):
        if b["pieza"] not in vistas:
            vistas.append(b["pieza"])
    return vistas


def variantes_de(web, ofrecidas=None):
    """{pieza: "clave=valor, …"} de la primera aparición de cada pieza con `opciones` (las que faltan, por defecto)."""
    ofrecidas = {p["nombre"]: p for p in (ofrecidas or catalogo_piezas())}
    variantes = {}
    for b in web.get("bloques", []):
        opciones = ofrecidas.get(b.get("pieza"), {}).get("opciones")
        if opciones and b["pieza"] not in variantes:
            contenido = b.get("contenido") or {}
            variantes[b["pieza"]] = ", ".join(f"{clave}={contenido.get(clave) or op['defecto']}"
                                              for clave, op in opciones.items())
    return variantes


def repite_variantes(web, historial, ofrecidas=None):
    """Errores si una pieza con opciones repite la combinación exacta de la web anterior: sin esto todas las
    portadas salían en la de defecto (esquinas + arcos)."""
    anteriores = (historial[-1].get("variantes") or {}) if historial else {}
    return [f"la pieza «{pieza}» repite la combinación de la web anterior ({combinacion}); cambia al menos una de "
            f"sus opciones" for pieza, combinacion in variantes_de(web, ofrecidas).items()
            if anteriores.get(pieza) == combinacion]


def copiar_piezas(web, destino):
    """Copia los archivos editables de las piezas elegidas a `destino/<pieza>/` (sin borrar `propio.js`)."""
    for nombre in piezas_de(web):
        for archivo in ARCHIVOS_PIEZA:
            origen = os.path.join(PIEZAS, nombre, archivo)
            if os.path.isfile(origen):
                os.makedirs(os.path.join(destino, nombre), exist_ok=True)
                shutil.copy2(origen, os.path.join(destino, nombre, archivo))


def restaurar(snapshot, destino):
    """Deja `destino` igual que `snapshot` (la última versión que funcionaba)."""
    shutil.rmtree(destino, ignore_errors=True)
    shutil.copytree(snapshot, destino)


def texto_piezas(web, editadas, presupuesto):
    """Código numerado de las piezas elegidas (en su estado actual) bajo un presupuesto de tokens; lo que no
    cabe se nombra pero no se enseña."""
    trozos, gastado = [], 0
    for nombre in piezas_de(web):
        for archivo in ARCHIVOS_EDITABLES:
            ruta = os.path.join(editadas, nombre, archivo)
            if not os.path.isfile(ruta):
                continue
            codigo = _leer(ruta)
            cabecera = f"ARCHIVO: piezas/{nombre}/{archivo}"
            texto = numerar(codigo)
            if gastado + tok(texto) > presupuesto:
                trozos.append(f"{cabecera}\n(no incluido por tamaño: {len(codigo.splitlines())} líneas; "
                              "no se puede editar en esta ronda)")
                continue
            gastado += tok(texto)
            trozos.append(f"{cabecera}\n```\n{texto}```")
    propio = os.path.join(editadas, "propio.js")
    if os.path.isfile(propio):
        trozos.append(f"ARCHIVO: propio.js\n```\n{numerar(_leer(propio))}```")
    return "\n\n".join(trozos)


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


def parsear_edicion(texto):
    """(plan, {ruta: cuerpo}) de una respuesta con grupos `ARCHIVO: <ruta>`."""
    # Admite la cabecera como título o en negrita («### ARCHIVO: x», «**ARCHIVO:** `x`»): gpt-oss la escribe así y
    # sin esto toda su edición caía en el plan y no se aplicaba nada.
    partes = re.split(r"(?m)^[ \t#>*_-]*ARCHIVO\**:\**[ \t]*`?([^\s`*]+)`?[ \t*]*$", texto or "")
    plan = partes[0].strip()
    grupos = {}
    for i in range(1, len(partes) - 1, 2):
        grupos[partes[i].strip().strip("`")] = grupos.get(partes[i].strip().strip("`"), "") + "\n" + partes[i + 1]
    return plan, grupos


_RE_MARCA_BUSCAR = re.compile(r"^[ \t`]*<<<BUSCAR[ \t`]*$")
_RE_MARCA_REEMPLAZAR = re.compile(r"^[ \t`]*>>>?(?:REEMPLAZAR)?[ \t`]*$")   # gpt-oss: «>>>», «>>REEMPLAZAR»
_RE_NUMERO_LINEA = re.compile(r"^[ \t]*\d+\|[ ]?")


def _quitar_numeros_de_linea(texto):
    """gpt-oss copia el código con el «N| » con que se le muestra. Solo se quita si TODAS las líneas con texto
    lo llevan (un código real no empieza así en cada línea)."""
    lineas = texto.split("\n")
    con_texto = [l for l in lineas if l.strip()]
    if con_texto and all(_RE_NUMERO_LINEA.match(l) for l in con_texto):
        return "\n".join(_RE_NUMERO_LINEA.sub("", l, count=1) for l in lineas)
    return texto
_RE_SEPARADOR = re.compile(r"^[ \t]*={3,}[ \t]*$")
_RE_VALLA = re.compile(r"^[ \t]*```[\w+-]*[ \t]*$")


def normalizar_parches(cuerpo, cerrar_al_final=False):
    """Lleva a la forma canónica lo que los modelos escriben casi bien: CRLF, separadores de 3 o más `=`,
    marcas con espacios o envueltas en vallas ``` y vallas que rodean el grupo. Solo toca las líneas de marca
    (el separador, el primero de cada bloque); el código de BUSCAR/REEMPLAZAR no se modifica.
    Un >>>REEMPLAZAR que falta solo se repone cuando la respuesta demuestra que siguió (gpt-oss lo omite y
    encadena bloques): antes del siguiente <<<BUSCAR y, con `cerrar_al_final` (el grupo no es el último de la
    respuesta, luego no está cortado), al final del grupo. Al final del último grupo sigue sin inventarse."""
    def cerrar():
        # fuera las líneas vacías, vallas ``` y separadores «---» de markdown que quedaron entre bloques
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
    """Hasta `n` líneas del archivo actual que se parecen a la primera línea de un BUSCAR que no casó, con su
    número, para que el modelo copie el texto real."""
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
    for buscar, _ in probar.PATRON_PARCHE.findall(cuerpo):
        if actual.count(buscar) == 0:
            parecidas = lineas_parecidas(actual, buscar)
            if parecidas:
                pistas.append(f"para «{buscar.strip().split(chr(10))[0][:50]}» lo más parecido que hay ahora: "
                              + " | ".join(f"línea {i}: `{l.strip()[:90]}`" for i, l in parecidas))
    return pistas


def aplicar_edicion(texto, editadas, web, solo=None):
    """Aplica una respuesta de edición sobre las copias. Todo o nada POR ARCHIVO: un archivo cuyos parches no
    casan (BUSCAR inexistente o repetido), con bloque sin cerrar o que deja el JS con error de sintaxis no se
    toca. `solo`: en un reintento, las rutas que fallaron; los demás grupos se ignoran (un reintento rehízo un
    archivo que ya estaba bien con otro plan y borró el arte entero). Devuelve (aplicados, fallos {ruta: motivo})."""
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
        destino = os.path.join(editadas, *ruta.split("/")[1:]) if ruta != "propio.js" else os.path.join(editadas, "propio.js")
        actual = _leer(destino) if os.path.isfile(destino) else ""
        if "<<<BUSCAR" in cuerpo:
            cuerpo = normalizar_parches(cuerpo, cerrar_al_final=ruta != ultima)
            bloques = re.findall(r"<<<BUSCAR\n(.*?)>>>REEMPLAZAR", cuerpo, re.S)
            if any(len(re.findall(r"(?m)^===$", b)) > 1 for b in bloques):
                fallos[ruta] = ("un bloque tiene más de un separador «===»: cada bloque es <<<BUSCAR / texto actual / "
                                "=== / texto nuevo / >>>REEMPLAZAR; para varios cambios usa varios bloques")
                continue
            if len(probar.PATRON_PARCHE.findall(cuerpo)) != cuerpo.count("<<<BUSCAR"):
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
    """% de líneas tocadas de las piezas elegidas (cambiadas, borradas o nuevas, sobre las líneas originales) y
    tamaño de propio.js."""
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


# --------------------------------------------------------------------------
# Localizar el archivo culpable de un fallo técnico
# --------------------------------------------------------------------------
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
    destino = os.path.join(editadas, *ruta.split("/")[1:]) if ruta != "propio.js" else os.path.join(editadas, "propio.js")
    if not os.path.isfile(destino):
        return ""
    lineas = _leer(destino).rstrip("\n").split("\n")
    centro = (linea - 1) if linea else min(len(lineas) // 2, margen)
    a, b = max(0, centro - margen), min(len(lineas), centro + margen)
    cuerpo = "\n".join(f"{i + 1:4d}| {lineas[i]}" for i in range(a, b))
    return f"(líneas {a + 1}-{b} de {len(lineas)}; el número y «|» NO son parte del código)\n{cuerpo}"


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
    "No inventes piezas: solo las del catálogo.")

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

PREGUNTA_VISUAL = (
    "Eres director de arte con criterio de web profesional (referencias: river.com y zentry.com). Esta es una captura de "
    "una web hecha con piezas. Puntúa de 0 a 10 cada criterio, con honestidad (un resultado genérico, de plantilla, "
    "no pasa de 5; 7-8 es digno de una web profesional):\n"
    + "\n".join(f"- {k}: {v}" for k, v in CRITERIOS_VISION.items()) +
    "\nNo puntúes la vida ni el movimiento: se miden aparte. Defectos: máximo 4, concretos y visibles (qué elemento, "
    "dónde, qué cambiar). Responde SOLO con JSON: "
    '{"contraste": n, "coherencia": n, "espacio_escala": n, "tarjetas": n, "defectos": ["..."]}')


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


def prompt_componer(plan, historial, errores=None, anterior=None):
    figuras = "; ".join(f"{f['nombre']}: {f['descripcion']}" for f in catalogo_figuras())
    user = (f"PLAN de la web:\n{plan.strip()}\n\n"
            f"CATÁLOGO de piezas:\n{texto_catalogo()}\n\n"
            f"Bases de figura 3D (campo «figura» de las piezas que lo admiten, nombre exacto): {figuras}\n\n"
            f"Fuentes disponibles: {', '.join(fuentes_disponibles())}\n\n"
            "Criterios con los que se juzgará la web:\n" + "\n".join(f"- {v}" for v in CRITERIOS.values()) + "\n\n"
            f"Direcciones de arte ya usadas en otros proyectos (NO te repitas):\n{historial_texto(historial)}")
    if errores:
        user += ("\n\nTu respuesta anterior no es válida:\n" + "\n".join(f"- {e}" for e in errores)
                 + "\nCorrígelo y devuelve el JSON completo.")
    return user


# --------------------------------------------------------------------------
# Peticiones al modelo
# --------------------------------------------------------------------------
def _guardar_respuesta(ctx, ronda, tipo, texto):
    """Respuesta cruda del modelo en <carpeta>/ronda_N/respuestas/<tipo>.txt (fase_componer/ para componer)."""
    if not ctx.get("carpeta"):
        return
    destino = os.path.join(ctx["carpeta"], f"ronda_{ronda['n']}" if "n" in ronda else "fase_componer", "respuestas")
    os.makedirs(destino, exist_ok=True)
    nombre, k = tipo, 1
    while os.path.exists(os.path.join(destino, f"{nombre}.txt")):
        k += 1
        nombre = f"{tipo}-{k}"
    _escribir(os.path.join(destino, f"{nombre}.txt"), texto or "")


def pedir_modelo(ctx, ronda, tipo, system, user, parche=True, json_=False, exenta=False):
    """Una petición al escritor, registrada en la ronda. `exenta`: reparación técnica (no cuenta para el tope)."""
    verificar_cabe(system, user, ctx["m"])
    etiqueta = getattr(ctx["proveedor"], "_etiqueta", None)
    antes = PETICIONES.get(etiqueta, 0)
    try:
        try:
            texto, modelo, fin, seg = llamar(ctx["proveedor"], system, user,
                                             salida_para(system, user, ctx["m"], parche=parche), json_=json_)
        except ErrorRemoto as e:   # respuesta vacía, corte, timeout: un reintento tras una pausa
            print(f"   [reintento] {tipo}: {e}; nuevo intento en {PAUSA_REINTENTO_REMOTO} s")
            time.sleep(PAUSA_REINTENTO_REMOTO)
            texto, modelo, fin, seg = llamar(ctx["proveedor"], system, user,
                                             salida_para(system, user, ctx["m"], parche=parche), json_=json_)
    finally:
        if exenta:
            EXENTAS[etiqueta] = EXENTAS.get(etiqueta, 0) + PETICIONES.get(etiqueta, 0) - antes
    registrar(ronda, tipo, modelo, fin, seg)
    _guardar_respuesta(ctx, ronda, tipo, texto)
    return texto


def fase_componer(ctx, plan, historial):
    """(web|None, errores). Hasta 1 + MAX_REINTENTOS_WEB peticiones: la respuesta inválida vuelve con sus errores."""
    ronda = ctx["fase_componer"]
    errores = None
    for intento in range(1 + MAX_REINTENTOS_WEB):
        texto = pedir_modelo(ctx, ronda, f"componer#{intento + 1}", SYS_COMPONER,
                             prompt_componer(plan, historial, errores), parche=False, json_=True)
        web = extraer_json(texto)
        # gpt-oss cierra «bloques» antes de tiempo: manda [ {titulo, direccion, bloques}, {pieza, contenido}, … ]
        # (6 de 6 intentos). Los bloques que quedaron fuera van al final de «bloques»; consta como aviso.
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
                    ctx.setdefault("avisos_formato", []).append(
                        f"componer#{intento + 1}: {len(lista) - 1} bloque(s) fuera de «bloques»; se reubicaron")
        # gpt-oss mete a veces un bloque como texto JSON entrecomillado: se desempaqueta si es un objeto.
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
                ctx.setdefault("avisos_formato", []).append(
                    f"componer#{intento + 1}: {n_texto} bloque(s) venían como texto JSON; se desempaquetaron")
        # El acento es opcional: gpt-oss lo manda como null o "" para decir «sin acento»; es lo mismo que omitirlo.
        if isinstance(web, dict) and isinstance(web.get("direccion"), dict) and not web["direccion"].get("acento"):
            web["direccion"].pop("acento", None)
        errores = validar_web(web) or repite_variantes(web, historial)
        if not errores:
            return web, []
        print(f"   composición inválida (componer#{intento + 1}): {errores}")
    return None, errores


def fase_editar(ctx, ronda, web, plan, defectos=None):
    """Una edición con un reintento sobre los archivos que no se pudieron aplicar. Devuelve un resumen."""
    editadas = ctx["editadas"]
    presupuesto = ctx["m"].get("presupuesto_codigo", 24000)

    def armar_user():
        """Se rearma en cada intento: el código numerado debe ser el de ahora, con los parches ya aplicados."""
        user = (f"PLAN de la web:\n{plan.strip()}\n\nWeb compuesta (JSON):\n```json\n{json.dumps(web, ensure_ascii=False, indent=1)}\n```\n\n"
                f"Código actual de las piezas elegidas:\n\n{texto_piezas(web, editadas, presupuesto)}")
        if defectos:
            user += ("\n\nEl evaluador visual encontró estos defectos en la ronda anterior; corrígelos con tus ediciones:\n"
                     + "\n".join(f"- {d}" for d in defectos))
        return user

    resumen = {"aplicados": [], "fallos": {}, "sin_cambios": False}
    ultimo = armar_user()
    pendientes = None   # en el reintento, solo los archivos que fallaron
    for intento in range(2):
        texto = pedir_modelo(ctx, ronda, f"editar#{intento + 1}", SYS_EDITAR_WEB, ultimo)
        plan_modelo, grupos = parsear_edicion(texto)
        if plan_modelo and "planes" not in ronda:
            ronda["planes"] = []
        if plan_modelo:
            ronda["planes"].append(plan_modelo[:600])
        if not grupos:
            if "SIN CAMBIOS" in (texto or "").upper():
                resumen["sin_cambios"] = True
                return resumen
            ultimo = (armar_user() + "\n\nTu respuesta anterior no tenía ningún «ARCHIVO: <ruta>». Usa ese formato, o responde "
                      "«SIN CAMBIOS».")
            continue
        aplicados, fallos = aplicar_edicion(texto, editadas, web, solo=pendientes)
        resumen["aplicados"] += aplicados
        resumen["fallos"] = fallos
        if not fallos:
            return resumen
        ronda["parches_no_casaron"] = ronda.get("parches_no_casaron", 0) + len(fallos)
        print(f"   edición con fallos ({intento + 1}): {fallos}")
        pendientes = set(fallos)
        ultimo = (armar_user() + "\n\nEstos archivos NO se tocaron (todo o nada por archivo):\n"
                  + "\n".join(f"- {r}: {m}" for r, m in fallos.items())
                  + "\nVuelve a enviar SOLO esos archivos, con el texto de BUSCAR copiado literal del código actual "
                  "(sin los números de línea), y con el MISMO plan de antes. Cualquier otro archivo se ignorará.")
    return resumen


def reparar(ctx, ronda, web, errores, mapa):
    """Reparación técnica: el error y las líneas numeradas del archivo culpable; solo parches. Exenta del tope."""
    editadas = ctx["editadas"]
    ruta, linea = localizar_culpable(errores, mapa)
    detalle = "\n".join("- " + e.replace("\n", "\n  ") for e in errores[:6])
    if ruta:
        donde = f"Error en {ruta}" + (f", línea {linea}" if linea else "")
        codigo = contexto_archivo(ruta, linea, editadas)
        user = (f"{donde}.\nFallos de la verificación:\n{detalle}\n\nCódigo alrededor del fallo de {ruta} {codigo}\n\n"
                f"Corrige solo lo necesario con ARCHIVO: {ruta} y bloques BUSCAR/REEMPLAZAR.")
    else:
        user = (f"Fallos de la verificación (no pude localizar el archivo):\n{detalle}\n\nCódigo de las piezas:\n\n"
                f"{texto_piezas(web, editadas, ctx['m'].get('presupuesto_codigo', 24000))}\n\n"
                "Corrige solo lo necesario con ARCHIVO: <ruta> y bloques BUSCAR/REEMPLAZAR.")
    firma = probar.firma_error(errores)
    ctx["firmas"][firma] = ctx["firmas"].get(firma, 0) + 1
    if ctx["firmas"][firma] >= 2:
        user += "\nEste mismo fallo SIGUE ocurriendo tras un intento de arreglo: cambia de enfoque."
    texto = pedir_modelo(ctx, ronda, "reparar_tecnico", SYS_REPARAR_WEB, user, exenta=True)
    aplicados, fallos = aplicar_edicion(texto, editadas, web)
    ronda.setdefault("reparaciones", []).append({"archivo": ruta, "linea": linea, "aplicados": aplicados,
                                                 "fallos": fallos})
    return bool(aplicados)


# --------------------------------------------------------------------------
# Evaluación visual
# --------------------------------------------------------------------------
def medias_criterios(notas):
    """Media por criterio de una lista de {criterio: nota}; ignora lo que no sea un número 0-10."""
    medias = {}
    for k in CRITERIOS:
        valores = [float(n[k]) for n in notas if isinstance(n.get(k), (int, float)) and 0 <= n[k] <= 10]
        if valores:
            medias[k] = round(sum(valores) / len(valores), 2)
    return medias


def cargar_referencia(ruta=None):
    """La referencia calibrada (referencia.json) o None si no existe o está rota."""
    try:
        with open(ruta or REFERENCIA, encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos.get("media"), (int, float)) else None
    except (OSError, ValueError, AttributeError):
        return None


def aprobada(medias, referencia=None):
    """Aprobada: están los seis criterios, ninguno < 5 y la media >= la de la referencia - 0,3. Sin referencia
    se usa el umbral antiguo (7)."""
    if set(medias) != set(CRITERIOS):
        return False
    media = sum(medias.values()) / len(medias)
    umbral = referencia["media"] - MARGEN_REFERENCIA if referencia else UMBRAL_MEDIA
    return media >= umbral and min(medias.values()) >= UMBRAL_MINIMO


# --------------------------------------------------------------------------
# Vida sutil y movimiento: por píxeles
# --------------------------------------------------------------------------
# Un modelo de visión puntúa 2-3 incluso las webs aprobadas a mano porque no sabe comparar dos fotos; se mide.
# Umbrales (calibrados con las capturas de referencia rio y umbral, t=0 y t=1,5 s a 1440):
VIDA_REJILLA = (8, 5)         # columnas x filas
VIDA_BARRA = 20               # px de la derecha que ocupa la barra de scroll: se ignoran
VIDA_CAMBIO = 6               # diferencia de luminancia (0-255) a partir de la cual un píxel «cambió»
VIDA_BRUSCO = 96              # diferencia a partir de la cual el cambio es un salto (destello, inversión)
VIDA_CELDA = 0.001            # una celda tiene vida si cambia al menos el 0,1 % de sus píxeles
VIDA_COBERTURA_BUENA = 0.15   # con el 15 % de las celdas vivas la vida sutil ya es 8 (en las webs buenas: 15-50 %)
VIDA_AREA_SUAVE = 0.15        # hasta el 15 % de la imagen cambiando es suave; por encima baja el movimiento...
VIDA_AREA_TOPE = 0.60         # ...hasta 0 con el 60 %
VIDA_BRUSCO_SUAVE = 0.02      # hasta el 2 % de píxeles con salto brusco es suave...
VIDA_BRUSCO_TOPE = 0.12       # ...hasta 0 con el 12 %


def _luminancia(png):
    import numpy as np
    from PIL import Image
    with Image.open(png) as im:
        a = np.asarray(im.convert("RGB"), dtype=np.float32)
    lum = a @ np.array([.299, .587, .114], dtype=np.float32)
    return lum[:, :-VIDA_BARRA] if lum.shape[1] > 2 * VIDA_BARRA else lum


def medir_vida(png_t0, png_t15):
    """Mide por píxeles la vida sutil y el movimiento entre dos capturas (t=0 y t=1,5 s) -> {"vida_sutil": 0-10,
    "movimiento": 0-10, "detalle": {...}}. Aprueba el cambio PEQUEÑO y REPARTIDO; suspende la página estática
    (casi ninguna celda cambia) y la que cambia de golpe (mucha área, o muchos saltos bruscos).
    - vida_sutil: celdas de la rejilla con vida / total; 15 % -> 8, 100 % -> 10, 0 -> 0. Si cambia más del 60 % de
      la imagen no es sutil: se descuenta en proporción.
    - movimiento: 10 si el área cambiada es <= 15 % y los saltos bruscos <= 2 %; baja linealmente hasta 0 con el
      60 % de área o el 12 % de saltos. Sin cambio alguno es 0 (no hay movimiento que juzgar)."""
    import numpy as np
    a, b = _luminancia(png_t0), _luminancia(png_t15)
    alto, ancho = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
    d = np.abs(a[:alto, :ancho] - b[:alto, :ancho])
    cambia = d > VIDA_CAMBIO
    area = float(cambia.mean())
    bruscos = float((d > VIDA_BRUSCO).mean())
    cols, filas = VIDA_REJILLA
    vivas = 0
    for j in range(filas):
        for i in range(cols):
            celda = cambia[j * alto // filas:(j + 1) * alto // filas, i * ancho // cols:(i + 1) * ancho // cols]
            if celda.size and celda.mean() >= VIDA_CELDA:
                vivas += 1
    cobertura = vivas / (cols * filas)
    if cobertura <= 0:
        vida = 0.0
    elif cobertura < VIDA_COBERTURA_BUENA:
        vida = 8 * cobertura / VIDA_COBERTURA_BUENA
    else:
        vida = 8 + 2 * (cobertura - VIDA_COBERTURA_BUENA) / (1 - VIDA_COBERTURA_BUENA)
    vida *= 1 - min(1.0, max(0.0, (area - VIDA_AREA_TOPE) / VIDA_AREA_TOPE))
    exceso = max((area - VIDA_AREA_SUAVE) / (VIDA_AREA_TOPE - VIDA_AREA_SUAVE),
                 (bruscos - VIDA_BRUSCO_SUAVE) / (VIDA_BRUSCO_TOPE - VIDA_BRUSCO_SUAVE), 0.0)
    mov = 10 * (1 - min(1.0, exceso))
    if vivas == 0:
        mov = 0.0
    return {"vida_sutil": round(max(0.0, min(10.0, vida)), 2), "movimiento": round(max(0.0, mov), 2),
            "detalle": {"celdas_vivas": vivas, "cobertura": round(cobertura, 3), "area_cambiada": round(area, 4),
                        "area_brusca": round(bruscos, 4)}}


def evaluar_vida(pngs):
    """Media de medir_vida sobre los avances a 1440 que tengan t=0 y t=1,5 s -> ({"vida_sutil", "movimiento"}, detalle)."""
    nombres = set(pngs)
    medidas = {}
    for png in sorted(pngs):
        base = os.path.basename(png)
        if base.startswith("1440_") and base.endswith("_t0.png"):
            otro = png[:-len("_t0.png")] + "_t1.5.png"
            if otro in nombres:
                try:
                    medidas[base[:-len("_t0.png")]] = medir_vida(png, otro)
                except (ImportError, OSError, ValueError):
                    pass
    if not medidas:
        return {}, {}
    medias = {k: round(sum(m[k] for m in medidas.values()) / len(medidas), 2) for k in CRITERIOS_VIDA}
    return medias, {k: {"vida_sutil": m["vida_sutil"], "movimiento": m["movimiento"], **m["detalle"]}
                    for k, m in medidas.items()}


VIDA_DEFECTO = 6     # por debajo, la pantalla se cuenta al modelo como defecto (en las buenas: 8-9)
ALTO_PANTALLA = 900


def piezas_en_pantalla(avance, posiciones, alto=ALTO_PANTALLA):
    """Bloques que ocupan al menos un cuarto de la pantalla con el scroll en `avance` -> ["cierre #3", ...]."""
    bloques, recorrible = posiciones.get("bloques") or [], posiciones.get("recorrible")
    if recorrible is None:
        return []
    y0 = avance * recorrible
    vistos = []
    for b in bloques:
        solape = min(y0 + alto, b["top"] + b["alto"]) - max(y0, b["top"])
        if solape >= alto / 4 or (b["alto"] and solape >= b["alto"] * .9):
            vistos.append(f"{b['pieza']} #{b['bloque']}")
    return vistos


def defectos_de_vida(detalle_vida, posiciones):
    """Cada pantalla que la medida por píxeles da por quieta (o que cambia de golpe), en una frase que el modelo
    pueda arreglar: qué pantalla, qué pieza se ve y qué hacer. Sin esto el modelo nunca sabía por qué bajaba la vida."""
    defectos = []
    for nombre, m in sorted(detalle_vida.items()):
        mo = re.match(r"1440_av(\d+)$", nombre)
        if not mo:
            continue
        avance = int(mo.group(1)) / 100
        donde = piezas_en_pantalla(avance, posiciones)
        lugar = f"la pantalla al {int(mo.group(1))} % del scroll" + (f" ({', '.join(donde)})" if donde else "")
        if m["vida_sutil"] < VIDA_DEFECTO:
            defectos.append(f"[vida, medida] {lugar} está casi quieta: solo {m['celdas_vivas']} de 40 zonas cambian en 1,5 s. "
                            "Dale vida sutil a lo que se ve AHÍ (luz que lo recorre, grano que respira, arte que se mueve "
                            "despacio; si ya hay un arte ahí, hazlo más visible: NO lo frenes ni lo atenúes) sin quitar "
                            "la que ya tienen las demás")
        # Una pantalla quieta también saca movimiento 0, pero no por exceso: decirle «hazlo más lento» ahí hizo que
        # el modelo frenara aún más un arte que ya no se veía. Solo es «de golpe» si sobra área o hay saltos.
        demasiado = m["area_cambiada"] > VIDA_AREA_SUAVE or m["area_brusca"] > VIDA_BRUSCO_SUAVE
        if m["movimiento"] < VIDA_DEFECTO and demasiado:
            defectos.append(f"[vida, medida] {lugar} cambia de golpe ({round(m['area_cambiada'] * 100)} % de la imagen, "
                            f"{round(m['area_brusca'] * 100, 1)} % con saltos bruscos): hazlo más lento y en menos área")
    return defectos


def capturar_web(carpeta_web, destino, errores):
    """Avances 0, .25, .5, .75, 1 a 1440 en dos instantes (t=0 y t=1,5 s, para juzgar el movimiento) y 0,5 a 390
    (un instante). Rutas de los PNG."""
    pngs = capturar(carpeta_web, avances=AVANCES, instantes=(0, 1.5), anchos=((1440, 900),), errores=errores,
                    destino=destino)
    pngs += capturar(carpeta_web, avances=(.5,), instantes=(1.5,), anchos=((390, 844),), errores=errores,
                     destino=destino, limpiar=False)
    return pngs


PREGUNTA_PAR = (
    "\n\nIMPORTANTE: la imagen trae DOS instantes de la misma vista de la web, lado a lado: «t=0 s» a la izquierda y "
    "«t=1,5 s» a la derecha. Puedes verlos para entender la web, pero no puntúes el movimiento. Juzga los criterios "
    "sobre el instante t=1,5 s.")


def componer_par(png_t0, png_t15, destino):
    """Imagen única con t=0 s (izquierda) y t=1,5 s (derecha), rotuladas. Devuelve la ruta o None si no se pudo."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        a, b = Image.open(png_t0).convert("RGB"), Image.open(png_t15).convert("RGB")
        ancho = 1000
        a, b = (im.resize((ancho, round(im.height * ancho / im.width))) for im in (a, b))
        franja = 44
        lienzo = Image.new("RGB", (ancho * 2 + 8, max(a.height, b.height) + franja), (24, 24, 24))
        dibujo = ImageDraw.Draw(lienzo)
        try:
            letra = ImageFont.load_default(size=30)
        except TypeError:   # Pillow antiguo: fuente de mapa de bits fija
            letra = ImageFont.load_default()
        dibujo.text((12, 6), "t=0 s", fill=(255, 255, 255), font=letra)
        dibujo.text((ancho + 20, 6), "t=1,5 s", fill=(255, 255, 255), font=letra)
        lienzo.paste(a, (0, franja))
        lienzo.paste(b, (ancho + 8, franja))
        lienzo.save(destino)
        return destino
    except (ImportError, OSError, ValueError):
        return None


def _unidades_visuales(pngs):
    """[(png, pregunta)]: cada avance a 1440 con sus dos instantes va como una imagen par; lo demás, suelto."""
    nombres = set(pngs)
    unidades = []
    for png in pngs:
        base = os.path.basename(png)
        if base.startswith("1440_") and base.endswith("_t0.png") and png[:-len("_t0.png")] + "_t1.5.png" in nombres:
            continue   # va dentro del par de su t1.5
        if base.startswith("1440_") and base.endswith("_t1.5.png") and png[:-len("_t1.5.png")] + "_t0.png" in nombres:
            par = componer_par(png[:-len("_t1.5.png")] + "_t0.png", png, png[:-len("_t1.5.png")] + "_par.png")
            if par:
                unidades.append((par, PREGUNTA_VISUAL + PREGUNTA_PAR))
                continue
        unidades.append((png, PREGUNTA_VISUAL))
    return unidades


def evaluar_visual(pngs, carpeta_web=None):
    """Una petición de visión por captura (los avances a 1440 van con sus dos instantes en una sola imagen) para los
    cuatro criterios de foto; vida sutil y movimiento se miden por píxeles. Medias por criterio, defectos y veredicto,
    calibrado con referencia.json (o el umbral 7 y un aviso si no existe)."""
    notas, defectos, sin_juzgar = [], [], []
    for png, pregunta in _unidades_visuales(pngs):
        ok, texto = _vision(pregunta, png)
        datos = extraer_json(texto) if ok else None
        if not datos:
            sin_juzgar.append(f"{os.path.basename(png)}: {str(texto)[:120]}")
            continue
        notas.append(datos)
        defectos += [f"[{os.path.basename(png)}] {d}" for d in datos.get("defectos", []) if isinstance(d, str)]
    medias = medias_criterios(notas)
    vida, detalle_vida = evaluar_vida(pngs)
    if medias:
        medias.update(vida)
    posiciones = {}
    if carpeta_web and os.path.isfile(os.path.join(carpeta_web, "pagina.bloques.json")):
        try:
            posiciones = json.loads(_leer(os.path.join(carpeta_web, "pagina.bloques.json")))
        except ValueError:
            posiciones = {}
    # Los de vida van delante: son medidos (no opinión) y antes no llegaban al modelo.
    defectos = defectos_de_vida(detalle_vida, posiciones) + defectos
    referencia = cargar_referencia()
    resultado = {"medias": medias, "media": round(sum(medias.values()) / len(medias), 2) if medias else None,
                 "aprobada": aprobada(medias, referencia), "defectos": defectos[:12], "capturas_juzgadas": len(notas),
                 "sin_juzgar": sin_juzgar, "vida": detalle_vida}
    if referencia:
        resultado["referencia"] = {"web": referencia.get("web"), "media": referencia["media"]}
    else:
        resultado["aviso"] = "sin referencia.json: se usa el umbral antiguo (media >= 7)"
    return resultado


# --------------------------------------------------------------------------
# Orquestación
# --------------------------------------------------------------------------
def _mapa(carpeta_web):
    ruta = os.path.join(carpeta_web, "pagina.mapa.json")
    return json.loads(_leer(ruta)) if os.path.isfile(ruta) else []


def _ensamblar_y_verificar(ruta_web, salida, editadas):
    """(errores_técnicos, mapa): ensambla (con las piezas editadas) y verifica en modo normal."""
    try:
        ensamblar(ruta_web, salida, piezas_editadas=editadas)
    except (ValueError, KeyError) as e:
        return [f"no se pudo ensamblar: {e}"], []
    informe = verificar(salida)
    # Dónde cae cada bloque: defectos_de_vida lo usa para nombrar la pieza de cada pantalla quieta.
    _escribir(os.path.join(salida, "pagina.bloques.json"), json.dumps(
        {"bloques": informe.get("bloques", []), "recorrible": informe.get("recorrible")}, ensure_ascii=False))
    return fallos_tecnicos(informe), _mapa(salida)


def _guardar_informe(informe, carpeta):
    _escribir(os.path.join(carpeta, "informe.json"), json.dumps(informe, ensure_ascii=False, indent=1))


def _historial(ruta):
    try:
        return json.loads(_leer(ruta))
    except (OSError, ValueError):
        return []


def componer(plan, modelo, rondas=3, max_peticiones=12, carpeta=None):
    """Compone y edita una web a partir de `plan`. Devuelve el informe (también en <carpeta>/informe.json)."""
    carpeta = os.path.abspath(carpeta or os.path.join(SALIDA, f"{time.strftime('%Y%m%d-%H%M%S')}-{modelo}"))
    os.makedirs(carpeta, exist_ok=True)
    ruta_historial = os.path.join(os.path.dirname(carpeta), "historial.json")
    etiqueta = f"escritor:{modelo}"
    proveedor = crear_proveedor(modelo, etiqueta=etiqueta, limite=max_peticiones)
    informe = {"modelo": modelo, "plan": plan, "rondas": [], "parada": None, "entrega": None,
               "peticiones": {}, "avisos": []}
    if proveedor is None:
        informe["parada"] = "SIN_MODELO"
        informe["avisos"].append(f"no hay proveedor disponible para «{modelo}» (¿falta la clave?)")
        _guardar_informe(informe, carpeta)
        return informe
    antes, exentas_antes = PETICIONES.get(etiqueta, 0), EXENTAS.get(etiqueta, 0)
    ctx = {"carpeta": carpeta, "proveedor": proveedor, "m": MODELOS.get(modelo, MODELOS["gemini"]), "modelo": modelo,
           "editadas": os.path.join(carpeta, "piezas_editadas"), "firmas": {},
           "fase_componer": {"llamadas": []}}
    informe["fase_componer"] = ctx["fase_componer"]
    historial = _historial(ruta_historial)
    web, mejor, ultima_valida = None, None, None

    def cierre(parada):
        informe["parada"] = parada
        informe["peticiones"] = {
            "escritor": PETICIONES.get(etiqueta, 0) - antes,
            "reparaciones_tecnicas": EXENTAS.get(etiqueta, 0) - exentas_antes,
            "vision": PETICIONES.get("vision", 0)}
        validas = [r for r in informe["rondas"] if r.get("tecnica_ok") and r.get("evaluacion")
                   and r["evaluacion"].get("media") is not None]
        if mejor is not None:
            informe["entrega"] = mejor["web"]
            informe["edicion"] = metricas_edicion(web, mejor["editadas"])
        elif ultima_valida is not None:
            informe["entrega"] = ultima_valida
            informe["avisos"].append("ninguna ronda pasó la verificación técnica y la visual: se entrega la última "
                                     "versión que funcionaba")
        else:
            informe["avisos"].append("ninguna versión pasó la verificación técnica")
        informe["rondas_validas"] = len(validas)
        if web:
            historial.append({"plan": plan[:120], "direccion": web["direccion"], "piezas": piezas_de(web),
                              "variantes": variantes_de(web)})
            _escribir(ruta_historial, json.dumps(historial[-30:], ensure_ascii=False, indent=1))
        _guardar_informe(informe, carpeta)
        return informe

    try:
        # --- componer
        web, errores = fase_componer(ctx, plan, historial)
        informe["avisos"] += ctx.get("avisos_formato", [])
        if web is None:
            informe["avisos"] += errores
            return cierre("COMPOSICION_INVALIDA")
        ruta_web = os.path.join(carpeta, "web.json")
        _escribir(ruta_web, json.dumps(web, ensure_ascii=False, indent=1))
        # La versión sin editar es la que se entrega si ninguna edición funciona.
        base = os.path.join(carpeta, "base")
        errores_base, _ = _ensamblar_y_verificar(ruta_web, base, None)
        informe["base"] = {"web": base, "errores_tecnicos": errores_base}
        if not errores_base:
            ultima_valida = base
        copiar_piezas(web, ctx["editadas"])
        snapshot = os.path.join(carpeta, "ultima_valida_editadas")
        shutil.copytree(ctx["editadas"], snapshot)   # parte de las piezas originales
        defectos = None
        for n in range(1, rondas + 1):
            _guardar_informe(informe, carpeta)   # si algo tumba la ejecución, queda lo hecho hasta aquí
            ronda = {"n": n, "llamadas": [], "tecnica_ok": False}
            informe["rondas"].append(ronda)
            fase_editar(ctx, ronda, web, plan, defectos)
            salida = os.path.join(carpeta, f"ronda_{n}", "web")
            errores_tec, mapa = _ensamblar_y_verificar(ruta_web, salida, ctx["editadas"])
            for _ in range(MAX_REPARACIONES):
                if not errores_tec:
                    break
                print(f"   ronda {n}: fallo técnico: {errores_tec[:3]}")
                reparar(ctx, ronda, web, errores_tec, mapa)
                errores_tec, mapa = _ensamblar_y_verificar(ruta_web, salida, ctx["editadas"])
            ronda["errores_tecnicos"] = errores_tec
            if errores_tec:   # esta edición no funciona: la siguiente ronda parte de la última que sí
                restaurar(snapshot, ctx["editadas"])
                defectos = ["la edición anterior dejaba la web con errores y se descartó: " + "; ".join(errores_tec[:3])]
                continue
            ronda["tecnica_ok"] = True
            ultima_valida = salida
            restaurar(ctx["editadas"], snapshot)
            ronda["editadas"] = os.path.join(carpeta, f"ronda_{n}", "piezas_editadas")
            shutil.copytree(ctx["editadas"], ronda["editadas"])
            errores_cap = []
            pngs = capturar_web(salida, os.path.join(carpeta, f"ronda_{n}", "capturas"), errores_cap)
            ronda["capturas"] = pngs
            ronda["errores_captura"] = errores_cap
            ronda["evaluacion"] = evaluar_visual(pngs, salida) if pngs else {"medias": {}, "media": None, "aprobada": False,
                                                                       "defectos": [], "sin_juzgar": ["sin capturas"]}
            ev = ronda["evaluacion"]
            print(f"   ronda {n}: media {ev['media']} aprobada={ev['aprobada']}")
            if ev["aprobada"]:
                if mejor is None or ev["media"] > mejor["media"]:
                    mejor = {"web": salida, "media": ev["media"], "editadas": ronda["editadas"], "n": n}
                return cierre("APROBADA")
            if ev["media"] is None:
                informe["avisos"].append("sin evaluación visual (sin modelo de visión o sin cuota): solo verificación técnica")
                return cierre("SIN_VISION")
            defectos_ronda = ev["defectos"] or [f"criterios por debajo de lo exigido: {ev['medias']}"]
            if mejor is None or ev["media"] > mejor["media"]:
                mejor = {"web": salida, "media": ev["media"], "editadas": ronda["editadas"], "n": n,
                         "defectos": defectos_ronda}
                defectos = defectos_ronda
            else:
                # Empeoró: se descarta y la siguiente ronda parte otra vez de la mejor (antes seguía desde la peor y
                # la nota iba bajando ronda a ronda). Se le dice qué no repetir y se le dan los defectos de la mejor.
                restaurar(mejor["editadas"], ctx["editadas"])
                restaurar(mejor["editadas"], snapshot)
                ronda["descartada"] = f"bajó de {mejor['media']} a {ev['media']}: se vuelve a la ronda {mejor.get('n')}"
                print(f"   ronda {n}: {ronda['descartada']}")
                defectos = ([f"tu edición anterior BAJÓ la nota ({ev['media']} frente a {mejor['media']}) y se descartó: "
                             f"partes otra vez de la versión de la ronda {mejor.get('n')}. No repitas ese cambio; "
                             "corrige estos defectos de esa versión:"] + mejor.get("defectos", []))
        return cierre("RONDAS_AGOTADAS")
    except LimitePeticiones as e:
        informe["avisos"].append(str(e))
        return cierre("LIMITE_PETICIONES")
    except NoCabe as e:
        informe["avisos"].append(f"no cabe en el tope de petición del modelo: {e}")
        return cierre("NO_CABE")
    except CuotaAgotada as e:
        informe["avisos"].append(f"cuota agotada: {e}")
        return cierre("CUOTA_AGOTADA")
    except ErrorRemoto as e:   # el proveedor falló también en el reintento: se entrega lo que haya
        informe["avisos"].append(f"error del proveedor: {e}")
        return cierre("ERROR_REMOTO")


def calcular_referencia(web, escribir=True):
    """Captura la web hecha a mano `web`, la evalúa con el evaluador actual y (si `escribir`) guarda referencia.json."""
    web = os.path.abspath(web)
    destino = os.path.join(AQUI, "salida", "referencia", os.path.basename(web))
    errores = []
    pngs = capturar_web(web, destino, errores)
    ev = evaluar_visual(pngs) if pngs else {"medias": {}, "media": None}
    ev["errores_captura"] = errores
    if escribir and ev.get("media") is not None:
        _escribir(REFERENCIA, json.dumps(
            {"fecha": time.strftime("%Y-%m-%d"), "web": os.path.relpath(web, AQUI).replace("\\", "/"),
             "media": ev["media"], "medias": ev["medias"]}, ensure_ascii=False, indent=1))
    return ev


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--referencia", metavar="WEB", help="(re)calcula referencia.json con esta web hecha a mano")
    ap.add_argument("--medir", metavar="WEB", help="evalúa una web sin guardarla como referencia")
    ap.add_argument("--plan", help="archivo .md con el plan (planes/<nombre>.md)")
    ap.add_argument("--modelo", choices=["nemotron", "gpt-oss", "gemini"])
    ap.add_argument("--rondas", type=int, default=3)
    ap.add_argument("--max-peticiones", type=int, default=12)
    a = ap.parse_args()
    if a.referencia or a.medir:
        ev = calcular_referencia(a.referencia or a.medir, escribir=bool(a.referencia))
        resumen = {k: ev.get(k) for k in ("medias", "media", "aprobada", "referencia", "defectos", "vida",
                                          "sin_juzgar", "errores_captura")}
        # Se guarda junto a la web medida: cada medición gasta peticiones de visión y no debe perderse.
        _escribir(os.path.join(a.referencia or a.medir, "evaluacion.json"), json.dumps(resumen, ensure_ascii=False, indent=1))
        print(json.dumps(resumen, ensure_ascii=False, indent=1))
        sys.exit(0)
    if not a.plan or not a.modelo:
        ap.error("--plan y --modelo son obligatorios (salvo con --referencia o --medir)")
    resultado = componer(_leer(a.plan), a.modelo, rondas=a.rondas, max_peticiones=a.max_peticiones)
    print(json.dumps({k: resultado.get(k) for k in ("parada", "entrega", "peticiones", "edicion", "avisos")},
                     ensure_ascii=False, indent=1))
