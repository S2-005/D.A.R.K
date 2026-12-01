"""Contactos de Google: quién es quién.

Se busca en dos sitios de la People API:
* los contactos del usuario (`people:searchContacts`), donde están «Mamá» o
  «Ana Torres» aunque nunca se hayan escrito desde este Gmail;
* los «otros contactos» (`otherContacts:search`), la gente con la que se ha
  escrito alguna vez.

Google pide una búsqueda vacía de calentamiento antes de la primera de cada
sesión (si no, las primeras devuelven poco o nada); se hace una vez.
"""
from __future__ import annotations

import re
import threading
import unicodedata
from dataclasses import dataclass, field

URL_PEOPLE = "https://people.googleapis.com/v1"
CAMPOS = "names,emailAddresses,phoneNumbers"


@dataclass
class Contacto:
    nombre: str
    correos: list[str] = field(default_factory=list)
    telefonos: list[str] = field(default_factory=list)
    guardado: bool = True     # False = «otro contacto» (solo se escribieron)


def _plano(texto: str) -> str:
    forma = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in forma if unicodedata.category(c) != "Mn")


def coincide(nombre: str, contacto: Contacto) -> bool:
    """Todas las palabras dichas están en el nombre o en un correo (sin tildes):
    «mama» es «Mamá»; «andres buritica» es «Andrés Buriticá»."""
    donde = _plano(" ".join([contacto.nombre, *contacto.correos]))
    palabras = [p for p in re.split(r"[\s.]+", _plano(nombre)) if len(p) > 1]
    return bool(palabras) and all(re.search(rf"\b{re.escape(p)}", donde) for p in palabras)


def _contacto_de(persona: dict, guardado: bool) -> Contacto | None:
    nombres = persona.get("names") or []
    correos = [c.get("value", "").strip().lower() for c in persona.get("emailAddresses") or []
               if c.get("value")]
    telefonos = [t.get("value", "").strip() for t in persona.get("phoneNumbers") or []
                 if t.get("value")]
    nombre = (nombres[0].get("displayName") if nombres else "") or (correos[0] if correos else "")
    if not nombre:
        return None
    return Contacto(nombre.strip(), correos, telefonos, guardado)


class Agenda:
    """Busca personas en los contactos de Google de una cuenta."""

    def __init__(self, cuenta):
        self._cuenta = cuenta
        self._calentado = False
        self._lock = threading.Lock()

    def _calentar(self) -> None:
        with self._lock:
            if self._calentado:
                return
            self._calentado = True
        for ruta in ("people:searchContacts", "otherContacts:search"):
            try:
                self._cuenta.pedir("GET", f"{URL_PEOPLE}/{ruta}",
                                   params={"query": "", "readMask": CAMPOS})
            except Exception:
                pass

    def buscar(self, consulta: str, maximo: int = 5) -> list[Contacto]:
        """Contactos guardados primero, luego los «otros». Solo los que de
        verdad coinciden con lo dicho."""
        consulta = " ".join(str(consulta or "").split())
        if not consulta:
            return []
        self._calentar()
        encontrados: list[Contacto] = []
        vistos: set[str] = set()
        for ruta, guardado in (("people:searchContacts", True), ("otherContacts:search", False)):
            # Google busca por prefijo de palabra y sin tildes no siempre: se
            # prueba lo dicho y, si no hay nada, la palabra más larga.
            for q in dict.fromkeys([consulta, max(consulta.split(), key=len)]):
                datos = self._cuenta.pedir("GET", f"{URL_PEOPLE}/{ruta}", params={
                    "query": q, "readMask": CAMPOS, "pageSize": 10})
                resultados = [(r.get("person") or {}) for r in datos.get("results") or []]
                nuevos = 0
                for persona in resultados:
                    c = _contacto_de(persona, guardado)
                    clave = (c.correos[0] if c and c.correos else _plano(c.nombre)) if c else ""
                    if c and clave not in vistos and coincide(consulta, c):
                        vistos.add(clave)
                        encontrados.append(c)
                        nuevos += 1
                if nuevos:
                    break
        return encontrados[:maximo]

    def correo_de(self, nombre: str) -> tuple[str, str] | None:
        """(nombre, correo) del primer contacto que coincide y tiene correo."""
        for c in self.buscar(nombre):
            if c.correos:
                return c.nombre, c.correos[0]
        return None


