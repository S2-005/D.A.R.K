"""El puente solo admite órdenes de este PC y de nuestra propia interfaz."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "dark_python"))

from modulos.dark_overlay_bridge import host_es_local, origen_permitido


class PruebaOrigenes(unittest.TestCase):
    def test_interfaz_y_clientes_nativos_entran(self):
        for origen in (None, "http://localhost:8080", "http://127.0.0.1:8080"):
            self.assertTrue(origen_permitido(origen), origen)

    def test_otras_webs_no_entran(self):
        for origen in ("https://ejemplo.com", "null", "",
                       "http://localhost:3000", "http://192.168.1.5:8080"):
            self.assertFalse(origen_permitido(origen), origen)

    def test_se_pueden_anadir_origenes(self):
        with mock.patch.dict(os.environ, {"OVERLAY_ORIGENES": "http://localhost:5173/"}):
            self.assertTrue(origen_permitido("http://localhost:5173"))

    def test_host(self):
        self.assertTrue(host_es_local("127.0.0.1:8767"))
        self.assertTrue(host_es_local("localhost:8767"))
        self.assertFalse(host_es_local("ejemplo.com:8767"))
        self.assertFalse(host_es_local(None))


if __name__ == "__main__":
    unittest.main()
