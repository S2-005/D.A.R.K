"""Ejecuta un programa recién escrito en una copia desechable de su carpeta.

Uso: python -I ensayo.py <copia> <guion> [<programa principal> [cambio]]

El guion es Python: prepara muestras y llama a correr("programa.py", "argumento", entrada="lo que
teclea la persona\\n"), o importa las funciones del programa y las prueba; en ese caso la ventana se
abre aquí al final, para que nadie entregue un programa que nunca se ha abierto. Un gancho de auditoría frena los descuidos de un programa a medio hacer: leer,
escribir o borrar fuera de la copia, salir a internet y abrir otros programas. Es una barandilla contra
errores, no una cárcel para código hostil.

El mismo gancho sigue los archivos que el guion crea como muestra, que hacen de archivos de la persona. Si
el programa los mueve, borra o pisa, su contenido tiene que seguir en algún sitio al acabar.
"""
import getpass
import hashlib
import base64
import ctypes  # noqa: F401  (se carga antes de cerrar la puerta: por sí solo ya abre kernel32)
import contextlib
import io
import linecache
import os
import re
import runpy
import sys
import threading
import time
import traceback
import webbrowser

COPIA = os.path.realpath(sys.argv[1])
PERSONA = os.path.realpath(os.path.expanduser("~"))      # su carpeta de usuario, vacía y al lado de la copia
LEGIBLES = tuple({os.path.normcase(os.path.realpath(p)) for p in (COPIA, PERSONA, sys.prefix, sys.base_prefix, os.path.dirname(os.__file__))})
ESCRIBIBLES = (os.path.normcase(COPIA), os.path.normcase(PERSONA))
BIBLIOTECAS = tuple({os.path.normcase(os.path.realpath(p)) for p in (sys.prefix, sys.base_prefix, os.path.dirname(os.__file__))})
VACIO = {"nul", r"\\.\nul", "/dev/null"}
RUTAS = {"os.remove": 1, "os.rename": 2, "os.rmdir": 1, "os.mkdir": 1, "os.link": 2, "os.symlink": 2, "os.truncate": 1, "os.chmod": 1, "os.utime": 1}
PROHIBIDO = (
    "subprocess.", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.fork", "os.startfile", "os.kill",
    "ctypes.dlopen", "ctypes.dlsym", "winreg.", "_winapi.CreateProcess", "_winapi.CreateFile", "_winapi.CreateNamedPipe",
    "_winapi.CreateJunction", "socket.getaddrinfo", "socket.gethostby", "socket.sendto", "socket.sendmsg",
)
MAX_SALIDA = 200_000

corridos: list[str] = []
fallos: list[str] = []
dormir = time.sleep
de_la_persona: set[str] = set()      # rutas que escribió el guion
en_peligro: dict[bytes, str] = {}    # huella de lo que el programa borró o pisó -> cómo se llamaba
mirando = False


def _dentro(ruta, raices) -> bool:
    if isinstance(ruta, int) or ruta is None:
        return True
    real = os.path.normcase(os.path.realpath(os.fsdecode(ruta)))
    return real in VACIO or any(real == r or real.startswith(r.rstrip("\\/") + os.sep) for r in raices)


def _de_una_biblioteca(que) -> bool:
    """pypdfium2 y otras traen su propia DLL dentro de Python; las de Windows siguen cerradas."""
    nombre = str(getattr(que, "_name", que) or "")
    return os.path.isabs(nombre) and _dentro(nombre, BIBLIOTECAS)


def _real(ruta) -> str:
    return os.path.normcase(os.path.realpath(os.fsdecode(ruta)))


def _lo_hace_el_programa() -> bool:
    marco = sys._getframe(2)
    while marco is not None:
        if os.path.normcase(marco.f_code.co_filename).startswith(ESCRIBIBLES[0] + os.sep):
            return True
        marco = marco.f_back
    return False


def _huella(ruta) -> bytes:
    with open(ruta, "rb") as archivo:
        return hashlib.file_digest(archivo, "sha256").digest()


def _cuidar(suceso, datos):
    """Antes de que se toque un archivo de la persona, apunta qué contenido no puede desaparecer."""
    pisa = borra = ""
    programa = _lo_hace_el_programa()
    if suceso == "open":
        ruta, modo, banderas = datos
        if isinstance(ruta, int) or "a" in (modo or "") or not (any(c in (modo or "") for c in "wx+") or (banderas or 0) & os.O_TRUNC):
            return
        pisa = _real(ruta)
    elif suceso in ("shutil.copyfile", "_winapi.CopyFile2"):
        pisa = _real(datos[1])
    elif suceso == "os.remove":
        borra = _real(datos[0])
    elif suceso == "os.rename":
        origen, pisa = _real(datos[0]), _real(datos[1])
        if origen == pisa:
            return
    toca = pisa or borra
    if os.path.isfile(toca) and os.path.getsize(toca):
        if not programa:
            en_peligro.pop(_huella(toca), None)      # el guion recoge lo suyo
        elif toca in de_la_persona:
            en_peligro.setdefault(_huella(toca), os.path.basename(os.fsdecode(datos[suceso not in ("open", "os.remove")])))
    de_la_persona.discard(toca)
    if suceso == "os.rename" and origen in de_la_persona:
        de_la_persona.discard(origen)
        de_la_persona.add(pisa)
    elif pisa and not programa and suceso != "os.rename":
        de_la_persona.add(pisa)


def _perdidos() -> list[str]:
    """Lo que el programa borró o pisó y ya no está en ninguna parte de la copia."""
    quedan = {_huella(os.path.join(c, a)) for raiz in (COPIA, PERSONA) for c, _, archivos in os.walk(raiz) for a in archivos} if en_peligro else set()
    return sorted({nombre for huella, nombre in en_peligro.items() if huella not in quedan})


def _vigilar(suceso, datos):
    global mirando
    if mirando:
        return
    if suceso in ("open", "shutil.copyfile", "_winapi.CopyFile2", "os.remove", "os.rename"):
        mirando = True
        try:
            _permitir(suceso, datos)
            _cuidar(suceso, datos)
        finally:
            mirando = False
    else:
        _permitir(suceso, datos)


def _permitir(suceso, datos):
    if suceso in ("shutil.copyfile", "_winapi.CopyFile2"):
        for ruta, raices in zip(datos, (LEGIBLES, ESCRIBIBLES)):
            if not _dentro(ruta, raices):
                raise PermissionError(f"El ensayo no deja copiar fuera de su carpeta: {ruta}")
    elif suceso == "open":
        ruta, modo, banderas = datos
        escribe = (isinstance(modo, str) and any(c in modo for c in "wax+")) or (isinstance(banderas, int) and banderas & (os.O_WRONLY | os.O_RDWR))
        if not _dentro(ruta, ESCRIBIBLES if escribe else LEGIBLES):
            raise PermissionError(f"El ensayo no deja {'escribir' if escribe else 'leer'} fuera de su carpeta: {ruta}")
    elif suceso in RUTAS:
        for ruta in datos[:RUTAS[suceso]]:
            if not _dentro(ruta, ESCRIBIBLES):
                raise PermissionError(f"El ensayo no deja tocar nada fuera de su carpeta: {ruta}")
    elif suceso in ("os.listdir", "os.scandir", "os.chdir", "sqlite3.connect"):
        if str(datos[0]) != ":memory:" and not _dentro(datos[0], LEGIBLES):
            raise PermissionError(f"El ensayo no deja mirar fuera de su carpeta: {datos[0]}")
    elif suceso in ("socket.connect", "socket.bind"):
        # asyncio abre un par de enchufes locales para sí mismo; eso sí se permite.
        destino = datos[1] if isinstance(datos[1], tuple) else ("", 0)
        if destino[0] not in ("127.0.0.1", "::1") or 0 < destino[1] < 49152:
            raise PermissionError("En el ensayo no hay internet.")
    elif suceso == "ctypes.dlopen" and (_de_una_biblioteca(datos[0]) or str(datos[0]).lower() in ("shcore", "user32")):
        return
    elif suceso == "ctypes.dlsym" and (_de_una_biblioteca(datos[0]) or datos[1] in ("SetProcessDpiAwareness", "SetProcessDPIAware", "GetSystemMetrics")):
        return                      # lo que se usa para que una ventana no salga borrosa
    elif suceso.startswith(PROHIBIDO):
        raise PermissionError(f"En el ensayo no se abren otros programas ni internet ({suceso}).")


