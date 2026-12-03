"""Última actividad de teclado o mouse, como presencia.

Si el usuario escribe o mueve el mouse con la cabeza girada, está delante
aunque la cámara no le vea la cara: esa actividad cuenta como presencia y
evita el bloqueo. Lo contrario NO vale (lo decidió el usuario): no tocar
nada no prueba que se fue —puede estar leyendo o viendo un video—, así que
la inactividad nunca bloquea por sí sola; manda la cámara.

El dato lo da la plataforma (GetLastInputInfo en Windows, xprintidle en X11).
Si no lo sabe se devuelve 0.0, que equivale a «sin actividad».
"""
from __future__ import annotations

import time

import plataforma


def segundos_sin_entrada() -> float | None:
    """Segundos desde la última tecla o movimiento de mouse; None si no se sabe."""
    return plataforma.actual().segundos_sin_entrada()


def ultima_entrada() -> float:
    """El time.monotonic() de la última actividad, o 0.0 si no se sabe."""
    idle = segundos_sin_entrada()
    if idle is None:
        return 0.0
    return time.monotonic() - idle
