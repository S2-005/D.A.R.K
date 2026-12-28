"""Mueve, renombra y aparta archivos sin perder ninguno, y sabe deshacerlo.

    m = Movimientos()
    pasos = m.preparar([(archivo, carpeta_destino), (archivo, carpeta_destino, "nombre nuevo.pdf")])
    # aquí no se ha tocado nada: enseña todos los pasos (str(paso) dice qué va a dónde) y pide permiso: messagebox.askyesno("Mover", texto_para_pedir_permiso(pasos))
    # el plan vale para lo que se analizó: si la persona cambia de carpeta u opciones, vacíalo y apaga el botón de aplicar
    r = m.hacer(pasos)        # r.hechos (los pasos), r.fallos. r.frase() ya cuenta lo hecho y lo que falló: no añadas otro mensaje
    r = m.deshacer()          # la última tanda; lo que no pueda volver sigue pendiente para otro intento
    m.pendientes()            # al abrir el programa: si hay algo, el botón de deshacer sale ya encendido

Nunca pisa un archivo: si el nombre está ocupado, busca otro. Cada movimiento queda apuntado antes de
hacerse, así que se puede deshacer aunque el programa se cierre a la mitad.
"""
import errno
import json
import os
import re
import shutil
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

_INSTALADORES = {".exe", ".msi", ".msix", ".msixbundle", ".appx", ".appxbundle", ".appinstaller", ".iso", ".img", ".dmg", ".pkg", ".deb", ".rpm", ".apk"}
A_MEDIAS = {".crdownload", ".part", ".partial", ".download", ".opdownload", ".tmp", ".!ut"}
DEL_SISTEMA = {".lnk", ".url", ".ini", ".sys", ".dll"}
DEL_PROGRAMA = {".py", ".pyw", ".bat", ".json", ".jsonl"}


def archivos_de(carpeta) -> list[Path]:
    """Los archivos sueltos de una carpeta que se pueden mover: sin descargas a medias, accesos directos,
    archivos ocultos o de Windows, ni los de este programa."""
    propias = {Path(r).resolve().parent for r in (sys.argv[0], __file__) if r}
    salida = []
    for ruta in sorted(Path(carpeta).iterdir(), key=lambda r: r.name.lower()):
        oculto = ruta.name.startswith((".", "~$")) or getattr(ruta.lstat(), "st_file_attributes", 0) & 6
        if oculto or not ruta.is_file() or ruta.is_symlink() or ruta.suffix.lower() in A_MEDIAS | DEL_SISTEMA:
            continue
        if ruta.resolve().parent not in propias or ruta.suffix.lower() not in DEL_PROGRAMA:
            salida.append(ruta)
    return salida


def carpeta_escrita(texto):
    """La carpeta que ha escrito o pegado la persona, también entre comillas. None si no existe."""
    limpio = str(texto).strip().strip('"\'«»“”').strip()
    carpeta = Path(os.path.expandvars(limpio)).expanduser() if limpio else None
    return carpeta if carpeta and carpeta.is_dir() else None


def texto_para_pedir_permiso(pasos) -> str:
    """Solo el texto de la pregunta (cuántos archivos y de qué carpeta); la ventana o el input los pones tú."""
    n, casas = len(pasos), sorted({p.origen.parent.name or str(p.origen.parent) for p in pasos})
    return f"¿Muevo {n} archivo{'s' * (n != 1)} de {' y '.join(f'«{c}»' for c in casas[:3])}{' y otras carpetas' if len(casas) > 3 else ''}? Después se puede deshacer."


def es_instalador(archivo) -> bool:
    """¿Instala algo? Lo dice su tipo (.exe, .msi, .msix, .iso, .dmg, .apk…), no las palabras de su nombre."""
    return Path(archivo).suffix.lower() in _INSTALADORES


def tiene_palabra(nombre, *palabras) -> bool:
    """¿Sale alguna como palabra en el nombre del archivo, también en plural? «Facturas_03» tiene «factura»; «artefacto» no tiene «fact».
    Mira antes de qué tipo es: una foto o un instalador que se llaman «ticket» siguen siendo foto e instalador."""
    def llano(texto):
        return "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if not unicodedata.combining(c))
    trozos = re.findall(r"[a-z]+|\d+", llano(Path(nombre).name))
    def esta(palabra):
        return any(t.startswith(palabra) and t[len(palabra):] in ("", "s", "es", "cion", "ciones", "do", "da") for t in trozos)
    return any(all(esta(x) for x in re.findall(r"[a-z]+|\d+", llano(p)) or ["\0"]) for p in palabras)


