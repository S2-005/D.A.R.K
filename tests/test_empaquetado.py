"""El paquete que se publica: de `dark_python` solo viaja lo que está en git."""
import base64
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "installer"))

import assemble_dark_app as ensamblador


class TestElPaqueteSoloLlevaLoVersionado(unittest.TestCase):
    def test_lo_que_no_esta_en_git_no_viaja(self):
        """Un proyecto del coder vive dentro de `dark_python`; el motor de Piper (GPL-3.0) se descarga aparte."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            for relativo in ("nucleo/a.py", "cuarto/index.html", "plugins/piper/motor.py"):
                archivo = repo / "dark_python" / relativo
                archivo.parent.mkdir(parents=True, exist_ok=True)
                archivo.write_text("x", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "add", "dark_python/nucleo/a.py", "dark_python/plugins"], cwd=repo, check=True)
            destino = Path(tmp) / "app"
            origen = repo / "dark_python"
            ensamblador.copy_tree(origen, destino, filter_python_source=True,
                                  solo=ensamblador.codigo_propio(origen))
            copiados = sorted(p.relative_to(destino).as_posix() for p in destino.rglob("*") if p.is_file())
        self.assertEqual(copiados, ["nucleo/a.py"])


class TestElPythonSaleDelPaquetePublicado(unittest.TestCase):
    def test_solo_lo_registrado_y_sin_cambiar_ni_un_byte(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "app" / "python").mkdir(parents=True)
            (base / "app" / "python" / "python.exe").write_bytes(b"a")
            (base / "app" / "python" / "sobra.txt").write_bytes(b"z")
            registrado = {"path": "python/python.exe", "bytes": 1, "sha256": hashlib.sha256(b"a").hexdigest()}
            (base / "candidate-inventory.json").write_text(json.dumps({"filesSha256": [registrado]}), encoding="utf-8")
            self.assertEqual(ensamblador.python_publicado(base), {"python.exe"})
            (base / "app" / "python" / "python.exe").write_bytes(b"b")
            with self.assertRaises(ValueError):
                ensamblador.python_publicado(base)


class TestLosAvisosDeNetSonLosDeLoQueViaja(unittest.TestCase):
    def test_la_version_sale_de_los_ejecutables_publicados(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            config = {"runtimeOptions": {"includedFrameworks": [{"name": "Microsoft.NETCore.App", "version": "10.0.9"}]}}
            (app / "DarkSupervisor.runtimeconfig.json").write_text(json.dumps(config), encoding="utf-8")
            self.assertEqual(ensamblador.version_dotnet(app), "10.0.9")


class TestLosExtrasSalenDelEntorno(unittest.TestCase):
    def test_solo_las_distribuciones_pedidas_y_comprobadas(self):
        """El Python publicado no traía lo de las teles LG: se toma del `.venv`, fiándose solo de su RECORD."""
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "cosa").mkdir()
            (site / "cosa" / "__init__.py").write_bytes(b"x = 1")
            (site / "ajeno.py").write_bytes(b"y = 2")
            info = site / "cosa-1.0.dist-info"
            info.mkdir()
            (info / "METADATA").write_text("Name: cosa\nVersion: 1.0\n", encoding="utf-8")
            huella = base64.urlsafe_b64encode(hashlib.sha256(b"x = 1").digest()).rstrip(b"=").decode()
            (info / "RECORD").write_text(f"cosa/__init__.py,sha256={huella},5\ncosa-1.0.dist-info/RECORD,,\n"
                                         "../../Scripts/cosa.exe,,\ncosa/__pycache__/a.pyc,,\n", encoding="utf-8")
            self.assertEqual(ensamblador.archivos_de_distribuciones(site, ["cosa"]),
                             {"cosa/__init__.py", "cosa-1.0.dist-info/RECORD"})
            (site / "cosa" / "__init__.py").write_bytes(b"x = 2")
            with self.assertRaises(ValueError):
                ensamblador.archivos_de_distribuciones(site, ["cosa"])
            with self.assertRaises(ValueError):
                ensamblador.archivos_de_distribuciones(site, ["falta"])


if __name__ == "__main__":
    unittest.main()