class _Salida(io.TextIOBase):
    """Escribe en la salida de verdad y guarda copia; corta a quien no para de escribir."""

    def __init__(self, destino):
        self.destino, self.texto = destino, io.StringIO()

    def writable(self):
        return True

    def write(self, texto):
        if self.texto.tell() > MAX_SALIDA:
            raise RuntimeError("El programa escribe sin parar.")
        self.texto.write(texto)
        return self.destino.write(texto)

    def flush(self):
        self.destino.flush()

    encoding = "utf-8"

    def reconfigure(self, **_):
        """Muchos programas piden UTF-8 a la consola al empezar; aquí ya lo es."""

    @property
    def buffer(self):
        return _EnBruto(self)


class _EnBruto(io.BufferedIOBase):
    """Para quien escribe bytes en sys.stdout.buffer."""

    def __init__(self, salida):
        self.salida = salida

    def writable(self):
        return True

    def write(self, datos):
        self.salida.write(bytes(datos).decode("utf-8", "replace"))
        return len(datos)


class Resultado:
    def __init__(self, codigo, salida):
        self.codigo, self.salida = codigo, salida

    def __contains__(self, texto):
        return texto in self.salida

    def __str__(self):
        return self.salida


def correr(programa, *argumentos, entrada="", debe_fallar=False):
    """Lo que pasaría con un doble clic (sin argumentos) o soltándole archivos encima."""
    ruta = os.path.join(COPIA, programa)
    if not os.path.isfile(ruta):
        raise FileNotFoundError(f"No existe {programa}")
    corridos.append(programa)
    print("$", programa, *argumentos)
    for nombre, modulo in list(sys.modules.items()):
        if nombre != "__main__" and os.path.normcase(getattr(modulo, "__file__", None) or "").startswith(ESCRIBIBLES[0]):
            del sys.modules[nombre]
    antes = sys.argv, sys.stdin, sys.stdout, sys.path[:]
    salida = _Salida(sys.stdout)
    if isinstance(entrada, _Persona):
        entrada.salida = salida
    for carpeta, _, nombres in os.walk(COPIA):
        for nombre in nombres:
            if nombre.lower().endswith((".py", ".pyw")):
                with open(os.path.join(carpeta, nombre), encoding="utf-8", errors="replace") as archivo:
                    texto = archivo.read()
                _TRAE.update({clave: True for clave in _TRAE if clave in texto})
    if _TRAE["turtle"]:
        _tortuga()
    if _TRAE["ImageGrab"]:                  # la pantalla y el portapapeles de la persona no salen de su equipo
        from PIL import Image, ImageGrab
        ImageGrab.grab, ImageGrab.grabclipboard = lambda *_, **__: Image.new("RGB", (1280, 720), "white"), lambda: None
    sys.argv, sys.stdin, sys.stdout = [ruta, *map(str, argumentos)], io.StringIO(entrada) if isinstance(entrada, str) else entrada, salida
    sys.path.insert(0, os.path.dirname(ruta))
    codigo = 0
    try:
        runpy.run_path(ruta, run_name="__main__")
    except SystemExit as fin:
        if isinstance(fin.code, str):
            print(fin.code)
        codigo = fin.code if isinstance(fin.code, int) else int(fin.code is not None)
    except EOFError as error:
        raise AssertionError(f"{programa} pide más datos de los que le das en «entrada»") from error
    finally:
        sys.argv, sys.stdin, sys.stdout, sys.path[:] = antes
        os.chdir(COPIA)
    if bool(codigo) != debe_fallar:
        raise AssertionError(f"{programa} terminó con código {codigo}")
    return Resultado(codigo, salida.texto.getvalue())


# El paseo: abrir el programa y tocarlo todo, como quien lo estrena ------------------------------------------
MUESTRA = {
    "Downloads": {
        "Factura luz marzo.pdf": 2024, "factura_agua_2023.pdf": 2023, "Manufactura de sillas.pdf": 2024, "IMG_2041.jpg": 2023, "playa con niños.JPG": 2024, "playa con niños.png": 2024,
        "factura escaneada.png": 2024, "atardecer.png": 2025, "vídeo cumpleaños.mp4": 2025, "canción.mp3": 2022, "instalador_zoom.exe": 2025, "setup.msi": 2024,
        "notas.txt": 2025, "notas (1).txt": 2025, "gastos.csv": 2025, "contactos.json": 2025, "contrato.docx": 2024, "trabajo.zip": 2025,
        "película.mkv.crdownload": 2025, "Proyecto/léeme.txt": 2025,
    },
    "Documents": {"notas.txt": 2023, "lista de la compra.txt": 2025}, "Pictures": {"IMG_2041.jpg": 2024}, "Desktop": {"pendiente.txt": 2025},
}
_NO_TOCAR = re.compile(r"\W*(?:salir\b.*|(?:cerrar|cancelar|exit|quit|no)(?: (?:la |el |este )?(?:ventana|programa|aplicaci[oó]n|juego))?)\W*", re.I)
_AL_FINAL = re.compile(r"deshac|restaur|reinici|borrar|limpiar|vaciar|quitar|elimin", re.I)
_SI_O_NO = re.compile(r"\bs\s*/\s*n\b|\bs[ií]\s*(?:/|o)\s*no\b", re.I)
_CASILLAS = ("Checkbutton", "TCheckbutton", "Radiobutton", "TRadiobutton")
_BOTONES, _CAMPOS = ("Button", "TButton"), ("Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox")
paseando = False
quien, nombrado = "Ana", False          # el nombre que da la persona, y si se lo han pedido
reabierto = False          # la segunda vez solo se mira si lo guardado sigue ahí


DE_PIE = "IMG_2041.jpg"


def _como_se_ve(ruta) -> str:
    """De una foto nueva, su tamaño; y si la que estaba de pie ha quedado tumbada, también."""
    if not ruta.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        return ""
    try:
        from PIL import Image, ImageOps
        ancho, alto = ImageOps.exif_transpose(Image.open(ruta)).size
    except Exception:       # no es una foto, o el equipo no sabe abrirlas
        return ""
    tumbada = os.path.splitext(DE_PIE)[0] in os.path.basename(ruta) and ancho > alto
    return f" (foto de {ancho} × {alto}, {os.path.getsize(ruta) // 1024} KB{'; el original está de pie y esta sale tumbada' if tumbada else ''})"


