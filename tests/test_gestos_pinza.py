"""La pinza agarra con las puntas de los dedos, no con el centro de la palma."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dark_python"))


class PuntoDeLaPinza(unittest.TestCase):
    def _mano(self, forma):
        import numpy as np

        pts = np.zeros((21, 2))
        for i in (0, 5, 9, 13, 17):
            pts[i] = (0.50, 0.60)
        pts[4] = (0.40, 0.30)
        pts[8] = (0.44, 0.30)
        return SimpleNamespace(forma=forma, pts=pts, ancla=np.array((0.50, 0.60)))

    def test_en_pinza_el_punto_esta_entre_las_puntas(self):
        from herramientas.gestos import _punto

        self.assertEqual([round(float(v), 3) for v in _punto(self._mano("pinza"))], [0.42, 0.30])

    def test_abierta_o_en_c_tambien_son_las_puntas(self):
        from herramientas.gestos import _punto

        for forma in ("abierta", "C"):
            self.assertEqual([round(float(v), 3) for v in _punto(self._mano(forma))], [0.42, 0.30], forma)

    def test_la_pinza_entra_estricta_y_sale_con_holgura(self):
        from herramientas.gestos import _clasificar_forma

        forma = lambda pinza, previa: _clasificar_forma(cerrada=False, pinza=pinza, indice=1.0, previa=previa)
        self.assertEqual(forma(0.55, "abierta"), "abierta")
        self.assertEqual(forma(0.55, "pinza"), "pinza")
        self.assertEqual(forma(0.65, "pinza"), "abierta")

    def test_en_puno_es_la_palma(self):
        from herramientas.gestos import _punto

        for forma in ("puno",):
            self.assertEqual(_punto(self._mano(forma)).tolist(), [0.50, 0.60], forma)
