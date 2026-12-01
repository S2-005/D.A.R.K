"""El trato: cómo llama D.A.R.K. a la persona (nucleo/identidades/trato.py)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dark_python"))

from nucleo.identidades import trato as t  # noqa: E402


class PruebaAplicarTrato(unittest.TestCase):
    def test_senor_es_el_de_siempre_y_no_toca_nada(self):
        frase = "Listo, señor. ¿Necesita algo más, señor? Los señores."
        self.assertEqual(t.aplicar_trato(frase, {"modo": "senor", "nombre": ""}), frase)
        self.assertEqual(t.aplicar_trato(frase, None), frase)

    def test_por_su_nombre_sigue_hablando_de_usted(self):
        trato = {"modo": "nombre", "nombre": "Andy"}
        self.assertEqual(t.aplicar_trato("Listo, señor. ¿Necesita algo más, señor?", trato),
                         "Listo, Andy. ¿Necesita algo más, Andy?")
        self.assertEqual(t.aplicar_trato("Señor, buenos días.", trato), "Andy, buenos días.")

    def test_senora_conserva_la_mayuscula(self):
        trato = {"modo": "senora", "nombre": ""}
        self.assertEqual(t.aplicar_trato("Entendido, Señor. Ya abrí Chrome, señor.", trato),
                         "Entendido, Señora. Ya abrí Chrome, señora.")

    def test_senores_en_plural_no_se_toca(self):
        for trato in ({"modo": "senora", "nombre": ""}, {"modo": "nombre", "nombre": "Andy"},
                      {"modo": "ninguno", "nombre": ""}):
            self.assertEqual(t.aplicar_trato("Los señores del consejo.", trato), "Los señores del consejo.")

    def test_sin_trato_quita_el_vocativo_sin_dejar_huecos(self):
        trato = {"modo": "ninguno", "nombre": ""}
        casos = {
            "Ya abrí Chrome, señor.": "Ya abrí Chrome.",
            "Listo, señor. ¿Necesita algo más, señor?": "Listo. ¿Necesita algo más?",
            "Lo siento señor, no puedo hacer eso.": "Lo siento, no puedo hacer eso.",
            "Señor, buenos días. Ya abrí Chrome, señor.": "Buenos días. Ya abrí Chrome.",
            "Listo señor": "Listo",
            "Ya cambié la canción señor, si necesita algo más dígamelo.":
                "Ya cambié la canción, si necesita algo más dígamelo.",
        }
        for entrada, esperado in casos.items():
            self.assertEqual(t.aplicar_trato(entrada, trato), esperado, entrada)

    def test_sin_la_palabra_no_cambia_ni_una_coma(self):
        trato = {"modo": "ninguno", "nombre": ""}
        frase = "abre chrome ,por favor"
        self.assertEqual(t.aplicar_trato(frase, trato), frase)

    def test_es_idempotente(self):
        for trato in ({"modo": "nombre", "nombre": "Andy"}, {"modo": "senora", "nombre": ""},
                      {"modo": "ninguno", "nombre": ""}):
            una = t.aplicar_trato("Listo, señor. ¿Algo más, señor?", trato)
            self.assertEqual(t.aplicar_trato(una, trato), una)


class PruebaNormalizar(unittest.TestCase):
    def test_lo_invalido_vuelve_a_senor(self):
        for malo in (None, "señor", 3, {}, {"modo": "jefe"}, {"modo": "nombre", "nombre": ""},
                     {"modo": "nombre", "nombre": "S2"},
                     {"modo": "nombre", "nombre": "<b>Andy</b>"}):
            self.assertEqual(t.normalizar(malo), t.TRATO_POR_DEFECTO, malo)

    def test_nombres_validos(self):
        for nombre in ("Andy", "María José", "O'Brien", "Jean-Luc", "Ana  Lucía", "Ñandú"):
            esperado = " ".join(nombre.split())
            self.assertEqual(t.normalizar({"modo": "nombre", "nombre": nombre}),
                             {"modo": "nombre", "nombre": esperado}, nombre)

    def test_un_salto_de_linea_en_el_nombre_es_un_espacio(self):
        self.assertEqual(t.limpiar_nombre("Ana\nLucía"), "Ana Lucía")

    def test_nombre_demasiado_largo_se_recorta(self):
        largo = "a" * 60
        self.assertEqual(len(t.limpiar_nombre(largo)), t.MAX_NOMBRE)

    def test_vocativo(self):
        self.assertEqual(t.vocativo(None), "señor")
        self.assertEqual(t.vocativo({"modo": "senora", "nombre": ""}), "señora")
        self.assertEqual(t.vocativo({"modo": "nombre", "nombre": "Andy"}), "Andy")
        self.assertEqual(t.vocativo({"modo": "ninguno", "nombre": ""}), "")

    def test_desde_preferencias_falla_con_gracia(self):
        class Rota:
            def obtener(self, _):
                raise RuntimeError("sin archivo")

        class Con:
            def obtener(self, clave):
                assert clave == "ajustes.trato"
                return {"modo": "nombre", "nombre": "Andy"}

        self.assertEqual(t.trato_de_preferencias(Rota()), t.TRATO_POR_DEFECTO)
        self.assertEqual(t.trato_de_preferencias(Con()), {"modo": "nombre", "nombre": "Andy"})


class PruebaTratoEnElNucleo(unittest.TestCase):
    """El Núcleo aplica el trato al hablar y al pintar, con lo que haya guardado en el Centro."""

    def _nucleo(self, trato):
        import tempfile
        from centro.preferencias import Preferencias
        from nucleo.dark_nucleo import DarkNucleo

        carpeta = tempfile.mkdtemp()
        prefs = Preferencias(Path(carpeta) / "preferences.json")
        if trato is not None:
            prefs.establecer("ajustes.trato", trato)
        nucleo = DarkNucleo.__new__(DarkNucleo)
        nucleo._preferencias = prefs
        return nucleo

    def test_por_defecto_sigue_diciendo_senor(self):
        n = self._nucleo(None)
        self.assertEqual(n._con_trato("Listo, señor."), "Listo, señor.")

    def test_con_nombre_lo_cambia(self):
        n = self._nucleo({"modo": "nombre", "nombre": "Andy"})
        self.assertEqual(n._con_trato("Listo, señor. ¿Algo más, señor?"), "Listo, Andy. ¿Algo más, Andy?")

    def test_sin_texto_o_sin_la_palabra_no_toca_nada(self):
        n = self._nucleo({"modo": "ninguno", "nombre": ""})
        self.assertIsNone(n._con_trato(None))
        self.assertEqual(n._con_trato(""), "")
        self.assertEqual(n._con_trato("Abriendo Chrome."), "Abriendo Chrome.")

    def test_si_las_preferencias_fallan_se_habla_igual(self):
        n = self._nucleo(None)
        n._preferencias = None
        self.assertEqual(n._con_trato("Listo, señor."), "Listo, señor.")


if __name__ == "__main__":
    unittest.main()
