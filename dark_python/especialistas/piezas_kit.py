"""Kit de piezas del coder: catálogo, validación y ensamblado de webs compuestas con piezas.

Una web es un JSON {titulo, direccion, bloques:[{pieza, contenido}]}. El ensamblador copia las piezas
(`kit/piezas/piezas/<pieza>/pieza.{html,css,js}`) y escribe una página que abre con doble clic (`file://`),
sin recursos externos. Las figuras 3D que pidan las piezas salen de `figuras_kit`.

Viene del prototipo `prototipos/coder-piezas/` (ensamblar.py y el catálogo de componer.py): aquí el ensamblador
recibe la web ya cargada en un dict y no tiene línea de comandos.
"""
import html
import importlib
import json
import os
import re
import shutil
import subprocess
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(AQUI, "kit", "piezas")
NUCLEO = os.path.join(KIT, "nucleo")
PIEZAS = os.path.join(KIT, "piezas")
FUENTES_PROPIAS = os.path.join(KIT, "fuentes")
FUENTES_KIT = os.path.join(AQUI, "kit", "fuentes")
TRES = os.path.join(KIT, "tres", "tres.min.js")
ARCHIVOS_PIEZA = ("pieza.html", "pieza.css", "pieza.js")

_LISTA = re.compile(r"\{\{#([\w-]+)\}\}(.*?)\{\{/\1\}\}", re.DOTALL)
_HUECO = re.compile(r"\{\{([\w.@-]+)\}\}")


def _leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


def _escribir(ruta, texto):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)


# --------------------------------------------------------------------------
# Catálogo
# --------------------------------------------------------------------------
def catalogo_piezas():
    """Resumen de cada pieza que se ofrece al modelo: las de prueba (`_x`) y las que su `pieza.json` marca con
    «NO usar» (galería horizontal: las tarjetas van siempre en vertical) no se ofrecen."""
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


def fuentes_disponibles():
    nombres = set()
    for carpeta in (FUENTES_KIT, FUENTES_PROPIAS):
        if not os.path.isdir(carpeta):
            continue
        for archivo in os.listdir(carpeta):
            if archivo.endswith(".woff2"):
                nombres.add(re.sub(r"-latin-.*$", "", archivo).replace("-", " ").title().replace("Ibm", "IBM"))
    return sorted(nombres)


def texto_catalogo():
    """El catálogo tal como lo ve el modelo."""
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
    portadas salían en la de defecto."""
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


# --------------------------------------------------------------------------
# Ensamblado
# --------------------------------------------------------------------------
def _errores_direccion(direccion):
    """Valida la dirección con el mismo direccion.js que usará la web (vía node)."""
    guion = ("const d=require(process.argv[1]);let s='';process.stdin.on('data',c=>s+=c)"
             ".on('end',()=>console.log(JSON.stringify(d.validarDireccion(JSON.parse(s)))))")
    try:
        r = subprocess.run(["node", "-e", guion, os.path.join(NUCLEO, "direccion.js")],
                           input=json.dumps(direccion), capture_output=True, text=True,
                           encoding="utf-8", timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"no pude validar la dirección con node: {e}")
    if r.returncode != 0:
        raise ValueError(f"no pude validar la dirección con node: {r.stderr.strip()[-300:]}")
    return json.loads(r.stdout)


_ENLACE_VALIDO = re.compile(r"^(?:https?://[^\s\"'<>]+|tel:\+?[\d ()-]{6,20}|mailto:[^\s\"'<>@]+@[^\s\"'<>]+|#[\w-]*)$")


def enlace_seguro(valor):
    """El destino de un botón: solo http(s), tel:, mailto: o un ancla; cualquier otra cosa (javascript:, vacío) es «#»."""
    valor = str(valor or "").strip()
    return valor if _ENLACE_VALIDO.match(valor) else "#"


# {{?clave}}…{{/?clave}}: el trozo solo sale si el item trae esa clave con texto (botones y paneles opcionales).
_CONDICION = re.compile(r"\{\{\?(\w+)\}\}(.*?)\{\{/\?\1\}\}", re.S)


