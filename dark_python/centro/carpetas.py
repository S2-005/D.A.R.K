"""Permiso para buscar carpetas y programas, y apertura de carpetas por su nombre.

No se guarda ningún índice: se buscan nombres en la carpeta del usuario en el momento de pedirlo.
"""
from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable

from . import secciones as s

PREFERENCIA = "ajustes.carpetasAutorizadas"
PROFUNDIDAD = 3
_EXCLUIDAS = {"appdata", "node_modules", "__pycache__"}
_ALIAS = {"descargas": "downloads", "documentos": "documents", "fotos": "pictures",
          "imagenes": "pictures", "musica": "music", "videos": "videos", "escritorio": "desktop"}
_RE_ORDEN = re.compile(r"^\W*(?:dark\W+)?(?:abre|abrir|[aá]breme)\s+(?:la |mi )?carpeta\s+(?:de )?(.+?)\W*$",
                       re.IGNORECASE)

GUIA = ("Si me lo permite, busco sus carpetas y programas por su nombre para abrirlos cuando me lo pida. "
        "Solo miro nombres, nunca el contenido.")


def _normal(texto: str) -> str:
    sin = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in sin if not unicodedata.combining(c)).strip()


def buscar(nombre: str, raiz: Path) -> Path | None:
    """La carpeta menos profunda con ese nombre; si no hay exacta, la primera que empiece así."""
    pedido = _normal(nombre)
    if not pedido:
        return None
    exactos = {pedido, _ALIAS.get(pedido, pedido)}
    parecida = None
    nivel = [Path(raiz)]
    for _ in range(PROFUNDIDAD):
        siguiente = []
        for carpeta in nivel:
            try:
                with os.scandir(carpeta) as entradas:
                    hijas = sorted((e for e in entradas if e.is_dir(follow_symlinks=False)),
                                   key=lambda e: e.name.casefold())
            except OSError:
                continue
            for hija in hijas:
                actual = _normal(hija.name)
                if actual.startswith(".") or actual in _EXCLUIDAS:
                    continue
                if actual in exactos:
                    return Path(hija.path)
                if parecida is None and actual.startswith(pedido):
                    parecida = Path(hija.path)
                siguiente.append(Path(hija.path))
        nivel = siguiente
    return parecida


def atender(texto: str, preferencias: Any, abrir: Callable[[str], None],
            raiz: Path | None = None) -> tuple[str, bool] | None:
    """None si no es «abre la carpeta X»; si lo es, (respuesta, se abrió)."""
    orden = _RE_ORDEN.match(texto or "")
    if orden is None:
        return None
    if preferencias is None or preferencias.obtener(PREFERENCIA) is not True:
        return ("Aún no tengo permiso para buscar en sus carpetas. "
                "Puede darlo en el Centro, en Carpetas y programas.", False)
    nombre = orden.group(1)
    ruta = buscar(nombre, raiz or Path.home())
    if ruta is None:
        return (f"No encontré una carpeta llamada {nombre}.", False)
    try:
        abrir(str(ruta))
    except OSError:
        return (f"No pude abrir la carpeta {ruta.name}.", False)
    return (f"Abriendo la carpeta {ruta.name}.", True)


class SeccionCarpetas:
    id = "carpetas"
    titulo = "Carpetas y programas"
    prefijo = "carpetas"
    guia = GUIA

    def __init__(self, preferencias: Any) -> None:
        self._prefs = preferencias

    def bloques(self) -> list[dict]:
        permiso = self._prefs.obtener(PREFERENCIA)
        return [
            s.parrafo(GUIA),
            s.interruptor("Permitir buscar y abrir mis carpetas y programas", permiso is True,
                          "carpetas_permitir",
                          ayuda="Carpetas: hasta tres niveles dentro de su carpeta de usuario."),
            s.acciones(s.accion("No permitir", "carpetas_permitir", {"activa": False})),
        ]

    def operar(self, operacion: str, datos: dict) -> str | None:
        if operacion != "carpetas_permitir":
            return None
        permiso = datos.get("activa") is True
        self._prefs.establecer(PREFERENCIA, permiso)
        return "Permiso concedido." if permiso else "No buscaré en sus carpetas ni programas."

    def limpiar(self) -> None:
        """Sin estado efímero."""
