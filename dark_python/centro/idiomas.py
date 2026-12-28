"""Idioma de conversación de D.A.R.K.

Este es el único sitio que decide el idioma vigente. Se guarda en `setup/idioma.json`, que escriben
el instalador y el Centro: manda lo último que se eligió y, si no hay nada, español. Solo stdlib.
"""
from __future__ import annotations

import json
import os
from typing import Any, Callable

from . import rutas
from . import secciones as s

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


def _guardado() -> str | None:
    try:
        elegido = json.loads(rutas.ruta_idioma_instalador().read_text(encoding="utf-8-sig"))["idioma"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return elegido if isinstance(elegido, str) and elegido in IDIOMAS else None


def idioma_vigente() -> str:
    return _guardado() or POR_DEFECTO


def _guardar(idioma: str) -> None:
    ruta = rutas.ruta_idioma_instalador()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    temporal.write_text(json.dumps({"idioma": idioma}), encoding="utf-8")
    os.replace(temporal, ruta)


class SeccionIdioma:
    """Sección «Idioma» del Centro (ver `secciones.SeccionBloques`)."""

    id = "idioma"
    prefijo = "idioma"

    def __init__(self, al_cambiar: Callable[[str], None] = lambda _idioma: None) -> None:
        self._al_cambiar = al_cambiar

    @property
    def titulo(self) -> str:
        return texto("idioma.titulo", idioma_vigente())

    @property
    def guia(self) -> str:
        return texto("idioma.guia", idioma_vigente())

    def bloques(self) -> list[dict[str, Any]]:
        vigente = idioma_vigente()
        return [s.parrafo(texto("idioma.actual", vigente, nombre=NOMBRES[vigente])),
                s.acciones(*(s.accion(NOMBRES[i], "idioma_elegir", {"idioma": i}) for i in IDIOMAS))]

    def operar(self, operacion: str, datos: dict) -> str:
        elegido = datos.get("idioma")
        if operacion != "idioma_elegir" or elegido not in IDIOMAS:
            raise s.ErrorSeccion("No reconozco ese idioma.")
        _guardar(elegido)
        self._al_cambiar(elegido)
        return texto("idioma.cambiado", elegido)

    def limpiar(self) -> None:
        pass
