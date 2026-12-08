"""identidades/trato.py — cómo llama D.A.R.K. a la persona.

Hoy «señor» está escrito a mano en cientos de frases y en las reglas del modelo. En vez de
reescribirlas, el trato se aplica al final, justo antes de hablar y de pintar el texto: la palabra
«señor» se cambia por lo que la persona eligió en el Centro (`ajustes.trato`). Así vale igual para las
frases fijas y para lo que escribe el modelo, y no hay un segundo sitio donde olvidarse de él.

Solo cambia el vocativo. D.A.R.K. sigue hablando de usted (I-TUTEO de la guardia): «Listo, Andy.
¿Necesita algo más?». El nombre lo escribe la persona; D.A.R.K. nunca lo saca de la memoria ni lo
inventa, de modo que la regla I-NOMBRE de la guardia (nunca nombre propio) sigue valiendo para todo lo
que el modelo diga por su cuenta.

Cuántas veces se dice también se decide aquí (`DosisDeTrato`): de vez en cuando, nunca en dos
frases seguidas. Es la única pieza con estado; el resto son funciones puras.

Pura librería estándar: se prueba sin Núcleo.
"""
from __future__ import annotations

import re
import threading
import time
from typing import Any

MODOS = ("senor", "senora", "nombre", "ninguno")
TRATO_POR_DEFECTO: dict[str, str] = {"modo": "senor", "nombre": ""}
MAX_NOMBRE = 24

#: Letras (con tildes y ñ), espacios, apóstrofo, guion y punto: lo que cabe en un nombre. Sin cifras ni
#: marcas que el motor de voz leería raro, y sin saltos de línea.
_NOMBRE_VALIDO = re.compile(r"[^\W\d_]+(?:[ '’.\-][^\W\d_]+)*\.?", re.UNICODE)

_SENOR = re.compile(r"\bseñor\b", re.IGNORECASE)
# Quitar el vocativo sin dejar huecos: «, señor.» «señor, » «Lo siento señor, no» «Ya abrí Chrome, señor.»
_COMA_SENOR = re.compile(r",\s*señor\b(?=\s*[.,;:?!]|\s*$)", re.IGNORECASE)
_SENOR_FINAL = re.compile(r"\s+señor\b(?=\s*[,.;:?!]|\s*$)", re.IGNORECASE)
_SENOR_COMA = re.compile(r"\bseñor,\s*", re.IGNORECASE)
_SENOR_SUELTO = re.compile(r"\bseñor\b\s*", re.IGNORECASE)
_ESPACIO_ANTES_DE_SIGNO = re.compile(r"\s+([,.;:?!])")
_INICIO_DE_FRASE = re.compile(r"(^|[.!?¿¡]\s+)([a-záéíóúñ])")


def normalizar(trato: Any) -> dict[str, str]:
    """El trato guardado, validado. Lo inválido o incompleto vuelve a «señor»."""
    if not isinstance(trato, dict):
        return dict(TRATO_POR_DEFECTO)
    modo = trato.get("modo")
    if modo not in MODOS:
        return dict(TRATO_POR_DEFECTO)
    nombre = limpiar_nombre(trato.get("nombre"))
    if modo == "nombre" and not nombre:
        return dict(TRATO_POR_DEFECTO)
    return {"modo": modo, "nombre": nombre}


def limpiar_nombre(valor: Any) -> str:
    """El nombre tal cual lo escribió la persona, recortado; vacío si no es un nombre aceptable."""
    if not isinstance(valor, str):
        return ""
    texto = " ".join(valor.split())[:MAX_NOMBRE].strip()
    return texto if texto and _NOMBRE_VALIDO.fullmatch(texto) else ""


def vocativo(trato: Any) -> str:
    """Cómo se le llama: «señor», «señora», su nombre, o «» si no quiere trato."""
    t = normalizar(trato)
    if t["modo"] == "senora":
        return "señora"
    if t["modo"] == "nombre":
        return t["nombre"]
    if t["modo"] == "ninguno":
        return ""
    return "señor"


def _como_estaba(original: str, nuevo: str) -> str:
    """«Señor» al principio de frase pide «Señora» con mayúscula; el nombre se deja como se escribió."""
    return nuevo[:1].upper() + nuevo[1:] if original[:1].isupper() else nuevo


def aplicar_trato(texto: str, trato: Any) -> str:
    """Cambia el «señor» de `texto` por el trato elegido. Con «señor» (el de siempre) no toca nada."""
    if not texto or not _SENOR.search(texto):
        return texto
    t = normalizar(trato)
    quiere = vocativo(t)
    if quiere == "señor":
        return texto
    if quiere:
        if t["modo"] == "nombre":
            return _SENOR.sub(lambda m: quiere, texto)
        return _SENOR.sub(lambda m: _como_estaba(m.group(0), quiere), texto)
    # Sin trato: se quita el vocativo, y si el «señor» abría la frase se repone la mayúscula.
    sin = _COMA_SENOR.sub("", texto)
    sin = _SENOR_FINAL.sub("", sin)
    sin = _SENOR_COMA.sub("", sin)
    sin = _SENOR_SUELTO.sub("", sin)
    sin = _ESPACIO_ANTES_DE_SIGNO.sub(r"\1", sin).strip()
    return _INICIO_DE_FRASE.sub(lambda m: m.group(1) + m.group(2).upper(), sin)


