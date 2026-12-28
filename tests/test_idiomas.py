"""Idioma de conversación: quién lo decide, qué textos tiene y cómo se elige en el Centro."""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dark_python"))

from centro import Preferencias, SeccionIdioma, idiomas, rutas
from centro.secciones import ErrorSeccion


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        entorno = mock.patch.dict(os.environ, {"DARK_USER_DATA_DIR": str(self.base / "data")})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.prefs = Preferencias(self.base / "p.json")

    def del_instalador(self, contenido: str):
        ruta = rutas.ruta_idioma_instalador()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(contenido, encoding="utf-8")


class TestIdiomaVigente(Base):
    def test_sin_nada_elegido_es_espanol(self):
        self.assertEqual(idiomas.idioma_vigente(self.prefs), "es")
        self.assertEqual(idiomas.idioma_vigente(None), "es")

    def test_vale_lo_que_se_eligio_al_instalar(self):
        self.del_instalador('{"idioma": "en"}')
        self.assertEqual(idiomas.idioma_vigente(self.prefs), "en")

    def test_el_centro_manda_sobre_el_instalador(self):
        self.del_instalador('{"idioma": "en"}')
        self.prefs.establecer("ajustes.idioma", "ur")
        self.assertEqual(idiomas.idioma_vigente(self.prefs), "ur")

    def test_un_archivo_del_instalador_que_no_sirve_deja_espanol(self):
        for contenido in ('{"idioma": "fr"}', "{roto", "[]", '{"idioma": ["en"]}'):
            self.del_instalador(contenido)
            self.assertEqual(idiomas.idioma_vigente(self.prefs), "es", contenido)

    def test_un_idioma_desconocido_no_se_guarda(self):
        with self.assertRaises(ValueError):
            self.prefs.establecer("ajustes.idioma", "fr")

    def test_unas_preferencias_antiguas_siguen_sirviendo(self):
        self.prefs.establecer("ajustes.guiaHablada", False)
        ruta = self.base / "p.json"
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        del datos["ajustes"]["idioma"]
        ruta.write_text(json.dumps(datos), encoding="utf-8")
        antiguas = Preferencias(ruta)
        self.assertEqual(antiguas.errores_de_carga, [])
        self.assertIs(antiguas.obtener("ajustes.guiaHablada"), False)

    def test_solo_el_urdu_va_de_derecha_a_izquierda(self):
        self.assertEqual([i for i in idiomas.IDIOMAS if idiomas.es_rtl(i)], ["ur"])


class TestCatalogo(unittest.TestCase):
    def test_ningun_texto_se_queda_sin_un_idioma(self):
        for clave, por_idioma in idiomas.TEXTOS.items():
            self.assertEqual(set(por_idioma), set(idiomas.IDIOMAS), clave)
            self.assertTrue(all(t.strip() for t in por_idioma.values()), clave)

    def test_los_huecos_coinciden_entre_idiomas(self):
        for clave, por_idioma in idiomas.TEXTOS.items():
            huecos = {i: sorted(re.findall(r"\{(\w*)\}", t)) for i, t in por_idioma.items()}
            self.assertEqual(len({tuple(h) for h in huecos.values()}), 1, f"{clave}: {huecos}")

    def test_rellena_el_texto_en_el_idioma_pedido(self):
        self.assertEqual(idiomas.texto("idioma.actual", "en", nombre="English"), "I am speaking English with you.")

    def test_una_clave_que_no_existe_se_nota(self):
        with self.assertRaises(KeyError):
            idiomas.texto("idioma.no_existe", "es")


class TestSeccionIdioma(Base):
    def seccion(self):
        self.avisos = []
        return SeccionIdioma(self.prefs, al_cambiar=self.avisos.append)

    def botones(self, seccion):
        return [a for b in seccion.bloques() for a in b.get("acciones", [])]

    def test_ofrece_cada_idioma_con_su_propio_nombre(self):
        self.assertEqual([(b["etiqueta"], b["datos"]) for b in self.botones(self.seccion())],
                         [(idiomas.NOMBRES[i], {"idioma": i}) for i in idiomas.IDIOMAS])

    def test_elegir_guarda_avisa_y_contesta_en_el_idioma_nuevo(self):
        s = self.seccion()
        self.assertEqual(s.operar("idioma_elegir", {"idioma": "ur"}), idiomas.texto("idioma.cambiado", "ur"))
        self.assertEqual(self.prefs.obtener("ajustes.idioma"), "ur")
        self.assertEqual(self.avisos, ["ur"])
        self.assertEqual((s.titulo, s.guia), (idiomas.texto("idioma.titulo", "ur"), idiomas.texto("idioma.guia", "ur")))

    def test_un_idioma_desconocido_o_una_operacion_ajena_no_cambian_nada(self):
        s = self.seccion()
        for operacion, datos in (("idioma_elegir", {"idioma": "fr"}), ("idioma_elegir", {}), ("idioma_borrar", {})):
            with self.assertRaises(ErrorSeccion):
                s.operar(operacion, datos)
        self.assertEqual((self.prefs.obtener("ajustes.idioma"), self.avisos), (None, []))


if __name__ == "__main__":
    unittest.main()
