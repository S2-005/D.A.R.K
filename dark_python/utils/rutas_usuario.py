"""Una sola política para resolver rutas relativas del usuario.

Hasta aquí había tres respuestas para la misma frase: `notas.txt` caía en
Documents si lo resolvía el especialista de código, en el Escritorio si lo
escribía el planificador (su prompt manda `ESCRITORIO\\<nombre>.<ext>`) y en el
directorio de trabajo si lo resolvía el núcleo. Esta función es el único sitio
donde se decide; `DarkNucleo._resolver_ruta` y `EspecialistaCodigo._resolver_ruta`
delegan las dos.

El orden importa: lo explícito (absoluta, `~`, `.`) manda sobre el defecto, y el
nombre de carpeta conocido manda sobre el Escritorio.
"""
import difflib
import os
import re
import time
import unicodedata
from dataclasses import dataclass

# Nombre que dice el usuario (en minúsculas) -> subcarpeta real bajo su home.
CARPETA_POR_ALIAS = {
    "escritorio": "Desktop",
    "desktop": "Desktop",
    "documentos": "Documents",
    "documents": "Documents",
    "mis documentos": "Documents",
    "descargas": "Downloads",
    "downloads": "Downloads",
}

# Lo que va delante del nombre de carpeta en una ruta relativa.
_RE_ALIAS = re.compile(r"^[\\/]*([^\\/]+)([\\/].*)?$")

# Carpeta por defecto para una ruta relativa que no nombra ninguna conocida.
_DEFECTO = "Desktop"


def _carpeta_de_destino(nombre: str) -> str | None:
    clave = (nombre or "").strip().lower()
    sub = CARPETA_POR_ALIAS.get(clave)
    return sub


def resolver_ruta_usuario(valor, home: str | None = None) -> str:
    r = (valor or "").strip()
    inicio = home or os.path.expanduser("~")
    if not r:
        return inicio

    if os.name != "nt":
        # Linux: «/x» ya es absoluta y la barra invertida solo puede ser un
        # separador escrito al estilo Windows (el planificador manda
        # `ESCRITORIO\\<nombre>`), así que pasa a ser «/».
        r = r.replace("\\", "/")
        if r.startswith("/"):
            return os.path.normpath(r)
    # Windows: formas absolutas escritas al estilo Unix o con barra inicial suelta.
    elif r.startswith("\\\\"):
        r = "C:" + r[1:]
    elif r.startswith("\\"):
        r = "C:" + r
    elif r.startswith("/"):
        r = "C:" + r.replace("/", "\\")

    if r.startswith("~"):
        return os.path.normpath(os.path.expanduser(r))

    m = _RE_ALIAS.match(r)
    if m:
        sub = _carpeta_de_destino(m.group(1))
        if sub:
            resto = (m.group(2) or "").lstrip("/\\")
            return os.path.normpath(os.path.join(inicio, sub, resto))

    if re.match(r"^[a-zA-Z]:[\\/]", r):
        return os.path.normpath(r)

    # `./x` y `../x` son explícitas: hablan del sitio donde se ejecuta.
    if r == "." or r.startswith("./") or r.startswith(".\\") or r.startswith(".."):
        return os.path.abspath(r)

    return os.path.normpath(os.path.join(inicio, _DEFECTO, r))


def mapa_patrones_destino(home: str | None = None):
    """[(patrón, carpeta_real)] derivado de `CARPETA_POR_ALIAS`.

    Sirve a quien recibe texto suelto en vez de una ruta («guárdalo en
    documentos, notas.txt») y necesita localizar el nombre de carpeta dentro de
    la frase. La tabla de alias vive una sola vez: esta lista se construye a
    partir de ella. El patrón va sin bandera de mayúsculas: el que llama la
    pone.
    """
    inicio = home or os.path.expanduser("~")
    agrupados: dict[str, list[str]] = {}
    for alias, sub in CARPETA_POR_ALIAS.items():
        agrupados.setdefault(sub, []).append(alias)
    destinos = []
    for sub, alias in agrupados.items():
        opciones = []
        for nombre in sorted(alias, key=len, reverse=True):
            cuerpo = r"\s+".join(re.escape(parte) for parte in nombre.split())
            opciones.append(r"\b" + cuerpo + r"\b")
        destinos.append(("|".join(opciones), os.path.join(inicio, sub)))
    return destinos


def carpeta_por_defecto(home: str | None = None) -> str:
    """El sitio adonde va una ruta relativa que no nombra ninguna carpeta."""
    return os.path.join(home or os.path.expanduser("~"), _DEFECTO)


