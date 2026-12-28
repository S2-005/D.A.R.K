"""Plataforma Linux: lo mismo que pide el Núcleo, respondido por un escritorio Linux.

D.A.R.K OS corre sobre Hyprland (Wayland), así que esa es la ruta principal; X11
queda como respaldo para probar en otros escritorios. Todo se pregunta a
programas del sistema (`hyprctl`, `xdotool`, `xprintidle`, `xdg-open`, `swww`,
`gsettings`) por una sola puerta, `ejecutar`, que las pruebas sustituyen. Si un
programa no está instalado la respuesta es la del contrato: None o False.

La inactividad en Wayland sale del protocolo `ext-idle-notify-v1` (Hyprland, KDE,
sway, niri): `SensorInactividadWayland` es un cliente Wayland mínimo (pywayland)
en un hilo, que pide «avísame tras 1 s sin entrada» y cuenta desde ahí. En GNOME,
que no publica ese protocolo, responde Mutter por D-Bus (`GetIdletime`). X11
(`xprintidle`) solo cuenta si no hay sesión Wayland: con Xwayland solo vería la
actividad de las apps X.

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
import re
import shlex
import threading
import time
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


class SensorInactividadWayland:
    """Cuánto lleva el usuario sin tocar teclado ni ratón, según el compositor Wayland.

    El protocolo no se consulta: avisa. Se pide un aviso con plazo corto
    (`UMBRAL_MS`); al llegar `idled` se apunta cuándo empezó la quietud (la hora
    menos el plazo) y `resumed` la borra. Así `segundos()` es un contador continuo,
    como GetLastInputInfo en Windows. Con la versión 2 se usa
    `get_input_idle_notification`, que mide solo entrada real (un vídeo que
    mantiene la pantalla encendida no cuenta como actividad), igual que Windows.

    Arranca perezoso en `iniciar()`; si no hay compositor, pywayland o protocolo,
    `segundos()` es None y no se vuelve a intentar hasta `REINTENTO_S` después.
    """

    UMBRAL_MS = 1000
    REINTENTO_S = 30.0

    def __init__(self, pantalla: str | None = None, reloj: Callable[[], float] = time.monotonic) -> None:
        self._pantalla = pantalla
        self._reloj = reloj
        self._lock = threading.Lock()
        self._desde: float | None = None
        self._activo = False
        self._listo = threading.Event()
        self._hilo: threading.Thread | None = None
        self._ultimo_intento: float | None = None
        #: Por qué no funciona (vacío si funciona): para el registro.
        self.motivo = ""
        self.version = 0

    # Lo que el hilo llama al recibir los eventos (y las pruebas, directamente).
    def al_inactivo(self) -> None:
        with self._lock:
            self._desde = self._reloj() - self.UMBRAL_MS / 1000.0

    def al_activo(self) -> None:
        with self._lock:
            self._desde = None

    @property
    def activo(self) -> bool:
        return self._activo

    def segundos(self) -> float | None:
        if not self._activo:
            return None
        with self._lock:
            desde = self._desde
        return 0.0 if desde is None else max(0.0, self._reloj() - desde)

    def iniciar(self, espera: float = 2.0) -> bool:
        """Arranca el hilo una vez (o reintenta tras `REINTENTO_S`); True si escucha."""
        if self._activo:
            return True
        ahora = time.monotonic()
        if self._hilo is not None and self._hilo.is_alive():
            self._listo.wait(espera)
            return self._activo
        if self._ultimo_intento is not None and ahora - self._ultimo_intento < self.REINTENTO_S:
            return False
        self._ultimo_intento = ahora
        self._listo.clear()
        self._hilo = threading.Thread(target=self._escuchar, name="dark-inactividad-wayland", daemon=True)
        self._hilo.start()
        self._listo.wait(espera)
        return self._activo

    def _escuchar(self) -> None:
        try:
            from pywayland.client import Display
            from pywayland.protocol.ext_idle_notify_v1 import ExtIdleNotifierV1
            from pywayland.protocol.wayland import WlSeat
        except ImportError:
            self.motivo = "pywayland no está instalado"
            self._listo.set()
            return
        display = None
        try:
            display = Display(self._pantalla)
            display.connect()
            globales: dict[str, tuple[int, int]] = {}
            registro = display.get_registry()
            def al_global(_registro, nombre, interfaz, version) -> None:  # pywayland exige None
                globales.setdefault(interfaz, (nombre, version))

            registro.dispatcher["global"] = al_global
            display.roundtrip()
            if "ext_idle_notifier_v1" not in globales or "wl_seat" not in globales:
                self.motivo = "el compositor no publica ext-idle-notify-v1"
                return
            nombre, version = globales["ext_idle_notifier_v1"]
            self.version = min(version, ExtIdleNotifierV1.version)
            notificador = registro.bind(nombre, ExtIdleNotifierV1, self.version)
            nombre_asiento, version_asiento = globales["wl_seat"]
            asiento = registro.bind(nombre_asiento, WlSeat, min(version_asiento, WlSeat.version))
            if self.version >= 2:
                aviso = notificador.get_input_idle_notification(self.UMBRAL_MS, asiento)
            else:
                aviso = notificador.get_idle_notification(self.UMBRAL_MS, asiento)
            aviso.dispatcher["idled"] = lambda _a: self.al_inactivo()
            aviso.dispatcher["resumed"] = lambda _a: self.al_activo()
            display.roundtrip()
            self.al_activo()
            self._activo, self.motivo = True, ""
            self._listo.set()
            while display.dispatch(block=True) != -1:
                pass
            self.motivo = "se cerró la conexión con el compositor"
        except Exception as error:  # sin compositor, socket caído…
            self.motivo = f"no pude hablar con el compositor ({type(error).__name__})"
        finally:
            self._activo = False
            self._listo.set()
            if display is not None:
                try:
                    display.disconnect()
                except Exception:
                    pass


_RE_IDLETIME = re.compile(r"uint64\s+(\d+)")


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
                 lanzar: Callable[..., Any] | None = None,
                 sensor_wayland: SensorInactividadWayland | None = None) -> None:
        self._ejecutar = ejecutar or ejecutar_comando
        self._lanzar = lanzar or subprocess.Popen
        self._sensor_wayland = sensor_wayland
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
    @property
    def _wayland(self) -> bool:
        return bool(self._entorno.get("WAYLAND_DISPLAY"))

    @property
    def _gnome(self) -> bool:
        return "gnome" in (self._entorno.get("XDG_CURRENT_DESKTOP") or "").lower()

    def _inactividad_gnome(self) -> float | None:
        salida = self._ejecutar(["gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor",
                                 "--object-path", "/org/gnome/Mutter/IdleMonitor/Core",
                                 "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime"])
        coincide = _RE_IDLETIME.search(salida or "")
        return int(coincide.group(1)) / 1000.0 if coincide else None

    def segundos_sin_entrada(self) -> float | None:
        """Wayland (ext-idle-notify), luego GNOME por D-Bus; X11 solo sin Wayland."""
        if self._wayland:
            if self._sensor_wayland is None:
                self._sensor_wayland = SensorInactividadWayland(self._entorno.get("WAYLAND_DISPLAY"))
            if self._sensor_wayland.iniciar():
                return self._sensor_wayland.segundos()
            return self._inactividad_gnome() if self._gnome else None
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

    def discos_fijos(self) -> list[str]:
        return []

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


def _recargar_systemd() -> None:
    """Avisa al systemd del usuario de que cambiaron sus unidades; sin él no pasa nada."""
    try:
        subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


class InicioLinux:
    """«Abrir D.A.R.K. al encender el equipo» en Linux: un servicio de usuario de systemd.

    Es el gemelo de `centro/inicio_windows.py` (misma forma: `disponible`,
    `activo()`, `fijar()`), solo para este usuario y sin permisos de
    administrador. La unidad arranca el Supervisor cuando empieza la sesión
    gráfica (`graphical-session.target`: GNOME y KDE lo activan solos; en
    Hyprland lo activa uwsm), lo reinicia si cae, deja su registro en journald
    y al detenerse cierra todo lo que el Supervisor lanzó (su cgroup), que es lo
    que en Windows hace el Job Object. Activarla es lo mismo que
    `systemctl --user enable`: la unidad más su enlace en `<objetivo>.wants/`.
    """

    NOMBRE_SERVICIO = "dark.service"
    OBJETIVO = "graphical-session.target"
    #: La entrada XDG que se usaba antes; se retira para no arrancar dos veces.
    AUTOARRANQUE_ANTERIOR = "dark.desktop"

    def __init__(self, supervisor: Path, entorno: Mapping[str, str] | None = None,
                 recargar: Callable[[], None] | None = None) -> None:
        self.supervisor = Path(supervisor)
        entorno = os.environ if entorno is None else entorno
        base = Path(entorno.get("XDG_CONFIG_HOME") or os.path.join(
            entorno.get("HOME") or os.path.expanduser("~"), ".config"))
        carpeta = base / "systemd" / "user"
        self.unidad = carpeta / self.NOMBRE_SERVICIO
        self.enlace = carpeta / f"{self.OBJETIVO}.wants" / self.NOMBRE_SERVICIO
        self._anterior = base / "autostart" / self.AUTOARRANQUE_ANTERIOR
        self._recargar = recargar or _recargar_systemd

    @property
    def disponible(self) -> bool:
        return self.supervisor.is_file()

    def activo(self) -> bool:
        try:
            texto = self.unidad.read_text(encoding="utf-8")
        except OSError:
            return False
        return self.enlace.exists() and f"ExecStart={self._exec_start()}\n" in texto

    def _exec_start(self) -> str:
        # Comillas dobles como en systemd.syntax (la ruta puede llevar espacios); `%` y `$`
        # son especificadores y variables para systemd, así que se doblan.
        ruta = (str(self.supervisor).replace("\\", "\\\\").replace('"', '\\"')
                .replace("%", "%%").replace("$", "$$"))
        return f'"{ruta}"'

    def texto_unidad(self) -> str:
        return (
            "[Unit]\n"
            "Description=D.A.R.K.\n"
            f"PartOf={self.OBJETIVO}\n"
            f"After={self.OBJETIVO}\n"
            # Si cae tres veces en dos minutos, systemd deja de insistir.
            "StartLimitIntervalSec=120\n"
            "StartLimitBurst=3\n"
            "\n"
            "[Service]\n"
            "Type=simple\n"
            f"ExecStart={self._exec_start()}\n"
            # SIGTERM solo al Supervisor, que cierra en orden; lo que quede recibe SIGKILL.
            "KillMode=mixed\n"
            "TimeoutStopSec=20\n"
            "Restart=on-failure\n"
            "RestartSec=5\n"
            "\n"
            "[Install]\n"
            f"WantedBy={self.OBJETIVO}\n")

    def fijar(self, activo: bool) -> None:
        for archivo in ((self._anterior,) if activo else (self.enlace, self.unidad, self._anterior)):
            try:
                archivo.unlink()
            except FileNotFoundError:
                pass
        if activo:
            self.unidad.parent.mkdir(parents=True, exist_ok=True)
            self.unidad.write_text(self.texto_unidad(), encoding="utf-8")
            self.enlace.parent.mkdir(parents=True, exist_ok=True)
            if self.enlace.is_symlink() or self.enlace.exists():
                self.enlace.unlink()
            self.enlace.symlink_to(Path("..") / self.NOMBRE_SERVICIO)
        self._recargar()
