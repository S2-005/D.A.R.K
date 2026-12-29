"""Gmail: avisos de correos nuevos y el correo por voz.

El enlace con Google (OAuth, token, permisos) es de `conexiones/`.

* Avisos: mientras el conector de Gmail esté conectado, cada minuto se
  pregunta por los no leídos de la bandeja que Gmail no clasificó como
  promociones, social o foros. Lo que ya estaba al arrancar no se avisa.
* Por voz: revisar y buscar («¿tengo correos nuevos?», «busca el correo de la
  universidad»), leer («léeme el correo de Ana»; si es largo, se resume) y
  responder («contéstale que sí voy»: el modelo redacta, el Núcleo lee la
  respuesta y solo la envía con un «sí»).
"""
from __future__ import annotations

from centro.idiomas import instruccion_idioma
import base64
import json
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from html import unescape
from typing import Callable

from avisos.notificaciones_windows import Notificacion
from conexiones.google import CuentaGoogle, ErrorGoogle

URL_GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
CONSULTA = ("in:inbox is:unread newer_than:2d "
            "-category:promotions -category:social -category:forums")


def remitente(cabecera_from: str) -> str:
    """«Ana Torres <ana@x.com>» → «Ana Torres»; sin nombre, la dirección."""
    texto = cabecera_from.strip()
    if "<" in texto:
        nombre = texto.split("<", 1)[0].strip().strip('"')
        if nombre:
            return nombre
        return texto.split("<", 1)[1].rstrip(">").strip()
    return texto


def como_notificacion(mensaje: dict) -> Notificacion:
    cabeceras = {h.get("name", "").lower(): h.get("value", "")
                 for h in mensaje.get("payload", {}).get("headers", [])}
    asunto = " ".join(cabeceras.get("subject", "").split())
    extracto = " ".join(str(mensaje.get("snippet", "")).split())
    return Notificacion(
        orden=0,
        app="Gmail",
        fuente="correo",
        titulo=remitente(cabeceras.get("from", "")) or "alguien",
        cuerpo=f"Asunto: {asunto}. {extracto}".strip(),
    )


class VigilanteGmail:
    def __init__(self, cuenta: CuentaGoogle, entregar: Callable[[Notificacion], None], *,
                 activo: Callable[[], bool],
                 al_perder_acceso: Callable[[str], None] | None = None,
                 cada_seg: float = 60.0, log=print):
        self._cuenta = cuenta
        self._entregar = entregar
        self._activo = activo
        self._al_perder = al_perder_acceso
        self._cada = cada_seg
        self._log = log
        self._parar = threading.Event()
        self._vistos: set[str] | None = None
        self._hilo: threading.Thread | None = None

    def iniciar(self) -> bool:
        if self._hilo is not None and self._hilo.is_alive():
            return True
        if not self._activo():
            self._log("[Avisos] Gmail no está conectado: fuente apagada.")
            return False
        self._parar.clear()
        self._vistos = None
        self._hilo = threading.Thread(target=self._bucle, daemon=True, name="avisos-gmail")
        self._hilo.start()
        return True

    def parar(self) -> None:
        self._parar.set()

    def _get(self, ruta: str, **params):
        return self._cuenta.pedir("GET", f"{URL_GMAIL}/{ruta}", params=params)

    def revisar(self) -> list[Notificacion]:
        """Una pasada: entrega los no leídos nuevos y los devuelve."""
        lista = self._get("messages", q=CONSULTA, maxResults=15)
        ids = [m["id"] for m in lista.get("messages", [])]
        if self._vistos is None:
            self._vistos = set(ids)   # lo que ya estaba no se avisa
            return []
        nuevas = []
        for mid in ids:
            if mid in self._vistos:
                continue
            self._vistos.add(mid)
            mensaje = self._get(f"messages/{mid}", format="metadata",
                                metadataHeaders=["From", "Subject"])
            n = como_notificacion(mensaje)
            nuevas.append(n)
            self._entregar(n)
        return nuevas

    def _bucle(self) -> None:
        self._log("[Avisos] vigilando Gmail.")
        while not self._parar.is_set():
            if not self._activo():
                self._log("[Avisos] Gmail desconectado: dejo de vigilar.")
                return
            try:
                self.revisar()
            except ErrorGoogle as e:
                self._log(f"[Avisos] Gmail: {e}")
                if self._al_perder is not None:
                    self._al_perder(str(e))
                return
            except Exception as e:
                self._log(f"[Avisos] Gmail no responde: {type(e).__name__}")
            self._parar.wait(self._cada)


# ================================================================ por voz
def _completar(proveedor, solicitud, timeout=25):
    """Dos intentos: si el modelo de nube agotó su cupo, el proveedor lo enfría
    y el segundo intento va al siguiente de la lista."""
    for intento in range(2):
        try:
            return proveedor.complete(solicitud, timeout=timeout)
        except Exception:
            if intento == 1:
                raise

