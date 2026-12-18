import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "dark_python"))

from centro import carpetas
from centro.preferencias import Preferencias


class PruebaCarpetas(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        (self.raiz / "Downloads").mkdir()
        (self.raiz / "Documents" / "Exámenes").mkdir(parents=True)
        self.prefs = Preferencias(self.raiz / "preferences.json")
        self.abiertas = []

    def pedir(self, texto):
        return carpetas.atender(texto, self.prefs, self.abiertas.append, self.raiz)

    def test_sin_permiso_no_abre(self):
        self.assertFalse(self.pedir("abre la carpeta descargas")[1])
        self.assertEqual(self.abiertas, [])

    def test_con_permiso_abre(self):
        carpetas.SeccionCarpetas(self.prefs).operar("carpetas_permitir", {"activa": True})
        self.assertTrue(self.pedir("Abre la carpeta de descargas.")[1])
        self.assertTrue(self.pedir("abre mi carpeta examenes")[1])
        self.assertEqual([Path(r).name for r in self.abiertas], ["Downloads", "Exámenes"])

    def test_otras_ordenes_no_se_tocan(self):
        self.assertIsNone(self.pedir("abre spotify"))


if __name__ == "__main__":
    unittest.main()