def _foto(nombre) -> bytes:
    """Una foto de tamaño normal si el equipo sabe hacerlas; si no, una mínima que también se abre."""
    try:
        from PIL import Image
    except ImportError:
        mini = "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABsSFBcUERsXFhceHBsgKEIrKCUlKFE6PTBCYFVlZF9VXVtqeJmBanGQc1tdhbWGkJ6jq62rZ4C8ybqmx5moq6T/wAALCAAQABABAREA/8QAFQABAQAAAAAAAAAAAAAAAAAAAAP/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAA/AKAP/9k="
        return base64.b64decode(mini) + nombre.encode() if nombre.lower().endswith(".jpg") else b""
    tono = sum(nombre.encode()) % 256
    fondo = Image.linear_gradient("L").resize((1600, 1200))
    foto = Image.merge("RGB", (fondo, fondo.rotate(180), Image.new("L", fondo.size, tono)))
    giro = Image.Exif()
    giro[0x0112] = 6 if nombre == DE_PIE else 1         # como las guarda un móvil: tumbada, con una marca que dice cómo ponerla de pie
    foto.save(bolsa := io.BytesIO(), "PNG" if nombre.lower().endswith(".png") else "JPEG", quality=88, exif=giro)
    return bolsa.getvalue()


def _pdf(nombre) -> bytes:
    """Un PDF de una página, con su nombre escrito, que cualquier lector abre."""
    letra = f"BT /F1 18 Tf 60 760 Td ({nombre[:-4]}) Tj 0 -30 Td (Total: 61,20 EUR) Tj ET".encode("latin-1", "replace")
    piezas = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
              b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
              b"<</Length %d>>stream\n%s\nendstream" % (len(letra), letra), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"]
    salida, sitios = b"%PDF-1.4\n", []
    for n, pieza in enumerate(piezas, 1):
        sitios.append(len(salida))
        salida += b"%d 0 obj%s endobj\n" % (n, pieza)
    tabla = b"".join(b"%010d 00000 n \n" % s for s in sitios)
    return salida + b"xref\n0 6\n0000000000 65535 f \n" + tabla + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % len(salida)


def _word(nombre) -> bytes:
    import zipfile
    oficio, casa = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml", "http://schemas.openxmlformats.org"
    with zipfile.ZipFile(bolsa := io.BytesIO(), "w") as archivo:
        archivo.writestr("[Content_Types].xml", f'<Types xmlns="{casa}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="{oficio}"/></Types>')
        archivo.writestr("_rels/.rels", f'<Relationships xmlns="{casa}/package/2006/relationships"><Relationship Id="r1" '
                         f'Type="{casa}/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        archivo.writestr("word/document.xml", f'<w:document xmlns:w="{casa}/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>{nombre[:-5]}</w:t></w:r></w:p></w:body></w:document>')
    return bolsa.getvalue()


def _contenido(nombre) -> bytes:
    import zipfile
    import zlib
    if nombre.lower().endswith((".jpg", ".png")) and (foto := _foto(nombre)):
        return foto
    if nombre.endswith(".pdf"):
        return _pdf(nombre)
    if nombre.endswith(".docx"):
        return _word(nombre)
    if nombre.endswith(".png"):
        def trozo(que, datos):
            return len(datos).to_bytes(4, "big") + que + datos + zlib.crc32(que + datos).to_bytes(4, "big")
        tinta = zlib.crc32(nombre.encode()).to_bytes(4, "big")[:3]
        fila = b"\0" + tinta * 8
        return b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", (8).to_bytes(4, "big") * 2 + b"\x08\x02\0\0\0") + trozo(b"IDAT", zlib.compress(fila * 8)) + trozo(b"IEND", b"")
    if nombre.endswith(".zip"):
        with zipfile.ZipFile(bolsa := io.BytesIO(), "w") as archivo:
            archivo.writestr("léeme.txt", nombre)
        return bolsa.getvalue()
    if nombre.endswith(".csv"):
        return "fecha;concepto;importe\n03/01/2025;Luz;61,20\n15/01/2025;Súper;84,75\n02/02/2025;Luz;58,90\n".encode()
    if nombre.endswith(".json"):
        return '[{"nombre": "Ana", "telefono": "600 000 001"}, {"nombre": "Óscar", "telefono": "600 000 002"}]'.encode()
    if nombre.endswith(".txt"):
        return f"Apuntes de {nombre}\nLlamar a Óscar el martes\n\nComprar pan, leche y café\n".encode()
    return f"contenido de {nombre}".encode()


def _muestra():
    """Las carpetas de alguien normal: es lo que encontrará el programa el primer día."""
    for carpeta, archivos in MUESTRA.items():
        for nombre, anio in archivos.items():
            ruta = os.path.join(PERSONA, carpeta, *nombre.split("/"))
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "wb") as archivo:
                archivo.write(_contenido(nombre) + (b"" if carpeta == "Downloads" else f"\n{carpeta}".encode()))
            cuando = time.mktime((anio, 5, 12, 10, 30, 0, 0, 0, -1))
            os.utime(ruta, (cuando, cuando))


def _estado() -> dict[str, bytes]:
    """Dónde está cada archivo de la persona y los que haya junto al programa."""
    salida = {}
    for raiz, nombre in ((PERSONA, ""), (COPIA, "junto al programa")):
        for carpeta, dentro, archivos in os.walk(raiz):
            dentro[:] = [d for d in dentro if d not in ("AppData", "__pycache__")]
            for archivo in archivos:
                if archivo == "movimientos.jsonl":       # el apunte de mover_seguro, que ya está probado
                    continue
                ruta = os.path.join(carpeta, archivo)
                salida[os.path.join(nombre, os.path.relpath(ruta, raiz))] = _huella(ruta)
    return salida


def _cambios(antes, ahora) -> str:
    idos, nuevos, dichos = [r for r in antes if r not in ahora], [r for r in ahora if r not in antes], []
    for ruta in list(idos):
        if destino := next((n for n in nuevos if ahora[n] == antes[ruta]), None):
            nuevos.remove(destino)
            idos.remove(ruta)
            dichos.append(f"«{ruta}» pasa a «{destino}»")
    for ruta in nuevos:
        real = os.path.join(COPIA, os.path.relpath(ruta, "junto al programa")) if ruta.startswith("junto al programa") else os.path.join(PERSONA, ruta)
        with open(real, "rb") as archivo:
            principio = archivo.read(240)
        texto = " ".join(principio.decode("utf-8", "replace").split())
        dichos.append(f"crea «{ruta}»{_como_se_ve(real)}" + (f", que empieza así: {texto[:160]}" if b"\0" not in principio and texto else ""))
    dichos += [f"borra «{r}»" for r in idos] + [f"cambia «{r}» por dentro" for r in ahora if r in antes and ahora[r] != antes[r]]
    return "; ".join(dichos[:24]) + (f" y {len(dichos) - 24} más" if len(dichos) > 24 else "")


def _contestar(pregunta, vez=0) -> str:
    """Lo que escribiría cualquiera ante esa pregunta. Si la repite, prueba otra cosa."""
    global nombrado
    p = pregunta.lower()
    if _SI_O_NO.search(p):
        return "n" if vez % 2 else "s"
    if re.search(r"dd\W+mm|(?:aaaa|yyyy)\W*mm|\bfecha\b", p) and vez < 2:
        return "2025-03-15" if re.search(r"(?:aaaa|yyyy)\W*mm", p) else "15/03/2025"
    if (entre := re.search(r"[(\[]([^()\[\]]{3,80})[)\]]", pregunta)) and len(partes := [x.strip(" '\"«»") for x in re.split(r"[/,|]| o ", entre[1]) if x.strip()]) > 1 and not any(" " in x for x in partes):
        return partes[vez % len(partes)]
    if re.search(r"\bletra\b", p):
        return "aeosrnidlcmu"[vez % 12]
    if vez > 1:
        return ("3", "Ana", "s", "1")[vez % 4]
    for clave, dice in (
        (r"carpeta|directorio|folder", os.path.join(PERSONA, "Downloads")), (r"csv|excel|tabla|gastos", os.path.join(PERSONA, "Downloads", "gastos.csv")),
        (r"\bruta|archivo|fichero", os.path.join(PERSONA, "Downloads", "notas.txt")),
        (r"intro\b|enter\b|pulsa|presiona", ""), (r"\bd[ií]a\b", "15/03/2025"), (r"hora\b", "10:30"), (r"correo|email", "ana@ejemplo.es"),
        (r"importe|precio|euros|€|coste|cuesta|dinero|gasto\b", "12,50"), (r"cu[aá]nt|n[uú]mero|edad|cantidad|a[nñ]os|minutos|peso|altura|\d", "3"), (r"nombre|qui[eé]n|jugador|\bllam[ao]", "Ana"),
    ):
        if re.search(clave, p):
            nombrado = nombrado or dice == "Ana"
            return quien if dice == "Ana" else dice
    return quien if vez else "3"


