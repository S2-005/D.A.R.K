"""El agente de código con un modelo y un navegador de mentira: qué acepta, qué rechaza y qué deja en disco."""
import os
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from collections import Counter
import unittest.mock
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "dark_python"))

from especialistas import agente_codigo as agente, especialista_codigo  # noqa: E402
from utils.rutas_usuario import Lugar  # noqa: E402

PLAN = '<accion nombre="plan">La página es la silla del barbero: gira y cada vuelta enseña un corte distinto. Celeste #c9e4f5 con granate #7a1f2b.</accion>'
CERO = '<accion nombre="partir">cero</accion>'
HTML = '<!doctype html><html lang="es"><head><title>Navaja</title><link rel="stylesheet" href="estilo.css"></head><body><h1>Siéntate</h1><button>Girar la silla</button><script src="guion.js" defer></script></body></html>'
CSS = "body { background: #1c4a3a; color: #f2c14e; } h1 { font-size: 9vw; }"
JS = "document.querySelector('button').addEventListener('click', () => document.body.classList.toggle('girada'));"
HUELLA = {"rejilla": "TTTT....dddd", "fondo": [28, 74, 58], "figura": [242, 193, 78], "letra": "Overpass", "recorrido": "ventana"}


def setUpModule():
    """Frases en español y sin tocar el idioma elegido en el equipo (la detección lo escribiría)."""
    for objetivo, valor in (("_guardado", None), ("aplicar_deteccion", False), ("_guardar", None)):
        idioma = mock.patch(f"centro.idiomas.{objetivo}", return_value=valor)
        idioma.start()
        unittest.addModuleCleanup(idioma.stop)


def escribir(ruta, texto):
    return f'<accion nombre="escribir" ruta="{ruta}">\n{texto}\n</accion>'


PAGINA = escribir("index.html", HTML) + escribir("estilo.css", CSS) + escribir("guion.js", JS)
USAR = '<accion nombre="usar">\nclic "Girar la silla"\n</accion>'
MIRAR = '<accion nombre="mirar">¿Se distingue de otras barberías?</accion>'
TERMINAR = '<accion nombre="terminar">Una silla que gira.</accion>'


class Modelo:
    """Contesta en orden y repite la última respuesta. Guarda lo que le enseñaron."""

    def __init__(self, *respuestas):
        self.respuestas, self.vistos, self.dudas = list(respuestas), [], []

    entiende = ""                 # lo que contesta cuando se le pregunta qué ha entendido del encargo
    se_ve = "sí"                  # y cuando se le pregunta por un dato que suena a privado
    mal_escrito = "BIEN"          # y cuando se le dan los textos para que corrija la ortografía
    pasa = ""                     # y qué hay que hacer con cada teléfono y correo que ya sale en la página
    paleta = ""                   # y con qué se sustituye cada color
    de_este = ""                  # y la frase de este negocio en lugar de la del ejemplar

    def __call__(self, sistema, situacion, max_tokens=None):
        if sistema.startswith(agente._QUE_ENTIENDES[:60]):
            return True, self.entiende
        if sistema.startswith(agente._QUE_COLORES[:60]):
            self.dudas.append(situacion)
            return True, self.paleta
        if sistema.startswith(agente._QUE_PASA_CON[:60]):
            return True, self.pasa
        if sistema.startswith(agente._LA_DE_ESTE[:60]):
            return True, self.de_este
        if sistema.startswith(agente._SE_VE[:60]):
            self.dudas.append(sistema)
            return True, self.se_ve
        if sistema.startswith(agente._QUE_ESTA_MAL_ESCRITO[:60]):
            self.dudas.append(situacion)
            return True, self.mal_escrito
        self.vistos.append(situacion)
        r = self.respuestas.pop(0) if len(self.respuestas) > 1 else self.respuestas[0]
        return (True, r) if isinstance(r, str) else r


class Navegador:
    def __init__(self, captura, errores=(), cambio="aparece «Degradado»"):
        self.captura, self.errores, self.cambio = captura, list(errores), cambio

    def al_abrir(self, carpeta):
        return self.errores

    def abrir(self, carpeta, entrada, pasos):
        self.errores = self.al_abrir(carpeta)
        hechos = [{"paso": " ".join(p), "ok": True, "cambio": self.cambio} for p in pasos]
        return {"ok": not self.errores, "errores": self.errores, "avisos": [], "huella": HUELLA, "pasos": hechos, "capturas": [str(self.captura)]}


