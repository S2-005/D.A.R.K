import ast
import hashlib
import json
import re
"""Idioma de conversación: quién lo decide, qué textos tiene y cómo se elige en el Centro."""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dark_python"))

from centro import director
from centro.guia_hablada import GuiaHablada
from centro import SeccionIdioma, idiomas, rutas
from centro.secciones import ErrorSeccion
from centro.preferencias import Preferencias
from centro.primer_arranque import EstadoPrimerArranque


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        entorno = mock.patch.dict(os.environ, {"DARK_USER_DATA_DIR": str(self.base / "data")})
        entorno.start()
        self.addCleanup(entorno.stop)

    def del_instalador(self, contenido: str):
        ruta = rutas.ruta_idioma_instalador()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(contenido, encoding="utf-8")


class TestIdiomaVigente(Base):
    def test_sin_nada_elegido_es_espanol(self):
        self.assertEqual(idiomas.idioma_vigente(), "es")

    def test_vale_lo_que_se_eligio_al_instalar(self):
        self.del_instalador('{"idioma": "en"}')
        self.assertEqual(idiomas.idioma_vigente(), "en")

    def test_manda_lo_ultimo_que_se_eligio(self):
        self.del_instalador('{"idioma": "en"}')
        SeccionIdioma().operar("idioma_elegir", {"idioma": "ur"})
        self.assertEqual(idiomas.idioma_vigente(), "ur")
        self.del_instalador('{"idioma": "es"}')   # reinstalar eligiendo a propósito
        self.assertEqual(idiomas.idioma_vigente(), "es")

    def test_un_archivo_que_no_sirve_deja_espanol(self):
        for contenido in ('{"idioma": "fr"}', "{roto", "[]", '{"idioma": ["en"]}'):
            self.del_instalador(contenido)
            self.assertEqual(idiomas.idioma_vigente(), "es", contenido)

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
        return SeccionIdioma(al_cambiar=self.avisos.append)

    def botones(self, seccion):
        return [a for b in seccion.bloques() for a in b.get("acciones", [])]

    def test_ofrece_cada_idioma_con_su_propio_nombre(self):
        self.assertEqual([(b["etiqueta"], b["datos"]) for b in self.botones(self.seccion())],
                         [(idiomas.NOMBRES[i], {"idioma": i}) for i in idiomas.IDIOMAS])

    def test_elegir_guarda_avisa_y_contesta_en_el_idioma_nuevo(self):
        s = self.seccion()
        self.assertEqual(s.operar("idioma_elegir", {"idioma": "ur"}), idiomas.texto("idioma.cambiado", "ur"))
        self.assertEqual(idiomas.idioma_vigente(), "ur")
        self.assertEqual(self.avisos, ["ur"])
        self.assertEqual((s.titulo, s.guia), (idiomas.texto("idioma.titulo", "ur"), idiomas.texto("idioma.guia", "ur")))

    def test_un_idioma_desconocido_o_una_operacion_ajena_no_cambian_nada(self):
        s = self.seccion()
        for operacion, datos in (("idioma_elegir", {"idioma": "fr"}), ("idioma_elegir", {}), ("idioma_borrar", {})):
            with self.assertRaises(ErrorSeccion):
                s.operar(operacion, datos)
        self.assertEqual((idiomas.idioma_vigente(), self.avisos), ("es", []))


