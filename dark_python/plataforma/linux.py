"""Plataforma Linux: lo mismo que pide el Núcleo, respondido por un escritorio Linux.

D.A.R.K OS corre sobre Hyprland (Wayland), así que esa es la ruta principal; X11
queda como respaldo para probar en otros escritorios. Todo se pregunta a
programas del sistema (`hyprctl`, `xdotool`, `xprintidle`, `xdg-open`, `swww`,
`gsettings`) por una sola puerta, `ejecutar`, que las pruebas sustituyen. Si un
programa no está instalado la respuesta es la del contrato: None o False.

Lo que todavía no se sabe responder en Wayland:
  * La inactividad: Hyprland la publica por el protocolo `ext-idle-notify`, que
    pide un cliente Wayland propio. Llegará con el «implante» (servicio de
    sentidos); mientras, sin X11 se devuelve None y el Núcleo usa su valor por
    defecto, como ya hacía fuera de Windows.

Los secretos (registro facial) se cifran con Fernet y una clave local del usuario
(`~/.local/share/dark/clave_local`, permisos 600): el equivalente de DPAPI para un
mismo usuario. Pasarla al llavero del sistema (libsecret) es una mejora pendiente.
"""
from __future__ import annotations

import json
import os
import posixpath
import shutil
import subprocess
from pathlib import Path
import shlex
from typing import Any, Callable, Mapping

from contratos.plataforma import ErrorPlataforma

MARCA_FERNET = b"FRN1"

# Carpetas del sistema: D.A.R.K no escribe, borra ni abre nada aquí dentro.
RUTAS_PROTEGIDAS = ("/bin", "/boot", "/dev", "/etc", "/lib", "/lib64", "/opt", "/proc",
                    "/sbin", "/sys", "/usr", "/var/lib")
_NOMBRE_CLAVE = "clave_local"

Ejecutar = Callable[[list[str]], "str | None"]

# Lo que trae el sistema, por categoría freedesktop: en Linux no hay un «notepad»
# fijo, así que «bloc de notas» abre el editor de texto que haya instalado.
UTILIDADES_SISTEMA = {
    "explorador": "categoria:FileManager", "explorador de archivos": "categoria:FileManager",
    "explorer": "categoria:FileManager", "archivos": "categoria:FileManager",
    "calculadora": "categoria:Calculator", "calc": "categoria:Calculator",
    "bloc de notas": "categoria:TextEditor", "notas": "categoria:TextEditor",
    "notepad": "categoria:TextEditor", "editor de texto": "categoria:TextEditor",
    "panel de control": "categoria:Settings", "control": "categoria:Settings",
    "configuración": "categoria:Settings", "ajustes": "categoria:Settings",
    "administrador de tareas": "categoria:Monitor", "taskmgr": "categoria:Monitor",
    "monitor del sistema": "categoria:Monitor",
    "terminal": "categoria:TerminalEmulator",
}
# Códigos de campo de Exec (Desktop Entry Specification) que se quitan: D.A.R.K
# abre la app sin archivos ni URLs.
_CODIGOS_EXEC = {"%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%i", "%k", "%v", "%m"}
# Para Terminal=true: el primer emulador que haya, con la opción que ejecuta una orden.
_TERMINALES = (("kitty", "-e"), ("foot",), ("alacritty", "-e"), ("konsole", "-e"),
               ("gnome-terminal", "--"), ("xterm", "-e"))


def leer_desktop(ruta: str | Path) -> dict[str, str]:
    """Las claves del grupo [Desktop Entry] de un .desktop ({} si no se puede leer)."""
    try:
        texto = Path(ruta).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    claves: dict[str, str] = {}
    dentro = False
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        if linea.startswith("["):
            dentro = linea == "[Desktop Entry]"
            continue
        if dentro and "=" in linea:
            clave, _, valor = linea.partition("=")
            claves.setdefault(clave.strip(), valor.strip())
    return claves


