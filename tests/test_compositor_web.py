"""Pruebas del compositor de webs con piezas: parches, reparaciones, topes y entrega, con un modelo guionizado
y sin Electron (la verificación, las capturas y la visión se sustituyen)."""
import json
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

from especialistas import compositor_web as cw  # noqa: E402
from especialistas import evaluador_web, piezas_kit  # noqa: E402

WEB = {
    "titulo": "Barbería La Zona",
    "direccion": {"fondo": "#0b0a09", "figura": "#e8d9c0", "acento": "#5ce1e6",
                  "letras": {"titular": "Anton", "texto": "Figtree"}, "radio": 28, "escala": "contenida",
                  "juego": "sereno"},
    "bloques": [
        {"pieza": "portada-tipografica", "contenido": {
            "linea_a": "Barbería La Zona", "linea_b": "Corte, barba y calma.", "bajada": "Calle Embajadores 41."}},
        {"pieza": "cierre", "contenido": {"frase": "Tu silla te espera.", "boton": "Reservar", "nota": "Embajadores 41"}},
    ],
}
LIMPIO = {"errores_consola": [], "ocultos": [], "titulares": [], "fps": {}, "bloques": [], "recorrible": 0}
APROBADA = {"medias": {k: 8 for k in evaluador_web.CRITERIOS}, "media": 8.0, "aprobada": True, "defectos": []}
SUSPENDIDA = {"medias": {k: 6 for k in evaluador_web.CRITERIOS}, "media": 6.0, "aprobada": False,
              "defectos": ["el botón no se ve"]}


class ModeloGuionizado:
    """Responde en orden lo que se le da; si se acaba, repite la última."""

    def __init__(self, *respuestas):
        self.respuestas, self.llamadas = list(respuestas), []

    def __call__(self, system, user, json_=False, max_tokens=None):
        self.llamadas.append({"system": system, "user": user, "json": json_})
        r = self.respuestas.pop(0) if len(self.respuestas) > 1 else self.respuestas[0]
        return r if isinstance(r, tuple) else (True, r)


class PruebasParches(unittest.TestCase):
    def test_parsear_edicion_admite_la_cabecera_en_negrita_y_con_comillas(self):
        texto = "PLAN: algo\n**ARCHIVO:** `piezas/cierre/pieza.css`\n<<<BUSCAR\na\n===\nb\n>>>REEMPLAZAR\n"
        plan, grupos = cw.parsear_edicion(texto)
        self.assertEqual(plan, "PLAN: algo")
        self.assertEqual(list(grupos), ["piezas/cierre/pieza.css"])

    def test_normalizar_parches_repone_el_cierre_que_falta_antes_del_siguiente_bloque(self):
        cuerpo = "<<<BUSCAR\na\n===\nb\n<<<BUSCAR\nc\n===\nd\n>>>REEMPLAZAR\n"
        nuevo, fallos = cw.aplicar_parches("a c", cw.normalizar_parches(cuerpo))
        self.assertEqual((nuevo, fallos), ("b d", []))

    def test_quita_los_numeros_de_linea_que_el_modelo_copio(self):
        cuerpo = "<<<BUSCAR\n   3| hola\n===\n   3| adiós\n>>>REEMPLAZAR\n"
        nuevo, _ = cw.aplicar_parches("hola", cw.normalizar_parches(cuerpo))
        self.assertEqual(nuevo, "adiós")

    def test_un_buscar_que_casa_dos_veces_no_se_aplica(self):
        nuevo, fallos = cw.aplicar_parches("x x", "<<<BUSCAR\nx\n===\ny\n>>>REEMPLAZAR")
        self.assertIsNone(nuevo)
        self.assertIn("2 veces", fallos[0])

    def test_localizar_culpable_por_linea_y_por_pieza_oculta(self):
        mapa = [{"archivo": "piezas/cierre/pieza.js", "desde": 100, "hasta": 140}, {"archivo": "propio.js", "desde": 141, "hasta": 150}]
        self.assertEqual(cw.localizar_culpable(["boom (pagina.js:105)"], mapa), ("piezas/cierre/pieza.js", 6))
        self.assertEqual(cw.localizar_culpable(["boom (pagina.js:145)"], mapa), ("propio.js", 5))
        self.assertEqual(cw.localizar_culpable(["elemento [cifra-viva#2] p"], mapa), ("piezas/cifra-viva/pieza.js", None))
        self.assertEqual(cw.localizar_culpable(["nada"], mapa), (None, None))