@dataclass
class Correo:
    id: str
    hilo: str
    remitente: str
    direccion: str
    asunto: str
    extracto: str
    fecha: datetime | None = None
    message_id: str = ""
    referencias: str = ""
    cuerpo: str = ""
    etiquetas: list = field(default_factory=list)
    destinatario: str = ""
    destinatario_dir: str = ""

    @property
    def enviado(self) -> bool:
        """Lo escribió el usuario (está en Enviados)."""
        return "SENT" in self.etiquetas


def _cabeceras(mensaje: dict) -> dict:
    return {h.get("name", "").lower(): h.get("value", "")
            for h in mensaje.get("payload", {}).get("headers", [])}


def correo_de(mensaje: dict) -> Correo:
    c = _cabeceras(mensaje)
    nombre, direccion = parseaddr(c.get("from", ""))
    try:
        fecha = parsedate_to_datetime(c.get("date", "")).astimezone()
    except (TypeError, ValueError, IndexError):
        fecha = None
    return Correo(
        id=str(mensaje.get("id") or ""),
        hilo=str(mensaje.get("threadId") or ""),
        remitente=remitente(c.get("from", "")) or direccion or "alguien",
        direccion=direccion,
        asunto=" ".join(c.get("subject", "").split()) or "sin asunto",
        extracto=unescape(" ".join(str(mensaje.get("snippet", "")).split())),
        fecha=fecha,
        message_id=c.get("message-id", ""),
        referencias=c.get("references", ""),
        etiquetas=list(mensaje.get("labelIds") or []),
        destinatario=remitente(c.get("to", "").split(",")[0]),
        destinatario_dir=parseaddr(c.get("to", "").split(",")[0])[1],
    )


def buscar(cuenta, consulta: str, maximo: int = 5) -> list[Correo]:
    """Los correos de una búsqueda de Gmail, del más nuevo al más viejo."""
    lista = cuenta.pedir("GET", f"{URL_GMAIL}/messages",
                         params={"q": con_variantes(consulta), "maxResults": maximo})
    correos = []
    for m in lista.get("messages", [])[:maximo]:
        datos = cuenta.pedir("GET", f"{URL_GMAIL}/messages/{m['id']}", params={
            "format": "metadata",
            "metadataHeaders": ["From", "To", "Subject", "Date", "Message-ID", "References"]})
        correos.append(correo_de(datos))
    return correos


def _texto_de_parte(parte: dict) -> tuple[str, str]:
    """(texto plano, html) de una parte MIME, recorriendo las anidadas."""
    tipo = parte.get("mimeType", "")
    datos = (parte.get("body") or {}).get("data")
    if datos and tipo in ("text/plain", "text/html"):
        texto = base64.urlsafe_b64decode(datos + "=" * (-len(datos) % 4)).decode(
            "utf-8", "replace")
        return (texto, "") if tipo == "text/plain" else ("", texto)
    plano, html = "", ""
    for sub in parte.get("parts") or []:
        p, h = _texto_de_parte(sub)
        plano, html = plano or p, html or h
    return plano, html


_RE_CITA = re.compile(r"^(?:El|On)\s.{5,200}(?:escribió|wrote):\s*$", re.MULTILINE)


def limpiar_cuerpo(plano: str, html: str = "") -> str:
    """El texto que se lee: sin lo citado del correo anterior ni la firma."""
    if not plano and html:
        plano = re.sub(r"<(?:br|/p|/div)[^>]*>", "\n", html, flags=re.IGNORECASE)
        plano = unescape(re.sub(r"<[^>]+>", " ", plano))
    corte = _RE_CITA.search(plano)
    if corte:
        plano = plano[:corte.start()]
    lineas = []
    for linea in plano.splitlines():
        if linea.strip() in ("--", "-- "):
            break                         # firma
        if linea.lstrip().startswith(">"):
            continue                      # cita
        lineas.append(linea.strip())
    return " ".join(" ".join(lineas).split())


def leer(cuenta, correo_id: str) -> Correo:
    datos = cuenta.pedir("GET", f"{URL_GMAIL}/messages/{correo_id}",
                         params={"format": "full"})
    correo = correo_de(datos)
    correo.cuerpo = limpiar_cuerpo(*_texto_de_parte(datos.get("payload") or {}))
    return correo


# ---------------------------------------------------------------- hablarlo
def _cuando(fecha: datetime | None, ahora: datetime) -> str:
    if fecha is None:
        return ""
    dias = (ahora.date() - fecha.date()).days
    if dias == 0:
        return f"hoy a las {fecha:%H:%M}"
    if dias == 1:
        return "ayer"
    if dias < 7:
        return f"hace {dias} días"
    return f"el {fecha.day}/{fecha.month}"


