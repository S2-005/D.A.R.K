"""Pruebas del pipeline entre Especialista Tareas (planificador de proyectos: la
especificación en MD) y Especialista Código (planificación y ejecución por fases)."""

import os
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
DARK_PYTHON = ROOT / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from especialistas.especialista_tareas import EspecialistaTareas
from especialistas.especialista_codigo import EspecialistaCodigo
from contratos.especialista import (
    Especificacion, SECCIONES_ESPECIFICACION, leer_especificacion, validar_coherencia_especificacion,
)
from nucleo.identidades.guardia import reparar_tuteo


SPEC_COMPLETA = """# Especificación: App de gastos

## 1. Visión
Anotar gastos del hogar y ver en qué se va el dinero.

## 2. Usuarios y escenarios
Una pareja que anota cada compra al salir de la tienda.

## 3. Pantallas y flujo
- Inicio: total del mes y últimos gastos.
- Nuevo gasto: importe, categoría y nota.
- Categorías: reparto del mes.

## 4. Datos
Gasto: importe, categoría, fecha y nota; en localStorage.

## 5. Funcionalidades
- MVP: anotar y listar gastos.
- Después: gráficas.

## 6. Dirección visual
Sobria y densa.
- Tema oscuro. [supuesto]

## 7. Stack
React con Vite: hay varias vistas.

## 8. Criterios de aceptación
- Un gasto anotado sigue ahí al recargar.

## 9. Fuera de alcance
Cuentas de usuario.
"""

SPEC_PARCIAL = """# Especificación: App de recetas

## 1. Visión
Guardar recetas familiares.
"""

ERRORES_COMPOSICION = (
    "falta «titulo»",
    "«secciones» debe ser una lista de 1 a 8 pantallas",
    "el plan pide datos persistentes o calculados: declara «modelos» y conecta los bloques",
    "el plan pide persistencia: «persistencia» debe ser true",
    "el plan pide registrar o modificar datos: declara un «formulario» conectado a un modelo",
)

ERRORES_IDS_Y_CAMPOS = (
    "modelo 2, campo 2: «id» debe ser un slug único en minúsculas",
    "sección 3, bloque 1: el campo «componente_id» no existe en el modelo «carrito»",
)
DATOS_IDS_Y_CAMPOS = (
    "Carrito: componente-id y cantidad. Los ids técnicos de modelos y campos son "
    "slugs únicos en minúsculas, sin espacios ni mayúsculas. La lista del carrito "
    "usa el campo componente-id del modelo carrito."
)
SPEC_IDS_Y_CAMPOS = SPEC_COMPLETA.replace(
    "Gasto: importe, categoría, fecha y nota; en localStorage.", DATOS_IDS_Y_CAMPOS)

SPEC_ALCANCE_CONTRADICTORIO = SPEC_COMPLETA.replace(
    "- MVP: anotar y listar gastos.",
    "- MVP: anotar y listar gastos con carrito y checkout.").replace(
    "Cuentas de usuario.", "Carrito y checkout.")

SPEC_PERSISTENCIA_CONTRADICTORIA = SPEC_COMPLETA.replace(
    "- MVP: anotar y listar gastos.",
    "- MVP: anotar y listar gastos persistentes en localStorage.").replace(
    "Gasto: importe, categoría, fecha y nota; en localStorage.",
    "Gasto: importe, categoría, fecha y nota; solo en memoria, sin persistencia.")

ERROR_PAGO_REAL = (
    "el kit no ejecuta pago real: usa un checkout local sin cobro ni pasarela")

SPEC_PAGO_CONTRADICTORIO = SPEC_COMPLETA.replace(
    "- MVP: anotar y listar gastos.",
    "- MVP: anotar y listar gastos con pago real.")

SPEC_PAGO_LOCAL = SPEC_PAGO_CONTRADICTORIO.replace(
    "pago real", "checkout local sin cobro")

SPEC_OBJETOS_3D = """# Especificación: Tienda de componentes

## 1. Visión
Una tienda local de componentes para PC con catálogo, carrito y acceso de usuario.

## 2. Usuarios y escenarios
Una persona que explora componentes y prepara un pedido en su navegador.

## 3. Pantallas y flujo
- Inicio: CPU, GPU y RAM flotando sobre un fondo violeta.
- Catálogo: buscar componentes y agregarlos al carrito.
- Carrito: revisar cantidades y confirmar un pedido local.
- Acceso: panel de registro integrado en una CPU.

## 4. Datos
Producto: nombre, precio y stock; en localStorage.
Pedido: total y fecha; en localStorage.
LineaPedido: producto, pedido, cantidad, precio unitario y subtotal; en localStorage.
Usuario: nombre de usuario; en localStorage.

## 5. Funcionalidades
- MVP: buscar productos, agregar al carrito, checkout local y registro de usuario.
- CPU, GPU y RAM flotantes y seleccionables con animaciones de movimiento 3D.
- La CPU del panel de registro avanza desde el fondo hacia el frente.

## 6. Dirección visual
Fondo violeta, hardware técnico y una identidad propia de tienda de componentes.

## 7. Stack
React con Vite: varias vistas interactivas y estado compartido.

## 8. Criterios de aceptación
- CPU, GPU y RAM se renderizan en 3D y cambian de posición al seleccionarse.
- El panel de registro pertenece a la CPU y esta se adelanta al abrirlo.
- El carrito y el pedido usan registros persistentes reales.

## 9. Fuera de alcance
Pago real y sincronización en la nube.
"""


def setUpModule():
    # Estas frases se comprueban en español: que no dependan del idioma de este equipo.
    for nombre, valor in (("_guardado", None), ("aplicar_deteccion", False), ("_guardar", None)):
        parche = mock.patch(f"centro.idiomas.{nombre}", return_value=valor)
        parche.start()
        unittest.addModuleCleanup(parche.stop)


