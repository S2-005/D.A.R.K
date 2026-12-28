"""Idioma de conversación de D.A.R.K.

Este es el único sitio que decide el idioma vigente: lo elegido en el Centro, si no lo que se
eligió al instalar (`setup/idioma.json`) y, si no hay nada, español. Solo stdlib.
"""
from __future__ import annotations

import json
from typing import Any

from . import rutas

IDIOMAS = ("es", "en", "ur")
POR_DEFECTO = "es"
#: Cada idioma se nombra en sí mismo: quien no lee español tiene que reconocer el suyo.
NOMBRES = {"es": "Español", "en": "English", "ur": "اردو"}
_DERECHA_A_IZQUIERDA = frozenset({"ur"})


def es_rtl(idioma: str) -> bool:
    return idioma in _DERECHA_A_IZQUIERDA


def _del_instalador() -> str | None:
    try:
        elegido = json.loads(rutas.ruta_idioma_instalador().read_text(encoding="utf-8-sig"))["idioma"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return elegido if isinstance(elegido, str) and elegido in IDIOMAS else None


def idioma_vigente(preferencias: Any = None) -> str:
    elegido = preferencias.obtener("ajustes.idioma") if preferencias is not None else None
    return elegido if elegido in IDIOMAS else _del_instalador() or POR_DEFECTO
