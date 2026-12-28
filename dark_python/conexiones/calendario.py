"""Google Calendar: la agenda dicha en voz alta, avisos antes de cada evento
y eventos nuevos (con confirmación, la pide el Núcleo).

Todo va contra el calendario principal del usuario y en la hora local del
equipo. Lo que se dice está pensado para el oído: «el jueves a las 4 de la
tarde», no «2026-12-03T16:00:00-05:00».

* Un recordatorio es un evento corto marcado como de D.A.R.K.
  (`extendedProperties.private.dark = "recordatorio"`): Google lo avisa en el
  móvil a la hora exacta y D.A.R.K. lo dice por el centinela en ese momento
  (no 10 minutos antes, como los eventos).
* Qué día pregunta el usuario («hoy», «mañana», «el jueves», «esta semana»)
  se decide aquí, sin red.
* Un evento nuevo («el dentista el jueves a las 4») lo descompone el modelo de
  nube (Groq), que entiende mejor las mil formas de decirlo: qué es, qué día
  dijo («mañana», «jueves», «15 de diciembre»), a qué hora, o «dentro de 5
  horas». La fecha exacta la calcula este módulo con el reloj del equipo: un
  modelo que se equivoca de año o de día no puede agendar en el pasado.
"""
from __future__ import annotations

import json
import re
import threading
import unicodedata
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from typing import Callable

from conexiones.google import ErrorGoogle

URL_EVENTOS = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre")
#: Cuántos minutos antes de un evento avisa el centinela.
AVISO_MIN = 10
#: Un recordatorio dura esto en el calendario (Google exige un final).
RECORDATORIO_MIN = 15
#: Hora de un recordatorio que solo dice el día («mañana pagar la luz»).
HORA_RECORDATORIO = 9
MARCA = "dark"


def _plano(texto: str) -> str:
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def ahora_local() -> datetime:
    return datetime.now().astimezone()


# ---------------------------------------------------------------- eventos
@dataclass(frozen=True)
class Evento:
    id: str
    titulo: str
    inicio: datetime | date      # date = todo el día
    lugar: str = ""
    recordatorio: bool = False

    @property
    def todo_el_dia(self) -> bool:
        return not isinstance(self.inicio, datetime)


def evento_de(item: dict) -> Evento | None:
    """Un evento de la API como `Evento` (None si no se entiende o se canceló)."""
    if item.get("status") == "cancelled":
        return None
    inicio = item.get("start") or {}
    try:
        if inicio.get("dateTime"):
            cuando = datetime.fromisoformat(inicio["dateTime"].replace("Z", "+00:00"))
            cuando = cuando.astimezone()
        elif inicio.get("date"):
            cuando = date.fromisoformat(inicio["date"])
        else:
            return None
    except ValueError:
        return None
    titulo = " ".join(str(item.get("summary") or "").split()) or "un evento sin título"
    lugar = " ".join(str(item.get("location") or "").split())
    privadas = (item.get("extendedProperties") or {}).get("private") or {}
    return Evento(str(item.get("id") or ""), titulo, cuando, lugar,
                  privadas.get(MARCA) == "recordatorio")


def listar(cuenta, desde: datetime, hasta: datetime, maximo: int = 20) -> list[Evento]:
    datos = cuenta.pedir("GET", URL_EVENTOS, params={
        "timeMin": desde.isoformat(),
        "timeMax": hasta.isoformat(),
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": maximo,
    })
    return [e for e in (evento_de(i) for i in datos.get("items", [])) if e is not None]


def crear(cuenta, nuevo: "EventoNuevo") -> dict:
    if nuevo.todo_el_dia:
        cuerpo = {"start": {"date": nuevo.inicio.date().isoformat()},
                  "end": {"date": (nuevo.inicio.date() + timedelta(days=1)).isoformat()}}
    else:
        cuerpo = {"start": {"dateTime": nuevo.inicio.isoformat()},
                  "end": {"dateTime": nuevo.fin.isoformat()}}
    cuerpo["summary"] = nuevo.titulo
    if nuevo.lugar:
        cuerpo["location"] = nuevo.lugar
    if nuevo.recordatorio:
        cuerpo["extendedProperties"] = {"private": {MARCA: "recordatorio"}}
        # El móvil también avisa, justo a la hora.
        cuerpo["reminders"] = {"useDefault": False,
                               "overrides": [{"method": "popup", "minutes": 0}]}
    return cuenta.pedir("POST", URL_EVENTOS, json=cuerpo)