#: Dos frases dichas con menos de esto entre una y otra son «seguidas». Pasado este rato, una frase
#: nueva empieza otra conversación y puede volver a llamarle «señor».
RESPIRO_TRATO_S = 45.0

#: «señor» usado como vocativo: lo sigue un signo o el final («Listo, señor.», «Lo siento señor, no»,
#: «¿Señor?»). «El señor Pérez» o «un señor le llamó» no es llamarle a usted y no se toca.
_NO_VOCATIVO = r"(?<!\bel)(?<!\bun)(?<!\bal)(?<!\bdel)"   # «el señor», «al señor»: no es llamarle
_VOCATIVO = re.compile(
    r"(?<!\bel )(?<!\bun )(?<!\bal )(?<!\bdel )\bseñor\b(?=\s*[,.;:?!…]|\s*$)", re.IGNORECASE)
# Cómo se quita sin dejar huecos, en este orden:
_V_COMA_FIN = re.compile(r",\s*señor\b(?=\s*[.;:?!…]|\s*$)", re.IGNORECASE)    # «Listo, señor.»
_V_ENTRE_COMAS = re.compile(r",\s*señor\s*,", re.IGNORECASE)                     # «Listo, señor, ya»
# «Señor, ¿está…?» y «¿Señor, está ahí?»: se va y la letra que queda delante sube a mayúscula.
_V_INICIO = re.compile(r"(^|(?<=[.!?…]\s))([¿¡]?)señor\s*,\s*([¿¡]?)(\w?)", re.IGNORECASE)
_V_ANTES_DE_COMA = re.compile(_NO_VOCATIVO + r"\s+señor\s*,", re.IGNORECASE)    # «Lo siento señor, no»
_V_FINAL = re.compile(_NO_VOCATIVO + r"\s+señor\b(?=\s*[.;:?!…]|\s*$)", re.IGNORECASE)  # «Hasta pronto señor.»


def sin_vocativos(texto: str) -> str:
    """`texto` sin el «señor» vocativo, con sus comas en su sitio.

    Solo se toca la mayúscula de la palabra que pasa a abrir la frase al quitar un «Señor, …»
    inicial: el resto del texto queda como estaba («p. ej. algo» no se convierte en «p. ej. Algo»).
    """
    sin = _V_COMA_FIN.sub("", texto)
    sin = _V_ENTRE_COMAS.sub(",", sin)
    sin = _V_INICIO.sub(lambda m: m.group(1) + m.group(2) + m.group(3) + m.group(4).upper(), sin)
    sin = _V_ANTES_DE_COMA.sub(",", sin)
    sin = _V_FINAL.sub("", sin)
    return _ESPACIO_ANTES_DE_SIGNO.sub(r"\1", sin)


class DosisDeTrato:
    """Cuándo se le llama «señor»: de vez en cuando, no en cada frase.

    El banco de frases y el modelo lo ponen en casi todo, y oírlo en cada frase es lo que suena a
    máquina. La regla se aplica al final, sobre lo que de verdad se va a decir, y vale igual para
    las frases fijas y para lo que escribe el modelo:

    - como mucho un «señor» por frase (se queda el primero);
    - nunca en dos frases seguidas: si la anterior lo llevaba y se dijo hace menos de
      `RESPIRO_TRATO_S`, en esta se quita;
    - una frase que no es más que el vocativo («¿Señor?») no se vacía nunca.

    Se dosifica «señor» antes de cambiarlo por el trato elegido, así que la regla vale también con
    «señora» o con el nombre. Se llama desde varios hilos (el del turno y el que habla el stream):
    el estado va bajo un candado.
    """

    def __init__(self, reloj=time.monotonic, respiro_s: float = RESPIRO_TRATO_S):
        self._reloj = reloj
        self._respiro_s = respiro_s
        self._lock = threading.Lock()
        self._previa_con_vocativo = False
        self._t_previa = float("-inf")

    def dosificar(self, frase):
        if not frase or not isinstance(frase, str):
            return frase
        with self._lock:
            ahora = self._reloj()
            seguida = self._previa_con_vocativo and ahora - self._t_previa < self._respiro_s
            primero = _VOCATIVO.search(frase)
            if primero is None:
                resultado = frase
            elif seguida:
                resultado = sin_vocativos(frase)
            else:
                resultado = frase[:primero.end()] + sin_vocativos(frase[primero.end():])
            if not re.search(r"\w", resultado):
                resultado = frase          # quitarlo no puede dejar la frase sin nada que decir
            self._previa_con_vocativo = _VOCATIVO.search(resultado) is not None
            self._t_previa = ahora
            return resultado


def trato_de_preferencias(preferencias: Any) -> dict[str, str]:
    """El trato que hay guardado en `ajustes.trato` (el de siempre si no hay o falla la lectura)."""
    try:
        return normalizar(preferencias.obtener("ajustes.trato"))
    except Exception:
        return dict(TRATO_POR_DEFECTO)
