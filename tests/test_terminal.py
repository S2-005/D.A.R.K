"""La terminal de D.A.R.K. en Windows (PowerShell) y en Linux (órdenes sin shell).

La lista blanca y la validación son las mismas en los dos sistemas; solo cambia
cómo se escribe la orden. En Linux es una lista de argumentos que se lanza sin
intérprete, así que no hay sintaxis de shell que escapar.
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dark_python"))

from herramientas.externas.terminal import DarkTerminal  # noqa: E402


class PruebasOrdenes(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = os.path.realpath(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def _orden(self, sistema, operacion, args=None):
        return DarkTerminal(raiz_workspace=self.raiz, sistema=sistema)._crear_comando(operacion, args or {})

    def test_el_sistema_por_defecto_es_el_del_equipo(self):
        esperado = "windows" if os.name == "nt" else "linux"
        self.assertEqual(DarkTerminal(raiz_workspace=self.raiz)._sistema, esperado)

    def test_windows_sigue_escribiendo_powershell(self):
        self.assertIn("Get-Process", self._orden("windows", "listar_procesos"))
        self.assertEqual(self._orden("windows", "listar_procesos", {"nombre": "python"}),
                         "Get-Process -Name 'python'")
        self.assertEqual(self._orden("windows", "diagnostico_red"), "Get-NetIPConfiguration")
        orden = self._orden("windows", "crear_directorio", {"ruta": "nueva"})
        self.assertTrue(orden.startswith("New-Item -ItemType Directory -Force -Path '"))
        self.assertEqual(self._orden("windows", "ejecutar_tests", {"tipo": "npm"}), "npm.cmd test")

    def test_linux_son_listas_sin_shell(self):
        casos = {
            ("listar_procesos", ()): ["ps", "-e", "-o", "comm,pid,%cpu,rss", "--sort=-rss"],
            ("diagnostico_red", ()): ["ip", "-brief", "address"],
            ("espacio_disco", ()): ["df", "-h", "-x", "tmpfs", "-x", "devtmpfs"],
            ("ejecutar_tests", (("tipo", "npm"),)): ["npm", "test"],
        }
        for (operacion, args), esperado in casos.items():
            with self.subTest(operacion=operacion):
                self.assertEqual(self._orden("linux", operacion, dict(args)), esperado)
        self.assertEqual(self._orden("linux", "listar_procesos", {"nombre": "python"}),
                         ["ps", "-C", "python", "-o", "comm,pid,%cpu,rss"])
        self.assertEqual(self._orden("linux", "instalar_dependencia", {"gestor": "pip", "paquete": "requests==2.0"}),
                         [sys.executable, "-m", "pip", "install", "--", "requests==2.0"])

    def test_las_rutas_van_tras_doble_guion(self):
        # Una carpeta llamada «-rf» es un nombre, no una opción.
        orden = self._orden("linux", "crear_directorio", {"ruta": "-rf"})
        self.assertEqual(orden[:3], ["mkdir", "-p", "--"])
        self.assertEqual(orden[3], os.path.join(self.raiz, "-rf"))
        orden = self._orden("linux", "listar_directorio", {"ruta": "."})
        self.assertEqual(orden, ["ls", "-1A", "--", self.raiz])

    def test_la_validacion_es_la_misma_en_los_dos(self):
        for sistema in ("windows", "linux"):
            terminal = DarkTerminal(raiz_workspace=self.raiz, sistema=sistema)
            with self.subTest(sistema=sistema):
                with self.assertRaises(ValueError):
                    terminal._crear_comando("listar_procesos", {"nombre": "a b"})
                with self.assertRaises(ValueError):
                    terminal._crear_comando("crear_directorio", {"ruta": os.path.join("..", "fuera")})
                with self.assertRaises(ValueError):
                    terminal._crear_comando("instalar_dependencia", {"gestor": "apt", "paquete": "x"})
                with self.assertRaises(ValueError):
                    terminal._crear_comando("borrar_todo", {})
                r = terminal.ejecutar_operacion("listar_directorio", {"ruta": "a;b"}, "coder")
                self.assertEqual(r["codigo"], "operacion_bloqueada")


class PruebasEjecucionReal(unittest.TestCase):
    """Ejecuta de verdad en el sistema donde corre la prueba."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = os.path.realpath(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.terminal = DarkTerminal(raiz_workspace=self.raiz, resumir_cb=lambda op, rc, log: log)

    def test_listar_y_crear_directorio(self):
        orden = self.terminal._crear_comando("crear_directorio", {"ruta": "nueva"})
        r = self.terminal._ejecutar_comando("crear_directorio", {"ruta": "nueva"}, orden)
        self.assertTrue(r["ok"], r)
        self.assertTrue(os.path.isdir(os.path.join(self.raiz, "nueva")))
        r = self.terminal.ejecutar_operacion("listar_directorio", {"ruta": "."}, "coder")
        self.assertTrue(r["ok"], r)
        self.assertIn("nueva", r["mensaje"])

    def test_un_proceso_que_no_existe_falla(self):
        r = self.terminal.ejecutar_operacion("listar_procesos", {"nombre": "no_existe_dark_42"}, "asistente")
        self.assertFalse(r["ok"])

    @unittest.skipIf(os.name == "nt", "en Windows la lista sale de Select-Object -First 10")
    def test_en_linux_lista_solo_los_diez_primeros(self):
        r = self.terminal.ejecutar_operacion("listar_procesos", {}, "asistente")
        self.assertTrue(r["ok"], r)
        salida = r["mensaje"].split("STDOUT:\n", 1)[1].split("\nSTDERR:", 1)[0]
        self.assertLessEqual(len(salida.splitlines()), 11)
        self.assertIn("COMMAND", salida.splitlines()[0])

    @unittest.skipIf(os.name == "nt", "en Windows lo hace taskkill /T")
    def test_en_linux_matar_el_arbol_mata_tambien_a_los_hijos(self):
        proceso = subprocess.Popen(["sh", "-c", "sleep 30 & echo $!; wait"], stdout=subprocess.PIPE,
                                   text=True, start_new_session=True)
        hijo = int(proceso.stdout.readline())
        DarkTerminal._matar_arbol(proceso)
        proceso.wait(timeout=5)
        for _ in range(50):
            try:
                os.kill(hijo, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            self.fail("el hijo sigue vivo")


if __name__ == "__main__":
    unittest.main()
