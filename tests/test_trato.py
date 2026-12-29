"""El trato: cómo llama D.A.R.K. a la persona (nucleo/identidades/trato.py)."""
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dark_python"))

from nucleo.identidades import trato as t  # noqa: E402


def setUpModule():
    # Estas frases se comprueban en español: que no dependan del idioma de este equipo.
    for nombre, valor in (("_guardado", None), ("aplicar_deteccion", False), ("_guardar", None)):
        parche = mock.patch(f"centro.idiomas.{nombre}", return_value=valor)
        parche.start()
        unittest.addModuleCleanup(parche.stop)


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


class Reloj:
    """Un reloj que avanza a mano."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class PruebaDosisDeTrato(unittest.TestCase):
    """«Señor» de vez en cuando: como mucho uno por frase y nunca en dos frases seguidas."""

    def setUp(self):
        self.reloj = Reloj()
        self.dosis = t.DosisDeTrato(reloj=self.reloj)

    def decir(self, frase, despues=2.0):
        self.reloj.t += despues
        return self.dosis.dosificar(frase)

    def test_la_primera_frase_lo_conserva_y_la_siguiente_no(self):
        self.assertEqual(self.decir("Listo, señor."), "Listo, señor.")
        self.assertEqual(self.decir("Ya abrí Chrome, señor."), "Ya abrí Chrome.")

    def test_tras_una_frase_sin_el_vuelve(self):
        self.decir("Listo, señor.")
        self.assertEqual(self.decir("Ya abrí Chrome, señor."), "Ya abrí Chrome.")
        self.assertEqual(self.decir("Hasta pronto, señor."), "Hasta pronto, señor.")

    def test_una_frase_sin_el_tambien_corta_la_racha(self):
        self.decir("Listo, señor.")
        self.decir("La derivada de x al cubo es tres x al cuadrado.")
        self.assertEqual(self.decir("Le deseo suerte, señor."), "Le deseo suerte, señor.")

    def test_pasado_un_rato_ya_no_es_seguido(self):
        self.decir("Listo, señor.")
        self.assertEqual(self.decir("Buenas tardes, señor.", despues=t.RESPIRO_TRATO_S + 1),
                         "Buenas tardes, señor.")

    def test_uno_por_frase_como_mucho(self):
        self.assertEqual(
            self.decir("Señor, encontré informe.docx en documentos. ¿Es ese, señor?"),
            "Señor, encontré informe.docx en documentos. ¿Es ese?")

    def test_quitarlo_no_deja_huecos(self):
        casos = {
            "Señor, ¿está seguro de que desea cerrar Chrome?": "¿Está seguro de que desea cerrar Chrome?",
            "Lo siento señor, no puedo hacer eso.": "Lo siento, no puedo hacer eso.",
            "Listo, señor, ya abrí Chrome.": "Listo, ya abrí Chrome.",
            "Hasta pronto señor.": "Hasta pronto.",
            "Señor, lleva mucho tiempo frente a la pantalla.": "Lleva mucho tiempo frente a la pantalla.",
            "Entendido, señor. ¿Quiere que lo haga?": "Entendido. ¿Quiere que lo haga?",
        }
        for entrada, esperado in casos.items():
            self.dosis = t.DosisDeTrato(reloj=self.reloj)
            self.decir("Listo, señor.")
            self.assertEqual(self.decir(entrada), esperado, entrada)

    def test_una_frase_que_solo_es_el_vocativo_no_se_vacia(self):
        self.decir("Listo, señor.")
        self.assertEqual(self.decir("¿Señor?"), "¿Señor?")

    def test_el_senor_que_no_es_vocativo_no_se_toca_ni_cuenta(self):
        self.assertEqual(self.decir("El señor Pérez le escribió."), "El señor Pérez le escribió.")
        self.assertEqual(self.decir("Listo, señor."), "Listo, señor.")

    def test_sin_texto_no_falla(self):
        self.assertIsNone(self.dosis.dosificar(None))
        self.assertEqual(self.dosis.dosificar(""), "")

    def test_al_quitarlo_no_rompe_el_senor_que_no_es_vocativo(self):
        self.assertEqual(self.decir("Listo, señor. Dígaselo al señor."),
                         "Listo, señor. Dígaselo al señor.")
        self.assertEqual(self.decir("Ya le escribí al señor, como pidió."),
                         "Ya le escribí al señor, como pidió.")

    def test_con_signo_de_apertura_tambien_se_quita(self):
        self.decir("Listo, señor.")
        self.assertEqual(self.decir("¿Señor, está ahí?"), "¿Está ahí?")

    def test_solo_cambia_la_mayuscula_donde_quito_el_vocativo(self):
        self.decir("Listo, señor.")
        self.assertEqual(self.decir("Use el atajo, p. ej. control y c, señor."),
                         "Use el atajo, p. ej. control y c.")

    def test_sin_vocativos_publico(self):
        self.assertEqual(t.sin_vocativos("Ahora mismo, señor."), "Ahora mismo.")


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

    def test_al_hablar_no_lo_repite_en_frases_seguidas(self):
        n = self._nucleo({"modo": "nombre", "nombre": "Andy"})
        self.assertEqual(n._dar_voz("Listo, señor."), "Listo, Andy.")
        self.assertEqual(n._dar_voz("Ya abrí Chrome, señor."), "Ya abrí Chrome.")

    def test_speak_dice_y_pinta_la_frase_dosificada(self):
        import threading
        from unittest import mock

        n = self._nucleo(None)
        n._lock_prompt_local = threading.local()
        n._modo_bloqueado = False
        n._modo_limitado_sin_voz = True       # sin voz: la frase solo se pinta
        n._piezas_respuesta, n._frases_habladas = [], []
        n.cerebro = mock.Mock()
        n.overlay = mock.Mock()
        n._set_overlay = mock.Mock()
        n._armar_idle_diferido = mock.Mock()
        n.speak("Listo, señor.")
        n.speak("Ya abrí Chrome, señor.")
        pintadas = [c.kwargs.get("text") for c in n._set_overlay.call_args_list]
        self.assertEqual(pintadas, ["Listo, señor.", "Ya abrí Chrome."])
        self.assertEqual(n._ultima_respuesta_speak, "Ya abrí Chrome.")

    def test_lo_que_no_se_dice_no_gasta_la_dosis(self):
        import threading
        from unittest import mock

        n = self._nucleo(None)
        n._lock_prompt_local = threading.local()
        n._modo_bloqueado = True              # bloqueado: la frase no se dice
        n.speak("Listo, señor.")
        self.assertEqual(n._dar_voz("Hasta pronto, señor."), "Hasta pronto, señor.")

    def test_el_aviso_que_no_llega_a_sonar_no_gasta_la_dosis(self):
        import threading
        from unittest import mock

        n = self._nucleo(None)
        n._modo_bloqueado = n._modo_limitado_sin_voz = False
        n._silenciar_local = threading.local()
        n._filler_cancel = threading.Event()
        hilos = []
        with mock.patch("nucleo.dark_nucleo.threading.Thread") as hilo:
            hilo.side_effect = lambda target, daemon: hilos.append(target) or mock.Mock()
            n._decir_filler("Ahora mismo, señor.", delay=1.5)
        n._filler_cancel.set()                # el resultado llegó antes
        hilos[0]()
        self.assertEqual(n._dar_voz("Listo, señor."), "Listo, señor.")


if __name__ == "__main__":
    unittest.main()
