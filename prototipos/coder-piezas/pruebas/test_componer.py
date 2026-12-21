"""Pruebas del banco de composición, sin red: proveedores y visión falsos (como probar.prueba_edicion).
Solo la prueba de la reparación técnica usa Electron de verdad (verifica en modo normal); sin él se omite."""
import json
import os
import shutil
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)

import componer  # noqa: E402
from ensamblar import ensamblar  # noqa: E402
from especialistas.revisor_visual import electron_disponible  # noqa: E402
from proveedores.llm.contrato import ChatResult  # noqa: E402

DIRECCION = {"fondo": "#0b0a09", "figura": "#e8d9c0", "acento": "#5ce1e6", "letras": {"titular": "Anton", "texto": "Figtree"},
             "radio": 28, "escala": "contenida", "juego": "sereno"}
CIERRE = {"pieza": "cierre", "contenido": {"frase": "Ven a vernos.", "boton": "Reservar", "nota": "Calle Mayor 1"}}
WEB_VALIDA = {"titulo": "Prueba", "direccion": DIRECCION, "bloques": [CIERRE]}
NOTAS_BUENAS = '{"contraste": 8, "coherencia": 8, "espacio_escala": 8, "tarjetas": 8, "defectos": []}'


def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


class Falso:
    """Proveedor falso: guarda cada (sistema, user) y responde con `f(sistema, user)`."""

    def __init__(self, etiqueta, f):
        self._etiqueta, self._limite, self._esperado, self._stream, self.f = etiqueta, None, None, False, f
        self.peticiones = []

    def complete(self, peticion, timeout=None):
        componer.PETICIONES[self._etiqueta] = componer.PETICIONES.get(self._etiqueta, 0) + 1
        sistema, user = peticion.messages[0]["content"], peticion.messages[1]["content"]
        self.peticiones.append((sistema, user))
        return ChatResult(content=self.f(sistema, user), model="falso", finished=True,
                          metrics={"finish_reason": "stop"})