class PruebasAplicarEdicion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.editadas = os.path.join(self.tmp.name, "editadas")
        piezas_kit.copiar_piezas(WEB, self.editadas)

    def _css(self, pieza="cierre"):
        with open(os.path.join(self.editadas, pieza, "pieza.css"), encoding="utf-8") as f:
            return f.read()

    def test_es_todo_o_nada_por_archivo(self):
        original = self._css()
        linea = next(l for l in original.splitlines() if l.strip())
        texto = (f"ARCHIVO: piezas/cierre/pieza.css\n<<<BUSCAR\n{linea}\n===\n{linea}\n/* ok */\n>>>REEMPLAZAR\n"
                 "ARCHIVO: piezas/portada-tipografica/pieza.css\n<<<BUSCAR\nno existe esto\n===\nx\n>>>REEMPLAZAR\n")
        aplicados, fallos = cw.aplicar_edicion(texto, self.editadas, WEB)
        self.assertEqual(aplicados, ["piezas/cierre/pieza.css"])
        self.assertEqual(list(fallos), ["piezas/portada-tipografica/pieza.css"])
        self.assertIn("/* ok */", self._css())

    def test_no_deja_editar_piezas_que_no_son_de_la_web(self):
        texto = "ARCHIVO: piezas/cifra-viva/pieza.css\n<<<BUSCAR\na\n===\nb\n>>>REEMPLAZAR\n"
        aplicados, fallos = cw.aplicar_edicion(texto, self.editadas, WEB)
        self.assertEqual(aplicados, [])
        self.assertIn("no editable", fallos["piezas/cifra-viva/pieza.css"])

    def test_un_js_con_error_de_sintaxis_no_se_escribe(self):
        with open(os.path.join(self.editadas, "cierre", "pieza.js"), encoding="utf-8") as f:
            antes = f.read()
        texto = "ARCHIVO: propio.js\n```js\nfunction ( {\n```\n"
        aplicados, fallos = cw.aplicar_edicion(texto, self.editadas, WEB)
        self.assertEqual(aplicados, [])
        self.assertIn("sintaxis", fallos["propio.js"])
        self.assertFalse(os.path.exists(os.path.join(self.editadas, "propio.js")))
        with open(os.path.join(self.editadas, "cierre", "pieza.js"), encoding="utf-8") as f:
            self.assertEqual(f.read(), antes)

    def test_propio_js_completo_en_un_bloque_se_escribe(self):
        aplicados, fallos = cw.aplicar_edicion("ARCHIVO: propio.js\n```js\nwindow.__x = 1;\n```\n", self.editadas, WEB)
        self.assertEqual((aplicados, fallos), (["propio.js"], {}))