def frase_lista(correos: list[Correo], vacio: str, ahora: datetime | None = None) -> str:
    """«Tiene 3 correos: 1, de Ana Torres, «Examen», hoy a las 10:12; …»."""
    if not correos:
        return vacio
    ahora = ahora or datetime.now().astimezone()
    partes = []
    for i, c in enumerate(correos, 1):
        cuando = _cuando(c.fecha, ahora)
        partes.append(f"{i}, de {c.remitente}, «{c.asunto}»" + (f", {cuando}" if cuando else ""))
    if len(partes) == 1:
        return f"Tiene un correo: {partes[0][3:]}. ¿Se lo leo?"
    return (f"Tiene {len(partes)} correos. " + "; ".join(partes)
            + ". ¿Cuál le leo?")


#: Más largo que esto, se resume antes de leerlo.
MAX_LEER = 450

INSTRUCCIONES_RESUMEN = """Resume este correo para decírselo en voz alta al
usuario, en español, tratándole de usted, en dos o tres frases: de qué trata y
si pide algo o hay una fecha. No digas quién escribe ni el asunto (ya se
dijeron). Sin saludo ni comillas."""

_RE_PIDE_RESUMEN = re.compile(
    r"\bde\s+qu[eé]\s+(?:se\s+)?(?:trat\w*|iba|va|fue|era|es|habl\w*)|\bres[uú]m\w*"
    r"|\bqu[eé]\s+(?:dec[ií]a|dijo)\b", re.IGNORECASE)


def pide_resumen(texto: str) -> bool:
    """«De qué trataba», «de qué fue», «qué decía», «resúmeme…»."""
    return bool(_RE_PIDE_RESUMEN.search(texto))


#: Más corto que esto, ni pedido se resume: se lee tal cual.
MIN_RESUMIR = 160


def frase_lectura(correo: Correo, proveedor=None, resumir: bool = False) -> str:
    """Cómo se lee un correo: corto, tal cual; largo (o si se pide «de qué
    trata»), resumido."""
    cuerpo = correo.cuerpo or correo.extracto
    if correo.enviado:
        para = f" a {correo.destinatario}" if correo.destinatario else ""
        inicio = f"Usted le escribió{para} sobre «{correo.asunto}»."
    else:
        inicio = f"{correo.remitente} le escribe sobre «{correo.asunto}»."
    if not cuerpo:
        return inicio + " El correo no tiene texto."
    largo = len(cuerpo) > MAX_LEER or (resumir and len(cuerpo) > MIN_RESUMIR)
    if not largo or proveedor is None:
        if len(cuerpo) > MAX_LEER:
            cuerpo = cuerpo[:MAX_LEER].rsplit(" ", 1)[0] + "…"
        return f"{inicio} Dice: {cuerpo}"
    try:
        from proveedores.llm.contrato import ChatRequest

        resumen = _completar(proveedor, ChatRequest(
            model="",
            messages=[{"role": "system", "content": f"{INSTRUCCIONES_RESUMEN}\n{instruccion_idioma()}".rstrip()},
                      {"role": "user", "content": (
                          f"De: {correo.remitente}\nAsunto: {correo.asunto}\n\n{cuerpo[:4000]}")}],
            options={"temperature": 0.2},
        ), timeout=25).content.strip()
        if resumen:
            return f"{inicio} En resumen: {resumen}"
    except Exception:
        pass
    return f"{inicio} Dice: {cuerpo[:MAX_LEER].rsplit(' ', 1)[0]}…"


# ---------------------------------------------------------------- buscar
INSTRUCCIONES_BUSQUEDA = """Conviertes un pedido en español en una búsqueda de Gmail.
Responde SOLO con JSON: {"q": str}
- Usa los operadores de Gmail: from:, subject:, newer_than:, is:unread, has:attachment.
- «de Ana» → from:Ana. «de la universidad» → from:universidad OR universidad.
- «con Andrés Buriticá» (la conversación, en los dos sentidos) →
  from:"Andrés Buriticá" OR to:"Andrés Buriticá".
- «el último», «dime de qué trataba» no son parte de la búsqueda.
- «sobre la matrícula» → matrícula. «nuevos», «sin leer» → is:unread.
- «de hoy» → newer_than:1d. «de esta semana» → newer_than:7d.
- Si no pide nada concreto: "in:inbox".
"""

_RE_DE_ALGUIEN = re.compile(
    r"\b(?:de|del)\s+(?:la\s+|el\s+)?(?!qu[eé]\b)"
    r"([a-záéíóúñ0-9.@_-]+(?:\s+(?!qu[eé]\b|y\b)[a-záéíóúñ][a-záéíóúñ]+)?)",
    re.IGNORECASE)
#: «mi último correo con Andrés Buriticá»: la conversación, en los dos sentidos.
_RE_CON_ALGUIEN = re.compile(
    r"\bcon\s+(?!el\s+asunto)"
    r"([a-záéíóúñ0-9.@_-]+(?:\s+(?!y\b|que\b|de\b)[a-záéíóúñ][a-záéíóúñ]+)?)",
    re.IGNORECASE)
