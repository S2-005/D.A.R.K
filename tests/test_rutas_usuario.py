"""Una sola política para las rutas relativas del usuario.

Hallazgo de la verificación de la tarea J: para la MISMA ruta relativa había
tres respuestas. `notas.txt` salía en Documents por el resolutor del
especialista de código, en el Escritorio por el prompt del planificador y en
el directorio de trabajo por el del núcleo. Las tres rutas son legítimas por
separado; lo que no es legítimo es que la frase del usuario no diga cuál.

Este fichero sujeta la unificación: una función, y el Escritorio por defecto.
"""
import os
import sys
import unittest

_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_RAIZ, "dark_python"))

from utils.rutas_usuario import (  # noqa: E402
    CARPETA_POR_ALIAS,
    resolver_ruta_usuario,
)
from especialistas.especialista_codigo import EspecialistaCodigo  # noqa: E402
from nucleo.dark_nucleo import DarkNucleo, ESCRITORIO  # noqa: E402


HOME = os.path.expanduser("~")


class PruebasResolverUnico(unittest.TestCase):
    """La política, medida contra la función compartida."""

    def test_relativa_suelta_cae_en_el_escritorio(self):
        self.assertEqual(
            resolver_ruta_usuario("notas.txt", home=HOME),
            os.path.join(HOME, "Desktop", "notas.txt"),
        )

    def test_alias_de_carpeta_mandan_sobre_el_por_defecto(self):
        casos = {
            "escritorio/notas.txt": os.path.join(HOME, "Desktop", "notas.txt"),
            "documentos/notas.txt": os.path.join(HOME, "Documents", "notas.txt"),
            "descargas/notas.txt": os.path.join(HOME, "Downloads", "notas.txt"),
            "mis documentos/notas.txt": os.path.join(HOME, "Documents", "notas.txt"),
            "Desktop/notas.txt": os.path.join(HOME, "Desktop", "notas.txt"),
        }
        for entrada, salida in casos.items():
            with self.subTest(entrada=entrada):
                self.assertEqual(
                    resolver_ruta_usuario(entrada, home=HOME), salida)

    def test_carpeta_suelta_sin_archivo(self):
        for nombre, sub in sorted(CARPETA_POR_ALIAS.items()):
            if " " in nombre:
                continue
            with self.subTest(nombre=nombre):
                self.assertEqual(
                    resolver_ruta_usuario(nombre, home=HOME),
                    os.path.normpath(os.path.join(HOME, sub)),
                )

    def test_lo_explicito_sigue_siendo_explicito(self):
        # Una ruta absoluta, la home y el punto no pasan por el defecto.
        absoluta = r"C:\otro\sitio\notas.txt" if os.name == "nt" else "/otro/sitio/notas.txt"
        self.assertEqual(resolver_ruta_usuario(absoluta, home=HOME), os.path.normpath(absoluta))
        self.assertEqual(
            resolver_ruta_usuario("~/notas.txt", home=HOME),
            os.path.join(HOME, "notas.txt"),
        )
        self.assertEqual(
            resolver_ruta_usuario("./notas.txt", home=HOME),
            os.path.abspath(os.path.join(".", "notas.txt")),
        )

    def test_barra_raiz_y_vacia(self):
        # En Windows la barra suelta es la raíz de C:; en Linux ya es la raíz.
        self.assertEqual(
            resolver_ruta_usuario("/notas.txt", home=HOME),
            os.path.normpath("C:\\notas.txt" if os.name == "nt" else "/notas.txt"),
        )
        if os.name != "nt":  # la barra invertida del planificador es un separador
            self.assertEqual(resolver_ruta_usuario("documentos\\notas.txt", home=HOME),
                             os.path.join(HOME, "Documents", "notas.txt"))
        self.assertEqual(resolver_ruta_usuario("", home=HOME), HOME)
        self.assertEqual(resolver_ruta_usuario(None, home=HOME), HOME)