class TestInstaladorTraducido(unittest.TestCase):
    """La pantalla del instalador traduce con `tr("frase en español", …)` sobre su tabla `TRAD`."""

    @classmethod
    def setUpClass(cls):
        raiz = Path(__file__).resolve().parents[1]
        cls.pagina = (raiz / "DarkInstaller" / "ui" / "instalador.html").read_text(encoding="utf-8")
        cls.condiciones = (raiz / "docs" / "installer" / "CONDICIONES_PUBLIC_PREVIEW.md").read_text(encoding="utf-8")
        bloque = re.search(r"const TRAD = (\{.*?\n\});", cls.pagina, re.S)
        cls.tabla = json.loads(bloque.group(1)) if bloque else {}

    def frases(self):
        usadas = [json.loads(f'"{m}"') for m in re.findall(r'\btr\("((?:[^"\\]|\\.)*)"', self.pagina)]
        listas = re.findall(r"const (?:PARTES_APP|PASOS_QUITAR) = \[(.*?)\n\];", self.pagina, re.S)
        for lista in listas:
            usadas += re.findall(r'(?:nombre|corto): "([^"]*)"', lista)
        return usadas

    def test_cada_frase_esta_en_ingles_y_urdu_con_los_mismos_huecos(self):
        frases = self.frases()
        self.assertGreater(len(frases), 100)
        faltan = sorted({f for f in frases if len(self.tabla.get(f, [])) != 2 or not all(self.tabla[f])})
        self.assertEqual(faltan, [])
        for es, traducidas in self.tabla.items():
            for otra in traducidas:
                self.assertEqual(sorted(re.findall(r"\{\d\}", otra)), sorted(re.findall(r"\{\d\}", es)), es)

    def test_las_condiciones_traducidas_son_las_del_texto_vigente(self):
        """Si cambian las condiciones firmadas, hay que volver a traducirlas."""
        huella = hashlib.sha256(self.condiciones.replace("\r\n", "\n").encode("utf-8")).hexdigest()
        self.assertIn(f'const CONDICIONES_HUELLA = "{huella}"', self.pagina)
        version = re.search(r"\*\*Versión:\*\* (\S+)", self.condiciones).group(1)
        self.assertRegex(self.pagina, rf'CONDICIONES = \{{\s*"{re.escape(version)}":')


class TestMensajesDelInstalador(unittest.TestCase):
    """Los mensajes que manda .NET pasan por `Textos.T("frase en español", …)`."""

    def test_cada_mensaje_esta_en_ingles_y_urdu_con_los_mismos_huecos(self):
        carpeta = Path(__file__).resolve().parents[1] / "DarkSetup" / "Instalacion"
        codigo = "".join(p.read_text(encoding="utf-8-sig") for p in carpeta.glob("*.cs"))
        tabla = {es: (en, ur) for es, en, ur in re.findall(r'\["([^"]+)"\] = \("([^"]+)", "([^"]+)"\),', codigo)}
        usadas = re.findall(r'Textos\.T\("([^"]+)"', codigo)
        self.assertGreater(len(usadas), 30)
        self.assertEqual(sorted(set(usadas) - set(tabla)), [])
        for es, traducidas in tabla.items():
            for otra in traducidas:
                self.assertEqual(sorted(re.findall(r"\{\d\}", otra)), sorted(re.findall(r"\{\d\}", es)), es)


class TestPrimerArranqueTraducido(Base):
    def test_cada_guia_del_recorrido_esta_en_ingles_y_urdu(self):
        frases = [texto for texto, _foco in director.GUIA_PASO.values()] + [director.GUIA_CLAVES, director.GUIA_RESUMEN]
        for idioma in ("en", "ur"):
            self.assertEqual([f for f in frases if idiomas.traducir(f, idioma) == f], [], idioma)
        self.assertEqual(idiomas.traducir(frases[0], "es"), frases[0])
        self.assertEqual(idiomas.traducir("Una frase sin traducir.", "ur"), "Una frase sin traducir.")

    def test_sin_voz_del_idioma_la_guia_no_la_lee_una_voz_en_espanol(self):
        class Windows:
            def listar(self):
                return [("Helena", "es-ES"), ("Zira", "en-US")]

        guia = GuiaHablada(windows=Windows(), salida=object(), log=lambda *_: None)
        self.assertEqual(guia._elegir_voz_windows(), "Helena")
        self.del_instalador('{"idioma": "en"}')
        self.assertEqual(guia._elegir_voz_windows(), "Zira")
        self.del_instalador('{"idioma": "ur"}')
        self.assertIsNone(guia._elegir_voz_windows())


