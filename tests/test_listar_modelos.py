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


ARCHIVO = [{"name": "groq-20b", "model": "openai/gpt-oss-20b",
            "base_url": "https://api.groq.com/openai/v1", "api_key": "clave-del-archivo"}]


class PruebaModelosDelArchivo(unittest.TestCase):
    def crear(self, entradas):
        self.datos = {"bibliotecas.modelosPensamiento": [{"id": "ollama:x", "origen": "ollama"}]}
        prefs = mock.Mock()
        prefs.obtener.side_effect = lambda r, d=None: self.datos.get(r, d)
        prefs.establecer.side_effect = lambda r, v: self.datos.__setitem__(r, v)
        self.sesion = mock.Mock()
        self.sesion.get.return_value = mock.Mock(status_code=200, json=lambda: {"data": [{"id": "a"}]})
        claves = mock.Mock()
        claves.leer.return_value = "clave-guardada-rota"
        return AdaptadorPensamiento(prefs, lambda: claves, lambda: (True, []),
                                    sesion=lambda: self.sesion, archivo=lambda: entradas)

    def test_salen_en_la_biblioteca_sin_guardar_la_clave(self):
        self.crear(ARCHIVO).sincronizar()
        lista = self.datos["bibliotecas.modelosPensamiento"]
        self.assertEqual([r["id"] for r in lista], ["ollama:x", "archivo:groq-20b"])
        self.assertEqual(lista[1]["modelo"], "openai/gpt-oss-20b")
        self.assertNotIn("clave-del-archivo", str(lista))

    def test_lo_que_sale_del_archivo_sale_de_la_biblioteca(self):
        adaptador = self.crear(ARCHIVO)
        adaptador.sincronizar()
        adaptador._archivo = lambda: []
        adaptador.sincronizar()
        self.assertEqual([r["id"] for r in self.datos["bibliotecas.modelosPensamiento"]], ["ollama:x"])

    def test_listar_usa_la_clave_del_archivo(self):
        self.crear(ARCHIVO).listar_modelos({"cuenta": "groq"})
        cabeceras = self.sesion.get.call_args.kwargs["headers"]
        self.assertEqual(cabeceras["Authorization"], "Bearer clave-del-archivo")

    def test_el_candidato_toma_la_clave_del_archivo(self):
        from proveedores.llm import remoto
        from proveedores.llm.cadena import crear_candidato

        recurso = {"id": "archivo:groq-20b", "origen": "nube", "archivo": "groq-20b",
                   "cuenta": "", "modelo": "openai/gpt-oss-20b"}
        with mock.patch.object(remoto, "modelos_del_archivo", lambda: ARCHIVO), \
                mock.patch.object(remoto, "RemotoChatProvider") as proveedor:
            self.assertIsNotNone(crear_candidato(recurso, sesion=None, local_base=None,
                                                 clave_de=lambda c: ""))
        self.assertEqual(proveedor.call_args.kwargs["fijo"]["api_key"], "clave-del-archivo")
