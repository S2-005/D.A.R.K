"""Edición de figuras del kit en segundo plano (fase 3-4 de las figuras editables).

Cuando una estación de un mundo inmersivo pide una figura con «pedido», la v1
(la base sin editar) ya se escribió y ya se ve: este módulo intenta mejorarla
con Nemotron (rol «figura» de `proveedores/llm/remoto.py`) en un hilo aparte,
y solo publica una v2 si el evaluador visual la aprueba. Si todo falla (sin
proveedor, cuota agotada, edición que no cuadra, evaluador que la rechaza) se
queda la v1: nunca es esta mejora la que puede estropear lo que ya se entregó.
"""
import os
import re
import tempfile
import threading
from urllib.request import pathname2url

from especialistas import figuras_kit, revisor_visual
from proveedores.llm.contrato import ChatRequest, sin_razonamiento
from proveedores.llm.fabrica import crear_proveedor_trabajo

PATRON_PARCHE = re.compile(r"<<<BUSCAR\n(.*?)\n===\n?(.*?)\n?>>>REEMPLAZAR", re.S)
MAX_REPARACIONES = 2

SYS_EDITAR = (
    "Eres un programador gráfico experto en Three.js (r170). Recibes un módulo `crearFigura` COMPLETO y de "
    "calidad (con números de línea que NO son parte del código) y un pedido. Debes MODIFICAR el código para "
    "que la figura cumpla el pedido: retocar solo colores o parámetros de la base no basta; reescribe o añade "
    "las capas (funciones, geometrías, shaders) que el pedido exija y conserva lo que ya funciona y lo que el "
    "pedido no toca. CONSERVA LAS CAPAS DE LA BASE: añade o modifica, pero no sustituyas la figura por otra más "
    "simple; el acabado (shaders, ruido, resplandor, partículas) de la base es el listón de calidad.\n"
    "Responde solo con los cambios como bloques de este formato, sin ``` ni explicaciones:\n"
    "<<<BUSCAR\ntexto literal del código actual, SIN números de línea, que aparezca UNA sola vez\n===\n"
    "texto nuevo\n>>>REEMPLAZAR\n"
    "Puedes poner varios bloques (cada BUSCAR debe casar exactamente una vez).\n"
    "Contrato: sin imports ni red; sigue exportando `export function crearFigura({THREE, escena, renderer, "
    "camara, M})` que devuelve `{actualizar(t, dt)}`; la animación depende solo de `t` (nada de Date, "
    "performance.now ni Math.random dentro de actualizar). Figura centrada en el origen, de unas 3 unidades "
    "de radio.")

_AQUI = os.path.dirname(os.path.abspath(__file__))
_VISTA_HTML = os.path.join(_AQUI, "kit", "figuras", "vista.html")


def _numerar(codigo: str) -> str:
    return "\n".join(f"{i + 1:4d}| {l}" for i, l in enumerate(codigo.rstrip("\n").split("\n"))) + "\n"


def _aplicar_parches(codigo: str, texto: str):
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


def _preguntar(proveedor, system: str, user: str) -> str:
    resultado = proveedor.complete(ChatRequest(model="", messages=[
        {"role": "system", "content": system}, {"role": "user", "content": user}]))
    return sin_razonamiento(resultado.content)


def _pedir_edicion(proveedor, base_codigo: str, pedido: str, log) -> "str | None":
    """Una edición (con reparación técnica si `node --check` la rechaza), o None si no cuaja."""
    pedido_usuario = f"Figura base:\n{_numerar(base_codigo)}\nPedido: «{pedido}»"
    codigo = None
    for intento in range(1 + MAX_REPARACIONES):
        try:
            texto = _preguntar(proveedor, SYS_EDITAR, pedido_usuario)
        except Exception as e:
            log(f"[Figuras] edición: el proveedor falló ({e})")
            return None
        nuevo, fallos = _aplicar_parches(codigo or base_codigo, texto)
        if nuevo is None:
            log(f"[Figuras] edición no aplicable: {fallos}")
            pedido_usuario = (f"{pedido_usuario}\n\nTu respuesta anterior no se pudo aplicar (todo o nada): "
                              + "; ".join(fallos) + ". Copia el texto de BUSCAR literal, sin números de línea.")
            continue
        try:
            figuras_kit.envolver_figura(nuevo, "prueba", 1)
            return nuevo
        except ValueError as error_sintaxis:
            log(f"[Figuras] edición con error técnico (intento {intento + 1}): {error_sintaxis}")
            codigo = nuevo
            pedido_usuario = (f"Figura base:\n{_numerar(nuevo)}\nEsto falla al cargar: {error_sintaxis}\n"
                              f"Corrígelo manteniendo el pedido original: «{pedido}».")
    return None