# ---------------------------------------------------------------- hablarlo
def hora_hablada(cuando: datetime) -> str:
    """«a las 4 de la tarde», «a la 1 y media de la tarde», «al mediodía»."""
    h, m = cuando.hour, cuando.minute
    if h == 12 and m == 0:
        return "al mediodía"
    if h == 0 and m == 0:
        return "a la medianoche"
    h12 = h % 12 or 12
    numero = {15: f"{h12} y cuarto", 30: f"{h12} y media", 0: f"{h12}"}.get(m, f"{h12}:{m:02d}")
    articulo = "a la" if h12 == 1 else "a las"
    franja = ("de la madrugada" if h < 6 else "de la mañana" if h < 12
              else "de la tarde" if h < 20 else "de la noche")
    return f"{articulo} {numero} {franja}"


def dia_hablado(dia: date, hoy: date) -> str:
    """«hoy», «mañana», «el jueves», «el jueves 10 de diciembre»."""
    diferencia = (dia - hoy).days
    if diferencia == 0:
        return "hoy"
    if diferencia == 1:
        return "mañana"
    if diferencia == 2:
        return "pasado mañana"
    nombre = DIAS[dia.weekday()]
    if 0 < diferencia < 7:
        return f"el {nombre}"
    return f"el {nombre} {dia.day} de {MESES[dia.month - 1]}"


def _cuando_hablado(e: Evento) -> str:
    return "todo el día" if e.todo_el_dia else hora_hablada(e.inicio)


def frase_agenda(eventos: list[Evento], etiqueta: str, *, por_dia: bool = False,
                 hoy: date | None = None) -> str:
    """La agenda dicha: «Para hoy tiene 2 eventos: …»."""
    if not eventos:
        return f"No tiene nada en el calendario {etiqueta}."
    hoy = hoy or ahora_local().date()
    partes = []
    for e in eventos:
        texto = f"{e.titulo} {_cuando_hablado(e)}"
        if por_dia:
            dia = e.inicio if e.todo_el_dia else e.inicio.date()
            texto = f"{dia_hablado(dia, hoy)}, {texto}"
        partes.append(texto)
    if len(partes) == 1:
        return f"{etiqueta.capitalize()} tiene una cosa: {partes[0]}."
    cuerpo = "; ".join(partes[:-1]) + "; y " + partes[-1]
    return f"{etiqueta.capitalize()} tiene {len(partes)} eventos: {cuerpo}."


def frase_proximo(e: Evento | None, hoy: date) -> str:
    if e is None:
        return "No tiene nada próximo en el calendario."
    dia = e.inicio if e.todo_el_dia else e.inicio.date()
    return f"Lo próximo es {e.titulo}, {dia_hablado(dia, hoy)} {_cuando_hablado(e)}."


# ---------------------------------------------------------------- qué día
def rango_pedido(texto: str, ahora: datetime) -> tuple[datetime, datetime, str, bool]:
    """(desde, hasta, etiqueta, por_dia) del día que nombra la frase; hoy si
    no nombra ninguno."""
    t = _plano(texto)
    inicio_hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)

    def dia(n: int, etiqueta: str):
        d = inicio_hoy + timedelta(days=n)
        return d, d + timedelta(days=1), etiqueta, False

    if re.search(r"\bpasado\s+manana\b", t):
        return dia(2, "para pasado mañana")
    if re.search(r"\b(?:esta|en\s+la|de\s+la|por\s+la)\s+manana\b", t):
        return dia(0, "para hoy")
    if re.search(r"\bmanana\b", t):
        return dia(1, "para mañana")
    if re.search(r"\b(?:esta|la)\s+semana\b", t):
        return ahora, inicio_hoy + timedelta(days=7), "para esta semana", True
    for i, nombre in enumerate(DIAS):
        if re.search(rf"\b{_plano(nombre)}\b", t):
            n = (i - ahora.weekday()) % 7
            d = inicio_hoy + timedelta(days=n)
            return d, d + timedelta(days=1), "para " + dia_hablado(d.date(), ahora.date()), False
    return dia(0, "para hoy")


def pide_proximo(texto: str) -> bool:
    return bool(re.search(r"\bproxim[oa]\b", _plano(texto)))


