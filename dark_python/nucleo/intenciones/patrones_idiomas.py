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
    # Van primero: nombran su objeto y no deben caer en «abrir aplicación» ni en la búsqueda web.
    (r"(?:check|show)(?: me)? (?:my )?(?:new )?(?:e-?mails?|mail|inbox)|do i have (?:any )?(?:new )?e-?mails?|"
     rf"(?:میری )?(?:نئی )?ای میل(?:ز)? (?:چیک {_KARO}|دکھاؤ)", lambda m: ("revisar_correo", {})),
    (r"read (?:me )?(?:the |my )?(?:latest|last|newest) e-?mail|(?:آخری|تازہ) ای میل (?:پڑھو|پڑھ کر سناؤ|سناؤ)",
     lambda m: ("leer_correo", {})),
    (r"(?:what(?:'s| is)|do i have anything) on my (?:calendar|agenda|schedule)(?: for)?(?: (today|tomorrow))?",
     lambda m: ("consultar_agenda", {"cuando": "mañana" if (m[1] or "").lower() == "tomorrow" else "hoy"})),
    (r"(آج|کل) (?:میرے )?(?:کیلنڈر|شیڈول) میں کیا ہے",
     lambda m: ("consultar_agenda", {"cuando": "mañana" if m[1] == "کل" else "hoy"})),
    (r"(?:find|locate|search for) (?:the |my )?file (.+)", lambda m: ("buscar_archivo", {"nombre": m[1]})),
    (rf"(.+?) فائل (?:تلاش {_KARO}|ڈھونڈو|ڈھونڈ دو)", lambda m: ("buscar_archivo", {"nombre": m[1]})),
    (r"(?:show|find)(?: me)? (?:some )?(?:pictures|photos|images) of (.+)", lambda m: ("buscar_imagenes", {"query": m[1]})),
    (r"(.+?) کی (?:تصویریں|تصاویر) (?:دکھاؤ|دکھائیں|دکھا دو)", lambda m: ("buscar_imagenes", {"query": m[1]})),
    (r"open (.+?) in (?:the |my )?browser|(.+?) براؤزر میں (?:کھولو|کھول دو|کھولیں)",
     lambda m: ("abrir_en_navegador", {"consulta": m[1] or m[2]})),
    (r"what (?:are you|services are) connected(?: to)?|(?:آپ )?کس(?: چیز)? سے منسلک ہیں", lambda m: ("estado_conexiones", {})),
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


def _limpia(texto: str) -> str:
    """La frase sin puntuación final, sin «Dark» delante y sin fórmulas de cortesía."""
    frase = " ".join((texto or "").replace("\u200f", "").split()).strip(" .!?۔؟")
    frase = _VOCATIVO.sub("", frase)
    for _ in range(2):
        frase = _CORTESIA.sub("", frase).strip(" ,،")
    return frase


# --- Televisor ----------------------------------------------------------------
# Los analizadores de la tele (conexión, mando, rutas, Netflix) leen español. En vez de repetirlos
# por idioma, la frase se convierte aquí en la orden española equivalente.
_TV = r"(?:(?:the|my) )?(?:\w+ )??(?:tv|television|telly)"
_TVN = r"(?:(?:the|my) )?(?:(?P<{0}>\w+) )??(?:tv|television|telly)"
_TVU = r"(?:ٹی وی|ٹیلی ویژن)"
_DIGITOS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
            "seven": "7", "eight": "8", "nine": "9", "صفر": "0", "ایک": "1", "دو": "2", "تین": "3",
            "چار": "4", "پانچ": "5", "چھ": "6", "سات": "7", "آٹھ": "8", "نو": "9"}
_ORDINALES = {"first": "primera", "second": "segunda", "third": "tercera", "fourth": "cuarta",
              "پہلا": "primera", "دوسرا": "segunda", "تیسرا": "tercera", "چوتھا": "cuarta"}
_TECLAS = {"up": "arriba", "down": "abajo", "left": "izquierda", "right": "derecha", "ok": "ok",
           "back": "atrás", "home": "inicio", "اوپر": "arriba", "نیچے": "abajo", "بائیں": "izquierda",
           "دائیں": "derecha", "اوکے": "ok", "واپس": "atrás", "ہوم": "inicio"}
_PASO = rf"(?:(?:\d{{1,2}}) )?(?:{'|'.join(_TECLAS)})(?: (?:\d{{1,2}}) times)?"


def _tele(orden: str, m: re.Match) -> str:
    sala = next((v for k, v in m.groupdict().items() if k.startswith("sala") and v), None)
    return f"{orden} del {sala.lower()}" if sala else orden


def _teclas(m: re.Match) -> str:
    return " ".join("y" if p in ("and", "اور") else _TECLAS.get(p, p)
                    for p in m[0].lower().replace(",", " ").split() if p != "times")