def _juzgar_edicion(ruta_js_candidata: str, base: str, pedido: str, carpeta_tmp: str,
                    session=None, log=print) -> "tuple[bool, list[str]]":
    """(aprobada, hallazgos): juicio visual de una figura editada contra su pedido.

    Degradado (sin Electron, sin modelo de visión): no aprueba, pero no es un
    error — la v1 se queda, como con cualquier edición que no se pudo evaluar.
    """
    if not os.path.isfile(_VISTA_HTML):
        return False, ["no hay página de vista previa para juzgar la figura"]
    url = f"file:{pathname2url(_VISTA_HTML)}?figura={pathname2url(ruta_js_candidata)}&t=2&angulo=35"
    direccion_visual = f"Una figura 3D de la biblioteca de D.A.R.K. (base «{base}»). Se pidió: «{pedido}»."
    criterios = ("La figura debe reflejar el pedido de forma clara y visible (no un cambio cosmético ni solo "
                "de color); debe seguir siendo una escena 3D coherente, sin huecos, formas imposibles ni "
                "geometría rota.")
    resultado = revisor_visual.revisar_url(url, carpeta_tmp, direccion_visual, criterios,
                                           session=session, log=log)
    if not resultado["revisado"]:
        return False, [resultado.get("motivo_sin_revisar") or "no se pudo revisar la figura"]
    return bool(resultado["aprobado"]), resultado["hallazgos"]


def _editar_una(carpeta_kit: str, item: dict, session, log) -> int:
    """Intenta editar una figura; devuelve la versión final publicada (1 si no mejoró)."""
    id_, base, pedido = item["id"], item["base"], item["pedido"]
    proveedor = crear_proveedor_trabajo("figura", session=session, log=log)
    if proveedor is None:
        log(f"[Figuras] {id_}: sin proveedor de «figura» configurado, se queda la base")
        return 1
    base_codigo = figuras_kit.codigo_base(base)
    nuevo = _pedir_edicion(proveedor, base_codigo, pedido, log)
    if nuevo is None:
        log(f"[Figuras] {id_}: la edición no cuajó, se queda la base")
        return 1
    with tempfile.TemporaryDirectory(prefix="dark_figura_juicio_") as carpeta_tmp:
        ruta_candidata = os.path.join(carpeta_tmp, "candidata.js")
        with open(ruta_candidata, "w", encoding="utf-8") as f:
            f.write(figuras_kit.envolver_figura(nuevo, "candidata", 1))
        aprobada, hallazgos = _juzgar_edicion(ruta_candidata, base, pedido, carpeta_tmp, session=session, log=log)
    if not aprobada:
        log(f"[Figuras] {id_}: edición no aprobada ({hallazgos}), se queda la base")
        return 1
    figuras_kit.escribir_figura(carpeta_kit, id_, nuevo, 2)
    log(f"[Figuras] {id_}: v2 publicada ({pedido!r})")
    return 2


def editar_en_segundo_plano(carpeta_kit: str, pedidos: list, log=print, session=None) -> "threading.Thread | None":
    """Lanza un hilo daemon que edita, por orden, cada figura con «pedido» no vacío.

    `pedidos`: [{"id", "base", "pedido"}, ...]. Sin ninguno con texto, no hace nada y
    devuelve None (coste cero). El hilo nunca propaga una excepción: siempre termina
    escribiendo `estado.js` con `terminado=True` para los ids recibidos, pase lo que pase.
    """
    con_pedido = [p for p in pedidos if (p.get("pedido") or "").strip()]
    if not con_pedido:
        return None

    def trabajo():
        versiones = {p["id"]: 1 for p in con_pedido}
        try:
            for item in con_pedido:
                try:
                    versiones[item["id"]] = _editar_una(carpeta_kit, item, session, log)
                except Exception as e:
                    log(f"[Figuras] {item['id']}: fallo inesperado editando ({e}), se queda la base")
        finally:
            figuras_kit.escribir_estado(carpeta_kit, versiones, terminado=True)

    hilo = threading.Thread(target=trabajo, name="dark-figuras-edicion", daemon=True)
    hilo.start()
    return hilo
