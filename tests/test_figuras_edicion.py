"""Pruebas del editor de figuras en segundo plano (fases 3-4 de las figuras editables)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

RAIZ = Path(__file__).resolve().parents[1]
DARK_PYTHON = RAIZ / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from especialistas import figuras_edicion, figuras_kit  # noqa: E402

CODIGO_BASE = "export function crearFigura({ THREE }) {\n  return { actualizar(t, dt) {} };\n}\n"
PARCHE_OK = ("<<<BUSCAR\n  return { actualizar(t, dt) {} };\n===\n"
            "  return { actualizar(t, dt) { /* anillo nuevo */ } };\n>>>REEMPLAZAR")


class PruebasEdicionEnSegundoPlano(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory(dir=RAIZ)
        self.addCleanup(self.temporal.cleanup)
        self.kit = self.temporal.name
        parche_base = patch.object(figuras_kit, "codigo_base", return_value=CODIGO_BASE)
        parche_base.start()
        self.addCleanup(parche_base.stop)

    def _estado(self):
        with open(os.path.join(self.kit, "figuras", "estado.js"), encoding="utf-8") as f:
            texto = f.read()
        return json.loads(texto[texto.index("(") + 1:texto.rindex(")")])

    def _figura(self, id_):
        with open(os.path.join(self.kit, "figuras", f"{id_}.js"), encoding="utf-8") as f:
            return f.read()

    def test_sin_pedido_no_lanza_nada(self):
        hilo = figuras_edicion.editar_en_segundo_plano(self.kit, [{"id": "e1", "base": "estrella", "pedido": ""}])
        self.assertIsNone(hilo)
        self.assertFalse(os.path.isdir(os.path.join(self.kit, "figuras")))

    def test_edicion_aprobada_publica_v2(self):
        proveedor = Mock()
        proveedor.complete.return_value = Mock(content=PARCHE_OK)
        with patch.object(figuras_edicion, "crear_proveedor_trabajo", return_value=proveedor), \
             patch.object(figuras_edicion, "_juzgar_edicion", return_value=(True, [])):
            hilo = figuras_edicion.editar_en_segundo_plano(
                self.kit, [{"id": "e1", "base": "estrella", "pedido": "con un anillo"}], log=lambda *a: None)
            hilo.join(timeout=5)
        self.assertEqual(self._estado(), {"versiones": {"e1": 2}, "terminado": True})
        self.assertIn("anillo nuevo", self._figura("e1"))

    def test_edicion_rechazada_se_queda_en_v1(self):
        proveedor = Mock()
        proveedor.complete.return_value = Mock(content=PARCHE_OK)
        with patch.object(figuras_edicion, "crear_proveedor_trabajo", return_value=proveedor), \
             patch.object(figuras_edicion, "_juzgar_edicion", return_value=(False, ["no cambió nada"])):
            hilo = figuras_edicion.editar_en_segundo_plano(
                self.kit, [{"id": "e1", "base": "estrella", "pedido": "con un anillo"}], log=lambda *a: None)
            hilo.join(timeout=5)
        self.assertEqual(self._estado(), {"versiones": {"e1": 1}, "terminado": True})
        self.assertFalse(os.path.isfile(os.path.join(self.kit, "figuras", "e1.js")),
                         "sin evaluador que lo diga, no se escribe nada propio: la base ya la puso otra parte")

    def test_sin_proveedor_nvidia_termina_igual(self):
        with patch.object(figuras_edicion, "crear_proveedor_trabajo", return_value=None):
            hilo = figuras_edicion.editar_en_segundo_plano(
                self.kit, [{"id": "e1", "base": "estrella", "pedido": "con un anillo"}], log=lambda *a: None)
            hilo.join(timeout=5)
        self.assertEqual(self._estado(), {"versiones": {"e1": 1}, "terminado": True})

    def test_dos_figuras_no_se_mezclan(self):
        proveedor = Mock()
        proveedor.complete.return_value = Mock(content=PARCHE_OK)
        aprobaciones = {"e1": (True, []), "e2": (False, ["no cuaja"])}

        def juzgar(ruta, base, pedido, carpeta_tmp, **kw):
            return aprobaciones["e1" if "e1" in pedido else "e2"]

        with patch.object(figuras_edicion, "crear_proveedor_trabajo", return_value=proveedor), \
             patch.object(figuras_edicion, "_juzgar_edicion", side_effect=juzgar):
            hilo = figuras_edicion.editar_en_segundo_plano(self.kit, [
                {"id": "e1", "base": "estrella", "pedido": "para e1: con un anillo"},
                {"id": "e2", "base": "planeta", "pedido": "para e2: con una luna"},
            ], log=lambda *a: None)
            hilo.join(timeout=5)
        self.assertEqual(self._estado(), {"versiones": {"e1": 2, "e2": 1}, "terminado": True})
        self.assertIn("anillo nuevo", self._figura("e1"))
        self.assertFalse(os.path.isfile(os.path.join(self.kit, "figuras", "e2.js")))


class PruebasJuicioVisual(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory(dir=RAIZ)
        self.addCleanup(self.temporal.cleanup)
        self.ruta_candidata = os.path.join(self.temporal.name, "figura.js")
        with open(self.ruta_candidata, "w", encoding="utf-8") as f:
            f.write(CODIGO_BASE)

    def test_aprobada(self):
        with patch.object(figuras_edicion.os.path, "isfile", return_value=True), \
             patch.object(figuras_edicion.revisor_visual, "revisar_url",
                          return_value={"revisado": True, "aprobado": True, "hallazgos": []}):
            aprobada, hallazgos = figuras_edicion._juzgar_edicion(
                self.ruta_candidata, "estrella", "con un anillo", self.temporal.name)
        self.assertEqual((aprobada, hallazgos), (True, []))

    def test_rechazada_con_hallazgos(self):
        with patch.object(figuras_edicion.os.path, "isfile", return_value=True), \
             patch.object(figuras_edicion.revisor_visual, "revisar_url",
                          return_value={"revisado": True, "aprobado": False, "hallazgos": ["no cambió nada"]}):
            aprobada, hallazgos = figuras_edicion._juzgar_edicion(
                self.ruta_candidata, "estrella", "con un anillo", self.temporal.name)
        self.assertEqual((aprobada, hallazgos), (False, ["no cambió nada"]))

    def test_sin_revisor_no_aprueba_pero_no_es_un_error(self):
        with patch.object(figuras_edicion.os.path, "isfile", return_value=True), \
             patch.object(figuras_edicion.revisor_visual, "revisar_url",
                          return_value={"revisado": False, "motivo_sin_revisar": "sin Electron"}):
            aprobada, hallazgos = figuras_edicion._juzgar_edicion(
                self.ruta_candidata, "estrella", "con un anillo", self.temporal.name)
        self.assertFalse(aprobada)
        self.assertEqual(hallazgos, ["sin Electron"])


class PruebasVistaPrevia(unittest.TestCase):
    def test_la_vista_carga_el_bundle_y_reacciona_a_window_dark_figura(self):
        kit = os.path.dirname(figuras_edicion._VISTA_HTML)
        vista = Path(figuras_edicion._VISTA_HTML).read_text(encoding="utf-8")
        self.assertIn('<script src="three.vista.min.js">', vista)
        self.assertIn("window.DARK_FIGURA = function", vista)
        self.assertTrue(os.path.isfile(os.path.join(kit, "three.vista.min.js")))

    def test_el_bundle_de_vista_corresponde_a_materiales_js(self):
        kit = os.path.dirname(figuras_edicion._VISTA_HTML)
        fuente = Path(kit, "materiales.js").read_text(encoding="utf-8")
        bundle = Path(kit, "three.vista.min.js").read_text(encoding="utf-8")
        # Marca de materiales.js (dentro de un string GLSL, así que el minificador no la toca):
        # si falta en el bundle, alguien cambió materiales.js sin rehacer three.vista.min.js.
        for marca in ("mod289", "crearMateriales", "vec3 estudio(vec3 d, float r)", "USE_INSTANCING", "abanico", "uGrano", "uInt", "uRamas", "uBarniz"):
            self.assertIn(marca, fuente)
            self.assertIn(marca, bundle)
        self.assertIn("SPDX-License-Identifier: MIT", bundle)


if __name__ == "__main__":
    unittest.main()
