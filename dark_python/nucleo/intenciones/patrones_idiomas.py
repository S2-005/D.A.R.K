"""Órdenes habituales en inglés y urdu.

El gestor de intenciones reconoce el español; aquí están las mismas órdenes, frase entera y sin adivinar,
en los otros idiomas. Devuelve (acción, parámetros) o None: lo que no coincida lo decide el modelo.
"""
from __future__ import annotations

import re
from typing import Any

# Nombres de aplicaciones habituales, como las conoce el lanzador en español.
_APLICACIONES = {
    "calculator": "calculadora", "کیلکولیٹر": "calculadora", "notepad": "bloc de notas",
    "نوٹ پیڈ": "bloc de notas", "file explorer": "explorador de archivos", "settings": "configuración",
    "browser": "navegador", "براؤزر": "navegador", "کروم": "chrome",
}
# Lo que no es una aplicación ni música del PC: que lo resuelva el modelo, con su contexto.
_NO_ES_APP = re.compile(
    r"\b(?:tv|television|telly|file|files|folder|document|page|website|site|menu|overlay|image|photo|tasks?|it|"
    r"this|that|them|door|jar)\b|ٹی وی|فائل|فولڈر|صفحہ|ویب|^(?:اسے|یہ|وہ|اس کو)$", re.IGNORECASE)

_VOCATIVO = re.compile(r"^(?:(?:hey\s+|ok\s+)?dark|ڈارک)\b[\s,،]*", re.IGNORECASE)
_CORTESIA = re.compile(r"^(?:please|can you|could you|برائے مہربانی|براہ کرم|ذرا|میرے لیے)\s+|"
                       r"\s+(?:please|for me|براہ کرم)$", re.IGNORECASE)

_KARO = r"(?:کرو|کر دو|کریں|کر دیں|دو|دیں)"


def _app(accion: str, nombre: str) -> tuple[str, dict[str, Any]] | None:
    nombre = re.sub(r"^(?:the|my)\s+|^(?:app|program)\s+|\s+app$", "", nombre.strip(), flags=re.IGNORECASE)
    if len(nombre) < 2 or _NO_ES_APP.search(nombre):
        return None
    return accion, {"nombre": _APLICACIONES.get(nombre.lower(), nombre)}


def _musica(query: str):
    query = re.sub(r"^(?:(?:the|some)\s+)?(?:song|music)\s+|^(?:گانا|موسیقی)\s+", "", query.strip(), flags=re.IGNORECASE)
    return None if _NO_ES_APP.search(query) else ("reproducir_musica", {"query": query})


def _volumen(**params: Any):
    return "ajustar_volumen_musica", params


# El orden importa: «آواز بند کرو» y «گانا بند کرو» van antes que cerrar una aplicación.
_ORDENES = (
    (r"(?:what time is it(?: right)?(?: now)?|what(?:'s| is) the time|tell me the time)", lambda m: ("hora", {})),
    (r"(?:ابھی\s+)?(?:کیا وقت ہوا ہے|وقت کیا ہوا ہے|کیا ٹائم ہوا ہے|ٹائم کیا ہوا ہے)", lambda m: ("hora", {})),
    (r"(?:what(?:'s| is) (?:the date|today'?s date)|what day is (?:it|today))(?: today)?", lambda m: ("fecha", {})),
    (r"آج (?:کیا تاریخ|کون سا دن) ہے", lambda m: ("fecha", {})),
    (r"(?:turn (?:the )?volume up|turn up the volume|volume up|raise the volume|louder)|"
     rf"آواز (?:بڑھا(?:ؤ| دو| دیں)|(?:تیز|اونچی|زیادہ) {_KARO})", lambda m: _volumen(direccion="up")),
    (r"(?:turn (?:the )?volume down|turn down the volume|volume down|lower the volume|quieter)|"
     rf"آواز (?:کم|دھیمی|ہلکی) {_KARO}", lambda m: _volumen(direccion="down")),
    (rf"mute(?: the (?:music|sound))?|آواز بند {_KARO}", lambda m: _volumen(mute=True)),
    (r"unmute(?: the (?:music|sound))?|آواز (?:کھولو|کھول دو|چالو کرو)", lambda m: _volumen(mute=False)),
    (r"(?:set (?:the )?volume to|volume) (\d{1,3})(?:\s*(?:%|percent))?", lambda m: _volumen(nivel=int(m[1]))),
    (rf"آواز (\d{{1,3}})(?:\s*(?:%|فیصد))?(?: پر)? {_KARO}", lambda m: _volumen(nivel=int(m[1]))),
    (rf"(?:stop|turn off) (?:the )?(?:music|song)|(?:گانا|موسیقی) (?:بند|روک) ?{_KARO}", lambda m: ("detener_musica", {})),
    (r"(?:open|launch|start) (.+)", lambda m: _app("abrir_aplicacion", m[1])),
    (r"(?:close|quit|exit) (.+)", lambda m: _app("cerrar_aplicacion", m[1])),
    (r"(.+?) (?:کھولو|کھول دو|کھولیں|کھول دیں)", lambda m: _app("abrir_aplicacion", m[1])),
    (rf"(.+?) بند {_KARO}", lambda m: _app("cerrar_aplicacion", m[1])),
    (r"play (.+)", lambda m: _musica(m[1])),
    (r"(.+?) (?:چلاؤ|چلا دو|چلا دیں|لگاؤ|لگا دو|لگا دیں)", lambda m: _musica(m[1])),
    (r"(?:search (?:the web |the internet |online )?for|google|look up) (.+)", lambda m: ("investigar", {"query": m[1]})),
    (rf"(.+?) (?:(?:تلاش|سرچ) {_KARO}|ڈھونڈو|ڈھونڈ دو)", lambda m: ("investigar", {"query": m[1]})),
)
_COMPILADAS = tuple((re.compile(patron, re.IGNORECASE), accion) for patron, accion in _ORDENES)


def reconocer(texto: str) -> tuple[str, dict[str, Any]] | None:
    frase = " ".join((texto or "").replace("\u200f", "").split()).strip(" .!?۔؟")
    frase = _VOCATIVO.sub("", frase)
    for _ in range(2):
        frase = _CORTESIA.sub("", frase).strip(" ,،")
    for patron, accion in _COMPILADAS:
        coincide = patron.fullmatch(frase)
        if coincide:
            return accion(coincide)
    return None