_ORDENES_TV = (
    (rf"(?:connect|pair|add)(?: to)? (?:(?:a|the|my) )?(?:new )?(?:tv|television)|{_TVU} (?:جوڑو|(?:منسلک|کنیکٹ) {_KARO})",
     lambda m: "conecta la tele"),
    (rf"(?:turn|switch) off {_TVN.format("sala")}|(?:turn|switch) {_TVN.format("sala2")} off|{_TVU} (?:بند {_KARO})", lambda m: _tele("apaga la tele", m)),
    (rf"(?:turn|switch) on {_TVN.format("sala")}|(?:turn|switch) {_TVN.format("sala2")} on|wake {_TV}(?: up)?|{_TVU} (?:آن {_KARO}|چلاؤ|چلا دو)",
     lambda m: _tele("enciende la tele", m)),
    (rf"(?:turn|raise) {_TV}(?:'s)? volume up|(?:turn up|raise) {_TV}(?:'s)? volume|turn (?:up )?the volume (?:up )?on {_TV}|"
     rf"{_TVU} کی آواز (?:بڑھاؤ|بڑھا دو|(?:تیز|اونچی) {_KARO})", lambda m: "sube el volumen de la tele"),
    (rf"(?:turn|lower) {_TV}(?:'s)? volume down|(?:turn down|lower) {_TV}(?:'s)? volume|(?:turn down|lower) the volume on {_TV}|"
     rf"{_TVU} کی آواز (?:کم|دھیمی) {_KARO}", lambda m: "baja el volumen de la tele"),
    (rf"(?:set )?{_TV}(?:'s)? volume (?:to )?(?P<n>\d{{1,3}})|{_TVU} کی آواز (?P<u>\d{{1,3}}) {_KARO}",
     lambda m: f"pon el volumen de la tele en {m['n'] or m['u']}"),
    (rf"(?:un)?mute {_TV}|{_TVU} کی آواز (?:بند {_KARO}|کھولو)", lambda m: "silencia la tele"),
    (r"next channel|channel up|اگلا چینل(?: لگاؤ)?", lambda m: "siguiente canal"),
    (r"previous channel|channel down|پچھلا چینل(?: لگاؤ)?", lambda m: "canal anterior"),
    (r"(?:(?:change|switch|go) to )?channel (\d{1,4})|چینل (\d{1,4})(?: لگاؤ| لگا دو)?",
     lambda m: f"cambia al canal {m[1] or m[2]}"),
    (rf"(?:(?:switch|change|go) to )?hdmi ?(\d)|hdmi ?(\d) (?:لگاؤ|پر {_KARO})", lambda m: f"pon el hdmi {m[1] or m[2]}"),
    (rf"pause {_TV}|{_TVU} (?:روکو|روک دو)", lambda m: "pausa la tele"),
    (rf"(?:resume|unpause) {_TV}|{_TVU} دوبارہ چلاؤ", lambda m: "quita la pausa de la tele"),
    (rf"{_PASO}(?:(?:,| and| اور)? {_PASO})+|(?:\d{{1,2}} )(?:{'|'.join(_TECLAS)})", _teclas),
    (rf"(?:go|switch|move) to {_TV}|{_TVU} پر (?:آ جاؤ|آؤ|چلو)", lambda m: "pásate a la tele"),
    (r"(?:come|go) back to (?:the |my )?(?:computer|pc)|کمپیوٹر پر واپس (?:آؤ|آ جاؤ)", lambda m: "vuelve al pc"),
    (rf"open netflix on {_TV}|{_TVU} پر (?:netflix|نیٹ فلکس) (?:کھولو|لگاؤ)", lambda m: "abre netflix en la tele"),
    (rf"cancel|never mind|منسوخ {_KARO}|رہنے دو", lambda m: "cancela"),
    (rf"(?:try|search) again|دوبارہ (?:کوشش|تلاش) {_KARO}", lambda m: "intenta de nuevo"),
    (rf"(?:the )?({'|'.join(_ORDINALES)})(?: one| والا)?", lambda m: f"la {_ORDINALES[m[1].lower()]}"),
    (rf"(?:(?:{'|'.join(_DIGITOS)}) ){{3}}(?:{'|'.join(_DIGITOS)})",
     lambda m: "".join(_DIGITOS[p] for p in m[0].lower().split())),
    (r"(?:the )?ip(?: address)? is (\d{1,3}(?:\.\d{1,3}){3})", lambda m: f"la ip es {m[1]}"),
    (rf"save (?:the )?route|راستہ محفوظ {_KARO}", lambda m: "guarda la ruta"),
    (r"(up|down|left|right|ok|back|اوپر|نیچے|بائیں|دائیں)", _teclas),
    (rf"(?:where is {_TV}|what(?:'s| is) {_TV}(?:'s)? (?:ip|mac))|{_TVU} کا (?P<dato>ip|mac) (?:کیا ہے)",
     lambda m: f"cuál es la {'mac' if 'mac' in m[0].lower() else 'ip'} de la tele"),
    (r"my netflix profile is the (first|second|third|fourth)(?: one)?(?:,? (?:called|named) (.+))?",
     lambda m: f"mi perfil de netflix es el {_ORDINALES[m[1].lower()][:-1]}o" + (f", se llama {m[2]}" if m[2] else "")),
    (r"(?:i am|i'm) watching (.+?)(?:,? season (\d{1,2}))?(?:,? episode (\d{1,3}))?",
     lambda m: f"estoy viendo {m[1]}" + (f" temporada {m[2]}" if m[2] else "") + (f" capítulo {m[3]}" if m[3] else "")),
    (rf"cancel (?:the )?route|راستہ منسوخ {_KARO}", lambda m: "cancela la ruta"),
    (r"(?:record|start recording) (?:the )?route (.+)", lambda m: f"vamos a grabar la ruta {m[1]}"),
    (r"(?:run|play) (?:the )?route (.+)", lambda m: f"ejecuta la ruta {m[1]}"),
)
_COMPILADAS_TV = tuple((re.compile(patron, re.IGNORECASE), orden) for patron, orden in _ORDENES_TV)


