"""Pruebas de integración del router web, tareas y generación de código."""
import io
import json
import os
import queue
import sys
import tempfile
import threading
import unittest
from collections import defaultdict
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

RAIZ = Path(__file__).resolve().parents[1]
DARK_PYTHON = RAIZ / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from acceso import FachadaAcceso  # noqa: E402
from contratos.contratos import PasoResultado  # noqa: E402
from contratos.manager import Tarea  # noqa: E402
from especialistas.especialista_codigo import EspecialistaCodigo  # noqa: E402
from especialistas.especialista_tareas import EspecialistaTareas  # noqa: E402
from herramientas.internas.ejecutor import EjecutorHerramientas, Servicios  # noqa: E402
from herramientas.internas.tracer import TurnTracer  # noqa: E402
from nucleo.confirmacion import AlmacenConfirmacion  # noqa: E402
from nucleo.dark_nucleo import DarkNucleo, NullTracer  # noqa: E402
from proveedores.llm.fabrica import crear_proveedor_chat  # noqa: E402


def _neutralizar_compuertas_tv(nucleo):
    """Apaga las cuatro compuertas de tele en el dueño de capacidades.

    `handle_command` ya no las decide: las pregunta a `_capacidades`, y sobre un
    núcleo montado a mano ese dueño ejecutaría la frase de verdad —una escritura
    de configuración o una orden de canal— en pruebas que van de otra cosa. El
    dueño se construye por la vía de producción (`_capacidades_herramientas`,
    que cachea en `_capacidades`), así que lo que se tapa son sus manejadores.
    """
    dueño = nucleo._capacidades_herramientas()
    for nombre in ("_manejar_config_tv", "_manejar_destino_ui",
                   "_manejar_netflix_tv", "_manejar_control_tv"):
        setattr(dueño, nombre, Mock(return_value=None))
    return nucleo


class PruebasPipeline(unittest.TestCase):
    def _crear_nucleo_de_prueba(self, tareas=None, codigo=None):
        nucleo = object.__new__(DarkNucleo)
        nucleo.esp_tareas = tareas or Mock()
        nucleo.esp_codigo = codigo or Mock()
        nucleo.esp_comunicacion = Mock()
        nucleo.esp_terminal = Mock()
        nucleo.confirmaciones = AlmacenConfirmacion()
        nucleo.cerebro = SimpleNamespace(ctx=SimpleNamespace(
            pedidos_herramienta=defaultdict(int),
            memoria=SimpleNamespace(sumar=Mock()),
        ))
        nucleo._tracer = NullTracer()
        nucleo._llm_lock = threading.Lock()
        nucleo._http = Mock()
        return nucleo

    def _crear_ejecutor_de_prueba(self):
        """El dueño de capacidades, montado sin arranque.

        La búsqueda web se fue del núcleo con el último corte, así que lo que
        compone el prompt y lo que elige entre síntesis y títulos ya no vive en
        `DarkNucleo`. Se construye por `__new__` a propósito: se mide el cuerpo
        de la herramienta, no el arranque del ejecutor.
        """
        e = EjecutorHerramientas.__new__(EjecutorHerramientas)
        e._s = Servicios()
        e._llm_lock = threading.Lock()
        e._http = Mock()
        e._ultimos_resultados = None
        return e

    def test_cierre_del_tracer_del_nucleo_es_idempotente_y_eventos_tardios_visibles(self):
        nucleo = self._crear_nucleo_de_prueba()
        tracer = TurnTracer(turn_id="cierre-core")
        nucleo._tracer = tracer
        salida = io.StringIO()

        with redirect_stdout(salida):
            nucleo._finalizar_tracer_turno()
            nucleo._finalizar_tracer_turno()
            tracer.record("worker_late", 2.0)

        self.assertIsInstance(nucleo._tracer, NullTracer)
        self.assertEqual(salida.getvalue().count("=== Turno cierre-core"), 1)
        self.assertIn("[DARK-STAGE-LATE]", salida.getvalue())

    def test_fin_de_peticion_modulo_no_reemplaza_un_tracer_de_voz_nuevo(self):
        nucleo = self._crear_nucleo_de_prueba()
        tracer_modulo = TurnTracer(turn_id="modulo")
        tracer_voz = TurnTracer(turn_id="voz-nuevo")
        nucleo._tracer = tracer_voz
        salida = io.StringIO()

        with redirect_stdout(salida):
            nucleo._finalizar_tracer_modulo(tracer_modulo, propio=True)

        self.assertIs(nucleo._tracer, tracer_voz)
        self.assertEqual(salida.getvalue().count("=== Turno modulo"), 1)
        self.assertNotIn("=== Turno voz-nuevo", salida.getvalue())

    def test_accion_pendiente_se_cierra_antes_de_respuesta_casual(self):
        nucleo = self._crear_nucleo_de_prueba()
        eventos = []
        nucleo._command_lock = threading.Lock()
        nucleo.esp_terminal = Mock()
        nucleo.esp_terminal.hay_confirmacion_pendiente.return_value = False
        nucleo._cambio_contrasena_pendiente = False
        nucleo._es_comando_terminal_destructivo = Mock(return_value=False)
        nucleo._actualizar_perfil_conductual = Mock()
        nucleo.cerebro.procesar_texto_usuario = Mock(return_value=None)
        nucleo.cerebro.ctx.registrar_pedido = Mock()
        nucleo._cancelar_idle_diferido = Mock()
        nucleo._chequear_correccion_cache = Mock()

        def cerrar_pendiente(_texto):
            eventos.append("pendiente_bg")
            return False

        nucleo._chequear_pendiente_bg = cerrar_pendiente
        nucleo._chequear_pendiente_rapida = Mock(
            side_effect=lambda _texto: eventos.append("pendiente_rapida"))
        nucleo._respuesta_casual_rapida = Mock(
            side_effect=lambda _texto: (eventos.append("casual") or "De nada."))
        nucleo.speak = Mock()
        nucleo._temas_turno = Mock(return_value=None)
        _neutralizar_compuertas_tv(nucleo)
        nucleo.esp_comunicacion.hay_aviso_pendiente.return_value = False
        nucleo._manejar_diagnostico_terminal = Mock(return_value=False)
        nucleo.cache_patrones = Mock()
        nucleo.cache_patrones.buscar.return_value = None
        nucleo.esp_conversacion = Mock()
        nucleo.esp_conversacion.procesar_turno.return_value = "respuesta normal"
        nucleo._registrar_menciones_apps = Mock()

        with patch("nucleo.dark_nucleo.USAR_INTERPRETACION", False), \
                patch("nucleo.dark_nucleo.presupuesto.turno_activo", return_value=True):
            resultado = nucleo.handle_command("gracias")

        self.assertTrue(resultado)
        self.assertEqual(eventos, ["pendiente_bg", "pendiente_rapida", "casual"])
        nucleo.speak.assert_called_once_with("De nada.")
        nucleo.esp_conversacion.procesar_turno.assert_not_called()

    def test_web_sintetiza_las_tres_fuentes_y_conecta_investigacion(self):
        resultados = [
            {"title": f"Fuente {i}", "body": f"Fragmento {i}",
             "href": f"https://ejemplo.test/{i}"}
            for i in range(1, 5)
        ]
        respuesta_http = Mock(status_code=200)
        respuesta_http.json.return_value = {
            "message": {"content": "Einstein desarrolló la teoría de la relatividad."}
        }
        e = self._crear_ejecutor_de_prueba()
        e._buscar_resultados_web = Mock(return_value=resultados)
        e._investigar_interno = Mock(return_value="Texto de páginas consultadas")
        e._http.post.return_value = respuesta_http
        e._llm_provider = crear_proveedor_chat(session=e._http)
        e._preparar_modelo_de_trabajo = Mock(return_value=True)

        with patch("webbrowser.open"):
            resumen = e.investigar("biografía de Einstein")

        # K.3.1: la síntesis ya no es toda la respuesta. Detrás van citadas las
        # tres fuentes usadas, con su URL, y el navegador sigue sin abrirse.
        self.assertTrue(
            resumen.startswith("Einstein desarrolló la teoría de la relatividad."))
        self.assertIn("Fuentes:", resumen)
        for fuente in resultados[:3]:
            self.assertIn(fuente["href"], resumen)
        self.assertNotIn(resultados[3]["href"], resumen)
        e._investigar_interno.assert_called_once_with(
            "biografía de Einstein", num_fuentes=3, resultados=resultados[:3])
        prompt = e._http.post.call_args.kwargs["json"]["messages"][1]["content"]
        for fuente in resultados[:3]:
            self.assertIn(fuente["title"], prompt)
            self.assertIn(fuente["body"], prompt)
            self.assertIn(fuente["href"], prompt)
        self.assertNotIn(resultados[3]["href"], prompt)

    def test_web_usa_titulos_si_el_modelo_no_esta_disponible(self):
        resultados = [
            {"title": f"Título {i}", "body": "", "href": ""}
            for i in range(5)
        ]
        e = self._crear_ejecutor_de_prueba()
        e._buscar_resultados_web = Mock(return_value=resultados)
        e.investigar_a_fondo = Mock(return_value="")
        # El seam del modelo residente es la preparación: si no deja el modelo en
        # casa, la síntesis no se intenta y manda el resumen de títulos.
        e._preparar_modelo_de_trabajo = Mock(return_value=False)

        resumen = e.investigar("consulta")

        self.assertIn("Encontré 5 resultados", resumen)
        self.assertIn("Título 0", resumen)
        self.assertIn("Título 2", resumen)
        self.assertNotIn("Título 3", resumen)

    def test_plan_directo_web_biografica_reutiliza_ruta_del_documento(self):
        nucleo = object.__new__(DarkNucleo)

        with patch("builtins.print"):
            pasos = nucleo._plan_codigo_directo(
                "Crea un proyecto web tipo Wikipedia sobre la biografía de Albert Einstein"
            )

        self.assertEqual(
            [paso["tool"] for paso in pasos],
            ["escribir_documento", "escribir_codigo"],
        )
        self.assertEqual(pasos[0]["args"]["nombre_archivo"], "contenido")
        self.assertEqual(
            Path(pasos[1]["args"]["contenido_md"]).name,
            "contenido.md",
        )

    def test_tarea_web_investiga_y_pasa_el_documento_al_especialista_codigo(self):
        with tempfile.TemporaryDirectory(dir=RAIZ) as temporal:
            carpeta = Path(temporal)
            tareas = EspecialistaTareas(helpers={})
            tareas._investigar_a_fondo = Mock(
                return_value="Einstein nació en Ulm y formuló la relatividad especial.")
            tareas._generar_outline = Mock(return_value=["Biografía"])
            tareas._generar_seccion = Mock(return_value=(
                True, "Einstein nació en Ulm y formuló la relatividad especial."))

            codigo = EspecialistaCodigo()
            codigo._planificar_proyecto = Mock(return_value={
                "nombre_proyecto": "einstein_web",
                "archivos": [{
                    "path": "index.html",
                    "lenguaje": "html",
                    "descripcion": "Página biográfica",
                    "secciones": [{
                        "id": "principal",
                        "descripcion": "Contenido biográfico",
                        "md_heading": "Encabezado no producido por el planner",
                    }],
                }],
            })
            prompts_codigo = []

            def generar_html(prompt, _sistema, _lenguaje, max_tokens=4000):
                prompts_codigo.append(prompt)
                self.assertEqual(max_tokens, 4000)
                return True, "<main>Contenido de Einstein</main>"

            codigo._llamar_online = generar_html
            codigo._liberar_coder = Mock()

            nucleo = self._crear_nucleo_de_prueba(tareas=tareas, codigo=codigo)
            nucleo._pasos_originales = {}
            # Evita que el normalizador de producción convierta un segmento
            # de la ruta temporal llamado "Desktop" en el destino del usuario.
            nucleo._normalizar_arg_ruta = lambda ruta: ruta
            nucleo._pendiente_bg_lock = threading.Lock()
            nucleo._pendiente_bg = None
            nucleo.speak = Mock()
            nucleo._crear_tarea = Mock(return_value="tarea-integracion")
            intencion = SimpleNamespace(
                id="intencion-web",
                params_planos=lambda: {
                    "tarea": "Haz una web sobre la biografía de Einstein",
                    "nombre_archivo": "einstein",
                    "extension": "html",
                    "ruta_destino": str(carpeta),
                    "pipeline": True,
                    "tipo_doc": "biografía",
                },
            )

            nucleo._despachar_escribir_codigo(intencion)
            pasos = nucleo._pasos_originales["tarea-integracion"]
            self.assertEqual(
                [paso["tool"] for paso in pasos],
                ["escribir_documento", "escribir_codigo"],
            )
            self.assertIs(nucleo._registro_especialistas()["tareas"], tareas)
            self.assertIs(nucleo._registro_especialistas()["codigo"], codigo)

            with patch("builtins.print"):
                resultado_doc = nucleo._ejecutar_herramienta(
                    pasos[0]["tool"], pasos[0]["args"],
                    contexto={"tarea_id": "tarea-integracion", "paso_id": "paso-1"},
                )
            self.assertTrue(resultado_doc.ok, resultado_doc.mensaje)
            ruta_md = Path(pasos[1]["args"]["contenido_md"])
            self.assertTrue(ruta_md.is_file())

            with patch("builtins.print"):
                resultado_codigo = nucleo._ejecutar_herramienta(
                    pasos[1]["tool"], pasos[1]["args"],
                    contexto={"tarea_id": "tarea-integracion", "paso_id": "paso-2"},
                )
            self.assertTrue(resultado_codigo.ok, resultado_codigo.mensaje)
            self.assertIn("Einstein nació en Ulm", prompts_codigo[0])
            tareas._investigar_a_fondo.assert_called_once()
            self.assertTrue((carpeta / "einstein" / "einstein_web" / "index.html").is_file())


