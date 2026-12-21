"""Verificación técnica de una web ensamblada, en modo NORMAL (sin captura=1) y con scroll real.

El modo captura lo muestra todo y ocultó que las tarjetas nunca se revelaban: aquí se recorre la
página como la vería una persona y se miden tres cosas: errores de consola, elementos que se
quedan con opacidad 0 y fps en la portada y en el bloque de tarjetas.

Nota de Electron (medido en esta máquina, 2026-12-09): con `show: false` normal requestAnimationFrame
va a ~1,5 fps y las revelaciones no se disparan; `show: true` rompe el compositor. Lo que funciona
es la ventana con `offscreen: true` + `setFrameRate(60)` + `backgroundThrottling: false`: rAF corre
a 60 y los fps salen de contar cuadros reales (la página, si va lenta, baja de 60).

Uso: python verificar.py salida/<web>
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(AQUI)), "dark_python"))

from especialistas.revisor_visual import ELECTRON_BIN, electron_disponible  # noqa: E402

SCRIPT = os.path.join(AQUI, "verificar.cjs")
UMBRAL_FPS = 20          # por debajo, la web se considera demasiado lenta
REFERENCIA_MINIMA = 40   # fps de una página vacía por debajo de los cuales la medición no vale
TIMEOUT_S = 90


def verificar(carpeta_web, ancho=1440, alto=900):
    """{"errores_consola": [...], "ocultos": [selectores], "titulares": [textos partidos o desbordados], "fps": {"portada": n, "tarjetas": n|None}}.
    Si Electron no corre, `errores_consola` lleva el motivo."""
    carpeta_web = os.path.abspath(carpeta_web)
    vacio = {"errores_consola": [], "ocultos": [], "titulares": [], "fps": {"portada": None, "tarjetas": None}}
    if not electron_disponible():
        return {**vacio, "errores_consola": [f"no encontré Electron para verificar ({ELECTRON_BIN})"]}
    with tempfile.TemporaryDirectory() as tmp:
        trabajo, resultado = os.path.join(tmp, "trabajo.json"), os.path.join(tmp, "resultado.json")
        with open(trabajo, "w", encoding="utf-8") as f:
            json.dump({"url": Path(os.path.join(carpeta_web, "index.html")).as_uri(),
                       "ancho": ancho, "alto": alto, "modo": "offscreen"}, f)
        try:
            subprocess.run([ELECTRON_BIN, SCRIPT, trabajo, resultado], capture_output=True, text=True,
                           timeout=TIMEOUT_S)
        except (subprocess.TimeoutExpired, OSError) as e:
            return {**vacio, "errores_consola": [f"la verificación no terminó: {e}"]}
        if not os.path.isfile(resultado):
            return {**vacio, "errores_consola": ["la ventana de verificación no devolvió nada"]}
        with open(resultado, encoding="utf-8") as f:
            datos = json.load(f)
    errores = list(datos.get("errores_consola", []))
    if datos.get("error"):
        errores.append(datos["error"])
    return {"errores_consola": errores, "ocultos": datos.get("ocultos", []),
            "titulares": datos.get("titulares", []), "fps": datos.get("fps", vacio["fps"]),
            "bloques": datos.get("bloques", []), "recorrible": datos.get("recorrible")}


def fallos_tecnicos(informe, umbral_fps=UMBRAL_FPS):
    """Frases de fallo técnico (vacío = la web pasa): errores de consola, ocultos y titulares partidos/desbordados.
    Los fps NO son fallo: el navegador frena los cuadros cuando la ventana queda tapada (pasa con el equipo en
    uso: una página vacía bajó a 1,3 fps), así que la medida no dice nada fiable de la web. Ver avisos_rendimiento."""
    fallos = [f"error de consola: {e}" for e in informe["errores_consola"]]
    fallos += [f"elemento que se queda con opacidad 0 tras recorrer la página: {o}" for o in informe["ocultos"]]
    fallos += [f"titular con palabra partida o desbordado: {t}" for t in informe.get("titulares", [])]
    return fallos


def avisos_rendimiento(informe, umbral_fps=UMBRAL_FPS):
    """Zonas por debajo del umbral de fps, solo informativo (ver fallos_tecnicos)."""
    return [f"lenta en «{zona}»: {fps} fps (umbral {umbral_fps})" for zona, fps in informe["fps"].items()
            if zona != "referencia" and fps is not None and fps < umbral_fps]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("uso: python verificar.py salida/<web>")
    r = verificar(sys.argv[1])
    print(json.dumps(r, ensure_ascii=False, indent=1))
    print("fallos:", fallos_tecnicos(r) or "ninguno")
    print("avisos de rendimiento:", avisos_rendimiento(r) or "ninguno")
