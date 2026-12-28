"""Pruebas del kit de piezas del coder (catálogo, validación y ensamblado de webs compuestas)."""
import copy
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DARK_PYTHON = RAIZ / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from especialistas import piezas_kit  # noqa: E402

WEB = {
    "titulo": "Barbería La Zona",
    "direccion": {"fondo": "#0b0a09", "figura": "#e8d9c0", "acento": "#5ce1e6",
                  "letras": {"titular": "Anton", "texto": "Figtree"}, "radio": 28, "escala": "contenida",
                  "juego": "sereno"},
    "bloques": [
        {"pieza": "portada-tipografica", "contenido": {
            "linea_a": "Barbería La Zona", "linea_b": "Corte, barba y calma.",
            "bajada": "Calle Embajadores 41, Madrid. Tres sillas y cita previa."}},
        {"pieza": "cierre", "contenido": {
            "frase": "Tu silla te espera.", "boton": "Reservar turno", "nota": "Embajadores 41"}},
    ],
}


class PruebasCatalogo(unittest.TestCase):
    def test_el_catalogo_lista_las_piezas_del_prototipo(self):
        nombres = {p["nombre"] for p in piezas_kit.catalogo_piezas()}
        self.assertTrue({"portada-tipografica", "portada-objeto", "cifra-viva", "tarjetas-escenario",
                         "cierre"} <= nombres)
        self.assertNotIn("galeria-horizontal", nombres)   # las tarjetas van siempre en vertical

    def test_el_texto_del_catalogo_nombra_cada_pieza_ofrecida(self):
        texto = piezas_kit.texto_catalogo()
        for pieza in piezas_kit.catalogo_piezas():
            self.assertIn(f"- {pieza['nombre']} (", texto)


class PruebasValidacion(unittest.TestCase):
    def test_una_web_correcta_no_tiene_errores(self):
        self.assertEqual(piezas_kit.validar_web(WEB), [])

    def test_validar_web_nombra_la_pieza_inexistente(self):
        web = copy.deepcopy(WEB)
        web["bloques"][0]["pieza"] = "portada-inventada"
        errores = piezas_kit.validar_web(web)
        self.assertTrue(any("portada-inventada" in e and "no existe" in e for e in errores), errores)

    def test_validar_web_nombra_el_campo_que_falta(self):
        web = copy.deepcopy(WEB)
        del web["bloques"][1]["contenido"]["boton"]
        errores = piezas_kit.validar_web(web)
        self.assertTrue(any("boton" in e and "cierre" in e for e in errores), errores)

    def test_una_letra_fuera_del_kit_se_rechaza_con_las_disponibles(self):
        web = copy.deepcopy(WEB)
        web["direccion"]["letras"]["titular"] = "Comic Papyrus"
        errores = piezas_kit.validar_web(web)
        self.assertTrue(any("Comic Papyrus" in e and "Anton" in e for e in errores), errores)

    def test_una_direccion_invalida_se_explica(self):
        web = copy.deepcopy(WEB)
        web["direccion"]["fondo"] = "casi negro"
        self.assertTrue(piezas_kit.validar_web(web))

    def test_lo_que_no_es_una_web_no_lanza(self):
        for basura in (None, [], "texto", {"titulo": "x"}, {"direccion": {}, "bloques": []}):
            self.assertTrue(piezas_kit.validar_web(basura))


