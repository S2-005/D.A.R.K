"""Pruebas del pipeline entre Especialista Tareas (planificador de proyectos: la
especificación en MD) y Especialista Código (planificación y ejecución por fases)."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
DARK_PYTHON = ROOT / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from especialistas.especialista_tareas import EspecialistaTareas
from especialistas.especialista_codigo import EspecialistaCodigo
from contratos.especialista import (
    SECCIONES_ESPECIFICACION, leer_especificacion, validar_coherencia_especificacion,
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

    def especificacion_en_disco(self, texto=SPEC_COMPLETA):
        ruta = Path(self.temporal.name) / "app.md"
        ruta.write_text(texto, encoding="utf-8")
        return ruta

    def test_modo_rapido_escribe_todo_y_pide_aprobacion_con_los_supuestos(self):
        tareas = self.tareas(SPEC_COMPLETA)
        r = tareas.iniciar_planificacion("hazme una app para controlar mis gastos", "rapido")
        self.assertIn("3 pantallas: Inicio, Nuevo gasto y Categorías", r["decir"])
        self.assertIn("React", r["decir"])
        self.assertIn("Decidí sin consultarle: tema oscuro.", r["decir"])
        self.assertTrue(r["decir"].endswith("¿Lo construyo, o desea cambiar algo?"))
        self.assertIn("Le propongo esto, señor.", r["decir"])
        self.assertTrue(tareas.planificacion_activa())
        ruta = Path(tareas._plan["ruta"])
        self.assertIn("## 3. Pantallas y flujo", ruta.read_text(encoding="utf-8"))
        prompt = tareas._pensar.call_args.args[0]
        self.assertIn("[supuesto]", prompt, "el modo rápido pide marcar lo supuesto")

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
        tareas.iniciar_planificacion("hazme una app para controlar mis gastos", "rapido")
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

        tareas.iniciar_planificacion(pedido, "rapido")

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
        r = self.tareas(real).iniciar_planificacion("hazme una app de gastos", "rapido")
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
        r = self.tareas(real).iniciar_planificacion("hazme una app de gastos", "rapido")
        self.assertIn("3 pantallas: Principal, Nuevo gasto y Categorías.", r["decir"])
        self.assertIn("Decidí sin consultarle: los dos usan el mismo móvil.", r["decir"])

    def test_una_web_inmersiva_se_resume_por_estaciones(self):
        inmersiva = SPEC_COMPLETA.replace("React con Vite: hay varias vistas.",
                                          "Inmersivo: un mundo 3D que se recorre.")
        r = self.tareas(inmersiva).iniciar_planificacion("hazme una landing de gastos", "rapido")
        self.assertIn("3 estaciones:", r["decir"])
        self.assertIn("una web en 3D que se recorre con el scroll", r["decir"])

    def test_el_nombre_de_la_estacion_sin_numero_ni_descripcion(self):
        nombre = EspecialistaTareas._nombre_pantalla
        self.assertEqual(nombre("Estación 1: Portada con el nombre"), "Portada con el nombre")
        self.assertEqual(nombre("**El Horizonte**. Pantalla de entrada"), "El Horizonte")
        self.assertEqual(nombre("Pantalla 2 - Logística y equipo"), "Logística y equipo")

    def test_en_la_primera_redaccion_vale_el_nombre_que_propone_el_modelo(self):
        con_nombre = SPEC_COMPLETA.replace("# Especificación: App de gastos",
                                           "# Especificación: Cuentas Claras")
        tareas = self.tareas(con_nombre)
        tareas.iniciar_planificacion("hazme una app para controlar los gastos de la casa", "rapido")
        self.assertEqual(tareas._plan["especificacion"].titulo, "Cuentas Claras")
        self.assertIn("nombre propio y corto", tareas._pensar.call_args_list[0].args[0])

    def test_un_si_corto_traspasa_al_coder_y_cierra_la_sesion(self):
        tareas = self.tareas(SPEC_COMPLETA)
        tareas.iniciar_planificacion("hazme una app de gastos", "rapido")
        r = tareas.atender_planificacion("sí, constrúyelo")
        traspaso = r["traspaso"]
        self.assertEqual(traspaso["stack"], "react")
        self.assertIn("Construye «App de gastos»", traspaso["tarea"])
        self.assertIn("Inicio: total del mes", traspaso["tarea"])
        self.assertNotIn("[supuesto]", traspaso["tarea"])
        self.assertTrue(Path(traspaso["especificacion"]).is_file())
        self.assertFalse(tareas.planificacion_activa())

    def test_una_contradiccion_de_alcance_se_reescribe_una_vez_antes_de_aprobar(self):
        tareas = self.tareas(SPEC_ALCANCE_CONTRADICTORIO, SPEC_ALCANCE_CONTRADICTORIO,
                             SPEC_ALCANCE_CONTRADICTORIO, SPEC_COMPLETA)

        resultado = tareas.iniciar_planificacion("hazme una app de gastos", "rapido")

        self.assertEqual(tareas._pensar.call_count, 4)
        self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
        self.assertTrue(resultado["decir"].endswith("¿Lo construyo, o desea cambiar algo?"))
        self.assertIn("traspaso", tareas.atender_planificacion("sí, constrúyelo"))

    def test_si_la_contradiccion_persiste_tareas_pregunta_y_no_traspasa(self):
        for especificacion in (SPEC_ALCANCE_CONTRADICTORIO, SPEC_PERSISTENCIA_CONTRADICTORIA):
            with self.subTest(especificacion=especificacion.splitlines()[0]):
                tareas = self.tareas(especificacion)

                resultado = tareas.iniciar_planificacion("hazme una app de gastos", "rapido")

                self.assertEqual(tareas._pensar.call_count, 4, "solo hay una reescritura")
                self.assertTrue(tareas.planificacion_activa())
                self.assertEqual(tareas._plan["estado"], "preguntando")
                self.assertIn("contradic", resultado["decir"].lower())
                self.assertNotIn("traspaso", tareas.atender_planificacion("sí, constrúyelo"))
                self.assertTrue(tareas.planificacion_activa())

    def test_delegar_corrige_toda_la_coherencia_y_pide_aprobacion(self):
        original = leer_especificacion(SPEC_PAGO_CONTRADICTORIO)
        for frase in ("hazlo tú", "haz tú los elementos", "hazlo todo", "decide tú"):
            with self.subTest(frase=frase):
                tareas = self.tareas(SPEC_PAGO_CONTRADICTORIO,
                                     SPEC_PAGO_CONTRADICTORIO,
                                     SPEC_PAGO_CONTRADICTORIO,
                                     SPEC_PAGO_CONTRADICTORIO,
                                     SPEC_PAGO_LOCAL)

                inicio = tareas.iniciar_planificacion("hazme una app de gastos", "rapido")

                self.assertIn("¿Qué debe quedar en el MVP?", inicio["decir"])
                self.assertEqual(tareas._pensar.call_count, 4, "solo hay una reescritura automática")
                self.assertEqual(tareas._plan["errores_coherencia"], [ERROR_PAGO_REAL])

                resultado = tareas.atender_planificacion(frase)

                self.assertEqual(tareas._pensar.call_count, 5, "delegar exige otra reescritura")
                prompt = tareas._pensar.call_args.args[0]
                self.assertIn("La persona te deja decidir", prompt)
                self.assertIn("Conserva el pedido de la persona", prompt)
                self.assertIn("no inventes datos operativos", prompt.lower())
                self.assertIn("checkout local", prompt.lower())
                self.assertIn(ERROR_PAGO_REAL, prompt)
                self.assertNotIn("traspaso", resultado)
                self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
                self.assertEqual(tareas._plan["errores_coherencia"], [])
                self.assertTrue(resultado["decir"].endswith("¿Lo construyo, o desea cambiar algo?"))
                self.assertTrue(tareas.planificacion_activa())
                esp = tareas._plan["especificacion"]
                self.assertEqual(validar_coherencia_especificacion(esp), ())
                self.assertIn("checkout local sin cobro", esp.seccion("funcionalidades"))
                for clave in ("usuarios", "pantallas", "datos", "visual", "stack", "criterios",
                              "fuera_de_alcance"):
                    self.assertEqual(esp.seccion(clave), original.seccion(clave),
                                     "delegar no inventa datos ni funcionalidad")

    def test_hazlos_tu_conserva_los_objetos_3d_y_delega_su_construccion(self):
        original = leer_especificacion(SPEC_OBJETOS_3D)
        for frase in ("hazlos tú", "hazlos tu"):
            with self.subTest(frase=frase):
                tareas = self.tareas(SPEC_OBJETOS_3D)

                inicio = tareas.iniciar_planificacion(
                    "hazme una tienda de componentes con CPU, GPU y RAM flotantes", "rapido")

                self.assertEqual(validar_coherencia_especificacion(tareas._plan["especificacion"]), ())
                self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
                self.assertEqual(tareas._pensar.call_count, 3, "tres lotes escriben el plan completo")
                self.assertNotIn("¿Qué debe quedar en el MVP?", inicio["decir"])

                resultado = tareas.atender_planificacion(frase)

                self.assertEqual(tareas._pensar.call_count, 3, "no reescribe el plan para eliminar objetos")
                self.assertIn("traspaso", resultado)
                self.assertFalse(tareas.planificacion_activa())
                ruta = Path(resultado["traspaso"]["especificacion"])
                traspaso = leer_especificacion(ruta.read_text(encoding="utf-8"))
                for clave in ("vision", "usuarios", "pantallas", "datos", "funcionalidades",
                              "visual", "stack", "criterios", "fuera_de_alcance"):
                    self.assertEqual(traspaso.seccion(clave), original.seccion(clave))
                self.assertIn("CPU, GPU y RAM flotantes", resultado["traspaso"]["tarea"])
                self.assertIn("panel de registro integrado en una CPU", resultado["traspaso"]["tarea"])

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

    def test_responder_que_queda_en_el_mvp_resuelve_la_contradiccion(self):
        """Aunque el modelo no reescriba «Fuera de alcance», la respuesta hace avanzar
        el plan: antes solo podía tocar Funcionalidades y la pregunta volvía sin fin."""
        tareas = self.tareas(SPEC_ALCANCE_CONTRADICTORIO)
        inicio = tareas.iniciar_planificacion("hazme una app de gastos", "rapido")
        self.assertIn("¿Qué debe quedar en el MVP?", inicio["decir"])

        resultado = tareas.atender_planificacion(
            "El carrito y el checkout se quedan en el MVP.")

        self.assertTrue(any("TODAS las secciones afectadas" in llamada.args[0]
                            for llamada in tareas._pensar.call_args_list))
        self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
        esp = tareas._plan["especificacion"]
        self.assertEqual(validar_coherencia_especificacion(esp), ())
        self.assertIn("carrito y checkout", esp.seccion("funcionalidades"))
        self.assertNotIn("Carrito", esp.seccion("fuera_de_alcance"))
        self.assertTrue(resultado["decir"].endswith("¿Lo construyo, o desea cambiar algo?"))

    def test_sacarlo_del_mvp_no_borra_el_alcance_por_su_cuenta(self):
        tareas = self.tareas(SPEC_ALCANCE_CONTRADICTORIO)
        tareas.iniciar_planificacion("hazme una app de gastos", "rapido")

        resultado = tareas.atender_planificacion("Quita el carrito y el checkout del MVP.")

        self.assertEqual(tareas._plan["estado"], "preguntando",
                         "si el modelo no lo quitó de Funcionalidades, se sigue preguntando")
        self.assertIn("Carrito", tareas._plan["especificacion"].seccion("fuera_de_alcance"))
        self.assertIn("contradic", resultado["decir"].lower())

    def test_delegar_no_aprueba_si_la_contradiccion_persiste(self):
        tareas = self.tareas(SPEC_PAGO_CONTRADICTORIO)
        tareas.iniciar_planificacion("hazme una app de gastos", "rapido")

        resultado = tareas.atender_planificacion("decide tú")

        self.assertEqual(tareas._pensar.call_count, 5)
        self.assertNotIn("traspaso", resultado)
        self.assertEqual(tareas._plan["estado"], "preguntando")
        self.assertEqual(tareas._plan["errores_coherencia"], [ERROR_PAGO_REAL])
        self.assertIn("pago real", resultado["decir"])
        self.assertTrue(tareas.planificacion_activa())

    def test_el_traspaso_revalida_la_coherencia_antes_de_cerrar_el_plan(self):
        tareas = self.tareas(SPEC_COMPLETA)
        tareas.iniciar_planificacion("hazme una app de gastos", "rapido")
        tareas._plan["especificacion"] = leer_especificacion(SPEC_ALCANCE_CONTRADICTORIO)

        resultado = tareas.atender_planificacion("sí, constrúyelo")

        self.assertNotIn("traspaso", resultado)
        self.assertIn("contradic", resultado["decir"].lower())
        self.assertTrue(tareas.planificacion_activa())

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
        self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
        self.assertIn("El coder", resultado["decir"])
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
        self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
        self.assertEqual(tareas._plan["recuperacion_pendientes"], [])
        self.assertIn(DATOS_IDS_Y_CAMPOS, tareas._plan["especificacion"].seccion("datos"))
        self.assertIn("Ya aclaré el plan", resultado["decir"])
        prompt = tareas._pensar.call_args.args[0]
        for error in ERRORES_IDS_Y_CAMPOS:
            self.assertIn(error, prompt)

    def test_sin_modelo_tareas_pregunta_por_ids_y_referencias(self):
        ruta = self.especificacion_en_disco()
        tareas = self.tareas("")

        resultado = tareas.reabrir_por_error(str(ruta), ERRORES_IDS_Y_CAMPOS)

        self.assertIsNotNone(resultado)
        self.assertTrue(tareas.planificacion_activa())
        self.assertEqual(tareas._plan["estado"], "preguntando")
        self.assertEqual(tareas._plan["hueco"], "datos")
        self.assertEqual(tareas._plan["recuperacion_pendientes"], ["datos"])
        self.assertIn("No pude aclararlo", resultado["decir"])

    def test_un_reformateo_no_aclara_ids_ni_referencias(self):
        ruta = self.especificacion_en_disco()
        reformateada = SPEC_COMPLETA.replace("Gasto:", "**Gasto**:")
        tareas = self.tareas(reformateada)

        resultado = tareas.reabrir_por_error(str(ruta), ERRORES_IDS_Y_CAMPOS)

        self.assertIsNotNone(resultado)
        self.assertEqual(tareas._plan["estado"], "preguntando")
        self.assertEqual(tareas._plan["hueco"], "datos")
        self.assertEqual(tareas._plan["recuperacion_pendientes"], ["datos"])
        self.assertIn("No pude aclararlo", resultado["decir"])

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

    def test_sin_modelo_tareas_pregunta_por_el_campo_que_no_pudo_aclarar(self):
        ruta = self.especificacion_en_disco()
        tareas = self.tareas("")

        resultado = tareas.reabrir_por_error(str(ruta), ERRORES_COMPOSICION)

        self.assertTrue(tareas.planificacion_activa())
        self.assertEqual(tareas._plan["estado"], "preguntando")
        self.assertEqual(tareas._plan["hueco"], "pantallas")
        self.assertIn("No pude aclararlo", resultado["decir"])
        self.assertTrue(resultado["decir"].endswith(
            "¿Qué pantallas imagina y qué se hace en cada una?"))
        self.assertEqual(tareas._plan["especificacion"].seccion("datos"),
                         "Gasto: importe, categoría, fecha y nota; en localStorage.")

    def test_varias_preguntas_de_recuperacion_terminan_en_aprobacion_y_traspaso(self):
        ruta = self.especificacion_en_disco()
        tareas = self.tareas("")
        tareas._texto_online = Mock(return_value="")
        tareas.reabrir_por_error(str(ruta), ERRORES_COMPOSICION)

        respuestas = (
            "inicio, catálogo y carrito",
            "productos, carrito y compras, guardados en localStorage",
            "añadir al carrito y confirmar la compra con un formulario conectado al modelo",
        )
        preguntas = []
        for respuesta in respuestas:
            preguntas.append(tareas._plan["hueco"])
            resultado = tareas.atender_planificacion(respuesta)
        self.assertEqual(preguntas, ["pantallas", "datos", "funcionalidades"])
        self.assertEqual(tareas._plan["recuperacion_pendientes"], [])
        self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
        self.assertTrue(resultado["decir"].endswith("¿Lo construyo, o desea cambiar algo?"))
        self.assertNotIn("Gasto: importe", tareas._plan["especificacion"].seccion("datos"))

        traspaso = tareas.atender_planificacion("sí, constrúyelo")["traspaso"]
        self.assertEqual(traspaso["especificacion"], str(ruta))
        for pantalla in ("inicio", "catálogo", "carrito"):
            self.assertIn(f"- {pantalla}", traspaso["tarea"])
        self.assertIn("productos, carrito y compras, guardados en localStorage", traspaso["tarea"])
        self.assertIn("añadir al carrito y confirmar la compra con un formulario conectado al modelo",
                      traspaso["tarea"])
        self.assertFalse(tareas.planificacion_activa())

    def test_una_respuesta_ignorada_se_guarda_antes_de_aprobar(self):
        ruta = self.especificacion_en_disco()
        tareas = self.tareas(SPEC_COMPLETA)
        tareas._texto_online = Mock(return_value="")
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        tareas.reabrir_por_error(str(ruta), errores)
        respuesta = "inicio, catálogo y carrito"

        resultado = tareas.atender_planificacion(respuesta)

        self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
        self.assertEqual(tareas._plan["especificacion"].seccion("pantallas"),
                         "- inicio\n- catálogo\n- carrito")
        self.assertNotIn("traspaso", resultado)

    def test_una_parafrasis_que_ignora_la_respuesta_no_recupera_la_pantalla(self):
        ruta = self.especificacion_en_disco()
        tareas = self.tareas(SPEC_COMPLETA)
        tareas._texto_online = Mock(return_value="")
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        tareas.reabrir_por_error(str(ruta), errores)
        tareas._pensar.return_value = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- **Panel principal**: resumen mensual y movimientos recientes.")

        resultado = tareas.atender_planificacion("inicio, catálogo y carrito")

        self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
        self.assertEqual(tareas._plan["especificacion"].seccion("pantallas"),
                         "- inicio\n- catálogo\n- carrito")
        self.assertNotIn("Panel principal", tareas._plan["especificacion"].seccion("pantallas"))
        self.assertNotIn("traspaso", resultado)

    def test_una_respuesta_sin_palabras_significativas_no_esta_incorporada(self):
        self.assertFalse(EspecialistaTareas._respuesta_incorporada(
            "Panel principal con el resumen.", "el la y"))

    def test_un_prefijo_no_incorpora_la_respuesta_de_la_persona(self):
        ruta = self.especificacion_en_disco()
        tareas = self.tareas(SPEC_COMPLETA)
        tareas._texto_online = Mock(return_value="")
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        tareas.reabrir_por_error(str(ruta), errores)
        tareas._pensar.side_effect = None
        tareas._pensar.return_value = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- Inicios de sesión: acceso con cuenta.")

        tareas.atender_planificacion("inicio")

        self.assertEqual(tareas._plan["especificacion"].seccion("pantallas"), "- inicio")
        self.assertNotIn("Inicios de sesión", tareas._plan["especificacion"].seccion("pantallas"))

    def test_una_negacion_no_incorpora_la_respuesta_de_la_persona(self):
        ruta = self.especificacion_en_disco()
        tareas = self.tareas(SPEC_COMPLETA)
        tareas._texto_online = Mock(return_value="")
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        tareas.reabrir_por_error(str(ruta), errores)
        tareas._pensar.side_effect = None
        tareas._pensar.return_value = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- Catálogo y carrito; no incluir inicio.")

        tareas.atender_planificacion("inicio, catálogo y carrito")

        self.assertEqual(tareas._plan["especificacion"].seccion("pantallas"),
                         "- inicio\n- catálogo\n- carrito")
        self.assertNotIn("no incluir", tareas._plan["especificacion"].seccion("pantallas"))

    def test_un_reformateo_no_aclara_el_campo_ante_el_coder(self):
        ruta = self.especificacion_en_disco()
        reformateada = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- **Inicio**: total del mes y últimos gastos.")
        tareas = self.tareas(reformateada)
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]

        resultado = tareas.reabrir_por_error(str(ruta), errores)

        self.assertEqual(tareas._plan["estado"], "preguntando")
        self.assertEqual(tareas._plan["recuperacion_pendientes"], ["pantallas"])
        self.assertIn("No pude aclararlo", resultado["decir"])

    def test_un_cambio_sin_declarar_el_modelo_no_aclara_los_datos(self):
        ruta = self.especificacion_en_disco()
        reformateada = SPEC_COMPLETA.replace(
            "Gasto: importe, categoría, fecha y nota; en localStorage.",
            "**Gasto**: importe, categoría, fecha y nota; en localStorage.")
        tareas = self.tareas(reformateada)
        errores = ["el plan pide datos persistentes o calculados: declara «modelos» y conecta los bloques"]

        resultado = tareas.reabrir_por_error(str(ruta), errores)

        self.assertEqual(tareas._plan["estado"], "preguntando")
        self.assertEqual(tareas._plan["recuperacion_pendientes"], ["datos"])
        self.assertIn("No pude aclararlo", resultado["decir"])

    def test_decidir_por_tareas_no_aprueba_un_campo_que_el_modelo_no_cambio(self):
        ruta = self.especificacion_en_disco()
        tareas = self.tareas(SPEC_COMPLETA)
        tareas._texto_online = Mock(return_value="")
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        tareas.reabrir_por_error(str(ruta), errores)

        tareas.atender_planificacion("lo demás decídelo tú")

        self.assertEqual(tareas._plan["estado"], "preguntando")
        self.assertEqual(tareas._plan["hueco"], "pantallas")
        self.assertEqual(tareas._plan["recuperacion_pendientes"], ["pantallas"])

    def test_un_plan_nuevo_renueva_el_limite_de_recuperacion_de_su_ruta(self):
        ruta = Path(self.temporal.name) / "app_de_gastos.md"
        ruta.write_text(SPEC_COMPLETA, encoding="utf-8")
        revisada = SPEC_COMPLETA.replace(
            "- Inicio: total del mes y últimos gastos.",
            "- Inicio: panel principal con el total calculado y últimos gastos.")
        tareas = self.tareas(revisada)
        errores = ["«secciones» debe ser una lista de 1 a 8 pantallas"]
        tareas.reabrir_por_error(str(ruta), errores)
        tareas.atender_planificacion("sí, constrúyelo")
        self.assertIsNone(tareas.reabrir_por_error(str(ruta), errores))

        tareas.iniciar_planificacion("App de gastos", "rapido")
        self.assertEqual(tareas._plan["ruta"], str(ruta))
        tareas.atender_planificacion("cancela el plan")

        self.assertIsNotNone(tareas.reabrir_por_error(str(ruta), errores))
        self.assertTrue(tareas.planificacion_activa())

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
                self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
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
        self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
        self.assertIn("título", resultado["decir"])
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

    def test_las_ordenes_de_voz_pasan_al_coder_sin_repetir_el_resumen(self):
        for frase in ("pasaselo a coder", "pasalo a coder", "construye"):
            with self.subTest(frase=frase):
                tareas = self.tareas(SPEC_COMPLETA)
                tareas.iniciar_planificacion("hazme una app de gastos", "rapido")
                r = tareas.atender_planificacion(frase)
                self.assertIn("traspaso", r)
                self.assertEqual(r["decir"], "")
                self.assertFalse(tareas.planificacion_activa())

    def test_si_con_cambio_no_es_aprobacion_sino_un_cambio(self):
        tareas = self.tareas(SPEC_COMPLETA, SPEC_COMPLETA, SPEC_COMPLETA,
                             SPEC_COMPLETA.replace("React con Vite", "Vanilla"))
        tareas.iniciar_planificacion("hazme una app de gastos", "rapido")
        r = tareas.atender_planificacion("sí, pero que se abra con doble clic")
        self.assertNotIn("traspaso", r)
        self.assertTrue(r["decir"].startswith("Así queda."))
        self.assertIn("doble clic", r["decir"])
        self.assertIn("que se abra con doble clic", tareas._pensar.call_args.args[0])

    def test_modo_guiado_pregunta_solo_por_lo_que_falta(self):
        tareas = self.tareas(SPEC_PARCIAL)
        r = tareas.iniciar_planificacion("planifiquemos una app de recetas", "guiado")
        self.assertEqual(r["decir"], "¿Quién la va a usar y en qué momento del día o situación la abriría?")
        self.assertEqual(tareas._plan["hueco"], "usuarios")
        self.assertIn("No inventes", tareas._pensar.call_args.args[0])

    def test_la_respuesta_se_integra_con_su_pregunta_y_se_sigue_preguntando(self):
        con_usuarios = SPEC_PARCIAL + "\n## 2. Usuarios y escenarios\nMi familia, al cocinar.\n"
        tareas = self.tareas(SPEC_PARCIAL, con_usuarios)
        tareas.iniciar_planificacion("planifiquemos una app de recetas", "guiado")
        r = tareas.atender_planificacion("mi familia, cuando cocinamos")
        prompt = tareas._pensar.call_args.args[0]
        self.assertIn("Pregunta: ¿Quién la va a usar", prompt)
        self.assertIn("Respuesta de la persona: mi familia, cuando cocinamos", prompt)
        self.assertEqual(r["decir"], "¿Qué pantallas imagina y qué se hace en cada una?")
        self.assertEqual(tareas._plan["especificacion"].seccion("vision"), "Guardar recetas familiares.",
                         "lo ya escrito no se pierde aunque el modelo lo omita")

    def test_decide_tu_cierra_las_preguntas_y_pasa_a_aprobacion(self):
        tareas = self.tareas(SPEC_PARCIAL, SPEC_COMPLETA)
        tareas.iniciar_planificacion("planifiquemos una app", "guiado")
        r = tareas.atender_planificacion("lo demás decídelo tú")
        self.assertIn("¿Lo construyo, o desea cambiar algo?", r["decir"])
        self.assertEqual(tareas._plan["estado"], "esperando_aprobacion")
        self.assertIn("[supuesto]", tareas._pensar.call_args.args[0])

    def test_el_rapido_escribe_por_lotes_que_caben_en_la_cuota(self):
        tareas = self.tareas(SPEC_COMPLETA)
        tareas.iniciar_planificacion("hazme una app de gastos", "rapido")
        self.assertEqual(tareas._pensar.call_count, 3, "9 secciones en lotes de 3")
        for llamada in tareas._pensar.call_args_list:
            self.assertEqual(llamada.kwargs["max_tokens"], EspecialistaTareas.MAX_TOKENS_POR_LOTE)
        self.assertIn("## 7. Stack", tareas._pensar.call_args_list[2].args[0])

    def test_en_el_guiado_el_modelo_no_puede_escribir_lo_que_no_se_pregunto(self):
        """Medido el 25-11-2026: con la especificación entera, el modelo lo inventaba todo
        y el modo guiado pasaba directo a proponer sin preguntar nada."""
        tareas = self.tareas(SPEC_COMPLETA)
        r = tareas.iniciar_planificacion("planifiquemos una app de gastos", "guiado")
        self.assertEqual(r["decir"], "¿Quién la va a usar y en qué momento del día o situación la abriría?")
        esp = tareas._plan["especificacion"]
        self.assertEqual(esp.seccion("vision"), "Anotar gastos del hogar y ver en qué se va el dinero.")
        self.assertEqual(esp.seccion("pantallas"), "", "no se preguntó: no se acepta")

    def test_el_guiado_pregunta_solo_lo_de_la_persona_y_supone_lo_tecnico(self):
        tareas = self.tareas(SPEC_COMPLETA)
        tareas.iniciar_planificacion("planifiquemos una app de gastos", "guiado")
        preguntas = []
        for respuesta in ("una pareja", "inicio y nuevo gasto", "anotar gastos", "sobria"):
            preguntas.append(tareas._plan["hueco"])
            r = tareas.atender_planificacion(respuesta)
        self.assertEqual(preguntas, ["usuarios", "pantallas", "funcionalidades", "visual"])
        self.assertTrue(r["decir"].endswith("¿Lo construyo, o desea cambiar algo?"))
        self.assertEqual(tareas._plan["especificacion"].stack(), "react",
                         "el stack no se pregunta: lo propone D.A.R.K.")

    def test_cancelar_cierra_y_deja_el_plan_guardado(self):
        tareas = self.tareas(SPEC_PARCIAL)
        tareas.iniciar_planificacion("planifiquemos una app de recetas", "guiado")
        ruta = tareas._plan["ruta"]
        r = tareas.atender_planificacion("cancela el plan")
        self.assertIn(ruta, r["decir"])
        self.assertFalse(tareas.planificacion_activa())
        self.assertTrue(Path(ruta).is_file())

    def test_olvidalo_o_mejor_no_sueltos_cierran_el_plan(self):
        for frase in ("olvídalo", "mejor no", "Dark, mejor olvídalo", "cancela"):
            with self.subTest(frase=frase):
                tareas = self.tareas(SPEC_PARCIAL)
                tareas.iniciar_planificacion("planifiquemos una app de recetas", "guiado")
                r = tareas.atender_planificacion(frase)
                self.assertFalse(tareas.planificacion_activa())
                self.assertIn("salgo del plan", r["decir"])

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

    def test_salir_planificacion_cierra_y_conserva_el_md(self):
        tareas = self.tareas(SPEC_PARCIAL)
        tareas.iniciar_planificacion("planifiquemos una app de recetas", "guiado")
        ruta = tareas._plan["ruta"]
        r = tareas.salir_planificacion()
        self.assertIn(ruta, r["decir"])
        self.assertFalse(tareas.planificacion_activa())
        self.assertTrue(Path(ruta).is_file())

    def test_un_pedido_detallado_no_pregunta_lo_que_ya_dice(self):
        extraida = SPEC_PARCIAL + (
            "\n## 2. Usuarios y escenarios\nNo se especifica.\n"
            "\n## 3. Pantallas y flujo\n- Inicio con ofertas\n- Carrito\n"
            "\n## 5. Funcionalidades\n- MVP: agregar al carrito\n"
            "\n## 6. Dirección visual\nFondos violetas, diseño propio.\n")
        tareas = self.tareas(extraida)
        tareas._texto_online = Mock(return_value="")
        pedido = ("Crea una tienda web de componentes de PC con inicio, ofertas, "
                  "catálogo, carrito, checkout local, registro e inicio de sesión "
                  "funcionales, diseño profesional y propio con fondos violetas, "
                  "y CPU, GPU y RAM flotando en 3D con animaciones al seleccionarlos.")
        r = tareas.iniciar_planificacion(pedido, "guiado")
        self.assertEqual(tareas._plan["hueco"], "usuarios",
                         "«No se especifica» no cuenta como respuesta")
        esp = tareas._plan["especificacion"]
        self.assertIn("violetas", esp.seccion("visual"))
        self.assertIn("Carrito", esp.seccion("pantallas"))
        self.assertIn("omítela entera", tareas._pensar.call_args_list[0].args[0])
        self.assertTrue(r["decir"])

    def test_la_sesion_caduca_sola(self):
        tareas = self.tareas(SPEC_PARCIAL)
        tareas.iniciar_planificacion("planifiquemos una app", "guiado")
        tareas._plan["ts"] -= EspecialistaTareas.PLAN_TTL_SEGUNDOS + 1
        self.assertFalse(tareas.planificacion_activa())

    def test_sin_modelo_el_rapido_no_finge_un_plan_y_lo_arma_preguntando(self):
        tareas = self.tareas("", "")
        r = tareas.iniciar_planificacion("hazme una app para controlar mis gastos", "rapido")
        self.assertTrue(r["decir"].startswith("Ahora no tengo un modelo libre"))
        self.assertTrue(r["decir"].endswith(
            "¿Quién la va a usar y en qué momento del día o situación la abriría?"))
        self.assertNotIn("Te propongo", r["decir"])
        self.assertEqual(tareas._plan["especificacion"].seccion("vision"),
                         "hazme una app para controlar mis gastos")
        # La respuesta, sin modelo que la ordene, se guarda tal cual en su sección.
        r = tareas.atender_planificacion("mi pareja y yo, cada noche")
        self.assertEqual(tareas._plan["especificacion"].seccion("usuarios"),
                         "mi pareja y yo, cada noche")
        self.assertEqual(r["decir"], "¿Qué pantallas imagina y qué se hace en cada una?")

    def test_preguntas_de_tareas_salen_formales_sin_reparacion_de_guardia(self):
        frases = [s.pregunta for s in SECCIONES_ESPECIFICACION]
        frases.append(EspecialistaTareas._pregunta_de("desconocida"))
        for frase in frases:
            with self.subTest(frase=frase):
                reparada, cambio = reparar_tuteo(frase)
                self.assertEqual(reparada, frase)
                self.assertFalse(cambio)

    def test_rechazo_de_documento_con_tema_largo_habla_de_forma_formal(self):
        tareas = self.tareas()
        tareas._soltar_trabajo = Mock()

        respuesta = tareas.escribir_documento("Un tema demasiado largo para esta prueba. " * 8)

        reparada, cambio = reparar_tuteo(respuesta)
        self.assertFalse(cambio, reparada)
        self.assertIn("Dígame un tema concreto", respuesta)

    def test_sin_modelo_las_pantallas_quedan_como_lista(self):
        tareas = self.tareas("", "", "")
        tareas.iniciar_planificacion("planifiquemos una app", "guiado")
        tareas._plan["hueco"] = "pantallas"
        tareas.atender_planificacion("inicio y ajustes")
        self.assertEqual(tareas._plan["especificacion"].seccion("pantallas"), "- inicio y ajustes")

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

    def test_deteccion_de_pedidos(self):
        for frase in ("planifiquemos una app de recetas", "vamos a planear un proyecto web",
                      "diseñemos una aplicación para el gimnasio"):
            self.assertTrue(EspecialistaTareas.pide_planificar(frase), frase)
        for frase in ("planifica mi día", "qué hora es", "hazme una app de gastos"):
            self.assertFalse(EspecialistaTareas.pide_planificar(frase), frase)
        self.assertTrue(EspecialistaTareas.pide_app("hazme una app para controlar mis gastos"))
        self.assertFalse(EspecialistaTareas.pide_app("hazme un script en python que renombre fotos"))
        self.assertFalse(EspecialistaTareas.pide_app("crea una página web sobre gatos"))

    def test_que_cuenta_como_aprobacion(self):
        for frase in ("sí", "dale", "Perfecto, constrúyelo", "pásaselo al coder",
                      "pasaselo a coder", "pasalo a coder", "construye", "ok"):
            self.assertTrue(EspecialistaTareas._es_aprobacion(frase), frase)
        for frase in ("sí, pero cambia el color", "no", "quiero que tenga modo oscuro y gráficas"):
            self.assertFalse(EspecialistaTareas._es_aprobacion(frase), frase)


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
