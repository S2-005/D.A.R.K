"""Fábrica de la plataforma: el único lugar que nombra las implementaciones por sistema.

`crear_plataforma()` mira `sys.platform` una sola vez; ningún otro módulo del
Núcleo debería ramificar por sistema operativo para hablar con él (la prueba
`tests/test_plataforma.py` lo vigila por AST). Las pruebas piden una concreta
con `sistema="linux"` o `"windows"`, sin depender del equipo que las corre.
"""
from __future__ import annotations

import sys
from pathlib import Path

from contratos.plataforma import PuertoPlataforma

SISTEMAS = ("windows", "linux")


def sistema_actual() -> str:
    return "windows" if sys.platform == "win32" else "linux"


def crear_plataforma(sistema: str | None = None, **opciones) -> PuertoPlataforma:
    sistema = sistema or sistema_actual()
    if sistema == "windows":
        from plataforma.windows import PlataformaWindows

        return PlataformaWindows()
    if sistema == "linux":
        from plataforma.linux import PlataformaLinux

        return PlataformaLinux(**opciones)
    raise ValueError(f"Sistema desconocido: {sistema!r} (se esperaba uno de {SISTEMAS}).")


def reconocedor_voz_espanol() -> bool:
    """¿Trae el sistema un reconocedor de voz en español? Solo Windows lo trae."""
    if sys.platform != "win32":
        return False
    from plataforma.windows import reconocedor_voz_espanol as en_windows

    return en_windows()


def crear_inicio_automatico(raiz_aplicacion: Path, sistema: str | None = None):
    """El interruptor «Abrir al encender el equipo», o None si esto no es una instalación.

    En una instalación existe el Supervisor junto a la aplicación
    (`DarkSupervisor.exe` en Windows, `DarkSupervisor` en Linux); en desarrollo
    no, y el Centro no ofrece el interruptor.
    """
    sistema = sistema or sistema_actual()
    if sistema == "windows":
        from centro.inicio_windows import InicioWindows

        supervisor = Path(raiz_aplicacion) / "DarkSupervisor.exe"
        return InicioWindows(supervisor) if supervisor.is_file() else None
    from plataforma.linux import InicioLinux

    supervisor = Path(raiz_aplicacion) / "DarkSupervisor"
    return InicioLinux(supervisor) if supervisor.is_file() else None
