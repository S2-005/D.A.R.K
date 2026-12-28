"""Contrato del subsistema PLATAFORMA: lo que D.A.R.K pregunta y pide al sistema operativo.

Es la primera pieza del «implante» de D.A.R.K OS: el Núcleo deja de hablar con
Windows directamente y le habla a este puerto, que tiene una implementación por
sistema (`plataforma/windows.py`, `plataforma/linux.py`). La única que decide
cuál se usa es `plataforma/fabrica.py`; los consumidores piden la del equipo con
`plataforma.actual()`.

Las firmas reproducen lo que los consumidores ya usaban (auditoría del
2-dic-2026), con la misma semántica de fallo: una plataforma que no sabe
responder devuelve None/False y nunca lanza, salvo `abrir`, `proteger` y
`desproteger`, que lanzan para que el llamador lo cuente como hasta ahora.

  * segundos_sin_entrada()  acceso/entrada.py y nucleo/memoria/contexto.py
        (GetLastInputInfo). None = no se sabe; cada consumidor conserva
        su valor por defecto.
  * app_en_pantalla()       nucleo/memoria/contexto.py: nombre del proceso
        de la ventana al frente, en minúsculas ('opera.exe', 'firefox').
  * pantalla_completa()     nucleo/memoria/contexto.py: la ventana al frente
        cubre la pantalla sin marco (juego, video).
  * abrir(ruta)             os.startfile en el Núcleo, el ejecutor y el
        especialista de comunicación: «con la app predeterminada».
  * fondo_actual() / fijar_fondo(ruta)  SystemParametersInfoW 0x73/0x14,
        que estaba copiado en tres archivos.
  * memoria_total_bytes()   centro/ollama_local.py (GlobalMemoryStatusEx).
  * proteger(datos) / desproteger(datos)  acceso/biometria.py (DPAPI): el
        registro facial queda ligado al usuario del sistema. El resultado
        lleva un prefijo de 4 bytes que dice con qué se protegió
        (b"DPA1" Windows, b"FRN1" Linux), así que un archivo de otro
        sistema se rechaza con ErrorPlataforma en vez de leerse mal.
  * python_de_venv(venv)    voz/config.py: `Scripts/python.exe` o `bin/python`.
  * ruta_protegida(ruta)    la lista de carpetas del sistema que D.A.R.K no toca
        (Windows, Program Files… o /etc, /usr…), copiada antes en el Núcleo,
        el ejecutor y el especialista de código.

Aplicaciones (especialistas/especialista_comunicacion.py, «abre Discord»):
  * utilidades_sistema()    {alias en español: orden} de lo que trae el propio
        sistema («bloc de notas», «calculadora», «explorador»…).
  * lanzar_utilidad(orden)  la abre; lanza OSError/ErrorPlataforma si no puede.
  * accesos_de_apps()       [(nombre visible, acceso)] de las apps instaladas:
        los .lnk del menú Inicio en Windows, los .desktop en Linux.
  * destino_de_acceso(acceso)  lo que hay que lanzar (el .exe del .lnk, el
        propio .desktop); None si el acceso está roto.
  * lanzar_app(destino)     la abre; lanza OSError/ErrorPlataforma si no puede.

Solo stdlib.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable


class ErrorPlataforma(RuntimeError):
    """La plataforma no puede hacer lo pedido (falta la API o el programa)."""


@runtime_checkable
class PuertoPlataforma(Protocol):
    #: «windows» o «linux»: para mensajes y registros, nunca para ramificar.
    nombre: str

    def segundos_sin_entrada(self) -> float | None: ...

    def app_en_pantalla(self) -> str | None: ...

    def pantalla_completa(self) -> bool: ...

    def abrir(self, ruta: str) -> None: ...

    def fondo_actual(self) -> str | None: ...

    def fijar_fondo(self, ruta: str) -> bool: ...

    def memoria_total_bytes(self) -> int | None: ...

    def proteger(self, datos: bytes) -> bytes: ...

    def desproteger(self, datos: bytes) -> bytes: ...

    def python_de_venv(self, venv: str) -> str: ...

    def ruta_protegida(self, ruta_abs: str) -> bool: ...

    def discos_fijos(self) -> list[str]:
        """Las raíces de los discos del equipo, sin red ni USB: para encontrar un proyecto por su nombre."""
        ...

    def utilidades_sistema(self) -> dict[str, str]: ...

    def lanzar_utilidad(self, orden: str) -> None: ...

    def accesos_de_apps(self) -> list[tuple[str, str]]: ...

    def destino_de_acceso(self, acceso: str) -> str | None: ...

    def lanzar_app(self, destino: str) -> None: ...
