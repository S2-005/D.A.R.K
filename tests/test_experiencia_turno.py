"""La experiencia del turno vista desde quien lo usa (docs/auditoria_experiencia_usuario.md).

Pedir silencio tiene que callar de verdad, lo escrito no se puede perder porque
D.A.R.K. esté ocupado, un texto recibido se tiene que notar y un fallo se dice.
El Núcleo se arma con `__new__` y dobles, como en `test_acciones_ui.py`.
"""
from __future__ import annotations

import queue
import sys
import threading
import time
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
DARK_PYTHON = ROOT / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from nucleo.dark_nucleo import DarkNucleo  # noqa: E402


def setUpModule():
    """Frases en español y sin tocar el idioma elegido en el equipo (la detección lo escribiría)."""
    for objetivo, valor in (("_guardado", None), ("aplicar_deteccion", False), ("_guardar", None)):
        idioma = mock.patch(f"centro.idiomas.{objetivo}", return_value=valor)
        idioma.start()
        unittest.addModuleCleanup(idioma.stop)


def nucleo_de_prueba(estado="idle"):
    nucleo = DarkNucleo.__new__(DarkNucleo)
    nucleo._modo_bloqueado = False
    nucleo._interrupt_flag = threading.Event()
    nucleo._filler_cancel = threading.Event()
    nucleo._tarea_bg_cancel = threading.Event()
    nucleo._command_lock = threading.Lock()
    nucleo._habla_pendiente = threading.Event()
    nucleo._habla_activa = threading.Event()
    nucleo._text_queue = queue.Queue()
    nucleo._interrumpir_habla = Mock()
    nucleo._set_overlay = Mock()
    nucleo._armar_idle_diferido = Mock()
    nucleo.speak = Mock()
    nucleo.handle_command = Mock(return_value=True)
    nucleo.overlay = SimpleNamespace(estado=Mock(return_value=estado))
    return nucleo


class PruebaClasificarInterrupcion(unittest.TestCase):
    def test_lo_que_dice_el_stt_tambien_cuenta(self):
        casos = {
            "para": "detener",
            "Para.": "detener",
            "¡Detente!": "detener",
            "Dark, para": "detener",
            "alto ya": "detener",
            "silencio": "callar",
            "¡Silencio!": "callar",
            "cállate": "callar",
            "callate por favor": "callar",
        }
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertEqual(DarkNucleo._clasificar_interrupcion(texto), esperado)

    def test_una_orden_que_empieza_por_para_no_es_interrumpir(self):
        for texto in ("para mañana pon una alarma", "silencio en la sala de juntas",
                      "", "dark", "para qué sirve esto"):
            with self.subTest(texto=texto):
                self.assertIsNone(DarkNucleo._clasificar_interrupcion(texto))


class PruebaAtenderInterrupcion(unittest.TestCase):
    def test_callar_corta_la_voz_y_no_toca_el_trabajo_de_fondo(self):
        nucleo = nucleo_de_prueba()
        nucleo._atender_interrupcion("callar")
        nucleo._interrumpir_habla.assert_called_once_with()
        self.assertFalse(nucleo._tarea_bg_cancel.is_set())
        nucleo._set_overlay.assert_called_with("listening")

    def test_detener_corta_la_voz_y_cancela_lo_de_fondo(self):
        nucleo = nucleo_de_prueba()
        nucleo._atender_interrupcion("detener")
        nucleo._interrumpir_habla.assert_called_once_with()
        self.assertTrue(nucleo._tarea_bg_cancel.is_set())

    def test_escrito_en_el_overlay_corta_la_voz_y_no_entra_a_la_cola(self):
        nucleo = nucleo_de_prueba(estado="speaking")
        nucleo._encolar_texto_manual("¡Silencio!")
        nucleo._interrumpir_habla.assert_called_once_with()
        self.assertTrue(nucleo._text_queue.empty())