# ---------------------------------------------------------------- crear
@dataclass(frozen=True)
class EventoNuevo:
    titulo: str
    inicio: datetime
    fin: datetime
    todo_el_dia: bool = False
    lugar: str = ""
    recordatorio: bool = False

    def pregunta(self, hoy: date) -> str:
        cuando = (f"{dia_hablado(self.inicio.date(), hoy)}"
                  + ("" if self.todo_el_dia else f" {hora_hablada(self.inicio)}"))
        lugar = f", en {self.lugar}" if self.lugar else ""
        return f"¿Agendo «{self.titulo}» {cuando}{lugar}?"

    def con_titulo(self, titulo: str) -> "EventoNuevo":
        return replace(self, titulo=titulo)

    def cuando(self, hoy: date) -> str:
        """«el jueves a las 2 y media de la tarde» (o «mañana», si es todo el día)."""
        return (f"{dia_hablado(self.inicio.date(), hoy)}"
                + ("" if self.todo_el_dia else f" {hora_hablada(self.inicio)}"))

    def hecho(self, hoy: date) -> str:
        cuando = (f"{dia_hablado(self.inicio.date(), hoy)}"
                  + ("" if self.todo_el_dia else f" {hora_hablada(self.inicio)}"))
        if self.recordatorio:
            que = _en_frase(self.titulo)
            if que.split(" ", 1)[0] in _CONJUGADOS:
                que = "que " + que    # «Le recordaré que tiene que estudiar…»
            return f"Listo, señor. Le recordaré {que} {cuando}."
        return f"Listo, señor. «{self.titulo}» quedó en su calendario {cuando}."


#: El usuario lo dice en primera persona («acostarme», «mi mamá», «tengo
#: que…»); D.A.R.K. se lo devuelve de usted. Solo para decirlo: el título en
#: el calendario queda como lo dijo.
_A_USTED = {
    "mi": "su", "mis": "sus", "mío": "suyo", "mía": "suya", "míos": "suyos",
    "mías": "suyas", "conmigo": "con usted", "yo": "usted",
    "tengo": "tiene", "debo": "debe", "voy": "va", "estoy": "está",
    "necesito": "necesita", "quiero": "quiere", "puedo": "puede", "soy": "es",
}
_CONJUGADOS = {v for k, v in _A_USTED.items() if k in {
    "tengo", "debo", "voy", "estoy", "necesito", "quiero", "puedo", "soy"}}
_RE_INFINITIVO_ME = re.compile(r"\b(\w*?(?:ar|er|ir|ár|ér|ír))me\b", re.IGNORECASE)
_NO_SON_INFINITIVO = {"firme", "afirme", "confirme", "enferme", "duerme"}


def a_usted(texto: str) -> str:
    """«acostarme a dormir» → «acostarse a dormir»; «llamar a mi mamá» →
    «llamar a su mamá»; «tengo que estudiar» → «tiene que estudiar»."""
    def infinitivo(m):
        return m.group(0) if m.group(0).lower() in _NO_SON_INFINITIVO else m.group(1) + "se"

    texto = _RE_INFINITIVO_ME.sub(infinitivo, texto)

    def palabra(m):
        original = m.group(0)
        nuevo = _A_USTED.get(original.lower())
        if nuevo is None:
            return original
        return nuevo[:1].upper() + nuevo[1:] if original[:1].isupper() else nuevo

    return re.sub(r"\b\w+\b", palabra, texto)


def _en_frase(titulo: str) -> str:
    """«Acostarme a dormir» → «acostarse a dormir»: de usted y en minúscula,
    para decirlo a mitad de frase."""
    titulo = a_usted(titulo)
    if len(titulo) > 1 and titulo[1:2].islower():
        return titulo[:1].lower() + titulo[1:]
    return titulo


INSTRUCCIONES_EVENTO = """Descompones una orden en español para agendar un evento.
Ahora es: {ahora}.
Responde SOLO con JSON:
{{"titulo": str, "dia": str, "hora": "HH:MM" o "", "en_minutos": int,
  "duracion_min": int, "lugar": str}}
- "titulo": corto y con mayúscula inicial («Dentista», «Reunión con Ana»), sin la fecha.
  Si la orden no dice qué es («un evento», «algo»): "".
- "dia": "hoy", "mañana", "pasado mañana", un día de la semana («jueves»), o
  "AAAA-MM-DD" si dice el número del día («15 de diciembre»). "" si no dice día.
- "hora": en 24 h. «a las 4» sin franja: la más razonable para ese evento (una
  cita a las 4 es 16:00). "" si no dice hora.
- "en_minutos": solo si dice «en» o «dentro de» X minutos u horas (en 5 horas =
  300); si no, 0.
- Sin duración: 60. Sin lugar: "".
"""