def orden_de_tele(texto: str) -> str | None:
    """La orden española equivalente a una frase de tele en inglés o urdu; None si no es de la tele."""
    frase = _limpia(texto)
    for patron, orden in _COMPILADAS_TV:
        coincide = patron.fullmatch(frase)
        if coincide:
            return orden(coincide)
    return None


# --- Programador ---------------------------------------------------------------
# El gestor decide qué se pide sobre el código leyendo verbos españoles: se le entrega la orden
# en español y, detrás, las palabras de la persona, que son las que lee el programador.
_COSA = {"website": "una página web", "web site": "una página web", "web page": "una página web",
         "webpage": "una página web", "landing page": "una página web", "page": "una página web",
         "site": "una página web", "ویب سائٹ": "una página web", "ویب صفحہ": "una página web", "صفحہ": "una página web",
         "app": "una aplicación", "application": "una aplicación", "ایپ": "una aplicación",
         "program": "un programa", "پروگرام": "un programa", "game": "un juego web", "گیم": "un juego web"}
_UNA_COSA = "|".join(sorted(_COSA, key=len, reverse=True))
_DE_CODIGO = r"(?:page|website|site|app|program)"
_ORDENES_CODIGO = (
    (rf"(?:make|build|create|design|develop|write|code)(?: me)? (?:a|an) (?:[\w-]+ )??({_UNA_COSA})\b.*",
     lambda m, frase: f"crea {_COSA[m[1].lower()]}: {frase}"),
    (rf".*({_UNA_COSA}) (?:بناؤ|بنا دو|بنا دیں|بنائیں)", lambda m, frase: f"crea {_COSA[m[1].lower()]}: {frase}"),
    (rf"(?:undo|revert) (?:the )?(?:last )?(?:change|edit)s?|(?:آخری )?تبدیلی (?:واپس {_KARO}|ہٹاؤ)",
     lambda m, frase: "deshaz el último cambio"),
    (rf"(?:continue|carry on|keep going|resume)(?: with)? (?:the|my) {_DE_CODIGO}|(?:صفحہ|ویب سائٹ|ایپ|پروگرام) جاری رکھو",
     lambda m, frase: "sigue con la página"),
    (rf"(?:change|update|modify|fix|improve) (.+) (?:on|in|of) (?:the|my) {_DE_CODIGO}",
     lambda m, frase: f"cambia en la página: {frase}"),
    (rf"(?:ویب سائٹ|صفحہ|صفحے|ایپ|پروگرام) (?:میں|پر) .+ (?:بدلو|بدل دو|تبدیل {_KARO}|ٹھیک {_KARO})",
     lambda m, frase: f"cambia en la página: {frase}"),
)
_COMPILADAS_CODIGO = tuple((re.compile(patron, re.IGNORECASE), orden) for patron, orden in _ORDENES_CODIGO)


def orden_de_codigo(texto: str) -> str | None:
    """La orden de código en español para una frase en inglés o urdu; None si no es del programador."""
    frase = _limpia(texto)
    for patron, orden in _COMPILADAS_CODIGO:
        coincide = patron.fullmatch(frase)
        if coincide:
            return orden(coincide, frase)
    return None


def reconocer(texto: str) -> tuple[str, dict[str, Any]] | None:
    frase = _limpia(texto)
    for patron, accion in _COMPILADAS:
        coincide = patron.fullmatch(frase)
        if coincide:
            return accion(coincide)
    return None