def carpeta_mentada_en(texto, home: str | None = None):
    """Carpeta real nombrada con «en <alias>» dentro de una frase; None si no."""
    t = texto or ""
    for patron, ruta_real in mapa_patrones_destino(home):
        if re.search(r"\ben\s+(?:" + patron + r")", t, re.IGNORECASE):
            return ruta_real
    return None


# ── Encontrar por su nombre lo que la persona menciona ──────────────────────
# «modifica mi proyecto calculadora», «lee la carpeta facturas», «cambia ventas.py»: nadie dicta una ruta entera.

@dataclass(frozen=True)
class Lugar:
    """Dónde está lo que se ha mencionado.

    `solo` son los archivos sueltos a los que hay que ceñirse. Si hay varias posibilidades de verdad, `carpeta` va
    vacía y están en `opciones`. `buscado` es el nombre que se dijo, para poder decir que no aparece. `posible` es
    un proyecto que solo comparte alguna palabra con la frase: sirve para preguntar, no para darlo por hecho."""
    carpeta: str = ""
    solo: tuple = ()
    opciones: tuple = ()
    buscado: str = ""
    posible: str = ""


_COSA = r"proyectos?|carpetas?|directorios?|p[aá]ginas?|webs?|sitios?|apps?|aplicaci[oó]n(?:es)?|programas?|scripts?|juegos?|c[oó]digos?|repositorios?|archivos?|ficheros?"
_RE_COSA = re.compile(rf"\b(?:{_COSA})\b", re.IGNORECASE)
_RE_COMILLAS = re.compile(r"[«\"“'‘]([^«»\"“”'‘’]{2,60})[»\"”'’]")
_RE_ULTIMO = re.compile(rf"\b(?:[uú]ltim[oa]|anterior|reciente|mism[oa])\b.{{0,12}}\b(?:{_COSA})\b|\b(?:{_COSA})\b.{{0,12}}\b(?:anterior|reciente|de antes|de reci[eé]n)\b", re.IGNORECASE)
_RE_RUTA = re.compile(r"(?:[a-zA-Z]:[\\/]|~[\\/])[^\n\"»“”*?<>|]+")
_RE_ARCHIVO = re.compile(r"(?<![\w.])[\w-]+\.(?:py|pyw|js|mjs|ts|tsx|jsx|html?|css|json|md|txt|csv|bat|cmd|ps1|sh|java|cs|cpp|c|h|php|rb|go|rs|sql|xml|ya?ml|ini|toml|svg)\b", re.IGNORECASE)
_VACIAS = frozenset("a al algo con cual de del e el ella en esa ese esta este la las le lo los me mi mio mis muy nuestra nuestro o para por que se si su sus te tu tus un una unas uno unos y ya".split())
# Aquí acaba el nombre: lo que sigue es la orden («…calculadora y ponle», «…tienda para que sume»).
_CORTAN = frozenset("dice diga digan decir pone ponga aparece y e o para que con pero porque cuando donde como si dime mira cambia cambiale ponle pon agrega agregale anade anadele quita quitale haz hazle lee tiene tengo tenia esta hay dentro ahora no falla fallan funciona funcionan va hace sale tarda abre guarda pide quiero necesito".split())
# Lo mismo, pero solo cuando ya se ha dicho el nombre: «el script arregla fotos» puede llamarse así.
_ORDENES = frozenset("arregla arreglale arreglala arreglalo edita editale editala modifica modificale modificala corrige corrigele corrigela actualiza actualizala revisa revisala metele "
                     "ponla ponlo ponme hazla hazlo dejala dejalo traduce traducela explica explicame busca mejora mejorala redisena redisenala sube baja".split())
# «Una carpeta en el escritorio que se llama X», «la web que tengo ahí llamada X»: el nombre es X.
_RE_LLAMADA_LEJOS = re.compile(
    rf"\b({_COSA})((?:\s+que\s+(?:yo\s+)?(?:tengo|hay|est[aá]|guard[eé]|hice|hicimos|dej[eé]))?(?:\s+(?:ah[ií]|all[ií]|aqu[ií]|guardad[oa]))?(?:\s+(?:en|dentro\s+de)\s+(?:(?:el|la|mi|los|mis)\s+)?\w+(?:\s+\w+)?)?)"
    r"\s*,?\s+(?:(?:y|que)\s+se\s+llama|llamad[oa]|con\s+el\s+nombre(?:\s+de)?)\s+", re.IGNORECASE)