class PruebaTextoManual(unittest.TestCase):
    def test_lo_escrito_se_nota_antes_de_resolverse(self):
        nucleo = nucleo_de_prueba()
        orden = []
        nucleo._set_overlay.side_effect = lambda *a, **k: orden.append(("pinta", a, k))
        nucleo.handle_command.side_effect = lambda t: orden.append(("orden", t)) or True
        nucleo._atender_texto_manual("abre la calculadora")
        self.assertEqual(orden[0], ("pinta", ("thinking",), {"text": "abre la calculadora"}))
        self.assertEqual(orden[1], ("orden", "abre la calculadora"))

    def test_con_tarjetas_en_pantalla_no_se_tapan(self):
        nucleo = nucleo_de_prueba(estado="showing_results")
        nucleo._atender_texto_manual("la segunda")
        for llamada in nucleo._set_overlay.call_args_list:
            self.assertNotEqual(llamada.args[0], "thinking")
        nucleo.handle_command.assert_called_once_with("la segunda")

    def test_si_nadie_habla_no_se_queda_procesando(self):
        nucleo = nucleo_de_prueba(estado="thinking")
        nucleo._atender_texto_manual("cierra el bloc de notas")
        nucleo._set_overlay.assert_called_with("listening")
        nucleo._armar_idle_diferido.assert_called_once_with()

    def test_si_va_a_hablar_no_se_le_pisa_el_estado(self):
        nucleo = nucleo_de_prueba(estado="thinking")
        nucleo._habla_pendiente.set()
        nucleo._atender_texto_manual("qué hora es")
        self.assertEqual(
            [c.args[0] for c in nucleo._set_overlay.call_args_list], ["thinking"])

    def test_un_fallo_se_dice_y_vuelve_a_escuchar(self):
        nucleo = nucleo_de_prueba()
        nucleo.handle_command.side_effect = RuntimeError("se rompió algo")
        nucleo._atender_texto_manual("haz algo")
        nucleo.speak.assert_called_once()
        self.assertIn("falló", nucleo.speak.call_args.args[0])
        nucleo._set_overlay.assert_called_with("listening")

    def test_espera_su_turno_en_vez_de_perderse(self):
        nucleo = nucleo_de_prueba()
        nucleo._command_lock.acquire()
        threading.Timer(0.3, nucleo._command_lock.release).start()
        t0 = time.monotonic()
        nucleo._atender_texto_manual("apunta pan en la lista", espera_maxima=5)
        self.assertGreaterEqual(time.monotonic() - t0, 0.25)
        nucleo.handle_command.assert_called_once_with("apunta pan en la lista")
        nucleo.speak.assert_not_called()

    def test_un_texto_largo_se_resume_en_el_rotulo(self):
        nucleo = nucleo_de_prueba()
        largo = "palabra " * 60
        nucleo._atender_texto_manual(largo)
        rotulo = nucleo._set_overlay.call_args_list[0].kwargs["text"]
        self.assertLessEqual(len(rotulo), 140)
        self.assertTrue(rotulo.endswith("…"))


class PruebaRevision(unittest.TestCase):
    """Lo que encontró la revisión independiente de este cambio."""

    def test_si_hasta_hablar_falla_el_hilo_sigue_vivo(self):
        nucleo = nucleo_de_prueba()
        nucleo.handle_command.side_effect = RuntimeError("roto")
        nucleo.speak.side_effect = RuntimeError("la voz también")
        nucleo._atender_texto_manual("haz algo")  # no debe lanzar

    def test_la_frase_de_fallo_no_promete_un_reintento_que_no_existe(self):
        nucleo = nucleo_de_prueba()
        nucleo._recuperar_turno_fallido(RuntimeError("x"), "prueba")
        self.assertNotIn("¿lo intento", nucleo.speak.call_args.args[0].lower())

    def test_detener_descarta_lo_escrito_que_esperaba_turno(self):
        nucleo = nucleo_de_prueba()
        nucleo._text_queue.put("borra la carpeta de descargas")
        nucleo._atender_interrupcion("detener")
        self.assertTrue(nucleo._text_queue.empty())

    def test_callar_no_descarta_lo_escrito(self):
        nucleo = nucleo_de_prueba()
        nucleo._text_queue.put("qué hora es")
        nucleo._atender_interrupcion("callar")
        self.assertFalse(nucleo._text_queue.empty())

    def test_con_trabajo_de_fondo_no_se_reposa_antes_de_tiempo(self):
        nucleo = nucleo_de_prueba(estado="thinking")
        nucleo._tarea_bg_activa = object()
        nucleo._atender_texto_manual("descarga el informe")
        self.assertEqual(
            [c.args[0] for c in nucleo._set_overlay.call_args_list], ["thinking"])

    def test_el_rotulo_no_ensena_rutas_completas(self):
        rotulo = DarkNucleo._rotulo_texto_manual(
            r"resume el archivo c:\users\ana\documentos\informe.pdf")
        self.assertEqual(rotulo, "resume el archivo informe.pdf")

    def test_un_turno_nuevo_no_hereda_una_interrupcion_vieja(self):
        # «Silencio» dicho con D.A.R.K. callado dejaba la bandera levantada y el
        # siguiente stream del LLM respondía «Detenido.» sin contestar.
        nucleo = nucleo_de_prueba()
        del nucleo.handle_command  # el de verdad
        nucleo._interrupt_flag.set()
        vista = []
        nucleo._responder_edicion_correo = (
            lambda t: vista.append(nucleo._interrupt_flag.is_set()) or True)
        nucleo._temas_registrar_accion = Mock()
        nucleo._registrar_menciones_apps = Mock()
        self.assertTrue(nucleo.handle_command("cuéntame un chiste"))
        self.assertEqual(vista, [False])