_RE_NUEVOS = re.compile(r"\b(?:nuevos?|sin\s+leer|no\s+le[ií]dos?)\b", re.IGNORECASE)
#: «Ana me mandó un correo», «¿me escribió Ana?»: alguien concreto.
#: Quien va antes («Ana me mandó») o después («me escribió Ana») del verbo.
_RES_REMITENTE_VERBO = (
    re.compile(r"\b([A-Za-zÁÉÍÓÚÑáéíóúñ][\wáéíóúñ]+)\s+me\s+(?:mand|escrib|envi)\w*", re.IGNORECASE),
    re.compile(r"\bme\s+(?:mand|escrib|envi)\w*\s+([A-Za-zÁÉÍÓÚÑáéíóúñ][\wáéíóúñ]+)", re.IGNORECASE),
)
_NO_SON_REMITENTE = {"alguien", "nadie", "quien", "quién", "algo", "un", "una", "el", "la",
                     "algún", "algun", "correo", "mail", "email", "ya", "hoy", "qué", "que",
                     "en", "por", "lo", "eso", "esto", "mi", "su", "dark", "dime", "cuando"}


def _remitente_nombrado(texto: str) -> str:
    for patron in _RES_REMITENTE_VERBO:
        for m in patron.finditer(texto):
            if m.group(1).lower() not in _NO_SON_REMITENTE:
                return m.group(1)
    return ""
_RE_ESPECIFICO = re.compile(
    r"\b(?:de|del|sobre|acerca|con|que\s+diga)\b(?!\s+qu[eé]\b)", re.IGNORECASE)


def consulta_de(texto: str, proveedor=None) -> tuple[str, bool]:
    """(búsqueda de Gmail, es_general). Lo general («¿tengo correos nuevos?»)
    no gasta el modelo: son los importantes sin leer, como los avisos."""
    quien = _remitente_nombrado(texto)
    if quien:
        return f"from:({quien})", False
    if not _RE_ESPECIFICO.search(texto):
        if _RE_NUEVOS.search(texto) or not re.search(r"\bbusca", texto, re.IGNORECASE):
            return CONSULTA.replace(" newer_than:2d", " newer_than:7d"), True
    if proveedor is not None:
        try:
            from proveedores.llm.contrato import ChatRequest

            r = _completar(proveedor, ChatRequest(
                model="",
                messages=[{"role": "system", "content": INSTRUCCIONES_BUSQUEDA},
                          {"role": "user", "content": texto[:300]}],
                response_format="json", options={"temperature": 0},
            ), timeout=15).content
            q = str(json.loads(r[r.find("{"):r.rfind("}") + 1]).get("q") or "").strip()
            if q:
                return q, False
        except Exception:
            pass
    m = _RE_CON_ALGUIEN.search(texto)
    if m:
        return f'from:"{m.group(1)}" OR to:"{m.group(1)}"', False
    m = _RE_DE_ALGUIEN.search(texto)
    return (f"from:({m.group(1)})" if m else "in:inbox"), False


# ---------------------------------------------------------------- responder
INSTRUCCIONES_RESPUESTA = """Redactas la respuesta a un correo en nombre del usuario.
Recibes el correo original y lo que el usuario quiere contestar.
- En español, breve y natural, en primera persona del usuario.
- Saluda por el nombre de pila del remitente si se sabe; despedida corta, sin firmar con nombre.
- No inventes datos, fechas ni compromisos que el usuario no dijo.
Responde SOLO con el cuerpo del correo."""


def redactar_respuesta(proveedor, correo: Correo, pedido: str) -> str:
    from proveedores.llm.contrato import ChatRequest

    r = _completar(proveedor, ChatRequest(
        model="",
        messages=[{"role": "system", "content": INSTRUCCIONES_RESPUESTA},
                  {"role": "user", "content": (
                      f"Correo de {correo.remitente}, asunto «{correo.asunto}»:\n"
                      f"{(correo.cuerpo or correo.extracto)[:2000]}\n\n"
                      f"El usuario quiere contestar: {pedido[:500]}")}],
        options={"temperature": 0.3},
    ), timeout=25)
    cuerpo = r.content.strip().strip("«»\"")
    if not cuerpo:
        raise ValueError("respuesta vacía")
    return cuerpo


URL_SUBIDA = "https://gmail.googleapis.com/upload/gmail/v1/users/me/messages/send"
#: Hasta aquí el correo viaja dentro del JSON (y conserva el hilo); más grande,
#: por el endpoint de subida, que admite hasta 35 MB.
MAX_EN_JSON = 3 * 1024 * 1024


