"""Pruebas del paso de contenido investigado al generador de código."""
import json
import os
import re
import sys
import shutil
import urllib.request
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from unittest.mock import Mock, call, patch

RAIZ = Path(__file__).resolve().parents[1]
DARK_PYTHON = RAIZ / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from especialistas.especialista_codigo import EspecialistaCodigo  # noqa: E402
from proveedores.llm.contrato import ChatResult  # noqa: E402
from proveedores.llm.remoto import ErrorRemoto  # noqa: E402


def setUpModule():
    """Ninguna prueba de aquí llega a un modelo de verdad ni toca lo que el coder recuerda del usuario."""
    for objetivo, valor in (("_guardado", None), ("aplicar_deteccion", False), ("_guardar", None)):
        idioma = mock.patch(f"centro.idiomas.{objetivo}", return_value=valor)
        idioma.start()
        unittest.addModuleCleanup(idioma.stop)
    casa = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    unittest.addModuleCleanup(casa.cleanup)
    iniciar = EspecialistaCodigo.__init__

    def aislado(coder, *args, **kwargs):
        iniciar(coder, *args, **kwargs)
        coder._ruta_ultimo_proyecto = str(Path(casa.name) / "ultimo.json")
        coder._ruta_paginas = str(Path(casa.name) / "paginas.json")

    for cambio in (patch.object(EspecialistaCodigo, "__init__", aislado),
                   patch.object(EspecialistaCodigo, "_trabajar_con_agente",
                                side_effect=AssertionError("esta prueba iba a llamar a un modelo de verdad"))):
        cambio.start()
        unittest.addModuleCleanup(cambio.stop)


class PruebasPipelineCoder(unittest.TestCase):
    def _plan(self):
        return {
            "nombre_proyecto": "biografia_web",
            "archivos": [{
                "path": "index.html",
                "lenguaje": "html",
                "descripcion": "Página biográfica",
                "secciones": [{
                    "id": "contenido",
                    "descripcion": "Contenido principal",
                    # Simula un planner que no enlazó el encabezado correcto.
                    "md_heading": "Encabezado que no existe",
                }],
            }],
        }

    def test_un_documento_viaja_entero_en_el_encargo_del_agente(self):
        with tempfile.TemporaryDirectory(dir=RAIZ) as temporal:
            ruta_md = Path(temporal) / "_contenido.md"
            ruta_md.write_text("## Vida temprana\nEinstein nació en Ulm en 1879.", encoding="utf-8")
            coder = EspecialistaCodigo()
            coder.crear_con_agente = Mock(return_value="hecho")
            coder.generar_proyecto_completo = Mock(return_value="por partes")
            pedir = lambda: coder.tool_escribir_codigo(
                tarea="Crea una web sobre la biografía de Einstein", nombre_archivo="einstein",
                extension="html", ruta_destino=temporal, contenido_md=str(ruta_md))
            self.assertEqual(pedir(), "hecho")
            encargo, nombre, _destino, tipo = coder.crear_con_agente.call_args.args
            self.assertIn("Einstein nació en Ulm en 1879", encargo)
            self.assertEqual((nombre, tipo), ("einstein", "web"))
            ruta_md.write_text("Einstein nació en Ulm en 1879. " * 1500, encoding="utf-8")
            self.assertEqual(pedir(), "por partes", "lo que no cabe en una petición se reparte por secciones")

    def test_inyecta_markdown_aunque_el_planner_no_asigne_encabezado(self):
        with tempfile.TemporaryDirectory(dir=RAIZ) as temporal:
            raiz = Path(temporal)
            ruta_md = raiz / "_contenido.md"
            texto_fuente = (
                "## Vida temprana\nEinstein nació en Ulm en 1879.\n\n"
                "## Trabajo científico\nDesarrolló la relatividad especial."
            )
            ruta_md.write_text(texto_fuente, encoding="utf-8")
            coder = EspecialistaCodigo()
            coder._planificar_proyecto = Mock(return_value=self._plan())
            coder._generar_seccion = Mock(side_effect=AssertionError(
                "el proyecto genérico ya no concatena secciones"))
            prompts = []

            def generar_online(prompt, _sistema, _lenguaje, max_tokens=4000):
                prompts.append(prompt)
                self.assertEqual(max_tokens, 4000)
                return True, "<section>Contenido biográfico</section>"

            coder._llamar_online = generar_online
            coder._liberar_coder = Mock()

            with patch("builtins.print"):
                resultado = coder.generar_proyecto_completo(
                    "Crea una web sobre la biografía de Einstein", "einstein",
                    str(raiz / "salida"), contenido_md_path=str(ruta_md))

            self.assertIn("Proyecto 'biografia_web' generado", resultado)
            self.assertEqual(len(prompts), 1)
            self.assertIn("Genera el archivo COMPLETO index.html", prompts[0])
            self.assertIn("Entrega el código final ensamblado", prompts[0])
            self.assertIn("Einstein nació en Ulm en 1879", prompts[0])
            self.assertIn("Desarrolló la relatividad especial", prompts[0])
            self.assertTrue((raiz / "salida" / "biografia_web" / "index.html").is_file())

    def test_si_no_hay_markdown_genera_desde_la_peticion(self):
        with tempfile.TemporaryDirectory(dir=RAIZ) as temporal:
            coder = EspecialistaCodigo()
            coder._planificar_proyecto = Mock(return_value=self._plan())
            prompts = []

            def generar_online(prompt, _sistema, _lenguaje, max_tokens=4000):
                prompts.append(prompt)
                self.assertEqual(max_tokens, 4000)
                return True, "<section>Contenido generado desde la petición</section>"

            coder._llamar_online = generar_online
            coder._liberar_coder = Mock()
            with patch("builtins.print"):
                resultado = coder.generar_proyecto_completo(
                    "Crea un sitio web sobre la biografía de Einstein", "einstein",
                    temporal, contenido_md_path=str(Path(temporal) / "no_existe.md"))
            self.assertIn("Proyecto 'biografia_web' generado", resultado)
            self.assertEqual(coder._planificar_proyecto.call_args.kwargs["contenido_md"], {})
            self.assertIn("biografía de Einstein", prompts[0])



class _TrabajoFalso:
    """Motor de nube del proyecto: responde, o lanza lo que se le dé."""

    def __init__(self, resultado=None, error=None, esperas=()):
        self.resultado, self.error, self.esperas = resultado, error, esperas
        self.solicitudes, self.soltado = [], 0

    def complete_paciente(self, solicitud, timeout=None, *, al_esperar=None, cancelado=None):
        self.solicitudes.append(solicitud)
        for segundos in self.esperas:
            al_esperar(segundos, "límite por minuto", "groq")
        if self.error is not None:
            raise self.error
        return ChatResult(content=self.resultado)

    def soltar_trabajo(self):
        self.soltado += 1


class PruebasCoderPaciente(unittest.TestCase):
    """El coder usa la nube en modo paciente: la cuota espera, no rompe el proyecto."""

    def coder(self, trabajo, avisar=None):
        coder = EspecialistaCodigo(chat_provider=Mock(), avisar_espera=avisar)
        coder._trabajo = trabajo
        return coder

    def test_llama_al_motor_del_proyecto_y_limpia_el_razonamiento(self):
        trabajo = _TrabajoFalso("<think>plan</think><main>ok</main>")
        ok, texto = self.coder(trabajo)._llamar_online("haz", "sistema", "html", max_tokens=900)
        self.assertEqual((ok, texto), (True, "<main>ok</main>"))
        solicitud = trabajo.solicitudes[0]
        self.assertEqual(solicitud.messages[0], {"role": "system", "content": "sistema"})
        self.assertEqual(solicitud.options["max_output_tokens"], 900)

    def test_el_modo_json_llega_al_proveedor_sin_afectar_a_html(self):
        trabajo = _TrabajoFalso("{}")
        coder = self.coder(trabajo)

        coder._llamar_online("pedido", "sistema", "json")
        coder._llamar_online("pedido", "sistema", "html")

        self.assertEqual(trabajo.solicitudes[0].response_format, "json")
        self.assertIsNone(trabajo.solicitudes[1].response_format)

    def test_la_cuota_diaria_no_cae_al_local_sin_consultar(self):
        trabajo = _TrabajoFalso(error=ErrorRemoto("429 diario", diario=True))
        ok, motivo = self.coder(trabajo)._llamar_online("haz", "s", "html")
        self.assertFalse(ok)
        self.assertIn("pausado", motivo)

    def test_cuota_diaria_guarda_el_proyecto_y_espera_una_decision(self):
        with tempfile.TemporaryDirectory(dir=RAIZ) as temporal:
            trabajo = _TrabajoFalso(error=ErrorRemoto(
                "429 diario", proveedor="groq", diario=True, agotado=3600))
            coder = self.coder(trabajo)
            coder._estado_proyecto_activo = {"estado": "en_progreso"}
            coder._ruta_estado_proyecto_activo = str(Path(temporal) / ".dark_project.json")
            coder._fase_proyecto = "composición"
            coder._decidir_cuota_diaria = Mock(return_value=None)
            progreso = []
            coder._informar_progreso_cb = lambda *args: progreso.append(args)

            ok, motivo = coder._llamar_online("pedido", "sistema", "json")

            estado = json.loads(Path(coder._ruta_estado_proyecto_activo).read_text(encoding="utf-8"))
            self.assertFalse(ok)
            self.assertIn("pausado", motivo)
            self.assertEqual(estado["estado"], "pausado_cuota_diaria")
            self.assertEqual(estado["pausa_cuota"]["fase"], "composición")
            self.assertEqual(estado["pausa_cuota"]["proveedor"], "groq")
            self.assertEqual(estado["pausa_cuota"]["opciones"],
                             ["modelo_local", "esperar_reinicio"])
            self.assertIn("esperando su decisión", progreso[-1][2])

    def test_elegir_modelo_local_repite_la_llamada_y_guarda_la_decision(self):
        with tempfile.TemporaryDirectory(dir=RAIZ) as temporal:
            trabajo = _TrabajoFalso(error=ErrorRemoto(
                "429 diario", proveedor="groq", diario=True))
            coder = self.coder(trabajo)
            coder._estado_proyecto_activo = {"estado": "en_progreso"}
            coder._ruta_estado_proyecto_activo = str(Path(temporal) / ".dark_project.json")
            coder._decidir_cuota_diaria = Mock(return_value="modelo_local")
            coder._llamar_ollama = Mock(return_value=(True, "<think>oculto</think>JSON"))

            self.assertEqual(coder._llamar_online("pedido", "sistema", "json"),
                             (True, "JSON"))
            coder._llamar_ollama.assert_called_once_with(
                coder.coder_model, "sistema", "pedido", 8192,
                max_tokens=4000, timeout=600)
            estado = json.loads(Path(coder._ruta_estado_proyecto_activo).read_text(encoding="utf-8"))
            self.assertEqual(estado["decision_cuota"], "modelo_local")
            self.assertEqual(estado["estado"], "en_progreso")

    def test_esperar_reintenta_la_misma_solicitud_y_reanuda_el_proyecto(self):
        class TrabajoConReinicio:
            def __init__(self):
                self.solicitudes = []

            def complete_paciente(self, solicitud, **_opciones):
                self.solicitudes.append(solicitud)
                if len(self.solicitudes) == 1:
                    raise ErrorRemoto("429 diario", proveedor="groq", diario=True)
                return ChatResult(content="respuesta tras el reinicio")

        with tempfile.TemporaryDirectory(dir=RAIZ) as temporal:
            trabajo = TrabajoConReinicio()
            coder = self.coder(trabajo)
            coder._estado_proyecto_activo = {"estado": "en_progreso"}
            coder._ruta_estado_proyecto_activo = str(Path(temporal) / ".dark_project.json")
            coder._decidir_cuota_diaria = Mock(return_value="esperar_reinicio")

            self.assertEqual(coder._llamar_online("pedido", "sistema", "json"),
                             (True, "respuesta tras el reinicio"))
            self.assertEqual(trabajo.solicitudes[0], trabajo.solicitudes[1])
            estado = json.loads(Path(coder._ruta_estado_proyecto_activo).read_text(encoding="utf-8"))
            self.assertEqual(estado["estado"], "en_progreso")
            self.assertEqual(estado["decision_cuota"], "esperar_reinicio")

    def test_solo_local_no_sube_nada_a_la_nube(self):
        coder = EspecialistaCodigo(chat_provider=Mock(nube_de_trabajo=Mock(return_value=False)))
        ok, motivo = coder._llamar_online("haz", "s", "html")
        self.assertFalse(ok)
        self.assertIn("solo local", motivo)

    def test_una_espera_larga_se_dice_y_no_se_repite_enseguida(self):
        avisos = []
        trabajo = _TrabajoFalso("x", esperas=(30, 30, 3))
        self.coder(trabajo, avisar=avisos.append)._llamar_online("haz", "s", "html")
        self.assertEqual(len(avisos), 1, "dos esperas seguidas, un solo aviso")
        self.assertIn("30 segundos", avisos[0])

    def test_una_espera_corta_no_se_dice(self):
        avisos = []
        self.coder(_TrabajoFalso("x", esperas=(3,)), avisar=avisos.append)._llamar_online(
            "haz", "s", "html")
        self.assertEqual(avisos, [])

    def test_al_cerrar_el_proyecto_suelta_el_motor(self):
        trabajo = _TrabajoFalso("x")
        self.coder(trabajo)._liberar_coder()
        self.assertEqual(trabajo.soltado, 1)



SPEC_INMERSIVA = """# Especificación: Cumbre Andina

## 1. Visión
Fotografía de alta montaña en los Andes.

## 2. Usuarios y escenarios
Agencias y revistas de viaje.

## 3. Pantallas y flujo
- Portada
- Logística
- Contacto

## 4. Datos
Sin datos guardados.

## 5. Funcionalidades
- MVP: presentar el estudio.

## 6. Dirección visual
Azul glaciar sobre casi negro.

## 7. Stack
Inmersivo: un mundo 3D recorrido con el scroll.

## 8. Criterios de aceptación
- Se abre con doble clic.

## 9. Fuera de alcance
Tienda.
"""

MUNDO_JSON = json.dumps({
    "titulo": "Cumbre Andina", "descripcion": "Fotografía de montaña.", "tipografia": "sobria",
    "paleta": {"fondo": "#0a0a0f", "texto": "#e0e0e0", "acento": "#4ea8de",
               "colores": ["#1f3a71", "#8ab6d6", "#b0c4de"]},
    "sonido": {"caracter": "luminoso"},
    "estaciones": [
        {"indice": "01", "titulo": "Cumbre Andina", "texto": "Amanecer en la cumbre.",
         "objeto": {"tipo": "nebulosa"}},
        {"indice": "02", "titulo": "Logística", "texto": "Guía y refugio </script> incluidos.",
         "objeto": {"tipo": "cristal", "ficha": {"titulo": "Equipo", "breve": "Todo listo"}}},
        {"indice": "03", "titulo": "Reserva", "texto": "Escríbenos.", "objeto": {"tipo": "ninguno"},
         "llamada": {"texto": "Solicita información", "enlace": "mailto:hola@cumbre.test"}},
    ],
}, ensure_ascii=False)


