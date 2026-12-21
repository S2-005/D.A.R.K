"""Pruebas de la verificación en modo normal (necesitan Electron; sin él se omiten)."""
import os
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)

from ensamblar import ensamblar  # noqa: E402
from verificar import avisos_rendimiento, fallos_tecnicos, verificar  # noqa: E402
from especialistas.revisor_visual import electron_disponible  # noqa: E402

PAGINA_OCULTA = """<!doctype html><meta charset="utf-8"><body style="margin:0;background:#000;color:#fff">
<div style="height:2400px">visible</div>
<p id="fantasma" style="opacity:0">nunca se ve</p>
<script src="vida.js"></script><script>DARK.vida.iniciar("sereno");
// Una pieza rota: oculta el párrafo y espera un evento que nunca llega para revelarlo.
document.addEventListener("evento-que-no-existe", function () { document.getElementById("fantasma").style.opacity = "1"; });
</script>"""


class PruebaFallosTecnicos(unittest.TestCase):
    def test_umbral_de_fps_y_ocultos(self):
        informe = {"errores_consola": [], "ocultos": ["p.x"], "fps": {"portada": 58, "tarjetas": 7.3}}
        fallos = fallos_tecnicos(informe)
        self.assertEqual(len(fallos), 1)   # el oculto; los fps solo avisan
        self.assertTrue(any("tarjetas" in f and "7.3" in f for f in avisos_rendimiento(informe)))
        self.assertEqual(fallos_tecnicos({"errores_consola": [], "ocultos": [], "fps": {"portada": 60, "tarjetas": None}}), [])


@unittest.skipUnless(electron_disponible(), "sin Electron")
class PruebaVerificar(unittest.TestCase):
    def test_elemento_que_nunca_se_revela_sale_en_ocultos(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(RAIZ, "nucleo", "vida.js"), encoding="utf-8") as f:
                vida = f.read()
            with open(os.path.join(tmp, "vida.js"), "w", encoding="utf-8") as f:
                f.write(vida)
            with open(os.path.join(tmp, "index.html"), "w", encoding="utf-8") as f:
                f.write(PAGINA_OCULTA)
            informe = verificar(tmp)
        self.assertTrue(any("fantasma" in o or "nunca se ve" in o for o in informe["ocultos"]), informe)

    def test_titular_con_palabra_partida_o_desbordada_se_detecta(self):
        pagina = ("<!doctype html><meta charset=\"utf-8\"><body style=\"margin:0;background:#000;color:#fff\">"
                  "<h1 style=\"width:120px;font:700 40px sans-serif;overflow-wrap:anywhere\">EMBAJADORES</h1>"
                  "<h2 style=\"width:120px;font:700 40px sans-serif\">BARBERIA</h2>")
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "index.html"), "w", encoding="utf-8") as f:
                f.write(pagina)
            informe = verificar(tmp)
        self.assertTrue(any("EMBAJADORES" in t and "partida" in t for t in informe["titulares"]), informe)
        self.assertTrue(any("BARBERIA" in t and "desborda" in t for t in informe["titulares"]), informe)
        self.assertTrue(any("titular" in f for f in fallos_tecnicos(informe)))

    def test_rio_no_deja_ocultos_ni_errores(self):
        with tempfile.TemporaryDirectory() as tmp:
            ensamblar(os.path.join(RAIZ, "webs", "rio.json"), tmp)
            informe = verificar(tmp)
        self.assertEqual(informe["ocultos"], [], informe)
        self.assertEqual(informe["errores_consola"], [], informe)
        self.assertEqual(informe["titulares"], [], informe)
        self.assertGreater(informe["fps"]["portada"], 0)


if __name__ == "__main__":
    unittest.main()
