"""Solo para desarrollo: arranca el Núcleo y lo reinicia cuando cambia su código.

    .venv\\Scripts\\python tools\\vigilar_nucleo.py

Sustituye a start_nucleo.bat: cierra antes el Núcleo que tengas abierto. La
interfaz no hace falta reiniciarla, Vite la recarga sola. Ctrl+C lo detiene todo.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CODIGO = RAIZ / "dark_python"
PUERTO_PUENTE = 8765
# Ni las pruebas ni lo descargado cambian lo que el Núcleo está ejecutando.
IGNORADAS = {"__pycache__", "tests", "modelos", "plugins"}
INTERVALO = 1.0
CALMA = 4.0  # segundos sin más cambios antes de reiniciar: se editan varios a la vez


def foto(carpeta: Path) -> dict[Path, int]:
    fechas: dict[Path, int] = {}
    for actual, subcarpetas, ficheros in os.walk(carpeta):
        subcarpetas[:] = [s for s in subcarpetas if s not in IGNORADAS]
        for nombre in ficheros:
            if nombre.endswith(".py"):
                ruta = Path(actual, nombre)
                try:
                    fechas[ruta] = ruta.stat().st_mtime_ns
                except OSError:
                    pass  # borrado entre listar y mirar
    return fechas


def roto(rutas: list[Path]) -> str | None:
    """El primer error de sintaxis, para no tumbar un Núcleo que funciona."""
    for ruta in rutas:
        try:
            compile(ruta.read_bytes(), str(ruta), "exec")
        except FileNotFoundError:
            continue
        except (SyntaxError, ValueError) as error:
            return f"{ruta.name}: {error}"
    return None


def detener(proceso: subprocess.Popen) -> None:
    if proceso.poll() is not None:
        return
    # El árbol entero: la voz (Whisper, Piper) son hijos y retienen sus puertos.
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(proceso.pid), "/T", "/F"], capture_output=True
        )
    else:
        proceso.terminate()
    proceso.wait(timeout=30)


def vigilar(carpeta: Path, orden: list[str], entorno: dict[str, str] | None = None) -> None:
    def arrancar() -> subprocess.Popen:
        return subprocess.Popen(orden, cwd=carpeta, env=entorno)

    antes = foto(carpeta)
    proceso = arrancar()
    pendientes: set[Path] = set()
    ultimo_cambio = 0.0
    try:
        while True:
            time.sleep(INTERVALO)
            ahora = foto(carpeta)
            cambiados = {r for r in antes.keys() | ahora.keys() if antes.get(r) != ahora.get(r)}
            antes = ahora
            if cambiados:
                pendientes |= cambiados
                ultimo_cambio = time.monotonic()
                continue
            if not pendientes or time.monotonic() - ultimo_cambio < CALMA:
                continue
            nombres = ", ".join(sorted(r.name for r in pendientes))
            error = roto(sorted(pendientes))
            pendientes.clear()
            if error:
                print(f"\n[vigilante] No reinicio, hay un error en {error}\n", flush=True)
                continue
            print(f"\n[vigilante] Cambió {nombres}: reiniciando el Núcleo\n", flush=True)
            detener(proceso)
            proceso = arrancar()
    except KeyboardInterrupt:
        pass
    finally:
        detener(proceso)


def main() -> int:
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PUERTO_PUENTE)) == 0:
            print("Ya hay un Núcleo abierto: ciérralo y vuelve a ejecutar esto.")
            return 1
    # Lo mismo que start_nucleo.bat.
    entorno = {**os.environ, "DARK_LLM_PROVIDER": "conmutado"}
    vigilar(CODIGO, [sys.executable, "-m", "nucleo.dark_nucleo"], entorno)
    return 0


if __name__ == "__main__":
    sys.exit(main())