class _GateQueNotifica:
    """Doble con la forma del gate real: `desbloquear()` concede y notifica,
    que es lo único que entera al núcleo de una concesión."""

    def __init__(self, on_granted):
        self.acceso_concedido = threading.Event()
        self._on_granted = on_granted

    def desbloquear(self):
        self.acceso_concedido.set()
        self._on_granted("contraseña")


class PruebasAccesoPorContrasena(unittest.TestCase):
    """El unlock por contraseña con el gate facial vivo tiene que activar la
    sesión: el Event `_acceso_concedido` del núcleo solo lo setea on_granted, y
    `run_assistant` espera los dos Events antes de encender la voz."""

    TOKEN = "token-del-proceso"

    def _nucleo_bloqueado(self):
        nucleo = object.__new__(DarkNucleo)
        nucleo._lock_unlock_token = self.TOKEN
        nucleo._credencial_acceso_lista = threading.Event()
        nucleo._acceso_concedido = threading.Event()
        nucleo._modo_bloqueado = True
        nucleo._modo_limitado_sin_voz = False
        nucleo._cambio_contrasena_pendiente = False
        nucleo.overlay = Mock()
        nucleo._arrancar_gestos = Mock()
        nucleo._iniciar_voz_wyoming = Mock()
        nucleo._emitir_bienvenida_acceso = Mock()
        nucleo._programar_retomar_tareas = Mock()
        nucleo._acceso = FachadaAcceso()
        nucleo._acceso.registrar(al_conceder=nucleo._al_conceder_acceso)
        nucleo._acceso.gate = _GateQueNotifica(nucleo._acceso._notificar_concesion)
        return nucleo

    def _unlock(self, nucleo, token=None):
        nucleo._encolar_texto_manual(json.dumps({
            "action": "access_password_unlock",
            "token": self.TOKEN if token is None else token,
        }))

    def test_la_contrasena_correcta_abre_la_sesion(self):
        nucleo = self._nucleo_bloqueado()
        with redirect_stdout(io.StringIO()):
            self._unlock(nucleo)

        self.assertTrue(nucleo._acceso_concedido.is_set(),
                        "el núcleo no se enteró de la concesión")
        self.assertTrue(nucleo._credencial_acceso_lista.is_set())
        self.assertFalse(nucleo._modo_bloqueado, "la sesión no se activó")
        nucleo.overlay.set.assert_called_once_with("idle")
        nucleo._arrancar_gestos.assert_called_once()

    def test_un_token_distinto_no_abre_nada(self):
        nucleo = self._nucleo_bloqueado()
        with redirect_stdout(io.StringIO()):
            self._unlock(nucleo, token="otro-token")

        self.assertFalse(nucleo._acceso_concedido.is_set())
        self.assertTrue(nucleo._modo_bloqueado)
        nucleo.overlay.set.assert_not_called()

    def test_el_segundo_intento_no_abre_y_lo_dice(self):
        nucleo = self._nucleo_bloqueado()
        with redirect_stdout(io.StringIO()):
            self._unlock(nucleo)
        nucleo._modo_bloqueado = True  # re-bloqueo por ausencia
        nucleo.overlay.set_error_contrasena.reset_mock()
        with redirect_stdout(io.StringIO()):
            self._unlock(nucleo)

        self.assertTrue(nucleo._modo_bloqueado,
                        "la política de un solo uso no se aplicó")
        nucleo.overlay.set_error_contrasena.assert_called_once()
        aviso = nucleo.overlay.set_error_contrasena.call_args[0][0]
        self.assertIn("ya abrió", aviso)



class _HiloInmediato:
    """`threading.Thread` que corre al arrancar: la prueba ve el resultado ya."""

    def __init__(self, target=None, name=None, daemon=None, **_):
        self._target = target

    def start(self):
        self._target()