def ejecutar_comando(argumentos: list[str], timeout: float = 3.0) -> str | None:
    """La salida estándar del programa, o None si no está, falla o tarda."""
    if shutil.which(argumentos[0]) is None:
        return None
    try:
        hecho = subprocess.run(argumentos, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return hecho.stdout if hecho.returncode == 0 else None


def nombre_de_proceso(pid: int) -> str | None:
    try:
        return Path(f"/proc/{pid}/comm").read_text(encoding="utf-8").strip().lower() or None
    except OSError:
        return None


def _carpeta_de_datos(entorno: Mapping[str, str]) -> Path:
    base = entorno.get("XDG_DATA_HOME") or os.path.join(entorno.get("HOME") or os.path.expanduser("~"),
                                                         ".local", "share")
    return Path(base) / "dark"


class PlataformaLinux:
    nombre = "linux"

    def __init__(self, ejecutar: Ejecutar | None = None, entorno: Mapping[str, str] | None = None,
                 datos: str | Path | None = None,
                 proceso: Callable[[int], str | None] = nombre_de_proceso,
                 lanzar: Callable[..., Any] | None = None) -> None:
        self._ejecutar = ejecutar or ejecutar_comando
        self._lanzar = lanzar or subprocess.Popen
        self._entorno = os.environ if entorno is None else entorno
        self._datos = Path(datos) if datos else _carpeta_de_datos(self._entorno)
        self._proceso = proceso
        self._fondo: str | None = None

    # ---------------------------------------------------------------- escritorio
    @property
    def _hyprland(self) -> bool:
        return bool(self._entorno.get("HYPRLAND_INSTANCE_SIGNATURE"))

    @property
    def _x11(self) -> bool:
        return bool(self._entorno.get("DISPLAY"))

    def _ventana_hyprland(self) -> dict | None:
        salida = self._ejecutar(["hyprctl", "activewindow", "-j"])
        try:
            ventana = json.loads(salida) if salida else None
        except ValueError:
            return None
        return ventana if isinstance(ventana, dict) and ventana else None

    def _ventana_x11(self) -> str | None:
        salida = self._ejecutar(["xdotool", "getactivewindow"])
        return salida.strip() if salida and salida.strip() else None

    # ------------------------------------------------------------- presencia
    def segundos_sin_entrada(self) -> float | None:
        if not self._x11:
            return None
        salida = self._ejecutar(["xprintidle"])
        try:
            return int(salida.strip()) / 1000.0 if salida else None
        except ValueError:
            return None

    def app_en_pantalla(self) -> str | None:
        pid = None
        if self._hyprland:
            ventana = self._ventana_hyprland()
            pid = ventana.get("pid") if ventana else None
        elif self._x11:
            ventana = self._ventana_x11()
            salida = self._ejecutar(["xdotool", "getwindowpid", ventana]) if ventana else None
            pid = salida.strip() if salida else None
        try:
            pid = int(pid) if pid is not None else None
        except (TypeError, ValueError):
            return None
        return self._proceso(pid) if pid and pid > 0 else None

    def pantalla_completa(self) -> bool:
        if self._hyprland:
            ventana = self._ventana_hyprland()
            # `fullscreen` es 0/1/2 (o booleano en versiones viejas): 1 es
            # «maximizada sin barra» y 2 pantalla completa real; cuentan las dos
            # porque ninguna deja ver el escritorio.
            return bool(ventana and ventana.get("fullscreen"))
        if self._x11:
            ventana = self._ventana_x11()
            salida = self._ejecutar(["xprop", "-id", ventana, "_NET_WM_STATE"]) if ventana else None
            return bool(salida and "_NET_WM_STATE_FULLSCREEN" in salida)
        return False

    # ---------------------------------------------------------------- acciones
    def abrir(self, ruta: str) -> None:
        """Con la aplicación predeterminada (xdg-open); lanza OSError si no puede."""
        if not os.path.exists(ruta):
            raise FileNotFoundError(ruta)
        if shutil.which("xdg-open") is None:
            raise FileNotFoundError("xdg-open no está instalado (paquete xdg-utils).")
        subprocess.Popen(["xdg-open", ruta], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)

    # ------------------------------------------------------------- aplicaciones
    def _carpetas_de_apps(self) -> list[str]:
        """Las carpetas `applications` en orden de precedencia XDG, con Flatpak y Snap."""
        inicio = self._entorno.get("HOME") or os.path.expanduser("~")
        propia = self._entorno.get("XDG_DATA_HOME") or os.path.join(inicio, ".local", "share")
        sistema = [d for d in (self._entorno.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if d]
        extra = [os.path.join(propia, "flatpak", "exports", "share"), "/var/lib/flatpak/exports/share"]
        carpetas = [os.path.join(d, "applications") for d in [propia, *sistema, *extra]]
        carpetas.append("/var/lib/snapd/desktop/applications")
        vistas, unicas = set(), []
        for carpeta in carpetas:
            if carpeta not in vistas:
                vistas.add(carpeta)
                unicas.append(carpeta)
        return unicas

    def _hay_programa(self, nombre: str) -> bool:
        if os.path.isabs(nombre):
            return os.access(nombre, os.X_OK)
        return shutil.which(nombre, path=self._entorno.get("PATH")) is not None

    def _entradas(self) -> list[tuple[str, dict[str, str]]]:
        """[(ruta, claves)] de las apps que se muestran; la primera con un id manda."""
        entradas, ids = [], set()
        for carpeta in self._carpetas_de_apps():
            if not os.path.isdir(carpeta):
                continue
            for raiz, _subcarpetas, archivos in os.walk(carpeta):
                for archivo in sorted(archivos):
                    if not archivo.endswith(".desktop"):
                        continue
                    ruta = os.path.join(raiz, archivo)
                    # El id es la ruta relativa con «/» cambiadas por «-» (spec XDG).
                    ident = os.path.relpath(ruta, carpeta).replace(os.sep, "-")
                    if ident in ids:
                        continue
                    ids.add(ident)
                    claves = leer_desktop(ruta)
                    if (claves.get("Type") != "Application" or not claves.get("Exec")
                            or claves.get("NoDisplay", "").lower() == "true"
                            or claves.get("Hidden", "").lower() == "true"):
                        continue
                    if claves.get("TryExec") and not self._hay_programa(claves["TryExec"]):
                        continue
                    entradas.append((ruta, claves))
        return entradas

    def accesos_de_apps(self) -> list[tuple[str, str]]:
        """Cada app con todos sus nombres: Name, el nombre en español y el genérico."""
        accesos = []
        for ruta, claves in self._entradas():
            nombres = []
            for clave, valor in claves.items():
                base = clave.split("[", 1)[0]
                idioma = clave[len(base):]
                if base in ("Name", "GenericName") and (not idioma or idioma.startswith("[es")):
                    if valor and valor not in nombres:
                        nombres.append(valor)
            accesos.extend((nombre, ruta) for nombre in nombres)
        return accesos

    def destino_de_acceso(self, acceso: str) -> str | None:
        return acceso if os.path.isfile(acceso) else None

    def orden_de_desktop(self, claves: Mapping[str, str]) -> list[str]:
        """La línea Exec convertida en argumentos, sin códigos de campo ni shell."""
        try:
            partes = shlex.split(claves.get("Exec", ""))
        except ValueError as error:
            raise ErrorPlataforma(f"La línea Exec no se puede leer: {error}") from None
        orden = []
        for parte in partes:
            if parte in _CODIGOS_EXEC:
                continue
            if parte == "%c":
                orden.append(claves.get("Name", ""))
                continue
            orden.append(parte.replace("%%", "%"))
        if not orden:
            raise ErrorPlataforma("La app no dice qué ejecutar.")
        if claves.get("Terminal", "").lower() == "true":
            for terminal in _TERMINALES:
                if self._hay_programa(terminal[0]):
                    return [*terminal, *orden]
            raise ErrorPlataforma("La app necesita una terminal y no hay ninguna instalada.")
        return orden

    def _soltar(self, orden: list[str], carpeta: str | None = None) -> None:
        """Lanza y no espera: la app vive aparte de D.A.R.K."""
        self._lanzar(orden, cwd=carpeta or None, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)

    def lanzar_app(self, destino: str) -> None:
        if destino.endswith(".desktop"):
            claves = leer_desktop(destino)
            if not claves:
                raise FileNotFoundError(destino)
            carpeta = claves.get("Path")
            self._soltar(self.orden_de_desktop(claves), carpeta if carpeta and os.path.isdir(carpeta) else None)
            return
        if not self._hay_programa(destino):
            raise FileNotFoundError(destino)
        self._soltar([destino])

    def utilidades_sistema(self) -> dict[str, str]:
        return dict(UTILIDADES_SISTEMA)

    def lanzar_utilidad(self, orden: str) -> None:
        categoria = orden.partition(":")[2] if orden.startswith("categoria:") else ""
        if not categoria:
            raise ErrorPlataforma(f"Utilidad desconocida: {orden}")
        for ruta, claves in self._entradas():
            if categoria in claves.get("Categories", "").split(";"):
                self.lanzar_app(ruta)
                return
        if categoria == "FileManager":  # sin gestor declarado, xdg-open de la carpeta personal
            self.abrir(self._entorno.get("HOME") or os.path.expanduser("~"))
            return
        raise ErrorPlataforma(f"No hay ninguna app instalada de tipo {categoria}.")

    def fondo_actual(self) -> str | None:
        if self._fondo:
            return self._fondo
        salida = self._ejecutar(["swww", "query"])
        if salida and "image:" in salida:
            return salida.split("image:", 1)[1].strip().splitlines()[0].strip() or None
        salida = self._ejecutar(["gsettings", "get", "org.gnome.desktop.background", "picture-uri"])
        if salida:
            uri = salida.strip().strip("'\"")
            return uri[len("file://"):] if uri.startswith("file://") else (uri or None)
        return None

    def fijar_fondo(self, ruta: str) -> bool:
        """swww (D.A.R.K OS), hyprpaper o GNOME: el primero que responda."""
        if not os.path.isfile(ruta):
            return False
        intentos = (
            ["swww", "img", ruta],
            ["hyprctl", "hyprpaper", "reload", f",{ruta}"],
            ["gsettings", "set", "org.gnome.desktop.background", "picture-uri", f"file://{ruta}"],
        )
        for argumentos in intentos:
            if self._ejecutar(argumentos) is not None:
                self._fondo = ruta
                return True
        return False

    # ------------------------------------------------------------------ equipo
    def memoria_total_bytes(self) -> int | None:
        try:
            return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
        except (AttributeError, OSError, ValueError):
            return None

    def python_de_venv(self, venv: str) -> str:
        return os.path.join(venv, "bin", "python")

    def ruta_protegida(self, ruta_abs: str) -> bool:
        """Por componentes, no por prefijo de texto: /etcetera no es /etc."""
        ruta = posixpath.normpath(ruta_abs or "")
        return any(ruta == b or ruta.startswith(b + "/") for b in RUTAS_PROTEGIDAS)

    # ----------------------------------------------------------------- secretos
    def _clave(self) -> bytes:
        from cryptography.fernet import Fernet

        ruta = self._datos / _NOMBRE_CLAVE
        if ruta.is_file():
            return ruta.read_bytes().strip()
        self._datos.mkdir(parents=True, exist_ok=True)
        clave = Fernet.generate_key()
        # O_EXCL: si dos procesos la crean a la vez, gana uno y el otro la lee.
        try:
            descriptor = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            return ruta.read_bytes().strip()
        with os.fdopen(descriptor, "wb") as archivo:
            archivo.write(clave)
        return clave

    def proteger(self, datos: bytes) -> bytes:
        try:
            from cryptography.fernet import Fernet
        except ImportError as error:
            raise ErrorPlataforma("Falta el paquete cryptography para proteger datos.") from error
        return MARCA_FERNET + Fernet(self._clave()).encrypt(datos)

    def desproteger(self, datos: bytes) -> bytes:
        if datos[:4] != MARCA_FERNET:
            raise ErrorPlataforma("Los datos no fueron protegidos por D.A.R.K en Linux.")
        try:
            from cryptography.fernet import Fernet, InvalidToken
        except ImportError as error:
            raise ErrorPlataforma("Falta el paquete cryptography para abrir datos.") from error
        try:
            return Fernet(self._clave()).decrypt(datos[4:])
        except InvalidToken as error:
            raise ErrorPlataforma("La clave local no abre estos datos.") from error


class InicioLinux:
    """«Abrir D.A.R.K. al encender el equipo» en Linux: una entrada de autoarranque XDG.

    Es el gemelo de `centro/inicio_windows.py` (misma forma: `disponible`,
    `activo()`, `fijar()`), solo para este usuario y sin permisos de
    administrador. Hyprland, GNOME y KDE leen `~/.config/autostart/*.desktop`.
    """

    NOMBRE_ARCHIVO = "dark.desktop"

    def __init__(self, supervisor: Path, entorno: Mapping[str, str] | None = None) -> None:
        self.supervisor = Path(supervisor)
        entorno = os.environ if entorno is None else entorno
        base = entorno.get("XDG_CONFIG_HOME") or os.path.join(
            entorno.get("HOME") or os.path.expanduser("~"), ".config")
        self.archivo = Path(base) / "autostart" / self.NOMBRE_ARCHIVO

    @property
    def disponible(self) -> bool:
        return self.supervisor.is_file()

    def activo(self) -> bool:
        try:
            return f"Exec={self._exec()}" in self.archivo.read_text(encoding="utf-8")
        except OSError:
            return False

    def _exec(self) -> str:
        # Comillas dobles según la especificación de Desktop Entry: la ruta puede llevar espacios.
        return '"' + str(self.supervisor).replace("\\", "\\\\").replace('"', '\\"') + '"'

    def fijar(self, activo: bool) -> None:
        if not activo:
            try:
                self.archivo.unlink()
            except FileNotFoundError:
                pass
            return
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        self.archivo.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=D.A.R.K.\n"
            f"Exec={self._exec()}\n"
            "X-GNOME-Autostart-enabled=true\n",
            encoding="utf-8")