def _enviar(cuenta, m: EmailMessage, hilo: str = "", adjuntos=None) -> dict:
    """Envía el mensaje con sus adjuntos: [(contenido, nombre, tipo MIME)]."""
    for datos, nombre, tipo in adjuntos or []:
        principal, _, secundario = (tipo or "application/octet-stream").partition("/")
        m.add_attachment(datos, maintype=principal, subtype=secundario or "octet-stream",
                         filename=nombre)
    crudo = m.as_bytes()
    if len(crudo) > MAX_EN_JSON:
        return cuenta.pedir("POST", URL_SUBIDA, params={"uploadType": "media"}, data=crudo,
                            cabeceras={"Content-Type": "message/rfc822"})
    cuerpo = {"raw": base64.urlsafe_b64encode(crudo).decode().rstrip("=")}
    if hilo:
        cuerpo["threadId"] = hilo
    return cuenta.pedir("POST", f"{URL_GMAIL}/messages/send", json=cuerpo)


def enviar_respuesta(cuenta, correo: Correo, cuerpo: str, adjuntos=None) -> dict:
    """Responde en el mismo hilo (Re:, In-Reply-To, References)."""
    m = EmailMessage()
    m["To"] = correo.direccion
    asunto = correo.asunto if correo.asunto != "sin asunto" else ""
    m["Subject"] = asunto if asunto.lower().startswith("re:") else f"Re: {asunto}".strip()
    if correo.message_id:
        m["In-Reply-To"] = correo.message_id
        m["References"] = f"{correo.referencias} {correo.message_id}".strip()
    m.set_content(cuerpo)
    return _enviar(cuenta, m, correo.hilo, adjuntos)


# ---------------------------------------------------------------- referencias
_ORDINALES = {"primero": 1, "primer": 1, "uno": 1, "1": 1, "segundo": 2, "dos": 2, "2": 2,
              "tercero": 3, "tercer": 3, "tres": 3, "3": 3, "cuarto": 4, "cuatro": 4,
              "4": 4, "quinto": 5, "cinco": 5, "5": 5}


# ---------------------------------------------------------------- correo nuevo
def _plano(texto: str) -> str:
    import unicodedata

    forma = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in forma if unicodedata.category(c) != "Mn")


def _es_la_persona(nombre: str, mostrado: str, direccion: str) -> bool:
    """Todas las palabras del nombre dicho están en el nombre o la dirección
    (sin tildes): «Andres Buritica» es «Andrés Buriticá <aburitica@…>»."""
    donde = _plano(f"{mostrado} {direccion}")
    palabras = [p for p in re.split(r"[\s.]+", _plano(nombre)) if len(p) > 2]
    return bool(palabras) and all(re.search(rf"\b{re.escape(p)}", donde) for p in palabras)


_TILDES = {"a": "á", "e": "é", "i": "í", "o": "ó", "u": "ú"}


def variantes(palabra: str) -> list[str]:
    """La palabra sin tildes y con una tilde en cada vocal posible: la búsqueda
    de Gmail distingue «Buritica» de «Buriticá», y por voz no llegan tildes."""
    base = _plano(palabra)
    salida = [base]
    for i, letra in enumerate(base):
        if letra in _TILDES:
            salida.append(base[:i] + _TILDES[letra] + base[i + 1:])
    return salida


def _campo_con_variantes(campo: str, nombre: str) -> str:
    """«from», «Andres Buritica» → «(from:(andres OR andrés) from:(buritica OR …))»."""
    if "@" in nombre:
        return f"{campo}:{nombre}"
    palabras = [p for p in re.split(r"\s+", nombre.strip()) if len(p) > 1][:3]
    if not palabras:
        return f'{campo}:"{nombre}"'
    return "(" + " ".join(f"{campo}:({' OR '.join(variantes(p))})" for p in palabras) + ")"


_RE_CAMPO_PERSONA = re.compile(r'\b(from|to):(?:"([^"]+)"|\(([^()]+)\)|([^\s()"]+))')


def con_variantes(consulta: str) -> str:
    """Cada from:/to: de una búsqueda, con y sin tildes (Gmail las distingue)."""
    def cambiar(m):
        nombre = m.group(2) or m.group(3) or m.group(4)
        if " OR " in nombre:
            return m.group(0)   # ya viene con alternativas
        return _campo_con_variantes(m.group(1), nombre)
    return _RE_CAMPO_PERSONA.sub(cambiar, consulta)


_RE_DIRECCION = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
#: «ana punto perez arroba gmail punto com» (como llega por voz).
_RE_DIRECCION_HABLADA = re.compile(
    r"\b([\w-]+(?:\s+(?:punto|gui[oó]n(?:\s+bajo)?)\s+[\w-]+)*)\s+arroba\s+"
    r"([\w-]+(?:\s+punto\s+[\w-]+)+)\b", re.IGNORECASE)


