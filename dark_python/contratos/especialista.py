"""Contratos de los ESPECIALISTAS: un puerto por especialista, no un puerto único.

Cada especialista es hoy un sistema independiente (audit del 24-oct-2026). No
comparten superficie declarada: lo único que los une es una convención de nombre
y el registro del núcleo. Las firmas NO son inventadas; reproducen lo que el
consumidor llama de verdad.

  La convención común (la rama R2 ya está hecha: es el banco de herramientas):
      * El prefijo sigue siendo la convención, pero ya no la aplica el núcleo:
            `herramientas/banco.py` resuelve `getattr(dueño, "tool_" + nombre)` y
            el mapa herramienta→especialista lo deriva `herramientas/fabrica.py`
            de las tuplas `HERRAMIENTAS_*` de abajo. `_TOOL_A_ESPECIALISTA` y
            `_TOOLS_NUCLEO` murieron con el despachador (Fase C).
      * `DarkNucleo._registro_especialistas()` (dark_nucleo.py:6215) devuelve
            {"codigo", "comunicacion", "tareas", "terminal"}; conversacion NO
            está (no atiende herramientas, atiende turnos de charla).
      * Los constructores aceptan `**_kwargs` (especialista_codigo.py:116,
            especialista_comunicacion.py:96, especialista_tareas.py:46), así que
            un mismo contexto puede repartirse a los tres sin que nadie falle.
            `EspecialistaConversacional` (:357) y `DarkTerminal` NO lo aceptan:
            piden sus parámetros por nombre exacto.

  Inventario medido el 24-oct-2026 (para no volver a tantear en R2):
      * 31 herramientas `tool_*` repartidas así: código 6, comunicación 14,
            tareas 9, terminal 2, conversación 0. Desde el 25-nov-2026 son 32:
            tareas suma `planificar_proyecto` (docs/plan-coder-v2.md), que queda
            fuera del `MANIFEST` a propósito (ver `INVISIBLES_AL_MODELO`).
      * `MANIFEST` tiene 21 entradas nombradas en `herramientas/internas/manifest_tools.py`
            (re-medido el 08-nov-2026): 16 son nombres `tool_*` y 5 no lo son, los
            cuatro de `HERRAMIENTAS_DE_CAPACIDADES`
            (abrir_en_navegador, cambiar_nombre_archivo, descargar_archivo,
            guardar_sitio_web) y `terminal_desarrollo`, que no existe como método y
            cae en `terminal_coder` por `ALIAS_DE_NOMBRES`. Sobre las 31 de arriba
            quedan 15 `tool_*` sin declarar al modelo: ajustar_volumen_musica,
            ampliar_imagenes, cancelar_tarea_actual, completar_tarea, crear_tarea,
            descargar_imagen, descargar_todas_imagenes, eliminar_tarea,
            estado_recursos, estado_tareas, instalar_wallpaper,
            instalar_wallpaper_indice, listar_tareas, retomar_tareas,
            terminal_coder. Las 15 están en una tupla `HERRAMIENTAS_*`, así que el
            banco las resuelve igual: lo que falta es catálogo enseñado al modelo,
            no ejecutable. Y de las 15, catorce no asoman por ningún otro sitio:
            `ALIAS_DE_NOMBRES` solo tiene dos pares, y ninguna de esas catorce es el
            objetivo de uno. `terminal_coder` es la excepción: el modelo la pide como
            `terminal_desarrollo` y la tabla la traduce al ejecutable real.
      * Los nombres sin prefijo se reparten entre dos listas de
            `contratos/herramienta.py`: `HERRAMIENTAS_DEL_NUCLEO`, vacía desde el
            último corte, y `HERRAMIENTAS_DE_CAPACIDADES` (descargar_archivo,
            cambiar_nombre_archivo, abrir_en_navegador, guardar_sitio_web,
            investigar, buscar_imagenes), que el banco resuelve contra
            `herramientas/internas/ejecutor.py`. Las dos listas no se solapan: un
            nombre reclama quién lo EJECUTA.
            investigar/buscar_imagenes además están en comunicación, y
            por eso sus `tool_investigar` y `tool_buscar_imagenes`
            son código muerto desde que los reclama el dueño de capacidades.
      * Reparto del banco hoy: 30 por contrato + 6 sin prefijo + 1 alias declarado
            = 37 descriptores, 0 huérfanos, 0 inconsistencias. Antes de la
            Fase C el despachador repartía 22 por mapa + 2 por sombra del núcleo + 7 por
            barrido, y `terminal_desarrollo` estaba en el mapa sin `tool_*` propio;
            hoy `ALIAS_DE_NOMBRES` tiene dos pares (`terminal_desarrollo` y, desde el
            rename, `buscar_web` → `investigar`), pero solo `terminal_desarrollo` está
            declarado al modelo: el nombre viejo es una puerta, no un descriptor. La
            aritmética la vigila `tests/test_herramienta_contrato.py` y la describe
            `contratos/herramienta.py`.

  PuertoConversacion (especialistas/especialista_conversacional.py, 2244 líneas):
      * nucleo/dark_nucleo.py:1005      saludar_inicio()
      * nucleo/dark_nucleo.py:4413      solicitar_creacion_contrasena()
      * nucleo/dark_nucleo.py:6942      procesar_turno(text, desde_modulo=...)
      * nucleo/dark_nucleo.py:7294,7485 marcar_inicio_sesion()
      * nucleo/dark_nucleo.py:6959,6972 `temas`: el núcleo atraviesa el
            especialista para llegar al GestorContexto (lee `temas.turno` y
            llama `registrar_accion`). Es un FUGA, no un diseño: está en el
            puerto porque es verdad hoy, y la Fase C de esta rama debe
            convertirla en un método del especialista.
      Sentido contrario (lo que el especialista pide al núcleo):
            `router=self` (dark_nucleo.py:903) y usa 6 métodos del núcleo —
            ejecutar_comando, encolar_tarea_con_callback,
            cancelar_tarea_bg_si_activa, es_loop_degenerado, interrupcion_pedida,
            limpiar_interrupcion — más cerebro, speak y
            set_overlay passed by name.
            Antes eran 10: `clasificar` se fue con el clasificador y
            `ejecutar_comando_menu`, `ejecutar_orden_modulo` y
            `procesar_confirmacion` con las ramas inalcanzables del turno de
            charla (ETAPA 1b). Los tres siguen en el núcleo; ya no los llama
            este especialista.

  PuertoTareas (especialista_tareas.py, 730 líneas):
      * nucleo/dark_nucleo.py:2323      crear_tarea(descripcion, prioridad=2,
            modulo=0, pasos=None) → Optional[str] (id de Task Manager)
      * nucleo/dark_nucleo.py:2328      iniciar_tarea(tarea_id) → bool
      * nucleo/dark_nucleo.py:4536      obtener_tareas() → Tuple[Tarea, ...]
      Sentido contrario: `preparar_modelo` y 14 callbacks ligados en el dict
      `helpers` (dark_nucleo.py:767-782). No ve el núcleo: recibe funciones.

  PuertoComunicacion (especialista_comunicacion.py, 1330 líneas):
      * nucleo/dark_nucleo.py:3105      reproducir_musica(query, en_bucle=False,
            duracion_min=None) → str
      * nucleo/dark_nucleo.py:3113,3227 ajustar_volumen_musica(nivel=None,
            direccion=None, mute=None) → str
      * nucleo/dark_nucleo.py:3120,3235 detener_musica() → str
      * nucleo/dark_nucleo.py:3168      traducir_archivo(ruta, idioma,
            ruta_salida=None)
      * nucleo/dark_nucleo.py:3221,3218 abrir_aplicacion(nombre) /
            cerrar_aplicacion(nombre)
      * nucleo/dark_nucleo.py:6862-6865 hay_aviso_pendiente() → bool,
            interpretar_respuesta_aviso(texto) → Optional[dict],
            aplicar_decision_aviso(decision) → str
      * nucleo/dark_nucleo.py:6981      detectar_apps_mencionadas(texto,
            min_confianza=0.9) → list
      Sentido contrario: `speak_cb`, `on_reproduccion_cb`, `vlc_instance`,
      dos rutas de estado (dark_nucleo.py:757-759).

  PuertoCodigo (especialista_codigo.py, 1394 líneas):
      * El núcleo no llama NUNCA a un método propio: solo el banco resuelve sus
            `tool_*` (los seis de `HERRAMIENTAS_CODIGO`). Por eso su puerto se define
            por herramientas, no por métodos estáticos.
      Sentido contrario: `liberar_whisper`, `recargar_whisper`,
      `preparar_modelo`, `liberar_modelo`, `llm_lock`, `chat_provider`.

  PuertoTerminal (herramientas/externas/terminal.py, clase DarkTerminal):
      * nucleo/dark_nucleo.py:6733      tool_terminal_diagnostico(operacion, {})
      * `AlmacenConfirmacion` comparte la pregunta, callback, origen y caducidad;
            `DarkTerminal._pendiente` conserva solo los datos de ejecución.
      Sentido contrario: `resumir_cb=self._resumir_log_terminal` (:786).

Un especialista nuevo se enchufa en `especialistas/fabrica.py` (Fase B, ya
existente): el Núcleo pide `crear_<capacidad>` y recibe este puerto, sin volver
a nombrar la clase. Lo que queda de rama es la Fase C: convertir `router=self`
en un puerto de capacidades y `temas` en un método.

Solo stdlib. La única constante importada de otro contrato es
`PREFIJO_HERRAMIENTA`: la convención `tool_` es del banco de herramientas
(`contratos/herramienta.py`) y los especialistas son uno de sus dueños, así que
vive allí y se reexporta aquí para no partir el vocabulario en dos fuentes.
"""
import re
import unicodedata
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from typing import Any, List, Mapping, Optional, Protocol, Tuple, runtime_checkable

from .herramienta import PREFIJO_HERRAMIENTA
from .manager import Tarea

__all__ = [
    "PREFIJO_HERRAMIENTA",
    "PuertoEspecialista",
    "PuertoCodigo",
    "PuertoComunicacion",
    "PuertoConversacion",
    "PuertoTareas",
    "PuertoTerminal",
    "HERRAMIENTAS_CODIGO",
    "HERRAMIENTAS_COMUNICACION",
    "HERRAMIENTAS_TAREAS",
    "HERRAMIENTAS_TERMINAL",
    "MARCA_SUPUESTO",
    "STACKS",
    "SeccionEspecificacion",
    "SECCIONES_ESPECIFICACION",
    "Especificacion",
    "leer_especificacion",
    "escribir_especificacion",
    "huecos_especificacion",
    "OBJETOS_INMERSIVOS",
    "VARIANTES",
    "AMBIENTES",
    "RECORRIDOS",
    "TIPOGRAFIAS",
    "CARACTERES_SONIDO",
    "FRASES_DE_RELLENO",
    "contraste",
    "validar_mundo",
    "ESTILO",
    "NAVEGACIONES",
    "BLOQUES_APP",
    "OBJETOS3D_APP",
    "ACCIONES_APP",
    "TIPOS_CAMPO_APP",
    "validar_coherencia_especificacion",
    "validar_cobertura_app",
    "validar_app",
]

# Nombres sin prefijo, tal como los pide el LLM. Con el prefijo son la clave con la
# que `herramientas/banco.py` resuelve el ejecutable del dueño que aquí se declara.
HERRAMIENTAS_CODIGO: Tuple[str, ...] = (
    "crear_recurso", "leer_archivo", "editar_archivo", "aplicar_cambios",
    "buscar_archivo", "escribir_codigo",
)
HERRAMIENTAS_COMUNICACION: Tuple[str, ...] = (
    "abrir_aplicacion", "cerrar_aplicacion", "reproducir_musica",
    "detener_musica", "ajustar_volumen_musica", "traducir_texto",
    "traducir_archivo", "investigar", "buscar_imagenes", "ampliar_imagenes",
    "descargar_imagen", "descargar_todas_imagenes", "instalar_wallpaper",
    "instalar_wallpaper_indice",
)
HERRAMIENTAS_TAREAS: Tuple[str, ...] = (
    "escribir_documento", "listar_tareas", "crear_tarea", "completar_tarea",
    "eliminar_tarea", "cancelar_tarea_actual", "retomar_tareas",
    "estado_tareas", "estado_recursos", "planificar_proyecto",
)
HERRAMIENTAS_TERMINAL: Tuple[str, ...] = (
    "terminal_diagnostico", "terminal_coder",
)

# CERRADO EN LA FASE C DE R2 (antes estaba roto): el MANIFEST declara
# "terminal_desarrollo" con handler="tool_terminal_coder"
# (herramientas/internas/manifest_tools.py:318-319), pero el despacho nunca leía el
# campo `handler`: resolvía por nombre y buscaba `tool_terminal_desarrollo`, que no
# existe en `DarkTerminal`. Hoy `ALIAS_DE_NOMBRES` (contratos/herramienta.py) es la
# tabla que traduce el nombre pedido al ejecutable real, y el campo `handler` sigue
# sin lector: es decorativo.


@runtime_checkable
class PuertoEspecialista(Protocol):
    """Lo único que los cinco especialistas comparten de verdad: responden a
    `tool_<nombre>` por reflejo.

    Un Protocol no puede declarar métodos de nombre dinámico, así que esta base
    es un marcador documental. Quien quiera saber qué herramientas atiende un
    especialista usa las tuplas `HERRAMIENTAS_*` de este módulo, no introspección
    del núcleo.
    """

    ...


@runtime_checkable
class PuertoConversacion(Protocol):
    """El especialista de charla: recibe turnos de texto y devuelve respuesta.

    Implementación actual: especialistas/especialista_conversacional.py.
    """

    @property
    def temas(self) -> Any:
        """GestorContexto de continuidad conversacional (ver docstring: fuga)."""
        ...

    def saludar_inicio(self, frase: str | None = None) -> Any:
        """Saludo de arranque. `frase` la compone el Núcleo con la hora y el
        estado de las capacidades; sin ella, una bienvenida de siempre."""
        ...

    def solicitar_creacion_contrasena(self) -> Any:
        """Abre el flujo de creación de contraseña desde la propia charla."""
        ...

    def marcar_inicio_sesion(self) -> None:
        """Avis al especialista de que empieza sesión (reset de contexto)."""
        ...

    def procesar_turno(self, texto: str, desde_modulo: bool = False) -> Any:
        """Un turno de usuario ya transcrito → respuesta hablada."""
        ...


@runtime_checkable
class PuertoTareas(Protocol):
    """El especialista de tareas: CRUD en Task Manager y planificación multipaso."""

    def obtener_tareas(self) -> Tuple[Tarea, ...]:
        """Estado completo de las tareas del Task Manager local. Desde la Fase C de
        R4 devuelve `Tarea` del contrato del Manager, no el dict crudo del servidor."""
        ...

    def crear_tarea(self, descripcion: str, prioridad: int = 2,
                    modulo: int = 0, pasos: Any = None) -> Optional[str]:
        """Crea la tarea y devuelve su id, o None si Task Manager no responde."""
        ...

    def iniciar_tarea(self, tarea_id: str) -> bool:
        """Pone la tarea en ejecución. True si el Task Manager la aceptó."""
        ...


@runtime_checkable
class PuertoComunicacion(Protocol):
    """Música, aplicaciones, avisos y traducción: lo que se ve y se oye."""

    def reproducir_musica(self, query: str, en_bucle: bool = False,
                          duracion_min: Optional[float] = None) -> str:
        """Arranca la reproducción y devuelve el mensaje que dice el núcleo."""
        ...

    def ajustar_volumen_musica(self, nivel: Any = None, direccion: Any = None,
                               mute: Any = None) -> str:
        ...

    def detener_musica(self) -> str:
        ...

    def reanudar_musica(self) -> str:
        ...

    def abrir_aplicacion(self, nombre: str) -> Any:
        ...

    def cerrar_aplicacion(self, nombre: str) -> Any:
        ...

    def traducir_archivo(self, ruta: str, idioma: str,
                         ruta_salida: Optional[str] = None) -> Any:
        ...

    def hay_aviso_pendiente(self) -> bool:
        """True si el especialista espera una respuesta del usuario."""
        ...

    def interpretar_respuesta_aviso(self, texto: str) -> Optional[dict]:
        """Convierte la respuesta del usuario en una decisión estructurada."""
        ...

    def aplicar_decision_aviso(self, decision: dict) -> str:
        """Ejecuta la decisión y devuelve el mensaje para el usuario."""
        ...

    def detectar_apps_mencionadas(self, texto: str,
                                  min_confianza: float = 0.9) -> List:
        """Nombres canónicos de apps mencionadas; no abre nada."""
        ...