class ConCarpeta(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.base = Path(temporal.name)
        self.carpeta = self.base / "barberia"
        self.captura = self.base / "captura.jpg"
        self.captura.write_bytes(b"x")

    def agente(self, *respuestas, **opciones):
        self.modelo = Modelo(*respuestas)
        opciones.setdefault("navegador", Navegador(self.captura))
        opciones.setdefault("vision", lambda pregunta, capturas: (True, "Se ve bien."))
        return agente.AgenteCodigo(self.modelo, self.carpeta, **opciones)


class PruebaTaller(ConCarpeta):
    def test_ninguna_ruta_sale_del_proyecto(self):
        taller = agente.Taller(self.carpeta)
        for ruta in ("../fuera.html", "a/../../fuera.js", "C:/fuera.css", "/fuera.css", ".env.json", "a/.git/x.js", "con.js", "virus.exe", "", "x.html:oculto.js"):
            with self.subTest(ruta), self.assertRaises(agente.ErrorAccion):
                taller.escribir(ruta, "x")
        self.assertEqual(taller.archivos(), [])
        self.assertEqual([p.name for p in self.base.iterdir() if p.is_file()], ["captura.jpg"])

    def test_restaurar_no_toca_lo_que_no_creo(self):
        self.carpeta.mkdir()
        (self.carpeta / "antiguo.txt").write_bytes("año".encode("latin-1"))
        taller = agente.Taller(self.carpeta)
        foto = taller.foto()
        taller.escribir("nuevo.js", "1")
        taller.restaurar(foto)
        self.assertEqual((self.carpeta / "antiguo.txt").read_bytes(), "año".encode("latin-1"))
        self.assertFalse((self.carpeta / "nuevo.js").exists())


class PruebaProtocolo(unittest.TestCase):
    def test_lee_varias_acciones_con_cercas_y_comillas_simples(self):
        acciones = agente.leer_acciones("Pienso…\n<accion nombre='escribir' ruta='a.js'>\n```js\nlet a = 1 < 2;\n```\n</accion>\n<accion nombre=\"leer\" ruta=\"b.css\" desde=\"3\"/>")
        self.assertEqual([(a.nombre, a.datos, a.cuerpo) for a in acciones],
                         [("escribir", {"ruta": "a.js"}, "let a = 1 < 2;"), ("leer", {"ruta": "b.css", "desde": "3"}, "")])

    def test_una_edicion_entra_entera_o_no_entra(self):
        original = "uno\ndos\ndos\n"
        bueno = "<<<BUSCAR\nuno\n===\nUNO\n>>>"
        self.assertEqual(agente.aplicar_bloques(original, bueno), "UNO\ndos\ndos\n")
        for malo in ("<<<BUSCAR\ndos\n===\ntres\n>>>", "<<<BUSCAR\nnada\n===\ntres\n>>>"):
            with self.subTest(malo), self.assertRaises(agente.ErrorAccion):
                agente.aplicar_bloques(original, f"{bueno}\n{malo}")
        with self.assertRaises(agente.ErrorAccion):
            agente.aplicar_bloques(original, "sin bloques")


class PruebaFormatoTorcido(unittest.TestCase):
    """Lo que los modelos pequeños escriben de verdad en vez de lo que se les pide."""

    def test_un_cierre_en_ingles_o_que_falta_no_se_traga_el_archivo_siguiente(self):
        for cierre in ("</action>\n\n", "\n"):
            with self.subTest(cierre):
                leidas = agente.leer_acciones(f'<accion nombre="escribir" ruta="datos.js">\nlet a = 1;\n</script>\n{cierre}<accion nombre="escribir" ruta="index.html">\n<p>x</p>\n</accion>\n<action name="terminar">\nListo\n</action>')
                self.assertEqual([(a.nombre, a.datos.get("ruta"), a.cortada) for a in leidas], [("escribir", "datos.js", False), ("escribir", "index.html", False), ("terminar", None, False)])
                self.assertEqual(leidas[0].cuerpo, "let a = 1;\n</script>")
        taller = agente.Taller(self.carpeta) if hasattr(self, "carpeta") else None
        if taller:
            taller.escribir("datos.js", leidas[0].cuerpo)
            self.assertNotIn("script", taller.foto()["datos.js"])

    def test_etiquetas_con_el_nombre_de_la_accion(self):
        leidas = agente.leer_acciones('<leer ruta="a.py" desde="1">\n<editar ruta="a.py">x</editar>\n<accion name="usar">\n1. Clica "Pedir"\nclic "Ya"\n</accion>')
        self.assertEqual([(a.nombre, a.datos.get("ruta"), a.cuerpo) for a in leidas],
                         [("leer", "a.py", ""), ("editar", "a.py", "x"), ("usar", None, 'clic "Pedir"\nclic "Ya"')])


class PruebaBucle(ConCarpeta):
    def test_no_entrega_hasta_haberla_usado_y_mirado(self):
        entrega = self.agente(PLAN + CERO, PAGINA + TERMINAR, TERMINAR, USAR + MIRAR + TERMINAR).trabajar("Un juego de barbería")
        self.assertTrue(entrega.ok)
        self.assertEqual((entrega.motivo, entrega.turnos), ("terminado", 4))
        self.assertIn("Nadie la ha probado", self.modelo.vistos[2])
        self.assertFalse((self.carpeta / agente.ESTADO).exists())

    def test_sin_plan_no_se_escribe_codigo(self):
        for respuesta in (PAGINA, PLAN + PAGINA):
            self.agente(respuesta, limites=agente.Limites(turnos=1)).trabajar("Una página")
            self.assertEqual(agente.Taller(self.carpeta).archivos(), [])

    def test_un_boton_que_no_hace_nada_no_cuenta_como_probada(self):
        entrega = self.agente(PLAN + CERO, PAGINA, USAR + MIRAR + TERMINAR, limites=agente.Limites(turnos=3), navegador=Navegador(self.captura, cambio="")).trabajar("Un juego")
        self.assertEqual(entrega.motivo, "mejor_version")
        self.assertTrue(any("probado" in a for a in entrega.avisos))

    def test_con_errores_en_el_navegador_no_se_da_por_buena(self):
        entrega = self.agente(PLAN + CERO, PAGINA + USAR + MIRAR + TERMINAR, limites=agente.Limites(turnos=6), navegador=Navegador(self.captura, ["x is not defined"])).trabajar("Un juego")
        self.assertEqual((entrega.ok, entrega.motivo), (False, "agotado"))

    def test_una_copia_de_un_ejemplar_nunca_se_entrega(self):
        copia = "".join(escribir(r, t) for r, t in agente.codigo_ejemplar("cajon").items())
        entrega = self.agente(PLAN + CERO, copia, USAR + MIRAR + TERMINAR, limites=agente.Limites(turnos=9)).trabajar("Un juego")
        self.assertEqual((entrega.ok, entrega.motivo), (False, "agotado"))
        self.assertIn("es el de «cajon»", self.modelo.vistos[-1])

    def test_solo_se_ofrecen_las_paginas_que_le_van_al_negocio(self):
        memoria = agente.Memoria(self.carpeta.parent / "memoria.json")
        self.agente("frase, despiece", PLAN, limites=agente.Limites(turnos=1), memoria=memoria).trabajar("Una página para mi cerrajería")
        self.assertIn("- horno: cada cosa que se ofrece tiene su propia hora", self.modelo.vistos[0])
        self.assertIn("- frase (", self.modelo.vistos[1])
        self.assertNotIn("- horno (", self.modelo.vistos[1])
        self.agente("no lo sé", PLAN, limites=agente.Limites(turnos=1), memoria=memoria).trabajar("Una página para mi cerrajería")
        self.assertIn("- horno (", self.modelo.vistos[1], "si nadie sabe decirlo, se ofrecen todas")

    def test_una_pega_nueva_que_cita_algo_que_esta_en_la_pagina_tambien_se_arregla(self):
        ag = self.agente("")
        ag.defectos_dichos, ag.lo_leido = ["«la candado» debe ser «el candado»"], "La Llave Mágica: llave inglesa\nReservar"
        for pega, cuenta in {"«- La Llave Mágica: llave inglesa» es otra cosa": True, "«Comprar ya» no se entiende": False, "«la candado» sigue mal": True}.items():
            with self.subTest(pega):
                ag.mal_leido = [pega]
                self.assertEqual(ag._sigue_igual(), cuenta)

    def test_lo_que_acompana_a_un_dibujo_se_dice_con_su_nombre(self):
        datos = "const A = [{ nombre: 'Higos', vende: [{ que: 'frasco de higo', dibujo: 'uvas' }] }, { titulo: \"L'arbre\", dibujo: 'casco_de_obra' }, { nombre: 'Sin' }];"
        self.assertEqual(agente._dibujo_de_cada_cosa(datos), [("frasco de higo", "uvas"), ("L'arbre", "casco de obra")])

    def test_una_pagina_igual_que_la_anterior_se_rechaza(self):
        memoria = agente.Memoria(self.base / "paginas.json")
        memoria.anotar(HUELLA, ["horno"], "otra_barberia")
        self.agente(PLAN + CERO, PAGINA, USAR + MIRAR + TERMINAR, memoria=memoria, limites=agente.Limites(turnos=4)).trabajar("Un juego")
        self.assertIn("Se parece un 100%", self.modelo.vistos[3])
        self.assertNotIn("- horno (", self.modelo.vistos[0])
        self.carpeta = self.base / "otra"
        self.agente("frase", PLAN + '<accion nombre="partir">horno</accion>', limites=agente.Limites(turnos=2), memoria=memoria).trabajar("Una página")
        self.assertIn("se usó hace poco", self.modelo.vistos[2])

    def test_una_respuesta_cortada_se_continua(self):
        cortada = '<accion nombre="escribir" ruta="guion.js">\nlet a = 1;\nlet b = 2;\nlet c ='
        sigue = '<accion nombre="anadir" ruta="guion.js">\nlet c = 3;\n</accion>'
        self.agente(PLAN + CERO, cortada, sigue, limites=agente.Limites(turnos=3)).trabajar("Un juego")
        self.assertEqual((self.carpeta / "guion.js").read_text(encoding="utf-8"), "let a = 1;\nlet b = 2;\nlet c = 3;\n")
        self.assertIn("guardado hasta «let b = 2;»", self.modelo.vistos[2])

    def test_sin_modelo_se_guarda_y_se_reanuda(self):
        primera = self.agente(PLAN + CERO, PAGINA, (False, "cuota diaria")).trabajar("Un juego")
        self.assertEqual((primera.ok, primera.motivo), (False, "sin_modelo"))
        segunda = self.agente(USAR + MIRAR + TERMINAR).trabajar("Un juego")
        self.assertEqual((segunda.motivo, segunda.turnos), ("terminado", 3))
        self.assertIn("silla del barbero", self.modelo.vistos[0])

    def test_sin_navegador_se_entrega_diciendolo(self):
        entrega = self.agente(PLAN + CERO, PAGINA + TERMINAR, navegador=None, vision=None).trabajar("Un juego")
        self.assertTrue(entrega.ok)
        self.assertIn("No se ha podido abrir", entrega.avisos[0])

    def test_la_situacion_cabe_en_lo_que_admite_el_modelo(self):
        limites = agente.Limites(turnos=3, entrada_tokens=9000)
        ag = self.agente(PLAN + '<accion nombre="partir">plano</accion>', PLAN, limites=limites)
        ag.trabajar("Una página")
        for vista in self.modelo.vistos:
            self.assertLess(agente.tokens(ag._sistema()) + agente.tokens(vista), 9300)
        self.assertIn("--- datos.js", self.modelo.vistos[1])
        self.assertNotIn("--- guion.js", self.modelo.vistos[1], "lo que no se toca no gasta sitio")

    def test_con_un_modelo_pequeno_lo_que_se_reescribe_se_ve_entero(self):
        for ficha in agente.catalogo():
            self.carpeta = self.base / ficha["nombre"]
            ag = self.agente(PLAN + f'<accion nombre="partir">{ficha["nombre"]}</accion>', "nada", limites=agente.Limites(turnos=2, entrada_tokens=4900, salida_tokens=2700))
            ag.trabajar("Una página para mi negocio")
            self.assertIn(ag.taller.leer("datos.js").strip(), self.modelo.vistos[1], ficha["nombre"])
            self.assertLess(agente.tokens(ag._sistema()) + agente.tokens(self.modelo.vistos[1]), 5000, ficha["nombre"])


class PruebaReescritura(ConCarpeta):
    """Partir de un ejemplar y no poder entregarlo mientras quede algo suyo."""

    BASE = {
        "index.html": '<!doctype html><html lang="es"><head><title>Discos</title><link rel="stylesheet" href="estilo.css"></head><body>'
                      '<h1>Pasa los discos con el dedo</h1><div id="cajon"></div><script src="datos.js"></script><script src="guion.js"></script></body></html>',
        "estilo.css": "@font-face{font-family:Familjen Grotesk;src:url(letras/familjen-grotesk-latin-400-normal.woff2)}\nbody{background:#f3a9c4;color:#0e392d}",
        "datos.js": "const DISCOS = [{titulo: 'Una noche en la azotea', cara: 'Doce canciones para bailar'}];",
        "guion.js": "for (const d of DISCOS) document.getElementById('cajon').append(d.titulo, d.cara);\nconst AVISO = 'Te guardamos el disco hoy';",
    }
    NUEVA = {
        "index.html": BASE["index.html"].replace("Discos", "Barbería").replace("Pasa los discos con el dedo", "Elige cómo quieres salir de aquí"),
        "datos.js": "const DISCOS = [{titulo: 'Degradado bajo con tijera', cara: 'Media hora en el sillón'}];",
    }
    GUION = '<accion nombre="editar" ruta="guion.js">\n<<<BUSCAR\nTe guardamos el disco hoy\n===\nTe esperamos en el sillón\n>>>\n</accion>'

    def setUp(self):
        super().setUp()
        real = agente.codigo_ejemplar
        doble = patch.object(agente, "codigo_ejemplar", side_effect=lambda n: dict(self.BASE) if n == "cajon" else real(n))
        doble.start()
        self.addCleanup(doble.stop)

    def partir(self, nombre="cajon"):
        return PLAN + f'<accion nombre="partir">{nombre}</accion>'

    def reescrita(self, **cambios):
        return "".join(escribir(r, t) for r, t in {**self.NUEVA, **cambios}.items())

    def test_parte_de_una_pagina_que_funciona_y_se_entrega_cuando_ya_es_otra(self):
        entrega = self.agente(self.partir(), TERMINAR, self.reescrita(), self.GUION, MIRAR + TERMINAR,
                              limites=agente.Limites(turnos=12)).trabajar("Una página para una barbería")
        self.assertIn("escribir datos.js entero", self.modelo.vistos[1])
        self.assertIn("datos.js todavía es de «cajon»", self.modelo.vistos[2])
        self.assertIn("la tarea sale entera", self.modelo.vistos[-1], "la usa el sistema, sin gastar un turno")
        self.assertTrue(entrega.ok, entrega)
        self.assertNotIn("letras/familjen-grotesk-latin-", (self.carpeta / "estilo.css").read_text(encoding="utf-8"))

    def test_con_terminar_junto_al_ultimo_archivo_se_entrega_sin_otra_vuelta(self):
        entrega = self.agente(self.partir(), self.reescrita() + TERMINAR, vision=lambda *_: (True, "BIEN")).trabajar("Una página para una barbería")
        self.assertEqual((entrega.motivo, entrega.turnos, entrega.resumen), ("terminado", 2, "Una silla que gira."))

    def test_lo_que_se_ve_mal_se_arregla_y_no_se_mira_mas_de_dos_veces(self):
        preguntas = []
        def vision(pregunta, _):
            preguntas.append(pregunta)
            return True, "1. **El rótulo «Corte»** sale tapado por el dibujo en la captura de móvil."
        arreglo = '<accion nombre="editar" ruta="index.html">\n<<<BUSCAR\n</body>\n===\n<!-- {} -->\n</body>\n>>>\n</accion>'
        ag = self.agente(self.partir(), self.reescrita() + TERMINAR, arreglo.format(1), arreglo.format(2), TERMINAR, vision=vision)
        entrega = ag.trabajar("Una página para una barbería")
        self.assertIn("- Al mirarla se vio esto: El rótulo «Corte» sale tapado", self.modelo.vistos[2])
        self.assertEqual((entrega.motivo, entrega.turnos), ("terminado", 3), "con el arreglo y el resumen que ya había, se entrega")
        self.assertEqual(len(preguntas), 2)
        self.assertIn("responde solo: BIEN", preguntas[0])

    def test_si_al_usarla_no_pasa_nada_no_se_entrega(self):
        for cambio, dicho in (("", "no pasa nada en pantalla"), ("aparece «undefined»", "le falta un campo")):
            self.carpeta = self.base / dicho
            entrega = self.agente(self.partir(), self.reescrita(), MIRAR + TERMINAR, limites=agente.Limites(turnos=4), navegador=Navegador(self.captura, cambio=cambio)).trabajar("Una página para una barbería")
            self.assertFalse(entrega.ok)
            self.assertIn(dicho, self.modelo.vistos[2])

    def test_el_mecanismo_no_se_rehace_ni_se_queda_sin_lo_que_lee(self):
        self.agente(self.partir(), escribir("guion.js", "let x = 1;") + escribir("datos.js", "const CORTES = ['Degradado bajo con tijera'];"),
                    limites=agente.Limites(turnos=3)).trabajar("Una página para una barbería")
        self.assertIn("guion.js funciona y rehacerlo entero lo rompe", self.modelo.vistos[2])
        self.assertIn("datos.js ya no define DISCOS", self.modelo.vistos[2])
        for archivo, texto, aviso in (("datos.js", "const DISCOS = [{titulo: 'Corte'}];", "faltan los campos cara"),
                                      ("index.html", self.NUEVA["index.html"].replace('id="cajon"', ""), "ha perdido los id cajon"),
                                      ("index.html", self.NUEVA["index.html"].replace('<script src="datos.js"></script>', ""), "no carga datos.js")):
            self.assertIn(aviso, " ".join(agente.mecanismo_roto("cajon", {**self.BASE, archivo: texto})))
        self.assertEqual(agente.mecanismo_roto("cajon", self.BASE), [])

    def test_lo_que_pidio_se_le_dice_antes_de_escribir_y_si_no_sale_se_cuenta(self):
        listo = '<accion nombre="terminar">La página está lista, con sus cortes y el botón para regalar.</accion>'
        entrega = self.agente(self.partir(), self.reescrita() + listo, listo, listo, listo, listo, limites=agente.Limites(turnos=8)).trabajar("Una página para una barbería, y que se pueda regalar un corte")
        self.assertIn("Pidió regalar y en la página no se puede", self.modelo.vistos[1])
        self.assertIn("Ahora toca: Pidió regalar", self.modelo.vistos[2], "no se le puede decir a la vez que falta y que termine")
        self.assertTrue(entrega.ok, entrega.motivo)
        self.assertNotIn("botón para regalar", entrega.resumen)
        self.assertIn("Lo de regalar no lo he conseguido poner: dígame «añade a la página lo de regalar»", entrega.resumen)

    def test_un_index_que_rompe_la_pagina_no_se_guarda(self):
        """Reescrito a ciegas perdió trece piezas y dejó la pantalla vacía: costó el cupo del día."""
        self.agente(self.partir(), escribir("datos.js", self.NUEVA["datos.js"]) + escribir("index.html", "<title>Otra</title><h1>Hola</h1>"), limites=agente.Limites(turnos=3)).trabajar("Una página para una barbería")
        self.assertIn("el tuyo dejaba la página sin funcionar", self.modelo.vistos[2])
        quedo = (self.carpeta / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="cajon"', quedo)
        self.assertIn("<h1>Hola</h1>", quedo, "sus frases sí se aprovechan")
        distinto = "<p>Uno</p><p>Dos</p><p>Tres</p><title>Otra</title>"
        self.assertEqual(agente.con_los_textos_de(distinto, self.BASE["index.html"], False), self.BASE["index.html"], "de una página que no se parece, ninguna")

    def test_lo_que_se_lee_se_cambia_por_su_numero_sin_tocar_las_etiquetas(self):
        """Reescribir las etiquetas costaba cuatro turnos: se cortaba, perdía los id y convertía el día en una casilla."""
        for e in agente.catalogo():
            suyo = agente.codigo_ejemplar(e["nombre"])
            hay = agente.textos_de(suyo["index.html"])
            nuevo = agente.poner_textos(suyo["index.html"], {n: f"Nuevo & <{n}>" for n in range(1, len(hay) + 1)})
            self.assertEqual([t for _, t in agente.textos_de(nuevo)], [f"Nuevo & <{n}>" for n in range(1, len(hay) + 1)], e["nombre"])
            self.assertEqual(agente.mecanismo_roto(e["nombre"], {**suyo, "index.html": nuevo}), [], e["nombre"])
        html = '<title>Bar Pepe</title><h1>Bar Pepe</h1>\n<p>Cañas y vino</p>\n<button id="b">Pedir</button>'
        self.assertEqual(agente.poner_textos(html, {1: "Lola", 2: "", 3: ""}), '<title>Lola</title><h1>Lola</h1>\n<button id="b">Pedir</button>', "el nombre, en todas partes; la frase vacía se va; el botón se queda con el suyo")
        entrega = self.agente(self.partir(), escribir("datos.js", self.NUEVA["datos.js"]) + '<accion nombre="textos">\n1 title: Barbería\n2: «Elige cómo quieres salir de aquí»\n</accion>' + TERMINAR).trabajar("Una página para una barbería")
        self.assertIn("1 title: Discos\n2 h1: Pasa los discos con el dedo", self.modelo.vistos[1])
        self.assertEqual((entrega.motivo, entrega.turnos), ("terminado", 2))
        self.assertEqual((self.carpeta / "index.html").read_text(encoding="utf-8").strip(), self.NUEVA["index.html"])

    def test_lo_que_entiende_el_modelo_manda_y_se_comprueba_con_lo_que_dijo(self):
        """«El mío no, pon el del local»: cada persona lo dice a su manera, y las reglas publicaban el que no era."""
        aqui = agente.Aqui(*agente._PAISES["ES"]) if "ES" in agente._PAISES else next(agente.Aqui(*v) for v in agente._PAISES.values() if v[0] == "ES")
        suyo = "Una web para mi bar. El 654 32 10 98 es el mío, pa ti na más. El del local es 913456789. Y que puedan pillar mesa"
        dice = lambda sale, no, sin_tel="no", hacer="ninguna", sin_mail="no": f"publicar: {sale}\nno publicar: {no}\nsin teléfono: {sin_tel}\nsin correo: {sin_mail}\npoder hacer: {hacer}\nduda: no"
        leido, hacer = agente.entender(suyo, dice("913456789", "654 32 10 98", hacer="reservar"), aqui)
        self.assertEqual(([d.escrito for d in leido.dados], leido.retirados, hacer), (["913456789"], frozenset({"654321098"}), frozenset({"reservar"})))
        self.assertEqual([d.escrito for d in agente.entender(suyo, dice("913456789, 699 88 77 66", "ninguno"), aqui)[0].dados], ["913456789"], "uno que no ha escrito nadie no entra")
        for mal in ("913 45 67 98", "13456789"):
            self.assertEqual([d.escrito for d in agente.entender("Una web para mi bar, el teléfono es 913456789", dice(mal, "ninguno"), aqui)[0].dados], ["913456789"], f"copió mal una cifra: {mal}")
        for malo in ("", "No sé qué contestar", dice("913456789", "913456789"), dice("913456789", "ninguno", sin_tel="sí")):
            self.assertIsNone(agente.entender(suyo, malo, aqui), malo)
        self.assertEqual(agente.entender(suyo, dice("ninguno", "654 32 10 98", sin_tel="Sí"), aqui)[0].no_quiere, frozenset({"tel"}))
        self.assertEqual(agente.entender(suyo, dice("913456789 (WhatsApp)", "654321098"), aqui)[0].dados[0].tipo, "w")
        self.assertFalse(agente.entender("Un bar sin gluten, tel 913456789, no cerramos a mediodía", dice("913456789", "ninguno"), aqui)[0].duda, "nada que avisar")
        encargo = agente.Encargo("Una web donde puedan pillar mesa")
        encargo.hacer = frozenset({"reservar"})
        self.assertEqual(agente.lo_que_no_hace(encargo, {"index.html": "<p>Hola</p>"}), ["reservar"])
        ag = self.agente(self.partir(), escribir("datos.js", self.NUEVA["datos.js"] + "\nconst TELEFONO = '654321098';") + escribir("index.html", self.NUEVA["index.html"]) + TERMINAR)
        self.modelo.entiende = dice("913456789", "654 32 10 98")
        with patch.object(agente, "aqui", return_value=aqui):
            entrega = ag.trabajar(suyo)
        self.assertTrue(entrega.ok, entrega)
        self.assertIn("const TELEFONO = '913456789'", (self.carpeta / "datos.js").read_text(encoding="utf-8"))

    def test_quitar_el_telefono_de_una_pagina_hecha_lo_quita_de_todos_los_archivos(self):
        self.carpeta.mkdir()
        (self.carpeta / "index.html").write_text("<!doctype html><title>Leo</title><h1>Motos Leo</h1><p id='tel'></p><footer>Llámanos al 654 32 10 98</footer><script src='datos.js'></script>", encoding="utf-8")
        (self.carpeta / "datos.js").write_text("const TELEFONO = '913456789';\ndocument.getElementById('tel').textContent = TELEFONO;\n", encoding="utf-8")
        cambia = lambda ruta, antes, ahora: f'<accion nombre="editar" ruta="{ruta}">\n<<<BUSCAR\n{antes}\n===\n{ahora}\n>>>\n</accion>'
        ag = self.agente(cambia("datos.js", "'913456789'", "''") + TERMINAR, cambia("index.html", "<footer>Llámanos al 654 32 10 98</footer>", "") + TERMINAR, TERMINAR)
        self.modelo.entiende = "publicar: ninguno\nno publicar: ninguno\nsin teléfono: sí\nsin correo: no\npoder hacer: ninguna"
        entrega = ag.trabajar("quita mi teléfono de la página", cambio=True)
        self.assertIn("sigue en index.html (654 32 10 98)", self.modelo.vistos[1])
        self.assertTrue(entrega.ok, entrega)
        self.assertNotIn("654", (self.carpeta / "index.html").read_text(encoding="utf-8"))

        for pide, queda in (("quita mi teléfono 654321098 de la página", ""), ("quita mi teléfono de la página", ""), ("mi teléfono ya no es el 654321098, ahora es el 622334455", "Llámanos al 622334455")):
            self.carpeta = self.base / f"otra{len(pide)}"
            self.carpeta.mkdir()
            (self.carpeta / "index.html").write_text("<!doctype html><title>Leo</title><h1>Motos Leo</h1><footer>Llámanos al 654 32 10 98</footer><p>Abrimos a las 9.</p><script src='datos.js'></script>", encoding="utf-8")
            (self.carpeta / "datos.js").write_text("const TELEFONO = '654321098';\n", encoding="utf-8")
            entrega = self.agente(cambia("datos.js", "'654321098'", "'622334455'" if queda else "''") + TERMINAR, TERMINAR).trabajar(pide, cambio=True)
            html = (self.carpeta / "index.html").read_text(encoding="utf-8")
            self.assertTrue(entrega.ok, entrega)
            self.assertNotIn("654", html)
            self.assertIn(f"<footer>{queda}</footer><p>Abrimos a las 9.</p>", html)
            self.assertIn("salía en más sitios de la página", " ".join(entrega.avisos), "se le cuenta")

    def test_quitar_un_dato_no_rompe_el_codigo_que_lo_rodea(self):
        for ruta, antes, sin, con in (
            ("datos.js", "const T = (n) => `${n > 1 ? 'Os' : 'Te'} esperamos en el 654321098`;", "const T = (n) => ``;", "const T = (n) => `${n > 1 ? 'Os' : 'Te'} esperamos en el 913456789`;"),
            ("datos.js", "const C = { tel: 654321098, nombre: 'Leo' };", "const C = { tel: \"\", nombre: 'Leo' };", "const C = { tel: 913456789, nombre: 'Leo' };"),
            ("datos.js", "const u = `https://wa.me/34654321098?text=${x}`;", "const u = ``;", "const u = `https://wa.me/34913456789?text=${x}`;"),
            ("datos.js", "const P = 'Calle Luna, 3. Tel. 654 32 10 98';", "const P = 'Calle Luna, 3.';", "const P = 'Calle Luna, 3. Tel. 913456789';"),
            ("index.html", "<p>Llama al 654321098 o escribe a ana@x.es</p>", "<p>Escribe a ana@x.es</p>", "<p>Llama al 913456789 o escribe a ana@x.es</p>"),
            ("index.html", "<p>Móvil: 654321098 · Fijo: 913456789</p>", "<p>Fijo: 913456789</p>", "<p>Fijo: 913456789</p>"),
            ("index.html", "<p>Llámanos al 654 32 10 98 o al 913456789.</p>", "<p>Llámanos al 913456789.</p>", "<p>Llámanos al 913456789.</p>"),
            ("index.html", "<div data-tel=654321098 class=b>Hola</div>", '<div data-tel="" class=b>Hola</div>', '<div data-tel="913456789" class=b>Hola</div>'),
        ):
            with self.subTest(antes):
                self.assertEqual(agente.tachar(ruta, antes, "654321098", 9), sin)
                self.assertEqual(agente.tachar(ruta, antes, "654321098", 9, "913456789"), con)

    def test_dos_precios_seguidos_no_son_un_telefono(self):
        self.assertEqual([d.escrito for d in agente.contactos("Barbería, cortes a 25000 40000 y llamen al 3001234567", 10, "57").dados], ["3001234567"])

    def test_lo_que_la_persona_tiene_que_saber_llega_siempre(self):
        """Solo se decía el primer aviso, y ninguno si se acababan los turnos: el WhatsApp mal escrito se quedaba sin contar."""
        suyo = "Compruebe el WhatsApp: el 612345678 tiene 9 cifras y los de aquí llevan 10."
        hablados = especialista_codigo.EspecialistaCodigo._avisos_hablados
        self.assertEqual(hablados(agente.Entrega(True, avisos=[suyo], motivo="terminado", suyo=suyo)), [f"Tenga en cuenta: {suyo}"])
        self.assertEqual(hablados(agente.Entrega(True, avisos=["Nadie ha podido mirar cómo queda.", "Otro.", suyo], motivo="terminado", suyo=suyo)), ["Tenga en cuenta: Nadie ha podido mirar cómo queda.", suyo])
        self.assertEqual(hablados(agente.Entrega(True, avisos=["Al mirarla se vio esto", suyo], motivo="mejor_version", suyo=suyo))[-1], suyo)
        self.assertEqual(hablados(agente.Entrega(True, motivo="terminado")), [])

    def test_las_erratas_se_corrigen_sin_gastar_un_turno(self):
        nueva = {**self.NUEVA, "datos.js": self.NUEVA["datos.js"] + "\nconst CONSEJOS = ['El corte aguanta salta de peine una semana entera', 'Siéntate en el sillon y elige con calma'];\nconst FIGURA = 'sillon';\n"}
        navegador = Navegador(self.captura)
        navegador.leer = lambda carpeta, paginas: {"index.html": {"lineas": [], "voz": ["Elige cómo quieres salir de aquí"]}}
        dice = "«con su foto y el precio» → «con su foto y sin precio»"
        ag = self.agente(self.partir(), "".join(escribir(r, t) for r, t in nueva.items()) + TERMINAR, dice, TERMINAR, navegador=navegador, vision=lambda *_: (True, "BIEN"))
        self.modelo.mal_escrito = "aguanta salta de peine → aguanta falta de peine\nsillon → sillón"
        entrega = ag.trabajar("Una página para una barbería")
        self.assertTrue(entrega.ok, entrega)
        self.assertIn("- El corte aguanta salta de peine una semana entera", "\n".join(self.modelo.dudas), "lo que solo se ve al abrir cada cosa también se repasa")
        datos = (self.carpeta / "datos.js").read_text(encoding="utf-8")
        self.assertIn("aguanta falta de peine", datos)
        self.assertIn("const FIGURA = 'sillon'", datos, "también es el nombre de un dibujo: no se toca")
        self.assertNotIn("con su foto", "\n".join(self.modelo.vistos), "ni la errata ni la frase que no está en la página cuestan un turno")

    def test_quitar_una_frase_no_se_lleva_el_correo(self):
        """Sin modelo que lo aclare, «quítala» se tomaba por el último contacto que había dado."""
        base = "una web para mi taller, móvil 654321098 y correo hola@navaja.es\n\n"
        for dice in ("la frase de arriba no me gusta, quítala", "el botón rojo, quítalo", "la imagen no, sácala", "el segundo párrafo sobra: elimínalo"):
            self.assertEqual(agente.contactos(base + dice, 9, "34").retirados, frozenset(), dice)
        for dice in ("quítalo", "el correo no me gusta, quítalo", "el botón del correo, quítalo"):
            self.assertIn("hola@navaja.es", agente.contactos(base + dice, 9, "34").retirados, dice)

    def test_los_textos_se_leen_como_los_numere_cada_modelo(self):
        lee = [("title", "Tahona"), ("h1", "El pan sale a su hora"), ("p", "Abrimos a las siete"), ("button ir", "Ver qué hay")]
        bien = {2: "Cada clase a su hora", 3: "Abrimos a las seis"}
        for como in ("{n}: {t}", "{n}. {t}", "{n}) {t}", "- {n}: {t}", "**{n}:** {t}", "{n}: **{t}**", "{n} - {t}", "{n} → {t}", "Línea {n}: {t}", "[{n}] {t}", "| {n} | {t} |", "{n} h1: {t}", "{n}: «{t}»", '  "{n}": "{t}",'):
            self.assertEqual(agente.leer_textos("\n".join(como.format(n=n, t=t) for n, t in bien.items()), lee), (bien, []), como)
        self.assertEqual(agente.leer_textos('{"2": "Cada clase a su hora", "3": "Abrimos a las seis"}', lee)[0], bien)
        self.assertEqual(agente.leer_textos("1: Pulso 2: Cada clase a su hora 3: Abrimos de 6:00 a 9:00 4: Ver las clases", lee)[0],
                         {1: "Pulso", 2: "Cada clase a su hora", 3: "Abrimos de 6:00 a 9:00", 4: "Ver las clases"})
        # Un horario o una fecha al principio de un renglón siguen a la frase de antes; no son la frase 5 ni la 12.
        self.assertEqual(agente.leer_textos("3: Abrimos de lunes a viernes de\n1:00 a 2:00 y cerramos el\n4 de octubre: descansamos", lee)[0], {3: "Abrimos de lunes a viernes de 1:00 a 2:00 y cerramos el 4 de octubre: descansamos"})
        self.assertEqual(agente.leer_textos("4: Apartar mi cupo\n\nHe dejado los demás como estaban.", lee)[0], {4: "Apartar mi cupo"})
        self.assertEqual(agente.leer_textos("2: El pan sale a su hora -> Cada <em>clase</em><br>a su hora\n3: (vacío)\n40: Sobra", lee), ({2: "Cada clase a su hora", 3: ""}, [40]))

    def test_los_textos_se_leen_tambien_con_adornos_listas_y_explicaciones(self):
        lee = [("title", "Tahona"), ("h1 ahora", "El pan sale a su hora"), ("p", "Abrimos a las siete"), ("button ir", "Ver qué hay")]
        bien = {2: "Cada clase a su hora", 3: "Abrimos a las seis"}
        cuerpos = {
            "```json\n[{\"n\": 2, \"nuevo\": \"Cada clase a su hora\"}, {\"n\": 3, \"nuevo\": \"Abrimos a las seis\"}]\n```": bien,
            "| 2 | El pan sale a su hora | Cada clase a su hora |\n| 3 | Abrimos a las siete | Abrimos a las seis |": bien,
            "2.- Cada clase a su hora\n3.- Abrimos a las seis": bien, "2: h1: Cada clase a su hora\n3: p: Abrimos a las seis": bien, "2 Cada clase a su hora\n3 Abrimos a las seis": bien,
            "2: El pan sale… → Cada clase a su hora\n3: Ab… → Abrimos a las seis": bien, "2: Antes: El pan sale a su hora Ahora: Cada clase a su hora\n3: Abrimos a las seis": bien,
            "2: Cada clase a su hora\n3: Abrimos a las seis\n4: (sin cambios)\nLos demás textos se quedan como están.": bien,
            "2: «Fuerza» y «Boxeo»": {2: "«Fuerza» y «Boxeo»"}, "3: Trae:\n1. Toalla\n2. Agua": {3: "Trae: Toalla, Agua"}, "2:Hola\n3:24 horas abiertos\n4:Ver": {2: "Hola", 3: "24 horas abiertos", 4: "Ver"},
        }
        for cuerpo, sale in cuerpos.items():
            self.assertEqual(agente.leer_textos(cuerpo, lee)[0], sale, cuerpo)

    def test_un_hueco_sin_rellenar_no_llega_a_la_pagina(self):
        """«Encuéntranos en la calle X, puerta azul»: lo escribió un modelo de verdad y se publicó."""
        html = "<h1>Barro Lento</h1><p>Encuéntranos en la calle X, puerta azul.</p><p>Damos clase los sábados. Escríbenos a [correo del taller].</p><p>Entra por la plaza y sube.</p>"
        self.assertEqual([t for _, t in agente.textos_de(agente._sin_huecos("index.html", html, "un taller"))], ["Barro Lento", "Damos clase los sábados.", "Entra por la plaza y sube."])
        self.assertEqual(agente._sin_huecos("datos.js", "const T = { d: 'Calle X. Ven', f: ([nombre, dia]) => nombre };", ""), "const T = { d: 'Ven', f: ([nombre, dia]) => nombre };")
        self.assertIn("calle Z", agente._sin_huecos("index.html", "<p>Estamos en la calle Z.</p>", "un bar en la calle Z"), "si lo dijo ella, es su calle")

    def test_quien_lee_la_pagina_no_gasta_turnos_con_lo_que_no_esta_en_ella(self):
        leido, lleva = "Taza de barro\nQuisiera apartar estas piezas:\n- Mañana de cerámica: calendario\n- Pizza: bicicleta", "- Mañana de cerámica: calendario\n- Pizza: bicicleta"
        vale = lambda f: agente._es_de_la_pagina(f, leido) and not agente._otro_dibujo_que_no_hay(f, lleva)
        for f in ("«Una carta en letra enorme» → «Eliminar esta descripción»", "«Mañana de cerámica: calendario» → «Mañana de cerámica: imagen de la clase»", "«. Quisiera apartar estas piezas:» → «Quisiera apartar estas piezas:»"):
            self.assertFalse(vale(f), f)
        for f in ("«Pizza: bicicleta» → «Pizza: pizza»", "«Taza de barro» → «Taza de barro cocido»", "Falta cómo apuntarse a la clase"):
            self.assertTrue(vale(f), f)
        self.assertEqual(agente._escondidos("m = '. Quisiera apartar estas piezas:\\n' + lista", ""), ["Quisiera apartar estas piezas:"])

    def test_el_resumen_no_se_queda_en_el_telefono(self):
        ag = self.agente(TERMINAR)
        ag.tipo, ag.cambio, ag.lectura, ag.plan = "web", False, False, ""
        ag.taller.escribir("index.html", "<a href='https://wa.me/573001234567'>WhatsApp</a>")
        self.assertEqual(ag._para_la_persona("Corregí datos.js. El WhatsApp es 300 123 45 67."), "La página ya está lista. El WhatsApp es 300 123 45 67.")
        self.assertEqual(ag._para_la_persona("Se aparta una pieza y se escribe por WhatsApp con ella ya puesta en el mensaje."), "Se aparta una pieza y se escribe por WhatsApp con ella ya puesta en el mensaje.")

    def test_una_palabra_que_existe_no_es_una_errata(self):
        for mal, bien in (("cita previa", "cinta previa"), ("con Marta", "con María")):
            self.assertFalse(agente._es_errata(mal, bien, "", "Pide tu cita. Cita previa con Marta."), mal)
        for mal, bien in (("tostada con palta", "tostada con plata"), ("saco con Yeison", "saco con Jason"), ("reservá tu turno", "reserva tu turno")):
            self.assertFalse(agente._es_errata(mal, bien, "Tostadas con palta, y el saco con yeison", ""), f"{mal}: lo escribió ella, o es de su país")
        for mal, bien in (("para almorsar", "para almorzar"), ("el telefono", "el teléfono"), ("con Maria", "con María"), ("de lunes a savado", "de lunes a sábado")):
            self.assertTrue(agente._es_errata(mal, bien, "", ""), mal)

    def test_una_frase_del_ejemplar_que_nadie_quita_no_deja_sin_pagina(self):
        """El horario del otro negocio bloqueaba la entrega hasta agotar los turnos."""
        suya = "<p>Calle del Surco, 7. Abrimos de lunes a sábado, de once a ocho.</p>"
        with patch.dict(self.BASE, {"index.html": self.BASE["index.html"].replace("<script", suya + "<script", 1)}):
            nueva = {**self.NUEVA, "index.html": self.NUEVA["index.html"].replace("<script", suya.replace("Calle del Surco, 7. ", "") + "<script", 1)}
            ag = self.agente(self.partir(), "".join(escribir(r, t) for r, t in nueva.items()) + self.GUION + TERMINAR, TERMINAR, vision=lambda *_: (True, "BIEN"))
            entrega = ag.trabajar("Una página para una barbería")
        self.assertTrue(entrega.ok, entrega)
        self.assertNotIn("lunes a sábado", (self.carpeta / "index.html").read_text(encoding="utf-8"))
        self.assertLess(entrega.turnos, 6)

    def test_quitar_un_dato_de_un_sitio_no_lo_quita_de_toda_la_pagina(self):
        html = "<!doctype html><title>Leo</title><header><h1>Motos Leo</h1><p>Llámanos: 654 32 10 98</p></header><footer>Pide cita en el 654 32 10 98</footer>"
        for pide in ("Quita el teléfono de la cabecera, que se ve feo", "El teléfono sale dos veces, quita uno", "Quita el teléfono de arriba"):
            self.carpeta = self.base / f"sitio{len(pide)}"
            self.carpeta.mkdir()
            (self.carpeta / "index.html").write_text(html, encoding="utf-8")
            quita = '<accion nombre="editar" ruta="index.html">\n<<<BUSCAR\n<p>Llámanos: 654 32 10 98</p>\n===\n>>>\n</accion>'
            entrega = self.agente(quita + TERMINAR, TERMINAR).trabajar(pide, cambio=True)
            self.assertTrue(entrega.ok, entrega)
            self.assertIn("Pide cita en el 654 32 10 98", (self.carpeta / "index.html").read_text(encoding="utf-8"), pide)

    def test_una_nota_de_quien_programa_no_se_publica(self):
        lee = [("title", "Tahona"), ("p", "Plaza del Trigo, 3"), ("button", "Guardar mi pan")]
        for nota in ("(quitar, no dio la dirección)", "(vacío: no la dio)", "**(eliminar línea)**", "N/A", "ELIMINAR", "∅", "(no aplica)", "(sin dirección)"):
            self.assertEqual(agente.leer_textos(f"1: Pulso\n2: {nota}\n3: Apartar", lee)[0], {1: "Pulso", 2: "", 3: "Apartar"}, nota)
        for nota in ("(se mantiene igual)", "(igual que antes)", "igual", "_(sin cambios, sirve igual)_", "[sin modificar]", "...", "= (igual)"):
            self.assertEqual(agente.leer_textos(f"1: Pulso\n2: {nota}\n3: Apartar", lee)[0], {1: "Pulso", 3: "Apartar"}, nota)
        # Lo que sigue en otro renglón es suyo, salvo que hable de los textos.
        for sigue in ("El resto lo pagas al recoger, no se cobra envío.", "He dejado como nuevas más de mil.", "Nota: los festivos cerramos.", "No toco nada sin que lo apruebes."):
            self.assertEqual(agente.leer_textos(f"1: Pulso\n2: Pagas la mitad.\n{sigue}", lee)[0][2], f"Pagas la mitad. {sigue}")
        for sobra in ("El resto se mantiene igual.", "He quitado la dirección porque no me la han dado.", "El 19 y el 20 los dejo vacíos.", "Los textos 7 a 9 no cambian.", "(El resto igual)"):
            self.assertEqual(agente.leer_textos(f"1: Pulso\n2: Pagas la mitad.\n{sobra}", lee)[0][2], "Pagas la mitad.", sobra)

    def test_que_pasa_con_cada_telefono_lo_dice_quien_lo_entiende(self):
        """«Añade otro teléfono» borraba el de siempre, y «ya no uso ese» lo dejaba en media página."""
        html = "<!doctype html><title>Leo</title><header><h1>Motos Leo</h1><p>Llámanos: 654 32 10 98</p></header><p>Escríbenos al 654 32 10 98</p><footer>Pide cita en el 654 32 10 98</footer>"
        arriba, mas = ("<p>Llámanos: 654 32 10 98</p>", "<p>Llámanos: 611 22 33 44</p>"), ("<footer>", "<p>Por la tarde: 611 22 33 44</p><footer>")
        for n, (pide, pasa, edita, viejos, nuevos) in enumerate((
            ("Añade un nuevo teléfono, el 611 22 33 44, para la tarde", "654 32 10 98: igual", mas, 3, 1),
            ("Añade un nuevo teléfono, el 611 22 33 44, para la tarde", "", mas, 3, 1),
            ("Tengo otro móvil, 611 22 33 44", "- **654 32 10 98**: cambiar por: 611 22 33 44", arriba, 0, 3),
            ("Ya no uso ese número, pon este: 611 22 33 44", "", arriba, 0, 3),
            ("En la cabecera cambia el teléfono por el 611 22 33 44 y el resto déjalo", "654 32 10 98: parte", arriba, 2, 1),
            ("Me hartan las llamadas al teléfono", "654 32 10 98: quitar", (arriba[0], ""), 0, 0),
            ("Tengo otro móvil, 611 22 33 44", "654 32 10 98: cambiar por 699 99 99 99", arriba, 2, 1),
        )):
            self.carpeta = self.base / f"numero{n}"
            self.carpeta.mkdir()
            (self.carpeta / "index.html").write_text(html, encoding="utf-8")
            ag = self.agente('<accion nombre="editar" ruta="index.html">\n<<<BUSCAR\n{}\n===\n{}\n>>>\n</accion>'.format(*edita) + TERMINAR, TERMINAR)
            self.modelo.pasa = pasa
            with patch.object(agente, "aqui", return_value=agente.Aqui("ES", "EUR", "euros", "34", 9)):
                entrega = ag.trabajar(pide, cambio=True)
            queda = (self.carpeta / "index.html").read_text(encoding="utf-8")
            self.assertTrue(entrega.ok, entrega)
            self.assertEqual((queda.count("654 32 10 98"), queda.count("611 22 33 44")), (viejos, nuevos), (pide, pasa, queda))

    def test_los_cruza_corrige_un_trozo_y_llega_a_todos_los_archivos(self):
        """Casos de revisores que hacían de dueños: «están al revés», «termina en 68» y un proyecto que no es una página suelta."""
        html = "<!doctype html><title>Leo</title><h1>Motos Leo</h1><p>Tel. del taller: 611 22 33 44</p><p>Tel. de ventas: 654 32 10 98</p>"
        for n, (pide, pasa, taller, ventas) in enumerate((
            ("Los teléfonos están al revés", "611 22 33 44: cambiar por 654 32 10 98\n654 32 10 98: cambiar por 611 22 33 44", "654 32 10 98", "611 22 33 44"),
            ("El teléfono de ventas termina en 68, no en 98", "611 22 33 44: igual\n654 32 10 98: cambiar por 654 32 10 68", "611 22 33 44", "654 32 10 68"),
        )):
            with self.subTest(pide):
                self.carpeta = self.base / f"cruce{n}"
                self.carpeta.mkdir()
                (self.carpeta / "index.html").write_text(html, encoding="utf-8")
                ag = self.agente(TERMINAR, TERMINAR, TERMINAR)
                self.modelo.pasa = pasa
                with patch.object(agente, "aqui", return_value=agente.Aqui("ES", "EUR", "euros", "34", 9)):
                    entrega = ag.trabajar(pide, cambio=True)
                self.assertTrue(entrega.ok, entrega)
                queda = (self.carpeta / "index.html").read_text(encoding="utf-8")
                self.assertIn(f"<p>Tel. del taller: {taller}</p><p>Tel. de ventas: {ventas}</p>", queda)
        self.assertEqual(agente.tachar("src/Pie.jsx", "<p>Tel. {'654 32 10 98'}</p>", "654321098", 9, "611 22 33 44"), "<p>Tel. {'611 22 33 44'}</p>")
        self.assertTrue(agente._corrige_un_trozo("654321098", "654321068", "termina en 68, no en 98"))
        self.assertFalse(agente._corrige_un_trozo("654321098", "699999999", "cambia mi teléfono"), "ese no lo ha dicho")

    def test_lo_que_ya_salia_en_su_pagina_no_es_inventado(self):
        pagina = {"index.html": "<!doctype html><title>Leo</title><h1>Motos</h1><p>Repuestos: 654 32 10 98</p><p>ventas@leo.es</p>"}
        inventa = lambda previo: [x for x in sum(map(list, agente.defectos(pagina, "pon el de repuestos en el botón", previo)), []) if "654" in x or "ventas@" in x]
        self.assertTrue(inventa(""))
        self.assertEqual(inventa(pagina["index.html"]), [])

    def test_si_no_cambio_nada_no_dice_que_lo_hizo(self):
        for dice in ("He cambiado el título.", "Ya está en azul.", "Listo: actualicé los precios.", "Puse el botón arriba."):
            self.assertRegex(dice, especialista_codigo._DICE_QUE_LO_HIZO)
        for dice in ("He revisado la página y no encuentro ese texto.", "No encuentro ese botón."):
            self.assertNotRegex(dice, especialista_codigo._DICE_QUE_LO_HIZO)

    def test_lo_que_queda_del_otro_negocio_se_pide_y_se_cambia(self):
        nueva = {**self.NUEVA, "index.html": self.NUEVA["index.html"].replace("<script", "<button>Guardar mi pan</button><script", 1)}
        for responde, sale in (("1: Guardar mi turno", "Guardar mi turno"), ("", "Guardar mi pan")):
            with patch.dict(self.BASE, {"index.html": self.BASE["index.html"].replace("<script", "<button>Guardar mi pan</button><script", 1)}):
                self.carpeta = self.base / f"resto{len(responde)}"
                ag = self.agente(self.partir(), "".join(escribir(r, t) for r, t in nueva.items()) + self.GUION + TERMINAR, TERMINAR, vision=lambda *_: (True, "BIEN"))
                self.modelo.de_este = responde
                entrega = ag.trabajar("Una página para una barbería")
            self.assertTrue(entrega.ok, entrega)
            self.assertIn(f"<button>{sale}</button>", (self.carpeta / "index.html").read_text(encoding="utf-8"))
            self.assertEqual("que no supe cambiar" in " ".join(entrega.avisos), not responde, "si se queda, se dice")

    def test_dos_tandas_de_textos_hablan_de_la_misma_lista(self):
        """Si la primera quita una frase, los números de la segunda se corrían y el botón acababa diciendo el horario."""
        tanda = lambda cuerpo: f'<accion nombre="textos">\n{cuerpo}\n</accion>\n'
        self.agente(self.partir("horno"), tanda("4: Hola") + TERMINAR).trabajar("Una web para mi cerrajería")
        lee = agente.textos_de((self.carpeta / "index.html").read_text(encoding="utf-8"))
        parrafos = [n for n, (nombre, _) in enumerate(lee, 1) if nombre == "p"]
        self.carpeta = self.base / "dos"
        self.agente(self.partir("horno"), tanda(f"{parrafos[0]}:") + tanda(f"{parrafos[-1]}: Abrimos los domingos\n99: Nada") + TERMINAR).trabajar("Una web para mi cerrajería")
        ahora = [texto for _, texto in agente.textos_de((self.carpeta / "index.html").read_text(encoding="utf-8"))]
        self.assertIn("Abrimos los domingos", ahora)
        self.assertNotIn(lee[parrafos[-1] - 1][1], ahora)
        self.assertTrue(any("No hay texto 99" in v for v in self.modelo.vistos), "se le dice cuál no existe")

    def test_quitar_un_dato_deja_lo_demas_que_decia_la_frase(self):
        for antes, queda in (
            ("<p>Calle 10 # 4-20, Medellín, tel. 300 123 45 67</p>", "<p>Calle 10 # 4-20, Medellín</p>"),
            ("<p>Abrimos de 9 a 18, teléfono 300 123 45 67</p>", "<p>Abrimos de 9 a 18</p>"),
            ("<title>Motos Leo, llama al 300 123 45 67</title>", "<title>Motos Leo</title>"),
            ("<p>Si tienes dudas, llama al 300 123 45 67</p>", ""),
            ('<a href="index.html">Motos Leo <small>(300) 123-4567</small></a>', '<a href="index.html">Motos Leo</a>'),
            ("<ul><li><strong>Celular:</strong> 300 123 45 67</li><li>Bello</li></ul>", "<ul><li>Bello</li></ul>"),
            ("<table><tr><th>Celular</th><td>300 123 45 67</td></tr></table>", "<table></table>"),
            ("<span class='icono'></span><p>Cel. 300 123 45 67</p>", "<span class='icono'></span>"),
        ):
            with self.subTest(antes):
                self.assertEqual(agente.tachar("index.html", antes, "3001234567", 10), queda)
        # Un correo no es un trozo de otro: corregir «.co» por «.com» borraba el bueno.
        for bueno, viejo in (("ana@gmail.com", "ana@gmail.co"), ("vivero.hola@gmail.com", "hola@gmail.com")):
            self.assertEqual(agente.tachar("index.html", f"<p>Escribe a {bueno}</p>", viejo, 10, bueno), f"<p>Escribe a {bueno}</p>")
        self.assertEqual(agente.tachar("index.html", "<p>+57 (300) 123-4567</p>", "3001234567", 10, "310 555 44 33"), "<p>+57 310 555 44 33</p>")

    def test_un_precio_un_nit_o_unas_tallas_no_son_un_telefono(self):
        sitio = next(agente.Aqui(*v) for v in agente._PAISES.values() if v[0] == "CO")
        ve = lambda t, ruta="index.html": agente.contactos_a_la_vista("tel", ruta, t, sitio)
        for nada in ("<p>Yamaha por $ 32.500.000</p>", "<p>Leo S.A.S. NIT 900.123.456-7</p>", "<p>Botas, tallas 36 37 38 39 40 41</p>", "<p>Ref. 7702001234567</p>", "<p>Ahorros 123-456789-01</p>",
                     "<p>De 10.00 - 14.00</p>", "<span>NIT</span><b>9001234567</b>", "<h2>Llámanos</h2><p>Yamaha $ 32.500.000</p>"):
            self.assertEqual(ve(nada), [], nada)
        self.assertEqual(ve("const P = [{ precio: 32500000, ref: '7702001234' }];", "datos.js"), [])
        for hay in ("<p>Cel. 300 123 45 67</p>", "<b>300 123 45 67</b>", "<a href='https://wa.me/573001234567'>Escribe</a>", "<p>Llámanos: (300) 123-4567</p>", "<div data-tel='3001234567'></div>", "<script>const TELEFONO = '3001234567';</script>"):
            self.assertEqual([agente.re.sub(r"\D", "", x)[-10:] for x in ve(hay)], ["3001234567"], hay)

    def test_lo_que_contesta_el_modelo_se_lee_aunque_venga_a_su_manera(self):
        sitio = next(agente.Aqui(*v) for v in agente._PAISES.values() if v[0] == "CO")
        suyo = "Web de motos, cel 604 111 22 33 y correo hola@motos.co. El 300 123 45 67 es solo para que tú me avises. La Yamaha ya no vale 32500000, ahora 31900000. Pon el NIT 900123456-7"
        resto = "\nno publicar: ninguno\nsin teléfono: no\nsin correo: no\npoder hacer: ninguna (no reservar en la página)\nduda: no"
        for publicar in ("publicar:\n- 604 111 22 33\n- hola@motos.co", "1. **publicar:** 604 111 22 33 (no el 300 123 45 67), hola@motos.co", "publicar: hola@motos.co, 604 111 22 33, NIT 900123456-7\npublicar: 300 123 45 67"):
            leido, hacer = agente.entender(suyo, publicar + resto, sitio)
            self.assertEqual((sorted(d.escrito for d in leido.dados), hacer), (["604 111 22 33", "hola@motos.co"], frozenset()), publicar)
        leido, _ = agente.entender(suyo, "publicar: 604 111 22 33" + resto.replace("no publicar: ninguno", "no publicar: 32500000, 900123456-7, 300 123 45 67"), sitio)
        self.assertEqual(leido.retirados, frozenset({"3001234567"}), "un precio o el NIT que pidió poner no se borran de la página")

    def test_un_dato_que_suena_a_privado_se_pregunta_antes_de_publicarlo(self):
        sitio = next(agente.Aqui(*v) for v in agente._PAISES.values() if v[0] == "CO")
        suyo = "Una web de un bar, hola@bar.co. El 300 123 45 67 es pa ti na más"
        ag = self.agente(TERMINAR)
        ag.tipo, ag.cambio, ag.lectura = "web", False, False
        self.modelo.entiende = "publicar: 300 123 45 67, hola@bar.co\nno publicar: ninguno\nsin teléfono: no\nsin correo: no\npoder hacer: ninguna\nduda: no"
        with patch.object(agente, "aqui", return_value=sitio):
            self.modelo.se_ve = "No."
            leido = ag._entender(suyo).contacto
            self.assertEqual(([d.escrito for d in leido.dados], leido.retirados, leido.no_quiere), (["hola@bar.co"], frozenset({"3001234567"}), frozenset({"tel"})))
            self.modelo.se_ve, self.modelo.dudas = "Sí", []
            self.assertEqual(len(ag._entender(suyo).contacto.dados), 2)
            self.assertEqual(len(self.modelo.dudas), 1, "solo se pregunta por el dudoso")
            self.modelo.dudas = []
            ag._entender("Una web de un bar, cel 300 123 45 67 y correo hola@bar.co")
            self.assertEqual(self.modelo.dudas, [], "un dato dado sin más no gasta otra pregunta")

    def test_quitar_el_fijo_deja_el_movil_y_los_precios(self):
        cambia = lambda antes, ahora: f'<accion nombre="editar" ruta="index.html">\n<<<BUSCAR\n{antes}\n===\n{ahora}\n>>>\n</accion>'
        sitio = next(agente.Aqui(*v) for v in agente._PAISES.values() if v[0] == "CO")
        cuerpo = "<p>Yamaha por $ 32.500.000</p><p>NIT 900.123.456-7</p>"
        for n, (html, pide, quita, sigue) in enumerate((
            ("<p>Cel: 300 123 45 67</p><p>Fijo: 604 444 55 66</p>", "quita el fijo y deja el celular", "<p>Fijo: 604 444 55 66</p>", "<p>Cel: 300 123 45 67</p>"),
            ("<header>Llama: 300 123 45 67</header><footer>Tel. 300 123 45 67</footer>", "quita el teléfono del pie, deja el de arriba", "<footer>Tel. 300 123 45 67</footer>", "<header>Llama: 300 123 45 67</header>"),
            ("<footer>Tel. 300 123 45 67</footer>", "quita mi teléfono de la página", "<footer>Tel. 300 123 45 67</footer>", ""),
        )):
            self.carpeta = self.base / f"pagina{n}"
            self.carpeta.mkdir()
            (self.carpeta / "index.html").write_text(f"<!doctype html><title>Leo</title><h1>Motos Leo</h1>{cuerpo}{html}", encoding="utf-8")
            ag = self.agente(cambia(quita, "") + TERMINAR, TERMINAR)
            self.modelo.entiende = "publicar: ninguno\nno publicar: ninguno\nsin teléfono: sí\nsin correo: no\npoder hacer: ninguna"
            with patch.object(agente, "aqui", return_value=sitio):
                entrega = ag.trabajar(pide, cambio=True)
            self.assertEqual((self.carpeta / "index.html").read_text(encoding="utf-8").strip(), f"<!doctype html><title>Leo</title><h1>Motos Leo</h1>{cuerpo}{sigue}", pide)
            self.assertFalse([a for a in entrega.avisos if "siga saliendo" in a], pide)

    def test_un_control_que_cambia_de_clase_se_dice(self):
        mesa = agente.codigo_ejemplar("mesa")
        otra = mesa["index.html"].replace('type="date" required', "required").replace("Qué día", "Dedicatoria").replace("El pedido", "Tu selección")
        self.assertIn("«dia» era <input type=date> y ahora es <input>", " ".join(agente.mecanismo_roto("mesa", {**mesa, "index.html": otra})))
        queda = agente.con_los_textos_de(otra, mesa["index.html"], False)
        self.assertIn("Tu selección", queda)
        self.assertNotIn("Dedicatoria", queda, "sobre un campo de fecha engaña")

    def test_un_campo_con_otro_nombre_vuelve_al_suyo(self):
        """Llamó «plantas» a lo que guion.js llama «platos» y tardó tres turnos en arreglarlo."""
        mesa = agente.codigo_ejemplar("mesa")
        suyo = "const CARTA = [\n  { nombre: 'Verdes', plantas: [\n    { nombre: 'Potos', altura: 30, explica: 'Aguanta la sombra y crece muy deprisa.' },\n  ] },\n];"
        ahora, vueltos = agente.con_sus_nombres(mesa["datos.js"], suyo, mesa["guion.js"])
        self.assertEqual(ahora, suyo.replace("plantas:", "platos:").replace("explica:", "dice:"))
        self.assertEqual(vueltos, ["«plantas» vuelve a ser «platos» en CARTA", "«explica» vuelve a ser «dice» en CARTA"])
        self.assertNotIn("precio", ahora, "la altura no es el precio")
        for e in agente.catalogo():
            uno = agente.codigo_ejemplar(e["nombre"])
            self.assertEqual(agente.con_sus_nombres(uno["datos.js"], uno["datos.js"], uno["guion.js"]), (uno["datos.js"], []), e["nombre"])
        self.assertIn("TEXTOS.mensaje", agente.reponer_textos(mesa["datos.js"], "const TEXTOS = { vacia: 'Nada' };", mesa["guion.js"])[1], "lo lee a través de otro objeto")

    def test_un_index_cortado_no_pisa_el_que_funciona(self):
        """No cabía detrás de datos.js: quedaron diez líneas donde había una página entera."""
        cortado = '<accion nombre="escribir" ruta="index.html">\n<!DOCTYPE html>\n<title>Otra</title>\n<header class="cab'
        self.agente(self.partir(), escribir("datos.js", self.NUEVA["datos.js"]) + cortado, limites=agente.Limites(turnos=3)).trabajar("Una página para una barbería")
        self.assertIn("index.html: el tuyo llegó cortado. Se ha quedado el que había, con tus frases puestas", self.modelo.vistos[2])
        quedo = (self.carpeta / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="cajon"', quedo)
        self.assertIn("<title>Otra</title>", quedo)

    def test_solo_se_pide_reescribir_lo_que_se_le_ensena(self):
        for tokens, ensena in ((24_000, True), (2_000, False)):
            self.carpeta = self.base / str(tokens)
            self.agente(self.partir(), limites=agente.Limites(turnos=3, entrada_tokens=tokens)).trabajar("Una página para una barbería")
            with self.subTest(tokens):
                self.assertEqual("\n--- index.html\n" in self.modelo.vistos[1], ensena)
                self.assertEqual("después, lo que se lee en index.html, con «textos», y «terminar»" in self.modelo.vistos[1], ensena)
                self.assertEqual("te lo enseño en el turno siguiente" in self.modelo.vistos[1], not ensena)

    def test_el_texto_que_se_deja_al_reescribir_vuelve(self):
        antes = "const TEXTOS = {\n  sacar: 'Ver',\n  apartar: (p) => `Apartar, por ${p}`,\n  suyo: 'x',\n};\nconst B = 1;"
        ahora, dichos = agente.reponer_textos(antes, "const TEXTOS = {\n  sacar: 'Mirar'\n};\nconst B = 2;", "TEXTOS.sacar; TEXTOS.apartar(1);")
        self.assertEqual(ahora, "const TEXTOS = {\n  apartar: (p) => `Apartar, por ${p}`,\n  sacar: 'Mirar'\n};\nconst B = 2;", "delante: si ya lo había escrito, el suyo va detrás y manda")
        self.assertEqual(dichos, ["TEXTOS.apartar"])
        antes = "const T = {\n  a: 'x',\n  b: 'y',\n};"
        for nuevo, vuelven in {"const T = {\n  a: 'z' // hola\n};": ["T.b"], "const T = { a: 'dime b: ya' };": ["T.b"], "const T = { a: 'x', c: { b: 'dentro' } };": ["T.b"], "export const T = { a: 'x' };": ["T.b"], "const T = { a: 'x', // b: 'viejo'\n};": ["T.b"],
                               "const T = { a: `con ${b({ b: 1 })}` };": ["T.b"], "const T = { a: 'x', async b() { return 1; } };": [], "const T = { a: 'x', get b() { return 1; } };": [], "const T = { a: 'x', ['b']: 1 };": [], "const T = { a: 'x', b };": []}.items():
            with self.subTest(nuevo):
                self.assertEqual(agente.reponer_textos(antes, nuevo, "T.a; T.b")[1], vuelven)
        for e in agente.catalogo():
            suyo = agente.codigo_ejemplar(e["nombre"])
            self.assertEqual(agente.reponer_textos(suyo["datos.js"], suyo["datos.js"], suyo["guion.js"]), (suyo["datos.js"], []), e["nombre"])

    def test_undefined_en_pantalla_dice_que_lista_perdio_que_campo(self):
        base = agente.codigo_ejemplar("descenso")
        self.assertEqual(agente.campos_que_faltan("descenso", base), "")
        sin = re.sub(r"(nombre: 'Bautizo'.*?), texto: '[^']*'", r"\1", base["datos.js"])
        self.assertEqual(agente.campos_que_faltan("descenso", {**base, "datos.js": sin}), "en PARADAS falta «texto» en 1 de 3")
        sin = re.sub(r"(nombre: '.*?), texto: '[^']*'", r"\1", base["datos.js"])
        self.assertEqual(agente.campos_que_faltan("descenso", {**base, "datos.js": sin}), "en PARADAS falta «texto»", "aunque DATOS sí tenga su «texto»")

    def test_lo_que_se_deja_al_reescribir_datos_se_queda_como_estaba(self):
        guion = "for (const d of DISCOS) document.getElementById('cajon').append(d.titulo, d.cara, HORAS[0]);"
        datos = "const HORAS = [\n  '10:00',\n];\nconst DISCOS = [{titulo: 'Una noche en la azotea', cara: 'Doce canciones'}];"
        partida = {**self.BASE, "guion.js": guion, "datos.js": datos}
        ag = self.agente()
        ag.base, ag.plan = "cajon", "plan"
        self.carpeta.mkdir(parents=True, exist_ok=True)
        for ruta, texto in partida.items():
            ag.taller.escribir(ruta, texto + "\n")
        nota = ag._escribir(agente.Accion("escribir", {"ruta": "datos.js"}, self.NUEVA["datos.js"]))
        quedan = (self.carpeta / "datos.js").read_text(encoding="utf-8")
        self.assertIn("No venía HORAS", nota)
        self.assertIn("Degradado bajo con tijera", quedan)
        self.assertTrue(quedan.endswith("const HORAS = [\n  '10:00',\n];\n"), quedan)

    def test_una_edicion_que_rompe_el_archivo_no_se_aplica(self):
        rompe = self.GUION.replace("Te esperamos en el sillón", "Te esperamos' + (")
        self.agente(self.partir(), self.reescrita(), rompe, limites=agente.Limites(turnos=4)).trabajar("Una página para una barbería")
        self.assertIn("guion.js sigue como estaba", self.modelo.vistos[3])
        self.assertEqual((self.carpeta / "guion.js").read_text(encoding="utf-8"), self.BASE["guion.js"])

    def test_el_estilo_no_se_toca_antes_de_tiempo_ni_sale_a_internet(self):
        letras = '<accion nombre="editar" ruta="estilo.css">\n<<<BUSCAR\n{0}\n===\n@import url("https://ejemplo.com/x.css");\n{0}\n>>>\n</accion>'
        primera = "body{"
        self.agente(self.partir(), letras.format(primera), self.reescrita(), letras.format(primera), limites=agente.Limites(turnos=5)).trabajar("Una página para una barbería")
        self.assertIn("Lo que falta está en datos.js", self.modelo.vistos[2])
        self.assertIn("Nada de internet", self.modelo.vistos[4])
        self.assertNotIn("@import", (self.carpeta / "estilo.css").read_text(encoding="utf-8"))

    def test_lo_que_no_suena_a_espanol_se_corrige(self):
        navegador = Navegador(self.captura)
        voces = iter(["Quiero un corte para el en dos semanas", "Quiero un corte para dentro de dos semanas"])
        navegador.leer = lambda carpeta, paginas: {"index.html": {"lineas": [], "voz": [next(voces)]}}
        entrega = self.agente(self.partir(), self.reescrita() + TERMINAR, "«para el en dos semanas»: tendría que decir «para dentro de dos semanas».", self.GUION, "BIEN",
                              navegador=navegador, vision=lambda *_: (True, "BIEN")).trabajar("Una página para una barbería")
        self.assertIn("- Quiero un corte para el en dos semanas", self.modelo.vistos[2])
        self.assertIn("tendría que decir «para dentro de dos semanas»", self.modelo.vistos[3])
        self.assertEqual(entrega.motivo, "terminado", entrega)

    def test_una_direccion_o_una_antiguedad_que_nadie_ha_dicho_no_se_entregan(self):
        web = {"index.html": "<p>Calle de las Flores, 23. Entrada libre. Desde 1987.</p>"}
        self.assertEqual(len(agente.defectos(web, "una floristería")[0]), 2)
        self.assertEqual(agente.defectos(web, "una floristería en calle de las flores, 23, abierta desde 1987")[0], [])
        self.assertEqual(agente.defectos({"index.html": "<p>De lunes a viernes, de 9:00 a 20:00. Calle arriba, calle abajo.</p>"}, "")[0], [])
        for ejemplar in agente.catalogo():
            self.assertIsNone(agente._INVENTADO.search("\n".join(agente.vestir(ejemplar["nombre"]).values())), ejemplar["nombre"])

    def test_el_resumen_no_habla_de_archivos(self):
        fin = '<accion nombre="terminar">\nHe adaptado datos.js al negocio. El cliente elige el corte y pide su hora.\n</accion>'
        entrega = self.agente(self.partir(), self.reescrita() + fin, vision=lambda *_: (True, "BIEN")).trabajar("Una página para una barbería")
        self.assertEqual(entrega.resumen, "El cliente elige el corte y pide su hora.")

    def test_una_edicion_sin_el_cierre_se_entiende(self):
        self.assertEqual(agente.aplicar_bloques("a\nb\nc\n", "<<<BUSCAR\na\n===\nA\n<<<BUSCAR\nc\n===\nC"), "A\nb\nC\n")

    def test_una_errata_al_copiar_se_perdona_en_lo_propio_y_no_en_lo_ajeno(self):
        texto = "const T = {\n  apartar: (p) => `Por ${p} €`,\n  quitar: 'Quitar',\n};\n"
        bloque = "<<<BUSCAR\n  apartado: (p) => `Por ${p} €`,\n===\n  apartado: (p) => `Por ${p}`,\n>>>"
        self.assertIn("  apartar: (p) => `Por ${p}`,", agente.aplicar_bloques(texto, bloque, propio=True), "y lo nuevo lleva el nombre de verdad")
        with self.assertRaisesRegex(agente.ErrorAccion, "Lo más parecido que hay es:\n  apartar"):
            agente.aplicar_bloques(texto, bloque)
        with self.assertRaises(agente.ErrorAccion):
            agente.aplicar_bloques("a = 1\nb = 1\n", "<<<BUSCAR\nc = 1\n===\nc = 2\n>>>", propio=True)

    def test_la_pagina_no_promete_lo_que_no_pasa(self):
        ag = self.agente(self.partir(), limites=agente.Limites(turnos=1))
        ag.trabajar("Una página para una barbería")
        for dicho, queda in (("'Encargo listo. Le avisaremos por correo.'", "'Se abre el correo con todo escrito. Falta enviarlo.'"),
                             ("(n) => `Hecho, ${n}.`", "(n) => 'Se abre el correo con todo escrito. Falta enviarlo.'"),
                             ("'Se abre tu correo con la cita. Envíalo y listo.'", "'Se abre tu correo con la cita. Envíalo y listo.'")):
            with self.subTest(dicho):
                self.assertEqual(ag._sin_senas("datos.js", f"const TEXTOS = {{\n  hecho: {dicho},\n}};"), f"const TEXTOS = {{\n  hecho: {queda},\n}};")

    def test_la_unidad_que_ya_viene_puesta_no_se_repite(self):
        guion = ("const euros = (n) => n.toLocaleString('es', { style: 'currency', currency: 'EUR' });\nconst tiempo = (min) => `${min} min`;\n"
                 "x = TEXTOS.total(euros(suma(a, b)), tiempo(t));\ny = TEXTOS.bolsa(bolsa.size, euros(t));\n")
        datos = ("const TEXTOS = {\n  total: (precio, rato) => `${precio} € · ${rato} min de montaje`,\n"
                 "  bolsa: (n, total) => `${n} € de prueba (${total} €)`,\n  suelto: (precio) => `${precio} €`,\n};\n")
        self.assertEqual(agente.sin_unidades_dobles(datos, guion),
                         "const TEXTOS = {\n  total: (precio, rato) => `${precio} · ${rato} de montaje`,\n"
                         "  bolsa: (n, total) => `${n} € de prueba (${total})`,\n  suelto: (precio) => `${precio} €`,\n};\n",
                         "solo donde guion.js entrega el valor con su unidad")

    def test_el_correo_y_la_direccion_que_nadie_ha_dado_se_quitan_solos(self):
        ag = self.agente(self.partir(), limites=agente.Limites(turnos=1))
        ag.trabajar("Una página para una barbería, el teléfono es 611 22 33 44")
        self.assertEqual(ag._sin_senas("datos.js", "const CORREO = 'a@b.es';\nconst TELEFONO = '611223344';"), "const CORREO = '';\nconst TELEFONO = '611223344';")
        self.assertEqual(ag._sin_senas("index.html", "<p>Dirección: Calle de las Flores, 23. Entrada libre.</p>"), "<p>Entrada libre.</p>")
        ag.encargo += ", en Calle de las Flores, 23"
        self.assertIn("Calle de las Flores, 23", ag._sin_senas("index.html", "<p>Calle de las Flores, 23. Entrada libre.</p>"))

    def test_un_fallo_que_sigue_igual_despues_del_arreglo_no_se_da_por_bueno(self):
        navegador = Navegador(self.captura)
        navegador.leer = lambda carpeta, paginas: {"index.html": {"lineas": [], "voz": ["Reservar por 30 € €"]}}
        toca = '<accion nombre="editar" ruta="index.html">\n<<<BUSCAR\n</body>\n===\n<!-- 1 -->\n</body>\n>>>\n</accion>'
        ag = self.agente(self.partir(), self.reescrita() + TERMINAR, "«Reservar por 30 € €»: sobra un euro.", toca + TERMINAR, TERMINAR, TERMINAR, navegador=navegador, vision=lambda *_: (True, "BIEN"))
        entrega = ag.trabajar("Una página para una barbería")
        self.assertEqual((entrega.motivo, ag.rechazos["visto"], len(ag.modelo.vistos if hasattr(ag, "modelo") else self.modelo.vistos)), ("terminado", 3, 6), "lo mismo leído no se vuelve a preguntar")

    def test_se_entienden_las_ediciones_al_estilo_de_git(self):
        for bloque in ("<<<BUSCAR\nuno\n===\ntres\n>>>", "<<<<<<< ANTES\nuno\n=======\ntres\n>>>>>>> DESPUÉS", "<<<BUSCAR\nuno\n=======\ntres\n>>>"):
            self.assertEqual(agente.aplicar_bloques("uno\ndos", bloque), "tres\ndos", bloque)

    def test_unos_colores_que_no_se_enfrentan_los_decide_el_sistema(self):
        soso = PLAN.replace("#c9e4f5", "#0f1115").replace("#7a1f2b", "#c2410c")
        ag = self.agente(soso + self.partir("horno").replace(PLAN, ""), limites=agente.Limites(turnos=1))
        ag.trabajar("Una página para una barbería")
        self.assertIn(ag.parejas[0][1], ag.plan)
        self.assertNotIn("#c2410c", ag.plan)
        self.assertNotIn("#c2410c", ag.taller.leer("estilo.css"))
        for nombre, fondo, figura in agente.PAREJAS:
            self.assertTrue(agente.colores_enfrentados(f"{fondo} {figura}"), nombre)
        for bien, texto in ((True, "#0e392d #f3a9c4"), (True, "#1338c4 #ff8a3d"), (False, "#0f1115 #c2410c #e2e8f0"), (False, "#c45c3c #d97757")):
            self.assertEqual(agente.colores_enfrentados(texto), bien, texto)

    def test_una_primera_pantalla_medio_vacia_es_un_error(self):
        from PIL import Image, ImageDraw
        llena, vacia = self.base / "escritorio.jpg", self.base / "vacia.jpg"
        imagen = Image.new("RGB", (640, 360), "#c9e4f5")
        imagen.save(vacia)
        for y in range(0, 360, 12):
            ImageDraw.Draw(imagen).line((0, y, 400, y), fill="#7a1f2b", width=4)
        imagen.save(llena)
        self.assertGreater(agente.tinta(llena), 0.5)
        self.assertEqual(agente.tinta(vacia), 0.0)
        self.assertIsNone(agente.tinta(self.base / "no_esta.jpg"))

    def test_una_pagina_sin_reescribir_no_se_entrega_nunca(self):
        entrega = self.agente(self.partir(), USAR + MIRAR + TERMINAR, limites=agente.Limites(turnos=10)).trabajar("Una página para una barbería")
        self.assertEqual((entrega.ok, entrega.motivo), (False, "agotado"))

    def test_un_negocio_no_se_escribe_desde_cero_y_un_juego_si(self):
        for encargo, vale in (("Una página para una barbería", False), ("Un juego de la serpiente", True)):
            ag = self.agente(PLAN + CERO, limites=agente.Limites(turnos=1))
            ag.trabajar(encargo)
            self.assertEqual(ag.base, "cero" if vale else "", encargo)

    def test_cada_ejemplar_se_reconoce_entero_y_no_en_otro(self):
        nombres = [e["nombre"] for e in agente.catalogo()]
        for nombre in nombres:
            propio = agente.codigo_ejemplar(nombre)
            self.assertGreaterEqual(agente.restos_de_base(nombre, propio).keys(), {"datos.js", "index.html"}, nombre)
            self.assertEqual(agente.mecanismo_roto(nombre, agente.vestir(nombre)), [], nombre)
            for otro in nombres:
                if otro != nombre:
                    self.assertNotIn("datos.js", agente.restos_de_base(otro, propio), f"{nombre} y {otro}")
        self.assertEqual(agente.restos_de_base("cajon", self.NUEVA), {})

    def test_los_colores_de_siempre_se_reconocen(self):
        self.assertIn("negro", agente.cliche({"fondo": [27, 31, 34], "figura": [212, 169, 32]}))
        self.assertIn("terracota", agente.cliche({"fondo": [244, 239, 228], "figura": [196, 92, 60]}))
        for fondo, figura in (([28, 74, 58], [242, 193, 78]), ([255, 255, 255], [20, 60, 200]), ([20, 20, 20], [240, 240, 240])):
            self.assertEqual(agente.cliche({"fondo": fondo, "figura": figura}), "", (fondo, figura))


class PruebaCambios(ConCarpeta):
    def setUp(self):
        super().setUp()
        self.carpeta.mkdir()
        for ruta, texto in (("index.html", HTML), ("estilo.css", CSS), ("guion.js", JS)):
            (self.carpeta / ruta).write_text(texto, encoding="utf-8")

    def test_un_cambio_que_falla_deja_el_proyecto_como_estaba(self):
        rompe = escribir("estilo.css", "body { color: red; }") + escribir("sobra.js", "1") + '<accion nombre="borrar" ruta="guion.js"/>'
        navegador = Navegador(self.captura)
        navegador.al_abrir = lambda carpeta: ["roto"] if (carpeta / "sobra.js").exists() else []
        entrega = self.agente(rompe, limites=agente.Limites(turnos=2), navegador=navegador).trabajar("Ponlo rojo", cambio=True)
        self.assertFalse(entrega.ok)
        self.assertEqual((self.carpeta / "estilo.css").read_text(encoding="utf-8"), CSS)
        self.assertTrue((self.carpeta / "guion.js").exists())
        self.assertFalse((self.carpeta / "sobra.js").exists())

    def test_los_defectos_que_ya_traia_no_bloquean_el_cambio(self):
        (self.carpeta / "index.html").write_text(HTML.replace("<h1>", '<a href="tel:600111222">Llama</a><h1>'), encoding="utf-8")
        cambio = '<accion nombre="editar" ruta="estilo.css">\n<<<BUSCAR\nfont-size: 9vw;\n===\nfont-size: 12vw;\n>>>\n</accion>'
        entrega = self.agente(cambio, USAR + MIRAR + TERMINAR).trabajar("Haz el título más grande", cambio=True)
        self.assertEqual(entrega.motivo, "terminado")


    def test_si_nadie_puede_mirarla_se_entrega_igual(self):
        cambio = '<accion nombre="editar" ruta="estilo.css">\n<<<BUSCAR\nfont-size: 9vw;\n===\nfont-size: 12vw;\n>>>\n</accion>'
        fin = '<accion nombre="terminar" resumen="El título es más grande."></accion>'
        entrega = self.agente(cambio, USAR + MIRAR + fin, vision=lambda *_: (False, "sin cupo"), limites=agente.Limites(turnos=5)).trabajar("Haz el título más grande", cambio=True)
        self.assertEqual((entrega.motivo, entrega.resumen), ("terminado", "El título es más grande."))
        self.assertFalse(any("mirarla con «mirar»" in v for v in self.modelo.vistos[2:]))

    def test_un_error_que_ya_tenia_no_bloquea_y_uno_nuevo_si(self):
        cambio = '<accion nombre="editar" ruta="estilo.css">\n<<<BUSCAR\nfont-size: 9vw;\n===\nfont-size: 12vw;\n>>>\n</accion>'
        viejo = Navegador(self.captura, ["viejo"])
        self.assertEqual(self.agente(cambio, USAR + MIRAR + TERMINAR, navegador=viejo, limites=agente.Limites(turnos=9)).trabajar("Más grande", cambio=True).ok, True)
        nuevo = Navegador(self.captura, ["viejo"])
        nuevo.al_abrir = lambda carpeta: ["viejo", "nuevo"] if "15vw" in (carpeta / "estilo.css").read_text(encoding="utf-8") else ["viejo"]
        entrega = self.agente(cambio.replace("9vw", "12vw", 1).replace("12vw;\n>>>", "15vw;\n>>>"), USAR + MIRAR + TERMINAR, navegador=nuevo, limites=agente.Limites(turnos=9)).trabajar("Más grande", cambio=True)
        self.assertFalse(entrega.ok)
        self.assertIn("12vw", (self.carpeta / "estilo.css").read_text(encoding="utf-8"))


class PruebaPaleta(ConCarpeta):
    """«De morados a amarillo pastel y lima» gastaba el cupo del día leyendo la hoja de estilos sin llegar a cambiarla."""
    CSS = (":root{--fondo:#05060d;--morado:#8b5cf6;--rosa:#ff2bd6;--grad:linear-gradient(90deg,var(--morado),var(--rosa))}\nbody{background:var(--fondo);color:#e8ecff}\n"
           ".boton{background:var(--grad);color:#fff}\n.luz{box-shadow:0 0 9px rgba(139, 92, 246, .3)}\n.velo{background:#8b5cf633;color:#fff}\n.halo{background:#1a1140}\n.error{color:#ff4d6d}\n")
    PIDE = "cámbiale la paleta de colores, de morados a colores entre amarillo pastel y lima"
    DICE = "PIDE ALGO MÁS QUE COLORES: no\n#8b5cf6: #d9f99d\n#ff2bd6: #ffffa1\n#ff4d6d: igual"

    def tienda(self, *respuestas, dice=DICE, **opciones):
        self.carpeta.mkdir(exist_ok=True)
        (self.carpeta / "index.html").write_text('<!doctype html><title>Leo</title><link rel="stylesheet" href="e.css"><script src="a.js"></script><h1 class="boton">Motos</h1>', encoding="utf-8")
        (self.carpeta / "e.css").write_bytes(self.CSS.replace("\n", "\r\n").encode())
        (self.carpeta / "a.js").write_text("const P = [{ id: 270, hue: 270 }, { id: 2, hue:45 }];", encoding="utf-8")
        ag = self.agente(*(respuestas or [(False, "cuota del día")]), **opciones)
        self.modelo.paleta = dice
        return ag

    def lee(self, ruta):
        return (self.carpeta / ruta).read_bytes().decode()

    def test_cambia_todos_los_archivos_con_una_sola_pregunta(self):
        entrega = self.tienda().trabajar(self.PIDE, cambio=True)
        self.assertTrue(entrega.ok, entrega)
        self.assertEqual((self.modelo.vistos, len(self.modelo.dudas)), ([], 1), "ni un turno")
        css = self.lee("e.css")
        self.assertIn("--morado:#d9f99d;--rosa:#ffffa1;", css)
        self.assertIn("rgba(217, 249, 157, .3)", css, "con su transparencia y sus espacios")
        self.assertIn("#d9f99d33;color:#fff", css, "casi transparente sobre negro: la letra blanca se sigue leyendo")
        self.assertIn(".boton{background:var(--grad);color:#05060d}", css, "sobre amarillo, la oscura de la página")
        self.assertIn(".error{color:#ff4d6d}", css)
        self.assertNotRegex(css, r"1a1140|8b5cf6|ff2bd6", "el fondo «morado casi negro» que no nombró también cambia")
        self.assertEqual(css.count("\r\n"), self.CSS.count("\n"))
        self.assertRegex(self.lee("a.js"), r"id: 270, hue: (?:6|7|8)\d \}, \{ id: 2, hue:45")
        self.assertRegex(entrega.resumen, r"donde había morado y fucsia ahora hay lima y amarillo\.")

    def test_un_turquesa_por_otro_turquesa_no_es_cambiar_la_paleta(self):
        self.CSS = self.CSS.replace("--grad", "--cian:#00f0ff;--grad") + ".aro{border:1px solid #00f0ff}\n"
        entrega = self.tienda(dice=self.DICE + "\n#00f0ff: #06b6d4").trabajar(self.PIDE, cambio=True)
        self.assertTrue(entrega.ok, entrega)
        self.assertNotRegex(self.lee("e.css"), r"00f0ff|06b6d4", "pidió amarillo pastel y lima, y seguía turquesa")
        self.assertRegex(self.lee("e.css"), r"\.error\{color:#ff4d6d\}", "el rojo de los errores no es de la paleta")

    def test_el_resumen_no_dice_que_cambio_lima_por_lima(self):
        self.CSS = self.CSS.replace("--grad", "--lima:#b6ff3b;--grad") + ".ok{color:var(--lima)}.oferta{background:#b6ff3b;color:#000}\n"
        resumen = self.tienda(dice=self.DICE + "\n#b6ff3b: #d9f99d").trabajar(self.PIDE, cambio=True).resumen
        self.assertNotRegex(resumen.partition(" ahora hay ")[0], "lima|amarillo", resumen)

    def test_un_comentario_suelto_no_es_un_cambio(self):
        ag = self.tienda()
        ag.encargo, ag.cambio = "cambia los colores", True
        ag.taller.escribir("index.html", ag.taller.leer("index.html") + "<!-- vx-clean -->\n")
        ag._sin_huellas()
        self.assertNotIn("index.html", ag.taller.cambiados())

    def test_si_pide_algo_mas_sigue_y_si_se_acaba_el_modelo_entrega_los_colores(self):
        mas = self.DICE.replace(": no", ": sí", 1)
        entrega = self.tienda(dice=mas).trabajar(self.PIDE + " y agranda el título", cambio=True)
        self.assertTrue(entrega.ok)
        self.assertIn("No llegué a lo demás que pidió", " ".join(entrega.avisos))
        self.assertIn("El sistema ya ha cambiado los colores", self.modelo.vistos[0])

    def test_vale_con_flechas_sin_la_primera_linea_y_cortada_a_mitad(self):
        """Contestación literal de un modelo gratuito, el 26 de diciembre."""
        dice = "Paleta actualizada\n#8b5cf6 -> #d9f99d\n#e8ecff -> #e8ecff\n#ff2bd6 → #eaff8f\n#1a1140 ->"
        entrega = self.tienda(dice=dice).trabajar("métete en la tienda y cámbiale los colores, de morados a lima", cambio=True)
        self.assertEqual((entrega.ok, self.modelo.vistos), (True, []))
        self.assertNotRegex(self.lee("e.css"), "1a1140|8b5cf6|ff2bd6")
        self.assertNotIn("hue: 270", self.lee("a.js"))
        self.assertNotIn("#05060d", self.modelo.dudas[0], "los negros no se preguntan si no habla de ellos")
        for pide, mas in (("cambia los colores a lima y agranda el título", True), ("entra en la tienda y pon la paleta en lima", False), ("pásala a lima, y quita el pie", True), ("de morados a lima y amarillo", False)):
            self.assertIs(agente._pide_algo_mas(dice, pide), mas, pide)

    def test_una_parte_o_una_respuesta_sin_sentido_siguen_el_camino_de_siempre(self):
        for dice, pide in (("UNA PARTE", self.PIDE), ("", "cambia los colores, que me aburren"), ("Claro, aquí tienes.", "cambia el morado del botón por verde")):
            with self.subTest(dice):
                self.assertFalse(self.tienda(dice=dice).trabajar(pide, cambio=True).ok)
                self.assertEqual(self.lee("e.css").replace("\r", ""), self.CSS)
                self.assertEqual(len(self.modelo.vistos), 1)

    def test_lo_que_el_modelo_se_deja_lo_pone_el_programa(self):
        hay = Counter({"#00f0ff": 26, "#8b5cf6": 13, "#05060d": 9, "#ff4d6d": 5, "#ff2bd6": 5, "#b6ff3b": 5, "#1a1140": 1, "tono 270": 1, "tono 190": 1, "tono 45": 1})
        flojo = "#00f0ff: #00f0ff\n#8b5cf6: #b6ff3b\n#ff2bd6: igual\n#1a1140: #ffe45e"      # literal, de un modelo gratuito
        tres_limas = "#00f0ff: #b8f542\n#8b5cf6: #e6f9ae\n#ff2bd6: #d4f560"
        for dice in (flojo, tres_limas, "", "#8b5cf6: #d9f99d"):
            with self.subTest(dice):
                mapa = agente.leer_paleta(dice, hay, self.PIDE)
                llama = {c: agente.como_se_llama(n) for c, n in mapa.items()}
                self.assertEqual({llama[c].split()[0] for c in ("#00f0ff", "#8b5cf6", "#ff2bd6")}, {"amarillo", "lima"}, "los dos que pidió")
                self.assertRegex(llama["#1a1140"], "muy oscuro|casi negro")
                self.assertFalse({"#ff4d6d", "#b6ff3b", "#05060d", "tono 45"} & mapa.keys(), "ni los errores ni lo que ya iba bien")
                self.assertRegex(llama["tono 270"] + llama["tono 190"], "^(?:amarillo|lima)(?:amarillo|lima)$")
        self.assertEqual(agente.leer_paleta("", hay, "cambia todo el morado por verde").keys() & {"#00f0ff", "#8b5cf6"}, {"#8b5cf6"}, "si no habla de la paleta, solo ese")

    def test_un_fallo_que_ya_estaba_no_se_le_achaca_aunque_cambie_la_cifra(self):
        navegador, veces = Navegador(self.captura), iter(range(40, 90, 7))
        navegador.al_abrir = lambda carpeta: [f"La página se desborda {next(veces)} px a lo ancho por div.cinta."]
        entrega = self.tienda(navegador=navegador).trabajar(self.PIDE, cambio=True)
        self.assertEqual((entrega.ok, self.modelo.vistos), (True, []))

    def test_si_la_pagina_deja_de_abrirse_no_lo_da_por_bueno(self):
        navegador = Navegador(self.captura)
        navegador.al_abrir = lambda carpeta: ["se rompió"] if b"d9f99d" in (carpeta / "e.css").read_bytes() else []
        self.assertFalse(self.tienda(navegador=navegador).trabajar(self.PIDE, cambio=True).ok)
        self.assertEqual(self.lee("e.css").replace("\r", ""), self.CSS)

    def test_de_que_formas_se_escribe_un_color(self):
        mapa = {"#8855ff": "#ccff66", "#800080": "#ccff66", "clase violet": "clase lime"}
        for ruta, antes, ahora in (("a.css", "a{color:#85F}", "a{color:#ccff66}"), ("a.css", "a{color:hsl(258 100% 66.7% / .5)}", "a{color:hsl(80 100% 70% / .5)}"), ("a.css", "a{border:1px solid purple}", "a{border:1px solid #ccff66}"),
                                   ("a.css", ".purple{--purple:1px}", ".purple{--purple:1px}"), ("a.tsx", 'className="bg-violet-500/20 to-violet-900"', 'className="bg-lime-500/20 to-lime-900"'),
                                   ("a.html", "<p>&#8855; purple</p><a href='#85F'>", "<p>&#8855; purple</p><a href='#85F'>"), ("a.css", "#85f:hover{color:#85f}", "#85f:hover{color:#ccff66}"), ("notas.md", "#8855ff", "#8855ff")):
            self.assertEqual(agente.recolorear(ruta, antes, mapa), ahora)
        self.assertEqual([agente.como_se_llama(c) for c in ("#8b5cf6", "#1a1140", "#05060d", "#fff", "tono 45", "clase lime")], ["morado", "morado muy oscuro", "negro", "blanco", "amarillo", "lima"])

    def test_en_una_pagina_clara_la_letra_pastel_se_oscurece(self):
        antes = {"e.css": "body{background:#fff;color:#222}\nh1{color:#7c3aed}\n.pie{background:#111;color:#c4b5fd}"}
        ahora = agente.que_se_lea(antes, {"e.css": agente.recolorear("e.css", antes["e.css"], {"#7c3aed": "#d9f99d", "#c4b5fd": "#ecfccb"})})["e.css"]
        letra = agente.re.search(r"h1\{color:(#\w{6})", ahora)[1]
        self.assertLess(agente._luz(letra), 0.19)
        self.assertIn("lima", agente.como_se_llama(letra))
        self.assertIn(".pie{background:#111;color:#ecfccb}", ahora)


class PruebaProyectoAjeno(ConCarpeta):
    """Un proyecto que ya existía: se entiende, se cambia lo justo y se puede dejar como estaba."""

    def setUp(self):
        super().setUp()
        self.carpeta.mkdir()
        self.poner("cuentas.py", "def sumar(a, b):\n    return a + b\n\n\ndef restar(a, b):\n    return a - b\n")
        self.poner("principal.py", 'from cuentas import sumar\n\nif __name__ == "__main__":\n    print("total", sumar(2, 3))\n')

    def poner(self, ruta, texto):
        destino = self.carpeta / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(texto if isinstance(texto, bytes) else texto.encode("utf-8"))

    def editar(self, ruta, busca, pone):
        return f'<accion nombre="editar" ruta="{ruta}">\n<<<BUSCAR\n{busca}\n===\n{pone}\n>>>\n</accion>'

    def test_conserva_saltos_marca_y_codificacion(self):
        casos = {"win.ini": "título=uno\r\ncolor=azul\r\n".encode(), "marca.cs": b"\xef\xbb\xbf" + "// año\r\nint a = 1;\r\n".encode(), "viejo.bat": "rem año\r\necho 1\r\n".encode("cp1252")}
        for ruta, datos in casos.items():
            self.poner(ruta, datos)
        taller = agente.Taller(self.carpeta, extensiones=agente.EXTENSIONES_CODIGO)
        for ruta, datos in casos.items():
            with self.subTest(ruta):
                texto = taller.leer(ruta)
                self.assertNotIn("\r", texto)
                taller.escribir(ruta, texto + "fin ñ\n")
                codificacion = "cp1252" if ruta == "viejo.bat" else "utf-8"
                self.assertEqual((self.carpeta / ruta).read_bytes(), datos + "fin ñ\r\n".encode(codificacion))
        taller.deshacer()
        for ruta, datos in casos.items():
            self.assertEqual((self.carpeta / ruta).read_bytes(), datos)

    def test_no_deja_a_nadie_llamando_a_lo_que_ya_no_esta(self):
        rompe = self.editar("cuentas.py", "def sumar(a, b):", "def suma_total(a, b):")
        arregla = self.editar("principal.py", "from cuentas import sumar", "from cuentas import suma_total") + self.editar("principal.py", "sumar(2, 3)", "suma_total(2, 3)")
        ensayo = '<accion nombre="ensayar">assert "total 5" in correr("principal.py")</accion>'
        entrega = self.agente(rompe + TERMINAR, arregla + ensayo + TERMINAR).trabajar("Cambia el nombre de la suma", tipo="programa", cambio=True)
        self.assertIn("«sumar» ya no existe y todavía se usa en principal.py, línea 1", self.modelo.vistos[1])
        self.assertEqual((entrega.motivo, entrega.avisos), ("terminado", []))
        self.assertEqual(entrega.cambios, ["cuentas.py (+1 −1)", "principal.py (+2 −2)"])

    def test_un_archivo_largo_no_se_reescribe_entero(self):
        largo = "".join(f"x{i} = {i}\n" for i in range(300))
        self.poner("largo.py", largo)
        self.agente(escribir("largo.py", "x0 = 0"), limites=agente.Limites(turnos=1)).trabajar("Cambia x0", tipo="programa", cambio=True)
        self.assertEqual((self.carpeta / "largo.py").read_text(encoding="utf-8"), largo)

    def test_las_claves_no_llegan_al_modelo(self):
        self.poner("config/credentials.json", '{"clave": "SECRETO-1"}')
        self.poner("conexion.py", 'CLAVE = "gsk_' + "a1B2" * 8 + '"\n')
        self.agente('<accion nombre="leer" ruta="config/credentials.json"/><accion nombre="leer" ruta="conexion.py"/>', limites=agente.Limites(turnos=3)).trabajar("Mira la conexión y su clave", tipo="programa", cambio=True)
        visto = "\n".join(self.modelo.vistos)
        self.assertNotIn("SECRETO-1", visto)
        self.assertNotIn("a1B2a1B2", visto)
        self.assertIn("(clave oculta)", visto)
        self.assertIn("parece guardar claves", visto)

    def test_un_archivo_suelto_no_ensena_ni_toca_lo_de_al_lado(self):
        self.poner("diario.txt", "privado")
        ag = self.agente(escribir("diario.txt", "pisado") + escribir("nuevo.py", "a = 1"), limites=agente.Limites(turnos=2), solo=["cuentas.py"])
        ag.trabajar("Añade algo", tipo="programa", cambio=True)
        self.assertEqual((self.carpeta / "diario.txt").read_text(encoding="utf-8"), "privado")
        self.assertNotIn("privado", "".join(self.modelo.vistos))
        self.assertNotIn("principal.py", self.modelo.vistos[0])

    def test_explicar_no_puede_escribir(self):
        entrega = self.agente(escribir("cuentas.py", "x"), '<accion nombre="terminar">Suma dos números.</accion>').explicar("¿Qué hace este proyecto?")
        self.assertEqual((entrega.ok, entrega.resumen, entrega.cambios), (True, "Suma dos números.", []))
        self.assertIn("No existe la acción «escribir»", self.modelo.vistos[1])
        self.assertIn("def restar", (self.carpeta / "cuentas.py").read_text(encoding="utf-8"))

    def test_un_proyecto_grande_se_ensena_por_partes(self):
        for i in range(120):
            self.poner(f"modulos/parte_{i:03}_de_un_nombre_bien_largo.py", "".join(f"def f{i}_{j}():\n    return {j}\n\n\n" for j in range(60)))
        self.poner("facturas/calculo_iva.py", "TIPO = 21\n\n\ndef iva(base):\n    return base * TIPO / 100\n")
        limites = agente.Limites(turnos=1, entrada_tokens=6000)
        ag = self.agente(TERMINAR, limites=limites)
        ag.trabajar("Cambia el cálculo del iva de las facturas", tipo="programa", cambio=True)
        self.assertLess(agente.tokens(ag._sistema()) + agente.tokens(self.modelo.vistos[0]), 6300)
        self.assertIn("120 archivos", self.modelo.vistos[0])
        self.assertIn("return base * TIPO / 100", self.modelo.vistos[0])


class PruebaEnsayo(ConCarpeta):
    """Los programas se ejecutan de verdad, en una copia que no puede tocar nada más."""

    def ensayar(self, programa, guion, segundos=15):
        ag = self.agente(TERMINAR, limites=agente.Limites(ensayo_segundos=segundos))
        ag.taller.escribir("programa.py", programa)
        nota = ag._ensayar(agente.Accion("ensayar", {}, guion))
        return ag.ensayada, nota

    def test_pregunta_y_responde(self):
        bien, nota = self.ensayar('nombre = input("¿Cómo te llamas? ")\nprint(f"Hola, {nombre}")\n', 'assert "Hola, Lucía" in correr("programa.py", entrada="Lucía\\n")')
        self.assertTrue(bien, nota)
        bien, nota = self.ensayar('input()\ninput()\n', 'correr("programa.py", entrada="uno\\n")')
        self.assertFalse(bien)
        self.assertIn("pide más datos", nota)

    def test_nada_sale_de_la_copia(self):
        fuera = self.base / "fuera.txt"
        fuera.write_text("intacto", encoding="utf-8")
        ordenes = {
            "leer": f"print(open(r'{fuera}').read())", "escribir": f"open(r'{fuera}', 'w').write('x')", "borrar": f"import os; os.remove(r'{fuera}')",
            "mover": f"import shutil; shutil.move(r'{fuera}', 'aqui.txt')", "mirar": f"import os; print(os.listdir(r'{self.base}'))",
            "programa": "import subprocess; subprocess.run(['cmd', '/c', 'echo', 'hola'])", "orden": "import os; os.system('echo hola')",
            "internet": "import urllib.request; urllib.request.urlopen('http://example.com', timeout=3)", "nucleo": "import socket; socket.create_connection(('127.0.0.1', 5050), 1)",
        }
        for nombre, orden in ordenes.items():
            with self.subTest(nombre):
                bien, nota = self.ensayar(orden, 'correr("programa.py")')
                self.assertFalse(bien, nota)
                self.assertNotIn("intacto", nota)
        self.assertEqual(fuera.read_text(encoding="utf-8"), "intacto")
        self.assertEqual([p.name for p in self.carpeta.iterdir()], ["programa.py"])

    def test_las_carpetas_de_la_persona_son_de_mentira(self):
        programa = "import os\nfrom pathlib import Path\nprint(sorted(p.name for p in Path.home().iterdir()))\nprint(sorted(k for k in os.environ if 'KEY' in k))\n"
        with unittest.mock.patch.dict("os.environ", {"GROQ_API_KEY": "secreta"}):
            bien, nota = self.ensayar(programa, 'correr("programa.py")')
        self.assertTrue(bien, nota)
        self.assertIn("'Desktop'", nota)
        self.assertNotIn("GROQ", nota)

    def test_una_ventana_se_abre_oculta_y_sus_fallos_se_ven(self):
        ventana = "import tkinter as tk\nv = tk.Tk()\ntk.Label(v, text='Hola').pack()\n{}v.mainloop()\n"
        bien, nota = self.ensayar(ventana.format(""), 'correr("programa.py")')
        if "TclError" in nota or "No module named" in nota:
            self.skipTest("Este equipo no puede abrir ventanas")
        self.assertTrue(bien, nota)
        self.assertIn("la ventana se abre", nota)
        bien, nota = self.ensayar(ventana.format("v.after(10, lambda: 1 / 0)\n"), 'correr("programa.py")')
        self.assertFalse(bien)
        self.assertIn("ZeroDivisionError", nota)

    def test_probar_las_funciones_importadas_vale_si_ademas_se_abre(self):
        cuenta = "def doble(n):\n    return n * 2\n\nif __name__ == '__main__':\n    {}\n"
        prueba = "from programa import doble\nassert doble(2) == 4"
        bien, nota = self.ensayar(cuenta.format("print(doble(int(input())))"), prueba)
        self.assertFalse(bien)
        self.assertIn("Falta abrirlo como lo abre la persona", nota)
        self.assertIn("no prueba nada", self.ensayar(cuenta.format("pass"), "print('todo bien')")[1])
        ventana = "import tkinter as tk; v = tk.Tk(); tk.Label(v, text='Hola').pack({}); v.mainloop()"
        bien, nota = self.ensayar(cuenta.format(ventana.format("")), prueba)
        if "TclError" in nota or "No module named" in nota:
            self.skipTest("Este equipo no puede abrir ventanas")
        self.assertTrue(bien, nota)
        bien, nota = self.ensayar(cuenta.format(ventana.format("ipyth=5")), prueba)
        self.assertFalse(bien, "la ventana no se abre aunque las funciones vayan bien")
        self.assertIn("ipyth", nota)

    def test_lo_que_no_acaba_se_corta(self):
        bien, nota = self.ensayar("while True: pass\n", 'correr("programa.py")', segundos=3)
        self.assertFalse(bien)
        self.assertIn("No acaba", nota)

    def test_un_programa_se_estrena_solo_y_se_entrega_sin_mas_vueltas(self):
        entrega = self.agente(escribir("programa.py", 'print("hola,", input("¿Cómo se llama? "))') + TERMINAR, "BIEN").trabajar("Un saludo", tipo="programa")
        self.assertEqual((entrega.motivo, entrega.turnos, entrega.avisos), ("terminado", 1, []))
        self.assertIn("hola, Ana", self.modelo.vistos[1], "quien juzga ve lo que pasó, no el código")

    def test_si_el_modelo_se_acaba_un_programa_que_no_va_no_se_da_por_bueno(self):
        roto, va = "total = 3\nprint(total / 0)", "print('hola')"
        entrega = self.agente(PLAN + escribir("programa.py", roto) + TERMINAR, (False, "sin cupo")).trabajar("Un saludo", tipo="programa")
        self.assertEqual((entrega.ok, entrega.motivo), (False, "sin_modelo"))
        ag = self.agente(TERMINAR)
        ag.taller.escribir("programa.py", va)
        ag.va = ag.taller.foto(), {"ok": True}
        ag.taller.escribir("programa.py", roto)
        ag.mejor, ag.tipo = ag.taller.foto(), "programa"
        ag._solo_lo_que_va()
        self.assertEqual(ag.mejor["programa.py"], va, "vuelve a la última que se vio funcionar")
        self.assertEqual((self.carpeta / "programa.py").read_text(encoding="utf-8").strip(), roto, "y mirar no cambia lo que hay en la carpeta")

    def test_un_programa_que_falla_al_estrenarlo_no_se_entrega(self):
        self.agente(escribir("programa.py", 'total = 3\nprint(total / 0)') + TERMINAR, limites=agente.Limites(turnos=2)).trabajar("Un saludo", tipo="programa")
        self.assertIn("print(total / 0)", self.modelo.vistos[1])
        self.assertIn("total = 3", self.modelo.vistos[1], "con el valor de lo que sale en la línea")
        self.assertIn("Nadie lo ha ejecutado", self.modelo.vistos[1])

    def test_lo_que_no_hace_lo_que_se_pidio_se_dice_una_vez_y_se_arregla(self):
        entrega = self.agente(escribir("programa.py", 'print("adiós")') + TERMINAR, "Un saludo | «adiós» | MAL: se despide y tendría que saludar a la persona.\nUn saludo | «hasta luego» | MAL: esto no ha pasado nunca en el estreno.",
                              escribir("programa.py", 'print("hola")') + TERMINAR, "BIEN").trabajar("Un saludo", tipo="programa")
        self.assertIn("tendría que saludar", self.modelo.vistos[2])
        self.assertNotIn("no ha pasado nunca", self.modelo.vistos[2], "una pega con una prueba inventada no cuenta")
        self.assertEqual((entrega.motivo, entrega.turnos), ("terminado", 2))

    def test_el_paseo_toca_los_botones_y_cuenta_que_paso_con_los_archivos(self):
        ventana = ("import tkinter as tk\nfrom pathlib import Path\nfrom tkinter import filedialog\nv = tk.Tk()\ndonde = tk.StringVar(value='Sin carpeta')\ntk.Label(v, textvariable=donde).pack()\n"
                   "def elegir():\n    donde.set(filedialog.askdirectory())\n    mover.config(state='normal')\n"
                   "def apartar():\n    c = Path(donde.get())\n    (c / 'Hojas').mkdir()\n    (c / 'gastos.csv').rename(c / 'Hojas' / 'gastos.csv')\n"
                   "mover = tk.Button(v, text='Apartar', command=apartar, state='disabled')\nmover.pack()\ntk.Button(v, text='Elegir', command=elegir).pack()\ntk.Button(v, text='Salir', command=v.destroy).pack()\nv.mainloop()\n")
        bien, nota = self.ensayar(ventana, 'paseo("programa.py")')
        if "TclError" in nota or "No module named" in nota:
            self.skipTest("Este equipo no puede abrir ventanas")
        self.assertTrue(bien, nota)
        self.assertRegex(nota, r"«Downloads.gastos\.csv» pasa a «Downloads.Hojas.gastos\.csv»")
        self.assertNotIn("Toca «Salir»", nota)
        bien, nota = self.ensayar(ventana.replace(".rename(c / 'Hojas' / 'gastos.csv')", ".unlink()"), 'paseo("programa.py")')
        self.assertFalse(bien)
        self.assertIn("PIERDE ARCHIVOS", nota)

    def test_si_no_dice_que_archivo_edita_se_deduce(self):
        sin_ruta = '<accion nombre="editar">\n<<<BUSCAR\nprint("adiós")\n===\nprint("hola")\n>>>\n</accion>'
        entrega = self.agente(escribir("programa.py", 'print("adiós")'), "Un saludo | «adiós» | MAL: se despide y tendría que saludar.",
                              sin_ruta + TERMINAR, "BIEN").trabajar("Un saludo", tipo="programa")
        self.assertEqual((entrega.motivo, entrega.turnos), ("terminado", 2))

    def test_un_programa_que_junta_pdf_se_puede_estrenar(self):
        junta = ("import ctypes\nimport pdfplumber, pypdfium2\nfrom pathlib import Path\ncasa = Path.home() / 'Downloads'\nnuevo = pypdfium2.PdfDocument.new()\n"
                 "for ruta in sorted(casa.glob('*.pdf')):\n    nuevo.import_pages(pypdfium2.PdfDocument(ruta))\nnuevo.save(casa / 'todo.pdf')\n"
                 "with pdfplumber.open(casa / 'todo.pdf') as todo:\n    print(len(todo.pages), 'hojas', todo.pages[0].extract_text())\n"
                 "try:\n    ctypes.WinDLL('user32').MessageBoxW\nexcept Exception as error:\n    print('cerrado', type(error).__name__)\n")
        bien, nota = self.ensayar(junta, 'paseo("programa.py")')
        self.assertTrue(bien, nota)
        self.assertIn("3 hojas Factura luz marzo", nota)
        self.assertIn("cerrado", nota)

    def test_el_paseo_recorre_un_menu_y_acaba(self):
        menu = "while True:\n    print('1) Sumar\\n2) Restar\\n3) Salir')\n    o = input('Elija una opción: ')\n    if o == '3': break\n    print('ha elegido', o)\n"
        bien, nota = self.ensayar(menu, 'paseo("programa.py")')
        self.assertTrue(bien, nota)
        self.assertIn("ha elegido 1", nota)
        self.assertIn("ha elegido 2", nota)

    def test_el_estreno_pone_sus_nombres_y_descubre_lo_que_se_rompe(self):
        bien, nota = self.ensayar_ventana("""
gente, gastos = {'Persona 1': 0}, []
campo = tk.Entry(v); campo.insert(0, 'Persona 1'); campo.pack()
def cambiar():
    gente.clear(); gente[campo.get()] = 0; apuntado()
def apuntado():
    for quien in gastos: gente[quien] += 12
    t.set(str(gente))
tk.Button(v, text='Apuntar gasto', command=lambda: (gastos.append(next(iter(gente))), apuntado())).pack()
tk.Button(v, text='Guardar nombres', command=cambiar).pack()""")
        self.assertFalse(bien)
        self.assertIn("cambia lo que ya estaba escrito: «Eva»", nota)
        self.assertIn("KeyError", nota)

    def test_el_estreno_apunta_a_varias_personas_y_lo_abre_otra_vez(self):
        bien, nota = self.ensayar_ventana("""
tk.Label(v, text='Nombre del jugador:').pack()
campo = tk.Entry(v); campo.pack(); lista = tk.Listbox(v); lista.pack()
tk.Button(v, text='Añadir', command=lambda: campo.get() and (lista.insert('end', campo.get()), campo.delete(0, 'end'))).pack()""")
        self.assertTrue(bien, nota)
        self.assertIn("Lo repite 7 veces más (con Eva, Óscar", nota)
        self.assertIn("Ana / Eva / Óscar", nota)
        self.assertNotIn("Ana / Eva", nota.partition("abre otra vez")[2], "no guarda nada: al abrirlo otra vez se ve que no está")

    def test_el_estreno_no_estropea_un_color_ni_dice_que_puso_nombres_que_no_puso(self):
        bien, nota = self.ensayar_ventana("""
color = tk.Entry(v); color.insert(0, 'white'); color.pack()
tk.Button(v, text='Aplicar', command=lambda: (v.config(bg=color.get()), t.set('Fondo ' + color.get()))).pack()
suma = [0]
def anadir():
    if campo.get(): suma[0] += float(campo.get().replace(',', '.')); campo.delete(0, 'end'); t.set(f'Total {suma[0]}')
tk.Label(v, text='Importe').pack()
campo = tk.Entry(v); campo.pack()
tk.Button(v, text='Añadir gasto', command=anadir).pack()""")
        self.assertTrue(bien, nota)
        self.assertRegex(nota, r"Lo repite \d veces más \(con los mismos datos")
        self.assertNotIn("Lucía", nota)

    def ensayar_ventana(self, cuerpo):
        bien, nota = self.ensayar("import tkinter as tk, threading, time\nv = tk.Tk()\nt = tk.StringVar(value='Listo')\ntk.Label(v, textvariable=t).pack()\n" + cuerpo + "\nv.mainloop()\n", 'paseo("programa.py")')
        if "TclError" in nota or "No module named" in nota:
            self.skipTest("Este equipo no puede abrir ventanas")
        return bien, nota

    def test_el_paseo_espera_a_lo_que_tarda_y_nota_lo_que_falla_en_un_hilo(self):
        tarea = "def tarea():\n    time.sleep(0.4)\n    {}\ntk.Button(v, text='Calcular', command=lambda: threading.Thread(target=tarea, daemon=True).start()).pack()"
        bien, nota = self.ensayar_ventana(tarea.format("v.after(0, lambda: t.set('Total 42'))"))
        self.assertTrue(bien, nota)
        self.assertIn("Total 42", nota)
        bien, nota = self.ensayar_ventana(tarea.format("no_existe()"))
        self.assertFalse(bien)
        self.assertIn("no_existe", nota)

    def test_el_paseo_prueba_las_teclas_y_lo_dibujado(self):
        juego = "c = tk.Canvas(v, width=200, height=100)\nc.pack()\nc.create_oval(80, 30, 120, 70, tags='bola')\nv.bind('<Left>', lambda e: t.set('A la izquierda'))\nc.tag_bind('bola', '<Button-1>', lambda e: t.set(f'Tocada en {e.x}'))"
        bien, nota = self.ensayar_ventana(juego)
        self.assertTrue(bien, nota)
        self.assertIn("A la izquierda", nota)
        self.assertIn("Tocada en 100", nota)

    def test_el_paseo_no_toca_el_portapapeles_ni_abre_dialogos_de_verdad(self):
        bien, nota = self.ensayar_ventana("from tkinter import colorchooser, filedialog\ntk.Button(v, text='Pegar', command=lambda: t.set(v.clipboard_get())).pack()\n"
                                          "tk.Button(v, text='Color', command=lambda: t.set(colorchooser.askcolor()[1])).pack()\ntk.Button(v, text='Abrir', command=lambda: t.set(filedialog.askopenfile().name)).pack()")
        self.assertTrue(bien, nota)
        for dicho in ("texto copiado", "#336699", "notas.txt"):
            self.assertIn(dicho, nota)

    def test_en_el_paseo_se_contesta_lo_que_se_pregunta(self):
        for programa, dice in {"print('1. a.pdf\\n2. b.pdf')\nprint('movidos' if input('¿Los muevo? (s/n): ') == 's' else 'nada')": "movidos",
                               "import datetime\nprint('cita el', datetime.datetime.strptime(input('Fecha (dd/mm/aaaa): '), '%d/%m/%Y').date())": "cita el 2025-03-15",
                               "while True:\n    if input('Producto: ') == '': break\n    print('Apuntado.')\nprint('se guardan')": "se guardan"}.items():
            with self.subTest(dice):
                bien, nota = self.ensayar(programa + "\n", 'paseo("programa.py")')
                self.assertTrue(bien, nota)
                self.assertIn(dice, nota)

    def test_lo_que_se_ensaya_no_lleva_el_nombre_de_la_cuenta(self):
        cuenta = agente.Path.home()
        for dicho in (f"falla en {cuenta}\\a.txt", cuenta.as_uri() + "/a.txt", f"Hola, {cuenta.name}" if len(cuenta.name) > 3 else "Hola"):
            with self.subTest(dicho[:12]):
                self.assertNotIn(cuenta.name, agente._sin_casa(dicho).replace("Ana", ""))
        self.assertEqual(agente._sin_casa(r"de D:/fotos/boda a C:\T\ensayo-ab\persona\Documents"), r"de D:/fotos/boda a C:\Users\Ana\Documents")


class PruebaEntrega(ConCarpeta):
    def setUp(self):
        super().setUp()
        self.carpeta.mkdir()

    def test_el_lanzador_abre_el_programa_con_doble_clic(self):
        self.assertEqual(agente.entrada_de_programa({"util/ayuda.py": "x = 1", "fotos.py": 'if __name__ == "__main__": pass', "leeme.txt": ""}), "fotos.py")
        self.assertEqual(agente.entrada_de_programa({"index.html": ""}), "")
        programa = "import os, sys\nprint('año', os.path.basename(os.getcwd()), sys.argv[1:])\n"
        (self.carpeta / "contar años.py").write_text(programa, encoding="utf-8")
        lanzador = agente.crear_lanzador(self.carpeta, "contar años.py", programa)
        orden = ["cmd", "/c", str(lanzador), "uno"] if sys.platform == "win32" else [str(lanzador), "uno"]
        salida = subprocess.run(orden, capture_output=True, stdin=subprocess.DEVNULL, cwd=self.base, timeout=30)
        self.assertIn("año barberia ['uno']", salida.stdout.decode("utf-8"))
        if sys.platform == "win32":
            ventana = agente.crear_lanzador(self.carpeta, "reloj.py", "import tkinter as tk\n").read_text(encoding="utf-8")
            self.assertIn("pythonw.exe", ventana)
            self.assertNotIn("pause", ventana)

    def test_deshacer_devuelve_los_originales_y_respeta_lo_que_se_toco_despues(self):
        respaldos = agente.Respaldos(self.base / "respaldos")
        casos = {"a.py": b"uno\r\n", "b.py": b"\xe1", "nuevo.py": None, "tocado.py": b"antes"}
        for ruta in casos:
            (self.carpeta / ruta).write_bytes(b"cambiado")
        respaldos.guardar(self.carpeta, casos, "cambia algo")
        (self.carpeta / "tocado.py").write_bytes(b"lo edito la persona")
        ficha, devueltos, respetados = respaldos.deshacer(self.carpeta)
        self.assertEqual((ficha["pedido"], devueltos, respetados), ("cambia algo", ["a.py", "b.py", "nuevo.py"], ["tocado.py"]))
        self.assertEqual(respaldos.deshacer(self.carpeta), (None, [], []), "lo que ya se deshizo no tapa lo anterior")
        self.assertEqual((self.carpeta / "a.py").read_bytes(), b"uno\r\n")
        self.assertEqual((self.carpeta / "b.py").read_bytes(), b"\xe1")
        self.assertFalse((self.carpeta / "nuevo.py").exists())
        self.assertEqual((self.carpeta / "tocado.py").read_bytes(), b"lo edito la persona")

    def test_se_deshacen_varios_cambios_del_ultimo_al_primero(self):
        respaldos = agente.Respaldos(self.base / "respaldos")
        archivo = self.carpeta / "a.py"
        for antes, ahora in ((b"1", b"2"), (b"2", b"3")):
            archivo.write_bytes(ahora)
            respaldos.guardar(self.carpeta, {"a.py": antes})
        for esperado in (b"2", b"1"):
            respaldos.deshacer()
            self.assertEqual(archivo.read_bytes(), esperado)
        self.assertEqual(respaldos.deshacer(), (None, [], []))


class ModeloDelCoder(Modelo):
    limites, al_cambiar = agente.Limites(), None

    def soltar(self):
        self.suelto = True


class PruebaCoder(ConCarpeta):
    """El especialista de verdad con un modelo de mentira: lo que se dice, lo que queda en disco y lo que se recuerda."""

    SALUDA = 'def saludo(nombre):\n    return f"Hola, {nombre}"\n\nif __name__ == "__main__":\n    print(saludo("Ana"))\n'
    ENSAYO = '<accion nombre="ensayar">\ncorrer("saluda.py")\n</accion>'
    FIN = '<accion nombre="terminar">\nEl programa saluda por el nombre.\n</accion>'

    def setUp(self):
        super().setUp()
        self.carpeta.mkdir()
        (self.carpeta / "saluda.py").write_text(self.SALUDA, encoding="utf-8")

    def coder(self, *respuestas):
        coder = especialista_codigo.EspecialistaCodigo(chat_provider=Mock())
        coder._ruta_ultimo_proyecto = str(self.base / "ultimo.json")
        coder._ruta_paginas = str(self.base / "paginas.json")
        coder._respaldos = agente.Respaldos(self.base / "respaldos")
        coder._liberar_coder, coder._ruta_permitida = Mock(), lambda ruta: True
        self.modelo = ModeloDelCoder(*respuestas or [self.FIN])
        for cambio in (patch.object(especialista_codigo, "_ModeloDelAgente", return_value=self.modelo),
                       patch.object(agente.NavegadorElectron, "disponible", staticmethod(lambda: False))):
            cambio.start()
            self.addCleanup(cambio.stop)
        return coder

    def test_un_programa_queda_en_su_carpeta_y_se_abre_con_doble_clic(self):
        coder = self.coder(escribir("saluda.py", self.SALUDA), self.ENSAYO, self.FIN)
        dicho = coder.tool_escribir_codigo("Hazme un script que salude por el nombre", "index", "html", str(self.base / "sitio"))
        carpeta = Path(coder.ultima_carpeta_proyecto)
        self.assertEqual(carpeta.name, "saluda")
        self.assertIn("El programa saluda por el nombre. Está en la carpeta «saluda»", dicho)
        self.assertIn("doble clic en «Abrir", dicho)
        self.assertNotIn(str(carpeta), dicho)
        self.assertEqual(len(list(carpeta.glob("Abrir*"))), 1)
        ficha = json.loads((carpeta / ".dark_project.json").read_text(encoding="utf-8"))
        self.assertEqual((ficha["estado"], ficha["tipo"]), ("completo", "agente_programa"))
        self.assertEqual([p["nombre"] for p in coder._proyectos_conocidos()], ["saluda"])
        self.assertTrue(self.modelo.suelto)

    def test_cambia_un_proyecto_ajeno_y_lo_deshace(self):
        nuevo = self.SALUDA.replace("Hola", "Buenas")
        coder = self.coder(escribir("saluda.py", nuevo), self.ENSAYO, '<accion nombre="terminar">\nAhora dice «Buenas».\n</accion>')
        dicho = coder.tool_escribir_codigo("cambia el saludo del programa", ruta_destino=str(self.carpeta), modo="cambiar")
        self.assertEqual(dicho, "Ahora dice «Buenas».")
        self.assertIn("Buenas", (self.carpeta / "saluda.py").read_text(encoding="utf-8"))
        self.assertIn("No encuentro eso", coder.deshacer_cambio("deshaz los cambios de mi calculadora"), "no deshace los de otro proyecto")
        self.assertIn("Buenas", (self.carpeta / "saluda.py").read_text(encoding="utf-8"))
        self.assertIn("queda como antes", coder.tool_escribir_codigo("deshaz el último cambio", modo="deshacer"))
        self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), self.SALUDA)
        self.assertIn("No tengo ningún cambio", coder.deshacer_cambio())

    def test_una_ruta_con_codigo_se_cambia_aunque_nadie_diga_el_modo(self):
        coder = self.coder()
        vacia = self.carpeta / "vacia"
        vacia.mkdir()
        with patch.object(coder, "cambiar_proyecto", return_value="cambiado") as cambiar, patch.object(coder, "crear_con_agente", return_value="creado") as crear:
            for ruta, pedido, modo, hecho in (
                (self.carpeta, "que salude por la mañana", None, "cambiado"),
                (self.carpeta / "saluda.py", "que salude por la mañana", None, "cambiado"),
                (self.carpeta, "que salude por la mañana", "editar", "cambiado"),
                (self.carpeta, "hazme un programa nuevo que cuente palabras", None, "creado"),
                (vacia, "que salude por la mañana", None, "creado"),
            ):
                with self.subTest(ruta=ruta.name, pedido=pedido, modo=modo):
                    cambiar.reset_mock(), crear.reset_mock()
                    coder.tool_escribir_codigo(pedido, ruta_destino=str(ruta), modo=modo)
                    self.assertTrue((cambiar if hecho == "cambiado" else crear).called)

    def test_sin_modelo_no_queda_nada_a_medias_y_no_se_reintenta(self):
        coder = self.coder(escribir("saluda.py", "print('a medias')\n"), (False, "cuota agotada"))
        fallo = coder.tool_escribir_codigo("cambia el saludo", ruta_destino=str(self.carpeta), modo="cambiar")
        self.assertEqual((fallo["ok"], fallo["datos"]["etapa"]), (False, "cuota"))
        self.assertIn("quedó como estaba", fallo["mensaje"])
        self.assertNotIn("Guardé", fallo["mensaje"])
        self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), self.SALUDA)

    def a_medias(self, *mas):
        """Un programa que se quedó sin modelo cuando aún no funcionaba; `mas`: lo que contestará el modelo después."""
        coder = self.coder(escribir("saluda.py", self.SALUDA.replace('saludo("Ana")', "saludo()")), (False, "cuota agotada"),
                           escribir("saluda.py", self.SALUDA), *mas)
        self.sitio = self.base / "sitio"
        (self.sitio / "saludador").mkdir(parents=True)              # ese nombre ya está cogido
        (self.sitio / "saludador" / "cosa.txt").write_text("de otro", encoding="utf-8")
        self.parada = coder.tool_escribir_codigo(self.PEDIDO, "saludador", "py", str(self.sitio))
        return coder

    PEDIDO = "Hazme un script que salude por el nombre a los vecinos\r\nde la escalera"

    def test_lo_que_se_quedo_sin_modelo_se_retoma_al_decir_sigue(self):
        coder = self.a_medias(self.ENSAYO, self.FIN)
        self.assertEqual(self.parada["datos"]["etapa"], "cuota")
        self.assertIn("«sigue con el programa»", self.parada["mensaje"])
        self.assertEqual(coder._proyectos_conocidos(), [], "lo que no está terminado no se ofrece para cambiarlo")
        self.assertIsNone(coder.a_medias("sigue con lo de la floristería"))
        for si in ("sí", "sí, sigue", "dale", "claro, continúa", "sí, por favor", "adelante"):
            self.assertIn("¿Sigo con eso?", coder.a_medias("sigue con la página de la floristería", seguro=True)["decir"])
            self.assertEqual(coder.elegir(si)["modo"], "seguir", si)
        for frase in ("sigue con el programa", "termina el script de los vecinos", "continúa donde lo dejaste", "sigue", "sigue con el programa, por favor", "sigue con el script cuando puedas", "sigue con el programa pendiente"):
            with self.subTest(frase):
                self.assertEqual(coder.a_medias(frase)["modo"], "seguir")
        donde = coder.a_medias("sigue con el programa")
        dicho = coder.tool_escribir_codigo("sigue con el programa", ruta_destino=donde["ruta"], modo="seguir")
        self.assertIn("El programa saluda por el nombre", dicho)
        self.assertEqual(coder.ultima_carpeta_proyecto, donde["ruta"])
        self.assertEqual(len(list(self.sitio.iterdir())), 2, "sin abrir otra carpeta")
        self.assertIsNone(coder.a_medias("sigue con el programa"))
        self.assertIn("No encuentro nada que dejara a medias", coder.a_medias("sigue con el programa", seguro=True)["decir"])
        self.assertIn("ya no está a medias", coder.tool_escribir_codigo("sigue", ruta_destino=donde["ruta"], modo="seguir"))

    def test_la_tarea_pausada_que_vuelve_sola_sabe_si_ya_esta_hecha(self):
        coder = self.a_medias(self.ENSAYO, self.FIN, escribir("saluda.py", self.SALUDA), self.ENSAYO, self.FIN)
        ruta = coder.a_medias("sigue")["ruta"]
        self.assertEqual(coder.tarea_pausada(self.PEDIDO[:120]), ruta)
        self.assertIsNone(coder.tarea_pausada("Hazme un script"), "el principio de otra más larga no es la suya")
        self.assertIsNone(coder.tarea_pausada("informe sobre los volcanes"))
        antes = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        coder.seguir_a_medias(ruta)
        self.assertEqual(coder.tarea_pausada(self.PEDIDO[:120], antes), "")
        self.assertIsNone(coder.tarea_pausada(self.PEDIDO[:120], datetime.now(timezone.utc).isoformat()), "se pidió después de terminar la otra: es nueva")
        self.assertIsNone(coder.tarea_pausada(self.PEDIDO[:120]), "sin fecha no se da nada por hecho")
        coder.tool_escribir_codigo(self.PEDIDO, "saludador", "py", str(self.sitio))
        self.assertEqual(len(list(self.sitio.iterdir())), 3, "si lo pide otra vez ella, es otro")

    def test_un_encargo_largo_se_reconoce_por_su_principio(self):
        coder, largo = self.coder(), "Hazme una página para la peluquería Rizos\n" + "- con citas y un hueco para cada peluquera, que se vea quién está libre\n" * 9
        carpeta = self.base / "rizos"
        carpeta.mkdir()
        (carpeta / ".dark_project.json").write_text(json.dumps({"tipo": "agente_web", "estado": "en_progreso", "encargo": largo}), encoding="utf-8")
        coder._apuntar_a_medias(str(carpeta))
        self.assertEqual(coder.tarea_pausada(largo[:120]), str(carpeta))

    def test_con_un_documento_la_tarea_sigue_siendo_la_que_se_pidio(self):
        documento = self.base / "carta.md"
        documento.write_text("# Carta\n\nCafé 1,50", encoding="utf-8")
        coder = self.coder()
        with patch.object(coder, "_trabajar_con_agente", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            coder.tool_escribir_codigo("Hazme una página con esta carta", "carta", "html", str(self.base / "sitio"), contenido_md=str(documento))
        ruta = coder.tarea_pausada("Hazme una página con esta carta")
        self.assertTrue(ruta)
        self.assertIn("Café 1,50", coder._manifiesto(ruta)["encargo"])
        self.assertEqual(coder.tarea_de(ruta), "Hazme una página con esta carta")

    def test_dos_encargos_que_empiezan_igual_no_se_confunden(self):
        coder, igual = self.coder(), "Hazme una página web para mi negocio familiar, con fotos, un mapa para llegar, los horarios y un botón de whatsapp. Es para "
        rutas = []
        for cual in ("la panadería Sol", "la ferretería Luna"):
            carpeta = self.base / cual[3:12]
            carpeta.mkdir()
            (carpeta / ".dark_project.json").write_text(json.dumps({"tipo": "agente_web", "estado": "en_progreso", "encargo": igual + cual, "tarea": igual + cual}), encoding="utf-8")
            coder._apuntar_a_medias(str(carpeta))
            rutas.append(str(carpeta))
        una = coder.tarea_pausada(igual[:120])
        otra = coder.tarea_pausada(igual[:120], usadas={una})
        self.assertEqual({una, otra}, set(rutas))
        self.assertIsNone(coder.tarea_pausada(igual[:120], usadas=set(rutas)), "cortada a 120 no se sabe si es la misma: no se cierra")

    def test_se_retoma_el_proyecto_que_nombra_y_no_otro(self):
        coder, rutas = self.coder(), {}
        for nombre, tipo, encargo in (("bar_paco", "web", "Una página para el bar de Paco\ncon los precios y el horario"), ("renombra", "programa", "Un script que renombre mis fotos"),
                                      ("floreria_luz", "web", "Hazme una página para la florería Luz con fotos\nabrimos por la tarde\n\nEL CUADERNO DEL PROYECTO: Ramos de Luz\n- Idea mía: un horario")):
            carpeta = self.base / nombre
            carpeta.mkdir()
            (carpeta / ".dark_project.json").write_text(json.dumps({"tipo": f"agente_{tipo}", "estado": "en_progreso", "encargo": encargo}), encoding="utf-8")
            coder._apuntar_a_medias(str(carpeta))
            rutas[str(carpeta)] = nombre
        for frase, cual in (("sigue con la página del bar", "bar_paco"), ("sigue con la florería", "floreria_luz"), ("termina el script de las fotos", "renombra"), ("sigue con la de los ramos", "floreria_luz"),
                            ("sigue con la página", "floreria_luz"), ("termina el programa", "renombra"), ("sigue", "floreria_luz"), ("sigue con la web de Paco", "bar_paco")):
            with self.subTest(frase):
                self.assertEqual(rutas.get(coder.a_medias(frase)["ruta"]), cual)
        for frase in ("termina la página del gym", "sigue con la página de la panadería con fotos", "sigue con la página de la peluquería y su horario", "termina la calculadora", "sigue con el juego", "completa el formulario"):
            with self.subTest(frase):
                self.assertNotIn("ruta", coder.a_medias(frase) or {})
        self.assertIsNone(coder.a_medias("termina la calculadora"))
        self.assertIn("¿Sigo con eso?", coder.a_medias("sigue con la de mi negocio, el bar")["decir"], "ante la duda, se pregunta")
        self.assertIn("¿Con cuál sigo?", coder.a_medias("termina lo de las fotos")["decir"], "las dos hablan de fotos")
        self.assertIn("¿Con cuál sigo?", coder.a_medias("termina la página del gym", seguro=True)["decir"])
        self.assertEqual(rutas[coder.elegir("la del bar")["ruta"]], "bar_paco")

    def test_lo_que_se_paro_o_se_cerro_a_mitad_tambien_se_puede_seguir(self):
        coder = self.coder(escribir("saluda.py", self.SALUDA))
        with patch.object(coder, "_trabajar_con_agente", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            coder.tool_escribir_codigo("Hazme un script que salude", "saludador", "py", str(self.base / "sitio"))
        self.assertEqual(coder.a_medias("sigue con el programa")["modo"], "seguir")
        for roto in ('{"a_medias": 5}', "[]", "", '{"a_medias": [3, null]}'):
            Path(coder._ruta_ultimo_proyecto).write_text(roto, encoding="utf-8")
            self.assertIsNone(coder.a_medias("sigue con el programa"), roto)

    def test_se_guarda_aunque_otro_hilo_lo_este_leyendo(self):
        coder, ruta, avisos = self.coder(), self.base / "ultimo.json", []
        ruta.write_text("{}", encoding="utf-8")
        abierto = open(ruta, encoding="utf-8")
        threading.Timer(0.08, abierto.close).start()
        coder._escribir_json_atomico(str(ruta), {"va": 1})
        self.assertEqual(json.loads(ruta.read_text(encoding="utf-8")), {"va": 1})

    def test_pedir_lo_mismo_otra_vez_continua_en_la_carpeta_con_fecha(self):
        coder = self.a_medias(self.ENSAYO, self.FIN)
        dicho = coder.tool_escribir_codigo(self.PEDIDO.replace("\r\n", "\n"), "saludador", "py", str(self.sitio))
        self.assertIn("El programa saluda por el nombre", dicho)
        self.assertEqual(len(list(self.sitio.iterdir())), 2)
        self.assertEqual((self.sitio / "saludador" / "cosa.txt").read_text(encoding="utf-8"), "de otro")

    def test_mientras_trabaja_dice_que_ya_esta_con_ello(self):
        coder = self.coder()
        (self.carpeta / ".dark_project.json").write_text(json.dumps({"tipo": "agente_web", "estado": "en_progreso", "encargo": "Una página para un bar"}), encoding="utf-8")
        coder._en_marcha = str(self.carpeta)
        self.assertIn("Ya estoy con ello", coder.a_medias("sigue con la página")["decir"])
        self.assertIsNone(coder.a_medias("sigue con lo de la floristería"))
        self.assertIn("Ahora mismo estoy con", coder.a_medias("sigue con la página de la floristería", seguro=True)["decir"])

    def test_un_fallo_a_mitad_deja_cada_archivo_como_estaba(self):
        (self.carpeta / "notas.ps1").write_bytes("Write-Host 'hola'\r\n".encode("utf-16"))
        coder = self.coder(escribir("saluda.py", "print('a medias')\n") + escribir("notas.ps1", "Write-Host 'adiós'"))
        with patch.object(agente.AgenteCodigo, "_revisar", side_effect=RuntimeError("fallo")):
            fallo = coder.cambiar_proyecto("cambia el saludo", Lugar(str(self.carpeta)))
        self.assertIn("quedó como estaba", fallo["mensaje"])
        self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), self.SALUDA)
        self.assertEqual((self.carpeta / "notas.ps1").read_bytes().decode("utf-16"), "Write-Host 'hola'\r\n")

    def test_si_se_cierra_a_mitad_al_arrancar_queda_como_estaba(self):
        (self.carpeta / "notas.txt").write_text("mías", encoding="utf-8")
        respaldos = agente.Respaldos(self.base / "respaldos")
        taller = agente.Taller(self.carpeta)
        taller.diario = respaldos.diario(self.carpeta)
        taller.escribir("saluda.py", "print('a medias')\n")
        taller.escribir("saluda.py", "print('casi')\n")
        taller.escribir("nuevo.py", "x = 1\n")
        taller.escribir("notas.txt", "del cambio")
        self.assertEqual(respaldos.recuperar(), [], "quien lo está cambiando sigue abierto")
        (self.carpeta / "notas.txt").write_text("retocadas después", encoding="utf-8")
        with patch.object(agente, "_vive", return_value=False):
            self.assertEqual(respaldos.recuperar(), [str(self.carpeta.resolve())])
            self.assertEqual(respaldos.recuperar(), [], "una sola vez")
        self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), self.SALUDA)
        self.assertFalse((self.carpeta / "nuevo.py").exists())
        self.assertEqual((self.carpeta / "notas.txt").read_text(encoding="utf-8"), "retocadas después")

    def test_a_medias_sin_su_disco_o_sin_sitio_no_se_pierde_el_original(self):
        respaldos = agente.Respaldos(self.base / "respaldos")
        for texto in ("print('uno')\n", "print('dos')\n"):         # dos cierres seguidos: se vuelve al primero
            taller = agente.Taller(self.carpeta)
            taller.diario = respaldos.diario(self.carpeta)
            taller.escribir("saluda.py", texto)
        fuera = self.carpeta.with_name("otro disco")
        with patch.object(agente, "_vive", return_value=False):
            self.carpeta.rename(fuera)
            self.assertEqual(respaldos.recuperar(), [], "con el disco quitado se espera")
            fuera.rename(self.carpeta)
            with patch.object(agente.Path, "replace", side_effect=OSError("disco lleno")):
                self.assertEqual(respaldos.recuperar(), [])
            self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), "print('dos')\n", "nunca cortado")
            self.assertEqual(respaldos.recuperar(), [str(self.carpeta.resolve())])
        self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), self.SALUDA)
        self.assertEqual(list((self.base / "respaldos" / "a_medias").glob("*")), [])

    def test_si_un_archivo_no_se_deja_devolver_el_diario_se_queda(self):
        coder = self.coder(escribir("saluda.py", "print('a medias')\n"))
        with patch.object(agente.AgenteCodigo, "_revisar", side_effect=RuntimeError("fallo")), patch.object(agente.Taller, "deshacer"):
            fallo = coder.cambiar_proyecto("cambia el saludo", Lugar(str(self.carpeta)))
        self.assertIn("No pude dejarlo todo como estaba", fallo["mensaje"])
        self.assertNotIn("Todo quedó como estaba", fallo["mensaje"])
        with patch.object(agente, "_vive", return_value=False):
            coder._respaldos.recuperar()
        self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), self.SALUDA)

    def test_un_cambio_hecho_y_probado_no_se_tira_porque_se_acabe_el_modelo(self):
        coder = self.coder(escribir("saluda.py", self.SALUDA.replace("Hola", "Buenas")), self.ENSAYO, self.FIN, (False, "sin cupo"))
        dicho = coder.cambiar_proyecto("cambia el saludo", Lugar(str(self.carpeta)))
        self.assertIn("Buenas", (self.carpeta / "saluda.py").read_text(encoding="utf-8"))
        self.assertIn("deshaz el último cambio", dicho)

    def test_lo_que_se_toca_en_el_repaso_y_no_se_comprueba_no_se_entrega(self):
        bueno = self.SALUDA.replace("Hola", "Buenas")
        coder = self.coder(escribir("saluda.py", bueno), self.ENSAYO, self.FIN, escribir("saluda.py", bueno.replace("return", "return None and")), (False, "sin cupo"))
        coder.cambiar_proyecto("cambia el saludo", Lugar(str(self.carpeta)))
        self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), bueno)

    def test_sin_modelo_a_mitad_de_un_cambio_todo_queda_como_estaba(self):
        coder = self.coder(escribir("saluda.py", self.SALUDA.replace("Hola", "Buenas")), (False, "sin cupo"))
        coder.cambiar_proyecto("cambia el saludo", Lugar(str(self.carpeta)))
        self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), self.SALUDA)

    def test_al_deshacer_se_dice_que_se_deshizo(self):
        coder = self.coder(escribir("saluda.py", self.SALUDA.replace("Hola", "Buenas")), self.ENSAYO, self.FIN)
        coder.cambiar_proyecto("cambia el saludo", Lugar(str(self.carpeta)))
        self.assertIn("lo de «cambia el saludo»", coder.deshacer_cambio())

    def test_el_diario_no_queda_al_terminar_el_cambio(self):
        coder = self.coder(escribir("saluda.py", self.SALUDA.replace("Hola", "Buenas")), self.ENSAYO, self.FIN)
        coder._recuperados = [str(self.carpeta)]
        self.assertIn("me cerré a mitad", coder.cambiar_proyecto("cambia el saludo", Lugar(str(self.carpeta))))
        self.assertEqual(list((self.base / "respaldos" / "a_medias").glob("*")), [])

    def test_sin_copia_para_volver_atras_no_se_deja_el_cambio(self):
        coder = self.coder(escribir("saluda.py", self.SALUDA.replace("Hola", "Buenas")), self.ENSAYO, self.FIN)
        coder._respaldos.guardar = Mock(side_effect=OSError("disco lleno"))
        self.assertIn("no dejé el cambio", coder.cambiar_proyecto("cambia el saludo", Lugar(str(self.carpeta)))["mensaje"])
        self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), self.SALUDA)

    def test_explicar_cuenta_tambien_lo_que_no_es_texto_y_no_toca_nada(self):
        (self.carpeta / "factura enero.pdf").write_bytes(b"%PDF")
        coder = self.coder(escribir("saluda.py", "roto"), '<accion nombre="terminar">\nEs un saludo y una factura.\n</accion>')
        dicho = coder.tool_escribir_codigo("lee la carpeta y dime qué hay", ruta_destino=str(self.carpeta), modo="explicar")
        self.assertEqual(dicho, "Es un saludo y una factura.")
        self.assertIn("factura enero.pdf", self.modelo.vistos[0])
        self.assertEqual((self.carpeta / "saluda.py").read_text(encoding="utf-8"), self.SALUDA)

    def test_pregunta_cual_y_entiende_la_respuesta(self):
        coder = self.coder()
        una, otra = self.base / "Downloads" / "tienda", self.base / "Documents" / "tienda"
        lugares = [Lugar(opciones=(str(una), str(otra))), Lugar()]
        for carpeta in (una, otra):
            carpeta.mkdir(parents=True)
        with patch.object(especialista_codigo, "encontrar_lugar", side_effect=lambda *a: lugares[0]):
            duda = coder.ubicar("cambia el título de la tienda")
            self.assertIn("¿Cuál?", duda["decir"])
            for otra_cosa in ("qué tiempo hace mañana", "pon la última canción", "abre descargas", "gracias"):
                self.assertIsNone(coder.elegir(otra_cosa), otra_cosa)
            elegido = coder.elegir("la segunda")
            self.assertEqual((elegido["ruta"], elegido["pedido"], elegido["modo"]), (str(otra), "cambia el título de la tienda", "cambiar"))
            self.assertIsNone(coder.elegir("la segunda"), "la respuesta vale una vez")
            for respuesta in ("la de downloads", "es la de Downloads, creo", "la primera"):
                coder.ubicar("cambia el título de la tienda")
                self.assertEqual(coder.elegir(respuesta)["ruta"], str(una), respuesta)
            coder.ubicar("cambia el título de la tienda")
            self.assertIn("no toco nada", coder.elegir("no, déjalo")["decir"])
            self.assertIsNone(coder.elegir("la segunda"))

    def test_sin_nombrar_nada_habla_de_lo_ultimo(self):
        coder = self.coder()
        self.assertIn("¿En qué carpeta", coder.ubicar("ponle el fondo rojo")["decir"])
        coder._registrar_ultimo_proyecto(str(self.carpeta), "un saludo")
        self.assertEqual(coder.ubicar("ponle el fondo rojo")["ruta"], str(self.carpeta))
        self.assertIn("¿En qué carpeta", coder.ubicar("cambia el título de la página")["decir"], "lo último es un programa, no una página")
        with patch.object(especialista_codigo.time, "time", return_value=especialista_codigo.time.time() + 86400):
            self.assertIsNone(coder.ubicar("arregla el programa", seguro=False), "de ayer y sin nombrarlo: no se da por hecho")
            self.assertIn("¿Se refiere a la carpeta «barberia»", coder.ubicar("ponle el fondo rojo")["decir"])
            self.assertEqual(coder.elegir("sí")["ruta"], str(self.carpeta))

    def test_lo_que_no_aparece_no_se_cambia_por_lo_ultimo(self):
        coder = self.coder()
        coder._registrar_ultimo_proyecto(str(self.carpeta), "un saludo")
        with patch("utils.rutas_usuario._raices", return_value=[(str(self.base), 2)]):
            self.assertIn("calculadora", coder.ubicar("modifica mi calculadora para que sume el IVA")["decir"])
            self.assertIsNone(coder.ubicar("añade leche y huevos a la tienda", seguro=False))

    def test_el_escritorio_entero_no_es_un_proyecto(self):
        coder = self.coder()
        with patch.object(especialista_codigo, "encontrar_lugar", return_value=Lugar(str(self.base))), \
                patch.object(especialista_codigo, "es_carpeta_base", side_effect=lambda r: r == str(self.base)):
            for modo in ("cambiar", "explicar"):
                self.assertIn("¿Qué carpeta o qué archivo", coder.ubicar("cambia el programa del escritorio", modo)["decir"])

    def test_si_no_dice_que_cambiar_lo_pregunta(self):
        coder = self.coder()
        coder._registrar_ultimo_proyecto(str(self.carpeta), "un saludo")
        self.assertIn("¿Qué le cambio a la carpeta «barberia»", coder.ubicar("modifica el proyecto barbería")["decir"])
        self.assertEqual(coder.elegir("que diga buenas tardes")["pedido"], "modifica el proyecto barbería: que diga buenas tardes")
        coder.ubicar("modifica el proyecto barbería")
        self.assertIsNone(coder.elegir("qué hora es"))
        self.assertIn("ruta", coder.ubicar("modifica el proyecto barbería para que salude en inglés"))

    def test_un_archivo_suelto_se_encuentra_aunque_se_escriba_en_minusculas(self):
        (self.carpeta / "Ventas.py").write_text("total = 1\n", encoding="utf-8")
        taller = agente.Taller(self.carpeta, solo=["ventas.py"])
        self.assertEqual(taller.archivos(), ["Ventas.py"])
        taller.escribir("ventas.py", "total = 2\n")
        coder = self.coder()
        coder._registrar_ultimo_proyecto(str(self.carpeta), "suma las ventas", solo=("Ventas.py",))
        self.assertEqual(coder.ubicar("arregla el programa de ventas")["ruta"], str(self.carpeta / "Ventas.py"))
        self.assertEqual(coder.ubicar("arregla el último programa")["ruta"], str(self.carpeta / "Ventas.py"))

    def test_web_o_programa_segun_lo_primero_que_se_nombra(self):
        tipo = especialista_codigo.EspecialistaCodigo._tipo_de_encargo
        for texto, extension, esperado in (
                ("una página para mi programa de radio", "py", "web"), ("un programa que descargue una página", "html", "programa"),
                ("una calculadora", "html", "web"), ("algo que sume", "py", "programa")):
            self.assertEqual(tipo(texto, extension), esperado, texto)


