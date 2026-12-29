"""Google Drive: buscar, abrir y resumir los documentos del usuario.

Se busca primero por el nombre (lo más reciente antes) y, si no aparece, por el
contenido. Drive distingue tildes y por voz no llegan, así que cada palabra se
busca con y sin tilde (como en Gmail).

Leer: los documentos, hojas y presentaciones de Google se exportan a texto;
los archivos de texto se descargan. Un PDF se abre, pero todavía no se lee.
"""
from __future__ import annotations

from centro.idiomas import instruccion_idioma
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime

URL_DRIVE = "https://www.googleapis.com/drive/v3/files"
CAMPOS = "files(id,name,mimeType,webViewLink,modifiedTime)"
G_APPS = "application/vnd.google-apps."
#: Cómo se exporta a texto cada tipo de Google.
EXPORTAR = {
    G_APPS + "document": "text/plain",
    G_APPS + "presentation": "text/plain",
    G_APPS + "spreadsheet": "text/csv",
}
#: Lo que se lee, como mucho (para resumirlo basta).
MAX_TEXTO = 15000


@dataclass(frozen=True)
class Archivo:
    id: str
    nombre: str
    tipo: str
    enlace: str
    modificado: datetime | None = None

    @property
    def clase(self) -> str:
        """«documento», «hoja», «presentación», «PDF», «carpeta» o «archivo»."""
        return {
            G_APPS + "document": "documento", G_APPS + "spreadsheet": "hoja",
            G_APPS + "presentation": "presentación", G_APPS + "folder": "carpeta",
            "application/pdf": "PDF",
        }.get(self.tipo, "archivo")


def _plano(texto: str) -> str:
    forma = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in forma if unicodedata.category(c) != "Mn")


# ---------------------------------------------------------------- qué busca
#: Lo que no es parte del nombre del archivo: la orden y el relleno.
_VACIAS = {
    "abre", "abrir", "abreme", "abrelo", "busca", "buscar", "buscame", "encuentra",
    "encuentrame", "muestrame", "ensename", "resume", "resumeme", "resumir", "leeme", "lee",
    "dime", "de", "del", "que", "trata", "va", "habla", "dice", "el", "la", "los", "las",
    "mi", "mis", "un", "una", "en", "por", "favor", "dark", "drive", "google", "nube",
    "quiero", "puedes", "podrias", "que", "me", "y", "con", "sobre", "acerca", "ese", "este",
    "esa", "esta", "se", "llama", "titulo", "nombre", "oye", "porfa",
}
#: Sustantivos de tipo: ayudan a elegir, pero no siempre están en el nombre.
_TIPOS = {
    "documento": G_APPS + "document", "doc": G_APPS + "document", "word": G_APPS + "document",
    "presentacion": G_APPS + "presentation", "diapositivas": G_APPS + "presentation",
    "slides": G_APPS + "presentation", "powerpoint": G_APPS + "presentation",
    "hoja": G_APPS + "spreadsheet", "excel": G_APPS + "spreadsheet",
    "planilla": G_APPS + "spreadsheet", "calculo": G_APPS + "spreadsheet",
    "pdf": "application/pdf", "carpeta": G_APPS + "folder", "archivo": "",
}
_GENERICOS = {"informe", "trabajo", "reporte", "tesis", "ensayo", "acta", "proyecto"}


def terminos(texto: str) -> tuple[list[str], str]:
    """(palabras del nombre, tipo preferido) de lo que pide el usuario:
    «abre mi presentación del proyecto final» → (["proyecto", "final"], presentación)."""
    palabras = re.findall(r"[\wáéíóúüñ]+", texto.lower())
    tipo = ""
    utiles = []
    for p in palabras:
        llano = _plano(p)
        if llano in _TIPOS:
            tipo = tipo or _TIPOS[llano]
            continue
        if llano in _VACIAS or len(llano) < 2:
            continue
        utiles.append(p)
    return utiles, tipo


def _variantes(palabra: str) -> list[str]:
    from avisos.gmail import variantes

    return variantes(palabra)


