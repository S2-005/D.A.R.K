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

    def test_linux_escribe_y_borra_la_entrada_xdg(self):
        supervisor = self.raiz / "DarkSupervisor"
        supervisor.write_bytes(b"\x7fELF")
        inicio = InicioLinux(supervisor, {"XDG_CONFIG_HOME": str(self.config)})
        self.assertTrue(inicio.disponible)
        self.assertFalse(inicio.activo())
        inicio.fijar(True)
        texto = (self.config / "autostart" / "dark.desktop").read_text(encoding="utf-8")
        self.assertIn("[Desktop Entry]", texto)
        self.assertIn(f'Exec="{supervisor}"'.replace("\\", "\\\\"), texto)  # con comillas: hay espacios
        self.assertTrue(inicio.activo())
        inicio.fijar(False)
        self.assertFalse(inicio.activo())
        inicio.fijar(False)  # apagar dos veces no falla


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
