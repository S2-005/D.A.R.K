"""Pruebas del ensamblador de webs hechas con piezas."""
import json
import os
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)

from ensamblar import ensamblar  # noqa: E402

DIRECCION = {
    "fondo": "#0b0a09", "figura": "#e8d9c0", "acento": "#5ce1e6",
    "letras": {"titular": "Anton", "texto": "Figtree"},
    "radio": 28, "escala": "contenida", "juego": "sereno",
}


class PruebaEnsamblar(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.carpeta = self._tmp.name

    def _web(self, contenido=None, direccion=None):
        web = {
            "titulo": "Web de prueba",
            "direccion": direccion or DIRECCION,
            "bloques": [{"pieza": "_prueba", "contenido": contenido if contenido is not None else
                         {"titular": "Hola", "lista": ["uno", "dos"]}}],
        }
        ruta = os.path.join(self.carpeta, "web.json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(web, f)
        return ruta

    def test_ensambla_pieza_de_prueba(self):
        salida = os.path.join(self.carpeta, "salida")
        indice = ensamblar(self._web(), salida)
        self.assertEqual(indice, os.path.join(salida, "index.html"))
        for nombre in ("index.html", "estilos.css", "pagina.js"):
            self.assertTrue(os.path.isfile(os.path.join(salida, nombre)), nombre)
        with open(indice, encoding="utf-8") as f:
            html = f.read()
        self.assertNotIn("{{", html)
        self.assertIn('data-pieza="_prueba"', html)
        self.assertEqual(html.count("<li "), 2)

    def test_escapa_html_del_contenido(self):
        salida = os.path.join(self.carpeta, "salida")
        indice = ensamblar(self._web({"titular": "<b>x</b>", "lista": ["<i>"]}), salida)
        with open(indice, encoding="utf-8") as f:
            html = f.read()
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)
        self.assertNotIn("<b>x", html)
        self.assertIn("&lt;i&gt;", html)

    def test_falta_contenido_aborta(self):
        with self.assertRaises(ValueError) as c:
            ensamblar(self._web({"titular": "Hola"}), os.path.join(self.carpeta, "salida"))
        self.assertIn("lista", str(c.exception))

    def test_direccion_invalida_aborta(self):
        malo = dict(DIRECCION, fondo="#777777", figura="#888888")
        with self.assertRaises(ValueError) as c:
            ensamblar(self._web(direccion=malo), os.path.join(self.carpeta, "salida"))
        self.assertIn("contraste", str(c.exception))

    def test_pagina_ordena_direccion_vida_piezas(self):
        salida = os.path.join(self.carpeta, "salida")
        ensamblar(self._web(), salida)
        with open(os.path.join(salida, "pagina.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertLess(js.index("DARK.direccion ="), js.index("DARK.vida ="))
        self.assertLess(js.index("DARK.vida ="), js.index('DARK.piezas["_prueba"]'))


if __name__ == "__main__":
    unittest.main()