class PruebasComponer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.destino = os.path.join(self.tmp.name, "web")
        self.historial = os.path.join(self.tmp.name, "historial.json")
        for nombre, valor in (("verificar", LIMPIO),):
            p = patch.object(evaluador_web, nombre, return_value=dict(valor))
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(evaluador_web, "capturar_web", return_value=["x.png"])
        p.start()
        self.addCleanup(p.stop)

    def _compositor(self, modelo, **kw):
        return cw.CompositorWeb(modelo, vision=lambda p, r: (True, "{}"), historial_ruta=self.historial,
                                log=lambda *a: None, esperar=lambda s: None, **kw)

    def _evaluacion(self, *evaluaciones):
        return patch.object(evaluador_web, "evaluar_visual", side_effect=list(evaluaciones))

    def test_una_ronda_aprobada_entrega_esa_web_y_guarda_la_direccion_en_el_historial(self):
        modelo = ModeloGuionizado(json.dumps(WEB), "SIN CAMBIOS")
        with self._evaluacion(APROBADA):
            informe = self._compositor(modelo).componer("una barbería", self.destino)
        self.assertEqual(informe["parada"], "APROBADA")
        self.assertTrue(informe["entrega"].endswith(os.path.join("ronda_1", "web")))
        self.assertTrue(os.path.isfile(os.path.join(informe["entrega"], "index.html")))
        self.assertEqual(informe["peticiones"], {"escritor": 2, "reparaciones_tecnicas": 0})
        with open(self.historial, encoding="utf-8") as f:
            self.assertEqual(json.load(f)[0]["direccion"]["fondo"], "#0b0a09")

    def test_la_composicion_invalida_se_reintenta_con_sus_errores_y_luego_se_rinde(self):
        malo = json.dumps({**WEB, "bloques": [{"pieza": "inventada", "contenido": {}}]})
        modelo = ModeloGuionizado(malo)
        informe = self._compositor(modelo).componer("x", self.destino)
        self.assertEqual(informe["parada"], "COMPOSICION_INVALIDA")
        self.assertIsNone(informe["entrega"])
        self.assertEqual(len(modelo.llamadas), 1 + cw.MAX_REINTENTOS_WEB)
        self.assertIn("inventada", modelo.llamadas[1]["user"])   # el segundo intento lleva los errores

    def test_las_reparaciones_tecnicas_no_cuentan_para_el_tope(self):
        with open(os.path.join(piezas_kit.PIEZAS, "cierre", "pieza.css"), encoding="utf-8") as f:
            linea = next(l for l in f.read().splitlines() if l.strip())
        reparacion = f"ARCHIVO: piezas/cierre/pieza.css\n<<<BUSCAR\n{linea}\n===\n{linea}\n>>>REEMPLAZAR\n"
        modelo = ModeloGuionizado(json.dumps(WEB), "SIN CAMBIOS", reparacion)
        fallo = dict(LIMPIO, errores_consola=["boom (pagina.js:5)"])
        with patch.object(evaluador_web, "verificar", side_effect=[dict(LIMPIO), fallo, dict(LIMPIO)]), \
                self._evaluacion(APROBADA):
            informe = self._compositor(modelo, max_peticiones=2).componer("x", self.destino)
        self.assertEqual(informe["parada"], "APROBADA")
        self.assertEqual(informe["peticiones"], {"escritor": 2, "reparaciones_tecnicas": 1})

    def test_el_tope_de_peticiones_corta_y_entrega_la_ultima_que_funcionaba(self):
        modelo = ModeloGuionizado(json.dumps(WEB), "SIN CAMBIOS")
        with self._evaluacion(SUSPENDIDA):
            informe = self._compositor(modelo, max_peticiones=2).componer("x", self.destino)
        self.assertEqual(informe["parada"], "LIMITE_PETICIONES")
        self.assertTrue(informe["entrega"])
        self.assertTrue(os.path.isfile(os.path.join(informe["entrega"], "index.html")))

    def test_si_todas_las_rondas_fallan_la_tecnica_se_entrega_la_base_sin_editar(self):
        modelo = ModeloGuionizado(json.dumps(WEB), "SIN CAMBIOS", "sin parches válidos")
        roto = dict(LIMPIO, errores_consola=["boom"])
        with patch.object(evaluador_web, "verificar", side_effect=[dict(LIMPIO)] + [roto] * 40):
            informe = self._compositor(modelo, rondas=1).componer("x", self.destino)
        self.assertEqual(informe["parada"], "RONDAS_AGOTADAS")
        self.assertTrue(informe["entrega"].endswith("base"))
        self.assertTrue(any("última versión que funcionaba" in a for a in informe["avisos"]))

    def test_un_modelo_que_no_responde_para_con_su_motivo_y_no_lanza(self):
        modelo = ModeloGuionizado((False, "cuota diaria agotada"))
        informe = self._compositor(modelo).componer("x", self.destino)
        self.assertEqual(informe["parada"], "ERROR_MODELO")
        self.assertTrue(any("cuota diaria agotada" in a for a in informe["avisos"]))

    def test_sin_modelo_de_vision_se_entrega_con_solo_la_verificacion_tecnica(self):
        modelo = ModeloGuionizado(json.dumps(WEB), "SIN CAMBIOS")
        sin_vision = {"medias": {}, "media": None, "aprobada": False, "defectos": [], "sin_juzgar": ["x"]}
        with self._evaluacion(sin_vision):
            informe = self._compositor(modelo).componer("x", self.destino)
        self.assertEqual(informe["parada"], "SIN_VISION")
        self.assertTrue(informe["entrega"])

    def test_una_ronda_que_empeora_se_descarta_y_la_siguiente_parte_de_la_mejor(self):
        modelo = ModeloGuionizado(json.dumps(WEB), "SIN CAMBIOS")
        mejor, peor = dict(SUSPENDIDA, media=6.5), dict(SUSPENDIDA, media=5.0)
        with self._evaluacion(mejor, peor, APROBADA):
            informe = self._compositor(modelo, max_peticiones=9).componer("x", self.destino)
        self.assertEqual(informe["parada"], "APROBADA")
        self.assertIn("descartada", informe["rondas"][1])
        self.assertTrue(any("BAJÓ la nota" in l["user"] for l in modelo.llamadas))


class PruebasEnlacesInventados(unittest.TestCase):
    def web(self, enlace):
        return {"bloques": [{"pieza": "cierre", "contenido": {"enlace": enlace}}]}

    def test_un_numero_que_el_plan_no_da_se_quita(self):
        web = self.web("https://wa.me/573009998877")
        self.assertEqual(cw.quitar_enlaces_inventados(web, "WhatsApp +57 300 123 4567"),
                         ["https://wa.me/573009998877"])
        self.assertEqual(web["bloques"][0]["contenido"]["enlace"], "")

    def test_un_numero_que_el_plan_da_se_conserva(self):
        web = self.web("https://wa.me/573001234567")
        self.assertEqual(cw.quitar_enlaces_inventados(web, "WhatsApp +57 300 123 4567"), [])
        self.assertEqual(web["bloques"][0]["contenido"]["enlace"], "https://wa.me/573001234567")

    def test_un_ancla_siempre_vale(self):
        self.assertEqual(cw.quitar_enlaces_inventados(self.web("#cita"), ""), [])


if __name__ == "__main__":
    unittest.main()
