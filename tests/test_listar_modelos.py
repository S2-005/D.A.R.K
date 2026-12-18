import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "dark_python"))

from centro.bibliotecas import ErrorBiblioteca
from centro.pensamiento import AdaptadorPensamiento


class PruebaListar(unittest.TestCase):
    def crear(self, codigo=200):
        self.sesion = mock.Mock()
        self.sesion.get.return_value = mock.Mock(
            status_code=codigo, json=lambda: {"data": [{"id": "b"}, {"id": "a"}]})
        claves = mock.Mock()
        claves.leer.return_value = "clave-guardada"
        return AdaptadorPensamiento(mock.Mock(), lambda: claves, lambda: (True, []),
                                    sesion=lambda: self.sesion)

    def test_lista_con_la_direccion_del_proveedor(self):
        cuenta, modelos = self.crear().listar_modelos({"cuenta": "groq", "base_url": "https://ajena.example"})
        self.assertEqual((cuenta, modelos), ("groq", ["a", "b"]))
        self.assertTrue(self.sesion.get.call_args.args[0].startswith("https://api.groq.com/"))

    def test_clave_rechazada(self):
        with self.assertRaises(ErrorBiblioteca):
            self.crear(401).listar_modelos({"cuenta": "groq"})


if __name__ == "__main__":
    unittest.main()