_RE_PASA_A = re.compile(r"\b(?:c[aá]mbi|pon|p[aá]s[ae]|s[uú]b|b[aá]j|muev|traduc|convi[eé]rt)", re.IGNORECASE)
_MENCION = frozenset("llamado llamada llamados llamadas nombre titulado titulada nuevo nueva web html python dark hicimos hiciste".split())
# Sin decir «proyecto» ni «carpeta», estas palabras hablan de lo que hay dentro y no del nombre de nada.
_DE_DENTRO = frozenset("color colores fondo boton botones titulo titulos texto textos letra letras foto fotos imagen imagenes musica video videos menu precio precios formulario tabla lista datos enlace pantalla ventana mapa logo icono contacto documento documentos".split())
# Se dicen siempre a medias. Cualquier otra palabra que solo sea el principio de un nombre («el pan», «panorama») hay que preguntarla.
_A_MEDIAS = frozenset("pelu cole uni bici peli compu admin promo fisio psico nutri farma ofi super insta profe inmo restau tele resi disco".split())
_AJENAS = frozenset("node_modules appdata venv env site-packages __pycache__ dist build windows programdata users recovery perflogs msocache intel amd nvidia xboxgames windowsapps library".split())
# «mi calculadora» nombra algo aunque no diga «el programa de»: si no aparece, no vale cualquier otro proyecto.
_RE_COSA_CON_NOMBRE = re.compile(r"\b(?:calculadora|tienda|portafolio|portfolio|blog|conversor|inventario|cat[aá]logo)\b", re.IGNORECASE)
_RE_CODIGO = re.compile(r"\.(?:py|pyw|html?|js|mjs|ts|tsx|jsx|bat|cmd|ps1|sh|java|cs|cpp|c|php|rb|go|rs)$", re.IGNORECASE)
# Dónde dice un proyecto cómo se llama, aunque su carpeta sea «web final 2»: el título de la página o de la ventana, el nombre del paquete…
_RE_LETRERO = re.compile(r"<title>([^<]{2,120})|<h1[^>]*>([^<]{2,120})|\.title\(\s*f?[\"']([^\"']{2,120})|\A\s*#\s+(.{2,120})|\A\s*\"\"\"(.{2,160})|\"name\"\s*:\s*\"([^\"]{2,80})", re.IGNORECASE)
# Lo que rodea a una respuesta corta: «es la de Documentos, creo».
_RESPUESTA = frozenset("carpeta proyecto archivo disco esta esa llama llamada nombre es creo pues si dentro seria digo quiero decir".split())
_MARCAS_PROYECTO = (".dark_project.json", ".git", "package.json", "pyproject.toml", "requirements.txt", "index.html", "Cargo.toml", "go.mod", "pom.xml", "composer.json")


def _palabras(texto):
    texto = re.sub(r"\b(?:\w\.){2,}\w?", lambda m: m.group(0).replace(".", ""), texto or "")     # D.A.R.K.
    texto = re.sub(r"(?<=[a-záéíóúñ])(?=[A-ZÁÉÍÓÚÑ])", " ", texto)
    texto = re.sub(r"\bgym\b", "gimnasio", texto, flags=re.IGNORECASE)
    plano = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", plano)


def _nombre_en_palabras(nombre):
    """Las palabras que identifican una carpeta: sin fechas ni conectores."""
    todas = _palabras(nombre)
    return [p for p in todas if p not in _VACIAS and not p.isdigit()] or todas


def _raiz(palabra):
    if len(palabra) > 4 and palabra.endswith("es"):
        return palabra[:-2]
    return palabra[:-1] if len(palabra) > 3 and palabra.endswith("s") else palabra


def _iguales(a, b):
    a, b = _raiz(a), _raiz(b)
    if a == b:
        return True
    corta, larga = sorted((a, b), key=len)
    if len(corta) >= 5 and larga.startswith(corta):
        return True
    # Una letra cambiada en una palabra larga es un despiste al teclear o al oír («vortrix» es «voltrix»); en una corta es otra palabra.
    return len(corta) >= 5 and difflib.SequenceMatcher(None, a, b).ratio() >= (0.85 if a[0] == b[0] else 0.86)


def _parte(unas, otras):
    """Qué parte de `unas` aparece en `otras`."""
    return sum(any(_iguales(a, b) for b in otras) for a in unas) / len(unas) if unas else 0.0


