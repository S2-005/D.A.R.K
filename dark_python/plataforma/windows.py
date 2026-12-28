"""Plataforma Windows: el único sitio del Núcleo que llama a la API de Windows.

Aquí se juntó lo que antes vivía repartido (y en parte copiado) por el Núcleo:
GetLastInputInfo, la ventana al frente con pywin32, SystemParametersInfoW para
el fondo, GlobalMemoryStatusEx, DPAPI y `os.startfile`. Cada import de Windows
es perezoso: este módulo se puede importar en Linux (las pruebas lo hacen) y
solo falla, con la semántica del contrato, si se le pide algo.
"""
from __future__ import annotations

import ctypes
import ntpath
import os

from contratos.plataforma import ErrorPlataforma

# SystemParametersInfoW
_SPI_GETDESKWALLPAPER = 0x0073
_SPI_SETDESKWALLPAPER = 0x0014
_SPIF_GUARDAR_Y_AVISAR = 0x03  # SPIF_UPDATEINIFILE | SPIF_SENDCHANGE

# Prefijo de lo protegido con DPAPI; el registro facial ya se guardaba así.
MARCA_DPAPI = b"DPA1"

# Lo que trae Windows y se abre por su nombre de orden (la shell lo encuentra en System32).
UTILIDADES_SISTEMA = {
    "explorador": "explorer", "explorador de archivos": "explorer",
    "explorer": "explorer",
    "calculadora": "calc", "calc": "calc",
    "bloc de notas": "notepad", "notas": "notepad", "notepad": "notepad",
    "panel de control": "control", "control": "control",
    "administrador de tareas": "taskmgr", "taskmgr": "taskmgr",
}

# Las dos clases con las que el propio Windows dibuja el fondo del escritorio.
_CLASES_DE_ESCRITORIO = ("Progman", "WorkerW")


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("largo", ctypes.c_ulong), ("carga", ctypes.c_ulong),
                ("total", ctypes.c_ulonglong), ("libre", ctypes.c_ulonglong),
                ("totalPag", ctypes.c_ulonglong), ("libPag", ctypes.c_ulonglong),
                ("totalVirt", ctypes.c_ulonglong), ("libVirt", ctypes.c_ulonglong),
                ("extra", ctypes.c_ulonglong)]