def frases_del_centro() -> list[str]:
    """Todo literal de `centro/` que puede llegar a la pantalla, con los huecos de las f-strings como {0}, {1}…"""
    parece = re.compile(r"[áéíóúñ¿¡«]|\b(el|la|los|las|de|del|que|con|para|sin|una?|su|sus|no|se|lo|ya|al)\b", re.I)
    frases: dict[str, None] = {}
    for archivo in sorted((Path(__file__).resolve().parents[1] / "dark_python" / "centro").glob("*.py")):
        if archivo.name == "idiomas.py":
            continue
        arbol = ast.parse(archivo.read_text(encoding="utf-8-sig"))
        fuera = {id(n.body[0].value) for n in ast.walk(arbol)
                 if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}
        fuera |= {id(v) for n in ast.walk(arbol) if isinstance(n, ast.JoinedStr) for v in n.values}
        fuera |= {id(a) for n in ast.walk(arbol) if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) in ("print", "_log", "compile", "KeyError", "ValueError") for a in n.args}
        for nodo in ast.walk(arbol):
            if id(nodo) in fuera:
                continue
            if isinstance(nodo, ast.JoinedStr):
                partes, hueco = [], 0
                for v in nodo.values:
                    if isinstance(v, ast.Constant):
                        partes.append(v.value)
                    else:
                        partes.append("{%d}" % hueco)
                        hueco += 1
                texto = "".join(partes)
            elif isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
                texto = nodo.value
            else:
                continue
            visible = re.sub(r"\{\d\}", "", texto).strip()
            if (" " in visible and parece.search(visible)) or re.fullmatch(r"[A-ZÁÉÍÓÚ¿¡][a-záéíóúñ]+", visible):
                frases[texto] = None
    return list(frases)


class TestCentroTraducido(unittest.TestCase):
    def test_cada_frase_del_centro_esta_en_ingles_y_urdu(self):
        tabla = idiomas.tabla()
        frases = frases_del_centro()
        self.assertEqual([f for f in frases if f not in tabla], [])
        for es in frases:
            for otra in tabla[es]:
                self.assertTrue(otra, es)
                self.assertEqual(sorted(re.findall(r"\{\d\}", otra)), sorted(re.findall(r"\{\d\}", es)), es)

    def test_la_carga_se_traduce_entera_con_sus_huecos_y_sin_tocar_identificadores(self):
        tabla = {"Atrás": ("Back", "پیچھے"), "Quedan {0} de {1}.": ("{0} of {1} left.", "{1} میں سے {0} باقی۔")}
        carga = {"id": "Atrás", "titulo": "Atrás", "bloques": [{"parrafo": "Quedan 2 de 5.", "n": 3}], "otro": "Mi gato"}
        with mock.patch.object(idiomas, "tabla", lambda: tabla):
            self.assertEqual(idiomas.traducir_carga(carga, "en"),
                             {"id": "Atrás", "titulo": "Back", "bloques": [{"parrafo": "2 of 5 left.", "n": 3}], "otro": "Mi gato"})
            self.assertEqual(idiomas.traducir_carga(carga, "es"), carga)


    def test_el_centro_entrega_la_pantalla_en_el_idioma_vigente(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with mock.patch.dict(os.environ, {"DARK_USER_DATA_DIR": str(base / "data")}):
                d = director.DirectorCentro(Preferencias(base / "p.json"), EstadoPrimerArranque(base / "f.json"),
                                            capacidades=lambda: None)
                ruta = rutas.ruta_idioma_instalador()
                ruta.parent.mkdir(parents=True, exist_ok=True)
                antes = [s["titulo"] for s in d.datos()["secciones"]]
                ruta.write_text('{"idioma": "en"}', encoding="utf-8")
                despues = [s["titulo"] for s in d.datos()["secciones"]]
        self.assertEqual(despues, [idiomas.traducir(t, "en") for t in antes])
        self.assertNotEqual(despues, antes)


if __name__ == "__main__":
    unittest.main()