def _menciones(texto, entero=False):
    """(qué es, palabras de su nombre) de cada carpeta, proyecto o programa que se nombra, en el orden en que se dice.

    Con `entero` no se corta en «a» ni en «por»: «la web de Vuelta al Cole» puede llamarse así."""
    texto = texto or ""
    for entre_comillas in _RE_COMILLAS.finditer(texto):
        # «el proyecto «Web Taller»» es su nombre; «un enlace que diga «Ferretería»» es lo que tiene que poner dentro.
        if cosas := re.search(rf"\b({_COSA})\b[\s:,]*(?:(?:de|del|la|el|mi|que|se|llama|llamad[oa]s?|con|nombre|titulad[oa])\b\s*)*$", texto[:entre_comillas.start()], re.IGNORECASE):
            yield cosas[1].lower(), _nombre_en_palabras(entre_comillas.group(1))
            return
    texto = _RE_LLAMADA_LEJOS.sub(r"\1 llamada ", _RE_COMILLAS.sub(";", texto))
    for cosa in _RE_COSA.finditer(texto):
        # «cambia el teléfono de la web de la pelu POR el 912…», «…A azul», «sube los precios … UN 10 %»: ahí empieza lo nuevo.
        pasa_a = () if entero else ("por", "a", "al") if _RE_PASA_A.search(texto[:cosa.start()]) else ("por",)
        nombre, anterior = [], ""
        for palabra in re.split(r"[,;:!?¡¿\n]|\.(?=\s|$)", texto[cosa.end():], maxsplit=1)[0].split():
            limpia = "".join(_palabras(palabra))
            if limpia in _CORTAN or len(nombre) == 4 or nombre and (limpia in _ORDENES or limpia == "escritorio" and anterior in ("del", "mi", "el")):
                break
            # «ponle a la página de la panadería UN botón», «…EL teléfono 311…»: ya no es el nombre.
            if nombre and not entero and limpia in ("un", "una", "unos", "unas", "el", "los") and anterior not in _VACIAS:
                break
            if nombre and (limpia == "en" or limpia in pasa_a or limpia.isdigit() and anterior in _VACIAS):
                break
            anterior = limpia
            if limpia and limpia not in _VACIAS and (limpia not in _MENCION or "." in palabra.strip(".")) and not _RE_COSA.fullmatch(palabra):
                nombre += _palabras(palabra)
        if nombre:
            yield cosa.group(0).lower(), nombre


def nombre_mencionado(texto):
    """Las palabras con las que la persona nombra una carpeta o un proyecto; [] si no nombra ninguno."""
    return next((nombre for _, nombre in _menciones(texto)), [])


def _letrero(ruta):
    """Cómo se presenta un archivo de código a quien lo abre. Lo que solo está en la nube no se toca: abrirlo lo descargaría."""
    try:
        if getattr(os.stat(ruta), "st_file_attributes", 0) & 0x400000:
            return []
        with open(ruta, encoding="utf-8", errors="ignore") as archivo:
            dicho = _RE_LETRERO.findall(archivo.read(6000))
    except OSError:
        return []
    return _palabras(" ".join(x for hallado in dicho[:4] for x in hallado))


def _raices(inicio):
    """(carpeta, profundidad): primero donde la gente guarda sus cosas, al final los otros discos."""
    for base in (inicio, os.path.join(inicio, "OneDrive")):
        for nombre in ("Desktop", "Escritorio", "Documents", "Documentos", "Downloads", "Descargas"):
            yield os.path.join(base, nombre), 3
    yield inicio, 2
    if os.path.normcase(inicio) != os.path.normcase(os.path.expanduser("~")):
        return
    import plataforma
    for disco in plataforma.actual().discos_fijos():
        yield disco, 2


def _recorrer(raices, segundos):
    """Entradas (ruta, nombre, es_carpeta) por niveles, sin entrar en lo del sistema ni pasarse de tiempo."""
    fin, vistas = time.monotonic() + segundos, set()
    pendientes = [(ruta, hondo) for ruta, hondo in raices if os.path.isdir(ruta)]
    while pendientes and time.monotonic() < fin:
        carpeta, hondo = pendientes.pop(0)
        clave = os.path.normcase(os.path.realpath(carpeta))
        if clave in vistas:
            continue
        vistas.add(clave)
        try:
            with os.scandir(carpeta) as entradas:
                for entrada in entradas:
                    nombre = entrada.name
                    if nombre.startswith((".", "$")) or nombre.lower() in _AJENAS or nombre.lower().startswith("program files"):
                        continue
                    es_carpeta = entrada.is_dir(follow_symlinks=False) and not entrada.is_junction()
                    yield entrada.path, nombre, es_carpeta
                    if es_carpeta and hondo > 1:
                        pendientes.append((entrada.path, hondo - 1))
        except OSError:
            continue


def _parece_proyecto(carpeta, dichas, llamado):
    """Tiene código dentro. Solo se mira si su nombre está en la frase."""
    return _parte(_nombre_en_palabras(llamado), dichas) == 1.0 and _tiene_codigo(carpeta)


