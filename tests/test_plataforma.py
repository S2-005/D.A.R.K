"""Plataforma: el Núcleo habla con Windows o Linux solo a través de `plataforma/`.

Fase 1 de D.A.R.K OS (dic-2026). La implementación Linux se prueba con un
`ejecutar` falso, así que estas pruebas corren igual en Windows y en Linux.
"""
import ast
import os
import pathlib
import sys
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
DARK_PYTHON = RAIZ / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from contratos import ErrorPlataforma, PuertoPlataforma  # noqa: E402
from plataforma import crear_inicio_automatico, crear_plataforma  # noqa: E402
from plataforma.linux import InicioLinux, PlataformaLinux  # noqa: E402
from plataforma.windows import PlataformaWindows  # noqa: E402


class EjecutarFalso:
    """Responde a cada programa con lo que diga el diccionario; lo demás «no está»."""

    def __init__(self, respuestas):
        self.respuestas = respuestas
        self.llamadas = []

    def __call__(self, argumentos):
        self.llamadas.append(list(argumentos))
        clave = " ".join(argumentos[:2])
        return self.respuestas.get(clave, self.respuestas.get(argumentos[0]))


HYPRLAND = {"HYPRLAND_INSTANCE_SIGNATURE": "abc", "HOME": "/home/dark"}
X11 = {"DISPLAY": ":0", "HOME": "/home/dark"}


class TestFabrica(unittest.TestCase):
    def test_las_dos_implementaciones_cumplen_el_puerto(self):
        self.assertIsInstance(crear_plataforma("windows"), PuertoPlataforma)
        self.assertIsInstance(crear_plataforma("linux"), PuertoPlataforma)

    def test_nombres(self):
        self.assertEqual(crear_plataforma("windows").nombre, "windows")
        self.assertEqual(crear_plataforma("linux").nombre, "linux")

    def test_sistema_desconocido(self):
        with self.assertRaises(ValueError):
            crear_plataforma("macos")

    def test_rutas_protegidas(self):
        linux = PlataformaLinux()
        self.assertTrue(linux.ruta_protegida("/etc/passwd"))
        self.assertTrue(linux.ruta_protegida("/usr"))
        self.assertFalse(linux.ruta_protegida("/etcetera/notas.txt"))  # por componentes
        self.assertFalse(linux.ruta_protegida("/home/dark/Documents/x.txt"))
        windows = PlataformaWindows()
        self.assertTrue(windows.ruta_protegida("C:\\Program Files\\x"))
        self.assertTrue(windows.ruta_protegida("c:\\programdata\\x"))
        self.assertFalse(windows.ruta_protegida("C:\\Users\\samue\\Desktop\\x.txt"))

    def test_python_del_venv(self):
        self.assertEqual(PlataformaWindows().python_de_venv("v"), os.path.join("v", "Scripts", "python.exe"))
        self.assertEqual(PlataformaLinux().python_de_venv("v"), os.path.join("v", "bin", "python"))


class TestLinuxEscritorio(unittest.TestCase):
    def test_app_al_frente_en_hyprland(self):
        ejecutar = EjecutarFalso({"hyprctl activewindow": '{"pid": 4242, "fullscreen": 0}'})
        p = PlataformaLinux(ejecutar, HYPRLAND, proceso=lambda pid: "firefox" if pid == 4242 else None)
        self.assertEqual(p.app_en_pantalla(), "firefox")
        self.assertFalse(p.pantalla_completa())

    def test_pantalla_completa_en_hyprland(self):
        ejecutar = EjecutarFalso({"hyprctl activewindow": '{"pid": 1, "fullscreen": 2}'})
        self.assertTrue(PlataformaLinux(ejecutar, HYPRLAND).pantalla_completa())

    def test_hyprland_sin_ventana(self):
        ejecutar = EjecutarFalso({"hyprctl activewindow": "{}"})
        p = PlataformaLinux(ejecutar, HYPRLAND, proceso=lambda pid: "x")
        self.assertIsNone(p.app_en_pantalla())
        self.assertFalse(p.pantalla_completa())

    def test_x11(self):
        ejecutar = EjecutarFalso({
            "xdotool getactivewindow": "123\n",
            "xdotool getwindowpid": "77\n",
            "xprop": "_NET_WM_STATE(ATOM) = _NET_WM_STATE_FULLSCREEN\n",
            "xprintidle": "2500\n",
        })
        p = PlataformaLinux(ejecutar, X11, proceso=lambda pid: "mpv" if pid == 77 else None)
        self.assertEqual(p.app_en_pantalla(), "mpv")
        self.assertTrue(p.pantalla_completa())
        self.assertEqual(p.segundos_sin_entrada(), 2.5)

    def test_sin_escritorio_no_sabe_y_no_lanza(self):
        p = PlataformaLinux(EjecutarFalso({}), {"HOME": "/home/dark"})
        self.assertIsNone(p.segundos_sin_entrada())
        self.assertIsNone(p.app_en_pantalla())
        self.assertFalse(p.pantalla_completa())

    def test_programa_ausente_responde_none(self):
        p = PlataformaLinux(EjecutarFalso({}), HYPRLAND)
        self.assertIsNone(p.app_en_pantalla())
        self.assertIsNone(p.fondo_actual())

    def test_memoria(self):
        memoria = PlataformaLinux().memoria_total_bytes()
        if os.name == "nt":
            self.assertIsNone(memoria)  # os.sysconf no existe en Windows
        else:
            self.assertGreater(memoria, 0)