INSTRUCCIONES_RECORDATORIO = INSTRUCCIONES_EVENTO.replace(
    "para agendar un evento", "para crear un recordatorio").replace(
    """- "titulo": corto y con mayúscula inicial («Dentista», «Reunión con Ana»), sin la fecha.
  Si la orden no dice qué es («un evento», «algo»): "".""",
    """- "titulo": lo que hay que recordar, en infinitivo, corto, con mayúscula inicial y sin la fecha
  («Llamar a mamá», «Pagar la luz», «Sacar la ropa»). Si no lo dice: "".""")


class ErrorEvento(ValueError):
    """La frase no se pudo convertir en un evento; el mensaje se dice tal cual."""


class FaltaDato(ErrorEvento):
    """Se entendió parte del evento y falta un dato: el Núcleo pregunta y toma
    la siguiente frase como respuesta. `falta` es «nombre», «fecha» o «todo»;
    `evento` es lo ya entendido cuando solo falta el nombre."""

    def __init__(self, mensaje: str, falta: str, evento: "EventoNuevo | None" = None,
                 titulo: str = ""):
        super().__init__(mensaje)
        self.falta = falta
        self.evento = evento
        self.titulo = titulo


def _de_dia(cuando: str) -> str:
    """«el jueves a las…» → «del jueves a las…»; «mañana…» → «de mañana…»."""
    return "del " + cuando[3:] if cuando.startswith("el ") else "de " + cuando


_TITULOS_GENERICOS = {"", "evento", "un evento", "algo", "cita", "una cita",
                      "evento nuevo", "nuevo evento", "sin titulo", "sin nombre"}


def _hora(texto: str) -> time | None:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", texto.strip())
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return time(h, mi) if h < 24 and mi < 60 else None


def resolver_inicio(dia_txt: str, hora_txt: str, en_minutos: int,
                    ahora: datetime) -> tuple[datetime | None, bool]:
    """(inicio, todo_el_dia) con el reloj del equipo; (None, False) si la
    orden no dice cuándo. Lanza ErrorEvento si la hora o el día no se entienden."""
    if en_minutos > 0:
        inicio = (ahora + timedelta(minutes=en_minutos)).replace(second=0, microsecond=0)
        return inicio, False
    hora = None
    if hora_txt.strip():
        hora = _hora(hora_txt)
        if hora is None:
            raise ErrorEvento("No entendí la hora del evento; dígamela de otra forma.")
    dia = _plano(dia_txt).strip()
    hoy = ahora.date()

    def a_las(d: date) -> datetime:
        return datetime.combine(d, hora or time(0), tzinfo=ahora.tzinfo)

    if not dia:
        if hora is None:
            return None, False
        # Solo la hora: hoy si aún no pasó, si no mañana.
        d = hoy if a_las(hoy) >= ahora else hoy + timedelta(days=1)
    elif dia == "hoy":
        d = hoy
    elif dia == "manana":
        d = hoy + timedelta(days=1)
    elif dia == "pasado manana":
        d = hoy + timedelta(days=2)
    elif dia in [_plano(n) for n in DIAS]:
        n = ([_plano(x) for x in DIAS].index(dia) - hoy.weekday()) % 7
        d = hoy + timedelta(days=n)
        if n == 0 and (hora is None or a_las(hoy) < ahora):
            d += timedelta(days=7)   # «el lunes» dicho un lunes: el siguiente
    else:
        try:
            d = date.fromisoformat(dia)
        except ValueError as e:
            raise ErrorEvento("No entendí el día del evento; dígamelo de otra forma.") from e
        # Un modelo que se equivoca de año no agenda en el pasado.
        if d < hoy:
            try:
                d = d.replace(year=hoy.year)
                if d < hoy:
                    d = d.replace(year=hoy.year + 1)
            except ValueError:
                pass
    return a_las(d), hora is None