class PruebaPlanificadorDeProyectos(unittest.TestCase):
    """Tareas como planificador: escribe la especificación y la pasa al coder."""

    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        parche = patch.object(EspecialistaTareas, "_carpeta_planes",
                              staticmethod(lambda: self.temporal.name))
        parche.start()
        self.addCleanup(parche.stop)

    def tareas(self, *respuestas):
        """Modelo simulado: una respuesta por llamada, y la última se repite.

        El planificador escribe por lotes (varias llamadas por turno) y solo
        acepta de cada respuesta las secciones que pidió, así que devolver la
        especificación entera en cada lote es lo mismo que escribirla por partes.
        """
        tareas = EspecialistaTareas(chat_provider=Mock(), cliente_manager=Mock(), helpers={})
        cola = list(respuestas)
        tareas._pensar = Mock(side_effect=lambda *a, **k: cola.pop(0) if len(cola) > 1 else cola[0])
        return tareas

    def propuesta(self, tareas, pedido, _modo="rapido"):
        """La especificación recién escrita y su resumen hablado, sin pasar aún al coder."""
        titulo = tareas._titulo_de(pedido)
        tareas._plan = {"modo": "especificacion", "titulo": titulo, "pedido": pedido, "ts": time.time(),
                        "ruta": str(Path(self.temporal.name) / "app.md"), "especificacion": Especificacion(titulo=titulo)}
        tareas._redactar(f"Lo que pide la persona: {pedido}", tareas._todas(), completar=True)
        return {"decir": tareas._resumen(tareas._plan["especificacion"])}

    def especificacion_en_disco(self, texto=SPEC_COMPLETA):
        ruta = Path(self.temporal.name) / "app.md"
        ruta.write_text(texto, encoding="utf-8")
        return ruta

    def test_el_planificador_exige_datos_reales_e_identidad_propia(self):
        sistema = EspecialistaTareas._SISTEMA_PLANIFICADOR
        self.assertIn("No inventes saldos", sistema)
        self.assertIn("modelos de datos", sistema)
        self.assertIn("persistencia", sistema)
        self.assertIn("identidad visual propia", sistema)
        for accion in ("crud", "busqueda", "carrito", "checkout", "acceso-local",
                       "mensajes_locales", "enlace"):
            self.assertIn(accion, sistema)
        self.assertIn("fondo decorativo", sistema)
        self.assertIn("no se envía", sistema)

    def test_la_redaccion_enseña_acciones_y_limites_honestos(self):
        tareas = self.tareas(SPEC_COMPLETA)
        self.propuesta(tareas, "hazme una app para controlar mis gastos", "rapido")
        prompt = tareas._pensar.call_args.args[0]
        self.assertIn("Catálogo cerrado de acciones", prompt)
        self.assertIn("checkout local", prompt)
        self.assertIn("acceso local", prompt)
        self.assertIn("no es autenticación segura", prompt)
        for clave in ("objetos3d", "panel3d", "cpu", "gpu", "ram", "seleccionable"):
            self.assertIn(clave, prompt)

    def test_una_tienda_web_de_componentes_recibe_las_reglas_de_la_app(self):
        pedido = ("Vamos a crear una página web para vender componentes para PC y gaming, "
                  "con catálogo, carrito, registro y CPU, GPU y RAM flotantes.")
        self.assertTrue(EspecialistaTareas.pide_app(pedido))
        self.assertTrue(EspecialistaTareas.pide_app("hazme una tienda de componentes"))
        tareas = self.tareas(SPEC_OBJETOS_3D)

        self.propuesta(tareas, pedido, "rapido")

        for llamada in tareas._pensar.call_args_list:
            prompt = llamada.args[0]
            for clave in ("panel3d", "cpu", "gpu", "ram", "seleccionable"):
                self.assertIn(clave, prompt)

    def test_el_resumen_entiende_el_formato_que_escribe_el_modelo(self):
        """Negritas y «[supuesto: motivo]», como salió de Groq el 25-11-2026."""
        real = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- **Pantalla Inicio / Dashboard:** Muestra el resumen del mes actual.").replace(
            "Gasto: importe, categoría, fecha y nota; en localStorage.",
            "En localStorage. [supuesto: ambos usan el mismo dispositivo; así no hace "
            "falta autenticación ni servidor]")
        r = self.propuesta(self.tareas(real), "hazme una app de gastos", "rapido")
        self.assertIn("3 pantallas: Inicio, Nuevo gasto y Categorías.", r["decir"])
        self.assertIn("Decidí sin consultarle: ambos usan el mismo dispositivo y tema oscuro.",
                      r["decir"])
        self.assertNotIn("**", r["decir"])

    def test_el_resumen_ignora_subpuntos_parentesis_y_etiquetas(self):
        """Como salió de Groq el 25-11-2026 en el segundo recorrido real."""
        real = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- **Principal (Listado)**: lo primero que se ve.\n"
            "  - *Propósito*: ver el mes.\n  - *Contenido*: totales.").replace(
            "- Tema oscuro. [supuesto]",
            "- [supuesto: supuesto de uso compartido: los dos usan el mismo móvil]")
        r = self.propuesta(self.tareas(real), "hazme una app de gastos", "rapido")
        self.assertIn("3 pantallas: Principal, Nuevo gasto y Categorías.", r["decir"])
        self.assertIn("Decidí sin consultarle: los dos usan el mismo móvil.", r["decir"])

    def test_una_web_inmersiva_se_resume_por_estaciones(self):
        inmersiva = SPEC_COMPLETA.replace("React con Vite: hay varias vistas.",
                                          "Inmersivo: un mundo 3D que se recorre.")
        r = self.propuesta(self.tareas(inmersiva), "hazme una landing de gastos", "rapido")
        self.assertIn("3 estaciones:", r["decir"])
        self.assertIn("una web que se recorre con el scroll", r["decir"])

    def test_el_nombre_de_la_estacion_sin_numero_ni_descripcion(self):
        nombre = EspecialistaTareas._nombre_pantalla
        self.assertEqual(nombre("Estación 1: Portada con el nombre"), "Portada con el nombre")
        self.assertEqual(nombre("**El Horizonte**. Pantalla de entrada"), "El Horizonte")
        self.assertEqual(nombre("Pantalla 2 - Logística y equipo"), "Logística y equipo")

    def test_en_la_primera_redaccion_vale_el_nombre_que_propone_el_modelo(self):
        con_nombre = SPEC_COMPLETA.replace("# Especificación: App de gastos",
                                           "# Especificación: Cuentas Claras")
        tareas = self.tareas(con_nombre)
        self.propuesta(tareas, "hazme una app para controlar los gastos de la casa", "rapido")
        self.assertEqual(tareas._plan["especificacion"].titulo, "Cuentas Claras")
        self.assertIn("nombre propio y corto", tareas._pensar.call_args_list[0].args[0])

    def test_una_mejora_fuera_de_alcance_no_contradice_la_capacidad_del_mvp(self):
        """NovaTech (30/11/2026): búsqueda en el MVP y «filtros avanzados de búsqueda»
        fuera de alcance no es una contradicción; «Búsqueda» sin matiz sí lo es."""
        con_busqueda = SPEC_COMPLETA.replace(
            "- MVP: anotar y listar gastos.", "- MVP: anotar, listar y buscar gastos por nota.")
        matizada = con_busqueda.replace(
            "Cuentas de usuario.",
            "Filtros avanzados de búsqueda por rangos de importe o categorías.")
        self.assertEqual(validar_coherencia_especificacion(leer_especificacion(matizada)), ())
        total = con_busqueda.replace("Cuentas de usuario.", "Búsqueda de gastos.")
        self.assertEqual(validar_coherencia_especificacion(leer_especificacion(total)),
                         ("contradicción: el plan pide busqueda y también lo pone fuera de alcance",))

    def test_el_coder_puede_reabrir_el_plan_y_aclarar_los_campos_faltantes(self):
        ruta = self.especificacion_en_disco()
        revisada = SPEC_COMPLETA.replace(
            "Gasto: importe, categoría, fecha y nota; en localStorage.",
            "Gasto: importe, categoría, fecha y nota. Modelo persistente en localStorage; "
            "el formulario de nuevo gasto guarda registros reales y las listas se derivan de ellos."
        ).replace(
            "- MVP: anotar y listar gastos.",
            "- MVP: registrar gastos con un formulario conectado al modelo y listarlos."
        ).replace(
            "- Inicio: total del mes y últimos gastos.",
            "- Inicio: total del mes calculado desde los gastos guardados y últimos gastos."
        )
        tareas = self.tareas(revisada)

        resultado = tareas.reabrir_por_error(
            str(ruta), ERRORES_COMPOSICION, pedido="Construye «App de gastos».")

        self.assertTrue(tareas.planificacion_activa())
        self.assertIn("detalles técnicos", resultado["decir"])
        self.assertTrue(resultado["decir"].endswith("¿Lo construyo, o desea cambiar algo?"))
        prompt = tareas._pensar.call_args.args[0]
        for error in ERRORES_COMPOSICION:
            self.assertIn(error, prompt)
        self.assertIn("Modelo persistente", tareas._plan["especificacion"].seccion("datos"))
        traspaso = tareas.atender_planificacion("sí, constrúyelo")["traspaso"]
        self.assertIn("Modelo persistente", traspaso["tarea"])

    def test_tareas_reconoce_ids_y_referencias_rotas_como_recuperables(self):
        errores = ERRORES_IDS_Y_CAMPOS + (
            "sección 3, bloque 2, columna 1: el id técnico de la columna "
            "debe ser un slug único en minúsculas",
        )
        for error in errores:
            with self.subTest(error=error):
                self.assertTrue(EspecialistaTareas.es_error_recuperable([error]))

    def test_tareas_no_confunde_una_cita_de_error_con_un_error_recuperable(self):
        errores = (
            "sección 1, bloque 1: el dato 'el campo «x» no existe en el modelo "
            "«carrito»' no consta en el plan aprobado",
            "sección 1, bloque 1: el dato '«id» debe ser un slug único en "
            "minúsculas' no consta en el plan aprobado",
        )
        for error in errores:
            with self.subTest(error=error):
                self.assertFalse(EspecialistaTareas.es_error_recuperable([error]))

    def test_tareas_reconoce_coherencia_cobertura_y_acciones_como_recuperables(self):
        errores = (
            "contradicción: el plan pide carrito y también lo pone fuera de alcance",
            "el plan pide busqueda: declara una acción «busqueda»",
            "acción «carrito-compras»: esta acción necesita un modelo persistente",
            "el kit no envía mensajes: usa mensajes locales con aviso de que no se envía",
            "el plan pide selección 3D: declara un objeto con «seleccionable»: true",
            "sección «inicio», panel3d: el objeto «cpu-registro» no existe",
        )
        for error in errores:
            with self.subTest(error=error):
                self.assertTrue(EspecialistaTareas.es_error_recuperable([error]))

    def test_tareas_reconoce_un_modelo_de_referencia_inexistente(self):
        error = ("modelo «lineas-pedido», campo «producto»: la referencia al modelo "
                 "«productos» no existe")
        self.assertTrue(EspecialistaTareas.es_error_recuperable([error]))
        self.assertTrue(EspecialistaTareas._seccion_cumple_recuperacion(
            "datos", "Líneas de pedido: producto es una referencia al modelo productos.", (error,)))
        self.assertFalse(EspecialistaTareas._seccion_cumple_recuperacion(
            "datos", "Líneas de pedido: producto y cantidad.", (error,)))

    def test_tareas_aclara_sola_ids_y_referencias_para_reintentar(self):
        ruta = self.especificacion_en_disco()
        tareas = self.tareas(SPEC_IDS_Y_CAMPOS)

        resultado = tareas.reabrir_por_error(str(ruta), ERRORES_IDS_Y_CAMPOS)

        self.assertIsNotNone(resultado)
        self.assertTrue(tareas.planificacion_activa())
        self.assertIn(DATOS_IDS_Y_CAMPOS, tareas._plan["especificacion"].seccion("datos"))
        self.assertIn("Ya los he completado", resultado["decir"])
        prompt = tareas._pensar.call_args.args[0]
        for error in ERRORES_IDS_Y_CAMPOS:
            self.assertIn(error, prompt)

    def test_una_referencia_valida_y_explicita_satisface_la_recuperacion(self):
        self.assertTrue(EspecialistaTareas._seccion_cumple_recuperacion(
            "datos", DATOS_IDS_Y_CAMPOS, ERRORES_IDS_Y_CAMPOS))

    def test_la_recuperacion_acepta_modelos_con_guiones(self):
        texto = "La lista usa el campo componente-id del modelo mi-carrito."
        error = "sección 3, bloque 1: el campo «componente_id» no existe en el modelo «mi-carrito»"
        self.assertTrue(EspecialistaTareas._seccion_cumple_recuperacion(
            "datos", texto, (error,)))

    def test_la_recuperacion_exige_el_slug_que_sustituye_al_campo_roto(self):
        texto = "Carrito: id_componente y cantidad. La lista usa el campo id_componente."
        self.assertFalse(EspecialistaTareas._seccion_cumple_recuperacion(
            "datos", texto, (ERRORES_IDS_Y_CAMPOS[1],)))

    def test_una_referencia_negada_no_aclara_el_campo(self):
        textos = (
            "La lista del carrito no usa el campo componente-id del modelo carrito.",
            "El modelo carrito carece de campo componente-id.",
            "El campo componente-id falta en el modelo carrito.",
        )
        for texto in textos:
            with self.subTest(texto=texto):
                self.assertFalse(EspecialistaTareas._seccion_cumple_recuperacion(
                    "datos", texto, (ERRORES_IDS_Y_CAMPOS[1],)))

    def test_la_regla_de_slugs_no_oculta_un_id_invalido_que_permanece(self):
        for invalido in ("Componente_ID", "componente_id"):
            with self.subTest(invalido=invalido):
                texto = (f"Carrito: {invalido} y cantidad. Los ids técnicos usan "
                         "slugs en minúsculas.")
                self.assertFalse(EspecialistaTareas._seccion_cumple_recuperacion(
                    "datos", texto, (ERRORES_IDS_Y_CAMPOS[0],)))

    def test_cancelar_caducar_o_aprobar_cierra_el_intento_anterior(self):
        revisada = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- Inicio: panel principal con el total calculado y últimos gastos.")
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        for salida, aprobado in (("cancelar", False), ("caducar", False),
                                 ("aprobar", True)):
            with self.subTest(salida=salida):
                ruta = self.especificacion_en_disco()
                tareas = self.tareas(revisada)
                cierre = Mock()
                tareas.reabrir_por_error(str(ruta), errores, al_cerrar=cierre)
                if salida == "cancelar":
                    tareas.atender_planificacion("cancela el plan")
                elif salida == "caducar":
                    tareas._plan["ts"] = time.time() - tareas.PLAN_TTL_SEGUNDOS - 1
                    self.assertFalse(tareas.planificacion_activa())
                else:
                    tareas.atender_planificacion("sí, constrúyelo")

                cierre.assert_called_once_with(aprobado)
                self.assertFalse(tareas.planificacion_activa())

    def test_el_traspaso_no_avanza_si_no_se_cierra_el_intento_anterior(self):
        revisada = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- Inicio: panel principal con el total calculado y últimos gastos.")
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        for fallo in (False, RuntimeError("el Manager no responde")):
            with self.subTest(fallo=fallo):
                ruta = self.especificacion_en_disco()
                tareas = self.tareas(revisada)
                cierre = Mock(return_value=False)
                if isinstance(fallo, Exception):
                    cierre.side_effect = fallo
                tareas.reabrir_por_error(str(ruta), errores, al_cerrar=cierre)

                resultado = tareas.atender_planificacion("sí, constrúyelo")

                self.assertNotIn("traspaso", resultado)
                self.assertIn("No pude cerrar", resultado["decir"])
                self.assertTrue(tareas.planificacion_activa())
                cierre.assert_called_once_with(True)

    def test_el_traspaso_reintenta_el_cierre_sin_duplicar_la_tarea(self):
        ruta = self.especificacion_en_disco()
        revisada = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- Inicio: panel principal con el total calculado y últimos gastos.")
        tareas = self.tareas(revisada)
        cierre = Mock(side_effect=[False, True])
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        tareas.reabrir_por_error(str(ruta), errores, al_cerrar=cierre)

        primero = tareas.atender_planificacion("sí, constrúyelo")
        segundo = tareas.atender_planificacion("sí, constrúyelo")

        self.assertNotIn("traspaso", primero)
        self.assertIn("traspaso", segundo)
        self.assertEqual(cierre.call_count, 2)
        self.assertFalse(tareas.planificacion_activa())

    def test_tareas_completa_un_titulo_ausente_sin_necesitar_al_modelo(self):
        ruta = self.especificacion_en_disco(SPEC_COMPLETA.replace(
            "# Especificación: App de gastos", "# Especificación: "))
        tareas = self.tareas("")

        resultado = tareas.reabrir_por_error(
            str(ruta), ["falta «titulo»"], pedido="Construye «App de gastos».")

        self.assertEqual(tareas._plan["especificacion"].titulo, "App de gastos")
        tareas._pensar.assert_not_called()

    def test_tareas_no_reabre_por_json_cortado_red_cuota_ram_ni_build(self):
        ruta = self.especificacion_en_disco()
        for errores in (
            ("la respuesta no contiene un objeto JSON completo",),
            ("Read timed out",),
            ("cuota diaria agotada; trabajo pausado en .dark_project.json",),
            ("No pude reservar memoria para el modelo local",),
            ("el presupuesto seguro disponible es 1024 MB; pospuse la instalación",),
            ("falló npm run build: error de compilación",),
        ):
            with self.subTest(errores=errores):
                tareas = self.tareas("")
                self.assertIsNone(tareas.reabrir_por_error(str(ruta), errores))
                self.assertFalse(tareas.planificacion_activa())

    def test_un_fallo_al_guardar_no_deja_plan_ni_consume_la_recuperacion(self):
        ruta = self.especificacion_en_disco()
        revisada = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- Inicio: panel principal con el total calculado y últimos gastos.")
        tareas = self.tareas(revisada)
        guardar = Mock(wraps=tareas._guardar_plan)
        tareas._guardar_plan = guardar
        guardar.side_effect = OSError("disco lleno")
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]

        with patch("builtins.print"):
            self.assertIsNone(tareas.reabrir_por_error(str(ruta), errores))

        self.assertIsNone(tareas._plan)
        self.assertFalse(tareas.planificacion_activa())
        self.assertNotIn(os.path.normcase(str(ruta)), tareas._recuperaciones_por_ruta)

        guardar.side_effect = None
        self.assertIsNotNone(tareas.reabrir_por_error(str(ruta), errores))
        self.assertTrue(tareas.planificacion_activa())

    def test_un_segundo_fallo_de_composicion_no_abre_otro_plan(self):
        ruta = self.especificacion_en_disco()
        revisada = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- Inicio: panel principal con el total calculado y últimos gastos.")
        tareas = self.tareas(revisada)
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        tareas.reabrir_por_error(str(ruta), errores)
        tareas.atender_planificacion("sí, constrúyelo")

        self.assertIsNone(tareas.reabrir_por_error(str(ruta), errores))
        self.assertFalse(tareas.planificacion_activa())

    def test_mejor_no_dentro_de_un_cambio_no_cierra_el_plan(self):
        for frase in ("mejor no pongas carrito", "no cancelar", "nada"):
            with self.subTest(frase=frase):
                self.assertFalse(EspecialistaTareas.pide_salir_plan(frase))

    def test_sin_plan_hazlo_tu_no_abre_un_plan_nuevo(self):
        tareas = self.tareas(SPEC_PARCIAL)
        for frase in ("hazlo tú", "sí", "olvídalo"):
            with self.subTest(frase=frase):
                self.assertTrue(tareas.respuesta_sin_plan(frase))
        self.assertEqual(tareas.respuesta_sin_plan("planifiquemos una app de recetas"), "")
        tareas._pensar.assert_not_called()

    def test_la_sesion_caduca_sola(self):
        tareas = self.tareas(SPEC_PARCIAL)
        tareas.iniciar_planificacion("planifiquemos una app", "guiado")
        tareas._plan["ts"] -= EspecialistaTareas.PLAN_TTL_SEGUNDOS + 1
        self.assertFalse(tareas.planificacion_activa())

    def test_rechazo_de_documento_con_tema_largo_habla_de_forma_formal(self):
        tareas = self.tareas()
        tareas._soltar_trabajo = Mock()

        respuesta = tareas.escribir_documento("Un tema demasiado largo para esta prueba. " * 8)

        reparada, cambio = reparar_tuteo(respuesta)
        self.assertFalse(cambio, reparada)
        self.assertIn("Dígame un tema concreto", respuesta)

    def test_el_coder_normaliza_ids_snake_case_y_sus_referencias(self):
        from especialistas.especialista_codigo import _normalizar_ids_app
        datos = {
            "titulo": "Tienda",
            "modelos": [{"id": "Producto_PC", "titulo": "Producto_PC", "campos": [
                {"id": "precio_unitario", "etiqueta": "precio_unitario"}]}],
            "acciones": [{"id": "agregar_carrito", "modelo": "Producto_PC",
                          "campos": ["precio_unitario"]}],
        }
        salida = _normalizar_ids_app(datos)
        self.assertEqual(salida["modelos"][0]["id"], "producto-pc")
        self.assertEqual(salida["modelos"][0]["titulo"], "Producto_PC", "el texto visible no se toca")
        self.assertEqual(salida["modelos"][0]["campos"][0]["id"], "precio-unitario")
        self.assertEqual(salida["acciones"][0]["modelo"], "producto-pc")
        self.assertEqual(salida["acciones"][0]["campos"], ["precio-unitario"])
        choque = {"modelos": [{"id": "a_b"}, {"id": "a-b"}]}
        self.assertEqual(_normalizar_ids_app(choque), choque, "un choque lo señala el contrato")

    def test_el_titulo_se_corta_por_palabra_y_sin_conectores_colgando(self):
        titulo = EspecialistaTareas._titulo_de(
            "hazme una app para controlar los gastos de la casa entre mi pareja y yo")
        self.assertEqual(titulo, "App para controlar los gastos de la casa")
        self.assertEqual(EspecialistaTareas._titulo_de("planifiquemos una app de recetas"),
                         "App de recetas")

    def test_que_cuenta_como_aprobacion(self):
        for frase in ("sí", "dale", "Perfecto, constrúyelo", "pásaselo al coder",
                      "pasaselo a coder", "pasalo a coder", "construye", "ok"):
            self.assertTrue(EspecialistaTareas._es_aprobacion(frase), frase)
        for frase in ("sí, pero cambia el color", "no", "quiero que tenga modo oscuro y gráficas"):
            self.assertFalse(EspecialistaTareas._es_aprobacion(frase), frase)