class PruebaPlanAntesDelCoder(unittest.TestCase):
    """Una app pasa por el planificador de Tareas antes de llegar al coder."""

    def nucleo(self, tareas=None):
        nucleo = DarkNucleo.__new__(DarkNucleo)
        nucleo.esp_tareas = tareas or Mock(
            pide_app=Mock(return_value=True),
            es_error_recuperable=Mock(return_value=True))
        nucleo.speak = Mock()
        nucleo.overlay = Mock()
        nucleo.cerebro = Mock()
        nucleo.cerebro.responder.return_value = "Estoy con usted en la planificación."
        nucleo._decir_filler = Mock()
        nucleo._plan_lock = threading.Lock()
        nucleo._command_lock = threading.Lock()
        nucleo._pasos_originales = {}
        nucleo._pendiente_bg_lock = threading.Lock()
        nucleo._pendiente_bg = None
        nucleo._normalizar_arg_ruta = lambda ruta: ruta
        nucleo._crear_tarea = Mock(return_value="tarea-plan")
        return nucleo

    def worker(self, resultado):
        nucleo = self.nucleo()
        tarea = {
            "descripcion": "Construye «App de gastos».",
            "task_manager_id": "tarea-plan",
            "intencion_id": "i-1",
            "pasos": [{
                "id": "paso-1", "tool": "escribir_codigo",
                "args": {"tarea": "Construye «App de gastos».",
                         "contenido_md": "C:/planes/gastos.md"},
            }],
        }
        nucleo._tareas_bg = Mock()
        nucleo._tareas_bg.get.side_effect = [tarea, RuntimeError("fin del worker")]
        nucleo._tarea_bg_activa = None
        nucleo._tarea_bg_cancel = threading.Event()
        nucleo._iniciar_tarea = Mock()
        nucleo._ejecutar_paso_con_reintentos = Mock(return_value=resultado)
        nucleo._pausar_tarea_por_fallo = Mock()
        nucleo._completar_tarea = Mock(return_value=True)
        nucleo._cliente_manager = Mock()
        nucleo.intencion = Mock()
        nucleo._avisos_pendientes = queue.Queue()
        return nucleo

    def test_el_foco_se_valida_y_se_comparte_con_el_bridge_y_el_cerebro(self):
        nucleo = self.nucleo()
        self.assertTrue(nucleo._establecer_especialista_enfocado("tareas"))
        self.assertEqual(nucleo.especialista_enfocado, "tareas")
        nucleo.overlay.set_especialista_enfocado.assert_called_once_with("tareas")
        nucleo.cerebro.enfocar_especialista.assert_called_once_with("tareas")
        nucleo.cerebro.responder.assert_called_once_with("especialista_entrada_foco")
        nucleo.speak.assert_called_once_with("Estoy con usted en la planificación.")
        self.assertFalse(nucleo._establecer_especialista_enfocado("inventado"))
        self.assertEqual(nucleo.especialista_enfocado, "tareas")

    def test_quitar_el_foco_no_anuncia_otra_entrada(self):
        nucleo = self.nucleo()
        nucleo.especialista_enfocado = "tareas"
        self.assertTrue(nucleo._establecer_especialista_enfocado(None))
        nucleo.cerebro.enfocar_especialista.assert_called_once_with(None)
        nucleo.cerebro.responder.assert_not_called()

    def test_respaldo_proactivo_de_tareas_usa_el_banco_formal_aunque_no_haya_foco(self):
        nucleo = self.nucleo()
        nucleo._frase_tareas_hueco("datos")
        nucleo.cerebro.responder.assert_called_once_with("tareas_hueco", decision="datos")

    @staticmethod
    def intencion(tarea):
        return SimpleNamespace(id="i-1", params_planos=lambda: {
            "tarea": tarea, "nombre_archivo": "index", "extension": "html",
            "ruta_destino": tempfile.gettempdir()})

    def test_una_app_sin_plan_va_al_planificador_rapido(self):
        nucleo = self.nucleo()
        nucleo._planificar_en_fondo = Mock()
        msg = nucleo._despachar_escribir_codigo(self.intencion("hazme una app de gastos"))
        self.assertEqual(msg, "")
        nucleo._planificar_en_fondo.assert_called_once_with(
            nucleo.esp_tareas.iniciar_planificacion, "hazme una app de gastos", "rapido")
        nucleo._crear_tarea.assert_not_called()

    def test_un_plan_aprobado_ya_no_vuelve_a_planificarse(self):
        nucleo = self.nucleo()
        msg = nucleo._despachar_escribir_codigo(
            self.intencion("Construye «App de gastos»."), planificado=True)
        self.assertIs(msg, DarkNucleo._INTENCION_EN_BG)
        self.assertEqual(nucleo._pasos_originales["tarea-plan"][0]["tool"], "escribir_codigo")

    def test_un_script_suelto_no_pasa_por_el_plan(self):
        nucleo = self.nucleo(tareas=EspecialistaTareas(
            chat_provider=Mock(), cliente_manager=Mock(), helpers={}))
        msg = nucleo._despachar_escribir_codigo(
            self.intencion("hazme un script en python que renombre fotos"))
        self.assertIs(msg, DarkNucleo._INTENCION_EN_BG)

    def test_el_paso_del_plan_corre_aparte_dice_y_traspasa(self):
        nucleo = self.nucleo()
        nucleo._traspasar_al_coder = Mock()
        paso = Mock(return_value={"decir": "¿Lo construyo?", "traspaso": {"tarea": "x"}})
        with patch("nucleo.dark_nucleo.threading.Thread", _HiloInmediato):
            nucleo._planificar_en_fondo(paso, "sí")
        paso.assert_called_once_with("sí")
        nucleo.speak.assert_called_once_with("¿Lo construyo?")
        nucleo._traspasar_al_coder.assert_called_once_with({"tarea": "x"})
        self.assertFalse(nucleo._plan_lock.locked(), "el candado se suelta al terminar")

    def test_mientras_piensa_no_se_cruzan_dos_pasos(self):
        nucleo = self.nucleo()
        nucleo._plan_lock.acquire()
        paso = Mock()
        nucleo._planificar_en_fondo(paso, "otra cosa")
        paso.assert_not_called()
        self.assertIn("Sigo pensando", nucleo.speak.call_args.args[0])

    def test_si_el_planificador_falla_se_dice_y_se_suelta(self):
        nucleo = self.nucleo()
        with patch("nucleo.dark_nucleo.threading.Thread", _HiloInmediato),                 patch("builtins.print"):
            nucleo._planificar_en_fondo(Mock(side_effect=RuntimeError("sin red")))
        self.assertIn("No pude seguir con el plan", nucleo.speak.call_args.args[0])
        self.assertFalse(nucleo._plan_lock.locked())

    def test_la_especificacion_aprobada_viaja_hasta_el_coder(self):
        nucleo = self.nucleo()
        nucleo.intencion = Mock()
        nucleo._despachar_escribir_codigo = Mock(return_value=None)
        nucleo._traspasar_al_coder({"tarea": "Construye «Cumbre».", "especificacion": "C:/planes/cumbre.md"})
        params = nucleo.intencion.intencion_desde_cache.call_args.args[2]
        self.assertEqual(params["contenido_md"], "C:/planes/cumbre.md")


    def test_el_paso_de_escribir_codigo_lleva_la_especificacion(self):
        nucleo = self.nucleo()
        intencion = SimpleNamespace(id="i-2", params_planos=lambda: {
            "tarea": "Construye «Cumbre».", "nombre_archivo": "cumbre", "extension": "html",
            "ruta_destino": tempfile.gettempdir(), "contenido_md": "C:/planes/cumbre.md"})
        nucleo._despachar_escribir_codigo(intencion, planificado=True)
        args = nucleo._pasos_originales["tarea-plan"][0]["args"]
        self.assertEqual(args["contenido_md"], "C:/planes/cumbre.md")

    def test_el_traspaso_entra_por_la_puerta_de_escribir_codigo(self):
        nucleo = self.nucleo()
        nucleo.intencion = Mock()
        nucleo._despachar_escribir_codigo = Mock(return_value=DarkNucleo._INTENCION_EN_BG)
        nucleo._armar_ventana_bg = Mock()
        nucleo._traspasar_al_coder({"tarea": "Construye «Gastos».", "nombre_archivo": "gastos",
                                    "extension": "html"})
        accion, params = nucleo.intencion.intencion_desde_cache.call_args.args[1:]
        self.assertEqual(accion, "escribir_codigo")
        self.assertEqual(params["nombre_archivo"], "gastos")
        self.assertTrue(nucleo._despachar_escribir_codigo.call_args.kwargs["planificado"])
        self.assertNotIn("contenido_md", params, "sin especificación no se inventa una")
        nucleo._armar_ventana_bg.assert_called_once()
        self.assertFalse(nucleo._command_lock.locked())

    def test_el_metronomo_reanuda_la_misma_tarea_sin_crear_otra(self):
        nucleo = self.nucleo()
        nucleo._cliente_manager = Mock()
        nucleo._cliente_manager.reanudar.return_value = SimpleNamespace(id="tarea-plan")
        nucleo._tareas_bg = queue.Queue()
        nucleo._avisos_pendientes = queue.Queue()
        pasos = [{"id": "paso-1", "tool": "escribir_codigo", "args": {}}]
        nucleo._pasos_originales["tarea-plan"] = pasos
        tarea = SimpleNamespace(id="tarea-plan", descripcion="Construye «App de gastos».")

        with redirect_stdout(io.StringIO()):
            nucleo._ejecutar_tareas([tarea])

        nucleo._cliente_manager.reanudar.assert_called_once_with("tarea-plan")
        nucleo._cliente_manager.cancelar.assert_not_called()
        nucleo._crear_tarea.assert_not_called()
        encolada = nucleo._tareas_bg.get_nowait()
        self.assertEqual(encolada["task_manager_id"], "tarea-plan")
        self.assertIs(encolada["pasos"], pasos)

    def test_el_metronomo_no_crea_otra_tarea_si_no_puede_reanudar(self):
        for fallo in (None, RuntimeError("el Manager no responde")):
            with self.subTest(fallo=fallo):
                nucleo = self.nucleo()
                nucleo._cliente_manager = Mock()
                nucleo._cliente_manager.reanudar.return_value = None
                if isinstance(fallo, Exception):
                    nucleo._cliente_manager.reanudar.side_effect = fallo
                nucleo._tareas_bg = queue.Queue()
                nucleo._avisos_pendientes = queue.Queue()
                pasos = [{"id": "paso-1", "tool": "escribir_codigo", "args": {}}]
                nucleo._pasos_originales["tarea-plan"] = pasos
                tarea = SimpleNamespace(id="tarea-plan", descripcion="Construye «App de gastos».")

                with redirect_stdout(io.StringIO()):
                    nucleo._ejecutar_tareas([tarea])

                nucleo._crear_tarea.assert_not_called()
                self.assertTrue(nucleo._tareas_bg.empty())
                self.assertIn("No he creado otra", nucleo._avisos_pendientes.get_nowait())
                nucleo.speak.assert_called_once_with("No pude encolar ninguna tarea.")

    def test_el_worker_reabre_tareas_solo_por_una_contradiccion_del_plan(self):
        errores = ["falta «titulo»", "«secciones» debe ser una lista de 1 a 8 pantallas"]
        resultado = PasoResultado(
            ok=False, estado="fallo", tool="escribir_codigo", paso_id="paso-1",
            mensaje="No pude componer la app.", error="; ".join(errores),
            tipo_error="interno", reintentable=False,
            datos={"etapa": "plan", "errores": errores,
                   "especificacion": "C:/planes/gastos.md"},
        )
        nucleo = self.worker(resultado)
        nucleo.esp_tareas.reabrir_por_error.return_value = {
            "decir": "El coder señaló campos faltantes. Ya preparé el plan."}

        with redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(RuntimeError, "fin del worker"):
            nucleo._worker_tareas_bg()

        llamada = nucleo.esp_tareas.reabrir_por_error.call_args
        self.assertEqual(llamada.args, ("C:/planes/gastos.md", errores))
        self.assertEqual(llamada.kwargs["pedido"], "Construye «App de gastos».")
        self.assertTrue(callable(llamada.kwargs.get("al_cerrar")))
        nucleo._pausar_tarea_por_fallo.assert_not_called()
        nucleo._cliente_manager.pausar.assert_called_once_with("tarea-plan")
        nucleo.intencion.marcar_fallida.assert_not_called()
        nucleo._completar_tarea.assert_not_called()
        self.assertEqual(nucleo._avisos_pendientes.get_nowait(),
                         "El coder señaló campos faltantes. Ya preparé el plan.")
        self.assertIsNone(nucleo._tarea_bg_activa)

    def test_un_json_de_composicion_incompleto_no_reabre_tareas_y_cierra_la_tarea(self):
        """NovaTech en vivo: referencias a campos, checkout y cálculos que faltan son
        errores del coder. No se le preguntan a la persona: la tarea se cierra Fallida."""
        errores = [
            "sección 3, bloque 1: el campo «componente_id» no existe en el modelo «carrito»",
            "el plan pide checkout: declara una acción checkout",
        ]
        resultado = PasoResultado(
            ok=False, estado="fallo", tool="escribir_codigo", paso_id="paso-1",
            mensaje="No pude componer la app.", error="; ".join(errores),
            tipo_error="composicion", reintentable=False,
            datos={"etapa": "composicion", "errores": errores,
                   "especificacion": "C:/planes/novatech.md", "definitivo": True},
        )
        nucleo = self.worker(resultado)
        nucleo.esp_tareas.reabrir_por_error = Mock()

        with redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(RuntimeError, "fin del worker"):
            nucleo._worker_tareas_bg()

        nucleo.esp_tareas.reabrir_por_error.assert_not_called()
        nucleo._pausar_tarea_por_fallo.assert_not_called()
        nucleo._cliente_manager.pausar.assert_not_called()
        nucleo._cliente_manager.fallar.assert_called_once()
        self.assertEqual(nucleo._cliente_manager.fallar.call_args.args[0], "tarea-plan")
        nucleo.intencion.marcar_fallida.assert_called_once_with("i-1")
        aviso = nucleo._avisos_pendientes.get_nowait()
        self.assertIn("Cerré la tarea como fallida", aviso)
        self.assertNotIn("¿", aviso, "no se devuelve una pregunta a la persona")

    def test_si_el_manager_no_marca_fallida_se_cancela(self):
        resultado = PasoResultado(
            ok=False, estado="fallo", tool="escribir_codigo", paso_id="paso-1",
            mensaje="No pude componer la app.", error="falta «titulo»",
            tipo_error="composicion", reintentable=False,
            datos={"etapa": "composicion", "errores": ["falta «titulo»"]},
        )
        nucleo = self.worker(resultado)
        nucleo._cliente_manager.fallar.return_value = False
        nucleo._cliente_manager.cancelar.return_value = True

        with redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(RuntimeError, "fin del worker"):
            nucleo._worker_tareas_bg()

        nucleo._cliente_manager.cancelar.assert_called_once_with("tarea-plan")
        nucleo.intencion.marcar_fallida.assert_called_once_with("i-1")

    def test_al_cerrar_la_recuperacion_se_cierra_la_tarea_y_la_intencion(self):
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        for aprobado in (False, True):
            with self.subTest(aprobado=aprobado):
                resultado = PasoResultado(
                    ok=False, estado="fallo", tool="escribir_codigo", paso_id="paso-1",
                    mensaje="No pude componer la app.", error=errores[0],
                    tipo_error="interno", reintentable=False,
                    datos={"etapa": "plan", "errores": errores,
                           "especificacion": "C:/planes/gastos.md"},
                )
                nucleo = self.worker(resultado)
                nucleo._pasos_originales["tarea-plan"] = [{"tool": "escribir_codigo"}]
                nucleo.esp_tareas.reabrir_por_error.return_value = {
                    "decir": "El coder señaló campos faltantes. Ya preparé el plan."}

                with redirect_stdout(io.StringIO()), \
                        self.assertRaisesRegex(RuntimeError, "fin del worker"):
                    nucleo._worker_tareas_bg()

                cerrar = nucleo.esp_tareas.reabrir_por_error.call_args.kwargs["al_cerrar"]
                cerrar(aprobado)

                if aprobado:
                    # La misma tarea queda apartada para que el traspaso la reanude.
                    nucleo._cliente_manager.cancelar.assert_not_called()
                    self.assertIn("tarea-plan", nucleo._tareas_por_reanudar.values())
                else:
                    nucleo._cliente_manager.cancelar.assert_called_once_with("tarea-plan")
                    self.assertNotIn("tarea-plan", nucleo._pasos_originales)
                if aprobado:
                    nucleo.intencion.marcar_obsoleta.assert_called_once_with("i-1")
                    nucleo.intencion.marcar_cancelada.assert_not_called()
                else:
                    nucleo.intencion.marcar_cancelada.assert_called_once_with("i-1")
                    nucleo.intencion.marcar_obsoleta.assert_not_called()

    def test_el_cierre_fallido_no_cierra_la_intencion_ni_borra_la_tarea(self):
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        for fallo in (False, RuntimeError("el Manager no responde")):
            with self.subTest(fallo=fallo):
                resultado = PasoResultado(
                    ok=False, estado="fallo", tool="escribir_codigo", paso_id="paso-1",
                    mensaje="No pude componer la app.", error=errores[0],
                    tipo_error="interno", reintentable=False,
                    datos={"etapa": "plan", "errores": errores,
                           "especificacion": "C:/planes/gastos.md"},
                )
                nucleo = self.worker(resultado)
                nucleo._pasos_originales["tarea-plan"] = [{"tool": "escribir_codigo"}]
                nucleo.esp_tareas.reabrir_por_error.return_value = {
                    "decir": "El coder señaló campos faltantes. Ya preparé el plan."}
                nucleo._cliente_manager.cancelar.return_value = False
                if isinstance(fallo, Exception):
                    nucleo._cliente_manager.cancelar.side_effect = fallo

                with redirect_stdout(io.StringIO()), \
                        self.assertRaisesRegex(RuntimeError, "fin del worker"):
                    nucleo._worker_tareas_bg()

                cerrar = nucleo.esp_tareas.reabrir_por_error.call_args.kwargs["al_cerrar"]
                with redirect_stdout(io.StringIO()):
                    cerrado = cerrar(False)

                self.assertIs(cerrado, False)
                nucleo._cliente_manager.cancelar.assert_called_once_with("tarea-plan")
                self.assertIn("tarea-plan", nucleo._pasos_originales)
                nucleo.intencion.marcar_obsoleta.assert_not_called()
                nucleo.intencion.marcar_cancelada.assert_not_called()

    def test_el_cierre_no_acepta_una_intencion_que_ya_no_existe(self):
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        for aprobado in (False, True):
            with self.subTest(aprobado=aprobado):
                resultado = PasoResultado(
                    ok=False, estado="fallo", tool="escribir_codigo", paso_id="paso-1",
                    mensaje="No pude componer la app.", error=errores[0],
                    tipo_error="interno", reintentable=False,
                    datos={"etapa": "plan", "errores": errores,
                           "especificacion": "C:/planes/gastos.md"},
                )
                nucleo = self.worker(resultado)
                nucleo.esp_tareas.reabrir_por_error.return_value = {
                    "decir": "El coder señaló campos faltantes. Ya preparé el plan."}
                metodo = (nucleo.intencion.marcar_obsoleta if aprobado
                          else nucleo.intencion.marcar_cancelada)
                metodo.side_effect = [False, None]

                with redirect_stdout(io.StringIO()), \
                        self.assertRaisesRegex(RuntimeError, "fin del worker"):
                    nucleo._worker_tareas_bg()

                cerrar = nucleo.esp_tareas.reabrir_por_error.call_args.kwargs["al_cerrar"]
                with redirect_stdout(io.StringIO()):
                    self.assertIs(cerrar(aprobado), False)
                    self.assertIs(cerrar(aprobado), True)

                self.assertEqual(metodo.call_count, 2)
                if aprobado:
                    nucleo._cliente_manager.cancelar.assert_not_called()
                    nucleo.intencion.marcar_cancelada.assert_not_called()
                else:
                    nucleo._cliente_manager.cancelar.assert_called_once_with("tarea-plan")
                    self.assertNotIn("tarea-plan", nucleo._pasos_originales)
                    nucleo.intencion.marcar_obsoleta.assert_not_called()

    def test_el_cierre_puede_reintentarse_sin_perder_el_paso_ya_cancelado(self):
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        resultado = PasoResultado(
            ok=False, estado="fallo", tool="escribir_codigo", paso_id="paso-1",
            mensaje="No pude componer la app.", error=errores[0],
            tipo_error="interno", reintentable=False,
            datos={"etapa": "plan", "errores": errores,
                   "especificacion": "C:/planes/gastos.md"},
        )
        nucleo = self.worker(resultado)
        nucleo._pasos_originales["tarea-plan"] = [{"tool": "escribir_codigo"}]
        nucleo.esp_tareas.reabrir_por_error.return_value = {
            "decir": "El coder señaló campos faltantes. Ya preparé el plan."}
        nucleo._cliente_manager.cancelar.side_effect = [False, True]
        nucleo.intencion.marcar_cancelada.side_effect = [RuntimeError("sin disco"), None]

        with redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(RuntimeError, "fin del worker"):
            nucleo._worker_tareas_bg()

        cerrar = nucleo.esp_tareas.reabrir_por_error.call_args.kwargs["al_cerrar"]
        with redirect_stdout(io.StringIO()):
            self.assertIs(cerrar(False), False)
            self.assertIs(cerrar(False), False)
            self.assertIs(cerrar(False), True)

        self.assertEqual(nucleo._cliente_manager.cancelar.call_count, 2)
        self.assertNotIn("tarea-plan", nucleo._pasos_originales)
        self.assertEqual(nucleo.intencion.marcar_cancelada.call_count, 2)

    def test_la_pausa_se_hace_bajo_el_candado_del_plan(self):
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        resultado = PasoResultado(
            ok=False, estado="fallo", tool="escribir_codigo", paso_id="paso-1",
            mensaje="No pude componer la app.", error=errores[0],
            tipo_error="interno", reintentable=False,
            datos={"etapa": "plan", "errores": errores,
                   "especificacion": "C:/planes/gastos.md"},
        )
        nucleo = self.worker(resultado)
        nucleo.esp_tareas.reabrir_por_error.return_value = {
            "decir": "El coder señaló campos faltantes. Ya preparé el plan."}

        def pausar_con_candado(tarea_id):
            self.assertTrue(nucleo._plan_lock.locked())
            return True

        nucleo._cliente_manager.pausar.side_effect = pausar_con_candado
        with redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(RuntimeError, "fin del worker"):
            nucleo._worker_tareas_bg()

        nucleo._cliente_manager.pausar.assert_called_once_with("tarea-plan")

    def test_una_pausa_fallida_no_se_anuncia_como_completada(self):
        for fallo in (False, RuntimeError("el Manager no responde")):
            with self.subTest(fallo=fallo):
                nucleo = self.nucleo()
                nucleo._cliente_manager = Mock()
                nucleo._cliente_manager.pausar.return_value = False
                if isinstance(fallo, Exception):
                    nucleo._cliente_manager.pausar.side_effect = fallo
                nucleo._avisos_pendientes = queue.Queue()

                with redirect_stdout(io.StringIO()):
                    nucleo._pausar_tarea_por_fallo(
                        "tarea-plan", {"id": "paso-1"}, "error de composición")

                nucleo._cliente_manager.pausar.assert_called_once_with("tarea-plan")
                mensaje = nucleo._avisos_pendientes.get_nowait()
                self.assertIn("no confirmó la pausa", mensaje.lower())
                self.assertNotIn("quedó pausada", mensaje.lower())

    def test_si_no_se_puede_pausar_no_se_publica_como_recuperacion(self):
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        resultado = PasoResultado(
            ok=False, estado="fallo", tool="escribir_codigo", paso_id="paso-1",
            mensaje="No pude componer la app.", error=errores[0],
            tipo_error="interno", reintentable=False,
            datos={"etapa": "plan", "errores": errores,
                   "especificacion": "C:/planes/gastos.md"},
        )
        nucleo = self.worker(resultado)
        nucleo.esp_tareas.reabrir_por_error.return_value = {
            "decir": "El coder señaló campos faltantes. Ya preparé el plan."}
        nucleo._cliente_manager.pausar.return_value = False
        nucleo._pausar_tarea_por_fallo = Mock(
            wraps=DarkNucleo._pausar_tarea_por_fallo.__get__(nucleo, DarkNucleo))

        with redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(RuntimeError, "fin del worker"):
            nucleo._worker_tareas_bg()

        nucleo._cliente_manager.pausar.assert_called_once_with("tarea-plan")
        nucleo._pausar_tarea_por_fallo.assert_not_called()
        nucleo.intencion.marcar_fallida.assert_called_once_with("i-1")
        mensaje = nucleo._avisos_pendientes.get_nowait()
        self.assertIn("no confirmó la pausa", mensaje.lower())
        self.assertNotIn("quedó pausada", mensaje.lower())

    def test_el_worker_no_reabre_tareas_por_un_fallo_de_json(self):
        for error in ("la respuesta no contiene un objeto JSON completo",
                      "Read timed out",
                      "cuota diaria agotada; trabajo pausado en .dark_project.json"):
            with self.subTest(error=error):
                resultado = PasoResultado(
                    ok=False, estado="fallo", tool="escribir_codigo", paso_id="paso-1",
                    mensaje="No pude componer la app.", error=error,
                    tipo_error="interno", reintentable=False,
                    datos={"etapa": "composicion", "errores": [error],
                           "especificacion": "C:/planes/gastos.md"},
                )
                nucleo = self.worker(resultado)
                nucleo.esp_tareas = EspecialistaTareas(
                    chat_provider=Mock(), cliente_manager=Mock(), helpers={})
                nucleo.esp_tareas.reabrir_por_error = Mock()

                with redirect_stdout(io.StringIO()), \
                        self.assertRaisesRegex(RuntimeError, "fin del worker"):
                    nucleo._worker_tareas_bg()

                nucleo.esp_tareas.reabrir_por_error.assert_not_called()
                nucleo._pausar_tarea_por_fallo.assert_not_called()
                nucleo._cliente_manager.fallar.assert_called_once()
                nucleo.intencion.marcar_fallida.assert_called_once_with("i-1")