# ---------------------------------------------------------------- guardar
#: Guardar pide un permiso más que leer; se pide aparte, la primera vez.
ALCANCE_ESCRIBIR = "https://www.googleapis.com/auth/contacts"


class FaltaDatoContacto(ValueError):
    """Falta el nombre o el número/correo: el Núcleo pregunta."""

    def __init__(self, mensaje: str, falta: str, parcial: "Contacto | None" = None):
        super().__init__(mensaje)
        self.falta = falta
        self.parcial = parcial


INSTRUCCIONES_CONTACTO = """Extraes un contacto nuevo de una orden en español.
Responde SOLO con JSON: {"nombre": str, "telefonos": [str], "correos": [str]}
- "nombre": como lo dice, con mayúsculas de nombre propio («Pedro Gómez», «Mamá»).
- "telefonos": solo dígitos (y un «+» inicial si lo dice); los números dichos en
  palabras pásalos a cifras («trescientos uno» → «301»). Un número dictado por
  partes («trescientos uno, doscientos treinta y cuatro, cincuenta y seis») es UN
  solo teléfono: junta las partes («30123456»). Sin inventar dígitos.
- "correos": tal cual los dice («ana@uni.edu»).
- Lo que no diga, vacío ("" o [])."""


def entender_contacto(proveedor, frase: str) -> Contacto:
    """El contacto de la frase. Lanza FaltaDatoContacto o ValueError."""
    from proveedores.llm.contrato import ChatRequest

    from avisos.gmail import _completar, direccion_en, direccion_hablada

    frase = direccion_hablada(frase)
    r = _completar(proveedor, ChatRequest(
        model="",
        messages=[{"role": "system", "content": INSTRUCCIONES_CONTACTO},
                  {"role": "user", "content": frase[:400]}],
        response_format="json",
        options={"temperature": 0},
    ), timeout=20).content
    import json

    data = json.loads(r[r.find("{"):r.rfind("}") + 1])
    nombre = " ".join(str(data.get("nombre") or "").split())
    partes = [t for t in (re.sub(r"[^\d+]", "", str(x)) for x in data.get("telefonos") or []) if t]
    # Un número dictado por trozos llega partido («301», «234», «56», «78»):
    # si ningún trozo es un teléfono por sí solo, son uno solo.
    if len(partes) > 1 and all(len(re.sub(r"\D", "", t)) < 6 for t in partes):
        partes = ["".join(partes)]
    telefonos = [t for t in partes if len(re.sub(r"\D", "", t)) >= 6]
    # El correo que dijo el usuario manda (el modelo puede copiarlo mal).
    dicho = direccion_en(frase)
    correos = [dicho] if dicho else [str(c).strip().lower() for c in data.get("correos") or []
                                     if "@" in str(c)]
    contacto = Contacto(nombre, correos, telefonos)
    if not nombre:
        raise FaltaDatoContacto("¿Con qué nombre lo guardo?", "nombre", contacto)
    if not telefonos and not correos:
        raise FaltaDatoContacto(f"¿Qué número o correo le guardo a {nombre}?", "dato", contacto)
    return contacto


_RE_PREFIJO_NOMBRE = re.compile(
    r"^\W*(?:(?:no|s[ií]|pues|bueno|mejor)[\s,]+)*"
    r"(?:gu[aá]rd(?:a|e)?(?:lo|la)?\s+(?:como|con\s+el\s+nombre\s+(?:de\s+)?)|"
    r"p[oó]n(?:le|lo)?(?:\s+de\s+nombre)?|se\s+llama|ll[aá]ma(?:lo|la)|n[oó]mbralo|"
    r"el\s+nombre\s+es|a\s+nombre\s+de|es\s+de|como|es)\s+", re.IGNORECASE)
_MINUSCULAS = {"de", "del", "la", "las", "los", "el", "y", "e"}


