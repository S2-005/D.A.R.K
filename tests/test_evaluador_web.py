"""Pruebas del evaluador de webs compuestas con piezas (lo medible sin Electron ni modelo de visión)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
DARK_PYTHON = RAIZ / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from especialistas import evaluador_web as ev  # noqa: E402

SEIS = {"contraste": 8, "coherencia": 8, "espacio_escala": 8, "tarjetas": 8, "vida_sutil": 8, "movimiento": 8}


class PruebasVeredicto(unittest.TestCase):
    def test_aprueba_con_los_seis_criterios_por_encima_de_la_referencia(self):
        self.assertTrue(ev.aprobada(SEIS, {"media": 8.1}))

    def test_un_criterio_por_debajo_de_cinco_suspende_aunque_la_media_sea_alta(self):
        medias = {**SEIS, "contraste": 4.9, "coherencia": 10, "espacio_escala": 10}
        self.assertGreaterEqual(sum(medias.values()) / 6, 7.5)
        self.assertFalse(ev.aprobada(medias, {"media": 7.0}))

    def test_sin_los_seis_criterios_no_aprueba(self):
        self.assertFalse(ev.aprobada({k: 9 for k in list(SEIS)[:5]}))

    def test_sin_referencia_el_umbral_es_siete(self):
        self.assertTrue(ev.aprobada({k: 7 for k in SEIS}))
        self.assertFalse(ev.aprobada({k: 6.9 for k in SEIS}))

    def test_medias_criterios_ignora_valores_que_no_son_notas(self):
        medias = ev.medias_criterios([{"contraste": 8, "coherencia": "alta"}, {"contraste": 6, "coherencia": 99}])
        self.assertEqual(medias, {"contraste": 7.0})

    def test_la_referencia_del_kit_existe_y_se_lee(self):
        self.assertIsNotNone(ev.cargar_referencia())
        self.assertIsNone(ev.cargar_referencia("no/existe.json"))


class PruebasFallosTecnicos(unittest.TestCase):
    def test_los_fps_bajos_no_son_fallo_pero_si_aviso(self):
        informe = {"errores_consola": [], "ocultos": [], "titulares": [], "fps": {"portada": 5, "tarjetas": None}}
        self.assertEqual(ev.fallos_tecnicos(informe), [])
        self.assertEqual(len(ev.avisos_rendimiento(informe)), 1)

    def test_errores_ocultos_y_titulares_son_fallos(self):
        informe = {"errores_consola": ["boom (pagina.js:3)"], "ocultos": ["[cierre#1] p"],
                   "titulares": ["«x» desborda"], "fps": {}}
        self.assertEqual(len(ev.fallos_tecnicos(informe)), 3)

    def test_sin_electron_verificar_dice_por_que_y_no_lanza(self):
        with patch.object(ev, "electron_disponible", return_value=False):
            informe = ev.verificar(tempfile.gettempdir())
        self.assertTrue(informe["errores_consola"])
        self.assertTrue(ev.fallos_tecnicos(informe))


class PruebasVida(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _png(self, nombre, relleno):
        from PIL import Image
        ruta = os.path.join(self.tmp.name, nombre)
        Image.new("RGB", (400, 250), relleno).save(ruta)
        return ruta

    def test_una_pagina_estatica_tiene_vida_cero(self):
        a, b = self._png("a.png", (20, 20, 20)), self._png("b.png", (20, 20, 20))
        medida = ev.medir_vida(a, b)
        self.assertEqual(medida["vida_sutil"], 0)
        self.assertEqual(medida["movimiento"], 0)

    def test_un_destello_de_toda_la_imagen_no_es_movimiento_suave_y_la_vida_se_descuenta(self):
        a, b = self._png("a.png", (0, 0, 0)), self._png("b.png", (255, 255, 255))
        medida = ev.medir_vida(a, b)
        self.assertEqual(medida["movimiento"], 0)
        self.assertLess(medida["vida_sutil"], 4)   # cambia el 100 % de la imagen: no es «sutil», se descuenta

    def test_defectos_de_vida_nombra_la_pieza_de_la_pantalla_quieta(self):
        detalle = {"1440_av050": {"vida_sutil": 0.0, "movimiento": 0.0, "celdas_vivas": 0,
                                  "area_cambiada": 0.0, "area_brusca": 0.0}}
        posiciones = {"recorrible": 1000, "bloques": [{"pieza": "cierre", "bloque": 2, "top": 500, "alto": 800}]}
        defectos = ev.defectos_de_vida(detalle, posiciones)
        self.assertEqual(len(defectos), 1)   # quieta: no se le pide «más lento»
        self.assertIn("cierre #2", defectos[0])
        self.assertIn("50 %", defectos[0])


class PruebasEvaluarVisual(unittest.TestCase):
    def test_sin_respuesta_de_la_vision_no_hay_media_ni_aprobacion(self):
        with tempfile.TemporaryDirectory() as tmp:
            from PIL import Image
            png = os.path.join(tmp, "390_av050_t1.5.png")
            Image.new("RGB", (390, 844), (10, 10, 10)).save(png)
            resultado = ev.evaluar_visual([png], vision=lambda pregunta, ruta: (False, "sin cuota"))
        self.assertIsNone(resultado["media"])
        self.assertFalse(resultado["aprobada"])
        self.assertIn("sin cuota", resultado["sin_juzgar"][0])

    def test_las_notas_de_la_vision_y_los_defectos_llegan_al_resultado(self):
        respuesta = ('{"contraste": 8, "coherencia": 7, "espacio_escala": 9, "tarjetas": 6, '
                     '"defectos": ["el botón no se ve"]}')
        with tempfile.TemporaryDirectory() as tmp:
            from PIL import Image
            png = os.path.join(tmp, "390_av050_t1.5.png")
            Image.new("RGB", (390, 844), (10, 10, 10)).save(png)
            resultado = ev.evaluar_visual([png], vision=lambda pregunta, ruta: (True, respuesta))
        self.assertEqual(resultado["medias"]["contraste"], 8.0)
        self.assertTrue(any("el botón no se ve" in d for d in resultado["defectos"]))
        self.assertFalse(resultado["aprobada"])   # faltan vida y movimiento: no se miden con una sola foto


if __name__ == "__main__":
    unittest.main()