class PruebasEnsamblado(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.salida = os.path.join(self.tmp.name, "web")

    def _leer(self, nombre):
        with open(os.path.join(self.salida, nombre), encoding="utf-8") as f:
            return f.read()

    def test_ensambla_los_archivos_de_la_web(self):
        indice = piezas_kit.ensamblar_web(WEB, self.salida)
        self.assertEqual(Path(indice), Path(self.salida) / "index.html")
        for archivo in ("index.html", "estilos.css", "pagina.js", "pagina.mapa.json"):
            self.assertTrue(os.path.isfile(os.path.join(self.salida, archivo)), archivo)

    def test_ensamblar_no_deja_llaves_sin_resolver(self):
        piezas_kit.ensamblar_web(WEB, self.salida)
        self.assertNotIn("{{", self._leer("index.html"))

    def test_ensamblar_escapa_html_del_contenido(self):
        web = copy.deepcopy(WEB)
        web["bloques"][1]["contenido"]["frase"] = "<b>negrita</b>"
        piezas_kit.ensamblar_web(web, self.salida)
        indice = self._leer("index.html")
        self.assertIn("&lt;b&gt;negrita&lt;/b&gt;", indice)
        self.assertNotIn("<b>negrita</b>", indice)

    def test_el_ensamblado_no_usa_recursos_externos(self):
        piezas_kit.ensamblar_web(WEB, self.salida)
        for archivo in ("index.html", "estilos.css"):
            self.assertIsNone(re.search(r"https?://", self._leer(archivo)), archivo)

    def test_una_copia_editada_manda_sobre_la_original_y_propio_js_va_al_final(self):
        editadas = os.path.join(self.tmp.name, "editadas")
        os.makedirs(os.path.join(editadas, "cierre"))
        with open(os.path.join(editadas, "cierre", "pieza.css"), "w", encoding="utf-8") as f:
            f.write(".cierre-editado-ok { color: red; }")
        with open(os.path.join(editadas, "propio.js"), "w", encoding="utf-8") as f:
            f.write("window.__propio_ok = true;")
        piezas_kit.ensamblar_web(WEB, self.salida, piezas_editadas=editadas)
        self.assertIn("cierre-editado-ok", self._leer("estilos.css"))
        self.assertTrue(self._leer("pagina.js").rstrip().endswith("window.__propio_ok = true;"))
        self.assertIn("propio.js", self._leer("pagina.mapa.json"))

    def test_ensamblar_una_pieza_inexistente_lanza_un_error_que_la_nombra(self):
        web = copy.deepcopy(WEB)
        web["bloques"][0]["pieza"] = "no-existe"
        with self.assertRaisesRegex(ValueError, "no-existe"):
            piezas_kit.ensamblar_web(web, self.salida)

    def test_una_opcion_con_valor_invalido_lista_los_validos(self):
        con_opciones = next((p for p in piezas_kit.catalogo_piezas() if p.get("opciones")), None)
        if con_opciones is None:
            self.skipTest("ninguna pieza declara opciones")
        clave, op = next(iter(con_opciones["opciones"].items()))
        contenido = {k: "x" for k in con_opciones["contenido"]}
        contenido[clave] = "valor-que-no-existe"
        web = copy.deepcopy(WEB)
        web["bloques"] = [{"pieza": con_opciones["nombre"], "contenido": contenido}]
        with self.assertRaisesRegex(ValueError, op["valores"][0]):
            piezas_kit.ensamblar_web(web, self.salida)

    def test_copiar_piezas_copia_los_archivos_editables_de_las_elegidas(self):
        destino = os.path.join(self.tmp.name, "copias")
        piezas_kit.copiar_piezas(WEB, destino)
        self.assertEqual(sorted(os.listdir(destino)), ["cierre", "portada-tipografica"])
        self.assertTrue(os.path.isfile(os.path.join(destino, "cierre", "pieza.js")))


class PruebasVariantes(unittest.TestCase):
    def test_repetir_la_combinacion_de_la_web_anterior_es_un_error(self):
        con_opciones = next((p for p in piezas_kit.catalogo_piezas() if p.get("opciones")), None)
        if con_opciones is None:
            self.skipTest("ninguna pieza declara opciones")
        contenido = {k: "x" for k in con_opciones["contenido"]}
        web = {"bloques": [{"pieza": con_opciones["nombre"], "contenido": contenido}]}
        anterior = [{"variantes": piezas_kit.variantes_de(web)}]
        self.assertTrue(piezas_kit.repite_variantes(web, anterior))
        self.assertEqual(piezas_kit.repite_variantes(web, []), [])


class PruebasEnlace(unittest.TestCase):
    def test_solo_pasan_destinos_seguros(self):
        for bueno in ("https://wa.me/573001234567", "tel:+57 300 123 4567", "mailto:a@b.co", "#cita"):
            self.assertEqual(piezas_kit.enlace_seguro(bueno), bueno)
        for malo in ("javascript:alert(1)", "", None, "wa.me/57300", "data:text/html,x"):
            self.assertEqual(piezas_kit.enlace_seguro(malo), "#")

    def test_el_boton_de_cierre_lleva_su_enlace(self):
        cierre = next(p for p in piezas_kit.catalogo_piezas() if p["nombre"] == "cierre")
        contenido = {k: "x" for k in cierre["contenido"]}
        for enlace, esperado in (("https://wa.me/573001234567", 'href="https://wa.me/573001234567"'),
                                 ("javascript:1", 'href="#"')):
            html = piezas_kit._renderizar(piezas_kit._leer(os.path.join(piezas_kit.PIEZAS, "cierre", "pieza.html")),
                                          {**contenido, "enlace": enlace})
            self.assertIn(esperado, html)
            self.assertNotIn("{{", html)


class PruebasTarjetasSinRelleno(unittest.TestCase):
    PLANTILLA = "{{#t}}<a>{{x}}{{?detalle}}<b>{{detalle}}</b>{{/?detalle}}</a>{{/t}}"

    def test_el_boton_y_el_panel_solo_salen_si_hay_detalle(self):
        html = piezas_kit._renderizar(self.PLANTILLA, {"t": [{"x": "1"}, {"x": "2", "detalle": "extra real"}]})
        self.assertEqual(html.count("<b>"), 1)
        self.assertIn("extra real", html)
        self.assertNotIn("{{", html)

    def test_un_detalle_en_blanco_cuenta_como_ausente(self):
        self.assertNotIn("<b>", piezas_kit._renderizar(self.PLANTILLA, {"t": [{"x": "1", "detalle": "  "}]}))

    def test_la_pieza_de_tarjetas_admite_tarjetas_sin_boton_ni_detalle(self):
        html = piezas_kit._renderizar(
            piezas_kit._leer(os.path.join(piezas_kit.PIEZAS, "tarjetas-escenario", "pieza.html")),
            {"tarjetas": [{"etiqueta": "a", "titulo_a": "A", "titulo_b": "B", "texto": "t", "arte": "franjas"}]})
        self.assertNotIn("tarjeta-boton", html)
        self.assertIn('data-arte="franjas"', html)


class PruebasHuecosSinRellenar(unittest.TestCase):
    def test_una_plantilla_editada_con_sintaxis_inventada_no_se_ensambla(self):
        web = {"titulo": "t", "direccion": {"fondo": "#101010", "figura": "#f2f2f2", "acento": "#d32f2f",
                                            "letras": {"titular": "Anton", "texto": "Anton"}, "radio": 4,
                                            "escala": "contenida", "juego": "sereno"},
               "bloques": [{"pieza": "cierre", "contenido": {"frase": "f", "boton": "b", "nota": "n"}}]}
        original = piezas_kit._leer(os.path.join(piezas_kit.PIEZAS, "cierre", "pieza.html"))
        roto = original.replace("{{boton}}", "{{#boton}}{{boton}}{{/boton}}{{^boton}}Pedir{{/boton}}")
        with tempfile.TemporaryDirectory() as tmp:
            editadas = os.path.join(tmp, "ed"); os.makedirs(os.path.join(editadas, "cierre"))
            with open(os.path.join(editadas, "cierre", "pieza.html"), "w", encoding="utf-8") as f:
                f.write(roto)
            with self.assertRaises(ValueError) as e:
                piezas_kit.ensamblar_web(web, os.path.join(tmp, "s"), piezas_editadas=editadas)
            self.assertIn("huecos sin rellenar", str(e.exception))


if __name__ == "__main__":
    unittest.main()