class PruebasWebInmersiva(unittest.TestCase):
    """El coder compone el mundo (JSON) y el kit lo pone en escena."""

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory(dir=RAIZ)
        self.addCleanup(self.temporal.cleanup)
        self.raiz = Path(self.temporal.name)
        self.spec = self.raiz / "cumbre.md"
        self.spec.write_text(SPEC_INMERSIVA, encoding="utf-8")

    SIN_REVISION = {"revisado": False, "motivo_sin_revisar": "sin Electron en la prueba",
                    "aprobado": None, "hallazgos": [], "errores_consola": [], "capturas": []}

    def coder(self, *respuestas):
        coder = EspecialistaCodigo(chat_provider=Mock())
        # Aislado del historial real de variedad del usuario: cada prueba, el suyo.
        coder._ruta_variedad = str(self.raiz / "variedad.json")
        cola = list(respuestas)
        coder._llamar_online = Mock(side_effect=lambda *a, **k: (True, cola.pop(0)))
        coder._liberar_coder = Mock()
        # La Fase 4 (Electron + visión) no corre en esta suite: cada prueba la activa
        # a propósito si quiere comprobarla (ver PruebasRevisionVisual).
        coder._revisar_visualmente = Mock(return_value=dict(self.SIN_REVISION))
        return coder

    def generar(self, coder):
        return coder.tool_escribir_codigo(
            tarea="(plan)", ruta_destino=str(self.raiz), contenido_md=str(self.spec))

    def test_un_plan_inmersivo_produce_una_web_que_se_abre_sola(self):
        coder = self.coder(MUNDO_JSON)
        mensaje = self.generar(coder)
        carpeta = Path(coder.ultima_carpeta_proyecto)
        self.assertIn("3 estaciones", mensaje)
        indice = (carpeta / "index.html").read_text(encoding="utf-8")
        self.assertIn('<script src="kit/inmersivo.min.js"></script>', indice)
        self.assertIn('<h1 class="marca larga" data-revuelve>Cumbre Andina</h1>', indice)
        self.assertIn('href="mailto:hola@cumbre.test"', indice)
        self.assertIn("--acento: #4ea8de;", indice)
        # «</script>» dentro del texto no puede cerrar el JSON incrustado.
        self.assertIn("<\\/script>", indice)
        self.assertEqual(indice.count("</script>"), 2)
        kit = carpeta / "kit"
        for nombre in ("inmersivo.min.js", "inmersivo.css", "fuentes.css", "LICENCIAS.txt"):
            self.assertTrue((kit / nombre).is_file(), nombre)
        fuentes = sorted(p.name for p in (kit / "fuentes").iterdir())
        self.assertTrue(fuentes and all(n.startswith("ibm-plex") for n in fuentes),
                        "solo viajan las fuentes de la tipografía elegida")
        licencias = (kit / "LICENCIAS.txt").read_text(encoding="utf-8")
        self.assertIn("MIT", licencias)
        self.assertIn("SIL Open Font License", licencias)
        estado = json.loads((carpeta / ".dark_project.json").read_text(encoding="utf-8"))
        self.assertEqual((estado["estado"], estado["tipo"]), ("completo", "inmersivo"))
        self.assertEqual(estado["objetos"], ["nebulosa", "cristal", "ninguno"])
        self.assertEqual(estado["revision_visual"], self.SIN_REVISION, "sin Electron, no se revisó")
        self.assertIn("No pude completar la revisión visual", mensaje)

    def test_los_errores_vuelven_al_modelo_y_el_segundo_intento_vale(self):
        coder = self.coder('{"titulo": "x"}', MUNDO_JSON)
        self.assertIn("3 estaciones", self.generar(coder))
        segundo = coder._llamar_online.call_args_list[1].args[0]
        self.assertIn("Tenía estos errores", segundo)
        self.assertIn("de 2 a 7 estaciones", segundo)

    def test_si_solo_quedan_errores_de_estilo_la_web_se_entrega_con_aviso(self):
        con_relleno = MUNDO_JSON.replace("Amanecer en la cumbre.", "Bienvenido a la cumbre.")
        coder = self.coder(con_relleno, con_relleno, con_relleno)
        mensaje = self.generar(coder)
        self.assertIn("Revisa el texto", mensaje)
        estado = json.loads((Path(coder.ultima_carpeta_proyecto) / ".dark_project.json")
                            .read_text(encoding="utf-8"))
        self.assertEqual(estado["estado"], "completo")
        self.assertTrue(estado["avisos_de_estilo"])

    def test_un_error_de_estructura_que_no_se_corrige_no_entrega_nada(self):
        roto = '{"titulo": "x", "estaciones": []}'
        coder = self.coder(roto, roto, roto)
        resultado = self.generar(coder)
        self.assertFalse(resultado["ok"])
        self.assertFalse((Path(coder.ultima_carpeta_proyecto) / "index.html").exists())

    def test_un_plan_vanilla_o_python_lo_construye_el_agente_con_el_plan_entero(self):
        for stack, tipo in (("Vanilla, sin framework.", "web"), ("Python, sin framework.", "programa")):
            with self.subTest(stack=stack):
                self.spec.write_text(SPEC_INMERSIVA.replace(
                    "Inmersivo: un mundo 3D recorrido con el scroll.", stack),
                    encoding="utf-8")
                coder = EspecialistaCodigo(chat_provider=Mock())
                coder.generar_web_inmersiva = Mock()
                coder.generar_app_react = Mock()
                coder.crear_con_agente = Mock(return_value="hecho")
                self.generar(coder)
                coder.generar_web_inmersiva.assert_not_called()
                coder.generar_app_react.assert_not_called()
                encargo, nombre, _destino, clase = coder.crear_con_agente.call_args.args
                self.assertIn("Agencias y revistas de viaje.", encargo)
                self.assertIn("cumbre", nombre)
                self.assertEqual(clase, tipo)

    def test_un_documento_de_contenido_no_se_confunde_con_una_especificacion(self):
        contenido = self.raiz / "contenido.md"
        contenido.write_text("# Einstein\n\n## Vida temprana\nNació en Ulm.\n", encoding="utf-8")
        self.assertIsNone(EspecialistaCodigo._es_especificacion(str(contenido)))
        self.assertIsNotNone(EspecialistaCodigo._es_especificacion(str(self.spec)))

    def test_una_figura_de_la_biblioteca_viaja_con_su_script_y_su_estado(self):
        mundo = json.loads(MUNDO_JSON)
        mundo["estaciones"][1]["objeto"] = {"tipo": "figura", "base": "estrella"}
        coder = self.coder(json.dumps(mundo))
        self.generar(coder)
        carpeta = Path(coder.ultima_carpeta_proyecto)
        figura = carpeta / "kit" / "figuras" / "estacion2.js"
        self.assertTrue(figura.read_text(encoding="utf-8").startswith("// BASE: estrella"))
        self.assertIn('window.DARK_FIGURA("estacion2", 1, function crearFigura(', figura.read_text(encoding="utf-8"))
        estado = (carpeta / "kit" / "figuras" / "estado.js").read_text(encoding="utf-8")
        self.assertEqual(estado, 'window.DARK_FIGURAS_ESTADO({"versiones": {"estacion2": 1}, "terminado": true});\n')
        self.assertIn('"id": "estacion2"', (carpeta / "index.html").read_text(encoding="utf-8"))
        self.assertIn("DARK_FIGURA", (carpeta / "kit" / "inmersivo.min.js").read_text(encoding="utf-8"))

    def test_entrega_avisa_de_figuras_en_edicion(self):
        mundo = json.loads(MUNDO_JSON)
        mundo["estaciones"][1]["objeto"] = {"tipo": "figura", "base": "estrella", "pedido": "con un anillo"}
        coder = self.coder(json.dumps(mundo))
        with patch("especialistas.especialista_codigo.figuras_edicion.editar_en_segundo_plano") as lanzar:
            mensaje = self.generar(coder)
        lanzar.assert_called_once()
        self.assertIn("se va a seguir puliendo sola en segundo plano", mensaje)

    def test_sin_pedido_no_avisa_de_nada(self):
        coder = self.coder(MUNDO_JSON)
        with patch("especialistas.especialista_codigo.figuras_edicion.editar_en_segundo_plano") as lanzar:
            mensaje = self.generar(coder)
        lanzar.assert_not_called()
        self.assertNotIn("segundo plano", mensaje)

    def test_fin_a_fin_una_figura_con_pedido_se_edita_y_se_publica_sola(self):
        """Plan -> composición -> ensamblado -> hilo real de edición -> v2 publicada, sin red ni Electron."""
        from especialistas import figuras_edicion
        mundo = json.loads(MUNDO_JSON)
        mundo["estaciones"][1]["objeto"] = {"tipo": "figura", "base": "estrella", "pedido": "con un anillo"}
        coder = self.coder(json.dumps(mundo))
        proveedor = Mock()
        proveedor.complete.return_value = Mock(content=(
            "<<<BUSCAR\nexport function crearFigura(\n===\n/* editada */\nexport function crearFigura(\n"
            ">>>REEMPLAZAR"))
        hilos = []
        lanzar_real = figuras_edicion.editar_en_segundo_plano

        def lanzar_y_guardar(*a, **k):
            hilo = lanzar_real(*a, **k)
            if hilo:
                hilos.append(hilo)
            return hilo

        with patch("especialistas.especialista_codigo.figuras_edicion.editar_en_segundo_plano",
                  side_effect=lanzar_y_guardar), \
             patch.object(figuras_edicion, "crear_proveedor_trabajo", return_value=proveedor), \
             patch.object(figuras_edicion, "_juzgar_edicion", return_value=(True, [])):
            mensaje = self.generar(coder)
            # El hilo corre en paralelo: hay que esperarlo con los parches aún activos,
            # o el hilo se topa con el código real al salir del «with».
            for hilo in hilos:
                hilo.join(timeout=5)
        self.assertIn("se va a seguir puliendo sola en segundo plano", mensaje)
        kit = Path(coder.ultima_carpeta_proyecto) / "kit" / "figuras"
        estado = json.loads(
            (kit / "estado.js").read_text(encoding="utf-8").removeprefix(
                "window.DARK_FIGURAS_ESTADO(").removesuffix(");\n"))
        self.assertEqual(estado, {"versiones": {"estacion2": 2}, "terminado": True})
        self.assertIn("editada", (kit / "estacion2.js").read_text(encoding="utf-8"))

    def test_el_motor_empaquetado_corresponde_a_su_fuente(self):
        kit = DARK_PYTHON / "especialistas" / "kit" / "inmersivo"
        fuente = (kit / "motor.js").read_text(encoding="utf-8")
        paquete = (kit / "inmersivo.min.js").read_text(encoding="utf-8")
        # Cadenas que el minificador conserva: si faltan, alguien cambió motor.js
        # sin volver a empaquetar (el comando está en su cabecera).
        for marca in ("kit-sonido", "Sonido apagado", "sin-webgl"):
            self.assertIn(marca, fuente)
            self.assertIn(marca, paquete)
        self.assertIn("SPDX-License-Identifier: MIT", paquete)

    def test_las_figuras_se_revelan_igual_en_la_pagina_que_en_su_vista_previa(self):
        """Con otra exposición u otro halo, una figura aprobada en la vista sale quemada en la web."""
        kit = DARK_PYTHON / "especialistas" / "kit"
        motor = (kit / "inmersivo" / "motor.js").read_text(encoding="utf-8")
        vista = (kit / "figuras" / "vista.html").read_text(encoding="utf-8")
        numero = r"([\d.]+)"
        en_motor = re.search(
            rf"REVELADO_FIGURAS = \{{ exposicion: {numero}, fuerza: {numero}, radio: {numero}, umbral: {numero} \}}",
            motor).groups()
        exposicion = re.search(rf"toneMappingExposure = {numero};", vista).group(1)
        halo = re.search(rf"UnrealBloomPass\(new THREE\.Vector2\(W, H\), {numero}, {numero}, {numero}\)", vista).groups()
        self.assertEqual([float(v) for v in en_motor], [float(v) for v in (exposicion, *halo)])
        # El paquete lleva el cambio: el minificador conserva los nombres de las propiedades.
        self.assertIn("exposicion:", (kit / "inmersivo" / "inmersivo.min.js").read_text(encoding="utf-8"))


class PruebasFigurasKit(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory(dir=RAIZ)
        self.addCleanup(self.temporal.cleanup)
        self.kit = self.temporal.name

    def test_el_catalogo_apunta_a_bases_con_sus_capas(self):
        from especialistas import figuras_kit
        for base in figuras_kit.catalogo():
            codigo = figuras_kit.codigo_base(base["nombre"])
            self.assertTrue(base["descripcion"])
            for capa in base["capas"]:
                self.assertIn(f"function {capa}(", codigo)
        with self.assertRaises(ValueError):
            figuras_kit.codigo_base("../x")

    def test_envolver_figura_produce_javascript_clasico_valido(self):
        import shutil as _sh
        import subprocess
        from especialistas import figuras_kit
        if not _sh.which("node"):
            self.skipTest("sin node")
        for base in figuras_kit.catalogo():
            envuelto = figuras_kit.envolver_figura(figuras_kit.codigo_base(base["nombre"]), "estacion3", 2)
            self.assertIn('window.DARK_FIGURA("estacion3", 2, function crearFigura(', envuelto)
            self.assertNotIn("export ", envuelto)
            self.assertTrue(envuelto.rstrip().endswith("});"))
            ruta = Path(self.kit) / f"{base['nombre']}.js"
            ruta.write_text(envuelto, encoding="utf-8")
            self.assertEqual(subprocess.run(["node", "--check", str(ruta)]).returncode, 0)

    def test_envolver_figura_rechaza_mas_exports_o_codigo_roto(self):
        from especialistas import figuras_kit
        with self.assertRaises(ValueError):
            figuras_kit.envolver_figura("export const a = 1;\nexport function crearFigura() {}", "e1", 1)
        with self.assertRaises(ValueError):
            figuras_kit.envolver_figura("function otra() {}", "e1", 1)

    def test_escribir_figura_y_estado_son_atomicos(self):
        from especialistas import figuras_kit
        codigo = "export function crearFigura({ THREE }) { return { actualizar() {} }; }\n"
        with patch("os.replace", wraps=os.replace) as reemplazo:
            figuras_kit.escribir_figura(self.kit, "estacion1", codigo, 3)
            figuras_kit.escribir_estado(self.kit, {"estacion1": 3}, False)
        self.assertEqual(reemplazo.call_count, 2)
        carpeta = Path(self.kit) / "figuras"
        self.assertEqual(sorted(p.name for p in carpeta.iterdir()), ["estacion1.js", "estado.js"],
                         "sin temporales sueltos")
        self.assertIn('("estacion1", 3, function', (carpeta / "estacion1.js").read_text(encoding="utf-8").replace("DARK_FIGURA", ""))
        self.assertEqual((carpeta / "estado.js").read_text(encoding="utf-8"),
                         'window.DARK_FIGURAS_ESTADO({"versiones": {"estacion1": 3}, "terminado": false});\n')


class _BuscadorFalso:
    """Entrega fotos de verdad (PNG generados con Pillow) y anota su crédito."""

    def __init__(self, fallan=()):
        self.creditos, self.fallan, self.pedidas = [], set(fallan), []

    def reiniciar(self):
        self.creditos = []

    def obtener(self, consulta, destino_base, **_):
        from PIL import Image
        self.pedidas.append(consulta)
        if consulta in self.fallan:
            return None
        ruta = f"{destino_base}.png"
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (2400, 1600), (40, 90, 160)).save(ruta)
        self.creditos.append({"texto": f"Foto de Ana en Pexels ({consulta[:8]})", "url": ""})
        return ruta


MUNDO_CON_FOTOS = json.dumps({
    "titulo": "Cumbre Andina", "tipografia": "calida", "ambiente": "niebla", "recorrido": "descenso",
    "paleta": {"fondo": "#0a0a0f", "texto": "#e0e0e0", "acento": "#4ea8de",
               "colores": ["#1f3a71", "#8ab6d6", "#b0c4de"]},
    "estaciones": [
        {"titulo": "Cumbre Andina", "texto": "Amanecer en la cumbre.",
         "objeto": {"tipo": "nebulosa", "variante": "velo"}},
        {"titulo": "Las cumbres", "texto": "Seis mil metros sobre el mar.",
         "objeto": {"tipo": "fotos", "variante": "constelacion", "fotos": [
             {"consulta": "aconcagua summit sunrise", "titulo": "Aconcagua", "breve": "6.961 m"},
             {"consulta": "andes glacier blue ice", "titulo": "Glaciar", "breve": "Hielo azul"},
             {"consulta": "mountain climber ridge", "titulo": "La arista", "breve": "Último tramo"}]}},
        {"titulo": "Reserva", "texto": "Escríbenos.", "objeto": {"tipo": "terreno", "variante": "picos"},
         "llamada": {"texto": "Solicita información", "enlace": "mailto:hola@cumbre.test"}},
    ],
}, ensure_ascii=False)


