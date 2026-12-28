"""Evaluador de las webs compuestas con piezas: verificación técnica, capturas y veredicto visual.

Viene del banco `prototipos/coder-piezas/` (verificar.py, capturar.py y la parte evaluadora de componer.py).
Tres cosas, en este orden:
- `verificar`: abre la web en modo normal con scroll real (Electron `offscreen`) y mide errores de consola,
  elementos que nunca se revelan y titulares partidos. Eso es lo que `fallos_tecnicos` convierte en frases.
- `capturar_web`: avances de scroll en dos instantes (para medir la vida) y dos anchos.
- `evaluar_visual`: cuatro criterios los puntúa un modelo con visión; la vida sutil y el movimiento se miden por
  píxeles (un modelo de visión no sabe comparar dos fotos). Aprobada = ningún criterio < 5 y media >= la de la
  web de referencia hecha a mano (`kit/piezas/referencia.json`) menos un margen.

El modelo de visión entra como función `vision(pregunta, ruta_png) -> (ok, texto)`; por defecto usa
`preguntar_sobre_imagen` (rol «vision» de `online_coder.json`).
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from especialistas.revisor_visual import ELECTRON_BIN, capturar_pantallas, electron_disponible

AQUI = os.path.dirname(os.path.abspath(__file__))
SCRIPT_VERIFICAR = os.path.join(AQUI, "kit", "piezas", "verificar.cjs")
REFERENCIA = os.path.join(AQUI, "kit", "piezas", "referencia.json")

UMBRAL_FPS = 20          # por debajo, la zona se anota como lenta (solo informativo)
TIMEOUT_VERIFICAR = 90
ESPERA_CAPTURA_MS = 2500
UMBRAL_MEDIA = 7.0       # media para aprobar si no hay referencia.json
UMBRAL_MINIMO = 5.0      # ningún criterio por debajo
MARGEN_REFERENCIA = 0.3  # aprobada si la media >= la de la referencia - este margen
AVANCES = (0, .25, .5, .75, 1)

# Los seis criterios del usuario (spec 2026-12-09-coder-piezas-design.md). Los dos primeros se miden por píxeles.
CRITERIOS_VIDA = {
    "vida_sutil": "vida sutil: todo respira un poco (la luz que recorre el teléfono de River), no adorno",
    "movimiento": "movimiento coherente: animaciones elaboradas de una misma familia (texto grande que aparece, "
                  "paneles que se abren, transiciones de Zentry)",
}
CRITERIOS_VISION = {
    "contraste": "dos colores base enfrentados (nunca tres matices del mismo color) MÁS un acento que de verdad "
                 "llame la atención en lo interactivo (botón, foco, brillo): un café clarísimo contra negro sin "
                 "ningún acento visible, o con uno que apenas se note, no basta: se nota el esquema de plantilla. "
                 "El acento, cuando aparece, debe verse vivo (saturado), no un pastel más",
    "coherencia": "coherencia visual: todo del mismo mundo; la misma esquina suave en todo",
    "espacio_escala": "espacio y escala: pocas cosas por bloque, mucho aire, letra grande sin ser descomunal",
    "tarjetas": "tarjetas sí, pero pocas, grandes y con arte propio (como River); nunca tarjetas como molde de "
                "relleno (muchas cajas pequeñas iguales con borde/sombra)",
}
CRITERIOS = {**CRITERIOS_VIDA, **CRITERIOS_VISION}

PREGUNTA_VISUAL = (
    "Eres director de arte con criterio de web profesional (referencias: river.com y zentry.com). Esta es una captura de "
    "una web hecha con piezas. Puntúa de 0 a 10 cada criterio, con honestidad (un resultado genérico, de plantilla, "
    "no pasa de 5; 7-8 es digno de una web profesional):\n"
    + "\n".join(f"- {k}: {v}" for k, v in CRITERIOS_VISION.items()) +
    "\nNo puntúes la vida ni el movimiento: se miden aparte. Defectos: máximo 4, concretos y visibles (qué elemento, "
    "dónde, qué cambiar). Responde SOLO con JSON: "
    '{"contraste": n, "coherencia": n, "espacio_escala": n, "tarjetas": n, "defectos": ["..."]}')
PREGUNTA_PAR = (
    "\n\nIMPORTANTE: la imagen trae DOS instantes de la misma vista de la web, lado a lado: «t=0 s» a la izquierda y "
    "«t=1,5 s» a la derecha. Puedes verlos para entender la web, pero no puntúes el movimiento. Juzga los criterios "
    "sobre el instante t=1,5 s.")


def _leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


def _extraer_json(texto):
    m = re.search(r"\{.*\}", texto or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Verificación técnica
# --------------------------------------------------------------------------
def verificar(carpeta_web, ancho=1440, alto=900):
    """{"errores_consola", "ocultos", "titulares", "fps": {"portada", "tarjetas"}, "bloques", "recorrible"}.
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
            subprocess.run([ELECTRON_BIN, SCRIPT_VERIFICAR, trabajo, resultado], capture_output=True, text=True,
                           timeout=TIMEOUT_VERIFICAR)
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