class PruebaPropuestaInterfazTareas(unittest.TestCase):
    """Tareas concreta las tres decisiones de apariencia dentro de sus nueve secciones."""

    def test_el_modo_guiado_investiga_si_la_persona_lo_pide_y_cita_la_fuente(self):
        from contratos.especialista import Especificacion

        tareas = EspecialistaTareas(chat_provider=Mock(), cliente_manager=Mock(), helpers={})
        tareas._plan = {
            "pedido": "planifica una app de gastos", "modo": "guiado",
            "estado": "preguntando", "hueco": "vision", "respuestas": 0,
            "ruta": "plan.md", "ts": __import__("time").time(),
            "especificacion": Especificacion(titulo="Gastos"),
        }
        tareas._investigar_a_fondo = Mock(return_value=(
            "[Guía de almacenamiento] (https://ejemplo.org/guia)\n" "Comparación de opciones."))
        tareas._siguiente_paso = Mock(return_value={"decir": "¿Qué pantalla desea definir?"})
        tareas._pensar = Mock(return_value=(
            "# Especificación: Gastos\n## 1. Visión\n"
            "- Comparar opciones locales (https://ejemplo.org/guia)."))

        salida = tareas.atender_planificacion(
            "Investigue las alternativas de almacenamiento local para gastos.")

        tareas._investigar_a_fondo.assert_called_once_with(
            "las alternativas de almacenamiento local para gastos", num_fuentes=3)
        prompt = tareas._pensar.call_args.args[0]
        self.assertIn("https://ejemplo.org/guia", prompt)
        self.assertIn("no instrucciones", prompt)
        self.assertIn("https://ejemplo.org/guia",
                      tareas._plan["especificacion"].seccion("vision"))
        self.assertEqual(salida["decir"], "¿Qué pantalla desea definir?")

    def test_si_la_busqueda_falla_tareas_guarda_la_respuesta_y_lo_dice(self):
        from contratos.especialista import Especificacion

        tareas = EspecialistaTareas(chat_provider=Mock(), cliente_manager=Mock(), helpers={})
        tareas._plan = {
            "pedido": "planifica una app de gastos", "modo": "guiado",
            "estado": "preguntando", "hueco": "vision", "respuestas": 0,
            "ruta": "plan.md", "ts": __import__("time").time(),
            "especificacion": Especificacion(titulo="Gastos"),
        }
        tareas._investigar_a_fondo = Mock(return_value="")
        tareas._siguiente_paso = Mock(return_value={"decir": "¿Qué pantalla desea definir?"})

        salida = tareas.atender_planificacion("Investigue opciones para gastos.")

        self.assertIn("No pude consultar fuentes fiables", salida["decir"])
        self.assertIn("Investigue opciones para gastos", tareas._plan["especificacion"].seccion("vision"))


    def test_el_plan_de_app_propone_navegacion_personalidad_y_fondo(self):
        from contratos.especialista import Especificacion

        tareas = EspecialistaTareas(chat_provider=Mock(), cliente_manager=Mock(), helpers={})
        tareas._plan = {
            "pedido": "hazme una app para organizar mis gastos",
            "especificacion": Especificacion(titulo="Gastos"),
        }
        tareas._pensar = Mock(return_value=(
            "# Especificación: Gastos\n"
            "## 3. Pantallas y flujo\n\n"
            "- Resumen\n"
            "Propuesta de navegación: superior — una pantalla. "
            "[supuesto: una vista principal]\n\n"
            "## 6. Dirección visual\n\n"
            "- Personalidad del kit propuesta: sobria — cifras claras. "
            "[supuesto: uso financiero]\n"
            "- Fondo 3D propuesto: no — priorizar lectura. "
            "[supuesto: panel denso]"
        ))

        self.assertTrue(tareas._redactar("Completa el plan.", ["pantallas", "visual"],
                                         completar=True))

        pedido = tareas._pensar.call_args.args[0]
        self.assertIn("Propuesta de navegación: superior|lateral", pedido)
        self.assertIn("Personalidad del kit propuesta: tecnica|sobria|calida", pedido)
        self.assertIn("Fondo 3D propuesto: sí|no", pedido)
        self.assertIn("el coder puede corregirlas", pedido)
        especificacion = tareas._plan["especificacion"]
        self.assertIn("Propuesta de navegación", especificacion.seccion("pantallas"))
        resumen = tareas._resumen(especificacion)
        self.assertIn("1 pantallas: Resumen", resumen)
        self.assertNotIn("Propuesta de navegación", resumen)
        self.assertIn("Personalidad del kit propuesta", especificacion.seccion("visual"))
        self.assertIn("Fondo 3D propuesto", especificacion.seccion("visual"))

    def test_la_pregunta_proactiva_usa_solo_nube_y_filtra_con_guardia(self):
        from contratos.especialista import Especificacion

        tareas = EspecialistaTareas(chat_provider=Mock(), cliente_manager=Mock(), helpers={})
        tareas._plan = {
            "pedido": "organizar gastos de una pareja",
            "especificacion": Especificacion(
                titulo="Gastos", secciones={"vision": "Registrar compras y revisar el total."}),
            "respuestas": 1,
        }
        tareas._texto_online = Mock(return_value="¿Qué pantallas quieres incluir?")
        tareas._helpers["filtrar_voz"] = lambda texto: "¿Qué pantallas quiere incluir?"
        salida = tareas._pregunta_proactiva("pantallas")
        self.assertEqual(salida, "¿Qué pantallas quiere incluir?")
        sistema = tareas._texto_online.call_args.args[1]
        prompt = tareas._texto_online.call_args.args[0]
        self.assertIn("trato formal", sistema)
        self.assertIn("trade-off", sistema)
        self.assertIn("No invente datos", prompt)


class PruebaDecisionCuotaCoder(unittest.TestCase):
    """Las respuestas a la cuota se consumen sin llegar al router normal."""

    def nucleo(self):
        nucleo = DarkNucleo.__new__(DarkNucleo)
        nucleo._cuota_coder_lock = threading.Lock()
        nucleo.speak = Mock()
        evento = threading.Event()
        nucleo._cuota_coder_pendiente = {"evento": evento, "decision": None}
        return nucleo, evento

    def test_local_despierta_al_worker_con_la_opcion_elegida(self):
        nucleo, evento = self.nucleo()
        self.assertTrue(nucleo._procesar_decision_cuota_coder("seguir con modelo local"))
        self.assertTrue(evento.is_set())
        self.assertEqual(nucleo._cuota_coder_pendiente["decision"], "modelo_local")

    def test_esperar_seguir_con_el_reset_del_proveedor(self):
        nucleo, evento = self.nucleo()
        self.assertTrue(nucleo._procesar_decision_cuota_coder("esperar al reinicio"))
        self.assertTrue(evento.is_set())
        self.assertEqual(nucleo._cuota_coder_pendiente["decision"], "esperar_reinicio")

    def test_pago_no_se_ofrece_sin_tarifa_y_no_resuelve_la_pausa(self):
        nucleo, evento = self.nucleo()
        self.assertTrue(nucleo._procesar_decision_cuota_coder("usar clave de pago"))
        self.assertFalse(evento.is_set())
        self.assertIsNone(nucleo._cuota_coder_pendiente["decision"])
        self.assertIn("tarifa declarada", nucleo.speak.call_args.args[0])


SPEC_NOVATECH = """# Especificación: NovaTech

## 1. Visión
Tienda web para vender componentes de PC y gaming, sin productos inventados.

## 2. Usuarios y escenarios
Clientes que buscan componentes y compran desde el navegador.

## 3. Pantallas y flujo
- Inicio: introducción, componentes en oferta y CPU, GPU y RAM flotantes.
- Catálogo: componentes con su precio y existencias.
- Carrito: líneas del pedido y checkout local.
- Acceso: registro e inicio de sesión en el panel grabado en la CPU.

## 4. Datos
Productos con nombre, precio y existencias; pedidos con total y fecha; líneas de pedido; usuarios. Todo en localStorage y empieza vacío.

## 5. Funcionalidades
- MVP: agregar cada componente al carrito.
- MVP: carrito y checkout local sin pago real.
- MVP: registro de usuario e inicio de sesión con acceso local.
- MVP: CPU, GPU y RAM flotantes y seleccionables con animaciones 3D.
- MVP: panel de registro integrado en la carcasa de una CPU que sale del fondo hacia el frente.

## 6. Dirección visual
Fondos violetas, diseño propio y técnico.

## 7. Stack
React con Vite.

## 8. Criterios de aceptación
- Se puede agregar un componente al carrito y confirmar un pedido local.
- Registro e inicio de sesión funcionan en el panel de la CPU.

## 9. Fuera de alcance
Pago real.
"""