@dataclass
class Paso:
    origen: Path
    destino: Path

    def __str__(self):
        """Dónde acaba, contado desde la carpeta en la que está ahora; si sale de ella, la ruta entera."""
        dentro = self.destino.is_relative_to(self.origen.parent)
        return f"{self.origen.name} → {self.destino.relative_to(self.origen.parent).as_posix() if dentro else self.destino}"


@dataclass
class Resultado:
    verbo: str
    hechos: list[Paso] = field(default_factory=list)
    fallos: list[tuple[Path, str]] = field(default_factory=list)
    otro_nombre: list[Paso] = field(default_factory=list)          # los que al volver encontraron su nombre ocupado

    def frase(self) -> str:
        n = len(self.hechos)
        texto = f"{n} archivo{'s' * (n != 1)} {self.verbo}{'s' * (n != 1)}." if n else f"No se ha {self.verbo} ningún archivo."
        for paso in self.otro_nombre[:5]:
            texto += f"\n«{paso.origen.name}» vuelve como «{paso.destino.name}», porque ya hay otro con su nombre."
        for ruta, motivo in self.fallos[:5]:
            texto += f"\n{ruta.name}: {motivo}."
        return texto + (f"\nY {len(self.fallos) - 5} más con problemas." if len(self.fallos) > 5 else "")


def _motivo(error: OSError) -> str:
    if isinstance(error, FileNotFoundError):
        return "ya no está donde estaba"
    if getattr(error, "winerror", 0) in (32, 33):
        return "está abierto en otro programa; ciérralo y vuelve a intentarlo"
    if isinstance(error, PermissionError):
        return "el sistema no deja moverlo; puede estar abierto o ser de otra persona"
    if error.errno == errno.ENOSPC:
        return "no queda sitio en el disco"
    return error.strerror or "no se ha podido mover"


def _libre(destino: Path, ocupados=()) -> Path:
    """El mismo nombre, o «nombre (2)», «nombre (3)»… si ya hay algo ahí."""
    prueba, n = destino, 2
    while os.path.lexists(prueba) or os.path.normcase(prueba) in ocupados:
        prueba, n = destino.with_name(f"{destino.stem} ({n}){destino.suffix}"), n + 1
    return prueba


def _llevar(origen: Path, destino: Path) -> None:
    """Mueve sin pisar. A otro disco: copia, comprueba y solo entonces quita el original."""
    if os.path.lexists(destino):
        raise FileExistsError(errno.EEXIST, "ya hay un archivo con ese nombre")
    try:
        os.rename(origen, destino)
        return
    except OSError as error:
        if error.errno != errno.EXDEV and getattr(error, "winerror", 0) != 17:
            raise
    copia = _libre(destino.with_name(destino.name + ".copiando"))
    try:
        shutil.copy2(origen, copia)
        if copia.stat().st_size != origen.stat().st_size:
            raise OSError(errno.EIO, "la copia no salió completa")
        os.rename(copia, destino)
    except OSError:
        copia.unlink(missing_ok=True)
        raise
    try:
        origen.unlink()
    except OSError:
        destino.unlink()          # el original sigue en su sitio: que no quede repetido
        raise