def _renderizar(plantilla, contenido):
    """Sustituye {{clave}} y {{#lista}}…{{/lista}} escapando todo el contenido."""
    contenido = {**contenido, "enlace": enlace_seguro(contenido.get("enlace"))}
    def lista(m):
        valores = contenido.get(m.group(1), [])
        trozos = []
        for i, item in enumerate(valores):
            def hueco(h, item=item, i=i):
                clave = h.group(1)
                if clave == "@i":
                    return str(i)
                if clave == "." and not isinstance(item, dict):
                    return html.escape(str(item))
                if isinstance(item, dict):   # campo opcional ausente en este item: queda vacío
                    return html.escape(str(item.get(clave, "")))
                return h.group(0)
            cuerpo = _CONDICION.sub(
                lambda c, item=item: c.group(2) if isinstance(item, dict) and str(item.get(c.group(1), "")).strip() else "",
                m.group(2))
            trozos.append(_HUECO.sub(hueco, cuerpo))
        return "".join(trozos)

    salida = _LISTA.sub(lista, plantilla)
    return _HUECO.sub(lambda h: html.escape(str(contenido[h.group(1)]))
                      if h.group(1) in contenido and not isinstance(contenido[h.group(1)], (list, dict))
                      else h.group(0), salida)


def _cargar_pieza(nombre):
    carpeta = os.path.join(PIEZAS, nombre)
    if not os.path.isdir(carpeta):
        raise ValueError(f"la pieza «{nombre}» no existe en piezas/")
    return carpeta, json.loads(_leer(os.path.join(carpeta, "pieza.json")))


def _opciones(meta, contenido, i, nombre):
    """Atributos data-<opción> de la sección: la pieza declara en `opciones` sus variantes con `valores` y
    `defecto`; el contenido puede elegir una. Un valor que no existe es un error con la lista de los válidos."""
    attrs = ""
    for clave, op in meta.get("opciones", {}).items():
        valor = contenido.get(clave, op["defecto"])
        if valor in (None, ""):
            valor = op["defecto"]
        if valor not in op["valores"]:
            raise ValueError(f"al bloque {i} ({nombre}): «{clave}» no puede ser «{valor}»; elige una de: "
                             + ", ".join(op["valores"]))
        attrs += f' data-{clave}="{html.escape(valor)}"'
    return attrs


def _figuras_pedidas(meta, contenido):
    """Bases de figuras que pide un bloque: la pieza declara `figuras_de` con claves del contenido («figura»)
    o campos de una lista («paneles.figura»). Los valores vacíos se ignoran."""
    bases = []
    for ruta in meta.get("figuras_de", []):
        clave, _, campo = ruta.partition(".")
        valor = contenido.get(clave)
        valores = [i.get(campo) for i in valor if isinstance(i, dict)] if campo and isinstance(valor, list) else [valor]
        bases += [v for v in valores if isinstance(v, str) and v]
    return bases


def _escribir_figuras(salida, bases):
    """Escribe kit/figuras/<base>.js (envuelta como la del coder) y estado.js, para el gestor del kit."""
    if not bases:
        return
    figuras_kit = importlib.import_module("especialistas.figuras_kit")
    carpeta_kit = os.path.join(salida, "kit")
    versiones = {}
    for base in sorted(set(bases)):
        figuras_kit.escribir_figura(carpeta_kit, base, figuras_kit.codigo_base(base), 1)   # ValueError si no existe
        versiones[base] = 1
    figuras_kit.escribir_estado(carpeta_kit, versiones, True)


def _leer_pieza(carpeta, nombre, archivo, editadas):
    """Contenido de un archivo de la pieza: la copia editada (`<editadas>/<pieza>/<archivo>`) si existe."""
    if editadas:
        copia = os.path.join(editadas, nombre, archivo)
        if os.path.isfile(copia):
            return _leer(copia)
    return _leer(os.path.join(carpeta, archivo))