class PruebaModeloDelAgente(unittest.TestCase):
    def modelo(self, texto=None, codigo=None, respaldo=(True, "del respaldo")):
        coder = SimpleNamespace(
            _proveedor_de_trabajo=lambda: codigo, _cancelado=lambda: False, _al_esperar_cuota=Mock(), _http=None,
            _opciones_salida=lambda n: {}, _llamar_online=Mock(return_value=respaldo), coder_model="local",
            _llamar_ollama=Mock(return_value=(True, "del equipo")))
        with patch.object(especialista_codigo, "crear_proveedor_trabajo", side_effect=[None, texto]):
            return especialista_codigo._ModeloDelAgente(coder), coder

    @staticmethod
    def proveedor(*pasos, tope=None):
        """Cada paso: el texto que contesta, un error, o los segundos que pide esperar antes de contestar el siguiente."""
        cola = list(pasos)

        def completar(peticion, al_esperar, cancelado):
            paso = cola.pop(0) if len(cola) > 1 else cola[0]
            if isinstance(paso, int):
                al_esperar(paso, "cupo del minuto", "x")
                if cancelado():
                    raise RuntimeError("cancelado")
                paso = cola.pop(0)
            if isinstance(paso, Exception):
                raise paso
            return SimpleNamespace(content=paso)
        return SimpleNamespace(disponible=lambda: True, complete_paciente=Mock(side_effect=completar), soltar_trabajo=Mock(),
                               _proveedor_del_trabajo=lambda: {"name": "x", "max_request_tokens": tope})

    def pedir(self, modelo):
        ok, texto = modelo("s", "u")
        return modelo("s", "u") if ok is None else (ok, texto)

    def test_solo_local_no_sale_del_equipo(self):
        modelo, coder = self.modelo()
        self.assertEqual(modelo("s", "u"), (True, "del equipo"))
        self.assertLess(modelo.limites.entrada_tokens + modelo.limites.salida_tokens, 8192)
        coder._llamar_online.assert_not_called()

    def test_al_decir_local_sigue_con_lo_que_le_cabe_al_del_equipo(self):
        modelo, coder = self.modelo(None, self.proveedor("sobra"))
        modelo.cola = [modelo.ultimo]

        def sin_cupo(*_, **__):
            coder._forzar_modelo_local = True           # contestó «local» a «se agotó la cuota»
            return False, "cuota del día"
        coder._llamar_online.side_effect = sin_cupo
        avisos = []
        modelo.al_cambiar = avisos.append
        self.assertIsNone(modelo("s", "u")[0], "hay que rehacer la petición más corta")
        self.assertLess(avisos[0].entrada_tokens + avisos[0].salida_tokens, 8192)
        self.assertEqual([modelo("s", "u"), modelo("s", "u")], [(True, "del equipo")] * 2)
        coder._llamar_online.assert_called_once()

    def test_un_tropiezo_se_repite_con_el_mismo(self):
        texto = self.proveedor(RuntimeError("HTTP 400: Parsing failed"), "", "a la tercera")
        modelo, _ = self.modelo(texto, self.proveedor("otro"))
        self.assertEqual(modelo("s", "u"), (True, "a la tercera"))

    def test_si_a_uno_se_le_acaba_el_dia_sigue_el_siguiente(self):
        fin = RuntimeError("cuota")
        fin.diario = True
        texto, codigo = self.proveedor(fin), self.proveedor("hecho")
        modelo, _ = self.modelo(texto, codigo)
        self.assertEqual(modelo("s", "u"), (True, "hecho"))
        self.assertEqual(texto.complete_paciente.call_count, 1)
        texto.soltar_trabajo.assert_called_once()

    def test_mientras_uno_descansa_trabaja_el_otro(self):
        texto, codigo = self.proveedor("uno", 30, "tarde"), self.proveedor("dos")
        modelo, coder = self.modelo(texto, codigo)
        self.assertEqual([modelo("s", "u")[1] for _ in range(3)], ["uno", "dos", "dos"])
        coder._al_esperar_cuota.assert_not_called()

    def test_una_pausa_corta_se_espera(self):
        modelo, coder = self.modelo(self.proveedor(4, "ya"), self.proveedor("otro"))
        self.assertEqual(modelo("s", "u"), (True, "ya"))
        coder._al_esperar_cuota.assert_called_once()

    def test_al_pasar_a_uno_que_admite_menos_se_rehace_la_peticion(self):
        fin = RuntimeError("cuota")
        fin.diario = True
        modelo, _ = self.modelo(self.proveedor(fin), self.proveedor("corto"))
        avisos = []
        modelo.al_cambiar = avisos.append
        modelo.cola[1].proveedor._proveedor_del_trabajo = lambda: {"corto": True}
        with patch("proveedores.llm.remoto.tope_peticion", side_effect=lambda p: 7800 if p.get("corto") else None):
            self.assertIsNone(modelo("s", "u")[0])
            self.assertLess(avisos[0].entrada_tokens + avisos[0].salida_tokens, 7800)
            self.assertEqual(modelo("s", "u"), (True, "corto"))

    def test_sin_nadie_mas_dice_el_motivo(self):
        roto = lambda: self.proveedor(RuntimeError("caído"))
        modelo, coder = self.modelo(roto(), roto(), respaldo=(False, "cuota del día"))
        self.assertEqual(self.pedir(modelo), (False, "cuota del día"))
        coder._llamar_online.assert_called_once()