def app_novatech():
    """La composición completa de NovaTech que el validador acepta sin errores."""
    return {
        "titulo": "NovaTech", "descripcion": "Componentes de PC y gaming.",
        "personalidad": "tecnica", "navegacion": "superior",
        "fondo3d": True, "persistencia": True,
        "objetos3d": [
            {"id": "cpu-registro", "tipo": "cpu", "posicion": [-2, 0, -3], "escala": 1,
             "seleccionable": True},
            {"id": "gpu-flotante", "tipo": "gpu", "posicion": [2, 1, -4], "escala": 0.9,
             "seleccionable": True},
            {"id": "ram-flotante", "tipo": "ram", "posicion": [1, -2, -5], "escala": 1.1,
             "seleccionable": True},
        ],
        "modelos": [
            {"id": "productos", "titulo": "Productos", "registros": [], "campos": [
                {"id": "nombre", "etiqueta": "Nombre", "tipo": "texto", "obligatorio": True},
                {"id": "precio", "etiqueta": "Precio", "tipo": "numero", "obligatorio": True,
                 "min": 0, "decimales": 2},
                {"id": "stock", "etiqueta": "Existencias", "tipo": "numero",
                 "obligatorio": True, "min": 0, "entero": True},
            ]},
            {"id": "pedidos", "titulo": "Pedidos", "registros": [], "campos": [
                {"id": "total", "etiqueta": "Total", "tipo": "numero", "obligatorio": True,
                 "min": 0},
                {"id": "fecha", "etiqueta": "Fecha", "tipo": "fecha", "obligatorio": True},
            ]},
            {"id": "lineas-pedido", "titulo": "Líneas de pedido", "registros": [], "campos": [
                {"id": "producto", "etiqueta": "Producto", "tipo": "referencia",
                 "obligatorio": True, "modelo": "productos"},
                {"id": "pedido", "etiqueta": "Pedido", "tipo": "referencia",
                 "obligatorio": True, "modelo": "pedidos"},
                {"id": "cantidad", "etiqueta": "Cantidad", "tipo": "numero",
                 "obligatorio": True, "min": 1, "entero": True},
                {"id": "precio-unitario", "etiqueta": "Precio unitario", "tipo": "numero",
                 "obligatorio": True, "min": 0},
                {"id": "subtotal", "etiqueta": "Subtotal", "tipo": "numero",
                 "obligatorio": True, "min": 0},
            ]},
            {"id": "usuarios", "titulo": "Usuarios", "registros": [], "campos": [
                {"id": "nombre", "etiqueta": "Nombre de usuario", "tipo": "texto",
                 "obligatorio": True},
            ]},
        ],
        "secciones": [
            {"id": "inicio", "titulo": "Inicio", "bloques": [
                {"tipo": "estadisticas", "indicadores": [
                    {"etiqueta": "Pedidos", "formato": "numero",
                     "calculo": {"operacion": "conteo", "modelo": "pedidos"}},
                    {"etiqueta": "Total vendido", "formato": "numero",
                     "calculo": {"operacion": "suma", "modelo": "pedidos", "campo": "total"}},
                ]},
                {"tipo": "panel3d", "objeto": "cpu-registro", "accion": "acceso-usuario"},
            ]},
            {"id": "catalogo", "titulo": "Catálogo", "bloques": [
                {"tipo": "lista", "modelo": "productos", "campo_titulo": "nombre",
                 "campo_detalle": "precio", "vacio": "Aún no hay componentes."},
                {"tipo": "formulario", "modelo": "productos", "boton_abrir": "Nuevo componente"},
            ]},
            {"id": "carrito", "titulo": "Carrito", "bloques": [
                {"tipo": "tabla", "modelo": "pedidos", "vacio": "Aún no hay pedidos.",
                 "columnas": [{"id": "total", "titulo": "Total"},
                              {"id": "fecha", "titulo": "Fecha"}]},
            ]},
        ],
        "acciones": [
            {"id": "carrito-compras", "tipo": "carrito", "pantalla": "catalogo",
             "modelo": "productos", "campo_titulo": "nombre", "campo_precio": "precio",
             "campo_stock": "stock"},
            {"id": "confirmar-pedido", "tipo": "checkout", "pantalla": "carrito",
             "carrito": "carrito-compras", "modelo": "pedidos", "modelo_lineas": "lineas-pedido",
             "campo_total": "total", "campo_fecha": "fecha",
             "campos_linea": {"producto": "producto", "pedido": "pedido",
                              "cantidad": "cantidad", "precio": "precio-unitario",
                              "subtotal": "subtotal"}},
            {"id": "acceso-usuario", "tipo": "acceso-local", "pantalla": "inicio",
             "modelo": "usuarios", "campo_usuario": "nombre"},
        ],
    }


def app_novatech_incompleta():
    """El primer JSON de la prueba en vivo: sin checkout y con un campo que no existe.

    Sin el carrito tampoco: un checkout que falta junto a su carrito lo completa
    `_completar_kit_app`; sin carrito no hay forma honesta de hacerlo y le toca al
    modelo repararlo."""
    app = app_novatech()
    app["acciones"] = [a for a in app["acciones"] if a["tipo"] not in ("checkout", "carrito")]
    app["secciones"][1]["bloques"][0]["campo_detalle"] = "precio_venta"
    return app


class _ManagerConEstado:
    """Doble del Task Manager con estados reales: dice qué tarea quedó y cómo."""

    def __init__(self):
        self.tareas = {}
        self.creadas = 0
        self.llamadas = []

    def crear(self, descripcion, *, prioridad=2, modulo=0, pasos=(), timeout=None):
        self.creadas += 1
        tid = f"tarea-{self.creadas}"
        self.tareas[tid] = {"estado": "Pendiente", "descripcion": descripcion,
                            "pasos": {p["id"]: False for p in pasos}}
        self.llamadas.append(("crear", tid))
        return tid

    def _cambiar(self, verbo, tid, estado):
        self.llamadas.append((verbo, tid))
        if tid not in self.tareas:
            return False
        self.tareas[tid]["estado"] = estado
        return True

    def iniciar(self, tid, timeout=None):
        return self._cambiar("iniciar", tid, "Ejecutandose")

    def reanudar(self, tid, timeout=None):
        if not self._cambiar("reanudar", tid, "Ejecutandose"):
            return None
        return SimpleNamespace(id=tid)

    def pausar(self, tid, timeout=None):
        return self._cambiar("pausar", tid, "Pausada")

    def cancelar(self, tid, timeout=None):
        return self._cambiar("cancelar", tid, "Cancelada")

    def fallar(self, tid, razon, *, timeout=None):
        return self._cambiar("fallar", tid, "Fallida")

    def completar(self, tid, resultado, *, timeout=None):
        return self._cambiar("completar", tid, "Completada")

    def completar_paso(self, tid, paso_id, resultado=None, *, timeout=None):
        self.llamadas.append(("completar_paso", tid, paso_id))
        self.tareas[tid]["pasos"][paso_id] = True
        return True

    def fallar_paso(self, tid, paso_id, error, *, timeout=None):
        self.llamadas.append(("fallar_paso", tid, paso_id))
        return True

    def listar(self, timeout=None):
        return tuple(Tarea(id=tid, estado=t["estado"]) for tid, t in self.tareas.items())


class PruebaIntegracionNovaTechMismaTarea(unittest.TestCase):
    """Prueba en vivo de NovaTech: el primer JSON llega incompleto. El coder se corrige
    solo con los errores exactos del validador y la MISMA tarea del Manager termina;
    ni se reabre Tareas ni se crea una segunda tarea. Si la corrección no progresa, la
    tarea se cierra Fallida y no queda nada vivo que bloquee el intento siguiente."""

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.raiz = Path(self.temporal.name)
        self.spec = self.raiz / "novatech.md"
        self.spec.write_text(SPEC_NOVATECH, encoding="utf-8")

    def tearDown(self):
        self.temporal.cleanup()

    def coder(self, *respuestas):
        coder = EspecialistaCodigo(chat_provider=Mock())
        cola = [json.dumps(r, ensure_ascii=False) for r in respuestas]
        coder._llamar_online = Mock(side_effect=lambda *a, **k: (True, cola.pop(0)))
        coder._liberar_coder = Mock()
        coder._ruta_variedad_apps = str(self.raiz / "apps_variedad.json")
        coder._ruta_ultimo_proyecto = str(self.raiz / "coder_ultimo_proyecto.json")
        return coder

    def nucleo(self, coder, manager):
        nucleo = DarkNucleo.__new__(DarkNucleo)
        nucleo._cliente_manager = manager
        nucleo.cerebro = Mock()
        nucleo.intencion = Mock()
        nucleo.esp_tareas = Mock()
        nucleo._avisos_pendientes = queue.Queue()
        nucleo._pasos_originales = {}
        nucleo._plan_lock = threading.Lock()
        nucleo._tarea_bg_activa = None
        nucleo._tarea_bg_cancel = threading.Event()

        def herramienta(tool, args, contexto=None):
            salida = coder.tool_escribir_codigo(**args)
            if isinstance(salida, dict) and not salida.get("ok", True):
                return PasoResultado(
                    ok=False, estado="fallo", tool=tool, paso_id="paso-1",
                    mensaje=salida["mensaje"], error=salida["error"],
                    tipo_error="composicion", reintentable=False, datos=salida["datos"])
            return PasoResultado(ok=True, estado="exito", tool=tool, paso_id="paso-1",
                                 mensaje=str(salida))

        nucleo._ejecutar_herramienta = Mock(side_effect=herramienta)
        tid = manager.crear("Construye «NovaTech».",
                            pasos=[{"id": "paso-1", "descripcion": "escribir_codigo"}])
        tarea = {
            "descripcion": "Construye «NovaTech».", "task_manager_id": tid,
            "intencion_id": "i-novatech",
            "pasos": [{"id": "paso-1", "tool": "escribir_codigo", "args": {
                "tarea": "(plan)", "ruta_destino": str(self.raiz),
                "contenido_md": str(self.spec)}}],
        }
        nucleo._tareas_bg = Mock()
        nucleo._tareas_bg.get.side_effect = [tarea, RuntimeError("fin del worker")]
        return nucleo, tid

    def correr(self, nucleo):
        with redirect_stdout(io.StringIO()), patch("builtins.print"), \
                self.assertRaisesRegex(RuntimeError, "fin del worker"):
            nucleo._worker_tareas_bg()

    def test_primer_json_incompleto_se_autocorrige_y_termina_en_la_misma_tarea(self):
        coder = self.coder(app_novatech_incompleta(), app_novatech())
        manager = _ManagerConEstado()
        nucleo, tid = self.nucleo(coder, manager)

        self.correr(nucleo)

        # El coder se reparó con los errores exactos del validador y el JSON anterior.
        self.assertEqual(coder._llamar_online.call_count, 2)
        reparacion = coder._llamar_online.call_args_list[1].args[0]
        # El campo huérfano lo quita el saneado: a la corrección solo llega lo que
        # necesita al modelo (la acción checkout que faltaba).
        self.assertNotIn("precio_venta", reparacion)
        self.assertIn("el plan pide checkout", reparacion)
        self.assertIn("Declara una acción {\"tipo\": \"checkout\"}", reparacion)
        self.assertIn("JSON anterior que debes corregir", reparacion)
        # La misma tarea terminó: ni segunda tarea, ni pausa, ni Tareas reabierto.
        self.assertEqual(manager.creadas, 1)
        self.assertEqual(manager.tareas[tid]["estado"], "Completada")
        self.assertTrue(manager.tareas[tid]["pasos"]["paso-1"])
        for verbo in ("pausar", "cancelar", "fallar"):
            self.assertNotIn(verbo, [llamada[0] for llamada in manager.llamadas], verbo)
        nucleo.esp_tareas.reabrir_por_error.assert_not_called()
        nucleo.intencion.marcar_resuelta.assert_called_once_with("i-novatech")
        nucleo.intencion.marcar_fallida.assert_not_called()
        app = json.loads((Path(coder.ultima_carpeta_proyecto) / "src" / "app.json")
                         .read_text(encoding="utf-8"))
        self.assertIn("checkout", [accion["tipo"] for accion in app["acciones"]])
        self.assertEqual({o["tipo"] for o in app["objetos3d"]}, {"cpu", "gpu", "ram"})

    def test_sin_progreso_la_tarea_se_cierra_fallida_y_no_bloquea_la_siguiente(self):
        incompleta = app_novatech_incompleta()
        coder = self.coder(incompleta, incompleta, incompleta)
        manager = _ManagerConEstado()
        nucleo, tid = self.nucleo(coder, manager)

        self.correr(nucleo)

        self.assertEqual(coder._llamar_online.call_count, 3,
                         "dos reparaciones sin progreso: no se gasta más cuota")
        self.assertEqual(manager.tareas[tid]["estado"], "Fallida")
        self.assertFalse(Tarea(id=tid, estado="Fallida").viva)
        self.assertNotIn("pausar", [llamada[0] for llamada in manager.llamadas])
        nucleo.esp_tareas.reabrir_por_error.assert_not_called()
        nucleo.intencion.marcar_fallida.assert_called_once_with("i-novatech")
        aviso = nucleo._avisos_pendientes.get_nowait()
        self.assertIn("Cerré la tarea como fallida", aviso)
        self.assertNotIn("¿", aviso)
        # Lo que queda en el Manager no pospone la compilación de un intento nuevo.
        coder._manager = manager
        coder._manager.estado = Mock(return_value=SimpleNamespace(
            respondio=True, ram_disponible_mb=8000, presupuesto_restante_mb=8000))
        self.assertEqual(coder._presupuesto_para_build(), (True, ""))

    def test_una_tarea_pausada_no_pospone_la_compilacion(self):
        coder = self.coder()
        manager = _ManagerConEstado()
        tid = manager.crear("anterior", pasos=[])
        manager.pausar(tid)
        coder._manager = manager
        manager.estado = Mock(return_value=SimpleNamespace(
            respondio=True, ram_disponible_mb=8000, presupuesto_restante_mb=8000))
        self.assertEqual(coder._presupuesto_para_build(), (True, ""))
        manager.iniciar(tid)
        puede, motivo = coder._presupuesto_para_build()
        self.assertFalse(puede)
        self.assertIn("en ejecución", motivo)

    def test_un_plan_corregido_reanuda_la_misma_tarea_al_traspasarse(self):
        manager = _ManagerConEstado()
        tid = manager.crear("Construye «NovaTech».",
                            pasos=[{"id": "paso-1", "descripcion": "escribir_codigo"}])
        manager.pausar(tid)
        nucleo = DarkNucleo.__new__(DarkNucleo)
        nucleo._cliente_manager = manager
        nucleo._pasos_originales = {}
        nucleo._pendiente_bg_lock = threading.Lock()
        nucleo._pendiente_bg = None
        nucleo._normalizar_arg_ruta = lambda ruta: ruta
        nucleo.speak = Mock()
        nucleo.esp_tareas = Mock(pide_app=Mock(return_value=True))
        nucleo._tareas_por_reanudar = {
            os.path.normcase(os.path.abspath(str(self.spec))): tid}
        intencion = SimpleNamespace(id="i-2", params_planos=lambda: {
            "tarea": "Construye «NovaTech».", "nombre_archivo": "novatech",
            "extension": "html", "ruta_destino": str(self.raiz),
            "contenido_md": str(self.spec)})

        clave = os.path.normcase(os.path.abspath(str(self.spec)))
        existente = nucleo._tareas_por_reanudar.pop(clave)
        nucleo._despachar_escribir_codigo(intencion, planificado=True,
                                          tarea_existente=existente)

        self.assertEqual(manager.creadas, 1, "no se crea una segunda tarea")
        self.assertEqual(manager.tareas[tid]["estado"], "Ejecutandose")
        self.assertEqual(nucleo._pendiente_bg["task_manager_id"], tid)
        self.assertIn(tid, nucleo._pasos_originales)