def turno(voz="", apuntes="", titulo="", accion="seguir"):
    """Lo que devuelve el modelo en un turno del cuaderno."""
    return f"<titulo>{titulo}</titulo>\n<apuntes>\n{apuntes}\n</apuntes>\n<voz>{voz}</voz>\n<accion>{accion}</accion>"


class PruebaCuaderno(unittest.TestCase):
    """La persona cuenta la idea; Tareas apunta, aporta y no la interroga; el coder recibe el cuaderno."""

    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.carpeta = Path(temporal.name)
        parche = patch.object(EspecialistaTareas, "_carpeta_planes", staticmethod(lambda: temporal.name))
        parche.start()
        self.addCleanup(parche.stop)

    def tareas(self, *respuestas):
        tareas = EspecialistaTareas(chat_provider=Mock(), cliente_manager=Mock(), helpers={})
        cola = list(respuestas)
        tareas._pensar = Mock(side_effect=lambda *a, **k: cola.pop(0) if len(cola) > 1 else cola[0])
        return tareas

    def md(self):
        return next(self.carpeta.glob("*.md")).read_text(encoding="utf-8")

    def test_vamos_a_hacer_una_pagina_se_apunta_y_se_aporta_sin_preguntas_bobas(self):
        tareas = self.tareas(turno("La cita se podría pedir tocando el sillón libre de cada barbero. ¿Quién la va a usar y en qué momento del día?",
                                   "- Página para una barbería\n- Idea mía: tres sillones, uno por barbero", "Barbería"))
        r = tareas.iniciar_planificacion("vamos a hacer una página para una barbería")
        self.assertTrue(r["decir"].startswith("La cita se podría pedir tocando el sillón"))
        self.assertNotIn("?", r["decir"])
        self.assertIn("cuando quiera que lo construya, dígamelo", r["decir"])
        self.assertTrue(self.md().startswith("# Barbería\n"))
        self.assertIn("Idea mía: tres sillones", self.md())
        self.assertIn("## Tal como lo dijo\n\n- vamos a hacer una página para una barbería", self.md())

    def test_se_planea_cualquier_cosa_aunque_no_tenga_nombre_de_programa(self):
        for frase, abre in (("vamos a planear un torneo de pádel con los colegas", True), ("vamos a planear algo para ordenar mis fotos", True),
                            ("quiero que cada vez que meta fotos en una carpeta se ordenen solas por mes", True), ("necesito algo que me junte los pdf de una carpeta", True),
                            ("tenemos que planificar la boda", True), ("vamos a pensar un momento", False), ("quiero algo para ver mis fotos", False), ("quiero que me pongas música", False)):
            with self.subTest(frase):
                self.assertEqual(EspecialistaTareas.pide_planificar(frase), abre)

    def test_hazla_ya_hija_es_una_orden(self):
        for frase, construye in (("venga, pues hazla ya, hija", True), ("venga, hazlo, que tengo prisa", True), ("adelante, guapa", True),
                                 ("hazlo, que quede en azul", False), ("hazlo, que no tenga anuncios", False), ("hazlo pero más grande", False)):
            with self.subTest(frase):
                self.assertEqual(EspecialistaTareas._pide_construir(frase), construye)

    def test_que_has_apuntado_se_lee_de_verdad_y_sin_gastar_modelo(self):
        tareas = self.tareas(turno("Que se busque por el rincón de la casa.", "- Tienda de plantas\n- Sin precios\n- Idea mía: buscar por rincón\n- Falta: el horario", "El Rincón"))
        tareas.iniciar_planificacion("vamos a hacer una página para mi tienda de plantas")
        dicho = tareas.atender_planificacion("a ver, léeme lo que llevas apuntado que me pierdo")["decir"]
        for parte in ("«El Rincón»", "Tienda de plantas; Sin precios", "Ideas mías: buscar por rincón", "Me falta: el horario"):
            self.assertIn(parte, dicho)
        self.assertEqual(tareas._pensar.call_count, 1)
        self.assertNotIn("léeme", self.md())

    def test_la_idea_que_descarta_se_va_aunque_el_modelo_la_deje(self):
        apuntes = "- Tienda de plantas\n- Idea mía: destacar las que aguantan la calefacción\n- Idea mía: decir en qué rincón va cada una\n- Idea mía: un consejo de riego"
        tareas = self.tareas(turno("Que se vea el riego.", apuntes, "Plantas"))
        tareas.iniciar_planificacion("vamos a hacer una página para mi tienda de plantas")
        tareas.atender_planificacion("eso de la calefacción y los rincones no lo quiero, demasiado lío")
        cuaderno = self.md().partition(tareas.LO_DICHO)[0]
        self.assertNotIn("calefacción", cuaderno)
        self.assertNotIn("rincón", cuaderno)
        self.assertIn("consejo de riego", cuaderno)

    def test_lo_que_se_le_ocurre_al_modelo_no_pasa_por_dicho_por_ella(self):
        apuntes = ("- Tienda de plantas\n- Sin precios, porque cambian cada semana\n- Planteamos que la página genere un resumen en PDF\n- Planteamos que tenga carrito\n"
                   "- Un calendario lunar que recomienda abonos según fases y constelaciones visibles\n- Falta: el horario")
        tareas = self.tareas(turno("Entendido, las plantas que tiene se incluirán todas en la galería de su tienda.", apuntes, "Plantas"))
        tareas.iniciar_planificacion("vamos a hacer una página para mi tienda de plantas, sin precios porque me cambian cada semana")
        cuaderno = self.md().partition(tareas.LO_DICHO)[0]
        self.assertIn("- Tienda de plantas\n- Sin precios, porque cambian cada semana\n- Idea mía: la página genere", cuaderno)
        self.assertEqual(cuaderno.count("Idea mía:"), 2, "dos ideas por turno, y todas con su nombre")
        self.assertNotIn("Planteamos", cuaderno)
        self.assertNotIn("ntendido", cuaderno)
        self.assertIn("Falta: el horario", cuaderno)

    def test_contar_lo_que_vende_no_es_dar_paso(self):
        tareas = self.tareas(turno("Un pan que se puede reservar por la mañana.", "- Panadería", "Panadería"),
                             turno("Cuando usted quiera, me pongo.", "- Panadería\n- Pan de masa madre y bizcochos", "Panadería", "construir"))
        tareas.iniciar_planificacion("vamos a hacer una página para mi panadería")
        dicho = tareas.atender_planificacion("vendo pan de masa madre y bizcochos")
        self.assertNotIn("traspaso", dicho)
        self.assertIn("¿Lo construyo ya?", dicho["decir"])

    def test_los_apuntes_de_clase_no_son_el_cuaderno(self):
        clase = EspecialistaTareas
        for texto, espera in (("a ver, léeme lo que llevas apuntado", True), ("y qué hay en el cuaderno", True), ("y que hay en los apuntes de clase se pueda buscar", False),
                              ("un botón: muéstrame los apuntes de clase", False)):
            with self.subTest(texto):
                self.assertEqual(clase._pregunta_que_hay(texto), espera)
        self.assertFalse(clase._RE_IDEA.search("necesito algo para una foto del pasaporte"))
        self.assertTrue(clase._RE_IDEA.search("necesito algo que me una los pdf"))

    def test_quitar_una_cosa_y_poner_otra_solo_quita_la_primera(self):
        tareas = self.tareas(turno("", "- Idea mía: el precio de cada cosa\n- Idea mía: el horario arriba del todo", "Tienda"))
        tareas.iniciar_planificacion("vamos a hacer una página para mi tienda")
        queda = tareas._sin_lo_que_sobra("- Idea mía: el precio de cada cosa\n- Idea mía: el horario arriba", "quita lo del precio y pon el horario")
        self.assertEqual(queda, "- Idea mía: el horario arriba")

    def test_si_dice_que_se_lo_pasa_al_programador_se_lo_pasa(self):
        tareas = self.tareas(turno("Que se busque por rincón.", "- Tienda de plantas", "Plantas"), turno("Se lo paso al programador para que lo construya tal cual.", "- Tienda de plantas", accion="construir"))
        tareas.iniciar_planificacion("vamos a hacer una página para mi tienda de plantas")
        self.assertIn("traspaso", tareas.atender_planificacion("yo creo que con eso ya lo tenemos todo bien hablado, tira para delante con ello"))
        tareas = self.tareas(turno("Que se busque por rincón.", "- Tienda de plantas", "Plantas"), turno("Lo cambio. Se lo paso al programador.", "- Tienda de plantas"))
        tareas.iniciar_planificacion("vamos a hacer una página para mi tienda de plantas")
        self.assertTrue(tareas.atender_planificacion("el fondo que sea verde")["decir"].endswith("¿Lo construyo ya?"))

    def test_ordenar_fotos_es_un_programa_y_no_una_pagina(self):
        for pedido, luego, extension in (("vamos a planear algo para ordenar mis fotos", "por meses", "py"), ("vamos a planear una cosa", "que me junte los pdf de una carpeta", "py"),
                                         ("vamos a planear una página para vender fotos", "con carpetas", "html")):
            with self.subTest(pedido):
                tareas = self.tareas(turno("Por meses.", "- Fotos", "Fotos"))
                tareas.iniciar_planificacion(pedido)
                tareas.atender_planificacion(luego)
                self.assertEqual(tareas.atender_planificacion("hazlo")["traspaso"]["extension"], extension)

    def test_nunca_pregunta_dos_turnos_seguidos_ni_repite(self):
        tareas = self.tareas(turno("¿Cómo se llama la barbería?", "a"), turno("Buena idea. ¿Cuánto cobra por el afeitado?", "a b"),
                             turno("Lo pongo grande. ¿Cómo se llama la barbería?", "a b c"), turno("¿Cuánto cobra por el afeitado?", "a b c d"))
        self.assertTrue(tareas.iniciar_planificacion("vamos a hacer una página para una barbería")["decir"].endswith("¿Cómo se llama la barbería?"))
        self.assertEqual(tareas.atender_planificacion("Navaja Ruiz")["decir"], "Buena idea.")
        self.assertIn("ya preguntaste", tareas._pensar.call_args.args[0])
        self.assertEqual(tareas.atender_planificacion("que se vea el precio")["decir"], "Lo pongo grande.")
        self.assertEqual(tareas.atender_planificacion("y el horario")["decir"], "¿Cuánto cobra por el afeitado?")

    def test_pedir_un_dato_sin_interrogacion_tambien_es_preguntar(self):
        tareas = self.tareas(turno("El tiempo va junto a cada servicio. Dígame cuáles son y cuánto duran.", "a"),
                             turno("La silla libre se enciende. Solo me falta el detalle de sus servicios. ¿Me dice cuáles son y a qué precio?", "a b"))
        self.assertTrue(tareas.iniciar_planificacion("vamos a hacer una página para una barbería")["decir"].endswith("Dígame cuáles son y cuánto duran."))
        self.assertEqual(tareas.atender_planificacion("sí, eso me gusta")["decir"], "La silla libre se enciende.")

    def test_en_la_charla_contesta_quien_este_libre_sin_esperar(self):
        tareas = EspecialistaTareas(chat_provider=Mock(), cliente_manager=Mock(), helpers={})
        en_pausa = Mock(complete_paciente=Mock(side_effect=RuntimeError("en pausa")))
        libre = Mock(complete_paciente=Mock(return_value=Mock(content="<voz>Hecho.</voz>")))
        with patch("especialistas.especialista_tareas.crear_proveedor_trabajo", side_effect=lambda cadena, **_: {"texto": en_pausa, "codigo": libre}[cadena]):
            self.assertEqual(tareas._texto_online("hola", tareas._SISTEMA_CUADERNO), "<voz>Hecho.</voz>")
        self.assertLess(libre.complete_paciente.call_args.kwargs["espera_max"], 6)

    def test_las_preguntas_de_formulario_se_quitan_y_las_utiles_no(self):
        for pregunta in ("¿Quién la usaría?", "¿Qué colores le gustan?", "¿Qué secciones quiere que tenga?", "¿Desea añadir algo más?",
                         "¿Cuál es el objetivo principal?", "¿A qué público va dirigida?", "¿Para qué la quiere?", "¿Le parece bien?"):
            self.assertRegex(pregunta, EspecialistaTareas._RE_PREGUNTA_BOBA)
        for pregunta in ("¿Cómo se llama la barbería?", "¿Qué carpeta quiere que ordene?", "¿Se entra con cita o según se llega?"):
            self.assertNotRegex(pregunta, EspecialistaTareas._RE_PREGUNTA_BOBA)

    def test_construyela_pasa_el_cuaderno_entero_al_coder(self):
        tareas = self.tareas(turno("Hecho.", "- Idea mía: el sillón gira", "Navaja Ruiz"))
        tareas.iniciar_planificacion("vamos a hacer una página para una barbería")
        tareas.atender_planificacion("se llama Navaja Ruiz y el afeitado cuesta 18 euros")
        traspaso = tareas.atender_planificacion("venga, constrúyela")["traspaso"]
        self.assertEqual(tareas._pensar.call_count, 2, "una orden de construir no necesita pensarse")
        self.assertTrue(traspaso["tarea"].startswith("vamos a hacer una página para una barbería"))
        for dato in ("el afeitado cuesta 18 euros", "Idea mía: el sillón gira"):
            self.assertIn(dato, traspaso["tarea"])
        self.assertNotIn("venga, constrúyela", traspaso["tarea"])
        self.assertEqual((traspaso["nombre_archivo"], traspaso["extension"]), ("navaja_ruiz", "html"))
        self.assertNotIn("especificacion", traspaso)
        self.assertFalse(tareas.planificacion_activa())

    def test_un_ultimo_dato_con_la_orden_tambien_se_apunta(self):
        tareas = self.tareas(turno("Hecho.", "- x"))
        tareas.iniciar_planificacion("tengo una idea para un script que ordene mis descargas")
        traspaso = tareas.atender_planificacion("que las fotos vayan por año y mes y no toque los instaladores, y ya con eso hazlo")["traspaso"]
        self.assertIn("no toque los instaladores", traspaso["tarea"])
        self.assertEqual(traspaso["extension"], "py")

    def test_un_si_solo_construye_si_se_le_ofrecio(self):
        tareas = self.tareas(turno("El sillón gira.", "- x"), turno("Me gusta cómo queda. ¿La construyo ya?", "- x"))
        tareas.iniciar_planificacion("vamos a hacer una página para una barbería")
        r = tareas.atender_planificacion("sí, perfecto")
        self.assertNotIn("traspaso", r)
        self.assertTrue(r["decir"].endswith("¿La construyo ya?"))
        self.assertIn("traspaso", tareas.atender_planificacion("sí"))

    def test_no_insiste_en_construir_y_cuenta_la_idea_que_apunto(self):
        tareas = self.tareas(turno("El sillón gira.", "- x"), turno("¿La construyo ya?", "- x"),
                             turno("¿La construyo ya?", "- x\n- Idea mía: Una luz verde sobre el sillón libre."))
        tareas.iniciar_planificacion("vamos a hacer una página para una barbería")
        self.assertEqual(tareas.atender_planificacion("con cita")["decir"], "¿La construyo ya?")
        self.assertEqual(tareas.atender_planificacion("y que se vea qué sillón está libre")["decir"], "Se me ocurre: una luz verde sobre el sillón libre.")

    def test_la_idea_que_se_dice_queda_escrita_aunque_el_modelo_se_la_deje(self):
        tareas = self.tareas(turno("Al tocar un camión se abre un huevo y sale un dinosaurio distinto cada vez.", "- Juego para su sobrino", "El camión"),
                             turno("Idea mía: que ruja al tocar el claxon.", "El camión\n- Juego para su sobrino\n- Idea mía: ruge con el claxon", "El camión"))
        tareas.iniciar_planificacion("quiero hacer un juego para mi sobrino")
        self.assertIn("- Idea mía: al tocar un camión se abre un huevo", self.md())
        self.assertEqual(tareas.atender_planificacion("vale")["decir"], "Que ruja al tocar el claxon.")
        self.assertEqual(self.md().count("El camión"), 1, "el título no se repite dentro de los apuntes")

    def test_una_pagina_no_promete_lo_que_nadie_le_cuenta(self):
        promesa = turno("Un plano de los sillones que se pone en rojo cuando están ocupados.", "- Navaja Ruiz\n- Idea mía: sillones en directo, en rojo el ocupado")
        tareas = self.tareas(promesa, turno("La página sola no puede saberlo; puede calcular cuánto tarda lo que elija cada uno.", "- Navaja Ruiz\n- No se puede: ver el sillón libre; en su lugar, sumar minutos"))
        self.assertIn("La página sola no puede saberlo", tareas.iniciar_planificacion("vamos a hacer una página para una barbería")["decir"])
        self.assertIn("IBAS A PROPONER", tareas._pensar.call_args.args[0])
        self.assertIn("No se puede: ver el sillón libre", self.md())
        tareas = self.tareas(promesa)
        self.assertNotIn("rojo", tareas.iniciar_planificacion("vamos a hacer una página para una pizzería")["decir"], "si insiste, se quita")
        self.assertNotIn("en directo", tareas._plan["apuntes"])
        self.assertIn("- Navaja Ruiz", tareas._plan["apuntes"])
        tareas = self.tareas(promesa)
        tareas.iniciar_planificacion("tengo una idea para un programa que lleve los sillones de la barbería")
        self.assertEqual(tareas._pensar.call_count, 1, "un programa sí puede llevar la cuenta de lo que se le diga")

    def test_lo_que_es_una_orden_de_construir(self):
        for frase in ("constrúyela", "hazlo", "venga, hazla ya", "pásaselo al coder", "adelante", "lo demás decídelo tú", "ponte con ello"):
            self.assertTrue(EspecialistaTareas._pide_construir(frase), frase)
        for frase in ("hazlo más moderno", "no lo construyas todavía", "antes de hacerla quiero pensar los precios", "decide tú",
                      "que tenga un botón de adelante y otro de atrás"):
            self.assertFalse(EspecialistaTareas._pide_construir(frase), frase)

    def test_sin_modelo_no_se_pierde_nada_y_se_construye_igual(self):
        tareas = self.tareas("")
        self.assertTrue(tareas.iniciar_planificacion("vamos a hacer una página para una barbería")["decir"].startswith("Apuntado."))
        self.assertEqual(tareas.atender_planificacion("con cita por teléfono")["decir"], "Apuntado.")
        self.assertIn("- con cita por teléfono", self.md())
        self.assertIn("con cita por teléfono", tareas.atender_planificacion("hazla")["traspaso"]["tarea"])

    def test_si_el_modelo_solo_devuelve_lo_nuevo_lo_anterior_sigue(self):
        largo = "\n".join(f"- dato {n} de la barbería" for n in range(8))
        tareas = self.tareas(turno("Bien.", largo), turno("Bien.", "- abre los lunes"), turno("Fuera.", "- abre los lunes"))
        tareas.iniciar_planificacion("vamos a hacer una página para una barbería")
        tareas.atender_planificacion("abre los lunes")
        self.assertIn("dato 7", self.md())
        self.assertIn("abre los lunes", self.md().partition("## Tal como")[0])
        tareas.atender_planificacion("quita todo lo demás")
        self.assertNotIn("dato 7", self.md())

    def test_lo_que_no_es_del_proyecto_se_contesta_y_no_se_apunta(self):
        tareas = self.tareas(turno("Bien.", "- x"), turno("París.", accion="ajeno"))
        tareas.iniciar_planificacion("vamos a hacer una página para una barbería")
        self.assertEqual(tareas.atender_planificacion("cuál es la capital de Francia")["decir"], "París.")
        self.assertNotIn("Francia", self.md())

    def test_sigamos_con_la_barberia_retoma_el_cuaderno(self):
        tareas = self.tareas(turno("Bien.", "- Idea mía: el sillón gira", "Barbería Navaja Ruiz"))
        tareas.iniciar_planificacion("vamos a hacer una página para una barbería")
        r = tareas.atender_planificacion("olvídalo")
        self.assertIn("sigamos con Barbería Navaja Ruiz", r["decir"])
        self.assertFalse(tareas.planificacion_activa())
        for frase in ("sigamos con la barbería", "retomemos el plan", "sigamos con Barbería Navaja Ruiz"):
            self.assertTrue(EspecialistaTareas.pide_planificar(frase), frase)
            r = tareas.iniciar_planificacion(frase)
            self.assertIn("Aquí tengo «Barbería Navaja Ruiz»", r["decir"])
            self.assertEqual(tareas._plan["apuntes"], "- Idea mía: el sillón gira")
        self.assertEqual(len(list(self.carpeta.glob("*.md"))), 1)
        for frase in ("sigamos con la música", "continúa la película", "sigamos"):
            self.assertFalse(EspecialistaTareas.pide_planificar(frase), frase)

    def test_otra_idea_con_el_mismo_nombre_no_pisa_el_cuaderno(self):
        for _ in range(2):
            tareas = self.tareas(turno("Bien.", "- x"))
            tareas.iniciar_planificacion("vamos a hacer una página para una barbería")
        self.assertEqual(len(list(self.carpeta.glob("*.md"))), 2)

    def test_investiga_solo_si_se_le_pide(self):
        tareas = self.tareas(turno("Bien.", "- x"))
        tareas._investigar_a_fondo = Mock(return_value="[Navajas] (https://ejemplo.es)\nTexto")
        tareas.iniciar_planificacion("vamos a hacer una página para una barbería")
        tareas._investigar_a_fondo.assert_not_called()
        tareas.atender_planificacion("investiga qué tipos de navaja hay")
        self.assertIn("https://ejemplo.es", tareas._pensar.call_args.args[0])
        tareas._investigar_a_fondo.return_value = "Error al buscar: sin red"
        tareas.atender_planificacion("investiga los precios")
        self.assertIn("no hay forma de buscar", tareas._pensar.call_args.args[0])

    def test_solo_lo_que_necesita_servidor_lleva_especificacion_y_nadie_la_rellena(self):
        tareas = self.tareas(SPEC_COMPLETA)
        r = tareas.iniciar_planificacion("hazme una tienda online con cuentas de cliente", "rapido")
        self.assertEqual(r["decir"], "", "no se pide aprobación: ya la pidió construir")
        self.assertEqual(r["traspaso"]["stack"], "react")
        self.assertTrue(Path(r["traspaso"]["especificacion"]).is_file())
        self.assertEqual(tareas._pensar.call_count, 3, "nueve secciones en lotes de tres, que caben en la cuota")
        for respuesta in ("", SPEC_ALCANCE_CONTRADICTORIO.replace("## 7.", "## Otra")):
            r = self.tareas(respuesta).iniciar_planificacion("hazme una tienda online con cuentas de cliente", "rapido")
            self.assertEqual(r["traspaso"]["tarea"], "hazme una tienda online con cuentas de cliente")
            self.assertNotIn("especificacion", r["traspaso"])

    def test_deteccion_de_pedidos(self):
        for frase in ("vamos a hacer una pagina para una barberia", "quiero hacer una app para controlar mis plantas", "tengo una idea para un juego",
                      "planifiquemos una app de recetas", "hagamos un script que ordene mis descargas", "estoy pensando en una app de recetas",
                      "diseñemos una aplicación para el gimnasio", "vamos a planear un proyecto web"):
            self.assertTrue(EspecialistaTareas.pide_planificar(frase), frase)
        for frase in ("hazme una página para una barbería", "quiero una página para mi barbería", "vamos a la tienda", "tengo una idea mejor",
                      "vamos a abrir la app de spotify", "tengo que apagar el sistema", "vamos a poner un juego", "planifica mi día", "qué hora es"):
            self.assertFalse(EspecialistaTareas.pide_planificar(frase), frase)
        for frase, servidor in (("una tienda online de zapatillas", True), ("una app con inicio de sesión", True), ("una app para controlar mis gastos", False),
                                ("una página para mi tienda de ropa", False), ("un script que renombre fotos", False)):
            self.assertEqual(EspecialistaTareas.pide_app(frase), servidor, frase)

    def test_un_saludo_con_tareas_delante_no_abre_un_cuaderno(self):
        tareas = self.tareas(turno("Bien.", "- x"))
        self.assertIn("Cuénteme", tareas.iniciar_planificacion("hola")["decir"])
        self.assertFalse(tareas.planificacion_activa())
        self.assertEqual(list(self.carpeta.glob("*.md")), [])