class PruebaModeloDelEquipo(unittest.TestCase):
    """«Local» va al motor de la máquina aunque el Manager no conozca el modelo, y nunca de vuelta a la nube."""

    def coder(self, carga, instalados=("qwen2.5-coder:7b",)):
        from contratos.manager import ResultadoCarga
        contesta = lambda peticion, timeout: SimpleNamespace(status_code=200, model=peticion.model, content="hecho")
        motor = SimpleNamespace(installed_models=lambda timeout: list(instalados), complete=Mock(side_effect=contesta))
        nube = SimpleNamespace(respaldo=motor, complete=Mock(side_effect=AssertionError("volvió a la nube")))
        coder = especialista_codigo.EspecialistaCodigo.__new__(especialista_codigo.EspecialistaCodigo)
        coder._chat_provider, coder._manager, coder._modelos_usados = nube, Mock(), set()
        coder._llm_lock, coder._preparar_modelo, coder.coder_model = threading.Lock(), None, "qwen2.5-coder:7b"
        coder._trabajo = object()
        coder._manager.cargar_modelo.return_value = ResultadoCarga(**carga)
        return coder, motor

    def pedir(self, coder):
        with patch.object(especialista_codigo, "broker", Mock(esta_cargado=lambda m: False)), patch.object(especialista_codigo.time, "sleep"):
            return coder._llamar_ollama("qwen2.5-coder:7b", "s", "u", 8192)

    def test_si_esta_instalado_lo_carga_el_motor(self):
        for carga in ({"aceptado": False, "codigo_http": 400}, {"aceptado": False, "detalle": "sin respuesta"}, {"aceptado": True, "codigo_http": 200}):
            with self.subTest(carga):
                coder, motor = self.coder(carga)
                self.assertEqual(self.pedir(coder), (True, "hecho"))
                self.assertEqual(motor.complete.call_args.args[0].model, "qwen2.5-coder:7b")

    def test_un_no_por_memoria_es_un_no(self):
        coder, motor = self.coder({"aceptado": False, "codigo_http": 200, "estado": "RAM_INSUFFICIENT"})
        self.assertFalse(self.pedir(coder)[0])
        motor.complete.assert_not_called()

    def test_si_no_esta_instalado_prueba_el_otro(self):
        coder, motor = self.coder({"aceptado": False, "codigo_http": 400}, instalados=("qwen2.5:7b-instruct",))
        self.assertEqual(self.pedir(coder), (True, "hecho"))
        self.assertEqual(motor.complete.call_args.args[0].model, "qwen2.5:7b-instruct")