@runtime_checkable
class PuertoCodigo(Protocol):
    """Archivos y generación de código. Solo se le habla por `tool_*`.

    Las seis herramientas de `HERRAMIENTAS_CODIGO` existen como métodos
    `tool_<nombre>` en especialista_codigo.py:1341-1358 con las firmas que
    usa el despachador; se listan aquí para que el banco de herramientas (R2)
    tenga de dónde leerlas sin escanear el núcleo.
    """

    def tool_crear_recurso(self, ruta: str, tipo: str, contenido: str = "") -> Any:
        ...

    def tool_leer_archivo(self, ruta: str) -> Any:
        ...

    def tool_editar_archivo(self, ruta: str, contenido_nuevo: str) -> Any:
        ...

    def tool_aplicar_cambios(self, ruta: str, busca: str, reemplaza: str) -> Any:
        ...

    def tool_buscar_archivo(self, nombre: str,
                            carpeta_base: Optional[str] = None) -> Any:
        ...

    def tool_escribir_codigo(self, tarea: Any = None,
                             nombre_archivo: str = "codigo_generado",
                             extension: str = "py",
                             ruta_destino: Optional[str] = None,
                             contenido_md: Optional[str] = None,
                             descripcion: Optional[str] = None,
                             tema: Optional[str] = None,
                             modo: Optional[str] = None) -> Any:
        ...


@runtime_checkable
class PuertoTerminal(Protocol):
    """La terminal (herramientas/externas/terminal.py, `DarkTerminal`)."""

    def tool_terminal_diagnostico(self, operacion: str,
                                  args: Any = None) -> Any:
        ...

    def hay_confirmacion_pendiente(self) -> bool:
        ...

    def procesar_confirmacion(self, respuesta: str) -> Any:
        """(atendida, mensaje): delega al almacén compartido de confirmaciones.

        `_pendiente` conserva los datos de ejecución de la terminal; consulta,
        interpretación y caducidad pertenecen al almacén único del núcleo.
        """
        ...


# =========================================================================
#  ESPECIFICACIÓN: el traspaso de Tareas al Coder (docs/plan-coder-v2.md)
# =========================================================================
#
# Tareas planifica y escribe un MD con secciones fijas; el Coder lo adopta como
# fuente de verdad. El formato vive aquí, del lado del contrato, porque lo leen
# los dos: si cada uno tuviera su parser, un día se contradirían.
#
# Forma del MD (la que produce `escribir_especificacion`):
#
#     # Especificación: <título>
#
#     ## 1. Visión
#     ...
#     ## 9. Fuera de alcance
#     ...
#
# Los títulos se reconocen sin número, sin acentos y sin mayúsculas. Una sección
# que el contrato no conoce no se tira: queda en `extra` y vuelve a escribirse.
# Un supuesto del modo rápido es una línea con la marca `[supuesto]`: el MD dice
# qué decidió D.A.R.K. sin preguntar, para que la persona lo vea y lo corrija.

MARCA_SUPUESTO = "[supuesto]"
# Los modelos también escriben la marca con el motivo dentro: «[supuesto: un solo
# dispositivo]». Las dos formas valen; el texto de dentro, si lo hay, es el supuesto.
_RE_SUPUESTO = re.compile(r"\[supuesto(?:\s*:\s*([^\]]*))?\]", re.IGNORECASE)
# Stacks que el coder sabe construir; la sección «Stack» debe nombrar uno.
STACKS: Tuple[str, ...] = ("react", "inmersivo", "vanilla", "python")
_SINONIMOS_STACK: Tuple[Tuple[str, str], ...] = (
    ("react", r"\b(?:react|vite|next(?:\s*js)?|preact)\b"),
    ("inmersivo", r"\b(?:inmersiv[oa]|webgl|three(?:\s*js)?|3d)\b"),
    ("vanilla", r"\b(?:vanilla|html|javascript\s+puro|js\s+puro|sin\s+framework)\b"),
    ("python", r"\b(?:python|tkinter|flask|streamlit|pyside|pyqt)\b"),
)


@dataclass(frozen=True)
class SeccionEspecificacion:
    clave: str
    titulo: str
    # Qué tiene que dejar claro, y la pregunta del modo guiado cuando falta.
    proposito: str
    # La sección necesita una lista (`- ...`): pantallas, funciones, criterios.
    pide_lista: bool = False


SECCIONES_ESPECIFICACION: Tuple[SeccionEspecificacion, ...] = (
    SeccionEspecificacion(
        "vision", "Visión",
        "Qué es, para quién y qué problema resuelve."),
    SeccionEspecificacion(
        "usuarios", "Usuarios y escenarios",
        "Quién la usa y en qué situaciones concretas."),
    SeccionEspecificacion(
        "pantallas", "Pantallas y flujo",
        "Cada pantalla o vista y cómo se pasa de una a otra.",
        pide_lista=True),
    SeccionEspecificacion(
        "datos", "Datos",
        "Entidades, sus campos y dónde se guardan (memoria, localStorage, archivo o API)."),
    SeccionEspecificacion(
        "funcionalidades", "Funcionalidades",
        "Lo imprescindible (MVP) separado de lo que puede esperar.",
        pide_lista=True),
    SeccionEspecificacion(
        "visual", "Dirección visual",
        "Referencia, tono, densidad, paleta, tipografía y lo que hay que evitar."),
    SeccionEspecificacion(
        "stack", "Stack",
        "Con qué se construye (react, inmersivo, vanilla o python) y por qué."),
    SeccionEspecificacion(
        "criterios", "Criterios de aceptación",
        "Comprobaciones concretas que dicen si la app está terminada.",
        pide_lista=True),
    SeccionEspecificacion(
        "fuera_de_alcance", "Fuera de alcance",
        "Lo que explícitamente no se hace en esta versión."),
)

_POR_CLAVE = {s.clave: s for s in SECCIONES_ESPECIFICACION}
_RE_TITULO_DOC = re.compile(r"^#\s+(?:especificaci[oó]n\s*:\s*)?(.+?)\s*$", re.IGNORECASE)
_RE_SECCION = re.compile(r"^##\s+(?:\d+\s*[.)]\s*)?(.+?)\s*$")
# Formas en que los modelos escriben a veces un título de sección: «### 7. Stack»
# o «**7. Stack**». Solo valen si nombran una sección conocida; si no, son texto.
_RE_SECCION_ALTERNATIVA = re.compile(
    r"^(?:###\s+(?:\d+\s*[.)]\s*)?(.+?)|\*\*(?:\d+\s*[.)]\s*)?([^*]+?)\*\*\s*:?)\s*$")
_RE_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\S")


def _normal(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sin_acentos).strip().lower()


_CLAVE_POR_TITULO = {_normal(s.titulo): s.clave for s in SECCIONES_ESPECIFICACION}


def _clave_de_titulo(titulo: str) -> str:
    """«Stack tecnológico:», «Criterios de aceptación (MVP)» → su clave; "" si no es nuestra."""
    limpio = _normal(re.sub(r"\([^)]*\)|[*:]", " ", titulo))
    if limpio in _CLAVE_POR_TITULO:
        return _CLAVE_POR_TITULO[limpio]
    for conocido, clave in _CLAVE_POR_TITULO.items():
        if limpio.startswith(conocido + " "):
            return clave
    return ""


@dataclass(frozen=True)
class Especificacion:
    """La especificación ya leída. `secciones` va por clave; lo ausente es ""."""

    titulo: str = ""
    secciones: Mapping[str, str] = field(default_factory=dict)
    # Secciones que el contrato no conoce, en el orden en que llegaron.
    extra: Tuple[Tuple[str, str], ...] = ()

    def seccion(self, clave: str) -> str:
        return (self.secciones.get(clave) or "").strip()

    def stack(self) -> str:
        """El stack de su sección ("" si no nombra ninguno conocido).

        Gana la primera mención: «React con Vite; vanilla no basta» es react. Los
        modelos rara vez escriben la palabra exacta, así que valen sus sinónimos.
        """
        texto = _normal(self.seccion("stack"))
        posiciones = [(m.start(), nombre) for nombre, patron in _SINONIMOS_STACK
                      for m in [re.search(patron, texto)] if m]
        return min(posiciones)[1] if posiciones else ""

    def supuestos(self) -> Tuple[str, ...]:
        """Lo decidido sin preguntar: el motivo de la marca, o su línea si no lo trae."""
        encontrados: List[str] = []
        for clave in _POR_CLAVE:
            for linea in self.seccion(clave).splitlines():
                marcas = list(_RE_SUPUESTO.finditer(linea))
                if not marcas:
                    continue
                dentro = [m.group(1).strip() for m in marcas if (m.group(1) or "").strip()]
                if dentro:
                    encontrados.extend(dentro)
                else:
                    resto = _RE_SUPUESTO.sub(" ", linea).replace("**", "").lstrip(" -*+")
                    encontrados.append(" ".join(resto.split()))
        return tuple(encontrados)

    def sin_marcas(self, clave: str) -> str:
        """La sección sin las marcas de supuesto (lo que recibe quien construye)."""
        texto = _RE_SUPUESTO.sub(lambda m: (m.group(1) or "").strip(), self.seccion(clave))
        return "\n".join(" ".join(l.split()) if l.strip() else "" for l in texto.splitlines())

    def con_seccion(self, clave: str, texto: str) -> "Especificacion":
        """Copia con una sección reescrita: el modo guiado la rehace en cada paso."""
        if clave not in _POR_CLAVE:
            raise KeyError(f"sección desconocida: {clave}")
        return replace(self, secciones={**self.secciones, clave: texto.strip()})


def leer_especificacion(markdown: str) -> Especificacion:
    """MD → Especificacion. Tolera numeración, acentos y secciones de más."""
    titulo = ""
    secciones: dict = {}
    extra: List[Tuple[str, str]] = []
    actual: Optional[Tuple[str, str]] = None  # (clave o "", título original)
    lineas: List[str] = []

    def cerrar() -> None:
        if actual is None:
            return
        cuerpo = "\n".join(lineas).strip()
        clave, original = actual
        if clave:
            previo = secciones.get(clave, "")
            secciones[clave] = f"{previo}\n\n{cuerpo}".strip() if previo else cuerpo
        else:
            extra.append((original, cuerpo))

    for linea in (markdown or "").splitlines():
        seccion = _RE_SECCION.match(linea)
        alternativa = None if seccion else _RE_SECCION_ALTERNATIVA.match(linea)
        titulo_alt = (alternativa.group(1) or alternativa.group(2)) if alternativa else ""
        if seccion or _clave_de_titulo(titulo_alt):
            # Un «### Fase 1» o una negrita suelta que no nombra sección son contenido.
            cerrar()
            original = seccion.group(1) if seccion else titulo_alt
            actual, lineas = (_clave_de_titulo(original), original), []
            continue
        if actual is None:
            doc = _RE_TITULO_DOC.match(linea)
            if doc and not titulo:
                titulo = doc.group(1)
            continue
        lineas.append(linea)
    cerrar()
    return Especificacion(titulo=titulo, secciones=secciones, extra=tuple(extra))


def escribir_especificacion(especificacion: Especificacion) -> str:
    """Especificacion → MD, siempre en el mismo orden y con la misma forma.

    Las secciones vacías se escriben igual (con un recordatorio): el MD es
    también la lista de lo que falta, y quien lo lee tiene que verlo.
    """
    partes = [f"# Especificación: {especificacion.titulo or 'Sin título'}"]
    for numero, seccion in enumerate(SECCIONES_ESPECIFICACION, 1):
        cuerpo = especificacion.seccion(seccion.clave) or f"_Pendiente: {seccion.proposito}_"
        partes.append(f"## {numero}. {seccion.titulo}\n\n{cuerpo}")
    for original, cuerpo in especificacion.extra:
        partes.append(f"## {original}\n\n{cuerpo}".rstrip())
    return "\n\n".join(partes) + "\n"


def huecos_especificacion(especificacion: Especificacion) -> Tuple[Tuple[str, str], ...]:
    """Lo que falta para que el Coder pueda empezar: (clave, motivo), en orden.

    Vacía la especificación de huecos, el modo guiado deja de preguntar y el
    modo rápido deja de suponer. Un pendiente escrito por `escribir_especificacion`
    cuenta como vacío.
    """
    faltan: List[Tuple[str, str]] = []
    for seccion in SECCIONES_ESPECIFICACION:
        texto = especificacion.seccion(seccion.clave)
        if not texto or texto.startswith("_Pendiente:"):
            faltan.append((seccion.clave, "vacía"))
        elif seccion.pide_lista and not any(_RE_ITEM.match(l) for l in texto.splitlines()):
            faltan.append((seccion.clave, "necesita una lista"))
        elif seccion.clave == "stack" and not especificacion.stack():
            faltan.append((seccion.clave, f"no nombra un stack conocido ({', '.join(STACKS)})"))
    return tuple(faltan)


# =========================================================================
#  MUNDO INMERSIVO: lo que el coder compone para el motor del kit
# =========================================================================
#
# Una web inmersiva (stack «inmersivo») no se programa: se describe. El coder
# pide al modelo un JSON con esta forma y el motor del kit
# (`especialistas/kit/inmersivo/motor.js`) lo convierte en un mundo 3D recorrido
# con el scroll. Validar aquí, y no en el motor, es lo que permite devolverle al
# modelo sus errores para que los corrija antes de entregar nada.

OBJETOS_INMERSIVOS: Tuple[str, ...] = (
    "nebulosa", "nucleo", "hipercubo", "cristal", "anillos", "terreno", "fotos", "figura", "ninguno")
# Bases de la biblioteca de figuras (kit/figuras/catalogo.json). Los contratos no conocen
# `especialistas`: una prueba verifica que esta lista coincide con el catálogo.
BASES_FIGURA: Tuple[str, ...] = ("planeta", "agujero_negro", "estrella", "nebulosa",
                                  "luna", "bombilla", "arbol", "engranaje",
                                  "cometa", "galaxia", "taza_cafe", "vela", "reloj_arena", "copo_nieve", "flor", "cristal_roca", "brujula", "llave",
                                  "robot", "dron", "telefono", "laptop", "auriculares", "lampara", "silla", "libro", "planta_maceta", "reloj_pared",
                                  "cohete", "globo_terraqueo", "adn_helice", "trofeo", "candado", "telescopio", "corazon", "paraguas", "moneda", "diana",
                                  "mariposa", "nube", "rayo", "volcan", "cerebro", "ojo", "mano", "lupa", "microscopio", "corona",
                                  "portal", "supernova", "estacion_espacial", "camara", "reloj_inteligente", "circuito", "procesador_chip", "servidor", "router_wifi", "bateria",
                                  "impresora_3d", "visor_realidad_virtual", "consola_videojuegos", "teclado_mecanico", "nube_datos", "altavoz", "espejo", "jarron", "caja_regalo", "maleta",
                                  "estanteria", "tetera", "buzon", "cuadro_marco", "montana", "ola_oceano", "hoja", "concha_marina", "coral", "arcoiris",
                                  "gota_agua", "rio", "cascada", "bosque", "desierto_duna", "arrecife", "molecula", "grafico_barras", "pieza_rompecabezas", "medalla")
