"""Ensamblador de webs hechas con piezas: lee el JSON de una web (dirección + secuencia de
piezas + contenido), copia las piezas y escribe una página que abre con doble clic.

Es el embrión del compositor: en el paso 2 ese JSON y sus ediciones los hará el modelo.
Uso: python ensamblar.py webs/<web>.json salida/<web>
"""
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
NUCLEO = os.path.join(AQUI, "nucleo")
PIEZAS = os.path.join(AQUI, "piezas")
FUENTES_PROPIAS = os.path.join(AQUI, "fuentes")
FUENTES_KIT = os.path.join(os.path.dirname(os.path.dirname(AQUI)), "dark_python",
                           "especialistas", "kit", "fuentes")
TRES = os.path.join(AQUI, "tres", "tres.min.js")
FIGURAS_KIT = os.path.join(os.path.dirname(os.path.dirname(AQUI)), "dark_python", "especialistas", "figuras_kit.py")

_LISTA = re.compile(r"\{\{#([\w-]+)\}\}(.*?)\{\{/\1\}\}", re.DOTALL)
_HUECO = re.compile(r"\{\{([\w.@-]+)\}\}")


def _leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


def _escribir(ruta, texto):
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto)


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


def _renderizar(plantilla, contenido):
    """Sustituye {{clave}} y {{#lista}}…{{/lista}} escapando todo el contenido."""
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
            trozos.append(_HUECO.sub(hueco, m.group(2)))
        return "".join(trozos)

    salida = _LISTA.sub(lista, plantilla)
    return _HUECO.sub(lambda h: html.escape(str(contenido[h.group(1)]))
                      if h.group(1) in contenido and not isinstance(contenido[h.group(1)], (list, dict))
                      else h.group(0), salida)


def _cargar_pieza(nombre):
    carpeta = os.path.join(PIEZAS, nombre)
    if not os.path.isdir(carpeta):
        raise ValueError(f"la pieza «{nombre}» no existe en piezas/")
    meta = json.loads(_leer(os.path.join(carpeta, "pieza.json")))
    return carpeta, meta


def _opciones(meta, contenido, i, nombre):
    """Atributos data-<opción> de la sección: la pieza declara en `opciones` sus variantes («disposicion»,
    «arte»…) con `valores` y `defecto`; el contenido puede elegir una (si no, va la de defecto). Un valor que no
    existe es un error con la lista de los válidos."""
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
    """Bases de figuras que pide un bloque: la pieza declara `figuras_de` con claves del contenido
    («figura») o campos de una lista («paneles.figura»). Los valores vacíos se ignoran."""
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
    spec = importlib.util.spec_from_file_location("figuras_kit_proto", FIGURAS_KIT)
    figuras_kit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(figuras_kit)
    carpeta_kit = os.path.join(salida, "kit")
    versiones = {}
    for base in sorted(set(bases)):
        try:
            codigo = figuras_kit.codigo_base(base)
        except ValueError as e:
            raise ValueError(str(e))
        figuras_kit.escribir_figura(carpeta_kit, base, codigo, 1)
        versiones[base] = 1
    figuras_kit.escribir_estado(carpeta_kit, versiones, True)


ARCHIVOS_PIEZA = ("pieza.html", "pieza.css", "pieza.js")


def _leer_pieza(carpeta, nombre, archivo, editadas):
    """Contenido de un archivo de la pieza: la copia editada (`<editadas>/<pieza>/<archivo>`) si existe."""
    if editadas:
        copia = os.path.join(editadas, nombre, archivo)
        if os.path.isfile(copia):
            return _leer(copia)
    return _leer(os.path.join(carpeta, archivo))


def _declarar_letras(direccion, base_css):
    """@font-face de las letras elegidas que base.css no declara (su lista es fija y le faltaban, p. ej.,
    Space Grotesk y JetBrains Mono, que sí trae el kit: salían en Arial). Un archivo por peso disponible."""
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


def ensamblar(ruta_json, salida, piezas_editadas=None):
    """Escribe la web en `salida` y devuelve la ruta de su index.html.

    `piezas_editadas`: carpeta con copias editadas (`<pieza>/pieza.html|css|js`) que mandan sobre las
    originales, y un `propio.js` opcional con la lógica de la página (se carga al final de pagina.js).
    Escribe además `pagina.mapa.json` con el tramo de líneas de pagina.js que ocupa cada pieza y
    `propio.js`, para localizar en qué archivo falla un error de consola."""
    web = json.loads(_leer(ruta_json))
    direccion = web.get("direccion")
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


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("uso: python ensamblar.py webs/<web>.json salida/<web>")
    try:
        print(ensamblar(sys.argv[1], sys.argv[2]))
    except ValueError as e:
        sys.exit(f"error: {e}")