class PruebaEspecialistaCodigoPlan(unittest.TestCase):
    def test_sanear_plan_admite_hasta_4_archivos_sin_fases(self):
        """El plan genérico conserva cuatro rutas válidas y no arrastra fases."""
        plan_bruto = {
            "nombre_proyecto": "Tienda Completa",
            "archivos": [
                {"path": "index.html", "lenguaje": "html", "fase": 1,
                 "secciones": [{"id": "Inicio"}]},
                {"path": "tienda.html", "lenguaje": "html", "fase": 1,
                 "secciones": [{"id": "Catálogo"}]},
                {"path": "js/app.js", "lenguaje": "js", "fase": 2,
                 "secciones": [{"id": "Carrito"}]},
                {"path": "css/styles.css", "lenguaje": "css", "fase": 3,
                 "secciones": [{"id": "Estilos"}]},
                {"path": "carrito.html", "lenguaje": "html", "fase": 3,
                 "secciones": [{"id": "Compra"}]},
            ],
        }

        saneado = EspecialistaCodigo._sanear_plan(plan_bruto)

        self.assertEqual(saneado["nombre_proyecto"], "tienda_completa")
        self.assertEqual(len(saneado["archivos"]), 4)
        self.assertEqual(
            [archivo["path"] for archivo in saneado["archivos"]],
            ["index.html", "tienda.html", "js/app.js", "css/styles.css"],
        )
        self.assertEqual(saneado["archivos"][0]["secciones"],
                         [{"id": "inicio", "descripcion": "inicio", "md_heading": ""}])
        self.assertTrue(all("fase" not in archivo for archivo in saneado["archivos"]))

    def test_sanear_plan_descarta_rutas_que_escapan_del_proyecto(self):
        plan_bruto = {
            "archivos": [
                {"path": "../fuera.html"},
                {"path": "/absoluto.html"},
                {"path": "C:/fuera.html"},
                {"path": "seguro/index.html"},
            ],
        }

        saneado = EspecialistaCodigo._sanear_plan(plan_bruto)

        self.assertEqual([archivo["path"] for archivo in saneado["archivos"]],
                         ["seguro/index.html"])


if __name__ == "__main__":
    unittest.main()