def direccion_hablada(texto: str) -> str:
    """Pasa una dirección dictada a escrita: «ana punto perez arroba gmail punto
    com» → «ana.perez@gmail.com». El resto de la frase queda igual."""
    def unir(parte: str) -> str:
        parte = re.sub(r"\s+gui[oó]n\s+bajo\s+", "_", parte, flags=re.IGNORECASE)
        parte = re.sub(r"\s+gui[oó]n\s+", "-", parte, flags=re.IGNORECASE)
        return re.sub(r"\s+punto\s+", ".", parte, flags=re.IGNORECASE).lower()

    return _RE_DIRECCION_HABLADA.sub(lambda m: f"{unir(m.group(1))}@{unir(m.group(2))}", texto)


def direccion_en(texto: str) -> str:
    m = _RE_DIRECCION.search(direccion_hablada(texto))
    return m.group(0).lower() if m else ""


def direccion_de(cuenta, nombre: str, agenda=None) -> tuple[str, str] | None:
    """(nombre, dirección) de alguien: primero en sus contactos de Google (si
    `agenda` está), luego entre la gente con la que se ha escrito, la más
    reciente. None si no aparece: no se adivina una dirección. Si ya viene la
    dirección, se busca su nombre (o se usa la dirección tal cual)."""
    if agenda is not None and not direccion_en(nombre):
        try:
            encontrado = agenda.correo_de(nombre)
        except Exception:
            encontrado = None
        if encontrado:
            return encontrado
    direccion = direccion_en(nombre)
    if direccion:
        try:
            for c in buscar(cuenta, f"from:{direccion} OR to:{direccion}", maximo=3):
                if c.direccion.lower() == direccion and "@" not in c.remitente:
                    return c.remitente, direccion
                if c.destinatario_dir.lower() == direccion and c.destinatario \
                        and "@" not in c.destinatario:
                    return c.destinatario, direccion
        except Exception:
            pass
        return direccion, direccion
    for c in buscar(cuenta, f'from:"{nombre}" OR to:"{nombre}"', maximo=8):
        if c.enviado:
            if c.destinatario_dir and _es_la_persona(nombre, c.destinatario, c.destinatario_dir):
                return c.destinatario or nombre, c.destinatario_dir
        elif _es_la_persona(nombre, c.remitente, c.direccion):
            return c.remitente, c.direccion
    return None


def con_nombre_real(texto: str, real: str) -> str:
    """Escribe cada palabra del nombre como aparece en sus correos: por voz
    llega «Andres» y el correo debe decir «Andrés»."""
    for palabra in re.split(r"\s+", real.strip()):
        if len(palabra) > 2 and _plano(palabra) != palabra.lower():
            texto = re.sub(rf"\b{re.escape(_plano(palabra))}\b",
                           lambda m: palabra if m.group(0)[:1].isupper() else palabra.lower(),
                           texto, flags=re.IGNORECASE)
    return texto


def nombre_usuario(cuenta) -> str:
    """El nombre con que el usuario firma, tomado de su último correo enviado."""
    try:
        enviados = buscar(cuenta, "in:sent", maximo=1)
    except Exception:
        return ""
    if enviados and enviados[0].remitente and "@" not in enviados[0].remitente:
        return enviados[0].remitente
    return ""


INSTRUCCIONES_NUEVO = """Redactas un correo nuevo en nombre del usuario, a partir de lo que pide.
Responde SOLO con JSON: {"para": str, "asunto": str, "cuerpo": str, "adjunto": str}
- "adjunto": si pide mandar o adjuntar un archivo o documento («mándale el informe de
  física», «con la presentación del proyecto adjunta»), cómo lo nombra («informe de
  física»); si no, "". Si hay adjunto, el cuerpo dice que va adjunto (sin inventar su
  contenido).
- "para": a quién va, tal como lo nombra («Andres Buritica», «la profesora Gómez»), o su
  dirección de correo si la dice (tal cual, sin cambiarla).
- "asunto": corto y claro, sin «Re:».
- "cuerpo": en español, natural y cordial, en primera persona del usuario; saluda al
  destinatario por su nombre (si solo hay una dirección, «Hola,» sin nombre); breve
  (de 3 a 6 frases). Respeta el sentido y el tiempo de lo que dice el usuario: «que
  llego tarde» es que va a llegar tarde (no que ya llegó). No añadas detalles que el
  usuario no dijo ni supongas cómo pasó algo («gracias por el libro» no es «por el
  libro que me enviaste» ni opina sobre el libro). No inventes datos concretos que
  el usuario no dio (fechas, cifras, compromisos).
- NUNCA dejes huecos ni marcadores para rellenar («[tu rol]», «[nombre]», «XXX»): si
  no sabes un dato, no lo menciones.
- Firma: {firma}
"""