class PruebaTurnoDeVozFallido(unittest.TestCase):
    def test_el_worker_de_voz_tambien_lo_dice(self):
        nucleo = nucleo_de_prueba()
        nucleo._cola_turnos = queue.Queue()
        nucleo._turno_activo = threading.Event()
        nucleo._procesar_turno = Mock(side_effect=RuntimeError("roto"))
        nucleo._cola_turnos.put(object())
        nucleo._cola_turnos.put(None)
        nucleo._worker_turnos()
        nucleo.speak.assert_called_once()
        nucleo._set_overlay.assert_called_with("listening")


if __name__ == "__main__":
    unittest.main()


class PruebaVozEnLaFigura(unittest.TestCase):
    """La figura del overlay se mueve con la voz que suena de verdad, no con sílabas inventadas.

    Decidido con el prototipo `prototipos/voz-figura/` (2026-12-03): el Núcleo manda el nivel
    del bloque que suena unas 30 veces por segundo en un mensaje ligero del puente.
    """

    def test_el_nivel_va_en_decibelios_calibrado_con_la_voz_de_piper(self):
        from nucleo.dark_nucleo import nivel_voz_para_figura
        self.assertEqual(nivel_voz_para_figura(0.0), 0.0)
        self.assertEqual(nivel_voz_para_figura(32768 * 10 ** (-60 / 20)), 0.0)   # ruido
        self.assertEqual(nivel_voz_para_figura(32768 * 10 ** (-8 / 20)), 1.0)    # pico
        self.assertEqual(nivel_voz_para_figura(32768.0), 1.0)
        # Mediana medida en las muestras (-20 dBFS): a media altura, sin saturar.
        self.assertAlmostEqual(nivel_voz_para_figura(32768 * 10 ** (-20 / 20)), 0.65, places=2)

    def nucleo_con_voz(self, sonando, nivel_voz=None, nivel_salida=0.0):
        nucleo = DarkNucleo.__new__(DarkNucleo)
        tts = SimpleNamespace(sonando=sonando, nivel_salida=nivel_salida)
        if nivel_voz is not None:
            tts.nivel_voz = nivel_voz
        nucleo._tts_voz = tts
        nucleo.overlay = Mock()
        return nucleo

    def test_mientras_suena_publica_el_nivel_sin_retardo(self):
        nucleo = self.nucleo_con_voz(True, nivel_voz=32768 * 10 ** (-20 / 20), nivel_salida=1.0)
        self.assertTrue(nucleo._publicar_nivel_voz(sonaba=False))
        nucleo.overlay.level.assert_called_once()
        self.assertAlmostEqual(nucleo.overlay.level.call_args.args[0], 0.65, places=2)

    def test_un_motor_sin_nivel_propio_usa_el_de_salida(self):
        nucleo = self.nucleo_con_voz(True, nivel_salida=32768 * 10 ** (-8 / 20))
        nucleo._publicar_nivel_voz(sonaba=False)
        nucleo.overlay.level.assert_called_once_with(1.0)

    def test_al_callar_manda_un_cero_y_luego_nada(self):
        nucleo = self.nucleo_con_voz(False)
        self.assertFalse(nucleo._publicar_nivel_voz(sonaba=True))
        nucleo.overlay.level.assert_called_once_with(0.0)
        nucleo.overlay.level.reset_mock()
        self.assertFalse(nucleo._publicar_nivel_voz(sonaba=False))
        nucleo.overlay.level.assert_not_called()

    def test_hablando_en_silencio_manda_un_cero_por_segundo(self):
        # Revisión (2026-12-03): con el estado en speaking y nada sonando aún (el modelo
        # piensa la frase siguiente), sin mensajes la figura caía a la envolvente sintética
        # a los 3 s e inventaba sílabas. Un cero por segundo le dice que es voz real callada.
        nucleo = self.nucleo_con_voz(False)
        nucleo.overlay.estado.return_value = "speaking"
        nucleo._publicar_nivel_voz(sonaba=False)
        nucleo.overlay.level.assert_called_once_with(0.0)
        nucleo.overlay.level.reset_mock()
        nucleo._publicar_nivel_voz(sonaba=False)          # antes del segundo: nada
        nucleo.overlay.level.assert_not_called()
        nucleo._t_nivel_voz -= 1.0
        nucleo._publicar_nivel_voz(sonaba=False)
        nucleo.overlay.level.assert_called_once_with(0.0)
        # Fuera de speaking, silencio de verdad.
        nucleo.overlay.level.reset_mock()
        nucleo.overlay.estado.return_value = "listening"
        nucleo._t_nivel_voz -= 5.0
        nucleo._publicar_nivel_voz(sonaba=False)
        nucleo.overlay.level.assert_not_called()

    def test_sin_motor_de_voz_no_publica(self):
        nucleo = self.nucleo_con_voz(False)
        nucleo._tts_voz = None
        nucleo.overlay.estado.return_value = "speaking"   # MP3 por VLC: la figura usa la sintética
        self.assertFalse(nucleo._publicar_nivel_voz(sonaba=False))
        nucleo.overlay.level.assert_not_called()

    def test_el_puente_manda_el_nivel_en_un_mensaje_ligero(self):
        from modulos.dark_overlay_bridge import OverlayBridge
        b = OverlayBridge.__new__(OverlayBridge)
        b._state = {"state": "speaking", "level": 0.0}
        b._silenciado = False
        b._broadcast = Mock()
        b._difundir = Mock()
        b.level(0.534)
        b._difundir.assert_called_once_with('{"level":0.53}')
        b._broadcast.assert_not_called()          # la instantánea completa no viaja
        self.assertEqual(b._state["level"], 0.534)  # la tele y /state la siguen leyendo
        b._difundir.reset_mock()
        b._silenciado = True
        b.level(0.9)
        b._difundir.assert_not_called()

    def test_el_reproductor_da_el_bloque_que_suena_sin_el_retardo_del_eco(self):
        from voz.reproductor import ReproductorPCM
        r = ReproductorPCM.__new__(ReproductorPCM)
        r._nivel = 1200.0
        r._t_ultimo_audio = time.monotonic()
        self.assertEqual(r.nivel_voz, 1200.0)
        r._t_ultimo_audio = time.monotonic() - 1.0   # ya no suena nada
        self.assertEqual(r.nivel_voz, 0.0)

    def test_la_cadena_da_el_nivel_de_lo_que_suene(self):
        from voz.tts_cadena import TtsPorCadena
        t = TtsPorCadena.__new__(TtsPorCadena)
        t.base = SimpleNamespace(nivel_voz=300.0, nivel_salida=50.0)
        t._salida = SimpleNamespace(nivel_salida=0.0)
        self.assertEqual(t.nivel_voz, 300.0)
        t.base = SimpleNamespace(nivel_salida=0.0)          # base sin nivel propio
        t._salida = SimpleNamespace(nivel_salida=800.0)     # suena la voz de Windows
        self.assertEqual(t.nivel_voz, 800.0)
