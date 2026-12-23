"""Figuras del kit del coder (kit/figuras): catálogo de bases y escritura de las figuras de una web.

Una figura viaja a la web como un script clásico `kit/figuras/<id>.js` que llama
`window.DARK_FIGURA(id, version, function crearFigura(...) {...})`; el gestor de
`kit/figuras/runtime.js` la monta y, mientras el coder la edita, recoge las versiones nuevas
leyendo `kit/figuras/estado.js`. Aquí se leen las bases, se envuelven y se escriben (siempre de
forma atómica: el navegador puede leer el archivo en cualquier momento).
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from typing import List, Mapping

_KIT_FIGURAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kit", "figuras")
_CABECERA = "export function crearFigura("


def catalogo() -> List[dict]:
    """Las bases disponibles: [{nombre, descripcion, capas}]."""
    with open(os.path.join(_KIT_FIGURAS, "catalogo.json"), encoding="utf-8") as f:
        return json.load(f)


def codigo_base(nombre: str) -> str:
    """El código fuente de una base del catálogo (ES module, con `export function crearFigura`)."""
    if nombre not in {b["nombre"] for b in catalogo()}:
        raise ValueError(f"la base «{nombre}» no está en el catálogo de figuras")
    with open(os.path.join(_KIT_FIGURAS, "biblioteca", f"{nombre}.js"), encoding="utf-8") as f:
        return f.read()


def envolver_figura(codigo: str, id: str, version: int) -> str:
    """Convierte `export function crearFigura(...)` en la llamada clásica a `window.DARK_FIGURA`."""
    if codigo.count(_CABECERA) != 1:
        raise ValueError("el código de la figura debe tener una única «export function crearFigura(»")
    if len(re.findall(r"^\s*export\b", codigo, flags=re.M)) != 1:
        raise ValueError("el código de la figura no puede tener más exports que crearFigura")
    envuelto = codigo.replace(_CABECERA, f"window.DARK_FIGURA({json.dumps(id)}, {int(version)}, "
                              "function crearFigura(", 1).rstrip() + ");\n"
    _comprobar_sintaxis(envuelto)
    return envuelto


def _comprobar_sintaxis(codigo: str) -> None:
    """`node --check` sobre el resultado. Sin node no se puede comprobar y se deja pasar."""
    node = shutil.which("node")
    if not node:
        return
    fd, ruta = tempfile.mkstemp(suffix=".js", prefix=".dark_figura_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(codigo)
        r = subprocess.run([node, "--check", ruta], capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            raise ValueError("la figura no es JavaScript válido: " + (r.stderr or "").strip()[:400])
    finally:
        if os.path.exists(ruta):
            os.remove(ruta)


def _escribir_atomico(ruta: str, texto: str) -> None:
    carpeta = os.path.dirname(ruta)
    os.makedirs(carpeta, exist_ok=True)
    fd, temporal = tempfile.mkstemp(prefix=".dark_tmp_", dir=carpeta)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as salida:
            salida.write(texto)
            salida.flush()
            os.fsync(salida.fileno())
        os.replace(temporal, ruta)
    finally:
        if os.path.exists(temporal):
            os.remove(temporal)


def escribir_figura(carpeta_kit: str, id: str, codigo: str, version: int) -> str:
    """Escribe `kit/figuras/<id>.js` con la figura envuelta. Devuelve la ruta."""
    ruta = os.path.join(carpeta_kit, "figuras", f"{id}.js")
    _escribir_atomico(ruta, envolver_figura(codigo, id, version))
    return ruta


def escribir_estado(carpeta_kit: str, versiones: Mapping[str, int], terminado: bool) -> str:
    """Escribe `kit/figuras/estado.js`: lo que la página sondea para saber si hay versiones nuevas."""
    ruta = os.path.join(carpeta_kit, "figuras", "estado.js")
    estado = {"versiones": {str(k): int(v) for k, v in versiones.items()}, "terminado": bool(terminado)}
    _escribir_atomico(ruta, f"window.DARK_FIGURAS_ESTADO({json.dumps(estado)});\n")
    return ruta