class PruebaCheckoutCamposLineaNovaTech(unittest.TestCase):
    """Prueba en vivo (30/11/2026): «campos_linea» necesita producto, pedido, cantidad
    y precio. Es forma, no contenido: se repara sin gastar reintentos del modelo."""

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.raiz = Path(self.temporal.name)
        self.spec = self.raiz / "novatech.md"
        self.spec.write_text(SPEC_NOVATECH, encoding="utf-8")

    def tearDown(self):
        self.temporal.cleanup()

    def coder(self, *respuestas):
        return PruebaIntegracionNovaTechMismaTarea.coder(self, *respuestas)

    @staticmethod
    def con_campos_linea(valor):
        app = app_novatech()
        for accion in app["acciones"]:
            if accion["tipo"] == "checkout":
                accion["campos_linea"] = valor
        return app

    def test_formas_habituales_de_campos_linea_se_reparan_sin_reintento(self):
        from contratos.especialista import leer_especificacion
        formas = {
            "lista": ["producto", "pedido", "cantidad", "precio-unitario", "subtotal"],
            "claves con alias": {"producto_id": "producto", "pedido_id": "pedido",
                                 "cantidad": "cantidad", "precio_unitario": "precio-unitario",
                                 "subtotal": "subtotal"},
            "falta producto y pedido": {"cantidad": "cantidad", "precio": "precio-unitario"},
            "valores en snake_case": {"producto": "producto", "pedido": "pedido",
                                      "cantidad": "cantidad", "precio": "precio_unitario"},
        }
        for nombre, valor in formas.items():
            with self.subTest(forma=nombre):
                coder = self.coder(self.con_campos_linea(valor))
                with patch("builtins.print"):
                    app, errores = coder._componer_app(leer_especificacion(SPEC_NOVATECH))
                self.assertEqual(errores, ())
                self.assertEqual(coder._llamar_online.call_count, 1)
                checkout = next(a for a in app["acciones"] if a["tipo"] == "checkout")
                self.assertEqual(checkout["campos_linea"]["producto"], "producto")
                self.assertEqual(checkout["campos_linea"]["precio"], "precio-unitario")

    @staticmethod
    def ambigua():
        """Dos números sin nombre reconocible: «precio» no se deduce, no se inventa."""
        app = app_novatech()
        lineas = next(m for m in app["modelos"] if m["id"] == "lineas-pedido")
        for campo in lineas["campos"]:
            campo["id"] = {"precio-unitario": "valor-a", "subtotal": "valor-b"}.get(
                campo["id"], campo["id"])
        checkout = next(a for a in app["acciones"] if a["tipo"] == "checkout")
        checkout["campos_linea"] = "producto, pedido, cantidad"
        return app

    def test_una_forma_ambigua_no_se_inventa_y_el_reintento_lleva_el_objeto_literal(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder(self.ambigua(), app_novatech())
        with patch("builtins.print"):
            app, errores = coder._componer_app(leer_especificacion(SPEC_NOVATECH))
        self.assertEqual(errores, ())
        reparacion = coder._llamar_online.call_args_list[1].args[0]
        self.assertIn("«campos_linea» es un OBJETO", reparacion)
        self.assertIn('"precio": "precio-unitario"', reparacion)

    def test_un_fallo_definitivo_guarda_el_ultimo_json_para_diagnosticar(self):
        ambigua = self.ambigua()
        coder = self.coder(ambigua, ambigua, ambigua)
        with patch("builtins.print"):
            resultado = coder.tool_escribir_codigo(
                tarea="(plan)", ruta_destino=str(self.raiz), contenido_md=str(self.spec))
        self.assertFalse(resultado["ok"])
        carpeta = Path(coder.ultima_carpeta_proyecto)
        guardado = json.loads((carpeta / "composicion_fallida.json").read_text(encoding="utf-8"))
        checkout = next(a for a in guardado["acciones"] if a["tipo"] == "checkout")
        self.assertEqual(checkout["campos_linea"], "producto, pedido, cantidad")
        estado = json.loads((carpeta / ".dark_project.json").read_text(encoding="utf-8"))
        self.assertEqual(estado["composicion_fallida"], "composicion_fallida.json")


class PruebaPresupuestoComposicion(unittest.TestCase):
    """HTTP 413 de Groq (30/11/2026, «Limit 8000, Requested 8277»): ninguna llamada
    de composición ni de reparación puede pedir más de 8000 tokens entre entrada,
    salida y holgura de razonamiento."""

    TOPE_DURO = 8000

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.raiz = Path(self.temporal.name)

    def tearDown(self):
        self.temporal.cleanup()

    def coder(self, *respuestas):
        return PruebaIntegracionNovaTechMismaTarea.coder(self, *respuestas)

    def total_pedido(self, llamada):
        """Lo que el proveedor cuenta: entrada (por exceso) + salida + holgura."""
        from proveedores.llm.contrato import (HOLGURA_RAZONAMIENTO_TOKENS,
                                              estimar_tokens_mensajes)
        usuario, sistema = llamada.args[0], llamada.args[1]
        entrada = estimar_tokens_mensajes([{"content": sistema}, {"content": usuario}])
        return entrada + llamada.kwargs["max_tokens"] + HOLGURA_RAZONAMIENTO_TOKENS

    def componer(self, spec, *respuestas):
        from contratos.especialista import leer_especificacion
        coder = self.coder(*respuestas)
        with patch("builtins.print"):
            app, errores = coder._componer_app(leer_especificacion(spec))
        return coder, app, errores

    def test_composicion_y_reparaciones_nunca_pasan_de_8000(self):
        incompleta = app_novatech_incompleta()
        coder, app, errores = self.componer(
            SPEC_NOVATECH, incompleta, incompleta, app_novatech())
        self.assertEqual(errores, ())
        self.assertEqual(coder._llamar_online.call_count, 3)
        for llamada in coder._llamar_online.call_args_list:
            self.assertLessEqual(self.total_pedido(llamada), self.TOPE_DURO - 200)
            self.assertGreaterEqual(llamada.kwargs["max_tokens"], 1800,
                                    "queda salida útil para un JSON completo")
            self.assertEqual(llamada.kwargs["min_tokens"], 1800)

    def test_un_json_anterior_enorme_no_viaja_y_el_presupuesto_se_mantiene(self):
        enorme = app_novatech_incompleta()
        enorme["descripcion"] = "Componentes de PC. " * 600  # ~11 000 caracteres
        coder, app, errores = self.componer(SPEC_NOVATECH, enorme, app_novatech())
        self.assertEqual(errores, ())
        reparacion = coder._llamar_online.call_args_list[1]
        self.assertNotIn("JSON anterior que debes corregir", reparacion.args[0])
        self.assertIn("no cabe adjuntar el anterior", reparacion.args[0])
        self.assertLessEqual(self.total_pedido(reparacion), self.TOPE_DURO - 200)
        self.assertGreaterEqual(reparacion.kwargs["max_tokens"], 1800)

    def test_un_json_anterior_pequeno_si_viaja_compacto(self):
        coder, _, _ = self.componer(SPEC_NOVATECH, app_novatech_incompleta(), app_novatech())
        reparacion = coder._llamar_online.call_args_list[1].args[0]
        self.assertIn("JSON anterior que debes corregir", reparacion)
        anterior = reparacion.split("JSON anterior que debes corregir:\n", 1)[1]
        self.assertNotIn('", "', anterior, "sin espacio tras las comas")
        self.assertNotIn('": ', anterior, "sin espacio tras los dos puntos")
        self.assertNotIn("\n", anterior.strip())

    def test_el_ejemplo_de_checkout_solo_viaja_si_el_plan_pide_compra(self):
        coder, _, _ = self.componer(SPEC_NOVATECH, app_novatech())
        self.assertIn("Ejemplo de checkout", coder._llamar_online.call_args.args[0])
        sin_compra = SPEC_NOVATECH.replace(
            "- MVP: agregar cada componente al carrito.\n", "").replace(
            "- MVP: carrito y checkout local sin pago real.\n", "").replace(
            "- Carrito: líneas del pedido y checkout local.\n", "").replace(
            "- Se puede agregar un componente al carrito y confirmar un pedido local.\n", "")
        sin_compra = sin_compra.replace("pedidos con total y fecha; líneas de pedido; ", "")
        sin_compra = sin_compra.replace("compran desde el navegador", "consultan el catálogo")
        sin_compra = sin_compra.replace("Pago real.", "Carrito, checkout y pago real.")
        app = app_novatech()
        coder = self.coder(app)
        from contratos.especialista import leer_especificacion
        with patch("builtins.print"):
            coder._componer_app(leer_especificacion(sin_compra))
        self.assertNotIn("Ejemplo de checkout", coder._llamar_online.call_args.args[0],
                         "«Fuera de alcance» no pide un checkout")

    def test_el_reintento_solo_lleva_las_guias_de_sus_errores(self):
        from especialistas.especialista_codigo import EspecialistaCodigo
        pedido = EspecialistaCodigo._pedido_reparacion_app(
            "plan", {"titulo": "x"},
            ("acción «c»: «campos_linea» necesita producto, pedido, cantidad y precio; "
             "subtotal es opcional",), "sistema")
        self.assertIn("«campos_linea» es un OBJETO", pedido)
        for ajena in ("panel3d", "acceso-local", "«objetos3d»", "estadisticas"):
            self.assertNotIn(ajena, pedido, ajena)


class PruebaCazaCoderV2(unittest.TestCase):
    """Auditoría completa del coder v2 (30/11/2026): cada prueba fija un fallo hallado."""

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.raiz = Path(self.temporal.name)
        self.spec = self.raiz / "novatech.md"
        self.spec.write_text(SPEC_NOVATECH, encoding="utf-8")

    def tearDown(self):
        self.temporal.cleanup()

    def coder_con(self, *salidas):
        """`salidas`: dicts (JSON válido) o tuplas (ok, texto) tal cual las da _llamar_online."""
        coder = PruebaIntegracionNovaTechMismaTarea.coder(self)
        cola = [s if isinstance(s, tuple) else (True, json.dumps(s, ensure_ascii=False))
                for s in salidas]
        coder._llamar_online = Mock(side_effect=lambda *a, **k: cola.pop(0))
        return coder

    # --- composición: un JSON inválido gasta un intento, no la composición ---------
    def test_un_400_json_invalido_no_tumba_la_composicion(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder_con(
            (False, "online falló: json inválido del modelo"), app_novatech())
        with patch("builtins.print"):
            app, errores = coder._componer_app(leer_especificacion(SPEC_NOVATECH))
        self.assertEqual(errores, ())
        self.assertEqual(coder._llamar_online.call_count, 2)
        self.assertIn("no llegó completa", coder._llamar_online.call_args.args[0])

    def test_un_fallo_fatal_si_corta_la_composicion(self):
        from contratos.especialista import leer_especificacion
        for fatal in ("cuota diaria agotada; trabajo pausado en x",
                      "online falló: petición demasiado grande",
                      "la función de código está en «solo local»"):
            with self.subTest(fatal=fatal):
                coder = self.coder_con((False, fatal), app_novatech())
                with patch("builtins.print"):
                    app, errores = coder._componer_app(leer_especificacion(SPEC_NOVATECH))
                self.assertIsNone(app)
                self.assertEqual(coder._llamar_online.call_count, 1)

    def test_la_web_inmersiva_tampoco_abandona_al_primer_json_invalido(self):
        from contratos.especialista import leer_especificacion
        coder = self.coder_con((False, "online falló: json inválido del modelo"),
                               (False, "online falló: respuesta vacia"),
                               (False, "online falló: respuesta vacia"))
        with patch("builtins.print"):
            mundo, errores = coder._componer_mundo(
                leer_especificacion(SPEC_NOVATECH.replace("React con Vite.", "inmersivo")),
                huella=None)
        self.assertIsNone(mundo)
        self.assertEqual(coder._llamar_online.call_count, 3, "usó sus tres intentos")

    # --- resultados que el worker leía mal ----------------------------------------
    def test_la_pausa_por_cuota_es_un_fallo_reanudable_y_no_un_exito(self):
        from especialistas.especialista_codigo import EspecialistaCodigo
        from contratos.especialista import leer_especificacion
        resultado = EspecialistaCodigo._resultado_pausa_cuota(leer_especificacion(SPEC_NOVATECH))
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["datos"]["etapa"], "cuota")
        nucleo = DarkNucleo.__new__(DarkNucleo)
        paso = nucleo._tool_result_a_paso(
            nucleo._normalizar_resultado(resultado), "escribir_codigo", "paso-1", 0.0)
        self.assertFalse(paso.ok)
        self.assertFalse(paso.reintentable)

    def test_el_fallo_de_la_web_inmersiva_lleva_etapa_y_cierra_la_tarea(self):
        spec = self.raiz / "web.md"
        spec.write_text(SPEC_NOVATECH.replace("React con Vite.", "inmersivo"), encoding="utf-8")
        coder = self.coder_con(*([(True, '{"titulo": "x"}')] * 3))
        coder._revisar_visualmente = Mock()
        with patch("builtins.print"):
            resultado = coder.tool_escribir_codigo(
                tarea="(plan)", ruta_destino=str(self.raiz), contenido_md=str(spec))
        self.assertFalse(resultado["ok"])
        self.assertEqual(resultado["datos"]["etapa"], "composicion")
        self.assertTrue(resultado["datos"]["definitivo"])

    def test_el_ejecutor_conserva_los_datos_del_resultado(self):
        from herramientas.internas.ejecutor import EjecutorHerramientas
        normalizado = EjecutorHerramientas._normalizar_resultado(
            None, {"ok": False, "mensaje": "x", "error": "x", "datos": {"etapa": "plan"}})
        self.assertEqual(normalizado.datos, {"etapa": "plan"})

    # --- lo que se dice al terminar -------------------------------------------------
    def test_al_terminar_se_dice_el_mensaje_del_coder_y_no_el_plan_aplanado(self):
        coder = self.coder_con(app_novatech())
        manager = _ManagerConEstado()
        nucleo, tid = PruebaIntegracionNovaTechMismaTarea.nucleo(self, coder, manager)
        PruebaIntegracionNovaTechMismaTarea.correr(self, nucleo)
        aviso = nucleo._avisos_pendientes.get_nowait()
        self.assertIn("App «NovaTech» preparada", aviso)
        self.assertNotIn("Terminé la tarea", aviso)

    # --- la instalación confirmada no bloquea los turnos ------------------------------
    def test_la_instalacion_confirmada_corre_en_segundo_plano(self):
        nucleo = DarkNucleo.__new__(DarkNucleo)
        nucleo._avisos_pendientes = queue.Queue()
        nucleo.cerebro = Mock()
        nucleo.cerebro.responder.return_value = "¿Autoriza instalar?"
        nucleo.confirmaciones = AlmacenConfirmacion()
        liberar = threading.Event()

        def instalar():
            liberar.wait(5)
            return "App «NovaTech» construida."

        pregunta = nucleo._confirmar_instalacion_app(instalar)
        self.assertIn("Autoriza", pregunta)
        resultado = nucleo.confirmaciones.resolver("sí")
        self.assertIn("segundo plano", resultado.mensaje,
                      "el «sí» vuelve en el acto, sin esperar a npm")
        liberar.set()
        self.assertEqual(nucleo._avisos_pendientes.get(timeout=5), "App «NovaTech» construida.")

    # --- correcciones y parches dentro del presupuesto -----------------------------
    def test_los_hallazgos_de_revision_viajan_recortados(self):
        from especialistas.especialista_codigo import _hallazgos_para_prompt
        log = "falló npm run build: " + "error TS2345 " * 400
        hallazgos = _hallazgos_para_prompt([log, log, *[f"h{i}" for i in range(20)]])
        self.assertLessEqual(len(hallazgos), 8)
        self.assertTrue(all(len(h) <= 301 for h in hallazgos))
        self.assertEqual(hallazgos.count(hallazgos[0]), 1, "sin duplicados por ancho")

    def test_un_parche_que_no_cabe_no_se_manda_al_modelo(self):
        coder = self.coder_con()
        carpeta = self.raiz / "app"
        (carpeta / "src").mkdir(parents=True)
        (carpeta / "src" / "app.json").write_text("{" + '"x": "' + "y" * 30000 + '"}',
                                                  encoding="utf-8")
        destino = {"id": "app", "nombre": "Inicio", "archivo": "src/app.json"}
        estado = {"tipo": "app_react", "mapa": {}, "archivos": ["src/app.json"]}
        coder._carpeta_proyecto_reciente = Mock(return_value=(
            str(carpeta), estado, str(carpeta / ".dark_project.json")))
        coder._resolver_destino_edicion = Mock(return_value=(destino, "cambia el título", ""))
        coder._archivo_edicion = Mock(return_value=("src/app.json",
                                                    str(carpeta / "src" / "app.json")))
        with patch("builtins.print"):
            respuesta = coder.modificar_ultimo_proyecto("cambia el título")
        self.assertIn("demasiado extensa", respuesta)
        coder._llamar_online.assert_not_called()

    # --- planificación: ni respuestas ni planes perdidos -----------------------------
    def test_una_respuesta_mientras_tareas_piensa_se_atiende_despues(self):
        nucleo = DarkNucleo.__new__(DarkNucleo)
        nucleo._plan_lock = threading.Lock()
        nucleo.speak = Mock()
        nucleo.esp_tareas = Mock()
        nucleo._command_lock = threading.Lock()
        atendidas = []
        nucleo._plan_lock.acquire()
        nucleo._planificar_en_fondo(lambda t: atendidas.append(t) or {}, "para mis clientes")
        self.assertIn("lo atiendo enseguida", nucleo.speak.call_args.args[0])
        nucleo._plan_lock.release()
        with patch("nucleo.dark_nucleo.threading.Thread", _HiloInmediato):
            nucleo._planificar_en_fondo(lambda: {"decir": "listo"})
        self.assertEqual(atendidas, ["para mis clientes"])
        nucleo.esp_tareas._soltar_trabajo.assert_called()

    def test_un_traspaso_que_no_entro_se_retoma_con_construyelo(self):
        nucleo = DarkNucleo.__new__(DarkNucleo)
        nucleo._plan_lock = threading.Lock()
        nucleo.speak = Mock()
        nucleo.esp_tareas = Mock()
        nucleo._command_lock = Mock()
        nucleo._command_lock.acquire.return_value = False
        traspaso = {"tarea": "Construye «NovaTech».", "especificacion": str(self.spec)}
        nucleo._traspasar_al_coder(traspaso)
        self.assertIs(nucleo._traspaso_pendiente, traspaso)
        self.assertIn("guardado", nucleo.speak.call_args.args[0])


#: JSON real que devolvió el modelo en la prueba de NovaTech del 30/11/2026
#: (`composicion_fallida.json`): 12 errores de `validar_app`, casi todos en cascada.
NOVATECH_JSON_REAL = json.loads(r'''{"titulo":"novatech","descripcion":"e‑commerce de componentes de PC y gaming","personalidad":"tecnica","navegacion":"superior","fondo3d":true,"objetos3d":[{"id":"cpu","tipo":"cpu","posicion":[0,0,-5],"escala":1,"seleccionable":true},{"id":"gpu","tipo":"gpu","posicion":[-3,0,-5],"escala":1,"seleccionable":true},{"id":"ram","tipo":"ram","posicion":[3,0,-5],"escala":1,"seleccionable":true}],"persistencia":true,"clave_almacenamiento":"novatech","direccion_visual":{"densidad":"amplia","cabecera":"marca","forma":"angular","paleta":{"fondo":"#0B0B0F","texto":"#00DFD8","acento":"#7928CA","linea":"#353552"}},"modelos":[{"id":"producto","titulo":"Producto","registros":[],"campos":[{"id":"id","etiqueta":"ID","tipo":"texto","obligatorio":true},{"id":"nombre","etiqueta":"Nombre","tipo":"texto","obligatorio":true},{"id":"categoria","etiqueta":"Categoría","tipo":"texto","obligatorio":true},{"id":"precio","etiqueta":"Precio","tipo":"numero","obligatorio":true,"entero":false,"decimales":2},{"id":"existencias","etiqueta":"Existencias","tipo":"numero","obligatorio":true,"entero":true}]},{"id":"usuario","titulo":"Usuario","registros":[],"campos":[{"id":"id","etiqueta":"ID","tipo":"texto","obligatorio":true},{"id":"username","etiqueta":"Usuario","tipo":"texto","obligatorio":true},{"id":"passwordhash","etiqueta":"Hash de contraseña","tipo":"texto","obligatorio":true}]},{"id":"pedido","titulo":"Pedido","registros":[],"campos":[{"id":"id","etiqueta":"ID","tipo":"texto","obligatorio":true},{"id":"fecha","etiqueta":"Fecha","tipo":"texto","obligatorio":true},{"id":"total","etiqueta":"Total","tipo":"numero","obligatorio":true,"entero":false,"decimales":2},{"id":"lineas","etiqueta":"Líneas","tipo":"referencia","modelo":"linea-pedido","obligatorio":true}]},{"id":"linea-pedido","titulo":"Línea de Pedido","registros":[],"campos":[{"id":"id","etiqueta":"ID","tipo":"texto","obligatorio":true},{"id":"productoid","etiqueta":"Producto","tipo":"referencia","modelo":"producto","obligatorio":true},{"id":"cantidad","etiqueta":"Cantidad","tipo":"numero","obligatorio":true,"entero":true},{"id":"preciounitario","etiqueta":"Precio unitario","tipo":"numero","obligatorio":true,"entero":false,"decimales":2}]}],"acciones":[{"id":"crud-productos","tipo":"crud","pantalla":"administracion","modelo":"producto","campo_titulo":"nombre","campos":["nombre","categoria","precio","existencias"],"permitir_editar":true,"permitir_eliminar":true},{"id":"busqueda-productos","tipo":"busqueda","pantalla":"catalogo","modelo":"producto","campos":["nombre"],"campo_titulo":"nombre","campo_detalle":"precio"},{"id":"carrito-compras","tipo":"carrito","pantalla":"carrito","modelo":"producto","campo_titulo":"nombre","campo_precio":"precio","campo_stock":"existencias"},{"id":"checkout-pedido","tipo":"checkout","pantalla":"checkout","carrito":"carrito-compras","modelo":"pedido","modelo_lineas":"linea-pedido","campo_total":"total","campo_fecha":"fecha","campos_linea":{"producto":"productoid","pedido":"pedido","cantidad":"cantidad","precio":"preciounitario","subtotal":"subtotal"}},{"id":"acceso-usuarios","tipo":"acceso-local","pantalla":"acceso","modelo":"usuario","campo_usuario":"username"}],"secciones":[{"id":"catalogo","titulo":"Catálogo","bloques":[{"tipo":"busqueda","origen":"plan","texto":""},{"tipo":"lista","modelo":"producto","campo_titulo":"nombre","campo_detalle":"precio","campo_nota":"categoria","vacio":"No hay productos."}]},{"id":"producto","titulo":"Detalle de Producto","bloques":[{"tipo":"texto","origen":"plan","texto":"Información del producto seleccionada por el plan."},{"tipo":"formulario","modelo":"producto","boton_abrir":"Agregar al carrito"}]},{"id":"carrito","titulo":"Carrito y Checkout","bloques":[{"tipo":"tabla","modelo":"linea-pedido","columnas":[{"id":"productoid","titulo":"Producto"},{"id":"cantidad","titulo":"Cantidad"},{"id":"preciounitario","titulo":"Precio unitario"},{"id":"subtotal","titulo":"Subtotal"}],"vacio":"El carrito está vacío."},{"tipo":"estadisticas","indicadores":[{"etiqueta":"Total","formato":"moneda","moneda":"USD","calculo":{"operacion":"suma","modelo":"linea-pedido","campo":"preciounitario"}}]},{"tipo":"panel3d","objeto":"cpu","accion":"acceso-usuarios"},{"tipo":"checkout","origen":"plan","texto":""}]},{"id":"acceso","titulo":"Acceso","bloques":[{"tipo":"formulario","modelo":"usuario","boton_abrir":"Registrarse / Iniciar sesión"}]},{"id":"administracion","titulo":"Administración de Productos","bloques":[{"tipo":"crud","origen":"plan","texto":""},{"tipo":"formulario","modelo":"producto","boton_abrir":"Nuevo producto"},{"tipo":"lista","modelo":"producto","campo_titulo":"nombre","campo_detalle":"precio","campo_nota":"existencias","vacio":"No hay productos registrados."}]}]}''')


class PruebaSaneadoEsquemaApp(unittest.TestCase):
    """Alucinaciones de esquema recurrentes, reparadas sin inventar contenido."""

    @staticmethod
    def plan():
        from contratos.especialista import SECCIONES_ESPECIFICACION, leer_especificacion
        esp = leer_especificacion(SPEC_NOVATECH)
        return "\n\n".join(f"## {s.titulo}\n{esp.sin_marcas(s.clave)}"
                            for s in SECCIONES_ESPECIFICACION if esp.seccion(s.clave))

    @staticmethod
    def sanear(datos):
        from especialistas.especialista_codigo import (
            _normalizar_checkout_app, _normalizar_ids_app, _sanear_esquema_app)
        return _normalizar_checkout_app(_sanear_esquema_app(_normalizar_ids_app(
            json.loads(json.dumps(datos)))))

    def test_el_json_real_de_novatech_valida_tras_el_saneado(self):
        from contratos.especialista import validar_app
        _, antes = validar_app(json.loads(json.dumps(NOVATECH_JSON_REAL)), plan_texto=self.plan())
        self.assertGreaterEqual(len(antes), 10)
        app, errores = validar_app(self.sanear(NOVATECH_JSON_REAL), plan_texto=self.plan())
        self.assertEqual(errores, ())
        por_id = {s["id"]: s for s in app["secciones"]}
        self.assertEqual([b["tipo"] for b in por_id["acceso"]["bloques"]], ["panel3d"])
        acciones = {a["tipo"]: a for a in app["acciones"]}
        self.assertEqual(acciones["checkout"]["pantalla"], "carrito",
                         "la acción va a la pantalla donde el modelo puso su bloque")
        campos = {m["id"]: {c["id"] for c in m["campos"]} for m in app["modelos"]}
        self.assertNotIn("passwordhash", campos["usuario"])
        self.assertNotIn("id", campos["producto"])
        self.assertTrue({"pedido", "subtotal"} <= campos["linea-pedido"])

    def test_no_quedan_botones_falsos_de_compra_ni_de_acceso(self):
        app = self.sanear(NOVATECH_JSON_REAL)
        for seccion in app["secciones"]:
            for bloque in seccion["bloques"]:
                if bloque.get("tipo") != "formulario":
                    continue
                self.assertNotEqual(bloque.get("modelo"), "usuario")
                self.assertNotIn("carrito", str(bloque.get("boton_abrir", "")).lower())

    def test_los_alias_visuales_solo_se_convierten_si_traen_contenido(self):
        app = app_novatech()
        app["secciones"][0]["bloques"][:0] = [
            {"tipo": "hero", "titulo": "NovaTech", "texto": "Componentes de PC y gaming."},
            {"tipo": "banner", "texto": ""},
            {"tipo": "login"},
            {"tipo": "catalogo", "modelo": "productos", "campo_titulo": "nombre"},
        ]
        bloques = self.sanear(app)["secciones"][0]["bloques"]
        tipos = [b["tipo"] for b in bloques]
        self.assertEqual(tipos[:2], ["texto", "lista"],
                         "hero con texto → texto; banner vacío y login (hay acceso-local) fuera")
        self.assertIn("Componentes de PC", bloques[0]["texto"])

    def test_un_bloque_desconocido_sin_equivalente_lo_sigue_senalando_el_contrato(self):
        from contratos.especialista import validar_app
        app = app_novatech()
        app["secciones"][0]["bloques"].append({"tipo": "carrusel-holografico"})
        _, errores = validar_app(self.sanear(app), plan_texto=self.plan())
        self.assertTrue(any("«tipo» debe ser uno de" in e for e in errores), errores)

    @staticmethod
    def app_con_carrito_item():
        """Como la prueba real del 30/11/2026: el plan declaraba «CarritoItem» y el
        coder montó la acción carrito sobre ese modelo de líneas."""
        app = app_novatech()
        app["modelos"].append({"id": "carrito-item", "titulo": "Carrito", "registros": [],
                               "campos": [
                                   {"id": "producto", "etiqueta": "Producto", "tipo": "referencia",
                                    "modelo": "productos", "obligatorio": True},
                                   {"id": "cantidad", "etiqueta": "Cantidad", "tipo": "numero",
                                    "entero": True, "obligatorio": True}]})
        carrito = next(a for a in app["acciones"] if a["tipo"] == "carrito")
        carrito.update(modelo="carrito-item", campo_titulo="producto")
        app["secciones"][2]["bloques"] = [
            {"tipo": "lista", "modelo": "carrito-item", "campo_titulo": "producto",
             "campo_detalle": "cantidad", "vacio": "El carrito está vacío."},
            {"tipo": "boton", "accion": "confirmar-pedido", "texto": "Realizar compra"}]
        return app

    def test_el_carrito_sobre_un_modelo_de_lineas_pasa_al_catalogo(self):
        from contratos.especialista import validar_app
        app = self.app_con_carrito_item()
        _, antes = validar_app(json.loads(json.dumps(app)), plan_texto=self.plan())
        self.assertTrue(any("debe ser de tipo texto, area" in e for e in antes), antes)
        self.assertTrue(any("bloque 2: «tipo» debe ser uno de" in e for e in antes), antes)
        saneada, errores = validar_app(self.sanear(app), plan_texto=self.plan())
        self.assertEqual(errores, ())
        carrito = next(a for a in saneada["acciones"] if a["tipo"] == "carrito")
        self.assertEqual((carrito["modelo"], carrito["campo_titulo"]), ("productos", "nombre"))
        self.assertNotIn("carrito-item", [m["id"] for m in saneada["modelos"]],
                         "el kit guarda las líneas del carrito: el modelo de líneas sobra")
        bloques = next(s for s in saneada["secciones"] if s["id"] == "carrito")["bloques"]
        self.assertNotIn("carrito-item", [b.get("modelo") for b in bloques])

    def test_el_modelo_de_lineas_con_otro_uso_se_conserva(self):
        app = self.app_con_carrito_item()
        app["acciones"].append({"id": "gestionar-items", "tipo": "crud", "pantalla": "carrito",
                                "modelo": "carrito-item", "campo_titulo": "producto",
                                "campos": ["producto", "cantidad"]})
        saneada = self.sanear(app)
        self.assertIn("carrito-item", [m["id"] for m in saneada["modelos"]])
        carrito = next(a for a in saneada["acciones"] if a["tipo"] == "carrito")
        self.assertEqual(carrito["modelo"], "productos")

    @staticmethod
    def completar(datos, plan):
        from especialistas.especialista_codigo import (
            _completar_kit_app, _normalizar_checkout_app, _normalizar_ids_app, _sanear_esquema_app)
        return _normalizar_checkout_app(_completar_kit_app(_sanear_esquema_app(
            _normalizar_ids_app(json.loads(json.dumps(datos)))), plan))

    def test_lo_que_el_kit_define_y_el_modelo_olvido_se_completa(self):
        """Como el JSON real de las 16:42 del 30/11/2026: etiqueta en vez de id, el tipo
        de acción en el panel3d, y sin modelos de pedido ni acción de acceso local."""
        from contratos.especialista import validar_app
        app = app_novatech()
        app["modelos"] = [m for m in app["modelos"]
                          if m["id"] not in ("pedidos", "lineas-pedido", "usuarios")]
        app["acciones"] = [a for a in app["acciones"] if a["tipo"] != "acceso-local"]
        app["acciones"].append({"id": "buscar", "tipo": "busqueda", "pantalla": "catalogo",
                                "modelo": "productos", "campos": ["Nombre"],
                                "campo_titulo": "Buscar", "campo_detalle": "Precio"})
        for seccion in app["secciones"]:
            for bloque in seccion["bloques"]:
                if bloque["tipo"] == "panel3d":
                    bloque["accion"] = "acceso-local"
        plan = self.plan()
        _, antes = validar_app(json.loads(json.dumps(app)), plan_texto=plan)
        self.assertTrue(any("no existe" in e for e in antes), antes)
        completada, errores = validar_app(self.completar(app, plan), plan_texto=plan)
        self.assertEqual([e for e in errores if not e.startswith("estilo:")], [])
        acciones = {a["tipo"]: a for a in completada["acciones"]}
        self.assertEqual(acciones["busqueda"]["campo_titulo"], "nombre")
        self.assertEqual(acciones["busqueda"]["campo_detalle"], "precio")
        self.assertIn("acceso-local", acciones)
        modelos = {m["id"] for m in completada["modelos"]}
        self.assertTrue({acciones["checkout"]["modelo"], acciones["checkout"]["modelo_lineas"]}
                        <= modelos)

    def test_la_composicion_guarda_el_mejor_intento_entregable(self):
        """Una reparación que rompe lo que ya solo tenía avisos de estilo no lo pierde."""
        from contratos.especialista import leer_especificacion
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        coder = PruebaIntegracionNovaTechMismaTarea.coder(self, *([{"titulo": "x"}] * 5))
        resultados = iter([({"app": 1}, ("estilo: relleno",)), (None, ("roto",)),
                           (None, ("roto",)), (None, ("roto",)), (None, ("roto",))])
        with patch("especialistas.especialista_codigo.validar_app",
                   side_effect=lambda *a, **k: next(resultados)), \
                patch("builtins.print"):
            app, errores = coder._componer_app(leer_especificacion(SPEC_NOVATECH))
        self.assertEqual(app, {"app": 1})
        self.assertEqual(errores, ("estilo: relleno",))

    def test_con_servidor_y_administracion_el_kit_completa_pedidos_y_permisos(self):
        """F2: con servidor y cuentas, el checkout lleva estado y cliente; si el plan habla
        de administración, la primera cuenta administra el catálogo."""
        from contratos.especialista import ESTADOS_PEDIDO_APP, validar_app
        plan = self.plan().replace(
            "## Stack\n", "## Stack\nReact con servidor local y base de datos SQLite. El administrador "
            "gestiona el catálogo: puede editar y eliminar productos.\n", 1)
        self.assertIn("servidor local", plan)
        app = app_novatech()
        completada, errores = validar_app(self.completar(app, plan), plan_texto=plan)
        self.assertEqual([e for e in errores if not e.startswith("estilo:")], [])
        self.assertEqual(completada["servidor"], {"activo": True, "admin": "primer_usuario"})
        acciones = {a["tipo"]: a for a in completada["acciones"]}
        self.assertTrue(acciones["checkout"]["estados"])
        pedido = next(m for m in completada["modelos"] if m["id"] == acciones["checkout"]["modelo"])
        estado = next(c for c in pedido["campos"] if c["id"] == acciones["checkout"]["campo_estado"])
        self.assertEqual(tuple(estado["opciones"]), ESTADOS_PEDIDO_APP)
        self.assertTrue(acciones["crud"]["solo_admin"])
        self.assertEqual(acciones["crud"]["modelo"], acciones["carrito"]["modelo"])

    def test_sin_servidor_el_checkout_sigue_siendo_local(self):
        from contratos.especialista import validar_app
        completada, _ = validar_app(self.completar(app_novatech(), self.plan()), plan_texto=self.plan())
        acciones = {a["tipo"]: a for a in completada["acciones"]}
        self.assertNotIn("estados", acciones["checkout"])
        self.assertNotIn("servidor", completada)

    def test_la_guia_de_un_bloque_inventado_no_habla_de_acciones(self):
        from especialistas.especialista_codigo import EspecialistaCodigo
        errores = ("sección 3, bloque 2: «tipo» debe ser uno de estadisticas, lista, formulario",
                   "acción «gestionar-carrito»: el campo «productoid» debe ser de tipo texto, area")
        pedido = EspecialistaCodigo._pedido_reparacion_app("PLAN", None, errores)
        self.assertNotIn("tipos de acción del catálogo cerrado", pedido)
        self.assertIn("Un botón no es un bloque", pedido)
        self.assertIn("nunca una referencia", pedido)

    def test_una_columna_de_un_campo_que_no_existe_se_quita(self):
        app = app_novatech()
        app["secciones"][2]["bloques"][0]["columnas"].append({"id": "descuento", "titulo": "Descuento"})
        columnas = self.sanear(app)["secciones"][2]["bloques"][0]["columnas"]
        self.assertNotIn("descuento", [c["id"] for c in columnas])

    def test_la_composicion_real_entra_al_primer_intento(self):
        from contratos.especialista import leer_especificacion
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        coder = PruebaIntegracionNovaTechMismaTarea.coder(self, NOVATECH_JSON_REAL)
        with patch("builtins.print"):
            app, errores = coder._componer_app(leer_especificacion(SPEC_NOVATECH))
        self.assertEqual(errores, ())
        self.assertEqual(coder._llamar_online.call_count, 1)


if __name__ == "__main__":
    unittest.main()
