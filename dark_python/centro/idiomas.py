"""Idioma de conversación de D.A.R.K.

Este es el único sitio que decide el idioma vigente. Se guarda en `setup/idioma.json`, que escriben
el instalador y el Centro: manda lo último que se eligió y, si no hay nada, español. Solo stdlib.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from . import rutas
from . import secciones as s

IDIOMAS = ("es", "en", "ur")
POR_DEFECTO = "es"
#: Cada idioma se nombra en sí mismo: quien no lee español tiene que reconocer el suyo.
NOMBRES = {"es": "Español", "en": "English", "ur": "اردو"}
_DERECHA_A_IZQUIERDA = frozenset({"ur"})

#: Textos que D.A.R.K. dice o enseña, por clave e idioma.
TEXTOS: dict[str, dict[str, str]] = {
    "idioma.titulo": {"es": "Idioma", "en": "Language", "ur": "زبان"},
    "idioma.guia": {
        "es": "Elija en qué idioma quiere que hablemos.",
        "en": "Choose the language you want us to speak.",
        "ur": "وہ زبان منتخب کیجیے جس میں آپ مجھ سے بات کرنا چاہتے ہیں۔",
    },
    "idioma.actual": {
        "es": "Con usted hablo en {nombre}.",
        "en": "I am speaking {nombre} with you.",
        "ur": "میں آپ سے {nombre} میں بات کر رہا ہوں۔",
    },
    "idioma.cambiado": {
        "es": "Listo, a partir de ahora hablo en español.",
        "en": "Done. From now on I will speak English.",
        "ur": "ٹھیک ہے، اب سے میں اردو میں بات کروں گا۔",
    },
    "idioma.detectar.si": {
        "es": "Si me habla o me escribe en otro de estos idiomas, cambio solo.",
        "en": "If you speak or write to me in another of these languages, I switch on my own.",
        "ur": "اگر آپ مجھ سے ان میں سے کسی دوسری زبان میں بات کریں یا لکھیں تو میں خود بدل جاتا ہوں۔",
    },
    "idioma.detectar.no": {
        "es": "No cambio de idioma por mi cuenta.",
        "en": "I do not switch languages on my own.",
        "ur": "میں خود سے زبان نہیں بدلتا۔",
    },
    "idioma.detectar.encender": {"es": "Detectar el idioma", "en": "Detect the language", "ur": "زبان خود پہچانیں"},
    "idioma.detectar.apagar": {"es": "No detectar", "en": "Do not detect", "ur": "خود نہ پہچانیں"},
    "idioma.oido": {
        "es": "Para oírle en este idioma, Windows necesita tenerlo instalado; si no, active Whisper en «Voz de entrada».",
        "en": "To hear you in this language, Windows needs it installed; otherwise turn on Whisper in “Voice input”.",
        "ur": "اس زبان میں آپ کو سننے کے لیے «آواز کا ان پٹ» میں Whisper چالو کیجیے۔",
    },
}


_INSTRUCCION = {
    "en": "IMPORTANT: reply only in English, whatever language the instructions above are written in. "
          "Address the person formally and never use the Spanish word «señor».",
    "ur": "IMPORTANT: reply only in Urdu, written in Urdu script, whatever language the instructions above are "
          "written in. Address the person formally as «آپ» and never use the Spanish word «señor».",
}


def instruccion_idioma() -> str:
    """Lo último que lee el modelo antes de redactar; en español no se añade nada."""
    return _INSTRUCCION.get(idioma_vigente(), "")


_INSTRUCCION_CODER = {
    "en": ('LANGUAGE OF WHAT YOU BUILD (overrides any instruction about Spanish): every text a person will see '
           '(titles, buttons, messages, sample content, dates, numbers) is written in English, with '
           '<html lang="en">. Wherever they say «en español», write in English. Code identifiers, file names and the keys these instructions require stay exactly as asked.'),
    "ur": ('LANGUAGE OF WHAT YOU BUILD (overrides any instruction about Spanish): every text a person will see '
           '(titles, buttons, messages, sample content) is written in Urdu, with <html lang="ur" dir="rtl">. Lay it out '
           'right to left using logical CSS properties (margin-inline, padding-inline, text-align: start) and a font '
           'stack that includes "Noto Nastaliq Urdu" and "Segoe UI". Wherever they say «en español», write in Urdu. Code identifiers, file names and the keys these '
           'instructions require stay exactly as asked.'),
}


def en_que_idioma() -> str:
    """El idioma de lo que se construye, como se nombra dentro de un pedido en español."""
    return {"en": "inglés", "ur": "urdu"}.get(idioma_vigente(), "español")


def instruccion_coder() -> str:
    """Se añade a lo que lee el modelo programador; en español, nada."""
    bloque = _INSTRUCCION_CODER.get(idioma_vigente())
    return f"\n\n{bloque}" if bloque else ""


# Textos fijos del código de los ejemplares (el coder reescribe los datos, no estos).
_ROTULOS_EJEMPLARES = (
    ('Acercar', 'Zoom in', 'قریب کریں'),
    ('Alejar', 'Zoom out', 'دور کریں'),
    ('Bicicleta desmontable', 'Take-apart bicycle', 'کھلنے والی سائیکل'),
    ('Cajón de discos. Usa las flechas para pasar las fundas', 'Record crate. Use the arrows to flip through the sleeves', 'ریکارڈ کا ڈبہ۔ کور پلٹنے کے لیے تیر استعمال کریں'),
    ('Cartel de la noche, con quien has elegido en grande', 'Poster of the night, with your pick shown large', 'رات کا پوسٹر، آپ کا انتخاب بڑا'),
    ('Cerrar', 'Close', 'بند کریں'),
    ('Cuántas', 'How many', 'کتنے'),
    ('Desmontar la bicicleta', 'Take the bicycle apart', 'سائیکل کھولیں'),
    ('Disco anterior', 'Previous record', 'پچھلا ریکارڈ'),
    ('Disco que asoma', 'Record peeking out', 'جھانکتا ریکارڈ'),
    ('Disco siguiente', 'Next record', 'اگلا ریکارڈ'),
    ('El pedido, en grande', 'The order, enlarged', 'آرڈر، بڑا کر کے'),
    ('Elegir noche', 'Choose a night', 'رات چنیں'),
    ('Filtrar las obras', 'Filter the works', 'کام چھانٹیں'),
    ('Grupos', 'Groups', 'گروپ'),
    ('Horario por escenarios', 'Schedule by stage', 'اسٹیج کے مطابق اوقات'),
    ('Horario. Desplázalo hacia los lados', 'Schedule. Scroll sideways', 'اوقات۔ دائیں بائیں سرکائیں'),
    ('Ordenar las obras', 'Sort the works', 'کام ترتیب دیں'),
    ('Piezas de la bicicleta', 'Bicycle parts', 'سائیکل کے پرزے'),
    ('Plano del mercado. Arrastra o usa las flechas para moverte', 'Market map. Drag or use the arrows to move', 'بازار کا نقشہ۔ گھسیٹیں یا تیر استعمال کریں'),
    ('Qué le pasa a tu animal', 'What is wrong with your pet', 'آپ کے جانور کو کیا ہوا ہے'),
    ('Tu lista de la compra', 'Your shopping list', 'آپ کی خریداری کی فہرست'),
    ('Tu mesa', 'Your table', 'آپ کی میز'),
    ('Una menos de', 'One less of', 'ایک کم:'),
    ('Una menos', 'One less', 'ایک کم'),
    ('Una más de', 'One more of', 'ایک اور:'),
    ('Una más', 'One more', 'ایک اور'),
    ('Unidades apartadas:', 'Reserved:', 'محفوظ تعداد:'),
    ('Uno menos', 'One less', 'ایک کم'),
    ('Uno más', 'One more', 'ایک اور'),
    ('Guardar', 'Reserve', 'محفوظ کریں'),
    ('Quitar uno:', 'Remove one:', 'ایک ہٹائیں:'),
    ('Quitar', 'Remove', 'ہٹائیں'),
    ('Escribe su nombre', 'Write their name', 'ان کا نام لکھیں'),
    ('A qué hora', 'What time', 'کس وقت'),
)


def pagina_en_su_idioma(archivos: dict[str, str]) -> dict[str, str]:
    """Las páginas copiadas de un ejemplar siguen diciendo que son españolas: devuelve las que cambian."""
    idioma = idioma_vigente()
    if idioma == POR_DEFECTO:
        return {}
    atributos = f'lang="{idioma}"' + (' dir="rtl"' if es_rtl(idioma) else "")
    indice = 1 if idioma == "en" else 2
    cambiadas = {}
    for ruta, contenido in archivos.items():
        nuevo = contenido
        if ruta.endswith((".html", ".htm")):
            nuevo = re.sub(r'(<html\b[^>]*?)\s+lang=["\']es[^"\']*["\']', lambda m: f"{m[1]} {atributos}", nuevo, count=1)
        if ruta.endswith((".html", ".htm", ".js")):
            for rotulo in _ROTULOS_EJEMPLARES:   # solo al empezar un texto: tras comillas o una etiqueta
                nuevo = re.sub(rf"""(?<=["'`>]){re.escape(rotulo[0])}(?![A-Za-zÁ-úñ])""", lambda _: rotulo[indice], nuevo)
        elif ruta.endswith(".css") and es_rtl(idioma):
            nuevo = re.sub(r"(text-align:\s*)(left|right)\b", lambda m: m[1] + ("start" if m[2] == "left" else "end"), nuevo)
        if nuevo != contenido:
            cambiadas[ruta] = nuevo
    return cambiadas


def texto(clave: str, idioma: str, **datos: Any) -> str:
    return TEXTOS[clave][idioma].format(**datos)


def es_rtl(idioma: str) -> bool:
    return idioma in _DERECHA_A_IZQUIERDA


def _guardado() -> str | None:
    try:
        elegido = json.loads(rutas.ruta_idioma_instalador().read_text(encoding="utf-8-sig"))["idioma"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return elegido if isinstance(elegido, str) and elegido in IDIOMAS else None


def idioma_vigente() -> str:
    return _guardado() or POR_DEFECTO


def deteccion_activa() -> bool:
    try:
        return bool(json.loads(rutas.ruta_idioma_instalador().read_text(encoding="utf-8-sig")).get("auto", True))
    except (OSError, ValueError, AttributeError):
        return True


def aplicar_deteccion(idioma: str | None) -> bool:
    """Cambia al idioma detectado si la detección está encendida. True si cambió."""
    if idioma not in IDIOMAS or not deteccion_activa() or idioma == idioma_vigente():
        return False
    _guardar(idioma)
    return True


_PALABRAS = {
    "en": frozenset("the you your what when where how why can could would will please is are am it this that these "
                    "my i of to and for with from have has do does did not open close play turn show tell make "
                    "find search done ready today now some all right yes sure okay ok got on one moment second "
                    "wait playing".split()),
    "es": frozenset("el la los las un una unos unas de del que en y o por para con mi mis tu su te se lo le "
                    "es son está estoy quiero puedes pon ponme abre cierra busca hazme dime oye gracias hola ya "
                    "señor listo qué cómo cuándo dónde no pude momento segundo enseguida vale".split()),
}
_ARABE = re.compile(r"[\u0600-\u06ff]")


def _cuenta(texto: str) -> tuple[list[str], int, int]:
    palabras = re.findall(r"[^\W\d_]+", (texto or "").lower())
    return palabras, sum(p in _PALABRAS["en"] for p in palabras), sum(p in _PALABRAS["es"] for p in palabras)


def _en_arabe(texto: str) -> bool:
    letras = [c for c in texto or "" if c.isalpha()]
    return bool(letras) and sum(bool(_ARABE.match(c)) for c in letras) > len(letras) / 2


def detectar_idioma(texto: str) -> str | None:
    """El idioma de una frase escrita, solo si está claro y tiene varias palabras."""
    if _en_arabe(texto):
        return "ur" if len(texto.split()) >= 3 else None
    palabras, en, es = _cuenta(texto)
    if len(palabras) < 4:
        return None
    if en >= 3 and not es:
        return "en"
    return "es" if es >= 3 and not en else None


def idioma_del_texto(texto: str, vigente: str) -> str:
    """Con qué voz se lee una frase: la del idioma en que está escrita; si no se sabe, la del elegido."""
    if _en_arabe(texto):
        return "ur"
    _palabras, en, es = _cuenta(texto)
    if not es and not en and re.search(r"[¿¡ñáéíóú]", texto or ""):
        es = 1
    if es > en:
        return "es"
    if en > es and (vigente != "es" or en >= 2):
        return "en"
    return "es" if vigente == "es" else "en"     # sin pistas: la voz urdu no lee letras latinas


def idioma_oido(codigo: str | None, probabilidad: float, texto: str) -> str | None:
    """El idioma que dice Whisper, solo con confianza alta y varias palabras. Hindi hablado es urdu aquí."""
    codigo = "ur" if codigo == "hi" else codigo
    if codigo not in IDIOMAS or probabilidad < 0.8 or len((texto or "").split()) < 3:
        return None
    return codigo


def _guardar(idioma: str, auto: bool | None = None) -> None:
    ruta = rutas.ruta_idioma_instalador()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    auto = deteccion_activa() if auto is None else auto
    temporal.write_text(json.dumps({"idioma": idioma, "auto": auto}), encoding="utf-8")
    os.replace(temporal, ruta)


#: Frases del primer arranque: español → (inglés, urdu). Lo que no esté sale en español.
FRASES: dict[str, tuple[str, str]] = {
    "Bienvenido, señor. Voy a dejarme listo con usted, paso a paso. Omita lo que quiera: todo se cambia después diciendo «centro de configuración». Pulse Siguiente cuando quiera continuar.":
        ("Welcome. I am going to get ready with you, step by step. Skip whatever you like: everything can be changed later by saying «centro de configuración». Press Next when you want to continue.",
         "خوش آمدید۔ میں آپ کے ساتھ قدم بہ قدم تیار ہوں گا۔ جو چاہیں چھوڑ دیں: بعد میں «centro de configuración» کہہ کر سب بدلا جا سکتا ہے۔ آگے بڑھنے کے لیے «اگلا» دبائیں۔"),
    "Esto es lo que veo de su equipo. Con ello le sugiero con qué modelos puedo pensar sin cargar su máquina.":
        ("This is what I see on your computer. Based on it I suggest which models I can think with without overloading your machine.",
         "آپ کے کمپیوٹر میں مجھے یہ نظر آ رہا ہے۔ اسی بنیاد پر میں بتاتا ہوں کہ کن ماڈلز کے ساتھ سوچ سکتا ہوں جو آپ کے کمپیوٹر پر بوجھ نہ بنیں۔"),
    "¿Cómo prefiere dejarme? La rápida me deja listo de una vez y solo le pide lo imprescindible; la personalizada recorre todos mis ajustes, menú por menú.":
        ("How would you like to set me up? The quick way gets me ready at once and only asks for the essentials; the custom way goes through all my settings, menu by menu.",
         "آپ مجھے کیسے ترتیب دینا چاہیں گے؟ فوری طریقہ صرف ضروری چیزیں پوچھ کر مجھے ایک بار میں تیار کر دیتا ہے؛ اپنی مرضی کا طریقہ میری تمام ترتیبات ایک ایک مینو سے گزرتا ہے۔"),
    "Antes de terminar, comprobemos que respondo y que me escucha bien. Si eligió una voz, necesito que la oiga al menos una vez.":
        ("Before finishing, let us check that I answer and that I hear you well. If you chose a voice, I need you to hear it at least once.",
         "ختم کرنے سے پہلے دیکھ لیں کہ میں جواب دیتا ہوں اور آپ کو ٹھیک سنتا ہوں۔ اگر آپ نے کوئی آواز چنی ہے تو ضروری ہے کہ اسے کم از کم ایک بار سن لیں۔"),
    "Listo, señor. Esto es lo que puedo hacer ahora y lo que me falta. Cuando quiera volver aquí, dígame «centro de configuración».":
        ("Done. This is what I can do now and what I still lack. Whenever you want to come back here, say «centro de configuración».",
         "ہو گیا۔ یہ وہ ہے جو میں اب کر سکتا ہوں اور جو ابھی باقی ہے۔ جب بھی یہاں واپس آنا چاہیں، «centro de configuración» کہیں۔"),
    "Aquí ve lo que puedo hacer ahora mismo y lo que me falta. Lo pendiente lo resolvemos en las demás secciones.":
        ("Here you see what I can do right now and what I still lack. We will sort out what is pending in the other sections.",
         "یہاں آپ دیکھتے ہیں کہ میں ابھی کیا کر سکتا ہوں اور کیا باقی ہے۔ باقی کام دوسرے حصوں میں مکمل کریں گے۔"),
    "Aquí guarda las claves de sus proveedores. Van directo al almacén seguro de Windows y yo nunca las muestro.":
        ("Here you keep your providers' keys. They go straight to the Windows secure store and I never show them.",
         "یہاں آپ اپنے فراہم کنندگان کی کلیدیں محفوظ کرتے ہیں۔ وہ سیدھی Windows کے محفوظ خانے میں جاتی ہیں اور میں انہیں کبھی نہیں دکھاتا۔"),
    "Elija cómo quiere configurarme (o use «Omitir este paso»).":
        ("Choose how you want to set me up (or use “Skip this step”).",
         "منتخب کریں کہ مجھے کیسے ترتیب دینا ہے (یا «یہ مرحلہ چھوڑیں» استعمال کریں)۔"),
    "Antes de terminar, pruebe la voz que eligió (o use «Omitir este paso»).":
        ("Before finishing, try the voice you chose (or use “Skip this step”).",
         "ختم کرنے سے پہلے اپنی منتخب آواز آزما لیں (یا «یہ مرحلہ چھوڑیں» استعمال کریں)۔"),
}


#: Claves de la carga del Centro que son identificadores, no texto para leer.
_IDENTIFICADORES = frozenset({"id", "operacion", "foco", "paso", "seccion", "tipo", "datos", "valor", "modelo", "eleccion"})


@lru_cache(maxsize=1)
def tabla() -> dict[str, tuple[str, str]]:
    """El catálogo completo: `traducciones.json` más las frases del primer arranque."""
    try:
        leido = json.loads((Path(__file__).with_name("traducciones.json")).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        leido = {}
    return {**{es: tuple(otras) for es, otras in leido.items()}, **FRASES}


#: En «{0} horas» y parecidas el hueco es un número: si no, se comerían cualquier frase que acabe así.
_DE_TIEMPO = re.compile(r"\{0\} (?:segundos|minutos?|horas|días)")


@lru_cache(maxsize=None)
def _patron(frase: str) -> re.Pattern[str]:
    # Guardadas: son más de las que `re` recuerda por su cuenta, y sin esto cada nombre de voz o modelo
    # las preparaba todas otra vez.
    hueco = r"\d+" if _DE_TIEMPO.fullmatch(frase) else ".*?"
    return re.compile("".join(f"(?P<h{p[1]}>{hueco})" if re.fullmatch(r"\{\d\}", p) else re.escape(p)
                              for p in re.split(r"(\{\d\})", frase)), re.S)


def traducir(frase: str, idioma: str | None = None) -> str:
    """La frase en `idioma`. Sin coincidencia exacta prueba las que tienen huecos ({0}, {1}…)."""
    idioma = idioma or idioma_vigente()
    if idioma not in ("en", "ur"):
        return frase
    indice, catalogo = 0 if idioma == "en" else 1, tabla()
    if frase in catalogo:
        return catalogo[frase][indice]
    # Un mensaje armado por partes: frase a frase, y solo si se conocen todas (nunca medio idioma).
    partes = re.split(r"(?<=[.!?])\s+", frase.strip())
    if len(partes) > 1:
        dichas = [traducir(p, idioma) for p in partes]
        if all(d != p for d, p in zip(dichas, partes)):
            return " ".join(dichas)
    # Las más largas primero: la plantilla más concreta gana.
    for es in sorted((c for c in catalogo if "{" in c), key=len, reverse=True):
        if len(re.sub(r"\{\d\}|\W", "", es)) < 3:
            continue
        hallado = _patron(es).fullmatch(frase)
        if hallado:
            salida = catalogo[es][indice]
            for nombre, valor in hallado.groupdict().items():
                salida = salida.replace("{" + nombre[1:] + "}", traducir(valor, idioma))
            return salida
    return frase


def traducir_carga(carga: Any, idioma: str | None = None) -> Any:
    """Traduce lo que el Centro manda a la pantalla, en un solo punto y sin tocar identificadores."""
    idioma = idioma or idioma_vigente()
    if idioma not in ("en", "ur"):
        return carga
    if isinstance(carga, str):
        return traducir(carga, idioma)
    if isinstance(carga, dict):
        return {k: v if k in _IDENTIFICADORES else traducir_carga(v, idioma) for k, v in carga.items()}
    if isinstance(carga, (list, tuple)):
        return [traducir_carga(v, idioma) for v in carga]
    return carga


class SeccionIdioma:
    """Sección «Idioma» del Centro (ver `secciones.SeccionBloques`)."""

    id = "idioma"
    prefijo = "idioma"

    def __init__(self, al_cambiar: Callable[[str], None] = lambda _idioma: None) -> None:
        self._al_cambiar = al_cambiar

    @property
    def titulo(self) -> str:
        return texto("idioma.titulo", idioma_vigente())

    @property
    def guia(self) -> str:
        return texto("idioma.guia", idioma_vigente())

    def bloques(self) -> list[dict[str, Any]]:
        vigente = idioma_vigente()
        auto = deteccion_activa()
        bloques = [s.parrafo(texto("idioma.actual", vigente, nombre=NOMBRES[vigente])),
                   s.acciones(*(s.accion(NOMBRES[i], "idioma_elegir", {"idioma": i}) for i in IDIOMAS)),
                   s.parrafo(texto("idioma.detectar.si" if auto else "idioma.detectar.no", vigente)),
                   s.acciones(s.accion(texto("idioma.detectar.apagar" if auto else "idioma.detectar.encender", vigente),
                                       "idioma_detectar", {"activa": not auto}))]
        if vigente != POR_DEFECTO:
            bloques.append(s.parrafo(texto("idioma.oido", vigente)))
        return bloques

    def operar(self, operacion: str, datos: dict) -> str:
        if operacion == "idioma_detectar":
            _guardar(idioma_vigente(), auto=bool(datos.get("activa")))
            vigente = idioma_vigente()
            return texto("idioma.detectar.si" if deteccion_activa() else "idioma.detectar.no", vigente)
        elegido = datos.get("idioma")
        if operacion != "idioma_elegir" or elegido not in IDIOMAS:
            raise s.ErrorSeccion("No reconozco ese idioma.")
        _guardar(elegido, auto=False)  # lo elegido a mano manda
        self._al_cambiar(elegido)
        return texto("idioma.cambiado", elegido)

    def limpiar(self) -> None:
        pass