class Movimientos:
    def __init__(self, historial=None):
        self.historial = Path(historial or Path(__file__).with_name("movimientos.jsonl"))

    # El historial solo crece. Una línea dañada se salta; nunca se borra ni se reescribe.
    def _leer(self) -> list[dict]:
        if not self.historial.is_file():
            return []
        lineas = []
        for linea in self.historial.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                dato = json.loads(linea)
            except ValueError:
                continue
            if isinstance(dato, dict):
                lineas.append(dato)
        return lineas

    def _apuntar(self, **dato) -> None:
        with open(self.historial, "a", encoding="utf-8") as archivo:
            archivo.write("\n" * (archivo.tell() > 0) + json.dumps(dato, ensure_ascii=False))
            archivo.flush()
            os.fsync(archivo.fileno())

    def _sin_historial(self) -> bool:
        """Lo que no se puede apuntar no se mueve: no habría forma de deshacerlo."""
        try:
            with open(self.historial, "a", encoding="utf-8"):
                return False
        except OSError:
            return True

    def preparar(self, pares) -> list[Paso]:
        """Qué se movería y a dónde, con los nombres ya resueltos. No toca nada."""
        ocupados, pasos = set(), []
        for origen, carpeta, *nombre in pares:
            origen, carpeta = Path(origen), Path(carpeta)
            while carpeta.exists() and not carpeta.is_dir():        # hay un archivo que se llama como la carpeta
                carpeta = carpeta.with_name(carpeta.name + " (carpeta)")
            destino = carpeta / (re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", nombre[0]).strip(" .") or origen.name if nombre else origen.name)
            if os.path.normcase(destino) == os.path.normcase(origen):
                continue
            destino = _libre(destino, ocupados)
            ocupados.add(os.path.normcase(destino))
            pasos.append(Paso(origen, destino))
        return pasos

    def hacer(self, pasos) -> Resultado:
        """Hace los pasos uno a uno. Si uno falla, sigue con los demás y lo cuenta."""
        lineas = self._leer()
        tanda, n = (max((d.get(clave, 0) for d in lineas), default=0) + 1 for clave in ("tanda", "n"))
        r = Resultado("movido")
        if self._sin_historial():
            r.fallos.append((self.historial, "no se puede escribir en él, y sin apuntar los movimientos no se podrían deshacer"))
            return r
        for n, paso in enumerate(pasos, n):
            try:
                nuevas = [c for c in (paso.destino.parent, *paso.destino.parent.parents) if not c.exists()]
                paso.destino.parent.mkdir(parents=True, exist_ok=True)
                for carpeta in reversed(nuevas):
                    self._apuntar(tanda=tanda, carpeta=str(carpeta.resolve()))
                destino = _libre(paso.destino)
                self._apuntar(tanda=tanda, n=n, de=str(paso.origen.resolve()), a=str(destino.resolve()))
                _llevar(paso.origen, destino)
                r.hechos.append(Paso(paso.origen, destino))
            except OSError as error:
                r.fallos.append((paso.origen, _motivo(error)))
                self._apuntar(vuelto=n)
        return r

    def _vivos(self) -> list[dict]:
        lineas = self._leer()
        vueltos = {d["vuelto"] for d in lineas if "vuelto" in d}
        vivos = [d for d in lineas if {"tanda", "n", "de", "a"} <= d.keys() and d["n"] not in vueltos]
        ultima = max((d["tanda"] for d in vivos), default=0)
        return [d for d in vivos if d["tanda"] == ultima]

    def pendientes(self) -> list[Paso]:
        """Lo que se puede deshacer ahora: los movimientos de la última tanda que no han vuelto."""
        return [Paso(Path(d["de"]), Path(d["a"])) for d in self._vivos()]

    def deshacer(self) -> Resultado:
        """Devuelve la última tanda a su sitio. Si allí hay ahora otro archivo, no lo pisa: vuelve con otro nombre."""
        vivos, r = self._vivos(), Resultado("devuelto")
        if vivos and self._sin_historial():
            r.fallos.append((self.historial, "no se puede escribir en él, así que no se ha tocado nada"))
            return r
        for dato in reversed(vivos):
            paso = Paso(Path(dato["de"]), Path(dato["a"]))
            if os.path.lexists(paso.origen) and not os.path.lexists(paso.destino):
                self._apuntar(vuelto=dato["n"])          # el programa se cerró justo antes de moverlo: sigue en su sitio
                continue
            try:
                paso.origen.parent.mkdir(parents=True, exist_ok=True)
                vuelta = _libre(paso.origen)
                _llevar(paso.destino, vuelta)
                self._apuntar(vuelto=dato["n"])
                r.hechos.append(Paso(paso.destino, vuelta))
                if vuelta != paso.origen:
                    r.otro_nombre.append(Paso(paso.origen, vuelta))
            except OSError as error:
                r.fallos.append((paso.destino, _motivo(error)))
                if isinstance(error, FileNotFoundError):
                    self._apuntar(vuelto=dato["n"])      # lo ha quitado la persona: no se vuelve a intentar
        for dato in reversed(self._leer()):
            if vivos and "carpeta" in dato and dato.get("tanda") == vivos[0]["tanda"]:
                try:
                    os.rmdir(dato["carpeta"])          # solo si la creó este programa y ha quedado vacía
                except OSError:
                    pass
        return r