#: Lo que se añade al pedido cuando el correo lo escribe D.A.R.K.
VOZ_DARK = """
IMPORTANTE: este correo NO lo escribe el usuario, lo escribe D.A.R.K. en primera persona.
D.A.R.K. es el asistente personal de inteligencia artificial de {usuario}: vive en su
computador y le ayuda por voz con su correo, su agenda, sus recordatorios y sus tareas.
«Quién eres», «qué haces», «preséntate» se refieren a D.A.R.K., no al usuario. Habla de
{usuario} en tercera persona y firma «D.A.R.K., asistente de {usuario}»."""

#: «Explícale quién eres», «preséntate», «habla como Dark», «no hables por mí»:
#: el correo lo escribe D.A.R.K., no el usuario.
_RE_VOZ_DARK = re.compile(
    r"\b(?:qui[eé]n\s+eres|qu[eé]\s+eres|qu[eé]\s+haces|pres[eé]ntate|pres[eé]ntale|"
    r"como\s+dark|habla\s+t[uú]|hablando\s+t[uú]|de\s+tu\s+parte|en\s+tu\s+nombre|"
    r"no\s+hables\s+(?:como\s+yo|por\s+m[ií]|en\s+mi\s+nombre)|"
    r"yo\s+no\s*,?\s*t[uú]\b|firma\s+t[uú]|f[ií]rmalo\s+t[uú])", re.IGNORECASE)


def pide_voz_dark(texto: str) -> bool:
    return bool(_RE_VOZ_DARK.search(texto or ""))


def redactar_nuevo(proveedor, pedido: str, firma: str = "", voz_dark: bool | None = None) -> dict:
    """{"para", "asunto", "cuerpo"} a partir del pedido. Lanza ValueError. Con
    `voz_dark` (o si el pedido lo pide) el correo lo escribe D.A.R.K."""
    from proveedores.llm.contrato import ChatRequest

    regla = (f"termina con una despedida corta y el nombre «{firma}»." if firma
             else "termina con una despedida corta, sin nombre.")
    if voz_dark is None:
        voz_dark = pide_voz_dark(pedido)
    usuario = firma or "su usuario"
    contenido = pedido[:600] + (VOZ_DARK.replace("{usuario}", usuario) if voz_dark else "")
    r = _completar(proveedor, ChatRequest(
        model="",
        messages=[{"role": "system", "content": INSTRUCCIONES_NUEVO.replace("{firma}", regla)},
                  {"role": "user", "content": contenido}],
        response_format="json",
        options={"temperature": 0.4},
    ), timeout=25).content
    data = json.loads(r[r.find("{"):r.rfind("}") + 1])
    borrador = {k: str(data.get(k) or "").strip() for k in ("para", "asunto", "cuerpo", "adjunto")}
    if not borrador["para"] or not borrador["cuerpo"]:
        raise ValueError("borrador incompleto")
    borrador["asunto"] = borrador["asunto"] or "(sin asunto)"
    return borrador


#: Una corrección de un borrador recién leído: «quita lo del libro», «cámbiale
#: el asunto a…», «agrega que…», «hazlo más corto», «no digas que…». «Hazlo»
#: a secas es un «sí» (lo resuelve la confirmación).
_RE_CORRECCION_BORRADOR = re.compile(
    r"^\W*(?:(?:mejor|y|pero|oye|dark|bueno|ah)[\s,]+)*(?:"
    r"qu[ií]ta(?:le|lo|la)?|quitar|elimina(?:le)?|b[oó]rra(?:le)?|s[aá]ca(?:le)?|"
    r"c[aá]mbia(?:le|lo)?|corrige|corr[ií]gele|reemplaza|sustituye|"
    r"p[oó]n(?:le|lo|me)?|agr[eé]ga(?:le)?|a[nñ]ade(?:le)?|incluye|menciona|"
    r"d[ií]le\s+tambi[eé]n|tambi[eé]n\s+(?:dile|di|pon)|"
    r"h[aá]zlo|ponlo|d[eé]jalo|que\s+sea|m[aá]s|menos|sin|en\s+vez\s+de|"
    r"no\s+(?:digas|pongas|menciones|incluyas|hables|le\s+digas)|"
    r"red[aá]ctalo|reescr[ií]belo|escr[ií]belo|tut[eé]alo|tr[aá]talo|"
    r"el\s+asunto|al\s+final|al\s+principio|en\s+lugar\s+de"
    r")\b", re.IGNORECASE)


#: Lo que, después de un «no», es descartar y no corregir: «no lo envíes»,
#: «no, déjalo», «no, mejor no», «no gracias».
_RE_RECHAZO = re.compile(
    r"^(?:no\s*$|no\s+lo\s+(?:env[ií]es|mandes)|nada|lo\s+env[ií]es|lo\s+mandes|env[ií]es|"
    r"mandes|cancela\w*|d[eé]jalo|"
    r"olv[ií]dalo|gracias|importa|as[ií]|todav[ií]a|ahora(?:\s+no)?|por\s+ahora)\b",
    re.IGNORECASE)