class PlataformaWindows:
    nombre = "windows"

    # ------------------------------------------------------------- presencia
    def segundos_sin_entrada(self) -> float | None:
        try:
            info = _LASTINPUTINFO()
            info.cbSize = ctypes.sizeof(_LASTINPUTINFO)
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
                return None
            ahora = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
            # Los ticks son de 32 bits y dan la vuelta cada ~49 días.
            return ((ahora - info.dwTime) & 0xFFFFFFFF) / 1000.0
        except Exception:
            return None

    def app_en_pantalla(self) -> str | None:
        try:
            import psutil
            import win32gui
            import win32process

            hwnd = win32gui.GetForegroundWindow()
            if not hwnd:
                return None
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            return psutil.Process(pid).name().lower()
        except Exception:
            return None

    def pantalla_completa(self) -> bool:
        """La ventana al frente ocupa toda la pantalla y no tiene barra de título
        (juegos, videos). Una ventana solo maximizada no cuenta."""
        try:
            import win32api
            import win32con
            import win32gui

            hwnd = win32gui.GetForegroundWindow()
            if not hwnd or win32gui.GetClassName(hwnd) in _CLASES_DE_ESCRITORIO:
                return False
            izq, arr, der, aba = win32gui.GetWindowRect(hwnd)
            cubre = ((der - izq) >= win32api.GetSystemMetrics(0)
                     and (aba - arr) >= win32api.GetSystemMetrics(1))
            estilo = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
            sin_barra = (estilo & win32con.WS_CAPTION) != win32con.WS_CAPTION
            return cubre and sin_barra
        except Exception:
            return False

    # ---------------------------------------------------------------- acciones
    def abrir(self, ruta: str) -> None:
        """Con la aplicación predeterminada de Windows; lanza OSError si no puede."""
        os.startfile(ruta)  # type: ignore[attr-defined]

    def fondo_actual(self) -> str | None:
        try:
            ruta = ctypes.create_unicode_buffer(32768)
            if ctypes.windll.user32.SystemParametersInfoW(
                    _SPI_GETDESKWALLPAPER, len(ruta), ruta, 0):
                return ruta.value or None
        except Exception:
            pass
        return None

    def discos_fijos(self) -> list[str]:
        try:
            tipo = ctypes.windll.kernel32.GetDriveTypeW
            return [f"{letra}:\\" for letra in "CDEFGHIJKLMNOPQRSTUVWXYZ" if tipo(f"{letra}:\\") == 3]
        except Exception:
            return []

    def fijar_fondo(self, ruta: str) -> bool:
        try:
            return bool(ctypes.windll.user32.SystemParametersInfoW(
                _SPI_SETDESKWALLPAPER, 0, ruta, _SPIF_GUARDAR_Y_AVISAR))
        except Exception:
            return False

    # ------------------------------------------------------------------ equipo
    def memoria_total_bytes(self) -> int | None:
        try:
            estado = _MEMORYSTATUSEX()
            estado.largo = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado)):
                return int(estado.total)
        except Exception:
            pass
        return None

    def python_de_venv(self, venv: str) -> str:
        return os.path.join(venv, "Scripts", "python.exe")

    def ruta_protegida(self, ruta_abs: str) -> bool:
        """Windows, Program Files y ProgramData; sin distinguir mayúsculas."""
        bloqueadas = (os.environ.get("WINDIR", "C:\\Windows"), "C:\\Program Files",
                      "C:\\Program Files (x86)", "C:\\ProgramData")
        # ntpath y no os.path: así la regla es la misma aunque se evalúe en Linux.
        ruta = ntpath.normpath(ruta_abs or "").lower()
        return any(ruta.startswith(ntpath.normpath(b).lower()) for b in bloqueadas)

    # ------------------------------------------------------------- aplicaciones
    def utilidades_sistema(self) -> dict[str, str]:
        return dict(UTILIDADES_SISTEMA)

    def lanzar_utilidad(self, orden: str) -> None:
        import subprocess

        subprocess.Popen(orden, shell=True)

    @staticmethod
    def _carpetas_menu_inicio() -> list[str]:
        return [
            os.path.join(os.environ.get("ProgramData", "C:\\ProgramData"),
                         "Microsoft", "Windows", "Start Menu", "Programs"),
            os.path.join(os.environ.get("APPDATA", ""),
                         "Microsoft", "Windows", "Start Menu", "Programs"),
        ]

    def accesos_de_apps(self) -> list[tuple[str, str]]:
        """Los accesos directos (.lnk) del menú Inicio, de todos y del usuario."""
        import glob

        accesos = []
        for carpeta in self._carpetas_menu_inicio():
            for ruta_lnk in glob.glob(os.path.join(carpeta, "**", "*.lnk"), recursive=True):
                accesos.append((os.path.splitext(os.path.basename(ruta_lnk))[0], ruta_lnk))
        return accesos

    def destino_de_acceso(self, acceso: str) -> str | None:
        """El destino del .lnk (WScript.Shell); None si no se puede leer."""
        try:
            import win32com.client

            atajo = win32com.client.Dispatch("WScript.Shell").CreateShortCut(acceso)
            return atajo.Targetpath or None
        except Exception:
            return None

    def lanzar_app(self, destino: str) -> None:
        os.startfile(destino)  # type: ignore[attr-defined]

    # ----------------------------------------------------------------- secretos
    def proteger(self, datos: bytes) -> bytes:
        return MARCA_DPAPI + _dpapi(datos, True)

    def desproteger(self, datos: bytes) -> bytes:
        if datos[:4] != MARCA_DPAPI:
            raise ErrorPlataforma("Los datos no fueron protegidos con DPAPI en Windows.")
        return _dpapi(datos[4:], False)


def _dpapi(datos: bytes, proteger: bool) -> bytes:
    """CryptProtectData / CryptUnprotectData con ctypes (sin pywin32).

    Los datos quedan ligados al usuario de Windows que los protege.
    """
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    entrada_buffer = ctypes.create_string_buffer(datos, len(datos))
    entrada = Blob(len(datos), ctypes.cast(entrada_buffer, ctypes.POINTER(ctypes.c_char)))
    salida = Blob()
    try:
        crypt32 = ctypes.windll.crypt32
    except AttributeError as error:
        raise ErrorPlataforma("DPAPI solo existe en Windows.") from error
    if proteger:
        ok = crypt32.CryptProtectData(ctypes.byref(entrada), "D.A.R.K registro facial",
                                      None, None, None, 0, ctypes.byref(salida))
    else:
        ok = crypt32.CryptUnprotectData(ctypes.byref(entrada), None, None, None, None, 0,
                                        ctypes.byref(salida))
    if not ok:
        raise ErrorPlataforma("Windows no pudo proteger o abrir los datos (DPAPI).")
    try:
        return ctypes.string_at(salida.pbData, salida.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(salida.pbData)


def reconocedor_voz_espanol() -> bool:
    """¿Hay un reconocedor de voz en español? La misma lista que usa System.Speech."""
    try:
        import winreg

        raiz = r"SOFTWARE\Microsoft\Speech\Recognizers\Tokens"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, raiz) as tokens:
            for i in range(winreg.QueryInfoKey(tokens)[0]):
                try:
                    with winreg.OpenKey(tokens, winreg.EnumKey(tokens, i) + r"\Attributes") as atributos:
                        idiomas = str(winreg.QueryValueEx(atributos, "Language")[0]).split(";")
                    if any(int(codigo, 16) & 0x3FF == 0x0A for codigo in idiomas):  # 0x0A: español, de cualquier país
                        return True
                except (OSError, ValueError):
                    continue
    except (ImportError, OSError):
        pass
    return False