class PruebasFotosYVariedad(PruebasWebInmersiva):
    """Fotos reales en el mundo, y que cada web tenga su propia forma."""

    def test_las_fotos_viajan_comprimidas_como_datos_y_como_jpg(self):
        coder = self.coder(MUNDO_CON_FOTOS)
        coder._buscador_imagenes = _BuscadorFalso()
        mensaje = self.generar(coder)
        self.assertIn("3 estaciones", mensaje)
        carpeta = Path(coder.ultima_carpeta_proyecto)
        datos = (carpeta / "kit" / "fotos.js").read_text(encoding="utf-8")
        self.assertTrue(datos.startswith("window.FOTOS_DEL_MUNDO = "))
        self.assertEqual(datos.count("data:image/jpeg;base64,"), 3)
        from PIL import Image
        with Image.open(carpeta / "fotos" / "f1.jpg") as foto:
            self.assertLessEqual(max(foto.size), 1600, "comprimida a tamaño web")
        self.assertFalse(list((carpeta / "fotos").glob("*_original*")), "la original no se queda")
        indice = (carpeta / "index.html").read_text(encoding="utf-8")
        self.assertIn('<script src="kit/fotos.js"></script>', indice)
        self.assertIn('<img src="fotos/f2.jpg" alt="Glaciar"', indice)
        self.assertIn('<p class="creditos">Fotos: Foto de Ana en Pexels', indice)
        mundo = json.loads(re.search(r'<script id="mundo" type="application/json">(.*?)</script>',
                                     indice, re.S).group(1))
        foto = mundo["estaciones"][1]["objeto"]["fotos"][0]
        self.assertEqual((foto["id"], foto["archivo"]), ("f1", "fotos/f1.jpg"))
        self.assertIn("Pexels", foto["credito"])
        self.assertEqual((mundo["ambiente"], mundo["recorrido"]), ("niebla", "descenso"))
        self.assertGreater(mundo["semilla"], 0, "cada web nace con su propia semilla")

    def test_sin_fotos_suficientes_el_objeto_se_queda_en_cielo_y_se_avisa(self):
        coder = self.coder(MUNDO_CON_FOTOS)
        coder._buscador_imagenes = _BuscadorFalso(fallan={"andes glacier blue ice", "mountain climber ridge"})
        mensaje = self.generar(coder)
        self.assertIn("no encontré fotos para «Las cumbres»", mensaje)
        carpeta = Path(coder.ultima_carpeta_proyecto)
        self.assertFalse((carpeta / "kit" / "fotos.js").exists())
        indice = (carpeta / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("kit/fotos.js", indice)

    def test_dos_webs_no_comparten_semilla(self):
        semillas = set()
        for _ in range(2):
            coder = self.coder(MUNDO_JSON)
            self.generar(coder)
            estado = json.loads((Path(coder.ultima_carpeta_proyecto) / ".dark_project.json")
                                .read_text(encoding="utf-8"))
            semillas.add(estado["semilla"])
        self.assertEqual(len(semillas), 2)

    def test_una_web_distinta_evita_los_objetos_de_la_anterior(self):
        coder = self.coder(MUNDO_JSON)
        self.generar(coder)  # web A: nebulosa:nube y cristal:racimo

        otro_spec = self.raiz / "faro.md"
        otro_spec.write_text(SPEC_INMERSIVA.replace("Cumbre Andina", "Faro del Sur"),
                             encoding="utf-8")
        coder._llamar_online = Mock(side_effect=lambda *a, **k: (
            True, MUNDO_JSON.replace("Cumbre Andina", "Faro del Sur")))
        coder.tool_escribir_codigo(tarea="(plan)", ruta_destino=str(self.raiz),
                                   contenido_md=str(otro_spec))
        pedido = coder._llamar_online.call_args_list[0].args[0]
        self.assertIn("cristal:racimo", pedido)
        self.assertIn("nebulosa:nube", pedido)

    def test_rehacer_la_misma_web_no_cuenta_como_repetirse(self):
        coder = self.coder(MUNDO_JSON, MUNDO_JSON)
        self.generar(coder)
        self.generar(coder)
        pedido = coder._llamar_online.call_args_list[1].args[0]
        self.assertNotIn("Combinaciones objeto:variante", pedido)

    def test_el_catalogo_que_ve_el_modelo_nombra_cada_variante(self):
        from contratos.especialista import VARIANTES
        from especialistas.especialista_codigo import _FORMA_MUNDO
        for tipo, variantes in VARIANTES.items():
            if tipo == "ninguno":
                continue
            self.assertIn(f"{tipo} ({' | '.join(variantes)})", _FORMA_MUNDO)
        # La base «nebulosa» de la figura no puede confundirse con el objeto «nebulosa» de siempre.
        indice_figura = _FORMA_MUNDO.index("figura (")
        bloque_figura = _FORMA_MUNDO[indice_figura:_FORMA_MUNDO.index("\n", indice_figura)]
        self.assertTrue("base" in bloque_figura.lower() or "biblioteca" in bloque_figura.lower())

    def test_un_hallazgo_de_la_revision_visual_se_dice_en_el_mensaje(self):
        coder = self.coder(MUNDO_JSON, MUNDO_JSON, MUNDO_JSON)
        coder._revisar_visualmente = Mock(return_value={
            "revisado": True, "motivo_sin_revisar": None, "aprobado": False,
            "hallazgos": ["el título tapa la foto"], "errores_consola": [], "capturas": ["x.png"]})
        mensaje = self.generar(coder)
        self.assertIn("Quedó pendiente: el título tapa la foto", mensaje)
        self.assertEqual(coder._revisar_visualmente.call_count, 3)
        estado = json.loads((Path(coder.ultima_carpeta_proyecto) / ".dark_project.json")
                            .read_text(encoding="utf-8"))
        self.assertTrue(estado["revision_visual"]["revisado"])

    def test_un_hallazgo_de_la_revision_visual_no_tapa_el_aviso_de_estilo(self):
        con_relleno = MUNDO_JSON.replace("Amanecer en la cumbre.", "Bienvenido a la cumbre.")
        coder = self.coder(con_relleno, con_relleno, con_relleno,
                           MUNDO_JSON, MUNDO_JSON, MUNDO_JSON)
        coder._revisar_visualmente = Mock(return_value={
            "revisado": True, "motivo_sin_revisar": None, "aprobado": False,
            "hallazgos": ["el contraste es bajo"], "errores_consola": [], "capturas": []})
        mensaje = self.generar(coder)
        self.assertIn("Revisa el texto", mensaje)
        self.assertIn("Quedó pendiente: el contraste es bajo", mensaje)


SPEC_REACT = """# Especificación: Bitácora

## 1. Visión
Una app de notas personales.

## 2. Usuarios y escenarios
Alguien que anota pendientes y notas rápidas.

## 3. Pantallas y flujo
- Notas

## 4. Datos
Las notas se guardan en localStorage y sobreviven a recargar. Datos iniciales: una nota titulada «Ideas para el viaje», con texto «Rutas por el norte». También se admite el título «Ideas para el fin de semana».

## 5. Funcionalidades
- MVP: ver y añadir notas.

## 6. Dirección visual
Oscura y técnica, con densidad compacta, cabecera dividida, formas angulares y acento verde lima.

## 7. Stack
React con Vite y TypeScript.

## 8. Criterios de aceptación
- Se puede añadir una nota y verla en la lista.
- La nota añadida sigue ahí después de recargar.

## 9. Fuera de alcance
Sincronizar en la nube.
"""

SPEC_REACT_CONTRADICTORIA = SPEC_REACT.replace(
    "- MVP: ver y añadir notas.",
    "- MVP: ver y añadir notas con carrito y checkout.").replace(
    "Sincronizar en la nube.", "Carrito y checkout.")

SPEC_REACT_CON_COBERTURA = SPEC_REACT.replace(
    "- MVP: ver y añadir notas.",
    "- MVP: búsqueda de notas, carrito, checkout y acceso-local.")

SPEC_REACT_OBJETOS_3D = SPEC_REACT.replace(
    "Una app de notas personales.",
    "Una tienda local de componentes para PC.").replace(
    "- Notas",
    "- Inicio: CPU, GPU y RAM flotantes.\n- Acceso: panel de registro integrado en una CPU.").replace(
    "- MVP: ver y añadir notas.",
    "- MVP: CPU, GPU y RAM flotantes y seleccionables con animaciones 3D. "
    "La CPU del panel de registro avanza desde el fondo hacia el frente.").replace(
    "Oscura y técnica, con densidad compacta, cabecera dividida, formas angulares y acento verde lima.",
    "Fondo violeta, hardware técnico y selección 3D visible.").replace(
    "- Se puede añadir una nota y verla en la lista.",
    "- Los objetos 3D cambian de posición al seleccionarse y el panel pertenece a la CPU.")


APP_JSON = json.dumps({
    "titulo": "Bitácora", "descripcion": "Notas rápidas.", "personalidad": "tecnica",
    "navegacion": "superior", "fondo3d": True, "persistencia": True,
    "clave_almacenamiento": "bitacora_notas",
    "direccion_visual": {
        "densidad": "compacta", "cabecera": "division", "forma": "angular",
        "paleta": {"fondo": "#111411", "texto": "#edf0e6", "acento": "#b7e36b", "linea": "#31382d"},
    },
    "modelos": [{
        "id": "notas", "titulo": "Notas",
        "registros": [{"origen": "plan", "valores": {
            "titulo": "Ideas para el viaje", "texto": "Rutas por el norte"}}],
        "campos": [
            {"id": "titulo", "etiqueta": "Título", "tipo": "texto", "obligatorio": True},
            {"id": "texto", "etiqueta": "Texto", "tipo": "area"},
        ],
    }],
    "secciones": [
        {"id": "notas", "titulo": "Notas", "bloques": [
            {"tipo": "estadisticas", "indicadores": [{
                "etiqueta": "Notas", "formato": "numero",
                "calculo": {"operacion": "conteo", "modelo": "notas"}}]},
            {"tipo": "lista", "vacio": "Todavía no hay notas.", "modelo": "notas",
             "campo_titulo": "titulo", "campo_detalle": "texto"},
            {"tipo": "formulario", "boton_abrir": "Nueva nota", "modelo": "notas",
             "campos": ["titulo", "texto"]},
        ]},
    ],
}, ensure_ascii=False)


class PruebasAppReact(unittest.TestCase):
    """El coder compone la app (JSON) y el kit la convierte en proyecto React."""

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory(dir=RAIZ)
        self.addCleanup(self.temporal.cleanup)
        self.raiz = Path(self.temporal.name)
        self.spec = self.raiz / "bitacora.md"
        self.spec.write_text(SPEC_REACT, encoding="utf-8")

    def coder(self, *respuestas):
        coder = EspecialistaCodigo(chat_provider=Mock())
        cola = list(respuestas)
        coder._llamar_online = Mock(side_effect=lambda *a, **k: (True, cola.pop(0)))
        coder._liberar_coder = Mock()
        coder._ruta_variedad_apps = str(self.raiz / "apps_variedad.json")
        coder._ruta_ultimo_proyecto = str(self.raiz / "coder_ultimo_proyecto.json")
        return coder

    def generar(self, coder):
        return coder.tool_escribir_codigo(
            tarea="(plan)", ruta_destino=str(self.raiz), contenido_md=str(self.spec))

    def test_un_plan_con_servidor_local_trae_su_servidor_y_arranca(self):
        """Bloque F1: el plan pide servidor; el completado lo activa, el ensamblado copia
        el servidor genérico y Node lo arranca con la API sobre SQLite."""
        self.spec.write_text(SPEC_REACT.replace(
            "React con Vite y TypeScript.",
            "React con servidor local: las notas viven en una base de datos SQLite."),
            encoding="utf-8")
        coder = self.coder(APP_JSON)
        self.generar(coder)
        carpeta = Path(coder.ultima_carpeta_proyecto)
        app = json.loads((carpeta / "src" / "app.json").read_text(encoding="utf-8"))
        self.assertEqual(app["servidor"], {"activo": True})
        servidor = (carpeta / "servidor" / "servidor.ts").read_text(encoding="utf-8")
        self.assertIn('from "../src/kit/datos.ts"', servidor)
        paquete = json.loads((carpeta / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(paquete["scripts"]["start"], "node servidor/servidor.ts")
        if not shutil.which("node"):
            self.skipTest("Node no está instalado")
        (carpeta / "dist").mkdir()
        (carpeta / "dist" / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
        proceso, url, error = coder._iniciar_servidor_app(str(carpeta))
        self.assertEqual(error, "")
        try:
            with urllib.request.urlopen(url + "api/estado", timeout=5) as respuesta:
                estado = json.loads(respuesta.read().decode("utf-8"))
            self.assertEqual(estado["datos"]["notas"][0]["valores"]["titulo"], "Ideas para el viaje")
            self.assertIsNone(estado["sesion"])
        finally:
            coder._detener_servidor_app(proceso)
        self.assertFalse((carpeta / "datos" / "app.db").exists(),
                         "la revisión usa una base en memoria")

    def test_el_contrato_exige_el_servidor_que_el_plan_pide(self):
        from contratos.especialista import validar_app
        plan = SPEC_REACT.replace("React con Vite y TypeScript.",
                                  "React con servidor local y base de datos SQLite.")
        _, errores = validar_app(json.loads(APP_JSON), plan_texto=plan)
        self.assertIn('el plan pide servidor: declara «servidor»: {"activo": true}', errores)
        con_servidor = json.loads(APP_JSON) | {"servidor": {"activo": True}}
        app, errores = validar_app(con_servidor, plan_texto=plan)
        self.assertNotIn('el plan pide servidor: declara «servidor»: {"activo": true}', errores)
        self.assertEqual(app["servidor"], {"activo": True})
        _, errores = validar_app(json.loads(APP_JSON) | {"servidor": "sí"})
        self.assertIn("«servidor» debe ser un objeto con «activo»: true o false", errores)
        sin = SPEC_REACT.replace("React con Vite y TypeScript.", "React con Vite, sin servidor.")
        _, errores = validar_app(json.loads(APP_JSON), plan_texto=sin)
        self.assertFalse(any("servidor" in e for e in errores), errores)

    def test_el_acceso_se_graba_en_la_tapa_de_la_cpu(self):
        """F4: el panel3d de una CPU se monta como DOM real en su tapa (CSS3D) y la
        cámara vuela hasta ella; Volver o Escape lo deshacen."""
        kit = DARK_PYTHON / "especialistas" / "kit" / "apps"
        fondo = (kit / "Fondo.tsx").read_text(encoding="utf-8")
        cascaron = (kit / "Cascaron.tsx").read_text(encoding="utf-8")
        app = (kit / "App.tsx").read_text(encoding="utf-8")
        self.assertIn("new CSS3DObject(tapa)", fondo)
        self.assertIn("css?.render(escena, camara)", fondo)
        self.assertIn('data-capacidad="panel3d-grabar"', cascaron)
        self.assertIn('data-capacidad="panel3d-volver"', cascaron)
        self.assertIn('evento.key === "Escape"', cascaron)
        self.assertIn("createPortal(", cascaron)
        self.assertIn("document.body.dataset.grabado", app)
        # Prueba en vivo: al enfocar un campo de la tapa, el navegador desplazaba el
        # contenedor CSS3D (overflow: hidden) y el panel se descuadraba 194 px.
        self.assertIn('css.domElement.addEventListener("scroll", sinDesplazar)', fondo)

    def test_el_revisor_comprueba_las_apps_con_servidor(self):
        """La revisión de una app con servidor lee la API (espejo solo en la ventana de
        revisión), comprueba el acceso antes que lo que necesita sesión, espera que la
        sesión siga tras recargar y siembra el catálogo vacío con su propio crud."""
        revisor = (DARK_PYTHON / "especialistas" / "kit" / "revisor" / "capturar.js").read_text(
            encoding="utf-8")
        self.assertIn("function codigoEspejoServidor(app)", revisor)
        self.assertIn("if (conServidor) await win.webContents.executeJavaScript(codigoEspejoServidor", revisor)
        self.assertIn("(b.tipo === 'acceso-local') - (a.tipo === 'acceso-local')", revisor)
        self.assertIn("la sesión del servidor no se conservó al recargar", revisor)
        self.assertIn("const sembrarCatalogo = async (accion)", revisor)

    def test_sin_servidor_el_proyecto_no_lo_trae(self):
        coder = self.coder(APP_JSON)
        self.generar(coder)
        carpeta = Path(coder.ultima_carpeta_proyecto)
        self.assertFalse((carpeta / "servidor").exists())
        app = json.loads((carpeta / "src" / "app.json").read_text(encoding="utf-8"))
        self.assertNotIn("servidor", app)

    def test_la_raiz_no_tapa_el_fondo_3d(self):
        kit = DARK_PYTHON / "especialistas" / "kit" / "apps"
        css = (kit / "Cascaron.css").read_text(encoding="utf-8")
        raiz = re.search(r"\.raiz-app\s*\{([^}]*)\}", css, re.S)
        self.assertIsNotNone(raiz)
        self.assertRegex(raiz.group(1), r"background:\s*transparent\s*;")

    def test_los_controles_heredan_el_esquema_de_la_paleta(self):
        kit = DARK_PYTHON / "especialistas" / "kit" / "apps"
        app = (kit / "App.tsx").read_text(encoding="utf-8")
        css = (kit / "Cascaron.css").read_text(encoding="utf-8")
        self.assertIn('setProperty("--esquema", esquemaSegunFondo(paleta.fondo))', app)
        self.assertIn("color-scheme: var(--esquema);", css)
        self.assertNotIn("color-scheme: dark;", css)

    def test_el_aviso_de_guardado_usa_el_acento_de_la_paleta(self):
        kit = DARK_PYTHON / "especialistas" / "kit" / "apps"
        css = (kit / "Cascaron.css").read_text(encoding="utf-8")
        aviso = re.search(r"\.aviso-guardado\s*\{([^}]*)\}", css, re.S)
        self.assertIsNotNone(aviso)
        self.assertRegex(aviso.group(1), r"color:\s*var\(--accent\)\s*;")

    def test_un_plan_de_react_produce_un_proyecto_instalable(self):
        coder = self.coder(APP_JSON)
        mensaje = self.generar(coder)
        self.assertIn("1 pantallas", mensaje)
        self.assertIn("Necesito confirmación", mensaje)
        carpeta = Path(coder.ultima_carpeta_proyecto)
        paquete = json.loads((carpeta / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(paquete["name"], "bitacora")
        self.assertIn("react", paquete["dependencies"])
        self.assertIn("three", paquete["dependencies"])
        indice = (carpeta / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>Bitácora</title>", indice)
        src = carpeta / "src"
        for nombre in ("main.tsx", "App.tsx", "app.json"):
            self.assertTrue((src / nombre).is_file(), nombre)
        kit = src / "kit"
        for nombre in ("Fondo.tsx", "Fondo.css", "Cascaron.tsx", "Cascaron.css", "tokens.css",
                       "fuentes.css", "datos.ts"):
            self.assertTrue((kit / nombre).is_file(), nombre)
        self.assertTrue((carpeta / "tests" / "datos.test.ts").is_file())
        tokens = (kit / "tokens.css").read_text(encoding="utf-8")
        self.assertIn('[data-p="tecnica"]', tokens)
        self.assertIn('[data-p="sobria"]', tokens)
        self.assertIn('[data-p="calida"]', tokens)
        fondo = (kit / "Fondo.tsx").read_text(encoding="utf-8")
        self.assertIn("setClearColor(paleta.fondo, 1)", fondo)
        self.assertIn("color: paleta.acento", fondo)
        for simbolo in ("construirCpu", "construirGpu", "construirRam", "THREE.Raycaster"):
            self.assertIn(simbolo, fondo)
        self.assertIn("data-seleccionar-objeto", fondo)
        self.assertIn("data-objeto3d", fondo)
        cascaron = (kit / "Cascaron.tsx").read_text(encoding="utf-8")
        for tipo in ("tabla", "grafico", "progreso", "agenda", "kanban", "panel3d"):
            self.assertIn(f'bloque.tipo === "{tipo}"', cascaron)
        self.assertIn("guardarAlmacen(app, datos)", cascaron)
        self.assertIn("data-panel3d", cascaron)
        fuentes = sorted(p.name for p in (kit / "fuentes").iterdir())
        self.assertTrue(fuentes and all(n.startswith("space-grotesk") or n.startswith("jetbrains")
                                        for n in fuentes), "solo viajan las fuentes de la personalidad elegida")
        licencias = (carpeta / "LICENCIAS.txt").read_text(encoding="utf-8")
        self.assertIn("MIT", licencias)
        self.assertIn("SIL Open Font License", licencias)
        app = json.loads((src / "app.json").read_text(encoding="utf-8"))
        self.assertEqual(app["navegacion"], "superior")
        self.assertTrue(app["persistencia"])
        self.assertEqual(app["modelos"][0]["id"], "notas")
        self.assertEqual(len(app["secciones"][0]["bloques"]), 3)
        variedad = json.loads((self.raiz / "apps_variedad.json").read_text(encoding="utf-8"))
        self.assertIn("tecnica:superior:con 3D", variedad[0]["firma"])
        self.assertIn(":compacta:division:angular:", variedad[0]["firma"])
        self.assertIn("#111411", variedad[0]["firma"])
        vite = (carpeta / "vite.config.ts").read_text(encoding="utf-8")
        self.assertIn('base: "./"', vite)
        estado = json.loads((carpeta / ".dark_project.json").read_text(encoding="utf-8"))
        self.assertEqual((estado["estado"], estado["tipo"]),
                         ("pendiente_confirmacion_instalacion", "app_react"))
        self.assertIn("src/kit/datos.ts", estado["archivos"])
        self.assertIn("tests/datos.test.ts", estado["archivos"])
        self.assertEqual(estado["mapa"]["pantallas"][0]["nombre"], "Notas")
        self.assertIn("Ideas para el viaje", estado["mapa"]["piezas"][1]["alias"])
        self.assertEqual(estado["mapa"]["piezas"][1]["selector_css"],
                         'main.contenido[data-pantalla="notas"] [data-bloque="notas-1"]')
        cascaron = (carpeta / "src" / "kit" / "Cascaron.tsx").read_text(encoding="utf-8")
        self.assertIn("data-pantalla={seccion.id}", cascaron)
        self.assertIn("data-bloque={`${seccion.id}-${indice}`}", cascaron)

    def test_mapa_app_no_expone_el_motor_ni_sus_pruebas(self):
        mapa = EspecialistaCodigo._mapa_app(json.loads(APP_JSON))
        self.assertNotIn("src/kit/datos.ts", mapa["archivos"])
        self.assertNotIn("tests/datos.test.ts", mapa["archivos"])
        for relativo in ("src/kit/datos.ts", "tests/datos.test.ts",
                         "src/kit/./datos.ts", "SRC/KIT/DATOS.TS"):
            with self.subTest(archivo=relativo):
                ruta, absoluta = EspecialistaCodigo._archivo_edicion(
                    str(self.raiz), {"archivo": relativo}, "cambiar el motor")
                self.assertIsNone(ruta)
                self.assertIsNone(absoluta)

    def test_una_app_distinta_recibe_las_combinaciones_anteriores(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder(APP_JSON)
        coder._anotar_variedad_app("huella-anterior", json.loads(APP_JSON))

        coder._componer_app(leer_especificacion(SPEC_REACT), huella="huella-nueva")

        pedido = coder._llamar_online.call_args.args[0]
        self.assertIn("Combinaciones de presentación usadas en otras apps", pedido)
        self.assertIn("tecnica:superior:con 3D", pedido)
        self.assertIn(":compacta:division:angular:", pedido)

    def test_la_composicion_rechaza_registros_ajenos_al_plan(self):
        from contratos.especialista import leer_especificacion
        inventado = json.loads(APP_JSON)
        inventado["modelos"][0]["registros"][0]["valores"]["titulo"] = "Saldo inventado"
        coder = self.coder(*(json.dumps(inventado, ensure_ascii=False) for _ in range(3)))

        app, errores = coder._componer_app(leer_especificacion(SPEC_REACT))

        self.assertIsNone(app)
        self.assertTrue(any("no consta en el plan aprobado" in error for error in errores), errores)

    def test_la_misma_app_puede_repetir_su_combinacion(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder(APP_JSON)
        coder._anotar_variedad_app("misma-huella", json.loads(APP_JSON))

        coder._componer_app(leer_especificacion(SPEC_REACT), huella="misma-huella")

        pedido = coder._llamar_online.call_args.args[0]
        self.assertNotIn("Combinaciones de presentación usadas en otras apps", pedido)

    def test_el_prompt_separa_el_id_tecnico_de_columna_del_id_de_dato(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder(APP_JSON)

        coder._componer_app(leer_especificacion(SPEC_REACT))

        pedido = coder._llamar_online.call_args.args[0]
        self.assertIn("El «id» de cada columna es una clave técnica", pedido)
        self.assertIn("El id de un registro es un valor de celda", pedido)

    def test_el_prompt_exige_referencias_exactas_a_modelos_y_campos(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder(APP_JSON)

        coder._componer_app(leer_especificacion(SPEC_REACT))

        pedido = coder._llamar_online.call_args.args[0]
        self.assertIn("Toda referencia posterior usa sus ids exactos", pedido)
        for clave in ("modelo", "campo", "eje_x", "campo_titulo", "campo_detalle",
                      "campo_nota", "campo_fecha", "campo_hora", "campo_columna",
                      "columnas", "calculo.campo"):
            self.assertIn(clave, pedido)
        self.assertIn("deben existir en el modelo indicado", pedido)

    def test_el_prompt_enseña_el_catalogo_cerrado_de_acciones(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder(APP_JSON)

        coder._componer_app(leer_especificacion(SPEC_REACT))

        pedido = coder._llamar_online.call_args.args[0]
        for accion in ("crud", "busqueda", "carrito", "checkout", "acceso-local",
                       "mensajes_locales", "enlace"):
            self.assertIn(accion, pedido)
        self.assertIn("referencia", pedido)
        self.assertIn("entero", pedido)
        self.assertIn("decimales", pedido)
        for clave in ("objetos3d", "panel3d", "cpu", "gpu", "ram", "seleccionable"):
            self.assertIn(clave, pedido)

    def test_el_prompt_enseña_objetos_3d_y_panel_integrado(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder(APP_JSON)

        coder._componer_app(leer_especificacion(SPEC_REACT))

        pedido = coder._llamar_online.call_args.args[0]
        for clave in ("objetos3d", "panel3d", "cpu", "gpu", "ram", "seleccionable"):
            self.assertIn(clave, pedido)
        self.assertIn("acceso-local", pedido)

    def test_la_composicion_no_omite_los_objetos_3d_del_mvp(self):
        from contratos.especialista import leer_especificacion
        self.spec.write_text(SPEC_REACT_OBJETOS_3D, encoding="utf-8")
        coder = self.coder(*(APP_JSON for _ in range(3)))

        with patch("builtins.print"):
            app, errores = coder._componer_app(leer_especificacion(SPEC_REACT_OBJETOS_3D))

        self.assertIsNone(app)
        texto = "\n".join(errores)
        for tipo in ("cpu", "gpu", "ram"):
            self.assertIn(f"objeto 3D {tipo}", texto)
        self.assertIn("seleccionable", texto)
        self.assertIn("panel3d", texto)

    def test_la_sonda_declara_y_comprueba_los_objetos_3d(self):
        sonda = (DARK_PYTHON / "especialistas" / "kit" / "revisor" / "capturar.js").read_text(
            encoding="utf-8")
        self.assertIn("objetos3d:", sonda)
        self.assertIn("comprobarObjetos3d", sonda)
        self.assertIn("data-seleccionar-objeto", sonda)
        self.assertIn("data-objeto3d", sonda)

    def test_la_composicion_exige_las_capacidades_declaradas_por_el_mvp(self):
        from contratos.especialista import leer_especificacion
        self.spec.write_text(SPEC_REACT_CON_COBERTURA, encoding="utf-8")
        coder = self.coder(*(APP_JSON for _ in range(3)))

        with patch("builtins.print"):
            app, errores = coder._componer_app(leer_especificacion(SPEC_REACT_CON_COBERTURA))

        self.assertIsNone(app)
        texto = "\n".join(errores)
        for accion in ("busqueda", "carrito", "checkout", "acceso-local"):
            self.assertIn(accion, texto)

    def test_la_composicion_no_convierte_fuera_de_alcance_en_requisitos(self):
        from contratos.especialista import leer_especificacion
        especificacion = SPEC_REACT.replace("Sincronizar en la nube.", "Checkout y carrito.")
        coder = self.coder(*(APP_JSON for _ in range(3)))

        app, errores = coder._componer_app(leer_especificacion(especificacion))

        self.assertIsNotNone(app, errores)
        self.assertEqual(errores, ())
        pedido = coder._llamar_online.call_args.args[0]
        self.assertIn("## Fuera de alcance", pedido)

    def test_un_plan_contradictorio_no_gasta_llamadas_de_composicion(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder(APP_JSON)

        app, errores = coder._componer_app(leer_especificacion(SPEC_REACT_CONTRADICTORIA))

        self.assertIsNone(app)
        self.assertTrue(any("contradic" in error.lower() for error in errores), errores)
        coder._llamar_online.assert_not_called()

    def test_react_no_cambia_su_estado_si_falla_el_guardado(self):
        kit = DARK_PYTHON / "especialistas" / "kit" / "apps"
        cascaron = (kit / "Cascaron.tsx").read_text(encoding="utf-8")
        inicio = cascaron.index("function useAlmacen")
        bloque = cascaron[inicio:cascaron.index("\nfunction Estadisticas", inicio)]
        self.assertIn("if (error)", bloque)
        error = bloque.index("const error = guardarAlmacen")
        condicional = bloque.index("if (error)", error)
        actual = bloque.index("actual.current = siguiente")
        estado = bloque.index("setEstado(siguiente)")
        self.assertLess(condicional, actual)
        self.assertLess(actual, estado)
        self.assertIn("return error", bloque[condicional:actual])

    def test_instalar_y_compilar_queda_detras_de_confirmar_accion(self):
        coder = self.coder(APP_JSON)
        coder._confirmar_instalacion = Mock(return_value="¿Autoriza instalar?")
        self.assertEqual(self.generar(coder), "¿Autoriza instalar?")
        ejecutar = coder._confirmar_instalacion.call_args.args[0]
        self.assertTrue(callable(ejecutar))
        coder._comando_npm = Mock()
        coder._confirmar_instalacion.assert_called_once()
        coder._comando_npm.assert_not_called()

    def _proyecto_app_completo(self, coder):
        from contratos.especialista import validar_app
        app, errores = validar_app(json.loads(APP_JSON), plan_texto=self.spec.read_text(encoding="utf-8"))
        self.assertFalse(errores)
        carpeta = self.raiz / "proyecto"
        (carpeta / "src").mkdir(parents=True)
        (carpeta / "src" / "app.json").write_text(
            json.dumps(app, ensure_ascii=False, indent=1), encoding="utf-8")
        estado = {
            "version": 1, "tipo": "app_react", "estado": "completo",
            "especificacion": str(self.spec), "archivos": ["src/app.json"],
            "mapa": coder._mapa_app(app),
        }
        (carpeta / ".dark_project.json").write_text(
            json.dumps(estado, ensure_ascii=False), encoding="utf-8")
        coder.ultima_carpeta_proyecto = str(carpeta)
        return carpeta

    def test_coder_pregunta_si_no_identifica_la_pieza_y_anota_la_busqueda(self):
        coder = self.coder('{"destino": null, "pregunta": "¿Qué bloque?"}')
        carpeta = self._proyecto_app_completo(coder)
        ruta = carpeta / "src" / "app.json"
        antes = ruta.read_text(encoding="utf-8")

        salida = coder.modificar_ultimo_proyecto("cambie el indicador no existente")

        self.assertIn("¿Cuál desea cambiar?", salida)
        self.assertEqual(ruta.read_text(encoding="utf-8"), antes)
        estado = json.loads((carpeta / ".dark_project.json").read_text(encoding="utf-8"))
        self.assertEqual(estado["busquedas_edicion"][-1]["resultado"], "pregunta")
        self.assertTrue(estado["pendiente_edicion"]["candidatos"])

    def test_mapa_inmersivo_localiza_estaciones_y_objetos_3d(self):
        mundo = {"estaciones": [{
            "indice": "01 · Inicio", "titulo": "Inicio",
            "objeto": {"tipo": "hipercubo", "variante": "teseracto",
                       "ficha": {"titulo": "La estructura", "breve": "Geometría"}},
        }]}
        mapa = EspecialistaCodigo._mapa_mundo(mundo)
        objeto = next(pieza for pieza in mapa["piezas"] if pieza["tipo"] == "objeto 3D")
        self.assertEqual(mapa["pantallas"][0]["archivo"], "index.html")
        self.assertIn("teseracto", objeto["alias"])
        self.assertEqual(objeto["ruta_json"], "/estaciones/0/objeto")
        relativo, _ = EspecialistaCodigo._archivo_edicion(
            str(self.raiz), objeto, "mueva el teseracto")
        self.assertEqual(relativo, "index.html")

    def test_mapa_inmersivo_apunta_a_ficha_satelites_y_fotos(self):
        mundo = {"estaciones": [{
            "indice": "01 · Inicio", "titulo": "Inicio",
            "objeto": {
                "tipo": "hipercubo",
                "ficha": {"titulo": "La estructura"},
                "satelites": [{"titulo": "La órbita"}],
                "fotos": [{"titulo": "El reflejo"}],
            },
        }]}

        mapa = EspecialistaCodigo._mapa_mundo(mundo)
        rutas = {pieza["tipo"]: pieza["ruta_json"] for pieza in mapa["piezas"]}

        self.assertEqual(rutas["ficha"], "/estaciones/0/objeto/ficha")
        self.assertEqual(rutas["satelite-0"], "/estaciones/0/objeto/satelites/0")
        self.assertEqual(rutas["foto-0"], "/estaciones/0/objeto/fotos/0")

    def test_cambio_puntual_unico_se_compila_y_actualiza_el_mapa(self):
        coder = self.coder(json.dumps({
            "buscar": "Ideas para el viaje", "reemplazar": "Ideas para el fin de semana",
            "pregunta": "",
        }, ensure_ascii=False))
        carpeta = self._proyecto_app_completo(coder)
        coder._presupuesto_para_build = Mock(return_value=(True, ""))
        coder._comando_npm = Mock(return_value={"ok": True, "error": ""})
        coder._revisar_app_compilada = Mock(return_value={
            "revisado": True, "aprobado": True, "hallazgos": []})

        salida = coder.modificar_ultimo_proyecto("cambie Ideas para el viaje")

        ruta = carpeta / "src" / "app.json"
        app = json.loads(ruta.read_text(encoding="utf-8"))
        self.assertEqual(app["modelos"][0]["registros"][0]["valores"]["titulo"],
                         "Ideas para el fin de semana")
        self.assertEqual(coder._comando_npm.call_args_list, [
            call(str(carpeta), "probar", 120), call(str(carpeta), "compilar", 240)])
        coder._revisar_app_compilada.assert_called_once()
        self.assertIn("React compiló correctamente", salida)
        estado = json.loads((carpeta / ".dark_project.json").read_text(encoding="utf-8"))
        self.assertIn("Ideas para el fin de semana", estado["mapa"]["piezas"][1]["alias"])
        self.assertEqual(estado["busquedas_edicion"][-1]["resultado"], "aplicado")
        self.assertFalse(Path(str(ruta) + ".dark_bak").exists())

    def test_cambio_puntual_no_inventa_registros_ajenos_al_plan(self):
        coder = self.coder(json.dumps({
            "buscar": "Ideas para el viaje", "reemplazar": "Saldo inventado",
            "pregunta": "",
        }, ensure_ascii=False))
        carpeta = self._proyecto_app_completo(coder)
        coder._presupuesto_para_build = Mock(return_value=(True, ""))
        coder._comando_npm = Mock(return_value={"ok": True, "error": ""})
        ruta = carpeta / "src" / "app.json"
        antes = ruta.read_text(encoding="utf-8")

        salida = coder.modificar_ultimo_proyecto("cambie Ideas para el viaje")

        self.assertIn("contrato de la app", salida)
        self.assertEqual(ruta.read_text(encoding="utf-8"), antes)
        coder._comando_npm.assert_not_called()
        estado = json.loads((carpeta / ".dark_project.json").read_text(encoding="utf-8"))
        self.assertEqual(estado["busquedas_edicion"][-1]["resultado"], "app_json_invalido")

    def test_cambio_puntual_restaura_el_archivo_si_falla_el_build(self):
        coder = self.coder(json.dumps({
            "buscar": "Ideas para el viaje", "reemplazar": "Ideas para el fin de semana",
            "pregunta": "",
        }, ensure_ascii=False))
        carpeta = self._proyecto_app_completo(coder)
        coder._presupuesto_para_build = Mock(return_value=(True, ""))
        coder._comando_npm = Mock(side_effect=[
            {"ok": True, "error": ""}, {"ok": False, "error": "TypeScript inválido"}])
        ruta = carpeta / "src" / "app.json"
        antes = ruta.read_text(encoding="utf-8")

        salida = coder.modificar_ultimo_proyecto("cambie Ideas para el viaje")

        self.assertIn("lo restauré", salida)
        self.assertEqual(ruta.read_text(encoding="utf-8"), antes)
        self.assertFalse(Path(str(ruta) + ".dark_bak").exists())

    def test_entrega_de_app_muestra_etapas_abre_y_resume_sus_supuestos(self):
        self.spec.write_text(SPEC_REACT.replace(
            "Sincronizar en la nube.",
            "Sincronizar en la nube. [supuesto: no habrá cuentas de usuario]."),
            encoding="utf-8")
        coder = self.coder(APP_JSON)
        progreso = []
        coder._informar_progreso_cb = lambda *args: progreso.append(args)
        coder._confirmar_instalacion = lambda ejecutar: ejecutar()
        coder._presupuesto_para_build = Mock(return_value=(True, ""))
        coder._comando_npm = Mock(return_value={"ok": True, "error": ""})
        coder._revisar_app_compilada = Mock(return_value={
            "revisado": True, "aprobado": True, "hallazgos": []})
        coder._abrir_app_compilada = Mock(return_value={
            "ok": True, "url": "http://127.0.0.1:4173/"})

        with patch.object(os, "startfile", create=True) as abrir:
            mensaje = self.generar(coder)

        etiquetas = [evento[2] for evento in progreso]
        self.assertTrue(any("estimación" in etiqueta for etiqueta in etiquetas))
        self.assertTrue(any("Construyendo la app · ronda 1 de 3" in etiqueta
                            for etiqueta in etiquetas))
        self.assertTrue(any("Revisando la app · ronda 1 de 3" in etiqueta
                            for etiqueta in etiquetas))
        self.assertTrue(any("Probando los datos" in etiqueta for etiqueta in etiquetas))
        self.assertEqual([llamada.args[1] for llamada in coder._comando_npm.call_args_list],
                         ["instalar", "probar", "compilar"])
        self.assertIn("no habrá cuentas de usuario", mensaje)
        self.assertIn("fondo decorativo 3D activo", mensaje)
        self.assertIn("No quedaron hallazgos pendientes", mensaje)
        self.assertIn("http://127.0.0.1:4173/", mensaje)
        abrir.assert_not_called()
        coder._abrir_app_compilada.assert_called_once_with(coder.ultima_carpeta_proyecto)

    def test_abrir_app_compilada_sirve_dist_y_no_cierra_el_servidor(self):
        carpeta = self.raiz / "proyecto"
        dist = carpeta / "dist"
        dist.mkdir(parents=True)
        (dist / "index.html").write_text("<div id=\"root\">Arca</div>", encoding="utf-8")
        coder = self.coder()
        proceso = Mock()
        proceso.poll.return_value = None
        proceso.pid = 4321

        with patch("especialistas.especialista_codigo.subprocess.Popen",
                   return_value=proceso) as lanzar, \
                patch("especialistas.especialista_codigo.urllib.request.urlopen") as responder, \
                patch("especialistas.especialista_codigo.time.sleep"), \
                patch.object(os, "startfile", create=True) as abrir:
            resultado = coder._abrir_app_compilada(str(carpeta))

        self.assertTrue(resultado["ok"], resultado)
        self.assertTrue(resultado["url"].startswith("http://127.0.0.1:"))
        puerto = int(resultado["url"].rsplit(":", 1)[1].rstrip("/"))
        abrir.assert_called_once_with(resultado["url"])
        proceso.terminate.assert_not_called()
        self.assertEqual(lanzar.call_args.args[0][:3],
                         [sys.executable, "-m", "http.server"])
        self.assertEqual(lanzar.call_args.args[0][3], str(puerto))
        self.assertEqual(lanzar.call_args.kwargs["cwd"], str(dist))
        self.assertFalse(lanzar.call_args.kwargs["shell"])
        if os.name == "nt":
            self.assertNotEqual(lanzar.call_args.kwargs.get("creationflags", 0), 0)
        else:
            self.assertTrue(lanzar.call_args.kwargs.get("start_new_session"))
        responder.assert_called_once_with(resultado["url"], timeout=1)

    def test_si_el_navegador_no_abre_cierra_el_servidor(self):
        carpeta = self.raiz / "proyecto"
        dist = carpeta / "dist"
        dist.mkdir(parents=True)
        (dist / "index.html").write_text("<div id=\"root\">Arca</div>", encoding="utf-8")
        coder = self.coder()
        proceso = Mock()
        proceso.poll.return_value = None

        with patch("especialistas.especialista_codigo.subprocess.Popen",
                   return_value=proceso), \
                patch("especialistas.especialista_codigo.urllib.request.urlopen"), \
                patch("especialistas.especialista_codigo.time.sleep"), \
                patch.object(os, "startfile", create=True,
                             side_effect=OSError("no hay navegador")):
            resultado = coder._abrir_app_compilada(str(carpeta))

        self.assertFalse(resultado["ok"])
        self.assertIn("no hay navegador", resultado["error"])
        proceso.terminate.assert_called_once()
        proceso.wait.assert_called_once_with(timeout=5)

    def test_revision_app_usa_el_servidor_local_y_lo_cierra(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder()
        carpeta = self.raiz / "proyecto"
        dist = carpeta / "dist"
        dist.mkdir(parents=True)
        (dist / "index.html").write_text("<div id=\"root\">Arca</div>", encoding="utf-8")
        src = carpeta / "src"
        src.mkdir()
        app = json.loads(APP_JSON)
        (src / "app.json").write_text(json.dumps(app, ensure_ascii=False), encoding="utf-8")
        proceso = Mock()
        url = "http://127.0.0.1:43210/"
        coder._iniciar_servidor_app = Mock(return_value=(proceso, url, ""))

        with patch("especialistas.especialista_codigo.revisor_visual.revisar_url",
                   return_value={"revisado": True, "aprobado": True,
                                 "hallazgos": []}) as revisar:
            resultado = coder._revisar_app_compilada(
                leer_especificacion(SPEC_REACT), str(carpeta))

        coder._iniciar_servidor_app.assert_called_once_with(str(carpeta))
        self.assertEqual(revisar.call_args.args[0], url)
        self.assertEqual(revisar.call_args.kwargs["app"], app)
        self.assertTrue(resultado["revisado"])
        proceso.terminate.assert_called_once()
        proceso.wait.assert_called_once_with(timeout=5)

    def test_un_json_cortado_no_se_valida_como_objeto_interno(self):
        from contratos.especialista import leer_especificacion
        cortado = APP_JSON[:APP_JSON.index('"secciones"')]
        coder = self.coder(cortado, APP_JSON)

        with patch("builtins.print"):
            app, errores = coder._componer_app(leer_especificacion(SPEC_REACT))

        self.assertFalse(errores)
        self.assertEqual(app["titulo"], "Bitácora")
        primero, segundo = coder._llamar_online.call_args_list
        # El presupuesto recorta la salida para que prompt + salida quepan en 7800.
        self.assertLessEqual(primero.kwargs["max_tokens"], 5000)
        self.assertGreaterEqual(primero.kwargs["max_tokens"], 1800)
        self.assertIn("no contiene un objeto JSON completo", segundo.args[0])
        self.assertNotIn("Tu respuesta anterior:", segundo.args[0])

    def test_el_corte_del_json_queda_explicito_en_el_proyecto(self):
        cortado = APP_JSON[:APP_JSON.index('"secciones"')]
        coder = self.coder(cortado, cortado, cortado)

        with patch("builtins.print"):
            resultado = self.generar(coder)

        self.assertFalse(resultado["ok"])
        estado = json.loads(
            (Path(coder.ultima_carpeta_proyecto) / ".dark_project.json").read_text(
                encoding="utf-8"))
        self.assertEqual(estado["estado"], "fallido")
        self.assertEqual(estado["errores"], [
            "la respuesta no contiene un objeto JSON completo"])
        self.assertFalse((Path(coder.ultima_carpeta_proyecto) / "package.json").exists())

    def test_el_json_completo_rodeado_de_texto_sigue_valiendo(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder(f"Aquí está la app:\n{APP_JSON}\nFin de la respuesta.")

        with patch("builtins.print"):
            app, errores = coder._componer_app(leer_especificacion(SPEC_REACT))

        self.assertFalse(errores)
        self.assertEqual(app["titulo"], "Bitácora")

    def test_el_titulo_aprobado_completa_un_json_que_lo_omite(self):
        from contratos.especialista import leer_especificacion
        sin_titulo = json.loads(APP_JSON)
        sin_titulo.pop("titulo")
        coder = self.coder(*(json.dumps(sin_titulo, ensure_ascii=False) for _ in range(3)))

        with patch("builtins.print"):
            app, errores = coder._componer_app(leer_especificacion(SPEC_REACT))

        self.assertFalse(errores)
        self.assertEqual(app["titulo"], "Bitácora")
        self.assertEqual(coder._llamar_online.call_count, 1)

    def test_los_errores_vuelven_al_modelo_y_el_segundo_intento_vale(self):
        coder = self.coder('{"titulo": "x"}', APP_JSON)
        self.assertIn("Necesito confirmación", self.generar(coder))
        segundo = coder._llamar_online.call_args_list[1].args[0]
        self.assertIn("Tenía estos errores", segundo)
        self.assertIn("lista de 1 a 8 pantallas", segundo)

    def test_un_error_de_estructura_que_no_se_corrige_no_entrega_nada(self):
        roto = '{"titulo": "x", "secciones": []}'
        coder = self.coder(roto, roto, roto)
        resultado = self.generar(coder)
        self.assertFalse(resultado["ok"])
        self.assertFalse((Path(coder.ultima_carpeta_proyecto) / "package.json").exists())
        self.assertEqual(resultado["datos"]["etapa"], "composicion")
        self.assertEqual(resultado["datos"]["especificacion"], str(self.spec))
        self.assertIn("«secciones» debe ser una lista de 1 a 8 pantallas",
                      resultado["datos"]["errores"])

    def test_un_plan_inmersivo_no_pasa_por_el_camino_de_apps(self):
        self.spec.write_text(SPEC_REACT.replace(
            "React con Vite y TypeScript.", "Inmersivo: un mundo 3D recorrido con el scroll."),
            encoding="utf-8")
        coder = EspecialistaCodigo(chat_provider=Mock())
        coder.generar_app_react = Mock()
        coder.generar_web_inmersiva = Mock(return_value="hecho")
        self.generar(coder)
        coder.generar_app_react.assert_not_called()
        coder.generar_web_inmersiva.assert_called_once()


class PruebasRevisionVisual(unittest.TestCase):
    """`_revisar_visualmente` arma la URL y nunca rompe la entrega si algo falla."""

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory(dir=RAIZ)
        self.addCleanup(self.temporal.cleanup)
        self.raiz = Path(self.temporal.name)
        self.spec = self.raiz / "cumbre.md"
        self.spec.write_text(SPEC_INMERSIVA, encoding="utf-8")

    def _app_sonda(self, *, modelos, secciones, acciones=(), persistencia=True, clave):
        return {
            "titulo": "Sonda", "descripcion": "Prueba funcional.", "idioma": "es",
            "personalidad": "sobria", "navegacion": "superior", "fondo3d": False,
            "persistencia": persistencia, "clave_almacenamiento": clave,
            "modelos": modelos, "secciones": secciones, "acciones": list(acciones),
        }

    def _sondear(self, nombre, html, app):
        from especialistas import revisor_visual
        if not revisor_visual.electron_disponible():
            self.skipTest("Electron no está disponible")
        pagina = self.raiz / nombre
        pagina.write_text(html, encoding="utf-8")
        capturas, error = revisor_visual.capturar_pantallas(
            pagina.as_uri(), str(self.raiz), anchos=((400, 300),), espera_ms=50, app=app)
        self.assertIsNone(error)
        self.assertTrue(capturas[0].ok, capturas[0].error)
        return capturas[0].comprobaciones["funcional"]

    def _app_acceso_sonda(self, clave):
        return self._app_sonda(
            clave=clave,
            modelos=[{"id": "usuarios", "titulo": "Usuarios", "registros": [], "campos": [
                {"id": "nombre", "etiqueta": "Nombre", "tipo": "texto", "obligatorio": True},
                {"id": "correo", "etiqueta": "Correo", "tipo": "texto", "obligatorio": True},
            ]}],
            secciones=[{"id": "cuenta", "titulo": "Cuenta", "bloques": [
                {"tipo": "texto", "origen": "plan", "texto": "Cuenta local."},
            ]}],
            acciones=[{"id": "acceso-usuarios", "tipo": "acceso-local", "pantalla": "cuenta",
                       "modelo": "usuarios", "campo_usuario": "correo",
                       "campos": ["nombre", "correo"]}])

    def test_la_sonda_valida_el_panel_3d_antes_de_cambiar_la_seleccion(self):
        html = (
            "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            "<style>body{background:#111411;color:#edf0e6;font:16px sans-serif}"
            "main{margin:24px}input{display:block;margin:8px 0;padding:6px}"
            "</style></head><body>"
            "<nav><a href=\"#inicio\">Inicio</a><a href=\"#otra\">Otra</a></nav>"
            "<div data-escena3d=\"activa\"></div>"
            "<div class=\"escena3d-estado\">"
            "<span data-objeto3d=\"cpu\" data-tipo=\"cpu\" data-renderizado=\"true\" "
            "data-posicionZ=\"-3\" data-seleccionado=\"true\"></span>"
            "<span data-objeto3d=\"gpu\" data-tipo=\"gpu\" data-renderizado=\"true\" "
            "data-posicionZ=\"-4\" data-seleccionado=\"false\"></span>"
            "<span data-objeto3d=\"ram\" data-tipo=\"ram\" data-renderizado=\"true\" "
            "data-posicionZ=\"-5\" data-seleccionado=\"false\"></span></div>"
            "<div class=\"controles-3d\">"
            "<button type=\"button\" data-seleccionar-objeto=\"cpu\" data-objeto3d=\"cpu\" "
            "aria-pressed=\"true\">CPU</button>"
            "<button type=\"button\" data-seleccionar-objeto=\"gpu\" data-objeto3d=\"gpu\" "
            "aria-pressed=\"false\">GPU</button>"
            "<button type=\"button\" data-seleccionar-objeto=\"ram\" data-objeto3d=\"ram\" "
            "aria-pressed=\"false\">RAM</button></div>"
            "<main data-pantalla=\"inicio\"><section data-panel3d data-objeto=\"cpu\" "
            "data-accion=\"acceso-usuarios\">"
            "<form data-capacidad=\"acceso-registro\">"
            "<input name=\"nombre\"><input name=\"correo\"><input name=\"clave\" type=\"password\">"
            "<button type=\"submit\">Registrar</button></form>"
            "<form data-capacidad=\"acceso-inicio\" hidden>"
            "<input name=\"usuario\"><input name=\"contrasena\" type=\"password\">"
            "<button type=\"submit\">Entrar</button></form>"
            "<p role=\"alert\" hidden></p></section></main>"
            "<main data-pantalla=\"otra\" hidden><p>Otra pantalla.</p></main><script>"
            "const clave='sonda_objetos3d_panel';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={usuarios:[]};localStorage.setItem(clave,JSON.stringify(datos));}"
            "const usuarios=datos.usuarios;"
            "const credenciales=new Map();"
            "const bases={cpu:-3,gpu:-4,ram:-5};"
            "const panel=document.querySelector('[data-panel3d]');"
            "const registro=panel.querySelector('[data-capacidad=\"acceso-registro\"]');"
            "const inicio=panel.querySelector('[data-capacidad=\"acceso-inicio\"]');"
            "const aviso=panel.querySelector('[role=\"alert\"]');"
            "let pantalla=0;"
            "function seleccionar(id){"
            "document.querySelectorAll('[data-objeto3d]').forEach((nodo)=>{"
            "const elegido=nodo.dataset.objeto3d===id;"
            "if(nodo.tagName==='SPAN'){nodo.dataset.seleccionado=String(elegido);"
            "nodo.dataset.posicionZ=String(bases[id]+(elegido?3.8:0));}"
            "if(nodo.tagName==='BUTTON')nodo.setAttribute('aria-pressed',String(elegido));});}"
            "document.querySelectorAll('[data-seleccionar-objeto]').forEach((boton)=>{"
            "boton.onclick=()=>seleccionar(boton.dataset.seleccionarObjeto);});"
            "document.querySelectorAll('nav a').forEach((enlace,indice)=>{"
            "enlace.onclick=(evento)=>{evento.preventDefault();"
            "if(indice===pantalla)return;pantalla=indice;"
            "document.querySelectorAll('main').forEach((main,indiceMain)=>{"
            "main.hidden=indiceMain!==indice;});"
            "if(indice===0)seleccionar('cpu');};});"
            "function mostrarSesion(usuario){"
            "const sesion=document.createElement('div');"
            "sesion.dataset.capacidad='acceso-sesion';sesion.dataset.usuario=usuario;"
            "const cerrar=document.createElement('button');"
            "cerrar.type='button';cerrar.dataset.capacidad='acceso-cierre';cerrar.textContent='Cerrar';"
            "cerrar.onclick=()=>{sesion.remove();inicio.hidden=false;};"
            "sesion.append(cerrar);panel.append(sesion);inicio.hidden=true;}"
            "registro.onsubmit=(evento)=>{evento.preventDefault();"
            "credenciales.set(registro.elements.correo.value,registro.elements.clave.value);"
            "usuarios.push({id:'usuario-'+Date.now(),valores:{"
            "nombre:registro.elements.nombre.value,correo:registro.elements.correo.value}});"
            "localStorage.setItem(clave,JSON.stringify({usuarios}));"
            "registro.hidden=true;inicio.hidden=false;};"
            "inicio.onsubmit=(evento)=>{evento.preventDefault();aviso.hidden=true;"
            "const usuario=usuarios.find((item)=>item.valores.correo===inicio.elements.usuario.value);"
            "if(!usuario||credenciales.get(usuario.valores.correo)!==inicio.elements.contrasena.value){"
            "aviso.textContent='Usuario o contraseña incorrectos';aviso.hidden=false;return;}"
            "mostrarSesion(usuario.valores.correo);};"
            "seleccionar('cpu');"
            "</script></body></html>"
        )
        app = self._app_acceso_sonda("sonda_objetos3d_panel")
        app["fondo3d"] = True
        app["secciones"][0]["id"] = "inicio"
        app["secciones"][0]["titulo"] = "Inicio"
        app["acciones"][0]["pantalla"] = "inicio"
        app["objetos3d"] = [
            {"id": "cpu", "tipo": "cpu", "posicion": [0, 0, -3], "escala": 1,
             "seleccionable": True},
            {"id": "gpu", "tipo": "gpu", "posicion": [2, 1, -4], "escala": 1,
             "seleccionable": True},
            {"id": "ram", "tipo": "ram", "posicion": [1, -2, -5], "escala": 1,
             "seleccionable": True},
        ]
        app["secciones"][0]["bloques"] = [
            {"tipo": "panel3d", "objeto": "cpu", "accion": "acceso-usuarios"}]

        funcional = self._sondear("objetos3d-panel.html", html, app)

        self.assertTrue(funcional["ok"], funcional)
        self.assertTrue(funcional["cobertura"]["objetos3d"]["comprobada"], funcional)
        self.assertTrue(funcional["cobertura"]["panel3d"]["comprobada"], funcional)
        self.assertFalse(any(hallazgo.startswith("panel3d:")
                             for hallazgo in funcional["hallazgos"]), funcional)

    def test_arma_la_url_de_archivo_y_pasa_la_direccion_visual_y_los_criterios(self):
        from contratos.especialista import leer_especificacion
        coder = EspecialistaCodigo(chat_provider=Mock())
        esp = leer_especificacion(SPEC_INMERSIVA)
        indice = str(self.raiz / "sitio" / "index.html")
        with patch("especialistas.especialista_codigo.revisor_visual.revisar_url",
                  return_value={"revisado": False}) as mock_revisar:
            coder._revisar_visualmente(esp, indice)
        args, kwargs = mock_revisar.call_args
        url, carpeta, visual, criterios = args
        self.assertTrue(url.startswith("file:///"))
        self.assertTrue(url.endswith("index.html"))
        self.assertIn("Azul glaciar", visual)
        self.assertIn("doble clic", criterios)
        self.assertEqual(carpeta, str(Path(indice).parent / ".revision"))

    def test_una_excepcion_al_revisar_no_se_propaga(self):
        from contratos.especialista import leer_especificacion
        coder = EspecialistaCodigo(chat_provider=Mock())
        esp = leer_especificacion(SPEC_INMERSIVA)
        with patch("especialistas.especialista_codigo.revisor_visual.revisar_url",
                  side_effect=RuntimeError("Electron reventó")):
            with patch("builtins.print"):
                resultado = coder._revisar_visualmente(esp, str(self.raiz / "index.html"))
        self.assertFalse(resultado["revisado"])
        self.assertIn("Electron reventó", resultado["motivo_sin_revisar"])

    def test_revision_conserva_fallos_automaticos_sin_modelo_de_vision(self):
        from especialistas import revisor_visual
        capturas = [
            revisor_visual.Captura(
                ancho=1440, ruta="escritorio.png",
                comprobaciones={"hallazgos": ["desbordamiento horizontal"]}),
            revisor_visual.Captura(ancho=390, ruta="movil.png"),
        ]
        with patch("especialistas.revisor_visual.capturar_pantallas",
                   return_value=(capturas, None)), \
                patch("especialistas.revisor_visual.criticar_captura",
                      return_value=(False, None, [])):
            resultado = revisor_visual.revisar_url(
                "http://localhost", str(self.raiz), "sobria", "sin desbordes",
                errores_build=["falló la compilación"])
        self.assertFalse(resultado["revisado"])
        self.assertIn("falló la compilación", resultado["hallazgos"])
        self.assertIn("desbordamiento horizontal", resultado["hallazgos"])
        self.assertEqual(len(resultado["capturas"]), 2)

    def test_captura_envia_la_composicion_y_recoge_la_sonda_funcional(self):
        from especialistas import revisor_visual
        app = json.loads(APP_JSON)
        funcional = {"ok": False, "hallazgos": ["el formulario no guardó"]}
        salida = str(self.raiz / "escritorio.png")

        def ejecutar(comando, _segundos):
            trabajo = json.loads(Path(comando[2]).read_text(encoding="utf-8"))
            self.assertEqual(trabajo["app"], app)
            Path(comando[3]).write_text(json.dumps({
                "ok": True,
                "capturas": [{"salida": salida, "ok": True, "consola": [],
                              "comprobaciones": {}, "error": None}],
                "funcional": funcional,
            }), encoding="utf-8")
            return ""

        with patch("especialistas.revisor_visual.electron_disponible", return_value=True), \
                patch("especialistas.revisor_visual.ejecutar_electron", side_effect=ejecutar):
            capturas, error = revisor_visual.capturar_pantallas(
                "http://localhost", str(self.raiz), app=app)

        self.assertIsNone(error)
        self.assertEqual(len(capturas), 1)
        self.assertEqual(capturas[0].comprobaciones["funcional"], funcional)

    def test_el_contraste_compone_fondos_translucidos_y_opacidad(self):
        from especialistas import revisor_visual
        if not revisor_visual.electron_disponible():
            self.skipTest("Electron no está disponible")
        pagina = self.raiz / "contraste.html"
        pagina.write_text(
            "<!doctype html><html><head><meta charset=\"utf-8\"><style>"
            "html,body{height:100%;margin:0}body{background:#f2efe7;font:16px sans-serif}"
            ".fondo{background:rgba(154,62,47,.09);padding:24px}"
            ".texto{color:#9a3e2f}.tenue{opacity:.65}"
            "</style></head><body><div class=\"fondo\"><span class=\"texto\">01</span> "
            "<span class=\"texto tenue\">02</span></div></body></html>", encoding="utf-8")

        capturas, error = revisor_visual.capturar_pantallas(
            pagina.as_uri(), str(self.raiz), anchos=((400, 300),), espera_ms=50)

        self.assertIsNone(error)
        self.assertTrue(capturas[0].ok, capturas[0].error)
        self.assertEqual(capturas[0].comprobaciones["textos_bajo_contraste"], 1)

    def test_la_sonda_comprueba_todos_los_formularios_y_no_genera_numeros_imposibles(self):
        html = (
            "<!doctype html><html><head><meta charset=\"utf-8\">"
            "<style>body{background:#f2efe7;color:#111;font:16px sans-serif}</style>"
            "</head><body>"
            "<nav><a href=\"#notas\">Notas</a><a href=\"#medidas\">Medidas</a></nav>"
            "<main data-pantalla=\"notas\">"
            "<div data-vista=\"notas\"><div data-tipo=\"formulario\">"
            "<button type=\"button\" class=\"boton\" data-abrir=\"notas\">Nueva nota</button>"
            "</div><form data-modelo=\"notas\" hidden>"
            "<input name=\"titulo\"><button type=\"submit\">Guardar</button></form></div>"
            "<div data-vista=\"medidas\" hidden><div data-tipo=\"formulario\">"
            "<button type=\"button\" class=\"boton\" data-abrir=\"medidas\">Nueva medida</button>"
            "</div><form data-modelo=\"medidas\" hidden>"
            "<input name=\"valor\" type=\"number\"><button type=\"submit\">Guardar</button></form></div>"
            "</main><script>"
            "const clave='sonda_formularios';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={notas:[],medidas:[]};localStorage.setItem(clave,JSON.stringify(datos));}"
            "document.querySelectorAll('nav a').forEach((enlace,indice)=>{"
            "enlace.onclick=(evento)=>{evento.preventDefault();const id=indice===0?'notas':'medidas';"
            "document.querySelector('main').dataset.pantalla=id;"
            "document.querySelectorAll('[data-vista]').forEach((vista)=>{"
            "vista.hidden=vista.dataset.vista!==id;});};});"
            "document.querySelectorAll('[data-abrir]').forEach((boton)=>{"
            "boton.onclick=()=>{document.querySelector('form[data-modelo=\"'+boton.dataset.abrir+'\"]').hidden=false;};});"
            "document.querySelectorAll('form[data-modelo]').forEach((formulario)=>{"
            "formulario.onsubmit=(evento)=>{evento.preventDefault();const modelo=formulario.dataset.modelo;"
            "const valores=modelo==='notas'?{titulo:formulario.elements.titulo.value}"
            ":{valor:Number(formulario.elements.valor.value)};"
            "datos[modelo].push({id:'usuario-'+Date.now(),valores});"
            "localStorage.setItem(clave,JSON.stringify(datos));formulario.hidden=true;};});"
            "</script></body></html>"
        )
        app = self._app_sonda(
            clave="sonda_formularios",
            modelos=[
                {"id": "notas", "titulo": "Notas", "registros": [], "campos": [
                    {"id": "titulo", "etiqueta": "Título", "tipo": "texto", "obligatorio": True},
                ]},
                {"id": "medidas", "titulo": "Medidas", "registros": [], "campos": [
                    {"id": "valor", "etiqueta": "Valor", "tipo": "numero", "obligatorio": True,
                     "min": 0.001, "max": 0.002, "decimales": 2},
                ]},
            ],
            secciones=[
                {"id": "notas", "titulo": "Notas", "bloques": [
                    {"tipo": "formulario", "modelo": "notas", "campos": ["titulo"],
                     "boton_abrir": "Nueva nota"},
                ]},
                {"id": "medidas", "titulo": "Medidas", "bloques": [
                    {"tipo": "formulario", "modelo": "medidas", "campos": ["valor"],
                     "boton_abrir": "Nueva medida"},
                ]},
            ])

        funcional = self._sondear("formularios.html", html, app)

        self.assertFalse(funcional["ok"], funcional)
        self.assertFalse(funcional["cobertura"]["formulario"]["comprobada"])
        self.assertTrue(any("medidas" in hallazgo or "valor" in hallazgo
                            for hallazgo in funcional["hallazgos"]), funcional)

    def test_la_sonda_genera_referencias_y_numeros_validos_en_el_formulario_inicial(self):
        html = (
            "<!doctype html><html><head><meta charset=\"utf-8\"></head><body>"
            "<nav><a href=\"#notas\">Notas</a></nav><main data-pantalla=\"notas\">"
            "<div data-tipo=\"formulario\"><button type=\"button\" class=\"boton\">Nueva nota</button></div>"
            "<form data-modelo=\"notas\" hidden>"
            "<input name=\"titulo\"><input name=\"referencia\">"
            "<input name=\"cantidad\" type=\"number\" step=\"1\">"
            "<input name=\"ratio\" type=\"number\" step=\"any\">"
            "<button type=\"submit\">Guardar</button></form>"
            "</main><script>"
            "const clave='sonda_valores_iniciales';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={productos:[{id:'inicial-productos-1',valores:{nombre:'Producto'}}],notas:[]};"
            "localStorage.setItem(clave,JSON.stringify(datos));}"
            "document.querySelector('button.boton').onclick=()=>{document.querySelector('form').hidden=false;};"
            "document.querySelector('form').onsubmit=(evento)=>{evento.preventDefault();"
            "const formulario=evento.currentTarget;"
            "const valores={titulo:formulario.elements.titulo.value,referencia:formulario.elements.referencia.value,"
            "cantidad:Number(formulario.elements.cantidad.value),ratio:Number(formulario.elements.ratio.value)};"
            "if(valores.referencia!=='inicial-productos-1'||!Number.isInteger(valores.cantidad)"
            "||valores.cantidad<2||valores.cantidad>4||valores.ratio<0.001||valores.ratio>0.02"
            "||Number(valores.ratio.toFixed(2))!==valores.ratio)return;"
            "datos.notas.push({id:'usuario-1',valores});localStorage.setItem(clave,JSON.stringify(datos));"
            "formulario.hidden=true;};"
            "</script></body></html>"
        )
        app = self._app_sonda(
            clave="sonda_valores_iniciales",
            modelos=[
                {"id": "productos", "titulo": "Productos", "registros": [
                    {"origen": "plan", "valores": {"nombre": "Producto"}},
                ], "campos": [
                    {"id": "nombre", "etiqueta": "Nombre", "tipo": "texto", "obligatorio": True},
                ]},
                {"id": "notas", "titulo": "Notas", "registros": [], "campos": [
                    {"id": "titulo", "etiqueta": "Título", "tipo": "texto", "obligatorio": True},
                    {"id": "referencia", "etiqueta": "Producto", "tipo": "referencia",
                     "modelo": "productos", "obligatorio": True},
                    {"id": "cantidad", "etiqueta": "Cantidad", "tipo": "numero",
                     "obligatorio": True, "min": 2, "max": 4, "entero": True},
                    {"id": "ratio", "etiqueta": "Ratio", "tipo": "numero", "obligatorio": True,
                     "min": 0.001, "max": 0.02, "decimales": 2},
                ]},
            ],
            secciones=[{"id": "notas", "titulo": "Notas", "bloques": [
                {"tipo": "formulario", "modelo": "notas",
                 "campos": ["titulo", "referencia", "cantidad", "ratio"],
                 "boton_abrir": "Nueva nota"},
            ]}])

        funcional = self._sondear("valores-iniciales.html", html, app)

        self.assertTrue(funcional["ok"], funcional)
        self.assertEqual(funcional["valores"]["referencia"], "inicial-productos-1")
        self.assertIs(type(funcional["valores"]["cantidad"]), int)
        self.assertGreaterEqual(funcional["valores"]["cantidad"], 2)
        self.assertLessEqual(funcional["valores"]["cantidad"], 4)
        self.assertGreaterEqual(funcional["valores"]["ratio"], 0.001)
        self.assertLessEqual(funcional["valores"]["ratio"], 0.02)
        self.assertEqual(funcional["hallazgos"], [])

    def test_la_sonda_rechaza_una_busqueda_que_deja_resultados_ajenos(self):
        html = (
            "<!doctype html><html><head><meta charset=\"utf-8\"></head><body>"
            "<nav><a href=\"#notas\">Notas</a></nav><main data-pantalla=\"notas\">"
            "<section data-accion=\"buscar-notas\">"
            "<input data-capacidad=\"busqueda-consulta\">"
            "<div data-capacidad=\"busqueda-resultados\" data-registros=\"2\"><ul>"
            "<li data-registro-id=\"n1\"><span>Norte</span><span>Revisar</span></li>"
            "<li data-registro-id=\"n2\"><span>Sur</span><span>Cerrar</span></li>"
            "</ul></div></section></main><script>"
            "localStorage.setItem('sonda_busqueda_estatica',JSON.stringify({notas:["
            "{id:'n1',valores:{titulo:'Norte',detalle:'Revisar'}},"
            "{id:'n2',valores:{titulo:'Sur',detalle:'Cerrar'}}]}));"
            "</script></body></html>"
        )
        app = self._app_sonda(
            clave="sonda_busqueda_estatica",
            modelos=[{"id": "notas", "titulo": "Notas", "registros": [
                {"origen": "plan", "valores": {"titulo": "Norte", "detalle": "Revisar"}},
                {"origen": "plan", "valores": {"titulo": "Sur", "detalle": "Cerrar"}},
            ], "campos": [
                {"id": "titulo", "etiqueta": "Título", "tipo": "texto", "obligatorio": True},
                {"id": "detalle", "etiqueta": "Detalle", "tipo": "texto"},
            ]}],
            secciones=[{"id": "notas", "titulo": "Notas", "bloques": [
                {"tipo": "texto", "origen": "plan", "texto": "Notas."},
            ]}],
            acciones=[{"id": "buscar-notas", "tipo": "busqueda", "pantalla": "notas",
                       "modelo": "notas", "campos": ["titulo", "detalle"],
                       "campo_titulo": "titulo", "campo_detalle": "detalle"}])

        funcional = self._sondear("busqueda-estatica.html", html, app)

        self.assertFalse(funcional["ok"], funcional)
        self.assertFalse(funcional["cobertura"]["busqueda"]["comprobada"])
        self.assertTrue(any("busqueda" in hallazgo for hallazgo in funcional["hallazgos"]), funcional)

    def test_la_sonda_rechaza_un_acceso_que_acepta_contrasena_incorrecta(self):
        html = (
            "<!doctype html><html><head><meta charset=\"utf-8\"></head><body>"
            "<nav><a href=\"#cuenta\">Cuenta</a></nav><main data-pantalla=\"cuenta\">"
            "<section data-accion=\"acceso-usuarios\">"
            "<form data-capacidad=\"acceso-registro\">"
            "<input name=\"nombre\"><input name=\"correo\">"
            "<input name=\"contrasena\" type=\"password\"><button type=\"submit\">Registrar</button></form>"
            "<form data-capacidad=\"acceso-inicio\">"
            "<input name=\"usuario\"><input name=\"contrasena\" type=\"password\">"
            "<button type=\"submit\">Entrar</button></form></section></main><script>"
            "const clave='sonda_contrasena_incorrecta';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={usuarios:[]};localStorage.setItem(clave,JSON.stringify(datos));}"
            "const registro=document.querySelector('[data-capacidad=\"acceso-registro\"]');"
            "const inicio=document.querySelector('[data-capacidad=\"acceso-inicio\"]');"
            "const seccion=document.querySelector('[data-accion=\"acceso-usuarios\"]');"
            "registro.onsubmit=(evento)=>{evento.preventDefault();"
            "datos.usuarios.push({id:'usuario-'+Date.now(),valores:{nombre:registro.elements.nombre.value,"
            "correo:registro.elements.correo.value}});localStorage.setItem(clave,JSON.stringify(datos));};"
            "inicio.onsubmit=(evento)=>{evento.preventDefault();"
            "if(!inicio.elements.usuario.value||!inicio.elements.contrasena.value)return;"
            "seccion.querySelectorAll('[data-capacidad=\"acceso-sesion\"]').forEach((nodo)=>nodo.remove());"
            "const sesion=document.createElement('div');sesion.dataset.capacidad='acceso-sesion';"
            "sesion.dataset.usuario=inicio.elements.usuario.value;"
            "const cerrar=document.createElement('button');cerrar.type='button';"
            "cerrar.dataset.capacidad='acceso-cierre';cerrar.textContent='Cerrar';"
            "cerrar.onclick=()=>sesion.remove();sesion.append(cerrar);seccion.append(sesion);};"
            "</script></body></html>"
        )
        app = self._app_sonda(
            clave="sonda_contrasena_incorrecta",
            modelos=[{"id": "usuarios", "titulo": "Usuarios", "registros": [], "campos": [
                {"id": "nombre", "etiqueta": "Nombre", "tipo": "texto", "obligatorio": True},
                {"id": "correo", "etiqueta": "Correo", "tipo": "texto", "obligatorio": True},
            ]}],
            secciones=[{"id": "cuenta", "titulo": "Cuenta", "bloques": [
                {"tipo": "texto", "origen": "plan", "texto": "Cuenta local."},
            ]}],
            acciones=[{"id": "acceso-usuarios", "tipo": "acceso-local", "pantalla": "cuenta",
                       "modelo": "usuarios", "campo_usuario": "correo",
                       "campos": ["nombre", "correo"]}])

        funcional = self._sondear("contrasena-incorrecta.html", html, app)

        self.assertFalse(funcional["ok"], funcional)
        self.assertFalse(funcional["cobertura"]["acceso-local"]["comprobada"])
        self.assertTrue(any("contraseña" in hallazgo for hallazgo in funcional["hallazgos"]), funcional)

    def test_la_sonda_rechaza_un_crud_que_solo_conserva_el_titulo(self):
        html = (
            "<!doctype html><html><head><meta charset=\"utf-8\"></head><body>"
            "<nav><a href=\"#notas\">Notas</a></nav><main data-pantalla=\"notas\">"
            "<section data-accion=\"gestionar-notas\">"
            "<button type=\"button\" data-capacidad=\"crud-abrir\">Crear</button>"
            "<form data-capacidad=\"crud-crear\" data-modelo=\"notas\" hidden>"
            "<input name=\"titulo\"><input name=\"texto\"><input name=\"cantidad\" type=\"number\">"
            "<button type=\"submit\">Guardar</button></form>"
            "<form data-capacidad=\"crud-editar\" data-modelo=\"notas\" hidden>"
            "<input name=\"titulo\"><input name=\"texto\"><input name=\"cantidad\" type=\"number\">"
            "<button type=\"submit\">Guardar cambios</button></form>"
            "<ul data-capacidad=\"crud-registros\"></ul></section></main><script>"
            "const clave='sonda_crud_parcial';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={notas:[]};localStorage.setItem(clave,JSON.stringify(datos));}"
            "const seccion=document.querySelector('[data-accion=\"gestionar-notas\"]');"
            "const lista=seccion.querySelector('[data-capacidad=\"crud-registros\"]');"
            "let editando=null;"
            "function dibujar(){lista.replaceChildren();for(const registro of datos.notas){"
            "const li=document.createElement('li');li.dataset.registroId=registro.id;"
            "const titulo=document.createElement('span');titulo.textContent=registro.valores.titulo;"
            "const editar=document.createElement('button');editar.type='button';"
            "editar.dataset.capacidad='crud-editar';editar.textContent='Editar';"
            "editar.onclick=()=>{editando=registro.id;const formulario=seccion.querySelector"
            "('[data-capacidad=\"crud-editar\"]');formulario.elements.titulo.value=registro.valores.titulo;"
            "formulario.hidden=false;};li.append(titulo,editar);lista.append(li);}}"
            "seccion.querySelector('[data-capacidad=\"crud-abrir\"]').onclick=()=>{"
            "seccion.querySelector('[data-capacidad=\"crud-crear\"]').hidden=false;};"
            "seccion.querySelector('[data-capacidad=\"crud-crear\"]').onsubmit=(evento)=>{"
            "evento.preventDefault();const formulario=evento.currentTarget;"
            "datos.notas.unshift({id:'nota-'+Date.now(),valores:{titulo:formulario.elements.titulo.value}});"
            "localStorage.setItem(clave,JSON.stringify(datos));formulario.hidden=true;dibujar();};"
            "seccion.querySelector('[data-capacidad=\"crud-editar\"]').onsubmit=(evento)=>{"
            "evento.preventDefault();const formulario=evento.currentTarget;"
            "const registro=datos.notas.find((item)=>item.id===editando);"
            "registro.valores.titulo=formulario.elements.titulo.value;"
            "localStorage.setItem(clave,JSON.stringify(datos));formulario.hidden=true;dibujar();};"
            "dibujar();"
            "</script></body></html>"
        )
        app = self._app_sonda(
            clave="sonda_crud_parcial",
            modelos=[{"id": "notas", "titulo": "Notas", "registros": [], "campos": [
                {"id": "titulo", "etiqueta": "Título", "tipo": "texto", "obligatorio": True},
                {"id": "texto", "etiqueta": "Texto", "tipo": "area", "obligatorio": True},
                {"id": "cantidad", "etiqueta": "Cantidad", "tipo": "numero",
                 "obligatorio": True, "min": 1, "entero": True},
            ]}],
            secciones=[{"id": "notas", "titulo": "Notas", "bloques": [
                {"tipo": "texto", "origen": "plan", "texto": "Notas."},
            ]}],
            acciones=[{"id": "gestionar-notas", "tipo": "crud", "pantalla": "notas",
                       "modelo": "notas", "campo_titulo": "titulo",
                       "campos": ["titulo", "texto", "cantidad"],
                       "permitir_editar": True, "permitir_eliminar": False}])

        funcional = self._sondear("crud-parcial.html", html, app)

        self.assertFalse(funcional["ok"], funcional)
        self.assertFalse(funcional["cobertura"]["crud"]["comprobada"])
        self.assertTrue(any("crud" in hallazgo for hallazgo in funcional["hallazgos"]), funcional)

    def test_la_sonda_no_acepta_un_numero_fuera_de_los_limites_decimales(self):
        html = (
            "<!doctype html><html><head><meta charset=\"utf-8\"></head><body>"
            "<nav><a href=\"#medidas\">Medidas</a></nav><main data-pantalla=\"medidas\">"
            "<section data-accion=\"gestionar-medidas\">"
            "<button type=\"button\" data-capacidad=\"crud-abrir\">Crear</button>"
            "<form data-capacidad=\"crud-crear\" data-modelo=\"medidas\" hidden>"
            "<input name=\"titulo\"><input name=\"valor\" type=\"number\">"
            "<button type=\"submit\">Guardar</button></form>"
            "<ul data-capacidad=\"crud-registros\"></ul></section></main><script>"
            "const clave='sonda_numero_imposible';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={medidas:[]};localStorage.setItem(clave,JSON.stringify(datos));}"
            "const seccion=document.querySelector('[data-accion=\"gestionar-medidas\"]');"
            "const lista=seccion.querySelector('[data-capacidad=\"crud-registros\"]');"
            "function dibujar(){lista.replaceChildren();for(const registro of datos.medidas){"
            "const li=document.createElement('li');li.dataset.registroId=registro.id;"
            "li.textContent=registro.valores.titulo;lista.append(li);}}"
            "seccion.querySelector('[data-capacidad=\"crud-abrir\"]').onclick=()=>{"
            "seccion.querySelector('[data-capacidad=\"crud-crear\"]').hidden=false;};"
            "seccion.querySelector('[data-capacidad=\"crud-crear\"]').onsubmit=(evento)=>{"
            "evento.preventDefault();const formulario=evento.currentTarget;"
            "datos.medidas.unshift({id:'medida-'+Date.now(),valores:{titulo:formulario.elements.titulo.value,"
            "valor:Number(formulario.elements.valor.value)}});localStorage.setItem(clave,JSON.stringify(datos));"
            "formulario.hidden=true;dibujar();};dibujar();"
            "</script></body></html>"
        )
        app = self._app_sonda(
            clave="sonda_numero_imposible",
            modelos=[{"id": "medidas", "titulo": "Medidas", "registros": [], "campos": [
                {"id": "titulo", "etiqueta": "Título", "tipo": "texto", "obligatorio": True},
                {"id": "valor", "etiqueta": "Valor", "tipo": "numero", "obligatorio": True,
                 "min": 0.001, "max": 0.002, "decimales": 2},
            ]}],
            secciones=[{"id": "medidas", "titulo": "Medidas", "bloques": [
                {"tipo": "texto", "origen": "plan", "texto": "Medidas."},
            ]}],
            acciones=[{"id": "gestionar-medidas", "tipo": "crud", "pantalla": "medidas",
                       "modelo": "medidas", "campo_titulo": "titulo",
                       "campos": ["titulo", "valor"], "permitir_eliminar": False}])

        funcional = self._sondear("numero-imposible.html", html, app)

        self.assertFalse(funcional["ok"], funcional)
        self.assertFalse(funcional["cobertura"]["crud"]["comprobada"])
        self.assertTrue(any("crud" in hallazgo and "valor" in hallazgo
                            for hallazgo in funcional["hallazgos"]), funcional)

    def test_la_sonda_no_pide_localstorage_a_una_app_estatica(self):
        from especialistas import revisor_visual
        if not revisor_visual.electron_disponible():
            self.skipTest("Electron no está disponible")
        pagina = self.raiz / "estatica.html"
        pagina.write_text(
            "<!doctype html><html><head><meta=\"utf-8\"><style>"
            "html,body{height:100%;margin:0}body{background:#f2efe7;font:16px sans-serif}"
            "</style></head><body><main><p>Sin datos.</p></main></body></html>",
            encoding="utf-8")
        app = {
            "titulo": "Estática", "descripcion": "Información.", "idioma": "es",
            "personalidad": "sobria", "navegacion": "superior", "fondo3d": False,
            "persistencia": False, "clave_almacenamiento": "estatica_prueba", "modelos": [],
            "secciones": [{"id": "inicio", "titulo": "Inicio", "bloques": [
                {"tipo": "texto", "origen": "plan", "texto": "Sin datos."}]}],
        }

        capturas, error = revisor_visual.capturar_pantallas(
            pagina.as_uri(), str(self.raiz), anchos=((400, 300),), espera_ms=50, app=app)

        self.assertIsNone(error)
        self.assertTrue(capturas[0].ok, capturas[0].error)
        funcional = capturas[0].comprobaciones["funcional"]
        self.assertTrue(funcional["ok"], funcional)
        self.assertEqual(funcional["hallazgos"], [])
        self.assertEqual(funcional["motivo"], "la app no declara capacidades dinámicas")
        for capacidad in ("formulario", "crud", "busqueda", "carrito", "checkout",
                          "acceso-local", "mensajes_locales", "enlace"):
            self.assertEqual(funcional["cobertura"][capacidad],
                             {"declarada": False, "comprobada": False})

    def test_la_sonda_no_aprueba_una_accion_declarada_sin_control(self):
        from especialistas import revisor_visual
        if not revisor_visual.electron_disponible():
            self.skipTest("Electron no está disponible")
        pagina = self.raiz / "busqueda-ausente.html"
        pagina.write_text(
            "<!doctype html><html><head><meta charset=\"utf-8\"></head>"
            "<body><main><p>Notas.</p></main></body></html>", encoding="utf-8")
        app = {
            "titulo": "Notas", "descripcion": "Buscar notas.", "idioma": "es",
            "personalidad": "sobria", "navegacion": "superior", "fondo3d": False,
            "persistencia": True, "clave_almacenamiento": "busqueda_ausente",
            "modelos": [{"id": "notas", "titulo": "Notas", "registros": [],
                         "campos": [{"id": "titulo", "etiqueta": "Título", "tipo": "texto",
                                     "obligatorio": True}]}],
            "secciones": [{"id": "notas", "titulo": "Notas", "bloques": [
                {"tipo": "texto", "origen": "plan", "texto": "Notas."}]}],
            "acciones": [{"id": "buscar-notas", "tipo": "busqueda", "pantalla": "notas",
                          "modelo": "notas", "campos": ["titulo"],
                          "campo_titulo": "titulo"}],
        }

        capturas, error = revisor_visual.capturar_pantallas(
            pagina.as_uri(), str(self.raiz), anchos=((400, 300),), espera_ms=50, app=app)

        self.assertIsNone(error)
        self.assertTrue(capturas[0].ok, capturas[0].error)
        funcional = capturas[0].comprobaciones["funcional"]
        self.assertFalse(funcional["ok"], funcional)
        self.assertEqual(funcional["cobertura"]["busqueda"],
                         {"declarada": True, "comprobada": False})
        self.assertTrue(any("busqueda" in hallazgo for hallazgo in funcional["hallazgos"]))

    def test_la_sonda_comprueba_el_carrito_aunque_solo_haya_stock_unitario(self):
        from especialistas import revisor_visual
        if not revisor_visual.electron_disponible():
            self.skipTest("Electron no está disponible")
        pagina = self.raiz / "carrito-stock-uno.html"
        pagina.write_text(
            "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            "<title>Carrito</title></head><body>"
            "<nav><a href=\"#catalogo\">Catálogo</a></nav>"
            "<main data-pantalla=\"catalogo\" data-accion=\"carrito-compras\">"
            "<select data-capacidad=\"carrito-producto\">"
            "<option value=\"inicial-productos-1\">Producto</option></select>"
            "<button type=\"button\" data-capacidad=\"carrito-agregar\">Añadir</button>"
            "<ul class=\"lista\" data-capacidad=\"carrito-lineas\"></ul>"
            "<strong data-capacidad=\"carrito-total\" data-valor=\"0\">0</strong>"
            "</main><script>"
            "const clave='carrito_stock_uno';"
            "const productoId='inicial-productos-1';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={productos:[{id:productoId,valores:{nombre:'Producto',"
            "precio:10,stock:1}}],'__dark_carrito__':[]};}"
            "const lista=document.querySelector('[data-capacidad=\"carrito-lineas\"]');"
            "const total=document.querySelector('[data-capacidad=\"carrito-total\"]');"
            "const guardar=()=>{localStorage.setItem(clave,JSON.stringify(datos));dibujar();};"
            "function dibujar(){"
            "const lineas=datos['__dark_carrito__']||[];"
            "const suma=lineas.reduce((acumulado,linea)=>acumulado+10*linea.cantidad,0);"
            "total.dataset.valor=suma;total.textContent=suma;lista.replaceChildren();"
            "for(const linea of lineas){const li=document.createElement('li');"
            "li.dataset.registroId=linea.productoId;"
            "const cantidad=document.createElement('input');"
            "cantidad.type='number';cantidad.min='1';cantidad.max='1';cantidad.step='1';"
            "cantidad.value=linea.cantidad;cantidad.dataset.capacidad='carrito-cantidad';"
            "const quitar=document.createElement('button');quitar.type='button';"
            "quitar.dataset.capacidad='carrito-quitar';quitar.textContent='Quitar';"
            "li.append(cantidad,quitar);lista.append(li);}}"
            "document.querySelector('[data-capacidad=\"carrito-agregar\"]').onclick=()=>{"
            "const lineas=datos['__dark_carrito__']||[];"
            "const existente=lineas.find((linea)=>linea.productoId===productoId);"
            "if(existente)existente.cantidad+=1;else lineas.push({productoId,cantidad:1});"
            "datos['__dark_carrito__']=lineas;guardar();};"
            "lista.addEventListener('click',(evento)=>{"
            "if(!evento.target.matches('[data-capacidad=\"carrito-quitar\"]'))return;"
            "const id=evento.target.closest('[data-registro-id]').dataset.registroId;"
            "datos['__dark_carrito__']=(datos['__dark_carrito__']||[])"
            ".filter((linea)=>linea.productoId!==id);guardar();});"
            "dibujar();"
            "</script></body></html>", encoding="utf-8")
        app = {
            "titulo": "Carrito", "descripcion": "Catálogo local.", "idioma": "es",
            "personalidad": "sobria", "navegacion": "superior", "fondo3d": False,
            "persistencia": True, "clave_almacenamiento": "carrito_stock_uno",
            "modelos": [{"id": "productos", "titulo": "Productos", "registros": [
                {"origen": "plan", "valores": {"nombre": "Producto", "precio": 10, "stock": 1}},
            ], "campos": [
                {"id": "nombre", "etiqueta": "Nombre", "tipo": "texto", "obligatorio": True},
                {"id": "precio", "etiqueta": "Precio", "tipo": "numero", "obligatorio": True},
                {"id": "stock", "etiqueta": "Stock", "tipo": "numero", "obligatorio": True},
            ]}],
            "secciones": [{"id": "catalogo", "titulo": "Catálogo", "bloques": [
                {"tipo": "texto", "origen": "plan", "texto": "Catálogo."},
            ]}],
            "acciones": [{"id": "carrito-compras", "tipo": "carrito", "pantalla": "catalogo",
                          "modelo": "productos", "campo_titulo": "nombre",
                          "campo_precio": "precio", "campo_stock": "stock"}],
        }

        capturas, error = revisor_visual.capturar_pantallas(
            pagina.as_uri(), str(self.raiz), anchos=((400, 300),), espera_ms=50, app=app)

        self.assertIsNone(error)
        self.assertTrue(capturas[0].ok, capturas[0].error)
        funcional = capturas[0].comprobaciones["funcional"]
        self.assertTrue(funcional["ok"], funcional)
        self.assertEqual(funcional["cobertura"]["carrito"],
                         {"declarada": True, "comprobada": True})
        self.assertEqual(funcional["hallazgos"], [])

    def test_la_sonda_rechaza_sesion_que_reaparece_al_recargar(self):
        from especialistas import revisor_visual
        if not revisor_visual.electron_disponible():
            self.skipTest("Electron no está disponible")
        pagina = self.raiz / "sesion-recarga.html"
        pagina.write_text(
            "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            "<title>Sesión</title></head><body>"
            "<nav><a href=\"#cuenta\">Cuenta</a></nav>"
            "<main data-pantalla=\"cuenta\"><section data-accion=\"acceso-usuarios\">"
            "<form data-capacidad=\"acceso-registro\">"
            "<input name=\"nombre\"><input name=\"correo\" type=\"email\">"
            "<input name=\"contrasena\" type=\"password\"><button type=\"submit\">Registrar</button>"
            "</form><form data-capacidad=\"acceso-inicio\">"
            "<input name=\"usuario\"><input name=\"contrasena\" type=\"password\">"
            "<button type=\"submit\">Entrar</button></form><div role=\"alert\"></div>"
            "</section></main><script>"
            "const clave='sesion_recarga_sonda';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={usuarios:[]};localStorage.setItem(clave,JSON.stringify(datos));}"
            "const claves=new Map();"
            "const seccion=document.querySelector('[data-accion=\"acceso-usuarios\"]');"
            "const registro=document.querySelector('[data-capacidad=\"acceso-registro\"]');"
            "const inicio=document.querySelector('[data-capacidad=\"acceso-inicio\"]');"
            "registro.onsubmit=(evento)=>{evento.preventDefault();"
            "const usuario=registro.elements.correo.value;"
            "datos.usuarios.push({id:'usuario-'+Date.now(),valores:{"
            "nombre:registro.elements.nombre.value,correo:usuario}});"
            "claves.set(usuario,registro.elements.contrasena.value);"
            "sessionStorage.setItem('sesion_sonda',usuario);"
            "localStorage.setItem(clave,JSON.stringify(datos));};"
            "inicio.onsubmit=(evento)=>{evento.preventDefault();"
            "const usuario=inicio.elements.usuario.value;"
            "const aviso=seccion.querySelector('[role=\"alert\"]');"
            "if(claves.get(usuario)!==inicio.elements.contrasena.value){"
            "aviso.textContent='El usuario o la contraseña no son válidos.';return;}"
            "aviso.textContent='';mostrar(usuario);};"
            "function mostrar(usuario){"
            "seccion.querySelectorAll('[data-capacidad=\"acceso-sesion\"]')"
            ".forEach((nodo)=>nodo.remove());"
            "if(!usuario)return;"
            "const sesion=document.createElement('div');"
            "sesion.dataset.capacidad='acceso-sesion';sesion.dataset.usuario=usuario;"
            "const cerrar=document.createElement('button');cerrar.type='button';"
            "cerrar.dataset.capacidad='acceso-cierre';cerrar.textContent='Cerrar';"
            "cerrar.onclick=()=>sesion.remove();"
            "sesion.append(cerrar);seccion.append(sesion);}"
            "document.querySelector('nav a').onclick=(evento)=>{evento.preventDefault();"
            "document.querySelector('main').dataset.pantalla='cuenta';};"
            "mostrar();"
            "</script></body></html>", encoding="utf-8")
        app = {
            "titulo": "Sesión", "descripcion": "Acceso local.", "idioma": "es",
            "personalidad": "sobria", "navegacion": "superior", "fondo3d": False,
            "persistencia": True, "clave_almacenamiento": "sesion_recarga_sonda",
            "modelos": [{"id": "usuarios", "titulo": "Usuarios", "registros": [], "campos": [
                {"id": "nombre", "etiqueta": "Nombre", "tipo": "texto", "obligatorio": True},
                {"id": "correo", "etiqueta": "Correo", "tipo": "texto", "obligatorio": True},
            ]}],
            "secciones": [{"id": "cuenta", "titulo": "Cuenta", "bloques": [
                {"tipo": "texto", "origen": "plan", "texto": "Cuenta local."},
            ]}],
            "acciones": [{"id": "acceso-usuarios", "tipo": "acceso-local", "pantalla": "cuenta",
                          "modelo": "usuarios", "campo_usuario": "correo",
                          "campos": ["nombre", "correo"]}],
        }

        capturas, error = revisor_visual.capturar_pantallas(
            pagina.as_uri(), str(self.raiz), anchos=((400, 300),), espera_ms=50, app=app)

        self.assertIsNone(error)
        self.assertTrue(capturas[0].ok, capturas[0].error)
        funcional = capturas[0].comprobaciones["funcional"]
        self.assertFalse(funcional["ok"], funcional)
        self.assertEqual(funcional["cobertura"]["acceso-local"],
                         {"declarada": True, "comprobada": False})
        self.assertTrue(any("sesión" in hallazgo and "recarg" in hallazgo
                            for hallazgo in funcional["hallazgos"]), funcional)

    def test_la_sonda_espera_el_registro_local_lento(self):
        html = (
            "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            "<title>Acceso lento</title></head><body>"
            "<nav><a href=\"#cuenta\">Cuenta</a></nav>"
            "<main data-pantalla=\"cuenta\"><section data-accion=\"acceso-usuarios\">"
            "<form data-capacidad=\"acceso-registro\">"
            "<input name=\"nombre\"><input name=\"correo\" type=\"email\">"
            "<input name=\"contrasena\" type=\"password\"><button type=\"submit\">Registrar</button>"
            "</form><form data-capacidad=\"acceso-inicio\">"
            "<input name=\"usuario\"><input name=\"contrasena\" type=\"password\">"
            "<button type=\"submit\">Entrar</button></form><div role=\"alert\"></div>"
            "</section></main><script>"
            "const clave='acceso_lento_sonda';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={usuarios:[]};localStorage.setItem(clave,JSON.stringify(datos));}"
            "const claves=new Map();"
            "const seccion=document.querySelector('[data-accion=\"acceso-usuarios\"]');"
            "const registro=document.querySelector('[data-capacidad=\"acceso-registro\"]');"
            "const inicio=document.querySelector('[data-capacidad=\"acceso-inicio\"]');"
            "const crear=()=>{const usuario=registro.elements.correo.value;"
            "datos.usuarios.push({id:'usuario-'+Date.now(),valores:{"
            "nombre:registro.elements.nombre.value,correo:usuario}});"
            "claves.set(usuario,registro.elements.contrasena.value);"
            "localStorage.setItem(clave,JSON.stringify(datos));};"
            "registro.onsubmit=(evento)=>{evento.preventDefault();setTimeout(crear,700);};"
            "function mostrar(usuario){"
            "seccion.querySelectorAll('[data-capacidad=\"acceso-sesion\"]').forEach((nodo)=>nodo.remove());"
            "const sesion=document.createElement('div');"
            "sesion.dataset.capacidad='acceso-sesion';sesion.dataset.usuario=usuario;"
            "const cerrar=document.createElement('button');cerrar.type='button';"
            "cerrar.dataset.capacidad='acceso-cierre';cerrar.textContent='Cerrar';"
            "cerrar.onclick=()=>sesion.remove();sesion.append(cerrar);seccion.append(sesion);}"
            "inicio.onsubmit=(evento)=>{evento.preventDefault();"
            "const usuario=inicio.elements.usuario.value;"
            "const aviso=seccion.querySelector('[role=\"alert\"]');"
            "if(claves.get(usuario)!==inicio.elements.contrasena.value){"
            "aviso.textContent='El usuario o la contraseña no son válidos.';return;}"
            "aviso.textContent='';mostrar(usuario);};"
            "document.querySelector('nav a').onclick=(evento)=>{evento.preventDefault();"
            "document.querySelector('main').dataset.pantalla='cuenta';};"
            "</script></body></html>"
        )

        funcional = self._sondear("acceso-lento.html", html,
                                  self._app_acceso_sonda("acceso_lento_sonda"))

        self.assertTrue(funcional["ok"], funcional)
        self.assertEqual(funcional["cobertura"]["acceso-local"],
                         {"declarada": True, "comprobada": True})
        self.assertEqual(funcional["hallazgos"], [])
        self.assertTrue(funcional["comprobaciones"]["sesion_no_persistida"])

    def test_la_sonda_rechaza_sesion_guardada_bajo_una_clave_ajena(self):
        html = (
            "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            "<title>Sesión ajena</title></head><body>"
            "<nav><a href=\"#cuenta\">Cuenta</a></nav>"
            "<main data-pantalla=\"cuenta\"><section data-accion=\"acceso-usuarios\">"
            "<form data-capacidad=\"acceso-registro\">"
            "<input name=\"nombre\"><input name=\"correo\" type=\"email\">"
            "<input name=\"contrasena\" type=\"password\"><button type=\"submit\">Registrar</button>"
            "</form><form data-capacidad=\"acceso-inicio\">"
            "<input name=\"usuario\"><input name=\"contrasena\" type=\"password\">"
            "<button type=\"submit\">Entrar</button></form><div role=\"alert\"></div>"
            "</section></main><script>"
            "const clave='acceso_clave_ajena_sonda';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={usuarios:[]};localStorage.setItem(clave,JSON.stringify(datos));}"
            "const claves=new Map();"
            "const seccion=document.querySelector('[data-accion=\"acceso-usuarios\"]');"
            "const registro=document.querySelector('[data-capacidad=\"acceso-registro\"]');"
            "const inicio=document.querySelector('[data-capacidad=\"acceso-inicio\"]');"
            "registro.onsubmit=(evento)=>{evento.preventDefault();"
            "const usuario=registro.elements.correo.value;"
            "datos.usuarios.push({id:'usuario-'+Date.now(),valores:{"
            "nombre:registro.elements.nombre.value,correo:usuario}});"
            "claves.set(usuario,registro.elements.contrasena.value);"
            "localStorage.setItem(clave,JSON.stringify(datos));};"
            "function mostrar(usuario){"
            "seccion.querySelectorAll('[data-capacidad=\"acceso-sesion\"]').forEach((nodo)=>nodo.remove());"
            "const sesion=document.createElement('div');"
            "sesion.dataset.capacidad='acceso-sesion';sesion.dataset.usuario=usuario;"
            "const cerrar=document.createElement('button');cerrar.type='button';"
            "cerrar.dataset.capacidad='acceso-cierre';cerrar.textContent='Cerrar';"
            "cerrar.onclick=()=>{sessionStorage.removeItem('perfil_activo');sesion.remove();};"
            "sesion.append(cerrar);seccion.append(sesion);}"
            "inicio.onsubmit=(evento)=>{evento.preventDefault();"
            "const usuario=inicio.elements.usuario.value;"
            "const aviso=seccion.querySelector('[role=\"alert\"]');"
            "if(claves.get(usuario)!==inicio.elements.contrasena.value){"
            "aviso.textContent='El usuario o la contraseña no son válidos.';return;}"
            "aviso.textContent='';sessionStorage.setItem('perfil_activo',usuario);mostrar(usuario);};"
            "document.querySelector('nav a').onclick=(evento)=>{evento.preventDefault();"
            "document.querySelector('main').dataset.pantalla='cuenta';};"
            "</script></body></html>"
        )

        funcional = self._sondear("acceso-clave-ajena.html", html,
                                  self._app_acceso_sonda("acceso_clave_ajena_sonda"))

        self.assertFalse(funcional["ok"], funcional)
        self.assertEqual(funcional["cobertura"]["acceso-local"],
                         {"declarada": True, "comprobada": False})
        self.assertTrue(any("sesión" in hallazgo for hallazgo in funcional["hallazgos"]), funcional)

    def test_la_sonda_rechaza_que_desaparezca_el_acceso_tras_recargar(self):
        html = (
            "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            "<title>Acceso ausente</title></head><body>"
            "<nav><a href=\"#cuenta\">Cuenta</a></nav>"
            "<main data-pantalla=\"cuenta\"><section data-accion=\"acceso-usuarios\">"
            "<form data-capacidad=\"acceso-registro\">"
            "<input name=\"nombre\"><input name=\"correo\" type=\"email\">"
            "<input name=\"contrasena\" type=\"password\"><button type=\"submit\">Registrar</button>"
            "</form><form data-capacidad=\"acceso-inicio\">"
            "<input name=\"usuario\"><input name=\"contrasena\" type=\"password\">"
            "<button type=\"submit\">Entrar</button></form><div role=\"alert\"></div>"
            "</section></main><script>"
            "const clave='acceso_ausente_sonda';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={usuarios:[]};localStorage.setItem(clave,JSON.stringify(datos));}"
            "const claves=new Map();"
            "const seccion=document.querySelector('[data-accion=\"acceso-usuarios\"]');"
            "const registro=document.querySelector('[data-capacidad=\"acceso-registro\"]');"
            "const inicio=document.querySelector('[data-capacidad=\"acceso-inicio\"]');"
            "registro.onsubmit=(evento)=>{evento.preventDefault();"
            "const usuario=registro.elements.correo.value;"
            "datos.usuarios.push({id:'usuario-'+Date.now(),valores:{"
            "nombre:registro.elements.nombre.value,correo:usuario}});"
            "claves.set(usuario,registro.elements.contrasena.value);"
            "localStorage.setItem(clave,JSON.stringify(datos));};"
            "function mostrar(usuario){"
            "seccion.querySelectorAll('[data-capacidad=\"acceso-sesion\"]').forEach((nodo)=>nodo.remove());"
            "const sesion=document.createElement('div');"
            "sesion.dataset.capacidad='acceso-sesion';sesion.dataset.usuario=usuario;"
            "const cerrar=document.createElement('button');cerrar.type='button';"
            "cerrar.dataset.capacidad='acceso-cierre';cerrar.textContent='Cerrar';"
            "cerrar.onclick=()=>{window.name='';sesion.remove();};"
            "sesion.append(cerrar);seccion.append(sesion);}"
            "inicio.onsubmit=(evento)=>{evento.preventDefault();"
            "const usuario=inicio.elements.usuario.value;"
            "const aviso=seccion.querySelector('[role=\"alert\"]');"
            "if(claves.get(usuario)!==inicio.elements.contrasena.value){"
            "aviso.textContent='El usuario o la contraseña no son válidos.';return;}"
            "aviso.textContent='';window.name='sesion_sonda_activa';mostrar(usuario);};"
            "document.querySelector('nav a').onclick=(evento)=>{evento.preventDefault();"
            "document.querySelector('main').dataset.pantalla='cuenta';};"
            "if(window.name)seccion.remove();"
            "</script></body></html>"
        )

        funcional = self._sondear("acceso-ausente.html", html,
                                  self._app_acceso_sonda("acceso_ausente_sonda"))

        self.assertFalse(funcional["ok"], funcional)
        self.assertEqual(funcional["cobertura"]["acceso-local"],
                         {"declarada": True, "comprobada": False})
        self.assertTrue(any("acceso" in hallazgo and "recarg" in hallazgo
                            for hallazgo in funcional["hallazgos"]), funcional)

    def test_la_sonda_detecta_checkout_sin_descontar_stock(self):
        from especialistas import revisor_visual
        if not revisor_visual.electron_disponible():
            self.skipTest("Electron no está disponible")
        pagina = self.raiz / "checkout-stock.html"
        pagina.write_text(
            "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            "<title>Checkout</title></head><body>"
            "<nav><a href=\"#catalogo\">Catálogo</a><a href=\"#carrito\">Carrito</a></nav>"
            "<main data-pantalla=\"catalogo\">"
            "<section data-accion=\"carrito-compras\">"
            "<select data-capacidad=\"carrito-producto\">"
            "<option value=\"inicial-productos-1\">Producto</option></select>"
            "<button type=\"button\" data-capacidad=\"carrito-agregar\">Añadir</button>"
            "<ul data-capacidad=\"carrito-lineas\"></ul>"
            "<strong data-capacidad=\"carrito-total\" data-valor=\"0\">0</strong>"
            "</section><section data-accion=\"confirmar-pedido\">"
            "<button type=\"button\" data-capacidad=\"checkout-confirmar\">Confirmar</button>"
            "<div data-capacidad=\"checkout-resultado\" hidden></div>"
            "</section></main><script>"
            "const clave='checkout_stock_sonda';"
            "const productoId='inicial-productos-1';"
            "let datos=JSON.parse(localStorage.getItem(clave)||'null');"
            "if(!datos){datos={productos:[{id:productoId,valores:{nombre:'Producto',"
            "precio:10,stock:3}}],pedidos:[],lineas:[],'__dark_carrito__':[]};}"
            "const lista=document.querySelector('[data-capacidad=\"carrito-lineas\"]');"
            "const total=document.querySelector('[data-capacidad=\"carrito-total\"]');"
            "const guardar=()=>{localStorage.setItem(clave,JSON.stringify(datos));dibujar();};"
            "function dibujar(){"
            "const lineas=datos['__dark_carrito__']||[];"
            "const suma=lineas.reduce((acumulado,linea)=>acumulado+10*linea.cantidad,0);"
            "total.dataset.valor=String(suma);total.textContent=String(suma);lista.replaceChildren();"
            "for(const linea of lineas){const li=document.createElement('li');"
            "li.dataset.registroId=linea.productoId;"
            "const cantidad=document.createElement('input');"
            "cantidad.type='number';cantidad.min='1';cantidad.max='3';cantidad.step='1';"
            "cantidad.value=linea.cantidad;cantidad.dataset.capacidad='carrito-cantidad';"
            "cantidad.oninput=()=>{const valor=Number(cantidad.value);"
            "if(Number.isInteger(valor)&&valor>=1){linea.cantidad=Math.min(3,valor);guardar();}};"
            "const quitar=document.createElement('button');quitar.type='button';"
            "quitar.dataset.capacidad='carrito-quitar';quitar.textContent='Quitar';"
            "li.append(cantidad,quitar);lista.append(li);}}"
            "document.querySelector('[data-capacidad=\"carrito-agregar\"]').onclick=()=>{"
            "const lineas=datos['__dark_carrito__']||[];"
            "const existente=lineas.find((linea)=>linea.productoId===productoId);"
            "if(existente)existente.cantidad=Math.min(3,existente.cantidad+1);"
            "else lineas.push({productoId,cantidad:1});"
            "datos['__dark_carrito__']=lineas;guardar();};"
            "lista.addEventListener('click',(evento)=>{"
            "if(!evento.target.matches('[data-capacidad=\"carrito-quitar\"]'))return;"
            "const id=evento.target.closest('[data-registro-id]').dataset.registroId;"
            "datos['__dark_carrito__']=(datos['__dark_carrito__']||[])"
            ".filter((linea)=>linea.productoId!==id);guardar();});"
            "document.querySelectorAll('nav a').forEach((enlace,indice)=>{"
            "enlace.onclick=(evento)=>{evento.preventDefault();"
            "document.querySelector('main').dataset.pantalla=indice===0?'catalogo':'carrito';};});"
            "document.querySelector('[data-capacidad=\"checkout-confirmar\"]').onclick=()=>{"
            "const lineas=datos['__dark_carrito__']||[];if(!lineas.length)return;"
            "const pedidoId='pedido-sonda';"
            "const importe=lineas.reduce((acumulado,linea)=>acumulado+10*linea.cantidad,0);"
            "datos.pedidos.push({id:pedidoId,valores:{total:importe,"
            "fecha:new Date().toISOString().slice(0,10)}});"
            "for(const linea of lineas){datos.lineas.push({id:'linea-'+linea.productoId,"
            "valores:{producto:linea.productoId,pedido:pedidoId,cantidad:linea.cantidad,"
            "precio:10,subtotal:10*linea.cantidad}});}"
            "datos['__dark_carrito__']=[];"
            "const resultado=document.querySelector('[data-capacidad=\"checkout-resultado\"]');"
            "resultado.hidden=false;resultado.textContent='Pedido creado';guardar();};"
            "dibujar();"
            "</script></body></html>", encoding="utf-8")
        app = {
            "titulo": "Checkout", "descripcion": "Tienda local.", "idioma": "es",
            "personalidad": "sobria", "navegacion": "superior", "fondo3d": False,
            "persistencia": True, "clave_almacenamiento": "checkout_stock_sonda",
            "modelos": [
                {"id": "productos", "titulo": "Productos", "registros": [
                    {"origen": "plan", "valores": {"nombre": "Producto", "precio": 10, "stock": 3}},
                ], "campos": [
                    {"id": "nombre", "etiqueta": "Nombre", "tipo": "texto", "obligatorio": True},
                    {"id": "precio", "etiqueta": "Precio", "tipo": "numero", "obligatorio": True},
                    {"id": "stock", "etiqueta": "Stock", "tipo": "numero", "entero": True,
                     "obligatorio": True},
                ]},
                {"id": "pedidos", "titulo": "Pedidos", "registros": [], "campos": [
                    {"id": "total", "etiqueta": "Total", "tipo": "numero", "obligatorio": True},
                    {"id": "fecha", "etiqueta": "Fecha", "tipo": "fecha", "obligatorio": True},
                ]},
                {"id": "lineas", "titulo": "Líneas", "registros": [], "campos": [
                    {"id": "producto", "etiqueta": "Producto", "tipo": "referencia",
                     "modelo": "productos", "obligatorio": True},
                    {"id": "pedido", "etiqueta": "Pedido", "tipo": "referencia",
                     "modelo": "pedidos", "obligatorio": True},
                    {"id": "cantidad", "etiqueta": "Cantidad", "tipo": "numero", "entero": True,
                     "obligatorio": True},
                    {"id": "precio", "etiqueta": "Precio", "tipo": "numero", "obligatorio": True},
                    {"id": "subtotal", "etiqueta": "Subtotal", "tipo": "numero", "obligatorio": True},
                ]},
            ],
            "secciones": [
                {"id": "catalogo", "titulo": "Catálogo", "bloques": [
                    {"tipo": "texto", "origen": "plan", "texto": "Catálogo."},
                ]},
                {"id": "carrito", "titulo": "Carrito", "bloques": [
                    {"tipo": "texto", "origen": "plan", "texto": "Carrito."},
                ]},
            ],
            "acciones": [
                {"id": "carrito-compras", "tipo": "carrito", "pantalla": "catalogo",
                 "modelo": "productos", "campo_titulo": "nombre",
                 "campo_precio": "precio", "campo_stock": "stock"},
                {"id": "confirmar-pedido", "tipo": "checkout", "pantalla": "carrito",
                 "carrito": "carrito-compras", "modelo": "pedidos", "modelo_lineas": "lineas",
                 "campo_total": "total", "campo_fecha": "fecha",
                 "campos_linea": {"producto": "producto", "pedido": "pedido",
                                  "cantidad": "cantidad", "precio": "precio",
                                  "subtotal": "subtotal"}},
            ],
        }

        capturas, error = revisor_visual.capturar_pantallas(
            pagina.as_uri(), str(self.raiz), anchos=((400, 300),), espera_ms=50, app=app)

        self.assertIsNone(error)
        self.assertTrue(capturas[0].ok, capturas[0].error)
        funcional = capturas[0].comprobaciones["funcional"]
        self.assertFalse(funcional["ok"], funcional)
        self.assertEqual(funcional["cobertura"]["checkout"],
                         {"declarada": True, "comprobada": False})
        self.assertTrue(any("stock" in hallazgo for hallazgo in funcional["hallazgos"]), funcional)

    def test_la_sonda_espera_indicadores_y_no_confunde_chips_estaticos(self):
        from especialistas import revisor_visual
        if not revisor_visual.electron_disponible():
            self.skipTest("Electron no está disponible")
        pagina = self.raiz / "indicadores.html"
        pagina.write_text(
            "<!doctype html><html><head><meta charset=\"utf-8\"><style>"
            "html,body{height:100%;margin:0}body{background:#f2efe7;font:16px sans-serif}"
            "</style></head><body><nav><a href=\"#inicio\">Inicio</a></nav><main>"
            "<div data-tipo=\"estadisticas\"><div data-indicadores=\"estaticos\">"
            "<div class=\"estadistica\"><span class=\"etiqueta\">Fijo</span>"
            "<strong class=\"valor\">99</strong></div></div></div>"
            "<div data-tipo=\"estadisticas\"><div data-indicadores=\"calculados\">"
            "<div class=\"estadistica\"><span class=\"etiqueta\">Notas</span>"
            "<strong class=\"valor\">0</strong></div></div></div>"
            "<div data-tipo=\"formulario\"><button class=\"boton\" type=\"button\">Nueva nota</button></div>"
            "<form data-modelo=\"notas\" hidden><input name=\"titulo\"></form>"
            "</main><script>"
            "const clave='indicadores_prueba';"
            "const form=document.querySelector('form');"
            "const principal=document.querySelector('main');"
            "const indicadores=document.querySelector('[data-indicadores=\"calculados\"]');"
            "const contenedorIndicadores=indicadores.parentElement;"
            "const mostrar=()=>{const datos=JSON.parse(localStorage.getItem(clave)||'{\"notas\":[]}');"
            "indicadores.querySelector('.valor').textContent=datos.notas.length;};"
            "document.querySelector('nav a').onclick=(evento)=>{evento.preventDefault();"
            "if(sessionStorage.getItem('recargado')==='1'){"
            "principal.removeAttribute('data-pantalla');indicadores.remove();"
            "setTimeout(()=>{principal.dataset.pantalla='inicio';},75);"
            "setTimeout(()=>{contenedorIndicadores.appendChild(indicadores);},225);"
            "}else{principal.dataset.pantalla='inicio';}};"
            "document.querySelector('button.boton').onclick=()=>{form.hidden=false;};"
            "form.onsubmit=(evento)=>{evento.preventDefault();"
            "const datos=JSON.parse(localStorage.getItem(clave)||'{\"notas\":[]}');"
            "datos.notas.push({id:'usuario-1',valores:{titulo:form.elements.titulo.value}});"
            "localStorage.setItem(clave,JSON.stringify(datos));"
            "sessionStorage.setItem('recargado','1');mostrar();};mostrar();"
            "</script></body></html>", encoding="utf-8")
        app = {
            "titulo": "Indicadores", "descripcion": "Prueba.", "idioma": "es",
            "personalidad": "sobria", "navegacion": "superior", "fondo3d": False,
            "persistencia": True, "clave_almacenamiento": "indicadores_prueba",
            "modelos": [{"id": "notas", "titulo": "Notas", "registros": [],
                         "campos": [{"id": "titulo", "etiqueta": "Título", "tipo": "texto",
                                     "obligatorio": True}]}],
            "secciones": [{"id": "inicio", "titulo": "Inicio", "bloques": [
                {"tipo": "estadisticas", "origen": "plan",
                 "chips": [{"etiqueta": "Fijo", "valor": "99"}]},
                {"tipo": "estadisticas", "indicadores": [{"etiqueta": "Notas", "formato": "numero",
                 "calculo": {"operacion": "conteo", "modelo": "notas"}}]},
                {"tipo": "formulario", "modelo": "notas", "campos": ["titulo"],
                 "boton_abrir": "Nueva nota"},
            ]}],
        }

        capturas, error = revisor_visual.capturar_pantallas(
            pagina.as_uri(), str(self.raiz), anchos=((400, 300),), espera_ms=50, app=app)

        self.assertIsNone(error)
        self.assertTrue(capturas[0].ok, capturas[0].error)
        funcional = capturas[0].comprobaciones["funcional"]
        self.assertTrue(funcional["ok"], funcional)
        self.assertEqual(funcional["indicadores_comprobados"], 1)
        self.assertEqual(funcional["cobertura"]["formulario"],
                         {"declarada": True, "comprobada": True})
        self.assertEqual(funcional["hallazgos"], [])

    def test_el_desplazamiento_horizontal_intencional_no_es_un_elemento_fuera(self):
        from especialistas import revisor_visual
        if not revisor_visual.electron_disponible():
            self.skipTest("Electron no está disponible")
        pagina = self.raiz / "desplazamiento.html"
        pagina.write_text(
            "<!doctype html><html><head><meta=\"utf-8\"><style>"
            "html,body{height:100%;margin:0}body{background:#f2efe7;font:16px sans-serif}"
            ".scroll{width:200px;overflow-x:auto}.ancho{width:600px;height:40px}"
            ".lejos{margin-left:500px;width:100px}"
            "</style></head><body><div class=\"scroll\"><div class=\"ancho\">"
            "<span class=\"lejos\">Columnas</span></div></div></body></html>", encoding="utf-8")

        capturas, error = revisor_visual.capturar_pantallas(
            pagina.as_uri(), str(self.raiz), anchos=((400, 300),), espera_ms=50)

        self.assertIsNone(error)
        self.assertTrue(capturas[0].ok, capturas[0].error)
        comprobaciones = capturas[0].comprobaciones
        self.assertEqual(comprobaciones["elementos_fuera"], 0)
        self.assertFalse(any("fuera del ancho visible" in hallazgo
                             for hallazgo in comprobaciones["hallazgos"]), comprobaciones)

    def test_revision_convierte_fallo_funcional_en_hallazgo(self):
        from especialistas import revisor_visual
        funcional = {"ok": False, "hallazgos": ["el formulario no guardó"]}
        capturas = [revisor_visual.Captura(
            ancho=1440, ruta="escritorio.png",
            comprobaciones={"funcional": funcional})]
        with patch("especialistas.revisor_visual.capturar_pantallas",
                   return_value=(capturas, None)), \
                patch("especialistas.revisor_visual.criticar_captura",
                      return_value=(True, True, [])):
            resultado = revisor_visual.revisar_url(
                "http://localhost", str(self.raiz), "sobria", "guarda y recarga",
                app=json.loads(APP_JSON))
        self.assertFalse(resultado["aprobado"])
        self.assertEqual(resultado["funcional"], funcional)
        self.assertIn("funcional: el formulario no guardó", resultado["hallazgos"])

    def test_revision_critica_escritorio_y_movil(self):
        from especialistas import revisor_visual
        capturas = [
            revisor_visual.Captura(ancho=1440, ruta="escritorio.png"),
            revisor_visual.Captura(ancho=390, ruta="movil.png"),
        ]
        with patch("especialistas.revisor_visual.capturar_pantallas",
                   return_value=(capturas, None)), \
                patch("especialistas.revisor_visual.criticar_captura",
                      side_effect=[(True, True, []), (True, False, ["texto cortado"])]) as criticar:
            resultado = revisor_visual.revisar_url(
                "http://localhost", str(self.raiz), "sobria", "se lee en móvil")
        self.assertEqual(criticar.call_count, 2)
        self.assertFalse(resultado["aprobado"])
        self.assertIn("390px: texto cortado", resultado["hallazgos"])

    def test_comando_npm_rechaza_acciones_fuera_de_la_lista(self):
        coder = EspecialistaCodigo(chat_provider=Mock())
        with self.assertRaises(ValueError):
            coder._comando_npm(str(self.raiz), "ejecutar_script_del_modelo", 1)


class PruebasCompositorWeb(unittest.TestCase):
    """La opción `compositor_piezas` lleva las webs inmersivas a las piezas del kit; apagada, todo sigue igual."""

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory(dir=RAIZ)
        self.addCleanup(self.temporal.cleanup)
        self.raiz = Path(self.temporal.name)
        self.spec = self.raiz / "cumbre.md"
        self.spec.write_text(SPEC_INMERSIVA, encoding="utf-8")

    def coder(self):
        coder = EspecialistaCodigo(chat_provider=Mock())
        coder._ruta_variedad = str(self.raiz / "variedad.json")
        coder._liberar_coder = Mock()
        coder.generar_web_inmersiva = Mock(return_value="inmersiva")
        return coder

    def generar(self, coder):
        return coder.tool_escribir_codigo(
            tarea="(plan)", ruta_destino=str(self.raiz), contenido_md=str(self.spec))

    def test_el_mundo_3d_conserva_su_kit_y_no_se_monta_con_piezas(self):
        coder = self.coder()
        coder.generar_web_compuesta = Mock()
        with patch.object(EspecialistaCodigo, "_compositor_piezas_activo", return_value=True):
            self.assertEqual(self.generar(coder), "inmersiva")
        coder.generar_web_compuesta.assert_not_called()

    def test_una_app_de_react_nunca_va_al_compositor(self):
        self.spec.write_text(SPEC_REACT, encoding="utf-8")
        coder = self.coder()
        coder.generar_app_react = Mock(return_value="app")
        coder.generar_web_compuesta = Mock()
        with patch.object(EspecialistaCodigo, "_compositor_piezas_activo", return_value=True):
            self.assertEqual(self.generar(coder), "app")
        coder.generar_web_compuesta.assert_not_called()

    def test_sin_3d_la_escribe_el_agente(self):
        self.spec.write_text(SPEC_INMERSIVA.replace("Agencias y revistas de viaje.",
                                                    "Agencias y revistas de viaje. Sin 3D."), encoding="utf-8")
        coder = self.coder()
        coder.generar_web_compuesta = Mock()
        coder.crear_con_agente = Mock(return_value="del agente")
        self.assertEqual(self.generar(coder), "del agente")
        coder.generar_web_compuesta.assert_not_called()
        coder.generar_web_inmersiva.assert_not_called()

    def test_la_opcion_se_lee_de_online_coder_y_por_defecto_esta_apagada(self):
        config = self.raiz / "online_coder.json"
        with patch("proveedores.llm.remoto._ruta_config", return_value=str(config)):
            self.assertFalse(EspecialistaCodigo._compositor_piezas_activo())   # sin archivo
            config.write_text(json.dumps({"enabled": True}), encoding="utf-8")
            self.assertFalse(EspecialistaCodigo._compositor_piezas_activo())
            config.write_text(json.dumps({"compositor_piezas": "webs"}), encoding="utf-8")
            self.assertTrue(EspecialistaCodigo._compositor_piezas_activo())
            config.write_text("{roto", encoding="utf-8")
            self.assertFalse(EspecialistaCodigo._compositor_piezas_activo())

    def _compositor_falso(self, entrega_ok=True, parada="APROBADA"):
        """Un CompositorWeb que deja una web hecha donde se le pide, sin modelos ni Electron."""
        class Falso:
            def __init__(self, *a, **k):
                pass

            def componer(self, plan, destino):
                web = os.path.join(destino, "ronda_1", "web")
                os.makedirs(os.path.join(web, "fuentes"))
                os.makedirs(os.path.join(web, "capturas"))
                os.makedirs(os.path.join(destino, "ronda_1", "piezas_editadas", "cierre"))
                for nombre in ("index.html", "estilos.css", "pagina.js"):
                    Path(web, nombre).write_text("x", encoding="utf-8")
                Path(web, "fuentes", "a.woff2").write_text("x", encoding="utf-8")
                Path(web, "capturas", "1.png").write_text("x", encoding="utf-8")
                Path(destino, "web.json").write_text(json.dumps(
                    {"titulo": "Cumbre", "bloques": [{"pieza": "cierre"}]}), encoding="utf-8")
                return {"parada": parada, "entrega": web if entrega_ok else None, "rondas": [
                    {"n": 1, "evaluacion": {"media": 8.2}}], "peticiones": {"escritor": 2}, "avisos": []}
        return Falso

    def test_la_web_compuesta_se_guarda_en_el_proyecto_con_lo_necesario_para_editarla(self):
        coder = EspecialistaCodigo(chat_provider=Mock())
        coder._ruta_variedad = str(self.raiz / "variedad.json")
        coder._liberar_coder = Mock()
        coder._ruta_ultimo_proyecto = str(self.raiz / "ultimo.json")
        esp = coder._es_especificacion(str(self.spec))
        with patch("especialistas.compositor_web.CompositorWeb", self._compositor_falso()):
            mensaje = coder.generar_web_compuesta(esp, str(self.spec), str(self.raiz))
        carpeta = Path(coder.ultima_carpeta_proyecto)
        self.assertIn("Ábrala con doble clic", mensaje)
        self.assertTrue((carpeta / "index.html").is_file())
        self.assertTrue((carpeta / "fuentes" / "a.woff2").is_file())
        self.assertFalse((carpeta / "capturas").exists())      # las capturas de la evaluación no viajan
        self.assertFalse((carpeta / ".composicion").exists())  # el trabajo temporal se limpia
        self.assertTrue((carpeta / ".piezas" / "web.json").is_file())
        self.assertTrue((carpeta / ".piezas" / "piezas_editadas" / "cierre").is_dir())
        estado = json.loads((carpeta / ".dark_project.json").read_text(encoding="utf-8"))
        self.assertEqual(estado["estado"], "completo")
        self.assertEqual(estado["composicion_piezas"]["media"], 8.2)

    def test_si_la_composicion_no_entrega_nada_devuelve_none_y_lo_anota(self):
        coder = EspecialistaCodigo(chat_provider=Mock())
        coder._ruta_variedad = str(self.raiz / "variedad.json")
        coder._liberar_coder = Mock()
        esp = coder._es_especificacion(str(self.spec))
        with patch("especialistas.compositor_web.CompositorWeb", self._compositor_falso(entrega_ok=False)):
            self.assertIsNone(coder.generar_web_compuesta(esp, str(self.spec), str(self.raiz)))
        carpeta = Path(coder.ultima_carpeta_proyecto)
        estado = json.loads((carpeta / ".dark_project.json").read_text(encoding="utf-8"))
        self.assertEqual(estado["estado"], "fallido")
        self.assertFalse((carpeta / ".composicion").exists())

    def test_un_error_inesperado_tampoco_rompe_la_entrega(self):
        coder = EspecialistaCodigo(chat_provider=Mock())
        coder._ruta_variedad = str(self.raiz / "variedad.json")
        coder._liberar_coder = Mock()
        esp = coder._es_especificacion(str(self.spec))
        with patch("especialistas.compositor_web.CompositorWeb", side_effect=RuntimeError("boom")):
            self.assertIsNone(coder.generar_web_compuesta(esp, str(self.spec), str(self.raiz)))


if __name__ == "__main__":
    unittest.main()