class SensorFalso:
    def __init__(self, funciona=True, segundos=7.0):
        self.funciona, self._segundos, self.iniciado = funciona, segundos, 0

    def iniciar(self):
        self.iniciado += 1
        return self.funciona

    def segundos(self):
        return self._segundos if self.funciona else None


class TestInactividadWayland(unittest.TestCase):
    """ext-idle-notify-v1 avisa en vez de responder: el sensor lo vuelve un contador."""

    def test_el_contador_sigue_a_los_avisos(self):
        from plataforma.linux import SensorInactividadWayland
        reloj = [100.0]
        s = SensorInactividadWayland(reloj=lambda: reloj[0])
        self.assertIsNone(s.segundos())  # sin escuchar no se sabe
        s._activo = True
        s.al_activo()
        self.assertEqual(s.segundos(), 0.0)
        s.al_inactivo()  # llega 1 s después de la última entrada
        reloj[0] = 103.0
        self.assertAlmostEqual(s.segundos(), 4.0)
        s.al_activo()
        self.assertEqual(s.segundos(), 0.0)

    def test_en_wayland_manda_el_sensor_y_no_xprintidle(self):
        # Con Xwayland hay DISPLAY, pero xprintidle solo vería las apps X.
        ejecutar = EjecutarFalso({"xprintidle": "99000\n"})
        sensor = SensorFalso(segundos=7.0)
        p = PlataformaLinux(ejecutar, {"WAYLAND_DISPLAY": "wayland-1", "DISPLAY": ":0"}, sensor_wayland=sensor)
        self.assertEqual(p.segundos_sin_entrada(), 7.0)
        self.assertNotIn(["xprintidle"], ejecutar.llamadas)

    def test_gnome_responde_por_dbus(self):
        ejecutar = EjecutarFalso({"gdbus call": "(uint64 4200,)\n"})
        p = PlataformaLinux(ejecutar, {"WAYLAND_DISPLAY": "wayland-0", "XDG_CURRENT_DESKTOP": "ubuntu:GNOME"},
                            sensor_wayland=SensorFalso(funciona=False))
        self.assertEqual(p.segundos_sin_entrada(), 4.2)
        self.assertIn("org.gnome.Mutter.IdleMonitor.GetIdletime", ejecutar.llamadas[0])

    def test_wayland_sin_protocolo_ni_gnome_no_sabe(self):
        ejecutar = EjecutarFalso({"xprintidle": "99000\n", "gdbus call": "(uint64 1,)"})
        p = PlataformaLinux(ejecutar, {"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"},
                            sensor_wayland=SensorFalso(funciona=False))
        self.assertIsNone(p.segundos_sin_entrada())
        self.assertEqual(ejecutar.llamadas, [])

    def test_sin_compositor_dice_por_que_y_no_insiste(self):
        from plataforma.linux import SensorInactividadWayland
        s = SensorInactividadWayland("dark-no-existe-0")
        self.assertFalse(s.iniciar(espera=5))
        self.assertTrue(s.motivo)
        hilo = s._hilo
        self.assertFalse(s.iniciar())  # dentro de REINTENTO_S no se lanza otro hilo
        self.assertIs(s._hilo, hilo)
        self.assertIsNone(s.segundos())