def interpretar_evento(respuesta: str, ahora: datetime,
                       recordatorio: bool = False) -> EventoNuevo:
    """El JSON del modelo como evento (o recordatorio) validado, con la fecha
    calculada aquí."""
    texto = respuesta.strip()
    i, f = texto.find("{"), texto.rfind("}")
    if i < 0 or f <= i:
        raise ErrorEvento("No entendí el evento; dígamelo de otra forma.")
    try:
        data = json.loads(texto[i:f + 1])
    except json.JSONDecodeError as e:
        raise ErrorEvento("No entendí el evento; dígamelo de otra forma.") from e
    titulo = " ".join(str(data.get("titulo") or "").split())
    sin_nombre = _plano(titulo) in _TITULOS_GENERICOS
    try:
        en_minutos = max(int(data.get("en_minutos") or 0), 0)
    except (TypeError, ValueError):
        en_minutos = 0
    inicio, todo_el_dia = resolver_inicio(str(data.get("dia") or ""),
                                          str(data.get("hora") or ""), en_minutos, ahora)
    if inicio is None:
        if recordatorio:
            if sin_nombre:
                raise FaltaDato("¿Qué le recuerdo y cuándo?", "todo")
            raise FaltaDato(f"¿Cuándo le recuerdo {_en_frase(titulo)}?", "fecha", titulo=titulo)
        if sin_nombre:
            raise FaltaDato("¿Qué evento agendo y para cuándo?", "todo")
        raise FaltaDato(f"¿Para cuándo agendo «{titulo}»?", "fecha", titulo=titulo)
    if recordatorio and todo_el_dia:
        # Un recordatorio suena a una hora: «mañana» es mañana a las 9.
        inicio, todo_el_dia = inicio.replace(hour=HORA_RECORDATORIO), False
    try:
        duracion = int(data.get("duracion_min") or 60)
    except (TypeError, ValueError):
        duracion = 60
    duracion = min(max(duracion, 5), 24 * 60)
    if recordatorio:
        duracion = RECORDATORIO_MIN
    lugar = " ".join(str(data.get("lugar") or "").split())
    nuevo = EventoNuevo("" if sin_nombre else titulo, inicio,
                        inicio + timedelta(minutes=duracion), todo_el_dia, lugar,
                        recordatorio)
    if not todo_el_dia and inicio < ahora - timedelta(minutes=1):
        # «Hoy a las 3» dicho a las 8 de la noche: se dice qué se entendió.
        cuando = nuevo.cuando(ahora.date())
        otra = "¿Cuándo se lo recuerdo?" if recordatorio else "¿Para cuándo lo agendo?"
        raise FaltaDato(f"{cuando[:1].upper()}{cuando[1:]} ya pasó. {otra}",
                        "fecha", titulo=titulo)
    if sin_nombre:
        cuando = nuevo.cuando(ahora.date())
        if recordatorio:
            raise FaltaDato(f"¿Qué le recuerdo {cuando}?", "nombre", evento=nuevo)
        # «Agéndame un evento el jueves a las 2:30»: la fecha está, falta el nombre.
        raise FaltaDato(f"¿Cómo llamo al evento {_de_dia(cuando)}?", "nombre", evento=nuevo)
    return nuevo


def entender_evento(proveedor, frase: str, ahora: datetime | None = None,
                    recordatorio: bool = False) -> EventoNuevo:
    """Pide al modelo que convierta la frase en evento (o recordatorio).
    Lanza ErrorEvento."""
    from proveedores.llm.contrato import ChatRequest

    ahora = ahora or ahora_local()
    marca = (f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]} "
             f"de {ahora.year}, {ahora:%H:%M}")
    solicitud = ChatRequest(
        model="",
        messages=[
            {"role": "system", "content": (
                INSTRUCCIONES_RECORDATORIO if recordatorio else INSTRUCCIONES_EVENTO
            ).format(ahora=marca)},
            {"role": "user", "content": frase[:400]},
        ],
        response_format="json",
        options={"temperature": 0},
    )
    # Dos intentos: si el modelo de nube agotó su cupo, el proveedor lo enfría
    # y el segundo intento va al siguiente de la lista.
    for intento in range(2):
        try:
            resultado = proveedor.complete(solicitud, timeout=20)
            break
        except Exception as e:
            if intento == 1:
                raise ErrorEvento(
                    "No pude interpretar la fecha ahora mismo; inténtelo en un momento.") from e
    return interpretar_evento(resultado.content, ahora, recordatorio)


_RE_CANCELAR = re.compile(
    r"^\W*(?:no|nada|cancela\w*|olv[ií]dalo|d[eé]jalo|mejor\s+no|no\s+importa|ninguno|"
    r"cancel|never\s?mind|forget\s+it|نہیں|منسوخ|رہنے\s+دو|چھوڑو)(?!\w)",
    re.IGNORECASE)
