"""Secciones «Trato» y «Gestos» del Centro (centro/personalizacion.py)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dark_python"))

from centro.personalizacion import SeccionGestos, SeccionTrato, modo_espejo  # noqa: E402
from centro.preferencias import Preferencias  # noqa: E402
from centro.secciones import ErrorSeccion  # noqa: E402


def _prefs():
    return Preferencias(Path(tempfile.mkdtemp()) / "preferences.json")


def _textos(bloques):
    salida = []
    for b in bloques:
        if b.get("tipo") == "parrafo":
            salida.append(b["texto"])
        elif b.get("tipo") == "acciones":
            salida.extend(a["etiqueta"] for a in b["acciones"])
    return salida


class PruebaTrato(unittest.TestCase):
    def setUp(self):
        self.prefs = _prefs()
        self.cambios = 0
        self.sec = SeccionTrato(self.prefs, al_cambiar=self._cambio)

    def _cambio(self):
        self.cambios += 1

    def test_por_defecto_es_senor_y_se_oye_como_ahora(self):
        textos = _textos(self.sec.bloques())
        self.assertIn("✓ Señor", textos)
        self.assertTrue(any("«Listo, señor. ¿Necesita algo más, señor?»" in t for t in textos))

    def test_por_su_nombre_se_guarda_y_se_oye_con_el_nombre(self):
        msg = self.sec.operar("trato_nombre", {"nombre": "  Andy "})
        self.assertIn("Andy", msg)
        self.assertEqual(self.prefs.obtener("ajustes.trato"), {"modo": "nombre", "nombre": "Andy"})
        textos = _textos(self.sec.bloques())
        self.assertTrue(any("«Listo, Andy. ¿Necesita algo más, Andy?»" in t for t in textos))
        self.assertEqual(self.cambios, 1)

    def test_nombres_no_validos_se_rechazan_y_no_guardan_nada(self):
        for malo in ("", "   ", "S2", "<b>Andy</b>", None, 7):
            with self.assertRaises(ErrorSeccion):
                self.sec.operar("trato_nombre", {"nombre": malo})
        self.assertEqual(self.prefs.obtener("ajustes.trato"), {"modo": "senor", "nombre": ""})
        self.assertEqual(self.cambios, 0)

    def test_senora_y_sin_trato_conservan_el_nombre_escrito_antes(self):
        self.sec.operar("trato_nombre", {"nombre": "Andy"})
        self.sec.operar("trato_modo", {"modo": "ninguno"})
        self.assertEqual(self.prefs.obtener("ajustes.trato"), {"modo": "ninguno", "nombre": "Andy"})
        textos = _textos(self.sec.bloques())
        self.assertTrue(any("«Listo. ¿Necesita algo más?»" in t for t in textos))
        self.sec.operar("trato_modo", {"modo": "senora"})
        self.assertEqual(self.prefs.obtener("ajustes.trato")["modo"], "senora")

    def test_modos_desconocidos_y_operaciones_desconocidas(self):
        with self.assertRaises(ErrorSeccion):
            self.sec.operar("trato_modo", {"modo": "jefe"})
        with self.assertRaises(ErrorSeccion):
            self.sec.operar("trato_otra", {})


class PruebaGestos(unittest.TestCase):
    def setUp(self):
        self.prefs = _prefs()
        self.cambios = 0
        self.sec = SeccionGestos(self.prefs, al_cambiar=lambda: setattr(self, "cambios", self.cambios + 1))

    def test_por_defecto_esta_apagado(self):
        self.assertEqual(modo_espejo(self.prefs), "off")
        self.assertIn("✓ Apagado", _textos(self.sec.bloques()))

    def test_cada_modo_se_guarda_y_avisa(self):
        for modo in ("auto", "siempre", "off"):
            self.sec.operar("gestos_espejo", {"modo": modo})
            self.assertEqual(modo_espejo(self.prefs), modo)
        self.assertEqual(self.cambios, 3)

    def test_un_modo_inventado_se_rechaza(self):
        with self.assertRaises(ErrorSeccion):
            self.sec.operar("gestos_espejo", {"modo": "mucho"})
        self.assertEqual(modo_espejo(self.prefs), "off")

    def test_un_valor_guardado_invalido_se_lee_como_apagado(self):
        class Rota:
            def obtener(self, *_):
                return "raro"

        self.assertEqual(modo_espejo(Rota()), "off")


class PruebaPreferenciasAntiguas(unittest.TestCase):
    def test_un_archivo_sin_los_ajustes_nuevos_los_recibe_por_defecto(self):
        import json

        ruta = Path(tempfile.mkdtemp()) / "preferences.json"
        base = Preferencias(ruta).todo()
        base["ajustes"].pop("trato")
        base["ajustes"].pop("espejoGestos")
        ruta.write_text(json.dumps(base), encoding="utf-8")
        recargadas = Preferencias(ruta)
        self.assertEqual(recargadas.obtener("ajustes.trato"), {"modo": "senor", "nombre": ""})
        self.assertEqual(recargadas.obtener("ajustes.espejoGestos"), "off")


if __name__ == "__main__":
    unittest.main()