class _Persona(io.TextIOBase):
    """Contesta por teclado a lo que el programa pregunta, y se va cuando ya lo ha visto todo."""
    encoding = "utf-8"

    def __init__(self):
        self.salida, self.leido, self.hechas = None, 0, 0
        self.veces, self.reacciones, self.opciones, self.margen, self.adios = {}, {}, set(), None, 0

    def readable(self):
        return True

    def isatty(self):
        return True

    def reconfigure(self, **_):
        pass

    def readline(self, *_):
        sys.stdout.flush()
        todo = self.salida.texto.getvalue()
        nuevo, dicho = todo[self.leido:], todo[-1500:]
        pregunta = next((x.strip() for x in reversed(dicho.splitlines()) if x.strip()), "")
        vez = self.veces[pregunta] = self.veces.get(pregunta, -1) + 1
        self.hechas += 1
        antes = self.reacciones.setdefault(pregunta, [])
        antes.append(nuevo.replace(pregunta, "").strip())
        if self.adios or len(antes) > 4 and antes[-1] and len(set(antes[-4:])) == 1:
            self.adios += 1                 # nada de lo que contesta cambia nada: intenta acabar, y si tampoco, lo deja
            if self.adios > 3:
                self._dejarlo(f"conteste lo que conteste, siempre dice lo mismo: «{antes[-1][:160]}»")
        if self.hechas > 30 or vez > (12 if self.margen else 7):
            self._dejarlo("sigue preguntando y la persona cierra la ventana")
        respuesta = ("", "fin", "salir")[self.adios - 1] if self.adios else self._irse(dicho, vez)
        if respuesta is None:
            respuesta = self._probar_numero(pregunta, dicho, vez) or self._de_la_lista(pregunta, dicho) or _contestar(pregunta, vez)
        sys.stdout.write(respuesta + "\n")
        sys.stdout.flush()
        self.leido = len(self.salida.texto.getvalue())
        return respuesta + "\n"

    @staticmethod
    def _dejarlo(por_que):
        print(f"\n({por_que})")
        raise SystemExit(0)

    @staticmethod
    def _irse(dicho, vez):
        """Cómo se sale, si el programa lo dice: «0 para salir», «escriba fin para terminar», «Intro para acabar»."""
        fin = r"para (?:salir|terminar|acabar|parar|finalizar|volver)"
        if vez < 3:
            return None
        if re.search(rf"(?:intro|enter|vac[ií]o|en blanco)\W+{fin}", dicho, re.I):
            return ""
        como = re.search(rf"\b(\w+)[»\"')\]]*\s+{fin}", dicho, re.I) or re.search(rf"{fin}[^\n«\"']*[«\"'](\w+)", dicho, re.I)
        return como[1] if como else None

    def _de_la_lista(self, pregunta, dicho) -> str:
        """De un menú numerado, una opción que aún no haya probado y al final la de salir. Una lista de archivos no es un menú."""
        menu = dict(re.findall(r"^\s*\[?(\d+|[a-zA-Z])[\]).:-]+\s*(.+)$", dicho, re.M))
        pide = re.search(r"opci[oó]n|elij|elig|escog|selecciona|men[uú]|n[uú]mero", pregunta, re.I) or not re.search(r"\w{3}", pregunta) or re.match(r"\[?\w[\]).:-]", pregunta)
        if len(menu) < 2 or not pide or _SI_O_NO.search(pregunta):
            return ""
        quedan = [k for k, que in menu.items() if k not in self.opciones and not _NO_TOCAR.fullmatch(que)]
        elegida = quedan[0] if quedan else next((k for k, que in menu.items() if _NO_TOCAR.fullmatch(que)), "")
        self.opciones.add(elegida)
        return elegida

    def _probar_numero(self, pregunta, dicho, vez) -> str:
        """En «un número del 1 al 100» juega de verdad: hace caso de «más alto» y «más bajo», y una vez se equivoca de tecla."""
        entre = re.search(r"(?:del?|entre)\s+(?:el\s+)?(\d+)\s+(?:al?|y|hasta)\s+(?:el\s+)?(\d+)", pregunta, re.I)
        if not entre:
            return ""
        if self.margen is None or vez == 0:
            self.margen = [int(entre[1]), int(entre[2]), None]
        bajo, alto, ultimo = self.margen
        pista = (dicho.rsplit(pregunta, 2) + [""])[-3].lower() if dicho.count(pregunta) > 1 else ""        # lo que dijo desde la última respuesta
        if ultimo is not None:
            if re.search(r"m[aá]s (?:alto|grande)|es mayor|sub[ea]|muy bajo|demasiado (?:bajo|peque)", pista):
                bajo = ultimo + 1
            elif re.search(r"m[aá]s (?:bajo|peque)|es menor|baj[ae]\b|muy alto|demasiado (?:alto|grande)", pista):
                alto = ultimo - 1
        if vez == 1:
            self.margen = [bajo, alto, None]
            return "hola"
        self.margen = [bajo, alto, (bajo + alto) // 2 if bajo <= alto else int(entre[1])]
        return str(self.margen[2])

    def read(self, n=-1):
        return self.readline()[:n if n > 0 else None]


_TRAE = {"mainloop(": False, "turtle": False, "ImageGrab": False}         # lo que usa el programa, sin haberlo abierto


def _vive(w) -> bool:
    try:
        return bool(w.winfo_exists())
    except Exception:       # la ventana entera ya no está
        return False


def _todos(w):
    """La ventana y lo que hay dentro, sin lo que el programa todavía tiene escondido."""
    yield w
    for hijo in w.winfo_children():
        if hijo.winfo_class() != "Menu" and hijo.winfo_manager():
            yield from _todos(hijo)


def _se_lee(w) -> str:
    clase = w.winfo_class()
    try:
        if hasattr(w, "wm_title"):
            return f"título de la ventana: {w.wm_title()}"
        if clase == "Text":
            return w.get("1.0", "end").strip()
        if clase == "Listbox":
            return " / ".join(map(str, w.get(0, "end")))
        if clase == "Treeview":
            filas, ver = [], list(w.get_children())
            while ver:
                filas.append(" ".join(str(x) for x in (w.item(ver[0], "text"), *(w.item(ver[0], "values") or ())) if str(x)))
                ver[:1] = w.get_children(ver[0])
            return " / ".join(filas)
        if clase == "Canvas":
            return " / ".join(w.itemcget(i, "text") for i in w.find_all() if w.type(i) == "text")
        if clase in _CAMPOS:
            return str(w.get())
        opciones = w.keys()
        if "textvariable" in opciones and str(w.cget("textvariable")):
            return str(w.getvar(str(w.cget("textvariable"))))
        return str(w.cget("text")) if "text" in opciones else ""
    except Exception:       # un control a medio destruir no cuenta nada
        return ""


def _apagado(w) -> bool:
    return w.instate(["disabled"]) if hasattr(w, "instate") else str(w.cget("state")) == "disabled"


def _pantalla(ventana) -> dict[str, str]:
    return {str(w): texto + (" (apagado)" if w.winfo_class() in _BOTONES and _apagado(w) else "") for w in _todos(ventana) if (texto := _se_lee(w))} if _vive(ventana) else {}


def _dibujos(ventana) -> list:
    """Las figuras de cada lienzo y dónde están: para saber si algo se ha movido."""
    return [[(i, w.coords(i), w.itemcget(i, "state")) for i in w.find_all()[:400]] for w in _todos(ventana) if w.winfo_class() == "Canvas"] if _vive(ventana) else []


def _lanzar(w, orden, tecla="", x=0, y=0) -> None:
    """Hace lo que el programa ató a una tecla o a un clic. No pasa por el teclado de verdad: la ventana no tiene el foco."""
    datos = {"#": 1, "b": 1, "f": 0, "h": 10, "k": 0, "s": 0, "t": 0, "w": 10, "x": x, "y": y, "A": tecla if len(tecla) == 1 else " " if tecla == "space" else "",
             "E": 0, "K": tecla or "??", "N": 0, "W": w, "T": 2 if tecla else 4, "X": x, "Y": y, "D": 0}
    if w.winfo_class() == "Canvas" and not tecla:
        w.dtag("current", "current")
        w.addtag_closest("current", x, y)
    try:
        w.tk.eval(re.sub(r"%(.)", lambda m: "{%s}" % datos[m[1]] if m[1] in datos else m[0], orden or ""))
    except Exception as error:
        if type(error).__name__ != "TclError" or "break" not in str(error):         # «break» es como un atajo dice «hasta aquí»
            raise


GENTE = ("Eva", "Óscar", "Lucía", "Iván", "Noa", "Tomás", "Inés", "Hugo")
_ANADE = re.compile(r"\b(?:a[nñ]ad|agreg|apunt|inscrib|guard|registr|nuev|crea|met(?:e|er)\b|alta\b)|^\W*\+\W*$", re.I)


def _rellenar(ventana) -> bool:
    """Escribe en los campos vacíos lo que pide la etiqueta de al lado."""
    puesto, etiqueta = False, ""
    for w in list(_todos(ventana)):
        clase = w.winfo_class()
        if clase in ("Label", "TLabel", "TLabelframe", "Labelframe"):
            etiqueta = _se_lee(w) or etiqueta
        elif clase in (*_CAMPOS, "Text") and not _se_lee(w) and not _apagado(w):
            opciones = w.cget("values") if clase == "TCombobox" else ()
            if clase == "Text":
                w.insert("1.0", "Llamar a Óscar el martes")
            elif opciones:
                w.set(opciones[0])
                w.event_generate("<<ComboboxSelected>>")
            elif str(w.cget("state")) != "readonly":
                w.insert(0, _contestar(etiqueta))
            if "<KeyRelease>" in (w.bind() or ()):
                _lanzar(w, w.bind("<KeyRelease>"), "a")
            puesto = True
    return puesto


def _marcada(w) -> bool:
    if hasattr(w, "instate"):
        return w.instate(["selected"])
    return str(w.getvar(str(w.cget("variable")))) == str(w.cget("onvalue"))


# «Persona 1», «Equipo A», «Ana»… y no «white», «Arial 12» ni «informe.pdf», que otra palabra estropearía de verdad.
_NOMBRE_PUESTO = re.compile(r"(?:(?:persona|jugador|equipo|participante|amig|compa[nñ]er|invitad|alumn|client|nombre|pareja|grupo|soci|miembro|vecin|hij|herman)\w*\W*(?:\d+|[a-z])?|"
                            r"ana|luis|mar[ií]a|juan|pedro|marta|carlos|laura|pablo|sof[ií]a|jos[eé]|eva|luc[ií]a|jorge|elena|diego|carmen|javier|miguel|antonio)$", re.I)


def _cambiar_lo_escrito(ventana) -> bool:
    """Pone otro nombre donde el programa ya traía uno: quien estrena «Persona 1» lo primero que hace es escribir el suyo."""
    nombres = iter(GENTE)
    puesto = False
    for w in list(_todos(ventana)):
        if w.winfo_class() not in ("Entry", "TEntry") or _apagado(w) or str(w.cget("state")) == "readonly":
            continue
        escrito = _se_lee(w)
        if not _NOMBRE_PUESTO.match(escrito.strip()) or not (nombre := next(nombres, "")):
            continue
        w.delete(0, "end")
        w.insert(0, nombre)
        puesto = True
    return puesto


class _Mirada:
    """Lo que había en pantalla y en sus carpetas la última vez que se miró, para contar solo lo que cambia."""
    actual = None
    inquieta = False          # hay un reloj o un juego en marcha: nunca se queda quieta

    def __init__(self, raiz):
        self.raiz, self.antes, self.dibujos, self.archivos, self.algo = raiz, _pantalla(raiz), _dibujos(raiz), _estado(), False
        self.hilos = threading.active_count()
        _Mirada.actual = self

    def contar(self):
        ahora, dibujos, hay = _pantalla(self.raiz), _dibujos(self.raiz), _estado()
        nuevos = [t[:900] for w, t in ahora.items() if self.antes.get(w) != t]
        idos = [t[:200] for w, t in self.antes.items() if w not in ahora]
        dicho = ["ahora se lee " + "; ".join(f"«{t}»" for t in nuevos[:6])] * bool(nuevos) + ["ya no se lee " + "; ".join(f"«{t}»" for t in idos[:6])] * bool(idos)
        dicho += ["cambia el dibujo"] * (dibujos != self.dibujos)
        if dicho:
            print("  " + " y ".join(dicho))
        if movidos := _cambios(self.archivos, hay):
            print(f"  en sus carpetas: {movidos}")
        self.antes, self.dibujos, self.archivos, self.algo = ahora, dibujos, hay, self.algo or bool(dicho or movidos)

    def asentar(self, girar) -> bool:
        """Espera a que acabe lo que se haya puesto en marcha (un hilo, un «after»)."""
        empieza = time.monotonic()
        while girar(self.raiz, 0.1):
            pasado = time.monotonic() - empieza
            if threading.active_count() <= self.hilos and (not self.raiz.tk.call("after", "info") or self.inquieta and pasado > 0.4):
                return True
            if pasado > 5:
                self.inquieta = True
                return True
        return False


def _marcar(raiz) -> None:
    """En una lista con cosas y nada elegido, elige la segunda: así «subir», «bajar» o «quitar» tienen con qué."""
    for w in _todos(raiz):
        if w.winfo_class() == "Listbox" and w.size() and not w.curselection():
            w.selection_set(min(1, w.size() - 1))
            w.event_generate("<<ListboxSelect>>")
        elif w.winfo_class() == "Treeview" and (filas := w.get_children()) and not w.selection():
            w.selection_set(filas[min(1, len(filas) - 1)])


def _del_menu(menu, camino=""):
    ultima = menu.index("end")
    for i in range(0 if ultima is None else ultima + 1):
        tipo = menu.type(i)
        if tipo in ("separator", "tearoff") or str(menu.entrycget(i, "state")) == "disabled":
            continue
        nombre = str(menu.entrycget(i, "label"))
        if tipo == "cascade":
            yield from _del_menu(menu.nametowidget(menu.entrycget(i, "menu")), f"{camino}{nombre} > ")
        elif not _NO_TOCAR.fullmatch(nombre):
            yield 1, f"Elige en el menú «{camino}{nombre}»", (str(menu), nombre), lambda i=i: menu.invoke(i)


def _atajos(w, raiz):
    """Las teclas y los clics que el programa atiende por su cuenta: juegos, dibujos, campos que responden a Intro."""
    ancho, alto = max(w.winfo_width(), w.winfo_reqwidth()), max(w.winfo_height(), w.winfo_reqheight())
    for suceso, orden in [(s, w.bind(s)) for s in w.bind() or ()] + [(s, w.bind_all(s)) for s in (w.bind_all() or () if w is raiz else ())]:
        if re.fullmatch(r"<(?:Button(?:Press)?-)?1>", suceso):
            for n, (x, y) in enumerate(((ancho // 4, alto // 4), (ancho // 2, alto // 2), (ancho * 3 // 4, alto * 3 // 4)) if w.winfo_class() == "Canvas" else ((ancho // 2, alto // 2),)):
                yield 1, f"Hace clic en {f'el dibujo, en {x}, {y}' if w.winfo_class() == 'Canvas' else f'«{_se_lee(w)}»'}", (str(w), suceso, n), lambda o=orden, x=x, y=y: _lanzar(w, o, x=x, y=y)
        elif tecla := re.fullmatch(r"<?(?:(Control)-)?(?:Key(?:Press)?-?)?(Left|Right|Up|Down|Return|space|BackSpace|Delete|[^\W_])?>?", suceso):
            for cual in (tecla[2],) if tecla[2] else ("a", "Right", "Down", "space", "Return"):         # atiende todas: las de siempre
                yield 1, f"Pulsa la tecla {'Control + ' if tecla[1] else ''}{cual}", (str(w), suceso, cual), lambda o=orden, t=cual: _lanzar(w, o, t)
    if w.winfo_class() == "Canvas":
        piezas = {e: i for i in w.find_all()[:200] for e in (*w.gettags(i), i)}
        for etiqueta, pieza in list(piezas.items())[:60]:
            for suceso in w.tag_bind(etiqueta) or ():
                if re.fullmatch(r"<(?:Button(?:Press)?-)?1>", suceso) and (caja := w.bbox(pieza)):
                    x, y = (caja[0] + caja[2]) // 2, (caja[1] + caja[3]) // 2
                    yield 1, f"Hace clic en la figura que hay en {x}, {y}", (str(w), etiqueta), lambda e=etiqueta, s=suceso, x=x, y=y: _lanzar(w, w.tag_bind(e, s), x=x, y=y)


def _tocables(raiz):
    """(orden, qué hace, cuál es, hacerlo): botones, luego menús, teclas y dibujos, y al final deshacer, borrar y las casillas."""
    for w in list(_todos(raiz)):
        clase, nombre = w.winfo_class(), _se_lee(w)
        if clase in _BOTONES + _CASILLAS and not _apagado(w) and not _NO_TOCAR.fullmatch(nombre):
            yield 3 if clase in _CASILLAS else 2 if _AL_FINAL.search(nombre) else 0, f"Toca «{nombre}»", (str(w), nombre), w.invoke
        if "menu" in w.keys() and str(w.cget("menu")):
            yield from _del_menu(w.nametowidget(str(w.cget("menu"))))
        yield from _atajos(w, raiz)


def _repetir(raiz, girar, hacer, mirada, en_campos, tope) -> None:
    """Lo mismo con más gente: con uno solo no se ve si reparte, ordena o empareja bien. Si cada vez tarda, con un par basta."""
    global quien, nombrado
    nombrado = False
    puestos, dicho = [], io.StringIO()
    _Mirada.actual = None                       # se cuenta una vez, al final, y no en cada aviso
    try:
        with contextlib.redirect_stdout(dicho):
            for quien in GENTE[:7]:
                if fallos or time.monotonic() > tope or en_campos and not _rellenar(raiz):
                    break
                empieza = time.monotonic()
                hacer()
                if not mirada.asentar(girar) or not _vive(raiz):
                    break
                puestos.append(quien)
                if len(puestos) > 1 and time.monotonic() - empieza > 1.5:
                    break
    finally:
        quien, _Mirada.actual = "Ana", mirada
    if puestos and _vive(raiz):
        print(f"Lo repite {len(puestos)} veces más ({'con ' + ', '.join(puestos) if nombrado else 'con los mismos datos cada vez, porque no pide ningún nombre'}):")
        print(*list(dict.fromkeys(x for x in dicho.getvalue().splitlines() if x.startswith("(")))[:3], sep="\n")
        mirada.contar()


def _tocarlo_todo(raiz, girar):
    """Cada cosa una vez; si había campos vacíos, otra vuelta con ellos llenos; y si ya traían algo escrito, otra con eso cambiado."""
    global nombrado
    mirada, toques, tope = _Mirada(raiz), 0, time.monotonic() + 24
    if raiz.winfo_reqheight() > 640:
        print(f"(la ventana mide {raiz.winfo_reqwidth()} × {raiz.winfo_reqheight()}: en un portátil no cabe de alto y se pierde lo de abajo)")
    print("Al abrirlo se lee: " + "; ".join(f"«{t[:160]}»" for t in mirada.antes.values()))
    if reabierto:
        return
    cambiado = False
    marcadas = [w for w in _todos(raiz) if w.winfo_class() in ("Checkbutton", "TCheckbutton") and _marcada(w)]
    for vuelta in range(3):
        tocados = set()
        while not fallos and _vive(raiz):
            _marcar(raiz)
            listos = [x for x in _tocables(raiz) if x[2] not in tocados]
            if not listos:
                break
            if toques >= 40 or time.monotonic() > tope:
                print("(no da tiempo a tocar todo lo que queda)")
                return
            _, que, cual, hacer = min(listos, key=lambda x: x[0])
            tocados.add(cual)
            toques += 1
            mirada.algo = nombrado = False
            print(f"{que}:")
            try:
                hacer()
            except Exception as error:          # un botón que cierra el programa corta la llamada a medias
                if type(error).__name__ != "TclError" or (_vive(raiz) and str(error).strip()):
                    raise
            if not mirada.asentar(girar) or not _vive(raiz):
                print("  se cierra la ventana")
                return
            mirada.contar()
            if not mirada.algo:
                print("  no cambia nada de lo que se lee")
            elif (vuelta == 1 or nombrado and not vuelta) and _ANADE.search(que.partition("«")[2]):
                _repetir(raiz, girar, hacer, mirada, vuelta == 1, tope)
        if cambiado or fallos or not _vive(raiz):
            break
        for w in marcadas:                  # las casillas que venían puestas, otra vez puestas
            if _vive(w) and not _apagado(w) and not _marcada(w):
                w.invoke()
        relleno = _rellenar(raiz)
        if vuelta or not relleno:
            cambiado = _cambiar_lo_escrito(raiz)
            if not cambiado:
                break
        print(f"Ahora {'cambia lo que ya estaba escrito' if cambiado else 'con los campos rellenos'}: " + "; ".join(f"«{_se_lee(w)}»" for w in _todos(raiz) if w.winfo_class() in (*_CAMPOS, "Text")))
        mirada.antes = _pantalla(raiz)


def paseo(programa):
    """Lo que vería alguien que lo estrena: abre el programa, toca cada botón o contesta a lo que pregunte, y se cuenta todo."""
    global paseando, reabierto
    paseando = True
    _muestra()
    antes = _estado()
    print("En su carpeta Downloads hay: " + ", ".join(MUESTRA["Downloads"]))
    correr(programa, entrada=_Persona())
    if _Mirada.actual is not None and not fallos:
        reabierto = True
        print("Lo cierra y lo abre otra vez.")
        correr(programa, entrada=_Persona())
    if fin := _cambios(antes, _estado()):
        print(f"Al acabar, en sus carpetas: {fin}")
    else:
        print("Al acabar, sus archivos están como al principio.")


def _varios(**opciones) -> tuple[str, ...]:
    """Hasta tres archivos de muestra del mismo tipo que el que elegiría."""
    uno = _elegir(**opciones)
    casa, tipo = os.path.dirname(uno), os.path.splitext(uno)[1].lower()
    return (uno, *(os.path.join(casa, n) for n in sorted(os.listdir(casa)) if os.path.splitext(n)[1].lower() == tipo and os.path.join(casa, n) != uno))[:3]


def _elegir(**opciones):
    """El archivo de muestra que encaja con lo que el programa deja elegir."""
    tipos = str(opciones.get("filetypes", "")).lower()
    return next((os.path.join(PERSONA, "Downloads", n) for n in ("gastos.csv", "notas.txt", "atardecer.png", "IMG_2041.jpg", "contactos.json", "Factura luz marzo.pdf")
                 if os.path.splitext(n)[1].lower() in tipos), os.path.join(PERSONA, "Downloads", "notas.txt"))


def pruebas():
    """Las que ya trae el proyecto, con unittest o como funciones sueltas. Una línea «MAL» por cada una que falla."""
    import importlib.util
    import inspect
    import unittest
    corridos.append("pruebas")
    for carpeta, dentro, archivos in os.walk(COPIA):
        dentro[:] = [d for d in dentro if not d.startswith((".", "__")) and d not in ("node_modules", "venv", "env", "site-packages")]
        for archivo in sorted(a for a in archivos if a.endswith(".py") and (a.startswith("test_") or a.endswith("_test.py"))):
            nombre = os.path.relpath(os.path.join(carpeta, archivo), COPIA).replace(os.sep, "/")
            sys.path.insert(0, carpeta)
            try:
                ficha = importlib.util.spec_from_file_location(archivo[:-3], os.path.join(carpeta, archivo))
                modulo = importlib.util.module_from_spec(ficha)
                sys.modules[archivo[:-3]] = modulo
                ficha.loader.exec_module(modulo)
            except BaseException as error:
                print(f"MAL {nombre}: {type(error).__name__}: {error}")
                continue
            casos = unittest.defaultTestLoader.loadTestsFromModule(modulo)
            casos.addTests(unittest.FunctionTestCase(f) for n, f in vars(modulo).items()
                           if n.startswith("test") and inspect.isfunction(f) and not inspect.signature(f).parameters)
            visto = unittest.TestResult()
            casos.run(visto)
            for caso, traza in visto.failures + visto.errors:
                quien = getattr(caso, "_testMethodName", "") or str(caso)
                if quien == "runTest":
                    quien = caso._testFunc.__name__
                print(f"MAL {nombre}, {quien}: {traza.strip().splitlines()[-1]}")
            os.chdir(COPIA)


def _orden(texto):
    if texto.strip().lower().split(" ")[0] in {"cls", "clear", "pause", "title", "color", "chcp", "mode", ""}:
        return 0
    raise PermissionError(f"En el ensayo no se ejecutan órdenes del sistema: {texto}")


def _ventanas():
    """Las ventanas se crean de verdad, pero ocultas, y se cierran solas en cuanto se ve que responden."""
    try:
        import tkinter as tk
        from tkinter import colorchooser, filedialog, messagebox, simpledialog
    except ImportError:
        return
    al_bucle, al_dia, en_marcha, desde = tk.Misc.mainloop, tk.Misc.update, [], []

    def oculta(clase):
        nacer = clase.__init__

        def init(self, *a, **k):
            nacer(self, *a, **k)
            self.withdraw()
        clase.__init__ = init
        clase.deiconify = lambda self: None

    def girar(ventana, segundos):
        fin = time.monotonic() + segundos
        while time.monotonic() < fin:
            try:
                al_dia(ventana)
            except tk.TclError:
                return False
            dormir(0.01)
        return _vive(ventana)

    def usarla(raiz, roto):
        try:
            if girar(raiz, 0.6):
                print("(la ventana se abre y responde)")
                if paseando:
                    _tocarlo_todo(raiz, girar)
        except BaseException as error:
            roto.append(error)
        finally:
            if _vive(raiz):
                raiz.destroy()

    def bucle(self, n=0):
        # Dentro del bucle de verdad: así los hilos del programa pueden hablar con la ventana, como cuando lo abre alguien.
        raiz, roto = self._root(), []
        if raiz in en_marcha:               # un botón que vuelve a llamar a mainloop: ya está en marcha
            return
        en_marcha.append(raiz)
        raiz.after(10, lambda: usarla(raiz, roto))
        try:
            al_bucle(raiz, n)
        finally:
            en_marcha.pop()
        if roto:
            raise roto[0]

    def ponerse_al_dia(self):
        """Hay programas que hacen su propio bucle con update(): se usan igual y se da por cerrada la ventana."""
        al_dia(self)
        if en_marcha or _TRAE["mainloop("]:             # un «cargando…» antes de abrirse del todo
            return
        desde.append(time.monotonic())
        if desde[-1] - desde[0] > 1.5 and len(desde) > 20:
            roto = []
            en_marcha.append(self)
            usarla(self._root(), roto)
            raise roto[0] if roto else SystemExit(0)

    def esperar(self, ventana=None):
        ventana = ventana or self
        if girar(ventana, 0.2) and _vive(ventana):
            if paseando:                    # un cuadro que espera respuesta: se rellena y se acepta
                print("(cuadro) " + "; ".join(f"«{t[:160]}»" for t in _pantalla(ventana).values()))
                _rellenar(ventana)
                acepta = next((w for w in _todos(ventana) if w.winfo_class() in _BOTONES and not _apagado(w) and not _NO_TOCAR.fullmatch(_se_lee(w))), None)
                if acepta is not None:
                    acepta.invoke()
        if _vive(ventana):
            ventana.destroy()

    def error(self, tipo, valor, traza):
        fallos.append("".join(traceback.format_exception(tipo, valor, traza)[-3:]))

    oculta(tk.Tk)
    oculta(tk.Toplevel)
    tk.Tk.report_callback_exception = error
    tk.Misc.mainloop, tk.Misc.update = bucle, ponerse_al_dia
    tk.mainloop = lambda n=0: bucle(tk._get_default_root())
    tk.Misc.wait_window = esperar
    tk.Misc.wait_variable = tk.Misc.waitvar = lambda self, name="": girar(self, 1) and None
    tk.Misc.grab_set = tk.Misc.grab_set_global = tk.Misc.wait_visibility = tk.Misc.focus_force = lambda self, *a: None

    def medida(nombre):
        real, pide = getattr(tk.Misc, f"winfo_{nombre}"), getattr(tk.Misc, f"winfo_req{nombre}")
        setattr(tk.Misc, f"winfo_{nombre}", lambda self: mide if (mide := real(self)) > 1 else pide(self))
    medida("width")                         # oculta, una ventana mide 1; el programa tiene que ver lo que mediría abierta
    medida("height")

    # El portapapeles de la persona no se lee ni se pisa: el programa tiene uno suyo.
    papel = ["texto copiado"]

    def pegar(self, **_):
        if not papel[0]:
            raise tk.TclError("CLIPBOARD selection doesn't exist")
        return papel[0]
    generar = tk.Misc.event_generate
    tk.Misc.clipboard_get = tk.Misc.selection_get = pegar
    tk.Misc.clipboard_clear = lambda self, **_: papel.__setitem__(0, "")
    tk.Misc.clipboard_append = lambda self, texto, **_: papel.__setitem__(0, papel[0] + str(texto))
    tk.Misc.event_generate = lambda self, suceso, **k: None if suceso in ("<<Copy>>", "<<Cut>>", "<<Paste>>") else generar(self, suceso, **k)

    def aviso(nombre, respuesta):
        def contestar(title=None, message=None, **_):
            if paseando and _Mirada.actual and threading.current_thread() is threading.main_thread():
                _Mirada.actual.contar()         # lo que ya tenía delante cuando salta el aviso
            print(f"(aviso) {title or ''}: {message or ''}")
            return respuesta
        setattr(messagebox, nombre, contestar)
    for nombre in ("showinfo", "showwarning", "showerror"):
        aviso(nombre, "ok")
    for nombre in ("askyesno", "askokcancel", "askretrycancel", "askyesnocancel"):
        aviso(nombre, True)
    aviso("askquestion", "yes")
    # Sin que el guion diga otra cosa, quien elige archivo cancela. En el paseo, elige.
    casa = os.path.join(PERSONA, "Downloads")
    guardar = lambda **o: os.path.join(PERSONA, "Documents", f"guardado{o.get('defaultextension', '')}")        # noqa: E731
    for nombre, elige in (("askopenfilename", _elegir), ("askopenfilenames", _varios), ("askdirectory", lambda **_: casa), ("asksaveasfilename", guardar)):
        setattr(filedialog, nombre, lambda *_, elige=elige, **o: elige(**o) if paseando else "")
    filedialog.askopenfile = lambda mode="r", **o: open(_elegir(**o), mode) if paseando else None
    filedialog.askopenfiles = lambda mode="r", **o: [open(r, mode) for r in _varios(**o)] if paseando else []
    filedialog.asksaveasfile = lambda mode="w", **o: open(guardar(**o), mode) if paseando else None
    colorchooser.askcolor = lambda *_, **__: ((51, 102, 153), "#336699") if paseando else (None, None)
    for nombre, tipo in (("askstring", str), ("askinteger", int), ("askfloat", float)):
        setattr(simpledialog, nombre, lambda titulo="", pregunta="", tipo=tipo, **_: (_contestar(str(pregunta)) if tipo is str else tipo(3)) if paseando else None)


def _tortuga():
    """turtle llama al bucle de Tk por debajo; se le hace pasar por el de siempre."""
    import turtle
    turtle.TurtleScreenBase.mainloop = lambda self: self.cv.mainloop()
    turtle.mainloop = turtle.done = lambda: turtle.Screen().mainloop()


def _preparar():
    os.chdir(COPIA)
    sys.path.insert(0, COPIA)
    sys.dont_write_bytecode = True
    _ventanas()
    time.sleep = lambda s: dormir(min(max(s, 0), 0.001))
    getpass.getpass = lambda prompt="", stream=None: input(prompt)
    webbrowser.open = webbrowser.open_new = webbrowser.open_new_tab = lambda url, *a, **k: print(f"(abriría {url})") or True
    os.system = _orden
    setattr(os, "startfile", lambda ruta, *a, **k: print(f"(abriría {ruta})"))      # se sustituye: aquí no se abre nada
    if os.name == "nt":
        import msvcrt

        def tecla():
            if not (letra := sys.stdin.read(1)):
                raise EOFError
            return letra
        msvcrt.getwch = msvcrt.getwche = tecla
        msvcrt.getch = msvcrt.getche = lambda: tecla().encode()
        msvcrt.kbhit = lambda: False
    threading.excepthook = _hilo_roto
    os.environ.update(USERNAME="Ana", USER="Ana", COMPUTERNAME="PC")
    os.getlogin = lambda: "Ana"
    sys.addaudithook(_vigilar)


def _lo_que_valia(traza):
    """Los valores de los nombres que salen en la línea que falla: sin ellos, un «AssertionError» no dice nada."""
    ultima = None
    while traza is not None:
        nombre = traza.tb_frame.f_code.co_filename
        ultima = traza if nombre == "ensayo" or os.path.normcase(nombre).startswith(ESCRIBIBLES[0]) else ultima
        traza = traza.tb_next
    if ultima is None:
        return
    marco = ultima.tb_frame
    linea = linecache.getline(marco.f_code.co_filename, ultima.tb_lineno)
    for nombre in list(dict.fromkeys(re.findall(r"\b[^\W\d]\w*", linea)))[:12]:
        valor = marco.f_locals.get(nombre, marco.f_globals.get(nombre))
        if valor is not None and not callable(valor) and type(valor).__name__ != "module":
            print(f"    {nombre} = {repr(valor)[:300]}")


def _hilo_roto(que):
    """Un fallo en un hilo no detiene el programa ni sale en ningún código: hay que apuntarlo."""
    cerrada = type(que.exc_value).__name__ in ("TclError", "RuntimeError") and re.search(r"main loop|destroyed|invalid command", str(que.exc_value))
    if que.exc_type is not SystemExit and not cerrada:
        fallos.append("".join(traceback.format_exception(que.exc_type, que.exc_value, que.exc_traceback)[-3:]))


def _sin_fallos(hacer):
    try:
        hacer()
        for hilo in threading.enumerate():
            if hilo is not threading.current_thread() and not hilo.daemon:
                hilo.join(3)
    except BaseException as error:  # también SystemExit y KeyboardInterrupt: el ensayo informa siempre
        propias = [m for m in traceback.extract_tb(error.__traceback__) if m.filename == "ensayo" or os.path.normcase(m.filename).startswith(ESCRIBIBLES[0])]
        for marco in propias[-6:]:
            print(f"  {os.path.basename(marco.filename)}, línea {marco.lineno}: {marco.line or ''}")
        _lo_que_valia(error.__traceback__)
        print(f"{type(error).__name__}: {error}")
        return False
    if fallos:
        print("Falla al usarlo:\n" + fallos[0])
    return not fallos


def main():
    with open(sys.argv[2], encoding="utf-8") as archivo:
        guion = archivo.read()
    programa = sys.argv[3] if len(sys.argv) > 3 else ""
    linecache.cache["ensayo"] = (len(guion), None, guion.splitlines(True), "ensayo")      # para que un fallo enseñe su línea
    _preparar()
    if not _sin_fallos(lambda: exec(compile(guion, "ensayo", "exec"), {"__name__": "ensayo", "__file__": os.path.join(COPIA, "ensayo.py"), "correr": correr, "pruebas": pruebas, "paseo": paseo})):
        return 1
    if perdidos := _perdidos():
        print(f"PIERDE ARCHIVOS: el contenido de {', '.join(f'«{p}»' for p in perdidos[:5])} ha desaparecido. "
              "El programa lo ha borrado o ha puesto otro encima.")
        return 1
    if corridos:
        return 0
    if not programa or not any(_dentro(getattr(m, "__file__", None) or "/", ESCRIBIBLES) for m in list(sys.modules.values())):
        print(f'El ensayo no prueba nada del programa: llama a correr("{programa or "programa.py"}") o importa sus funciones.')
        return 1
    with open(programa, encoding="utf-8") as archivo:
        ventana = "tkinter" in archivo.read()
    if not ventana and len(sys.argv) > 4:         # un cambio en algo que ya se abría: basta con lo que se ha tocado
        return 0
    if not ventana:
        print(f'Las funciones van bien. Falta abrirlo como lo abre la persona: correr("{programa}", entrada="lo que teclea\\n").')
        return 1
    print("Las funciones van bien. Ahora se abre la ventana:")
    return 0 if _sin_fallos(lambda: correr(programa)) else 1


if __name__ == "__main__":
    sys.exit(main())