def _declarar_letras(direccion, base_css):
    """@font-face de las letras elegidas que base.css no declara (un archivo por peso disponible)."""
    extra = []
    for nombre in set((direccion.get("letras") or {}).values()):
        if f'font-family: "{nombre}"' in base_css:
            continue
        prefijo = nombre.lower().replace(" ", "-") + "-latin-"
        for origen in (FUENTES_PROPIAS, FUENTES_KIT):
            m = [a for a in sorted(os.listdir(origen)) if a.startswith(prefijo) and a.endswith("-normal.woff2")]
            if m:
                for archivo in m:
                    peso = archivo[len(prefijo):].split("-")[0]
                    extra.append(f'@font-face {{ font-family: "{nombre}"; font-weight: {peso}; font-display: swap; '
                                 f'src: url("fuentes/{archivo}") format("woff2"); }}')
                break
    return ("\n" + "\n".join(extra) + "\n") if extra else ""


def ensamblar_web(web, salida, piezas_editadas=None):
    """Escribe la web en `salida` y devuelve la ruta de su index.html.

    `piezas_editadas`: carpeta con copias editadas (`<pieza>/pieza.html|css|js`) que mandan sobre las originales,
    y un `propio.js` opcional con la lógica de la página (se carga al final de pagina.js). Escribe además
    `pagina.mapa.json` con el tramo de líneas de pagina.js que ocupa cada pieza y `propio.js`, para localizar en
    qué archivo falla un error de consola. Lanza ValueError con el motivo en español si la web no es válida."""
    direccion = web.get("direccion")
    if not isinstance(direccion, dict):
        raise ValueError("falta «direccion» (objeto con fondo, figura, letras, radio, escala, juego)")
    errores = _errores_direccion(direccion)
    if errores:
        raise ValueError("dirección de arte inválida: " + "; ".join(errores))

    bloques_html, css, js_piezas, usadas, necesita_3d, figuras = [], [_leer(os.path.join(NUCLEO, "base.css"))], [], {}, False, []
    for i, bloque in enumerate(web.get("bloques", [])):
        nombre = bloque["pieza"]
        carpeta, meta = _cargar_pieza(nombre)
        contenido = bloque.get("contenido", {})
        faltan = [k for k in meta.get("contenido", {}) if k not in contenido]
        if faltan:
            raise ValueError(f"al bloque {i} ({nombre}) le falta contenido: " + ", ".join(faltan))
        cuerpo = _renderizar(_leer_pieza(carpeta, nombre, "pieza.html", piezas_editadas), contenido)
        sobran = sorted(set(re.findall(r"\{\{[^}]*\}\}|\{\{|\}\}", cuerpo)))
        if sobran:   # un hueco que la plantilla no sabe rellenar saldría escrito tal cual en la página
            raise ValueError(f"el HTML de la pieza «{nombre}» deja huecos sin rellenar ({', '.join(sobran[:4])}): la plantilla "
                             "solo admite {{clave}}, {{#lista}}…{{/lista}} y {{?clave}}…{{/?clave}} (sin {{^…}} ni otras formas)")
        bloques_html.append(f'<section data-pieza="{nombre}" data-bloque="{i}"{_opciones(meta, contenido, i, nombre)}>'
                            f'\n{cuerpo}\n</section>')
        pedidas = _figuras_pedidas(meta, contenido)
        figuras += pedidas
        necesita_3d = necesita_3d or bool(pedidas)   # una pieza con figuras opcionales solo trae three si las usa
        if nombre not in usadas:  # el CSS y el JS de cada pieza van una sola vez
            usadas[nombre] = carpeta
            css.append(_leer_pieza(carpeta, nombre, "pieza.css", piezas_editadas))
            js_piezas.append((f"piezas/{nombre}/pieza.js", _leer_pieza(carpeta, nombre, "pieza.js", piezas_editadas)))
            necesita_3d = necesita_3d or bool(meta.get("necesita_3d"))

    css[0] += _declarar_letras(direccion, css[0])
    os.makedirs(salida, exist_ok=True)
    estilos = "\n".join(css)
    _escribir(os.path.join(salida, "estilos.css"), estilos)

    partes_js = [_leer(os.path.join(NUCLEO, "direccion.js")), _leer(os.path.join(NUCLEO, "vida.js"))]
    if necesita_3d:
        if not os.path.isfile(TRES):
            raise ValueError("una pieza necesita 3D y falta tres/tres.min.js")
        partes_js.append(_leer(TRES))
    partes_js.append("DARK.piezas = DARK.piezas || {};")
    nombres = [None] * len(partes_js)
    for archivo, codigo in js_piezas:
        partes_js.append(codigo)
        nombres.append(archivo)
    partes_js.append(
        "(function () {\n"
        f"  var DIRECCION = {json.dumps(direccion, ensure_ascii=False)};\n"
        "  DARK.direccion.aplicarDireccion(DIRECCION);\n"
        "  DARK.vida.preparar(DIRECCION.juego);\n"
        "  Array.prototype.forEach.call(document.querySelectorAll('[data-pieza]'), function (raiz) {\n"
        "    var p = DARK.piezas[raiz.getAttribute('data-pieza')];\n"
        "    if (p && p.iniciar) p.iniciar(raiz, DIRECCION);\n"
        "  });\n"
        "  DARK.vida.iniciar(DIRECCION.juego);\n"
        "})();\n")
    nombres.append(None)
    propio = os.path.join(piezas_editadas, "propio.js") if piezas_editadas else None
    if propio and os.path.isfile(propio) and _leer(propio).strip():
        # Después de iniciar las piezas: puede usar DARK.vida y DARK.piezas ya preparados.
        partes_js.append(_leer(propio))
        nombres.append("propio.js")
    mapa, previas = [], ""
    for nombre_archivo, parte in zip(nombres, partes_js):
        desde = previas.count("\n") + 1
        if nombre_archivo:
            mapa.append({"archivo": nombre_archivo, "desde": desde, "hasta": desde + parte.count("\n")})
        previas += parte + "\n;\n"
    _escribir(os.path.join(salida, "pagina.js"), "\n;\n".join(partes_js))
    _escribir(os.path.join(salida, "pagina.mapa.json"), json.dumps(mapa, indent=1))

    # Solo viajan las fuentes que el CSS usa; las propias (Anton) mandan sobre las del kit.
    destino_fuentes = os.path.join(salida, "fuentes")
    os.makedirs(destino_fuentes, exist_ok=True)
    for origen in (FUENTES_KIT, FUENTES_PROPIAS):
        for archivo in os.listdir(origen):
            if archivo.endswith((".woff2", ".txt")) and (archivo in estilos or archivo.endswith(".txt")):
                shutil.copy2(os.path.join(origen, archivo), destino_fuentes)
    _escribir_figuras(salida, figuras)
    os.makedirs(os.path.join(salida, "arte"), exist_ok=True)
    for carpeta in usadas.values():
        arte = os.path.join(carpeta, "arte")
        if os.path.isdir(arte):
            shutil.copytree(arte, os.path.join(salida, "arte"), dirs_exist_ok=True)

    pagina = _leer(os.path.join(NUCLEO, "base.html"))
    pagina = pagina.replace("{{titulo}}", html.escape(web.get("titulo", "Web")))
    pagina = pagina.replace("{{bloques}}", "\n".join(bloques_html))
    indice = os.path.join(salida, "index.html")
    _escribir(indice, pagina)
    return indice


# --------------------------------------------------------------------------
# Validación
# --------------------------------------------------------------------------
def validar_web(web, ofrecidas=None):
    """Errores en español de un JSON de web (lista vacía = válida): estructura, letras, piezas que existen,
    campos de contenido que faltan y, por último, lo que objete el propio ensamblador (dirección de arte, figuras)."""
    if not isinstance(web, dict):
        return ["la respuesta no es un objeto JSON con «titulo», «direccion» y «bloques»"]
    ofrecidas = {p["nombre"]: p for p in (ofrecidas or catalogo_piezas())}
    bloques = web.get("bloques")
    if not isinstance(web.get("direccion"), dict):
        return ["falta «direccion» (objeto con fondo, figura, letras, radio, escala, juego)"]
    if not isinstance(bloques, list) or not bloques:
        return ["«bloques» debe ser una lista con al menos una pieza"]
    errores = []
    # Una letra que no está en el kit sale en la de reserva del navegador (Arial).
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
        try:
            ensamblar_web(web, os.path.join(tmp, "salida"))
        except (ValueError, KeyError) as e:
            errores.append(str(e))
    return errores
