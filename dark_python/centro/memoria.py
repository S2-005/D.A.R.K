"""Sección «Memoria» del Centro (diseño §5.6).

Dice la verdad sobre el estado de la memoria a largo plazo:

  * El interruptor guarda la preferencia (`ajustes.memoriaActiva`, **encendida por defecto**, D2) y
    solo se ofrece cuando la memoria está conectada: antes no cambiaría nada.
  * El Núcleo recupera recuerdos pertinentes ya guardados. La extracción de recuerdos nuevos
    sigue en modo sombra hasta que se apruebe su calibración; la sección distingue ambas cosas.
  * «Ver y borrar mis recuerdos» funciona sobre la base cifrada que exista; si no hay base, no
    la crea (no se genera ninguna clave solo por mirar).
  * La copia de recuperación de la clave reutiliza `clave.exportar_recuperacion` (cifrada con
    una frase de paso, nunca sobrescribe otra copia).
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from . import secciones as s
from .secciones import ErrorSeccion
from proveedores.llm.contrato import PERMISO_NUBE

MAX_MOSTRADOS = 50
FRASE_BORRAR_TODO = "BORRAR"
MIN_FRASE_RECUPERACION = 8

GUIA = ("Aquí revisa conmigo los recuerdos que guardo sobre usted y los borra cuando quiera. "
        "Le cuento con franqueza qué hago hoy y qué todavía no.")

TEXTO_QUE_SE_GUARDA = ("D.A.R.K. puede consultar recuerdos ya guardados en este equipo; la base está cifrada "
                       "con una clave del Administrador de credenciales de Windows. La extracción automática "
                       "de recuerdos nuevos sigue en calibración y todavía no guarda sus conversaciones. "
                       "No se guardan grabaciones de voz ni fotos.")

AVISO_INTEGRACION = ("Todavía no uso la memoria a largo plazo en sus conversaciones: la parte que guarda y busca "
                     "recuerdos ya existe, pero aún no está conectada a lo que digo. Por eso no hay nada que "
                     "encender o apagar aquí por ahora.")

TEXTO_QUE_SE_ESCRIBE = ("Consulto los recuerdos guardados en este equipo y guardo recuerdos nuevos de nuestras "
                        "conversaciones; la base está cifrada con una clave del Administrador de credenciales de "
                        "Windows. No se guardan contraseñas, números de tarjeta, grabaciones de voz ni fotos.")
AVISO_LOCAL = ("El modelo local puede cometer más errores que el de la nube al guardar recuerdos. "
               "Revíselos en “Ver mis recuerdos”.")
AVISO_NUBE = ("Para guardar recuerdos, fragmentos de la conversación se envían al proveedor de nube, y sus datos "
              "personales guardados acompañan cada mensaje. Si no responde, uso el modelo local, que puede "
              "cometer más errores.")

AVISO_SIN_PERMISO = ("Sus recuerdos guardados no salen de este equipo: solo los uso y guardo nuevos cuando "
                     "contesta un modelo local. Lo que se hable en la conversación sí va a su proveedor de nube.")

#: Lo que la persona puede contestar sobre sus recuerdos y la nube.
ELECCIONES_PERMISO = ("aceptada", "solo_local", "apagada")


def elegir_permiso(preferencias: Any, eleccion: Any) -> None:
    """Guarda la respuesta: solo «aceptada» deja que los recuerdos salgan del equipo."""
    if eleccion not in ELECCIONES_PERMISO:
        raise ErrorSeccion("Elija qué hago con sus recuerdos.")
    preferencias.establecer("ajustes.memoriaActiva", eleccion != "apagada")
    preferencias.establecer(PERMISO_NUBE, "aceptada" if eleccion == "aceptada" else "solo_local")


def permiso_elegido(preferencias: Any) -> str:
    """La respuesta vigente, o "" si todavía no contestó."""
    if not preferencias.obtener(PERMISO_NUBE):
        return ""
    if not preferencias.obtener("ajustes.memoriaActiva", True):
        return "apagada"
    return preferencias.obtener(PERMISO_NUBE)


TEXTO_SIN_CONECTAR = ("Lo que sí guardo hoy, solo en este equipo y sin cifrar: los temas y mensajes recientes de nuestras "
                      "conversaciones, y cuánto usa cada programa, la música que pone y lo que más me pide.")


class MemoriaNoDisponible(Exception):
    """No se puede abrir la memoria (falta el componente de cifrado, la clave, o no hay base)."""

    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


def abrir_memoria_real(ruta_db: Path | None = None):
    """(almacén, API) sobre la base que ya exista. Lanza MemoriaNoDisponible; nunca crea una base ni una clave."""
    try:
        from nucleo.memoria.largo_plazo.almacen import AlmacenMemoria
        from nucleo.memoria.largo_plazo.api import MemoriaLargoPlazo
    except ImportError:
        raise MemoriaNoDisponible("Falta el componente que cifra la memoria.") from None
    almacen = AlmacenMemoria(ruta_db)
    if not almacen.ruta.exists() or almacen.ruta.stat().st_size == 0:
        raise MemoriaNoDisponible("Todavía no hay recuerdos guardados.")
    try:
        almacen.abrir()
    except Exception as error:
        raise MemoriaNoDisponible(f"No se pudo abrir la memoria ({type(error).__name__}).") from None
    return almacen, MemoriaLargoPlazo(almacen)


def recuperar_para_prompt(texto: str, preferencias: Any = None, *, limite: int = 4,
                          max_caracteres: int = 1400) -> str:
    """Lo que el modelo sabe del usuario en este turno, sin crear almacén ni clave.

    Va siempre su ficha personal (nombre, apellido y lo del grupo «personal»):
    la búsqueda compara palabras y «cómo me llamo» no comparte ninguna con «Se
    llama Ana». A la ficha se suman los recuerdos pertinentes al mensaje: la
    búsqueda FTS es amplia (OR entre términos), así que se vuelve a ordenar por
    coincidencia de términos de contenido y peso efectivo. Un fallo de memoria
    se deja propagar al callback conversacional, que ya degrada a contexto de
    sesión.
    """
    from nucleo.memoria import largo_plazo
    from nucleo.memoria.largo_plazo.api import es_identidad, normalizar, raiz

    if not texto or not largo_plazo.esta_activa(preferencias):
        return ""
    palabras_vacias = {
        "a", "al", "algo", "algun", "alguna", "como", "con", "de", "del",
        "el", "ella", "en", "es", "ese", "esta", "este", "la", "las", "lo",
        "los", "me", "mi", "mis", "que", "se", "su", "sus", "un", "una",
        "y", "yo", "dark", "que", "cual", "quien", "donde", "cuando", "cuanto",
        "sabes", "sabias", "saber", "recuerdas", "dime", "llamo", "llaman",
    }

    def raices(frase):
        return {raiz(p) for p in set(normalizar(frase).split()) - palabras_vacias}

    consulta = raices(texto)
    try:
        almacen, memoria = abrir_memoria_real()
    except MemoriaNoDisponible:
        return ""
    try:
        puntuados = []
        for nodo in memoria.buscar(texto) if consulta else ():
            contenido = " ".join((nodo.get("nombre") or "", nodo.get("resumen") or ""))
            coincidencias = consulta & raices(contenido)
            # En una frase larga, una sola palabra común no arrastra un recuerdo.
            if len(coincidencias) < (1 if len(consulta) <= 2 else 2):
                continue
            puntuacion = len(coincidencias) / len(consulta) + 0.15 * nodo.get("peso_efectivo", 0)
            puntuados.append((puntuacion, nodo))
        puntuados.sort(key=lambda par: par[0], reverse=True)
        pertinentes = [nodo for _, nodo in puntuados[:limite]]

        todos = memoria.listar_nodos()  # ya vienen por peso efectivo
        ficha = [n for n in todos if es_identidad(n)]
        ficha += pertinentes
        ficha += [n for n in todos if n.get("grupo") == "personal"]

        lineas = []
        vistos = set()
        total = 0
        for nodo in ficha:
            if nodo.get("uid") in vistos:
                continue
            vistos.add(nodo.get("uid"))
            linea = "- " + str(nodo.get("resumen") or nodo.get("nombre") or "").strip()
            if total + len(linea) > max_caracteres:
                continue
            lineas.append(linea)
            total += len(linea) + 1
        # Solo lo que vino al caso cuenta como usado: la ficha va en todos los turnos.
        for nodo in pertinentes:
            if nodo.get("uid"):
                memoria.marcar_uso(nodo["uid"])
        return "\n".join(lineas)
    finally:
        almacen.cerrar()


def grafo_de_recuerdos(abrir: Callable[[], tuple[Any, Any]] = abrir_memoria_real) -> dict:
    """Recuerdos y uniones para el espacio de recuerdos; sin base no crea nada."""
    try:
        almacen, memoria = abrir()
    except MemoriaNoDisponible as error:
        return {"nodos": [], "aristas": [], "aviso": error.motivo}
    try:
        nodos = [{"uid": n["uid"], "titulo": str(n.get("nombre") or ""), "resumen": str(n.get("resumen") or ""),
                  "grupo": n.get("grupo") or "otros"} for n in memoria.listar_nodos()]
        vivos = {n["uid"] for n in nodos}
        pares = {tuple(sorted((a["de_uid"], a["a_uid"])))
                 for uid in vivos for a in memoria.aristas_de(uid)}
        return {"nodos": nodos, "aristas": [list(p) for p in sorted(pares) if vivos.issuperset(p)], "aviso": ""}
    finally:
        almacen.cerrar()


def borrar_del_espacio(uids: list, abrir: Callable[[], tuple[Any, Any]] = abrir_memoria_real) -> None:
    """Aplica al salir lo que se arrastró fuera; los que quedaban unidos por él se unen entre sí."""
    try:
        almacen, memoria = abrir()
    except MemoriaNoDisponible:
        return
    try:
        for uid in uids:
            if not isinstance(uid, str):
                continue
            vecinos = sorted({a["a_uid"] if a["de_uid"] == uid else a["de_uid"]
                              for a in memoria.aristas_de(uid)} - {uid})
            if memoria.borrar_nodo(uid):
                for de, a in zip(vecinos, vecinos[1:]):
                    memoria.crear_arista(de, a, "relacionado")
    finally:
        almacen.cerrar()


class SeccionMemoria:
    id = "memoria"
    titulo = "Memoria"
    prefijo = "memoria"
    guia = GUIA

    def __init__(self, preferencias: Any, abrir: Callable[[], tuple[Any, Any]] = abrir_memoria_real,
                 carpeta_recuperacion: Callable[[], Path] | None = None,
                 exportar: Callable[[Path, str], Path] | None = None,
                 integrada: Callable[[], bool] = lambda: False,
                 ahora: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                 chat_es_local: Callable[[], bool] = lambda: True,
                 escribe: Callable[[], bool] = lambda: False) -> None:
        self._prefs, self._abrir = preferencias, abrir
        self._carpeta = carpeta_recuperacion or self._carpeta_por_defecto
        self._exportar = exportar or self._exportar_real
        self._integrada, self._ahora = integrada, ahora
        self._chat_es_local, self._escribe = chat_es_local, escribe
        self._mostrar = False

    @staticmethod
    def _carpeta_por_defecto() -> Path:
        from . import rutas
        return rutas.dir_config() / "recuperacion"

    @staticmethod
    def _exportar_real(destino: Path, frase: str) -> Path:
        from nucleo.memoria.largo_plazo.clave import exportar_recuperacion
        return exportar_recuperacion(destino, frase)

    @contextmanager
    def _memoria(self) -> Iterator[Any]:
        almacen, api = self._abrir()
        try:
            yield api
        finally:
            almacen.cerrar()

    # ----------------------------------------------------------------- lectura
    def limpiar(self) -> None:
        self._mostrar = False

    def _activa(self) -> bool:
        return bool(self._prefs.obtener("ajustes.memoriaActiva", True))

    def bloques(self) -> list[dict[str, Any]]:
        lista: list[dict[str, Any]]
        if self._integrada():
            escribe = self._escribe()
            lista = [
                s.parrafo(TEXTO_QUE_SE_ESCRIBE if escribe else TEXTO_QUE_SE_GUARDA),
                s.interruptor("Guardar recuerdos sobre mí", self._activa(), "memoria_alternar",
                              "Apagarla no borra lo que ya hay: para eso está «Borrar todos mis recuerdos»."),
            ]
            permitido = self._prefs.obtener(PERMISO_NUBE) == "aceptada"
            if escribe:
                aviso = AVISO_NUBE if permitido else AVISO_SIN_PERMISO
                lista.append(s.parrafo(AVISO_LOCAL if self._chat_es_local() else aviso, "aviso"))
            lista.append(s.interruptor("Enviar mis recuerdos al modelo de nube", permitido, "memoria_nube",
                                       "Solo cuenta si usa un modelo de nube. Apagado, los uso únicamente con uno de este equipo."))
        else:
            lista = [s.parrafo(AVISO_INTEGRACION, "aviso"), s.parrafo(TEXTO_SIN_CONECTAR)]
        try:
            with self._memoria() as memoria:
                nodos = memoria.listar_nodos()
            estado = f"Hay {len(nodos)} recuerdo(s) guardado(s)."
        except MemoriaNoDisponible as error:
            nodos, estado = None, error.motivo
        lista.append(s.parrafo(estado))
        botones = []
        if nodos:
            botones.append(s.accion("Ver mis recuerdos", "memoria_ver"))
            botones.append(s.accion("Borrar todos mis recuerdos", "memoria_borrar_todo", peligro=True,
                                    confirmar="Se borrarán todos sus recuerdos de este equipo. No se puede deshacer. "
                                              f"Escriba {FRASE_BORRAR_TODO} para confirmar.",
                                    pide_texto={"campo": "frase", "etiqueta": "Confirmación", "oculto": False, "minimo": 1}))
        botones.append(s.accion("Crear copia de recuperación de la clave", "memoria_exportar",
                                pide_texto={"campo": "frase", "etiqueta": "Frase de paso para la copia", "oculto": True,
                                            "minimo": MIN_FRASE_RECUPERACION},
                                confirmar="La copia queda cifrada con esta frase. Sin la frase no se puede restaurar: "
                                          "guárdela en un lugar seguro."))
        lista.append(s.acciones(*botones))
        if self._mostrar and nodos:
            ordenados = sorted(nodos, key=lambda n: -float(n.get("peso_efectivo") or 0))[:MAX_MOSTRADOS]
            lista.append(s.lista(
                f"Sus recuerdos (los {len(ordenados)} con más peso)",
                [s.item(str(n.get("nombre", "(sin nombre)")),
                        f"{n.get('tipo', '')} · origen: {n.get('origen', '')}"
                        + (f" · {str(n['resumen'])[:120]}" if n.get("resumen") else ""),
                        [s.accion("Borrar", "memoria_borrar", {"uid": n["uid"]}, peligro=True,
                                  confirmar="¿Borrar este recuerdo? No se puede deshacer.")])
                 for n in ordenados]))
        return lista

    # ---------------------------------------------------------------- acciones
    def operar(self, operacion: str, datos: dict) -> str | None:
        if operacion == "memoria_alternar":
            if not isinstance(datos.get("activa"), bool):
                raise ErrorSeccion("Falta el valor del interruptor.")
            self._prefs.establecer("ajustes.memoriaActiva", datos["activa"])
            return "La memoria quedó " + ("encendida." if datos["activa"] else "apagada. Lo que ya había sigue guardado.")
        if operacion == "memoria_nube":
            if not isinstance(datos.get("activa"), bool):
                raise ErrorSeccion("Falta el valor del interruptor.")
            self._prefs.establecer(PERMISO_NUBE, "aceptada" if datos["activa"] else "solo_local")
            return ("Sus recuerdos podrán ir al modelo de nube." if datos["activa"]
                    else "Sus recuerdos ya no salen de este equipo.")
        if operacion == "memoria_ver":
            self._mostrar = True
            return None
        if operacion == "memoria_borrar":
            uid = datos.get("uid")
            if datos.get("confirmado") is not True or not isinstance(uid, str) or not uid:
                raise ErrorSeccion("Confirme que quiere borrar este recuerdo.")
            try:
                with self._memoria() as memoria:
                    borrado = memoria.borrar_nodo(uid)
            except MemoriaNoDisponible as error:
                raise ErrorSeccion(error.motivo) from None
            return "Recuerdo borrado." if borrado else "Ese recuerdo ya no existía."
        if operacion == "memoria_borrar_todo":
            if datos.get("confirmado") is not True or datos.get("frase") != FRASE_BORRAR_TODO:
                raise ErrorSeccion(f"Escriba {FRASE_BORRAR_TODO} para confirmar el borrado.")
            try:
                with self._memoria() as memoria:
                    getattr(memoria, "vaciar_cola", lambda: None)()
                    cantidad = sum(1 for n in memoria.listar_nodos() if memoria.borrar_nodo(n["uid"]))
            except MemoriaNoDisponible as error:
                raise ErrorSeccion(error.motivo) from None
            self._mostrar = False
            return f"Se borraron {cantidad} recuerdo(s)."
        if operacion == "memoria_exportar":
            frase = datos.get("frase")
            if datos.get("confirmado") is not True:
                raise ErrorSeccion("Confirme la frase de paso para crear la copia.")
            if not isinstance(frase, str) or len(frase) < MIN_FRASE_RECUPERACION:
                raise ErrorSeccion(f"La frase de paso debe tener al menos {MIN_FRASE_RECUPERACION} caracteres.")
            carpeta = self._carpeta()
            destino = carpeta / f"memoria-clave-{self._ahora().strftime('%Y%m%d-%H%M%S')}.json"
            try:
                escrito = self._exportar(destino, frase)
            except FileExistsError:
                raise ErrorSeccion("Ya existe una copia con ese nombre; inténtelo de nuevo.") from None
            except Exception as error:
                raise ErrorSeccion(f"No se pudo crear la copia ({type(error).__name__}). "
                                   "¿Existe ya una clave de memoria en este equipo?") from None
            return f"Copia creada en {escrito.parent.name}\\{escrito.name}. Guarde también su frase de paso."
        raise ErrorSeccion("Operación de memoria desconocida.")