def _tiene_codigo(carpeta):
    try:
        return any(n in _MARCAS_PROYECTO or _RE_ARCHIVO.fullmatch(n) for n in os.listdir(carpeta))
    except OSError:
        return False


def _es_base(carpeta, inicio):
    """El escritorio, las descargas… o el propio usuario: sitios donde un archivo no pertenece a lo que tiene al lado."""
    carpeta = os.path.normcase(os.path.abspath(carpeta))
    return carpeta in {os.path.normcase(os.path.abspath(r)) for r, _ in _raices(inicio)}


def es_carpeta_base(carpeta, home=None):
    """El escritorio, Descargas, Documentos, la carpeta personal o un disco entero: no son un proyecto."""
    return _es_base(carpeta, home or os.path.expanduser("~"))


def solo_nombra(texto, nombre):
    """True si la frase no dice nada más que ese nombre: es una respuesta y no otra orden que lo menciona."""
    dichas = [p for p in _palabras(texto) if p not in _VACIAS and p not in _RESPUESTA]
    return bool(dichas) and _parte(dichas, _palabras(nombre)) == 1.0


def lo_nombra(proyecto, palabras):
    """True si ese proyecto habla de esas palabras: entonces «la página de precios» es la suya y no otra cosa que haya por el equipo."""
    dichas, pesa = {*_palabras(proyecto.get("pedido")), *_palabras(proyecto.get("nombre")), *_palabras(os.path.basename(proyecto["carpeta"]))}, 0
    rutas = [os.path.join(proyecto["carpeta"], s) for s in proyecto.get("solo") or ()] or [r for r, n, es_carpeta in _recorrer([(proyecto["carpeta"], 3)], 1.0) if not es_carpeta]
    for ruta in rutas:
        if _RE_CODIGO.search(ruta) and pesa < 600_000:
            try:
                with open(ruta, encoding="utf-8", errors="ignore") as archivo:
                    texto = archivo.read(120_000)
            except OSError:
                continue
            pesa += len(texto)
            dichas.update(_palabras(os.path.splitext(os.path.basename(ruta))[0]))
            dichas.update(_palabras(texto))
    raices = {_raiz(d) for d in dichas}
    return bool(palabras) and all(_raiz(p) in raices for p in palabras)


def sin_detalle(texto, ruta):
    """True si la frase solo dice sobre qué («modifica mi calculadora») y no qué hay que hacerle."""
    if not re.search(r"\b(?:modif|camb|edit|adapt)", texto or "", re.IGNORECASE):
        return False
    suyas = [*_palabras(os.path.basename(ruta)), *nombre_mencionado(texto)]
    sobran = [p for p in _palabras(_RE_COSA.sub(" ", texto)) if p not in _VACIAS and p not in _RESPUESTA
              and p not in ("dark", "puedes", "podrias", "favor", "ultimo", "ultima", "anterior")
              and not re.match(r"(?:modif|camb|edit|adapt)", p) and not any(_iguales(p, s) for s in suyas)]
    return not sobran


def lugar_de_archivo(ruta, home=None):
    """Un archivo dentro de un proyecto es ese proyecto; en el escritorio es solo él."""
    inicio = home or os.path.expanduser("~")
    carpeta, nombre = os.path.split(os.path.abspath(ruta))
    if not _es_base(carpeta, inicio) and any(os.path.exists(os.path.join(carpeta, m)) for m in _MARCAS_PROYECTO):
        return Lugar(carpeta)
    return Lugar(carpeta, (nombre,))


def nombrar_lugar(ruta, home=None):
    """Una ruta como la diría una persona: «la carpeta «tienda», en Documentos, dentro de «trabajo»»."""
    inicio = home or os.path.expanduser("~")
    ruta = os.path.abspath(ruta)
    padre, nombre = os.path.split(ruta)
    cosa = f"«{nombre}»" if os.path.isfile(ruta) else f"la carpeta «{nombre}»"
    try:
        partes = os.path.relpath(padre, inicio).split(os.sep)
    except ValueError:                                          # otro disco
        partes = [os.pardir]
    if partes[0] == os.pardir:
        disco, resto = os.path.splitdrive(padre)
        dentro = [p for p in resto.split(os.sep) if p]
        sitio = f"el disco {disco.rstrip(':')}" if disco else "el equipo"
    else:
        dentro = [p for p in partes if p not in (os.curdir, "OneDrive")]
        sitio = {"desktop": "el escritorio", "escritorio": "el escritorio", "documents": "Documentos", "documentos": "Documentos",
                 "downloads": "Descargas", "descargas": "Descargas"}.get(dentro[0].lower(), "") if dentro else "su carpeta personal"
        dentro = dentro[1:] if sitio else dentro
    if ruta.lower() in {c.lower() for _, c in mapa_patrones_destino(inicio)}:
        return {"desktop": "el escritorio", "documents": "Documentos", "downloads": "Descargas"}[nombre.lower()]
    return cosa + (f", en {sitio}" if sitio else "") + (f", dentro de «{dentro[-1]}»" if dentro else "")


