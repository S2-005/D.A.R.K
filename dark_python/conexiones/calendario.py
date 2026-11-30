"""Google Calendar: la agenda dicha en voz alta, avisos antes de cada evento
y eventos nuevos (con confirmación, la pide el Núcleo).

Todo va contra el calendario principal del usuario y en la hora local del
equipo. Lo que se dice está pensado para el oído: «el jueves a las 4 de la
tarde», no «2026-12-03T16:00:00-05:00».

* Qué día pregunta el usuario («hoy», «mañana», «el jueves», «esta semana»)
  se decide aquí, sin red.
* La fecha de un evento nuevo («el dentista el jueves a las 4») la interpreta
  el modelo de nube (Groq), que entiende mejor las mil formas de decirla; la
  respuesta se valida antes de pedir confirmación.
"""
from __future__ import annotations

import json
import re
import threading
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable

from conexiones.google import ErrorGoogle

URL_EVENTOS = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre")
#: Cuántos minutos antes de un evento avisa el centinela.
AVISO_MIN = 10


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
    return Evento(str(item.get("id") or ""), titulo, cuando, lugar)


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

    def pregunta(self, hoy: date) -> str:
        cuando = (f"{dia_hablado(self.inicio.date(), hoy)}"
                  + ("" if self.todo_el_dia else f" {hora_hablada(self.inicio)}"))
        lugar = f", en {self.lugar}" if self.lugar else ""
        return f"¿Agendo «{self.titulo}» {cuando}{lugar}?"

    def hecho(self, hoy: date) -> str:
        cuando = (f"{dia_hablado(self.inicio.date(), hoy)}"
                  + ("" if self.todo_el_dia else f" {hora_hablada(self.inicio)}"))
        return f"Listo, señor. «{self.titulo}» quedó en su calendario {cuando}."


INSTRUCCIONES_EVENTO = """Extraes un evento de calendario de una orden en español.
Ahora es: {ahora}.
Responde SOLO con JSON:
{{"titulo": str, "inicio": "AAAA-MM-DDTHH:MM" o "AAAA-MM-DD" si es todo el día,
  "duracion_min": int, "lugar": str}}
- "titulo": corto y con mayúscula inicial («Dentista», «Reunión con Ana»), sin la fecha.
- Días de la semana: el próximo (si es hoy y la hora aún no pasó, hoy).
- «a las 4» sin franja: la hora más razonable para ese evento (una cita a las 4 es de la tarde).
- Sin hora: todo el día. Sin duración: 60. Sin lugar: "".
- Si la orden no dice ninguna fecha: {{"titulo": ..., "inicio": ""}}.
"""


class ErrorEvento(ValueError):
    """La frase no se pudo convertir en un evento; el mensaje se dice tal cual."""


def interpretar_evento(respuesta: str, ahora: datetime) -> EventoNuevo:
    """El JSON del modelo como evento validado."""
    texto = respuesta.strip()
    i, f = texto.find("{"), texto.rfind("}")
    if i < 0 or f <= i:
        raise ErrorEvento("No entendí el evento; dígamelo de otra forma.")
    try:
        data = json.loads(texto[i:f + 1])
    except json.JSONDecodeError as e:
        raise ErrorEvento("No entendí el evento; dígamelo de otra forma.") from e
    titulo = " ".join(str(data.get("titulo") or "").split())
    inicio_txt = str(data.get("inicio") or "").strip()
    if not titulo:
        raise ErrorEvento("¿Qué evento quiere que agende?")
    if not inicio_txt:
        raise ErrorEvento(f"¿Para cuándo agendo «{titulo}»?")
    try:
        todo_el_dia = "T" not in inicio_txt
        inicio = datetime.fromisoformat(inicio_txt)
    except ValueError as e:
        raise ErrorEvento("No entendí la fecha del evento; dígamela de otra forma.") from e
    if inicio.tzinfo is None:
        inicio = inicio.replace(tzinfo=ahora.tzinfo)
    try:
        duracion = int(data.get("duracion_min") or 60)
    except (TypeError, ValueError):
        duracion = 60
    duracion = min(max(duracion, 5), 24 * 60)
    limite = ahora.replace(hour=0, minute=0, second=0, microsecond=0) if todo_el_dia else ahora
    if inicio < limite - timedelta(minutes=1):
        raise ErrorEvento("Esa fecha ya pasó; dígame otra.")
    lugar = " ".join(str(data.get("lugar") or "").split())
    return EventoNuevo(titulo, inicio, inicio + timedelta(minutes=duracion),
                       todo_el_dia, lugar)


def entender_evento(proveedor, frase: str, ahora: datetime | None = None) -> EventoNuevo:
    """Pide al modelo que convierta la frase en evento. Lanza ErrorEvento."""
    from proveedores.llm.contrato import ChatRequest

    ahora = ahora or ahora_local()
    marca = (f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]} "
             f"de {ahora.year}, {ahora:%H:%M}")
    solicitud = ChatRequest(
        model="",
        messages=[
            {"role": "system", "content": INSTRUCCIONES_EVENTO.format(ahora=marca)},
            {"role": "user", "content": frase[:400]},
        ],
        response_format="json",
        options={"temperature": 0},
    )
    try:
        resultado = proveedor.complete(solicitud, timeout=20)
    except Exception as e:
        raise ErrorEvento("No pude interpretar la fecha ahora mismo; inténtelo en un momento.") from e
    return interpretar_evento(resultado.content, ahora)


# ---------------------------------------------------------------- vigilar
def frase_aviso(e: Evento, minutos: int) -> str:
    cuando = "En un minuto" if minutos <= 1 else f"En {minutos} minutos"
    lugar = f", en {e.lugar}" if e.lugar else ""
    return f"{cuando} tiene {e.titulo}{lugar}."


class VigilanteCalendario:
    """Cada minuto mira lo que empieza pronto y avisa `AVISO_MIN` antes."""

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
        for e in listar(self._cuenta, ahora, ahora + timedelta(minutes=AVISO_MIN + 1)):
            if e.todo_el_dia:
                continue
            clave = f"evento:{e.id}:{e.inicio.isoformat()}"
            minutos = round((e.inicio - ahora).total_seconds() / 60)
            if clave in self._avisados or minutos < 0:
                continue
            self._avisados.add(clave)
            texto = frase_aviso(e, minutos)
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