# Cada objeto tiene formas distintas: el mismo tipo no se ve igual en dos webs.
# La primera es la de por defecto.
VARIANTES: dict = {
    "nebulosa": ("nube", "espiral", "columna", "velo"),
    "nucleo": ("esfera", "anillo", "faceta"),
    "hipercubo": ("teseracto", "estrella", "malla"),
    "cristal": ("racimo", "monolito", "esquirlas"),
    "anillos": ("giroscopio", "orbitas", "espiral"),
    "terreno": ("colinas", "dunas", "picos"),
    "fotos": ("arco", "pila", "constelacion"),
    "figura": BASES_FIGURA,   # la «variante» de una figura es su base
    "ninguno": ("ninguno",),
}
AMBIENTES: Tuple[str, ...] = ("estrellas", "polvo", "niebla", "aurora")
RECORRIDOS: Tuple[str, ...] = ("avance", "descenso", "espiral")
TIPOGRAFIAS: Tuple[str, ...] = ("tecnica", "sobria", "calida")
CARACTERES_SONIDO: Tuple[str, ...] = ("profundo", "luminoso", "calido")
LADOS: Tuple[str, ...] = ("izquierda", "derecha", "centro")
_PALETA_POR_DEFECTO = {
    "fondo": "#010205", "texto": "#dbe6ef", "acento": "#8fdcf2",
    "colores": ["#8fdcf2", "#2b49d6", "#e8736b", "#ffcf8a"],
}
_LARGOS = {"consulta": 60, "titulo": 60, "indice": 40, "texto": 320, "descripcion": 200,
           "ficha_titulo": 30, "breve": 90, "mas": 260, "llamada": 40,
           "pedido": 120}
_RE_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}){1,2}$")
_RE_EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF]")
# Lo que delata un texto hecho por IA (decisión del usuario, 25-11-2026): no se arregla
# solo, se le devuelve al modelo para que escriba algo con contenido.
FRASES_DE_RELLENO: Tuple[str, ...] = (
    "bienvenido a", "bienvenida a", "potencia tu", "lleva tu", "al siguiente nivel",
    "revoluciona", "descubre el poder", "lorem ipsum", "tu aliado perfecto",
    "experiencia única", "sin límites",
)


# Prefijo de los errores que no rompen la web (ver el final de `validar_mundo`).
ESTILO = "estilo: "
_RE_TRAMOYA = re.compile(
    r"\b(?:formularios?|men[uú]s?|scroll|desplaza\w*|mosaicos?|texturas?|"
    r"galer[ií]as?|interactiv\w*|"
    r"la c[aá]mara|esta web|esta p[aá]gina|landing)\b", re.IGNORECASE)


def _hex(valor: Any) -> Optional[str]:
    texto = str(valor or "").strip()
    if not _RE_HEX.match(texto):
        return None
    if len(texto) == 4:
        texto = "#" + "".join(c * 2 for c in texto[1:])
    return texto.lower()


def _luminancia(hex_color: str) -> float:
    def canal(c: int) -> float:
        v = c / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def _mezclar(a: str, b: str, t: float) -> str:
    """El color `a` llevado una fracción `t` hacia `b` (hex a hex)."""
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    # Al menos un paso por canal: si no, un redondeo podría dejar el bucle quieto.
    mezcla = [x + (y - x) * t for x, y in zip(ca, cb)]
    mezcla = [round(m) if round(m) != x or x == y else x + (1 if y > x else -1)
              for m, x, y in zip(mezcla, ca, cb)]
    return "#" + "".join(f"{max(0, min(255, v)):02x}" for v in mezcla)


def contraste(a: str, b: str) -> float:
    """Contraste WCAG entre dos colores hex (1 a 21)."""
    la, lb = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _texto(valor: Any, largo: int) -> str:
    """Una línea limpia y con tope: el modelo a veces se alarga, y cortar es mejor que fallar."""
    limpio = " ".join(str(valor or "").split())
    if len(limpio) <= largo:
        return limpio
    return limpio[:largo].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def validar_mundo(datos: Any) -> Tuple[dict, Tuple[str, ...]]:
    """(mundo normalizado, errores). Sin errores, el mundo está listo para el motor.

    Normaliza lo que no merece una vuelta al modelo (valores por defecto, textos
    largos recortados por palabra, colores #abc → #aabbcc) y devuelve como error
    lo que sí: estructura rota, objetos o tipografías inexistentes, un fondo claro
    (el motor suma luz y en claro se lava), texto ilegible, emojis y frases de relleno.
    """
    errores: List[str] = []
    if not isinstance(datos, dict):
        return {}, ("el mundo debe ser un objeto JSON",)
    mundo: dict = {
        "titulo": _texto(datos.get("titulo"), _LARGOS["titulo"]),
        "descripcion": _texto(datos.get("descripcion"), _LARGOS["descripcion"]),
        "idioma": str(datos.get("idioma") or "es")[:5],
        "tipografia": datos.get("tipografia") or "tecnica",
    }
    if not mundo["titulo"]:
        errores.append("falta «titulo»")
    if mundo["tipografia"] not in TIPOGRAFIAS:
        errores.append(f"«tipografia» debe ser una de {', '.join(TIPOGRAFIAS)}")

    crudo = datos.get("paleta") if isinstance(datos.get("paleta"), dict) else {}
    paleta = {}
    for clave in ("fondo", "texto", "acento"):
        valor = crudo.get(clave)
        paleta[clave] = _hex(valor) if valor is not None else _PALETA_POR_DEFECTO[clave]
        if paleta[clave] is None:
            errores.append(f"«paleta.{clave}» no es un color hex")
            paleta[clave] = _PALETA_POR_DEFECTO[clave]
    colores = [c for c in (_hex(v) for v in (crudo.get("colores") or [])) if c]
    paleta["colores"] = colores[:5] if len(colores) >= 2 else list(_PALETA_POR_DEFECTO["colores"])
    mundo["paleta"] = paleta
    # La paleta se corrige aquí en vez de devolvérsela al modelo: es aritmética, y
    # conserva el tono que eligió (medido el 25-11-2026: un acento café sobre fondo
    # oscuro tumbó una web tres veces seguidas). El mundo suma luz: fondo oscuro.
    if _luminancia(paleta["fondo"]) > 0.06:
        while _luminancia(paleta["fondo"]) > 0.02:   # corregido, de noche de verdad
            paleta["fondo"] = _mezclar(paleta["fondo"], "#000000", 0.2)
    for clave, minimo in (("texto", 7), ("acento", 4.5)):
        while contraste(paleta[clave], paleta["fondo"]) < minimo:
            paleta[clave] = _mezclar(paleta[clave], "#ffffff", 0.15)
    # Los colores de los objetos: que se vean sobre el fondo y que no deslumbren (el
    # bloom convierte un casi blanco en un resplandor; medido el 25-11-2026 con #e5e5e5).
    colores_ok = []
    for c in paleta["colores"]:
        while _luminancia(c) > 0.45:
            c = _mezclar(c, "#000000", 0.12)
        while contraste(c, paleta["fondo"]) < 2.5:
            c = _mezclar(c, "#ffffff", 0.12)
        colores_ok.append(c)
    paleta["colores"] = colores_ok

    for clave, opciones in (("ambiente", AMBIENTES), ("recorrido", RECORRIDOS)):
        valor = datos.get(clave) or opciones[0]
        if valor not in opciones:
            errores.append(f"«{clave}» debe ser uno de {', '.join(opciones)}")
            valor = opciones[0]
        mundo[clave] = valor
    semilla = datos.get("semilla")
    mundo["semilla"] = semilla if isinstance(semilla, int) and 0 <= semilla < 2 ** 31 else 0

    sonido = datos.get("sonido") if isinstance(datos.get("sonido"), dict) else {}
    caracter = sonido.get("caracter") or "profundo"
    if caracter not in CARACTERES_SONIDO:
        errores.append(f"«sonido.caracter» debe ser uno de {', '.join(CARACTERES_SONIDO)}")
        caracter = "profundo"
    mundo["sonido"] = {"caracter": caracter}

    def ficha(valor: Any, donde: str) -> Optional[dict]:
        if valor is None:
            return None
        if not isinstance(valor, dict) or not valor.get("titulo"):
            return None  # una ficha sin título no se muestra: no merece tumbar la web
        return {"titulo": _texto(valor.get("titulo"), _LARGOS["ficha_titulo"]),
                "breve": _texto(valor.get("breve"), _LARGOS["breve"]),
                "mas": _texto(valor.get("mas"), _LARGOS["mas"])}

    estaciones = datos.get("estaciones")
    if not isinstance(estaciones, list) or not 2 <= len(estaciones) <= 7:
        errores.append("«estaciones» debe ser una lista de 2 a 7 estaciones")
        estaciones = estaciones if isinstance(estaciones, list) else []
    mundo["estaciones"] = []
    for i, e in enumerate(estaciones[:7]):
        donde = f"estación {i + 1}"
        if not isinstance(e, dict):
            errores.append(f"{donde}: debe ser un objeto")
            continue
        objeto = e.get("objeto") if isinstance(e.get("objeto"), dict) else {}
        tipo = objeto.get("tipo") or "ninguno"
        if tipo not in OBJETOS_INMERSIVOS:
            errores.append(f"{donde}: el objeto «{tipo}» no existe ({', '.join(OBJETOS_INMERSIVOS)})")
            tipo = "ninguno"
        estacion = {
            "indice": _texto(e.get("indice"), _LARGOS["indice"]),
            "titulo": _texto(e.get("titulo"), _LARGOS["titulo"]),
            "texto": _texto(e.get("texto"), _LARGOS["texto"]),
            "objeto": {"tipo": tipo},
        }
        if tipo == "figura":
            base = objeto.get("base")
            if base not in BASES_FIGURA:
                errores.append(f"{donde}: el objeto «figura» necesita «base» ({', '.join(BASES_FIGURA)})")
                base = BASES_FIGURA[0]
            estacion["objeto"]["base"] = base
            objeto = {**objeto, "variante": base}
            pedido = _texto(objeto.get("pedido"), _LARGOS["pedido"])
            if pedido:
                estacion["objeto"]["pedido"] = pedido
            if isinstance(objeto.get("id"), str) and re.fullmatch(r"[a-z0-9_]{1,30}", objeto["id"]):
                estacion["objeto"]["id"] = objeto["id"]
        variante = objeto.get("variante") or VARIANTES[tipo][0]
        if variante not in VARIANTES[tipo]:
            errores.append(f"{donde}: la variante «{variante}» no existe para «{tipo}» "
                           f"({', '.join(VARIANTES[tipo])})")
            variante = VARIANTES[tipo][0]
        estacion["objeto"]["variante"] = variante
        if not estacion["titulo"]:
            errores.append(f"{donde}: falta «titulo»")
        if e.get("lado") is not None:
            # «centro» pondría el texto encima del objeto: solo vale en la portada,
            # el cierre o una estación sin objeto. Si no, el motor elige el lado.
            extremo = i == 0 or i == len(estaciones[:7]) - 1
            if e["lado"] == "centro" and tipo != "ninguno" and not extremo:
                pass
            elif e["lado"] in LADOS:
                estacion["lado"] = e["lado"]
            else:
                errores.append(f"{donde}: «lado» debe ser {', '.join(LADOS)}")
        f = ficha(objeto.get("ficha"), donde)
        if f:
            estacion["objeto"]["ficha"] = f
        satelites = objeto.get("satelites") or []
        if satelites and tipo != "nucleo":
            errores.append(f"{donde}: solo el «nucleo» tiene satélites")
        elif satelites:
            estacion["objeto"]["satelites"] = [s for s in (
                ficha(s, f"{donde}, satélite {k + 1}") for k, s in enumerate(satelites[:6])) if s]
        fotos = objeto.get("fotos") or []
        if fotos and tipo != "fotos":
            errores.append(f"{donde}: solo el objeto «fotos» lleva fotos")
        elif tipo == "fotos":
            buenas = []
            for k, f in enumerate(fotos[:8] if isinstance(fotos, list) else []):
                if not isinstance(f, dict) or not str(f.get("consulta") or "").strip():
                    errores.append(f"{donde}, foto {k + 1}: necesita «consulta» (palabras en inglés)")
                    continue
                buenas.append({"consulta": _texto(f["consulta"], _LARGOS["consulta"]),
                               "titulo": _texto(f.get("titulo"), _LARGOS["ficha_titulo"]),
                               "breve": _texto(f.get("breve"), _LARGOS["breve"])})
            if len(buenas) < 2:
                errores.append(f"{donde}: el objeto «fotos» necesita de 2 a 8 fotos")
            estacion["objeto"]["fotos"] = buenas
        llamada = e.get("llamada")
        if isinstance(llamada, dict) and llamada.get("texto"):
            estacion["llamada"] = {"texto": _texto(llamada["texto"], _LARGOS["llamada"]),
                                   "enlace": str(llamada.get("enlace") or "#")}
        mundo["estaciones"].append(estacion)

    # El texto que se lee (la descripción para buscadores no se ve): ni emojis,
    # ni relleno, ni notas de diseño. Son errores de ESTILO: se le devuelven al
    # modelo, pero si tras sus intentos solo quedan estos, el trabajo no se tira.
    def textos(m: dict):
        yield "título", m["titulo"]
        for n, e in enumerate(m["estaciones"], 1):
            for campo in ("indice", "titulo", "texto"):
                yield f"estación {n}, {campo}", e[campo]
            fichas = [e["objeto"].get("ficha")] + list(e["objeto"].get("satelites") or [])
            for f in fichas:
                if f:
                    for campo, valor in f.items():
                        yield f"estación {n}, ficha «{f['titulo']}» {campo}", valor
    for donde, texto in textos(mundo):
        if not texto:
            continue
        if _RE_EMOJI.search(texto):
            errores.append(f"{ESTILO}{donde}: tiene emojis; usa palabras")
        relleno = [f for f in FRASES_DE_RELLENO if f in texto.lower()]
        if relleno:
            errores.append(f"{ESTILO}{donde}: frase de relleno ({', '.join(relleno)}); di algo concreto")
        # Notas de diseño coladas como texto, o promesas de lo que la web no tiene
        # (medido el 25-11-2026: «Formulario de baja fricción», «Sin menús»).
        tramoya = sorted({m.group(0).lower() for m in _RE_TRAMOYA.finditer(texto)})
        if tramoya:
            errores.append(f"{ESTILO}{donde}: habla de la web o promete lo que no tiene "
                           f"({', '.join(tramoya)}); escribe para el visitante")

    # Que no sea una fotocopia de otra web (pedido del usuario, 25-11-2026): el núcleo
    # y el teseracto son los símbolos de D.A.R.K., y repetir siempre las formas por
    # defecto hace que todas las webs se parezcan.
    objetos = [e["objeto"] for e in mundo["estaciones"] if e["objeto"]["tipo"] != "ninguno"]
    por_defecto = [o for o in objetos if o["variante"] == VARIANTES[o["tipo"]][0]]
    if len(objetos) >= 3 and len(por_defecto) == len(objetos):
        errores.append(f"{ESTILO}todas las formas son las de por defecto: elige variantes "
                       "que digan algo de esta web")
    simbolos = {(o["tipo"], o["variante"]) for o in objetos}
    if {("nucleo", "esfera"), ("hipercubo", "teseracto")} <= simbolos:
        errores.append(f"{ESTILO}el núcleo esfera y el teseracto juntos son la firma de "
                       "D.A.R.K.: cambia la variante de uno o usa otro objeto")

    estaciones_ok = mundo["estaciones"]
    if estaciones_ok:
        # La portada es el nombre: se corrige aquí, sin gastar una vuelta del modelo.
        if mundo["titulo"]:
            estaciones_ok[0]["titulo"] = mundo["titulo"]
        if len(estaciones_ok) >= 2 and "llamada" not in estaciones_ok[-1]:
            errores.append("la última estación cierra con una «llamada» (texto y enlace)")
    return mundo, tuple(errores)


# =============================================================================
# EL MUNDO DE UNA APP (Fase 3b, docs/plan-coder-v2.md). El coder tampoco programa
# una app de React a mano: compone este JSON (personalidad, navegación, si lleva
# fondo 3D y qué bloques tiene cada pantalla) y lo valida esta función; un motor
# fijo del kit (especialistas/kit/apps/, hecho a mano, no por el modelo) lo
# convierte en la app real. Apartarse del kit es parte del vocabulario del JSON
# (fondo3d: false, otra navegación, otros bloques), no código libre: así una
# especificación concreta puede pedir algo distinto sin arriesgar una app rota.
# =============================================================================

NAVEGACIONES: Tuple[str, ...] = ("lateral", "superior")
BLOQUES_APP: Tuple[str, ...] = (
    "estadisticas", "lista", "formulario", "texto",
    "tabla", "grafico", "progreso", "agenda", "kanban", "panel3d",
)
OBJETOS3D_APP: Tuple[str, ...] = ("cpu", "gpu", "ram")
ACCIONES_APP: Tuple[str, ...] = (
    "crud", "busqueda", "carrito", "checkout", "acceso-local", "mensajes_locales", "enlace",
)
_MAX_SECCIONES_SUPERIOR = 5  # a partir de aquí, Tareas y el coder prefieren barra lateral