def nombre_de_respuesta(texto: str) -> str:
    """El nombre en la respuesta a «¿con qué nombre lo guardo?»: «Pedro»,
    «guárdalo como Pedro Gómez», «se llama Juan el del gimnasio»."""
    nombre = _RE_PREFIJO_NOMBRE.sub("", texto.strip(), count=1).strip(" «»\"'.,;:!?¡¿")
    palabras = nombre.split()
    return " ".join(p if (i and p.lower() in _MINUSCULAS) else p[:1].upper() + p[1:]
                    for i, p in enumerate(palabras))


def datos_de_respuesta(texto: str) -> tuple[list[str], list[str]]:
    """(teléfonos, correos) en cifras o escritos en la respuesta, sin modelo."""
    from avisos.gmail import direccion_en

    correo = direccion_en(texto)
    sin_correo = texto.replace(correo, " ") if correo else texto
    digitos = re.sub(r"[^\d+]", "", sin_correo)
    telefonos = [digitos] if len(re.sub(r"\D", "", digitos)) >= 6 else []
    return telefonos, [correo] if correo else []


def crear(cuenta, contacto: Contacto) -> dict:
    cuerpo = {"names": [{"unstructuredName": contacto.nombre}]}
    if contacto.telefonos:
        cuerpo["phoneNumbers"] = [{"value": t} for t in contacto.telefonos]
    if contacto.correos:
        cuerpo["emailAddresses"] = [{"value": c} for c in contacto.correos]
    return cuenta.pedir("POST", f"{URL_PEOPLE}/people:createContact",
                        params={"personFields": CAMPOS}, json=cuerpo)


def ya_guardado(existentes: list[Contacto], nuevo: Contacto) -> bool:
    """Si ya hay un contacto con ese nombre y alguno de esos datos."""
    digitos = {re.sub(r"\D", "", t)[-10:] for t in nuevo.telefonos}
    for c in existentes:
        if not c.guardado or _plano(c.nombre) != _plano(nuevo.nombre):
            continue
        if digitos & {re.sub(r"\D", "", t)[-10:] for t in c.telefonos}:
            return True
        if set(nuevo.correos) & set(c.correos):
            return True
    return False


def frase_guardar(c: Contacto) -> str:
    datos = []
    if c.telefonos:
        datos.append("el número " + " y el ".join(telefono_hablado(t) for t in c.telefonos))
    if c.correos:
        datos.append("el correo " + " y el ".join(c.correos))
    return f"¿Guardo a {c.nombre} con {' y '.join(datos)}?"


# ---------------------------------------------------------------- hablarlo
QUE_PIDE = {"correo": "correo", "telefono": "número"}


def que_pide(texto: str) -> str:
    """«correo», «telefono» o «todo» según la pregunta."""
    t = _plano(texto)
    quiere_correo = bool(re.search(r"\b(?:correo|e-?mail|mail|gmail)\b", t))
    quiere_tel = bool(re.search(r"\b(?:numero|telefono|celular|movil|whatsapp)\b", t))
    if quiere_correo and not quiere_tel:
        return "correo"
    if quiere_tel and not quiere_correo:
        return "telefono"
    return "todo"


def telefono_hablado(numero: str) -> str:
    """Los dígitos de dos en dos para decirlos: «300 123 4567» → «30 01 23 45 67»."""
    digitos = re.sub(r"\D", "", numero)
    if not digitos:
        return numero
    prefijo = "más " if numero.strip().startswith("+") else ""
    return prefijo + " ".join(digitos[i:i + 2] for i in range(0, len(digitos), 2))


def frase_contacto(contactos: list[Contacto], nombre: str, pide: str) -> str:
    if not contactos:
        return f"No encontré a {nombre} en sus contactos."
    partes = []
    for c in contactos[:3]:
        datos = []
        if pide in ("correo", "todo") and c.correos:
            datos.append(f"su correo es {c.correos[0]}")
        if pide in ("telefono", "todo") and c.telefonos:
            datos.append(f"su número es {telefono_hablado(c.telefonos[0])}")
        if not datos:
            falta = "correo" if pide == "correo" else "número" if pide == "telefono" else "datos"
            datos.append(f"no tiene {falta} guardado")
        partes.append(f"{c.nombre}: {' y '.join(datos)}")
    if len(partes) == 1:
        return partes[0][:1].upper() + partes[0][1:] + "."
    return f"Encontré {len(partes)}. " + "; ".join(partes) + "."
