"""La intención visible: la cabecera dice qué está haciendo D.A.R.K.

Tres piezas: la traducción acción → línea (overlay/intencion.py), su vida en el
puente (`intent` en el payload) y la política de la fachada. Solo stdlib: el
puente se construye con __new__, sin puertos ni hilos.
"""
import pathlib
import sys
import unittest
from unittest import mock
from unittest.mock import Mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
DARK_PYTHON = RAIZ / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from overlay import intencion  # noqa: E402
from overlay.fachada import FachadaOverlay  # noqa: E402


def bridge_inerte(estado="idle"):
    from modulos.dark_overlay_bridge import OverlayBridge

    b = OverlayBridge.__new__(OverlayBridge)
    b._state = {"state": estado, "text": None, "menuData": None,
                "resultsData": None, "level": 0.0, "progress": None,
                "intent": None}
    b._silenciado = False
    b.emitidos = []
    b._broadcast = lambda: b.emitidos.append(dict(b._state))
    return b


def setUpModule():
    # Estas frases se comprueban en español: que no dependan del idioma de este equipo.
    for nombre, valor in (("_guardado", None), ("aplicar_deteccion", False), ("_guardar", None)):
        parche = mock.patch(f"centro.idiomas.{nombre}", return_value=valor)
        parche.start()
        unittest.addModuleCleanup(parche.stop)


class PruebaTraduccion(unittest.TestCase):
    def test_accion_con_objeto(self):
        self.assertEqual(
            intencion.de_accion("abrir_aplicacion", {"nombre": "Discord"}),
            {"titulo": "Abriendo aplicación", "detalle": "Discord"},
        )

    def test_parametro_sin_aplanar(self):
        self.assertEqual(
            intencion.de_accion("investigar", {"query": {"valor": "clima", "origen": "x"}}),
            {"titulo": "Investigando", "detalle": "clima"},
        )

    def test_de_una_ruta_queda_el_nombre(self):
        linea = intencion.de_accion(
            "leer_archivo", {"ruta": r"C:\Users\x\Documentos\informe.docx"})
        self.assertEqual(linea["detalle"], "informe.docx")

    def test_accion_vacia_no_anuncia_y_desconocida_dice_ejecutando(self):
        self.assertIsNone(intencion.de_accion("", {}))
        self.assertIsNone(intencion.de_accion(None))
        self.assertEqual(intencion.de_accion("algo_nuevo"),
                         {"titulo": "Ejecutando", "detalle": None})

    def test_detalle_largo_se_recorta(self):
        linea = intencion.de_accion("investigar", {"query": "x" * 200})
        self.assertLessEqual(len(linea["detalle"]), intencion.LARGO_DETALLE)
        self.assertTrue(linea["detalle"].endswith("…"))

    def test_todo_el_manifiesto_tiene_frase_propia(self):
        """Una herramienta nueva sin frase saldría como «Ejecutando»."""
        from herramientas.internas.manifest_tools import MANIFEST

        for entrada in MANIFEST:
            with self.subTest(accion=entrada["name"]):
                self.assertNotEqual(
                    intencion.de_accion(entrada["name"])["titulo"], "Ejecutando")


class PruebaPuente(unittest.TestCase):
    def test_se_anuncia_solo_trabajando(self):
        b = bridge_inerte("speaking")
        b.intencion("Investigando", "clima")
        self.assertEqual(b.emitidos, [])
        b._state["state"] = "thinking"
        b.intencion("Investigando", "clima")
        self.assertEqual(b._state["intent"],
                         {"titulo": "Investigando", "detalle": "clima"})
        self.assertEqual(b.estado(), "thinking")

    def test_repetir_la_misma_no_emite(self):
        b = bridge_inerte("thinking")
        b.intencion("Investigando", "clima")
        b.intencion("Investigando", "clima")
        self.assertEqual(len(b.emitidos), 1)

    def test_repintar_el_mismo_estado_la_conserva(self):
        """El chat repinta «thinking» antes del LLM: no borra lo anunciado."""
        b = bridge_inerte("thinking")
        b.intencion("Formulando respuesta")
        b.set("thinking")
        self.assertEqual(b._state["intent"]["titulo"], "Formulando respuesta")

    def test_cambiar_de_estado_la_limpia(self):
        for siguiente in ("speaking", "listening", "idle", "acting"):
            with self.subTest(siguiente=siguiente):
                b = bridge_inerte("thinking")
                b.intencion("Investigando", "clima")
                b.set(siguiente)
                self.assertIsNone(b._state["intent"])

    def test_un_turno_nuevo_no_hereda_la_del_anterior(self):
        b = bridge_inerte("thinking")
        b.intencion("Investigando", "clima")
        b.set("listening")
        b.set("thinking")
        self.assertIsNone(b._state["intent"])


class PruebaBuscando(unittest.TestCase):
    """La señal de búsqueda dura toda la búsqueda, aunque D.A.R.K. hable en medio."""

    def test_sobrevive_al_habla_y_no_repite(self):
        b = bridge_inerte("thinking")
        b.buscando(True)
        b.buscando(True)
        self.assertEqual(len(b.emitidos), 1)
        b.set("speaking")
        b.set("listening")
        self.assertTrue(b._state["buscando"])
        b.buscando(False)
        self.assertFalse(b._state["buscando"])

    def test_dos_busquedas_a_la_vez_acaban_con_la_ultima(self):
        bridge = Mock()
        f = FachadaOverlay(bridge)
        for activa in (True, True, False):
            f.buscando(activa)
        bridge.buscando.assert_called_once_with(True)
        f.buscando(False)
        bridge.buscando.assert_called_with(False)

    def test_el_reposo_espera_a_que_acabe(self):
        """El «Enseguida» arma el reposo a 4 s: no puede apagar una búsqueda viva."""
        bridge = Mock()
        bridge.estado.return_value = "listening"
        f = FachadaOverlay(bridge, reposo_seg=99)
        f.buscando(True)
        f._reposar()
        bridge.set.assert_not_called()
        f.buscando(False)
        self.assertIsNotNone(f._timer_reposo)  # queda armado de nuevo
        f.cancelar_timers()

    def test_la_busqueda_avisa_aunque_falle(self):
        from herramientas.internas import ejecutor

        overlay = Mock()
        clase = next(c for c in vars(ejecutor).values()
                     if isinstance(c, type) and "buscar_imagenes_texto" in vars(c))
        dueño = clase(ejecutor.Servicios(overlay_obj=overlay))
        dueño._buscar_resultados_web = Mock(side_effect=RuntimeError("sin red"))
        dueño.investigar("clima")
        self.assertEqual([c.args[0] for c in overlay.buscando.call_args_list], [True, False])


class PruebaFachada(unittest.TestCase):
    def test_delega_con_la_politica_de_pintar(self):
        bridge = Mock()
        bridge.estado.return_value = "thinking"
        f = FachadaOverlay(bridge)
        f.intencion("Investigando", "clima")
        bridge.intencion.assert_called_once_with("Investigando", "clima")

    def test_oculto_o_guarda_cerrada_no_anuncia(self):
        bridge = Mock()
        bridge.estado.return_value = "thinking"
        f = FachadaOverlay(bridge, puede_pintar=lambda _s: False)
        f.intencion("Investigando")
        f2 = FachadaOverlay(bridge)
        f2._oculto = True
        f2.intencion("Investigando")
        bridge.intencion.assert_not_called()


if __name__ == "__main__":
    unittest.main()