def _navegacion_por_defecto(num_secciones: int) -> str:
    return "superior" if num_secciones <= _MAX_SECCIONES_SUPERIOR else "lateral"


TIPOS_CAMPO_APP: Tuple[str, ...] = (
    "texto", "area", "numero", "fecha", "seleccion", "referencia",
)
OPERACIONES_APP: Tuple[str, ...] = ("suma", "conteo", "promedio", "minimo", "maximo")
FORMATOS_APP: Tuple[str, ...] = ("texto", "numero", "moneda", "porcentaje")
DENSIDADES_APP: Tuple[str, ...] = ("compacta", "equilibrada", "amplia")
CABECERAS_APP: Tuple[str, ...] = ("marca", "centro", "division")
FORMAS_APP: Tuple[str, ...] = ("angular", "suave")
_PALETA_APP_POR_DEFECTO = {
    "tecnica": {"fondo": "#07090c", "texto": "#dfe7ee", "acento": "#5ee6ff", "linea": "#1a2129"},
    "sobria": {"fondo": "#f1efe9", "texto": "#1b1d1f", "acento": "#2f4ad0", "linea": "#d2cfc7"},
    "calida": {"fondo": "#f0e7d6", "texto": "#2b2420", "acento": "#c4623a", "linea": "#d8c8b2"},
}


def _slug_app(valor: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _normal(str(valor or ""))).strip("-")


def _numero_app_finito(valor: Any) -> bool:
    return (not isinstance(valor, bool) and isinstance(valor, (int, float))
            and valor == valor and valor not in (float("inf"), float("-inf")))


def _numero_app_entero(valor: Any) -> bool:
    return isinstance(valor, int) or (isinstance(valor, float) and valor.is_integer())


def _numero_app_decimales(valor: Any, decimales: int) -> bool:
    if not _numero_app_finito(valor):
        return False
    return Decimal(str(valor)).normalize().as_tuple().exponent >= -decimales