def _de_archivos(rutas, proyectos, inicio, nombre):
    """El lugar del que hablan esos archivos: si son del mismo proyecto, ese; si hay varios de verdad, para elegir; None si no hay."""
    for proyecto in proyectos:                                  # lo que ha hecho el coder, primero lo último
        dentro = os.path.join(os.path.normcase(os.path.abspath(proyecto["carpeta"])), "")
        if not proyecto.get("solo") and any(os.path.normcase(r).startswith(dentro) for r in rutas):
            return Lugar(os.path.abspath(proyecto["carpeta"]))
    lugares = list(dict.fromkeys(lugar_de_archivo(r, inicio) for r in rutas))
    if len(lugares) < 2:
        return lugares[0] if lugares else None
    return Lugar(opciones=tuple(os.path.join(x.carpeta, *x.solo) for x in lugares[:4]), buscado=" ".join(nombre))


def proyecto_en_la_frase(texto, proyectos=(), home=None, segundos=0.6):
    """La carpeta de un proyecto cuyo nombre está entero en la frase, aunque no se diga «proyecto» ni «carpeta»; "" si no hay, o si hay duda.

    Se pregunta por frases que podrían ser de cualquier otra cosa: solo vale un nombre propio («voltrix», no «tienda» a secas) y una carpeta con código,
    y solo se mira donde la gente guarda sus cosas."""
    inicio, dichas = home or os.path.expanduser("~"), _palabras(texto)
    cerca = [(ruta, 2) for ruta, hondo in _raices(inicio) if hondo == 3]
    suyos = [(os.path.abspath(p["carpeta"]), os.path.basename(p["carpeta"]), True) for p in proyectos if not p.get("solo") and os.path.isdir(p.get("carpeta") or "")]
    halladas = {}
    for ruta, llamado, es_carpeta in (*suyos, *_recorrer(cerca, segundos)):
        suyas = _nombre_en_palabras(llamado) if es_carpeta else []
        propias = [p for p in suyas if len(p) > 4 and p not in _DE_DENTRO and not _RE_COSA.fullmatch(p) and not _RE_COSA_CON_NOMBRE.fullmatch(p)]
        if propias and _parece_proyecto(ruta, dichas, llamado) and not _es_base(ruta, inicio):
            halladas.setdefault(os.path.normcase(ruta), (len(suyas), ruta))
    tope = max((cuantas for cuantas, _ in halladas.values()), default=0)
    mejores = [ruta for cuantas, ruta in halladas.values() if cuantas == tope]
    fuera = [r for r in mejores if not any(o != r and r.startswith(o + os.sep) for o in mejores)]
    return fuera[0] if len(fuera) == 1 else ""