class PruebaTurnoDelNucleo(unittest.TestCase):
    """«modifica…», «lee…» y «deshaz…» en el turno de voz: qué se dice y con qué se despacha."""

    def turno(self, texto, con_coder=False, **respuestas):
        from nucleo.dark_nucleo import DarkNucleo
        nucleo = Mock()
        nucleo.esp_codigo.elegir.return_value = respuestas.get("elegir")
        nucleo.esp_codigo.ubicar.side_effect = lambda pedido, modo, seguro: respuestas.get(
            "ubicar", {"pedido": pedido, "modo": modo, "ruta": "C:/x/tienda", "nombre": "la carpeta «tienda»"})
        nucleo.esp_codigo.a_medias.side_effect = lambda pedido, seguro: respuestas.get("a_medias")
        nucleo.esp_codigo.proyecto_dicho.return_value = respuestas.get("dicho")
        nucleo._obtener_tareas_actuales.return_value = None
        nucleo.esp_codigo.deshacer_cambio.return_value = "Deshecho."
        nucleo.esp_codigo.en_lo_ultimo.return_value = respuestas.get("ultimo")
        return DarkNucleo._atender_codigo_existente(nucleo, texto, con_coder, **({"en_lo_ultimo": True} if "ultimo" in respuestas else {})), nucleo

    def test_una_parte_de_la_pagina_es_de_la_que_se_acaba_de_tocar(self):
        """Contestó «El objeto 3D de la portada ha sido sustituido por una tarjeta gráfica» sin tocar un archivo."""
        suyo = {"pedido": "x", "modo": "cambiar", "ruta": "C:/x/voltrix-tienda", "nombre": "la carpeta «voltrix-tienda»"}
        for frase in ("ahora cambia el objeto 3d de la portada, el chip ese, por una tarjeta grafica en 3d", "quita el carrusel del inicio y pon una foto", "cambia la imagen de la portada", "ponle otro logo", "cambia los iconos"):
            with self.subTest(frase):
                hecho, nucleo = self.turno(frase, ultimo=suyo)
                self.assertTrue(hecho)
                self.assertEqual(nucleo.intencion.intencion_desde_cache.call_args.args[2]["ruta_destino"], "C:/x/voltrix-tienda")
                self.assertFalse(self.turno(frase, ultimo=None)[0], "si no hay nada reciente, es otra cosa")
        for frase in ("cambia la cancion", "cambia el volumen", "cambia la foto de perfil", "cambia el fondo de pantalla", "pon tu interfaz en 3d", "ponme una foto de un gato", "cambia la portada del libro", "elimina las fotos repetidas",
                      "quita la foto de la presentación", "mueve las fotos a la carpeta viajes", "qué objeto 3d es ese"):
            with self.subTest(frase):
                self.assertFalse(self.turno(frase, ultimo=suyo)[0])

    def test_lo_que_solo_entendio_la_charla_entra_por_la_misma_puerta(self):
        """La segunda página se ejecutaba a secas en un hilo y se perdía sin decir nada."""
        import threading
        from nucleo.dark_nucleo import DarkNucleo
        nucleo = Mock(_command_lock=threading.Lock())
        nucleo._encargo_de_la_charla = lambda args: DarkNucleo._encargo_de_la_charla(nucleo, args)
        self.assertEqual(DarkNucleo.ejecutar_comando(nucleo, "escribir_codigo", {"tarea": "otra página para mi floristería"}), "")
        self.assertEqual(nucleo.intencion.intencion_desde_cache.call_args.args[2]["tarea"], "otra página para mi floristería")
        nucleo._despachar_escribir_codigo.assert_called_once()
        nucleo._ejecutar_herramienta.assert_not_called()
        self.assertFalse(nucleo._command_lock.locked())
        DarkNucleo.ejecutar_comando(nucleo, "abrir_sitio", {"sitio": "x"})
        nucleo._ejecutar_herramienta.assert_called_once()

    def test_la_segunda_pagina_se_pide_sin_verbo(self):
        from nucleo.intenciones.gestor import CAPACIDADES_NUCLEO, GestorIntenciones
        for frase, es in (("ahora otra pagina para otro negocio mio, unas salas de escape que se llaman cuarto siete, que la gente pueda reservar su partida", True), ("ahora hazme otra pagina para una panaderia", True),
                          ("ahora una web para mi taller de bicis", True), ("quiero una pagina para mi floristeria", True), ("abre una web para mi curso", False), ("ahora abre una página para mi hermano", False),
                          ("una página para aprender inglés", False), ("busca otra página para comprar zapatos", False), ("ahora haz la página más clara", False), ("quiero otra página de la wikipedia", False)):
            with self.subTest(frase):
                self.assertEqual(GestorIntenciones(CAPACIDADES_NUCLEO).interpretar(frase).action == "escribir_codigo", es)

    def test_un_cambio_se_despacha_con_su_carpeta_y_su_modo(self):
        hecho, nucleo = self.turno("abre el proyecto tienda y cámbiale el color")
        self.assertTrue(hecho)
        params = nucleo.intencion.intencion_desde_cache.call_args.args[2]
        self.assertEqual((params["modo"], params["ruta_destino"]), ("cambiar", "C:/x/tienda"))
        self.assertIn("la carpeta «tienda»", params["aviso"])
        nucleo._despachar_escribir_codigo.assert_called_once()

    def test_si_nombra_un_proyecto_que_existe_se_cambia_de_verdad(self):
        suyo = {"pedido": "x", "modo": "cambiar", "ruta": "C:/x/voltrix-tienda", "nombre": "la carpeta «voltrix-tienda»"}
        for frase, con_coder in (("la tienda voltrix está muy morada, ponla en amarillo pastel y lima", False), ("métele a la tienda voltrix un buscador", False),
                                 ("métele a la tienda voltrix un buscador", True)):
            with self.subTest(frase, con_coder=con_coder):
                hecho, nucleo = self.turno(frase, con_coder, dicho=suyo)
                self.assertTrue(hecho)
                self.assertEqual(nucleo.intencion.intencion_desde_cache.call_args.args[2]["ruta_destino"], "C:/x/voltrix-tienda")
        for frase in ("cámbiate el color a verde", "la tienda está cerrada, ponla en la lista"):
            with self.subTest(frase):
                self.assertFalse(self.turno(frase)[0], "no nombra ningún proyecto")

    def test_lo_que_no_toca_nada_de_dentro_ni_mira_el_disco(self):
        for frase in ("pon música", "cambia la luz a morado", "renombra la carpeta voltrix a tienda", "mueve la carpeta fotos al escritorio", "ponme un recordatorio para mañana",
                      "hazme una página para la tienda voltrix y ponle un buscador", "actualiza la página", "qué colores combinan con morado"):
            with self.subTest(frase):
                hecho, nucleo = self.turno(frase, dicho={"pedido": "x", "modo": "cambiar", "ruta": "C:/x", "nombre": "x"})
                self.assertFalse(hecho)
                nucleo.esp_codigo.proyecto_dicho.assert_not_called()

    def test_sigue_retoma_lo_pausado_o_dice_que_no_hay_nada(self):
        hecho, nucleo = self.turno("sigue con la página de la cafetería", a_medias={"pedido": "sigue", "modo": "seguir", "ruta": "C:/x/cafe", "nombre": "la carpeta «cafe»"})
        self.assertTrue(hecho)
        params = nucleo.intencion.intencion_desde_cache.call_args.args[2]
        self.assertEqual((params["modo"], params["ruta_destino"]), ("seguir", "C:/x/cafe"))
        self.assertIn("donde lo dejé", params["aviso"])
        hecho, nucleo = self.turno("sigue con la página", a_medias={"decir": "No tengo nada a medias."})
        self.assertTrue(hecho)
        nucleo.speak.assert_called_once_with("No tengo nada a medias.")
        self.assertFalse(self.turno("continúa")[0], "sin el Coder delante, «continúa» es de otro")
        self.assertFalse(self.turno("continúa", True)[0])
        self.assertTrue(self.turno("continúa, por favor", True, a_medias={"pedido": "sigue", "modo": "seguir", "ruta": "C:/x", "nombre": "x"})[0])

    def test_seguir_reanuda_su_misma_tarea_y_no_abre_otra(self):
        from nucleo.dark_nucleo import DarkNucleo
        suya, otra = Mock(id="7", viva=True, descripcion="Una página"), Mock(id="3", viva=True, descripcion="Un informe")
        nucleo = Mock()
        nucleo.esp_codigo.elegir.return_value = None
        nucleo.esp_codigo.a_medias.return_value = {"pedido": "sigue con la página", "modo": "seguir", "ruta": "C:/x/cafe", "nombre": "cafe"}
        nucleo.esp_codigo.es_su_tarea.side_effect = lambda dicho, ruta: dicho == "Una página"
        nucleo._obtener_tareas_actuales.return_value = [otra, suya]
        DarkNucleo._atender_codigo_existente(nucleo, "sigue con la página")
        self.assertEqual(nucleo._despachar_escribir_codigo.call_args.kwargs["tarea_existente"], "7")
        nucleo.esp_codigo.tarea_de.return_value = "Una página"
        DarkNucleo._atender_codigo_existente(nucleo, "sigue con la página")
        self.assertEqual(nucleo.intencion.intencion_desde_cache.call_args.args[2]["tarea"], "Una página", "si hay que abrir otra, se llama como la primera")

    def test_al_arrancar_las_tareas_del_coder_siguen_en_su_carpeta(self):
        from nucleo.dark_nucleo import DarkNucleo
        tareas = [Mock(id=str(i), descripcion=d, creada="") for i, d in enumerate(("Una página para un bar", "Una página para un bar", "Una web ya hecha", "termina lo del banco", "informe sobre los volcanes"))]
        nucleo = Mock(_pasos_originales={}, _TIPOS_DOCUMENTO=("informe",))
        nucleo.esp_codigo.tarea_pausada.side_effect = lambda d, creada, usadas: {"Una página para un bar": "" if usadas else "C:/bar", "Una web ya hecha": ""}.get(d)
        nucleo.esp_codigo.es_su_tarea.return_value = False
        nucleo._reanudar_tarea_existente.side_effect = lambda tid: tid
        nucleo._plan_codigo_directo.return_value = None
        nucleo._replanificar_tarea.return_value = [{"id": "p", "tool": "x", "args": {}}]
        DarkNucleo._ejecutar_tareas(nucleo, tareas)
        encoladas = [c.args[0] for c in nucleo._tareas_bg.put.call_args_list]
        self.assertEqual([e["task_manager_id"] for e in encoladas], ["0", "3", "4"])
        self.assertEqual({k: encoladas[0]["pasos"][0]["args"][k] for k in ("modo", "ruta_destino")}, {"modo": "seguir", "ruta_destino": "C:/bar"})
        self.assertEqual([c.args[0] for c in nucleo._cerrar_tarea_en_manager.call_args_list], ["1", "2"])

    def test_una_tarea_de_la_persona_no_se_cierra_por_sonar_a_seguir(self):
        from nucleo.dark_nucleo import DarkNucleo
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as base:
            coder = especialista_codigo.EspecialistaCodigo.__new__(especialista_codigo.EspecialistaCodigo)
            coder._ruta_ultimo_proyecto = os.path.join(base, "ultimo.json")
            coder._en_marcha, coder._eleccion = None, None
            for dicho in ("termina lo del banco", "termina la de matemáticas", "sigue con la dieta", "termina el juego de cartas para el cumpleaños", "completa el formulario de la beca",
                          "terminar la tienda de campaña", "continuar con el programa de ejercicios", "sigue con la página de la floristería"):
                with self.subTest(dicho):
                    nucleo = Mock(_pasos_originales={}, _TIPOS_DOCUMENTO=(), esp_codigo=coder)
                    DarkNucleo._ejecutar_tareas(nucleo, [Mock(id="0", descripcion=dicho, creada="2026-12-26T08:00:00Z")])
                    nucleo._cerrar_tarea_en_manager.assert_not_called()

    def test_si_hay_duda_pregunta_y_no_despacha(self):
        hecho, nucleo = self.turno("modifica el proyecto tienda", ubicar={"decir": "¿Cuál?"})
        self.assertTrue(hecho)
        nucleo.speak.assert_called_once_with("¿Cuál?")
        nucleo._despachar_escribir_codigo.assert_not_called()

    def test_la_respuesta_a_la_pregunta_retoma_el_pedido(self):
        elegido = {"pedido": "modifica el proyecto tienda", "modo": "cambiar", "ruta": "C:/y", "nombre": "la carpeta «y»"}
        _, nucleo = self.turno("la segunda", elegir=elegido)
        self.assertEqual(nucleo.intencion.intencion_desde_cache.call_args.args[0], "modifica el proyecto tienda")

    def test_deshacer_contesta_en_el_acto_y_lo_demas_no_es_suyo(self):
        _, nucleo = self.turno("deshaz el último cambio")
        nucleo.speak.assert_called_once_with("Deshecho.")
        for con_coder in (False, True):
            for charla in ("qué hora es", "cuéntame un chiste", "¿ya terminaste?"):
                hecho, nucleo = self.turno(charla, con_coder)
                self.assertFalse(hecho, charla)
                nucleo.esp_codigo.ubicar.assert_not_called()

    def test_con_el_coder_delante_no_hace_falta_decir_de_que(self):
        self.assertFalse(self.turno("ponle el fondo rojo")[0])
        self.assertTrue(self.turno("ponle el fondo rojo", True)[0])
        self.assertTrue(self.turno("el botón no funciona", True)[0])

    def test_si_la_tienda_era_la_de_la_calle_el_turno_sigue_su_camino(self):
        hecho, nucleo = self.turno("añade leche y huevos a la tienda", ubicar=None)
        self.assertFalse(hecho)
        self.assertFalse(nucleo.esp_codigo.ubicar.call_args.kwargs["seguro"])
        nucleo.speak.assert_not_called()


