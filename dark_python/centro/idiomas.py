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

#: Textos que D.A.R.K. dice o enseña, por clave e idioma.
TEXTOS: dict[str, dict[str, str]] = {
    "idioma.titulo": {"es": "Idioma", "en": "Language", "ur": "زبان"},
    "idioma.guia": {
        "es": "Elija en qué idioma quiere que hablemos.",
        "en": "Choose the language you want us to speak.",
        "ur": "وہ زبان منتخب کیجیے جس میں آپ مجھ سے بات کرنا چاہتے ہیں۔",
    },
    "idioma.actual": {
        "es": "Con usted hablo en {nombre}.",
        "en": "I am speaking {nombre} with you.",
        "ur": "میں آپ سے {nombre} میں بات کر رہا ہوں۔",
    },
    "idioma.cambiado": {
        "es": "Listo, a partir de ahora hablo en español.",
        "en": "Done. From now on I will speak English.",
        "ur": "ٹھیک ہے، اب سے میں اردو میں بات کروں گا۔",
    },
}


def texto(clave: str, idioma: str, **datos: Any) -> str:
    return TEXTOS[clave][idioma].format(**datos)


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