def encontrar_lugar(texto, proyectos=(), home=None, segundos=2.5, base=None):
    """La carpeta o el archivo de los que habla `texto`, sin que nadie dicte su ruta.

    `proyectos` son los que ha hecho o tocado el coder, del más reciente al más antiguo:
    {"carpeta", "nombre", "pedido"}. Ganan a una carpeta cualquiera que se llame parecido. Con `base` solo se mira ahí dentro."""
    texto = texto or ""
    inicio = home or os.path.expanduser("~")
    proyectos = [p for p in proyectos if os.path.isdir(p.get("carpeta") or "")]

    escrita = _RE_RUTA.search(texto)
    if escrita:
        # Una ruta dictada dentro de una frase no dice dónde acaba: se recorta palabra a palabra hasta que exista.
        trozo = escrita.group(0).rstrip(" .,;:)'’")
        while trozo:
            ruta = os.path.join(inicio, trozo[2:]) if trozo.startswith("~") else trozo
            if os.path.isdir(ruta):
                return Lugar(os.path.normpath(ruta))
            if os.path.isfile(ruta):
                return lugar_de_archivo(ruta, inicio)
            trozo = trozo.rpartition(" ")[0].rstrip(" .,;:)'’")

    menciones = list(_menciones(texto))
    largas = [m for m in _menciones(texto, entero=True) if m not in menciones]
    if largas:
        # Manda el nombre más largo que exista tal cual: «Vuelta al Cole» antes que «Vuelta».
        llamadas = [_nombre_en_palabras(os.path.basename(p["carpeta"])) for p in proyectos] + [_palabras(p.get("nombre")) for p in proyectos]
        llamadas += [_nombre_en_palabras(suyo) for _, suyo, es_carpeta in _recorrer(_raices(inicio), segundos / 2) if es_carpeta]
        for cosa_larga, nombre_largo in largas:
            suya = max((n for n in llamadas if n and nombre_largo[:len(n)] == n), key=len, default=[])
            i = next((i for i, (c, corto) in enumerate(menciones) if c == cosa_larga and nombre_largo[:len(corto)] == corto and len(suya) > len(corto)), None)
            if i is not None:
                menciones[i] = (cosa_larga, suya)
    cosa, nombre = menciones[0] if menciones else ("", [])
    if len(menciones) > 1 and re.match(r"carpeta|directorio", cosa):
        # «en la carpeta de trabajo tengo un programa de la tienda»: primero la carpeta y, dentro, el programa.
        fuera = encontrar_lugar(f"{cosa} {' '.join(nombre)}", proyectos, inicio, segundos)
        if fuera.carpeta and not fuera.solo:
            if any(os.path.exists(os.path.join(fuera.carpeta, m)) for m in _MARCAS_PROYECTO):
                return fuera
            dentro = encontrar_lugar(f"{menciones[1][0]} {' '.join(menciones[1][1])}", (), inicio, segundos, base=fuera.carpeta)
            return dentro if dentro.carpeta or dentro.opciones else fuera
    if _RE_ULTIMO.search(texto) and proyectos:
        return Lugar(os.path.abspath(proyectos[0]["carpeta"]), tuple(proyectos[0].get("solo") or ()))
    archivo = _RE_ARCHIVO.search(texto)
    if archivo and nombre and _parte(_palabras(archivo.group(0)), nombre) == 1.0:
        nombre = []                                             # «el archivo ventas.py» no nombra una carpeta

    base = base or carpeta_mentada_en(texto, inicio)
    # «el script de descargas» es el que ordena Descargas, no la carpeta.
    es_suyo = not re.match(r"carpeta|directorio", cosa) and any(set(nombre) <= {*_palabras(os.path.basename(p["carpeta"])), *_palabras(p.get("nombre"))} for p in proyectos)
    if nombre and not archivo and not es_suyo:
        for patron, carpeta in mapa_patrones_destino(inicio):
            if re.fullmatch(patron, " ".join(nombre), re.IGNORECASE) and os.path.isdir(carpeta):
                return Lugar(carpeta)

    dichas = [p for p in _palabras(texto) if p not in _VACIAS and p not in _DE_DENTRO]
    candidatas = {}

    def puntuar(carpeta, suyas, contexto=(), propio=0.0, solo=(), dicho=nombre):
        if dicho:
            puntos = 0.7 * _parte(dicho, [*suyas, *contexto]) + 0.3 * _parte(suyas, dicho)
        else:                               # «modifica mi calculadora»: su nombre entero está dicho; gana el más largo
            entero = _parte(suyas, dichas) == 1.0 and len("".join(suyas)) >= 5
            puntos = (0.7 + 0.06 * min(len(suyas), 5)) * entero
        if puntos >= 0.6:
            clave = os.path.normcase(os.path.abspath(carpeta)), solo
            if propio and dicho and _parte(dicho, [*suyas, *contexto]) < 1.0:
                propio = 0.1                    # «la tienda voltrix» no es la tienda que hizo el coder si hay una que se llama así
            candidatas[clave] = max(candidatas.get(clave, (0.0, "", ())), (puntos + propio, os.path.abspath(carpeta), solo))

    def completar(palabras):
        """«la pelu» es la peluquería: lo que se dijo a medias, con la palabra entera si solo puede ser una."""
        def entera(dicha):
            caben = {p for p in palabras if p.startswith(dicha)} if len(dicha) > 3 or dicha in _A_MEDIAS else ()
            return caben.pop() if len(caben) == 1 else dicha
        return [entera(d) for d in nombre]

    def en_los_suyos(a_medias=False):
        for orden, proyecto in enumerate(proyectos):
            # Con dos barberías hechas, «la barbería» es la última: cuenta igual cómo se llama y con qué palabras se pidió.
            # De un archivo suelto del escritorio cuenta su nombre, no «escritorio».
            solo = tuple(proyecto.get("solo") or ())
            llamado = os.path.splitext(solo[0])[0] if solo else os.path.basename(proyecto["carpeta"])
            conocido = [*_palabras(llamado), *_palabras("" if solo else proyecto.get("nombre")), *_palabras(proyecto.get("pedido"))]
            dicho = completar([*_palabras(llamado), *_palabras("" if solo else proyecto.get("nombre"))]) if a_medias else nombre
            suyas = dicho if dicho and _parte(dicho, conocido) == 1.0 else _nombre_en_palabras(llamado)
            puntuar(proyecto["carpeta"], suyas, conocido if dicho else (), 0.5 - orden * 0.001, solo, dicho)

    en_los_suyos()
    carpetas, codigos = [], []
    if archivo or max((puntos for puntos, _, _ in candidatas.values()), default=0.0) < 1.0:
        archivos = []
        for ruta, llamado, es_carpeta in _recorrer([(base, 3)] if base else _raices(inicio), segundos):
            if es_carpeta:
                carpetas.append((ruta, _nombre_en_palabras(llamado)))
                if nombre or _parece_proyecto(ruta, dichas, llamado):
                    puntuar(*carpetas[-1])
            elif archivo and llamado.lower() == archivo.group(0).lower():
                archivos.append(ruta)
            elif _RE_CODIGO.search(llamado) or llamado.lower() in ("package.json", "readme.md"):
                codigos.append(ruta)
        if archivos and not (nombre and candidatas):
            if len(archivos) == 1:
                return lugar_de_archivo(archivos[0], inicio)
            return Lugar(opciones=tuple(archivos[:4]), buscado=archivo.group(0))
    if nombre and not candidatas and not archivo:
        # Ninguna carpeta se llama así. Puede ser un archivo («el script de renombrar»), un nombre a medias («la pelu») o lo que pone en su título.
        de_codigo = [c for c in codigos if _RE_CODIGO.search(c)]
        hallado = _de_archivos([c for c in de_codigo if _parte(nombre, _palabras(os.path.splitext(os.path.basename(c))[0])) == 1.0], proyectos, inicio, nombre)
        if hallado:
            return hallado
        en_los_suyos(a_medias=True)
        for ruta, suyas in carpetas if not candidatas else ():
            puntuar(ruta, suyas, dicho=completar(suyas))
        if not candidatas:
            fin = time.monotonic() + 1.0
            hallado = _de_archivos([c for c in codigos[:400] if time.monotonic() < fin and _parte(nombre, _letrero(c)) == 1.0], proyectos, inicio, nombre)
            if hallado:
                return hallado
        elif not _A_MEDIAS.intersection(nombre):
            return Lugar(buscado=" ".join(nombre), posible=max(candidatas.values())[1])
    if not candidatas and not nombre and not archivo:
        # «en la caja del bar quiero dividir la cuenta»: un proyecto que comparte palabras con la frase da para preguntar.
        sueltas = [p for p in dichas if len(p) > 2 and p not in _CORTAN and p not in _MENCION and p not in _RESPUESTA and not _RE_COSA.fullmatch(p)]
        contadas = {}
        for ruta, suyas in [*carpetas, *((c, _palabras(os.path.splitext(os.path.basename(c))[0])) for c in codigos if _RE_CODIGO.search(c))]:
            comunes = {d for d in sueltas if any(_iguales(d, s) for s in suyas)}
            if comunes:
                contadas.setdefault(ruta if os.path.isdir(ruta) else os.path.dirname(ruta), set()).update(comunes)
        con_codigo = {os.path.dirname(c) for c in codigos}
        mejores = sorted(((len(comunes), ruta) for ruta, comunes in contadas.items() if ruta in con_codigo and not _es_base(ruta, inicio)), reverse=True)
        if mejores and (len(mejores) == 1 or mejores[0][0] > mejores[1][0]) and not _RE_COSA_CON_NOMBRE.search(texto):
            return Lugar(posible=mejores[0][1], buscado=" ".join(sorted(contadas[mejores[0][1]])))
    if not candidatas:
        propia = _RE_COSA_CON_NOMBRE.search(texto)
        return Lugar(buscado=" ".join(nombre) or (archivo or propia or [""])[0])

    mejores = sorted(candidatas.values(), reverse=True)
    tope = mejores[0][0]
    if tope > 1.0:                                              # la hizo el coder
        return Lugar(*mejores[0][1:])
    empatadas = [ruta for puntos, ruta, _ in mejores if tope - puntos < 0.05]
    # Una carpeta y otra igual dentro de ella son la misma cosa: vale la de fuera.
    fuera = [r for r in empatadas if not any(o != r and r.startswith(o + os.sep) for o in empatadas)]
    if len(fuera) == 1:
        return Lugar(fuera[0])
    return Lugar(opciones=tuple(sorted(fuera, key=os.path.getmtime, reverse=True)[:4]), buscado=" ".join(nombre))