def fallos_tecnicos(informe):
    """Frases de fallo técnico (vacío = la web pasa). Los fps NO son fallo: el navegador frena los cuadros con la
    ventana tapada y la medida no dice nada fiable de la web (ver `avisos_rendimiento`)."""
    fallos = [f"error de consola: {e}" for e in informe["errores_consola"]]
    fallos += [f"elemento que se queda con opacidad 0 tras recorrer la página: {o}" for o in informe["ocultos"]]
    fallos += [f"titular con palabra partida o desbordado: {t}" for t in informe.get("titulares", [])]
    return fallos


def avisos_rendimiento(informe, umbral_fps=UMBRAL_FPS):
    return [f"lenta en «{zona}»: {fps} fps (umbral {umbral_fps})" for zona, fps in informe["fps"].items()
            if zona != "referencia" and fps is not None and fps < umbral_fps]


# --------------------------------------------------------------------------
# Capturas
# --------------------------------------------------------------------------
def capturar(carpeta_web, avances=AVANCES, instantes=(0, 1.5), anchos=((1440, 900),), errores=None,
             destino=None, limpiar=True):
    """Rutas de los PNG (`<destino>/<ancho>_av<%>_t<s>.png`). Los errores de consola y de captura se añaden a
    `errores`. Con `limpiar=False` se conservan las capturas que ya hubiera (varias llamadas con anchos distintos)."""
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
            with tempfile.TemporaryDirectory() as temporal:
                capturas, error = capturar_pantallas(f"{indice}?captura=1&avance={avance}&t={t}", temporal,
                                                     anchos=anchos, espera_ms=ESPERA_CAPTURA_MS, log=lambda *a: None)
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


def capturar_web(carpeta_web, destino, errores):
    """Avances 0, .25, .5, .75, 1 a 1440 en dos instantes (t=0 y t=1,5 s) y 0,5 a 390 (un instante)."""
    pngs = capturar(carpeta_web, destino=destino, errores=errores)
    pngs += capturar(carpeta_web, avances=(.5,), instantes=(1.5,), anchos=((390, 844),), errores=errores,
                     destino=destino, limpiar=False)
    return pngs


# --------------------------------------------------------------------------
# Vida sutil y movimiento: por píxeles
# --------------------------------------------------------------------------
# Umbrales calibrados con las capturas de la web de referencia (t=0 y t=1,5 s a 1440).
VIDA_REJILLA = (8, 5)         # columnas x filas
VIDA_BARRA = 20               # px de la derecha que ocupa la barra de scroll: se ignoran
VIDA_CAMBIO = 6               # diferencia de luminancia (0-255) a partir de la cual un píxel «cambió»
VIDA_BRUSCO = 96              # diferencia a partir de la cual el cambio es un salto (destello, inversión)
VIDA_CELDA = 0.001            # una celda tiene vida si cambia al menos el 0,1 % de sus píxeles
VIDA_COBERTURA_BUENA = 0.15   # con el 15 % de las celdas vivas la vida sutil ya es 8
VIDA_AREA_SUAVE = 0.15        # hasta el 15 % de la imagen cambiando es suave; por encima baja el movimiento...
VIDA_AREA_TOPE = 0.60         # ...hasta 0 con el 60 %
VIDA_BRUSCO_SUAVE = 0.02      # hasta el 2 % de píxeles con salto brusco es suave...
VIDA_BRUSCO_TOPE = 0.12       # ...hasta 0 con el 12 %
VIDA_DEFECTO = 6              # por debajo, la pantalla se cuenta al modelo como defecto
ALTO_PANTALLA = 900


