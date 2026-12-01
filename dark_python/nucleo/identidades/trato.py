"""identidades/trato.py — cómo llama D.A.R.K. a la persona.

Hoy «señor» está escrito a mano en cientos de frases y en las reglas del modelo. En vez de
reescribirlas, el trato se aplica al final, justo antes de hablar y de pintar el texto: la palabra
«señor» se cambia por lo que la persona eligió en el Centro (`ajustes.trato`). Así vale igual para las
frases fijas y para lo que escribe el modelo, y no hay un segundo sitio donde olvidarse de él.

Solo cambia el vocativo. D.A.R.K. sigue hablando de usted (I-TUTEO de la guardia): «Listo, Andy.
¿Necesita algo más?». El nombre lo escribe la persona; D.A.R.K. nunca lo saca de la memoria ni lo
inventa, de modo que la regla I-NOMBRE de la guardia (nunca nombre propio) sigue valiendo para todo lo
que el modelo diga por su cuenta.

Pura librería estándar, sin estado: se prueba sin Núcleo.
"""
from __future__ import annotations

import re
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


def trato_de_preferencias(preferencias: Any) -> dict[str, str]:
    """El trato que hay guardado en `ajustes.trato` (el de siempre si no hay o falla la lectura)."""
    try:
        return normalizar(preferencias.obtener("ajustes.trato"))
    except Exception:
        return dict(TRATO_POR_DEFECTO)
