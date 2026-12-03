"""Plataforma: cómo habla D.A.R.K con el sistema operativo (Windows o Linux).

    from plataforma import actual
    actual().abrir(ruta)

`actual()` es la plataforma de este equipo, creada una vez por la fábrica.
"""
from __future__ import annotations

from functools import lru_cache

from contratos.plataforma import PuertoPlataforma
from plataforma.fabrica import crear_inicio_automatico, crear_plataforma, sistema_actual


@lru_cache(maxsize=1)
def actual() -> PuertoPlataforma:
    return crear_plataforma()


__all__ = ["actual", "crear_inicio_automatico", "crear_plataforma", "sistema_actual"]
