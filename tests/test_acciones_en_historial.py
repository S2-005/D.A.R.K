"""Lo que D.A.R.K. ejecuta fuera del chat debe quedar en el historial del chat."""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "dark_python"))

from especialistas.especialista_conversacional import EspecialistaConversacional as Esp


def falso():
    yo = mock.Mock()
    yo._history = []
    yo._history_lock = threading.Lock()
    yo._registrar_turno = lambda t, r, marcador=None: Esp._registrar_turno(yo, t, r, marcador)
    return yo


class PruebaAcciones(unittest.TestCase):
    def test_la_accion_entra_en_pareja(self):
        yo = falso()
        Esp.registrar_accion_hecha(yo, "pon música tranqui", "Ya suena música tranqui.",
                                   "Reproduciendo música tranqui.")
        self.assertEqual([m["role"] for m in yo._history], ["user", "assistant"])
        self.assertIn("Resultado real: Reproduciendo música tranqui.", yo._history[1]["content"])

    def test_sin_texto_no_registra(self):
        yo = falso()
        Esp.registrar_accion_hecha(yo, "", "Hecho.")
        self.assertEqual(yo._history, [])


if __name__ == "__main__":
    unittest.main()
