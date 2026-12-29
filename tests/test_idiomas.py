import ast
import hashlib
import json
import threading
import types
import re
"""Idioma de conversación: quién lo decide, qué textos tiene y cómo se elige en el Centro."""
import os
import re
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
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
        self.assertEqual([(b["etiqueta"], b["datos"]) for b in self.botones(self.seccion()) if "idioma" in b["datos"]],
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

    def test_un_nombre_que_no_esta_en_el_diccionario_no_vuelve_a_preparar_las_plantillas(self):
        """Voces y modelos van en cada pantalla: preparar de cero cientos de plantillas por cada uno
        dejaba el Centro varios segundos sin cambiar tras elegir inglés."""
        idiomas.traducir("Microsoft Zira Desktop", "en")
        with mock.patch.object(idiomas.re, "compile", wraps=re.compile) as preparadas:
            self.assertEqual(idiomas.traducir("qwen3:8b", "en"), "qwen3:8b")
        self.assertEqual(preparadas.call_count, 0)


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


class TestDeteccion(Base):
    def test_reconoce_el_idioma_de_una_frase_clara(self):
        self.assertEqual(idiomas.detectar_idioma("can you open the music for me please"), "en")
        self.assertEqual(idiomas.detectar_idioma("ڈارک میرے لیے موسیقی چلا دو"), "ur")
        self.assertEqual(idiomas.detectar_idioma("oye dark ponme la música que me gusta"), "es")

    def test_con_poca_cosa_o_mezcla_no_se_atreve(self):
        for frase in ("open spotify", "ok", "", "pon the game of thrones en la tele", "Undertale Deltarune Hollow Knight"):
            self.assertIsNone(idiomas.detectar_idioma(frase), frase)

    def test_cambia_solo_y_deja_de_hacerlo_cuando_se_elige_a_mano(self):
        self.del_instalador('{"idioma": "es"}')
        self.assertTrue(idiomas.aplicar_deteccion("en"))
        self.assertEqual(idiomas.idioma_vigente(), "en")
        SeccionIdioma().operar("idioma_elegir", {"idioma": "ur"})
        self.assertFalse(idiomas.deteccion_activa())
        self.assertFalse(idiomas.aplicar_deteccion("es"))
        self.assertEqual(idiomas.idioma_vigente(), "ur")

    def test_la_deteccion_se_enciende_y_apaga_en_el_centro(self):
        seccion = SeccionIdioma()
        self.assertTrue(idiomas.deteccion_activa())
        seccion.operar("idioma_detectar", {"activa": False})
        self.assertFalse(idiomas.deteccion_activa())
        seccion.operar("idioma_detectar", {"activa": True})
        self.assertTrue(idiomas.deteccion_activa())
        self.assertIn("idioma_detectar", repr(seccion.bloques()))

    def test_al_oir_pide_confianza_y_varias_palabras(self):
        self.assertEqual(idiomas.idioma_oido("en", 0.95, "what time is it now"), "en")
        self.assertEqual(idiomas.idioma_oido("hi", 0.9, "मेरे लिए संगीत चलाओ"), "ur")
        self.assertIsNone(idiomas.idioma_oido("en", 0.5, "what time is it now"))
        self.assertIsNone(idiomas.idioma_oido("en", 0.99, "okay"))
        self.assertIsNone(idiomas.idioma_oido("fr", 0.99, "quelle heure est il"))


class TestVozPorIdioma(Base):
    def cadena(self, asignada=(), politica="", windows=(), vigente="es"):
        from voz.tts_cadena import TtsPorCadena

        class Prefs:
            def obtener(_, clave, defecto=None):
                if clave == "asignaciones.vozSalida.principal":
                    return {"cadena": [r["id"] for r in asignada], "politica": politica}
                return list(asignada) if clave == "bibliotecas.voces" else defecto

        class Windows:
            def listar(_):
                return list(windows)

        return TtsPorCadena(None, Prefs, lambda _p: "", lambda: None, windows=Windows(), log=lambda *a: None,
                            idioma=lambda: vigente)

    DAVID = {"id": "voz:sistema:Helena", "origen": "sistema", "voz": "Helena"}

    def nombres(self, cadena, frase):
        return [t.nombre for t in cadena._candidatos(frase)]

    def test_en_espanol_manda_la_voz_elegida(self):
        c = self.cadena([self.DAVID], windows=[("Helena", "es-ES"), ("Zira", "en-US")])
        self.assertEqual(self.nombres(c, "Listo, señor, ya lo hice."), ["Windows/Helena"])

    def test_una_frase_en_ingles_usa_una_voz_inglesa(self):
        c = self.cadena([self.DAVID], windows=[("Helena", "es-ES"), ("Zira", "en-US")], vigente="en")
        self.assertEqual(self.nombres(c, "I have opened the music for you."), ["Windows/Zira", "Edge/en-US-GuyNeural"])

    def test_una_frase_en_urdu_usa_la_voz_urdu_aunque_no_haya_nada_elegido(self):
        c = self.cadena(vigente="ur")
        self.assertTrue(c.hay_cadena())
        self.assertEqual(self.nombres(c, "میں نے موسیقی چلا دی ہے۔"), ["Edge/ur-PK-AsadNeural"])

    def test_sin_ninguna_voz_en_espanol_una_respuesta_en_espanol_no_queda_muda(self):
        c = self.cadena(windows=[("Zira", "en-US")], vigente="en")
        self.assertEqual(self.nombres(c, "Ya quedó puesta la canción."), ["Edge/es-EC-LuisNeural"])

    def test_solo_local_nunca_sale_a_internet(self):
        c = self.cadena([self.DAVID], "solo_local", [("Helena", "es-ES")], "ur")
        self.assertEqual(self.nombres(c, "میں نے موسیقی چلا دی ہے۔"), [])

    def test_una_respuesta_en_espanol_no_se_lee_con_voz_extranjera(self):
        c = self.cadena([self.DAVID], windows=[("Helena", "es-ES")], vigente="ur")
        self.assertEqual(self.nombres(c, "Ya quedó puesta la canción."), ["Windows/Helena"])


class TestNucleoOye(Base):
    def nucleo(self, *respuestas, detecta=True):
        from nucleo.dark_nucleo import DarkNucleo

        pedidos, cambios = [], []

        class Stt:
            detecta_idioma = detecta

            def transcribir_wav(_, wav, language="es", prompt="", timeout=None):
                pedidos.append((language, prompt))
                return respuestas[len(pedidos) - 1]

        n = DarkNucleo.__new__(DarkNucleo)
        n._stt_local = Stt()
        n._tras_cambio_idioma = cambios.append
        return n, pedidos, cambios

    def test_en_ingles_oye_en_ingles_y_sin_las_pistas_en_espanol(self):
        self.del_instalador('{"idioma": "en", "auto": false}')
        n, pedidos, _ = self.nucleo({"ok": True, "texto": "hello there"})
        n._oir_local(b"", None)
        self.assertEqual(pedidos, [("en", "")])

    def test_si_oye_con_seguridad_otro_idioma_cambia(self):
        n, pedidos, cambios = self.nucleo({"ok": True, "texto": "what time is it", "idioma": "en", "probabilidad": 0.95})
        self.assertEqual(n._oir_local(b"", None)["texto"], "what time is it")
        self.assertEqual((pedidos[0][0], cambios, idiomas.idioma_vigente()), (None, ["en"], "en"))

    def test_si_duda_vuelve_a_oir_en_el_idioma_elegido(self):
        n, pedidos, cambios = self.nucleo({"ok": True, "texto": "kay ora es", "idioma": "pt", "probabilidad": 0.4},
                                          {"ok": True, "texto": "qué hora es"})
        self.assertEqual(n._oir_local(b"", None)["texto"], "qué hora es")
        self.assertEqual([p[0] for p in pedidos], [None, "es"])
        self.assertEqual(cambios, [])

    def test_el_reconocedor_que_no_detecta_recibe_el_idioma_elegido(self):
        self.del_instalador('{"idioma": "en"}')
        n, pedidos, _ = self.nucleo({"ok": True, "texto": "hi"}, detecta=False)
        n._oir_local(b"", None)
        self.assertEqual([p[0] for p in pedidos], ["en"])

    def test_escribir_en_otro_idioma_tambien_cambia(self):
        n, _p, cambios = self.nucleo()
        n._detectar_en_texto("can you open the music for me please")
        n._detectar_en_texto("open spotify")
        self.assertEqual(cambios, ["en"])


class TestSeguridadEnLosTresIdiomas(unittest.TestCase):
    def test_si_y_no(self):
        from nucleo.confirmacion import interpretar_respuesta

        for si in ("yes", "yeah, go ahead and confirm", "sure", "ہاں", "جی ہاں", "بالکل", "ٹھیک ہے"):
            self.assertEqual(interpretar_respuesta(si), "afirmativo", si)
        for no in ("no", "cancel it", "stop", "نہیں", "جی نہیں", "منسوخ کرو", "رکو"):
            self.assertEqual(interpretar_respuesta(no), "negativo", no)
        for duda in ("don't confirm", "not sure", "ٹھیک نہیں", "what time is it", "مت بھیجو ٹھیک"):
            self.assertNotEqual(interpretar_respuesta(duda), "afirmativo", duda)

    def test_callar_y_detener(self):
        from nucleo.dark_nucleo import DarkNucleo

        clase = DarkNucleo._clasificar_interrupcion
        for frase in ("stop", "Dark, stop please", "enough", "رکو", "ڈارک رک جاؤ", "بس کرو"):
            self.assertEqual(clase(frase), "detener", frase)
        for frase in ("quiet", "be quiet", "shut up", "خاموش", "چپ رہو", "خاموش ہو جاؤ۔"):
            self.assertEqual(clase(frase), "callar", frase)
        for orden in ("stop the music at ten", "بس اسٹاپ کہاں ہے"):
            self.assertIsNone(clase(orden), orden)

    def test_las_ordenes_destructivas_se_bloquean(self):
        from nucleo.dark_nucleo import DarkNucleo

        destructiva = DarkNucleo._es_comando_terminal_destructivo
        for frase in ("format the disk", "please wipe my drive", "format drive c", "ڈسک فارمیٹ کر دو",
                      "میری ڈرائیو کو فارمیٹ کریں", "پارٹیشن مٹا دو"):
            self.assertTrue(destructiva(frase), frase)
        for frase in ("what format is this file", "ڈرائیو میں کیا ہے", "change the date format"):
            self.assertFalse(destructiva(frase), frase)

    def test_cancelar_un_recordatorio(self):
        from conexiones.calendario import es_cancelacion

        for frase in ("cancel", "never mind", "منسوخ کریں", "رہنے دو"):
            self.assertTrue(es_cancelacion(frase), frase)


class TestElModeloContestaEnElIdioma(Base):
    def test_la_instruccion_depende_del_idioma(self):
        self.assertEqual(idiomas.instruccion_idioma(), "")
        self.del_instalador('{"idioma": "en"}')
        self.assertIn("English", idiomas.instruccion_idioma())
        self.del_instalador('{"idioma": "ur"}')
        self.assertIn("Urdu", idiomas.instruccion_idioma())
        self.assertIn("آپ", idiomas.instruccion_idioma())

    def test_fuera_del_espanol_toda_frase_pasa_por_el_elegidor_de_herramientas(self):
        from especialistas.especialista_conversacional import EspecialistaConversacional

        parece = EspecialistaConversacional.__new__(EspecialistaConversacional)._parece_comando_desconocido
        self.assertFalse(parece("turn the lights down"))
        self.del_instalador('{"idioma": "en"}')
        self.assertTrue(parece("turn the lights down"))


class TestOrdenesEnOtrosIdiomas(Base):
    CASOS = {
        ("what time is it?", "ابھی کیا وقت ہوا ہے؟"): ("hora", {}),
        ("Dark, what day is it today", "آج کیا تاریخ ہے"): ("fecha", {}),
        ("open the calculator please", "ڈارک، کیلکولیٹر کھول دو"): ("abrir_aplicacion", {"nombre": "calculadora"}),
        ("close spotify", "spotify بند کرو"): ("cerrar_aplicacion", {"nombre": "spotify"}),
        ("turn the volume up", "آواز بڑھاؤ"): ("ajustar_volumen_musica", {"direccion": "up"}),
        ("volume down", "آواز کم کر دو"): ("ajustar_volumen_musica", {"direccion": "down"}),
        ("mute", "آواز بند کرو"): ("ajustar_volumen_musica", {"mute": True}),
        ("set the volume to 30", "آواز 30 کر دو"): ("ajustar_volumen_musica", {"nivel": 30}),
        ("stop the music", "گانا بند کرو"): ("detener_musica", {}),
        ("play Bohemian Rhapsody", "Bohemian Rhapsody چلا دو"): ("reproducir_musica", {"query": "Bohemian Rhapsody"}),
        ("search the web for cheap flights", "cheap flights تلاش کرو"): ("investigar", {"query": "cheap flights"}),
        ("check my email", "میری ای میل چیک کرو"): ("revisar_correo", {}),
        ("read the latest email", "آخری ای میل پڑھو"): ("leer_correo", {}),
        ("what's on my calendar today", "آج میرے کیلنڈر میں کیا ہے"): ("consultar_agenda", {"cuando": "hoy"}),
        ("do i have anything on my agenda tomorrow", "کل میرے کیلنڈر میں کیا ہے"): ("consultar_agenda", {"cuando": "mañana"}),
        ("find the file budget", "budget فائل تلاش کرو"): ("buscar_archivo", {"nombre": "budget"}),
        ("show me pictures of mountains", "mountains کی تصویریں دکھاؤ"): ("buscar_imagenes", {"query": "mountains"}),
        ("open youtube in the browser", "youtube براؤزر میں کھولو"): ("abrir_en_navegador", {"consulta": "youtube"}),
        ("what are you connected to", "آپ کس سے منسلک ہیں"): ("estado_conexiones", {}),
    }

    def test_las_ordenes_comunes_se_reconocen_en_ingles_y_urdu(self):
        from nucleo.intenciones.patrones_idiomas import reconocer

        for frases, esperado in self.CASOS.items():
            for frase in frases:
                self.assertEqual(reconocer(frase), esperado, frase)

    def test_lo_dudoso_se_deja_al_modelo(self):
        from nucleo.intenciones.patrones_idiomas import reconocer

        for frase in ("open the file report.pdf", "open it", "close the tv", "turn up the tv volume",
                      "play something on the tv", "how do I open a jar", "فائل کھولو", "ٹی وی بند کرو", "آپ کیسے ہیں"):
            self.assertIsNone(reconocer(frase), frase)

    def test_el_gestor_entrega_la_misma_intencion_que_en_espanol(self):
        from nucleo.intenciones.gestor import CAPACIDADES_NUCLEO, GestorIntenciones

        gestor = GestorIntenciones(CAPACIDADES_NUCLEO, ruta_persistencia=str(self.base / "i.json"), ruta_log=str(self.base / "l.jsonl"))
        self.assertNotEqual(getattr(gestor.interpretar("close spotify"), "action", ""), "cerrar_aplicacion")
        self.del_instalador('{"idioma": "en"}')
        orden = gestor.interpretar("close spotify")
        self.assertEqual((orden.action, orden.params_planos(), orden.peligrosa, orden.completa()),
                         ("cerrar_aplicacion", {"nombre": "spotify"}, True, True))
        self.assertEqual(gestor.interpretar("abre la calculadora").action, "abrir_aplicacion")


def frases_dichas() -> list[str]:
    """Las frases fijas que el Núcleo pasa directamente a la voz; lo variable queda como {0}, {1}…"""
    import ast

    def plantilla(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            return n.value
        if isinstance(n, ast.JoinedStr):
            huecos = iter(range(9))
            return "".join(v.value if isinstance(v, ast.Constant) else "{%d}" % next(huecos) for v in n.values)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            partes = plantilla(n.left), plantilla(n.right)
            return None if None in partes else "".join(partes)
        return None

    def ramas(n):
        hijos = [n.body, n.orelse] if isinstance(n, ast.IfExp) else n.values if isinstance(n, ast.BoolOp) else None
        if hijos is None:
            yield plantilla(n)
        else:
            for hijo in hijos:
                yield from ramas(hijo)

    raiz = Path(__file__).resolve().parents[1] / "dark_python"
    vistas: dict[str, None] = {}
    for ruta in ("nucleo/dark_nucleo.py", "especialistas/especialista_conversacional.py", "nucleo/confirmacion.py"):
        for n in ast.walk(ast.parse((raiz / ruta).read_text(encoding="utf-8-sig"))):
            if isinstance(n, ast.Call) and n.args:
                nombre = getattr(n.func, "attr", getattr(n.func, "id", ""))
                if nombre in ("speak", "_speak", "_decir"):
                    vistas.update((f, None) for f in ramas(n.args[0]) if f and len(f) > 2 and f.strip("{0123456789} "))
    return list(vistas)


class TestLoQueDiceElNucleo(Base):
    OTRAS = ("Cancelado.", "No pude procesar eso ahora mismo. ¿Lo repite?", "Son las {0}:{1}.",
             "Hoy es {0}, {1} de {2} de {3}. Son las {4}:{5}.", "Abriendo {0}.", "No pude abrir {0}.",
             "lunes", "domingo", "enero", "diciembre", "Esa acción solo se puede hacer desde el equipo.")

    def test_las_frases_fijas_estan_en_ingles_y_urdu(self):
        frases = frases_dichas()
        self.assertGreater(len(frases), 50)
        faltan = [f for f in [*frases, *self.OTRAS] if f not in idiomas.tabla()]
        self.assertEqual(faltan, [])
        for f in [*frases, *self.OTRAS]:
            huecos = sorted(re.findall(r"\{\d\}", f))
            for traducida in idiomas.tabla()[f]:
                self.assertLessEqual(set(re.findall(r"\{\d\}", traducida)), set(huecos), f)

    def test_la_hora_se_dice_en_el_idioma_elegido(self):
        self.assertEqual(idiomas.traducir("Son las 9:05.", "en"), "It is 9:05.")
        self.assertIn("Monday", idiomas.traducir("Hoy es lunes, 28 de diciembre de 2026. Son las 9:05.", "en"))

    def test_speak_traduce_antes_de_hablar(self):
        from nucleo.dark_nucleo import DarkNucleo

        n = DarkNucleo.__new__(DarkNucleo)
        self.assertEqual(n._al_idioma("Enseguida."), "Enseguida.")
        self.del_instalador('{"idioma": "en"}')
        self.assertEqual(n._al_idioma("Enseguida."), "Right away.")


class TestLaMemoriaProtegeEnLosTresIdiomas(unittest.TestCase):
    def test_contrasenas_y_pines_no_se_guardan(self):
        from nucleo.memoria.largo_plazo.validador import es_dato_sensible

        for frase in ("my password is hunter2", "the pin of my card is 4821", "my api key is abc123",
                      "میرا پاس ورڈ hunter2 ہے", "میرے کارڈ کا پن 4821 ہے", "پاسورڈ sher123 ہے"):
            self.assertTrue(es_dato_sensible(frase), frase)
        for frase in ("I forgot how to change a password", "my piano teacher is great", "پاس ورڈ کیسے بدلوں"):
            self.assertFalse(es_dato_sensible(frase), frase)

    def test_las_emociones_del_momento_no_se_guardan(self):
        from nucleo.memoria.largo_plazo.validador import es_estado_emocional

        for frase in ("I am very sad", "I'm feeling stressed", "I am so tired today", "میں بہت اداس ہوں",
                      "میں تھکا ہوا ہوں"):
            self.assertTrue(es_estado_emocional(frase), frase)
        for frase in ("I am a baker", "I live alone", "میں نانبائی ہوں"):
            self.assertFalse(es_estado_emocional(frase), frase)

    def test_hipoteticos_cambios_y_terceros(self):
        from nucleo.memoria.largo_plazo.validador import motivo_determinista

        casos = {"if I won the lottery I would move to Japan": "hipotetico",
                 "اگر میں امیر ہوتا تو جاپان جاتا": "hipotetico",
                 "I no longer play football": "cambio_estado", "I used to smoke": "cambio_estado",
                 "اب میں فٹبال نہیں کھیلتا": "cambio_estado",
                 "my sister works at a bank": "atribucion_tercero", "میری بہن بینک میں کام کرتی ہے": "atribucion_tercero",
                 "I work as a baker": "", "میں نانبائی کا کام کرتا ہوں": ""}
        for frase, motivo in casos.items():
            self.assertEqual(motivo_determinista("hecho", frase, f"Usuario: {frase}"), motivo, frase)


class TestLasPlantillasNoSeComenFrasesAjenas(unittest.TestCase):
    def test_una_frase_sin_traducir_sale_entera_como_venia(self):
        for frase in ("El archivo ya estaba abierto.", "Listo, quedó como pidió.", "La reunión es en la sala de abajo."):
            self.assertEqual(idiomas.traducir(frase, "en"), frase)

    def test_los_resultados_frecuentes_salen_traducidos(self):
        self.assertEqual(idiomas.traducir("Encontré 3 resultados.", "en"), "I found 3 results.")
        self.assertEqual(idiomas.traducir("No pude leer el archivo: notas.txt", "en"), "I could not read the file: notas.txt")
        self.assertNotIn("Qué", idiomas.traducir("¿Qué archivo busco?", "ur"))


class TestLasMuletillas(unittest.TestCase):
    def test_tienen_traduccion(self):
        from nucleo import dark_nucleo as n

        for frase in (*n.FILLERS_INICIO, *n.FILLERS_HERRAMIENTA):
            self.assertIn(frase, idiomas.tabla())


class TestLaPersonalidadEnOtroIdioma(Base):
    def test_en_ingles_salen_frases_neutras_sin_espanol(self):
        from nucleo.identidades import cerebro
        from nucleo.identidades.frases import FRASES

        self.del_instalador('{"idioma": "en"}')
        for clave in FRASES:
            frase = cerebro.decir(clave, accion="apagar el equipo")
            if clave.startswith("com_"):
                self.assertEqual(frase, "", clave)      # los comentarios espontáneos callan
                continue
            traducida = idiomas.traducir(frase, "en")
            self.assertNotEqual(traducida, frase, clave)
        c = cerebro.Cerebro.__new__(cerebro.Cerebro)
        self.assertEqual(c.dar_forma_resultado("Listo."), "Listo.")

    def test_en_espanol_siguen_las_de_siempre(self):
        from nucleo.identidades import cerebro

        self.assertTrue(cerebro.decir("comando_en_camino"))


class TestElTelevisorEnOtrosIdiomas(unittest.TestCase):
    CASOS = {
        ("connect the tv", "ٹی وی منسلک کرو"): "conecta la tele",
        ("turn off the tv", "ٹی وی بند کرو"): "apaga la tele",
        ("turn on the bedroom tv", None): "enciende la tele del bedroom",
        ("turn the tv volume up", "ٹی وی کی آواز بڑھاؤ"): "sube el volumen de la tele",
        ("turn down the volume on the tv", "ٹی وی کی آواز کم کرو"): "baja el volumen de la tele",
        ("set the tv volume to 20", "ٹی وی کی آواز 20 کرو"): "pon el volumen de la tele en 20",
        ("mute the tv", "ٹی وی کی آواز بند کرو"): "silencia la tele",
        ("next channel", "اگلا چینل"): "siguiente canal",
        ("previous channel", "پچھلا چینل"): "canal anterior",
        ("change to channel 7", "چینل 7 لگاؤ"): "cambia al canal 7",
        ("switch to hdmi 2", "hdmi 2 لگاؤ"): "pon el hdmi 2",
        ("pause the tv", "ٹی وی روکو"): "pausa la tele",
        ("resume the tv", "ٹی وی دوبارہ چلاؤ"): "quita la pausa de la tele",
        ("3 down and 2 right", "3 نیچے اور 2 دائیں"): "3 abajo y 2 derecha",
        ("go to the tv", "ٹی وی پر آ جاؤ"): "pásate a la tele",
        ("come back to the computer", "کمپیوٹر پر واپس آؤ"): "vuelve al pc",
        ("open netflix on the tv", "ٹی وی پر netflix کھولو"): "abre netflix en la tele",
        ("cancel", "منسوخ کرو"): "cancela",
        ("try again", "دوبارہ کوشش کرو"): "intenta de nuevo",
        ("the second one", "دوسرا"): "la segunda",
        ("one two three four", "ایک دو تین چار"): "1234",
        ("the ip is 192.168.1.20", None): "la ip es 192.168.1.20",
        ("save the route", "راستہ محفوظ کرو"): "guarda la ruta",
        ("run the route movies", None): "ejecuta la ruta movies",
        ("down", "نیچے"): "abajo",
        ("what is the tv's ip", "ٹی وی کا ip کیا ہے"): "cuál es la ip de la tele",
        ("my netflix profile is the first, called John", None): "mi perfil de netflix es el primero, se llama John",
        ("I am watching Dark season 2 episode 3", None): "estoy viendo Dark temporada 2 capítulo 3",
    }

    def test_se_convierten_en_la_orden_espanola(self):
        from nucleo.intenciones import patrones_idiomas

        for frases, esperado in self.CASOS.items():
            for frase in filter(None, frases):
                self.assertEqual(patrones_idiomas.orden_de_tele(frase), esperado, frase)
                self.assertEqual(patrones_idiomas.orden_de_tele(f"Dark, {frase}."), esperado, frase)

    def test_lo_que_no_es_de_la_tele_se_deja_como_venia(self):
        from nucleo.intenciones import patrones_idiomas

        for frase in ("what time is it", "turn the volume up", "open the calculator", "apaga la tele",
                      "وقت کیا ہوا ہے", "one", "play some music"):
            self.assertIsNone(patrones_idiomas.orden_de_tele(frase), frase)

    def test_el_nucleo_solo_convierte_fuera_del_espanol(self):
        from nucleo.dark_nucleo import DarkNucleo

        with patch("nucleo.dark_nucleo.idioma_vigente", return_value="es"):
            self.assertEqual(DarkNucleo._para_la_tele("connect the tv"), "connect the tv")
        with patch("nucleo.dark_nucleo.idioma_vigente", return_value="en"):
            self.assertEqual(DarkNucleo._para_la_tele("connect the tv"), "conecta la tele")
            self.assertEqual(DarkNucleo._para_la_tele("how are you"), "how are you")

    def test_las_respuestas_piden_frases_que_se_entienden(self):
        for es, (en, ur) in idiomas.tabla().items():
            for citada in ("conecta la tele", "cancela", "guarda la ruta", "estoy viendo", "mi perfil de netflix"):
                self.assertNotIn(citada, en, es)

    def test_los_analizadores_de_la_tele_entienden_lo_que_sale(self):
        from modulos.tv import modulo, rutas

        control = {"apaga la tele": "power", "sube el volumen de la tele": "volume",
                   "baja el volumen de la tele": "volume", "silencia la tele": "volume",
                   "siguiente canal": "channel", "canal anterior": "channel", "cambia al canal 7": "channel",
                   "pon el hdmi 2": "source", "pausa la tele": "media_control",
                   "quita la pausa de la tele": "media_control"}
        for frase, accion in control.items():
            self.assertEqual(modulo.parse_tv_control_voice(frase)["action"], accion, frase)
        self.assertEqual(modulo.parse_tv_control_voice("pon el volumen de la tele en 20")["params"], {"level": 20})
        self.assertTrue(modulo.es_peticion_conexion("conecta la tele"))
        self.assertEqual(rutas.parse_mando("3 abajo y 2 derecha"), [("KEY_DOWN", 3), ("KEY_RIGHT", 2)])
        self.assertEqual(rutas.try_parse("ejecuta la ruta movies")["action"], "ruta_ejecutar")


class TestElCoderEnOtrosIdiomas(Base):
    def test_los_pedidos_llegan_como_ordenes_de_codigo(self):
        from nucleo.intenciones.gestor import pedido_sobre_codigo as relacion_con_codigo
        from nucleo.intenciones.patrones_idiomas import orden_de_codigo

        for frase in ("make me a website for my bakery", "can you build an app to track expenses",
                      "میری بیکری کے لیے ایک ویب سائٹ بناؤ", "create a program that renames photos"):
            orden = orden_de_codigo(frase)
            self.assertTrue(orden and orden.startswith("crea "), frase)
            self.assertIn(frase.split()[-1], orden)
        casos = {"undo the last change": "deshacer", "آخری تبدیلی واپس کرو": "deshacer",
                 "continue with the page": "seguir", "صفحہ جاری رکھو": "seguir",
                 "change the title on the website": "cambiar", "ویب سائٹ میں عنوان بدلو": "cambiar"}
        for frase, relacion in casos.items():
            self.assertEqual(relacion_con_codigo(orden_de_codigo(frase)), relacion, frase)
        for frase in ("make me a coffee", "what is a website", "change the volume"):
            self.assertIsNone(orden_de_codigo(frase), frase)

    def test_el_modelo_recibe_el_idioma_de_lo_que_construye(self):
        self.assertEqual(idiomas.instruccion_coder(), "")
        self.del_instalador('{"idioma": "en"}')
        self.assertIn('lang="en"', idiomas.instruccion_coder())
        self.del_instalador('{"idioma": "ur"}')
        self.assertIn('dir="rtl"', idiomas.instruccion_coder())

    def test_las_paginas_copiadas_cambian_de_idioma_y_direccion(self):
        html = {"index.html": '<!doctype html>\n<html lang="es">\n<body></body></html>', "datos.js": "x"}
        self.assertEqual(idiomas.pagina_en_su_idioma(html), {})
        self.del_instalador('{"idioma": "ur"}')
        cambiado = idiomas.pagina_en_su_idioma(html)
        self.assertEqual(list(cambiado), ["index.html"])
        self.assertIn('<html lang="ur" dir="rtl">', cambiado["index.html"])
        self.del_instalador('{"idioma": "en"}')
        self.assertIn('<html lang="en">', idiomas.pagina_en_su_idioma(html)["index.html"])

    def test_la_cuota_y_la_despedida_se_entienden(self):
        from nucleo.dark_nucleo import DarkNucleo

        n = DarkNucleo.__new__(DarkNucleo)
        for frase in ("goodbye", "see you later", "that's all", "خدا حافظ", "اللہ حافظ"):
            self.assertTrue(n.es_despedida(frase), frase)
        self.assertFalse(n.es_despedida("how do I say maybe"))
        n._cuota_coder_lock = threading.Lock()
        n.speak = lambda *_: None
        for frase, decision in {"use the local one": "modelo_local", "wait": "esperar_reinicio",
                                "cancel": "cancelar", "انتظار کرو": "esperar_reinicio",
                                "منسوخ کرو": "cancelar", "لوکل": "modelo_local"}.items():
            n._cuota_coder_pendiente = {"evento": threading.Event()}
            self.assertTrue(n._procesar_decision_cuota_coder(frase), frase)
            self.assertEqual(n._cuota_coder_pendiente["decision"], decision, frase)


class TestLoQueSeConstruyeSaleEnElIdioma(unittest.TestCase):
    def test_cada_llamada_al_programador_lleva_la_instruccion(self):
        ruta = Path(__file__).resolve().parents[1] / "dark_python" / "especialistas" / "especialista_codigo.py"
        fuente = ruta.read_text(encoding="utf-8-sig")
        llamadas = [n for n in ast.walk(ast.parse(fuente))
                    if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "ChatRequest"]
        self.assertTrue(llamadas)
        for llamada in llamadas:
            self.assertIn("instruccion_coder()", ast.get_source_segment(fuente, llamada), llamada.lineno)

    def test_los_ejemplares_copiados_y_el_catalogo_cambian_de_idioma(self):
        carpeta = Path(__file__).resolve().parents[1] / "dark_python" / "especialistas"
        self.assertIn("pagina_en_su_idioma(", (carpeta / "agente_codigo.py").read_text(encoding="utf-8-sig"))
        self.assertIn("pagina_en_su_idioma(", (carpeta / "especialista_codigo.py").read_text(encoding="utf-8-sig"))


class TestElCatalogoEnOtroIdioma(Base):
    def test_no_quedan_rotulos_en_espanol(self):
        from especialistas import especialista_codigo as e

        html, js = e._PLANTILLA_CATALOGO_HTML, e._PLANTILLA_CATALOGO_JS
        self.assertEqual(e._rotulos_catalogo(html), html)
        for idioma, muestra in (("en", "Add to cart"), ("ur", "ٹوکری")):
            self.del_instalador(json.dumps({"idioma": idioma}))
            salida = e._rotulos_catalogo(html + js)
            self.assertIn(muestra, salida)
            for resto in ("Buscar productos", "carrito está", ">Catálogo<", "Precio: menor", "Agregar al", '"Quitar"',
                          "Pedir por", "Copiar pedido", "quiero hacer", ">Nosotros<", "Ver catálogo", "Ordenar", "derechos reservados", "| Catálogo"):
                self.assertNotIn(resto, salida, idioma)


class TestLosPedidosInternosNoExigenEspanol(Base):
    def test_el_catalogo_pide_los_nombres_en_el_idioma_elegido(self):
        self.assertEqual(idiomas.en_que_idioma(), "español")
        self.del_instalador('{"idioma": "ur"}')
        self.assertEqual(idiomas.en_que_idioma(), "urdu")
        fuente = (Path(__file__).resolve().parents[1] / "dark_python" / "especialistas"
                  / "especialista_codigo.py").read_text(encoding="utf-8-sig")
        self.assertNotIn("nombres cortos en español", fuente)
        self.assertNotIn("específico, en español", fuente)


class TestLaWebCopiadaNoConservaEspanol(Base):
    KIT = Path(__file__).resolve().parents[1] / "dark_python" / "especialistas" / "kit" / "ejemplares"

    def test_las_etiquetas_fijas_de_los_ejemplares_cambian(self):
        archivos = {str(f): f.read_text(encoding="utf-8") for f in self.KIT.glob("*/*") if f.name in ("guion.js", "index.html")}
        self.del_instalador('{"idioma": "ur"}')
        cambiados = idiomas.pagina_en_su_idioma(archivos)
        restos = set()
        for ruta, texto in {**archivos, **cambiados}.items():
            restos.update(re.findall(r"""aria-label(?:="|', ['"`])([A-ZÁÉÍÓÚ][a-záéíóúñ][^"'`$<]*)""", texto))
            restos.update(re.findall(r">(Quitar|Guardar|Uno más|A qué hora)<", texto))
        self.assertEqual(restos, set())

    def test_de_derecha_a_izquierda_la_alineacion_no_es_fisica(self):
        css = {"estilo.css": ".a { text-align: left; } .b { text-align:right; left: 4vw; }"}
        self.del_instalador('{"idioma": "en"}')
        self.assertEqual(idiomas.pagina_en_su_idioma(css), {})
        self.del_instalador('{"idioma": "ur"}')
        self.assertEqual(idiomas.pagina_en_su_idioma(css)["estilo.css"],
                         ".a { text-align: start; } .b { text-align:end; left: 4vw; }")

    def test_cada_quien_cobra_en_su_moneda(self):
        from especialistas import agente_codigo as a

        with patch("locale.getlocale", return_value=("English_Pakistan", "UTF-8")):
            self.assertEqual(a.aqui().moneda, "PKR")
        with patch("locale.getlocale", return_value=("Spanish_Colombia", "UTF-8")):
            self.assertEqual(a.aqui().moneda, "COP")
            self.assertEqual(a.aqui("cakes, price Rs 300").moneda, "PKR")
        guion = {"guion.js": "n.toLocaleString('es', { style: 'currency', currency: 'EUR' })"}
        self.del_instalador('{"idioma": "ur"}')
        with patch("locale.getlocale", return_value=("", None)):
            self.assertEqual(a.aqui().moneda, "PKR")
            self.assertIn("toLocaleString('ur-PK', { style: 'currency', currency: 'PKR'", a.de_aqui(guion, a.aqui())["guion.js"])


class TestLosErroresTambienSalenEnElIdioma(unittest.TestCase):
    def test_el_fallo_de_la_musica(self):
        for idioma in ("en", "ur"):
            for frase in ("No pude reproducirla aquí, así que abrí Believer en YouTube.",
                          "VLC no está instalado, así que busqué Believer en YouTube.",
                          "No pude reproducir la música: falta VLC y tampoco pude abrir el navegador.",
                          "No pude reproducir la música: no sonó aquí y tampoco pude abrir el navegador."):
                salida = idiomas.traducir(frase, idioma)
                for resto in ("No pude", "así que", "VLC no está", "sonó", "tampoco"):
                    self.assertNotIn(resto, salida, f"{idioma}: {frase}")
        con_cola = idiomas.traducir("No pude reproducirla aquí, así que abrí Believer en YouTube. Ahí no controlo la repetición ni la duración.", "en")
        self.assertNotRegex(con_cola, "No pude|así que|Ahí no")
        self.assertIn("Believer", idiomas.traducir("No pude reproducirla aquí, así que abrí Believer en YouTube.", "en"))

    def test_otros_errores_frecuentes(self):
        for frase in ("El modelo tardó demasiado en responder.", "La voz local no está descargada.",
                      "ElevenLabs respondió con un error (500).", "No pude descargar la imagen #3: URL inválida.",
                      "Mire la tele: aparece un código de cuatro cifras. Dígamelo.", "No pude completar eso: acceso denegado"):
            for idioma in ("en", "ur"):
                self.assertNotEqual(idiomas.traducir(frase, idioma), frase, f"{idioma}: {frase}")


class TestLaPistaDeEscuchaEsSoloDelEspanol(Base):
    def test_en_otro_idioma_no_se_le_sugiere_espanol(self):
        from nucleo.dark_nucleo import WHISPER_PROMPT, DarkNucleo

        self.assertEqual(DarkNucleo._pista_de_escucha(), WHISPER_PROMPT)
        for idioma in ("en", "ur"):
            self.del_instalador(json.dumps({"idioma": idioma}))
            self.assertEqual(DarkNucleo._pista_de_escucha(), "", idioma)


class TestLaVozSigueAlIdiomaElegido(unittest.TestCase):
    def test_una_frase_corta_en_ingles_no_se_lee_con_voz_espanola(self):
        for frase in ("All right.", "All right", "One moment.", "Yes?", "Got it.", "On it.", "Reproduciendo Believer."[13:]):
            self.assertEqual(idiomas.idioma_del_texto(frase, "en"), "en", frase)
        self.assertEqual(idiomas.idioma_del_texto("Spotify", "ur"), "en")      # la voz urdu no lee letras latinas

    def test_lo_que_sigue_en_espanol_se_lee_en_espanol(self):
        for frase in ("Reproduciendo Believer, señor.", "No pude abrirlo.", "¿Cuál conecto?", "Listo.", "Un momento."):
            self.assertEqual(idiomas.idioma_del_texto(frase, "en"), "es", frase)
        self.assertEqual(idiomas.idioma_del_texto("Vale.", "es"), "es")
        self.assertEqual(idiomas.idioma_del_texto("Now playing La Bamba by Ritchie Valens for you.", "en"), "en")


class TestLaPersonalidadYElCentinelaEnOtroIdioma(Base):
    def _ingles(self):
        self.del_instalador(json.dumps({"idioma": "en"}))

    def test_el_resultado_de_una_accion_no_se_cambia_por_una_frase_generica(self):
        from nucleo.dark_nucleo import DarkNucleo

        self._ingles()
        crudo = "Reproduciendo It's Been A Long, Long Time (Audio)."
        intencion = types.SimpleNamespace(action="reproducir_musica", params_planos=dict)
        self.assertEqual(DarkNucleo._narrar_resultado(None, crudo, intencion), crudo)
        self.assertEqual(idiomas.traducir(crudo), "Playing It's Been A Long, Long Time (Audio).")

    def test_las_neutras_no_pierden_lo_que_se_preguntaba(self):
        from nucleo.identidades import cerebro

        self._ingles()
        self.assertEqual(cerebro.decir("pregunta_ambiguedad", fallback="¿Cuál conecto?"), "¿Cuál conecto?")
        for clave in ("saludo_quien_eres", "saludo_como_estas", "saludo_gracias", "pregunta_anticipacion"):
            frase = cerebro.decir(clave)
            self.assertNotEqual(frase, "De acuerdo.", clave)
            self.assertNotEqual(idiomas.traducir(frase), frase, clave)

    def test_lo_que_dice_y_muestra_el_centinela_sale_traducido(self):
        from nucleo.pendientes import Aviso, frase_de, frase_regreso

        self._ingles()
        uno = Aviso(1, "correo", idiomas.traducir("Tiene un correo de Ana."))
        frases = [uno.texto, idiomas.traducir(frase_de([uno, uno])), idiomas.traducir(frase_regreso(3900, [])),
                  idiomas.traducir(frase_regreso(120, [uno])), idiomas.traducir("En 5 minutos tiene Clase."),
                  idiomas.traducir("En un minuto tiene Clase, en Sala 2.")]
        for frase in frases:
            self.assertNotRegex(frase, r"Tiene|señor|Bienvenido|Mientras|minutos|una hora", frase)

    def test_el_centinela_traduce_antes_de_guardar_el_aviso(self):
        from nucleo.dark_nucleo import DarkNucleo
        from nucleo.pendientes import Buzon

        self._ingles()
        nucleo = types.SimpleNamespace(_buzon=Buzon(), _buzon_lock=threading.Lock(), _al_idioma=DarkNucleo._al_idioma,
                                       _publicar_centinela=lambda *a, **k: None)
        DarkNucleo._avisar(nucleo, "correo", "Tiene un correo de Ana.")
        self.assertEqual(nucleo._buzon.pendientes()[0].texto, idiomas.traducir("Tiene un correo de Ana."))

    def test_musica_tele_voz_correo_y_tareas(self):
        self._ingles()
        for frase in (
            "Reproduciendo Believer en bucle.", "Reproduciendo Believer durante 30 segundos.", "Volumen al 40%.",
            "No pude sacar el audio de YouTube", "Listo.", "Hecho.", "En pausa.", "Detenido.", "Volumen en 12.",
            "Tele despertada.", "Netflix en la tele", "Gmail ya está conectado.", "Desconecté Gmail.",
            "Su correo no está conectado. ¿Lo conecto?", "Su calendario necesita que lo vuelva a conectar. ¿Lo hago?",
            "Le respondería a Ana: «hola». ¿Lo envío?", "Hoy tiene 3 eventos: a; b; y c.", "La memoria está al 80 %.",
            "Tarea creada: informe", "Documento generado y guardado en: C:/a.txt", "Recuerdo borrado.", "Guardado.",
            "Carpetas y programas", "Privacidad y datos", "Me despertará diciendo «Dark».", "Sensibilidad guardada.",
            "Señor, ¿autoriza instalar las dependencias de esta app?", "¿Cuál: su correo, su calendario, Drive o sus contactos?",
            "Ningún modelo de nube respondió", "Windows no tiene voces instaladas.", "Archivo creado: a.py",
        ):
            for idioma in ("en", "ur"):
                self.assertNotEqual(idiomas.traducir(frase, idioma), frase, (idioma, frase))


class TestLasPlantillasCortasNoMezclanIdiomas(unittest.TestCase):
    def test_las_de_tiempo_solo_valen_para_numeros(self):
        for frase in ("Llegué hace unas horas", "Quedan pocos minutos", "No encontré nada parecido a eso."):
            self.assertEqual(idiomas.traducir(frase, "en"), frase)
        self.assertEqual(idiomas.traducir("3 horas", "en"), "3 hours")


class TestLosMensajesCompuestos(unittest.TestCase):
    def test_se_traducen_frase_a_frase_si_todas_se_conocen(self):
        dicho = ("Web «Panadería» creada en C:/web: 4 estaciones. Ábrala con doble clic en C:/web/index.html. "
                 "Supuse: sin carrito. Ojo: falta una foto. No pude completar la revisión visual: sin red.")
        for idioma in ("en", "ur"):
            salida = idiomas.traducir(dicho, idioma)
            self.assertNotRegex(salida, r"creada|Ábrala|Supuse|Ojo|No pude", salida)
        self.assertEqual(idiomas.traducir("Proyecto 'x' generado en C:/x (3 archivos). Imágenes: 2 reales descargadas.", "en"),
                         "Project 'x' created in C:/x (3 files). Images: 2 real ones downloaded.")

    def test_con_una_sola_frase_desconocida_sale_como_venia(self):
        dicho = "Guardado. Esto no lo conoce nadie."
        self.assertEqual(idiomas.traducir(dicho, "en"), dicho)


class TestLoQuePintaElOverlayDesdeElNucleo(Base):
    def test_rotulos_progreso_y_contrasena_salen_en_el_idioma_elegido(self):
        from overlay.fachada import FachadaOverlay

        self.del_instalador(json.dumps({"idioma": "en"}))
        visto = []
        puente = types.SimpleNamespace(estado=lambda: "thinking", intencion=lambda t, d: visto.append(t),
                                       progress=lambda p, t, rotulo: visto.append(rotulo),
                                       set_error_contrasena=visto.append)
        yo = types.SimpleNamespace(bridge=puente, _oculto=False, _puede_pintar=lambda s: True)
        FachadaOverlay.intencion(yo, "Buscando música", "Believer")
        FachadaOverlay.progress(yo, 3, 4, "Revisando la web · ronda 2 de 3")
        FachadaOverlay.set_error_contrasena(yo, None)
        self.assertEqual(visto, [idiomas.traducir("Buscando música"), "Reviewing the website · round 2 of 3", None])
        self.assertNotEqual(visto[0], "Buscando música")

    def test_no_queda_ningun_rotulo_de_accion_sin_traducir(self):
        from overlay.intencion import _FRASES

        for titulo in {t for t, _ in _FRASES.values()} | {"Ejecutando", "Formulando respuesta"}:
            for idioma in ("en", "ur"):
                self.assertNotEqual(idiomas.traducir(titulo, idioma), titulo, (idioma, titulo))


class TestNadaSaleAMedias(Base):
    def _ingles(self):
        self.del_instalador(json.dumps({"idioma": "en"}))

    def test_el_aviso_de_una_capacidad_caida_sale_entero_traducido(self):
        import ast as arbol

        fuente = (Path(__file__).resolve().parents[1] / "dark_python/capacidades/registro.py").read_text(encoding="utf-8-sig")
        nombres = {n.value.value for n in arbol.walk(arbol.parse(fuente)) if isinstance(n, arbol.Assign)
                   and getattr(n.targets[0], "id", "") == "nombre" and isinstance(n.value, arbol.Constant)}
        self.assertGreaterEqual(len(nombres), 5)
        for nombre in nombres | {"Un sistema"}:
            for idioma in ("en", "ur"):
                dicho = idiomas.traducir(f"{nombre} dejó de responder.", idioma)
                self.assertNotIn("dejó de responder", dicho, (idioma, dicho))
                if idiomas.traducir(nombre, idioma) != nombre:      # «Multimedia» se escribe igual
                    self.assertNotIn(nombre, dicho, (idioma, dicho))

    def test_el_estado_de_las_conexiones_no_mezcla_idiomas(self):
        from conexiones.registro import CONECTORES, lista_hablada

        self._ingles()
        todos = lista_hablada([c.nombre for c in CONECTORES])
        frase = (f"Tiene conectados {todos} con yo@gmail.com. {todos} necesitan que lo vuelva a conectar. "
                 f"Sin conectar: {todos}.")
        for dicho in (frase, "No tiene nada conectado todavía.", "Tiene conectado Gmail.",
                      f"{todos} no estaba conectado."):
            self.assertNotRegex(idiomas.traducir(dicho), r"Tiene|necesita|Sin conectar|Contactos de| y |conectado", dicho)

    def test_una_busqueda_sin_resumen_se_avisa_tambien_en_ingles(self):
        from nucleo.dark_nucleo import DarkNucleo

        self._ingles()
        yo = types.SimpleNamespace(sesion=types.SimpleNamespace(sintesis_fallida=True))
        intencion = types.SimpleNamespace(action="investigar", params_planos=dict)
        aviso = DarkNucleo._narrar_resultado(yo, "Encontré tres títulos.", intencion)
        self.assertIn("No pude resumir", aviso)
        self.assertNotRegex(idiomas.traducir(aviso), "búsqueda|resumir|fuentes")


class TestElSaludoDeArranque(Base):
    CAPACIDADES = (
        None,
        {"items": [{"nombre": "Voz de salida", "nivel": "ok"}]},
        {"items": [{"nombre": "Voz de entrada", "nivel": "error"},
                   {"nombre": "Cámara y gestos", "nivel": "atencion"},
                   {"nombre": "Memoria a largo plazo", "nivel": "atencion"}]},
    )

    def test_el_saludo_al_entrar_sale_entero_en_el_idioma_elegido(self):
        from nucleo.identidades import dark_frases

        for elegido in ("en", "ur"):
            self.del_instalador(json.dumps({"idioma": elegido}))
            frases = [dark_frases.elegir_bienvenida(datetime(2026, 12, 28, hora), capacidades)
                      for hora in (3, 9, 15, 22) for capacidades in self.CAPACIDADES]
            for frase in [*frases, *dark_frases.SALUDOS_BIENVENIDA]:
                dicho = idiomas.traducir(frase, elegido)
                self.assertNotRegex(
                    dicho.lower(), r"señor|buen[ao]s|sistemas|sin respuesta|por configurar|voz de|cámara|memoria|bienvenid|aquí estoy|qué gusto",
                    (elegido, frase, dicho))


class TestLoQueEncontraronLosAgentes(Base):
    """Frases tal como las compone el programa; `X` hace de dato de la persona."""

    FRASES = """No tiene correos nuevos importantes, señor.
No encontré correos así.
No lo agendo.
Listo, señor. «X» ya está en su Drive, en la carpeta D.A.R.K.
Listo, señor. Los 3 archivos ya están en su Drive, en la carpeta D.A.R.K.
¿Subo 3 archivos (X, 2 MB en total) a su Drive, en la carpeta D.A.R.K.?
Su almacenamiento de Google está lleno: le quedan cero bytes de 2 MB, y el archivo ocupa 2 MB. Libere espacio en Drive, Gmail o Fotos y vuelva a intentarlo.
No se concedió el permiso, así que no puedo guardar contactos.
Le abro el navegador para que me deje subir archivos a su Drive.
Para guardar contactos necesito un permiso más en su cuenta de Google. ¿Se lo pido?
Enviado, señor. Le respondí a Ana.
Enviado, señor. Le escribí a Ana.
No encontré a Ana entre sus contactos ni sus correos. Si me dice su dirección, se lo escribo.
No encontré a Ana entre sus correos. Si me dice su dirección, se lo escribo.
Así queda, con asunto «X» y X y X adjuntos: «X». ¿Lo envío?
Perfecto, me pongo con eso. Lo dejo en segundo plano y le aviso al terminar.
No pude seguir con el plan. Inténtelo de nuevo en un momento, señor.
No pude revertir la acción anterior (X); ejecuté la nueva.
(no tengo handler para 'X')
Voy a escribir un documento sobre X. Va a tardar, lo mando a segundo plano.
Voy a escribir un artículo sobre X. Va a tardar, lo mando a segundo plano.
Voy a escribir un biografía sobre X. Va a tardar, lo mando a segundo plano.
No estoy seguro: ¿abrir el archivo o buscar en internet?
No estoy seguro: ¿abrir el archivo, leer el correo o decir la hora?
Entendido. Cancelé la acción y no ejecuté cambios.
La confirmación de la tarea caducó o fue sustituida; la tarea se canceló.
No pude retomar la tarea: X.
No pude reanudar la tarea: X. No he creado otra.
No sé si es la misma tarea o una parecida, así que la dejo: X.
Al arrancar había 2 tarea(s) interrumpida(s): X; X. Se reanudan cuando concedas el acceso.
No pude completar el paso '2' tras 3 intentos. Error: X. La tarea quedó pausada.
No pude completar el paso '2' tras 3 intentos. Error: X. El Manager no confirmó la pausa.
El programador no logró componer la app tras corregirse varias veces. Quedó pendiente: X. Cerré la tarea como fallida; puede pedírmela de nuevo.
No pude terminar «X»: X. El Manager no confirmó el cierre de la tarea.
Cancelé 3 tareas. 1 fallaron.
Listo, el X quedó desconectado.
Listo, el X quedó reconectado.
Listo, hecho.
El Núcleo está ocupado con otro módulo.
El Núcleo está ocupado con otro pedido.
El Núcleo quedó en silencio: nadie respondió a ese pedido.
D.A.R.K. está activo en modo limitado.
Herramienta desconocida: X
Error de parámetros en X: X
Error ejecutando X: X
Escribe un nombre para el registro.
Mira a la cámara con buena luz. Tarda unos segundos…
No se pudo registrar: X
El módulo de visión no está incluido en esta versión: el registro facial no está disponible. D.A.R.K. funciona igual con tu contraseña.
No se pudo registrar el rostro (¿hay cámara y conexión para la primera descarga del modelo?). No se guardó nada.
Listo. El registro se aplicará la próxima vez que abras D.A.R.K.
No se pudo borrar el registro.
Registro facial borrado.
No había registro que borrar.
Terminó la canción. ¿La repito o quiere otra cosa?
Por cierto, mientras trabajaba mencionó algo sobre «X». ¿Seguimos con eso?
VLC no está instalado, así que abrí X en YouTube.
No pude reproducirla aquí, así que busqué X en YouTube.
No pude reproducir la música: falta VLC y tampoco pude abrir el navegador.
Esto puede tardar varios minutos, voy a investigar a fondo.
Así queda. 3 pantallas: X. Lo construyo con una página que se abre con doble clic. Decidí sin consultarle: X. ¿Lo construyo, o desea cambiar algo?
Le propongo esto, señor. 3 estaciones: X. Lo construyo con una web que se recorre con el scroll. ¿Lo construyo, o desea cambiar algo?
Abriendo Netflix
Perfil posición 3
Perfil X
Buscar «X»
Encontré una tele LG. Acepte el aviso que va a aparecer en su pantalla; le espero unos dos minutos.
Encontré una tele VIDAA. Un momento mientras le pido el código.
No encontré ninguna tele.
Solo encontré las que ya tiene: X.
Abriendo aplicación
Cambiando fuente
Cambiando canal
Energía del televisor
Control de reproducción
Operando en la tele
En la tele
Ajustando volumen
Lo próximo es X, hoy a las 10:00.
Lo próximo es X, mañana a las 10:00.
hoy a las 10:00
ayer
hace 3 días
Usar este
Activar acceso
Desactivar acceso
Ver mis recuerdos
Borrar todos mis recuerdos
Permitir buscar y abrir mis carpetas y programas
Modelo instalado
Ahora le llamo: «X».
Ahora le llamo: de ninguna manera (sin trato)."""

    ESPANOL = r"[¿¡ñáéíóú]|\b(el|la|los|las|que|su|sus|le|ya|señor|una|del|para|por|abrir|buscar|leer|decir|falta|tampoco|contactos|correos|archivos|guardar|subir|documento|artículo|cero|fue)\b"

    def _sin_espanol(self, frases):
        fallos = []
        for elegido in ("en", "ur"):
            self.del_instalador(json.dumps({"idioma": elegido}))
            for frase in frases:
                dicho = idiomas.traducir(frase, elegido)
                if dicho == frase or re.search(self.ESPANOL, dicho.replace("D.A.R.K", "")):
                    fallos.append(f"{elegido}: {frase} => {dicho}")
        self.assertEqual(fallos, [], "\n".join(fallos))

    def test_frases_del_nucleo_los_especialistas_el_televisor_y_el_centro(self):
        self._sin_espanol(self.FRASES.split("\n"))

    def test_los_bancos_que_se_dicen_sin_pasar_por_la_personalidad(self):
        from nucleo.dark_nucleo import CONFIRMACIONES_ACTIVACION, FILLERS_HERRAMIENTA, FILLERS_INICIO
        from nucleo.identidades.frases import FRASES

        bancos = ("wallpaper_tema", "imagenes_opciones", "wallpaper_ok", "wallpaper_error", "imagen_no_valida")
        self._sin_espanol([f for b in bancos for f in FRASES[b]]
                          + CONFIRMACIONES_ACTIVACION + FILLERS_INICIO + FILLERS_HERRAMIENTA)

    def test_las_listas_habladas_unen_en_el_idioma_elegido(self):
        from especialistas.especialista_tareas import EspecialistaTareas

        self.del_instalador(json.dumps({"idioma": "en"}))
        self.assertEqual(EspecialistaTareas._lista_hablada(["A", "B"]), "A and B")


class TestElInstaladorEnSuIdioma(unittest.TestCase):
    """Lo que el instalador puede enseñar pasa por `Textos.T` y está en su tabla (C#, mirado como texto)."""

    RAIZ = Path(__file__).resolve().parents[1]
    # Un literal donde se muestra algo: excepciones, avisos, diálogos y mensajes de fallo.
    SUELTO = re.compile(
        r'(?:Exception\((?:"[a-z_]+",\s*)?|FailureMessage\s*=\s*|warnings\.Add\(|MessageBox\.Show\((?:this,\s*)?'
        r'|Avisar\(|Preguntar\(|Description\s*=\s*|ShowOpenFolder\(|\berror\s*=\s*|safe\.Message\s*:\s*)'
        r'\s*\$?"[^"\n]*[ ][^"\n]*"'
    )

    def fuentes(self):
        for carpeta in ("DarkSetup", "DarkInstaller", "DarkLinuxInstaller"):
            for ruta in (self.RAIZ / carpeta).rglob("*.cs"):
                # El instalador clásico de ventanas (sin WebView2) no está traducido.
                if not {"obj", "bin"} & set(ruta.parts) and ruta.name != "InstallerForm.cs":
                    yield ruta, ruta.read_text(encoding="utf-8-sig")

    def test_ningun_mensaje_queda_fuera_de_la_tabla(self):
        sueltos = [f"{ruta.name}: {m.group(0)[:90]}" for ruta, texto in self.fuentes()
                   for m in self.SUELTO.finditer(texto)]
        self.assertEqual(sueltos, [])

    def test_cada_frase_pedida_esta_en_la_tabla_con_los_mismos_huecos(self):
        tabla = (self.RAIZ / "DarkSetup/Instalacion/PasosInstalacion.cs").read_text(encoding="utf-8-sig")
        cadena = r'"((?:[^"\\\n]|\\.)*)"'
        entradas = {m[1]: (m[2], m[3]) for m in re.finditer(
            rf"\[{cadena}\]\s*=\s*\({cadena},\s*{cadena}\)", tabla)}
        pedidas = [m[1] for _, texto in self.fuentes()
                   for m in re.finditer(rf"Textos\.T\(\s*{cadena}", texto)]
        self.assertEqual(sorted({p for p in pedidas if p not in entradas}), [])
        for es, traducidas in entradas.items():
            huecos = sorted(re.findall(r"\{\d[^}]*\}", es))
            for otra in traducidas:
                self.assertEqual(sorted(re.findall(r"\{\d[^}]*\}", otra)), huecos, es)

    def test_la_ventana_clasica_no_reconoce_avisos_traducibles_por_su_texto_en_espanol(self):
        tabla = (self.RAIZ / "DarkSetup/Instalacion/PasosInstalacion.cs").read_text(encoding="utf-8-sig")
        claves = re.findall(r'\["((?:[^"\\\n]|\\.)*)"\]\s*=', tabla)
        ventana = (self.RAIZ / "DarkInstaller/InstallerForm.cs").read_text(encoding="utf-8-sig")
        fijos = [t for t in re.findall(r'StartsWith\("> ([^"]+)"', ventana) if any(c.startswith(t) for c in claves)]
        self.assertEqual(fijos, [])