class PruebasDelegacion(unittest.TestCase):
    """Los dos resolutores que había responden hoy por la misma función."""

    def setUp(self):
        self.esp = EspecialistaCodigo.__new__(EspecialistaCodigo)
        self.nucleo = DarkNucleo.__new__(DarkNucleo)

    def test_los_dos_metodos_coinciden(self):
        entradas = [
            "notas.txt",
            "escritorio/notas.txt",
            "documentos/notas.txt",
            "mis documentos",
            "descargas/informe.pdf",
            "C:\\Users\\samue\\Desktop\\notas.txt",
            "~/notas.txt",
            "/notas.txt",
            "",
        ]
        for entrada in entradas:
            with self.subTest(entrada=entrada):
                por_esp = self.esp._resolver_ruta(entrada)
                por_nucleo = self.nucleo._resolver_ruta(entrada)
                compartido = resolver_ruta_usuario(entrada)
                self.assertEqual(por_esp, por_nucleo)
                self.assertEqual(por_esp, compartido)

    def test_nota_suelta_ya_no_va_a_Documents(self):
        # Era el comportamiento que contradecía al prompt del planificador.
        ruta = self.esp._resolver_ruta("notas.txt")
        self.assertEqual(ruta, os.path.join(ESCRITORIO, "notas.txt"))
        self.assertNotIn("Documents", ruta)


class PruebasCaminoDeLaFrase(unittest.TestCase):
    """Lo que resuelve de verdad «crea un archivo llamado notas.txt»."""

    def setUp(self):
        self.esp = EspecialistaCodigo.__new__(EspecialistaCodigo)
        self.nucleo = DarkNucleo.__new__(DarkNucleo)

    def _ruta_final_del_gate(self, ruta):
        # Réplica exacta de las dos líneas de _herramienta_requiere_confirmacion.
        normalizada = self.nucleo._normalizar_arg_ruta(ruta)
        return self.esp._resolver_ruta(normalizada)

    def test_nombre_suelto_en_el_escritorio(self):
        self.assertEqual(
            self._ruta_final_del_gate("notas.txt"),
            os.path.join(ESCRITORIO, "notas.txt"),
        )

    def test_decir_documentos_sigue_yendo_a_documentos(self):
        self.assertEqual(
            self._ruta_final_del_gate("documentos/notas.txt"),
            os.path.join(os.path.expanduser("~"), "Documents", "notas.txt"),
        )

    def test_el_vocabulario_de_normalizar_viene_de_la_misma_tabla(self):
        # `_normalizar_arg_ruta` ya no tiene su propia lista de carpetas: cada
        # alias de `CARPETA_POR_ALIAS` lo reconoce el patrón de su carpeta.
        import re
        from utils.rutas_usuario import CARPETA_POR_ALIAS, mapa_patrones_destino

        destinos = {os.path.basename(r): p for p, r in mapa_patrones_destino()}
        self.assertEqual(set(destinos), {"Desktop", "Documents", "Downloads"})
        for alias, sub in CARPETA_POR_ALIAS.items():
            with self.subTest(alias=alias):
                self.assertIsNotNone(re.search(destinos[sub], f"guarda {alias} x"))


class PruebasCreacionDeCodigo(unittest.TestCase):
    """Cuarto sitio que decidía destino: `_resolver_escribir_codigo`.

    Aquí la unificación no cambia el resultado (ya caía en el Escritorio); es la
    guarda de que sigue cayendo cuando la tabla de alias es otra.
    """

    def setUp(self):
        from nucleo.intenciones.gestor import CAPACIDADES_NUCLEO, GestorIntenciones
        self.gestor = GestorIntenciones(CAPACIDADES_NUCLEO)

    def _ruta_destino(self, frase):
        r = self.gestor.interpretar(frase)
        if isinstance(r, list):
            r = r[0]
        return r.action, r.params_planos().get("ruta_destino")

    def test_sin_carpeta_menciada_es_el_escritorio(self):
        accion, destino = self._ruta_destino("crea una pagina web de login")
        self.assertEqual(accion, "escribir_codigo")
        self.assertEqual(destino, os.path.join(HOME, "Desktop"))

    def test_en_documentos_y_en_descargas_siguen_a_su_carpeta(self):
        for frase, sub in (("hazme una web de login en documentos", "Documents"),
                           ("crea una web de contact en descargas", "Downloads")):
            with self.subTest(frase=frase):
                _, destino = self._ruta_destino(frase)
                self.assertEqual(destino, os.path.join(HOME, sub))