_RE_SIN_NOMBRE = re.compile(
    r"^\W*(?:sin\s+(?:nombre|t[ií]tulo)|as[ií]\s+(?:est[aá]\s+)?bien|da\s+igual|"
    r"como\s+quieras|evento)\W*$", re.IGNORECASE)
_RE_PREFIJO_NOMBRE = re.compile(
    r"^\W*(?:(?:se\s+)?ll[aá]ma(?:lo|le)?(?:\s+se)?|ll[aá]malo|p[oó]nle(?:\s+de\s+nombre)?|"
    r"(?:el\s+)?nombre\s+(?:es|ser[aá])|es|ser[aá])\s+", re.IGNORECASE)


def respuesta_de_nombre(texto: str) -> str | None:
    """El nombre que da el usuario al preguntarle cómo llamar al evento.
    None = cancela; "" = que se quede sin nombre («Evento»)."""
    if _RE_CANCELAR.search(texto):
        return None
    if _RE_SIN_NOMBRE.search(texto):
        return ""
    nombre = _RE_PREFIJO_NOMBRE.sub("", texto.strip(), count=1)
    nombre = nombre.strip(" «»\"'.,;:!?¡¿")
    return nombre[:1].upper() + nombre[1:] if nombre else ""


def es_cancelacion(texto: str) -> bool:
    return bool(_RE_CANCELAR.search(texto))


# ---------------------------------------------------------------- vigilar
def frase_recordatorio(e: Evento) -> str:
    return f"Le recuerdo: {_en_frase(e.titulo)}."


def frase_aviso(e: Evento, minutos: int) -> str:
    cuando = "En un minuto" if minutos <= 1 else f"En {minutos} minutos"
    lugar = f", en {e.lugar}" if e.lugar else ""
    return f"{cuando} tiene {e.titulo}{lugar}."


class VigilanteCalendario:
    """Cada minuto mira lo que empieza pronto: avisa los eventos `AVISO_MIN`
    antes y los recordatorios a su hora."""

    def __init__(self, cuenta, avisar: Callable[[str, str, str], None], *,
                 activo: Callable[[], bool], cada_seg: float = 60.0,
                 reloj: Callable[[], datetime] = ahora_local, log=print):
        self._cuenta = cuenta
        self._avisar = avisar          # (texto, clave, id) → al buzón
        self._activo = activo
        self._cada = cada_seg
        self._reloj = reloj
        self._log = log
        self._avisados: set[str] = set()
        self._parar = threading.Event()
        self._hilo: threading.Thread | None = None

    def iniciar(self) -> bool:
        if self._hilo is not None and self._hilo.is_alive():
            return True
        if not self._activo():
            self._log("[Avisos] Calendar no está conectado: sin avisos de eventos.")
            return False
        self._parar.clear()
        self._hilo = threading.Thread(target=self._bucle, daemon=True, name="avisos-calendario")
        self._hilo.start()
        return True

    def parar(self) -> None:
        self._parar.set()

    def revisar(self) -> list[str]:
        """Una pasada: avisa lo que empieza en los próximos minutos."""
        ahora = self._reloj()
        dichos = []
        # timeMin filtra por el final: un recordatorio (15 min) sigue en la
        # lista unos minutos después de su hora, por si el minuto se escapó.
        for e in listar(self._cuenta, ahora, ahora + timedelta(minutes=AVISO_MIN + 1)):
            if e.todo_el_dia:
                continue
            clave = f"evento:{e.id}:{e.inicio.isoformat()}"
            minutos = round((e.inicio - ahora).total_seconds() / 60)
            if clave in self._avisados:
                continue
            if e.recordatorio:
                if minutos > 0 or minutos < -RECORDATORIO_MIN:
                    continue
                texto = frase_recordatorio(e)
            else:
                if minutos < 0:
                    continue
                texto = frase_aviso(e, minutos)
            self._avisados.add(clave)
            self._avisar(texto, clave, e.id)
            dichos.append(texto)
        return dichos

    def _bucle(self) -> None:
        self._log("[Avisos] vigilando el calendario.")
        while not self._parar.is_set():
            if not self._activo():
                self._log("[Avisos] Calendar desconectado: dejo de vigilar.")
                return
            try:
                self.revisar()
            except ErrorGoogle as e:
                self._log(f"[Avisos] Calendar: {e}")
                return
            except Exception as e:
                self._log(f"[Avisos] Calendar no responde: {type(e).__name__}")
            self._parar.wait(self._cada)