class TestLinuxFondo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.imagen = os.path.join(self.tmp.name, "fondo.png")
        pathlib.Path(self.imagen).write_bytes(b"png")

    def test_usa_swww_primero_y_lo_recuerda(self):
        ejecutar = EjecutarFalso({"swww img": ""})
        p = PlataformaLinux(ejecutar, HYPRLAND)
        self.assertTrue(p.fijar_fondo(self.imagen))
        self.assertEqual(ejecutar.llamadas[0][:2], ["swww", "img"])
        self.assertEqual(p.fondo_actual(), self.imagen)

    def test_cae_a_gnome(self):
        ejecutar = EjecutarFalso({"gsettings set": ""})
        self.assertTrue(PlataformaLinux(ejecutar, X11).fijar_fondo(self.imagen))
        self.assertEqual([a[0] for a in ejecutar.llamadas], ["swww", "hyprctl", "gsettings"])

    def test_sin_ningun_programa(self):
        self.assertFalse(PlataformaLinux(EjecutarFalso({}), X11).fijar_fondo(self.imagen))

    def test_archivo_inexistente(self):
        ejecutar = EjecutarFalso({"swww img": ""})
        self.assertFalse(PlataformaLinux(ejecutar, X11).fijar_fondo(self.imagen + ".no"))
        self.assertEqual(ejecutar.llamadas, [])

    def test_lee_el_fondo_de_swww_y_de_gnome(self):
        swww = EjecutarFalso({"swww query": "eDP-1: 1920x1080, scale: 1, currently displaying: image: /f/a.png\n"})
        self.assertEqual(PlataformaLinux(swww, HYPRLAND).fondo_actual(), "/f/a.png")
        gnome = EjecutarFalso({"gsettings get": "'file:///f/b.jpg'\n"})
        self.assertEqual(PlataformaLinux(gnome, X11).fondo_actual(), "/f/b.jpg")

    def test_abrir_lo_que_no_existe_lanza_oserror(self):
        with self.assertRaises(OSError):
            PlataformaLinux().abrir(self.imagen + ".no")


class TestLinuxSecretos(unittest.TestCase):
    def setUp(self):
        try:
            import cryptography  # noqa: F401
        except ImportError:
            self.skipTest("cryptography no instalado")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = PlataformaLinux(EjecutarFalso({}), {}, datos=self.tmp.name)

    def test_ida_y_vuelta(self):
        protegido = self.p.proteger(b"vector facial")
        self.assertTrue(protegido.startswith(b"FRN1"))
        self.assertNotIn(b"vector facial", protegido)
        self.assertEqual(self.p.desproteger(protegido), b"vector facial")

    def test_la_clave_se_reutiliza_y_es_privada(self):
        protegido = self.p.proteger(b"x")
        otra = PlataformaLinux(EjecutarFalso({}), {}, datos=self.tmp.name)
        self.assertEqual(otra.desproteger(protegido), b"x")
        if os.name != "nt":
            modo = (pathlib.Path(self.tmp.name) / "clave_local").stat().st_mode & 0o777
            self.assertEqual(modo, 0o600)

    def test_rechaza_lo_de_windows_y_lo_ajeno(self):
        with self.assertRaises(ErrorPlataforma):
            self.p.desproteger(b"DPA1" + b"\x00" * 16)
        with tempfile.TemporaryDirectory() as otra_carpeta:
            ajena = PlataformaLinux(EjecutarFalso({}), {}, datos=otra_carpeta).proteger(b"x")
        with self.assertRaises(ErrorPlataforma):
            self.p.desproteger(ajena)

    def test_windows_rechaza_lo_de_linux(self):
        with self.assertRaises(ErrorPlataforma):
            PlataformaWindows().desproteger(b"FRN1abc")