def _consulta(palabras: list[str], campo: str) -> str:
    """«name contains 'fisica' or name contains 'física'» por palabra, todas a la vez."""
    partes = []
    for p in palabras:
        alternativas = " or ".join(
            f"{campo} contains '{v.replace(chr(39), '')}'" for v in _variantes(p))
        partes.append(f"({alternativas})")
    return " and ".join(partes + ["trashed = false"])


def _archivo_de(f: dict) -> Archivo:
    try:
        modificado = datetime.fromisoformat(str(f.get("modifiedTime", "")).replace("Z", "+00:00"))
    except ValueError:
        modificado = None
    return Archivo(f.get("id", ""), f.get("name", ""), f.get("mimeType", ""),
                   f.get("webViewLink", ""), modificado)


def _listar(cuenta, q: str, ordenar: bool, maximo: int) -> list[Archivo]:
    params = {"q": q, "fields": CAMPOS, "pageSize": maximo,
              "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
    if ordenar:
        params["orderBy"] = "modifiedTime desc"   # Drive no ordena búsquedas por contenido
    return [_archivo_de(f) for f in cuenta.pedir("GET", URL_DRIVE, params=params).get("files", [])]


def buscar(cuenta, texto: str, maximo: int = 5) -> list[Archivo]:
    """Los archivos que pide la frase, los del tipo nombrado primero."""
    palabras, tipo = terminos(texto)
    if not palabras:
        return []
    intentos = [(palabras, "name", True), (palabras, "fullText", False)]
    especificas = [p for p in palabras if _plano(p) not in _GENERICOS]
    if especificas and especificas != palabras:
        # «mi informe de física» puede llamarse «Laboratorio de física».
        intentos.append((especificas, "name", True))
    for palabras_q, campo, ordenar in intentos:
        encontrados = _listar(cuenta, _consulta(palabras_q, campo), ordenar, maximo)
        if encontrados:
            if tipo:
                encontrados.sort(key=lambda a: a.tipo != tipo)   # estable: conserva lo reciente
            return encontrados
    return []


# ---------------------------------------------------------------- leer
class NoLegible(ValueError):
    """El archivo no se puede leer como texto (PDF, imagen, carpeta…)."""


def texto_de(cuenta, archivo: Archivo) -> str:
    if archivo.tipo in EXPORTAR:
        texto = cuenta.pedir("GET", f"{URL_DRIVE}/{archivo.id}/export", como_texto=True,
                             params={"mimeType": EXPORTAR[archivo.tipo]})
    elif archivo.tipo.startswith("text/") or archivo.tipo in ("application/json",):
        texto = cuenta.pedir("GET", f"{URL_DRIVE}/{archivo.id}", como_texto=True,
                             params={"alt": "media"})
    else:
        raise NoLegible(archivo.clase)
    return " ".join(str(texto).split())[:MAX_TEXTO]


# ---------------------------------------------------------------- adjuntar
#: Más que esto no cabe bien en un correo de Gmail (el límite es 25 MB y el
#: adjunto crece al codificarse).
MAX_ADJUNTO = 18 * 1024 * 1024
#: Cómo viaja cada tipo de Google como adjunto: (formato, extensión).
ADJUNTO_DE = {
    G_APPS + "document": ("application/pdf", ".pdf"),
    G_APPS + "presentation": ("application/pdf", ".pdf"),
    G_APPS + "spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    G_APPS + "drawing": ("application/pdf", ".pdf"),
}


class NoAdjuntable(ValueError):
    """El archivo no se puede adjuntar (carpeta, formulario, demasiado grande…)."""


def para_adjuntar(cuenta, archivo: Archivo) -> tuple[bytes, str, str]:
    """(contenido, nombre del adjunto, tipo MIME) de un archivo de Drive."""
    if archivo.tipo == G_APPS + "folder":
        raise NoAdjuntable(f"«{archivo.nombre}» es una carpeta; no se puede adjuntar.")
    if archivo.tipo in ADJUNTO_DE:
        formato, extension = ADJUNTO_DE[archivo.tipo]
        datos = cuenta.pedir("GET", f"{URL_DRIVE}/{archivo.id}/export", como_bytes=True,
                             params={"mimeType": formato})
        nombre = archivo.nombre if archivo.nombre.lower().endswith(extension) else archivo.nombre + extension
    elif archivo.tipo.startswith(G_APPS):
        raise NoAdjuntable(f"«{archivo.nombre}» es un {archivo.clase} de Google que no se puede adjuntar.")
    else:
        datos = cuenta.pedir("GET", f"{URL_DRIVE}/{archivo.id}", como_bytes=True,
                             params={"alt": "media"})
        formato, nombre = archivo.tipo or "application/octet-stream", archivo.nombre
    if len(datos) > MAX_ADJUNTO:
        raise NoAdjuntable(f"«{archivo.nombre}» pesa demasiado para adjuntarlo en un correo.")
    return datos, nombre, formato


# ---------------------------------------------------------------- subir
#: Subir pide un permiso más: crear archivos (solo los suyos, no toca los demás).
ALCANCE_SUBIR = "https://www.googleapis.com/auth/drive.file"
URL_SUBIDA = "https://www.googleapis.com/upload/drive/v3/files"
CARPETA = "D.A.R.K."
#: Más que esto no se lee a memoria para subirlo.
MAX_SUBIDA = 200 * 1024 * 1024

#: Rutas dentro de una frase, también varias unidas por « y »: de Windows
#: («… el archivo C:\\Users\\…\\foto.jpg») o de Linux («… /home/…/foto.jpg»). La
#: de Linux no puede ir pegada a una palabra, «:» o «/», para no cortar una URL.
_INICIO_RUTA = r"(?:[A-Za-z]:\\|(?<![\w:/])/)"
_RE_RUTA = re.compile(
    r"(?:[A-Za-z]:\\(?:[^\\/:*?\"<>|\r\n]+\\)*[^\\/:*?\"<>|\r\n]+?"
    r"|(?<![\w:/])/(?:[^/\r\n]+/)*[^/\r\n]+?)"
    r"\.[A-Za-z0-9]{1,8}"
    r"(?=\s+y\s+" + _INICIO_RUTA + r"|\s*$|[\s,;])")


def rutas_en(texto: str) -> list[str]:
    return [m.group(0) for m in _RE_RUTA.finditer(texto or "")]


def ruta_real(ruta: str) -> str | None:
    """La ruta tal como está en el disco, o None si no existe.

    El texto de la orden llega en minúsculas. En Windows el disco no distingue
    mayúsculas y `realpath` devuelve el nombre real; en Linux sí distingue, así
    que cada tramo se busca en su carpeta sin mirar mayúsculas.
    """
    if os.path.isfile(ruta):
        return os.path.realpath(ruta)
    if not os.path.isabs(ruta):
        return None
    actual = os.path.sep
    for parte in [p for p in os.path.normpath(ruta).split(os.path.sep) if p]:
        candidata = os.path.join(actual, parte)
        if not os.path.exists(candidata):
            try:
                iguales = [n for n in os.listdir(actual) if n.lower() == parte.lower()]
            except OSError:
                return None
            if len(iguales) != 1:
                return None
            candidata = os.path.join(actual, iguales[0])
        actual = candidata
    return os.path.realpath(actual) if os.path.isfile(actual) else None


def tamano_legible(n: int) -> str:
    if n < 1024 * 1024:
        return f"{max(1, round(n / 1024))} KB"
    if n < 1024 ** 3:
        return f"{n / (1024 * 1024):.1f} MB".replace(".", ",")
    return f"{n / 1024 ** 3:.1f} GB".replace(".", ",").replace(",0 GB", " GB")


def carpeta_propia(cuenta, estado) -> str:
    """El id de la carpeta «D.A.R.K.» de su Drive (la crea la primera vez). Se
    recuerda en `config/conexiones.json`: con el permiso de crear solo los
    archivos propios, D.A.R.K. solo puede escribir en lo que él mismo creó."""
    guardada = (estado.leer_extra("carpeta_drive") if estado is not None else "") or ""
    if guardada:
        return guardada
    creada = cuenta.pedir("POST", URL_DRIVE, params={"fields": "id"}, json={
        "name": CARPETA, "mimeType": G_APPS + "folder"})
    if estado is not None:
        estado.guardar_extra("carpeta_drive", creada["id"])
    return creada["id"]


def subir(cuenta, ruta: str, carpeta: str = "") -> Archivo:
    """Sube un archivo del equipo (subida reanudable: vale para cualquier tamaño)."""
    import mimetypes
    import os

    nombre = os.path.basename(ruta)
    tipo = mimetypes.guess_type(nombre)[0] or "application/octet-stream"
    with open(ruta, "rb") as f:
        datos = f.read()
    metadatos = {"name": nombre}
    if carpeta:
        metadatos["parents"] = [carpeta]
    inicio = cuenta.pedir("POST", URL_SUBIDA, como_respuesta=True, json=metadatos,
                          params={"uploadType": "resumable"},
                          cabeceras={"X-Upload-Content-Type": tipo,
                                     "X-Upload-Content-Length": str(len(datos))})
    destino = inicio.headers.get("Location", "")
    if not destino:
        raise RuntimeError("Drive no devolvió dónde subir el archivo")
    # Hasta 20 s por MB (conexiones lentas), nunca menos de un minuto.
    espera = max(60.0, 20.0 * len(datos) / (1024 * 1024))
    hecho = cuenta.pedir("PUT", destino, data=datos, cabeceras={"Content-Type": tipo},
                         params={"fields": "id,name,mimeType,webViewLink,modifiedTime"},
                         espera=espera)
    return _archivo_de(hecho)


def espacio_libre(cuenta) -> tuple[int, int] | None:
    """(bytes libres, bytes totales) de su cuenta de Google; None si no tiene
    límite o no se sabe. El espacio es uno solo para Drive, Gmail y Fotos."""
    try:
        cuota = cuenta.pedir("GET", "https://www.googleapis.com/drive/v3/about",
                             params={"fields": "storageQuota"}).get("storageQuota") or {}
        limite = int(cuota.get("limit") or 0)
        uso = int(cuota.get("usage") or 0)
    except Exception:
        return None
    if not limite:
        return None
    return max(0, limite - uso), limite


INSTRUCCIONES_RESUMEN = """Resume este documento para decírselo en voz alta al usuario, en
español, tratándole de usted, en tres o cuatro frases: de qué trata, lo más importante y
si hay fechas, tareas o cifras clave. Si el usuario pregunta algo concreto, responde eso.
Sin títulos, listas ni comillas."""


def resumir(proveedor, archivo: Archivo, texto: str, pregunta: str = "") -> str:
    from proveedores.llm.contrato import ChatRequest

    from avisos.gmail import _completar

    r = _completar(proveedor, ChatRequest(
        model="",
        messages=[{"role": "system", "content": f"{INSTRUCCIONES_RESUMEN}\n{instruccion_idioma()}".rstrip()},
                  {"role": "user", "content": (
                      f"Pedido del usuario: {pregunta[:300]}\n\n"
                      f"Documento «{archivo.nombre}» ({archivo.clase}):\n{texto}")}],
        options={"temperature": 0.2},
    ), timeout=30)
    return " ".join(r.content.split())


# ---------------------------------------------------------------- hablarlo
def frase_abrir(encontrados: list[Archivo], pedido: str) -> str:
    if not encontrados:
        palabras, _ = terminos(pedido)
        que = " ".join(palabras) or "eso"
        return f"No encontré «{que}» en su Drive."
    primero = encontrados[0]
    frase = f"Abriendo «{primero.nombre}»."
    otros = [a.nombre for a in encontrados[1:3]]
    if otros:
        frase += " También encontré " + " y ".join(f"«{o}»" for o in otros) + "."
    return frase
