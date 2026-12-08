"""Secciones «Trato» y «Gestos» del Centro: cómo le llama D.A.R.K. y cómo se ve el espejo de sus manos.

Trato
  Guarda `ajustes.trato` (`{"modo", "nombre"}`, ver `nucleo/identidades/trato.py`). Solo cambia el
  vocativo: D.A.R.K. sigue hablando de usted. El nombre lo escribe la persona; no se saca de ninguna
  otra parte.

Gestos
  Guarda `ajustes.espejoGestos` (`"off"`, `"auto"`, `"siempre"`). El Núcleo lo publica al overlay, que
  pinta detrás de la interfaz el cuadro que ve la cámara, muy tenue y en espejo, y encima la mano
  marcada: sirve para coordinar la mano con el objeto que se quiere agarrar. La imagen no sale del
  equipo ni se guarda.
"""
from __future__ import annotations

from typing import Any, Callable

from nucleo.identidades import trato as tr

from . import secciones as s
from .secciones import ErrorSeccion

GUIA_TRATO = ("Aquí decide cómo le llamo. Sigo hablándole de usted: solo cambio la palabra con que me dirijo a usted, "
              "por ejemplo señor, señora o su nombre.")

#: (modo, etiqueta). «Por su nombre» tiene su propio botón porque pide el nombre.
MODOS_TRATO = (("senor", "Señor"), ("senora", "Señora"), ("ninguno", "Sin trato"))

FRASE_DE_EJEMPLO = "Listo, señor. ¿Necesita algo más, señor?"

GUIA_GESTOS = ("Aquí decide si le muestro en pantalla lo que ve mi cámara, con su mano marcada, para que coordine mejor "
               "la mano con lo que quiere agarrar. La imagen no sale de su equipo.")

#: (valor, etiqueta, explicación).
MODOS_ESPEJO = (
    ("off", "Apagado", "No muestro nada: los gestos funcionan igual."),
    ("auto", "Al aparecer las manos", "Se ve cuando la cámara ve sus manos y se va solo cuando dejan de verse."),
    ("siempre", "Siempre", "Se queda a la vista mientras los gestos estén activos."),
)


def modo_espejo(preferencias: Any) -> str:
    """El modo guardado, o «off» si no hay o no es válido. Lo lee el Núcleo para publicarlo al overlay."""
    try:
        valor = preferencias.obtener("ajustes.espejoGestos", "off")
    except Exception:
        return "off"
    return valor if valor in tuple(m for m, _, _ in MODOS_ESPEJO) else "off"


class SeccionTrato:
    id = "trato"
    titulo = "Trato"
    prefijo = "trato"
    guia = GUIA_TRATO

    def __init__(self, preferencias: Any, al_cambiar: Callable[[], None] = lambda: None) -> None:
        self._prefs, self._al_cambiar = preferencias, al_cambiar

    def limpiar(self) -> None:
        """Sin estado efímero."""

    def bloques(self) -> list[dict[str, Any]]:
        actual = tr.trato_de_preferencias(self._prefs)
        quien = tr.vocativo(actual)
        botones = [s.accion(("✓ " if actual["modo"] == modo else "") + etiqueta, "trato_modo", {"modo": modo})
                   for modo, etiqueta in MODOS_TRATO]
        etiqueta_nombre = "Por su nombre" if actual["modo"] != "nombre" else f"✓ Por su nombre ({actual['nombre']})"
        botones.append(s.accion(etiqueta_nombre, "trato_nombre",
                                pide_texto={"campo": "nombre", "etiqueta": "Su nombre (por ejemplo, Andy)",
                                            "oculto": False, "minimo": 1}))
        return [
            s.parrafo("Ahora le llamo: " + (f"«{quien}»." if quien else "de ninguna manera (sin trato).")),
            s.parrafo("Cómo quiere que le llame:"),
            s.acciones(*botones),
            s.parrafo("Así sonará: «" + tr.aplicar_trato(FRASE_DE_EJEMPLO, actual) + "»"),
            s.parrafo("Le sigo hablando de usted. El nombre queda solo en este equipo y solo lo uso para dirigirme a usted."),
        ]

    def operar(self, operacion: str, datos: dict) -> str | None:
        if operacion == "trato_modo":
            modo = datos.get("modo")
            if modo not in ("senor", "senora", "ninguno"):
                raise ErrorSeccion("Ese trato no existe.")
            self._guardar({"modo": modo, "nombre": tr.trato_de_preferencias(self._prefs)["nombre"]})
            return {"senor": "Seguiré llamándole señor.", "senora": "Desde ahora le llamo señora.",
                    "ninguno": "Dejo de llamarle de ninguna manera."}[modo]
        if operacion == "trato_nombre":
            nombre = tr.limpiar_nombre(datos.get("nombre"))
            if not nombre:
                raise ErrorSeccion(f"Escriba un nombre con letras (hasta {tr.MAX_NOMBRE}), sin cifras ni símbolos.")
            self._guardar({"modo": "nombre", "nombre": nombre})
            return f"Desde ahora le llamo {nombre}."
        raise ErrorSeccion("Operación de trato desconocida.")

    def _guardar(self, trato: dict[str, str]) -> None:
        self._prefs.establecer("ajustes.trato", tr.normalizar(trato))
        self._al_cambiar()


class SeccionGestos:
    id = "gestos"
    titulo = "Gestos"
    prefijo = "gestos"
    guia = GUIA_GESTOS

    def __init__(self, preferencias: Any, al_cambiar: Callable[[], None] = lambda: None) -> None:
        self._prefs, self._al_cambiar = preferencias, al_cambiar

    def limpiar(self) -> None:
        """Sin estado efímero."""

    def bloques(self) -> list[dict[str, Any]]:
        actual = modo_espejo(self._prefs)
        explicacion = next(e for m, _, e in MODOS_ESPEJO if m == actual)
        return [
            s.parrafo("Espejo de gestos: muestra lo que ve la cámara detrás de la interfaz, muy tenue y en espejo, "
                      "con su mano marcada, para coordinar la mano con el objeto."),
            s.acciones(*[s.accion(("✓ " if actual == m else "") + etiqueta, "gestos_espejo", {"modo": m})
                         for m, etiqueta, _ in MODOS_ESPEJO]),
            s.parrafo(explicacion),
            s.parrafo("Para verlo, cierre este menú y muéstreme la palma abierta un momento: así se activan los gestos. "
                      "La imagen de la cámara no sale de este equipo ni se guarda."),
        ]

    def operar(self, operacion: str, datos: dict) -> str | None:
        if operacion != "gestos_espejo":
            raise ErrorSeccion("Operación de gestos desconocida.")
        modo = datos.get("modo")
        if modo not in tuple(m for m, _, _ in MODOS_ESPEJO):
            raise ErrorSeccion("Ese modo del espejo no existe.")
        self._prefs.establecer("ajustes.espejoGestos", modo)
        self._al_cambiar()
        return {"off": "El espejo queda apagado.",
                "auto": "El espejo se verá cuando active los gestos y aparezcan sus manos.",
                "siempre": "El espejo se quedará a la vista mientras los gestos estén activos."}[modo]