#: «Adjúntale el acta», «agrégale el informe de física», «mándalo con la
#: presentación»: sumar un archivo de Drive al borrador.
_RE_PIDE_ADJUNTO = re.compile(
    r"\badj[uú]nt\w*|\b(?:agr[eé]ga(?:le)?|a[nñ][aá]de(?:le)?|p[oó]nle|incluye|m[aá]ndalo|"
    r"env[ií]alo)\b(?=.*\b(?:archivo|documento|informe|presentaci[oó]n|hoja|excel|pdf|tesis|"
    r"acta|trabajo|reporte|ensayo|planilla)\b)", re.IGNORECASE)
#: «Quítale el adjunto», «sin el archivo».
_RE_QUITA_ADJUNTO = re.compile(
    r"\b(?:qu[ií]ta(?:le)?|elimina|borra|saca|sin)\b\s+(?:el\s+|los\s+|la\s+)?"
    r"(?:adjuntos?|archivos?|documentos?)\b", re.IGNORECASE)


def pide_adjunto(texto: str) -> bool:
    return bool(_RE_PIDE_ADJUNTO.search(texto or "")) and not pide_quitar_adjunto(texto)


def pide_quitar_adjunto(texto: str) -> bool:
    return bool(_RE_QUITA_ADJUNTO.search(texto or ""))


def es_correccion_de_borrador(texto: str) -> bool:
    """«Quita lo del libro», «hazlo más corto»… y también «no, pero no digas
    que…»: un «no» seguido de una indicación corrige; un «no» a secas (o «no
    lo envíes», «no, déjalo») descarta."""
    t = texto.strip()
    m = re.match(r"^\W*no\b[\s,.;:!]*(.*)$", t, re.IGNORECASE)
    if m:
        resto = re.sub(r"^(?:pero|mejor|y)\b[\s,]*", "", m.group(1).strip(),
                       flags=re.IGNORECASE).strip(" ,.;:!")
        if not resto or _RE_RECHAZO.match(resto):
            return False
        return len(resto.split()) >= 2 or bool(_RE_CORRECCION_BORRADOR.search(resto))
    return len(t.split()) >= 2 and bool(_RE_CORRECCION_BORRADOR.search(t))


INSTRUCCIONES_EDICION = """Corriges un borrador de correo según lo que pide el usuario.
Responde SOLO con JSON: {"asunto": str, "cuerpo": str}
- Aplica SOLO el cambio pedido; deja igual todo lo demás (saludo, firma, tono).
- Si pide quitar algo, quítalo sin dejar huecos ni frases sueltas.
- No añadas nada que el usuario no haya pedido.
- NUNCA dejes huecos ni marcadores para rellenar («[tu rol]», «[nombre]»); si el
  borrador tenía alguno, quítalo con la frase que lo contiene."""


def editar_borrador(proveedor, asunto: str, cuerpo: str, correccion: str) -> tuple[str, str]:
    from proveedores.llm.contrato import ChatRequest

    r = _completar(proveedor, ChatRequest(
        model="",
        messages=[{"role": "system", "content": INSTRUCCIONES_EDICION},
                  {"role": "user", "content": (
                      f"Asunto: {asunto}\n\nCuerpo:\n{cuerpo}\n\n"
                      f"Corrección del usuario: {correccion[:400]}")}],
        response_format="json",
        options={"temperature": 0.2},
    ), timeout=25).content
    data = json.loads(r[r.find("{"):r.rfind("}") + 1])
    nuevo_cuerpo = str(data.get("cuerpo") or "").strip()
    if not nuevo_cuerpo:
        raise ValueError("corrección vacía")
    return str(data.get("asunto") or asunto).strip(), nuevo_cuerpo


def enviar_nuevo(cuenta, direccion: str, asunto: str, cuerpo: str, adjuntos=None) -> dict:
    m = EmailMessage()
    m["To"] = direccion
    m["Subject"] = asunto
    m.set_content(cuerpo)
    return _enviar(cuenta, m, adjuntos=adjuntos)


def elegido_de(texto: str, correos: list[Correo]) -> Correo | None:
    """«el segundo», «el de Ana», «el último» sobre la última lista dicha."""
    if not correos:
        return None
    t = texto.lower()
    if re.search(r"\b(?:[uú]ltimo|m[aá]s\s+nuevo|reciente)\b", t):
        return correos[0]
    for palabra, n in _ORDINALES.items():
        if re.search(rf"\b{palabra}\b", t) and n <= len(correos):
            return correos[n - 1]
    for c in correos:
        nombres = [p for p in re.split(r"[\s.@_-]+", f"{c.remitente} {c.direccion}".lower())
                   if len(p) > 2]
        if any(re.search(rf"\b{re.escape(n)}\b", t) for n in nombres):
            return c
    if len(correos) == 1 and re.search(r"\b(?:s[ií]|l[eé]e(?:lo|melo)?|ese|este)\b", t):
        return correos[0]
    return None