class PruebaComponer(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name
        nombres = ("crear_proveedor", "_vision", "verificar", "capturar_web", "evaluar_vida", "REFERENCIA")
        originales = {n: getattr(componer, n) for n in nombres}
        self.addCleanup(lambda: [setattr(componer, n, v) for n, v in originales.items()])
        # la vida se mide por píxeles (aquí las capturas son falsas) y no hay referencia.json: umbral antiguo (7)
        componer.evaluar_vida = lambda pngs: ({"vida_sutil": 8.0, "movimiento": 8.0}, {})
        componer.REFERENCIA = os.path.join(self.tmp, "no_existe", "referencia.json")
        componer.PETICIONES.clear()
        componer.EXENTAS.clear()
        componer._vision = lambda pregunta, png: (True, NOTAS_BUENAS)
        componer.verificar = lambda carpeta: {"errores_consola": [], "ocultos": [], "fps": {"portada": 60, "tarjetas": 60}}

        def capturas(carpeta_web, destino, errores):
            os.makedirs(destino, exist_ok=True)
            ruta = os.path.join(destino, "1440_av050_t1.5.png")
            with open(ruta, "wb") as f:
                f.write(b"png")
            return [ruta]
        componer.capturar_web = capturas

    def _modelo(self, f):
        falso = Falso("escritor:gemini", f)
        componer.crear_proveedor = lambda nombre, etiqueta=None, limite=None: falso
        return falso

    # -- la fase componer
    def test_pieza_inexistente_reintenta(self):
        web_mala = {"titulo": "x", "direccion": DIRECCION, "bloques": [{"pieza": "no-existe", "contenido": {}}]}
        respuestas = iter([json.dumps(web_mala), json.dumps(WEB_VALIDA)])

        def f(sistema, user):
            return next(respuestas) if sistema == componer.SYS_COMPONER else "SIN CAMBIOS"
        falso = self._modelo(f)
        informe = componer.componer("Una web de prueba", "gemini", rondas=1, carpeta=os.path.join(self.tmp, "c"))
        componer_ = [u for s, u in falso.peticiones if s == componer.SYS_COMPONER]
        self.assertEqual(len(componer_), 2)
        self.assertIn("no-existe", componer_[1])             # el error vuelve al modelo, con las piezas que sí hay
        self.assertIn("cierre", componer_[1])
        self.assertTrue(os.path.isfile(os.path.join(informe["entrega"], "index.html")), informe)
        self.assertEqual(informe["parada"], "APROBADA")

    def test_campo_de_contenido_que_falta_es_un_error_claro(self):
        web = {"titulo": "x", "direccion": DIRECCION, "bloques": [{"pieza": "cierre", "contenido": {"frase": "a"}}]}
        errores = componer.validar_web(web)
        self.assertEqual(len(errores), 1)
        self.assertIn("boton", errores[0])
        self.assertIn("nota", errores[0])

    def test_opciones_de_pieza_en_el_catalogo_y_validadas(self):
        texto = componer.texto_catalogo()
        self.assertIn("Opción «disposicion»", texto)
        self.assertIn("palpitacion: un brillo grande de fondo", texto)
        portada = {"pieza": "portada-tipografica",
                   "contenido": {"linea_a": "a", "linea_b": "b", "bajada": "c", "arte": "nubes"}}
        errores = componer.validar_web({"titulo": "x", "direccion": DIRECCION, "bloques": [portada, CIERRE]})
        self.assertEqual(len(errores), 1)
        self.assertIn("«arte» no puede ser «nubes»", errores[0])
        self.assertIn("palpitacion", errores[0])

    def test_portada_que_repite_la_combinacion_anterior_reintenta(self):
        contenido = {"linea_a": "a", "linea_b": "b", "bajada": "c"}
        igual = dict(WEB_VALIDA, bloques=[{"pieza": "portada-tipografica", "contenido": contenido}, CIERRE])
        distinta = dict(WEB_VALIDA, bloques=[{"pieza": "portada-tipografica",
                                              "contenido": dict(contenido, arte="grano")}, CIERRE])
        with open(os.path.join(self.tmp, "historial.json"), "w", encoding="utf-8") as f:
            json.dump([{"plan": "otra", "direccion": DIRECCION, "piezas": ["portada-tipografica"],
                        "variantes": {"portada-tipografica": "disposicion=esquinas, arte=arcos"}}], f)
        respuestas = iter([json.dumps(igual), json.dumps(distinta)])

        def f(sistema, user):
            return next(respuestas) if sistema == componer.SYS_COMPONER else "SIN CAMBIOS"
        falso = self._modelo(f)
        componer.componer("Una web de prueba", "gemini", rondas=1, carpeta=os.path.join(self.tmp, "c"))
        componer_ = [u for s, u in falso.peticiones if s == componer.SYS_COMPONER]
        self.assertEqual(len(componer_), 2)
        self.assertIn("portada-tipografica: disposicion=esquinas, arte=arcos", componer_[0])   # el historial la cuenta
        self.assertIn("repite la combinación de la web anterior", componer_[1])
        historial = json.loads(leer(os.path.join(self.tmp, "historial.json")))
        self.assertEqual(historial[-1]["variantes"], {"portada-tipografica": "disposicion=esquinas, arte=grano"})

    def test_galeria_horizontal_no_se_ofrece(self):
        nombres = [p["nombre"] for p in componer.catalogo_piezas()]
        self.assertNotIn("galeria-horizontal", nombres)
        self.assertNotIn("_prueba", nombres)
        self.assertIn("tarjetas-escenario", nombres)

    # -- la fase editar
    def test_parche_que_no_casa_no_toca_el_archivo(self):
        editadas = os.path.join(self.tmp, "editadas")
        componer.copiar_piezas(WEB_VALIDA, editadas)
        ruta_js = os.path.join(editadas, "cierre", "pieza.js")
        ruta_css = os.path.join(editadas, "cierre", "pieza.css")
        antes_js, antes_css = leer(ruta_js), leer(ruta_css)
        respuesta = (
            "PLAN: dos cambios.\n"
            "ARCHIVO: piezas/cierre/pieza.js\n<<<BUSCAR\ntexto que no existe\n===\nx\n>>>REEMPLAZAR\n"
            "ARCHIVO: piezas/cierre/pieza.css\n<<<BUSCAR\n" + antes_css.splitlines()[0] + "\n===\n" +
            antes_css.splitlines()[0] + "\n/* tocado */\n>>>REEMPLAZAR\n")
        aplicados, fallos = componer.aplicar_edicion(respuesta, editadas, WEB_VALIDA)
        self.assertEqual(aplicados, ["piezas/cierre/pieza.css"])      # el que casa sí se aplica
        self.assertIn("piezas/cierre/pieza.js", fallos)
        self.assertIn("casó 0 veces", fallos["piezas/cierre/pieza.js"])
        self.assertEqual(leer(ruta_js), antes_js)   # el que no casa, intacto
        self.assertIn("/* tocado */", leer(ruta_css))
        # texto repetido: tampoco se toca
        _, fallos2 = componer.aplicar_edicion(
            "ARCHIVO: piezas/cierre/pieza.js\n<<<BUSCAR\n;\n===\n;;\n>>>REEMPLAZAR\n", editadas, WEB_VALIDA)
        self.assertIn("piezas/cierre/pieza.js", fallos2)
        self.assertEqual(leer(ruta_js), antes_js)

    def test_reintento_solo_aplica_los_archivos_que_fallaron(self):
        # Un reintento rehízo la pieza de tarjetas (que ya estaba bien) con otro plan y borró el arte entero.
        editadas = os.path.join(self.tmp, "editadas")
        componer.copiar_piezas(WEB_VALIDA, editadas)
        ruta_js = os.path.join(editadas, "cierre", "pieza.js")
        ruta_css = os.path.join(editadas, "cierre", "pieza.css")
        antes_js, primera = leer(ruta_js), leer(ruta_css).splitlines()[0]
        respuesta = (
            "ARCHIVO: piezas/cierre/pieza.js\n<<<BUSCAR\n" + antes_js.splitlines()[0] + "\n===\n// reescrito\n>>>REEMPLAZAR\n"
            "ARCHIVO: piezas/cierre/pieza.css\n<<<BUSCAR\n" + primera + "\n===\n" + primera + "\n/* tocado */\n>>>REEMPLAZAR\n")
        aplicados, fallos = componer.aplicar_edicion(respuesta, editadas, WEB_VALIDA, solo={"piezas/cierre/pieza.css"})
        self.assertEqual((aplicados, fallos), (["piezas/cierre/pieza.css"], {}))
        self.assertEqual(leer(ruta_js), antes_js)   # no estaba pendiente: se ignora

    def test_parches_con_variantes_de_formato_se_aplican(self):
        for nombre, envolver in (
                ("separador largo", lambda b, r: f"<<<BUSCAR\n{b}\n=======\n{r}\n>>>REEMPLAZAR\n"),
                ("separador con espacios", lambda b, r: f"<<<BUSCAR  \n{b}\n  ====  \n{r}\n>>>REEMPLAZAR  \n"),
                ("CRLF", lambda b, r: f"<<<BUSCAR\r\n{b}\r\n===\r\n{r}\r\n>>>REEMPLAZAR\r\n"),
                ("cierre a secas", lambda b, r: f"<<<BUSCAR\n{b}\n===\n{r}\n>>>\n"),
                ("cierre con dos", lambda b, r: f"<<<BUSCAR\n{b}\n===\n{r}\n>>REEMPLAZAR\n"),
                ("números de línea", lambda b, r: "<<<BUSCAR\n" + "\n".join(f"{i}| {l}" for i, l in enumerate(b.split(chr(10)), 1))
                 + "\n===\n" + "\n".join(f"{i}| {l}" for i, l in enumerate(r.split(chr(10)), 1)) + "\n>>>REEMPLAZAR\n"),
                ("valla alrededor", lambda b, r: f"```\n<<<BUSCAR\n{b}\n===\n{r}\n>>>REEMPLAZAR\n```\n"),
                ("marcas en valla", lambda b, r: f"```css\n<<<BUSCAR\n{b}\n=====\n{r}\n>>>REEMPLAZAR```\n")):
            with self.subTest(nombre):
                editadas = os.path.join(self.tmp, "editadas-" + nombre.replace(" ", "_"))
                componer.copiar_piezas(WEB_VALIDA, editadas)
                ruta_css = os.path.join(editadas, "cierre", "pieza.css")
                primera = leer(ruta_css).splitlines()[0]
                respuesta = "ARCHIVO: piezas/cierre/pieza.css\n" + envolver(primera, primera + "\n/* variante */")
                aplicados, fallos = componer.aplicar_edicion(respuesta, editadas, WEB_VALIDA)
                self.assertEqual((aplicados, fallos), (["piezas/cierre/pieza.css"], {}))
                self.assertIn("/* variante */", leer(ruta_css))

    def test_bloque_sin_reemplazar_sigue_fallando(self):
        editadas = os.path.join(self.tmp, "editadas")
        componer.copiar_piezas(WEB_VALIDA, editadas)
        ruta_css = os.path.join(editadas, "cierre", "pieza.css")
        antes = leer(ruta_css)
        primera = antes.splitlines()[0]
        aplicados, fallos = componer.aplicar_edicion(
            f"ARCHIVO: piezas/cierre/pieza.css\n<<<BUSCAR\n{primera}\n=======\n{primera}\n/* x */\n", editadas, WEB_VALIDA)
        self.assertEqual(aplicados, [])
        self.assertIn("sin cerrar", fallos["piezas/cierre/pieza.css"])
        self.assertEqual(leer(ruta_css), antes)

    def test_formato_gpt_oss_cabecera_titulo_y_bloques_sin_cerrar(self):
        # Respuesta real de gpt-oss: «### ARCHIVO:», bloques encadenados sin >>>REEMPLAZAR y «---» entre grupos.
        editadas = os.path.join(self.tmp, "editadas")
        componer.copiar_piezas(WEB_VALIDA, editadas)
        ruta_css = os.path.join(editadas, "cierre", "pieza.css")
        l1, l2 = [l for l in leer(ruta_css).splitlines() if l.strip()][:2]
        respuesta = (f"PLAN: retocar el cierre\n\n### ARCHIVO: piezas/cierre/pieza.css\n<<<BUSCAR\n{l1}\n===\n{l1}\n/* uno */\n\n"
                     f"<<<BUSCAR\n{l2}\n===\n{l2}\n/* dos */\n\n---\n\n**ARCHIVO:** `propio.js`\n```js\nDARK.vida;\n```\n")
        aplicados, fallos = componer.aplicar_edicion(respuesta, editadas, WEB_VALIDA)
        self.assertEqual(fallos, {})
        self.assertIn("piezas/cierre/pieza.css", aplicados)
        css = leer(ruta_css)
        self.assertIn("/* uno */", css)
        self.assertIn("/* dos */", css)
        self.assertNotIn("---", css)

    def test_parche_que_no_casa_propone_las_lineas_parecidas(self):
        editadas = os.path.join(self.tmp, "editadas")
        componer.copiar_piezas(WEB_VALIDA, editadas)
        ruta_css = os.path.join(editadas, "cierre", "pieza.css")
        real = leer(ruta_css).splitlines()[0]
        _, fallos = componer.aplicar_edicion(
            f"ARCHIVO: piezas/cierre/pieza.css\n<<<BUSCAR\n{real} // comentario inventado\n===\nx\n>>>REEMPLAZAR\n",
            editadas, WEB_VALIDA)
        self.assertIn("lo más parecido", fallos["piezas/cierre/pieza.css"])
        self.assertIn("línea 1", fallos["piezas/cierre/pieza.css"])

    def test_reintento_de_edicion_ve_el_codigo_ya_editado(self):
        editadas = os.path.join(self.tmp, "editadas")
        componer.copiar_piezas(WEB_VALIDA, editadas)
        css = os.path.join(editadas, "cierre", "pieza.css")
        primera = leer(css).splitlines()[0]
        respuestas = iter([
            "ARCHIVO: piezas/cierre/pieza.css\n<<<BUSCAR\n" + primera + "\n===\n" + primera + "\n/* MARCA-NUEVA */\n>>>REEMPLAZAR\n"
            "ARCHIVO: piezas/cierre/pieza.js\n<<<BUSCAR\nno existe\n===\nx\n>>>REEMPLAZAR\n",
            "SIN CAMBIOS"])
        falso = self._modelo(lambda s, u: next(respuestas))
        ctx = {"proveedor": falso, "m": componer.MODELOS["gemini"], "modelo": "gemini", "editadas": editadas,
               "firmas": {}, "carpeta": os.path.join(self.tmp, "salida")}
        ronda = {"n": 1, "llamadas": []}
        componer.fase_editar(ctx, ronda, WEB_VALIDA, "plan")
        self.assertNotIn("MARCA-NUEVA", falso.peticiones[0][1])
        self.assertIn("MARCA-NUEVA", falso.peticiones[1][1])
        # respuestas crudas guardadas
        self.assertEqual(sorted(os.listdir(os.path.join(ctx["carpeta"], "ronda_1", "respuestas"))),
                         ["editar#1.txt", "editar#2.txt"])

    def test_ronda_que_empeora_se_descarta_y_se_parte_de_la_mejor(self):
        original = os.path.join(self.tmp, "original")
        componer.copiar_piezas(WEB_VALIDA, original)
        primera = leer(os.path.join(original, "cierre", "pieza.css")).splitlines()[0]
        ediciones = iter(range(1, 10))

        def f(sistema, user):
            if sistema == componer.SYS_COMPONER:
                return json.dumps(WEB_VALIDA)
            n = next(ediciones)
            return (f"ARCHIVO: piezas/cierre/pieza.css\n<<<BUSCAR\n{primera}\n===\n{primera}\n/* ronda-{n} */\n"
                    ">>>REEMPLAZAR\n")
        falso = self._modelo(f)
        # ronda 1: 6,67 (no aprueba); ronda 2: 6,0 (peor); ronda 3: 6,67
        notas = {"ronda_1": 6, "ronda_2": 5, "ronda_3": 6}
        componer._vision = lambda pregunta, png: (True, json.dumps(
            {**{c: next(v for k, v in notas.items() if k in png) for c in componer.CRITERIOS_VISION}, "defectos": []}))
        informe = componer.componer("Una web de prueba", "gemini", rondas=3, carpeta=os.path.join(self.tmp, "c"))
        self.assertIn("se vuelve a la ronda 1", informe["rondas"][1].get("descartada", ""))
        css_3 = leer(os.path.join(informe["rondas"][2]["editadas"], "cierre", "pieza.css"))
        self.assertIn("ronda-1", css_3)
        self.assertIn("ronda-3", css_3)
        self.assertNotIn("ronda-2", css_3)             # la ronda 3 partió de la 1, no de la 2
        editar = [u for s, u in falso.peticiones if s == componer.SYS_EDITAR_WEB]
        self.assertIn("BAJÓ la nota", editar[2])
        self.assertTrue(informe["entrega"].endswith(os.path.join("ronda_1", "web")), informe["entrega"])

    def test_pantalla_quieta_es_un_defecto_con_su_pieza(self):
        quieta = {"vida_sutil": 1.33, "movimiento": 10.0, "celdas_vivas": 1, "area_cambiada": 0.0002, "area_brusca": 0.0}
        viva = {"vida_sutil": 8.8, "movimiento": 10.0, "celdas_vivas": 20, "area_cambiada": 0.004, "area_brusca": 0.0}
        posiciones = {"recorrible": 2400, "bloques": [{"pieza": "portada-tipografica", "bloque": 0, "top": 0, "alto": 900},
                                                      {"pieza": "cierre", "bloque": 3, "top": 2000, "alto": 1300}]}
        defectos = componer.defectos_de_vida({"1440_av000": viva, "1440_av075": quieta}, posiciones)
        self.assertEqual(len(defectos), 1)
        self.assertIn("75 %", defectos[0])
        self.assertIn("cierre #3", defectos[0])
        self.assertNotIn("portada", defectos[0])
        # sin posiciones (verificación sin Electron) sigue diciendo qué pantalla
        self.assertIn("75 %", componer.defectos_de_vida({"1440_av075": quieta}, {})[0])
        # del todo quieta (movimiento 0 por falta de cambio, no por exceso): no se pide «más lento»
        muerta = dict(quieta, vida_sutil=0.0, movimiento=0.0, celdas_vivas=0, area_cambiada=0.0)
        defectos = componer.defectos_de_vida({"1440_av000": muerta}, posiciones)
        self.assertEqual(len(defectos), 1)
        self.assertIn("NO lo frenes", defectos[0])
        brusca = dict(viva, movimiento=2.0, area_cambiada=0.5)
        self.assertIn("cambia de golpe", componer.defectos_de_vida({"1440_av000": brusca}, posiciones)[0])

    def test_evaluar_visual_manda_los_dos_instantes_en_una_imagen(self):
        from PIL import Image
        carpeta = os.path.join(self.tmp, "caps")
        os.makedirs(carpeta)
        rutas = []
        for nombre, color in (("1440_av050_t0.png", "black"), ("1440_av050_t1.5.png", "white"), ("390_av050_t1.5.png", "red")):
            Image.new("RGB", (1440 if nombre.startswith("1440") else 390, 900), color).save(os.path.join(carpeta, nombre))
            rutas.append(os.path.join(carpeta, nombre))
        enviadas = []
        componer._vision = lambda pregunta, png: (enviadas.append((os.path.basename(png), pregunta)) or True, NOTAS_BUENAS)
        ev = componer.evaluar_visual(rutas)
        self.assertEqual([n for n, _ in enviadas], ["1440_av050_par.png", "390_av050_t1.5.png"])
        self.assertIn("DOS instantes", enviadas[0][1])
        self.assertNotIn('"vida_sutil"', enviadas[0][1])      # la visión ya no puntúa vida ni movimiento
        self.assertNotIn("DOS instantes", enviadas[1][1])
        self.assertEqual(ev["capturas_juzgadas"], 2)
        self.assertEqual(set(ev["medias"]), set(componer.CRITERIOS))   # 4 de visión + 2 de píxeles
        self.assertIn("sin referencia.json", ev["aviso"])
        with Image.open(os.path.join(carpeta, "1440_av050_par.png")) as par:
            self.assertGreater(par.width, par.height)

    def test_archivo_ajeno_o_sintaxis_rota_no_se_aplica(self):
        editadas = os.path.join(self.tmp, "editadas")
        componer.copiar_piezas(WEB_VALIDA, editadas)
        _, fallos = componer.aplicar_edicion(
            "ARCHIVO: piezas/tarjetas-escenario/pieza.js\n<<<BUSCAR\na\n===\nb\n>>>REEMPLAZAR\n", editadas, WEB_VALIDA)
        self.assertIn("no editable", fallos["piezas/tarjetas-escenario/pieza.js"])
        _, fallos = componer.aplicar_edicion("ARCHIVO: propio.js\n```js\nfunction (\n```\n", editadas, WEB_VALIDA)
        self.assertIn("sintaxis", fallos["propio.js"])
        self.assertFalse(os.path.isfile(os.path.join(editadas, "propio.js")))

    def test_propio_js_se_carga_al_final_y_queda_en_el_mapa(self):
        editadas = os.path.join(self.tmp, "editadas")
        componer.copiar_piezas(WEB_VALIDA, editadas)
        with open(os.path.join(editadas, "propio.js"), "w", encoding="utf-8") as f:
            f.write("window.__propio = true;\n")
        ruta = os.path.join(self.tmp, "web.json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(WEB_VALIDA, f)
        salida = os.path.join(self.tmp, "salida")
        ensamblar(ruta, salida, piezas_editadas=editadas)
        pagina = leer(os.path.join(salida, "pagina.js"))
        self.assertTrue(pagina.rstrip().endswith("window.__propio = true;"))
        mapa = json.loads(leer(os.path.join(salida, "pagina.mapa.json")))
        tramo = next(t for t in mapa if t["archivo"] == "propio.js")
        self.assertEqual(pagina.split("\n")[tramo["desde"] - 1], "window.__propio = true;")

    # -- la reparación técnica (Electron real)
    @unittest.skipUnless(electron_disponible(), "sin Electron")
    def test_error_en_pieza_editada_vuelve_como_reparacion(self):
        original = leer(os.path.join(RAIZ, "piezas", "cierre", "pieza.js")).splitlines()
        ultima = original[-1]          # la línea que registra la pieza: ahí se mete el throw
        n_throw = len(original)        # línea local del throw: justo donde estaba esa última línea
        estado = {"fase": 0}

        def f(sistema, user):
            if sistema == componer.SYS_COMPONER:
                return json.dumps(WEB_VALIDA)
            if sistema == componer.SYS_EDITAR_WEB:
                return ("PLAN: rompo la pieza a propósito.\nARCHIVO: piezas/cierre/pieza.js\n<<<BUSCAR\n" + ultima +
                        "\n===\nthrow new Error('boom');\n" + ultima + "\n>>>REEMPLAZAR\n")
            return ("ARCHIVO: piezas/cierre/pieza.js\n<<<BUSCAR\nthrow new Error('boom');\n===\n// arreglado\n>>>REEMPLAZAR\n")
        falso = self._modelo(f)
        componer.verificar = __import__("verificar").verificar    # el de verdad: modo normal en Electron
        informe = componer.componer("Una web de prueba", "gemini", rondas=1, carpeta=os.path.join(self.tmp, "c"))
        reparaciones = [u for s, u in falso.peticiones if s == componer.SYS_REPARAR_WEB]
        self.assertEqual(len(reparaciones), 1, informe)
        self.assertIn("piezas/cierre/pieza.js", reparaciones[0])
        self.assertIn(f"línea {n_throw}", reparaciones[0])
        self.assertIn("boom", reparaciones[0])
        self.assertEqual(informe["parada"], "APROBADA")
        self.assertEqual(informe["peticiones"]["reparaciones_tecnicas"], 1)   # exenta del tope
        self.assertTrue(informe["rondas"][0]["tecnica_ok"])

    # -- la evaluación
    def test_aprobacion_por_criterios(self):
        def medias(*v):
            return dict(zip(componer.CRITERIOS, v))
        self.assertTrue(componer.aprobada(medias(8, 8, 7, 7, 9, 6)))
        self.assertFalse(componer.aprobada(medias(9, 9, 9, 9, 9, 4)))     # uno por debajo de 5
        self.assertFalse(componer.aprobada(medias(7, 6, 6, 7, 7, 7)))     # media 6,7
        self.assertFalse(componer.aprobada({"vida_sutil": 9}))            # faltan criterios

    def test_aprobacion_relativa_a_la_referencia(self):
        medias = {"vida_sutil": 8, "movimiento": 8, "contraste": 6, "coherencia": 6, "espacio_escala": 6, "tarjetas": 6}
        # media 6,67: no llega al 7 antiguo, pero sí a 6,9 - 0,3 de una referencia
        self.assertFalse(componer.aprobada(medias))
        self.assertTrue(componer.aprobada(medias, {"media": 6.9}))
        self.assertFalse(componer.aprobada(medias, {"media": 7.1}))        # 6,67 < 6,8
        self.assertFalse(componer.aprobada({**medias, "tarjetas": 4.9}, {"media": 3.0}))   # ninguno < 5

    def test_sin_referencia_json_umbral_antiguo_y_aviso(self):
        from PIL import Image
        carpeta = os.path.join(self.tmp, "caps")
        os.makedirs(carpeta)
        ruta = os.path.join(carpeta, "390_av050_t1.5.png")
        Image.new("RGB", (390, 800), "black").save(ruta)
        ev = componer.evaluar_visual([ruta])
        self.assertIn("umbral antiguo", ev["aviso"])
        self.assertTrue(ev["aprobada"])                       # medias 8 >= 7
        referencia = os.path.join(self.tmp, "referencia.json")
        with open(referencia, "w", encoding="utf-8") as f:
            json.dump({"fecha": "2026-12-11", "web": "salida/rio", "media": 8.6, "medias": {}}, f)
        componer.REFERENCIA = referencia
        ev = componer.evaluar_visual([ruta])
        self.assertNotIn("aviso", ev)
        self.assertEqual(ev["referencia"]["media"], 8.6)
        self.assertFalse(ev["aprobada"])                      # 8 < 8,6 - 0,3

    def test_medir_vida(self):
        from PIL import Image, ImageOps
        ref = os.path.join(RAIZ, "salida", "composicion", "referencia")
        for web in ("rio", "umbral"):
            for av in ("000", "025", "050", "075", "100"):
                t0, t1 = (os.path.join(ref, web, f"1440_av{av}_{t}.png") for t in ("t0", "t1.5"))
                if not os.path.isfile(t0):
                    self.skipTest("sin las capturas de referencia")
                r = componer.medir_vida(t0, t1)
                self.assertGreaterEqual(r["vida_sutil"], 7, (web, av, r))
                self.assertGreaterEqual(r["movimiento"], 7, (web, av, r))
            pngs = [os.path.join(ref, web, f"1440_av{av}_{t}.png") for av in ("000", "025", "050", "075", "100")
                    for t in ("t0", "t1.5")]
            medias, _ = componer.evaluar_vida(pngs)
            self.assertGreaterEqual(min(medias.values()), 7, web)
        base = os.path.join(self.tmp, "base.png")
        Image.new("RGB", (800, 500), (30, 30, 30)).save(base)
        idem = componer.medir_vida(base, base)                  # página estática
        self.assertLessEqual(idem["vida_sutil"], 2)
        self.assertLessEqual(idem["movimiento"], 2)
        im = Image.open(base).convert("RGB")
        im.paste((250, 250, 250), (0, 0, 400, 500))             # cambio de golpe en medio lienzo
        brusco = os.path.join(self.tmp, "brusco.png")
        im.save(brusco)
        self.assertLessEqual(componer.medir_vida(base, brusco)["movimiento"], 3)

    def test_medias_por_criterio_sobre_varias_capturas(self):
        notas = [{"vida_sutil": 6, "movimiento": 8}, {"vida_sutil": 8, "movimiento": "x"}]
        m = componer.medias_criterios(notas)
        self.assertEqual(m["vida_sutil"], 7.0)
        self.assertEqual(m["movimiento"], 8.0)


if __name__ == "__main__":
    unittest.main()