def _fecha_app_valida(valor: Any) -> bool:
    if not isinstance(valor, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
        return False
    anio, mes, dia = (int(parte) for parte in valor.split("-"))
    if anio < 1 or not 1 <= mes <= 12:
        return False
    dias_mes = (31, 29 if anio % 4 == 0 and (anio % 100 != 0 or anio % 400 == 0) else 28,
                31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    return 1 <= dia <= dias_mes[mes - 1]


def _normal_plan(valor: Any) -> str:
    texto = unicodedata.normalize("NFKD", str(valor)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", texto)


def _numero_plan(valor: str) -> Optional[Decimal]:
    signo = -1 if valor.startswith("-") else 1
    limpio = valor.lstrip("+-")
    if not re.fullmatch(r"\d+(?:[.,]\d+)*", limpio):
        return None
    if "," in limpio and "." in limpio:
        if limpio.rfind(",") > limpio.rfind("."):
            entero, decimal = limpio.rsplit(",", 1)
            if not re.fullmatch(r"\d{1,3}(?:\.\d{3})*", entero):
                return None
            limpio = entero.replace(".", "") + "." + decimal
        else:
            entero, decimal = limpio.rsplit(".", 1)
            if not re.fullmatch(r"\d{1,3}(?:,\d{3})*", entero):
                return None
            limpio = entero.replace(",", "") + "." + decimal
    elif limpio.count(",") + limpio.count(".") > 1:
        separador = "," if "," in limpio else "."
        partes = limpio.split(separador)
        if not 1 <= len(partes[0]) <= 3 or any(len(parte) != 3 for parte in partes[1:]):
            return None
        limpio = "".join(partes)
    elif "," in limpio or "." in limpio:
        entero, decimal = re.split(r"[.,]", limpio)
        if len(decimal) == 3 and 0 < len(entero) <= 3 and entero != "0":
            limpio = entero + decimal
        elif "," in limpio:
            limpio = entero + "." + decimal
    try:
        return signo * Decimal(limpio)
    except InvalidOperation:
        return None


def _booleano_app(datos: Mapping, clave: str, defecto: bool, donde: str,
                  errores: List[str]) -> bool:
    valor = datos.get(clave, defecto)
    if not isinstance(valor, bool):
        errores.append(f"{donde + ': ' if donde else ''}«{clave}» debe ser true o false")
        return defecto
    return valor


def _consta_en_plan(valor: Any, plan_texto: Optional[str], numero: bool = True) -> bool:
    if not plan_texto:
        return True
    if valor is None:
        return True
    if isinstance(valor, bool):
        return False
    plano = unicodedata.normalize("NFKD", plan_texto).encode("ascii", "ignore").decode().lower()
    if isinstance(valor, (int, float)):
        buscado = Decimal(str(valor))
    elif numero and isinstance(valor, str) and re.fullmatch(r"[+-]?\d+(?:[.,]\d+)*", valor.strip()):
        buscado = _numero_plan(valor.strip())
        if buscado is None:
            return False
    else:
        original = str(valor)
        aguja = re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize(
            "NFKD", original).encode("ascii", "ignore").decode().lower()).strip()
        if not aguja:
            return not original.strip() or original.casefold() in plan_texto.casefold()
        palabras = re.sub(r"[^a-z0-9]+", " ", plano).strip()
        return bool(re.search(
            rf"(?<![a-z0-9]){re.escape(aguja)}(?![a-z0-9])", palabras))
    tokens = re.findall(r"(?<![\w.-])[+-]?\d+(?:[.,]\d+)*(?![\w-])", plano)
    return any(_numero_plan(token) == buscado for token in tokens)


_RE_PUNTO_POSTERIOR = re.compile(
    r"^\s*(?:[-*+]|\d+[.)])?\s*(?:\*\*)?\s*(?:despu[eé]s|m[aá]s\s+adelante|futuro|v2|fase\s+2)\s*\*{0,2}\s*:",
    re.IGNORECASE)


def _sin_puntos_posteriores(texto: str) -> str:
    """Quita los puntos «Después: …»: son mejoras futuras, no lo que el MVP debe ejecutar.

    Sin esto, «Después: panel de administración para modificar los servicios» obligaba a la
    app a declarar un CRUD con edición que el MVP no tiene (barbería, 25/12/2026).
    """
    return "\n".join(l for l in texto.splitlines() if not _RE_PUNTO_POSTERIOR.match(l))


def _plan_sin_fuera_de_alcance(plan_texto: Optional[str]) -> Optional[str]:
    if not plan_texto:
        return plan_texto
    especificacion = leer_especificacion(plan_texto)
    if not especificacion.secciones:
        return _sin_puntos_posteriores(plan_texto)
    partes = [especificacion.titulo]
    partes.extend(_sin_puntos_posteriores(especificacion.seccion(seccion.clave))
                  for seccion in SECCIONES_ESPECIFICACION if seccion.clave != "fuera_de_alcance")
    partes.extend(cuerpo for _, cuerpo in especificacion.extra)
    return "\n".join(partes)


def _plan_exige(plan_texto: Optional[str], patron: str) -> bool:
    if not plan_texto:
        return False
    for fragmento in re.split(r"[\n.;]+", plan_texto):
        limpio = re.sub(r"\bno solo\b", "", fragmento, flags=re.IGNORECASE)
        for coincidencia in re.finditer(patron, limpio, re.IGNORECASE):
            antes = limpio[:coincidencia.start()]
            if re.search(r"\b(?:no|ni|sin)\b(?:\s+\w+){0,4}\s*$", antes, re.IGNORECASE):
                continue
            return True
    return False


def _plan_exige_datos(plan_texto: Optional[str]) -> bool:
    return _plan_exige(
        plan_texto,
        r"\b(?:localstorage|persist\w*|guardar|guard\w*|recargar|registrar|a[nñ]adir|"
        r"agregar|editar|eliminar|calcular\w*|totales?|totaliz\w*|evoluci[oó]n|tendencia\w*|saldo)\b")


def _plan_exige_formulario(plan_texto: Optional[str]) -> bool:
    return _plan_exige(
        plan_texto, r"\b(?:registrar|a[nñ]adir|agregar|editar|eliminar|guardar)\b")


def _plan_exige_calculo(plan_texto: Optional[str]) -> bool:
    return _plan_exige(
        plan_texto, r"\b(?:calcular\w*|totales?|totaliz\w*|evoluci[oó]n|tendencia\w*|saldo)\b")


_PATRON_CAPACIDAD_PLAN: Tuple[Tuple[str, str], ...] = (
    ("busqueda", r"\b(?:buscar|buscador|b[uú]squeda|filtrar|filtros?)\b"),
    ("carrito", r"\bcarritos?\b"),
    ("checkout", r"\b(?:checkout|finalizar\s+(?:la\s+)?compra|confirmar\s+(?:la\s+)?compra|"
                 r"hacer\s+(?:la\s+)?compra)\b"),
    ("acceso-local", r"\b(?:acceso(?:\s+(?:de\s+)?|\s*-)usuario|cuenta\s+de\s+usuario|"
                     r"inicio\s+de\s+sesi[oó]n|registro\s+de\s+usuario|acceso\s*-?\s*local)\b"),
    ("contacto", r"\b(?:contacto|formulario\s+de\s+contacto)\b"),
)


#: Lo que convierte una mención en «Fuera de alcance» en una mejora futura de la
#: capacidad, no en la capacidad misma: «filtros avanzados de búsqueda» no quita la
#: búsqueda por nombre del MVP (NovaTech, 30/11/2026), ni «carrito sincronizado entre
#: dispositivos» quita el carrito local.
_RE_MATIZ_FUERA_DE_ALCANCE = re.compile(
    r"\b(?:avanzad\w*|complej\w*|sofisticad\w*|inteligente\w*|sem[aá]ntic\w*|"
    r"por\s+voz|por\s+imagen|por\s+rangos?|rangos?\s+de|ia\b|con\s+ia|"
    r"recomendaci\w*|personalizad\w*|predictiv\w*|autocomplet\w*|"
    r"entre\s+dispositivos|sincroniz\w*|en\s+la\s+nube|servidor|remot\w*|multidispositivo|"
    r"guardad\w*\s+entre|compartid\w*|abandonad\w*|"
    r"pasarela|pago\s+real|cobro\s+real|tarjeta|paypal|stripe|env[ií]o\s+f[ií]sico|"
    r"log[ií]stic\w*|factura\w*|cup[oó]n\w*|descuento\w*|"
    r"oauth|google|facebook|redes\s+sociales|dos\s+factores|2fa|recuperaci[oó]n\s+de\s+"
    r"contrase\w*|correo\s+de\s+verificaci\w*|roles?\s+de\s+administra\w*)\b",
    re.IGNORECASE)


def patron_capacidad(capacidad: str) -> Optional[str]:
    """La expresión con que el contrato reconoce una capacidad en el plan."""
    return dict(_PATRON_CAPACIDAD_PLAN).get(capacidad)


def excluye_capacidad(excluido: Optional[str], capacidad: str) -> bool:
    """¿«Fuera de alcance» deja fuera la capacidad entera, no solo una mejora suya?"""
    patron = patron_capacidad(capacidad)
    if not excluido or not patron:
        return False
    return any(_plan_exige(clausula, patron) and not _RE_MATIZ_FUERA_DE_ALCANCE.search(clausula)
               for clausula in re.split(r"[\n.;]+", excluido))


def validar_coherencia_especificacion(especificacion: Especificacion) -> Tuple[str, ...]:
    """Contradicciones y promesas que el kit React no puede ejecutar."""
    if not isinstance(especificacion, Especificacion):
        return ("la coherencia necesita una especificación leída",)
    incluido = "\n".join(
        _sin_puntos_posteriores(especificacion.seccion(clave)) for clave in (
            "vision", "usuarios", "pantallas", "datos", "funcionalidades", "visual", "stack", "criterios"))
    excluido = especificacion.seccion("fuera_de_alcance")
    errores: List[str] = []
    for capacidad, patron in _PATRON_CAPACIDAD_PLAN[:4]:
        if _plan_exige(incluido, patron) and excluye_capacidad(excluido, capacidad):
            errores.append(
                f"contradicción: el plan pide {capacidad} y también lo pone fuera de alcance")
    persistencia = r"\b(?:localstorage|persist\w*|recargar|guardar\s+(?:los\s+)?datos)\b"
    limite_memoria = re.compile(
        r"\b(?:solo\s+en\s+memoria|datos?\s+(?:viven|quedan|son)\s+(?:solo\s+)?en\s+memoria|"
        r"sin\s+persistencia)\b", re.IGNORECASE)
    sesion = re.compile(r"\b(?:sesi[oó]n|credenciales|contrase[nñ]as?)\b", re.IGNORECASE)
    solo_memoria = any(
        limite_memoria.search(clausula) and not sesion.search(clausula)
        for clausula in re.split(r"[.;\n]+", incluido)
    )
    if _plan_exige(incluido, persistencia) and solo_memoria:
        errores.append("contradicción: el plan promete persistencia y también dice que los datos "
                       "viven solo en memoria")
    if _plan_exige(incluido, r"\b(?:pago\s+real|pasarela\s+de\s+pago|cobro\s+real)\b"):
        errores.append("el kit no ejecuta pago real: usa un checkout local sin cobro ni pasarela")
    if _plan_exige(incluido, r"\b(?:autenticaci[oó]n\s+segura|seguridad\s+multiusuario|"
                              r"multiusuario\s+seguro)\b"):
        errores.append("el kit no ofrece autenticación segura multiusuario: usa acceso local "
                       "en este navegador")
    if _plan_exige(incluido, r"\b(?:env[ií]o\s+real|enviar\s+(?:el\s+)?mensaje\s+por\s+correo)\b"):
        errores.append("el kit no envía mensajes: usa mensajes locales con aviso de que no se envía")
    return tuple(errores)


_PATRON_SELECCION_3D = (r"\b(?:3d|flot\w*|animaci[oó]n\w*)\b[^.;\n]{0,120}\bseleccion\w*\b|"
                        r"\bseleccion\w*\b[^.;\n]{0,120}\b(?:3d|flot\w*|animaci[oó]n\w*)\b")


#: Estados de un pedido con `estados`: los gestiona el kit (ver `ESTADOS_PEDIDO` en datos.ts).
ESTADOS_PEDIDO_APP: Tuple[str, ...] = ("Pendiente de pago", "Pagado", "Enviado", "Cancelado")
_PATRON_ADMIN = r"\b(?:administrador\w*|administraci[oó]n|admin)\b"
_PATRON_ESTADOS_PEDIDO = (r"\bestados?\s+(?:de(?:l)?\s+(?:los\s+)?)?pedidos?\b|"
                          r"\bpendiente\s+de\s+pago\b")

#: El plan pide que los datos y las cuentas vivan en el servidor local de la app.
_PATRON_SERVIDOR = (r"\b(?:servidor(?:\s+local)?|base\s+de\s+datos|sqlite|backend)\b")


def capacidades_pedidas(plan_texto: Optional[str]) -> frozenset:
    """Las conductas que el plan (sin «Fuera de alcance») exige: la misma vara que
    `validar_cobertura_app` y el cálculo de `validar_app`, para quien completa el JSON."""
    plan = _plan_sin_fuera_de_alcance(plan_texto)
    pedidas = {capacidad for capacidad, patron in _PATRON_CAPACIDAD_PLAN
               if _plan_exige(plan, patron)}
    if _plan_exige_calculo(plan):
        pedidas.add("calculo")
    if _plan_exige(plan, r"\b(?:editar|modificar)\b"):
        pedidas.add("editar")
    if _plan_exige(plan, r"\b(?:eliminar|borrar)\b"):
        pedidas.add("eliminar")
    if _plan_exige(plan, _PATRON_SELECCION_3D):
        pedidas.add("seleccion3d")
    if _plan_exige(plan, _PATRON_SERVIDOR):
        pedidas.add("servidor")
    if _plan_exige(plan, _PATRON_ADMIN):
        pedidas.add("admin")
    if _plan_exige(plan, _PATRON_ESTADOS_PEDIDO):
        pedidas.add("estados_pedido")
    return frozenset(pedidas)


def validar_cobertura_app(app: Mapping[str, Any], plan_texto: Optional[str]) -> Tuple[str, ...]:
    """El JSON debe declarar todas las conductas que el MVP aprobado pide."""
    plan = _plan_sin_fuera_de_alcance(plan_texto)
    acciones = app.get("acciones") if isinstance(app, Mapping) else None
    acciones = acciones if isinstance(acciones, list) else []
    por_tipo = {a.get("tipo") for a in acciones if isinstance(a, dict)}
    errores: List[str] = []
    for capacidad, patron in _PATRON_CAPACIDAD_PLAN:
        if not _plan_exige(plan, patron):
            continue
        if capacidad == "contacto":
            cubierta = any(t in por_tipo for t in ("mensajes_locales", "enlace"))
        else:
            cubierta = capacidad in por_tipo
        if not cubierta:
            errores.append(f"el plan pide {capacidad}: declara una acción «{capacidad}»")
    cruds = [a for a in acciones if isinstance(a, dict) and a.get("tipo") == "crud"]
    if (_plan_exige(plan, r"\b(?:editar|modificar)\b")
            and not any(crud.get("permitir_editar") is True for crud in cruds)):
        errores.append("el plan pide editar o modificar datos: declara una acción «crud» "
                       "con «permitir_editar»: true")
    if (_plan_exige(plan, r"\b(?:eliminar|borrar)\b")
            and not any(crud.get("permitir_eliminar") is True for crud in cruds)):
        errores.append("el plan pide eliminar datos: declara una acción «crud» "
                       "con «permitir_eliminar»: true")

    objetos = app.get("objetos3d") if isinstance(app, Mapping) else None
    objetos = objetos if isinstance(objetos, list) else []
    por_tipo_objeto: dict = {}
    for objeto in objetos:
        if isinstance(objeto, dict) and objeto.get("tipo") in OBJETOS3D_APP:
            por_tipo_objeto.setdefault(objeto["tipo"], []).append(objeto)
    patrones_objeto = {"cpu": r"\bcpu\b", "gpu": r"\bgpu\b", "ram": r"\brams?\b"}
    tipos_pedidos = [tipo for tipo, patron in patrones_objeto.items() if _plan_exige(plan, patron)]
    exige_seleccion = _plan_exige(plan, _PATRON_SELECCION_3D)
    for tipo in tipos_pedidos:
        if not por_tipo_objeto.get(tipo):
            errores.append(f"el plan pide objeto 3D {tipo}: declara «objetos3d» con tipo «{tipo}»")
        if exige_seleccion and not any(objeto.get("seleccionable") is True
                                      for objeto in por_tipo_objeto.get(tipo, [])):
            errores.append(f"el plan pide selección 3D: el objeto 3D {tipo} necesita "
                           "«seleccionable»: true")
    if exige_seleccion and not tipos_pedidos and not any(
            objeto.get("seleccionable") is True for objeto in objetos if isinstance(objeto, dict)):
        errores.append("el plan pide selección 3D: declara un objeto con «seleccionable»: true")

    panel_objeto = (r"\bpanel\b[^.;\n]{0,100}\b(?:cpu|gpu|rams?|hardware|objeto\s+3d)\b|"
                    r"\b(?:cpu|gpu|rams?|hardware|objeto\s+3d)\b[^.;\n]{0,100}\bpanel\b")
    if _plan_exige(plan, panel_objeto):
        objetos_por_id = {objeto.get("id"): objeto for objeto in objetos if isinstance(objeto, dict)}
        paneles = [bloque for seccion in app.get("secciones", [])
                   for bloque in seccion.get("bloques", [])
                   if isinstance(bloque, dict) and bloque.get("tipo") == "panel3d"]
        exige_cpu = _plan_exige(plan, r"\bpanel\b[^.;\n]{0,100}\bcpu\b")
        cubierto = any(objetos_por_id.get(panel.get("objeto"), {}).get("tipo") == "cpu"
                       for panel in paneles) if exige_cpu else bool(paneles)
        if not cubierto:
            errores.append("el plan pide panel3d: integra el panel en un bloque «panel3d» "
                           "referenciado por el objeto 3D pedido")
    return tuple(errores)


def _validar_objetos3d_app(datos: Any, fondo3d: bool, errores: List[str]) -> List[dict]:
    if datos is None:
        return []
    if not isinstance(datos, list) or len(datos) > 8:
        errores.append("«objetos3d» debe ser una lista de hasta 8 objetos")
        return []
    objetos: List[dict] = []
    ids = set()
    for indice, crudo in enumerate(datos, 1):
        donde = f"objeto 3D {indice}"
        if not isinstance(crudo, dict):
            errores.append(f"{donde}: debe ser un objeto")
            continue
        identificador = crudo.get("id")
        if not isinstance(identificador, str) or not identificador:
            errores.append(f"{donde}: necesita «id»")
            continue
        slug = _slug_app(identificador)
        if identificador != slug or not slug or slug in ids:
            errores.append(f"{donde}: «id» debe ser un slug único en minúsculas")
            continue
        tipo = crudo.get("tipo")
        if tipo not in OBJETOS3D_APP:
            errores.append(f"{donde}: «tipo» debe ser uno de {', '.join(OBJETOS3D_APP)}")
            continue
        posicion = crudo.get("posicion")
        if (not isinstance(posicion, list) or len(posicion) != 3
                or any(not _numero_app_finito(valor) for valor in posicion)):
            errores.append(f"{donde}: «posicion» necesita tres números finitos")
            continue
        if not (-8 <= posicion[0] <= 8 and -8 <= posicion[1] <= 8
                and -12 <= posicion[2] <= -1):
            errores.append(f"{donde}: «posicion» está fuera del rango seguro")
            continue
        escala = crudo.get("escala", 1)
        if not _numero_app_finito(escala) or not 0.25 <= escala <= 2.5:
            errores.append(f"{donde}: «escala» debe estar entre 0.25 y 2.5")
            continue
        seleccionable = crudo.get("seleccionable", True)
        if not isinstance(seleccionable, bool):
            errores.append(f"{donde}: «seleccionable» debe ser un booleano (true o false)")
            seleccionable = True
        normal = {"id": slug, "tipo": tipo, "posicion": list(posicion), "escala": escala,
                  "seleccionable": seleccionable}
        ids.add(slug)
        objetos.append(normal)
    if objetos and not fondo3d:
        errores.append("«objetos3d» necesita «fondo3d»: true")
    return objetos


def _validar_paneles3d_app(app: dict, errores: List[str]) -> None:
    objetos = {objeto["id"]: objeto for objeto in app["objetos3d"]}
    acciones = {accion["id"]: accion for accion in app["acciones"]}
    objetos_con_panel = set()
    acciones_integradas = set()
    for seccion in app["secciones"]:
        for bloque in seccion["bloques"]:
            if bloque["tipo"] != "panel3d":
                continue
            donde = f"sección «{seccion['id']}», panel3d"
            oid = bloque["objeto"]
            objeto = objetos.get(oid)
            if objeto is None:
                errores.append(f"{donde}: el objeto «{oid}» no existe")
            elif not objeto["seleccionable"]:
                errores.append(f"{donde}: el objeto «{oid}» debe ser «seleccionable»: true")
            if oid in objetos_con_panel:
                errores.append(f"{donde}: el objeto «{oid}» ya tiene otro panel3d")
            objetos_con_panel.add(oid)
            aid = bloque["accion"]
            accion = acciones.get(aid)
            if accion is None:
                errores.append(f"{donde}: la acción «{aid}» no existe")
                continue
            if accion["tipo"] != "acceso-local":
                errores.append(f"{donde}: la acción «{aid}» debe ser de tipo «acceso-local»")
            if accion["pantalla"] != seccion["id"]:
                errores.append(f"{donde}: la acción «{aid}» debe estar en la misma pantalla")
            if aid in acciones_integradas:
                errores.append(f"{donde}: la acción «{aid}» ya está integrada dos veces")
            acciones_integradas.add(aid)


def _validar_direccion_visual(datos: Any, personalidad: str) -> Tuple[dict, List[str]]:
    errores: List[str] = []
    defecto = _PALETA_APP_POR_DEFECTO.get(personalidad, _PALETA_APP_POR_DEFECTO["tecnica"])
    crudo = datos if isinstance(datos, dict) else {}
    if datos is not None and not isinstance(datos, dict):
        errores.append("«direccion_visual» debe ser un objeto")
    direccion = {
        "densidad": crudo.get("densidad") or "equilibrada",
        "cabecera": crudo.get("cabecera") or "division",
        "forma": crudo.get("forma") or ("angular" if personalidad == "tecnica" else "suave"),
    }
    for clave, opciones in (("densidad", DENSIDADES_APP), ("cabecera", CABECERAS_APP),
                            ("forma", FORMAS_APP)):
        if direccion[clave] not in opciones:
            errores.append(f"«direccion_visual.{clave}» debe ser una de {', '.join(opciones)}")
            direccion[clave] = "equilibrada" if clave == "densidad" else (
                "division" if clave == "cabecera" else "suave")
    paleta_cruda = crudo.get("paleta") if isinstance(crudo.get("paleta"), dict) else {}
    paleta = {}
    for clave in ("fondo", "texto", "acento", "linea"):
        valor = paleta_cruda.get(clave)
        paleta[clave] = _hex(valor) if valor is not None else defecto[clave]
        if paleta[clave] is None:
            errores.append(f"«direccion_visual.paleta.{clave}» no es un color hex")
            paleta[clave] = defecto[clave]
    destino = "#ffffff" if _luminancia(paleta["fondo"]) < 0.4 else "#000000"
    for clave, minimo in (("texto", 7), ("acento", 4.5), ("linea", 1.4)):
        for _ in range(30):
            if contraste(paleta[clave], paleta["fondo"]) >= minimo:
                break
            paleta[clave] = _mezclar(paleta[clave], destino, 0.12)
    paleta["muted"] = _mezclar(paleta["texto"], paleta["fondo"], 0.45)
    for _ in range(30):
        if contraste(paleta["muted"], paleta["fondo"]) >= 4.5:
            break
        paleta["muted"] = _mezclar(paleta["muted"], paleta["texto"], 0.15)
    paleta["negativo"] = "#b4432f" if destino == "#000000" else "#ff8a7a"
    for _ in range(30):
        if contraste(paleta["negativo"], paleta["fondo"]) >= 4.5:
            break
        paleta["negativo"] = _mezclar(paleta["negativo"], destino, 0.12)
    paleta["acento_fg"] = "#000000" if contraste("#000000", paleta["acento"]) >= contraste(
        "#ffffff", paleta["acento"]) else "#ffffff"
    direccion["paleta"] = paleta
    return direccion, errores


def _validar_modelos_app(datos: Any, plan_texto: Optional[str]) -> Tuple[dict, List[str]]:
    errores: List[str] = []
    if datos is None:
        return {}, errores
    if not isinstance(datos, list) or not 1 <= len(datos) <= 8:
        return {}, ["«modelos» debe ser una lista de 1 a 8 modelos"]
    modelos: dict = {}
    for indice, crudo in enumerate(datos[:8], 1):
        donde = f"modelo {indice}"
        if not isinstance(crudo, dict) or not crudo.get("id") or not crudo.get("titulo"):
            errores.append(f"{donde}: necesita «id» y «titulo»")
            continue
        identificador = _slug_app(crudo["id"])
        if str(crudo["id"]) != identificador or not identificador or identificador in modelos:
            errores.append(f"{donde}: «id» debe ser un slug único en minúsculas")
            continue
        campos_crudos = crudo.get("campos")
        if not isinstance(campos_crudos, list) or not 1 <= len(campos_crudos) <= 8:
            errores.append(f"{donde}: «campos» debe tener de 1 a 8 elementos")
            continue
        campos, ids = [], set()
        for j, campo in enumerate(campos_crudos[:8], 1):
            dc = f"{donde}, campo {j}"
            if not isinstance(campo, dict) or not campo.get("id") or not campo.get("etiqueta"):
                errores.append(f"{dc}: necesita «id» y «etiqueta»")
                continue
            cid = _slug_app(campo["id"])
            if str(campo["id"]) != cid or not cid or cid in ids:
                errores.append(f"{dc}: «id» debe ser un slug único en minúsculas")
                continue
            tipo = campo.get("tipo") or "texto"
            if tipo not in TIPOS_CAMPO_APP:
                errores.append(f"{dc}: «tipo» debe ser uno de {', '.join(TIPOS_CAMPO_APP)}")
                tipo = "texto"
            normal = {"id": cid, "etiqueta": _texto(campo["etiqueta"], _LARGOS["ficha_titulo"]),
                      "tipo": tipo,
                      "obligatorio": _booleano_app(campo, "obligatorio", False, dc, errores)}
            if tipo == "referencia":
                modelo_referido = campo.get("modelo")
                if (not isinstance(modelo_referido, str) or not modelo_referido
                        or modelo_referido != _slug_app(modelo_referido)):
                    errores.append(f"{dc}: una referencia necesita «modelo» con un slug válido")
                    continue
                normal["modelo"] = modelo_referido
            if tipo != "numero" and any(clave in campo for clave in ("entero", "decimales", "min", "max")):
                errores.append(f"{dc}: «entero», «decimales», «min» y «max» solo valen para números")
            if tipo == "numero":
                if "entero" in campo:
                    normal["entero"] = _booleano_app(campo, "entero", False, dc, errores)
                if "decimales" in campo:
                    decimales = campo["decimales"]
                    if isinstance(decimales, bool) or not isinstance(decimales, int) or not 0 <= decimales <= 6:
                        errores.append(f"{dc}: «decimales» debe ser un entero de 0 a 6")
                    else:
                        normal["decimales"] = decimales
                for limite in ("min", "max"):
                    if limite in campo:
                        valor = campo[limite]
                        if not _numero_app_finito(valor):
                            errores.append(f"{dc}: «{limite}» debe ser un número finito")
                        else:
                            normal[limite] = valor
                if "min" in normal and "max" in normal and normal["min"] > normal["max"]:
                    errores.append(f"{dc}: «min» no puede superar «max»")
            if tipo == "seleccion":
                opciones = campo.get("opciones")
                if (not isinstance(opciones, list) or not 2 <= len(opciones) <= 8
                        or any(not isinstance(o, str) or not o.strip() for o in opciones)
                        or len({o.strip() for o in opciones}) != len(opciones)):
                    errores.append(f"{dc}: «seleccion» necesita de 2 a 8 opciones únicas")
                    continue
                normal["opciones"] = [_texto(o, 40) for o in opciones]
            ids.add(cid)
            campos.append(normal)
        if not campos:
            continue
        registros_crudos = crudo.get("registros", [])
        if not isinstance(registros_crudos, list) or len(registros_crudos) > 100:
            errores.append(f"{donde}: «registros» debe tener de 0 a 100 elementos")
            registros_crudos = []
        campos_por_id = {c["id"]: c for c in campos}
        registros = []
        for k, registro in enumerate(registros_crudos, 1):
            dr = f"{donde}, registro {k}"
            if not isinstance(registro, dict) or registro.get("origen") != "plan":
                errores.append(f"{dr}: necesita «origen»: \"plan\"")
                continue
            valores = registro.get("valores")
            if not isinstance(valores, dict) or set(valores) != set(campos_por_id):
                errores.append(f"{dr}: «valores» debe tener exactamente los campos del modelo")
                continue
            normales, valido = {}, True
            for cid, valor in valores.items():
                campo = campos_por_id[cid]
                if campo["tipo"] in ("texto", "area", "seleccion"):
                    if not isinstance(valor, str):
                        errores.append(f"{dr}, {cid}: debe ser texto")
                        valido = False
                        break
                    if campo["obligatorio"] and not valor.strip():
                        errores.append(f"{dr}, {cid}: es obligatorio")
                        valido = False
                        break
                    if campo["tipo"] == "seleccion" and valor not in campo["opciones"]:
                        errores.append(f"{dr}, {cid}: debe ser una opción declarada")
                        valido = False
                        break
                    normales[cid] = _texto(valor, 160)
                elif campo["tipo"] == "numero":
                    if not _numero_app_finito(valor):
                        errores.append(f"{dr}, {cid}: debe ser un número finito")
                        valido = False
                        break
                    if campo.get("entero") and not _numero_app_entero(valor):
                        errores.append(f"{dr}, {cid}: debe ser un número entero")
                        valido = False
                        break
                    if "decimales" in campo and not _numero_app_decimales(valor, campo["decimales"]):
                        errores.append(f"{dr}, {cid}: supera la precisión decimal del campo")
                        valido = False
                        break
                    if (("min" in campo and valor < campo["min"])
                            or ("max" in campo and valor > campo["max"])):
                        errores.append(f"{dr}, {cid}: está fuera de los límites del campo")
                        valido = False
                        break
                    normales[cid] = valor
                elif campo["tipo"] == "referencia":
                    if not isinstance(valor, str) or not valor.strip():
                        errores.append(f"{dr}, {cid}: una referencia debe contener un id de registro")
                        valido = False
                        break
                    normales[cid] = valor
                elif not _fecha_app_valida(valor):
                    errores.append(f"{dr}, {cid}: debe ser una fecha real AAAA-MM-DD")
                    valido = False
                    break
                else:
                    normales[cid] = valor
                if (campo["tipo"] != "referencia"
                        and not _consta_en_plan(valor, plan_texto, numero=campo["tipo"] == "numero")):
                    errores.append(f"{dr}, {cid}: el dato no consta en el plan aprobado")
                    valido = False
                    break
            if valido:
                registros.append({"origen": "plan", "valores": normales})
        modelos[identificador] = {"id": identificador,
                                  "titulo": _texto(crudo["titulo"], _LARGOS["ficha_titulo"]),
                                  "campos": campos, "registros": registros}
    for modelo in modelos.values():
        for campo in modelo["campos"]:
            if campo["tipo"] != "referencia":
                continue
            referido = modelos.get(campo["modelo"])
            if referido is None:
                errores.append(f"modelo «{modelo['id']}», campo «{campo['id']}»: la referencia "
                               f"al modelo «{campo['modelo']}» no existe")
                continue
            ids_referidos = {f"inicial-{referido['id']}-{indice + 1}"
                             for indice in range(len(referido["registros"]))}
            for indice, registro in enumerate(modelo["registros"], 1):
                valor = registro["valores"][campo["id"]]
                if valor not in ids_referidos:
                    errores.append(
                        f"modelo «{modelo['id']}», registro {indice}, campo «{campo['id']}»: "
                        f"la referencia «{valor}» no existe en el modelo «{referido['id']}»")
    return modelos, errores


def _validar_acciones_app(datos: Any, app: dict, modelos: dict, plan_texto: Optional[str],
                          errores: List[str]) -> List[dict]:
    if datos is None:
        return []
    if not isinstance(datos, list) or len(datos) > 16:
        errores.append("«acciones» debe ser una lista de hasta 16 acciones")
        return []
    pantallas = {seccion["id"] for seccion in app["secciones"]}
    bases: List[Tuple[dict, dict]] = []
    por_id: dict = {}
    crudos_por_id: dict = {}
    for indice, cruda in enumerate(datos[:16], 1):
        donde = f"acción {indice}"
        if not isinstance(cruda, dict):
            errores.append(f"{donde}: debe ser un objeto")
            continue
        identificador = cruda.get("id")
        tipo = cruda.get("tipo")
        pantalla = cruda.get("pantalla")
        if not isinstance(identificador, str) or not identificador:
            errores.append(f"{donde}: necesita «id»")
            continue
        if identificador != _slug_app(identificador) or identificador in por_id:
            errores.append(f"{donde}: «id» debe ser un slug único en minúsculas")
            continue
        if tipo not in ACCIONES_APP:
            errores.append(f"{donde}: «tipo» debe ser uno de {', '.join(ACCIONES_APP)}")
            continue
        if pantalla not in pantallas:
            errores.append(f"{donde}: la pantalla «{pantalla}» no existe")
            continue
        normal = {"id": identificador, "tipo": tipo, "pantalla": pantalla}
        por_id[identificador] = normal
        crudos_por_id[identificador] = cruda
        bases.append((cruda, normal))

    def modelo_de(cruda: dict, donde: str) -> Optional[str]:
        mid = cruda.get("modelo")
        if mid not in modelos:
            errores.append(f"{donde}: el modelo «{mid}» no existe")
            return None
        return mid

    def campo_de(mid: str, cid: Any, donde: str, tipos: Tuple[str, ...] = ()) -> Optional[dict]:
        campos = {campo["id"]: campo for campo in modelos[mid]["campos"]}
        if not isinstance(cid, str) or cid not in campos:
            errores.append(f"{donde}: el campo «{cid}» no existe en el modelo «{mid}»")
            return None
        campo = campos[cid]
        if tipos and campo["tipo"] not in tipos:
            errores.append(f"{donde}: el campo «{cid}» debe ser de tipo {', '.join(tipos)}")
            return None
        return campo

    def campos_de(cruda: dict, mid: str, donde: str, requeridos: bool = True,
                  exigir_obligatorios: bool = True) -> Optional[List[str]]:
        valores = cruda.get("campos")
        if valores is None and not requeridos:
            return [campo["id"] for campo in modelos[mid]["campos"]]
        if (not isinstance(valores, list) or not valores
                or any(not isinstance(cid, str) for cid in valores)
                or len(set(valores)) != len(valores)):
            errores.append(f"{donde}: «campos» debe ser una lista de ids únicos del modelo")
            return None
        for cid in valores:
            campo_de(mid, cid, donde)
        obligatorios = {campo["id"] for campo in modelos[mid]["campos"] if campo["obligatorio"]}
        faltantes = obligatorios.difference(valores) if exigir_obligatorios else set()
        if faltantes:
            errores.append(f"{donde}: omite campos obligatorios: {', '.join(sorted(faltantes))}")
            return None
        return valores

    acciones: List[dict] = []
    for cruda, normal in bases:
        donde = f"acción «{normal['id']}»"
        tipo = normal["tipo"]
        if tipo != "enlace" and not app["persistencia"]:
            errores.append(f"{donde}: esta acción necesita un modelo persistente")
            continue
        if tipo == "enlace":
            texto = _texto(cruda.get("texto"), _LARGOS["ficha_titulo"])
            url = cruda.get("url")
            if not texto:
                errores.append(f"{donde}: necesita «texto»")
            if cruda.get("origen") != "plan":
                errores.append(f"{donde}: el enlace necesita «origen»: \"plan\"")
            if (not isinstance(url, str) or not url or len(url) > 2048
                    or re.search(r"[\s\x00-\x1f\x7f]", url)
                    or not re.match(r"^(?:https?://|mailto:|tel:|/|#)", url, re.IGNORECASE)):
                errores.append(f"{donde}: «url» no es segura; solo se permiten http, https, mailto, "
                               "tel o enlaces internos")
            else:
                normal["url"] = url
            if texto and not _consta_en_plan(texto, plan_texto):
                errores.append(f"{donde}: el texto {texto!r} no consta en el plan aprobado")
            normal["texto"] = texto
            normal["origen"] = "plan"
            acciones.append(normal)
            continue

        mid = modelo_de(cruda, donde)
        if mid is None:
            continue
        normal["modelo"] = mid
        if tipo in ("crud", "busqueda", "carrito"):
            titulo = campo_de(mid, cruda.get("campo_titulo"), donde, ("texto", "area"))
            if titulo is None:
                continue
            normal["campo_titulo"] = titulo["id"]
        if tipo in ("crud", "busqueda", "acceso-local", "mensajes_locales"):
            campos = campos_de(cruda, mid, donde, requeridos=tipo != "acceso-local",
                                exigir_obligatorios=tipo != "busqueda")
            if campos is None:
                continue
            normal["campos"] = campos
        if tipo == "crud":
            normal["permitir_editar"] = _booleano_app(cruda, "permitir_editar", False, donde, errores)
            normal["permitir_eliminar"] = _booleano_app(cruda, "permitir_eliminar", False, donde, errores)
            if "solo_admin" in cruda:
                normal["solo_admin"] = _booleano_app(cruda, "solo_admin", False, donde, errores)
                if normal["solo_admin"] and not (app.get("servidor") or {}).get("admin"):
                    errores.append(f"{donde}: «solo_admin» necesita «servidor»: {{\"admin\": "
                                   "\"primer_usuario\"}")
                    continue
        elif tipo == "busqueda":
            if cruda.get("campo_detalle") is not None:
                detalle = campo_de(mid, cruda["campo_detalle"], donde,
                                   ("texto", "area", "fecha", "numero"))
                if detalle is None:
                    continue
                normal["campo_detalle"] = detalle["id"]
        elif tipo == "carrito":
            precio = campo_de(mid, cruda.get("campo_precio"), donde, ("numero",))
            if precio is None:
                continue
            normal["campo_precio"] = precio["id"]
            if cruda.get("campo_stock") is not None:
                stock = campo_de(mid, cruda["campo_stock"], donde, ("numero",))
                if stock is None:
                    continue
                if not stock.get("entero"):
                    errores.append(f"{donde}: «campo_stock» debe ser numérico y entero")
                    continue
                normal["campo_stock"] = stock["id"]
        elif tipo == "checkout":
            carrito_id = cruda.get("carrito")
            carrito = por_id.get(carrito_id)
            if not isinstance(carrito, dict) or carrito.get("tipo") != "carrito":
                errores.append(f"{donde}: el carrito «{carrito_id}» no existe")
                continue
            normal["carrito"] = carrito_id
            lineas_id = cruda.get("modelo_lineas")
            if lineas_id not in modelos or lineas_id == mid:
                errores.append(f"{donde}: el modelo de líneas «{lineas_id}» no existe o es el pedido")
                continue
            normal["modelo_lineas"] = lineas_id
            total = campo_de(mid, cruda.get("campo_total"), f"{donde}, «campo_total»", ("numero",))
            fecha = campo_de(mid, cruda.get("campo_fecha"), f"{donde}, «campo_fecha»", ("fecha",))
            if total is None or fecha is None:
                continue
            normal["campo_total"] = total["id"]
            normal["campo_fecha"] = fecha["id"]
            mapping = cruda.get("campos_linea")
            requeridas = {"producto", "pedido", "cantidad", "precio"}
            if (not isinstance(mapping, dict) or not requeridas.issubset(mapping)
                    or set(mapping).difference(requeridas | {"subtotal"})):
                errores.append(f"{donde}: «campos_linea» necesita producto, pedido, cantidad y precio; "
                               "subtotal es opcional")
                continue
            producto = campo_de(lineas_id, mapping["producto"], donde, ("referencia",))
            pedido = campo_de(lineas_id, mapping["pedido"], donde, ("referencia",))
            cantidad = campo_de(lineas_id, mapping["cantidad"], donde, ("numero",))
            precio_linea = campo_de(lineas_id, mapping["precio"], donde, ("numero",))
            if any(campo is None for campo in (producto, pedido, cantidad, precio_linea)):
                continue
            if producto["modelo"] != crudos_por_id[carrito_id].get("modelo") or pedido["modelo"] != mid:
                errores.append(f"{donde}: las referencias de línea deben apuntar al producto y al pedido")
                continue
            if not cantidad.get("entero"):
                errores.append(f"{donde}: la cantidad de línea debe ser entera")
                continue
            normal["campos_linea"] = {clave: mapping[clave] for clave in requeridas}
            if "subtotal" in mapping:
                subtotal = campo_de(lineas_id, mapping["subtotal"], donde, ("numero",))
                if subtotal is None:
                    continue
                normal["campos_linea"]["subtotal"] = subtotal["id"]
            derivados_pedido = {total["id"], fecha["id"]}
            if cruda.get("estados") is True:
                if not (app.get("servidor") or {}).get("activo"):
                    errores.append(f"{donde}: «estados» necesita «servidor» activo")
                    continue
                estado = campo_de(mid, cruda.get("campo_estado"), f"{donde}, «campo_estado»", ("seleccion",))
                cliente = campo_de(mid, cruda.get("campo_cliente"), f"{donde}, «campo_cliente»", ("texto",))
                if estado is None or cliente is None:
                    continue
                if not set(ESTADOS_PEDIDO_APP).issubset(estado.get("opciones") or []):
                    errores.append(f"{donde}: «campo_estado» necesita las opciones "
                                   f"{', '.join(ESTADOS_PEDIDO_APP)}")
                    continue
                normal.update(estados=True, campo_estado=estado["id"], campo_cliente=cliente["id"])
                derivados_pedido |= {estado["id"], cliente["id"]}
            obligatorios_pedido = {campo["id"] for campo in modelos[mid]["campos"] if campo["obligatorio"]}
            if not obligatorios_pedido.issubset(derivados_pedido):
                errores.append(f"{donde}: el pedido tiene campos obligatorios que el checkout no deriva")
                continue
            derivados = set(normal["campos_linea"].values())
            obligatorios_linea = {campo["id"] for campo in modelos[lineas_id]["campos"]
                                  if campo["obligatorio"]}
            if not obligatorios_linea.issubset(derivados):
                errores.append(f"{donde}: las líneas tienen campos obligatorios que el checkout no deriva")
                continue
        elif tipo == "acceso-local":
            usuario = campo_de(mid, cruda.get("campo_usuario"), donde, ("texto",))
            if usuario is None:
                continue
            normal["campo_usuario"] = usuario["id"]
            if any(re.search(r"(?:contrase[nñ]a|password|clave)", cid, re.IGNORECASE)
                   for cid in normal["campos"]):
                errores.append(f"{donde}: la contraseña no se declara como campo del modelo")
                continue
        elif tipo == "mensajes_locales":
            boton = _texto(cruda.get("boton_abrir"), _LARGOS["ficha_titulo"]) or "Guardar mensaje local"
            aviso = _texto(cruda.get("aviso"), _LARGOS["descripcion"])
            if (re.search(r"\benv(?:iar|io|ia)\b", _normal(boton))
                    or "no se envia" not in _normal(aviso)):
                errores.append(f"{donde}: el mensaje es local; el botón no puede prometer envío y "
                               "el aviso debe decir «no se envía»")
                continue
            normal["boton_abrir"] = boton
            normal["aviso"] = aviso
        acciones.append(normal)
    if sum(accion["tipo"] == "carrito" for accion in acciones) > 1:
        errores.append("el kit admite un único carrito persistente por app")
    return acciones


def _validar_calculo_app(datos: Any, modelos: dict, donde: str,
                         modelo_por_defecto: Optional[str] = None) -> Tuple[Optional[dict], List[str]]:
    if not isinstance(datos, dict):
        return None, [f"{donde}: necesita un «calculo» declarativo"]
    operacion = datos.get("operacion")
    if operacion not in OPERACIONES_APP:
        return None, [f"{donde}: «operacion» debe ser una de {', '.join(OPERACIONES_APP)}"]
    mid = datos.get("modelo") or modelo_por_defecto
    if mid not in modelos:
        return None, [f"{donde}: el modelo «{mid}» no existe"]
    campo = datos.get("campo")
    if operacion != "conteo":
        campos = {c["id"]: c for c in modelos[mid]["campos"]}
        if campo not in campos:
            return None, [f"{donde}: el campo «{campo}» no existe en el modelo «{mid}»"]
        if campos[campo]["tipo"] != "numero":
            return None, [f"{donde}: el campo «{campo}» debe ser numérico"]
    elif campo and campo not in {c["id"] for c in modelos[mid]["campos"]}:
        return None, [f"{donde}: el campo «{campo}» no existe en el modelo «{mid}»"]
    calculo = {"operacion": operacion, "modelo": mid}
    if campo:
        calculo["campo"] = campo
    return calculo, []


def validar_app(datos: Any, plan_texto: Optional[str] = None) -> Tuple[dict, Tuple[str, ...]]:
    """(app normalizada, errores). Sin errores, la app está lista para el kit.

    Los modelos declaran datos persistentes y los bloques funcionales apuntan a
    ellos. El contenido estático necesita procedencia del plan y, cuando se
    conoce el texto aprobado, sus valores tienen que aparecer en él.
    """
    errores: List[str] = []
    if not isinstance(datos, dict):
        return {}, ("la app debe ser un objeto JSON",)
    if plan_texto:
        errores.extend(validar_coherencia_especificacion(leer_especificacion(plan_texto)))
    plan_texto = _plan_sin_fuera_de_alcance(plan_texto)
    idioma = datos.get("idioma") or "es"
    if not isinstance(idioma, str) or not re.fullmatch(
            r"[a-z]{2,3}(?:-[a-z]{4})?(?:-(?:[a-z]{2}|\d{3}))?"
            r"(?:-(?:[a-z0-9]{5,8}|\d[a-z0-9]{3}))*"
            r"(?:-[0-9a-wy-z](?:-[a-z0-9]{2,8})+)*"
            r"(?:-x(?:-[a-z0-9]{1,8})+)?", idioma, re.IGNORECASE):
        errores.append("«idioma» debe ser una etiqueta BCP-47 válida, como «es» o «es-ES»")
        idioma = "es"
    app: dict = {
        "titulo": _texto(datos.get("titulo"), _LARGOS["titulo"]),
        "descripcion": _texto(datos.get("descripcion"), _LARGOS["descripcion"]),
        "idioma": idioma,
        "personalidad": datos.get("personalidad") or "tecnica",
    }
    if not app["titulo"]:
        errores.append("falta «titulo»")
    if app["personalidad"] not in TIPOGRAFIAS:
        errores.append(f"«personalidad» debe ser una de {', '.join(TIPOGRAFIAS)}")
        app["personalidad"] = "tecnica"
    app["fondo3d"] = _booleano_app(datos, "fondo3d", True, "", errores)
    app["objetos3d"] = _validar_objetos3d_app(datos.get("objetos3d"), app["fondo3d"], errores)
    direccion, errores_direccion = _validar_direccion_visual(
        datos.get("direccion_visual"), app["personalidad"])
    app["direccion_visual"] = direccion
    errores.extend(errores_direccion)

    secciones = datos.get("secciones")
    if not isinstance(secciones, list) or not 1 <= len(secciones) <= 8:
        errores.append("«secciones» debe ser una lista de 1 a 8 pantallas")
        secciones = secciones if isinstance(secciones, list) else []

    navegacion = datos.get("navegacion") or _navegacion_por_defecto(len(secciones))
    if navegacion not in NAVEGACIONES:
        errores.append(f"«navegacion» debe ser una de {', '.join(NAVEGACIONES)}")
        navegacion = _navegacion_por_defecto(len(secciones))
    app["navegacion"] = navegacion

    modelos, errores_modelos = _validar_modelos_app(datos.get("modelos"), plan_texto)
    errores.extend(errores_modelos)
    app["modelos"] = list(modelos.values())
    app["persistencia"] = _booleano_app(datos, "persistencia", bool(modelos), "", errores)
    clave = datos.get("clave_almacenamiento") or f"dark_app_{_slug_app(app['titulo'])}"
    if not isinstance(clave, str) or not re.fullmatch(r"[a-z0-9_-]{3,64}", clave):
        errores.append("«clave_almacenamiento» debe tener de 3 a 64 caracteres a-z, 0-9, _ o -")
        clave = f"dark_app_{_slug_app(app['titulo'])}"
    app["clave_almacenamiento"] = clave
    if app["persistencia"] and not modelos:
        errores.append("«persistencia» necesita al menos un modelo de datos")
    if _plan_exige_datos(plan_texto) and not modelos:
        errores.append("el plan pide datos persistentes o calculados: declara «modelos» y conecta los bloques")
    if _plan_exige(plan_texto, r"\b(?:localstorage|persist\w*|recargar)\b") and not app["persistencia"]:
        errores.append("el plan pide persistencia: «persistencia» debe ser true")
    servidor = datos.get("servidor")
    if servidor is not None and not (isinstance(servidor, dict)
                                     and isinstance(servidor.get("activo"), bool)):
        errores.append("«servidor» debe ser un objeto con «activo»: true o false")
        servidor = None
    if servidor and servidor["activo"]:
        if not modelos:
            errores.append("«servidor» necesita al menos un modelo de datos")
        app["servidor"] = {"activo": True}
        app["persistencia"] = True
        if servidor.get("admin") is not None:
            if servidor["admin"] != "primer_usuario":
                errores.append("«servidor.admin» solo admite \"primer_usuario\"")
            else:
                app["servidor"]["admin"] = "primer_usuario"
    if _plan_exige(plan_texto, _PATRON_SERVIDOR) and "servidor" not in app:
        errores.append("el plan pide servidor: declara «servidor»: {\"activo\": true}")

    def procedencia_plan(cruda: dict, donde: str) -> bool:
        if cruda.get("origen") != "plan":
            errores.append(f"{donde}: los datos estáticos necesitan «origen»: \"plan\"")
            return False
        return True

    def comprobar_datos_plan(valores: List[Any], donde: str, numero: bool = False) -> None:
        for valor in valores:
            if not _consta_en_plan(valor, plan_texto, numero=numero):
                errores.append(f"{donde}: el dato {valor!r} no consta en el plan aprobado")

    def comprobar_cifras_plan(texto: str, donde: str) -> None:
        tokens = re.findall(
            r"(?<![\w.-])\d{4}-\d{2}-\d{2}(?![\w-])|"
            r"(?<![\w.-])[+-]?\d+(?:[.,]\d+)*(?![\w-])", texto)
        for token in tokens:
            if not _consta_en_plan(token, plan_texto, numero=True):
                errores.append(f"{donde}: la cifra {token!r} no consta en el plan aprobado")

    def chip(valor: Any, donde: str) -> Optional[dict]:
        if not isinstance(valor, dict) or not valor.get("etiqueta") or valor.get("valor") in (None, ""):
            errores.append(f"{donde}: necesita «etiqueta» y «valor»")
            return None
        return {"etiqueta": _texto(valor["etiqueta"], _LARGOS["ficha_titulo"]),
                "valor": _texto(valor["valor"], 16)}

    def item_lista(valor: Any, donde: str) -> Optional[dict]:
        if not isinstance(valor, dict) or not valor.get("titulo"):
            return None
        return {"titulo": _texto(valor["titulo"], _LARGOS["ficha_titulo"]),
                "detalle": _texto(valor.get("detalle"), _LARGOS["breve"]),
                "nota": _texto(valor.get("nota"), 24)}

    def numero_valido(valor: Any) -> bool:
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            return False
        try:
            convertido = float(valor)
            return convertido == convertido and convertido not in (float("inf"), float("-inf"))
        except (OverflowError, ValueError):
            return False

    def fecha_valida(valor: Any) -> bool:
        return _fecha_app_valida(valor)

    def texto_corto(valor: Any, limite: int) -> str:
        return _texto(str(valor) if isinstance(valor, (str, int, float)) else "", limite)

    def columnas_de(valor: Any, donde: str, minimo: int, maximo: int) -> List[dict]:
        if not isinstance(valor, list) or not minimo <= len(valor) <= maximo:
            errores.append(f"{donde}: necesita de {minimo} a {maximo} columnas")
            return []
        columnas, ids = [], set()
        for indice, cruda in enumerate(valor[:maximo], 1):
            if not isinstance(cruda, dict) or not cruda.get("id") or not cruda.get("titulo"):
                errores.append(f"{donde}, columna {indice}: necesita «id» y «titulo»")
                continue
            id_original = str(cruda["id"])
            identificador = re.sub(r"[^a-z0-9]+", "-", _normal(id_original)).strip("-")
            titulo = _texto(cruda["titulo"], _LARGOS["ficha_titulo"])
            if id_original != identificador or identificador in ids:
                errores.append(
                    f"{donde}, columna {indice}: el id técnico de la columna "
                    "debe ser un slug único en minúsculas")
                continue
            ids.add(identificador)
            columnas.append({"id": identificador, "titulo": titulo})
        return columnas

    def modelo_valido(cruda: dict, donde: str) -> Optional[str]:
        mid = cruda.get("modelo")
        if mid not in modelos:
            errores.append(f"{donde}: el modelo «{mid}» no existe")
            return None
        return mid

    def campo_modelo(mid: str, cid: Any, donde: str,
                     tipos: Tuple[str, ...] = ()) -> Optional[dict]:
        campos = {c["id"]: c for c in modelos[mid]["campos"]}
        if cid not in campos:
            errores.append(f"{donde}: el campo «{cid}» no existe en el modelo «{mid}»")
            return None
        campo = campos[cid]
        if tipos and campo["tipo"] not in tipos:
            errores.append(f"{donde}: el campo «{cid}» debe ser de tipo {', '.join(tipos)}")
            return None
        return campo

    def calcular(datos: Any, donde: str, mid: Optional[str]) -> Optional[dict]:
        calculo, fallos = _validar_calculo_app(datos, modelos, donde, mid)
        errores.extend(fallos)
        return calculo

    def validar_tabla(cruda: dict, donde: str) -> Optional[dict]:
        columnas = columnas_de(cruda.get("columnas"), donde, 1, 6)
        if not columnas:
            return None
        vacio = _texto(cruda.get("vacio"), _LARGOS["breve"]) or "Todavía no hay filas."
        mid = cruda.get("modelo")
        if mid is not None:
            mid = modelo_valido(cruda, donde)
            if mid is None:
                return None
            for columna in columnas:
                campo_modelo(mid, columna["id"], donde)
            return {"tipo": "tabla", "modelo": mid, "columnas": columnas,
                    "datos": [], "vacio": vacio}
        if not procedencia_plan(cruda, donde):
            return None
        filas_crudas = cruda.get("filas")
        if not isinstance(filas_crudas, list) or len(filas_crudas) > 20:
            errores.append(f"{donde}: «filas» debe tener de 0 a 20 elementos")
            return None
        filas = []
        ids = {c["id"] for c in columnas}
        for indice, fila in enumerate(filas_crudas, 1):
            if not isinstance(fila, dict) or set(fila) != ids:
                errores.append(f"{donde}, fila {indice}: debe tener exactamente las columnas declaradas")
                continue
            normalizada, valida = {}, True
            for columna in columnas:
                valor = fila[columna["id"]]
                if isinstance(valor, bool) or not isinstance(valor, (str, int, float)):
                    errores.append(f"{donde}, fila {indice}: cada celda debe ser texto o número")
                    valida = False
                    break
                if isinstance(valor, float) and not numero_valido(valor):
                    errores.append(f"{donde}, fila {indice}: cada número debe ser finito")
                    valida = False
                    break
                comprobar_datos_plan([valor], f"{donde}, fila {indice}")
                normalizada[columna["id"]] = texto_corto(valor, _LARGOS["breve"])
            if valida:
                filas.append(normalizada)
        return {"tipo": "tabla", "origen": "plan", "columnas": columnas,
                "filas": filas, "vacio": vacio}

    def validar_grafico(cruda: dict, donde: str) -> Optional[dict]:
        visualizacion = cruda.get("visualizacion")
        if visualizacion not in ("barras", "linea", "anillo"):
            errores.append(f"{donde}: «visualizacion» debe ser barras, linea o anillo")
            return None
        titulo = _texto(cruda.get("titulo"), _LARGOS["ficha_titulo"])
        mid = cruda.get("modelo")
        if mid is not None:
            mid = modelo_valido(cruda, donde)
            if mid is None:
                return None
            if campo_modelo(mid, cruda.get("eje_x"), donde, ("fecha",)) is None:
                return None
            agrupacion = cruda.get("agrupacion")
            if agrupacion not in ("dia", "mes", "anio"):
                errores.append(f"{donde}: «agrupacion» debe ser dia, mes o anio")
                return None
            calculo = calcular(cruda.get("calculo"), donde, mid)
            if calculo is None:
                return None
            if visualizacion == "anillo" and calculo["operacion"] != "conteo":
                campo = campo_modelo(mid, calculo["campo"], donde, ("numero",))
                if campo and campo.get("min", 0) < 0:
                    errores.append(f"{donde}: un gráfico de anillo necesita valores no negativos")
                    return None
            return {"tipo": "grafico", "visualizacion": visualizacion, "titulo": titulo,
                    "modelo": mid, "eje_x": cruda["eje_x"], "agrupacion": agrupacion,
                    "acumulado": _booleano_app(cruda, "acumulado", False, donde, errores),
                    "calculo": calculo, "datos": []}
        if not procedencia_plan(cruda, donde):
            return None
        puntos_crudos = cruda.get("datos")
        if not isinstance(puntos_crudos, list) or not 2 <= len(puntos_crudos) <= 12:
            errores.append(f"{donde}: «datos» debe tener de 2 a 12 puntos")
            return None
        puntos = []
        for indice, punto in enumerate(puntos_crudos, 1):
            if (not isinstance(punto, dict) or not punto.get("etiqueta")
                    or not numero_valido(punto.get("valor"))):
                errores.append(f"{donde}, punto {indice}: necesita «etiqueta» y un valor numérico finito")
                continue
            valor = punto["valor"]
            if visualizacion == "anillo" and valor < 0:
                errores.append(f"{donde}: los valores del gráfico de anillo no pueden ser negativos")
                continue
            comprobar_datos_plan([punto["etiqueta"], valor], f"{donde}, punto {indice}")
            puntos.append({"etiqueta": _texto(punto["etiqueta"], _LARGOS["ficha_titulo"]),
                           "valor": valor})
        if visualizacion == "anillo" and puntos and sum(p["valor"] for p in puntos) <= 0:
            errores.append(f"{donde}: el gráfico de anillo necesita un valor mayor que cero")
        if len(puntos) != len(puntos_crudos):
            return None
        return {"tipo": "grafico", "origen": "plan", "visualizacion": visualizacion,
                "titulo": titulo, "datos": puntos}

    def validar_progreso(cruda: dict, donde: str) -> Optional[dict]:
        if not cruda.get("etiqueta"):
            errores.append(f"{donde}: necesita «etiqueta»")
            return None
        etiqueta = _texto(cruda["etiqueta"], _LARGOS["ficha_titulo"])
        unidad = _texto(cruda.get("unidad"), 16)
        if "calculo" in cruda or "total_calculo" in cruda:
            mid = modelo_valido(cruda, donde)
            if mid is None:
                return None
            valor_calculo = calcular(cruda.get("calculo"), donde, mid)
            total_calculo = calcular(cruda.get("total_calculo"), donde, mid)
            if valor_calculo is None or total_calculo is None:
                return None
            return {"tipo": "progreso", "modelo": mid, "etiqueta": etiqueta,
                    "calculo": valor_calculo, "total_calculo": total_calculo, "unidad": unidad}
        if not procedencia_plan(cruda, donde):
            return None
        valor, total = cruda.get("valor"), cruda.get("total")
        if (not numero_valido(valor) or not numero_valido(total)
                or total <= 0 or valor < 0 or valor > total):
            errores.append(f"{donde}: necesita etiqueta y valores con 0 ≤ valor ≤ total, total > 0")
            return None
        comprobar_datos_plan([valor, total], donde)
        return {"tipo": "progreso", "origen": "plan", "etiqueta": etiqueta,
                "valor": valor, "total": total, "unidad": unidad}

    def validar_agenda(cruda: dict, donde: str) -> Optional[dict]:
        vacio = _texto(cruda.get("vacio"), _LARGOS["breve"]) or "No hay eventos programados."
        mid = cruda.get("modelo")
        if mid is not None:
            mid = modelo_valido(cruda, donde)
            if mid is None:
                return None
            if campo_modelo(mid, cruda.get("campo_titulo"), donde, ("texto", "area")) is None:
                return None
            if campo_modelo(mid, cruda.get("campo_fecha"), donde, ("fecha",)) is None:
                return None
            if cruda.get("campo_hora"):
                campo_modelo(mid, cruda["campo_hora"], donde, ("texto", "area"))
            if cruda.get("campo_detalle"):
                campo_modelo(mid, cruda["campo_detalle"], donde, ("texto", "area"))
            return {"tipo": "agenda", "modelo": mid, "campo_titulo": cruda["campo_titulo"],
                    "campo_fecha": cruda["campo_fecha"], "campo_hora": cruda.get("campo_hora"),
                    "campo_detalle": cruda.get("campo_detalle"), "eventos": [], "vacio": vacio}
        if not procedencia_plan(cruda, donde):
            return None
        eventos_crudos = cruda.get("eventos")
        if not isinstance(eventos_crudos, list) or len(eventos_crudos) > 20:
            errores.append(f"{donde}: «eventos» debe tener de 0 a 20 elementos")
            return None
        eventos = []
        for indice, evento in enumerate(eventos_crudos, 1):
            if not isinstance(evento, dict) or not evento.get("titulo"):
                errores.append(f"{donde}, evento {indice}: necesita «titulo»")
                continue
            fecha = evento.get("fecha")
            if not fecha_valida(fecha):
                errores.append(f"{donde}, evento {indice}: «fecha» debe ser una fecha real AAAA-MM-DD")
                continue
            hora = str(evento.get("hora") or "")
            if hora and (not re.fullmatch(r"\d{2}:\d{2}", hora)
                         or int(hora[:2]) > 23 or int(hora[3:]) > 59):
                errores.append(f"{donde}, evento {indice}: «hora» debe tener formato HH:MM")
                continue
            comprobar_datos_plan([evento["titulo"], fecha, hora, evento.get("detalle")], donde)
            eventos.append({"fecha": fecha, "hora": hora,
                            "titulo": _texto(evento["titulo"], _LARGOS["ficha_titulo"]),
                            "detalle": _texto(evento.get("detalle"), _LARGOS["breve"])})
        if len(eventos) != len(eventos_crudos):
            return None
        eventos.sort(key=lambda e: (e["fecha"], e["hora"]))
        return {"tipo": "agenda", "origen": "plan", "eventos": eventos, "vacio": vacio}

    def validar_kanban(cruda: dict, donde: str) -> Optional[dict]:
        columnas = columnas_de(cruda.get("columnas"), donde, 2, 4)
        if not columnas:
            return None
        mid = cruda.get("modelo")
        if mid is not None:
            mid = modelo_valido(cruda, donde)
            if mid is None:
                return None
            if campo_modelo(mid, cruda.get("campo_titulo"), donde, ("texto", "area")) is None:
                return None
            estado = campo_modelo(mid, cruda.get("campo_columna"), donde, ("seleccion",))
            if estado is None:
                return None
            if cruda.get("campo_detalle"):
                campo_modelo(mid, cruda["campo_detalle"], donde, ("texto", "area"))
            crudas = {str(c.get("id")): c for c in cruda.get("columnas", []) if isinstance(c, dict)}
            if estado:
                opciones = set(estado["opciones"])
                for columna in columnas:
                    columna["valor"] = _texto(crudas[columna["id"]].get("valor", columna["titulo"]), 40)
                    if columna["valor"] not in opciones:
                        errores.append(f"{donde}: la columna «{columna['valor']}» no está en las opciones del modelo")
                valores = [columna["valor"] for columna in columnas]
                if len(valores) != len(opciones) or set(valores) != opciones:
                    errores.append(f"{donde}: el kanban necesita una columna para cada opción del modelo")
            if not app["persistencia"]:
                errores.append(f"{donde}: un kanban dinámico necesita un modelo persistente")
                return None
            return {"tipo": "kanban", "modelo": mid, "campo_titulo": cruda["campo_titulo"],
                    "campo_columna": cruda["campo_columna"],
                    "campo_detalle": cruda.get("campo_detalle"), "columnas": columnas,
                    "tarjetas": []}
        if not procedencia_plan(cruda, donde):
            return None
        tarjetas_crudas = cruda.get("tarjetas")
        if not isinstance(tarjetas_crudas, list) or len(tarjetas_crudas) > 30:
            errores.append(f"{donde}: «tarjetas» debe tener de 0 a 30 elementos")
            return None
        columnas_validas = {c["id"] for c in columnas}
        tarjetas, ids = [], set()
        for indice, tarjeta in enumerate(tarjetas_crudas, 1):
            if (not isinstance(tarjeta, dict) or not tarjeta.get("id")
                    or not tarjeta.get("titulo") or tarjeta.get("columna") not in columnas_validas):
                errores.append(f"{donde}, tarjeta {indice}: necesita id, título y una columna existente")
                continue
            identificador = re.sub(r"[^a-z0-9]+", "-", _normal(str(tarjeta["id"]))).strip("-")
            if not identificador or identificador in ids:
                errores.append(f"{donde}, tarjeta {indice}: «id» debe ser único y válido")
                continue
            ids.add(identificador)
            comprobar_datos_plan([tarjeta["titulo"], tarjeta.get("detalle")], donde)
            tarjetas.append({"id": identificador,
                             "titulo": _texto(tarjeta["titulo"], _LARGOS["ficha_titulo"]),
                             "detalle": _texto(tarjeta.get("detalle"), _LARGOS["breve"]),
                             "columna": tarjeta["columna"]})
        if len(tarjetas) != len(tarjetas_crudas):
            return None
        return {"tipo": "kanban", "origen": "plan", "columnas": columnas, "tarjetas": tarjetas}

    def validar_indicador(cruda: Any, donde: str) -> Optional[dict]:
        if not isinstance(cruda, dict) or not cruda.get("etiqueta"):
            errores.append(f"{donde}: necesita «etiqueta»")
            return None
        formato = cruda.get("formato") or "numero"
        if formato not in ("numero", "moneda", "porcentaje"):
            errores.append(f"{donde}: «formato» debe ser numero, moneda o porcentaje")
            return None
        calculo = calcular(cruda.get("calculo"), donde, None)
        if calculo is None:
            return None
        normal = {"etiqueta": _texto(cruda["etiqueta"], _LARGOS["ficha_titulo"]),
                  "formato": formato}
        if calculo:
            normal["calculo"] = calculo
        if formato == "moneda":
            moneda = cruda.get("moneda")
            if not isinstance(moneda, str) or not re.fullmatch(r"[A-Z]{3}", moneda):
                errores.append(f"{donde}: «moneda» debe ser un código de tres letras mayúsculas")
                return None
            normal["moneda"] = moneda
        return normal

    def validar_lista(cruda: dict, donde: str) -> Optional[dict]:
        vacio = _texto(cruda.get("vacio"), _LARGOS["breve"]) or "Todavía no hay nada aquí."
        mid = cruda.get("modelo")
        if mid is not None:
            mid = modelo_valido(cruda, donde)
            if mid is None:
                return None
            if campo_modelo(mid, cruda.get("campo_titulo"), donde, ("texto", "area")) is None:
                return None
            if cruda.get("campo_detalle"):
                campo_modelo(mid, cruda["campo_detalle"], donde, ("texto", "area", "fecha", "numero"))
            if cruda.get("campo_nota"):
                campo_modelo(mid, cruda["campo_nota"], donde, ("texto", "area", "fecha", "numero"))
            return {"tipo": "lista", "modelo": mid, "campo_titulo": cruda["campo_titulo"],
                    "campo_detalle": cruda.get("campo_detalle"),
                    "campo_nota": cruda.get("campo_nota"), "items": [], "vacio": vacio}
        if not procedencia_plan(cruda, donde):
            return None
        items_crudos = cruda.get("items")
        if not isinstance(items_crudos, list) or len(items_crudos) > 12:
            errores.append(f"{donde}: «items» debe tener de 0 a 12 elementos")
            return None
        items = []
        for indice, item in enumerate(items_crudos, 1):
            normal = item_lista(item, f"{donde}, elemento {indice}")
            if normal is None:
                errores.append(f"{donde}, elemento {indice}: necesita «titulo»")
                continue
            comprobar_datos_plan([normal["titulo"], normal["detalle"], normal["nota"]], donde)
            items.append(normal)
        return {"tipo": "lista", "origen": "plan", "items": items, "vacio": vacio}

    def validar_formulario(cruda: dict, donde: str) -> Optional[dict]:
        mid = modelo_valido(cruda, donde)
        if mid is None:
            return None
        campos_crudos = cruda.get("campos")
        campos = [c["id"] for c in modelos[mid]["campos"]]
        if campos_crudos is not None:
            if (not isinstance(campos_crudos, list) or not campos_crudos
                    or any(not isinstance(c, str) for c in campos_crudos)
                    or len(set(campos_crudos)) != len(campos_crudos)):
                errores.append(f"{donde}: «campos» debe ser una lista de ids únicos del modelo")
                return None
            campos = campos_crudos
            for cid in campos:
                campo_modelo(mid, cid, donde)
        obligatorios = [campo["id"] for campo in modelos[mid]["campos"]
                        if campo["obligatorio"]]
        faltantes = [cid for cid in obligatorios if cid not in campos]
        if faltantes:
            errores.append(f"{donde}: el formulario omite campos obligatorios: {', '.join(faltantes)}")
            return None
        if not app["persistencia"]:
            errores.append(f"{donde}: un formulario necesita un modelo persistente")
            return None
        return {"tipo": "formulario", "modelo": mid, "campos": campos,
                "boton_abrir": _texto(cruda.get("boton_abrir"), _LARGOS["ficha_titulo"]) or "Nuevo"}

    app["secciones"] = []
    ids_secciones = set()
    for i, s in enumerate(secciones[:8]):
        donde = f"sección {i + 1}"
        if not isinstance(s, dict) or not s.get("titulo"):
            errores.append(f"{donde}: debe ser un objeto con «titulo»")
            continue
        seccion = {
            "id": re.sub(r"[^a-z0-9]+", "-", _normal(str(s.get("id") or s["titulo"]))).strip("-") or f"s{i}",
            "titulo": _texto(s["titulo"], _LARGOS["ficha_titulo"]),
            "bloques": [],
        }
        if seccion["id"] in ids_secciones:
            errores.append(f"{donde}: el id de pantalla debe ser único")
            continue
        ids_secciones.add(seccion["id"])
        bloques = s.get("bloques")
        if not isinstance(bloques, list) or not 1 <= len(bloques) <= 6:
            errores.append(f"{donde}: «bloques» debe ser una lista de 1 a 6")
            bloques = bloques if isinstance(bloques, list) else []
        for j, b in enumerate(bloques[:6]):
            dondeb = f"{donde}, bloque {j + 1}"
            if not isinstance(b, dict) or b.get("tipo") not in BLOQUES_APP:
                errores.append(f"{dondeb}: «tipo» debe ser uno de {', '.join(BLOQUES_APP)}")
                continue
            tipo = b["tipo"]
            bloque = {"tipo": tipo}
            if tipo == "estadisticas" and "indicadores" in b:
                indicadores_crudos = b.get("indicadores")
                if not isinstance(indicadores_crudos, list) or not 1 <= len(indicadores_crudos) <= 4:
                    errores.append(f"{dondeb}: «indicadores» debe tener de 1 a 4 elementos")
                    continue
                indicadores = [x for x in (validar_indicador(c, dondeb) for c in indicadores_crudos[:4]) if x]
                if len(indicadores) != len(indicadores_crudos):
                    continue
                bloque["indicadores"] = indicadores
            elif tipo == "estadisticas":
                if not procedencia_plan(b, dondeb):
                    continue
                bloque["origen"] = "plan"
                bloque["chips"] = [c for c in (chip(c, dondeb) for c in (b.get("chips") or [])[:4]) if c]
                if not bloque["chips"]:
                    errores.append(f"{dondeb}: «estadisticas» necesita al menos un chip")
                    continue
                comprobar_datos_plan([c["valor"] for c in bloque["chips"]], dondeb, numero=True)
            elif tipo == "lista":
                bloque = validar_lista(b, dondeb)
                if bloque is None:
                    continue
            elif tipo == "formulario":
                bloque = validar_formulario(b, f"{dondeb}, formulario")
                if bloque is None:
                    continue
            elif tipo == "texto":
                bloque["texto"] = _texto(b.get("texto"), _LARGOS["texto"])
                if not bloque["texto"]:
                    errores.append(f"{dondeb}: «texto» necesita contenido")
                    continue
                if procedencia_plan(b, dondeb):
                    bloque["origen"] = "plan"
                comprobar_cifras_plan(bloque["texto"], dondeb)
            elif tipo == "tabla":
                bloque = validar_tabla(b, dondeb)
                if bloque is None:
                    continue
            elif tipo == "grafico":
                bloque = validar_grafico(b, dondeb)
                if bloque is None:
                    continue
            elif tipo == "progreso":
                bloque = validar_progreso(b, dondeb)
                if bloque is None:
                    continue
            elif tipo == "agenda":
                bloque = validar_agenda(b, dondeb)
                if bloque is None:
                    continue
            elif tipo == "kanban":
                bloque = validar_kanban(b, dondeb)
                if bloque is None:
                    continue
            elif tipo == "panel3d":
                objeto = b.get("objeto")
                accion = b.get("accion")
                if not isinstance(objeto, str) or not objeto:
                    errores.append(f"{dondeb}: «panel3d» necesita «objeto»")
                    continue
                if not isinstance(accion, str) or not accion:
                    errores.append(f"{dondeb}: «panel3d» necesita «accion»")
                    continue
                bloque = {"tipo": "panel3d", "objeto": objeto, "accion": accion}
            seccion["bloques"].append(bloque)
        app["secciones"].append(seccion)

    app["acciones"] = _validar_acciones_app(datos.get("acciones"), app, modelos, plan_texto, errores)
    _validar_paneles3d_app(app, errores)
    errores.extend(validar_cobertura_app(app, plan_texto))
    bloques = [bloque for seccion in app["secciones"] for bloque in seccion["bloques"]]
    if _plan_exige_formulario(plan_texto) and not any(
            b["tipo"] == "formulario" for b in bloques) and not any(
            a["tipo"] == "crud" for a in app["acciones"]):
        errores.append("el plan pide registrar o modificar datos: declara un «formulario» conectado "
                       "a un modelo o una acción «crud»")
    tiene_calculo = any(
        "calculo" in b or "total_calculo" in b
        or any("calculo" in indicador for indicador in b.get("indicadores", []))
        for b in bloques)
    if _plan_exige_calculo(plan_texto) and not tiene_calculo:
        errores.append("el plan pide totales o evolución: conecta un «calculo» a estadísticas, gráfico o progreso")

    # Nada de relleno ni de hablar de la propia app: misma vara que la web inmersiva.
    def textos(a: dict):
        yield "título", a["titulo"]
        for s in a["secciones"]:
            yield f"sección «{s['titulo']}», título", s["titulo"]
            for b in s["bloques"]:
                if b["tipo"] == "texto":
                    yield f"sección «{s['titulo']}», texto", b["texto"]
                if b["tipo"] == "lista":
                    yield f"sección «{s['titulo']}», vacío", b["vacio"]
                if b["tipo"] == "tabla":
                    yield f"sección «{s['titulo']}», vacío de tabla", b["vacio"]
                    for columna in b["columnas"]:
                        yield f"sección «{s['titulo']}», columna", columna["titulo"]
                    for fila in b.get("filas", []):
                        for valor in fila.values():
                            yield f"sección «{s['titulo']}», celda", valor
                if b["tipo"] == "grafico":
                    yield f"sección «{s['titulo']}», título de gráfico", b["titulo"]
                    for punto in b.get("datos", []):
                        yield f"sección «{s['titulo']}», etiqueta de gráfico", punto["etiqueta"]
                if b["tipo"] == "progreso":
                    yield f"sección «{s['titulo']}», progreso", b["etiqueta"]
                    yield f"sección «{s['titulo']}», unidad de progreso", b["unidad"]
                if b["tipo"] == "agenda":
                    yield f"sección «{s['titulo']}», vacío de agenda", b["vacio"]
                    for evento in b.get("eventos", []):
                        yield f"sección «{s['titulo']}», evento", evento["titulo"]
                        yield f"sección «{s['titulo']}», detalle de evento", evento["detalle"]
                if b["tipo"] == "kanban":
                    for columna in b["columnas"]:
                        yield f"sección «{s['titulo']}», columna kanban", columna["titulo"]
                    for tarjeta in b.get("tarjetas", []):
                        yield f"sección «{s['titulo']}», tarjeta", tarjeta["titulo"]
                        yield f"sección «{s['titulo']}», detalle de tarjeta", tarjeta["detalle"]
    for donde, texto in textos(app):
        if not texto:
            continue
        if _RE_EMOJI.search(texto):
            errores.append(f"{ESTILO}{donde}: tiene emojis; usa palabras")
        relleno = [f for f in FRASES_DE_RELLENO if f in texto.lower()]
        if relleno:
            errores.append(f"{ESTILO}{donde}: frase de relleno ({', '.join(relleno)}); di algo concreto")

    return app, tuple(errores)