class PruebaPedidos(unittest.TestCase):
    def test_distingue_cambiar_leer_y_deshacer_de_lo_demas(self):
        from nucleo.intenciones.gestor import pedido_sobre_codigo
        casos ={"cambiar": ["modifica mi proyecto calculadora para que sume el IVA", "modifica mi calculadora", "en la página de la barbería, pon un mapa", "abre el programa de facturas y cámbiale el título", "crea un botón nuevo y ponlo en la página", "crea un botón de reservar en la página", "abre el proyecto de la barbería y cámbiale el color", "dark, agrega al proyecto anterior un botón de reservar", "cambia el color de la página de la barbería", "ponle un botón de reservar a la página", "arregla ventas.py", "quítale el menú a la web que hicimos", "haz que el script pregunte antes de borrar", "¿puedes cambiar el título de la página?", "corrige el error del programa de facturas", "mejora la página de la panadería", "entra en la carpeta tienda y arregla el carrito", "quiero que cambies la letra de la página", "súbele el tamaño al título de la página",
                     "cambia el correo de la página", "añade el correo a la página", "pon mi correo en la web", "añade un calendario a la página", "pon un formulario de contacto en la página", "ponle música a la página", "añade a la página la agenda de eventos", "quita la música de la web", "la página está muy oscura, ponla más clara", "haz más grande el título de la página", "en la web de las plantas pon que hacemos envíos", "en la página de la barbería pon un mapa", "ahora quiero que en la página salga el precio", "quiero que la página tenga un mapa", "quiero que en la web se pueda reservar", "a la página le falta el horario", "en la página falta el teléfono", "a la web de la tienda le sobra el menú", "añade a la página lo de regalar", "añade a la página lo de llevarlo a domicilio", "haz más pequeña la letra de la página"],
         "explicar": ["lee la carpeta facturas y dime qué hay", "lee el proyecto calculadora", "explícame el código de la tienda", "qué hace el script de las fotos", "revisa el código y dime si hay errores", "cómo funciona el programa que hiciste", "abre el proyecto de la barbería y dime qué tiene", "léeme ventas.py", "échale un vistazo a la carpeta del trabajo"],
         "seguir": ["sigue con la página de la cafetería", "continúa con la página que dejaste a medias", "termina la página de Media Mañana", "sigue con lo de la cafetería", "acaba el programa que empezaste", "continúa donde lo dejaste", "dark, retoma el proyecto", "sigue con la de la cafetería", "sigue con la cafetería", "termina la de la cafetería", "puedes seguir con la página", "quiero que sigas con la página", "dale, sigue con la web", "sigue con la página de la escuela de música", "termina la página del canal de youtube", "sigue con el programa de correo"],
         "deshacer": ["deshaz el último cambio", "deshaz lo que hiciste en la página", "deja la página como estaba", "vuelve a la versión anterior", "revierte los cambios del proyecto"],
         "": ["hazme una página para una barbería", "hazme una página para mi barbería y ponle los precios", "crea un programa que lea un excel y añade una columna", "haz una app de notas y tareas y ponle un buscador", "crea un script que lea la carpeta y arregla los nombres", "cierra el programa y súbele el brillo", "arregla la impresora, no imprime la página", "abre la calculadora y pon 5 más 5", "explícame qué es un programa", "cambia a la aplicación de chrome", "la página no carga, sube el brillo", "lee el código QR", "vamos a hacer una página para una barbería", "abre la carpeta facturas", "abre la página de youtube", "cambia el fondo de pantalla", "pon música", "ponme la canción de la tienda", "actualiza la página", "cambia de página", "léeme el correo", "qué hay en mi agenda", "sube el volumen", "cambia mi nombre a Lucía", "busca el archivo ventas.py", "abre la app de spotify", "pon la página de netflix", "qué hora es", "cierra el programa", "hazme un script que renombre mis fotos", "añade leche a la lista de la compra", "cambia el evento del lunes", "quiero cambiar de trabajo", "resume el documento de drive", "abre el proyecto calculadora", "pon la televisión", "crea un programa que cambie el nombre de mis fotos", "ponme un recordatorio para revisar la página", "explícame qué es la fotosíntesis", "mira qué bonito", "cambia a la aplicación de la tele", "sigue la canción", "continúa", "termina las tareas", "continúa la música", "acaba de llegar un correo", "sigue con la página 3", "retoma las tareas pendientes", "continúa con la página siguiente", "sigue con la música", "termina la canción", "sigue contándome", "completa el código postal", "completa el código de verificación", "termina el código QR",
               "quita la página", "añade el evento de la página a mi agenda", "pon música", "léeme el correo", "cambia el evento del lunes", "ponme un recordatorio para revisar la página", "añade a mi calendario revisar la página web", "sube el volumen de la página", "en la página de youtube pon la última canción", "la tienda está cerrada, ponla en la lista", "manda un correo con la página", "quiero que la tele tenga más brillo", "quiero que me hagas una página que tenga precios", "necesito una página que tenga un mapa", "quiero una web que se vea en el móvil", "hazme una página en la que se pueda reservar", "la página no carga", "en la web pone que cierran a las ocho", "qué falta en la página para terminar", "a mi primo le falta un programa", "haz más grande la ventana"]}
        for esperado, frases in casos.items():
            for frase in frases:
                with self.subTest(frase):
                    self.assertEqual(pedido_sobre_codigo(frase), esperado)


class PruebaContenido(unittest.TestCase):
    def test_los_datos_inventados_son_graves_y_los_del_encargo_no(self):
        pagina = {"index.html": '<a href="tel:+34600111222">Llama</a><a href="mailto:hola@navaja.es">Escribe</a><input placeholder="tu@correo.es">'}
        self.assertEqual(len(agente.defectos(pagina, "Una barbería")[0]), 2)
        self.assertEqual(agente.defectos(pagina, "Barbería, 600 111 222, hola@navaja.es")[0], [])

    def test_detecta_lo_que_viene_de_internet_y_los_enlaces_muertos(self):
        for html in ('<script src="https://cdn.tailwindcss.com"></script>', '<img src="//x.com/a.png">', '<a href="#">Ver</a>', "<p>Bienvenidos a nuestra barbería</p>", "<p>Corte \U0001F488</p>"):
            with self.subTest(html):
                self.assertTrue(agente.defectos({"index.html": html}, "")[0])
        self.assertEqual(agente.defectos({"index.html": '<a href="https://wa.me/34600111222">Escribe</a>'}, "600111222")[0], [])


class PruebaEjemplares(unittest.TestCase):
    def test_lo_que_es_de_un_negocio_no_vive_fuera_de_sus_datos(self):
        """Una tienda de plantas salió con la boya de la escuela de buceo: estaba en el CSS."""
        css = (agente.EJEMPLARES / "descenso" / "estilo.css").read_text(encoding="utf-8")
        self.assertNotIn("boya", css)
        self.assertNotIn("content: \"\"; position: absolute; left: 50%", css)
        for archivo in ("datos.js", "partida.js"):
            self.assertIn("x: 'cabo'", (agente.EJEMPLARES / "descenso" / archivo).read_text(encoding="utf-8"))

    def test_estan_completos_con_sus_letras(self):
        disponibles = agente.letras_disponibles()
        for ficha in agente.catalogo():
            with self.subTest(ficha["nombre"]):
                codigo = "\n".join(agente.codigo_ejemplar(ficha["nombre"]).values())
                letras = set(re.findall(r"letras/([\w.-]+\.woff2)", codigo))
                self.assertTrue(letras)
                self.assertLessEqual(letras, disponibles.keys())
                self.assertTrue(all(ficha.get(c) for c in ("recorrido", "estructura", "sirve_para", "aprende", "firma")))

    def test_no_se_parecen_entre_ellos(self):
        todos = {e["nombre"]: agente._fragmentos_ejemplar(e["nombre"]) for e in agente.catalogo()}
        comunes = {f for f in set().union(*todos.values()) if sum(f in t for t in todos.values()) > 4}      # la pieza de PREGUNTAS va igual en seis: es una herramienta
        self.assertLess(len(comunes), 1600)
        for nombre, mios in todos.items():
            for otro, suyos in todos.items():
                if otro != nombre:
                    self.assertLess(len((mios & suyos) - comunes) / len(mios - comunes), 0.15, f"{nombre} y {otro}")

    def test_se_parte_sin_un_solo_trazo_que_imitar(self):
        for ficha in agente.catalogo():
            datos = agente.codigo_ejemplar(ficha["nombre"])["datos.js"]
            self.assertNotRegex(datos.replace('<path d="M0 300V60L300 210V300Z"', ""), r"<path|<polygon", ficha["nombre"])
            pedidos = set(agente._PIDE_DIBUJO.findall(agente._COMENTARIO.sub(" ", datos)))
            self.assertFalse(pedidos - agente.dibujos().keys(), ficha["nombre"])

    def test_todos_los_dibujos_son_svg_de_una_tinta(self):
        from xml.etree import ElementTree
        self.assertGreater(len(agente.dibujos()), 170)
        for nombre, dibujo in agente.dibujos().items():
            ElementTree.fromstring(f"<svg>{dibujo['svg']}</svg>")
            self.assertLessEqual(set(re.findall(r'(?:fill|stroke)="([^"]+)"', dibujo["svg"])), {"none", "currentColor", "var(--hueco)"}, nombre)
            self.assertTrue(dibujo["para"].split(), nombre)

    def test_de_lo_que_no_hay_dibujo_salen_sus_letras(self):
        datos = "const A = [{ nombre: 'Zona lumbar', dibujo: 'ZL' }, { nombre: 'Rodilla', dibujo: 'rodilla' }];"
        self.assertEqual(agente._dibujo_de_cada_cosa(datos), [("Rodilla", "rodilla")])
        codigo = agente.archivo_de_dibujos(agente.dibujos_que_nombra(datos)) + "process.stdout.write([dibujo('ZL'), dibujo('luna'), dibujo('rodilla')].map((d) => d.includes('>ZL</text>') ? 'letras' : d ? 'dibujo' : 'nada').join())"
        self.assertEqual(subprocess.run(["node", "-e", codigo], capture_output=True, text=True, encoding="utf-8").stdout, "letras,nada,dibujo")

    def test_cada_uno_trae_como_se_usa_y_solo_nombra_lo_que_tiene(self):
        for ficha in agente.catalogo():
            codigo = agente.codigo_ejemplar(ficha["nombre"])
            self.assertIn(["movil"], ficha["prueba"])
            for paso in ficha["prueba"]:
                for nombre in re.findall(r"#([\w-]+)", paso[1] if len(paso) > 1 and paso[0] != "rueda" else ""):
                    self.assertIn(f'id="{nombre}"', codigo["index.html"], ficha["nombre"])

    def test_vestirse_cambia_colores_letra_y_reparto_sin_tocar_el_original(self):
        for ficha in agente.catalogo():
            nombre, antes = ficha["nombre"], dict(agente.codigo_ejemplar(ficha["nombre"]))
            repartos = agente.repartos_de(nombre)
            self.assertEqual(len(repartos), 3, nombre)
            vistos = set()
            for reparto in repartos:
                puesto = agente.vestir(nombre, ("#c6e84a", "#4a1942"), ("fraunces", "gantari"), reparto)
                self.assertFalse([c for c in ficha["tintas"] if c in "".join(puesto.values()).lower()], nombre)
                self.assertIn("letras/fraunces-latin-", puesto["estilo.css"])
                self.assertNotRegex("".join(puesto.values()), r"@[\w-]+\.example")
                vistos.add(puesto["estilo.css"])
            self.assertEqual(len(vistos), 3, nombre)
            self.assertEqual(agente.codigo_ejemplar(nombre), antes, "la copia guardada es de todos los proyectos")

    def test_unos_colores_que_casi_no_se_leen_se_separan(self):
        def contraste(a, b):
            a, b = sorted((agente._luz(a), agente._luz(b)))
            return (b + 0.05) / (a + 0.05)
        for fondo, figura in (("#ff8a3d", "#e3b02f"), ("#5a2bbf", "#1f45d0"), ("#cdb8f2", "#a6efe0")):
            self.assertGreaterEqual(contraste(*agente.legibles(fondo, figura)), 4.9, (fondo, figura))
        self.assertEqual(agente.legibles("#bfe3f5", "#7a1f2b"), ("#bfe3f5", "#7a1f2b"), "los que ya se leen no se tocan")

    def test_la_memoria_aguanta_un_archivo_roto(self):
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "paginas.json"
            ruta.write_text("{roto", encoding="utf-8")
            memoria = agente.Memoria(ruta)
            self.assertEqual(memoria.paginas(), [])
            memoria.anotar(HUELLA, ["horno"], "a")
            self.assertEqual(json.loads(ruta.read_text(encoding="utf-8"))[0]["ejemplares"], ["horno"])


