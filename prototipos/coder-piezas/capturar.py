"""Captura de una web ensamblada: varios avances de scroll, dos instantes de vida sutil y
dos anchos, más un mosaico para revisarlo de un vistazo.

Uso: python capturar.py salida/<web> [--extra "sinwebgl=1"]
Deja salida/<web>/capturas/ y salida/<web>/mosaico.png, e imprime los errores de consola
(deben ser una lista vacía).
"""
import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(AQUI)), "dark_python"))

from especialistas.revisor_visual import capturar_pantallas  # noqa: E402

ESPERA_MS = 2500


def capturar(carpeta_web, avances=(0, .25, .5, .75, 1), instantes=(0, 1.5),
             anchos=((1440, 900), (390, 844)), extra="", errores=None, destino=None, limpiar=True):
    """Rutas de los PNG (`<destino>/<ancho>_av<%>_t<s>.png`; por defecto `capturas/` de la web). Los
    errores de consola y de captura se añaden a `errores` si se pasa una lista. Con `limpiar=False`
    se conservan las capturas que ya hubiera en `destino` (varias llamadas con anchos distintos)."""
    errores = errores if errores is not None else []
    carpeta_web = os.path.abspath(carpeta_web)
    indice = Path(os.path.join(carpeta_web, "index.html")).as_uri()
    destino = os.path.abspath(destino) if destino else os.path.join(carpeta_web, "capturas")
    if limpiar:
        shutil.rmtree(destino, ignore_errors=True)
    os.makedirs(destino, exist_ok=True)
    pngs = []
    for avance in avances:
        for t in instantes:
            consulta = f"captura=1&avance={avance}&t={t}" + (f"&{extra}" if extra else "")
            with tempfile.TemporaryDirectory() as temporal:
                capturas, error = capturar_pantallas(f"{indice}?{consulta}", temporal, anchos=anchos,
                                                     espera_ms=ESPERA_MS, log=lambda *a: None)
                if error or not capturas:
                    errores.append(f"captura av={avance} t={t}: {error or 'sin resultado'}")
                    continue
                for c in capturas:
                    errores += [e for e in c.errores_consola if e not in errores]
                    if c.error:
                        errores.append(f"captura av={avance} t={t} {c.ancho}px: {c.error}")
                    if os.path.isfile(c.ruta):
                        final = os.path.join(destino, f"{c.ancho}_av{round(avance * 100):03d}_t{t}.png")
                        shutil.move(c.ruta, final)
                        pngs.append(final)
    return pngs


def mosaico(pngs, destino, alto_celda=380):
    """Una rejilla: una fila por (ancho, instante) y una columna por avance. Devuelve `destino`."""
    from PIL import Image

    filas = {}
    for p in sorted(pngs):
        ancho, avance, t = os.path.splitext(os.path.basename(p))[0].split("_")
        filas.setdefault((int(ancho), t), []).append((avance, p))
    ordenadas = sorted(filas.items(), key=lambda kv: (-kv[0][0], kv[0][1]))
    imagenes = []
    for (_, _), celdas in ordenadas:
        fila = []
        for _, p in sorted(celdas):
            im = Image.open(p).convert("RGB")
            fila.append(im.resize((max(1, round(im.width * alto_celda / im.height)), alto_celda), Image.LANCZOS))
        imagenes.append(fila)
    margen = 8
    ancho_total = max(sum(i.width + margen for i in fila) for fila in imagenes) + margen
    lienzo = Image.new("RGB", (ancho_total, (alto_celda + margen) * len(imagenes) + margen), (40, 40, 40))
    for r, fila in enumerate(imagenes):
        x = margen
        for im in fila:
            lienzo.paste(im, (x, margen + r * (alto_celda + margen)))
            x += im.width + margen
    lienzo.save(destino)
    return destino


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("carpeta_web")
    ap.add_argument("--extra", default="", help='parámetros extra de la URL, p. ej. "sinwebgl=1"')
    a = ap.parse_args()
    errores = []
    pngs = capturar(a.carpeta_web, extra=a.extra, errores=errores)
    if not pngs:
        sys.exit(f"no se obtuvo ninguna captura: {errores}")
    print("mosaico:", mosaico(pngs, os.path.join(os.path.abspath(a.carpeta_web), "mosaico.png")))
    print("capturas:", len(pngs))
    print("errores de consola:", errores)