def _luminancia(png):
    import numpy as np
    from PIL import Image
    with Image.open(png) as im:
        a = np.asarray(im.convert("RGB"), dtype=np.float32)
    lum = a @ np.array([.299, .587, .114], dtype=np.float32)
    return lum[:, :-VIDA_BARRA] if lum.shape[1] > 2 * VIDA_BARRA else lum


def medir_vida(png_t0, png_t15):
    """{"vida_sutil": 0-10, "movimiento": 0-10, "detalle": {...}} entre dos capturas (t=0 y t=1,5 s). Aprueba el
    cambio PEQUEÑO y REPARTIDO; suspende la página estática y la que cambia de golpe (mucha área o muchos saltos)."""
    import numpy as np
    a, b = _luminancia(png_t0), _luminancia(png_t15)
    alto, ancho = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
    d = np.abs(a[:alto, :ancho] - b[:alto, :ancho])
    cambia = d > VIDA_CAMBIO
    area = float(cambia.mean())
    bruscos = float((d > VIDA_BRUSCO).mean())
    cols, filas = VIDA_REJILLA
    vivas = 0
    for j in range(filas):
        for i in range(cols):
            celda = cambia[j * alto // filas:(j + 1) * alto // filas, i * ancho // cols:(i + 1) * ancho // cols]
            if celda.size and celda.mean() >= VIDA_CELDA:
                vivas += 1
    cobertura = vivas / (cols * filas)
    if cobertura <= 0:
        vida = 0.0
    elif cobertura < VIDA_COBERTURA_BUENA:
        vida = 8 * cobertura / VIDA_COBERTURA_BUENA
    else:
        vida = 8 + 2 * (cobertura - VIDA_COBERTURA_BUENA) / (1 - VIDA_COBERTURA_BUENA)
    vida *= 1 - min(1.0, max(0.0, (area - VIDA_AREA_TOPE) / VIDA_AREA_TOPE))
    exceso = max((area - VIDA_AREA_SUAVE) / (VIDA_AREA_TOPE - VIDA_AREA_SUAVE),
                 (bruscos - VIDA_BRUSCO_SUAVE) / (VIDA_BRUSCO_TOPE - VIDA_BRUSCO_SUAVE), 0.0)
    mov = 10 * (1 - min(1.0, exceso))
    if vivas == 0:
        mov = 0.0
    return {"vida_sutil": round(max(0.0, min(10.0, vida)), 2), "movimiento": round(max(0.0, mov), 2),
            "detalle": {"celdas_vivas": vivas, "cobertura": round(cobertura, 3), "area_cambiada": round(area, 4),
                        "area_brusca": round(bruscos, 4)}}


def evaluar_vida(pngs):
    """Media de `medir_vida` sobre los avances a 1440 con t=0 y t=1,5 s -> ({"vida_sutil", "movimiento"}, detalle)."""
    nombres = set(pngs)
    medidas = {}
    for png in sorted(pngs):
        base = os.path.basename(png)
        if base.startswith("1440_") and base.endswith("_t0.png"):
            otro = png[:-len("_t0.png")] + "_t1.5.png"
            if otro in nombres:
                try:
                    medidas[base[:-len("_t0.png")]] = medir_vida(png, otro)
                except (ImportError, OSError, ValueError):
                    pass
    if not medidas:
        return {}, {}
    medias = {k: round(sum(m[k] for m in medidas.values()) / len(medidas), 2) for k in CRITERIOS_VIDA}
    return medias, {k: {"vida_sutil": m["vida_sutil"], "movimiento": m["movimiento"], **m["detalle"]}
                    for k, m in medidas.items()}


def piezas_en_pantalla(avance, posiciones, alto=ALTO_PANTALLA):
    """Bloques que ocupan al menos un cuarto de la pantalla con el scroll en `avance` -> ["cierre #3", ...]."""
    bloques, recorrible = posiciones.get("bloques") or [], posiciones.get("recorrible")
    if recorrible is None:
        return []
    y0 = avance * recorrible
    vistos = []
    for b in bloques:
        solape = min(y0 + alto, b["top"] + b["alto"]) - max(y0, b["top"])
        if solape >= alto / 4 or (b["alto"] and solape >= b["alto"] * .9):
            vistos.append(f"{b['pieza']} #{b['bloque']}")
    return vistos


def defectos_de_vida(detalle_vida, posiciones):
    """Cada pantalla que la medida por píxeles da por quieta (o que cambia de golpe), en una frase que el modelo
    pueda arreglar: qué pantalla, qué pieza se ve y qué hacer."""
    defectos = []
    for nombre, m in sorted(detalle_vida.items()):
        mo = re.match(r"1440_av(\d+)$", nombre)
        if not mo:
            continue
        donde = piezas_en_pantalla(int(mo.group(1)) / 100, posiciones)
        lugar = f"la pantalla al {int(mo.group(1))} % del scroll" + (f" ({', '.join(donde)})" if donde else "")
        if m["vida_sutil"] < VIDA_DEFECTO:
            defectos.append(f"[vida, medida] {lugar} está casi quieta: solo {m['celdas_vivas']} de 40 zonas cambian en 1,5 s. "
                            "Dale vida sutil a lo que se ve AHÍ (luz que lo recorre, grano que respira, arte que se mueve "
                            "despacio; si ya hay un arte ahí, hazlo más visible: NO lo frenes ni lo atenúes) sin quitar "
                            "la que ya tienen las demás")
        # Una pantalla quieta también saca movimiento 0, pero no por exceso: solo es «de golpe» si sobra área o saltos.
        demasiado = m["area_cambiada"] > VIDA_AREA_SUAVE or m["area_brusca"] > VIDA_BRUSCO_SUAVE
        if m["movimiento"] < VIDA_DEFECTO and demasiado:
            defectos.append(f"[vida, medida] {lugar} cambia de golpe ({round(m['area_cambiada'] * 100)} % de la imagen, "
                            f"{round(m['area_brusca'] * 100, 1)} % con saltos bruscos): hazlo más lento y en menos área")
    return defectos


# --------------------------------------------------------------------------
# Veredicto visual
# --------------------------------------------------------------------------
def medias_criterios(notas):
    """Media por criterio de una lista de {criterio: nota}; ignora lo que no sea un número 0-10."""
    medias = {}
    for k in CRITERIOS:
        valores = [float(n[k]) for n in notas if isinstance(n.get(k), (int, float)) and 0 <= n[k] <= 10]
        if valores:
            medias[k] = round(sum(valores) / len(valores), 2)
    return medias


def cargar_referencia(ruta=None):
    """La referencia calibrada (referencia.json) o None si no existe o está rota."""
    try:
        with open(ruta or REFERENCIA, encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos.get("media"), (int, float)) else None
    except (OSError, ValueError, AttributeError):
        return None


def aprobada(medias, referencia=None):
    """Están los seis criterios, ninguno < 5 y la media >= la de la referencia - 0,3 (sin referencia, el umbral 7)."""
    if set(medias) != set(CRITERIOS):
        return False
    media = sum(medias.values()) / len(medias)
    umbral = referencia["media"] - MARGEN_REFERENCIA if referencia else UMBRAL_MEDIA
    return media >= umbral and min(medias.values()) >= UMBRAL_MINIMO


def componer_par(png_t0, png_t15, destino):
    """Imagen única con t=0 s (izquierda) y t=1,5 s (derecha), rotuladas. Devuelve la ruta o None si no se pudo."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        a, b = Image.open(png_t0).convert("RGB"), Image.open(png_t15).convert("RGB")
        ancho = 1000
        a, b = (im.resize((ancho, round(im.height * ancho / im.width))) for im in (a, b))
        franja = 44
        lienzo = Image.new("RGB", (ancho * 2 + 8, max(a.height, b.height) + franja), (24, 24, 24))
        dibujo = ImageDraw.Draw(lienzo)
        try:
            letra = ImageFont.load_default(size=30)
        except TypeError:   # Pillow antiguo: fuente de mapa de bits fija
            letra = ImageFont.load_default()
        dibujo.text((12, 6), "t=0 s", fill=(255, 255, 255), font=letra)
        dibujo.text((ancho + 20, 6), "t=1,5 s", fill=(255, 255, 255), font=letra)
        lienzo.paste(a, (0, franja))
        lienzo.paste(b, (ancho + 8, franja))
        lienzo.save(destino)
        return destino
    except (ImportError, OSError, ValueError):
        return None


def _unidades_visuales(pngs):
    """[(png, pregunta)]: cada avance a 1440 con sus dos instantes va como una imagen par; lo demás, suelto."""
    nombres = set(pngs)
    unidades = []
    for png in pngs:
        base = os.path.basename(png)
        if base.startswith("1440_") and base.endswith("_t0.png") and png[:-len("_t0.png")] + "_t1.5.png" in nombres:
            continue   # va dentro del par de su t1.5
        if base.startswith("1440_") and base.endswith("_t1.5.png") and png[:-len("_t1.5.png")] + "_t0.png" in nombres:
            par = componer_par(png[:-len("_t1.5.png")] + "_t0.png", png, png[:-len("_t1.5.png")] + "_par.png")
            if par:
                unidades.append((par, PREGUNTA_VISUAL + PREGUNTA_PAR))
                continue
        unidades.append((png, PREGUNTA_VISUAL))
    return unidades


def vision_por_defecto(pregunta, ruta_png):
    """(ok, texto) con el rol «vision» de online_coder.json."""
    from proveedores.llm.fabrica import preguntar_sobre_imagen
    with open(ruta_png, "rb") as f:
        return preguntar_sobre_imagen(pregunta, f.read())


def evaluar_visual(pngs, carpeta_web=None, vision=None):
    """Una petición de visión por captura (los avances a 1440 van con sus dos instantes en una sola imagen) para los
    cuatro criterios de foto; vida sutil y movimiento se miden por píxeles. Devuelve medias, defectos y veredicto."""
    vision = vision or vision_por_defecto
    notas, defectos, sin_juzgar = [], [], []
    for png, pregunta in _unidades_visuales(pngs):
        ok, texto = vision(pregunta, png)
        datos = _extraer_json(texto) if ok else None
        if not datos:
            sin_juzgar.append(f"{os.path.basename(png)}: {str(texto)[:120]}")
            continue
        notas.append(datos)
        defectos += [f"[{os.path.basename(png)}] {d}" for d in datos.get("defectos", []) if isinstance(d, str)]
    medias = medias_criterios(notas)
    vida, detalle_vida = evaluar_vida(pngs)
    if medias:
        medias.update(vida)
    posiciones = {}
    if carpeta_web and os.path.isfile(os.path.join(carpeta_web, "pagina.bloques.json")):
        try:
            posiciones = json.loads(_leer(os.path.join(carpeta_web, "pagina.bloques.json")))
        except ValueError:
            posiciones = {}
    # Los de vida van delante: son medidos (no opinión).
    defectos = defectos_de_vida(detalle_vida, posiciones) + defectos
    referencia = cargar_referencia()
    resultado = {"medias": medias, "media": round(sum(medias.values()) / len(medias), 2) if medias else None,
                 "aprobada": aprobada(medias, referencia), "defectos": defectos[:12], "capturas_juzgadas": len(notas),
                 "sin_juzgar": sin_juzgar, "vida": detalle_vida}
    if referencia:
        resultado["referencia"] = {"web": referencia.get("web"), "media": referencia["media"]}
    else:
        resultado["aviso"] = "sin referencia.json: se usa el umbral antiguo (media >= 7)"
    return resultado