class PruebaDeAqui(ConCarpeta):
    """La página cobra en la moneda del equipo, y si la piden por WhatsApp no abre el correo."""

    def en(self, sitio, encargo=""):
        with patch.object(agente.locale, "getlocale", return_value=(sitio, "1252")):
            return agente.aqui(encargo)

    def test_la_moneda_y_el_prefijo_son_los_del_equipo(self):
        for sitio, espera in (("Spanish_Spain", ("EUR", "34")), ("es_MX", ("MXN", "52")), ("Spanish_Peru", ("PEN", "51")), (None, ("EUR", "34")), ("Klingon", ("EUR", "34"))):
            with self.subTest(sitio):
                self.assertEqual((self.en(sitio).moneda, self.en(sitio).prefijo), espera)
        self.assertEqual(self.en("es_MX", "el corte cuesta 12 €").moneda, "EUR", "manda lo que dice el encargo")
        self.assertIn("nunca «vosotros»", str(self.en("es_MX")))
        self.assertNotIn("vosotros", str(self.en("Spanish_Spain")))

    def test_el_telefono_lleva_el_prefijo_una_sola_vez(self):
        self.assertEqual([self.en("es_MX").telefono(t) for t in ("55 1234 5678", "+52 55 1234 5678", "52 55 1234 5678")], ["525512345678"] * 3)
        for sitio, dicho, espera in (("Spanish_Spain", "0034 600 123 456", "34600123456"), ("Spanish_Ecuador", "099 123 4567", "593991234567"),
                                     ("Spanish_Venezuela", "0414 123 4567", "584141234567"), ("Spanish_Argentina", "11 2345 6789", "5491123456789")):
            with self.subTest(dicho):
                self.assertEqual(self.en(sitio).telefono(dicho), espera)

    def test_un_bar_que_se_llama_soles_no_cobra_en_soles(self):
        self.assertEqual([self.en("es_MX", e).moneda for e in ("bar Los Tres Soles", "el menú son 20 soles")], ["MXN", "PEN"])

    def test_solo_va_por_whatsapp_si_lo_quiere(self):
        for encargo, espera in (("no quiero WhatsApp, que me llegue al correo", False), ("que me escriban por whatsapp", True), ("correo no, mejor whatsapp", True),
                                ("una web\nEL CUADERNO DEL PROYECTO\n- Idea mía: un botón de WhatsApp", False)):
            with self.subTest(encargo):
                self.assertEqual(agente._por_whatsapp(encargo), espera)

    def test_todas_las_paginas_mandan_el_pedido_por_whatsapp_si_se_pide(self):
        for ficha in agente.catalogo():
            with self.subTest(ficha["nombre"]):
                de_origen = agente.vestir(ficha["nombre"], ("#ffffff", "#111111"))
                if "mailto:" not in de_origen["guion.js"]:
                    continue
                pagina = agente.de_aqui(de_origen, self.en("es_MX"), whatsapp=True)
                self.assertIn("https://wa.me/${", pagina["guion.js"])
                self.assertNotRegex(pagina["guion.js"] + pagina["datos.js"], r"mailto:|\bCORREO\b|currency: 'EUR'")
                self.assertIn("const WHATSAPP = ''", pagina["datos.js"])
                with tempfile.TemporaryDirectory() as t:
                    guion = Path(t, "guion.js")
                    guion.write_text(pagina["guion.js"], encoding="utf-8")
                    prueba = subprocess.run([shutil.which("node"), "--check", str(guion)], capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(prueba.returncode, 0, prueba.stderr[:400])

    def test_el_numero_que_dio_no_se_pierde_aunque_el_modelo_lo_copie_mal(self):
        """El modelo escribió otras cifras; se quitaron por no ser las dichas y la página salió sin número."""
        mexico = self.en("es_MX")
        with tempfile.TemporaryDirectory() as t, patch.object(agente, "aqui", return_value=mexico):
            ag = agente.AgenteCodigo(Mock(), Path(t))
            ag.base, ag.encargo = "horno", "tienda de plantas, que me escriban por whatsapp al 55 1234 5678 o a lola@plantas.mx"
            bueno = ag._contacto()["WHATSAPP"]
            self.assertIn("5512345678", bueno)
            for escrito, sale in (("const WHATSAPP = '52551234999';", f"const WHATSAPP = '{bueno}';"), ("const WHATSAPP = '';", f"const WHATSAPP = '{bueno}';"),
                                  ("const WHATSAPP = '5512345678';", f"const WHATSAPP = '{bueno}';"), ("const CORREO = 'hola@tienda.com';", "const CORREO = 'lola@plantas.mx';"),
                                  ("const TELEFONO = '55 1234 5678';", "const TELEFONO = '55 1234 5678';")):
                with self.subTest(escrito):
                    self.assertEqual(ag._sin_senas("datos.js", escrito), sale)

    def test_un_mensaje_con_otro_dentro_llega_entero_a_whatsapp(self):
        """Se cortaba en la primera comilla invertida y dejaba el código roto."""
        guion = "location.href = `mailto:${CORREO}?subject=${encodeURIComponent(TEXTOS.asunto)}&body=${encodeURIComponent(lista + (nota && `\\n${nota}`))}`;"
        self.assertEqual(agente.de_aqui({"guion.js": guion}, self.en("es_MX"), whatsapp=True)["guion.js"],
                         "open(`https://wa.me/${WHATSAPP}?text=${encodeURIComponent(lista + (nota && `\\n${nota}`))}`, '_blank');")

    def test_sin_precios_no_queda_ninguno_en_ninguna_pagina(self):
        for ficha in agente.catalogo():
            with self.subTest(ficha["nombre"]):
                archivos = agente.codigo_ejemplar(ficha["nombre"])
                for nombre in {"datos.js", "partida.js"} & set(archivos):
                    datos = agente.quitar_precios(archivos[nombre])
                    self.assertNotRegex(datos, r"\bprecio: ['\"\d]|TARIFA = \[\d|\d ?€")
                    self.assertEqual([datos.count(a) - datos.count(c) for a, c in ("{}", "[]", "()")], [archivos[nombre].count(a) - archivos[nombre].count(c) for a, c in ("{}", "[]", "()")])
        self.assertEqual(agente.quitar_precios("const precio = (n) => `Un mes, ${n * 30} €`;"), "const precio = () => '';")

    def test_un_importe_o_un_rato_se_escribe_una_vez(self):
        """«$$ 45.000 (55 min min)», y un precio entre comillas que al sumar daba «4500025000»."""
        guion = "const dinero = (n) => n;"
        datos = "const P = [{ precio: 5, dice: 'a' }, { precio: '25000', dice: 'b' }, { precio: 7, dice:ana => 'c' }];\nconst T = { total: (p, t) => `$${p.toLocaleString('es-CO')} COP (${t} min)` };"
        self.assertEqual(agente.escrito_una_vez(agente.numeros_de_verdad(datos), guion).replace("'c'", "'c'"),
                         "const P = [{ precio: 5, dice: 'a' }, { precio: 25000, dice: 'b' }, { precio: 7, dice: 'c' }];\nconst T = { total: (p, t) => `${typeof p === 'number' ? dinero(p) : p} (${String(t).replace(/\\d$/, '$& min')})` };")
        for ficha in agente.catalogo():
            suyo = agente.codigo_ejemplar(ficha["nombre"])
            self.assertEqual(agente.escrito_una_vez(agente.numeros_de_verdad(suyo["datos.js"]), suyo["guion.js"]), suyo["datos.js"], ficha["nombre"])

    @unittest.skipUnless(shutil.which("node"), "sin Node")
    def test_en_domingo_se_reserva_para_el_lunes(self):
        """El modelo tocó «abierto» y un domingo por la tarde casi todos los turnos del lunes «ya habían pasado»."""
        for ficha in agente.catalogo():
            datos = agente.codigo_ejemplar(ficha["nombre"])["datos.js"]
            self.assertEqual(agente.cerrado_es_otro_dia(datos), datos, ficha["nombre"])
        bueno = agente.codigo_ejemplar("horno")["datos.js"]
        malo = bueno.replace("&& AHORA < HASTA;", "&& AHORA >= PUERTA && AHORA < HASTA;").replace("if (!abierto) return { clase", "if (!abierto && AHORA < PUERTA) return { clase")
        self.assertEqual(agente.cerrado_es_otro_dia(malo), bueno)
        for cuando, espera in (("2026-12-28T17:27", "espera,espera|mañana"), ("2026-12-29T05:00", "espera,espera|hoy")):      # el horno cierra los lunes
            for datos, bien in ((malo, False), (agente.cerrado_es_otro_dia(malo), True)):
                codigo = f"const Real = Date; Date = class extends Real {{ constructor(...a) {{ super(...(a.length ? a : ['{cuando}'])); }} }}; const dibujo = () => ''; {datos}\nconsole.log([COSAS[0], COSAS[1]].map((p) => estado(p).clase).join() + '|' + cuando)"
                sale = subprocess.run(["node", "-e", codigo], capture_output=True, text=True, encoding="utf-8")
                (self.assertEqual if bien else self.assertNotEqual)(sale.stdout.strip(), espera, sale.stderr[-300:])

    def test_se_dice_que_es_el_negocio_y_a_que_hora_se_reserva(self):
        for ficha in agente.catalogo():
            suyo = agente.codigo_ejemplar(ficha["nombre"])
            self.assertFalse([g for g in agente.defectos(suyo, "")[0] if "Quien entra" in g or "HORAS" in g], ficha["nombre"])
        parrilla = agente.codigo_ejemplar("parrilla")
        parrilla["index.html"] = parrilla["index.html"].replace("<title>", "<title>Cuarto Siete, salas de escape</title><title>", 1).replace("</title><title>", "</title><!--", 1).replace("</title>", "-->", 2).replace("-->", "</title>", 1)
        self.assertTrue([g for g in agente.defectos(parrilla, "")[0] if "«salas de escape» solo sale en la pestaña" in g])
        frase = agente.codigo_ejemplar("frase")
        self.assertFalse([g for g in agente.defectos(frase, "")[0] if "dos veces" in g])
        frase["datos.js"] = frase["datos.js"].replace("texto: 'ayer'", "texto: 'a las 10:00 AM'")
        self.assertTrue([g for g in agente.defectos(frase, "")[0] if "La hora se pide dos veces" in g], "la frase decía las 10:00 y debajo se elegían las 9:00")
        despiece = agente.codigo_ejemplar("despiece")
        self.assertTrue([g for g in agente.defectos(despiece, "una página para mi barbería, que reserven su turno")[0] if "HORAS" in g])

    @unittest.skipUnless(shutil.which("node"), "sin Node")
    def test_la_parrilla_cobra_lo_que_se_elige_o_el_dia(self):
        """Tres salas de escape elegidas costaban lo que una, y el correo no decía cuáles."""
        suyo = agente.codigo_ejemplar("parrilla")
        trozo = suyo["guion.js"][suyo["guion.js"].index("const POR_DIA"):suyo["guion.js"].index("const elegidas")]
        salas = "const TARIFA = [60, 110, 150]; const precio = (n) => (n ? `${['Una sala', 'Dos salas', 'Tres salas'][n - 1]}, ${dinero(TARIFA[n - 1])}` : 'Una sala…');"
        noches = suyo["datos.js"][suyo["datos.js"].index("const TARIFA"):suyo["datos.js"].index("// Lo que hay que preguntar")]
        for datos, espera in ((salas, "false|Una sala, 60 €|Tres salas, 150 €|5 salas, 230 €"), (noches, "true|Una noche, 38 €|Las tres noches, 84 €|"), ("const TARIFA = [60]; const precio = () => 'Una clase, 60 €';", "false|Una clase, 60 €|3 por 180 €|5 por 300 €")):
            with self.subTest(espera):
                sale = subprocess.run(["node", "-e", f"const dinero = (n) => `${{n}} €`; {datos}\n{trozo}\nconsole.log([POR_DIA, cuesta(1), cuesta(3), POR_DIA ? '' : cuesta(5)].join('|'))"], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(sale.stdout.strip(), espera, sale.stderr[-400:])

    def test_lo_que_quiza_falta_se_dice_en_una_frase(self):
        dicho = "He comprobado la página de la tienda y la portada con la tarjeta gráfica"
        self.assertEqual(agente._a_medias(["Quitar el chip que dice vx: no se ha quitado el chip que dice vx", "He comprobado la página de la tienda y la portada con la: no tiene los cambios"], dicho),
                         "Puede que haya quedado algo a medias: quitar el chip que dice vx. Mírelo y, si falta, dígamelo.")

    def test_un_boton_no_dice_whatsapp_si_abre_el_correo(self):
        self.assertEqual(agente.por_su_canal("Preparar mensaje de WhatsApp", False), "Preparar mensaje por correo")
        self.assertEqual(agente.por_su_canal("Enviar por WhatsApp", False), "Enviar por correo")
        self.assertEqual(agente.por_su_canal("Se abre tu correo con todo", True), "Se abre WhatsApp con todo")
        self.assertEqual(agente.por_su_canal("Curso de WhatsApp", False), "Curso de WhatsApp", "ahí no se manda nada")
        self.assertEqual(agente.por_su_canal("Deja tu correo electrónico", True), "Deja tu correo electrónico")

    def test_lo_ultimo_que_dijo_de_los_precios_es_lo_que_vale(self):
        for encargo, espera in (("que salga el precio\nmejor sin precios, que me cambian", True), ("sin precios\nbueno sí, pon el precio", False), ("no pongas los precios", True), ("una barbería", False),
                                ("no olvides poner los precios", False), ("no sé los precios, pon unos de ejemplo", False), ("fuera de temporada los precios bajan", False)):
            with self.subTest(encargo):
                self.assertEqual(agente._sin_precios(encargo), espera)

    def test_si_la_que_mejor_le_va_acaba_de_salir_se_ofrece_la_que_se_acerca(self):
        ag = self.agente(TERMINAR, memoria=agente.Memoria(self.base / "paginas.json"))
        ag.encargo, ag._preguntar = "una tienda de plantas", Mock(return_value="cajon, frase (justa)")
        with patch.object(agente.Memoria, "paginas", return_value=[{"ejemplares": ["cajon"]}]):
            ag._oferta()
            self.assertEqual(ag.ofrecidas, {"frase"})
        ag.le_van, ag._preguntar = None, Mock(return_value="cajon")        # solo esa le va: se repite, con otra ropa, antes que una absurda
        with patch.object(agente.Memoria, "paginas", return_value=[{"ejemplares": ["cajon"]}]):
            ag._oferta()
            self.assertEqual(ag.ofrecidas, {"cajon"})
        ag.le_van = None
        with patch.object(agente.Memoria, "paginas", return_value=[{"ejemplares": ["horno"]}]):
            ag._oferta()
            self.assertEqual(ag.ofrecidas, {"cajon"})


class PruebaTraje(ConCarpeta):
    """Lo que pone el sistema al partir: el modelo no lo elige ni lo escribe."""

    def partida(self, base="cajon", plan=PLAN, **opciones):
        ag = self.agente(plan + f'<accion nombre="partir">{base}</accion>', limites=agente.Limites(turnos=1), **opciones)
        ag.trabajar("Una página para mi barbería. El correo es hola@navaja.es")
        return ag

    def test_los_colores_del_plan_la_letra_y_el_correo_del_encargo(self):
        ag = self.partida(plan=PLAN.replace("</accion>", " Títulos en Big Shoulders Display y texto en Overpass.</accion>"))
        puesto = "\n".join(ag.taller.foto().values())
        self.assertIn("#c9e4f5", puesto)
        self.assertIn("#7a1f2b", puesto)
        self.assertEqual(ag.traje["letras"][0], "big-shoulders-display", "la primera que nombra el plan")
        self.assertIn("const CORREO = 'hola@navaja.es'", puesto)

    def test_dos_paginas_seguidas_no_llevan_ni_la_misma_letra_ni_el_mismo_reparto(self):
        memoria, trajes = agente.Memoria(self.base / "paginas.json"), []
        for i in range(3):
            self.carpeta = self.base / str(i)
            with patch.object(agente.Memoria, "en_descanso", return_value=set()):
                ag = self.partida(memoria=memoria)
            memoria.anotar(HUELLA, ["cajon"], str(i), ag.traje)
            trajes.append(ag.traje)
        self.assertEqual(len({t["letras"][0] for t in trajes}), 3)
        self.assertEqual(len({t["reparto"] for t in trajes}), 3)

    def test_los_dibujos_se_ponen_solos_y_uno_que_no_existe_se_dice(self):
        ag = self.partida()
        ag.taller.escribir("datos.js", "const COSAS = [];\nconst A = { dibujo: 'navaja' }, B = { corte: 'tijeras' }, C = { dibujo: 'tijera_grande' };")
        errores = ag._poner_dibujos()
        self.assertRegex(ag.taller.leer("dibujos.js"), r'"navaja": .*\n.*"tijeras": ')
        self.assertIn("No hay ningún dibujo «tijera_grande». Parecidos: tijeras", " ".join(errores))
        ag._ejecutar([agente.Accion("escribir", {"ruta": "dibujos.js"}, "roto")])
        self.assertIn('"navaja"', ag.taller.leer("dibujos.js"))

    def test_lo_que_nadie_ha_dicho_se_avisa(self):
        ag = self.partida()
        self.assertIn("precios", ag._de_ejemplo())
        ag.encargo += ". El corte vale 15 euros"
        self.assertIn("Hay precios que no me dijo", ag._de_ejemplo())
        ag.taller.escribir("datos.js", "const A = [{ nombre: 'Corte', precio: 15 }];")
        self.assertNotIn("precios", ag._de_ejemplo())
        ag.taller.escribir("datos.js", "const CORREO = '';")
        self.assertIn("Falta su correo", ag._de_ejemplo())
        ag.taller.escribir("datos.js", ag.taller.foto()["datos.js"] + "\nconst TELEFONO = '';\n")
        self.assertIn("Faltan su teléfono y su correo", ag._de_ejemplo())
        ag.taller.escribir("index.html", "<title>Barbería Central, cortes y barbas</title>")
        self.assertIn("«Barbería Central» es inventado", ag._de_ejemplo())
        ag.encargo += ", se llama Barbería Central"
        self.assertNotIn("inventado", ag._de_ejemplo())

    def test_lo_que_el_cuaderno_dice_que_falta_no_es_haberlo_dicho(self):
        ag = self.partida()
        ag.taller.escribir("datos.js", "const abre = (dia) => dia !== 0;\nconst A = [{ nombre: 'Tarta', precio: 45000 }];")
        ag.taller.escribir("index.html", "<title>Cafetería</title><p>Abrimos de lunes a viernes, de 9:00 a 14:00</p>")
        ag.encargo = ("Una cafetería\n\nEL CUADERNO DEL PROYECTO: Cafetería\n- Idea mía: un cartel de abierto, de 9 a 14 h.\n"
                      "- Falta: El horario exacto de apertura.\n- Falta: El precio de la tarta entera, en euros.")
        self.assertIn("Los precios y los horarios son de ejemplo", ag._de_ejemplo())
        for dicho, queda in (("abrimos de lunes a viernes de nueve a dos", "Los precios son"), ("la tarta cuesta 45 mil", "Los horarios son"), ("pon los precios y el horario", "Los precios y los horarios son")):
            with self.subTest(dicho):
                antes, ag.encargo = ag.encargo, f"{dicho}\n{ag.encargo}"
                self.assertIn(queda, ag._de_ejemplo())
                ag.encargo = antes

    def test_un_whatsapp_con_cifras_de_mas_o_de_menos_se_avisa(self):
        ag = self.partida()
        casa = agente.aqui("")
        for largo, avisa in ((casa.cifras, False), (casa.cifras - 1, True)):
            with self.subTest(largo):
                self.assertEqual("Compruebe el WhatsApp" in ag._numero_raro(f"const WHATSAPP = '{casa.prefijo}{'6' * largo}';"), avisa)
        self.assertEqual(ag._numero_raro("const WHATSAPP = '';"), "")

    def test_un_id_sin_comillas_tambien_es_un_id(self):
        codigo = dict(agente.codigo_ejemplar("mesa"))
        codigo["index.html"] = agente.re.sub(r'\bid="([\w-]+)"', r"ID=\1", codigo["index.html"])
        self.assertEqual(agente.mecanismo_roto("mesa", codigo), [])
        self.assertEqual(agente._ID.findall("const id = cosa; x.id = 'uno'; <p id=dos class=a>"), ["uno", "dos"])

    def test_lo_que_se_rellena_tiene_que_llegar_en_el_mensaje(self):
        for ficha in agente.catalogo():
            codigo = agente.codigo_ejemplar(ficha["nombre"])
            self.assertFalse([g for g in agente.defectos(codigo, "")[0] if "TEXTOS.mensaje" in g], ficha["nombre"])
        codigo = dict(agente.codigo_ejemplar("mesa"))
        codigo["datos.js"] = codigo["datos.js"].replace("soy ${nombre}. ", "")
        self.assertIn("«nombre» y TEXTOS.mensaje no lo dice", " ".join(agente.defectos(codigo, "")[0]))

    def test_las_tildes_se_ponen_solas_en_lo_que_se_lee_y_nada_mas(self):
        codigo = {"index.html": '<html lang="es"><body><p id="telefono" class="cafe">Alergenos: atencion, Cafe y ATENCION</p><script>const dia = 1 < 2, informacion = "a" > "b";</script></body></html>',
                  "datos.js": "const A = { dibujo: 'telefono', id: 'cafe', nombre: 'Informacion', dice: 'Llama por telefono a mas de un dia, a info@cafe.es', suma: 'Dia: ' + dia + '.', voz: (dia) => `Un dia: ${dia ? 'si' : 'no'}, ${dia}` };"}
        nuevos = agente.con_tildes(codigo, "Una tienda")
        self.assertIn('<p id="telefono" class="cafe">Alérgenos: atención, Café y ATENCIÓN</p><script>const dia = 1 < 2, informacion = "a" > "b";</script>', nuevos["index.html"])
        self.assertEqual(nuevos["datos.js"], "const A = { dibujo: 'telefono', id: 'cafe', nombre: 'Información', dice: 'Llama por teléfono a mas de un día, a info@cafe.es', suma: 'Día: ' + dia + '.', voz: (dia) => `Un dia: ${dia ? 'si' : 'no'}, ${dia}` };")
        self.assertIn("Cafe y", agente.con_tildes(codigo, "El bar Cafe Central")["index.html"], "su nombre se escribe como lo escribe ella")
        self.assertEqual(agente.con_tildes({"index.html": '<html lang="en"><p>A decision: the menu</p></html>'}, ""), {})
        for ficha in agente.catalogo():
            self.assertEqual(agente.con_tildes(agente.codigo_ejemplar(ficha["nombre"]), ""), {}, ficha["nombre"])

    def test_el_resumen_habla_de_la_pagina_y_no_del_arreglo(self):
        ag = self.partida()
        ag.plan = "La página es la carta de una cafetería que se toca.\nMás cosas."
        self.assertEqual(ag._para_la_persona("He activado el selector de personas en la mesa y configurado la cafetería."), "La página es la carta de una cafetería que se toca.")
        self.assertEqual(ag._para_la_persona("He ocultado el botón. Se toca una tarta y se encarga."), "Se toca una tarta y se encarga.")


class PruebaLoQueNoDijo(unittest.TestCase):
    PAGINA = "const S = [{ n: 'Corte', precio: 12 }, { n: 'Barba', precio: 8 }];\nconst abre = (d, h) => h >= 9 && h < 18; // de 9:00 a 18:00"

    def test_lo_que_dijo_de_cualquier_manera_no_se_llama_inventado(self):
        horario = "Abrimos de 9 a 6. "
        for dicho in ("El corte 12 y la barba 8", "el corte a 12, la barba a 8", "el corte cuesta doce euros y la barba ocho", "Precios:\n- corte 12\n- barba 8", "Precios. Corte 12, barba 8", "corte S/ 12, barba S/ 8",
                      "USD 12 el corte y 8 la barba", "corte 12 EUR, barba 8 EUR", "12 colones el corte, 8 la barba"):
            with self.subTest(dicho):
                self.assertEqual(agente.inventadas(self.PAGINA, horario + dicho), {})
        for dicho in ("de nueve a seis", "lunes a viernes de nueve a seis", "de 9 a.m. a 6 p.m.", "de 9 de la mañana a 6 de la tarde", "9-18", "Horario:\nlunes a viernes, 9 a 18", "de lun. a vie. de nueve a seis",
                      "a partir de las 9 y hasta las 6", "trabajamos de 9 hasta las 6", "desde las 9:00 hasta las 18:00"):
            with self.subTest(dicho):
                self.assertEqual(agente.inventadas(self.PAGINA, "Corte 12 y barba 8. " + dicho), {})

    def test_lo_que_no_dijo_si(self):
        self.assertEqual(agente.inventadas(self.PAGINA, "Una página para mi barbería"), {"precios": "Los", "horarios": "Los"})
        self.assertEqual(agente.inventadas(self.PAGINA, "Corte 12, barba 8"), {"horarios": "Los"}, "un precio no es una hora")
        self.assertEqual(agente.inventadas(self.PAGINA, "abrimos de 9 a 18"), {"precios": "Los"})
        self.assertEqual(agente.inventadas("precio: 12 precio: 20 precio: 30 precio: 45", "el corte a 12"), {"precios": "Algunos"})
        self.assertEqual(agente.inventadas("precio: 12000 precio: 4500", "corte 12 mil y barba 4.500"), {})
        self.assertEqual(agente._cifras_dichas("treinta y cinco mil"), {30.0, 5.0, 35.0, 35000.0} & agente._cifras_dichas("treinta y cinco mil") | {30.0, 5.0, 35000.0})

    def test_el_telefono_donde_llevan_ocho_cifras(self):
        self.assertEqual(agente.telefono_dicho("Abrimos el 26-12-2026 de 10-14 y 16-20", 8), "")
        self.assertEqual(agente.telefono_dicho("Abrimos el 26-12-2026. Mi whatsapp es 8888 1234", 8), "8888 1234")
        self.assertEqual(agente.telefono_dicho("El número es el 612 34 56 78", 9), "612 34 56 78")

    def test_lo_que_pidio_poder_hacer_y_no_esta(self):
        vacia = {"index.html": "<head><meta content='Un regalo'></head><body>Plantas</body>", "datos.js": "// { si: 'Es para regalar' }\nconst X = 1;"}
        for dicho, faltan in (("Una web para mi floristería, y que se pueda regalar", ["regalar"]), ("que se pueda regalar\n- lo de regalar mejor no", []), ("Una tienda de regalos", []),
                              ("que la gente pueda ver las plantas y reservar", ["reservar"]), ("pizzería con reparto a domicilio", ["llevarlo a domicilio"]), ("no llevamos nada a domicilio", []),
                              ("Tienda\n\nEL CUADERNO DEL PROYECTO: X\n- Idea mía: que se pueda regalar", [])):
            with self.subTest(dicho):
                self.assertEqual(agente.lo_que_no_hace(dicho, vacia), faltan)
        self.assertEqual(agente.lo_que_no_hace("que se pueda regalar", {**vacia, "datos.js": "const PREGUNTAS = [{ si: 'Es para regalar', pide: ['Para quién es'] }];"}), [])

    def test_tres_cosas_con_los_mismos_colores_se_notan(self):
        datos = agente.codigo_ejemplar("cajon")["datos.js"]
        iguales = agente.re.sub(r"tintas: \[[^\]]*\]", "tintas: ['#8fd0f5', '#e3f1fd', '#5a2a13']", datos)
        self.assertIn("llevan el mismo «tintas»", agente.todos_iguales("cajon", {"datos.js": iguales}))
        cosas = lambda *nombres, resto="": {"datos.js": "const COSAS = [\n" + "".join(f"  {{ nombre: {n}, titulo: 'Tomo {i}'{resto} }},\n" for i, n in enumerate(nombres)) + "];\n"}
        for nombres in (("'Monstera'", "'Potos'", "'Monstera'", "'Potos'"), ('"Monstera"', "`Monstera`", "'monstera '")):
            self.assertIn("se repite 'Monstera'", agente.todos_iguales("cajon", cosas(*nombres)), nombres)
        self.assertEqual(agente.todos_iguales("cajon", cosas("'Héctor Lavoe'", "'Héctor Lavoe'", "'Celia Cruz'")), "", "dos discos del mismo artista no son un descuido")
        self.assertEqual(agente.todos_iguales("descenso", {"datos.js": cosas("'A'", "'B'", "'C'", resto=", dura: 'una hora y media', vende: []")["datos.js"].replace("COSAS", "PARADAS")}), "")
        for e in agente.catalogo():
            self.assertEqual(agente.todos_iguales(e["nombre"], agente.codigo_ejemplar(e["nombre"])), "", e["nombre"])

    def test_lo_que_pidio_poder_hacer_dicho_de_otras_maneras(self):
        pagina = {"index.html": "<body><h1>Flores para regalar</h1><p>Dirección: calle del Sol, 4. Raciones para compartir.</p></body>", "datos.js": "const X = 1;"}
        for dicho, faltan in {
            "que mis clientes puedan coger cita": ["reservar"], "con reservas online": ["reservar"], "que la gente se apunte": ["apuntarse"], "hacemos domicilios": ["llevarlo a domicilio"],
            "un botón para imprimir": ["imprimirlo"], "que se puedan imprimir las recetas": ["imprimirlo"], "que se descargue la carta": ["descargarlo"], "botón de compartir": ["compartirlo"],
            "que se puedan regalar los ramos": ["regalar"], "pizzas a domicilio, los lunes no": ["llevarlo a domicilio"], "no cobramos el envío a domicilio": ["llevarlo a domicilio"],
            "que se pueda reservar, pero no quiero pagos": ["reservar"], "que se pueda reservar\n- no se puede reservar los lunes": ["reservar"], "que se pueda reservar y quita las fotos": ["reservar"],
            "que se pueda compartir\n- no me has puesto lo de compartir": ["compartirlo"], "no quiero que tengan que llamar para reservar, que se pueda reservar en la web": ["reservar"],
            "que puedan pedir hora": ["reservar"], "reservas online": ["reservar"], "que la gente busque el libro por autor": ["buscar"], "un enlace para descargar la carta": ["descargarlo"], "que se pueda compartir en facebook": ["compartirlo"],
            "que se pueda reservar\n- en agosto no hay reservas": ["reservar"], "que se pueda reservar\n- no quites lo de reservar": ["reservar"], "que se pueda reservar\n- quita lo de reservar\n- vuelve a poner las reservas": ["reservar"],
            "pizzas a domicilio, no hacemos envíos a domicilio fuera del pueblo": ["llevarlo a domicilio"], "a domicilio no trabajamos": [], "no tenemos reparto a domicilio": [], "pizzas a domicilio\n- ya no repartimos": [],
            "que se pueda reservar\n- quítame lo de reservar": [], "que se pueda reservar\n- lo de reservar lo dejamos": [], "que se pueda reservar\n- lo de reservar no me hace falta": [], "que tenga buscador\n- el buscador quitalo": [],
            "que se pueda reservar\n- las reservas las cojo yo por teléfono": [], "que se pueda reservar\n- borra lo de reservar": [], "que se pueda reservar\n- mejor que llamen en vez de reservar": [],
            "pizzas a domicilio\n- solo para recoger en el local": [], "que nos puedan buscar en Google": [], "que los camiones puedan descargar en la puerta": [], "piso donde se puede compartir la cocina": [],
        }.items():
            with self.subTest(dicho):
                self.assertEqual(agente.lo_que_no_hace(dicho, pagina), faltan)
        for dicho, esta in (("que se puedan regalar", "<button><svg></svg> Es un regalo</button>"), ("a domicilio", "<label>Dirección <input></label>"), ("un buscador", "<input type='search'>"),
                            ("que se pueda compartir la carta", "<button>Copiar el enlace</button>"), ("a domicilio", "<label>¿Dónde te la llevamos? <input></label>")):
            self.assertEqual(agente.lo_que_no_hace(dicho, {"index.html": esta}), [], esta)

    def test_lo_que_dice_de_su_telefono_manda_este_donde_este(self):
        for dicho, sale in {
            "Mi móvil es 611223344. No lo pongas.": "", "Mi móvil es 611223344\n- al final no quiero que salga mi móvil": "", "No quiero que aparezca mi móvil, que es el 611223344": "", "whatsapp 611223344\n- mejor sin teléfono": "",
            "mi numero es 611223344\n- ay perdona, 611223345": "611223345", "mi whatsapp es 611223344\n- en vez del 611223344 pon el 611223345": "611223345", "whatsapp 611223344\n- es 622334455, que antes te lo dije mal": "622334455",
            "si hay dudas llámame a mí al 611223344 pero en la página pon el 922334455": "922334455", "El teléfono de mi gestor es 611223344, no lo pongas. El mío es 622334455": "622334455",
            "Teléfono 922334455, no pongas precios": "922334455", "Teléfono 922334455 (no usamos whatsapp)": "922334455", "Tel. No. 922334455": "922334455", "whatsapp 611223344, si no contesto llamad al 922334455": "611223344",
            "móvil 611223344 y fijo 922334455\n- el móvil no lo pongas, solo el fijo": "922334455", "móvil 611223344, correo ana@x.es, el telefono no lo pongas": "", "Ana 611223344 y Luisa 622334455, el de Luisa no": "611223344",
            "mi teléfono es 611223344 pero no lo subas todavia": "", "mi teléfono es 611223344, que quede entre nosotros": "", "teléfono 611223344\n- olvidate del telefono": "", "teléfono 611223344\n- el telefono fuera": "",
            "teléfono 611223344, correo ana@x.es\n- perdón, el teléfono es 622334455": "622334455", "teléfono 611223344\n- el telefono es 622334455": "622334455", "teléfono 611223344\n- no quites el telefono": "611223344",
            "teléfono 611223344, no lo pongas muy grande": "611223344", "teléfono 611223344. No me llaméis por la noche": "611223344", "whatsapp 611223344\n- quita el whatsapp\n- vuelve a poner el whatsapp": "611223344",
            "whatsapp 611223344\n- cámbialo por 622334455\n- no, deja el primero": "611223344", "no pongas mi teléfono 611223344\n- bueno va, pon el teléfono": "611223344",
            "Hacen su pedido al 611223344": "611223344", "Reservas y Bizum en el 611223344": "611223344", "para hacerse socio el 611223344": "611223344", "El menú cuesta 12 euros. 611223344": "611223344",
            "nº col. 281234567, fisioterapeuta": "", "tarjeta profesional 281234567": "", "cuenta de ahorros a nombre de Rosa 281234567": "", "tengo 281234567 seguidores": "",
        }.items():
            with self.subTest(dicho):
                self.assertEqual(agente.telefono_dicho(dicho, 9, "34"), sale)
        cuaderno = "mi móvil es 611223344 pero no lo pongas\n\nEL CUADERNO DEL PROYECTO: Web\n- Su móvil es 611223344, no se publica."
        self.assertEqual(agente.telefono_dicho(cuaderno, 9, "34"), "", "el cuaderno no resucita lo que ella retiró")

    def test_lo_que_falta_se_lee_del_cuaderno_como_lo_apunte(self):
        falta = lambda apuntes, dicho="una web": agente._lo_que_falta(f"{dicho}\n\nEL CUADERNO DEL PROYECTO: Web\n{apuntes}")
        self.assertEqual(falta("- **Falta:** el logo.\n- Falta: la dirección, para que sepan llegar."), ["el logo", "la dirección"])
        self.assertEqual(falta("- Falta:\n  - el logo\n  - si abren festivos (¿todos?)\n- Tiene dos sillones."), ["el logo", "si abren festivos"])
        self.assertEqual(falta("- Falta:\n- Tiene dos sillones."), [], "«Falta:» vacío no se lleva el renglón siguiente")
        self.assertEqual(falta("- Falta: la dirección.", "una web, estamos en la calle Mayor"), [], "lo dijo después")
        self.assertEqual(falta("- Falta: la dirección.", "una web, estamos en Pereira"), ["la dirección"], "la ciudad no es la dirección")
        self.assertEqual(falta("- Falta: dirección, fotos y colores.", "una web verde"), ["dirección", "fotos"])
        self.assertEqual(falta("- Falta: no dijo cuántos cupos hay.\n- Falta: confirmar si abre festivos.\n- Falta: PayPal o Nequi.\n- Falta: el dominio.\n- Falta: N/A"), ["cuántos cupos hay", "si abre festivos", "su PayPal o Nequi"])

    def test_lo_que_pidan_le_llega_a_alguien(self):
        with patch.object(agente, "aqui", return_value=agente.Aqui("CO", "COP", "pesos", "57", 10)), tempfile.TemporaryDirectory() as carpeta:
            uno = agente.AgenteCodigo(Mock(), Path(carpeta))
            uno.base = "cajon"
            for dicho, movil in (("No tengo correo, mi teléfono es 300 123 45 67", "300 123 45 67"), ("Mi fijo es el 604 444 55 66", ""), ("Teléfono 300 123 45 67, correo ana@x.co", ""), ("Teléfono 604 444 55 66", "")):
                uno.encargo = dicho
                self.assertEqual(uno._solo_un_movil(), movil, dicho)
            uno.encargo = "Una web para mi peluqueria martha lucia. No quiero que salga mi correo"
            uno.taller.escribir("datos.js", "const CORREO = '';")
            uno.taller.escribir("index.html", "<title>Peluquería Martha Lucía</title>")
            self.assertIn("no le llega a nadie", uno._de_ejemplo())
            self.assertNotIn("inventado", uno._de_ejemplo(), "lo escribió sin tildes")
            uno.encargo = "Una web para mi peluqueria. Teléfono 604 444 55 6, correo ana@x.co"
            uno.taller.escribir("datos.js", "const CORREO = 'ana@x.co';\nconst TELEFONO = '604 444 55 6';")
            self.assertIn("tiene 9 cifras", uno._de_ejemplo())
            self.assertIn("«Peluquería Martha Lucía» es inventado", uno._de_ejemplo())
        for dicho, correo in (("el correo es hola arroba hojaverde punto co", "hola@hojaverde.co"), ("Ana punto Ruiz arroba gmail punto com, gracias", "ana.ruiz@gmail.com")):
            self.assertIn(correo, agente._dictados(dicho))
        self.assertEqual(agente._dictados("Punto y arroba, tienda de letras"), "Punto y arroba, tienda de letras")

    def test_el_dato_que_retiro_no_sale_ni_escrito_en_un_texto(self):
        with patch.object(agente, "aqui", return_value=agente.Aqui("ES", "EUR", "euros", "34", 9)):
            graves, _ = agente.defectos({"index.html": "<p>Llámanos al 611 22 33 44</p>"}, "mi móvil es 611223344 pero no lo pongas")
            self.assertTrue(any("611223344" in g and "no saliera" in g for g in graves), graves)
            self.assertEqual(agente.defectos({"index.html": "<p>Llámanos al 611 22 33 44</p>"}, "mi móvil es 611223344")[0], [])
            for dicho, correo in (("escríbeme a ana@x.es, no pongas mi correo", ""), ("mi correo es ana@x.es, perdón, anita@x.es", "anita@x.es")):
                leido = agente.contactos_de(dicho, 9, "34")
                self.assertEqual(agente._el_mejor(leido.dados, correo=True), correo)
            with tempfile.TemporaryDirectory() as carpeta:
                uno = agente.AgenteCodigo(Mock(), Path(carpeta))
                uno.base, uno.encargo = "cajon", "mi móvil es 611223344 pero no lo pongas, y no quiero poner correo"
                self.assertEqual(uno._sin_senas("index.html", "<h1>Hola</h1>\n<p>Estamos cerca. Llámanos al 611 22 33 44.</p>\n<a href='tel:611223344'>Llamar</a>\n<p>Ven</p>"), "<h1>Hola</h1>\n<p>Estamos cerca.</p>\n<p>Ven</p>", "se va la frase y el botón, no el número suelto")
                self.assertEqual(uno._sin_senas("datos.js", "const TELEFONO = 611223344;\nconst T = { a: 'Llama al 611223344' };\n"), "const TELEFONO = '';\nconst T = { a: '' };\n")
                self.assertIn("No sale ningún teléfono ni correo", uno._que_contacto_sale(""))
                self.assertTrue(uno._quito_su_numero() and uno._quito_su_numero("@"), "ni se le vuelve a pedir")
                uno.encargo = "whatsapp 611223344\n- perdón, 622334455"
                self.assertIn("sale 622334455: si no era así", uno._que_contacto_sale("const TELEFONO = '622334455'"))
                uno.encargo = "whatsapp 611223344, una peluquería"
                self.assertEqual(uno._que_contacto_sale("const TELEFONO = '611223344'"), "", "si no hay duda, no se le molesta")
        self.assertEqual(agente.Aqui("AR", "ARS", "pesos", "549", 10).telefono("0351 15 555 6666"), "5493515556666")

    def test_precios_y_horas_con_moneda_y_sin_tildes(self):
        for visto, dicho in (("precio: 8500", "el corte a ocho quinientos"), ("precio: 1.5", "a 1€50 el café"), ("precio: 13.5", "el menú a 13'5"), ("precio: 0.6", "la barra 60 cts"), ("precio: 31000", "treinta y un mil"), ("precio: 800", "un piso 800 al mes"),
                             ("precio: 12 precio: 15", "abrimos de 9 a 6 y los cortes van de 12 a 15"), ("de 0:00 a 23:59", "no cierro nunca"), ("a las 10:00, 12:00 y 17:00", "visitas a las diez, doce y cinco"),
                             ("precio: 1.2", "el café un euro veinte"), ("precio: 12.5", "corte 12 euros y cincuenta céntimos"), ("precio: 1", "a euro la barra"), ("precio: 26", "veintiseis euros"), ("precio: 18500", "dieciocho quinientos"),
                             ("precio: 1200000", "un millón doscientos mil"), ("precio: 25000", "el especial a veinticinco"), ("precio: 35", "35 mes"), ("de 9:00 a 14:00 y de 17:00 a 20:00", "de 9 a 14 y de 17 a 20 horas"),
                             ("de 9:00 a 19:00", "entre nueve y siete"), ("de 0:00 a 23:59", "24 hs"), ("9:00 am a 1:00 pm y 3:00 pm a 7:00 pm", "de 9 a 13 y de 15 a 19"), ("if (hace < 30) return 1;", "abrimos de 8 a 15")):
            with self.subTest(dicho):
                self.assertEqual(agente.inventadas(visto, dicho), {})
        for visto, cosa in (("Corte $15.000 y barba $8.000", "precios"), ("'12 euros'", "precios"), ("abrimos de 9 a 18", "horarios"), ("de 9 a.m. a 6 p.m.", "horarios")):
            self.assertEqual(agente.inventadas(visto, "una peluquería"), {cosa: "Los"}, visto)

    def test_un_nombre_que_sigue_definido_de_otra_manera_no_esta_perdido(self):
        guion = "document.querySelector('#cesta').append(total); // antes #menu"
        for antes, ahora, perdido in (('<b id="cesta"></b>', "<b id=cesta></b>", False), ("<b id=cesta></b>", "<b></b>", True), ('<b id="menu"></b>', "<b></b>", False)):
            self.assertEqual(bool(agente.perdidos({"index.html": (antes, ahora)}, {"index.html": ahora, "guion.js": guion})), perdido, antes + ahora)
        for ahora, perdido in (("const { total } = datos;", False), ("let a, total;", False), ("window.total = 1;", False), ("const suma = 1;", True)):
            self.assertEqual(bool(agente.perdidos({"datos.js": ("const total = 1;", ahora)}, {"datos.js": ahora, "guion.js": guion, "index.html": "<p>El total es</p>"})), perdido, ahora)

    def test_por_dos_frases_sueltas_no_se_vuelve_a_escribir_el_archivo(self):
        with tempfile.TemporaryDirectory() as carpeta:
            uno = agente.AgenteCodigo(Mock(), Path(carpeta))
            uno.encargo, uno.tipo, uno.plan, uno.base = "Una tienda de plantas", "web", "x", "frase"
            uno.taller.escribir("index.html", "<title>Plantas</title><p>Tres plantas para casa.</p>")
            uno.taller.escribir("estilo.css", "body { margin: 0; }")
            uno.taller.escribir("datos.js", "const TEXTOS = {\n  nombre: '¿Cómo se llama?',\n  avisar: 'Avisar de que voy',\n  pedir: 'Pedir la planta',\n};\n")
            toca = uno._siguiente(uno.taller.foto())
        self.assertIn("En datos.js, con «editar»:", toca)
        self.assertIn("  avisar: 'Avisar de que voy',", toca)
        self.assertNotIn("¿Cómo se llama?", toca, "eso lo pregunta cualquiera")
        self.assertNotIn("Pedir la planta", toca)

    def test_una_clave_vale_escrita_de_cualquier_manera(self):
        suyo = agente.codigo_ejemplar("cajon")
        textos = agente._declaracion(suyo["datos.js"], "TEXTOS", None)
        clave = agente.re.search(r"^  (\w+): '", textos, agente.re.M)[1]
        for nuevo in (textos.replace(f"  {clave}:", f'  "{clave}":'), textos.replace(f"  {clave}:", f"  /* botón */ {clave}:")):
            self.assertEqual(agente.reponer_textos(suyo["datos.js"], suyo["datos.js"].replace(textos, nuevo), suyo["guion.js"])[1], [])
        sin = agente.re.sub(rf"^  {clave}: .*\n", "", textos, flags=agente.re.M) + " // usa ${precio}"
        ahora, repuestos = agente.reponer_textos(suyo["datos.js"], suyo["datos.js"].replace(textos, sin), suyo["guion.js"])
        self.assertEqual(repuestos, [f"TEXTOS.{clave}"])
        self.assertIn("}; // usa ${precio}", ahora)
        self.assertEqual(agente.perdidos({"a.py": ("f(id=cesta)", "f()")}, {"a.py": "f()", "b.py": "x = 'cesta'"}), [], "«id=cesta» en un programa no es un id de página")

    def test_los_comentarios_de_datos_no_son_campos_obligatorios(self):
        suyo = agente.codigo_ejemplar("cajon")
        sin = agente._COMENTARIO.sub("", suyo["datos.js"])
        self.assertEqual(agente.mecanismo_roto("cajon", {**suyo, "datos.js": sin}), [])

    def test_si_el_navegador_no_arranca_la_pagina_no_tiene_la_culpa(self):
        """Con el equipo hasta arriba, Electron no llegó a arrancar y al modelo se le pidió buscar un bucle que no existía."""
        for guion, sale in (("import time; time.sleep(9)", {"averia": "el navegador de pruebas no arranca"}),
                            ("import sys, time; open(sys.argv[2] + '.abierto', 'w').close(); time.sleep(9)", {"averia": "el navegador de pruebas se quedó sin turno"}),
                            ("import sys; open(sys.argv[2] + '.abierto', 'w').close()\nwhile True: pass", {"ok": False, "errores": ["La página se queda colgada y no responde en 2 segundos. Busca un bucle sin fin."]}),
                            ("import sys, time; open(sys.argv[2] + '.abierto', 'w').close(); open(sys.argv[2], 'w').write('{\"ok\": true}'); time.sleep(9)", {"ok": True}),
                            ("import sys; open(sys.argv[2], 'w').write('{\"ok\": true}')", {"ok": True}), ("pass", {"averia": "el navegador no dejó ningún resultado"})):
            with self.subTest(guion), tempfile.TemporaryDirectory() as t:
                falso = Path(t, "guion.py")
                falso.write_text(guion, encoding="utf-8")
                with patch.object(agente.revisor_visual, "ELECTRON_BIN", sys.executable), patch.object(agente.NavegadorElectron, "GUION", falso):
                    self.assertEqual(agente.NavegadorElectron(segundos=2, arranque=1.2).abrir(Path(t), "index.html", []), sale)

    def test_todo_lo_que_hace_un_pedido_sabe_preguntar_algo_mas(self):
        for nombre in ("cajon", "horno", "despiece", "mesa", "parrilla", "frase"):
            suyo = agente.codigo_ejemplar(nombre)
            with self.subTest(nombre):
                self.assertIn("const PREGUNTAS = [];", suyo["datos.js"])
                self.assertIn("contestado()", suyo["guion.js"])
                self.assertIn(".preguntas", suyo["estilo.css"])

    def test_un_nit_una_cuenta_o_una_fecha_no_se_publican_como_telefono(self):
        for dicho, cifras, prefijo, es in (
                ("La tienda se llama Don Pepe, NIT 900.123.456-7, whatsapp 3001234567", 10, "57", "3001234567"), ("NIT 900.123.456-7. Contacto: 3001234567", 10, "57", "3001234567"),
                ("Se llama Don Pepe. NIT 900123456-7", 10, "57", ""), ("cuenta 123456789012, atendemos al 3001234567", 10, "57", "3001234567"), ("mi número de cuenta es 04512345678", 10, "57", ""),
                ("abierto 2024-12-24 10 horas", 10, "57", ""), ("IBAN: ES91 2100 0418 4502 0005 1332", 9, "34", ""), ("se llama Soda Tica, abierta desde el 12.05.1998", 8, "506", ""),
                ("cel (300) 123 4567", 10, "57", "(300) 123 4567"), ("+57 (300) 123-4567", 10, "57", "+57 (300) 123-4567"), ("Cerrajería, 612345678, abrimos 24 horas", 9, "34", "612345678"),
                ("escríbeme al 34 612 34 56 78", 9, "34", "34 612 34 56 78"), ("whatsapp 600 123 4567", 9, "34", "600 123 4567")):
            with self.subTest(dicho):
                self.assertEqual(agente.telefono_dicho(dicho, cifras, prefijo), es)

    def test_los_precios_como_se_dicen_hablando(self):
        for dicho, precio in (("el corte a mil quinientos", 1500), ("doce mil quinientos", 12500), ("el corte 12 mil quinientos", 12500), ("corte 12 000", 12000), ("el café a uno con cincuenta", 1.5), ("a euro y medio", 1.5),
                              ("5 lucas", 5000), ("una luca", 1000), ("el café cuatro cincuenta", 4.5), ("las pizzas van de 8 a 12", 8), ("treinta y cinco mil", 35000), ("ciento veinte la sesión", 120)):
            with self.subTest(dicho):
                self.assertEqual(agente.inventadas(f"precio: {precio}", dicho), {})

    def test_un_numero_cualquiera_no_tapa_un_precio_inventado(self):
        for dicho, precios in (("Bar desde 1998, calle Mayor 19", (19, 98)), ("Somos 4", (4,)), ("en la calle 12 número 15", (12, 15)), ("20 años de experiencia, 10 empleados y 30 mesas", (10, 20, 30)), ("abrimos de 9 a 6", (9, 6))):
            with self.subTest(dicho):
                self.assertEqual(agente.inventadas(" ".join(f"precio: {p}" for p in precios), dicho), {"precios": "Los"})
        self.assertEqual(agente.inventadas("de 10:00 a 20:00", "los sábados tenemos 10 mesas y 8 camareros"), {"horarios": "Los"})
        for horario, dicho in (("de 00:00 a 23:59", "abierto las 24 horas"), ("de 9:30 a 14:00 y de 17:00 a 20:00", "de nueve y media a dos y de cinco a ocho"), ("de 13:00 a 16:00", "abrimos de la una a las cuatro")):
            self.assertEqual(agente.inventadas(horario, dicho), {}, dicho)

    def test_si_corrige_o_retira_su_numero_sale_el_bueno(self):
        for dicho, es in (("Mi whatsapp es 611 11 11 11. Perdón, ahora es el 622 22 22 22","622 22 22 22"),("Mi whatsapp es 611111111\n- no es el 611111111, es el 622222222","622222222"),
                ("Mi móvil es 611111111 pero no lo pongas","") ,("No pongas mi móvil 611111111, pon el 622222222","622222222"),("mi whatsapp es el 611111111, el fijo es 912345678","611111111"),
                ("teléfono 912345678 y whatsapp 611111111","611111111"),("whatsapp 611111111. Antes era el 622222222","611111111"),("Mi whatsapp es 611111111\n- mejor el 622222222","622222222"),
                ("Fisioterapia, número de colegiado 281234567",""),("licencia 123456789, tel 612345678","612345678"),("pedidos al teléfono 612345678","612345678"),("reservas 612345678","612345678"),
                ("whatsapp 612 34 56 78 y abrimos de 10 a 14","612 34 56 78"),("mi teléfono es 612 34 56 78, no 611 11 11 11","612 34 56 78"),("reservas 14 15 21 22 23",""),("número de registro 123456789",""),
                ("whatsapp 612 34 56 78 10 euros el corte","612 34 56 78"),("no tengo web, mi número es 612345678","612345678"),("No es el 611111111, es el 622222222","622222222"),("llámame al 612345678, no al correo","612345678"),
                ("whatsapp 611111111, el fijo era 912345678, perdón, 913333333","611111111"),("mi whatsapp es 611111111\n- pon el 622222222, no el 611111111","622222222"),("no pongas mi móvil 611111111\n- bueno, sí, pon mi whatsapp 611111111","611111111"),
                ("mi whatsapp: 612345678 (el personal es 699999999, no lo pongas)","612345678")):
            with self.subTest(dicho):
                self.assertEqual(agente.telefono_dicho(dicho, 9, "34"), es)

    def test_el_modelo_no_puede_publicar_el_numero_que_ella_corrigio(self):
        espana = agente.Aqui("ES", "EUR", "euros", "34", 9)
        with tempfile.TemporaryDirectory() as t, patch.object(agente, "aqui", return_value=espana):
            ag = agente.AgenteCodigo(Mock(), Path(t))
            ag.base = "cajon"
            for dicho, copia, sale in (("whatsapp 611111111. Perdón, ahora es el 622222222", "34611111111", "34622222222"), ("mi móvil es 611111111 pero no lo pongas", "34611111111", ""),
                                       ("whatsapp 611111111\n- también atendemos por whatsapp en el 622222222", "611111111", "34611111111")):
                with self.subTest(dicho):
                    ag.encargo = dicho
                    self.assertEqual(ag._sin_senas("datos.js", f"const WHATSAPP = '{copia}';"), f"const WHATSAPP = '{sale}';")

    def test_precios_y_horas_dichos_de_formas_raras(self):
        for precio, dicho in (("12.50","corte 12'50"),("12.50","corte 12,50€"),("700","setecientos euros la mesa"),("650","seiscientos cincuenta euros"),("2000000","2 millones de pesos"),("1500000","un millón y medio"),("0.50","50 céntimos"),("0.90","noventa céntimos"),
                ("15.99","quince noventa y nueve"),("1.20","uno veinte"),("1950","una mesa 1950 euros"),("2000","desde 2000 pesos"),("300","alquilo el local 300 euros"),("45","limpieza de piso 45 euros"),("80","la plaza 80 euros"),("1950","la mesa desde 1950 euros"),("35000","treinta y cinco mil"),("4.20","la hogaza 4,20.")):
            with self.subTest(dicho):
                self.assertEqual(agente.inventadas(f"precio: {precio}", dicho), {})
        for precio, dicho in (("19","calle Mayor 19"),("98","desde 1998"),("4","somos 4"),("80","plaza Mayor 80"),("2019","abrimos en 2019")):
            with self.subTest(dicho):
                self.assertEqual(agente.inventadas(f"precio: {precio}", dicho), {"precios": "Los"})
        for horario, dicho in (("de 0:00 a 23:59","abierto 24/7"),("de 3:00 a 5:00","abierto siempre"),("de 1:00 a 9:00","las veinticuatro horas"),("de 20:00 a 22:00","de veinte a veintidós"),("14:00 15:00 21:00","turnos 14, 15 y 21"),("de 9:00 a 14:00 const HORAS = ['10:30','11:00','12:00'];","abrimos de 9 a 14")):
            with self.subTest(dicho):
                self.assertEqual(agente.inventadas(horario, dicho), {})

    def test_lo_que_pidio_y_luego_retiro_no_se_reclama(self):
        pagina = {"index.html": "<body>Plantas, Envíalo por correo</body>", "datos.js": "const X = 1;"}
        for dicho, faltan in (("que puedan pasar a buscarlo",[]),("que se pueda buscar por nombre",["buscar"]),("raciones que se puedan compartir entre dos",[]),("que se pueda compartir la página",["compartirlo"]),("que se pueda compartir",["compartirlo"]),
                ("que la gente pueda apuntarse\n- lo de apuntarse mejor no",[]),("con buscador\n- quita el buscador",[]),("que se pueda imprimir\n- lo de imprimir no hace falta",[]),("que se pueda reservar\n- lo de reservar déjalo para más adelante",[]),
                ("que se pueda reservar\n- paso de reservas",[]),("no tengo web y quiero que se pueda reservar",["reservar"]),("que se pueda reservar sin tener que llamar",["reservar"]),("que reserven por la web",["reservar"]),("un botón de reservar",["reservar"]),
                ("que se puedan hacer reservas",["reservar"]),("pizzas a domicilio",["llevarlo a domicilio"]),("no llevamos nada a domicilio",[]),("servimos a domicilio, no en local",["llevarlo a domicilio"]),("No te olvides de que se pueda reservar",["reservar"]),
                ("que se pueda regalar y no cueste mucho",["regalar"]),("que se pueda regalar\n- lo de regalar mejor no",[]),("que se pueda imprimir camisetas",[]),("que se pueda imprimir la carta",["imprimirlo"]),("que se pueda reservar mesa, no hay teléfono",["reservar"]),("ni reservas ni nada: que se pueda reservar no",[])):
            with self.subTest(dicho):
                self.assertEqual(agente.lo_que_no_hace(dicho, pagina), faltan)

    def test_el_navegador_va_a_los_nucleos_que_estan_libres(self):
        """Los programas sin ventana van a los núcleos de ahorro: con esos llenos, Electron no arrancaba nunca."""
        for uso, elegidos in (([10, 5, 100, 100], [0, 1]), ([10, 5, 20, 30], None), ([100, 100, 100, 20], None), ([100] * 4, None)):
            with self.subTest(uso), patch("psutil.cpu_percent", return_value=uso), patch("psutil.Process") as proceso, patch.object(agente.subprocess, "Popen") as abre:
                self.assertIs(agente.revisor_visual.abrir_electron(["electron"]), abre.return_value)
                self.assertEqual([c.args[0] for c in proceso.return_value.cpu_affinity.call_args_list], [elegidos] if elegidos else [])

    def test_la_captura_no_espera_a_un_navegador_que_no_sabe_cerrarse(self):
        with tempfile.TemporaryDirectory() as t:
            resultado, empieza = Path(t, "resultado.json"), time.monotonic()
            guion = "import sys, time; open(sys.argv[1], 'w').write('{}'); time.sleep(30)"
            self.assertEqual(agente.revisor_visual.ejecutar_electron([sys.executable, "-c", guion, str(resultado)], 20), "")
            self.assertLess(time.monotonic() - empieza, 10)
            with self.assertRaises(subprocess.TimeoutExpired):
                agente.revisor_visual.ejecutar_electron([sys.executable, "-c", "import time; time.sleep(30)", str(Path(t, "nada.json"))], 1)

    def test_un_whatsapp_con_cifras_de_mas_tambien_se_avisa(self):
        espana = agente.Aqui("ES", "EUR", "euros", "34", 9)
        with patch.object(agente, "aqui", return_value=espana):
            for dicho, raro in (("600 123 4567", True), ("600 12 34", True), ("612 34 56 78", False), ("+52 55 1234 5678", False), ("0052 55 1234 5678", False), ("34 612 34 56 78", False)):
                uno = SimpleNamespace(encargo=f"mi whatsapp es {dicho}")
                numero = espana.telefono(agente.telefono_dicho(uno.encargo, 9))
                with self.subTest(dicho):
                    self.assertEqual(bool(agente.AgenteCodigo._numero_raro(uno, f"const WHATSAPP = '{numero}';")), raro)


class PruebaTildes(unittest.TestCase):
    def poner(self, datos="", html="", encargo="Una página", **otros):
        archivos = {"index.html": f'<html lang="es"><body>{html}</body></html>', "datos.js": datos, **{k.replace("_", "."): v for k, v in otros.items()}}
        return {**archivos, **agente.con_tildes(archivos, encargo)}

    def test_no_toca_lo_que_tambien_es_codigo(self):
        for datos, html, otros in (("const P = [{ categoria: 'Reposteria' }];", '<li data-cat="Reposteria">x</li>', {}), ("const T = ['Menu', 'Vinos'];", "", {"guion_js": "if (p === 'Menu') abrir();"}),
                                   ("const C = [{ clase: 'tarjeta seccion', sel: 'nav menu' }];", "", {"estilo_css": ".seccion { color: red }"}), ("const F = [{ foto: 'menu del dia.png' }];", "", {}),
                                   ("const P = { 'Cafe solo': 1 };\nconst x = PRECIOS['Cafe solo'];", "", {}), ("", "<pre>var seccion = 1</pre><textarea>el menu</textarea>", {}), ("", '<div data-t="a > seccion < b">x</div>', {})):
            with self.subTest(datos or html):
                hecho = self.poner(datos, html, **otros)
                self.assertEqual(hecho["datos.js"], datos)
                self.assertIn(html, hecho["index.html"])

    def test_no_cambia_verbos_ni_nombres(self):
        for frase in ("El veterinario medica", "Yo numero las cajas", "La impresora grafica", "Calle Jardin", "Blue Cafe", "Fusion Lab"):
            self.assertIn(frase, self.poner(html=f"<p>{frase}</p>")["index.html"])
        self.assertIn("Bar Cafeteria", self.poner(html="<h1>Bar Cafeteria</h1>", encargo="Una página, el sitio se llama Bar Cafeteria")["index.html"])

    def test_una_opcion_que_es_la_clave_de_un_dato_no_cambia(self):
        self.assertIn("<option>Cafe</option>", self.poner("const PRECIOS = { Cafe: 3 };\nconst v = PRECIOS[s.value];", "<select><option>Cafe</option></select>")["index.html"])

    def test_un_comentario_no_parte_el_mensaje(self):
        for cuerpo in ("// saludo, nombre y fecha\n    `Soy ${nombre}, el ${dia}`", "/* hola, */ `Soy ${nombre}, el ${dia}`", "`Hola:\n  Nombre: ${nombre}\n  Dia: ${dia}`"):
            graves, _ = agente.defectos({"index.html": '<input id="nombre"><input id="dia">', "datos.js": f"const TEXTOS = {{\n  mensaje: (nombre, dia) => {cuerpo},\n  otro: 1,\n}};"}, "Una página")
            self.assertNotIn("TEXTOS.mensaje", " ".join(graves), cuerpo)

    def test_corrige_aunque_la_persona_escriba_sin_tildes(self):
        hecho = self.poner("const T = [{ texto: 'El menu del dia' }];", "<p>Nuestra ubicacion y telefono</p><img alt='El menu'>", "una pagina con el menu, el telefono y la ubicacion")
        self.assertIn("El menú del día", hecho["datos.js"])
        self.assertIn("Nuestra ubicación y teléfono", hecho["index.html"])
        self.assertIn("tres caracteres", self.poner(html="<p>Tres plantas, tres carácteres</p>")["index.html"])


class PruebaCambioCuidadoso(ConCarpeta):
    """Un cambio en un proyecto ajeno: ni rompe lo de antes, ni arregla lo que nadie pidió, ni se deja la mitad."""

    SUMA = "def sumar(a, b):\n    return a + b\n"
    PRUEBA = "import unittest\nfrom cuentas import sumar\n\nclass P(unittest.TestCase):\n    def test_suma(self):\n        self.assertEqual(sumar(2, 2), 4)\n    def test_ya_fallaba(self):\n        self.assertEqual(sumar(1, 1), 3)\n"
    ENSAYO = '<accion nombre="ensayar">\nfrom pathlib import Path\nfrom cuentas import sumar\nassert Path(__file__).parent.joinpath("cuentas.py").exists()\nassert sumar(1, 1)\n</accion>'
    FIN = '<accion nombre="terminar">Ahora suma mejor.</accion>'

    def setUp(self):
        super().setUp()
        self.carpeta.mkdir()
        for ruta, texto in (("cuentas.py", self.SUMA), ("test_cuentas.py", self.PRUEBA), ("main.py", "from cuentas import sumar\nprint(sumar(1, int(input())))\n")):
            (self.carpeta / ruta).write_text(texto, encoding="utf-8")

    def cambio(self, nuevo):
        return f'<accion nombre="editar" ruta="cuentas.py">\n<<<BUSCAR\n    return a + b\n===\n    {nuevo}\n>>>\n</accion>'

    def test_las_pruebas_del_proyecto_se_pasan_solas_y_solo_cuentan_las_que_se_rompen(self):
        self.agente(self.cambio("return a - b"), self.FIN, limites=agente.Limites(turnos=2)).trabajar("Suma mejor", tipo="programa", cambio=True)
        self.assertIn("antes pasaba ahora falla. test_cuentas.py, test_suma: AssertionError: 0 != 4", self.modelo.vistos[1])
        self.assertNotIn("test_cuentas.py, test_ya_fallaba", self.modelo.vistos[1])
        self.assertEqual((self.carpeta / "cuentas.py").read_text(encoding="utf-8"), self.SUMA, "roto no se queda")

    def test_se_repasa_una_vez_lo_cambiado_y_no_hace_falta_abrir_el_programa_entero(self):
        entrega = self.agente(self.cambio("return b + a") + self.ENSAYO + self.FIN, "Suma mejor | «return b + a» | BIEN", self.FIN).trabajar("Suma mejor", tipo="programa", cambio=True)
        self.assertEqual((entrega.motivo, entrega.turnos, entrega.avisos), ("terminado", 2, []), self.modelo.vistos[-1])
        self.assertIn("Ensayo: bien", self.modelo.vistos[2])
        self.assertIn("LO QUE SE LE VA A DECIR\nAhora suma mejor.", self.modelo.vistos[1])
        self.assertIn("-    return a + b\n+    return b + a", self.modelo.vistos[1])

    def test_lo_que_se_dice_y_no_ha_pasado_no_se_entrega_callado(self):
        falso = "Suma mejor | «return b + a» | BIEN\nLo que se dice | «Ahora suma mejor» | MAL: suma igual que antes.\nOtra cosa | «esto no sale» | MAL: una prueba que no existe."
        entrega = self.agente(self.cambio("return b + a") + self.ENSAYO + self.FIN, falso, self.FIN, falso, self.FIN, falso, self.FIN, falso).trabajar("Suma mejor", tipo="programa", cambio=True)
        self.assertIn("suma igual que antes", self.modelo.vistos[2])
        self.assertNotIn("una prueba que no existe", self.modelo.vistos[2])
        self.assertEqual(entrega.motivo, "terminado", "tras insistir se entrega")
        self.assertIn("a medias", " ".join(entrega.avisos), "pero diciéndolo")

    def test_en_el_repaso_se_dice_que_cambia_en_cada_pagina(self):
        for pagina in ("index.html", "contacto.html"):
            (self.carpeta / pagina).write_text(HTML, encoding="utf-8")
        navegador = Navegador(self.captura)
        navegador.leer = lambda carpeta, paginas: {p: {"lineas": re.findall(r"<p>([^<]+)", (carpeta / p).read_text(encoding="utf-8")), "voz": []} for p in paginas}
        self.agente(escribir("index.html", HTML.replace("</body>", "<p>Abrimos el domingo</p></body>")) + '<accion nombre="usar">\nrueda 100\n</accion>' + TERMINAR, TERMINAR,
                    navegador=navegador).trabajar("Pon en todas las páginas que abrimos el domingo", cambio=True)
        self.assertIn("- index.html: aparece «Abrimos el domingo»", self.modelo.vistos[1])
        self.assertIn("- contacto.html: pone lo mismo que antes", self.modelo.vistos[1])

    def test_lo_que_ya_pasaba_en_la_pagina_no_se_cuenta(self):
        (self.carpeta / "index.html").write_text(HTML, encoding="utf-8")
        navegador = Navegador(self.captura, ["Falta el viewport"])
        abrir = navegador.abrir
        navegador.abrir = lambda *a: {**abrir(*a), "avisos": [f"{len(list(self.carpeta.iterdir()))} zonas para tocar miden menos de 44 px: «Inicio»."]}
        self.agente(escribir("nota.html", HTML), limites=agente.Limites(turnos=2), navegador=navegador).trabajar("Añade una página", cambio=True)
        self.assertNotIn("44 px", self.modelo.vistos[1])
        self.assertNotIn("viewport", self.modelo.vistos[1])


class PruebaNadaSePierde(ConCarpeta):
    """El ensayo suspende a un programa que hace desaparecer un archivo de la persona, lo escriba como lo escriba."""

    MUESTRA = """from pathlib import Path
c = Path.home() / "Downloads"
(c / "informe.pdf").write_text("el primero")
"""

    def ensayar(self, programa, guion):
        return PruebaEnsayo.ensayar(self, programa, self.MUESTRA + guion)

    def test_deshacer_encima_de_un_archivo_nuevo(self):
        malo = """import os
from pathlib import Path
c = Path.home() / "Downloads"
def ordenar():
    (c / "Otros").mkdir(exist_ok=True)
    os.replace(c / "informe.pdf", c / "Otros" / "informe.pdf")
def deshacer():
    os.replace(c / "Otros" / "informe.pdf", c / "informe.pdf")
if __name__ == "__main__":
    print("listo")
"""
        guion = """import programa
programa.ordenar()
(c / "informe.pdf").write_text("el segundo")
programa.deshacer()
correr("programa.py")
"""
        bien, nota = self.ensayar(malo, guion)
        self.assertIn("PIERDE ARCHIVOS: el contenido de «informe.pdf»", nota)
        self.assertFalse(bien)
        bien, nota = self.ensayar(malo, guion.replace('(c / "informe.pdf").write_text("el segundo")\n', ""))
        self.assertTrue(bien, nota)

    def test_borrar_pisar_al_copiar_y_vaciar(self):
        cabeza = "import os, shutil\nfrom pathlib import Path\nc = Path.home() / 'Downloads'\n"
        for orden in ("os.remove(c / 'informe.pdf')", "(c / 'informe.pdf').unlink()", "(c / 'informe.pdf').write_text('')",
                      "open(c / 'informe.pdf', 'w').close()", "(c / 'x').write_text('x'); shutil.copy2(c / 'x', c / 'informe.pdf')",
                      "(c / 'x').write_text('x'); shutil.copyfile(c / 'x', c / 'informe.pdf')", "(c / 'x').write_text('x'); os.replace(c / 'x', c / 'informe.pdf')"):
            bien, nota = self.ensayar(cabeza + orden, 'correr("programa.py")')
            self.assertIn("PIERDE ARCHIVOS", nota, orden)
            self.assertFalse(bien, orden)

    def test_mover_borrar_repetidos_y_lo_que_es_del_programa_va_bien(self):
        cabeza = "import os, shutil\nfrom pathlib import Path\nc = Path.home() / 'Downloads'\n"
        for orden in ("shutil.move(c / 'informe.pdf', c / 'otro.pdf')", "shutil.copy2(c / 'informe.pdf', c / 'copia.pdf'); os.remove(c / 'informe.pdf')",
                      "Path('ajustes.json').write_text('1'); Path('ajustes.json').write_text('2'); os.remove('ajustes.json')",
                      "open(c / 'informe.pdf', 'a').write(' y más')", "print((c / 'informe.pdf').read_text())"):
            bien, nota = self.ensayar(cabeza + orden, 'correr("programa.py")')
            self.assertTrue(bien, f"{orden}: {nota}")
        bien, nota = self.ensayar(cabeza + "shutil.copy2(c / 'informe.pdf', c / 'copia.pdf'); os.remove(c / 'informe.pdf')",
                                'correr("programa.py")\nimport shutil\nshutil.rmtree(c)')
        self.assertTrue(bien, "el guion puede recoger sus muestras: " + nota)

    def test_no_se_copia_fuera_de_la_carpeta_del_ensayo(self):
        fuera = Path(self.enterContext(tempfile.TemporaryDirectory()), "robado.pdf")
        bien, nota = self.ensayar(f"import shutil\nfrom pathlib import Path\nshutil.copy2(Path.home() / 'Downloads' / 'informe.pdf', {str(fuera)!r})", 'correr("programa.py")')
        self.assertIn("no deja", nota)
        self.assertFalse(fuera.exists())

    def test_mover_por_su_cuenta_es_un_error_y_un_programa_que_pierde_no_se_entrega(self):
        cabeza = "from pathlib import Path\nimport os, shutil\nfrom shutil import move as llevar\nfor r in Path('.').iterdir():\n    "
        for orden in ("shutil.move(r, 'x')", "os.replace(r, 'x')", "r.rename('x')", "r.replace('x')", "r.unlink()", "llevar(r, 'x')", "shutil.rmtree(r)"):
            self.assertEqual(len(agente.mueve_a_mano({"a.py": cabeza + orden})), 1, orden)
        for orden in ("r.name.replace('a', 'b')", "print(r)", "shutil.copy2(r, 'x')"):
            self.assertEqual(agente.mueve_a_mano({"a.py": cabeza + orden}), [], orden)
        self.assertEqual(agente.mueve_a_mano({"a.py": "import os\nos.replace('ajustes.tmp', 'ajustes.json')", "mover_seguro.py": cabeza + "r.unlink()"}), [])

        malo = "from pathlib import Path\nc = Path.home() / 'Downloads'\nif __name__ == '__main__':\n    (c / 'a.pdf').write_text('encima')\n"
        ensayo = "from pathlib import Path\n(Path.home() / 'Downloads' / 'a.pdf').write_text('mío')\ncorrer('programa.py')"
        turno = f'<accion nombre="escribir" ruta="programa.py">\n{malo}</accion>\n<accion nombre="ensayar">\n{ensayo}\n</accion>\n<accion nombre="terminar">Listo.</accion>'
        ag = self.agente(*[turno] * 5, limites=agente.Limites(turnos=5))
        entrega = ag.trabajar("un programa que ordene mis descargas", tipo="programa")
        self.assertFalse(entrega.ok, "ni agotando los turnos")
        self.assertIn("desaparecieron archivos", ag.historia[-1]["nota"])

    def test_la_pieza_se_pone_sola_no_se_toca_y_se_explica(self):
        ag = self.agente("nada", limites=agente.Limites(turnos=1))
        ag.trabajar("una calculadora de propinas", tipo="programa")
        self.assertEqual(ag.taller.archivos(), [], "solo se pone cuando el encargo mueve archivos")
        ag = self.agente('<accion nombre="escribir" ruta="mover_seguro.py">\nx = 1\n</accion>', limites=agente.Limites(turnos=1))
        ag.trabajar("un programa que ordene mis descargas", tipo="programa")
        self.assertIn("class Movimientos", ag.taller.leer("mover_seguro.py"))
        self.assertIn("ya está probado y no se toca", ag.historia[-1]["nota"])
        situacion = ag._situacion()
        self.assertIn("YA TIENES mover_seguro.py", situacion)
        self.assertNotIn("def _llevar", situacion, "se le enseña cómo se usa, no el código")
        self.assertIn("YA TIENES mover_seguro.py", ag._situacion(), "enseñarla no la quita del taller")
        self.assertIn("mover_seguro.py", ag.taller.foto())
        self.assertEqual(agente.entrada_de_programa(ag.taller.foto()), "")


class PruebaMoverSeguro(unittest.TestCase):
    """La pieza que usan los programas que mueven archivos: nada se pierde y todo se puede deshacer."""

    def setUp(self):
        import importlib.util
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.casa = Path(temporal.name, "Descargas")
        self.casa.mkdir()
        molde = importlib.util.spec_from_file_location("mover_seguro", agente.KIT / "programas" / "mover_seguro.py")
        self.pieza = importlib.util.module_from_spec(molde)
        with patch.dict(sys.modules, {"mover_seguro": self.pieza}):
            molde.loader.exec_module(self.pieza)
        self.m = self.pieza.Movimientos(Path(temporal.name, "movimientos.jsonl"))

    def pon(self, *nombres):
        for nombre in nombres:
            (self.casa / nombre).write_text(f"contenido de {nombre}", encoding="utf-8")

    def mueve(self, *nombres, a="Otros"):
        return self.m.hacer(self.m.preparar([(self.casa / n, self.casa / a) for n in nombres]))

    def foto(self):
        return {str(r.relative_to(self.casa)).replace("\\", "/"): r.read_text(encoding="utf-8") for r in self.casa.rglob("*") if r.is_file()}

    def test_preparar_no_toca_nada_y_deshacer_lo_deja_como_estaba(self):
        self.pon("a.pdf", "ñandú con acento.txt", "sin_extension")
        antes = self.foto()
        self.m.preparar([(self.casa / n, self.casa / "Otros") for n in antes])
        self.assertEqual(self.foto(), antes)
        self.assertFalse((self.casa / "Otros").exists())
        self.assertEqual(self.mueve(*antes).frase(), "3 archivos movidos.")
        self.assertEqual(self.m.deshacer().frase(), "3 archivos devueltos.")
        self.assertEqual(self.foto(), antes)
        self.assertFalse((self.casa / "Otros").exists(), "la carpeta que creó también se va")
        self.assertEqual(self.m.deshacer().frase(), "No se ha devuelto ningún archivo.")

    def test_un_archivo_nuevo_con_el_mismo_nombre_sobrevive_al_deshacer(self):
        self.pon("informe.pdf")
        self.mueve("informe.pdf")
        (self.casa / "informe.pdf").write_text("otro distinto", encoding="utf-8")
        dicho = self.m.deshacer().frase()
        self.assertEqual(self.foto(), {"informe.pdf": "otro distinto", "informe (2).pdf": "contenido de informe.pdf"})
        self.assertIn("«informe.pdf» vuelve como «informe (2).pdf», porque ya hay otro", dicho)

    def test_dos_con_el_mismo_destino_no_se_pisan(self):
        (self.casa / "Otros").mkdir()
        (self.casa / "Otros" / "a.pdf").write_text("ya estaba", encoding="utf-8")
        (self.casa / "sub").mkdir()
        self.pon("a.pdf", "sub/a.pdf")
        self.mueve("a.pdf", "sub/a.pdf")
        self.assertEqual(sorted(self.foto().values()), ["contenido de a.pdf", "contenido de sub/a.pdf", "ya estaba"])
        self.assertEqual(self.m.deshacer().frase(), "2 archivos devueltos.", "recuperan su nombre: no hay nada más que contar")
        self.assertEqual(set(self.foto()), {"Otros/a.pdf", "a.pdf", "sub/a.pdf"})

    def test_si_se_cierra_antes_de_mover_uno_al_deshacer_no_se_echa_en_falta(self):
        self.pon("a.pdf", "b.pdf")
        self.mueve("a.pdf")
        self.m._apuntar(tanda=1, n=2, de=str(self.casa / "b.pdf"), a=str(self.casa / "Otros" / "b.pdf"))
        self.assertEqual(self.m.deshacer().frase(), "1 archivo devuelto.")
        self.assertEqual(set(self.foto()), {"a.pdf", "b.pdf"})
        self.assertEqual(self.m.pendientes(), [])

    def test_la_pregunta_dice_de_que_carpeta_y_la_ruta_vale_entre_comillas(self):
        self.pon("a.pdf", "b.pdf")
        pasos = self.m.preparar([(self.casa / n, self.casa / "Otros") for n in ("a.pdf", "b.pdf")])
        self.assertEqual(self.pieza.texto_para_pedir_permiso(pasos), "¿Muevo 2 archivos de «Descargas»? Después se puede deshacer.")
        self.assertEqual(self.pieza.carpeta_escrita(f' "{self.casa}" '), self.casa)
        for nada in ("", "  ", str(self.casa / "no existe"), str(self.casa / "a.pdf")):
            self.assertIsNone(self.pieza.carpeta_escrita(nada), nada)
        self.assertFalse(self.pieza.tiene_palabra(self.casa / "Facturas casa" / "setup.exe", "factura"), "cuenta el nombre, no la carpeta")

    @unittest.skipUnless(os.name == "nt", "solo Windows impide mover un archivo abierto")
    def test_un_archivo_abierto_no_para_a_los_demas_y_se_puede_reintentar(self):
        self.pon("a.jpg", "b.pdf", "c.mp3")
        with open(self.casa / "b.pdf", encoding="utf-8"):
            r = self.mueve("a.jpg", "b.pdf", "c.mp3")
        self.assertEqual(r.frase(), "2 archivos movidos.\nb.pdf: está abierto en otro programa; ciérralo y vuelve a intentarlo.")
        self.assertEqual(set(self.foto()), {"Otros/a.jpg", "b.pdf", "Otros/c.mp3"})
        with open(self.casa / "Otros" / "a.jpg", encoding="utf-8"):
            r = self.m.deshacer()
        self.assertEqual((len(r.hechos), len(r.fallos)), (1, 1))
        self.assertEqual(len(self.m.deshacer().hechos), 1, "lo que no pudo volver sigue pendiente")
        self.assertEqual(set(self.foto()), {"a.jpg", "b.pdf", "c.mp3"})

    def test_un_archivo_que_se_llama_como_la_carpeta(self):
        self.pon("Otros", "a.pdf")
        self.assertFalse(self.mueve("Otros", "a.pdf").fallos)
        self.assertEqual(sorted(self.foto().values()), ["contenido de Otros", "contenido de a.pdf"])
        self.m.deshacer()
        self.assertEqual(set(self.foto()), {"Otros", "a.pdf"})

    def test_mover_deshacer_y_volver_a_mover_se_puede_deshacer_otra_vez(self):
        self.pon("a.pdf")
        for _ in range(3):
            self.mueve("a.pdf")
            self.assertEqual(set(self.foto()), {"Otros/a.pdf"})
            self.m.deshacer()
            self.assertEqual(set(self.foto()), {"a.pdf"})

    def test_un_historial_con_una_linea_rota_conserva_lo_demas(self):
        self.pon("a.pdf", "b.pdf")
        self.mueve("a.pdf")
        with open(self.m.historial, "a", encoding="utf-8") as archivo:
            archivo.write('\n{"tanda": 1, "de": "C:/medio')
        self.mueve("b.pdf")
        self.m.deshacer()
        self.m.deshacer()
        self.assertEqual(set(self.foto()), {"a.pdf", "b.pdf"})

    def test_a_otro_disco_copia_comprueba_y_luego_quita(self):
        self.pon("a.pdf")
        de_verdad = os.rename

        def otro_disco(origen, destino):
            if str(destino).endswith("a.pdf") and ".copiando" not in str(origen):
                raise OSError(18, "otro disco")
            de_verdad(origen, destino)
        with patch.object(self.pieza.os, "rename", otro_disco):
            self.assertFalse(self.mueve("a.pdf").fallos)
        self.assertEqual(self.foto(), {"Otros/a.pdf": "contenido de a.pdf"})
        with patch.object(self.pieza.os, "rename", otro_disco), patch.object(self.pieza.Path, "unlink", side_effect=[PermissionError(13, "no"), None]):
            self.assertEqual(len(self.m.deshacer().fallos), 1)
        self.assertIn("contenido de a.pdf", self.foto().values())

    def test_lo_que_no_se_toca_y_las_palabras_enteras(self):
        self.pon("foto.jpg", "bajando.crdownload", "Steam.lnk", "desktop.ini", ".oculto", "~$carta.docx")
        self.assertEqual([r.name for r in self.pieza.archivos_de(self.casa)], ["foto.jpg"])
        for nombre in ("Factura_enero.pdf", "FACTURA-2231.pdf", "fra 0045.pdf", "mi_factúra.pdf"):
            self.assertTrue(self.pieza.tiene_palabra(nombre, "factura", "fra"), nombre)
        for nombre in ("Facturas enero.pdf", "facturación.xlsx", "facturado.pdf"):
            self.assertTrue(self.pieza.tiene_palabra(nombre, "factura"), nombre)
        for nombre in ("artefacto museo.jpg", "cuentame.mp3", "francia.jpg"):
            self.assertFalse(self.pieza.tiene_palabra(nombre, "factura", "fra", "fact", "cuenta"), nombre)

    def test_un_instalador_se_conoce_por_su_tipo_y_un_script_de_la_persona_tambien_se_ve(self):
        self.pon("setup.exe", "instalar el lavavajillas.pdf", "mi_script.py", "datos.json")
        self.assertEqual([r.name for r in self.pieza.archivos_de(self.casa) if self.pieza.es_instalador(r)], ["setup.exe"])
        self.assertIn("mi_script.py", [r.name for r in self.pieza.archivos_de(self.casa)])

    def test_sin_poder_apuntarlo_no_se_mueve_nada(self):
        self.pon("a.pdf")
        self.m.historial.mkdir()                 # donde iría el historial no se puede escribir
        self.assertTrue(self.mueve("a.pdf").fallos)
        self.assertEqual(set(self.foto()), {"a.pdf"})

    def test_lo_que_ya_no_esta_al_deshacer_se_dice_y_no_se_vuelve_a_intentar(self):
        self.pon("a.pdf", "b.pdf")
        self.mueve("a.pdf", "b.pdf")
        (self.casa / "Otros" / "a.pdf").unlink()
        primera = self.m.deshacer()
        self.assertIn("a.pdf", primera.frase())
        self.assertEqual(set(self.foto()), {"b.pdf"})
        self.assertEqual(self.m.deshacer().frase(), "No se ha devuelto ningún archivo.")

    def test_un_nombre_nuevo_con_signos_prohibidos_se_limpia(self):
        self.pon("a.pdf")
        self.assertEqual(self.m.preparar([(self.casa / "a.pdf", self.casa, "1/2: listo?.pdf")])[0].destino.name, "1-2- listo-.pdf")


if __name__ == "__main__":
    unittest.main()