class PruebaEncontrarPorNombre(unittest.TestCase):
    """La persona dice cómo se llama su carpeta; nunca tiene que dictar la ruta."""

    def setUp(self):
        import tempfile
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.home = os.path.realpath(temporal.name)
        for ruta in ("Desktop/calculadora/suma.py", "Desktop/calculadora/calculadora/x.txt", "Desktop/Tienda de Zapatos/index.html",
                     "Downloads/tienda/index.html", "Documents/trabajo/tienda/a.txt", "Documents/facturas 2026/enero.csv", "Documents/Color/a.txt",
                     "Desktop/barberia/index.html", "Desktop/barberia_20261224_101010/index.html", "OneDrive/Documentos/PanaderiaLola/a.txt",
                     "Desktop/ventas.py", "Desktop/portafolio/index.html", "Desktop/portafolio/guion.js", "Desktop/node_modules/cohetes/a.js"):
            destino = os.path.join(self.home, *ruta.split("/"))
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            open(destino, "w").close()
        self.proyectos = [{"carpeta": self.en("Desktop/barberia_20261224_101010"), "nombre": "navaja_y_brocha", "pedido": "una página para una barbería"},
                          {"carpeta": self.en("Desktop/barberia"), "nombre": "barberia", "pedido": ""}]

    def en(self, ruta):
        return os.path.join(self.home, *ruta.split("/"))

    def buscar(self, texto):
        from utils.rutas_usuario import encontrar_lugar
        return encontrar_lugar(texto, self.proyectos, home=self.home)

    def test_encuentra_la_carpeta_de_la_que_se_habla(self):
        casos = {
            "modifica mi proyecto calculadora para que sume el IVA": "Desktop/calculadora",
            "modifica mi calculadora": "Desktop/calculadora",
            "modifica la calculadroa": "Desktop/calculadora",
            "abre el proyecto de la barbería y cámbiale el color": "Desktop/barberia_20261224_101010",
            "agrega al proyecto anterior un botón de reservar": "Desktop/barberia_20261224_101010",
            "lee la carpeta facturas y dime qué hay": "Documents/facturas 2026",
            "cambia el color de la tienda de zapatos": "Desktop/Tienda de Zapatos",
            "lee la carpeta tienda en documentos": "Documents/trabajo/tienda",
            "explícame el proyecto panadería lola": "OneDrive/Documentos/PanaderiaLola",
            "abre la carpeta «PanaderiaLola»": "OneDrive/Documentos/PanaderiaLola",
            "lee la carpeta descargas": "Downloads",
            "cambia guion.js para que gire": "Desktop/portafolio",
        }
        for frase, carpeta in casos.items():
            with self.subTest(frase):
                lugar = self.buscar(frase)
                self.assertEqual((lugar.carpeta, lugar.solo), (self.en(carpeta), ()))

    def test_la_encuentra_aunque_no_se_diga_el_nombre_de_la_carpeta(self):
        for ruta, texto in {"Desktop/web peluqueria nueva/index.html": "", "Documents/Taller/gestion_piezas/main.py": "", "Documents/cosas/guiones/renombrar.py": "",
                            "Desktop/version final 2/index.html": "<title>Pizzería Vesubio</title>", "Desktop/proyectos/app gimnasio/src/App.jsx": ""}.items():
            os.makedirs(os.path.dirname(self.en(ruta)), exist_ok=True)
            with open(self.en(ruta), "w", encoding="utf-8") as archivo:
                archivo.write(texto)
        casos = {
            "cambia el color del botón de la página de la pelu": ("Desktop/web peluqueria nueva", ()),
            "ponle modo oscuro a la app del gym": ("Desktop/proyectos/app gimnasio", ()),
            "el script de renombrar falla cuando hay acentos, arréglalo": ("Documents/cosas/guiones", ("renombrar.py",)),
            "en la carpeta del taller tengo un programa de piezas, añádele un buscador": ("Documents/Taller/gestion_piezas", ()),
            "cambia el teléfono de la página de la pizzería": ("Desktop/version final 2", ()),
            "cambia el teléfono de la web de la peluquería por el 912 345 678": ("Desktop/web peluqueria nueva", ()),
            "cambia el color de la web de la peluquería a azul marino": ("Desktop/web peluqueria nueva", ()),
            "pon el horario de la web de la peluquería a las 9": ("Desktop/web peluqueria nueva", ()),
            "sube los precios de la web de la peluquería un 10%": ("Desktop/web peluqueria nueva", ()),
        }
        for frase, (carpeta, solo) in casos.items():
            with self.subTest(frase):
                lugar = self.buscar(frase)
                self.assertEqual((lugar.carpeta, lugar.solo), (self.en(carpeta), solo))

    def tienda(self, *otras):
        for carpeta in ("Desktop/voltrix-tienda", *otras):
            os.makedirs(self.en(carpeta), exist_ok=True)
            open(os.path.join(self.en(carpeta), "index.html"), "w").close()
        return self.en("Desktop/voltrix-tienda")

    def test_la_encuentra_con_una_letra_cambiada_y_dicha_de_cualquier_manera(self):
        suya = self.tienda("Desktop/tienda")
        self.proyectos.append({"carpeta": self.en("Desktop/tienda"), "nombre": "tienda", "pedido": "una tienda"})
        for frase in ("métete en la carpeta vortrix tienda que tengo en el escritorio y cámbiale la paleta de colores", "en la carpeta voltrix tienda arregla el carrito",
                      "tengo una carpeta en el escritorio que se llama voltrix tienda, cámbiale los colores", "edita la web que tengo en el escritorio que se llama voltrix",
                      "abre la carpeta voltrix tienda del escritorio y cámbiale los colores", "edita el proyecto voltrix-tienda"):
            with self.subTest(frase):
                self.assertEqual(self.buscar(frase).carpeta, suya)
        self.assertEqual(self.buscar("edita el proyecto tienda").carpeta, self.en("Desktop/tienda"))

    def test_lo_que_va_entre_comillas_dentro_de_la_pagina_no_es_su_nombre(self):
        self.tienda("Desktop/panaderia")
        for frase in ("en la página de la panadería pon un enlace que diga «Voltrix tienda»", "ponle a la página de la panadería un botón «Voltrix»"):
            self.assertEqual(self.buscar(frase).carpeta, self.en("Desktop/panaderia"), frase)
        self.proyectos.insert(0, {"carpeta": self.en("Desktop/calculadora"), "nombre": "descargas", "pedido": "ordena mis descargas"})
        self.assertEqual(self.buscar("cambia el script de descargas").carpeta, self.en("Desktop/calculadora"), "es el que ordena Descargas")
        self.assertEqual(self.buscar("lee la carpeta descargas").carpeta, self.en("Downloads"))

    def test_un_nombre_propio_en_la_frase_basta_y_una_palabra_cualquiera_no(self):
        from utils.rutas_usuario import proyecto_en_la_frase
        suya = self.tienda("Desktop/tienda")
        os.makedirs(self.en("Documents/morado"))                                  # sin código dentro: no es un proyecto
        for frase in ("la tienda voltrix está muy morada, ponla en lima", "métele a la tienda vortrix un buscador"):
            self.assertEqual(proyecto_en_la_frase(frase, self.proyectos, home=self.home), suya, frase)
        for frase in ("la tienda está cerrada, ponla en la lista", "abre la calculadora y pon 5 más 5", "cambia la luz a morado", "ponle color al escritorio"):
            self.assertEqual(proyecto_en_la_frase(frase, self.proyectos, home=self.home), "", frase)
        self.tienda("Documents/voltrix-tienda")
        self.assertEqual(proyecto_en_la_frase("la tienda voltrix está muy morada", (), home=self.home), "", "con dos iguales no se adivina")

    def test_un_nombre_que_lleva_a_o_por_no_se_corta(self):
        for carpeta in ("Desktop/vuelta", "Desktop/vuelta_al_cole", "Desktop/tacos", "Desktop/Tacos por Favor"):
            os.makedirs(self.en(carpeta))
            open(os.path.join(self.en(carpeta), "index.html"), "w").close()
        self.proyectos += [{"carpeta": self.en("Desktop/vuelta"), "nombre": "vuelta", "pedido": ""}, {"carpeta": self.en("Desktop/vuelta_al_cole"), "nombre": "vuelta_al_cole", "pedido": ""}]
        for frase, carpeta in {"pon fotos en la web de Vuelta al Cole": "Desktop/vuelta_al_cole", "cambia el color de la web de Vuelta al Cole a rojo": "Desktop/vuelta_al_cole",
                               "pon fotos en la web de vuelta": "Desktop/vuelta", "cambia el color de la web de vuelta a rojo": "Desktop/vuelta",
                               "cambia la web de Tacos por Favor": "Desktop/Tacos por Favor", "cambia el teléfono de la web de tacos por el 912 345 678": "Desktop/tacos"}.items():
            with self.subTest(frase):
                self.assertEqual(self.buscar(frase).carpeta, self.en(carpeta))

    def test_si_solo_comparte_una_palabra_pregunta_y_no_lo_da_por_hecho(self):
        os.makedirs(self.en("Desktop/tpv-bar"))
        open(self.en("Desktop/tpv-bar/caja.cs"), "w").close()
        lugar = self.buscar("en la caja del bar quiero que se pueda dividir la cuenta")
        self.assertEqual((lugar.carpeta, lugar.posible), ("", self.en("Desktop/tpv-bar")))

    def test_una_palabra_normal_no_es_el_principio_de_otro_nombre(self):
        for carpeta in ("Documents/panorama fotos", "Documents/solar", "Desktop/casamiento Ana"):
            os.makedirs(self.en(carpeta))
        for frase in ("modifica el programa del pan", "arregla la web del sol", "en la web del mar cambia el precio"):
            with self.subTest(frase):
                lugar = self.buscar(frase)
                self.assertEqual((lugar.carpeta, lugar.posible), ("", ""))
        self.assertEqual(self.buscar("modifica el programa de casa").posible, self.en("Desktop/casamiento Ana"), "se pregunta")

    def test_lo_ultimo_que_se_hizo_se_queda_con_lo_que_habla_de_ello(self):
        from utils.rutas_usuario import lo_nombra
        with open(self.en("Desktop/barberia/index.html"), "w", encoding="utf-8") as archivo:
            archivo.write("<h2>Precios</h2><p>Corte y barba</p>")
        self.assertTrue(lo_nombra(self.proyectos[1], ["precio"]))
        self.assertFalse(lo_nombra(self.proyectos[1], ["tpv"]))
        self.assertFalse(lo_nombra(self.proyectos[1], ["bar"]), "«barba» no es «bar»")

    def test_un_archivo_del_escritorio_es_solo_ese_archivo(self):
        lugar = self.buscar("arregla ventas.py")
        self.assertEqual((lugar.carpeta, lugar.solo), (self.en("Desktop"), ("ventas.py",)))

    def test_con_dos_iguales_pregunta_y_sin_ninguna_lo_dice(self):
        lugar = self.buscar("mira la carpeta tienda")
        self.assertEqual(lugar.carpeta, "")
        self.assertEqual(set(lugar.opciones), {self.en("Downloads/tienda"), self.en("Documents/trabajo/tienda")})
        self.assertEqual(self.buscar("modifica el proyecto cohetes").buscado, "cohetes")

    def test_lo_que_hay_dentro_no_es_el_nombre_de_una_carpeta(self):
        for frase in ("ponle el fondo rojo", "cámbiale el color a la página"):
            with self.subTest(frase):
                lugar = self.buscar(frase)
                self.assertEqual((lugar.carpeta, lugar.opciones, lugar.buscado), ("", (), ""))


if __name__ == "__main__":
    unittest.main()