@unittest.skipIf(os.name == "nt", "XDG_DATA_DIRS se separa con «:» y los programas necesitan bit de ejecución")
class TestLinuxApps(unittest.TestCase):
    """Las apps de Linux salen de los .desktop (Desktop Entry Specification)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = pathlib.Path(self._tmp.name)
        self.propia = self.raiz / "home" / ".local" / "share"
        self.sistema = self.raiz / "usr" / "share"
        self.bin = self.raiz / "bin"
        self.bin.mkdir(parents=True)
        self.lanzadas = []
        self.p = PlataformaLinux(
            entorno={"HOME": str(self.raiz / "home"), "XDG_DATA_HOME": str(self.propia),
                     "XDG_DATA_DIRS": str(self.sistema), "PATH": str(self.bin)},
            lanzar=lambda orden, **opciones: self.lanzadas.append((orden, opciones)))

    def _desktop(self, base, nombre, texto):
        ruta = base / "applications" / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("[Desktop Entry]\nType=Application\n" + texto, encoding="utf-8")
        return str(ruta)

    def _programa(self, nombre):
        ruta = self.bin / nombre
        ruta.write_text("#!/bin/sh\n", encoding="utf-8")
        ruta.chmod(0o755)
        return str(ruta)

    def test_nombres_visible_en_espanol_y_generico(self):
        ruta = self._desktop(self.sistema, "org.gnome.Nautilus.desktop",
                             "Name=Files\nName[es]=Archivos\nName[fr]=Fichiers\n"
                             "GenericName[es]=Gestor de archivos\nExec=nautilus --new-window %U\n")
        self.assertEqual(sorted(self.p.accesos_de_apps()),
                         sorted([("Files", ruta), ("Archivos", ruta), ("Gestor de archivos", ruta)]))

    def test_ocultas_rotas_y_sin_programa_no_cuentan(self):
        self._desktop(self.sistema, "oculta.desktop", "Name=Oculta\nExec=x\nNoDisplay=true\n")
        self._desktop(self.sistema, "borrada.desktop", "Name=Borrada\nExec=x\nHidden=true\n")
        self._desktop(self.sistema, "sin-exec.desktop", "Name=SinExec\n")
        self._desktop(self.sistema, "falta.desktop", "Name=Falta\nExec=falta\nTryExec=no-instalado\n")
        enlace = self.sistema / "applications" / "enlace.desktop"
        enlace.write_text("[Desktop Entry]\nType=Link\nName=Enlace\nURL=https://x\n", encoding="utf-8")
        self._programa("si-instalado")
        ruta = self._desktop(self.sistema, "esta.desktop", "Name=Está\nExec=esta\nTryExec=si-instalado\n")
        self.assertEqual(self.p.accesos_de_apps(), [("Está", ruta)])

    def test_la_del_usuario_tapa_a_la_del_sistema(self):
        self._desktop(self.sistema, "firefox.desktop", "Name=Firefox\nExec=firefox\n")
        propia = self._desktop(self.propia, "firefox.desktop", "Name=Firefox\nExec=firefox --perfil yo\n")
        self.assertEqual(self.p.accesos_de_apps(), [("Firefox", propia)])

    def test_exec_sin_codigos_de_campo_ni_shell(self):
        claves = {"Name": "Visor", "Exec": 'visor --titulo "%c" --x 100%% %F %i'}
        self.assertEqual(self.p.orden_de_desktop(claves), ["visor", "--titulo", "Visor", "--x", "100%"])
        with self.assertRaises(ErrorPlataforma):
            self.p.orden_de_desktop({"Exec": 'roto "sin cerrar'})

    def test_lanza_el_desktop_aparte_y_en_su_carpeta(self):
        ruta = self._desktop(self.sistema, "juego.desktop",
                             f"Name=Juego\nExec=juego --pantalla %u\nPath={self.raiz}\n")
        self.assertEqual(self.p.destino_de_acceso(ruta), ruta)
        self.p.lanzar_app(ruta)
        orden, opciones = self.lanzadas[0]
        self.assertEqual(orden, ["juego", "--pantalla"])
        self.assertTrue(opciones["start_new_session"])
        self.assertEqual(opciones["cwd"], str(self.raiz))
        self.assertIsNone(self.p.destino_de_acceso(str(self.raiz / "no-esta.desktop")))

    def test_las_de_terminal_van_dentro_de_una(self):
        self._programa("foot")
        self.assertEqual(self.p.orden_de_desktop({"Exec": "htop", "Terminal": "true"}), ["foot", "htop"])
        sin_terminal = PlataformaLinux(entorno={"PATH": str(self.raiz / "vacio")})
        with self.assertRaises(ErrorPlataforma):
            sin_terminal.orden_de_desktop({"Exec": "htop", "Terminal": "true"})

    def test_utilidades_por_categoria(self):
        utilidades = self.p.utilidades_sistema()
        self.assertEqual(utilidades["bloc de notas"], "categoria:TextEditor")
        self.assertEqual(utilidades["calculadora"], "categoria:Calculator")
        self._desktop(self.sistema, "gedit.desktop",
                      "Name=Editor\nExec=gnome-text-editor %U\nCategories=GNOME;Utility;TextEditor;\n")
        self.p.lanzar_utilidad(utilidades["bloc de notas"])
        self.assertEqual(self.lanzadas[0][0], ["gnome-text-editor"])
        with self.assertRaises(ErrorPlataforma):
            self.p.lanzar_utilidad(utilidades["calculadora"])

    def test_sin_gestor_de_archivos_abre_la_carpeta_personal(self):
        abiertas = []
        self.p.abrir = abiertas.append
        self.p.lanzar_utilidad("categoria:FileManager")
        self.assertEqual(abiertas, [str(self.raiz / "home")])


class TestWindowsApps(unittest.TestCase):
    def test_las_utilidades_de_siempre(self):
        utilidades = PlataformaWindows().utilidades_sistema()
        self.assertEqual(utilidades["bloc de notas"], "notepad")
        self.assertEqual(utilidades["administrador de tareas"], "taskmgr")

    def test_un_acceso_ilegible_no_tiene_destino(self):
        self.assertIsNone(PlataformaWindows().destino_de_acceso(os.path.join("no", "existe.lnk")))


class TestCacheDeAppsPorSistema(unittest.TestCase):
    def test_una_cache_de_otro_sistema_se_descarta(self):
        import json
        from unittest import mock
        from especialistas.especialista_comunicacion import EspecialistaComunicacion
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, "apps.json")
            esp = EspecialistaComunicacion.__new__(EspecialistaComunicacion)
            esp._apps_cache_path = ruta
            esp._cache_lnk, esp._cache_exes = [("App", "/a.desktop")], []
            linux = PlataformaLinux(entorno={})
            with mock.patch("plataforma.actual", return_value=linux):
                esp._guardar_cache_apps()
                self.assertEqual(json.load(open(ruta, encoding="utf-8"))["sistema"], "linux")
                self.assertIsNotNone(esp._leer_cache_apps())
            with mock.patch("plataforma.actual", return_value=PlataformaWindows()):
                self.assertIsNone(esp._leer_cache_apps())


class TestInicioAutomatico(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = pathlib.Path(self.tmp.name) / "D A R K"
        self.raiz.mkdir()
        self.config = pathlib.Path(self.tmp.name) / "config"

    def test_sin_supervisor_no_se_ofrece(self):
        self.assertIsNone(crear_inicio_automatico(self.raiz, sistema="linux"))
        self.assertIsNone(crear_inicio_automatico(self.raiz, sistema="windows"))

    def test_fabrica_elige_por_sistema(self):
        (self.raiz / "DarkSupervisor").write_bytes(b"\x7fELF")
        self.assertIsInstance(crear_inicio_automatico(self.raiz, sistema="linux"), InicioLinux)

    @unittest.skipIf(os.name == "nt", "los enlaces de systemd son simbólicos; Windows pide permiso")
    def test_linux_activa_y_retira_el_servicio_de_usuario(self):
        supervisor = self.raiz / "DarkSupervisor"
        supervisor.write_bytes(b"\x7fELF")
        recargas = []
        inicio = InicioLinux(supervisor, {"XDG_CONFIG_HOME": str(self.config)},
                             recargar=lambda: recargas.append(1))
        self.assertTrue(inicio.disponible)
        self.assertFalse(inicio.activo())
        inicio.fijar(True)
        unidad = self.config / "systemd" / "user" / "dark.service"
        enlace = self.config / "systemd" / "user" / "graphical-session.target.wants" / "dark.service"
        texto = unidad.read_text(encoding="utf-8")
        self.assertIn(f'ExecStart="{supervisor}"\n', texto)  # con comillas: hay espacios
        self.assertIn("KillMode=mixed\n", texto)
        self.assertIn("Restart=on-failure\n", texto)
        self.assertIn("WantedBy=graphical-session.target\n", texto)
        self.assertEqual(os.readlink(enlace), os.path.join("..", "dark.service"))
        self.assertTrue(inicio.activo())
        inicio.fijar(False)
        self.assertFalse(unidad.exists() or enlace.is_symlink())
        self.assertFalse(inicio.activo())
        inicio.fijar(False)  # apagar dos veces no falla
        self.assertEqual(len(recargas), 3)  # systemd se entera de cada cambio

    @unittest.skipIf(os.name == "nt", "los enlaces de systemd son simbólicos; Windows pide permiso")
    def test_linux_retira_la_entrada_xdg_anterior_y_escapa_la_ruta(self):
        supervisor = self.raiz / "50% $HOME" / "DarkSupervisor"
        supervisor.parent.mkdir()
        supervisor.write_bytes(b"\x7fELF")
        anterior = self.config / "autostart" / "dark.desktop"
        anterior.parent.mkdir(parents=True)
        anterior.write_text("[Desktop Entry]\n", encoding="utf-8")
        inicio = InicioLinux(supervisor, {"XDG_CONFIG_HOME": str(self.config)}, recargar=lambda: None)
        inicio.fijar(True)
        self.assertFalse(anterior.exists())  # no arranca dos veces
        texto = inicio.unidad.read_text(encoding="utf-8")
        self.assertIn("50%% $$HOME", texto)  # para systemd, % y $ son especificadores
        self.assertTrue(inicio.activo())


# --------------------------------------------------------------- frontera
#: Módulos de Windows que solo puede importar `plataforma/windows.py`.
MODULOS_DE_WINDOWS = {"winreg", "winsound", "win32api", "win32gui", "win32con",
                      "win32process", "win32com", "pywintypes"}
#: Atributos que delatan una llamada directa a Windows.
ATRIBUTOS_DE_WINDOWS = {"windll", "startfile", "SystemParametersInfoW"}

#: Lo que todavía habla con Windows por su cuenta, con el motivo. Achicar esta
#: lista es parte del camino a D.A.R.K OS; agrandarla tiene que ser a propósito.
EXCEPCIONES = {
    "plataforma/windows.py": "es la implementación de Windows",
    "centro/inicio_windows.py": "autoarranque de Windows; lo elige plataforma/fabrica.py",
    "overlay/escritorio.py": "detecta el fondo de HollOSW, que solo existe en Windows",
    "especialistas/especialista_comunicacion.py":
        "busca apps por accesos .lnk y App Paths; en Linux serán los .desktop (fase 2)",
    "voz/salida_nativa.py": "altavoces con winsound; en Linux la voz sale por Piper/Wyoming",
}
CARPETAS_IGNORADAS = {"__pycache__", "tests", "pruebas", "respaldo", "plugins", "site-packages", "node_modules"}


def _usos_de_windows(archivo):
    arbol = ast.parse(archivo.read_text(encoding="utf-8"))
    usos = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            usos |= {a.name.split(".")[0] for a in nodo.names} & MODULOS_DE_WINDOWS
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            usos |= {nodo.module.split(".")[0]} & MODULOS_DE_WINDOWS
        elif isinstance(nodo, ast.Attribute) and nodo.attr in ATRIBUTOS_DE_WINDOWS:
            usos.add(nodo.attr)
    return usos


class TestFrontera(unittest.TestCase):
    def test_solo_plataforma_habla_con_windows(self):
        infractores = {}
        for archivo in DARK_PYTHON.rglob("*.py"):
            relativa = archivo.relative_to(DARK_PYTHON).as_posix()
            if CARPETAS_IGNORADAS & set(archivo.relative_to(DARK_PYTHON).parts[:-1]):
                continue
            if relativa in EXCEPCIONES or archivo.name.startswith("test_"):
                continue
            try:
                usos = _usos_de_windows(archivo)
            except (SyntaxError, UnicodeDecodeError):
                continue
            if usos:
                infractores[relativa] = sorted(usos)
        self.assertEqual(infractores, {}, "Estos módulos llaman a Windows sin pasar por plataforma/")

    def test_las_excepciones_siguen_existiendo(self):
        for relativa in EXCEPCIONES:
            with self.subTest(relativa=relativa):
                self.assertTrue((DARK_PYTHON / relativa).is_file(), "quita la excepción si el archivo ya no existe")


if __name__ == "__main__":
    unittest.main()
