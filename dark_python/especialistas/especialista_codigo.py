"""
Especialista de Código - Genera código con arquitectura de PLANNER:
  1. LLM Núcleo analiza la petición y produce un plan JSON
     (nombre del proyecto, archivos, secciones por archivo).
  2. LLM Coder genera CADA ARCHIVO COMPLETO en una llamada.
  3. Guarda los archivos y el estado del proyecto en .dark_project.json.

NUEVO (pipeline doc -> código):
  Si la tool recibe `contenido_md` (ruta a un .md generado por el
  especialista de tareas), el planner lee sus encabezados ## y usa
  las secciones del documento como fuente de los archivos completos.

NUEVO (imágenes reales):
  El LLM ya NO escribe URLs de imágenes (las inventa y salen rotas).
  Describe cada foto con `data-img="english keywords"`; después un paso
  determinista (BuscadorImagenes) busca fotos reales (Pexels -> Pixabay
  -> Openverse -> Wikimedia Commons), las DESCARGA a `imagenes/` y reescribe el código. Si
  todo falla, deja un SVG local: nunca queda una imagen rota.

NUEVO (catálogos / tiendas):
  Si la petición pide catálogo/tienda, el LLM solo produce DATOS (marca,
  categorías, productos en JSON, de pocos en pocos) y una plantilla fija
  genera index.html + styles.css + script.js con búsqueda, filtros,
  orden, ficha de producto y carrito. HTML/CSS/JS no los inventa el LLM.

Claves opcionales (gratis) por variable de entorno:
  PEXELS_API_KEY, PIXABAY_API_KEY. Sin claves usa Openverse y Wikimedia
  Commons y, si fallan, imágenes SVG de respaldo. El motivo de cada fallo
  queda en el mensaje final y en .dark_project.json (campo "imagenes").

Fallbacks:
  - Si no hay internet, todo local con qwen2.5-coder:7b.
  - Si el plan falla, cae a "single call" directo.
"""
import os
import re
import json
import math
import time
import traceback
import shutil
import socket
import subprocess
import sys
import datetime
import hashlib
import tempfile
import textwrap
import functools
from types import SimpleNamespace
import threading
import html as html_lib
import unicodedata
import urllib.error
import urllib.request
import webbrowser
from urllib.parse import urlparse, unquote
from typing import Optional

import requests

from herramientas.internas.model_broker import broker
from especialistas import agente_codigo, compositor_web, figuras_edicion, figuras_kit, revisor_visual
from contratos.manager import CARGA_RECHAZADA
from centro.idiomas import en_que_idioma, idioma_vigente, instruccion_coder, pagina_en_su_idioma
from proveedores.llm.contrato import (HOLGURA_RAZONAMIENTO_TOKENS, MARGEN_TOPE_PETICION,
                                      ChatRequest, estimar_tokens_texto,
                                      salida_que_cabe, sin_razonamiento)
from proveedores.llm.fabrica import (crear_proveedor_chat, crear_proveedor_trabajo,
                                     aviso_de_espera)
from proveedores.manager.fabrica import crear_cliente_manager
from utils.rutas_usuario import (Lugar, encontrar_lugar, es_carpeta_base, lo_nombra, lugar_de_archivo, nombrar_lugar, proyecto_en_la_frase,
                                 resolver_ruta_usuario, sin_detalle, solo_nombra)
import plataforma
from contratos.especialista import (ACCIONES_APP, BLOQUES_APP, ESTADOS_PEDIDO_APP, ESTILO, NAVEGACIONES,
                                    OBJETOS3D_APP, SECCIONES_ESPECIFICACION, TIPOS_CAMPO_APP,
                                    capacidades_pedidas, leer_especificacion, validar_app,
                                    validar_coherencia_especificacion, validar_mundo)


CODER_MODEL = "qwen2.5-coder:7b"
NUCLEO_MODEL = "qwen2.5:7b-instruct"

CODER_NUM_CTX = 2048
NUCLEO_NUM_CTX = 4096

# Ajuste de tokens por tipo de archivo. HTML que envuelve contenido
# necesita más presupuesto porque tiene que redactar texto además de
# escribir etiquetas.
_MAX_TOKENS_POR_LENGUAJE = {
    "html": 3500,
    "css": 2000,
    "js": 2000,
    "python": 2500,
    "cs": 2500,
    "java": 2500,
    "default": 2000,
}

# Invocaciones cerradas del package.json del kit. Ningún dato del modelo llega
# a subprocess: el proyecto solo se instala después de la confirmación humana.
_COMANDOS_NPM_PERMITIDOS = {
    "instalar": ("install", "--ignore-scripts", "--no-audit", "--no-fund"),
    "probar": ("run", "test"),
    "compilar": ("run", "build"),
}
_ARCHIVOS_APP_GENERADOS = (
    "src/app.json", "src/main.tsx", "src/App.tsx",
    "src/kit/Cascaron.tsx", "src/kit/Cascaron.css", "src/kit/tokens.css",
    "src/kit/fuentes.css", "src/kit/Fondo.tsx", "src/kit/Fondo.css",
    "src/kit/datos.ts", "tests/datos.test.ts",
)
# El modelo no puede editar archivos que después se ejecutan como pruebas.
_ARCHIVOS_APP_NO_EDITABLES = {"src/kit/datos.ts", "tests/datos.test.ts", "servidor/servidor.ts"}
_PRESUPUESTO_BUILD_MINIMO_MB = 2048
_MAX_TOKENS_APP = 5000
#: Intentos de composición mientras el validador vea progreso; se corta antes si
#: dos reparaciones seguidas devuelven los mismos errores.
_INTENTOS_COMPOSICION_APP = 5
_MAX_CARACTERES_JSON_REPARACION = 24000
_ESTADOS_EN_EJECUCION = frozenset(("enprogreso", "encurso", "ejecutando", "ejecutandose"))
#: Presupuesto de una petición de composición: entrada + salida + holgura de
#: razonamiento ≤ 7800 (Groq gratuito corta en 8000 TPM; medido el 30/11/2026 con
#: «Limit 8000, Requested 8277»). Por debajo de la salida mínima un JSON completo
#: no cabe y la petición se recompone sin el JSON anterior.
_TOPE_PETICION_APP = 8000 - MARGEN_TOPE_PETICION
_SALIDA_PARCHE = 1000
_MIN_SALIDA_APP = 1800
#: Lo que ocupa reescribir el JSON anterior respecto a su tamaño de entrada.
_FACTOR_SALIDA_JSON = 1.15
#: El ejemplo literal del checkout solo viaja si el plan pide carrito o checkout.
_RE_PLAN_COMPRA = re.compile(r"\b(?:carrito|checkout|pedido|compra)", re.IGNORECASE)
_EJEMPLO_CHECKOUT_APP = (
    "Ejemplo de checkout: {\"id\": \"confirmar-pedido\", \"tipo\": \"checkout\", "
    "\"pantalla\": \"carrito\", \"carrito\": \"carrito-compras\", \"modelo\": \"pedidos\", "
    "\"modelo_lineas\": \"lineas-pedido\", \"campo_total\": \"total\", "
    "\"campo_fecha\": \"fecha\", \"campos_linea\": {\"producto\": \"producto\", "
    "\"pedido\": \"pedido\", \"cantidad\": \"cantidad\", \"precio\": \"precio-unitario\", "
    "\"subtotal\": \"subtotal\"}}. «campos_linea» es un objeto con esas claves; cada valor "
    "es el id de un campo del modelo de líneas (producto y pedido son referencias, "
    "cantidad es entera).")


#: Fallos de la llamada que otro intento no arregla: cuota, sin proveedor, no cabe.
_FALLOS_LLAMADA_FATALES = (
    "cuota diaria", "la cuota seguía", "solo local", "sin proveedor",
    "desactivada", "todos los proveedores", "cancelado", "petición demasiado grande",
)
#: Lo que de una revisión viaja al prompt de corrección: el log de un build puede
#: ocupar 4000 caracteres por ancho de captura y comerse el presupuesto.
_MAX_HALLAZGOS_CORRECCION = 8
_MAX_CARACTERES_HALLAZGO = 300


#: Un solo trabajo de proyecto a la vez: el coder guarda el proyecto activo en
#: atributos compartidos (`_estado_proyecto_activo`, `_fase_proyecto`) y la
#: instalación confirmada corre en su propio hilo.
_CANDADO_PROYECTOS = threading.RLock()


def _un_proyecto_a_la_vez(metodo):
    @functools.wraps(metodo)
    def envoltura(self, *args, **kwargs):
        with _CANDADO_PROYECTOS:
            return metodo(self, *args, **kwargs)
    return envoltura


class _ModeloDelAgente:
    """Los modelos con los que trabaja el agente, turnándose.

    El primero es el que admite peticiones largas. Si uno pide una pausa y otro igual de capaz está libre, sigue el
    otro: el agente lleva todo su estado en cada petición, así que cambiar a mitad no rompe nada. Cuando el que toca
    tiene otros límites, la llamada devuelve (None, motivo) y el agente vuelve a armar la petición a su medida."""

    PAUSA_CORTA, PAUSA_LARGA, TROPIEZOS = 6, 45, 3

    def __init__(self, coder):
        self.coder, self.al_cambiar, self._saltar = coder, None, False
        trabajo = coder._proveedor_de_trabajo()
        if trabajo is None:                                             # «solo local»: nada sale del equipo
            self.cola = [self._en_casa()]
        else:
            proveedores = [crear_proveedor_trabajo(rol, session=coder._http) for rol in ("figura", "texto")] + [trabajo]
            self.cola = [self._candidato(functools.partial(self._nube, p), p, agente_codigo.Limites()) for p in proveedores
                         if p is not None and callable(getattr(p, "disponible", None)) and p.disponible()]
            # El de siempre va aparte y al final: es el que pregunta a la persona qué hacer si se acaba la cuota del día.
            self.ultimo = self._candidato(self._de_codigo, trabajo, agente_codigo.Limites())
            self.cola = self.cola or [self.ultimo]
        self.limites = self._limites(self.cola[0])

    def _en_casa(self):
        return self._candidato(self._local, None, agente_codigo.Limites(turnos=30, entrada_tokens=5200, salida_tokens=2400))

    @staticmethod
    def _candidato(pedir, proveedor, limites):
        return SimpleNamespace(pedir=pedir, proveedor=proveedor, limites=limites, libre=0.0, tropiezos=0)

    @staticmethod
    def _limites(candidato):
        """Se miran en cada petición: un mismo papel puede pasar de un servicio sin tope a otro con él."""
        if candidato.proveedor is None:
            return candidato.limites
        try:
            from proveedores.llm.remoto import tope_peticion
            tope = tope_peticion(candidato.proveedor._proveedor_del_trabajo())
        except Exception:
            return candidato.limites
        if isinstance(tope, int) and tope <= 32_000:
            salida = max(1800, min(6000, tope * 35 // 100))
            candidato.limites = agente_codigo.Limites(
                turnos=40, salida_tokens=salida, entrada_tokens=tope - salida - HOLGURA_RAZONAMIENTO_TOKENS - 40)
        else:
            candidato.limites = agente_codigo.Limites()
        return candidato.limites

    def _nube(self, proveedor, sistema, situacion, max_tokens):
        resultado = proveedor.complete_paciente(
            ChatRequest(model="", messages=[{"role": "system", "content": sistema + instruccion_coder()},
                                            {"role": "user", "content": situacion}],
                        options=self.coder._opciones_salida(max_tokens)),
            al_esperar=self._al_esperar, cancelado=lambda: self._saltar or self.coder._cancelado())
        return sin_razonamiento(resultado.content)

    def _al_esperar(self, segundos, motivo, nombre):
        actual = self.actual
        actual.libre = time.time() + segundos
        for otro in self.cola:
            igual_de_capaz = otro.limites.entrada_tokens >= actual.limites.entrada_tokens
            if otro is not actual and otro.libre < actual.libre - self.PAUSA_CORTA and (
                    igual_de_capaz and segundos > self.PAUSA_CORTA or segundos > self.PAUSA_LARGA):
                self._saltar = True
                return
        self.coder._al_esperar_cuota(segundos, motivo, nombre)

    def _de_codigo(self, sistema, situacion, max_tokens):
        ok, texto = self.coder._llamar_online(situacion, sistema, "txt", max_tokens=max_tokens)
        if not ok:
            raise RuntimeError(texto)
        return texto

    def _local(self, sistema, situacion, max_tokens):
        ok, texto = self.coder._llamar_ollama(self.coder.coder_model, sistema, situacion, 8192,
                                              max_tokens=max_tokens, timeout=1200)
        if not ok:
            raise RuntimeError(texto)
        return sin_razonamiento(texto)

    def __call__(self, sistema, situacion, max_tokens=4000):
        motivo = "no hay ningún modelo disponible"
        while self.cola:
            if getattr(self.coder, "_forzar_modelo_local", False) is True and self.cola[0].proveedor is not None:
                self.cola = [self._en_casa()]           # dijo «local»: desde aquí, con lo que le cabe al de este equipo
            ahora = time.time()
            self.actual = actual = min(self.cola, key=lambda c: max(c.libre, ahora))
            if (limites := self._limites(actual)) != self.limites:
                self.limites = limites
                if self.al_cambiar:
                    self.al_cambiar(limites)
                return None, "otros límites"
            self._saltar, agotado = False, False
            try:
                texto = actual.pedir(sistema, situacion, max_tokens)
                if texto.strip():
                    actual.tropiezos = 0
                    return True, texto
                motivo = "respuesta vacía"
            except Exception as error:
                motivo = str(getattr(error, "motivo", error))
                agotado = bool(getattr(error, "diario", False)) or actual.pedir == self._de_codigo
            if self.coder._cancelado():
                return False, "cancelado"
            if self._saltar or getattr(self.coder, "_forzar_modelo_local", False) is True and actual.proveedor is not None:
                continue
            # Una respuesta ilegible o un corte de red se repiten; la cuota del día, no.
            actual.tropiezos += 1
            if not agotado and actual.tropiezos < self.TROPIEZOS:
                continue
            print(f"[Código] el agente deja un modelo: {motivo[:200]}")
            self._soltar(actual.proveedor)
            self.cola.remove(actual)
            if not self.cola and actual.proveedor is not None and actual is not self.ultimo:
                self.cola = [self.ultimo]
        return False, motivo

    @staticmethod
    def _soltar(proveedor):
        soltar = getattr(proveedor, "soltar_trabajo", None)
        if callable(soltar):
            soltar()

    def soltar(self):
        for candidato in self.cola:
            self._soltar(candidato.proveedor)


def _fallo_llamada_fatal(texto):
    bajo = str(texto or "").lower()
    return any(marca in bajo for marca in _FALLOS_LLAMADA_FATALES)


def _hallazgos_para_prompt(hallazgos):
    """Hallazgos únicos y recortados para el prompt de corrección."""
    vistos = []
    for hallazgo in hallazgos or ():
        texto = " ".join(str(hallazgo).split())
        if len(texto) > _MAX_CARACTERES_HALLAZGO:
            texto = texto[:_MAX_CARACTERES_HALLAZGO].rsplit(" ", 1)[0] + "…"
        if texto and texto not in vistos:
            vistos.append(texto)
    return vistos[:_MAX_HALLAZGOS_CORRECCION]


def _plan_sin_alcance_excluido(esp):
    """El plan sin «Fuera de alcance»: «sin carrito» ahí no pide un checkout."""
    return "\n".join(esp.sin_marcas(s.clave) for s in SECCIONES_ESPECIFICACION
                     if s.clave != "fuera_de_alcance")


def _salida_app(sistema, pedido):
    """`max_tokens` de composición que cabe en el tope junto al prompt."""
    entrada = estimar_tokens_texto(sistema) + estimar_tokens_texto(pedido) + 16
    return salida_que_cabe(entrada, _TOPE_PETICION_APP, _MAX_TOKENS_APP,
                           HOLGURA_RAZONAMIENTO_TOKENS)
#: Fragmento del error de `validar_app` → instrucción de reparación del esquema.
_GUIAS_REPARACION_APP = (
    ("no existe en el modelo «",
     "Cada referencia a un campo usa exactamente el «id» de un campo declarado en ese "
     "modelo; si el campo hace falta, decláralo en el modelo."),
    ("la referencia al modelo «",
     "Declara en «modelos» el modelo referenciado o apunta a uno que exista."),
    ("el plan pide carrito:",
     "Declara una acción {\"tipo\": \"carrito\"} con pantalla, modelo de productos, "
     "campo_titulo, campo_precio y campo_stock."),
    ("el plan pide checkout:",
     "Declara una acción {\"tipo\": \"checkout\"} con pantalla, carrito (id de la acción "
     "carrito), modelo de pedidos, modelo_lineas, campo_total, campo_fecha y "
     "campos_linea {producto, pedido, cantidad, precio, subtotal}; declara esos modelos "
     "y campos."),
    ("el carrito «", "El checkout apunta al id de una acción carrito declarada."),
    ("«campos_linea» necesita",
     "«campos_linea» es un OBJETO con exactamente estas claves y, como valor, el id de un "
     "campo del modelo de líneas: {\"producto\": \"<referencia al modelo del carrito>\", "
     "\"pedido\": \"<referencia al modelo del pedido>\", \"cantidad\": \"<número entero>\", "
     "\"precio\": \"<número>\", \"subtotal\": \"<número, opcional>\"}. Ni lista ni otras "
     "claves (no «precio_unitario» como clave). Ejemplo: \"campos_linea\": "
     "{\"producto\": \"producto\", \"pedido\": \"pedido\", \"cantidad\": \"cantidad\", "
     "\"precio\": \"precio-unitario\", \"subtotal\": \"subtotal\"}."),
    ("las referencias de línea deben apuntar",
     "En el modelo de líneas, el campo de «producto» es referencia al modelo del carrito "
     "y el de «pedido» es referencia al modelo del checkout."),
    ("las líneas tienen campos obligatorios que el checkout no deriva",
     "El modelo de líneas solo lleva como obligatorios producto, pedido, cantidad, precio "
     "y subtotal: el checkout no rellena otros campos."),
    ("el pedido tiene campos obligatorios que el checkout no deriva",
     "El modelo del pedido solo lleva como obligatorios campo_total y campo_fecha."),
    ("la cantidad de línea debe ser entera", "El campo de cantidad lleva «entero»: true."),
    ("el plan pide acceso-local:",
     "Declara una acción {\"tipo\": \"acceso-local\"} con pantalla, modelo de usuarios y "
     "campo_usuario; la contraseña no se declara en el modelo."),
    ("la contraseña no se declara",
     "Quita del modelo cualquier campo de contraseña: el acceso local la gestiona aparte."),
    ("el plan pide editar o modificar datos:",
     "Declara una acción {\"tipo\": \"crud\"} con modelo, campo_titulo, campos y "
     "permitir_editar: true."),
    ("el plan pide eliminar datos:",
     "Declara una acción {\"tipo\": \"crud\"} con permitir_eliminar: true."),
    ("declara un «formulario» conectado a un modelo",
     "Añade un bloque formulario o una acción crud conectados a un modelo persistente."),
    ("conecta un «calculo» a estadísticas",
     "Añade un bloque estadisticas cuyos indicadores llevan «calculo» (suma o conteo) "
     "sobre un modelo y un campo numérico declarados."),
    ("declara «modelos» y conecta los bloques",
     "Declara «modelos» con sus campos y conecta cada bloque de datos a uno de ellos."),
    ("«persistencia» debe ser true", "Pon «persistencia»: true."),
    ("esta acción necesita un modelo persistente",
     "Cada acción, salvo enlace, apunta a un modelo declarado y con persistencia."),
    ("«tipo» debe ser uno de estadisticas",
     "Cada bloque usa solo un tipo del catálogo cerrado de bloques. Un botón no es un "
     "bloque: cada acción declarada ya dibuja sus controles en su pantalla."),
    ("«tipo» debe ser uno de crud", "Usa solo tipos de acción del catálogo cerrado."),
    (" debe ser de tipo texto, area",
     "«campo_titulo» es un campo de texto o area del MISMO modelo, nunca una referencia. "
     "La acción carrito apunta al modelo de productos (campo_titulo = su nombre); el "
     "carrito no es un modelo: no declares Carrito ni CarritoItem, el kit guarda sus "
     "líneas. Para mostrar un registro referenciado, lista el modelo referenciado."),
    ("el plan pide objeto 3D",
     "Declara en «objetos3d» cada objeto pedido (cpu, gpu, ram) con id, tipo, posicion, "
     "escala y seleccionable: true; «fondo3d»: true."),
    ("el plan pide selección 3D", "Marca los objetos 3D pedidos con «seleccionable»: true."),
    ("panel3d",
     "El bloque panel3d apunta al id de un objeto seleccionable de «objetos3d» y al id de "
     "una acción acceso-local de la misma pantalla."),
    ("«id» debe ser un slug", "Todos los ids son únicos, en minúsculas y con guiones."),
    ("«secciones» debe ser una lista", "«secciones» lleva de 1 a 8 pantallas con bloques."),
)

# Palabras que sugieren PROYECTO (planner) vs SINGLE (una llamada)
_KEYWORDS_PROYECTO = (
    "completo", "completa", "proyecto", "sitio web", "aplicación",
    "aplicacion", "app ", "app,", "app.", "sistema", "plataforma",
    "múltiples archivos", "multiples archivos", "arquitectura",
    "estructura", "compleja", "elaborada", "profesional",
    "con index", "con css", "con javascript",
    "con backend", "con frontend",
    "editorial", "tipo wikipedia", "tipo enciclopedia",
    "no simplifiques", "no un simple",
    "catálogo", "catalogo", "tienda", "ecommerce", "e-commerce",
)

# Petición de catálogo/tienda (se genera con datos + plantilla fija)
_KEYWORDS_CATALOGO = (
    "catálogo", "catalogo", "tienda", "ecommerce", "e-commerce",
    "productos", "vitrina", "carta de", "menú de", "menu de",
)
# Si aparece alguno, la petición es de software, no de página de tienda
_KEYWORDS_NO_CATALOGO = (
    "python", "c#", "java ", "api ", "script", "bot ", "base de datos",
    "backend", "consola", "winui", "wpf",
)

_SYSTEM_CODIGO = (
    "Eres un generador de código. Respondes ÚNICAMENTE con código "
    "funcional, sin explicaciones, sin markdown, sin bloques ```. "
    "Empieza directamente con el primer token del archivo o fragmento. "
    "NO digas 'Aquí está' ni 'A continuación' ni 'Este código'. "
    "Si generas Python, NUNCA uses sintaxis de Jupyter como !pip o !ls. "
    "Si hace falta instalar una dependencia, usa subprocess.run con "
    "[sys.executable, '-m', 'pip', 'install', 'paquete'], o asume que está "
    "instalada y maneja ImportError de forma limpia."
)

_SYSTEM_PLANNER = (
    "Eres un arquitecto de software. Analizas peticiones y diseñas "
    "estructuras de proyecto. Respondes SOLO con JSON válido. "
    "No incluyes markdown, ni comentarios, ni texto fuera del JSON."
)

_SYSTEM_SECCION = (
    "Eres un generador de código. Devuelves SOLO el código de la "
    "sección solicitada, sin markdown, sin explicaciones, sin ```. "
    "No incluyas nada fuera del código de esa sección. "
    "Empieza directamente con el primer token del código. "
    "Si la sección es Python, NUNCA uses sintaxis de Jupyter como !pip o "
    "!ls. Para instalar dependencias, usa subprocess.run con "
    "[sys.executable, '-m', 'pip', 'install', 'paquete'], o asume que está "
    "instalada y maneja ImportError de forma limpia."
)


# =====================================================================
# IMÁGENES REALES
# El LLM no escribe URLs: describe la foto (data-img="english words") y
# este bloque la busca, la DESCARGA a imagenes/ y reescribe el código.
# =====================================================================

_REGLA_IMAGENES = (
    "REGLA CRÍTICA — IMÁGENES (un paso posterior busca y descarga fotos reales):\n"
    "- NUNCA escribas URLs de imágenes (ni Unsplash, Pexels, placehold.co,\n"
    "  picsum ni ninguna otra): los modelos las inventan y salen rotas.\n"
    "- En HTML, cada imagen es <img data-img=\"english keywords\" alt=\"texto\n"
    "  en español\"> SIN atributo src. data-img = 2 a 5 palabras en INGLÉS,\n"
    "  concretas y distintas entre sí (ej: \"red lipstick makeup\",\n"
    "  \"face serum bottle\"). Dos imágenes distintas = dos descripciones\n"
    "  distintas.\n"
    "- En CSS, para fondos de imagen (hero, banners) usa\n"
    "  url('imagenes/nombre-descriptivo-en-ingles.jpg'), por ejemplo\n"
    "  url('imagenes/cosmetics-hero.jpg'). El nombre del archivo se usa\n"
    "  como búsqueda de la foto.\n"
    "- No uses imágenes de relleno (placehold.co, bloques grises): cada\n"
    "  imagen que la página necesite debe pedirse con data-img.\n"
)

# Hosts que los LLM usan para "inventar" imágenes: siempre se reemplazan.
_HOSTS_IMAGEN_FALSA = (
    "images.unsplash.com", "source.unsplash.com", "plus.unsplash.com",
    "placehold.co", "placeholder.com", "via.placeholder.com",
    "picsum.photos", "dummyimage.com", "loremflickr.com", "placekitten.com",
    "placeimg.com", "fakeimg.pl", "lorempixel.com", "images.pexels.com",
    "cdn.pixabay.com",
)
# Hosts de librerías/fuentes/espacios de nombres: nunca se tocan.
_HOSTS_NO_TOCAR = (
    "cdnjs.cloudflare.com", "cdn.jsdelivr.net", "unpkg.com",
    "fonts.googleapis.com", "fonts.gstatic.com", "www.w3.org",
    "code.jquery.com",
)
_EXT_IMAGEN = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp")

_RE_IMG_TAG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_RE_URL_CSS = re.compile(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", re.IGNORECASE)
_RE_URL_REMOTA = re.compile(r"https?://[^\s\"'()<>\\]+", re.IGNORECASE)

_MONEDAS_SIN_DECIMALES = {"COP", "CLP", "PYG", "JPY", "KRW", "VND", "ISK"}
_LOCALES_MONEDA = {
    "COP": "es-CO", "MXN": "es-MX", "ARS": "es-AR", "CLP": "es-CL",
    "PEN": "es-PE", "EUR": "es-ES", "USD": "es-US", "UYU": "es-UY",
    "BOB": "es-BO", "GTQ": "es-GT", "CRC": "es-CR", "DOP": "es-DO",
}


def _hex_valido(valor, defecto):
    """Devuelve un color #rrggbb válido (o el defecto)."""
    texto = str(valor or "").strip()
    return texto.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", texto) else defecto


def _luminancia(color):
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))

    def lineal(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lineal(r) + 0.7152 * lineal(g) + 0.0722 * lineal(b)


def _color_sobre(color):
    """Blanco u oscuro, el que dé más contraste sobre `color`."""
    return "#ffffff" if _luminancia(color) < 0.42 else "#1b1b1f"


def _oscurecer(color, factor=0.65):
    r, g, b = (int(int(color[i:i + 2], 16) * factor) for i in (1, 3, 5))
    return f"#{r:02x}{g:02x}{b:02x}"


# Claves de texto visible: su valor se muestra tal cual aunque coincida con un id.
_CLAVES_TEXTO_APP = frozenset((
    "titulo", "etiqueta", "descripcion", "texto", "subtitulo", "nombre",
    "placeholder", "ayuda", "mensaje", "aviso", "contenido", "cta", "boton",
    "alt", "label", "registros",
))


def _slug_id_app(valor):
    sin_acentos = unicodedata.normalize("NFKD", valor).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sin_acentos.lower()).strip("-")


def _normalizar_ids_app(datos):
    """«precio_unitario» → «precio-unitario» en cada id y en cada referencia a él.

    El contrato pide slugs con guion y los modelos escriben snake_case o
    mayúsculas por costumbre. Es forma, no contenido: se corrige aquí, sin
    gastar un reintento del modelo ni preguntarle a la persona por «los ids
    técnicos». Un id que tras normalizarse choca con otro se deja como está
    para que el contrato lo señale.
    """
    mapa, usados = {}, set()

    def recoger(nodo):
        if isinstance(nodo, dict):
            valor = nodo.get("id")
            if isinstance(valor, str):
                slug = _slug_id_app(valor)
                if slug and slug != valor:
                    mapa.setdefault(valor, slug)
                elif slug:
                    usados.add(slug)
            for hijo in nodo.values():
                recoger(hijo)
        elif isinstance(nodo, list):
            for hijo in nodo:
                recoger(hijo)

    recoger(datos)
    destinos = list(mapa.values())
    mapa = {orig: slug for orig, slug in mapa.items()
            if slug not in usados and destinos.count(slug) == 1}
    if not mapa:
        return datos

    def cambiar(nodo, clave=None):
        if clave in _CLAVES_TEXTO_APP:
            return nodo
        if isinstance(nodo, dict):
            return {k: cambiar(v, k) for k, v in nodo.items()}
        if isinstance(nodo, list):
            return [cambiar(hijo, clave) for hijo in nodo]
        if isinstance(nodo, str) and nodo in mapa:
            return mapa[nodo]
        return nodo

    return cambiar(datos)


#: Cómo llaman los modelos a cada clave de `campos_linea` (ya en slug).
_ALIAS_LINEA_CHECKOUT = {
    "producto": ("producto", "producto-id", "id-producto", "componente", "articulo", "item"),
    "pedido": ("pedido", "pedido-id", "id-pedido", "orden", "compra"),
    "cantidad": ("cantidad", "unidades", "qty"),
    "precio": ("precio", "precio-unitario", "precio-unidad", "precio-linea", "precio-item"),
    "subtotal": ("subtotal", "total-linea", "importe", "importe-linea"),
}


def _clave_linea_checkout(texto):
    slug = _slug_id_app(texto) if isinstance(texto, str) else ""
    for clave, alias in _ALIAS_LINEA_CHECKOUT.items():
        if slug in alias:
            return clave
    return None


#: Bloques que los modelos inventan y su equivalente honesto del catálogo. Medido en
#: la prueba real de NovaTech (30/11/2026): `busqueda`, `checkout` y `crud` como
#: bloques vacíos de «origen: plan» (el modelo confunde acción con bloque).
_ALIAS_BLOQUE_TEXTO = frozenset((
    "hero", "banner", "intro", "introduccion", "cabecera", "encabezado", "portada",
    "presentacion", "bienvenida", "destacado", "seccion", "parrafo", "aviso"))
_ALIAS_BLOQUE_LISTA = frozenset((
    "catalogo", "productos", "listado", "galeria", "grid", "rejilla", "ofertas", "items"))
#: Un bloque de acceso no se convierte en formulario: un formulario sobre el modelo
#: de usuarios guardaría usuarios sin contraseña ni sesión (acceso falso). La acción
#: `acceso-local` ya dibuja registro e inicio de sesión reales.
_ALIAS_BLOQUE_ACCESO = frozenset((
    "login", "registro", "signup", "acceso", "inicio-sesion", "iniciar-sesion", "auth",
    "autenticacion", "cuenta"))
_ALIAS_BLOQUE_BOTON = frozenset(("boton", "button", "cta", "accion", "boton-accion"))
_ALIAS_ACCION_BLOQUE = {"carrito": "carrito", "cart": "carrito", "checkout": "checkout",
                        "pago": "checkout", "crud": "crud", "busqueda": "busqueda",
                        "buscador": "busqueda", "search": "busqueda",
                        "acceso-local": "acceso-local", "mensajes-locales": "mensajes_locales",
                        "mensajes_locales": "mensajes_locales", "enlace": "enlace"}
_RE_CAMPO_SECRETO = re.compile(r"(?:contrase[nñ]a|password|passwd|clave|hash|secret)",
                               re.IGNORECASE)
#: Campos que el kit gestiona solo y que un modelo no debe declarar.
_CAMPOS_DEL_KIT = frozenset(("id", "uuid", "creado", "actualizado"))
_BLOQUES_VALIDOS_APP = frozenset(BLOQUES_APP)
_RE_BOTON_COMPRA = re.compile(r"carrito|cesta|comprar|a[ñn]adir al|agregar al", re.IGNORECASE)


def _sanear_esquema_app(datos):
    """Repara lo que el modelo escribe mal de forma recurrente, sin inventar contenido.

    - Bloques que son nombres de acción (`checkout`, `crud`…) se quitan; si la
      acción apuntaba a una pantalla inexistente, pasa a la del bloque. Igual
      un «boton» que dispara una acción declarada.
    - Un carrito sobre un modelo de líneas («CarritoItem») pasa al modelo de
      productos que referencia; el modelo de líneas sin otro uso se quita.
    - Alias visuales pasan a `texto` o `lista` solo si traen con qué llenarlos;
      los de acceso se quitan si hay una acción `acceso-local` que los cubre.
    - Fuera de los modelos: `id` (lo pone el kit) y la contraseña (la protege el
      acceso local); también de las listas de campos que los nombraban.
    - El checkout: faltan `pedido`/`subtotal`/`producto` en las líneas → se
      declaran; `campo_fecha` y `campo_total` toman su tipo; lo obligatorio que el
      checkout no deriva deja de serlo; una referencia del pedido a sus líneas
      (relación al revés) se quita.
    - Columnas y campos de bloque que apuntan a un campo inexistente se quitan.
    """
    if not isinstance(datos, dict):
        return datos
    modelos = [m for m in (datos.get("modelos") or []) if isinstance(m, dict)]
    por_modelo = {m.get("id"): m for m in modelos}
    acciones = [a for a in (datos.get("acciones") or []) if isinstance(a, dict)]
    secciones = [s for s in (datos.get("secciones") or []) if isinstance(s, dict)]

    # 1. Campos que no son del modelo: id del kit y secretos.
    for modelo in modelos:
        campos = [c for c in (modelo.get("campos") or []) if isinstance(c, dict)]
        quitar = {c.get("id") for c in campos
                  if c.get("id") in _CAMPOS_DEL_KIT
                  or _RE_CAMPO_SECRETO.search(str(c.get("id", "")))
                  or _RE_CAMPO_SECRETO.search(str(c.get("etiqueta", "")))}
        if quitar and len(campos) > len(quitar):
            modelo["campos"] = [c for c in campos if c.get("id") not in quitar]
            for accion in acciones:
                if accion.get("modelo") == modelo.get("id") and isinstance(accion.get("campos"), list):
                    accion["campos"] = [c for c in accion["campos"] if c not in quitar]

    def campos_de(mid):
        return {c.get("id"): c for c in (por_modelo.get(mid, {}).get("campos") or [])
                if isinstance(c, dict)}

    def declarar(mid, campo):
        if mid in por_modelo and campo["id"] not in campos_de(mid):
            por_modelo[mid].setdefault("campos", []).append(campo)

    # 1b. El carrito sobre un modelo de líneas («CarritoItem»: referencia a producto +
    # cantidad) en vez del catálogo. El kit guarda las líneas del carrito: la acción
    # pasa al modelo de productos y el modelo de líneas, sin otro uso, se quita.
    quitados = set()
    for accion in acciones:
        if accion.get("tipo") != "carrito" or accion.get("modelo") not in por_modelo:
            continue
        mid = accion["modelo"]
        precio = accion.get("campo_precio")
        if (campos_de(mid).get(precio) or {}).get("tipo") == "numero":
            continue  # ya apunta al catálogo
        candidatos = {c.get("modelo") for c in campos_de(mid).values()
                      if c.get("tipo") == "referencia" and c.get("modelo") in por_modelo
                      and (campos_de(c.get("modelo")).get(precio) or {}).get("tipo") == "numero"}
        if len(candidatos) != 1:
            continue
        producto = candidatos.pop()
        accion["modelo"] = producto
        textos = [cid for cid, c in campos_de(producto).items()
                  if c.get("tipo", "texto") in ("texto", "area")]
        if accion.get("campo_titulo") not in textos and textos:
            accion["campo_titulo"] = textos[0]
        stock = campos_de(producto).get(accion.get("campo_stock"))
        if accion.get("campo_stock") is not None and (stock or {}).get("tipo") != "numero":
            accion.pop("campo_stock")
        solo_lineas = all(c.get("tipo") in ("referencia", "numero") for c in campos_de(mid).values())
        otro_uso = any(a is not accion and mid in (a.get("modelo"), a.get("modelo_lineas"))
                       for a in acciones)
        if solo_lineas and not otro_uso:
            quitados.add(mid)
    if quitados:
        modelos = [m for m in modelos if m.get("id") not in quitados]
        datos["modelos"] = modelos
        por_modelo = {m.get("id"): m for m in modelos}
        for modelo in modelos:
            modelo["campos"] = [c for c in (modelo.get("campos") or [])
                                if not (isinstance(c, dict) and c.get("tipo") == "referencia"
                                        and c.get("modelo") in quitados)]

        def usa_quitado(bloque):
            if not isinstance(bloque, dict):
                return False
            calculos = [bloque.get("calculo"), bloque.get("total_calculo")] + [
                i.get("calculo") for i in (bloque.get("indicadores") or []) if isinstance(i, dict)]
            return bloque.get("modelo") in quitados or any(
                isinstance(c, dict) and c.get("modelo") in quitados for c in calculos)

        for seccion in secciones:
            seccion["bloques"] = [b for b in (seccion.get("bloques") or []) if not usa_quitado(b)]

    # 2. Checkout: los campos derivados existen, tienen su tipo y son los únicos obligatorios.
    por_accion = {a.get("id"): a for a in acciones}
    for accion in acciones:
        if accion.get("tipo") != "checkout":
            continue
        pedido_id, lineas_id = accion.get("modelo"), accion.get("modelo_lineas")
        producto_id = (por_accion.get(accion.get("carrito")) or {}).get("modelo")
        if pedido_id in por_modelo:
            for clave, tipo in (("campo_total", "numero"), ("campo_fecha", "fecha")):
                campo = campos_de(pedido_id).get(accion.get(clave))
                if campo is not None and campo.get("tipo") != tipo:
                    campo["tipo"] = tipo
                    campo.pop("entero", None) if tipo == "fecha" else None
            derivados = {accion.get("campo_total"), accion.get("campo_fecha")}
            por_modelo[pedido_id]["campos"] = [
                c for c in por_modelo[pedido_id].get("campos", [])
                if not (c.get("tipo") == "referencia" and c.get("modelo") == lineas_id)]
            for campo in por_modelo[pedido_id]["campos"]:
                if campo.get("id") not in derivados:
                    campo["obligatorio"] = False
        if lineas_id in por_modelo:
            mapa = accion.get("campos_linea") if isinstance(accion.get("campos_linea"), dict) else {}
            existentes = campos_de(lineas_id)
            refs = {c.get("modelo"): cid for cid, c in existentes.items()
                    if c.get("tipo") == "referencia"}
            if producto_id and producto_id not in refs:
                declarar(lineas_id, {"id": "producto", "etiqueta": "Producto",
                                     "tipo": "referencia", "modelo": producto_id,
                                     "obligatorio": True})
            if pedido_id and pedido_id not in refs:
                nombre = mapa.get("pedido") if mapa.get("pedido") not in existentes else None
                declarar(lineas_id, {"id": _slug_id_app(nombre or "pedido") or "pedido",
                                     "etiqueta": "Pedido", "tipo": "referencia",
                                     "modelo": pedido_id, "obligatorio": True})
            if "subtotal" in mapa and mapa["subtotal"] not in existentes:
                declarar(lineas_id, {"id": _slug_id_app(str(mapa["subtotal"])) or "subtotal",
                                     "etiqueta": "Subtotal", "tipo": "numero",
                                     "obligatorio": True, "min": 0})
            cantidad = campos_de(lineas_id).get(mapa.get("cantidad"))
            if cantidad is not None and cantidad.get("tipo") == "numero":
                cantidad["entero"] = True
            # Lo obligatorio de una línea solo puede ser lo que el checkout deriva.
            derivables = {c for c in mapa.values() if isinstance(c, str)}
            derivables |= {cid for cid, c in campos_de(lineas_id).items()
                           if c.get("tipo") == "referencia"
                           or _clave_linea_checkout(cid) is not None}
            for cid, campo in campos_de(lineas_id).items():
                if cid not in derivables:
                    campo["obligatorio"] = False

    # 3. Bloques: alias, acciones disfrazadas de bloque y campos huérfanos.
    tipos_accion = {a.get("tipo") for a in acciones}
    ids_seccion = {s.get("id") for s in secciones}
    for seccion in secciones:
        bloques = []
        for bloque in (seccion.get("bloques") or []):
            if not isinstance(bloque, dict):
                bloques.append(bloque)
                continue
            tipo = _slug_id_app(str(bloque.get("tipo", "")))
            if bloque.get("tipo") in _BLOQUES_VALIDOS_APP:
                bloques.append(bloque)
                continue
            accion_tipo = _ALIAS_ACCION_BLOQUE.get(tipo)
            if accion_tipo:
                # La acción se dibuja en su pantalla; si apuntaba a una que no
                # existe, la del bloque es la que el modelo quería.
                for accion in acciones:
                    if (accion.get("tipo") == accion_tipo
                            and accion.get("pantalla") not in ids_seccion
                            and seccion.get("id")):
                        accion["pantalla"] = seccion["id"]
                continue
            if tipo in _ALIAS_BLOQUE_ACCESO and "acceso-local" in tipos_accion:
                continue
            if tipo in _ALIAS_BLOQUE_BOTON and bloque.get("accion") in por_accion:
                # Un botón que dispara una acción declarada: la acción ya dibuja
                # sus controles en su pantalla.
                accion = por_accion[bloque["accion"]]
                if accion.get("pantalla") not in ids_seccion and seccion.get("id"):
                    accion["pantalla"] = seccion["id"]
                continue
            texto = " ".join(str(bloque.get(k) or "").strip()
                             for k in ("titulo", "subtitulo", "texto") if bloque.get(k)).strip()
            if tipo in _ALIAS_BLOQUE_TEXTO:
                if texto:
                    bloques.append({"tipo": "texto", "origen": bloque.get("origen", "plan"),
                                    "texto": texto})
                continue
            if tipo in _ALIAS_BLOQUE_LISTA:
                if bloque.get("modelo") in por_modelo and bloque.get("campo_titulo"):
                    bloques.append({k: v for k, v in bloque.items() if k != "tipo"} | {"tipo": "lista"})
                continue
            bloques.append(bloque)  # desconocido: que lo señale el contrato
        seccion["bloques"] = bloques

        for bloque in seccion["bloques"]:
            if not isinstance(bloque, dict) or bloque.get("modelo") not in por_modelo:
                continue
            existentes = campos_de(bloque["modelo"])
            if isinstance(bloque.get("columnas"), list):
                columnas = [c for c in bloque["columnas"]
                            if not isinstance(c, dict) or c.get("id") in existentes]
                if columnas:
                    bloque["columnas"] = columnas
            for clave in ("campo_detalle", "campo_nota"):
                if bloque.get(clave) is not None and bloque[clave] not in existentes:
                    bloque.pop(clave)
            if isinstance(bloque.get("campos"), list):
                bloque["campos"] = [c for c in bloque["campos"] if c in existentes]

    # 3b. Un formulario sobre el modelo del acceso local («Registrarse / Iniciar
    # sesión») solo guardaría un registro sin contraseña ni sesión: acceso falso.
    # La acción `acceso-local` ya dibuja el registro y el inicio de sesión reales.
    modelos_acceso = {a.get("modelo") for a in acciones if a.get("tipo") == "acceso-local"}
    # Igual con un formulario del catálogo cuyo botón promete comprar («Agregar al
    # carrito»): crearía un producto nuevo. Lo hace la acción carrito.
    modelos_carrito = {a.get("modelo") for a in acciones if a.get("tipo") == "carrito"}
    for seccion in secciones:
        seccion["bloques"] = [
            b for b in seccion["bloques"]
            if not (isinstance(b, dict) and b.get("tipo") == "formulario"
                    and (b.get("modelo") in modelos_acceso
                         or (b.get("modelo") in modelos_carrito
                             and _RE_BOTON_COMPRA.search(str(b.get("boton_abrir") or "")))))]

    # 3c. Un panel3d va en la pantalla de su acción: si el modelo lo dejó en otra,
    # se lleva a la de la acción (o, si esa no existe, la acción viene al panel).
    por_seccion = {s.get("id"): s for s in secciones}
    for seccion in list(secciones):
        for bloque in list(seccion["bloques"]):
            if not (isinstance(bloque, dict) and bloque.get("tipo") == "panel3d"):
                continue
            accion = por_accion.get(bloque.get("accion"))
            if accion is None or accion.get("pantalla") == seccion.get("id"):
                continue
            destino = por_seccion.get(accion.get("pantalla"))
            if destino is not None:
                seccion["bloques"].remove(bloque)
                destino.setdefault("bloques", []).append(bloque)
            else:
                accion["pantalla"] = seccion.get("id")
    for seccion in secciones:
        if not seccion["bloques"]:
            # El contrato pide al menos un bloque por pantalla aunque su acción
            # (carrito, checkout…) ya la llene: queda su título como texto.
            seccion["bloques"] = [{"tipo": "texto", "origen": "plan",
                                   "texto": str(seccion.get("titulo") or "")}]

    # 4. Una acción en una pantalla inexistente con un único candidato por nombre.
    for accion in acciones:
        if accion.get("pantalla") in ids_seccion or not ids_seccion:
            continue
        nombre = _slug_id_app(str(accion.get("pantalla", "")))
        candidatas = [s.get("id") for s in secciones
                      if nombre and (nombre in _slug_id_app(str(s.get("id", "")))
                                     or nombre in _slug_id_app(str(s.get("titulo", ""))))]
        if len(candidatas) == 1:
            accion["pantalla"] = candidatas[0]
        elif not candidatas and nombre and len(secciones) < 8:
            # Ninguna se le parece: la pantalla que la acción nombra se declara, con
            # su título como texto; la acción dibuja el resto.
            titulo = nombre.replace("-", " ").capitalize()
            secciones.append({"id": nombre, "titulo": titulo,
                              "bloques": [{"tipo": "texto", "origen": "plan", "texto": titulo}]})
            datos["secciones"] = secciones
            ids_seccion.add(nombre)
            accion["pantalla"] = nombre
    return datos


#: Claves de acción o bloque que nombran un campo del modelo y qué hacer si no existe.
_CLAVES_CAMPO_APP = ("campo_titulo", "campo_detalle", "campo_nota", "campo_precio",
                     "campo_stock", "campo_usuario", "campo_fecha", "campo_hora",
                     "campo_columna", "eje_x")
_CLAVES_CAMPO_OPCIONALES = frozenset(("campo_detalle", "campo_nota", "campo_hora"))
#: Tipos de campo que los modelos inventan → su equivalente del catálogo.
_TIPO_CAMPO_EQUIVALENTE = {
    **dict.fromkeys(("entero", "integer", "int", "cantidad"), "entero"),
    **dict.fromkeys(("decimal", "float", "number", "numerico", "moneda", "precio",
                     "importe", "porcentaje"), "numero"),
    **dict.fromkeys(("booleano", "boolean", "bool", "si-no", "checkbox"), "booleano"),
    **dict.fromkeys(("string", "text", "cadena", "url", "enlace", "imagen", "image", "email",
                     "correo", "telefono", "hora", "color", "slug"), "texto"),
    **dict.fromkeys(("textarea", "texto-largo", "descripcion", "multilinea"), "area"),
    **dict.fromkeys(("date", "datetime", "fecha-hora"), "fecha"),
    **dict.fromkeys(("select", "enum", "opcion", "opciones", "lista"), "seleccion"),
}
_MONEDAS_SIMBOLO = {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY"}
_RE_PANTALLA_ACCESO = re.compile(r"acceso|cuenta|login|sesion|perfil|registro|usuario")


def _completar_kit_app(datos, plan=None):
    """Completa lo que el kit define y el modelo olvidó o nombró mal, sin inventar contenido.

    Los modelos pequeños (o el respaldo cuando el principal agota su cuota) escriben
    la etiqueta en vez del id («Buscar»), el tipo de acción en vez de su id
    («acceso-local») u omiten estructuras cuya forma fija el kit. Repararlo con
    reintentos del modelo fallaba una y otra vez (NovaTech, 30/11/2026):
    - Un campo referido por su etiqueta o por un id parecido pasa al id; un
      `campo_titulo` desconocido toma el primer campo de texto del modelo y un
      campo opcional desconocido se quita.
    - Una referencia a acción que es su tipo pasa al id de la única acción de ese tipo.
    - El checkout sin modelo de pedido o de líneas: se declaran con la forma del kit.
    - Lo que el plan pide y nadie declaró, si hay una sola forma honesta de hacerlo:
      acceso local (en la pantalla de su panel3d o de acceso), checkout (junto al
      carrito), búsqueda (sobre el catálogo) y un total o conteo calculado.
    """
    if not isinstance(datos, dict):
        return datos
    pedidas = capacidades_pedidas(plan) if plan else frozenset()
    modelos = [m for m in (datos.get("modelos") or []) if isinstance(m, dict)]
    datos["modelos"] = modelos
    acciones = [a for a in (datos.get("acciones") or []) if isinstance(a, dict)]
    datos["acciones"] = acciones
    secciones = [s for s in (datos.get("secciones") or []) if isinstance(s, dict)]
    por_modelo = {m.get("id"): m for m in modelos}

    def campos_de(mid):
        return [c for c in (por_modelo.get(mid, {}).get("campos") or [])
                if isinstance(c, dict) and isinstance(c.get("id"), str)]

    def textos_de(mid):
        return [c["id"] for c in campos_de(mid) if c.get("tipo", "texto") in ("texto", "area")]

    def declarar_modelo(mid, titulo, campos):
        if mid in por_modelo or len(modelos) >= 8:
            return mid in por_modelo
        modelo = {"id": mid, "titulo": titulo, "registros": [], "campos": campos}
        modelos.append(modelo)
        por_modelo[mid] = modelo
        return True

    def libre(base, usados):
        candidato, n = base, 2
        while candidato in usados:
            candidato, n = f"{base}-{n}", n + 1
        return candidato

    # 0. Tipos de campo fuera del catálogo con un equivalente sin ambigüedad.
    for modelo in modelos:
        for campo in campos_de(modelo.get("id")):
            tipo = _slug_id_app(str(campo.get("tipo") or "texto"))
            if tipo in TIPOS_CAMPO_APP:
                continue
            equivalente = _TIPO_CAMPO_EQUIVALENTE.get(tipo)
            if equivalente == "entero":
                campo.update(tipo="numero", entero=True)
            elif equivalente == "booleano":
                campo.update(tipo="seleccion", opciones=["Sí", "No"])
            elif equivalente:
                campo["tipo"] = equivalente
        for campo in campos_de(modelo.get("id")):
            opciones = campo.get("opciones")
            if campo.get("tipo") == "seleccion" and not (
                    isinstance(opciones, list) and len({str(o).strip() for o in opciones if
                                                        str(o).strip()}) >= 2):
                # Sin opciones que elegir no hay selección: queda como texto libre.
                campo["tipo"] = "texto"
                campo.pop("opciones", None)

    # 0a. Moneda: «usd», «$» o «€» al código ISO; sin código claro, formato número.
    for seccion in secciones:
        for bloque in seccion.get("bloques") or []:
            for indicador in (bloque.get("indicadores") or []) if isinstance(bloque, dict) else []:
                if not isinstance(indicador, dict) or indicador.get("formato") != "moneda":
                    continue
                moneda = str(indicador.get("moneda") or "").strip()
                moneda = _MONEDAS_SIMBOLO.get(moneda, moneda.upper())
                if re.fullmatch(r"[A-Z]{3}", moneda):
                    indicador["moneda"] = moneda
                else:
                    indicador["formato"] = "numero"
                    indicador.pop("moneda", None)

    # 0c. El plan pide servidor local: los datos y las cuentas viven en SQLite.
    if "servidor" in pedidas and modelos:
        datos["servidor"] = {"activo": True}

    # 0b. Si el plan pide seleccionar los objetos 3D, todos se pueden seleccionar.
    if "seleccion3d" in pedidas:
        for objeto in datos.get("objetos3d") or []:
            if isinstance(objeto, dict):
                objeto["seleccionable"] = True

    # 1. Campos nombrados por su etiqueta o con otra grafía.
    def resolver_campos(nodo):
        mid = nodo.get("modelo")
        if mid not in por_modelo:
            return
        campos = campos_de(mid)
        ids = {c["id"] for c in campos}
        por_nombre = {}
        for c in campos:
            for nombre in (c["id"], c.get("etiqueta")):
                if isinstance(nombre, str) and _slug_id_app(nombre):
                    por_nombre.setdefault(_slug_id_app(nombre), c["id"])
        tipo_de = {c["id"]: c.get("tipo", "texto") for c in campos}
        for clave, admitidos in (("campo_titulo", ("texto", "area")),
                                 ("campo_detalle", ("texto", "area", "fecha", "numero")),
                                 ("campo_nota", ("texto", "area", "fecha", "numero"))):
            # Existe pero no es del tipo que el bloque pinta («productoid» es una
            # referencia): el título pasa al primer texto; un detalle se quita.
            if nodo.get(clave) in tipo_de and tipo_de[nodo[clave]] not in admitidos:
                if clave == "campo_titulo" and textos_de(mid):
                    nodo[clave] = textos_de(mid)[0]
                elif clave != "campo_titulo":
                    nodo.pop(clave)
        for clave in _CLAVES_CAMPO_APP:
            valor = nodo.get(clave)
            if valor is None or valor in ids:
                continue
            resuelto = por_nombre.get(_slug_id_app(str(valor)))
            if resuelto:
                nodo[clave] = resuelto
            elif clave == "campo_titulo" and textos_de(mid):
                nodo[clave] = textos_de(mid)[0]
            elif clave in _CLAVES_CAMPO_OPCIONALES:
                nodo.pop(clave)
        if isinstance(nodo.get("campos"), list):
            nodo["campos"] = [por_nombre.get(_slug_id_app(str(c)), c) for c in nodo["campos"]]

    for accion in acciones:
        resolver_campos(accion)
    for seccion in secciones:
        for bloque in seccion.get("bloques") or []:
            if isinstance(bloque, dict):
                resolver_campos(bloque)

    # 2. Referencias a acciones por su tipo.
    def resolver_accion(valor, tipo_esperado=None):
        ids = {a.get("id") for a in acciones}
        if valor in ids:
            return valor
        tipo = _ALIAS_ACCION_BLOQUE.get(_slug_id_app(str(valor or "")), tipo_esperado)
        candidatas = [a for a in acciones if a.get("tipo") == tipo]
        return candidatas[0]["id"] if len(candidatas) == 1 else valor

    accesos = [a for a in acciones if a.get("tipo") == "acceso-local"]
    for seccion in secciones:
        for bloque in seccion.get("bloques") or []:
            if isinstance(bloque, dict) and bloque.get("tipo") == "panel3d":
                bloque["accion"] = resolver_accion(bloque.get("accion"), "acceso-local")
                if bloque["accion"] not in {a.get("id") for a in accesos}:
                    # Un panel3d solo integra un acceso local («agregar-carrito» no vale).
                    bloque["accion"] = accesos[0]["id"] if len(accesos) == 1 else None
    for accion in acciones:
        if accion.get("tipo") == "checkout":
            accion["carrito"] = resolver_accion(accion.get("carrito"), "carrito")

    ids_seccion = [s.get("id") for s in secciones if s.get("id")]
    tipos = {a.get("tipo") for a in acciones}

    # 3a. Un acceso local sobre un modelo de usuarios que nadie declaró: se declara.
    for accion in acciones:
        if accion.get("tipo") != "acceso-local" or accion.get("modelo") in por_modelo:
            continue
        mid = _slug_id_app(str(accion.get("modelo") or "")) or "usuario"
        campo = _slug_id_app(str(accion.get("campo_usuario") or "")) or "usuario"
        if declarar_modelo(mid, "Usuarios", [{"id": campo, "etiqueta": "Usuario",
                                              "tipo": "texto", "obligatorio": True}]):
            accion.update(modelo=mid, campo_usuario=campo,
                          campos=[c for c in (accion.get("campos") or [campo])
                                  if c in {x["id"] for x in campos_de(mid)}] or [campo])

    # 3. Acceso local: el panel3d que lo integra, o el plan que lo pide.
    paneles_huerfanos = [(s, b) for s in secciones for b in (s.get("bloques") or [])
                         if isinstance(b, dict) and b.get("tipo") == "panel3d"
                         and b.get("accion") not in {a.get("id") for a in acciones}]
    if "acceso-local" not in tipos and (paneles_huerfanos or {"acceso-local", "admin"} & pedidas):
        pantalla = (paneles_huerfanos[0][0].get("id") if paneles_huerfanos else next(
            (s.get("id") for s in secciones
             if _RE_PANTALLA_ACCESO.search(_slug_id_app(f"{s.get('id', '')} {s.get('titulo', '')}"))),
            None))
        usuarios = next((mid for mid in por_modelo if _RE_PANTALLA_ACCESO.search(str(mid))), None)
        if usuarios is None and declarar_modelo(
                "usuario", "Usuarios", [{"id": "usuario", "etiqueta": "Usuario",
                                         "tipo": "texto", "obligatorio": True}]):
            usuarios = "usuario"
        campo_usuario = next((c["id"] for c in campos_de(usuarios) if c.get("tipo", "texto") == "texto"),
                             None) if usuarios else None
        if pantalla and campo_usuario:
            aid = libre("acceso-local", {a.get("id") for a in acciones})
            acciones.append({"id": aid, "tipo": "acceso-local", "pantalla": pantalla,
                             "modelo": usuarios, "campo_usuario": campo_usuario,
                             "campos": [campo_usuario]})
            for seccion, bloque in paneles_huerfanos:
                bloque["accion"] = aid
    # El panel3d vive en la pantalla de su acción de acceso.
    pantalla_de = {a.get("id"): a.get("pantalla") for a in acciones}
    por_seccion = {s.get("id"): s for s in secciones}
    for seccion in list(secciones):
        for bloque in list(seccion.get("bloques") or []):
            if not (isinstance(bloque, dict) and bloque.get("tipo") == "panel3d"):
                continue
            destino = por_seccion.get(pantalla_de.get(bloque.get("accion")))
            if destino is not None and destino is not seccion and len(destino.get("bloques") or []) < 6:
                seccion["bloques"].remove(bloque)
                destino.setdefault("bloques", []).append(bloque)
                if not seccion["bloques"]:
                    seccion["bloques"] = [{"tipo": "texto", "origen": "plan",
                                           "texto": str(seccion.get("titulo") or "")}]

    # 4. Checkout: sus modelos con la forma del kit; si el plan lo pide, junto al carrito.
    carritos = [a for a in acciones if a.get("tipo") == "carrito" and a.get("modelo") in por_modelo]
    # Si hay una pantalla del carrito, el carrito (y su checkout) se dibuja ahí, no en
    # el catálogo (NovaTech en vivo, 30/11/2026: «Carrito» mostraba solo el botón de pedir).
    pantalla_carrito = next((s.get("id") for s in secciones if re.search(
        r"carrito|cesta", _slug_id_app(f"{s.get('id', '')} {s.get('titulo', '')}"))), None)
    if pantalla_carrito and len(carritos) == 1:
        carritos[0]["pantalla"] = pantalla_carrito
        for accion in acciones:
            if accion.get("tipo") == "checkout":
                accion["pantalla"] = pantalla_carrito
    if "checkout" in pedidas and "checkout" not in tipos and len(carritos) == 1:
        acciones.append({"id": libre("checkout", {a.get("id") for a in acciones}),
                         "tipo": "checkout", "pantalla": carritos[0].get("pantalla"),
                         "carrito": carritos[0]["id"], "modelo": "pedido",
                         "modelo_lineas": "linea-pedido", "campo_total": "total",
                         "campo_fecha": "fecha",
                         "campos_linea": {"producto": "producto", "pedido": "pedido",
                                          "cantidad": "cantidad", "precio": "precio",
                                          "subtotal": "subtotal"}})
    por_accion = {a.get("id"): a for a in acciones}
    for accion in acciones:
        if accion.get("tipo") != "checkout":
            continue
        carrito = por_accion.get(accion.get("carrito")) or {}
        pedido = _slug_id_app(str(accion.get("modelo") or "")) or "pedido"
        lineas = _slug_id_app(str(accion.get("modelo_lineas") or "")) or "linea-pedido"
        accion["modelo"], accion["modelo_lineas"] = pedido, lineas
        total = _slug_id_app(str(accion.get("campo_total") or "")) or "total"
        fecha = _slug_id_app(str(accion.get("campo_fecha") or "")) or "fecha"
        accion["campo_total"], accion["campo_fecha"] = total, fecha
        declarar_modelo(pedido, "Pedidos", [
            {"id": total, "etiqueta": "Total", "tipo": "numero", "obligatorio": True, "min": 0},
            {"id": fecha, "etiqueta": "Fecha", "tipo": "fecha", "obligatorio": True}])
        mapa = accion.get("campos_linea") if isinstance(accion.get("campos_linea"), dict) else {}
        nombres = {clave: _slug_id_app(str(mapa.get(clave) or clave)) or clave
                   for clave in ("producto", "pedido", "cantidad", "precio", "subtotal")}
        if lineas not in por_modelo and carrito.get("modelo") in por_modelo:
            declarar_modelo(lineas, "Líneas del pedido", [
                {"id": nombres["producto"], "etiqueta": "Producto", "tipo": "referencia",
                 "modelo": carrito["modelo"], "obligatorio": True},
                {"id": nombres["pedido"], "etiqueta": "Pedido", "tipo": "referencia",
                 "modelo": pedido, "obligatorio": True},
                {"id": nombres["cantidad"], "etiqueta": "Cantidad", "tipo": "numero",
                 "entero": True, "obligatorio": True, "min": 1},
                {"id": nombres["precio"], "etiqueta": "Precio", "tipo": "numero",
                 "obligatorio": True, "min": 0},
                {"id": nombres["subtotal"], "etiqueta": "Subtotal", "tipo": "numero",
                 "obligatorio": True, "min": 0}])
            accion["campos_linea"] = nombres

    # 4b. Editar y eliminar: el crud existente los permite; sin crud, uno sobre el
    # catálogo (el modelo del carrito o el único con texto), donde ya se muestra.
    pide_gestion = {"editar", "eliminar"} & pedidas
    if pide_gestion:
        cruds = [a for a in acciones if a.get("tipo") == "crud" and a.get("modelo") in por_modelo]
        if not cruds:
            catalogo = carritos[0].get("modelo") if len(carritos) == 1 else None
            if catalogo is None:
                ajenos = {a.get("modelo") for a in acciones} | {
                    a.get("modelo_lineas") for a in acciones}
                con_texto = [m for m in por_modelo if textos_de(m) and m not in ajenos]
                catalogo = con_texto[0] if len(con_texto) == 1 else None
            pantalla = next((s.get("id") for s in secciones for b in (s.get("bloques") or [])
                             if isinstance(b, dict) and b.get("modelo") == catalogo), None)
            if catalogo and pantalla and textos_de(catalogo):
                cruds = [{"id": libre("gestionar", {a.get("id") for a in acciones}),
                          "tipo": "crud", "pantalla": pantalla, "modelo": catalogo,
                          "campo_titulo": textos_de(catalogo)[0],
                          "campos": [c["id"] for c in campos_de(catalogo)][:8]}]
                acciones.extend(cruds)
        for crud in cruds[:1]:
            if "editar" in pide_gestion and not any(c.get("permitir_editar") is True for c in cruds):
                crud["permitir_editar"] = True
            if "eliminar" in pide_gestion and not any(c.get("permitir_eliminar") is True
                                                      for c in cruds):
                crud["permitir_eliminar"] = True

    # 4c. Con servidor y cuentas: el checkout lleva estado y cliente (cada cuenta ve sus
    # pedidos) y, si el plan habla de administración, la primera cuenta administra el
    # catálogo. Es la forma del kit; el modelo no tiene que escribirla.
    servidor = datos.get("servidor") if isinstance(datos.get("servidor"), dict) else {}
    con_cuentas = any(a.get("tipo") == "acceso-local" for a in acciones)
    if servidor.get("activo") and con_cuentas:
        for accion in acciones:
            if accion.get("tipo") != "checkout" or accion.get("modelo") not in por_modelo:
                continue
            pedido = por_modelo[accion["modelo"]]
            existentes = {c["id"]: c for c in campos_de(pedido["id"])}
            estado = existentes.get("estado")
            if estado is None:
                pedido.setdefault("campos", []).append(
                    {"id": "estado", "etiqueta": "Estado", "tipo": "seleccion", "obligatorio": True,
                     "opciones": list(ESTADOS_PEDIDO_APP)})
            else:
                estado.update(tipo="seleccion", obligatorio=True, opciones=list(ESTADOS_PEDIDO_APP))
            if "cliente" not in existentes:
                pedido["campos"].append({"id": "cliente", "etiqueta": "Cliente", "tipo": "texto",
                                         "obligatorio": True})
            else:
                existentes["cliente"].update(tipo="texto", obligatorio=True)
            accion.update(estados=True, campo_estado="estado", campo_cliente="cliente")
        if "admin" in pedidas:
            servidor["admin"] = "primer_usuario"
            catalogos = {a.get("modelo") for a in acciones if a.get("tipo") == "carrito"}
            usuarios = {a.get("modelo") for a in acciones if a.get("tipo") == "acceso-local"}
            for accion in acciones:
                if accion.get("tipo") == "crud" and accion.get("modelo") not in usuarios and (
                        not catalogos or accion.get("modelo") in catalogos):
                    accion["solo_admin"] = True

    # 5. Búsqueda sobre el catálogo (el modelo del carrito, o el único con texto).
    tipos = {a.get("tipo") for a in acciones}
    if "busqueda" in pedidas and "busqueda" not in tipos:
        catalogo = carritos[0] if len(carritos) == 1 else None
        mid = catalogo.get("modelo") if catalogo else None
        if mid is None:
            con_texto = [m for m in por_modelo if textos_de(m)]
            mid = con_texto[0] if len(con_texto) == 1 else None
        pantalla = next((b_s.get("id") for b_s in secciones for b in (b_s.get("bloques") or [])
                         if isinstance(b, dict) and b.get("modelo") == mid), None)
        pantalla = pantalla or (catalogo or {}).get("pantalla")
        if mid and pantalla and textos_de(mid):
            acciones.append({"id": libre("busqueda", {a.get("id") for a in acciones}),
                             "tipo": "busqueda", "pantalla": pantalla, "modelo": mid,
                             "campos": textos_de(mid)[:3], "campo_titulo": textos_de(mid)[0]})

    # 5b. Textos vacíos fuera (o el título, si son lo único) y un solo panel3d por
    # acción y por objeto: el kit integra cada acceso una vez.
    vistos = set()
    for seccion in secciones:
        bloques = []
        for bloque in seccion.get("bloques") or []:
            if isinstance(bloque, dict) and bloque.get("tipo") == "texto" and not str(
                    bloque.get("texto") or "").strip():
                continue
            if isinstance(bloque, dict) and bloque.get("tipo") == "panel3d":
                claves = {("accion", bloque.get("accion")), ("objeto", bloque.get("objeto"))}
                if claves & vistos:
                    continue
                vistos |= claves
            bloques.append(bloque)
        seccion["bloques"] = bloques or [{"tipo": "texto", "origen": "plan",
                                          "texto": str(seccion.get("titulo") or "")}]

    # 6. Un total o un conteo calculado si el plan lo pide y ningún bloque calcula.
    def calcula(b):
        return isinstance(b, dict) and ("calculo" in b or "total_calculo" in b or any(
            isinstance(i, dict) and "calculo" in i for i in (b.get("indicadores") or [])))

    if "calculo" in pedidas and not any(calcula(b) for s in secciones
                                        for b in (s.get("bloques") or [])):
        checkout = next((a for a in acciones if a.get("tipo") == "checkout"
                         and a.get("modelo") in por_modelo), None)
        if checkout:
            mid, pantalla = checkout["modelo"], checkout.get("pantalla")
            indicadores = [
                {"etiqueta": "Total en pedidos", "formato": "numero",
                 "calculo": {"operacion": "suma", "modelo": mid, "campo": checkout["campo_total"]}},
                {"etiqueta": "Pedidos", "formato": "numero",
                 "calculo": {"operacion": "conteo", "modelo": mid}}]
        else:
            mid = next(iter(por_modelo), None)
            pantalla = next((s.get("id") for s in secciones for b in (s.get("bloques") or [])
                             if isinstance(b, dict) and b.get("modelo") == mid), None)
            numericos = [c["id"] for c in campos_de(mid) if c.get("tipo") == "numero"]
            indicadores = [{"etiqueta": "Registros", "formato": "numero",
                            "calculo": {"operacion": "conteo", "modelo": mid}}]
            if numericos:
                indicadores.insert(0, {"etiqueta": "Total", "formato": "numero",
                                       "calculo": {"operacion": "suma", "modelo": mid,
                                                   "campo": numericos[0]}})
        destino = next((s for s in secciones if s.get("id") == pantalla), None)
        if mid and destino is not None and len(destino.get("bloques") or []) < 6:
            destino.setdefault("bloques", []).insert(0, {"tipo": "estadisticas",
                                                         "indicadores": indicadores})
    return datos


def _normalizar_checkout_app(datos):
    """Rehace «campos_linea» del checkout cuando su forma es la única falla.

    El contrato pide {producto, pedido, cantidad, precio, subtotal?} → id de campo
    del modelo de líneas. Los modelos escriben una lista, claves como
    «precio_unitario» o se dejan una que se deduce sin duda del modelo de líneas
    (la única referencia al modelo del carrito es «producto»). Solo se reescribe
    si el resultado queda completo; si no, el contrato lo sigue señalando.
    """
    if not isinstance(datos, dict):
        return datos
    modelos = {m.get("id"): m for m in (datos.get("modelos") or []) if isinstance(m, dict)}
    acciones = [a for a in (datos.get("acciones") or []) if isinstance(a, dict)]
    por_id = {a.get("id"): a for a in acciones}
    for accion in acciones:
        if accion.get("tipo") != "checkout":
            continue
        lineas = modelos.get(accion.get("modelo_lineas"))
        if not lineas:
            continue
        campos = [c for c in (lineas.get("campos") or [])
                  if isinstance(c, dict) and isinstance(c.get("id"), str)]
        ids = {c["id"] for c in campos}
        crudo = accion.get("campos_linea")
        mapa = {}
        if isinstance(crudo, dict):
            for clave, valor in crudo.items():
                destino = _clave_linea_checkout(clave)
                if destino and isinstance(valor, str):
                    mapa.setdefault(destino, _slug_id_app(valor))
        elif isinstance(crudo, list):
            for valor in crudo:
                destino = _clave_linea_checkout(valor)
                if destino:
                    mapa.setdefault(destino, _slug_id_app(valor))
        mapa = {clave: valor for clave, valor in mapa.items() if valor in ids}

        def unico(condicion):
            libres = [c["id"] for c in campos
                      if condicion(c) and c["id"] not in mapa.values()]
            return libres[0] if len(libres) == 1 else None

        modelo_carrito = (por_id.get(accion.get("carrito")) or {}).get("modelo")
        for clave in ("producto", "pedido", "cantidad", "precio", "subtotal"):
            if clave in mapa:
                continue
            valor = unico(lambda c, k=clave: _clave_linea_checkout(c["id"]) == k)
            if valor is None and clave == "producto":
                valor = unico(lambda c: c.get("tipo") == "referencia"
                              and c.get("modelo") == modelo_carrito)
            if valor is None and clave == "pedido":
                valor = unico(lambda c: c.get("tipo") == "referencia"
                              and c.get("modelo") == accion.get("modelo"))
            if valor is None and clave == "cantidad":
                valor = unico(lambda c: c.get("tipo") == "numero" and c.get("entero"))
            if valor is not None:
                mapa[clave] = valor
        if {"producto", "pedido", "cantidad", "precio"}.issubset(mapa):
            accion["campos_linea"] = mapa
    return datos


def _normalizar_consulta(texto):
    t = re.sub(r"[^\w\s-]", " ", str(texto or "").lower())
    return re.sub(r"\s+", " ", t).strip()[:100]


class BuscadorImagenes:
    """Busca fotos reales con licencia libre y las descarga al proyecto.

    Orden: Pexels (si hay PEXELS_API_KEY) -> Pixabay (si hay
    PIXABAY_API_KEY) -> Openverse -> Wikimedia Commons (sin clave). Si todo falla devuelve
    None y quien llama pone un SVG de respaldo.

    - Descarga SIEMPRE a disco (la página funciona con doble clic y sin
      depender de URLs externas; Pixabay prohíbe el hotlinking).
    - Cachea las búsquedas 24 h (requisito de Pixabay; ahorra el cupo de
      Pexels: 200 peticiones/hora).
    - Un proveedor que responde 401/403/429 se apaga durante el proyecto.
    - Nunca repite la misma foto dentro de un proyecto.
    """

    UA = "DARK-Especialista/1.0 (uso local; fotos para paginas web)"
    TTL_CACHE = 24 * 3600
    MAX_BYTES = 6 * 1024 * 1024
    MAX_DESCARGAS_POR_CONSULTA = 4
    FALLOS_PARA_APAGAR = 3

    def __init__(self, session=None, cache_dir=None,
                 pexels_key=None, pixabay_key=None):
        self._http = session or requests.Session()
        self._pexels = (pexels_key if pexels_key is not None
                        else os.environ.get("PEXELS_API_KEY", "")).strip()
        self._pixabay = (pixabay_key if pixabay_key is not None
                         else os.environ.get("PIXABAY_API_KEY", "")).strip()
        self._cache_dir = cache_dir or os.path.join(
            os.path.expanduser("~"), ".dark_cache", "imagenes")
        self._cache = None
        self.reiniciar()

    def reiniciar(self):
        """Estado por proyecto: créditos, fotos usadas y proveedores apagados."""
        self.creditos = []
        self.stats = {"reales": 0, "respaldo": 0}
        self._usadas = set()
        self._apagados = {}
        self._fallos = {}
        self._errores = {}

    # ---- diagnóstico ------------------------------------------------

    @property
    def tiene_claves(self):
        return bool(self._pexels or self._pixabay)

    def problemas(self):
        """Qué falló en este proyecto: proveedores apagados y últimos errores."""
        salida = dict(self._errores)
        salida.update(self._apagados)
        return salida

    def informe(self):
        """Resumen serializable para guardar junto al proyecto."""
        return {"reales": self.stats["reales"], "respaldo": self.stats["respaldo"],
                "claves": {"pexels": bool(self._pexels), "pixabay": bool(self._pixabay)},
                "problemas": self.problemas()}

    def _firma(self):
        return ("p" if self._pexels else "") + ("x" if self._pixabay else "")

    # ---- caché de búsquedas -----------------------------------------

    def _cargar_cache(self):
        if self._cache is None:
            try:
                with open(os.path.join(self._cache_dir, "busquedas.json"),
                          "r", encoding="utf-8") as f:
                    datos = json.load(f)
                self._cache = datos if isinstance(datos, dict) else {}
            except (OSError, ValueError):
                self._cache = {}
        return self._cache

    def _guardar_cache(self):
        ahora = time.time()
        cache = self._cargar_cache()
        for clave in [k for k, v in cache.items()
                      if ahora - v.get("ts", 0) > self.TTL_CACHE]:
            del cache[clave]
        temporal = None
        try:
            os.makedirs(self._cache_dir, exist_ok=True)
            fd, temporal = tempfile.mkstemp(prefix=".tmp_", dir=self._cache_dir)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False)
            os.replace(temporal, os.path.join(self._cache_dir, "busquedas.json"))
            temporal = None
        except OSError:
            pass
        finally:
            if temporal and os.path.exists(temporal):
                try:
                    os.remove(temporal)
                except OSError:
                    pass

    # ---- proveedores -------------------------------------------------

    def _apagar(self, nombre, motivo):
        if nombre not in self._apagados:
            print(f"[Imágenes] {nombre} desactivado en este proyecto: {motivo}")
        self._apagados[nombre] = motivo

    def _fallo(self, nombre, motivo):
        self._fallos[nombre] = self._fallos.get(nombre, 0) + 1
        if self._fallos[nombre] >= self.FALLOS_PARA_APAGAR:
            self._apagar(nombre, motivo)

    def _get_json(self, nombre, url, params, headers):
        try:
            r = self._http.get(url, params=params, headers=headers, timeout=10)
        except Exception as error:
            self._errores[nombre] = f"red: {error}"
            self._fallo(nombre, f"red: {error}")
            return None
        codigo = getattr(r, "status_code", 0)
        if codigo != 200:
            self._errores[nombre] = f"HTTP {codigo}"
        if codigo in (401, 403):
            self._apagar(nombre, f"HTTP {codigo} (clave inválida o acceso denegado)")
            return None
        if codigo == 429:
            self._apagar(nombre, "límite de peticiones (HTTP 429)")
            return None
        if codigo != 200:
            self._fallo(nombre, f"HTTP {codigo}")
            return None
        try:
            datos = r.json()
        except ValueError:
            self._errores[nombre] = "respuesta no es JSON"
            self._fallo(nombre, "respuesta no es JSON")
            return None
        self._fallos[nombre] = 0
        self._errores.pop(nombre, None)
        return datos

    def _buscar_pexels(self, q, orientacion, grande):
        datos = self._get_json(
            "Pexels", "https://api.pexels.com/v1/search",
            {"query": q, "per_page": 15, "orientation": orientacion},
            {"Authorization": self._pexels, "User-Agent": self.UA})
        salida = []
        for f in (datos or {}).get("photos", []) or []:
            src = f.get("src") or {}
            url = ((src.get("large2x") if grande else src.get("large"))
                   or src.get("large") or src.get("medium") or src.get("original"))
            if url and f.get("id") is not None:
                salida.append({
                    "id": f"pexels:{f['id']}", "urls": [url],
                    "autor": f.get("photographer") or "", "pagina": f.get("url") or "",
                    "proveedor": "Pexels", "licencia": ""})
        return salida

    def _buscar_pixabay(self, q, orientacion, grande):
        orient = {"landscape": "horizontal", "portrait": "vertical"}.get(
            orientacion, "all")
        datos = self._get_json(
            "Pixabay", "https://pixabay.com/api/",
            {"key": self._pixabay, "q": q[:100], "image_type": "photo",
             "per_page": 20, "safesearch": "true", "orientation": orient},
            {"User-Agent": self.UA})
        salida = []
        for h in (datos or {}).get("hits", []) or []:
            url = (h.get("largeImageURL") if grande else h.get("webformatURL")) \
                or h.get("webformatURL") or h.get("largeImageURL")
            if url and h.get("id") is not None:
                salida.append({
                    "id": f"pixabay:{h['id']}", "urls": [url],
                    "autor": h.get("user") or "", "pagina": h.get("pageURL") or "",
                    "proveedor": "Pixabay", "licencia": ""})
        return salida

    def _buscar_openverse(self, q, orientacion, grande):
        aspecto = {"landscape": "wide", "portrait": "tall"}.get(orientacion, "square")
        datos = self._get_json(
            "Openverse", "https://api.openverse.org/v1/images/",
            {"q": q, "page_size": 20, "license_type": "commercial",
             "aspect_ratio": aspecto, "mature": "false"},
            {"User-Agent": self.UA})
        salida = []
        for h in (datos or {}).get("results", []) or []:
            urls = [u for u in (h.get("url"), h.get("thumbnail")) if u]
            if urls and h.get("id"):
                lic = " ".join(x for x in (
                    str(h.get("license") or "").upper(),
                    str(h.get("license_version") or "")) if x)
                salida.append({
                    "id": f"openverse:{h['id']}", "urls": urls,
                    "autor": h.get("creator") or "",
                    "pagina": h.get("foreign_landing_url") or "",
                    "proveedor": "Openverse", "licencia": lic})
        return salida

    _PALABRAS_GENERICAS = {
        "product", "products", "photo", "image", "picture", "bottle", "tube",
        "natural", "with", "and", "for", "the", "set", "makeup", "cosmetic",
        "cosmetics", "beauty", "close", "white", "background", "stock"}

    @classmethod
    def _titulo_relacionado(cls, titulo, consulta):
        """Commons busca en toda la descripción y devuelve ruido: exige que el
        título del archivo contenga alguna palabra concreta de la búsqueda."""
        def raiz(w):
            return w[:-1] if w.endswith("s") and len(w) > 4 else w
        palabras = {raiz(w) for w in re.findall(r"[a-z]{4,}", consulta.lower())
                    if w not in cls._PALABRAS_GENERICAS}
        if not palabras:
            return True
        t = titulo.lower()
        return any(w in t for w in palabras)

    def _buscar_commons(self, q, orientacion, grande):
        """Wikimedia Commons: sin clave. Solo fotos jpg/png/webp libres."""
        datos = self._get_json(
            "Commons", "https://commons.wikimedia.org/w/api.php",
            {"action": "query", "format": "json", "generator": "search",
             "gsrsearch": f"{q} filetype:bitmap", "gsrnamespace": 6,
             "gsrlimit": 20, "prop": "imageinfo",
             "iiprop": "url|mime|extmetadata",
             "iiurlwidth": 1400 if grande else 800},
            {"User-Agent": self.UA})
        paginas = ((datos or {}).get("query") or {}).get("pages") or {}
        salida = []
        for pagina in sorted(paginas.values(), key=lambda x: x.get("index", 0)):
            info = (pagina.get("imageinfo") or [{}])[0]
            if info.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
                continue
            meta = info.get("extmetadata") or {}

            def campo(nombre):
                return re.sub(r"<[^>]+>", "", str(
                    (meta.get(nombre) or {}).get("value") or "")).strip()
            if campo("NonFree").lower() in ("true", "1", "yes"):
                continue
            url = info.get("thumburl") or info.get("url")
            if not url:
                continue
            titulo = re.sub(r"^file:", "", str(pagina.get("title") or ""),
                            flags=re.IGNORECASE)
            if not self._titulo_relacionado(titulo, q):
                continue
            salida.append({
                "id": f"commons:{pagina.get('pageid')}", "urls": [url],
                "autor": campo("Artist")[:80],
                "pagina": info.get("descriptionurl") or "",
                "proveedor": "Wikimedia Commons",
                "licencia": campo("LicenseShortName")[:30]})
        return salida

    def _proveedores(self):
        lista = []
        if self._pexels:
            lista.append(("Pexels", self._buscar_pexels))
        if self._pixabay:
            lista.append(("Pixabay", self._buscar_pixabay))
        lista.append(("Openverse", self._buscar_openverse))
        lista.append(("Commons", self._buscar_commons))
        return lista

    def _candidatos(self, consulta, orientacion, grande):
        clave = hashlib.sha1(
            f"{consulta}|{orientacion}|{int(grande)}|{self._firma()}".encode("utf-8")
        ).hexdigest()
        cache = self._cargar_cache()
        entrada = cache.get(clave)
        if (entrada and entrada.get("c")
                and time.time() - entrada.get("ts", 0) < self.TTL_CACHE):
            return entrada["c"]
        for nombre, buscar in self._proveedores():
            if nombre in self._apagados:
                continue
            candidatos = buscar(consulta, orientacion, grande)
            if candidatos:
                cache[clave] = {"ts": time.time(), "c": candidatos}
                self._guardar_cache()
                return candidatos
        return []

    # ---- descarga ------------------------------------------------------

    @staticmethod
    def _extension_por_firma(cabecera):
        if cabecera.startswith(b"\xff\xd8\xff"):
            return "jpg"
        if cabecera.startswith(b"\x89PNG\r\n\x1a\n"):
            return "png"
        if cabecera.startswith(b"GIF8"):
            return "gif"
        if cabecera[:4] == b"RIFF" and cabecera[8:12] == b"WEBP":
            return "webp"
        return None

    def _descargar(self, url, destino_base):
        """Descarga `url`; valida que sea una imagen real. Ruta o None."""
        respuesta = None
        temporal = None
        try:
            respuesta = self._http.get(
                url, headers={"User-Agent": self.UA, "Accept": "image/*"},
                timeout=15, stream=True)
            if getattr(respuesta, "status_code", 0) != 200:
                self._errores["descarga"] = f"HTTP {respuesta.status_code} en {url[:70]}"
                return None
            tipo = (respuesta.headers.get("Content-Type") or "").lower()
            if not tipo.startswith("image/"):
                self._errores["descarga"] = f"no es imagen ({tipo or 'sin tipo'}) en {url[:70]}"
                return None
            datos = bytearray()
            for trozo in respuesta.iter_content(65536):
                datos.extend(trozo)
                if len(datos) > self.MAX_BYTES:
                    return None
            ext = self._extension_por_firma(bytes(datos[:16]))
            if not ext or len(datos) < 2048:
                self._errores["descarga"] = f"archivo no válido en {url[:70]}"
                return None
            carpeta = os.path.dirname(destino_base) or "."
            os.makedirs(carpeta, exist_ok=True)
            fd, temporal = tempfile.mkstemp(prefix=".dark_tmp_", dir=carpeta)
            with os.fdopen(fd, "wb") as salida:
                salida.write(bytes(datos))
            ruta = f"{destino_base}.{ext}"
            os.replace(temporal, ruta)
            temporal = None
            return ruta
        except Exception as error:
            self._errores["descarga"] = f"{error}"[:100]
            print(f"[Imágenes] descarga fallida: {error}")
            return None
        finally:
            if respuesta is not None:
                try:
                    respuesta.close()
                except Exception:
                    pass
            if temporal and os.path.exists(temporal):
                try:
                    os.remove(temporal)
                except OSError:
                    pass

    def _anotar_credito(self, cand):
        partes = [f"Foto de {cand['autor']}" if cand.get("autor") else "Foto",
                  f"en {cand['proveedor']}"]
        if cand.get("licencia"):
            partes.append(f"({cand['licencia']})")
        credito = {"texto": " ".join(partes), "url": cand.get("pagina") or ""}
        if credito not in self.creditos:
            self.creditos.append(credito)

    # ---- API pública ----------------------------------------------------

    def obtener(self, consulta, destino_base, orientacion="landscape",
                grande=False, consulta_respaldo=""):
        """Busca y descarga una foto. Devuelve la ruta absoluta o None."""
        variantes = []
        for q in (consulta, " ".join(str(consulta).split()[:2]), consulta_respaldo):
            q = _normalizar_consulta(q)
            if q and q not in variantes:
                variantes.append(q)
        for q in variantes:
            intentos = 0
            for cand in self._candidatos(q, orientacion, grande):
                if cand["id"] in self._usadas:
                    continue
                if intentos >= self.MAX_DESCARGAS_POR_CONSULTA:
                    break
                intentos += 1
                self._usadas.add(cand["id"])
                ruta = None
                for url in cand.get("urls", []):
                    ruta = self._descargar(url, destino_base)
                    if ruta:
                        break
                if ruta:
                    self._anotar_credito(cand)
                    self.stats["reales"] += 1
                    return ruta
        return None

    def respaldo_svg(self, destino_base, texto, color="#64748b"):
        """SVG local con la inicial: así nunca queda una imagen rota."""
        color = _hex_valido(color, "#64748b")
        oscuro = _oscurecer(color)
        crudo = re.sub(r"\s+", " ", str(texto or "")).strip()
        etiqueta = html_lib.escape(crudo[:60], quote=True)
        inicial = html_lib.escape((crudo or "?")[0].upper())
        # Texto en hasta 2 líneas de ~26 caracteres para que no se corte
        lineas, actual = [], ""
        for palabra in crudo.split():
            if actual and len(actual) + 1 + len(palabra) > 26:
                lineas.append(actual)
                actual = palabra
            else:
                actual = f"{actual} {palabra}".strip()
        if actual:
            lineas.append(actual)
        lineas = lineas[:2]
        if len(lineas) == 2 and len(crudo) > len(" ".join(lineas)):
            lineas[1] = lineas[1][:24].rstrip() + "…"
        textos = "".join(
            '<text x="400" y="%d" font-family="Segoe UI, Arial, sans-serif" '
            'font-size="38" fill="#fff" fill-opacity=".92" '
            'text-anchor="middle">%s</text>' % (450 + 50 * i, html_lib.escape(l))
            for i, l in enumerate(lineas))
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600" '
            f'role="img" aria-label="{etiqueta}">'
            '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="{color}"/>'
            f'<stop offset="1" stop-color="{oscuro}"/></linearGradient></defs>'
            '<rect width="800" height="600" fill="url(#g)"/>'
            '<text x="400" y="330" font-family="Segoe UI, Arial, sans-serif" '
            'font-size="220" font-weight="700" fill="#fff" fill-opacity=".85" '
            f'text-anchor="middle">{inicial}</text>'
            + textos + '</svg>')
        ruta = f"{destino_base}.svg"
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(svg)
        self.stats["respaldo"] += 1
        return ruta


# =====================================================================
# PLANTILLAS DEL CATÁLOGO (HTML/CSS/JS fijos; el LLM solo aporta datos)
# Tokens __ASI__ se sustituyen con str.replace (no hay llaves que escapar).
# =====================================================================

# Rótulos fijos de la plantilla. Cada uno lleva su contorno (etiqueta o comillas) para no tocar otra cosa.
_ROTULOS_CATALOGO = (
    ('class="orden">', 'Ordenar', 'Sort', 'ترتیب', ''),
    (' ', 'Todos los derechos reservados.', 'All rights reserved.', 'جملہ حقوق محفوظ ہیں۔', '</p>'),
    ('| ', 'Catálogo', 'Catalogue', 'فہرست', '</title>'),
    ('>', 'Buscar productos', 'Search products', 'مصنوعات تلاش کریں', '<'),
    ('"', 'Buscar productos…', 'Search products…', 'مصنوعات تلاش کریں…', '"'),
    ('"', 'Principal', 'Main', 'مرکزی', '"'),
    ('>', 'Catálogo', 'Catalogue', 'فہرست', '<'),
    ('>', 'Nosotros', 'About us', 'ہمارے بارے میں', '<'),
    ('"', 'Abrir carrito', 'Open cart', 'ٹوکری کھولیں', '"'),
    ('>', 'Ver catálogo', 'See catalogue', 'فہرست دیکھیں', '<'),
    ('"', 'Categorías', 'Categories', 'زمرے', '"'),
    ('>', 'Destacados', 'Featured', 'نمایاں', '<'),
    ('>', 'Precio: menor a mayor', 'Price: low to high', 'قیمت: کم سے زیادہ', '<'),
    ('>', 'Precio: mayor a menor', 'Price: high to low', 'قیمت: زیادہ سے کم', '<'),
    ('>', 'Nombre (A–Z)', 'Name (A–Z)', 'نام', '<'),
    ('>', 'No encontramos productos con esa búsqueda.', 'No products match that search.', 'اس تلاش سے کوئی چیز نہیں ملی۔', '<'),
    ('>', 'Sobre ', 'About ', 'تعارف: ', ''),
    ('"', 'Carrito de compras', 'Shopping cart', 'خریداری کی ٹوکری', '"'),
    ('>', 'Tu pedido', 'Your order', 'آپ کا آرڈر', '<'),
    ('"', 'Cerrar carrito', 'Close cart', 'ٹوکری بند کریں', '"'),
    ('>', 'Tu carrito está vacío.', 'Your cart is empty.', 'آپ کی ٹوکری خالی ہے۔', '<'),
    ('>', 'Total', 'Total', 'کل', '<'),
    ('>', 'Vaciar carrito', 'Empty cart', 'ٹوکری خالی کریں', '<'),
    ('"', 'Cerrar', 'Close', 'بند کریں', '"'),
    ('"', 'Menos', 'Less', 'کم', '"'),
    ('"', 'Más', 'More', 'زیادہ', '"'),
    ('>', 'Agregar al carrito', 'Add to cart', 'ٹوکری میں ڈالیں', '<'),
    ('>', 'Contacto', 'Contact', 'رابطہ', '<'),
    ('"', 'Ver detalle de ', 'See details of ', 'تفصیل دیکھیں: ', '"'),
    ('"', 'Agregar', 'Add', 'شامل کریں', '"'),
    ('"', 'Agregar ', 'Add ', 'شامل کریں: ', '"'),
    ('"', ' al carrito', ' to the cart', ' (ٹوکری)', '"'),
    ('"', 'Todos', 'All', 'سب', '"'),
    ('"', 'Una menos de ', 'One less of ', 'ایک کم: ', '"'),
    ('"', 'Una más de ', 'One more of ', 'ایک اور: ', '"'),
    ('"', 'Quitar', 'Remove', 'ہٹائیں', '"'),
    ('"', 'Hola, quiero hacer este pedido en ', 'Hello, I would like to place this order at ', 'السلام علیکم، میں یہ آرڈر دینا چاہتا ہوں: ', '"'),
    ('"', 'Pedido copiado. Pégalo donde quieras enviarlo.', 'Order copied. Paste it wherever you want to send it.', 'آرڈر کاپی ہو گیا۔ جہاں بھیجنا ہو وہاں پیسٹ کریں۔', '"'),
    ('"', 'Copia tu pedido:', 'Copy your order:', 'اپنا آرڈر کاپی کریں:', '"'),
    ('"', 'Pedido ', 'Order ', 'آرڈر ', '"'),
    ('"', 'Pedir por WhatsApp', 'Order on WhatsApp', 'WhatsApp پر آرڈر کریں', '"'),
    ('"', 'Pedir por correo', 'Order by email', 'ای میل سے آرڈر کریں', '"'),
    ('"', 'Copiar pedido', 'Copy order', 'آرڈر کاپی کریں', '"'),
)


def _rotulos_catalogo(texto):
    """Los rótulos del catálogo en el idioma elegido; en español sale como venía."""
    idioma = idioma_vigente()
    if idioma == "es":
        return texto
    for antes, es, en, ur, despues in _ROTULOS_CATALOGO:
        texto = texto.replace(f"{antes}{es}{despues}", f"{antes}{en if idioma == 'en' else ur}{despues}")
    return texto


_PLANTILLA_CATALOGO_HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>__TITULO__</title>
    <meta name="description" content="__DESCRIPCION__">
    <link rel="stylesheet" href="styles.css">
</head>
<body>
    <header class="barra">
        <a class="marca" href="#inicio">__MARCA__</a>
        <label class="buscador">
            <span class="sr">Buscar productos</span>
            <input id="buscar" type="search" placeholder="Buscar productos…" autocomplete="off">
        </label>
        <nav class="menu" aria-label="Principal">
            <a href="#catalogo">Catálogo</a>
            <a href="#nosotros">Nosotros</a>__NAV_CONTACTO__
        </nav>
        <button type="button" class="btn-carrito" id="abrir-carrito" aria-label="Abrir carrito">
            <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="20" r="1.4"/><circle cx="18" cy="20" r="1.4"/><path d="M2 3h3l2.6 12.2a1 1 0 0 0 1 .8h9.3a1 1 0 0 0 1-.8L21 7H6"/></svg>
            <span class="cuenta" id="carrito-cuenta">0</span>
        </button>
    </header>

    <main>
        <section id="inicio" class="hero">
            <div class="hero-contenido">
                <h1>__MARCA__</h1>
                <p>__ESLOGAN__</p>
                <a class="btn" href="#catalogo">Ver catálogo</a>
            </div>
        </section>

        <section id="catalogo" class="seccion">
            <h2>Catálogo</h2>
            <div class="controles">
                <div id="chips" class="chips" role="group" aria-label="Categorías"></div>
                <label class="orden">Ordenar
                    <select id="orden">
                        <option value="rel">Destacados</option>
                        <option value="precio-asc">Precio: menor a mayor</option>
                        <option value="precio-desc">Precio: mayor a menor</option>
                        <option value="nombre">Nombre (A–Z)</option>
                    </select>
                </label>
            </div>
            <p id="resumen" class="resumen" aria-live="polite"></p>
            <div id="grid" class="grid"></div>
            <p id="vacio" class="vacio" hidden>No encontramos productos con esa búsqueda.</p>
        </section>

        <section id="nosotros" class="seccion nosotros">
            <h2>Sobre __MARCA__</h2>
            <p>__SOBRE__</p>
        </section>__SECCION_CONTACTO__
    </main>

    <footer class="pie">
        <p>&copy; __ANIO__ __MARCA__. Todos los derechos reservados.</p>
    </footer>

    <div id="velo" class="velo" hidden></div>

    <aside id="carrito" class="carrito" aria-label="Carrito de compras" aria-hidden="true">
        <div class="carrito-cab">
            <h2>Tu pedido</h2>
            <button type="button" id="cerrar-carrito" class="cerrar" aria-label="Cerrar carrito">&times;</button>
        </div>
        <ul id="carrito-lista" class="carrito-lista"></ul>
        <p id="carrito-vacio" class="vacio">Tu carrito está vacío.</p>
        <div class="carrito-pie">
            <div class="total"><span>Total</span><strong id="carrito-total"></strong></div>
            <button type="button" id="finalizar" class="btn" disabled></button>
            <button type="button" id="vaciar" class="enlace">Vaciar carrito</button>
            <p id="carrito-msg" class="msg" role="status"></p>
        </div>
    </aside>

    <div id="modal" class="modal" hidden role="dialog" aria-modal="true" aria-labelledby="modal-titulo">
        <div class="modal-caja">
            <button type="button" id="cerrar-modal" class="cerrar" aria-label="Cerrar">&times;</button>
            <img id="modal-img" src="" alt="">
            <div class="modal-info">
                <span id="modal-cat" class="etiqueta"></span>
                <h3 id="modal-titulo"></h3>
                <p id="modal-desc"></p>
                <strong id="modal-precio" class="precio"></strong>
                <div class="cantidad">
                    <button type="button" id="modal-menos" aria-label="Menos">&minus;</button>
                    <span id="modal-n" aria-live="polite">1</span>
                    <button type="button" id="modal-mas" aria-label="Más">+</button>
                </div>
                <button type="button" id="modal-agregar" class="btn">Agregar al carrito</button>
            </div>
        </div>
    </div>

    <script src="script.js"></script>
</body>
</html>
"""

_PLANTILLA_CATALOGO_CSS = r""":root{--primario:__PRIMARIO__;--sobre-primario:__SOBRE_PRIMARIO__;--acento:__ACENTO__;--fondo:#faf9f7;--superficie:#fff;--texto:#1f2328;--suave:#667085;--borde:#e7e4df;--radio:14px;--sombra:0 1px 2px rgba(16,24,40,.06),0 10px 28px rgba(16,24,40,.07)}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:76px}
body{margin:0;font-family:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif;background:var(--fondo);color:var(--texto);line-height:1.5}
img{max-width:100%;display:block}
h1,h2,h3{line-height:1.2;margin:0}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
:focus-visible{outline:2px solid var(--acento);outline-offset:2px}

.barra{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:1rem;padding:.7rem clamp(1rem,4vw,2.5rem);background:rgba(255,255,255,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--borde)}
.marca{font-weight:800;font-size:1.3rem;color:var(--primario);text-decoration:none;letter-spacing:-.01em}
.buscador{flex:1;max-width:340px}
.buscador input{width:100%;padding:.55rem 1rem;border:1px solid var(--borde);border-radius:999px;font:inherit;background:#fff}
.menu{display:flex;gap:1.2rem;margin-left:auto}
.menu a{color:var(--texto);text-decoration:none;font-weight:600;font-size:.95rem}
.menu a:hover{color:var(--primario)}
.btn-carrito{position:relative;display:grid;place-items:center;width:44px;height:44px;border:1px solid var(--borde);border-radius:50%;background:#fff;color:var(--texto);cursor:pointer}
.btn-carrito:hover{border-color:var(--primario);color:var(--primario)}
.cuenta{position:absolute;top:-5px;right:-5px;min-width:20px;height:20px;padding:0 5px;border-radius:999px;background:var(--primario);color:var(--sobre-primario);font-size:.72rem;font-weight:700;display:grid;place-items:center}

.hero{min-height:64vh;display:grid;place-items:center;text-align:center;color:#fff;padding:4rem 1.5rem;background:__HERO_FONDO__ center/cover no-repeat}
.hero-contenido{max-width:720px}
.hero h1{font-size:clamp(2.2rem,6vw,4rem);letter-spacing:-.02em;text-shadow:0 2px 14px rgba(0,0,0,.35)}
.hero p{font-size:clamp(1.05rem,2.4vw,1.35rem);margin:1rem 0 1.8rem;text-shadow:0 1px 8px rgba(0,0,0,.35)}
.btn{display:inline-block;padding:.8rem 1.6rem;border:0;border-radius:999px;background:var(--primario);color:var(--sobre-primario);font:inherit;font-weight:700;text-decoration:none;cursor:pointer;transition:transform .15s,filter .15s}
.btn:hover{transform:translateY(-1px);filter:brightness(1.07)}
.btn:disabled{opacity:.45;cursor:not-allowed;transform:none}
.hero .btn{background:#fff;color:var(--primario)}

.seccion{max-width:1240px;margin:0 auto;padding:4rem clamp(1rem,4vw,2.5rem)}
.seccion>h2{font-size:clamp(1.7rem,3.4vw,2.3rem);margin-bottom:1.4rem}
.controles{display:flex;flex-wrap:wrap;gap:1rem;align-items:center;justify-content:space-between}
.chips{display:flex;flex-wrap:wrap;gap:.5rem}
.chip{padding:.45rem 1rem;border:1px solid var(--borde);border-radius:999px;background:#fff;font:inherit;font-size:.92rem;cursor:pointer}
.chip:hover{border-color:var(--primario)}
.chip[aria-pressed="true"]{background:var(--primario);border-color:var(--primario);color:var(--sobre-primario);font-weight:600}
.orden{display:flex;align-items:center;gap:.5rem;font-size:.9rem;color:var(--suave)}
.orden select{padding:.45rem .7rem;border:1px solid var(--borde);border-radius:8px;font:inherit;background:#fff;color:var(--texto)}
.resumen{color:var(--suave);font-size:.9rem;margin:1rem 0 1.2rem}

.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:1.4rem}
.tarjeta{display:flex;flex-direction:column;background:var(--superficie);border:1px solid var(--borde);border-radius:var(--radio);overflow:hidden;transition:transform .2s,box-shadow .2s}
.tarjeta:hover{transform:translateY(-3px);box-shadow:var(--sombra)}
.tarjeta-img{padding:0;border:0;background:#eee;cursor:pointer;aspect-ratio:1/1;overflow:hidden}
.tarjeta-img img{width:100%;height:100%;object-fit:cover;transition:transform .35s}
.tarjeta:hover .tarjeta-img img{transform:scale(1.04)}
.tarjeta-cuerpo{display:flex;flex-direction:column;gap:.35rem;padding:1rem;flex:1}
.etiqueta{align-self:flex-start;font-size:.72rem;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--primario)}
.tarjeta h3{font-size:1.02rem}
.tarjeta p{margin:0;font-size:.88rem;color:var(--suave);flex:1}
.tarjeta-pie{display:flex;align-items:center;justify-content:space-between;gap:.6rem;margin-top:.6rem}
.precio{font-size:1.08rem}
.agregar{padding:.5rem .95rem;border:1px solid var(--primario);border-radius:999px;background:transparent;color:var(--primario);font:inherit;font-size:.88rem;font-weight:700;cursor:pointer}
.agregar:hover{background:var(--primario);color:var(--sobre-primario)}
.vacio{color:var(--suave);text-align:center;padding:2rem 0}

.nosotros{text-align:center;max-width:820px}
.nosotros p{font-size:1.08rem;color:#3b4148}
.contacto{text-align:center;max-width:820px}
.contacto-botones{display:flex;flex-wrap:wrap;gap:.8rem;justify-content:center}
.btn.sec{background:#fff;color:var(--primario);border:1px solid var(--primario)}
.pie{background:#1f2328;color:#cfd3d8;padding:2rem 1rem;text-align:center;font-size:.9rem}
.pie p{margin:0}
.creditos-imagenes{max-width:900px;margin:1rem auto 0;font-size:.78rem;opacity:.75;text-align:left}
.creditos-imagenes a{color:inherit}

.velo{position:fixed;inset:0;background:rgba(15,18,22,.5);z-index:30}
.velo[hidden],.modal[hidden]{display:none}
.carrito{position:fixed;top:0;right:0;bottom:0;width:min(420px,100%);z-index:40;display:flex;flex-direction:column;background:#fff;box-shadow:-12px 0 40px rgba(0,0,0,.18);transform:translateX(100%);visibility:hidden;transition:transform .28s,visibility .28s}
.carrito.abierto{transform:none;visibility:visible}
.carrito-cab{display:flex;align-items:center;justify-content:space-between;padding:1rem 1.2rem;border-bottom:1px solid var(--borde)}
.cerrar{width:38px;height:38px;border:0;border-radius:50%;background:transparent;font-size:1.7rem;line-height:1;cursor:pointer;color:var(--suave)}
.cerrar:hover{background:#f1efec}
.carrito-lista{list-style:none;margin:0;padding:.5rem 1.2rem;overflow:auto;flex:1}
.item{display:grid;grid-template-columns:64px 1fr auto;gap:.8rem;align-items:center;padding:.8rem 0;border-bottom:1px solid var(--borde)}
.item img{width:64px;height:64px;object-fit:cover;border-radius:10px}
.item-nombre{font-weight:600;font-size:.92rem}
.item-precio{font-size:.85rem;color:var(--suave)}
.cantidad{display:inline-flex;align-items:center;gap:.7rem;margin:.6rem 0}
.cantidad button{width:30px;height:30px;border:1px solid var(--borde);border-radius:50%;background:#fff;font-size:1rem;cursor:pointer}
.cantidad button:hover{border-color:var(--primario);color:var(--primario)}
.quitar{border:0;background:none;color:var(--suave);font-size:.78rem;text-decoration:underline;cursor:pointer;padding:0}
.carrito-pie{padding:1rem 1.2rem 1.4rem;border-top:1px solid var(--borde);display:grid;gap:.7rem}
.total{display:flex;justify-content:space-between;font-size:1.1rem}
.enlace{border:0;background:none;color:var(--suave);font:inherit;font-size:.85rem;text-decoration:underline;cursor:pointer}
.msg{margin:0;min-height:1.2em;font-size:.85rem;color:var(--suave);text-align:center}

.modal{position:fixed;inset:0;z-index:50;display:grid;place-items:center;padding:1rem;background:rgba(15,18,22,.55)}
.modal-caja{position:relative;display:grid;grid-template-columns:1fr 1fr;width:min(860px,100%);max-height:92vh;overflow:auto;background:#fff;border-radius:18px}
.modal-caja>.cerrar{position:absolute;top:.5rem;right:.5rem;background:rgba(255,255,255,.9)}
.modal-caja>img{width:100%;height:100%;min-height:280px;object-fit:cover}
.modal-info{display:flex;flex-direction:column;gap:.6rem;justify-content:center;padding:2rem}
.modal-info h3{font-size:1.5rem}
.modal-info p{margin:0;color:#3b4148}
.modal-info .precio{font-size:1.4rem}

@media (max-width:760px){
  .barra{flex-wrap:wrap}
  .buscador{order:5;flex-basis:100%;max-width:none}
  .menu{display:none}
  .btn-carrito{margin-left:auto}
  .modal-caja{grid-template-columns:1fr}
  .modal-caja>img{min-height:200px;max-height:260px}
  .hero{min-height:52vh}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
"""

_PLANTILLA_CATALOGO_JS = r""""use strict";
// Los datos van embebidos: la página funciona con doble clic (file://), sin fetch().
const CATALOGO = __DATOS__;

const CLAVE_CARRITO = "carrito:" + CATALOGO.marca;
const $ = (selector, raiz = document) => raiz.querySelector(selector);
const formato = new Intl.NumberFormat(CATALOGO.locale, {
  style: "currency", currency: CATALOGO.moneda,
  minimumFractionDigits: CATALOGO.decimales, maximumFractionDigits: CATALOGO.decimales
});
const porId = new Map(CATALOGO.productos.map(p => [p.id, p]));
const nombreCategoria = new Map(CATALOGO.categorias.map(c => [c.id, c.nombre]));
const normalizar = s => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const estado = { categoria: "todos", texto: "", orden: "rel" };
let carrito = leerCarrito();
let ultimoFoco = null;
let productoModal = null;
let cantidadModal = 1;

function leerCarrito() {
  try {
    const crudo = JSON.parse(localStorage.getItem(CLAVE_CARRITO) || "[]");
    if (!Array.isArray(crudo)) return [];
    return crudo.filter(i => i && porId.has(i.id) && Number.isInteger(i.n) && i.n > 0);
  } catch (e) { return []; }
}
function guardarCarrito() {
  try { localStorage.setItem(CLAVE_CARRITO, JSON.stringify(carrito)); } catch (e) { /* sin almacenamiento: sigue funcionando en memoria */ }
}
function el(etiqueta, clase, texto) {
  const nodo = document.createElement(etiqueta);
  if (clase) nodo.className = clase;
  if (texto !== undefined) nodo.textContent = texto;
  return nodo;
}

/* ---------- catálogo ---------- */
function productosVisibles() {
  const palabras = normalizar(estado.texto).split(/\s+/).filter(Boolean);
  let lista = CATALOGO.productos.filter(p => {
    if (estado.categoria !== "todos" && p.categoria !== estado.categoria) return false;
    const pajar = normalizar(p.nombre + " " + p.descripcion + " " + (nombreCategoria.get(p.categoria) || ""));
    return palabras.every(w => pajar.includes(w));
  });
  if (estado.orden === "precio-asc") lista.sort((a, b) => a.precio - b.precio);
  else if (estado.orden === "precio-desc") lista.sort((a, b) => b.precio - a.precio);
  else if (estado.orden === "nombre") lista.sort((a, b) => a.nombre.localeCompare(b.nombre, "es"));
  return lista;
}
function tarjeta(p) {
  const art = el("article", "tarjeta");
  const btnImg = el("button", "tarjeta-img");
  btnImg.type = "button";
  btnImg.setAttribute("aria-label", "Ver detalle de " + p.nombre);
  const img = el("img");
  img.src = p.imagen; img.alt = p.nombre; img.loading = "lazy";
  btnImg.appendChild(img);
  btnImg.addEventListener("click", () => abrirModal(p.id));
  const cuerpo = el("div", "tarjeta-cuerpo");
  cuerpo.append(el("span", "etiqueta", nombreCategoria.get(p.categoria) || ""), el("h3", "", p.nombre), el("p", "", p.descripcion));
  const pie = el("div", "tarjeta-pie");
  const agregarBtn = el("button", "agregar", "Agregar");
  agregarBtn.type = "button";
  agregarBtn.setAttribute("aria-label", "Agregar " + p.nombre + " al carrito");
  agregarBtn.addEventListener("click", () => agregar(p.id, 1));
  pie.append(el("strong", "precio", formato.format(p.precio)), agregarBtn);
  cuerpo.appendChild(pie);
  art.append(btnImg, cuerpo);
  return art;
}
function renderCatalogo() {
  const lista = productosVisibles();
  const grid = $("#grid");
  grid.replaceChildren(...lista.map(tarjeta));
  $("#vacio").hidden = lista.length > 0;
  $("#resumen").textContent = lista.length + (lista.length === 1 ? " producto" : " productos");
}
function renderChips() {
  const contenedor = $("#chips");
  const opciones = [{ id: "todos", nombre: "Todos" }, ...CATALOGO.categorias];
  contenedor.replaceChildren(...opciones.map(c => {
    const b = el("button", "chip", c.nombre);
    b.type = "button";
    b.setAttribute("aria-pressed", String(c.id === estado.categoria));
    b.addEventListener("click", () => { estado.categoria = c.id; renderChips(); renderCatalogo(); });
    return b;
  }));
}

/* ---------- carrito ---------- */
const total = () => carrito.reduce((s, i) => s + porId.get(i.id).precio * i.n, 0);
function agregar(id, n) {
  const existente = carrito.find(i => i.id === id);
  if (existente) existente.n += n; else carrito.push({ id, n });
  guardarCarrito(); renderCarrito();
  const p = porId.get(id);
  $("#carrito-msg").textContent = p.nombre + " agregado.";
}
function cambiar(id, delta) {
  const item = carrito.find(i => i.id === id);
  if (!item) return;
  item.n += delta;
  if (item.n <= 0) carrito = carrito.filter(i => i.id !== id);
  guardarCarrito(); renderCarrito();
}
function quitar(id) { carrito = carrito.filter(i => i.id !== id); guardarCarrito(); renderCarrito(); }
function renderCarrito() {
  const cuenta = carrito.reduce((s, i) => s + i.n, 0);
  $("#carrito-cuenta").textContent = String(cuenta);
  $("#carrito-vacio").hidden = carrito.length > 0;
  $("#finalizar").disabled = carrito.length === 0;
  $("#vaciar").hidden = carrito.length === 0;
  $("#carrito-total").textContent = formato.format(total());
  $("#carrito-lista").replaceChildren(...carrito.map(i => {
    const p = porId.get(i.id);
    const li = el("li", "item");
    const img = el("img"); img.src = p.imagen; img.alt = "";
    const info = el("div");
    const cant = el("div", "cantidad");
    const menos = el("button", "", "−"); menos.type = "button"; menos.setAttribute("aria-label", "Una menos de " + p.nombre);
    const mas = el("button", "", "+"); mas.type = "button"; mas.setAttribute("aria-label", "Una más de " + p.nombre);
    menos.addEventListener("click", () => cambiar(i.id, -1));
    mas.addEventListener("click", () => cambiar(i.id, 1));
    cant.append(menos, el("span", "", String(i.n)), mas);
    info.append(el("div", "item-nombre", p.nombre), el("div", "item-precio", formato.format(p.precio)), cant);
    const lado = el("div");
    const q = el("button", "quitar", "Quitar"); q.type = "button";
    q.addEventListener("click", () => quitar(i.id));
    lado.append(el("strong", "", formato.format(p.precio * i.n)), document.createElement("br"), q);
    li.append(img, info, lado);
    return li;
  }));
}
function abrirCarrito() {
  ultimoFoco = document.activeElement;
  $("#carrito").classList.add("abierto");
  $("#carrito").setAttribute("aria-hidden", "false");
  $("#velo").hidden = false;
  $("#cerrar-carrito").focus();
}
function cerrarCarrito() {
  if (!$("#carrito").classList.contains("abierto")) return;
  $("#carrito").classList.remove("abierto");
  $("#carrito").setAttribute("aria-hidden", "true");
  $("#velo").hidden = true;
  if (ultimoFoco && ultimoFoco.focus) ultimoFoco.focus();
}
function textoPedido() {
  const lineas = carrito.map(i => {
    const p = porId.get(i.id);
    return "• " + i.n + " × " + p.nombre + " — " + formato.format(p.precio * i.n);
  });
  return "Hola, quiero hacer este pedido en " + CATALOGO.marca + ":\n" + lineas.join("\n") + "\nTotal: " + formato.format(total());
}
function copiarTexto(texto) {
  const aviso = () => { $("#carrito-msg").textContent = "Pedido copiado. Pégalo donde quieras enviarlo."; };
  const respaldo = () => {
    const t = document.createElement("textarea");
    t.value = texto; document.body.appendChild(t); t.select();
    try { document.execCommand("copy"); aviso(); } catch (e) { window.prompt("Copia tu pedido:", texto); }
    t.remove();
  };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(texto).then(aviso, respaldo);
  else respaldo();
}
function finalizar() {
  if (!carrito.length) return;
  const texto = textoPedido();
  if (CATALOGO.whatsapp) window.open("https://wa.me/" + CATALOGO.whatsapp + "?text=" + encodeURIComponent(texto), "_blank", "noopener");
  else if (CATALOGO.email) window.location.href = "mailto:" + CATALOGO.email + "?subject=" + encodeURIComponent("Pedido " + CATALOGO.marca) + "&body=" + encodeURIComponent(texto);
  else copiarTexto(texto);
}

/* ---------- ficha de producto ---------- */
function abrirModal(id) {
  const p = porId.get(id);
  if (!p) return;
  ultimoFoco = document.activeElement;
  productoModal = p; cantidadModal = 1;
  $("#modal-img").src = p.imagen; $("#modal-img").alt = p.nombre;
  $("#modal-cat").textContent = nombreCategoria.get(p.categoria) || "";
  $("#modal-titulo").textContent = p.nombre;
  $("#modal-desc").textContent = p.descripcion;
  $("#modal-precio").textContent = formato.format(p.precio);
  $("#modal-n").textContent = "1";
  $("#modal").hidden = false;
  $("#cerrar-modal").focus();
}
function cerrarModal() {
  if ($("#modal").hidden) return;
  $("#modal").hidden = true;
  productoModal = null;
  if (ultimoFoco && ultimoFoco.focus) ultimoFoco.focus();
}

/* ---------- arranque ---------- */
function iniciar() {
  $("#finalizar").textContent = CATALOGO.whatsapp ? "Pedir por WhatsApp" : (CATALOGO.email ? "Pedir por correo" : "Copiar pedido");
  renderChips(); renderCatalogo(); renderCarrito();
  $("#buscar").addEventListener("input", e => { estado.texto = e.target.value; renderCatalogo(); });
  $("#orden").addEventListener("change", e => { estado.orden = e.target.value; renderCatalogo(); });
  $("#abrir-carrito").addEventListener("click", abrirCarrito);
  $("#cerrar-carrito").addEventListener("click", cerrarCarrito);
  $("#velo").addEventListener("click", cerrarCarrito);
  $("#finalizar").addEventListener("click", finalizar);
  $("#vaciar").addEventListener("click", () => { carrito = []; guardarCarrito(); renderCarrito(); });
  $("#cerrar-modal").addEventListener("click", cerrarModal);
  $("#modal").addEventListener("click", e => { if (e.target.id === "modal") cerrarModal(); });
  $("#modal-menos").addEventListener("click", () => { cantidadModal = Math.max(1, cantidadModal - 1); $("#modal-n").textContent = String(cantidadModal); });
  $("#modal-mas").addEventListener("click", () => { cantidadModal = Math.min(99, cantidadModal + 1); $("#modal-n").textContent = String(cantidadModal); });
  $("#modal-agregar").addEventListener("click", () => { if (productoModal) { agregar(productoModal.id, cantidadModal); cerrarModal(); abrirCarrito(); } });
  document.addEventListener("keydown", e => { if (e.key === "Escape") { cerrarModal(); cerrarCarrito(); } });
}
iniciar();
"""



# =====================================================================
# KIT DEL CODER: web inmersiva (ver «WEB INMERSIVA» en EspecialistaCodigo)
# =====================================================================

_KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kit")
_KIT_APPS = os.path.join(_KIT, "apps")

# Las tres personalidades del kit (decisión del usuario, 25-11-2026). Los archivos
# están en kit/fuentes con sus licencias OFL.
_TIPOGRAFIAS_KIT = {
    "tecnica": {
        "familias": [("Space Grotesk", "space-grotesk", (300, 400, 500)),
                     ("JetBrains Mono", "jetbrains-mono", (400,))],
        "ui": '"Space Grotesk", system-ui, sans-serif',
        "mono": '"JetBrains Mono", ui-monospace, monospace',
        "titulo": '"Space Grotesk", system-ui, sans-serif', "peso_titulo": 300,
    },
    "sobria": {
        "familias": [("IBM Plex Sans", "ibm-plex-sans", (300, 400, 500, 600)),
                     ("IBM Plex Mono", "ibm-plex-mono", (400,))],
        "ui": '"IBM Plex Sans", system-ui, sans-serif',
        "mono": '"IBM Plex Mono", ui-monospace, monospace',
        "titulo": '"IBM Plex Sans", system-ui, sans-serif', "peso_titulo": 300,
    },
    "calida": {
        "familias": [("Figtree", "figtree", (400, 500, 600)),
                     ("Fraunces", "fraunces", (400, 600))],
        "ui": '"Figtree", system-ui, sans-serif',
        "mono": '"Figtree", system-ui, sans-serif',
        "titulo": '"Fraunces", Georgia, serif', "peso_titulo": 400,
    },
}

# El coder de una web inmersiva piensa como director de arte y guionista: no
# escribe código, decide qué se ve, en qué orden y qué se dice.
_SYSTEM_MUNDO = (
    "Eres el director de arte y guionista de las webs inmersivas de D.A.R.K.: "
    "mundos 3D que se recorren con el scroll, estación por estación, como "
    "igloo.inc. No escribes código; decides qué objeto vive en cada estación, qué "
    "se lee y qué cuenta cada objeto cuando el visitante lo apunta.\n"
    "Piensas así:\n"
    "1. Una estación = una idea. De 3 a 6 estaciones: la primera es la portada "
    "(su título es el nombre, corto, y su texto dice en una frase qué es) y la "
    "última es el cierre con una llamada a la acción.\n"
    "2. El objeto de cada estación es una metáfora de su idea, no decoración. No "
    "repitas objeto (salvo «ninguno»).\n"
    "3. Escribe como una persona que sabe del tema: frases cortas, concretas, con "
    "los datos del plan. Nada de relleno, nada de superlativos vacíos, ni un emoji. "
    "Lo que escribes lo lee el visitante: no son notas de diseño. Nunca hables de la "
    "web, la cámara, el scroll, menús, formularios o fondos. La web no tiene fotos, "
    "formularios ni menús: no los prometas; para contactar está la «llamada» de la "
    "última estación, con un enlace mailto: o una URL.\n"
    "4. Las fichas premian la curiosidad: «breve» (hasta 12 palabras) se ve al "
    "pasar el cursor; «mas» (hasta 40) al hacer clic, y cuenta algo que el texto "
    "de la estación no dijo.\n"
    "5. La paleta sale de la dirección visual del plan: fondo casi negro con un "
    "matiz del color de la marca, texto claro, un acento luminoso y 3 o 4 colores "
    "que convivan. Tipografía y sonido, según el tono.\n"
    "6. Todo el texto en el idioma del plan (español si no dice otro), también los "
    "títulos: si el plan nombra algo en otro idioma, tradúcelo, salvo nombres propios.\n"
    "Respondes SOLO con JSON válido, sin texto antes ni después."
)

_FORMA_MUNDO = """{
  "titulo": "nombre de la web (corto)",
  "descripcion": "una frase para buscadores",
  "tipografia": "tecnica | sobria | calida",
  "ambiente": "estrellas | polvo | niebla | aurora",
  "recorrido": "avance | descenso | espiral",
  "paleta": {"fondo": "#rrggbb", "texto": "#rrggbb", "acento": "#rrggbb",
             "colores": ["#rrggbb", "#rrggbb", "#rrggbb"]},
  "sonido": {"caracter": "profundo | luminoso | calido"},
  "estaciones": [
    {"indice": "etiqueta corta, p. ej. 01 · Servicios",
     "titulo": "título de la estación",
     "texto": "dos o tres frases",
     "lado": "izquierda | derecha | centro",
     "objeto": {"tipo": "uno del catálogo", "variante": "una de las de su tipo",
                "ficha": {"titulo": "...", "breve": "...", "mas": "..."},
                "satelites": [{"titulo": "...", "breve": "...", "mas": "..."}],
                "fotos": [{"consulta": "english keywords for a real photo", "titulo": "...", "breve": "..."}],
                "base": "una del catálogo de figura", "pedido": "opcional, solo si tipo es figura"},
     "llamada": {"texto": "solo en la última", "enlace": "#"}}
  ]
}
Catálogo de objetos (elige por lo que significa) y sus variantes:
- fotos (arco | pila | constelacion): de 2 a 8 fotos reales que flotan; al apuntarlas se adelantan y al hacer clic se amplían. «consulta» son 3 a 6 palabras en inglés que describen la foto (D.A.R.K. la busca y la descarga). Si el tema es visual (fotografía, viajes, comida, arquitectura, un producto, un lugar), úsalas en al menos una estación.
- nebulosa (nube | espiral | columna | velo): gas vivo que se aparta al pasar el cursor. Para lo que nace, las ideas, lo difuso, el cielo.
- nucleo (esfera | anillo | faceta): un corazón de energía que respira, con hasta 6 «satelites» en órbita (cada uno con su ficha). Para el centro de algo y sus partes: servicios, equipo, módulos.
- hipercubo (teseracto | estrella | malla): líneas que giran en más dimensiones. Para lo técnico, la ingeniería, lo complejo hecho comprensible.
- cristal (racimo | monolito | esquirlas): hielo que refracta la luz. Para lo preciso, lo valioso, el producto estrella.
- anillos (giroscopio | orbitas | espiral): movimiento ordenado. Para procesos, ciclos, método, sincronía.
- terreno (colinas | dunas | picos): relieve que se levanta bajo el cursor. Para territorio, montaña, datos, un viaje.
- figura (planeta | agujero_negro | estrella | nebulosa | luna | bombilla | arbol | engranaje | cometa | galaxia | taza_cafe | vela | reloj_arena | copo_nieve | flor | cristal_roca | brujula | llave | robot | dron | telefono | laptop | auriculares | lampara | silla | libro | planta_maceta | reloj_pared | cohete | globo_terraqueo | adn_helice | trofeo | candado | telescopio | corazon | paraguas | moneda | diana | mariposa | nube | rayo | volcan | cerebro | ojo | mano | lupa | microscopio | corona | portal | supernova | estacion_espacial | camara | reloj_inteligente | circuito | procesador_chip | servidor | router_wifi | bateria | impresora_3d | visor_realidad_virtual | consola_videojuegos | teclado_mecanico | nube_datos | altavoz | espejo | jarron | caja_regalo | maleta | estanteria | tetera | buzon | cuadro_marco | montana | ola_oceano | hoja | concha_marina | coral | arcoiris | gota_agua | rio | cascada | bosque | desierto_duna | arrecife | molecula | grafico_barras | pieza_rompecabezas | medalla): una figura 3D de la biblioteca del coder, más detallada y cara que las de arriba (su «nebulosa» es una base distinta y más elaborada que el objeto «nebulosa» de más arriba, no lo mismo). Úsala solo cuando el pedido necesite una forma concreta y específica que el catálogo de arriba no cubre bien (un planeta real con anillos, una luna con cráteres, una bombilla, un árbol, un engranaje). Admite «pedido» (hasta 120 letras): qué debe tener de distinto esa figura en concreto, visual y concreto («con un segundo anillo más fino e inclinado»), nunca vago («que impresione»).
Guía de la figura por tema: espacio (planeta, agujero_negro, estrella, nebulosa, luna, cometa, galaxia, portal, supernova, estacion_espacial); tecnología (robot, dron, telefono, laptop, auriculares, bombilla, engranaje, cohete, telescopio, adn_helice, mano, camara, reloj_inteligente, circuito, procesador_chip, servidor, router_wifi, bateria, impresora_3d, visor_realidad_virtual, consola_videojuegos, teclado_mecanico, nube_datos, altavoz); hogar (taza_cafe, vela, lampara, silla, libro, planta_maceta, reloj_pared, reloj_arena, llave, brujula, candado, paraguas, globo_terraqueo, espejo, jarron, caja_regalo, maleta, estanteria, tetera, buzon, cuadro_marco); símbolos (trofeo, corazon, moneda, diana, corona, grafico_barras, pieza_rompecabezas, medalla); naturaleza (arbol, flor, copo_nieve, cristal_roca, mariposa, nube, rayo, volcan, montana, ola_oceano, hoja, concha_marina, coral, arcoiris, gota_agua, rio, cascada, bosque, desierto_duna, arrecife); ciencia y cuerpo (cerebro, ojo, microscopio, lupa, molecula).
- ninguno: solo el cielo. Para una estación de texto que necesita silencio.
Ambiente: estrellas (espacio), polvo (motas cálidas), niebla (bruma) o aurora (cortinas de luz).
Recorrido: avance (de frente), descenso (bajando) o espiral (girando).
Que esta web no se parezca a ninguna otra: elige variantes, ambiente y recorrido que digan algo de su tema. El núcleo y el teseracto son la firma de D.A.R.K.: no los uses juntos en su forma por defecto.
«satelites» solo en el nucleo, «fotos» solo en el objeto fotos, «llamada» solo en la última estación."""


# El coder de una app de React tampoco programa: compone qué pantallas tiene y
# qué bloques lleva cada una. Un motor fijo del kit (especialistas/kit/apps/,
# hecho a mano) la convierte en la app real. Apartarse del kit vive en estas
# decisiones (fondo3d: false, otra navegación, otros bloques), no en código libre.
_SYSTEM_APP = (
    "Eres el arquitecto de las apps de D.A.R.K.: decides pantallas, modelos de datos, "
    "bloques y dirección visual. No escribes código; el kit convierte tu JSON en una "
    "app real y persistente.\n"
    "Piensas así:\n"
    "1. De 1 a 8 pantallas, una por cada función real del plan. Cada pantalla lleva de "
    "1 a 6 bloques en el orden en que se leen.\n"
    "2. No inventes ningún dato operativo: saldos, ingresos, gastos, inversiones, "
    "proyectos, registros, fechas, precios, totales ni cifras de ejemplo. Los modelos "
    "empiezan con «registros»: []. Solo incluyes un registro inicial si el plan aprobado "
    "lo da explícitamente; entonces usas {\"origen\":\"plan\",\"valores\":{...}} con sus "
    "valores exactos. Nunca completes lo que el plan no dijo.\n"
    "3. Toda función con datos usa un modelo persistente. Un formulario apunta al modelo "
    "y guarda registros; listas, tablas, estadísticas, gráficos, progreso, agenda y "
    "kanban leen ese mismo modelo. Las cifras se derivan con «calculo», no se escriben "
    "a mano. No entregues controles decorativos ni datos estáticos que parezcan reales.\n"
    "4. El contenido estático solo puede usarse para información que el plan aprueba. "
    "Todo bloque estático, incluido «texto», exige «origen»: \"plan\"; sus datos y cifras "
    "deben aparecer en el plan. Si no están, deja el bloque vacío o conecta un modelo.\n"
    "5. Dirige la identidad visual del proyecto con densidad, composición de cabecera, "
    "forma y una paleta de cuatro colores con un propósito. No te limites a repetir la "
    "propuesta genérica de Tareas ni uses tarjetas redondeadas por todas partes. Evita "
    "degradados morados, emojis, sombras y frases de bienvenida o relleno.\n"
    "6. Respeta personalidad, navegación y fondo 3D del plan salvo contradicción "
    "concreta. Todo el texto va en el idioma del plan, español si no dice otro.\n"
    "7. Declara en «acciones» toda capacidad del MVP usando solo el catálogo cerrado: "
    "crud, busqueda, carrito, checkout, acceso-local, mensajes_locales o enlace. El "
    "checkout es local y no cobra; el acceso local no es autenticación segura y la "
    "sesión vive solo en memoria; los mensajes locales deben avisar que no se envían.\n"
    "8. Si el plan pide objetos 3D, declara en «objetos3d» los tipos cpu, gpu o ram "
    "necesarios, con posición, escala y «seleccionable»: true cuando haya selección o "
    "animación. El fondo3d debe ser true. Integra el panel pedido con un bloque "
    "«panel3d» que apunte al objeto y a una acción «acceso-local» de la misma pantalla. "
    "No sustituyas objetos interactivos por partículas decorativas ni inventes otros "
    "tipos de hardware.\n"
    "Respondes SOLO con JSON válido y compacto, en una sola línea, sin texto antes "
    "ni después."
)

_SYSTEM_RESOLVER_PIEZA = (
    "Usted ayuda a localizar una pieza en un mapa de proyecto. No modifica nada. "
    "Elija un identificador únicamente si la petición identifica una sola pieza "
    "con suficiente claridad. Si hay varias posibles o ninguna, devuelva destino "
    "null y formule una pregunta breve, formal y concreta. Responda solo con "
    'JSON: {"destino":"id o null","pregunta":"..."}.'
)

_SYSTEM_PARCHE_PUNTUAL = (
    "Usted modifica una pieza ya existente de un proyecto. Recibe una petición, "
    "un mapa y el contenido de UN archivo permitido. Devuelva el parche mínimo "
    "con el fragmento exacto que se reemplaza y su reemplazo. No cambie otras "
    "piezas, no añada dependencias, comandos, instalación, telemetría ni llamadas "
    "de red. Si no puede aislar un cambio pequeño y verificable, devuelva buscar "
    "y reemplazar vacíos y escriba una pregunta formal. Responda solo con JSON: "
    '{"buscar":"fragmento exacto","reemplazar":"fragmento nuevo",'
    '"pregunta":""}.'
)

_FORMA_APP = """{
  "titulo": "nombre de la app (corto)",
  "descripcion": "una frase para el buscador",
  "personalidad": "tecnica | sobria | calida",
  "navegacion": "lateral | superior",
  "fondo3d": true,
  "objetos3d": [],
  "persistencia": true,
  "clave_almacenamiento": "slug_unico_de_la_app",
  "direccion_visual": {
    "densidad": "compacta | equilibrada | amplia",
    "cabecera": "marca | centro | division",
    "forma": "angular | suave",
    "paleta": {"fondo": "#rrggbb", "texto": "#rrggbb", "acento": "#rrggbb", "linea": "#rrggbb"}
  },
  "modelos": [{
    "id": "slug-del-modelo", "titulo": "nombre visible", "registros": [],
    "campos": [
      {"id": "proyecto", "etiqueta": "Proyecto", "tipo": "texto", "obligatorio": true},
      {"id": "monto", "etiqueta": "Monto", "tipo": "numero", "obligatorio": true, "min": 0},
      {"id": "fecha", "etiqueta": "Fecha", "tipo": "fecha", "obligatorio": true}
    ]
  }],
  "acciones": [{
    "id": "gestionar-registros", "tipo": "crud", "pantalla": "slug-corto",
    "modelo": "slug-del-modelo", "campo_titulo": "proyecto",
    "campos": ["proyecto", "monto", "fecha"],
    "permitir_editar": false, "permitir_eliminar": false
  }],
  "secciones": [{
    "id": "slug-corto", "titulo": "título de la pantalla",
    "bloques": [
      {"tipo": "estadisticas", "indicadores": [
        {"etiqueta": "Total", "formato": "moneda", "moneda": "COP",
         "calculo": {"operacion": "suma", "modelo": "slug-del-modelo", "campo": "monto"}},
        {"etiqueta": "Registros", "formato": "numero",
         "calculo": {"operacion": "conteo", "modelo": "slug-del-modelo"}}
      ]},
      {"tipo": "formulario", "modelo": "slug-del-modelo", "boton_abrir": "Nuevo registro"},
      {"tipo": "lista", "modelo": "slug-del-modelo", "campo_titulo": "proyecto",
       "campo_detalle": "monto", "campo_nota": "fecha", "vacio": "Todavía no hay registros."},
      {"tipo": "tabla", "modelo": "slug-del-modelo", "columnas": [
        {"id": "proyecto", "titulo": "Proyecto"}, {"id": "monto", "titulo": "Monto"},
        {"id": "fecha", "titulo": "Fecha"}], "vacio": "Todavía no hay filas."},
      {"tipo": "grafico", "visualizacion": "linea", "titulo": "Evolución",
       "modelo": "slug-del-modelo", "eje_x": "fecha", "agrupacion": "mes", "acumulado": true,
       "calculo": {"operacion": "suma", "campo": "monto"}},
      {"tipo": "texto", "origen": "plan", "texto": "Información concreta y aprobada por el plan."}
    ]
  }]
}
Catálogo de bloques:
- estadisticas: hasta 4 «indicadores» calculados. formato: numero, moneda o porcentaje.
- lista: modelo y campos campo_titulo, campo_detalle y campo_nota. Lee registros reales.
- formulario: modelo y boton_abrir; «campos» opcional es una lista de ids del modelo.
- texto: contenido informativo aprobado; exige «origen»: "plan" y ninguna cifra ajena al plan.
- tabla: modelo y de 1 a 6 columnas. El «id» de cada columna es una clave técnica interna:
  un slug único en minúsculas, sin espacios ni mayúsculas. El id de un registro es un valor de celda y puede ser
  numérico; no cambies el id técnico de la columna cuando
  el plan pida cambiar el tipo del id del registro.
- grafico: modelo, eje_x de tipo fecha, agrupacion dia/mes/anio, acumulado y calculo.
- progreso: modelo, etiqueta, calculo y total_calculo; unidad es opcional.
- agenda: modelo, campo_titulo, campo_fecha y opcionales campo_hora/campo_detalle.
- kanban: modelo, campo_titulo, campo_columna de tipo seleccion y campo_detalle opcional;
  cada columna lleva id, titulo y valor exacto de una opción del modelo.
- panel3d: objeto y accion. Integra una acción acceso-local existente en el objeto 3D
  seleccionable; el objeto y la acción deben pertenecer a la misma pantalla.
Objetos 3D: «objetos3d» es una lista de hasta 8 objetos. Cada uno lleva id slug único,
tipo cpu, gpu o ram, posicion [x, y, z] con x e y entre -8 y 8 y z entre -12 y -1,
escala entre 0.25 y 2.5 y seleccionable booleano. Exige fondo3d: true. Declara cada
objeto que pida el plan y usa seleccionable: true si debe animarse al seleccionarse.
Campos: texto, area, numero, fecha o seleccion. operacion: suma, conteo, promedio,
minimo o maximo. Los ids de modelos y campos son slugs únicos en minúsculas.
Toda referencia posterior usa sus ids exactos: «modelo», «campo», «eje_x», «campo_titulo»,
«campo_detalle», «campo_nota», «campo_fecha», «campo_hora», «campo_columna», los ids de
«columnas» y «calculo.campo» deben existir en el modelo indicado. No uses un campo de
otro modelo ni dejes referencias huérfanas.
Un bloque operativo estático usa chips/items/filas/datos/eventos/tarjetas con
«origen»: \"plan\"; sus valores tienen que estar en el plan. No los uses para rellenar.
Navegación: superior si son pocas pantallas, lateral si son muchas. Fondo 3D: puede
apagarse en una app seria o densa, pero no sustituye la identidad visual del proyecto."""
_FORMA_APP += (
    "Servidor local: si el plan pide servidor o base de datos, añade en la raíz "
    "\"servidor\": {\"activo\": true}. El kit guarda entonces modelos, cuentas y pedidos "
    "en SQLite en este equipo; tú no escribes rutas, SQL ni código de servidor.\n"
    f"Catálogo cerrado de acciones: {', '.join(ACCIONES_APP)}. Toda acción lleva id, "
    "tipo y pantalla; salvo enlace, usa un modelo persistente.\n"
    "- crud: modelo, campo_titulo, campos, permitir_editar y permitir_eliminar. Crea, "
    "edita y elimina registros reales según el MVP.\n"
    "- busqueda: modelo, campos, campo_titulo y campo_detalle opcional. Consulta los "
    "campos declarados, sin resultados inventados.\n"
    "- carrito: modelo de productos, campo_titulo, campo_precio y campo_stock opcional. "
    "El kit admite un único carrito por app. El stock debe ser numérico y entero; las "
    "líneas guardan producto y cantidad y las guarda el kit: no declares un modelo "
    "Carrito ni CarritoItem aunque el plan lo describa, ni bloques que lo listen.\n"
    "- checkout: carrito, modelo del pedido, modelo_lineas, campo_total, campo_fecha y "
    "campos_linea con producto, pedido, cantidad, precio y subtotal opcional. Deriva "
    "totales, precios y subtotales, crea pedido y líneas, y vacía el carrito en una "
    "sola operación. Es checkout local: no cobra ni usa pasarela.\n"
    "- acceso-local: modelo de usuarios, campo_usuario y campos. No declares contraseña "
    "en el modelo; el kit la protege con hash y mantiene la sesión solo en memoria. No "
    "es autenticación segura multiusuario.\n"
    "- mensajes_locales: modelo, campos, boton_abrir y aviso. El botón no promete envío "
    "y el aviso debe decir «no se envía».\n"
    "- enlace: texto, url y origen \"plan\". Solo enlaces aprobados http, https, mailto, "
    "tel o internos.\n"
    f"Tipos de campo: {', '.join(TIPOS_CAMPO_APP)}. Un campo «referencia» declara el "
    "«modelo» al que apunta. Un campo «numero» admite «entero» y «decimales»; declara "
    "esas restricciones cuando el dato las necesite. Los objetos 3D interactivos solo "
    f"usan el catálogo cerrado: {', '.join(OBJETOS3D_APP)}."
)


_DICE_QUE_LO_HIZO = re.compile(r"\b(?:he|hemos)\s+(?!visto|mirado|revisado|encontrado|comprobado)\w+(?:ado|ido|to|cho)\b|\b(?:cambi|quit|agregu|actualic|correg|arregl|elimin|borr|mov|ajust|sustitu|a[nñ]ad)[eéií]\b|\bpuse\b|\bhice\b|\bvolv[ií]\b|\bya\s+(?:est[aá]n?\b|es\b|son\b|van?\b|salen?\b|queda|tiene|puede)|\bqued[oó]\b|\blist[oa]\b", re.I)


class EspecialistaCodigo:
    def __init__(self, http_session=None, psutil_module=None,
                 llm_lock=None, liberar_whisper=None, recargar_whisper=None,
                 preparar_modelo=None, liberar_modelo=None,
                 chat_provider=None, cliente_manager=None, avisar_espera=None,
                 confirmar_instalacion=None,
                 decidir_cuota_diaria=None, informar_progreso=None,
                 cancelado=None, **_kwargs):
        self._http = http_session or requests.Session()
        self._chat_provider = chat_provider or crear_proveedor_chat(
            session=self._http)
        self._manager = cliente_manager or crear_cliente_manager(
            session=self._http)
        self._confirmar_instalacion = confirmar_instalacion
        self._decidir_cuota_diaria = decidir_cuota_diaria
        self._informar_progreso_cb = informar_progreso
        self._cancelado = cancelado or (lambda: False)
        # «¿La de Descargas o la de Documentos?»: el pedido espera aquí a que contesten.
        self._eleccion = None
        self._estado_proyecto_activo = None
        self._ruta_estado_proyecto_activo = None
        self._fase_proyecto = ""
        self._forzar_modelo_local = False
        self._psutil = psutil_module
        self._llm_lock = llm_lock if llm_lock is not None else threading.Lock()
        self._liberar_whisper = liberar_whisper
        self._recargar_whisper = recargar_whisper
        self._preparar_modelo = preparar_modelo
        self._liberar_modelo = liberar_modelo
        self._modelos_usados = set()
        self._buscador_imagenes = BuscadorImagenes(session=self._http)
        # Qué objeto:variante usó cada web inmersiva reciente, para no repetirse
        # entre proyectos distintos (sí puede repetirse al rehacer el mismo).
        self._ruta_variedad = os.path.join(
            os.path.expanduser("~"), ".dark_cache", "inmersivo_variedad.json")
        self._ruta_variedad_apps = os.path.join(
            os.path.expanduser("~"), ".dark_cache", "apps_variedad.json")
        self._ruta_ultimo_proyecto = os.path.join(
            os.path.expanduser("~"), ".dark_cache", "coder_ultimo_proyecto.json")
        # Motor de nube del proyecto en curso: uno solo de principio a fin.
        self._trabajo = None
        self._al_esperar_cuota = aviso_de_espera(avisar_espera, "Código")

        cache = os.path.join(os.path.expanduser("~"), ".dark_cache")
        self._ruta_paginas = os.path.join(cache, "coder_paginas.json")
        self._respaldos = agente_codigo.Respaldos(os.path.join(cache, "coder_respaldos"))
        self._diario = None                  # el del cambio en marcha
        self._recuperados = self._respaldos.recuperar()

        self.coder_model = CODER_MODEL
        self.nucleo_model = NUCLEO_MODEL

        self.ultima_carpeta_proyecto = None

    # =================================================================
    # Rutas
    # =================================================================

    def _resolver_ruta(self, ruta: str) -> str:
        return resolver_ruta_usuario(ruta)

    @staticmethod
    def _ruta_permitida(ruta_abs: str) -> bool:
        return not plataforma.actual().ruta_protegida(ruta_abs)

    # =================================================================
    # CRUD de archivos
    # =================================================================

    def crear_recurso(self, ruta: str, tipo: str, contenido: str = "") -> str:
        ruta_abs = self._resolver_ruta(ruta)
        if not self._ruta_permitida(ruta_abs):
            return "No puedo crear archivos en esa ubicación (ruta protegida)."
        try:
            if tipo == "carpeta":
                os.makedirs(ruta_abs, exist_ok=True)
                self.ultima_carpeta_proyecto = ruta_abs
                return f"Carpeta creada: {ruta_abs}"
            os.makedirs(os.path.dirname(ruta_abs), exist_ok=True)
            with open(ruta_abs, "w", encoding="utf-8") as f:
                f.write(contenido or "")
            return f"Archivo creado: {ruta_abs}"
        except Exception as e:
            return f"No pude crear el recurso: {e}"

    def leer_archivo(self, ruta: str) -> str:
        ruta_abs = self._resolver_ruta(ruta)
        if not os.path.isfile(ruta_abs):
            return f"No encontré el archivo: {ruta_abs}"
        try:
            with open(ruta_abs, "r", encoding="utf-8", errors="replace") as f:
                contenido = f.read()
            if len(contenido) > 3000:
                return (f"Contenido de {ruta_abs}:\n"
                        + contenido[:3000]
                        + "\n[...contenido truncado por longitud...]")
            return f"Contenido de {ruta_abs}:\n{contenido}"
        except Exception as e:
            return f"No pude leer el archivo: {e}"

    def editar_archivo(self, ruta: str, contenido_nuevo: str) -> str:
        ruta_abs = self._resolver_ruta(ruta)
        if not self._ruta_permitida(ruta_abs):
            return "No puedo editar archivos en esa ubicación (ruta protegida)."
        try:
            if os.path.isfile(ruta_abs):
                shutil.copy2(ruta_abs, f"{ruta_abs}.bak")
            os.makedirs(os.path.dirname(ruta_abs), exist_ok=True)
            with open(ruta_abs, "w", encoding="utf-8") as f:
                f.write(contenido_nuevo)
            return f"Archivo editado: {ruta_abs}"
        except Exception as e:
            return f"No pude editar el archivo: {e}"

    def aplicar_cambios(self, ruta: str, busca: str, reemplaza: str) -> str:
        ruta_abs = self._resolver_ruta(ruta)
        if not os.path.isfile(ruta_abs):
            return f"No encontré el archivo: {ruta_abs}"
        if not busca:
            return "El fragmento a reemplazar está vacío; no haré una edición ambigua."
        try:
            with open(ruta_abs, "r", encoding="utf-8", errors="replace") as f:
                contenido = f.read()
            coincidencias = contenido.count(busca)
            if coincidencias != 1:
                return (f"No apliqué cambios: el fragmento aparece {coincidencias} "
                        f"veces. Usa un fragmento más específico.")
            shutil.copy2(ruta_abs, f"{ruta_abs}.bak")
            nuevo = contenido.replace(busca, reemplaza, 1)
            with open(ruta_abs, "w", encoding="utf-8") as f:
                f.write(nuevo)
            return f"Cambios aplicados en {ruta_abs}"
        except Exception as e:
            return f"No pude aplicar los cambios: {e}"

    def buscar_archivo(self, nombre: str, carpeta_base: Optional[str] = None) -> str:
        base = self._resolver_ruta(carpeta_base) if carpeta_base else os.path.expanduser("~")
        try:
            resultados = []
            for root, dirs, files in os.walk(base):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for archivo in files:
                    if nombre.lower() in archivo.lower():
                        resultados.append(os.path.join(root, archivo))
                        if len(resultados) >= 10:
                            break
                if len(resultados) >= 10:
                    break
            if not resultados:
                return f"No encontré archivos con '{nombre}' en {base}"
            return "Archivos encontrados:\n" + "\n".join(f"- {r}" for r in resultados)
        except Exception as e:
            return f"Error en la búsqueda: {e}"

    # =================================================================
    # Utilidades de limpieza
    # =================================================================

    @staticmethod
    def _sanear_nombre(nombre, default="codigo_generado") -> str:
        nombre = re.sub(r"[^a-zA-Z0-9_-]", "_", (nombre or "").strip().lower())
        nombre = nombre.strip("_")
        return nombre[:50] if nombre else default

    @staticmethod
    def _sanear_extension(extension, default="py") -> str:
        extension = re.sub(r"[^a-zA-Z0-9]", "", (extension or "").strip().lower())
        return extension[:6] if extension else default

    @staticmethod
    def _extraer_codigo(texto: str, extension: str = "html") -> str:
        """Extrae SOLO el código de la respuesta del modelo."""
        if not texto:
            return ""
        t = texto.strip()

        bloques = re.findall(r"```(?:[a-zA-Z0-9_+\-]*)\s*\n(.*?)```", t, flags=re.DOTALL)
        if bloques:
            return max(bloques, key=len).strip()

        marcadores_inicio = {
            "html": ("<!doctype", "<html", "<!DOCTYPE", "<HTML", "<div", "<body",
                     "<header", "<main", "<section", "<nav", "<aside", "<footer"),
            "py":   ("def ", "import ", "from ", "class ", "#", "@"),
            "js":   ("function ", "const ", "let ", "var ", "import ",
                     "document.", "//", "window."),
            "css":  ("body", ".", "#", "@media", ":root", "*", "html"),
            "cs":   ("using ", "namespace ", "public class"),
            "java": ("import ", "public class", "package "),
        }.get(extension.lower(), ())

        lineas = t.split("\n")
        if marcadores_inicio:
            for i, linea in enumerate(lineas):
                ls = linea.strip().lower()
                if any(ls.startswith(m.lower()) for m in marcadores_inicio):
                    lineas = lineas[i:]
                    break

        marcas_fin = (
            "espero que", "este código", "esta función", "esta función",
            "si necesitas", "si quieres", "si tienes", "nota:", "notas:",
            "explicación:", "recuerda", "no olvides", "cualquier duda",
            "para usar", "para ejecutar", "para probar", "para ver",
        )
        corte = len(lineas)
        for i, linea in enumerate(lineas):
            ls = linea.strip().lower()
            if any(ls.startswith(m) for m in marcas_fin):
                corte = i
                break

        return "\n".join(lineas[:corte]).strip()

    @staticmethod
    def _limpiar_markdown(codigo: str) -> str:
        return EspecialistaCodigo._extraer_codigo(codigo, extension="txt")

    # =================================================================
    # Detección: simple vs proyecto
    # =================================================================

    def _es_proyecto(self, descripcion: str) -> bool:
        """True si la petición pide un proyecto complejo (necesita planner)."""
        t = (descripcion or "").lower()
        if any(k in t for k in _KEYWORDS_PROYECTO):
            return True
        if len(descripcion) > 300:
            return True
        return False

    # =================================================================
    # Lectura del documento de contenido (.md)
    # =================================================================

    @staticmethod
    def _leer_contenido_md(ruta: str) -> dict:
        """Lee un .md y lo parte por encabezados '## '.

        Devuelve {titulo_seccion: cuerpo_md}. Si no hay encabezados ##,
        devuelve {"_global": contenido_completo}.
        """
        if not ruta or not os.path.isfile(ruta):
            return {}
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                md = f.read()
        except Exception as e:
            print(f"[Código] no pude leer {ruta}: {e}")
            return None

        secciones = {}
        actual = None
        buf = []
        for linea in md.split("\n"):
            m = re.match(r"^##\s+(.+)$", linea.strip())
            if m:
                if actual is not None:
                    secciones[actual] = "\n".join(buf).strip()
                actual = m.group(1).strip()
                buf = []
            else:
                buf.append(linea)
        if actual is not None:
            secciones[actual] = "\n".join(buf).strip()
        if not secciones:
            secciones["_global"] = md.strip()
        return secciones

    # =================================================================
    # Llamadas al modelo
    # =================================================================

    def _asegurar_modelo(self, modelo):
        if broker.esta_cargado(modelo):
            return True, None
        mensaje_fallo = (
            f"El modelo local {modelo} no está disponible o la RAM es insuficiente."
        )
        for intento in range(2):
            resultado = self._manager.cargar_modelo(modelo, timeout=15)
            self._sin_memoria = resultado.estado in CARGA_RECHAZADA
            if resultado.aceptado:
                return True, None
            if resultado.codigo_http is None:
                print(f"[Código] error cargando {modelo}: {resultado.detalle}")
                return False, mensaje_fallo
            if resultado.codigo_http == 400:
                if intento == 0:
                    print(f"[Código] Manager rechazó {modelo} (HTTP 400); "
                          "reintento en 5 segundos.")
                    time.sleep(5)
                    continue
                return False, f"{mensaje_fallo} (HTTP 400)"
            return False, mensaje_fallo
        return False, mensaje_fallo

    def _motor_local(self):
        """El motor de este equipo. El proveedor de siempre prueba antes la nube, y «local» se elige justo cuando la nube se quedó sin cupo."""
        if self._proveedor_de_trabajo() is None:                    # «solo local»: su cadena ya no sale del equipo
            return self._chat_provider
        return getattr(self._chat_provider, "respaldo", None) or self._chat_provider

    def _lo_carga_el_motor(self, modelo):
        """El Manager no conoce el modelo o no contesta, pero está instalado: lo carga el motor al recibir la petición. Un «no» por memoria sí es un no."""
        if getattr(self, "_sin_memoria", False):
            return False
        try:
            if modelo not in self._motor_local().installed_models(timeout=3):
                return False
        except Exception:
            return False
        print(f"[Código] el Manager no gobierna la carga de {modelo}: la resuelve el motor local.")
        return True

    def _descargar_modelo(self, modelo):
        """Pide al Manager descargar un modelo local al cerrar el trabajo."""
        try:
            if self._liberar_modelo:
                return self._liberar_modelo(modelo)
            return self._manager.descargar_modelo(modelo, timeout=15)
        except Exception as error:
            print(f"[Código] No pude descargar {modelo}: {error}")
            return False

    def _liberar_coder(self):
        if self._trabajo is not None:
            self._trabajo.soltar_trabajo()
        # Solo se descargan modelos que esta ejecución llegó a cargar.
        modelos = tuple(self._modelos_usados)
        self._modelos_usados.clear()
        for modelo in modelos:
            self._descargar_modelo(modelo)
        self._forzar_modelo_local = False

    def _informar_progreso(self, paso, total, etiqueta):
        """Publica una etapa del trabajo sin dejar que un fallo del overlay lo pare."""
        if not callable(self._informar_progreso_cb):
            return
        try:
            self._informar_progreso_cb(paso, total, etiqueta)
        except Exception as error:
            print(f"[Código] no pude actualizar el progreso: {error}")

    @staticmethod
    def _resultado_pausa_cuota(esp):
        """La pausa por cuota es un fallo reanudable, no una entrega."""
        mensaje = (f"El trabajo de «{esp.titulo}» quedó pausado por la cuota diaria. "
                   "Su estado se guardó en .dark_project.json.")
        return {"ok": False, "mensaje": mensaje, "error": mensaje,
                "datos": {"etapa": "cuota", "pausado": True}}

    def _proyecto_pausado(self):
        estado = self._estado_proyecto_activo or {}
        return str(estado.get("estado", "")).startswith(("pausado", "esperando_reinicio"))

    def _guardar_estado_proyecto_activo(self, **cambios):
        """Actualiza el manifiesto del proyecto mientras se construye o se pausa."""
        if self._estado_proyecto_activo is None:
            return
        self._estado_proyecto_activo.update(cambios)
        self._estado_proyecto_activo["actualizado"] = datetime.datetime.now().isoformat()
        try:
            self._escribir_json_atomico(
                self._ruta_estado_proyecto_activo, self._estado_proyecto_activo)
        except OSError as error:
            print(f"[Código] no pude guardar el estado del proyecto: {error}")

    def _resolver_cuota_diaria(self, error, usuario, sistema, extension, max_tokens):
        """Guarda la pausa y ofrece las salidas que el sistema puede ejecutar."""
        pausa = {
            "proveedor": getattr(error, "proveedor", ""),
            "fase": self._fase_proyecto,
            "opciones": ["modelo_local", "esperar_reinicio"],
        }
        self._guardar_estado_proyecto_activo(
            estado="pausado_cuota_diaria", pausa_cuota=pausa)
        self._informar_progreso(
            1, 4, "Cuota diaria agotada · esperando su decisión")
        if not callable(self._decidir_cuota_diaria):
            return None
        decision = self._decidir_cuota_diaria(pausa)
        if decision == "modelo_local":
            self._forzar_modelo_local = True
            self._guardar_estado_proyecto_activo(
                estado="en_progreso", decision_cuota="modelo_local")
            ok, texto = self._llamar_ollama(
                self.coder_model, sistema, usuario, 8192,
                max_tokens=max_tokens, timeout=600)
            return (ok, sin_razonamiento(texto))
        if decision == "esperar_reinicio":
            self._guardar_estado_proyecto_activo(
                estado="esperando_reinicio_cuota", decision_cuota="esperar_reinicio")
            self._informar_progreso(
                1, 4, "Esperando el reinicio de la cuota diaria")
            return "esperar"
        return None

    def _llamar_ollama(self, modelo, system, user, num_ctx,
                        max_tokens=1500, temperature=0.3, timeout=600):
        """Llamada cruda a Ollama. Devuelve (ok, texto_o_error)."""
        try:
            with self._llm_lock:
                # Descargar Chat y asegurar el modelo de trabajo dentro del
                # mismo bloqueo evita que dos pesos se carguen a la vez.
                if self._preparar_modelo:
                    preparado = self._preparar_modelo(modelo)
                    if preparado is False:
                        return False, f"No pude reservar memoria para {modelo}"
                modelo_efectivo = modelo
                ok, err = self._asegurar_modelo(modelo_efectivo)
                if not ok and self._lo_carga_el_motor(modelo_efectivo):
                    ok, err = True, None
                if (not ok and modelo == self.coder_model
                        and "HTTP 400" in (err or "")):
                    modelo_respaldo = "qwen2.5:7b-instruct"
                    print(f"[Código] {modelo} rechazado por el Manager; "
                          f"probando {modelo_respaldo}.")
                    if self._preparar_modelo:
                        preparado = self._preparar_modelo(modelo_respaldo)
                        if preparado is False:
                            return False, (
                                f"El modelo local {modelo_respaldo} no está "
                                "disponible o la RAM es insuficiente.")
                    ok, err = self._asegurar_modelo(modelo_respaldo)
                    if not ok and self._lo_carga_el_motor(modelo_respaldo):
                        ok, err = True, None
                    if ok:
                        modelo_efectivo = modelo_respaldo
                if not ok:
                    return False, err
                self._modelos_usados.add(modelo_efectivo)
                response = self._motor_local().complete(
                    ChatRequest(
                        model=modelo_efectivo,
                        messages=[
                            {"role": "system", "content": system + instruccion_coder()},
                            {"role": "user", "content": user},
                        ],
                        residency="5m",
                        options={
                            "context_tokens": num_ctx,
                            "max_output_tokens": max_tokens,
                            "temperature": temperature,
                            "cpu_threads": 8,
                        },
                    ),
                    timeout=timeout,
                )
            if response.status_code != 200:
                return False, f"HTTP {response.status_code}"

            modelo_real = response.model
            if modelo_real and modelo_real != modelo_efectivo:
                return False, (f"Ollama respondió con {modelo_real!r} "
                               f"en lugar de {modelo_efectivo!r}")
            return True, response.content
        except Exception as e:
            return False, f"excepción: {e}"

    def _proveedor_de_trabajo(self):
        if self._trabajo is None:
            self._trabajo = crear_proveedor_trabajo(
                "codigo", session=self._http, por_funcion=self._chat_provider)
        return self._trabajo

    @staticmethod
    def _opciones_salida(max_tokens, min_tokens=None):
        """`min_output_tokens` le dice al remoto por debajo de qué recorte no cabe."""
        opciones = {"max_output_tokens": max_tokens}
        if min_tokens:
            opciones["min_output_tokens"] = min(int(min_tokens), int(max_tokens))
        return opciones

    def _llamar_online(self, user, system, extension, max_tokens=4000, min_tokens=None):
        """Modelo de nube del proyecto, en modo paciente.

        Un límite por minuto se espera y el trabajo sigue con el mismo modelo.
        La cuota diaria pausa el proyecto, guarda su fase y pide una decisión;
        las claves rechazadas y la falta de configuración mantienen el respaldo
        local que ya tenía el llamador.
        """
        proveedor = self._proveedor_de_trabajo()
        if proveedor is None:
            return False, "la función de código está en «solo local»"
        if self._forzar_modelo_local:
            return self._llamar_ollama(
                self.coder_model, system, user, 8192,
                max_tokens=max_tokens, timeout=600)
        try:
            resultado = proveedor.complete_paciente(
                ChatRequest(model="", messages=[
                    {"role": "system", "content": system + instruccion_coder()},
                    {"role": "user", "content": user},
                ], response_format="json" if extension == "json" else None,
                options=self._opciones_salida(max_tokens, min_tokens)),
                al_esperar=self._al_esperar_cuota)
        except Exception as e:
            if getattr(e, "diario", False):
                decision = self._resolver_cuota_diaria(
                    e, user, system, extension, max_tokens)
                if isinstance(decision, tuple):
                    return decision
                if decision == "esperar":
                    solicitud = ChatRequest(model="", messages=[
                        {"role": "system", "content": system + instruccion_coder()},
                        {"role": "user", "content": user},
                    ], response_format="json" if extension == "json" else None,
                    options=self._opciones_salida(max_tokens, min_tokens))
                    for _intento in range(2):
                        try:
                            resultado = proveedor.complete_paciente(
                                solicitud, al_esperar=self._al_esperar_cuota)
                            break
                        except Exception as espera_error:
                            if not getattr(espera_error, "diario", False):
                                self._guardar_estado_proyecto_activo(
                                    estado="pausado_cuota_diaria",
                                    error_cuota=getattr(espera_error, "motivo", str(espera_error)))
                                return False, (f"cuota diaria: "
                                               f"{getattr(espera_error, 'motivo', espera_error)}")
                            self._informar_progreso(
                                1, 4, "La cuota sigue activa · esperando el siguiente reinicio")
                    else:
                        self._guardar_estado_proyecto_activo(
                            estado="pausado_cuota_diaria",
                            error_cuota="la cuota seguía activa tras el reinicio esperado")
                        return False, "la cuota seguía activa después del reinicio esperado"
                    self._guardar_estado_proyecto_activo(
                        estado="en_progreso", decision_cuota="esperar_reinicio")
                    return True, sin_razonamiento(resultado.content)
                return False, ("cuota diaria agotada; trabajo pausado en "
                               f"{self._ruta_estado_proyecto_activo or 'el estado del proyecto'}")
            return False, f"online falló: {getattr(e, 'motivo', e)}"
        texto = sin_razonamiento(resultado.content)
        if not texto.strip():
            return False, "online vacío"
        return True, texto

    # =================================================================
    # PLANNER — el LLM Núcleo diseña la estructura del proyecto
    # =================================================================

    @staticmethod
    def _id_seguro(valor, ordinal):
        """Normaliza un identificador de sección y garantiza que no quede vacío."""
        texto = str(valor or "").strip().lower()
        texto = re.sub(r"[^a-z0-9]+", "_", texto).strip("_")[:48]
        return texto or f"seccion_{ordinal}"

    @classmethod
    def _sanear_plan(cls, plan, nombre_sugerido="proyecto"):
        """Valida el plan del modelo y repara campos opcionales o incompletos."""
        if not isinstance(plan, dict) or not isinstance(plan.get("archivos"), list):
            return None
        nombre = plan.get("nombre_proyecto") or nombre_sugerido or "proyecto"
        nombre = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(nombre).lower()).strip("_- ")
        archivos = []
        rutas_vistas = set()
        for indice, bruto in enumerate(plan["archivos"][:4], 1):
            if not isinstance(bruto, dict):
                continue
            ruta = str(bruto.get("path") or "").strip().replace("\\", "/")
            partes = ruta.split("/")
            if (not ruta or ruta.startswith("/") or re.match(r"^[a-zA-Z]:", ruta)
                    or any(p in ("", ".", "..") for p in partes)
                    or any(re.search(r'[<>:"|?*\x00-\x1f]', p) for p in partes)):
                continue
            ruta = "/".join(partes)
            ruta_key = ruta.casefold()
            if ruta_key in rutas_vistas:
                continue
            rutas_vistas.add(ruta_key)
            secciones_brutas = bruto.get("secciones")
            secciones = []
            ids = set()
            if isinstance(secciones_brutas, list):
                for n, seccion in enumerate(secciones_brutas[:30], 1):
                    if not isinstance(seccion, dict):
                        continue
                    semilla = (seccion.get("id") or seccion.get("descripcion")
                               or seccion.get("md_heading"))
                    sid_base = cls._id_seguro(semilla, n)
                    sid, sufijo = sid_base, 2
                    while sid in ids:
                        sid = f"{sid_base}_{sufijo}"
                        sufijo += 1
                    ids.add(sid)
                    secciones.append({
                        "id": sid,
                        "descripcion": str(seccion.get("descripcion") or sid),
                        "md_heading": str(seccion.get("md_heading") or ""),
                    })
            if not secciones:
                secciones = [{"id": "contenido", "descripcion":
                              str(bruto.get("descripcion") or "contenido completo"),
                              "md_heading": ""}]
            archivos.append({
                "path": ruta,
                "lenguaje": str(bruto.get("lenguaje") or
                                os.path.splitext(ruta)[1].lstrip(".") or "txt").lower(),
                "descripcion": str(bruto.get("descripcion") or ""),
                "secciones": secciones,
            })
        if not archivos:
            return None
        return {"nombre_proyecto": nombre or "proyecto", "archivos": archivos}

    @staticmethod
    def _leer_json_incrustado(texto, permitir_anidados=True):
        """Lee el primer objeto JSON completo aunque el modelo añada texto alrededor."""
        decoder = json.JSONDecoder()
        inicio = texto.find("{")
        while inicio >= 0:
            try:
                valor, _ = decoder.raw_decode(texto[inicio:])
                return valor
            except json.JSONDecodeError:
                if not permitir_anidados:
                    return None
                inicio = texto.find("{", inicio + 1)
        return None

    @classmethod
    def _decodificar_plan(cls, texto, nombre_sugerido):
        """Convierte una respuesta del Planner en un plan saneado."""
        if not isinstance(texto, str) or not texto.strip():
            return None
        texto = sin_razonamiento(texto)
        return cls._sanear_plan(
            cls._leer_json_incrustado(texto), nombre_sugerido)

    def _planificar_proyecto(self, descripcion, nombre_sugerido, contenido_md=None):
        """Llama al Núcleo para producir el plan JSON.
        Devuelve dict {nombre_proyecto, archivos:[{path, lenguaje, secciones}]}
        o None si falla.
        """
        contenido_md = contenido_md or {}
        headings_txt = ""
        if contenido_md:
            lista = "\n".join(f"  - {h}" for h in contenido_md.keys()
                              if h != "_global")
            headings_txt = (
                "\n\n=== DOCUMENTO DE CONTENIDO DISPONIBLE ===\n"
                "El Markdown es la fuente principal del contenido visible. "
                "Mantén su estructura y una extensión comparable; si detectas "
                "errores graves o datos inventados, corrígelos con cuidado en "
                "vez de reproducirlos.\n"
            )
            if lista:
                headings_txt += (
                    "Cada sección ## debe reflejarse en el HTML:\n\n"
                    f"{lista}\n\n"
                    "Los títulos del menú de navegación deben coincidir "
                    "semánticamente con estos encabezados del Markdown; "
                    "conserva sus títulos o usa una variante claramente "
                    "equivalente y no inventes temas nuevos.\n"
                    "REGLA: por CADA sección ## del documento, crea UNA\n"
                    "sección HTML que la envuelva. En el campo 'md_heading'\n"
                    "pon el nombre EXACTO del encabezado del documento que\n"
                    "esa sección debe usar. Para secciones puramente\n"
                    "estructurales (header, nav, footer, hero), deja\n"
                    "'md_heading' vacío o ausente.\n"
                )
            else:
                headings_txt += (
                    "El documento no tiene encabezados ##; conserva su "
                    "estructura como una sección global de contenido.\n"
                )

        prompt = (
            "Analiza esta petición y diseña la estructura del proyecto.\n\n"
            "Responde SOLO con JSON válido con este formato EXACTO:\n"
            "{\n"
            '  "nombre_proyecto": "snake_case_sin_acentos",\n'
            '  "archivos": [\n'
            "    {\n"
            '      "path": "index.html",\n'
            '      "lenguaje": "html",\n'
            '      "descripcion": "página principal, infobox, timeline...",\n'
            '      "secciones": [\n'
            '        {"id": "head_meta", "descripcion": "DOCTYPE, meta, título",'
            '         "md_heading": ""},\n'
            '        {"id": "infancia", "descripcion": "sección sobre su infancia",'
            '         "md_heading": "Infancia y primeros años"},\n'
            "        ...\n"
            "      ]\n"
            "    }\n"
            "  ]\n"
            "}\n\n"
            "REGLAS ESTRICTAS:\n"
            "- MÁXIMO 4 archivos. NO crees 20 archivos.\n"
            "- Determina el número de secciones según el contenido:\n"
            "  * Si el archivo es HTML y hay un documento de contenido,\n"
            "    usa UNA sección de HTML por CADA sección ## del documento,\n"
            "    más las estructurales que necesites (head, nav, footer).\n"
            "  * Si NO hay documento, usa entre 4 y 12 secciones según\n"
            "    la complejidad real del proyecto.\n"
            "  * MÍNIMO 2 secciones, MÁXIMO 20 por archivo.\n"
            "- Cada sección debe ser autocontenida (~50-150 líneas).\n"
            "- La unión de TODAS las secciones debe cubrir TODA la petición.\n"
            "- El nombre_proyecto va en snake_case, sin acentos.\n"
            "- Los paths usan / (ej: 'css/styles.css').\n"
            "- NUNCA incluyas texto fuera del JSON.\n"
            "\n"
            "REGLA CRÍTICA — ESTRUCTURA HTML Y SIDEBAR:\n"
            "- Si el diseño usa <aside class=\"sidebar\">, el HTML debe\n"
            "  tener un <div class=\"wrapper\"> que contenga ese aside y,\n"
            "  a continuación, un <div class=\"content\"> que envuelva\n"
            "  TODAS las secciones de texto (biografía, infancia, etc.).\n"
            "- <header> y <footer> van como hijos directos de <body>, fuera\n"
            "  de .wrapper. Orden: header, wrapper (aside + content), footer.\n"
            "REGLA DE ORO PARA HTML — SECCIONES SECUENCIALES SIN SOLAPAMIENTOS:\n"
            "- Planifica las secciones HTML en este orden y usa estos IDs:\n"
            "  head_meta, header, wrapper_start, sidebar (si existe),\n"
            "  content_start, secciones de contenido y footer.\n"
            "- head_meta: SOLO genera <!DOCTYPE html>, <html>, <head>...</head>\n"
            "  y abre <body>. PROHIBIDO generar header, aside, .wrapper o\n"
            "  .content en esta sección.\n"
            "- header: SOLO genera <header>...</header>.\n"
            "- wrapper_start: SOLO genera <div class=\"wrapper\">.\n"
            "- sidebar: SOLO genera <aside class=\"sidebar\">...</aside>.\n"
            "- content_start: SOLO genera <div class=\"content\">.\n"
            "- footer (o la sección final de cierre): cierra .content y\n"
            "  .wrapper, genera <footer>...</footer> y cierra body y html.\n"
            "- Cada sección de contenido (por ejemplo, mecanica o valvulas)\n"
            "  SOLO genera su propia etiqueta <section>...</section>.\n"
            "- Una etiqueta estructural solo puede aparecer en su sección\n"
            "  asignada. Nunca la repitas ni te adelantes a otra sección.\n"
            "- Si no hay sidebar, omite su sección; conserva el orden del resto.\n"
            "- Si el CSS usa media queries para ocultar el sidebar y el JS\n"
            "  tiene lógica de toggle, incluye <button id=\"toggle-sidebar\">\n"
            "  Menú</button> dentro de <header>; el id debe coincidir con JS.\n"
            "\n"
            f"{_REGLA_IMAGENES}\n"
            "- En index.html organiza las secciones para que la primera abra\n"
            "  la estructura global y la última (id: footer) cierre contenedores.\n"
            "\n"
            "REGLA CRÍTICA — TIPOS DE ARCHIVO PERMITIDOS:\n"
            "- SOLO estos: index.html, styles.css, script.js.\n"
            "- PROHIBIDO crear .json, .md, .txt, package.json, data.json,\n"
            "  README, o cualquier archivo que no sea HTML/CSS/JS.\n"
            "- PROHIBIDO separar los datos en un archivo aparte.\n"
            "  TODOS los datos van EMBEBIDOS en el HTML directamente.\n"
            "\n"
            "REGLA CRÍTICA — NO USAR fetch():\n"
            "- El usuario abrirá el HTML con doble clic (file://).\n"
            "- fetch() falla en file:// por CORS. NO uses fetch().\n"
            "- Si el JS necesita datos, están ya en el HTML o embebidos\n"
            "  como constante en el propio script.js.\n"
            "- Para interactividad usa addEventListener, querySelector,\n"
            "  y manipulación directa del DOM.\n"
            "\n"
            "REGLAS DE ESTRUCTURA:\n"
            "- index.html: TODO el contenido visible.\n"
            "- styles.css: todo el CSS.\n"
            "- script.js: solo interactividad real (scroll suave, tabs,\n"
            "  toggle del índice, animaciones al scroll).\n"
            "- Si no hay interactividad real, NO crees script.js.\n"
            "\n"
            f"{headings_txt}"
            f"\nPetición del usuario:\n{descripcion}"
        )

        print(f"[Código] Planner: analizando proyecto...")
        if contenido_md:
            print(f"[Código] Planner: {len(contenido_md)} secciones del doc")

        ok, texto = self._llamar_online(prompt, _SYSTEM_PLANNER, "json")
        plan = self._decodificar_plan(texto, nombre_sugerido) if ok else None
        if plan is not None:
            print("[Código] Planner resuelto por OnlineCoder")
        else:
            if ok:
                print("[Código] OnlineCoder devolvió un plan inválido; usaré el Planner local.")
            else:
                print(f"[Código] OnlineCoder no disponible ({texto}); usando Planner local.")
            ok, texto = self._llamar_ollama(
                self.nucleo_model, _SYSTEM_PLANNER, prompt,
                num_ctx=NUCLEO_NUM_CTX, max_tokens=2500, temperature=0.15,
                timeout=60,
            )
            if not ok:
                print(f"[Código] Planner local falló: {texto}")
                return None
            plan = self._decodificar_plan(texto, nombre_sugerido)
            if plan is None:
                print("[Código] Planner local no devolvió un plan válido")
                return None

        print(f"[Código] Plan: proyecto={plan['nombre_proyecto']!r} "
              f"archivos={len(plan['archivos'])}")
                # --- Verificación del plan contra el documento fuente (si lo hay) ---
        if contenido_md:
            headings_doc = [h for h in contenido_md.keys() if h != "_global"]
            import difflib
            for arch in plan["archivos"]:
                if (arch.get("lenguaje") or "").lower() != "html":
                    continue
                # (a) Corregir headings mal escritos por el LLM
                for sec in arch["secciones"]:
                    mh = sec.get("md_heading", "") or ""
                    if not mh or mh in headings_doc:
                        continue
                    mejor = difflib.get_close_matches(
                        mh, headings_doc, n=1, cutoff=0.7
                    )
                    if mejor:
                        print(f"[Código] heading corregido: "
                              f"{mh!r} -> {mejor[0]!r}")
                        sec["md_heading"] = mejor[0]
                    else:
                        print(f"[Código] heading sin match: {mh!r} "
                              f"(se dejará sin fuente md)")
                        sec["md_heading"] = ""
                # (b) Añadir secciones faltantes: un heading del .md que
                #     ningún otro campo md_heading cubre -> nueva sección
                ya_cubiertos = {s.get("md_heading", "") for s in arch["secciones"]}
                faltantes = [h for h in headings_doc if h not in ya_cubiertos]
                indice_cierre = next((i for i, sec in enumerate(arch["secciones"])
                                      if sec.get("id", "").lower() in
                                      {"footer", "cierre", "fin_documento"}
                                      or re.search(
                                          r"\b(?:footer|pie de p[aá]gina|cierre)\b",
                                          sec.get("descripcion", ""), re.IGNORECASE)),
                                     max(0, len(arch["secciones"]) - 1))
                for h in faltantes:
                    sid = re.sub(r"[^a-z0-9]+", "_", h.lower()).strip("_")[:30]
                    if not sid:
                        sid = f"seccion_{len(arch['secciones'])}"
                    # evitar ids duplicados
                    existentes = {s.get("id") for s in arch["secciones"]}
                    base_sid = sid
                    k = 2
                    while sid in existentes:
                        sid = f"{base_sid}_{k}"
                        k += 1
                    arch["secciones"].insert(indice_cierre, {
                        "id": sid,
                        "descripcion": f"Sección sobre: {h}",
                        "md_heading": h,
                    })
                    indice_cierre += 1
                    print(f"[Código] sección añadida al plan: {h!r}")
                arch["secciones"] = arch["secciones"][:30]
        for a in plan["archivos"]:
            print(f"   {a['path']} ({len(a['secciones'])} secciones)")

        return plan

    # =================================================================
    # GENERADOR DE SECCIONES
    # =================================================================

    def _generar_seccion(self, descripcion_proyecto, archivo, seccion,
                          contexto_previo, secciones_restantes,
                          contenido_md=None):
        """Genera UNA sección del archivo. Devuelve el código o None."""
        contenido_md = contenido_md or {}
        path = archivo["path"]
        lenguaje = archivo.get("lenguaje", "html")
        desc_arch = archivo.get("descripcion", "")
        md_heading = seccion.get("md_heading", "") or ""

        # Instrucciones específicas según lenguaje
        secciones_archivo = archivo.get("secciones", [])
        indice_seccion = next(
            (i for i, elemento in enumerate(secciones_archivo)
             if elemento.get("id") == seccion.get("id")), 0)
        es_primera = indice_seccion == 0
        es_ultima = indice_seccion == len(secciones_archivo) - 1
        if lenguaje == "html":
            extra = (
                "REGLA DE ORO PARA HTML: las secciones son secuenciales y "
                "no se solapan. Cada etiqueta estructural se genera una sola "
                "vez y únicamente en la sección que le corresponde.\n"
                "- head_meta: SOLO <!DOCTYPE html>, <html>, <head>...</head> "
                "y abrir <body>. PROHIBIDO <header>, <aside>, .wrapper o "
                ".content aquí.\n"
                "- header: SOLO <header>...</header>.\n"
                "- wrapper_start: SOLO <div class=\"wrapper\">.\n"
                "- sidebar: SOLO <aside class=\"sidebar\">...</aside>.\n"
                "- content_start: SOLO <div class=\"content\">.\n"
                "- footer o sección final de cierre: cerrar </div> de content, "
                "cerrar </div> de wrapper, generar <footer>...</footer> y "
                "cerrar </body> y </html>.\n"
                "- Toda sección de contenido (como mecanica o valvulas) SOLO "
                "genera su propia <section>...</section>; no repitas ni "
                "cierres los contenedores globales.\n"
                + _REGLA_IMAGENES +
                "- Si el diseño oculta el sidebar en móvil y el JS usa un "
                "toggle, asegúrate de que el header incluya "
                "<button id=\"toggle-sidebar\">Menú</button> y coincida con JS.\n"
            )
            if es_primera and es_ultima:
                extra += (
                    "La sección única tiene permiso excepcional para generar "
                    "el documento completo "
                    "desde <!DOCTYPE html> hasta </html>, con head, body, "
                    "contenedores, header y footer correctamente cerrados."
                )
            elif es_primera:
                extra += (
                    "Respeta únicamente la responsabilidad del ID de esta "
                    "sección. Si su ID es head_meta, no generes ninguna otra "
                    "etiqueta estructural. No anticipes contenido de secciones "
                    "posteriores."
                )
            elif es_ultima:
                extra += (
                    "Si esta sección es footer o cierre, genera los cierres "
                    "globales indicados arriba. Si su ID es de contenido, "
                    "genera únicamente su <section>...</section>; el Planner "
                    "debe reservar una sección footer/cierre separada al final."
                )
            else:
                extra += (
                    "Genera exclusivamente lo asignado al ID de esta sección. "
                    "No repitas ni generes anticipadamente html, head, body, "
                    "header, aside, .wrapper, .content, footer o cierres globales."
                )
        elif lenguaje == "css":
            extra = ("Devuelve SOLO reglas CSS puras. "
                     "NO uses <style> ni bloques markdown.\n" + _REGLA_IMAGENES)
        elif lenguaje == "js":
            extra = ("Devuelve SOLO código JavaScript puro. "
                     "NO uses <script> ni bloques markdown. "
                     "Si no hace falta nada en esta sección, responde: // vacío")
        elif lenguaje in {"py", "python"}:
            extra = (
                "Devuelve Python ejecutable como script normal. NUNCA uses "
                "sintaxis de Jupyter como !pip o !ls. Para instalar una "
                "dependencia, usa subprocess.run([sys.executable, '-m', "
                "'pip', 'install', 'paquete']) o asume que está instalada y "
                "maneja ImportError de forma limpia."
            )
        else:
            extra = ""

        # Trozo del documento de contenido que corresponde a esta sección
        md_chunk = ""
        if lenguaje == "html" and contenido_md:
            cuerpo = contenido_md.get(md_heading, "") if md_heading else ""
            if not cuerpo and "_global" in contenido_md:
                # Sin heading asignado: usar el documento completo como
                # fuente. Preferible a que el LLM invente el contenido.
                cuerpo = contenido_md["_global"]
                print(f"[Código] {seccion['id']}: sin md_heading, "
                      f"usando contenido global como fuente")
            if not cuerpo:
                id_seccion = (seccion.get("id") or "").lower()
                descripcion_seccion = (seccion.get("descripcion") or "").lower()
                es_estructural = (
                    id_seccion in {"head_meta", "header", "nav", "hero", "footer"}
                    or bool(re.search(
                        r"\b(?:encabezado|navegaci[oó]n|men[uú]|portada|"
                        r"pie de p[aá]gina|metadatos)\b",
                        descripcion_seccion,
                    ))
                )
                if not es_estructural:
                    # Si el planner omitió o inventó el encabezado, no perder
                    # el documento: se entrega todo el material disponible.
                    cuerpo = "\n\n".join(
                        f"## {titulo}\n{texto}" if titulo != "_global" else texto
                        for titulo, texto in contenido_md.items() if texto
                    )
                if cuerpo:
                    print(f"[Código] {seccion['id']}: encabezado sin match, "
                          "usando el documento completo como fuente")
            if cuerpo:
                md_chunk = (
                    f"\n\nCONTENIDO FUENTE PRINCIPAL PARA ESTA SECCIÓN (es la fuente\n"
                    f"de verdad del contenido factual; no la ignores ni la\n"
                    f"sustituyas por datos inventados. Úsala como base y\n"
                    f"adáptala al HTML. Si\n"
                    f"contiene errores graves o datos inventados, corrígelos\n"
                    f"con tu conocimiento. Mantén la estructura y una longitud\n"
                    f"comparable a la sección fuente):\n"
                    f"--- inicio del contenido ---\n"
                    f"{cuerpo[:3000]}\n"
                    f"--- fin del contenido ---\n"
                )

        secciones_txt = "\n".join(
            f"  {i+1}. {s['id']}: {s.get('descripcion', '')[:100]}"
            for i, s in enumerate(archivo["secciones"])
        )
        completadas_txt = "\n".join(
            f"  - {s}" for s in contexto_previo
        ) if contexto_previo else "  (ninguna)"

        prompt = (
            f"PROYECTO GLOBAL:\n{descripcion_proyecto[:1500]}\n\n"
            f"ARCHIVO ACTUAL: {path}\n"
            f"Descripción del archivo: {desc_arch}\n\n"
            f"ESTRUCTURA DEL ARCHIVO (en orden):\n{secciones_txt}\n\n"
            f"SECCIONES YA COMPLETADAS:\n{completadas_txt}\n\n"
            f"SECCIÓN A GENERAR AHORA: {seccion['id']}\n"
            f"Descripción de esta sección: {seccion.get('descripcion', '')}\n"
            f"{md_chunk}\n"
            f"Genera SOLO el código de esta sección.\n{extra}"
        )

        max_tokens = _MAX_TOKENS_POR_LENGUAJE.get(lenguaje, 2000)

        # Intentar online primero
        ok, texto = self._llamar_online(prompt, _SYSTEM_SECCION, lenguaje)
        if ok:
            return self._extraer_codigo(texto, extension=lenguaje)

        # Fallback local
        ok, texto = self._llamar_ollama(
            self.coder_model, _SYSTEM_SECCION, prompt,
            num_ctx=CODER_NUM_CTX, max_tokens=max_tokens, temperature=0.2,
            timeout=600,
        )
        if not ok:
            print(f"[Código] Error sección {seccion['id']}: {texto}")
            return None

        return self._extraer_codigo(texto, extension=lenguaje)

    # =================================================================
    # GENERADOR DE ARCHIVO COMPLETO
    # =================================================================

    def _generar_archivo(self, descripcion_proyecto, archivo, carpeta_proyecto,
                          contenido_md=None, plan_archivos=None):
        """Genera el archivo completo en una llamada, con respaldo local."""
        contenido_md = contenido_md or {}
        path = archivo["path"]
        secciones = archivo["secciones"]

        partial_name = re.sub(r"[^a-zA-Z0-9]", "_", path)
        ruta_partial = os.path.join(carpeta_proyecto, f".partial_{partial_name}.json")
        plan_txt = "\n".join(
            f"{i + 1}. {seccion.get('id', f'seccion_{i + 1}')}: "
            f"{seccion.get('descripcion', '')}"
            + (f" [fuente Markdown: {seccion['md_heading']}]"
               if seccion.get("md_heading") else "")
            for i, seccion in enumerate(secciones)
        )
        fuentes_txt = "\n\n".join(
            f"## {titulo}\n{texto}"
            for titulo, texto in contenido_md.items() if texto
        )[:18000]
        extension = os.path.splitext(path)[1].lstrip(".").lower() or "txt"
        reglas_formato = ""
        if extension in ("html", "htm"):
            reglas_formato = (
                "REGLA DE ORO HTML: genera un único documento completo y "
                "respeta el orden del plan, sin duplicar ni solapar etiquetas. "
                "head_meta solo contiene doctype, html, head y apertura de body; "
                "header solo el header; wrapper_start solo abre wrapper; "
                "sidebar solo genera el aside; content_start solo abre content; "
                "cada sección de contenido genera únicamente su section; footer "
                "cierra content y wrapper, genera footer y cierra body y html. "
                + _REGLA_IMAGENES
            )
        elif extension == "css":
            reglas_formato = ("Devuelve únicamente CSS válido, sin Markdown.\n"
                              + _REGLA_IMAGENES)
        elif extension == "js":
            reglas_formato = "Devuelve únicamente JavaScript válido, sin Markdown.\n"

        prompt_completo = (
            f"Genera el archivo COMPLETO {path} para este proyecto. "
            "Entrega el código final ensamblado de una sola vez; no lo dividas "
            "en respuestas, no omitas secciones y no añadas explicaciones.\n\n"
            f"Descripción del proyecto:\n{descripcion_proyecto[:2500]}\n\n"
            f"Descripción del archivo:\n{archivo.get('descripcion', '')}\n\n"
            f"Plan completo de secciones, en orden:\n{plan_txt}\n\n"
            f"{reglas_formato}"
            "Usa el CONTENIDO FUENTE como base para las secciones asignadas; "
            "conserva los datos y la estructura, sin inventar hechos.\n\n"
            f"CONTENIDO FUENTE:\n{fuentes_txt or '(sin documento fuente)'}"
        )

        ok, texto = self._llamar_online(
            prompt_completo, _SYSTEM_CODIGO, extension, max_tokens=4000)
        if not ok:
            print(f"[Código] OnlineCoder falló para {path} ({texto}); "
                  "intentando una generación local completa.")
            ok, texto = self._llamar_ollama(
                self.coder_model, _SYSTEM_CODIGO, prompt_completo,
                num_ctx=CODER_NUM_CTX, max_tokens=4000, temperature=0.2,
                timeout=600,
            )
        if not ok:
            print(f"[Código] No pude generar el archivo completo {path}: {texto}")
            return None

        contenido_final = self._extraer_codigo(texto, extension=extension)
        if not contenido_final:
            print(f"[Código] Respuesta vacía al generar {path}")
            return None
                # Enlazado determinista: si hay .css y .js en el plan, el HTML debe
        # referenciarlos, sí o sí. No dependemos de que el LLM se acuerde.
        if path.lower().endswith((".html", ".htm")) and plan_archivos:
            contenido_final = self._asegurar_enlaces_html(
                contenido_final, plan_archivos)
        ruta_abs = os.path.join(carpeta_proyecto, path.replace("/", os.sep))
        raiz = os.path.normcase(os.path.abspath(carpeta_proyecto))
        ruta_norm = os.path.normcase(os.path.abspath(ruta_abs))
        if os.path.commonpath([raiz, ruta_norm]) != raiz:
            print(f"[Código] Ruta fuera del proyecto rechazada: {path}")
            return None
        os.makedirs(os.path.dirname(ruta_abs) or carpeta_proyecto, exist_ok=True)
        self._escribir_texto_atomico(ruta_abs, contenido_final)

        try:
            os.remove(ruta_partial)
        except OSError:
            pass

        return contenido_final
    @staticmethod
    def _asegurar_enlaces_html(html, plan_archivos):
        """Inyecta <link> al CSS y <script src> al JS si existen en el plan
        y el HTML no los referencia ya. Determinista."""
        css_paths = [a["path"] for a in plan_archivos
                     if a["path"].lower().endswith(".css")]
        js_paths = [a["path"] for a in plan_archivos
                    if a["path"].lower().endswith(".js")]

        def _ya_enlazado(patron, texto):
            return bool(re.search(patron, texto, re.IGNORECASE))

        # --- CSS ---
        if css_paths:
            css_ref = css_paths[0].replace("\\", "/")
            nombre_css = re.escape(os.path.basename(css_ref))
            patron_css = rf'<link[^>]+href=["\'](?:\./)?[^"\']*{nombre_css}["\']'
            if not _ya_enlazado(patron_css, html):
                link = f'<link rel="stylesheet" href="{css_ref}">'
                m = re.search(r"</head>", html, re.IGNORECASE)
                if m:
                    html = html[:m.start()] + "    " + link + "\n" + html[m.start():]
                    print(f"[Código] enlace CSS inyectado: {css_ref}")
                else:
                    html = link + "\n" + html
                    print(f"[Código] enlace CSS inyectado (sin </head>): {css_ref}")

        # --- JS ---
        if js_paths:
            js_ref = js_paths[0].replace("\\", "/")
            nombre_js = re.escape(os.path.basename(js_ref))
            patron_js = rf'<script[^>]+src=["\'](?:\./)?[^"\']*{nombre_js}["\']'
            if not _ya_enlazado(patron_js, html):
                script = f'<script src="{js_ref}"></script>'
                m = re.search(r"</body>", html, re.IGNORECASE)
                if m:
                    html = html[:m.start()] + "    " + script + "\n" + html[m.start():]
                    print(f"[Código] enlace JS inyectado: {js_ref}")
                else:
                    html = html + "\n" + script
                    print(f"[Código] enlace JS inyectado (sin </body>): {js_ref}")

        return html
    # =================================================================
    # GENERADOR DE PROYECTO COMPLETO (planner + archivos)
    # =================================================================

    @staticmethod
    def _escribir_json_atomico(ruta, datos):
        """Escribe JSON temporal y lo reemplaza para evitar parciales corruptos."""
        carpeta = os.path.dirname(ruta) or "."
        os.makedirs(carpeta, exist_ok=True)
        fd, temporal = tempfile.mkstemp(prefix=".dark_tmp_", dir=carpeta)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as salida:
                json.dump(datos, salida, ensure_ascii=False, indent=2)
                salida.flush()
                os.fsync(salida.fileno())
            for intento in range(8):
                try:
                    os.replace(temporal, ruta)
                    break
                except PermissionError:                 # Windows no deja cambiarlo mientras otro hilo lo lee
                    if intento == 7:
                        raise
                    time.sleep(0.03)
        finally:
            if os.path.exists(temporal):
                os.remove(temporal)

    @staticmethod
    def _escribir_texto_atomico(ruta, texto):
        """Reemplaza un archivo completo sin dejar contenido truncado."""
        carpeta = os.path.dirname(ruta) or "."
        os.makedirs(carpeta, exist_ok=True)
        fd, temporal = tempfile.mkstemp(prefix=".dark_tmp_", dir=carpeta)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as salida:
                salida.write(texto)
                salida.flush()
                os.fsync(salida.fileno())
            os.replace(temporal, ruta)
        finally:
            if os.path.exists(temporal):
                os.remove(temporal)

    @staticmethod
    def _huella_proyecto(descripcion, nombre, contenido_md_path):
        contenido = ""
        if contenido_md_path and os.path.isfile(contenido_md_path):
            try:
                with open(contenido_md_path, "r", encoding="utf-8") as fuente:
                    contenido = fuente.read()
            except OSError:
                pass
        base = json.dumps({"descripcion": descripcion, "nombre": nombre,
                           "contenido": contenido}, ensure_ascii=False,
                          sort_keys=True)
        return hashlib.sha256(base.encode("utf-8")).hexdigest()

    @staticmethod
    def _normalizar_nombre_pieza(texto):
        return re.sub(
            r"\s+", " ", unicodedata.normalize("NFKD", str(texto or ""))
            .encode("ascii", "ignore").decode().lower()).strip()

    @staticmethod
    def _nombres_bloque_app(bloque, modelos=None):
        """Nombres visibles por los que una persona puede identificar el bloque."""
        tipo = bloque.get("tipo", "")
        modelo = (modelos or {}).get(bloque.get("modelo"), {})
        campos = {c["id"]: c.get("etiqueta", "") for c in modelo.get("campos", [])}
        nombres = [modelo.get("titulo", "")] if modelo else []

        def nombre_campo(identificador):
            return campos.get(identificador, "")

        def nombres_registros(ids):
            for registro in modelo.get("registros", []):
                for identificador in ids:
                    valor = registro.get("valores", {}).get(identificador)
                    if isinstance(valor, str) and valor.strip():
                        nombres.append(valor)

        if tipo == "estadisticas":
            nombres.extend(c.get("etiqueta", "") for c in (bloque.get("indicadores") or bloque.get("chips", [])))
        elif tipo == "lista":
            if modelo:
                ids = [bloque.get("campo_titulo"), bloque.get("campo_detalle"), bloque.get("campo_nota")]
                nombres.extend(nombre_campo(identificador) for identificador in ids)
                nombres_registros(ids)
            else:
                nombres.extend(i.get("titulo", "") for i in bloque.get("items", []))
        elif tipo == "formulario":
            nombres.append(bloque.get("boton_abrir", ""))
            nombres.extend(nombre_campo(identificador) for identificador in bloque.get("campos", []))
        elif tipo == "texto":
            nombres.append(str(bloque.get("texto", ""))[:72])
        elif tipo == "tabla":
            nombres.extend(c.get("titulo", "") for c in bloque.get("columnas", []))
        elif tipo == "grafico":
            nombres.append(bloque.get("titulo", ""))
            if modelo:
                nombres.append(nombre_campo(bloque.get("eje_x")))
                nombres.append(nombre_campo(bloque.get("calculo", {}).get("campo")))
            else:
                nombres.extend(d.get("etiqueta", "") for d in bloque.get("datos", []))
        elif tipo == "progreso":
            nombres.append(bloque.get("etiqueta", ""))
        elif tipo == "agenda":
            if modelo:
                ids = [bloque.get("campo_titulo"), bloque.get("campo_fecha"),
                       bloque.get("campo_hora"), bloque.get("campo_detalle")]
                nombres.extend(nombre_campo(identificador) for identificador in ids)
                nombres_registros([bloque.get("campo_titulo")])
            else:
                nombres.extend(e.get("titulo", "") for e in bloque.get("eventos", []))
        elif tipo == "kanban":
            nombres.extend(c.get("titulo", "") for c in bloque.get("columnas", []))
            if modelo:
                ids = [bloque.get("campo_titulo"), bloque.get("campo_columna"), bloque.get("campo_detalle")]
                nombres.extend(nombre_campo(identificador) for identificador in ids)
                nombres_registros([bloque.get("campo_titulo")])
            else:
                nombres.extend(t.get("titulo", "") for t in bloque.get("tarjetas", []))
        return list(dict.fromkeys(n.strip() for n in nombres if isinstance(n, str) and n.strip()))

    @classmethod
    def _mapa_app(cls, app):
        pantallas, piezas = [], []
        modelos = {modelo["id"]: modelo for modelo in app.get("modelos", [])}
        for indice, seccion in enumerate(app.get("secciones", [])):
            pantalla = {
                "id": seccion["id"], "nombre": seccion["titulo"],
                "archivo": "src/app.json", "componente": "Pantalla",
                "ruta_json": f"/secciones/{indice}",
                "selector_css": f'main.contenido[data-pantalla="{seccion["id"]}"]',
                "archivo_estilos": "src/kit/Cascaron.css",
            }
            pantallas.append(pantalla)
            for orden, bloque in enumerate(seccion.get("bloques", [])):
                nombres = cls._nombres_bloque_app(bloque, modelos)
                piezas.append({
                    "id": f"{seccion['id']}:bloque:{orden}",
                    "nombre": nombres[0] if nombres else f"{bloque['tipo']} {orden + 1}",
                    "alias": nombres,
                    "pantalla": seccion["titulo"], "tipo": bloque["tipo"],
                    "componente": bloque["tipo"].title(),
                    "archivo": "src/app.json",
                    "ruta_json": f"/secciones/{indice}/bloques/{orden}",
                    "selector_css": (f'main.contenido[data-pantalla="{seccion["id"]}"] '
                                     f'[data-bloque="{seccion["id"]}-{orden}"]'),
                    "archivo_estilos": "src/kit/Cascaron.css",
                })
        return {"version": 1, "pantallas": pantallas, "piezas": piezas,
                "archivos": [r for r in _ARCHIVOS_APP_GENERADOS
                             if r not in _ARCHIVOS_APP_NO_EDITABLES]}

    @staticmethod
    def _mapa_mundo(mundo):
        pantallas, piezas = [], []
        for indice, estacion in enumerate(mundo.get("estaciones", [])):
            ident = f"estacion-{indice + 1}"
            nombres = [estacion.get("indice", ""), estacion.get("titulo", "")]
            pantalla = {"id": ident, "nombre": estacion.get("titulo", ident),
                        "alias": [n for n in nombres if n], "archivo": "index.html",
                        "componente": "section.estacion", "ruta_json": f"/estaciones/{indice}",
                        "archivo_estilos": "kit/inmersivo.css",
                        "selector_css": f"section.estacion:nth-of-type({indice + 1})"}
            pantallas.append(pantalla)
            objeto = estacion.get("objeto", {})
            if objeto.get("tipo"):
                piezas.append({"id": f"{ident}:objeto", "nombre": objeto["tipo"],
                               "alias": [objeto.get("variante", ""), estacion.get("titulo", "")],
                               "pantalla": pantalla["nombre"], "tipo": "objeto 3D",
                               "componente": "escena 3D", "archivo": "index.html",
                               "ruta_json": f"/estaciones/{indice}/objeto",
                               "archivo_estilos": pantalla["archivo_estilos"],
                               "selector_css": pantalla["selector_css"]})
            ficha = objeto.get("ficha", {})
            for clave, ruta, dato in [("ficha", "ficha", ficha), *[
                    (f"satelite-{i}", f"satelites/{i}", satelite)
                    for i, satelite in enumerate(objeto.get("satelites", []))], *[
                    (f"foto-{i}", f"fotos/{i}", foto)
                    for i, foto in enumerate(objeto.get("fotos", []))]]:
                if not isinstance(dato, dict) or not dato.get("titulo"):
                    continue
                piezas.append({"id": f"{ident}:{clave}", "nombre": dato["titulo"],
                               "alias": [dato.get("breve", "")],
                               "pantalla": pantalla["nombre"], "tipo": clave,
                               "componente": "contenido de estación", "archivo": "index.html",
                               "ruta_json": f"/estaciones/{indice}/objeto/{ruta}",
                               "archivo_estilos": pantalla["archivo_estilos"],
                               "selector_css": pantalla["selector_css"]})
        return {"version": 1, "pantallas": pantallas, "piezas": piezas,
                "archivos": ["index.html", "kit/inmersivo.css"]}

    @classmethod
    def _mapa_archivos_proyecto(cls, carpeta, archivos):
        """Anota etiquetas y símbolos visibles de las fuentes del proyecto."""
        pantallas, piezas, rutas = [], [], []
        patron_simbolo = re.compile(
            r"(?:function|class|def|const|let|var)\s+([A-Za-z_$][\w$]*)")
        patron_etiqueta = re.compile(
            r"<(?:button|a|h[1-6]|label|section|article)\b[^>]*>\s*([^<{]{2,90})")
        patron_atributo = re.compile(
            r"\b(?:id|aria-label|name)=[\"']([^\"']{2,80})[\"']")
        for relativo in archivos if isinstance(archivos, list) else []:
            if not isinstance(relativo, str) or not relativo.strip():
                continue
            normal = relativo.replace("\\", "/").lstrip("./")
            if (os.path.isabs(normal) or normal.startswith("/") or ".." in normal.split("/")
                    or "node_modules" in normal.lower().split("/")
                    or os.path.basename(normal).lower() in {
                        "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock"}):
                continue
            absoluto = os.path.abspath(os.path.join(carpeta, normal))
            try:
                if os.path.commonpath((os.path.abspath(carpeta), absoluto)) != os.path.abspath(carpeta):
                    continue
                with open(absoluto, "r", encoding="utf-8", errors="replace") as fuente:
                    contenido = fuente.read(250_000)
            except (OSError, ValueError):
                continue
            rutas.append(normal)
            extension = os.path.splitext(normal)[1].lower()
            nombres = set(patron_simbolo.findall(contenido))
            nombre_archivo = os.path.splitext(os.path.basename(normal))[0]
            piezas.append({"id": f"{normal}#archivo", "nombre": nombre_archivo,
                           "alias": [os.path.basename(normal)], "tipo": "archivo",
                           "archivo": normal})
            if extension in (".html", ".htm", ".tsx", ".jsx", ".vue", ".svelte"):
                nombres.update(t.strip() for t in patron_etiqueta.findall(contenido))
                nombres.update(patron_atributo.findall(contenido))
            for nombre in sorted(n for n in nombres if n and not n.startswith("_")):
                piezas.append({"id": f"{normal}#{len(piezas)}", "nombre": nombre,
                               "alias": [nombre], "tipo": "símbolo", "archivo": normal})
            if extension in (".html", ".htm"):
                for indice, nombre in enumerate(re.findall(
                        r"<section\b[^>]*\bid=[\"']([^\"']+)", contenido, re.IGNORECASE)):
                    pantallas.append({"id": f"{normal}#seccion:{indice}",
                                      "nombre": nombre, "archivo": normal,
                                      "componente": "section"})
        return {"version": 1, "pantallas": pantallas, "piezas": piezas,
                "archivos": rutas}

    def _registrar_ultimo_proyecto(self, carpeta, pedido="", solo=()):
        """`solo`: archivos sueltos de una carpeta que tiene más cosas, como el escritorio."""
        carpeta = os.path.abspath(carpeta)
        self.ultima_carpeta_proyecto = carpeta
        otros = [p for p in self._proyectos_conocidos()
                 if (os.path.normcase(p["carpeta"]), tuple(p.get("solo") or ())) != (os.path.normcase(carpeta), tuple(solo))]
        antes = next((p for p in self._proyectos_conocidos() if os.path.normcase(p["carpeta"]) == os.path.normcase(carpeta)), {})
        ficha = {"carpeta": carpeta, "nombre": solo[0] if solo else os.path.basename(carpeta),
                 "pedido": (antes.get("pedido") or pedido or "")[:300], "solo": list(solo), "ts": int(time.time())}
        try:
            self._escribir_json_atomico(self._ruta_ultimo_proyecto, {
                "carpeta": carpeta, "proyectos": [ficha, *otros][:40], "a_medias": [c for c in self._a_medias() if os.path.normcase(c) != os.path.normcase(carpeta)]})
        except OSError as error:
            print(f"[Código] no pude recordar el último proyecto: {error}")

    def _a_medias(self):
        """Las carpetas de lo que se quedó sin terminar, de la más reciente a la más antigua: sin modelo, parado o cerrado a mitad."""
        try:
            with open(self._ruta_ultimo_proyecto, "r", encoding="utf-8") as fuente:
                carpetas = json.load(fuente).get("a_medias")
        except (OSError, ValueError, AttributeError):
            return []
        carpetas = [c for c in carpetas if isinstance(c, str)] if isinstance(carpetas, list) else []
        return [c for c in carpetas if self._manifiesto(c).get("estado") == "en_progreso" and self._manifiesto(c).get("encargo")]

    def _apuntar_a_medias(self, carpeta):
        carpeta = os.path.abspath(carpeta)
        try:
            with open(self._ruta_ultimo_proyecto, "r", encoding="utf-8") as fuente:
                datos = json.load(fuente)
        except (OSError, ValueError):
            datos = {}
        datos = datos if isinstance(datos, dict) else {}
        datos["a_medias"] = [carpeta, *(c for c in self._a_medias() if os.path.normcase(c) != os.path.normcase(carpeta))][:10]
        try:
            self._escribir_json_atomico(self._ruta_ultimo_proyecto, datos)
        except OSError as error:
            print(f"[Código] no pude recordar lo que queda a medias: {error}")

    _RELLENO_SEGUIR = frozenset("sigue siga sigamos continua continue continuar retoma retome retomar reanuda reanude termina termine terminar acaba acabe acabar "
                                "completa complete completar seguir sigas termines acabes completes dejaste dejamos dejo quedo quedaste empezaste empezada empezado medias "
                                "donde estabas haciendo hacer hiciste programando trabajo ahora luego hoy ayer antes por favor porfa gracias oye bueno vale dale venga listo "
                                "puedes podrias quieras puedas cuando pueda otra vez vuelta pendiente faltaba falta anterior ultima ultimo primera primero misma mismo esa ese eso "
                                "esta este esto ella ello aquella aquel tal ya entonces tambien toda todo nuestra nuestro tus".split())

    @staticmethod
    def _palabras(texto):
        return re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower())

    def _como_se_llama(self, carpeta):
        """Las palabras con las que se nombra un proyecto: su carpeta, lo primero que se pidió y el título de su cuaderno."""
        estado = self._manifiesto(carpeta)
        encargo = estado.get("encargo") or estado.get("pedido") or ""
        titulo = re.search(r"EL CUADERNO DEL PROYECTO: (.+)", encargo)
        return self._palabras(" ".join((os.path.basename(carpeta), encargo.strip().partition("\n")[0][:200], titulo[1] if titulo else "")))

    _MISMA_FAMILIA = staticmethod(lambda a, b: a == b or min(len(a), len(b)) > 3 and (a.startswith(b) or b.startswith(a) or len(a) > 5 < len(b) and a[:5] == b[:5]))

    _en_marcha = None       # la carpeta de lo que se está haciendo ahora mismo

    def a_medias(self, texto, seguro=False):
        """Lo que se quedó sin terminar y de lo que habla «sigue con la página de la cafetería», o {"decir"} si hay que contestar.

        La primera pista («cafetería») tiene que ser de su nombre: ponerse con el proyecto que no es gasta el modelo de todo el día.
        Sin `seguro`, la frase también puede hablar de otra cosa: None si no hay nada así a medias."""
        dichas = self._palabras(texto)
        todas = [self._en_marcha] if self._en_marcha else self._a_medias()
        tipo = ("agente_web" if {"pagina", "web", "sitio", "landing"} & {*dichas} else "agente_programa" if {"programa", "script", "programita"} & {*dichas} else "")
        pistas = [p for p in dichas if len(p) > 2 and p not in self._RELLENO_NOMBRE and p not in self._RELLENO_SEGUIR]

        def casan(carpeta):
            suyas = self._como_se_llama(carpeta)
            return [p for p in pistas if any(self._MISMA_FAMILIA(p, s) for s in suyas)]
        hay = [c for c in todas if not tipo or self._manifiesto(c).get("tipo") == tipo]
        if pistas:
            hay = sorted((c for c in hay if casan(c)[:1] == pistas[:1]), key=lambda c: -len(casan(c)))
            hay = [c for c in hay if len(casan(c)) == len(casan(hay[0]))]
        self._eleccion = None
        if self._en_marcha and (hay or seguro):
            return {"decir": "Ya estoy con ello. Le aviso al terminar." if hay else f"Ahora mismo estoy con {nombrar_lugar(self._en_marcha)}. Pídamelo cuando termine."}
        if len(hay) == 1 or hay and not pistas:             # sin decir cuál, lo último
            return {"pedido": texto, "modo": "seguir", "ruta": hay[0], "nombre": nombrar_lugar(hay[0])}
        parecidas = [c for c in todas if casan(c) and (not tipo or self._manifiesto(c).get("tipo") == tipo)]
        if not hay and not seguro and not parecidas:
            return None
        todas = hay or parecidas or todas
        if not todas:
            return {"decir": "No encuentro nada que dejara a medias. Si quiere cambiar algo de lo que ya hice, dígame qué."}
        self._eleccion = {"pedido": texto, "modo": "seguir", "opciones": todas[:3], "ts": time.time()}
        if len(todas) > 1:
            return {"decir": f"Dejé a medias {self._lista([nombrar_lugar(c) for c in todas[:3]])}. ¿Con cuál sigo?"}
        return {"decir": f"Lo que dejé a medias es {nombrar_lugar(todas[0])}. ¿Sigo con eso?"}

    def tarea_de(self, carpeta):
        """Con qué palabras se pidió: es también cómo se llama su tarea en el Manager, que guarda las 120 primeras letras."""
        estado = self._manifiesto(carpeta)
        return (estado.get("tarea") or estado.get("encargo") or estado.get("pedido") or "") if str(estado.get("tipo", "")).startswith("agente_") else ""

    def es_su_tarea(self, descripcion, carpeta):
        dicha, suya = (" ".join((t or "")[:120].split()).lower() for t in (descripcion, self.tarea_de(carpeta)))
        return bool(dicha) and dicha == suya

    def tarea_pausada(self, descripcion, creada="", usadas=()):
        """Una tarea de las que vuelven solas: la carpeta en la que seguirla, "" si ya se terminó por otro lado o está repetida y None si no es de aquí.
        `usadas`: las carpetas que ya van con otra tarea."""
        suyas = [c for c in self._a_medias() if self.es_su_tarea(descripcion, c)]
        if libres := [c for c in suyas if c not in usadas]:
            return libres[0]
        if suyas and len(descripcion) < 120:            # con 120 está cortada: puede ser otra que empieza igual
            return ""
        try:
            creada = datetime.datetime.fromisoformat(creada).astimezone()
            hechas = [datetime.datetime.fromisoformat(self._manifiesto(p["carpeta"]).get("terminado", "")).astimezone()
                      for p in self._proyectos_conocidos() if self.es_su_tarea(descripcion, p["carpeta"]) and self._manifiesto(p["carpeta"]).get("terminado")]
        except (TypeError, ValueError):
            return None
        return "" if any(h > creada for h in hechas) else None

    def seguir_a_medias(self, carpeta):
        estado = self._manifiesto(carpeta)
        if estado.get("estado") != "en_progreso" or not estado.get("encargo"):
            return "Eso ya no está a medias." if estado else "Ya no encuentro lo que tenía a medias."
        return self.crear_con_agente(estado["encargo"], estado.get("nombre_proyecto"), os.path.dirname(carpeta),
                                     "programa" if estado.get("tipo") == "agente_programa" else "web", a_medias=carpeta, tarea=self.tarea_de(carpeta))

    def _proyectos_conocidos(self):
        """Lo que el coder ha hecho o tocado y sigue en su sitio, del más reciente al más antiguo."""
        try:
            with open(self._ruta_ultimo_proyecto, "r", encoding="utf-8") as fuente:
                datos = json.load(fuente)
            proyectos = datos.get("proyectos") or [{"carpeta": datos["carpeta"]}]
        except (OSError, ValueError, AttributeError, KeyError):
            return []
        return [p for p in proyectos if isinstance(p, dict) and isinstance(p.get("carpeta"), str)
                and os.path.isdir(p["carpeta"])
                and all(os.path.isfile(os.path.join(p["carpeta"], s)) for s in p.get("solo") or ())]

    def _carpeta_proyecto_reciente(self):
        """Lee el último destino y comprueba su manifiesto antes de confiar en él."""
        candidatos = [getattr(self, "ultima_carpeta_proyecto", None)]
        try:
            with open(self._ruta_ultimo_proyecto, "r", encoding="utf-8") as fuente:
                candidato = json.load(fuente).get("carpeta")
            candidatos.append(candidato)
        except (OSError, ValueError, AttributeError):
            pass
        for carpeta in candidatos:
            if not isinstance(carpeta, str):
                continue
            absoluto = os.path.abspath(carpeta)
            manifiesto = os.path.join(absoluto, ".dark_project.json")
            if not self._ruta_permitida(absoluto) or not os.path.isfile(manifiesto):
                continue
            try:
                with open(manifiesto, "r", encoding="utf-8") as fuente:
                    estado = json.load(fuente)
            except (OSError, ValueError):
                continue
            if estado.get("estado") == "completo":
                return absoluto, estado, manifiesto
        return None, None, None

    @staticmethod
    def _destinos_mapa(mapa):
        return [d for d in (mapa.get("pantallas", []) + mapa.get("piezas", []))
                if isinstance(d, dict) and d.get("id") and d.get("nombre")]

    def _resolver_destino_edicion(self, pedido, mapa, estado):
        destinos = self._destinos_mapa(mapa)
        normal = self._normalizar_nombre_pieza(pedido)
        exactos = []
        for destino in destinos:
            nombres = [destino.get("nombre", ""), *destino.get("alias", [])]
            if any((nombre := self._normalizar_nombre_pieza(n))
                   and f" {nombre} " in f" {normal} " for n in nombres):
                exactos.append(destino)
        if len(exactos) == 1:
            return exactos[0], pedido, ""

        candidatos = exactos or destinos
        if candidatos:
            carga = [{k: d.get(k) for k in ("id", "nombre", "alias", "pantalla", "tipo", "componente")
                      if d.get(k) is not None} for d in candidatos[:80]]
            prompt = (f"Petición de cambio: {pedido}\n"
                      f"Piezas disponibles en el mapa:\n{json.dumps(carga, ensure_ascii=False)}")
            try:
                ok, texto = self._llamar_online(
                    prompt, _SYSTEM_RESOLVER_PIEZA, "json", max_tokens=180)
                salida = self._leer_json_incrustado(texto) if ok else None
                if isinstance(salida, dict):
                    elegido = next((d for d in candidatos if d["id"] == salida.get("destino")), None)
                    if elegido is not None:
                        return elegido, pedido, ""
                    if salida.get("destino") is None:
                        pregunta = self._pregunta_destino(pedido, candidatos)
                        estado["pendiente_edicion"] = {
                            "pedido": pedido,
                            "candidatos": [
                                {"id": d["id"], "nombre": d["nombre"]}
                                for d in candidatos[:12]],
                        }
                        return None, pedido, pregunta
            except Exception as error:
                print(f"[Código] no pude resolver el destino del cambio: {error}")

        pregunta = self._pregunta_destino(pedido, candidatos)
        estado["pendiente_edicion"] = {
            "pedido": pedido,
            "candidatos": [{"id": d["id"], "nombre": d["nombre"]}
                           for d in candidatos[:12]],
        }
        return None, pedido, pregunta

    @staticmethod
    def _pregunta_destino(pedido, candidatos):
        if len(candidatos) > 1:
            nombres = list(dict.fromkeys(d.get("nombre", "la pieza") for d in candidatos[:3]))
            opciones = " o ".join(f"«{nombre}»" for nombre in nombres)
            return f"Encontré varias piezas posibles para «{pedido[:70]}»: {opciones}. ¿Cuál desea cambiar?"
        return (f"No encuentro con seguridad qué pieza quiere cambiar con «{pedido[:70]}». "
                "¿Qué pantalla o elemento concreto debo buscar?")

    @staticmethod
    def _archivo_edicion(carpeta, destino, pedido):
        verbos_visuales = re.search(
            r"\b(muev|coloc|aline|cent|separ|acerc|alej|tamañ|color|estil|margen|espaci)\w*\b",
            pedido, re.IGNORECASE)
        objeto_3d = destino.get("tipo") == "objeto 3D"
        relativo = (destino.get("archivo_estilos") if verbos_visuales and not objeto_3d
                    else destino.get("archivo")) or destino.get("archivo")
        if not isinstance(relativo, str):
            return None, None
        relativo = relativo.replace("\\", "/")
        extension = os.path.splitext(relativo)[1].lower()
        if (os.path.isabs(relativo) or relativo.startswith("/") or ".." in relativo.split("/")
                or "node_modules" in relativo.lower().split("/")
                or os.path.basename(relativo).lower() in {
                    "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock"}
                or extension not in {".html", ".htm", ".css", ".js", ".jsx", ".ts", ".tsx",
                                     ".py", ".json", ".md", ".svg"}):
            return None, None
        relativo = os.path.normpath(relativo).replace("\\", "/")
        if relativo.lower() in _ARCHIVOS_APP_NO_EDITABLES:
            return None, None
        absoluto = os.path.abspath(os.path.join(carpeta, relativo))
        try:
            dentro = os.path.commonpath((os.path.abspath(carpeta), absoluto)) == os.path.abspath(carpeta)
        except ValueError:
            return None, None
        if not dentro:
            return None, None
        return relativo, absoluto

    def _registrar_busqueda_edicion(self, estado, pedido, destino=None, resultado="sin_destino"):
        anotaciones = estado.get("busquedas_edicion", [])
        if not isinstance(anotaciones, list):
            anotaciones = []
        anotaciones.append({
            "pedido": str(pedido)[:300],
            "destino": destino.get("id") if isinstance(destino, dict) else None,
            "resultado": resultado,
            "actualizado": datetime.datetime.now().isoformat(),
        })
        estado["busquedas_edicion"] = anotaciones[-20:]

    @_un_proyecto_a_la_vez
    def modificar_ultimo_proyecto(self, pedido):
        """Busca un cambio en el último mapa y verifica el parche antes de entregarlo."""
        pedido = (pedido or "").strip()
        if not pedido:
            return "Dígame qué cambio desea hacer en el proyecto."
        carpeta, estado, manifiesto = self._carpeta_proyecto_reciente()
        if not carpeta:
            return ("No encuentro un proyecto reciente con mapa para editar. "
                    "Indíqueme cuál proyecto desea abrir primero.")
        if not isinstance(estado.get("mapa"), dict):
            estado["mapa"] = self._mapa_archivos_proyecto(
                carpeta, estado.get("archivos", []))
        mapa = estado["mapa"]

        pendiente = estado.get("pendiente_edicion")
        pedido_original = pedido
        destino = None
        if isinstance(pendiente, dict):
            respuestas = [d for d in self._destinos_mapa(mapa)
                          if any((nombre := self._normalizar_nombre_pieza(n))
                                 and f" {nombre} " in f" {self._normalizar_nombre_pieza(pedido)} "
                                 for n in [d.get("nombre", ""), *d.get("alias", [])])]
            candidatos_pendientes = {d.get("id") for d in pendiente.get("candidatos", [])}
            respuestas = [d for d in respuestas if d.get("id") in candidatos_pendientes]
            if len(respuestas) == 1:
                destino = respuestas[0]
                pedido_original = f"{pendiente.get('pedido', '')}. Aclaración: la persona eligió «{destino['nombre']}»; {pedido}."
                estado.pop("pendiente_edicion", None)

        if destino is None:
            destino, pedido_original, pregunta = self._resolver_destino_edicion(
                pedido, mapa, estado)
            if destino is None:
                self._registrar_busqueda_edicion(estado, pedido, resultado="pregunta")
                self._escribir_json_atomico(manifiesto, estado)
                return pregunta

        relativo, ruta = self._archivo_edicion(carpeta, destino, pedido_original)
        if not ruta or not os.path.isfile(ruta):
            self._registrar_busqueda_edicion(estado, pedido, destino, "archivo_no_encontrado")
            estado.pop("pendiente_edicion", None)
            self._escribir_json_atomico(manifiesto, estado)
            return (f"El mapa señala «{destino.get('nombre')}» en un archivo que ya no existe. "
                    "No he modificado el proyecto; revisaré el mapa antes de intentarlo de nuevo.")

        try:
            with open(ruta, "r", encoding="utf-8", errors="replace") as fuente:
                contenido = fuente.read()
        except OSError as error:
            return f"No pude leer la pieza «{destino.get('nombre')}»: {error}"
        if len(contenido) > 35_000:
            return (f"La pieza «{destino.get('nombre')}» es demasiado extensa para una edición "
                    "puntual segura. No he modificado el proyecto.")
        prompt = (
            f"Petición exacta: {pedido_original}\n"
            f"Pieza elegida: {json.dumps(destino, ensure_ascii=False)}\n"
            f"Archivo permitido: {relativo}\n"
            "Devuelva un único parche mínimo que resuelva esa petición solo en esta pieza. "
            "El campo buscar debe aparecer literalmente una sola vez en el archivo. "
            "Si requiere tocar otra pieza o el objetivo no puede identificarse, pregunte "
            "y deje buscar/reemplazar vacíos.\n"
            f"Contenido actual:\n{contenido}"
        )
        if salida_que_cabe(
                estimar_tokens_texto(_SYSTEM_PARCHE_PUNTUAL) + estimar_tokens_texto(prompt) + 16,
                _TOPE_PETICION_APP, _SALIDA_PARCHE, HOLGURA_RAZONAMIENTO_TOKENS) < _SALIDA_PARCHE:
            # La pieza entera viaja en el prompt: si no cabe con su parche, el proveedor
            # la rechazaría con un 413 y se diría un «no pude» genérico.
            self._registrar_busqueda_edicion(estado, pedido, destino, "pieza_fuera_de_presupuesto")
            self._escribir_json_atomico(manifiesto, estado)
            return (f"La pieza «{destino.get('nombre')}» es demasiado extensa para el "
                    "presupuesto de una edición puntual. No he modificado el proyecto.")
        try:
            ok, texto = self._llamar_online(
                prompt, _SYSTEM_PARCHE_PUNTUAL, "json", max_tokens=_SALIDA_PARCHE)
        except Exception as error:
            return f"No pude preparar el cambio puntual: {error}"
        parche = self._leer_json_incrustado(texto) if ok else None
        if not isinstance(parche, dict):
            self._registrar_busqueda_edicion(estado, pedido, destino, "sin_parche_valido")
            self._escribir_json_atomico(manifiesto, estado)
            return "No pude preparar un parche puntual verificable. No he modificado el proyecto."
        buscar, reemplazar = parche.get("buscar"), parche.get("reemplazar")
        pregunta = str(parche.get("pregunta") or "").strip()
        if not isinstance(buscar, str) or not buscar or not isinstance(reemplazar, str):
            if pregunta:
                estado["pendiente_edicion"] = {
                    "pedido": pedido, "destino": destino.get("id"),
                    "candidatos": [{"id": destino.get("id"),
                                    "nombre": destino.get("nombre")}],
                }
                self._registrar_busqueda_edicion(
                    estado, pedido, destino, "aclaracion_del_modelo")
                self._escribir_json_atomico(manifiesto, estado)
                return pregunta
            return "No pude aislar el cambio en una sola pieza. No he modificado el proyecto."
        coincidencias = contenido.count(buscar)
        if coincidencias != 1:
            self._registrar_busqueda_edicion(estado, pedido, destino, "fragmento_no_unico")
            self._escribir_json_atomico(manifiesto, estado)
            return (f"El fragmento de «{destino.get('nombre')}» aparece {coincidencias} veces. "
                    "No he modificado el proyecto porque el destino no es único.")

        nuevo = contenido.replace(buscar, reemplazar, 1)
        if relativo == "src/app.json":
            plan_texto = None
            try:
                with open(estado.get("especificacion"), "r", encoding="utf-8") as fuente:
                    candidato = fuente.read()
                if re.match(r"^\s*#\s*especificaci[oó]n\s*:", candidato, re.IGNORECASE):
                    plan_texto = candidato
            except (OSError, TypeError):
                pass
            if not plan_texto:
                self._registrar_busqueda_edicion(estado, pedido, destino, "plan_no_encontrado")
                self._escribir_json_atomico(manifiesto, estado)
                return ("No encontré el plan aprobado de esta app. "
                        "No he modificado el proyecto para no introducir datos sin procedencia.")
            editado = self._leer_json_incrustado(nuevo)
            if isinstance(editado, dict):
                editado = _normalizar_checkout_app(_completar_kit_app(
                    _sanear_esquema_app(_normalizar_ids_app(editado)), plan_texto))
            normalizado, errores_app = validar_app(editado, plan_texto=plan_texto)
            if errores_app:
                self._registrar_busqueda_edicion(estado, pedido, destino, "app_json_invalido")
                self._escribir_json_atomico(manifiesto, estado)
                return "El cambio no conserva el contrato de la app. No he modificado el proyecto."
            nuevo = json.dumps(normalizado, ensure_ascii=False, indent=1)
        respaldo = ruta + ".dark_bak"
        try:
            shutil.copy2(ruta, respaldo)
            self._escribir_texto_atomico(ruta, nuevo)
        except OSError as error:
            return f"No pude guardar el cambio: {error}"

        revision = None
        if estado.get("tipo") == "app_react":
            puede, motivo = self._presupuesto_para_build()
            prueba_datos = (self._comando_npm(carpeta, "probar", 120) if puede
                            else {"ok": False, "error": motivo})
            compilacion = (self._comando_npm(carpeta, "compilar", 240)
                           if prueba_datos["ok"] else
                           {"ok": False, "error": "fallaron las pruebas del motor de datos: "
                            + prueba_datos["error"]})
            if not compilacion["ok"]:
                shutil.copy2(respaldo, ruta)
                try:
                    os.remove(respaldo)
                except OSError:
                    pass
                self._registrar_busqueda_edicion(estado, pedido, destino, "build_revertido")
                self._escribir_json_atomico(manifiesto, estado)
                return ("El cambio no pasó la compilación de React y lo restauré. "
                        f"Motivo: {compilacion['error'][:240]}")
            esp = self._es_especificacion(estado.get("especificacion"))
            if esp is not None:
                revision = self._revisar_app_compilada(esp, carpeta)
        elif estado.get("tipo") == "inmersivo":
            ruta_html = os.path.join(carpeta, "index.html")
            esp = self._es_especificacion(estado.get("especificacion"))
            if esp is not None:
                revision = self._revisar_visualmente(esp, ruta_html)

        if relativo == "src/app.json":
            try:
                with open(ruta, "r", encoding="utf-8") as fuente:
                    estado["composicion"] = json.load(fuente)
                estado["mapa"] = self._mapa_app(estado["composicion"])
            except (OSError, ValueError):
                pass
        self._registrar_busqueda_edicion(estado, pedido, destino, "aplicado")
        estado.pop("pendiente_edicion", None)
        estado.setdefault("cambios_puntuales", []).append({
            "peticion": pedido[:300], "pieza": destino.get("nombre"),
            "archivo": relativo, "actualizado": datetime.datetime.now().isoformat(),
            "revision": revision,
        })
        estado["cambios_puntuales"] = estado["cambios_puntuales"][-10:]
        try:
            self._escribir_json_atomico(manifiesto, estado)
        except OSError as error:
            shutil.copy2(respaldo, ruta)
            return ("Apliqué el cambio, pero no pude guardar el mapa del proyecto; "
                    f"restauré el archivo original. Motivo: {error}")
        try:
            os.remove(respaldo)
        except OSError:
            pass
        if revision and revision.get("hallazgos"):
            return (f"Apliqué el cambio en «{destino.get('nombre')}» ({relativo}). "
                    "La revisión dejó pendientes: "
                    + "; ".join(revision["hallazgos"][:3]))
        if estado.get("tipo") == "app_react":
            return (f"Apliqué el cambio en «{destino.get('nombre')}» ({relativo}) "
                    "y React compiló correctamente.")
        if revision and revision.get("revisado"):
            return (f"Apliqué el cambio en «{destino.get('nombre')}» ({relativo}) "
                    "y la revisión visual terminó.")
        return (f"Apliqué el cambio en «{destino.get('nombre')}» ({relativo}) "
                "y comprobé que el fragmento afectado era único.")

    @staticmethod
    def _manifiesto(carpeta):
        try:
            with open(os.path.join(carpeta, ".dark_project.json"), "r", encoding="utf-8") as fuente:
                estado = json.load(fuente)
        except (OSError, ValueError):
            return {}
        return estado if isinstance(estado, dict) else {}

    def _carpeta_proyecto_aislada(self, destino, nombre, huella):
        """Reserva una carpeta nueva; solo reanuda una incompleta idéntica."""
        raiz = os.path.abspath(self._resolver_ruta(destino))
        os.makedirs(raiz, exist_ok=True)
        base = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(nombre or "proyecto").lower())
        base = base.strip("_- ") or "proyecto"
        candidato = os.path.join(raiz, base)
        if os.path.isdir(candidato):
            try:
                with open(os.path.join(candidato, ".dark_project.json"),
                          "r", encoding="utf-8") as f:
                    estado = json.load(f)
                if (estado.get("huella") == huella
                        and estado.get("estado") in ("en_progreso", "fallido")):
                    return candidato
            except (OSError, ValueError, AttributeError):
                pass
        else:
            try:
                os.mkdir(candidato)
                return candidato
            except FileExistsError:
                pass
        for hermana in sorted(os.listdir(raiz), reverse=True):      # la misma, empezada cuando ese nombre ya estaba cogido
            if re.fullmatch(re.escape(base) + r"_\d{8}_\d{6}(?:_\d+)?", hermana):
                estado = self._manifiesto(os.path.join(raiz, hermana))
                if estado.get("huella") == huella and estado.get("estado") in ("en_progreso", "fallido"):
                    return os.path.join(raiz, hermana)
        sello = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        indice = 1
        while True:
            sufijo = f"_{sello}" if indice == 1 else f"_{sello}_{indice}"
            candidato = os.path.join(raiz, base + sufijo)
            try:
                os.mkdir(candidato)
                return candidato
            except FileExistsError:
                indice += 1

    def generar_proyecto_completo(self, descripcion, nombre_sugerido,
                                   ruta_destino, contenido_md_path=None):
        """Orquesta: planner -> generación por archivo -> ensamblado.

        Si `contenido_md_path` apunta a un .md generado por el
        especialista de tareas, se carga y se usa como fuente de
        contenido para las secciones HTML.
        """
        self._modelos_usados.clear()
        contenido_md = {}
        if contenido_md_path:
            ruta_md = self._resolver_ruta(contenido_md_path)
            if os.path.isfile(ruta_md):
                contenido_md = self._leer_contenido_md(ruta_md)
                if contenido_md is None:
                    return f"No pude leer el documento de contenido: {ruta_md}"
                print(f"[Código] contenido.md cargado: "
                      f"{len(contenido_md)} secciones desde {ruta_md}")

        plan = self._planificar_proyecto(descripcion, nombre_sugerido,
                                          contenido_md=contenido_md)
        if plan is None:
            print(f"[Código] planner falló, cayendo a single-call")
            self._liberar_coder()
            if contenido_md:
                return ("No pude planificar el proyecto sin perder el documento "
                        "de contenido. Puede intentarlo de nuevo.")
            return None

        nombre_proyecto = plan["nombre_proyecto"]
        huella = self._huella_proyecto(descripcion, nombre_proyecto,
                                       contenido_md_path)
        carpeta = self._carpeta_proyecto_aislada(
            ruta_destino, nombre_proyecto, huella)
        estado_path = os.path.join(carpeta, ".dark_project.json")
        self._escribir_json_atomico(estado_path, {
            "version": 1, "nombre_proyecto": nombre_proyecto,
            "huella": huella, "estado": "en_progreso",
            "actualizado": datetime.datetime.now().isoformat(),
            "archivos": [a["path"] for a in plan["archivos"]],
        })
        self.ultima_carpeta_proyecto = carpeta

        print(f"[Código] Proyecto: {carpeta}")

        for arch in plan["archivos"]:
            print(f"[Código] Generando {arch['path']}...")
            try:
                resultado = self._generar_archivo(
                    descripcion, arch, carpeta,
                    contenido_md=contenido_md,
                    plan_archivos=plan["archivos"],
                )
            except Exception as error:
                print(f"[Código] error generando {arch['path']}: {error}")
                resultado = None
            if resultado is None:
                self._escribir_json_atomico(estado_path, {
                    "version": 1, "nombre_proyecto": nombre_proyecto,
                    "huella": huella, "estado": "fallido",
                    "actualizado": datetime.datetime.now().isoformat(),
                    "archivos": [a["path"] for a in plan["archivos"]],
                })
                self._liberar_coder()
                return {
                    "ok": False,
                    "mensaje": f"Falló generando {arch['path']}",
                    "error": f"No se pudo completar el archivo {arch['path']}",
                }

        resumen_img = ""
        try:
            urls_usuario = self._extraer_urls(
                descripcion, *contenido_md.values())
            resumen_img = self._resolver_imagenes_proyecto(
                carpeta, nombre_proyecto.replace("_", " "), urls_usuario)
        except Exception as error:
            print(f"[Código] imágenes: paso omitido por error: {error}")

        self._escribir_json_atomico(estado_path, {
            "version": 1, "nombre_proyecto": nombre_proyecto,
            "huella": huella, "estado": "completo",
            "tipo": "codigo",
            "imagenes": self._buscador_imagenes.informe(),
            "actualizado": datetime.datetime.now().isoformat(),
            "archivos": [a["path"] for a in plan["archivos"]],
            "mapa": self._mapa_archivos_proyecto(
                carpeta, [a["path"] for a in plan["archivos"]]),
        })
        self._registrar_ultimo_proyecto(carpeta)
        self._liberar_coder()
        return (f"Proyecto '{nombre_proyecto}' generado en {carpeta} "
                f"({len(plan['archivos'])} archivos)." + resumen_img)

    def _generar_archivo_simple(self, tarea, nombre_archivo, extension, carpeta):
        """Genera un único archivo con el Coder (o el fallback online)."""
        self._modelos_usados.clear()
        instruccion_python = ""
        if extension.lower().lstrip(".") in {"py", "python"}:
            instruccion_python = (
                "PROHIBIDO usar comandos de Jupyter como !pip o !ls. "
                "En Python, usa subprocess.run([sys.executable, '-m', "
                "'pip', 'install', 'paquete']) o maneja ImportError.\n"
            )
        prompt = (
            f"Genera el código solicitado. Empieza directamente con el "
            f"primer token del archivo.\n\n"
            f"Lenguaje/Extensión: {extension}\n"
            f"{instruccion_python}"
            + (_REGLA_IMAGENES if extension.lower().lstrip(".") in
               {"html", "htm", "css"} else "")
            + f"Descripción:\n{tarea}"
        )

        max_tokens = _MAX_TOKENS_POR_LENGUAJE.get(extension, 2500)

        ok, texto = self._llamar_online(
            prompt, _SYSTEM_CODIGO, extension, max_tokens=max_tokens)
        if not ok:
            ok, texto = self._llamar_ollama(
                self.coder_model, _SYSTEM_CODIGO, prompt,
                num_ctx=CODER_NUM_CTX, max_tokens=max_tokens,
                temperature=0.2, timeout=900,
            )
            if not ok:
                self._liberar_coder()
                return f"No pude generar el código: {texto}"

        codigo = self._extraer_codigo(texto, extension=extension)
        if not codigo:
            self._liberar_coder()
            return "El modelo devolvió una respuesta vacía."

        nombre = self._sanear_nombre(nombre_archivo, default="codigo_generado")
        ext = self._sanear_extension(extension, default="py")
        os.makedirs(carpeta, exist_ok=True)
        ruta_abs = os.path.join(carpeta, f"{nombre}.{ext}")
        with open(ruta_abs, "w", encoding="utf-8") as f:
            f.write(codigo)

        resumen_img = ""
        if ext in ("html", "htm"):
            try:
                tema = _normalizar_consulta(tarea)[:60]
                self._buscador_imagenes.reiniciar()
                nuevo, n = self._reescribir_imagenes(
                    codigo, ruta_abs, tema, self._extraer_urls(tarea),
                    self._buscador_imagenes, os.path.join(carpeta, "imagenes"),
                    set())
                if n:
                    if self._buscador_imagenes.creditos:
                        m = re.search(r"</body>", nuevo, re.IGNORECASE)
                        bloque = self._bloque_creditos(
                            self._buscador_imagenes.creditos, con_estilo=True)
                        if m:
                            nuevo = nuevo[:m.start()] + bloque + "\n" + nuevo[m.start():]
                    self._escribir_texto_atomico(ruta_abs, nuevo)
                resumen_img = self._resumen_imagenes(self._buscador_imagenes)
            except Exception as error:
                print(f"[Código] imágenes: paso omitido por error: {error}")

        self.ultima_carpeta_proyecto = carpeta
        estado_path = os.path.join(carpeta, ".dark_project.json")
        archivos = [os.path.basename(ruta_abs)]
        estado = {
            "version": 1, "nombre_proyecto": nombre, "estado": "completo",
            "tipo": "codigo", "actualizado": datetime.datetime.now().isoformat(),
            "archivos": archivos,
            "mapa": self._mapa_archivos_proyecto(carpeta, archivos),
        }
        self._escribir_json_atomico(estado_path, estado)
        self._registrar_ultimo_proyecto(carpeta)
        self._liberar_coder()
        return f"Código guardado en {ruta_abs}." + resumen_img

    # =================================================================
    # IMÁGENES REALES — paso determinista sobre cualquier proyecto
    # =================================================================

    @staticmethod
    def _extraer_urls(*textos):
        """URLs que el usuario escribió a propósito: no se tocan."""
        urls = set()
        for texto in textos:
            for u in re.findall(r"https?://[^\s\"'()<>\\\]]+", str(texto or "")):
                urls.add(u.rstrip(".,;:!?"))
        return urls

    @staticmethod
    def _atributo_html(tag, nombre):
        m = re.search(
            rf'(?<![\w-]){re.escape(nombre)}\s*=\s*(?:"([^"]*)"|\'([^\']*)\')',
            tag, re.IGNORECASE)
        if not m:
            return None
        return m.group(1) if m.group(1) is not None else m.group(2)

    @staticmethod
    def _poner_atributo(tag, nombre, valor):
        valor = html_lib.escape(str(valor), quote=True)
        patron = re.compile(
            rf'((?<![\w-]){re.escape(nombre)}\s*=\s*)(?:"[^"]*"|\'[^\']*\')',
            re.IGNORECASE)
        if patron.search(tag):
            return patron.sub(lambda m: f'{m.group(1)}"{valor}"', tag, count=1)
        return re.sub(r"<img\b", lambda m: f'<img {nombre}="{valor}"', tag,
                      count=1, flags=re.IGNORECASE)

    @staticmethod
    def _quitar_atributo(tag, nombre):
        return re.sub(
            rf'\s+(?<![\w-]){re.escape(nombre)}\s*=\s*(?:"[^"]*"|\'[^\']*\')',
            "", tag, flags=re.IGNORECASE)

    @staticmethod
    def _url_es_imagen(url):
        """True si la URL remota es (o parece) una imagen que hay que reemplazar."""
        u = "https:" + url if url.startswith("//") else url
        try:
            p = urlparse(u)
        except ValueError:
            return False
        host = (p.hostname or "").lower()
        if any(host == h or host.endswith("." + h) for h in _HOSTS_NO_TOCAR):
            return False
        if any(host == h or host.endswith("." + h) for h in _HOSTS_IMAGEN_FALSA):
            return True
        return os.path.splitext(p.path)[1].lower() in _EXT_IMAGEN

    @staticmethod
    def _consulta_para_url(contexto, url, tema):
        """Deduce qué foto pedir para una URL de CSS/JS. Devuelve (consulta, grande)."""
        remoto = url.startswith(("http://", "https://", "//"))
        stem = os.path.splitext(os.path.basename(unquote(urlparse(url).path)))[0]
        palabras = re.sub(r"[-_.]+", " ", stem).strip()
        if not remoto and palabras:
            # url('imagenes/cosmetics-hero.jpg'): el nombre describe la foto
            consulta = palabras if len(palabras.split()) >= 2 else f"{tema} {palabras}"
        else:
            selectores = list(re.finditer(r"([.#]?[A-Za-z][\w-]*)\s*\{", contexto[-300:]))
            sel = (re.sub(r"[-_.#]+", " ", selectores[-1].group(1)).strip()
                   if selectores else "")
            consulta = f"{tema} {sel}".strip()
        grande = bool(re.search(
            r"\b(hero|banner|background|cover|portada|fondo|bg|header)\b",
            consulta, re.IGNORECASE))
        return consulta, grande

    @staticmethod
    def _bloque_creditos(creditos, con_estilo):
        items = []
        for c in creditos:
            texto = html_lib.escape(c.get("texto", ""))
            url = c.get("url", "")
            if url.startswith(("http://", "https://")):
                texto = (f'<a href="{html_lib.escape(url, quote=True)}" '
                         f'target="_blank" rel="noopener noreferrer">{texto}</a>')
            items.append(f"<li>{texto}</li>")
        estilo = (' style="max-width:900px;margin:1rem auto;padding:0 1rem;'
                  'font:12px/1.5 system-ui,sans-serif;opacity:.75"'
                  if con_estilo else "")
        return (f'<details class="creditos-imagenes"{estilo}>'
                "<summary>Créditos de las imágenes</summary><ul>"
                + "".join(items) + "</ul></details>")

    def _reescribir_imagenes(self, texto, ruta_archivo, tema, permitidas,
                             buscador, raiz_img, nombres):
        """Reemplaza imágenes inventadas/ausentes de UN archivo. (nuevo, n)."""
        carpeta_archivo = os.path.dirname(ruta_archivo)
        bajo = ruta_archivo.lower()
        es_html = bajo.endswith((".html", ".htm"))
        es_css = bajo.endswith(".css")
        cambios = [0]

        def nueva(consulta, grande=False):
            consulta = _normalizar_consulta(consulta) or tema or "image"
            slug = self._sanear_nombre(
                unicodedata.normalize("NFKD", consulta).encode(
                    "ascii", "ignore").decode(), default="imagen")[:40]
            base, n = slug, 1
            while base in nombres:
                n += 1
                base = f"{slug}_{n}"
            nombres.add(base)
            destino = os.path.join(raiz_img, base)
            ruta = buscador.obtener(consulta, destino, "landscape", grande,
                                    consulta_respaldo=tema)
            if not ruta:
                ruta = buscador.respaldo_svg(destino, consulta)
            cambios[0] += 1
            return os.path.relpath(ruta, carpeta_archivo).replace(os.sep, "/")

        def necesita(url, comprobar_relativa):
            u = url.strip()
            if not u or u.startswith(("data:", "#", "var(", "blob:", "javascript:")):
                return False
            if u in permitidas:
                return False
            if u.startswith(("http://", "https://", "//")):
                return self._url_es_imagen(u)
            if comprobar_relativa:
                p = unquote(u.split("?")[0].split("#")[0])
                if os.path.splitext(p)[1].lower() in _EXT_IMAGEN:
                    return not os.path.exists(os.path.join(carpeta_archivo, p))
            return False

        def sub_img(m):
            tag = m.group(0)
            src = self._atributo_html(tag, "src")
            data_img = self._atributo_html(tag, "data-img")
            alt = self._atributo_html(tag, "alt") or ""
            if not (data_img or src is None or not src.strip()
                    or necesita(src, True)):
                return tag
            consulta = data_img or alt or tema
            rel = nueva(consulta)
            srcset = self._atributo_html(tag, "srcset") or ""
            tag = self._quitar_atributo(tag, "data-img")
            if "http" in srcset:
                tag = self._quitar_atributo(tag, "srcset")
            tag = self._poner_atributo(tag, "src", rel)
            if not alt:
                tag = self._poner_atributo(tag, "alt", consulta)
            if not re.search(r"(?<![\w-])loading\s*=", tag, re.IGNORECASE):
                tag = re.sub(r"\s*/?>$", ' loading="lazy">', tag)
            return tag

        def sub_css(m):
            comillas, url = m.group(1), m.group(2)
            if not necesita(url, comprobar_relativa=not bajo.endswith(".js")):
                return m.group(0)
            consulta, grande = self._consulta_para_url(
                m.string[:m.start()], url.strip(), tema)
            return f"url({comillas}{nueva(consulta, grande)}{comillas})"

        def sub_remota(m):
            url = m.group(0).rstrip(".,;")
            if not necesita(url, False):
                return m.group(0)
            ctx = (m.string[max(0, m.start() - 220):m.start()] + " "
                   + m.string[m.end():m.end() + 120])
            nombres_cerca = list(re.finditer(
                r'(?:nombre|name|title|titulo|alt)["\']?\s*[:=]\s*["\']([^"\']{2,60})["\']',
                ctx, re.IGNORECASE))
            consulta = nombres_cerca[-1].group(1) if nombres_cerca else tema
            return nueva(consulta) + m.group(0)[len(url):]

        if es_html:
            texto = _RE_IMG_TAG.sub(sub_img, texto)
        if es_html or es_css or bajo.endswith(".js"):
            texto = _RE_URL_CSS.sub(sub_css, texto)
        if es_html or bajo.endswith(".js"):
            texto = _RE_URL_REMOTA.sub(sub_remota, texto)
        return texto, cambios[0]

    @staticmethod
    def _resumen_imagenes(buscador):
        reales, respaldo = buscador.stats["reales"], buscador.stats["respaldo"]
        if not reales and not respaldo:
            return ""
        texto = f" Imágenes: {reales} reales descargadas"
        if respaldo:
            texto += f", {respaldo} de respaldo (SVG)"
        texto += "."
        problemas = buscador.problemas()
        if problemas and respaldo:
            texto += (" Qué falló: "
                      + "; ".join(f"{k} ({v})" for k, v in problemas.items()) + ".")
        if respaldo and not buscador.tiene_claves:
            texto += (" Para mejores fotos define PEXELS_API_KEY o "
                      "PIXABAY_API_KEY (son gratis).")
        return texto

    def _resolver_imagenes_proyecto(self, carpeta, tema, urls_permitidas=()):
        """Recorre html/css/js del proyecto, busca fotos reales, las descarga
        a imagenes/ y reescribe las referencias. Devuelve un resumen."""
        buscador = self._buscador_imagenes
        buscador.reiniciar()
        permitidas = set(urls_permitidas or ())
        tema = _normalizar_consulta(tema)
        raiz_img = os.path.join(carpeta, "imagenes")
        nombres = set()
        archivos = []
        for dirpath, dirnames, filenames in os.walk(carpeta):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "imagenes"]
            for nombre in sorted(filenames):
                if (not nombre.startswith(".")
                        and nombre.lower().endswith((".html", ".htm", ".css", ".js"))):
                    archivos.append(os.path.join(dirpath, nombre))
        paginas = []
        for ruta in archivos:
            try:
                with open(ruta, "r", encoding="utf-8") as f:
                    texto = f.read()
                nuevo, n = self._reescribir_imagenes(
                    texto, ruta, tema, permitidas, buscador, raiz_img, nombres)
                if nuevo != texto:
                    self._escribir_texto_atomico(ruta, nuevo)
                if ruta.lower().endswith((".html", ".htm")):
                    paginas.append(ruta)
            except Exception as error:
                print(f"[Código] imágenes: no pude procesar {ruta}: {error}")
        if buscador.creditos:
            bloque = self._bloque_creditos(buscador.creditos, con_estilo=True)
            for ruta in paginas:
                try:
                    with open(ruta, "r", encoding="utf-8") as f:
                        texto = f.read()
                    if "creditos-imagenes" in texto:
                        continue
                    m = re.search(r"</body>", texto, re.IGNORECASE)
                    if m:
                        self._escribir_texto_atomico(
                            ruta, texto[:m.start()] + bloque + "\n" + texto[m.start():])
                except Exception as error:
                    print(f"[Código] imágenes: no pude añadir créditos a {ruta}: {error}")
        return self._resumen_imagenes(buscador)

    # =================================================================
    # CATÁLOGO / TIENDA — el LLM aporta DATOS, una plantilla fija el código
    # =================================================================

    @staticmethod
    def _es_catalogo(descripcion):
        t = (descripcion or "").lower()
        if any(k in t for k in _KEYWORDS_NO_CATALOGO):
            return False
        return any(k in t for k in _KEYWORDS_CATALOGO)

    @staticmethod
    def _extraer_cantidad(descripcion):
        m = re.search(
            r"(\d{1,3})\s*(?:productos|artículos|articulos|ítems|items|referencias)",
            (descripcion or "").lower())
        return max(3, min(int(m.group(1)), 48)) if m else None

    @staticmethod
    def _extraer_contacto(descripcion):
        """Teléfono/correo que el USUARIO escribió; nunca se inventan."""
        texto = descripcion or ""
        correo = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", texto)
        whatsapp = ""
        for m in re.finditer(r"(?<![\w.])\+?\d[\d\s().-]{7,18}\d(?![\w])", texto):
            digitos = re.sub(r"\D", "", m.group(0))
            if 9 <= len(digitos) <= 15:
                whatsapp = digitos
                break
        return {"email": correo.group(0) if correo else "", "whatsapp": whatsapp}

    def _llamar_json(self, prompt, system, max_tokens=2500):
        """JSON de un LLM: OnlineCoder primero, Núcleo local de respaldo."""
        fuentes = (
            lambda: self._llamar_online(prompt, system, "json", max_tokens=max_tokens),
            lambda: self._llamar_ollama(
                self.nucleo_model, system, prompt, num_ctx=NUCLEO_NUM_CTX,
                max_tokens=max_tokens, temperature=0.4, timeout=240),
        )
        for fuente in fuentes:
            ok, texto = fuente()
            if ok and isinstance(texto, str) and texto.strip():
                datos = self._leer_json_incrustado(sin_razonamiento(texto))
                if isinstance(datos, dict):
                    return datos
            print(f"[Código] respuesta JSON no válida ({texto if not ok else 'formato'}); "
                  "probando la siguiente fuente.")
        return None

    @classmethod
    def _sanear_meta(cls, datos, descripcion):
        if not isinstance(datos, dict):
            return None

        def txt(clave, maximo):
            return re.sub(r"\s+", " ", str(datos.get(clave) or "")).strip()[:maximo]

        marca = txt("marca", 40)
        if not marca:
            return None
        # Si el usuario escribió la marca en su petición, se usa tal cual
        exacta = re.search(re.escape(marca), descripcion or "", re.IGNORECASE)
        if exacta:
            marca = exacta.group(0)
        moneda = str(datos.get("moneda") or "").strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", moneda):
            moneda = ("COP" if re.search(r"\b(pesos|cop)\b", (descripcion or "").lower())
                      else "USD")
        categorias, ids = [], set()
        brutas = datos.get("categorias")
        for n, c in enumerate(brutas[:6] if isinstance(brutas, list) else [], 1):
            nombre = str(c.get("nombre") if isinstance(c, dict) else c or "").strip()[:40]
            if not nombre:
                continue
            base = cls._id_seguro(nombre, n)
            cid, k = base, 2
            while cid in ids or cid == "todos":
                cid, k = f"{base}_{k}", k + 1
            ids.add(cid)
            categorias.append({"id": cid, "nombre": nombre})
        if not categorias:
            categorias = [{"id": "destacados", "nombre": "Destacados"}]
        primario = _hex_valido(datos.get("color_primario"), "#2f6f5e")
        for _ in range(8):  # se usa como texto sobre fondo blanco: que no sea claro
            if _luminancia(primario) <= 0.45:
                break
            primario = _oscurecer(primario, 0.85)
        return {
            "marca": marca,
            "eslogan": txt("eslogan", 90) or f"Bienvenido a {marca}",
            "sobre": txt("sobre", 500),
            "tema_imagenes": _normalizar_consulta(txt("tema_imagenes", 60)),
            "hero_query": _normalizar_consulta(txt("hero_query", 60)),
            "color_primario": primario,
            "color_acento": _hex_valido(datos.get("color_acento"), "#d99a2b"),
            "moneda": moneda,
            "categorias": categorias,
        }

    def _catalogo_meta(self, descripcion):
        prompt = (
            "Diseña la identidad y las categorías de una tienda/catálogo web a "
            "partir de esta petición.\n\n"
            "Responde SOLO con JSON válido con este formato EXACTO:\n"
            "{\n"
            '  "marca": "nombre de la tienda",\n'
            '  "eslogan": "frase corta",\n'
            '  "sobre": "párrafo de 2-3 frases sobre la tienda",\n'
            '  "tema_imagenes": "english keywords for photos, e.g. natural cosmetics makeup",\n'
            '  "hero_query": "english keywords for the main banner photo",\n'
            '  "color_primario": "#rrggbb",\n'
            '  "color_acento": "#rrggbb",\n'
            '  "moneda": "COP",\n'
            '  "categorias": [{"nombre": "Rostro"}, {"nombre": "Labios"}]\n'
            "}\n\n"
            "REGLAS:\n"
            "- Si la petición ya trae nombre de marca, úsalo EXACTO, con sus\n"
            "  mayúsculas (BellaVida, no bellavida); si no, invéntalo.\n"
            f"- 3 a 6 categorías, con nombres cortos en {en_que_idioma()}.\n"
            "- color_primario oscuro u oscuro-medio (se usa como texto sobre blanco),\n"
            "  coherente con el rubro. color_acento contrastante.\n"
            "- moneda: código ISO de 3 letras; COP si menciona pesos colombianos,\n"
            "  USD si no se indica nada.\n"
            "- NO incluyas teléfonos, correos ni direcciones.\n"
            "- NO inventes premios, certificaciones ni cifras en 'sobre'.\n\n"
            f"Petición del usuario:\n{descripcion[:1500]}"
        )
        return self._sanear_meta(self._llamar_json(prompt, _SYSTEM_PLANNER), descripcion)

    @staticmethod
    def _parsear_precio(valor, decimales):
        if isinstance(valor, bool):
            return None
        if isinstance(valor, (int, float)):
            n = float(valor)
        else:
            t = re.sub(r"[^\d.,]", "", str(valor or ""))
            if not t:
                return None
            if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", t):
                t = re.sub(r"[.,]", "", t)
            else:
                t = t.replace(",", ".")
            try:
                n = float(t)
            except ValueError:
                return None
        if not math.isfinite(n) or n <= 0 or n > 1e9:
            return None
        return int(round(n)) if decimales == 0 else round(n, 2)

    def _catalogo_productos(self, meta, categoria, cantidad, previos,
                            descripcion, decimales):
        """Una llamada pequeña por categoría (cabe en el contexto del 7B)."""
        prompt = (
            f"Tienda: {meta['marca']} — {meta['eslogan']}\n"
            f"Petición original del usuario:\n{descripcion[:600]}\n\n"
            f"Genera exactamente {cantidad} productos para la categoría "
            f"\"{categoria['nombre']}\".\n"
            "Responde SOLO con JSON válido:\n"
            '{"productos":[{"nombre":"...","descripcion":"...","precio":12345,'
            '"imagen_query":"..."}]}\n\n'
            "REGLAS:\n"
            f"- Moneda: {meta['moneda']}. 'precio' es un NÚMERO sin símbolo ni "
            "separador de miles (ej. 45000 o 12.5), realista para esa moneda "
            "y ese tipo de producto.\n"
            f"- nombre: específico, en {en_que_idioma()}, máximo 60 caracteres. "
            "Nada de 'Producto 1'. NO incluyas el nombre de la tienda ni la "
            "marca en el nombre del producto.\n"
            "- descripcion: UNA frase de máximo 110 caracteres sobre cómo es o "
            "para qué sirve. NO inventes certificaciones, premios, porcentajes, "
            "ingredientes médicos ni garantías.\n"
            "- imagen_query: 3 a 5 palabras EN INGLÉS que describan la FOTO del "
            "producto (ej: \"red lipstick tube\"). Cada producto, una "
            "descripción distinta y fotografiable.\n"
            + (f"- Ya existen estos productos, no los repitas: "
               f"{', '.join(previos[-25:])}\n" if previos else "")
        )
        datos = self._llamar_json(prompt, _SYSTEM_PLANNER, max_tokens=2200)
        brutos = datos.get("productos") if isinstance(datos, dict) else None
        vistos = {p.casefold() for p in previos}
        salida = []
        for p in (brutos if isinstance(brutos, list) else [])[:cantidad + 2]:
            if not isinstance(p, dict):
                continue
            nombre = re.sub(r"\s+", " ", str(p.get("nombre") or "")).strip()[:70]
            precio = self._parsear_precio(p.get("precio"), decimales)
            if len(nombre) < 2 or precio is None or nombre.casefold() in vistos:
                continue
            vistos.add(nombre.casefold())
            salida.append({
                "nombre": nombre,
                "descripcion": re.sub(r"\s+", " ", str(p.get("descripcion") or "")).strip()[:140],
                "precio": precio,
                "imagen_query": re.sub(
                    r"\s+", " ", _normalizar_consulta(
                        re.sub(re.escape(meta["marca"]), " ",
                               str(p.get("imagen_query") or nombre),
                               flags=re.IGNORECASE))).strip(),
            })
            if len(salida) >= cantidad:
                break
        return salida

    def _renderizar_catalogo(self, carpeta, meta, productos, hero_rel,
                             contacto, creditos):
        """Escribe index.html, styles.css y script.js desde las plantillas."""
        marca = meta["marca"]
        moneda = meta["moneda"]
        whatsapp = contacto.get("whatsapp", "")
        if len(whatsapp) == 10 and whatsapp.startswith("3") and moneda == "COP":
            whatsapp = "57" + whatsapp
        correo = contacto.get("email", "")
        datos = {
            "marca": marca, "moneda": moneda,
            "locale": _LOCALES_MONEDA.get(moneda, "es"),
            "decimales": 0 if moneda in _MONEDAS_SIN_DECIMALES else 2,
            "whatsapp": whatsapp, "email": correo,
            "categorias": meta["categorias"],
            "productos": [{k: p[k] for k in
                           ("id", "nombre", "categoria", "descripcion", "precio", "imagen")}
                          for p in productos],
        }
        datos_js = (json.dumps(datos, ensure_ascii=False)
                    .replace("</", "<\\/")
                    .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))

        botones = []
        if whatsapp:
            botones.append(f'<a class="btn" href="https://wa.me/{whatsapp}" '
                           'target="_blank" rel="noopener">Escríbenos por WhatsApp</a>')
        if correo:
            botones.append(f'<a class="btn sec" href="mailto:{html_lib.escape(correo, quote=True)}">'
                           f'{html_lib.escape(correo)}</a>')
        seccion_contacto = nav_contacto = ""
        if botones:
            nav_contacto = '\n            <a href="#contacto">Contacto</a>'
            seccion_contacto = (
                '\n\n        <section id="contacto" class="seccion contacto">\n'
                "            <h2>Contacto</h2>\n"
                '            <div class="contacto-botones">'
                + " ".join(botones) + "</div>\n        </section>")

        sobre = meta["sobre"] or (f"En {marca} seleccionamos cada producto con "
                                  "cuidado para ofrecerte lo mejor de nuestro catálogo.")
        primario = meta["color_primario"]
        if hero_rel and not hero_rel.lower().endswith(".svg"):
            hero_fondo = ("linear-gradient(rgba(10,12,16,.5),rgba(10,12,16,.5)), "
                          f"url('{hero_rel}')")
        else:
            hero_fondo = f"linear-gradient(135deg,{primario},{_oscurecer(primario, .55)})"

        esc = lambda s: html_lib.escape(str(s), quote=True)
        html = (_PLANTILLA_CATALOGO_HTML
                .replace("__TITULO__", esc(f"{marca} | Catálogo"))
                .replace("__DESCRIPCION__", esc(meta["eslogan"]))
                .replace("__MARCA__", html_lib.escape(marca))
                .replace("__ESLOGAN__", html_lib.escape(meta["eslogan"]))
                .replace("__SOBRE__", html_lib.escape(sobre))
                .replace("__ANIO__", str(datetime.date.today().year))
                .replace("__NAV_CONTACTO__", nav_contacto)
                .replace("__SECCION_CONTACTO__", seccion_contacto))
        html = _rotulos_catalogo(pagina_en_su_idioma({"index.html": html}).get("index.html", html))
        if creditos:
            bloque = self._bloque_creditos(creditos, con_estilo=False)
            html = html.replace("    </footer>", f"        {bloque}\n    </footer>", 1)
        css = (_PLANTILLA_CATALOGO_CSS
               .replace("__PRIMARIO__", primario)
               .replace("__SOBRE_PRIMARIO__", _color_sobre(primario))
               .replace("__ACENTO__", meta["color_acento"])
               .replace("__HERO_FONDO__", hero_fondo))
        js = _rotulos_catalogo(_PLANTILLA_CATALOGO_JS).replace("__DATOS__", datos_js)
        self._escribir_texto_atomico(os.path.join(carpeta, "index.html"), html)
        self._escribir_texto_atomico(os.path.join(carpeta, "styles.css"), css)
        self._escribir_texto_atomico(os.path.join(carpeta, "script.js"), js)

    def _generar_catalogo(self, descripcion, nombre_sugerido, ruta_destino):
        meta = self._catalogo_meta(descripcion)
        if meta is None:
            print("[Código] catálogo: no obtuve identidad/categorías válidas")
            return None
        decimales = 0 if meta["moneda"] in _MONEDAS_SIN_DECIMALES else 2
        total = self._extraer_cantidad(descripcion)
        por_categoria = (max(2, min(8, math.ceil(total / len(meta["categorias"]))))
                         if total else 6)
        print(f"[Código] catálogo '{meta['marca']}': {len(meta['categorias'])} "
              f"categorías, ~{por_categoria} productos cada una")

        productos, previos = [], []
        for categoria in meta["categorias"]:
            nuevos = self._catalogo_productos(
                meta, categoria, por_categoria, previos, descripcion, decimales)
            for p in nuevos:
                p["categoria"] = categoria["id"]
                productos.append(p)
                previos.append(p["nombre"])
            print(f"[Código]   {categoria['nombre']}: {len(nuevos)} productos")
        if len(productos) < 3:
            print("[Código] catálogo: muy pocos productos válidos")
            return None
        usadas = {p["categoria"] for p in productos}
        meta["categorias"] = [c for c in meta["categorias"] if c["id"] in usadas]
        for i, p in enumerate(productos, 1):
            p["id"] = f"p{i:02d}"

        nombre = self._sanear_nombre(nombre_sugerido, default="")
        if nombre in ("", "proyecto", "codigo_generado"):
            nombre = self._sanear_nombre(meta["marca"], default="catalogo")
        huella = self._huella_proyecto(descripcion, nombre, None)
        carpeta = self._carpeta_proyecto_aislada(ruta_destino, nombre, huella)
        estado_path = os.path.join(carpeta, ".dark_project.json")
        archivos = ["index.html", "styles.css", "script.js"]

        def guardar_estado(estado):
            datos_estado = {
                "version": 1, "nombre_proyecto": nombre, "huella": huella,
                "estado": estado, "tipo": "catalogo",
                "imagenes": self._buscador_imagenes.informe(),
                "actualizado": datetime.datetime.now().isoformat(),
                "archivos": archivos}
            if estado == "completo":
                datos_estado["mapa"] = self._mapa_archivos_proyecto(carpeta, archivos)
            self._escribir_json_atomico(estado_path, datos_estado)

        guardar_estado("en_progreso")
        self.ultima_carpeta_proyecto = carpeta
        print(f"[Código] Proyecto: {carpeta}")

        try:
            buscador = self._buscador_imagenes
            buscador.reiniciar()
            raiz_img = os.path.join(carpeta, "imagenes")
            tema = meta["tema_imagenes"] or _normalizar_consulta(meta["marca"])
            ruta_hero = buscador.obtener(
                meta["hero_query"] or tema, os.path.join(raiz_img, "hero"),
                "landscape", True, consulta_respaldo=tema)
            hero_rel = ("imagenes/" + os.path.basename(ruta_hero)) if ruta_hero else None
            for p in productos:
                destino = os.path.join(raiz_img, p["id"])
                ruta = buscador.obtener(p["imagen_query"], destino, "square",
                                        False, consulta_respaldo=tema)
                if not ruta:
                    ruta = buscador.respaldo_svg(destino, p["nombre"],
                                                 meta["color_primario"])
                p["imagen"] = "imagenes/" + os.path.basename(ruta)
            self._renderizar_catalogo(
                carpeta, meta, productos, hero_rel,
                self._extraer_contacto(descripcion), buscador.creditos)
        except Exception:
            guardar_estado("fallido")
            raise
        guardar_estado("completo")
        self._registrar_ultimo_proyecto(carpeta)
        return (f"Catálogo '{meta['marca']}' generado en {carpeta} "
                f"({len(productos)} productos en {len(meta['categorias'])} "
                "categorías). Ábrelo con index.html."
                + self._resumen_imagenes(self._buscador_imagenes))

    def generar_catalogo_completo(self, descripcion, nombre_sugerido, ruta_destino):
        """Catálogo/tienda con datos del LLM + plantilla fija. None si falla."""
        self._modelos_usados.clear()
        try:
            return self._generar_catalogo(descripcion, nombre_sugerido, ruta_destino)
        except Exception as error:
            print(f"[Código] catálogo falló: {error}")
            return None
        finally:
            self._liberar_coder()

    # =================================================================
    # Tools expuestas al Núcleo
    # =================================================================

    # =================================================================
    # WEB INMERSIVA (kit del coder, docs/plan-coder-v2.md, Fase 3)
    # El coder no programa el mundo 3D: lo compone. El modelo escribe un JSON
    # (estaciones, objetos, fichas, paleta, tipografía y sonido) que valida
    # `contratos.especialista.validar_mundo`, y el motor del kit lo pone en escena.
    # =================================================================

    @staticmethod
    def _es_especificacion(ruta):
        """¿El MD es una especificación aprobada por el planificador (y no contenido)?"""
        try:
            with open(ruta, "r", encoding="utf-8") as fuente:
                texto = fuente.read()
        except OSError:
            return None
        if not re.match(r"^\s*#\s*especificaci[oó]n\s*:", texto, re.IGNORECASE):
            return None
        esp = leer_especificacion(texto)
        return esp if len([c for c in esp.secciones if esp.seccion(c)]) >= 5 else None

    _VARIEDAD_MAX_PROYECTOS = 24

    def _leer_variedad_previa(self, excluir_huella=None):
        """Firmas (objeto:variante) de otras webs inmersivas recientes, para no repetirlas."""
        try:
            with open(self._ruta_variedad, "r", encoding="utf-8") as fuente:
                entradas = json.load(fuente)
        except (OSError, ValueError):
            return []
        if not isinstance(entradas, list):
            return []
        return [e for e in entradas if isinstance(e, dict) and e.get("huella") != excluir_huella]

    def _anotar_variedad(self, huella, mundo):
        """Guarda la firma de este mundo; rehacer la misma web reemplaza su entrada."""
        entradas = [e for e in self._leer_variedad_previa() if e.get("huella") != huella]
        firma = sorted({f"{e['objeto']['tipo']}:{e['objeto']['variante']}"
                        for e in mundo["estaciones"] if e["objeto"]["tipo"] != "ninguno"})
        entradas.append({"huella": huella, "firma": firma})
        entradas = entradas[-self._VARIEDAD_MAX_PROYECTOS:]
        try:
            self._escribir_json_atomico(self._ruta_variedad, entradas)
        except OSError as error:
            print(f"[Código] no pude guardar la variedad de mundos: {error}")

    def _leer_variedad_apps(self, excluir_huella=None):
        """Firmas de otras apps recientes; rehacer el mismo plan no cuenta como repetición."""
        try:
            with open(self._ruta_variedad_apps, "r", encoding="utf-8") as fuente:
                entradas = json.load(fuente)
        except (OSError, ValueError):
            return []
        if not isinstance(entradas, list):
            return []
        return [e for e in entradas if isinstance(e, dict)
                and e.get("huella") != excluir_huella and isinstance(e.get("firma"), str)]

    @staticmethod
    def _firma_variedad_app(app):
        """La combinación de decisiones visuales que ya permite el kit de apps."""
        fondo = "con 3D" if app.get("fondo3d") else "sin 3D"
        direccion = app.get("direccion_visual", {})
        paleta = direccion.get("paleta", {})
        return ":".join([
            app["personalidad"], app["navegacion"], fondo,
            direccion.get("densidad", "equilibrada"), direccion.get("cabecera", "division"),
            direccion.get("forma", "suave"), paleta.get("fondo", ""), paleta.get("texto", ""),
            paleta.get("acento", ""), paleta.get("linea", ""),
        ])

    def _anotar_variedad_app(self, huella, app):
        """Guarda la presentación elegida; una regeneración sustituye la firma anterior."""
        entradas = [e for e in self._leer_variedad_apps() if e.get("huella") != huella]
        entradas.append({"huella": huella, "firma": self._firma_variedad_app(app)})
        entradas = entradas[-self._VARIEDAD_MAX_PROYECTOS:]
        try:
            self._escribir_json_atomico(self._ruta_variedad_apps, entradas)
        except OSError as error:
            print(f"[Código] no pude guardar la variedad de apps: {error}")

    @staticmethod
    def _estimacion_trabajo(esp):
        """Da un rango prudente que cuenta con hasta tres revisiones."""
        claves = ("vision", "usuarios", "pantallas", "datos", "funcionalidades",
                  "visual", "stack", "criterios", "alcance")
        secciones = sum(bool(esp.seccion(clave)) for clave in claves)
        minimo, maximo = ((5, 10) if esp.stack() == "react" else
                          (3, 8) if esp.stack() == "inmersivo" else (2, 5))
        extra = max(0, secciones - 5)
        return minimo + extra // 2, maximo + extra

    @staticmethod
    def _resumen_supuestos(esp):
        supuestos = tuple(getattr(esp, "supuestos", lambda: ())())
        if not supuestos:
            return "No hubo supuestos marcados en el plan aprobado."
        texto = "; ".join(supuestos[:3])
        return "Supuse: " + texto + ("; y otros." if len(supuestos) > 3 else ".")

    @staticmethod
    def _resumen_pendientes(pendientes):
        limpios = list(dict.fromkeys(str(p).strip() for p in pendientes if str(p).strip()))
        return ("Quedó pendiente: " + "; ".join(limpios[:3]) + "."
                if limpios else "No quedaron hallazgos pendientes.")

    def _componer_mundo(self, esp, huella=None, hallazgos_revision=()):
        """Pide el JSON del mundo; si el contrato encuentra errores, se los devuelve una vez."""
        plan = "\n\n".join(
            f"{s.titulo}:\n{esp.sin_marcas(s.clave)}"
            for s in SECCIONES_ESPECIFICACION if esp.seccion(s.clave))
        variedad_previa = ""
        pares = sorted({par for e in self._leer_variedad_previa(huella)
                       for par in e.get("firma", ())})
        if pares:
            variedad_previa = (
                "\n\nCombinaciones objeto:variante usadas en otras webs recientes de D.A.R.K.; "
                "si el tema lo permite, elige otras para que esta web no se les parezca:\n- "
                + "\n- ".join(pares))
        pedido = (
            f"Plan aprobado de «{esp.titulo}»:\n\n{plan}\n\n"
            "Compón el mundo de esta web. Responde SOLO con el JSON, con esta forma:\n"
            f"{_FORMA_MUNDO}{variedad_previa}"
        )
        if hallazgos_revision:
            pedido += ("\n\nLa revisión anterior encontró estos problemas. Corrige el JSON "
                       "completo para resolverlos:\n- "
                       + "\n- ".join(_hallazgos_para_prompt(hallazgos_revision)))
        mundo, errores = None, ("sin respuesta del modelo",)
        original = pedido
        for _intento in range(3):
            ok, texto = self._llamar_online(pedido, _SYSTEM_MUNDO, "json", max_tokens=2600)
            if not ok:
                print(f"[Código] mundo inmersivo: el modelo no respondió ({texto})")
                if _fallo_llamada_fatal(texto) or self._proyecto_pausado():
                    return None, (texto,)
                mundo, errores = None, (f"el modelo no devolvió una respuesta válida: {texto}",)
                pedido = (original + "\n\nLa respuesta anterior no llegó completa. Responde "
                          "SOLO con el objeto JSON, con textos breves.")
                continue
            datos = self._leer_json_incrustado(texto)
            mundo, errores = validar_mundo(datos)
            if not errores:
                return mundo, ()
            print(f"[Código] mundo inmersivo con errores: {errores}")
            pedido = (
                f"{original}\n\nTu respuesta anterior:\n{texto[:6000]}\n\n"
                "Tenía estos errores; devuelve el JSON completo corregido:\n- "
                + "\n- ".join(e.removeprefix(ESTILO) for e in errores)
            )
        # Si lo que queda es solo de estilo, la web se entrega y el aviso se anota:
        # tirar el trabajo entero por una palabra es peor que señalarla.
        if mundo and errores and all(e.startswith(ESTILO) for e in errores):
            return mundo, errores
        return None, errores

    @staticmethod
    def _html_estaciones(mundo, creditos=()):
        esc = html_lib.escape
        bloques = []
        ultima = len(mundo["estaciones"]) - 1
        for i, e in enumerate(mundo["estaciones"]):
            indice = f'<div class="indice">{esc(e["indice"])}</div>' if e["indice"] else ""
            texto = f'<p>{esc(e["texto"])}</p>' if e["texto"] else ""
            # Las fotos también en HTML: sin WebGL se ven, y un lector de pantalla las nombra.
            fotos = [f for f in e["objeto"].get("fotos", []) if f.get("archivo")]
            if fotos:
                texto += '<ul class="fotos-html">' + "".join(
                    f'<li><figure><img src="{esc(f["archivo"], quote=True)}" alt="{esc(f["titulo"], quote=True)}" '
                    f'loading="lazy" /><figcaption>{esc(" · ".join(x for x in (f["titulo"], f.get("credito", "")) if x))}'
                    "</figcaption></figure></li>" for f in fotos) + "</ul>"
            if i == ultima and creditos:
                texto += f'<p class="creditos">Fotos: {esc(" · ".join(creditos))}</p>'
            if i == 0:
                # El espaciado amplio de la marca solo le sienta a un nombre corto.
                larga = " larga" if len(e["titulo"]) > 8 else ""
                bloques.append(
                    f'  <section class="estacion centro">{indice}'
                    f'<h1 class="marca{larga}" data-revuelve>{esc(e["titulo"])}</h1>{texto}'
                    '<button class="entrar" data-entrar>Entrar con sonido</button></section>')
                continue
            clase = "pie" if i == ultima else e.get("lado", "izquierda" if i % 2 else "derecha")
            llamada = ""
            if e.get("llamada"):
                llamada = (f'<a class="llamada" href="{esc(e["llamada"]["enlace"], quote=True)}">'
                           f'{esc(e["llamada"]["texto"])} <span aria-hidden="true">→</span></a>')
            bloques.append(
                f'  <section class="estacion {clase}">{indice}'
                f'<h2 data-revuelve>{esc(e["titulo"])}</h2>{texto}{llamada}</section>')
        return "\n".join(bloques)

    @staticmethod
    def _css_fuentes(tipografia):
        """Las @font-face de la tipografía elegida y las variables que lee el kit."""
        juego = _TIPOGRAFIAS_KIT[tipografia]
        reglas, archivos = [], []
        for familia, prefijo, pesos in juego["familias"]:
            for peso in pesos:
                archivo = f"{prefijo}-latin-{peso}-normal.woff2"
                archivos.append(archivo)
                reglas.append(
                    f'@font-face {{ font-family: "{familia}"; src: url("fuentes/{archivo}") '
                    f'format("woff2"); font-weight: {peso}; font-display: swap; }}')
        variables = (":root {\n"
                     f'  --fuente-ui: {juego["ui"]};\n'
                     f'  --fuente-mono: {juego["mono"]};\n'
                     f'  --fuente-titulo: {juego["titulo"]};\n'
                     f'  --peso-titulo: {juego["peso_titulo"]};\n}}')
        return "\n".join(reglas) + "\n" + variables + "\n", archivos

    def _comprimir_foto(self, ruta, destino_jpg):
        """La foto a un JPEG de tamaño web; devuelve su URI de datos.

        La URI es la que lee WebGL (desde file:// no puede leer el archivo); el
        JPEG queda al lado para la versión en HTML.
        """
        try:
            from PIL import Image
            with Image.open(ruta) as imagen:
                imagen = imagen.convert("RGB")
                imagen.thumbnail((1600, 1600))
                imagen.save(destino_jpg, "JPEG", quality=82, optimize=True, progressive=True)
            if os.path.abspath(ruta) != os.path.abspath(destino_jpg):
                os.remove(ruta)
        except Exception as error:
            print(f"[Código] no pude comprimir {ruta}: {error}; uso la original")
            shutil.move(ruta, destino_jpg)
        import base64
        with open(destino_jpg, "rb") as fuente:
            return "data:image/jpeg;base64," + base64.b64encode(fuente.read()).decode("ascii")

    def _preparar_fotos(self, carpeta, mundo):
        """Busca y descarga las fotos del mundo. Devuelve (datos por id, créditos, avisos).

        Una foto que no se encuentra se quita; un objeto que se queda con menos de
        dos pasa a «ninguno»: mejor cielo vacío que un hueco gris.
        """
        datos, creditos, avisos = {}, [], []
        buscador = self._buscador_imagenes
        for e in mundo["estaciones"]:
            objeto = e["objeto"]
            if objeto["tipo"] != "fotos":
                continue
            buenas = []
            for f in objeto.get("fotos", []):
                fid = f"f{len(datos) + 1}"
                antes = len(buscador.creditos)
                ruta = buscador.obtener(f["consulta"], os.path.join(carpeta, "fotos", f"{fid}_original"))
                if not ruta:
                    continue
                credito = buscador.creditos[-1]["texto"] if len(buscador.creditos) > antes else ""
                datos[fid] = self._comprimir_foto(ruta, os.path.join(carpeta, "fotos", f"{fid}.jpg"))
                f.update(id=fid, archivo=f"fotos/{fid}.jpg", credito=credito)
                if credito and credito not in creditos:
                    creditos.append(credito)
                buenas.append(f)
            objeto["fotos"] = buenas
            if len(buenas) < 2:
                avisos.append(f"no encontré fotos para «{e['titulo']}»")
                objeto.update(tipo="ninguno", variante="ninguno", fotos=[])
                # Lo poco que llegó tampoco viaja: ni sus datos, ni su archivo, ni su crédito.
                for f in buenas:
                    datos.pop(f["id"], None)
                    try:
                        os.remove(os.path.join(carpeta, f["archivo"]))
                    except OSError:
                        pass
                    if f["credito"] in creditos and not any(
                            g.get("credito") == f["credito"] for o in mundo["estaciones"]
                            for g in o["objeto"].get("fotos", [])):
                        creditos.remove(f["credito"])
        return datos, creditos, avisos

    def _ensamblar_inmersivo(self, carpeta, mundo):
        """Escribe la web en `carpeta`: index.html + kit/ (motor, estilos, fuentes, licencias)."""
        kit = os.path.join(carpeta, "kit")
        os.makedirs(os.path.join(kit, "fuentes"), exist_ok=True)
        if not mundo.get("semilla"):
            # Cada web, su azar: proporciones, giros y ruta distintos de las demás.
            import secrets
            mundo["semilla"] = secrets.randbelow(2 ** 31 - 1) + 1
        fotos, creditos, avisos = self._preparar_fotos(carpeta, mundo)
        script_fotos = ""
        if fotos:
            self._escribir_texto_atomico(
                os.path.join(kit, "fotos.js"),
                "window.FOTOS_DEL_MUNDO = " + json.dumps(fotos) + ";\n")
            script_fotos = '<script src="kit/fotos.js"></script>\n'

        # Figuras de la biblioteca: cada estación con una escribe su script (versión 1) y el estado
        # que la página sondea. Su id va en el JSON del mundo para que el motor sepa cuál montar.
        versiones_figuras = {}
        hay_pedidos = False
        for i, estacion in enumerate(mundo["estaciones"], 1):
            objeto = estacion["objeto"]
            if objeto["tipo"] != "figura":
                continue
            objeto["id"] = f"estacion{i}"
            figuras_kit.escribir_figura(kit, objeto["id"], figuras_kit.codigo_base(objeto["base"]), 1)
            versiones_figuras[objeto["id"]] = 1
            hay_pedidos = hay_pedidos or bool(objeto.get("pedido"))
        if versiones_figuras:
            # Con pedidos, el editor en segundo plano (lanzado después de entregar la web
            # en generar_web_inmersiva) es quien decide cuándo está terminado de verdad.
            figuras_kit.escribir_estado(kit, versiones_figuras, terminado=not hay_pedidos)

        origen = os.path.join(_KIT, "inmersivo")
        for nombre in ("inmersivo.min.js", "inmersivo.css"):
            shutil.copyfile(os.path.join(origen, nombre), os.path.join(kit, nombre))
        css, archivos = self._css_fuentes(mundo["tipografia"])
        self._escribir_texto_atomico(os.path.join(kit, "fuentes.css"), css)
        for archivo in archivos:
            shutil.copyfile(os.path.join(_KIT, "fuentes", archivo),
                            os.path.join(kit, "fuentes", archivo))
        # Las licencias viajan con lo que licencian (Three.js MIT, fuentes OFL).
        with open(os.path.join(origen, "LICENCIAS.txt"), encoding="utf-8") as a, \
                open(os.path.join(_KIT, "fuentes", "LICENCIAS.txt"), encoding="utf-8") as b:
            self._escribir_texto_atomico(os.path.join(kit, "LICENCIAS.txt"),
                                         a.read() + "\n\n" + b.read())
        with open(os.path.join(origen, "plantilla.html"), encoding="utf-8") as fuente:
            pagina = fuente.read()
        paleta = mundo["paleta"]
        # «</» dentro de un <script> lo cerraría: se escapa para el JSON incrustado.
        json_mundo = json.dumps(mundo, ensure_ascii=False, indent=1).replace("</", "<\\/")
        valores = {
            "idioma": html_lib.escape(mundo["idioma"]),
            "titulo": html_lib.escape(mundo["titulo"]),
            "descripcion": html_lib.escape(mundo["descripcion"], quote=True),
            "fondo": paleta["fondo"], "texto": paleta["texto"], "acento": paleta["acento"],
            "estaciones": self._html_estaciones(mundo, creditos),
            "mundo": json_mundo,
            "fotos_script": script_fotos,
        }
        pagina = re.sub(r"\{\{(\w+)\}\}", lambda m: valores[m.group(1)], pagina)
        self._escribir_texto_atomico(os.path.join(carpeta, "index.html"), pagina)
        return os.path.join(carpeta, "index.html"), avisos

    @_un_proyecto_a_la_vez
    def generar_web_inmersiva(self, esp, ruta_especificacion, ruta_destino):
        """Del plan aprobado a una web inmersiva lista para abrir con doble clic."""
        self._modelos_usados.clear()
        nombre = re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", esp.titulo)
                        .encode("ascii", "ignore").decode().lower()).strip("_") or "web"
        huella = self._huella_proyecto(esp.titulo, nombre, ruta_especificacion)
        carpeta = self._carpeta_proyecto_aislada(ruta_destino, nombre, huella)
        estado_path = os.path.join(carpeta, ".dark_project.json")
        estado = {"version": 1, "nombre_proyecto": nombre, "huella": huella, "tipo": "inmersivo",
                  "especificacion": ruta_especificacion, "estado": "en_progreso",
                  "actualizado": datetime.datetime.now().isoformat(),
                  "supuestos": list(esp.supuestos())}
        self._escribir_json_atomico(estado_path, estado)
        self.ultima_carpeta_proyecto = carpeta
        self._estado_proyecto_activo = estado
        self._ruta_estado_proyecto_activo = estado_path
        minimo, maximo = self._estimacion_trabajo(esp)
        self._fase_proyecto = "composición"
        self._informar_progreso(0, 4, f"Plan aprobado · estimación {minimo}–{maximo} min")
        self._buscador_imagenes.reiniciar()
        try:
            self._fase_proyecto = "composición"
            self._informar_progreso(1, 4, "Componiendo la web")
            mundo, errores = self._componer_mundo(esp, huella)
            if mundo is None:
                if estado.get("estado") == "pausado_cuota_diaria":
                    return self._resultado_pausa_cuota(esp)
                estado.update(estado="fallido", errores=list(errores))
                # Igual que la app de React: sin etapa, el worker dejaba la tarea
                # Pausada (viva) y un «ram» en los errores reintentaba el paso.
                etapa = "plan" if validar_coherencia_especificacion(esp) else "composicion"
                return {"ok": False, "mensaje": "No pude componer el mundo de la web.",
                        "error": "; ".join(errores),
                        "datos": {"etapa": etapa, "errores": list(errores),
                                  "especificacion": ruta_especificacion,
                                  "definitivo": etapa == "composicion"}}
            avisos_estilo = list(errores)
            self._anotar_variedad(huella, mundo)
            self._fase_proyecto = "ensamblado"
            self._informar_progreso(2, 4, "Construyendo la web")
            indice, avisos_fotos = self._ensamblar_inmersivo(carpeta, mundo)
            estado["archivos"] = ["index.html"]
            estado["mapa"] = self._mapa_archivos_proyecto(carpeta, estado["archivos"])
            revision = {"revisado": False, "aprobado": None, "hallazgos": [],
                        "errores_consola": [], "capturas": []}
            for ronda in range(3):
                self._fase_proyecto = "revisión"
                self._informar_progreso(3, 4, f"Revisando la web · ronda {ronda + 1} de 3")
                revision = self._revisar_visualmente(esp, indice)
                if not revision.get("hallazgos") or ronda == 2:
                    break
                try:
                    self._fase_proyecto = "corrección"
                    self._informar_progreso(3, 4, f"Corrigiendo la web · ronda {ronda + 1} de 3")
                    mundo_corregido, errores_correccion = self._componer_mundo(
                        esp, huella, hallazgos_revision=revision["hallazgos"])
                    if mundo_corregido is None:
                        raise RuntimeError("el modelo no devolvió una corrección válida")
                    indice_corregido, avisos_fotos_nuevos = self._ensamblar_inmersivo(
                        carpeta, mundo_corregido)
                except Exception as error:
                    print(f"[Código] no pude aplicar la corrección visual: {error}")
                    if estado.get("estado") == "pausado_cuota_diaria":
                        return self._resultado_pausa_cuota(esp)
                    revision["hallazgos"].append(
                        "no pude aplicar la corrección sugerida por la revisión")
                    break
                mundo = mundo_corregido
                avisos_estilo.extend(errores_correccion)
                indice = indice_corregido
                avisos_fotos = avisos_fotos_nuevos
            estado["composicion"] = mundo
            pedidos_figuras = [
                {"id": e["objeto"]["id"], "base": e["objeto"]["base"], "pedido": e["objeto"].get("pedido", "")}
                for e in mundo["estaciones"] if e["objeto"]["tipo"] == "figura" and e["objeto"].get("id")]
            ids_en_edicion = [p["id"] for p in pedidos_figuras if p["pedido"]]
            if ids_en_edicion:
                figuras_edicion.editar_en_segundo_plano(
                    os.path.join(carpeta, "kit"), pedidos_figuras, log=print, session=self._http)
            estado["figuras_en_edicion"] = ids_en_edicion
            estado["archivos"] = ["index.html", "kit/inmersivo.css"] + [
                f"kit/figuras/{e['objeto']['id']}.js" for e in mundo["estaciones"]
                if e["objeto"]["tipo"] == "figura" and e["objeto"].get("id")]
            estado["mapa"] = self._mapa_mundo(mundo)
            estado.update(estado="completo", estaciones=len(mundo["estaciones"]),
                          objetos=[e["objeto"]["tipo"] for e in mundo["estaciones"]],
                          avisos_de_estilo=[e.removeprefix(ESTILO) for e in avisos_estilo],
                          avisos_de_fotos=avisos_fotos, semilla=mundo["semilla"],
                          revision_visual=revision)
            self._registrar_ultimo_proyecto(carpeta)
            self._informar_progreso(4, 4, "Web lista")
            aviso = (f" Revisa el texto: {avisos_estilo[0].removeprefix(ESTILO)}."
                     if avisos_estilo else "")
            if avisos_fotos:
                aviso += f" Ojo: {avisos_fotos[0]}."
            if not revision.get("revisado") and revision.get("motivo_sin_revisar"):
                aviso += f" No pude completar la revisión visual: {revision['motivo_sin_revisar']}."
            if ids_en_edicion:
                aviso += " Alguna figura se va a seguir puliendo sola en segundo plano: ábrala de nuevo en un rato si quiere verla mejorada."
            return (f"Web «{mundo['titulo']}» creada en {carpeta}: "
                    f"{len(mundo['estaciones'])} estaciones. Ábrala con doble clic en {indice}. "
                    f"{self._resumen_supuestos(esp)} "
                    f"{self._resumen_pendientes(revision.get('hallazgos', []))}"
                    + aviso)
        finally:
            estado["actualizado"] = datetime.datetime.now().isoformat()
            self._escribir_json_atomico(estado_path, estado)
            self._liberar_coder()
            self._estado_proyecto_activo = None
            self._ruta_estado_proyecto_activo = None
            self._fase_proyecto = ""

    @staticmethod
    def _pide_sin_3d(esp) -> bool:
        """La persona descartó el 3D («sin 3D», «no quiero 3D», «que no sea 3D»)."""
        texto = " ".join(esp.seccion(s.clave) for s in SECCIONES_ESPECIFICACION).lower()
        return bool(re.search(
            r"\b(?:sin\s+|no\s+(?:quiero|usar|uses|use|sea|lleve|tenga)\s+(?:nada\s+de\s+|ning[uú]n\s+)?)3d\b", texto))

    @staticmethod
    def _compositor_piezas_activo():
        """Opción `compositor_piezas` de online_coder.json: "apagado" (por defecto) o "webs" (las webs del stack
        inmersivo se componen con las piezas del kit en vez de con la plantilla única)."""
        try:
            from proveedores.llm.remoto import _ruta_config
            with open(_ruta_config(), "r", encoding="utf-8") as fuente:
                return str(json.load(fuente).get("compositor_piezas", "apagado")).lower() == "webs"
        except (OSError, ValueError, ImportError, AttributeError):
            return False

    def generar_web_compuesta(self, esp, ruta_especificacion, ruta_destino):
        """Del plan aprobado a una web compuesta con las piezas del kit (`piezas_kit`), editadas por el modelo.

        Devuelve el mensaje de entrega (str), el resultado de pausa por cuota diaria (dict) o None si no salió una
        web: quien llama entonces usa la web inmersiva de siempre, que sí se sabe entregar."""
        self._modelos_usados.clear()
        nombre = re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", esp.titulo)
                        .encode("ascii", "ignore").decode().lower()).strip("_") or "web"
        huella = self._huella_proyecto(esp.titulo, nombre, ruta_especificacion)
        carpeta = self._carpeta_proyecto_aislada(ruta_destino, nombre, huella)
        estado_path = os.path.join(carpeta, ".dark_project.json")
        estado = {"version": 1, "nombre_proyecto": nombre, "huella": huella, "tipo": "piezas",
                  "especificacion": ruta_especificacion, "estado": "en_progreso",
                  "actualizado": datetime.datetime.now().isoformat(),
                  "supuestos": list(esp.supuestos())}
        self._escribir_json_atomico(estado_path, estado)
        self.ultima_carpeta_proyecto = carpeta
        self._estado_proyecto_activo = estado
        self._ruta_estado_proyecto_activo = estado_path
        trabajo = os.path.join(carpeta, ".composicion")
        try:
            self._fase_proyecto = "composición"
            self._informar_progreso(1, 4, "Componiendo la web con piezas")
            plan = (f"Nombre del proyecto (úsalo tal cual como título y marca de la web): {esp.titulo}\n\n"
                    + "\n\n".join(f"{s.titulo}:\n{esp.sin_marcas(s.clave)}"
                                  for s in SECCIONES_ESPECIFICACION if esp.seccion(s.clave)))
            if self._pide_sin_3d(esp):
                plan = ("RESTRICCIÓN: la persona NO quiere 3D. No uses piezas con figura 3D (portada-objeto) "
                        "ni dejes ningún campo «figura» con valor.\n\n" + plan)

            # Hacen falta peticiones largas: el catálogo de piezas y el código que se edita no caben en los 7800
            # tokens por petición del Groq gratuito del rol «codigo» (medido el 23/12/2026: la composición salía
            # truncada y caía a la web inmersiva). Primero el rol «figura» (Nemotron), luego «texto» (Gemini en la
            # configuración habitual) y, si ninguno está configurado, el de código de siempre.
            proveedor_largo = None
            for rol in ("figura", "texto"):
                candidato = crear_proveedor_trabajo(rol, session=self._http)
                disponible = getattr(candidato, "disponible", None)
                if candidato is not None and callable(disponible) and disponible():
                    proveedor_largo = candidato
                    break

            def llm(system, user, json_=False, max_tokens=None):
                if proveedor_largo is None:
                    return self._llamar_online(user, system, "json" if json_ else "txt",
                                               max_tokens=max_tokens or 4000)
                try:
                    resultado = proveedor_largo.complete_paciente(
                        ChatRequest(model="", messages=[{"role": "system", "content": system + instruccion_coder()},
                                                        {"role": "user", "content": user}],
                                    response_format="json" if json_ else None,
                                    options=self._opciones_salida(max_tokens or 4000)),
                        al_esperar=self._al_esperar_cuota)
                except Exception as error:
                    return False, f"online falló: {getattr(error, 'motivo', error)}"
                texto = sin_razonamiento(resultado.content)
                return (True, texto) if texto.strip() else (False, "online vacío")

            def vision(pregunta, ruta_png):
                from proveedores.llm.fabrica import preguntar_sobre_imagen
                with open(ruta_png, "rb") as imagen:
                    return preguntar_sobre_imagen(pregunta, imagen.read(), session=self._http,
                                                  por_funcion=self._chat_provider)

            compositor = compositor_web.CompositorWeb(
                llm, vision=vision,
                historial_ruta=os.path.join(os.path.dirname(self._ruta_variedad), "piezas_variedad.json"))
            informe = compositor.componer(plan, trabajo)
            if estado.get("estado") == "pausado_cuota_diaria":
                return self._resultado_pausa_cuota(esp)
            entrega = informe.get("entrega")
            if not entrega or not os.path.isfile(os.path.join(entrega, "index.html")):
                estado.update(estado="fallido", errores=list(informe.get("avisos", [])))
                return None
            self._fase_proyecto = "ensamblado"
            self._informar_progreso(3, 4, "Guardando la web")
            for elemento in os.listdir(entrega):
                if elemento in ("capturas", ".revision"):
                    continue
                origen, destino = os.path.join(entrega, elemento), os.path.join(carpeta, elemento)
                if os.path.isdir(origen):
                    shutil.copytree(origen, destino, dirs_exist_ok=True)
                else:
                    shutil.copy2(origen, destino)
            # Lo necesario para volver a editar la web más tarde: el JSON de la composición y las piezas editadas.
            guardado = os.path.join(carpeta, ".piezas")
            shutil.rmtree(guardado, ignore_errors=True)
            os.makedirs(guardado, exist_ok=True)
            shutil.copy2(os.path.join(trabajo, "web.json"), guardado)
            editadas = os.path.join(os.path.dirname(entrega), "piezas_editadas")
            if os.path.isdir(editadas):
                shutil.copytree(editadas, os.path.join(guardado, "piezas_editadas"))
            with open(os.path.join(trabajo, "web.json"), encoding="utf-8") as fuente:
                web = json.load(fuente)
            indice = os.path.join(carpeta, "index.html")
            evaluacion = next((r.get("evaluacion") for r in informe.get("rondas", [])
                               if entrega.endswith(os.path.join(f"ronda_{r.get('n')}", "web"))), None) or {}
            estado["archivos"] = ["index.html", "estilos.css", "pagina.js"]
            estado["mapa"] = self._mapa_archivos_proyecto(carpeta, estado["archivos"])
            estado.update(estado="completo", estaciones=len(web.get("bloques", [])),
                          objetos=[b["pieza"] for b in web.get("bloques", [])],
                          composicion_piezas={"parada": informe.get("parada"), "media": evaluacion.get("media"),
                                              "peticiones": informe.get("peticiones"),
                                              "avisos": informe.get("avisos", [])[:5]})
            self._registrar_ultimo_proyecto(carpeta)
            self._informar_progreso(4, 4, "Web lista")
            aviso = ""
            if informe.get("parada") != "APROBADA":
                aviso = (" La revisión visual no la dio por redonda"
                         + (f" (nota {evaluacion['media']})" if evaluacion.get("media") is not None else "")
                         + ": es la mejor versión que funcionaba.")
            # Lo que el plan pedía y las piezas todavía no hacen se dice, no se calla.
            todo_el_plan = " ".join(
                l for s in SECCIONES_ESPECIFICACION if s.clave != "fuera_de_alcance"
                for l in esp.seccion(s.clave).splitlines()
                if not re.match(r"^\s*[-*+]?\s*(?:despu[eé]s|futuro)\s*:", l, re.IGNORECASE)).lower()
            if re.search(r"\bfotos?\b|fotograf|im[aá]genes? reales", todo_el_plan):
                aviso += " El plan hablaba de fotos reales: las webs con piezas todavía no las llevan."
            if re.search(r"\b(?:formulario|buscador|b[uú]squeda|carrito|inicio de sesi[oó]n)\b", todo_el_plan):
                aviso += " El plan pedía formulario, búsqueda o carrito: esta web es de presentación y no los incluye."
            return (f"Web «{web.get('titulo') or esp.titulo}» creada en {carpeta}: {len(web.get('bloques', []))} "
                    f"piezas. Ábrala con doble clic en {indice}. {self._resumen_supuestos(esp)}" + aviso)
        except Exception as error:
            print(f"[Código] la composición con piezas falló: {error}")
            estado.update(estado="fallido", errores=[str(error)])
            return None
        finally:
            shutil.rmtree(trabajo, ignore_errors=True)
            estado["actualizado"] = datetime.datetime.now().isoformat()
            self._escribir_json_atomico(estado_path, estado)
            self._liberar_coder()
            self._estado_proyecto_activo = None
            self._ruta_estado_proyecto_activo = None
            self._fase_proyecto = ""

    def _revisar_visualmente(self, esp, indice_html):
        """Captura y critica la web ya escrita. Nunca rompe la entrega si algo falla."""
        carpeta_capturas = os.path.join(os.path.dirname(indice_html), ".revision")
        url = "file:///" + os.path.abspath(indice_html).replace(os.sep, "/")
        try:
            return revisor_visual.revisar_url(
                url, carpeta_capturas, esp.sin_marcas("visual"), esp.sin_marcas("criterios"),
                session=self._http)
        except Exception as error:
            print(f"[Código] revisión visual no disponible: {error}")
            return {"revisado": False, "motivo_sin_revisar": str(error), "aprobado": None,
                   "hallazgos": [], "errores_consola": [], "capturas": []}

    # =================================================================
    # APP DE REACT (kit del coder, docs/plan-coder-v2.md, Fase 3b). El coder no
    # programa la app: compone qué pantallas tiene y qué bloques lleva cada
    # una, y un motor fijo del kit (especialistas/kit/apps/) la convierte en
    # proyecto React+Vite+TS real. Mismo patrón que la web inmersiva.
    # =================================================================

    def _componer_app(self, esp, hallazgos_revision=(), huella=None):
        """Pide el JSON de la app; si el contrato encuentra errores, se los devuelve una vez."""
        errores_plan = validar_coherencia_especificacion(esp)
        if errores_plan:
            return None, errores_plan
        plan = "\n\n".join(
            f"## {s.titulo}\n{esp.sin_marcas(s.clave)}"
            for s in SECCIONES_ESPECIFICACION if esp.seccion(s.clave))
        firmas = sorted({e["firma"] for e in self._leer_variedad_apps(huella)})
        variedad_previa = ""
        if firmas:
            variedad_previa = (
                "\n\nCombinaciones de presentación usadas en otras apps recientes de D.A.R.K.; "
                "si el tema lo permite, elige una combinación distinta:\n- "
                + "\n- ".join(firmas))
        ejemplo_checkout = ("\n\n" + _EJEMPLO_CHECKOUT_APP
                            if _RE_PLAN_COMPRA.search(_plan_sin_alcance_excluido(esp)) else "")
        pedido = (
            f"Plan aprobado de «{esp.titulo}»:\n\n{plan}\n\n"
            "Compón la app. Responde SOLO con el JSON, con esta forma:\n"
            f"{_FORMA_APP}{ejemplo_checkout}{variedad_previa}"
        )
        if hallazgos_revision:
            pedido += ("\n\nLa revisión anterior encontró estos problemas. Corrige el JSON "
                       "completo para resolverlos:\n- "
                       + "\n- ".join(_hallazgos_para_prompt(hallazgos_revision)))
        app, errores = None, ("sin respuesta del modelo",)
        original = pedido
        # Un JSON incompleto (sin la acción checkout, una referencia a un campo
        # que no existe, sin el cálculo de totales) es un fallo de generación del
        # coder, no una duda de la persona: se repara aquí, con los errores exactos
        # del validador y el JSON anterior, mientras cada intento progrese.
        historial = []
        self._ultimo_json_app = None
        # El mejor intento entregable (solo avisos de estilo): una reparación posterior
        # de un modelo débil puede romper lo que ya estaba bien, y no debe perderse.
        mejor = None
        base = None  # (errores graves, JSON, errores) del mejor intento para reparar
        for _intento in range(_INTENTOS_COMPOSICION_APP):
            ok, texto = self._llamar_online(
                pedido, _SYSTEM_APP, "json", max_tokens=_salida_app(_SYSTEM_APP, pedido),
                min_tokens=_MIN_SALIDA_APP)
            if not ok:
                print(f"[Código] app de React: el modelo no respondió ({texto})")
                if _fallo_llamada_fatal(texto) or self._proyecto_pausado():
                    return None, (texto,)
                # Una generación vacía o que no validó como JSON gasta un intento,
                # no la composición entera.
                app, errores, datos = None, (f"el modelo no devolvió una respuesta válida: {texto}",), None
                historial.append(frozenset(errores))
                if len(historial) >= 3 and historial[-1] == historial[-2] == historial[-3]:
                    break
                pedido = (original + "\n\nLa respuesta anterior no llegó completa. Responde "
                          "SOLO con el objeto JSON, con textos breves.")
                continue
            datos = self._leer_json_incrustado(texto, permitir_anidados=False)
            if datos is None:
                app, errores = None, ("la respuesta no contiene un objeto JSON completo",)
            else:
                if not str(datos.get("titulo") or "").strip():
                    datos["titulo"] = esp.titulo
                datos = _normalizar_checkout_app(_completar_kit_app(
                    _sanear_esquema_app(_normalizar_ids_app(datos)), plan))
                self._ultimo_json_app = datos
                app, errores = validar_app(datos, plan_texto=plan)
            if not errores:
                return app, ()
            print(f"[Código] app de React con errores: {errores}")
            if app and all(e.startswith(ESTILO) for e in errores):
                if mejor is not None:
                    # Ya hubo un intento de pulir el estilo: no se gasta más cuota.
                    return min((mejor, (app, errores)), key=lambda par: len(par[1]))
                mejor = (app, errores)
            historial.append(frozenset(errores))
            if len(historial) >= 3 and historial[-1] == historial[-2] == historial[-3]:
                break  # dos reparaciones seguidas sin progreso: no se gasta más cuota
            # Se repara desde el mejor JSON hasta ahora, no desde el último: un modelo
            # pequeño a veces «repara» perdiendo pantallas, y partir de ahí diverge.
            graves = sum(not e.startswith(ESTILO) for e in errores)
            if datos is not None and (base is None or graves <= base[0]):
                base = (graves, datos, errores)
            if base is not None:
                pedido = self._pedido_reparacion_app(original, base[1], base[2], _SYSTEM_APP)
            else:
                pedido = self._pedido_reparacion_app(original, datos, errores, _SYSTEM_APP)
        if app and errores and all(e.startswith(ESTILO) for e in errores):
            return app, errores
        if mejor is not None:
            return mejor
        return None, errores

    @staticmethod
    def _pedido_reparacion_app(original, datos, errores, sistema=""):
        """El reintento lleva los errores exactos, cómo repararlos y el JSON anterior.

        Solo las guías de los errores reportados. El JSON anterior va compacto y solo
        si cabe junto a su reescritura dentro del tope por petición; si no, el
        reintento se apoya en los errores y las guías.
        """
        limpios = [e.removeprefix(ESTILO) for e in errores]
        guias = []
        for fragmento, guia in _GUIAS_REPARACION_APP:
            if any(fragmento in error for error in limpios) and guia not in guias:
                guias.append(guia)
        partes = [
            original,
            "Devuelve de nuevo el JSON completo corregido. Conserva lo que ya era "
            "válido y añade o corrige solo lo necesario para resolver cada error.",
            "Tenía estos errores:\n- " + "\n- ".join(limpios),
        ]
        if guias:
            partes.append("Cómo repararlos según el esquema:\n- " + "\n- ".join(guias))
        if datos is not None:
            anterior = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
            con_json = "\n\n".join(partes + ["JSON anterior que debes corregir:\n" + anterior])
            reescritura = int(estimar_tokens_texto(anterior) * _FACTOR_SALIDA_JSON)
            if (len(anterior) <= _MAX_CARACTERES_JSON_REPARACION
                    and _salida_app(sistema, con_json) >= max(_MIN_SALIDA_APP, reescritura)):
                return con_json
            partes.append("Devuelve el JSON completo desde el plan: no cabe adjuntar el anterior.")
        else:
            partes.append("La respuesta anterior se cortó: usa textos más breves para "
                          "que el JSON completo quepa.")
        return "\n\n".join(partes)

    def _ensamblar_app_react(self, carpeta, app, nombre_npm):
        """Escribe el proyecto en `carpeta`: package.json, Vite, index.html y src/."""
        src = os.path.join(carpeta, "src")
        kit_dst = os.path.join(src, "kit")
        os.makedirs(os.path.join(kit_dst, "fuentes"), exist_ok=True)
        os.makedirs(os.path.join(carpeta, "tests"), exist_ok=True)

        for nombre in ("package.json", "vite.config.ts", "tsconfig.json", "tsconfig.node.json"):
            with open(os.path.join(_KIT_APPS, nombre), encoding="utf-8") as fuente:
                texto = fuente.read()
            self._escribir_texto_atomico(os.path.join(carpeta, nombre),
                                         texto.replace("{{nombre}}", nombre_npm))

        with open(os.path.join(_KIT_APPS, "index.html"), encoding="utf-8") as fuente:
            pagina = fuente.read()
        valores = {"idioma": html_lib.escape(app["idioma"]), "titulo": html_lib.escape(app["titulo"]),
                  "descripcion": html_lib.escape(app["descripcion"], quote=True)}
        pagina = re.sub(r"\{\{(\w+)\}\}", lambda m: valores[m.group(1)], pagina)
        self._escribir_texto_atomico(os.path.join(carpeta, "index.html"), pagina)

        for nombre in ("main.tsx", "App.tsx"):
            shutil.copyfile(os.path.join(_KIT_APPS, nombre), os.path.join(src, nombre))
        for nombre in ("Fondo.tsx", "Fondo.css", "Cascaron.tsx", "Cascaron.css", "tokens.css", "datos.ts"):
            shutil.copyfile(os.path.join(_KIT_APPS, nombre), os.path.join(kit_dst, nombre))
        with open(os.path.join(_KIT_APPS, "tests", "datos.test.ts"), encoding="utf-8") as fuente:
            prueba_datos = fuente.read().replace('"../datos.ts"', '"../src/kit/datos.ts"')
        self._escribir_texto_atomico(os.path.join(carpeta, "tests", "datos.test.ts"), prueba_datos)
        if (app.get("servidor") or {}).get("activo"):
            # Servidor local genérico: las mismas reglas que el navegador (datos.ts).
            with open(os.path.join(_KIT_APPS, "servidor", "servidor.ts"), encoding="utf-8") as fuente:
                servidor = fuente.read().replace('"../datos.ts"', '"../src/kit/datos.ts"')
            os.makedirs(os.path.join(carpeta, "servidor"), exist_ok=True)
            self._escribir_texto_atomico(os.path.join(carpeta, "servidor", "servidor.ts"), servidor)
            ruta_paquete = os.path.join(carpeta, "package.json")
            with open(ruta_paquete, encoding="utf-8") as fuente:
                paquete = json.load(fuente)
            paquete.setdefault("scripts", {})["start"] = "node servidor/servidor.ts"
            paquete["engines"] = {"node": ">=22.18"}
            self._escribir_texto_atomico(ruta_paquete, json.dumps(paquete, ensure_ascii=False, indent=2) + "\n")
        else:
            shutil.rmtree(os.path.join(carpeta, "servidor"), ignore_errors=True)

        css, archivos = self._css_fuentes(app["personalidad"])
        self._escribir_texto_atomico(os.path.join(kit_dst, "fuentes.css"), css)
        for archivo in archivos:
            shutil.copyfile(os.path.join(_KIT, "fuentes", archivo),
                            os.path.join(kit_dst, "fuentes", archivo))

        self._escribir_texto_atomico(os.path.join(src, "app.json"),
                                     json.dumps(app, ensure_ascii=False, indent=1))

        with open(os.path.join(_KIT, "inmersivo", "LICENCIAS.txt"), encoding="utf-8") as a, \
                open(os.path.join(_KIT, "fuentes", "LICENCIAS.txt"), encoding="utf-8") as b:
            self._escribir_texto_atomico(os.path.join(carpeta, "LICENCIAS.txt"), a.read() + "\n\n" + b.read())

    def _comando_npm(self, carpeta, clave, timeout):
        """Ejecuta solo una de las acciones npm declaradas arriba, sin shell libre."""
        argumentos = _COMANDOS_NPM_PERMITIDOS.get(clave)
        if argumentos is None:
            raise ValueError("acción npm fuera de la lista permitida")
        ejecutable = (shutil.which("npm.cmd") or shutil.which("npm")
                      if os.name == "nt" else shutil.which("npm"))
        if not ejecutable:
            return {"ok": False, "error": "npm no está instalado"}
        try:
            proceso = subprocess.run(
                [ejecutable, *argumentos], cwd=carpeta, shell=False,
                capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as error:
            return {"ok": False, "error": str(error)}
        salida = (proceso.stdout or "") + "\n" + (proceso.stderr or "")
        return {"ok": proceso.returncode == 0,
                "error": "" if proceso.returncode == 0 else salida[-4000:],
                "codigo": proceso.returncode}

    def _presupuesto_para_build(self):
        try:
            estado = self._manager.estado(timeout=2)
            tareas = self._manager.listar(timeout=2)
        except Exception:
            return False, "no pude consultar el presupuesto del Gestor de Recursos"
        if not estado.respondio:
            return False, "el Gestor de Recursos no respondió; omití la instalación"
        if tareas is None:
            return False, "el Task Manager no respondió; pospuse la instalación"
        # Solo compite por recursos lo que se está ejecutando: una tarea Pausada o
        # Pendiente no consume nada y no debe dejar la compilación en espera.
        if any(tarea.estado_canonico in _ESTADOS_EN_EJECUCION for tarea in tareas):
            return False, "hay otra tarea en ejecución en el Task Manager; pospuse la instalación"
        libre = min(estado.ram_disponible_mb, estado.presupuesto_restante_mb)
        if libre < _PRESUPUESTO_BUILD_MINIMO_MB:
            return False, (f"el presupuesto seguro disponible es {libre} MB; "
                           "pospuse la instalación para no presionar al equipo")
        return True, ""

    @staticmethod
    def _detener_servidor_app(proceso):
        if proceso is None:
            return
        proceso.terminate()
        try:
            proceso.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proceso.kill()

    def _iniciar_servidor_app(self, carpeta, persistente=False):
        dist = os.path.join(carpeta, "dist")
        if not os.path.isfile(os.path.join(dist, "index.html")):
            return None, None, "no existe la compilación para previsualizar"
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        opciones = {"shell": False, "stdout": subprocess.DEVNULL,
                    "stderr": subprocess.DEVNULL}
        if persistente:
            if os.name == "nt":
                opciones["creationflags"] = (subprocess.DETACHED_PROCESS |
                                             subprocess.CREATE_NEW_PROCESS_GROUP)
            else:
                opciones["start_new_session"] = True
        servidor = os.path.join(carpeta, "servidor", "servidor.ts")
        try:
            if os.path.isfile(servidor):
                # App con servidor local: Node sirve `dist` y la API sobre SQLite. La
                # revisión usa una base en memoria para no dejar cuentas de prueba.
                node = shutil.which("node")
                if not node:
                    return None, None, "Node no está instalado; la app necesita su servidor local"
                entorno = dict(os.environ)
                if not persistente:
                    entorno["DARK_APP_DB"] = ":memory:"
                proceso = subprocess.Popen(
                    [node, os.path.join("servidor", "servidor.ts"), "--puerto", str(puerto)],
                    cwd=carpeta, env=entorno, **opciones)
            else:
                proceso = subprocess.Popen(
                    [sys.executable, "-m", "http.server", str(puerto),
                     "--bind", "127.0.0.1"], cwd=dist, **opciones)
        except OSError as error:
            return None, None, str(error)
        url = f"http://127.0.0.1:{puerto}/"
        for _ in range(60):
            if proceso.poll() is not None:
                return None, url, "el servidor local terminó antes de responder"
            try:
                with urllib.request.urlopen(url, timeout=1):
                    return proceso, url, ""
            except (OSError, urllib.error.URLError):
                time.sleep(0.25)
        self._detener_servidor_app(proceso)
        return None, url, "el servidor local no respondió"

    def _abrir_app_compilada(self, carpeta):
        proceso, url, error = self._iniciar_servidor_app(carpeta, persistente=True)
        if error:
            return {"ok": False, "url": url, "error": error}
        abierta, motivo = False, ""
        try:
            abrir = getattr(os, "startfile", None)
            if callable(abrir):
                abrir(url)
                abierta = True
            else:
                abierta = webbrowser.open(url)
        except (OSError, webbrowser.Error) as error:
            motivo = str(error)
        if not abierta:
            self._detener_servidor_app(proceso)
            return {"ok": False, "url": url,
                    "error": motivo or "no pude abrir el navegador"}
        return {"ok": True, "url": url, "pid": proceso.pid}

    def _revisar_app_compilada(self, esp, carpeta, errores_build=()):
        proceso = None
        revision = {"revisado": False, "aprobado": None, "hallazgos": [],
                    "errores_consola": [], "errores_build": list(errores_build),
                    "capturas": []}
        try:
            proceso, url, error = self._iniciar_servidor_app(carpeta)
            if error:
                revision["motivo_sin_revisar"] = error
                revision["hallazgos"].extend(errores_build)
                return revision
            revision["hallazgos"].extend(errores_build)
            with open(os.path.join(carpeta, "src", "app.json"), encoding="utf-8") as fuente:
                app = json.load(fuente)
            revision = revisor_visual.revisar_url(
                url, os.path.join(carpeta, ".revision"), esp.sin_marcas("visual"),
                esp.sin_marcas("criterios"), session=self._http,
                errores_build=errores_build, app=app)
        except Exception as error:
            print(f"[Código] revisión de app no disponible: {error}")
            revision["motivo_sin_revisar"] = str(error)
        finally:
            self._detener_servidor_app(proceso)
        return revision

    @_un_proyecto_a_la_vez
    def generar_app_react(self, esp, ruta_especificacion, ruta_destino):
        """Compone la app y pide permiso antes de instalar su kit de dependencias."""
        self._modelos_usados.clear()
        nombre = re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", esp.titulo)
                        .encode("ascii", "ignore").decode().lower()).strip("_") or "app"
        huella = self._huella_proyecto(esp.titulo, nombre, ruta_especificacion)
        carpeta = self._carpeta_proyecto_aislada(ruta_destino, nombre, huella)
        estado_path = os.path.join(carpeta, ".dark_project.json")
        estado = {"version": 1, "nombre_proyecto": nombre, "huella": huella, "tipo": "app_react",
                  "especificacion": ruta_especificacion, "estado": "en_progreso",
                  "actualizado": datetime.datetime.now().isoformat(),
                  "supuestos": list(esp.supuestos())}
        self._escribir_json_atomico(estado_path, estado)
        self.ultima_carpeta_proyecto = carpeta
        self._estado_proyecto_activo = estado
        self._ruta_estado_proyecto_activo = estado_path
        minimo, maximo = self._estimacion_trabajo(esp)
        self._fase_proyecto = "composición"
        self._informar_progreso(0, 4, f"Plan aprobado · estimación {minimo}–{maximo} min")
        try:
            self._informar_progreso(1, 4, "Componiendo la app")
            app, errores = self._componer_app(esp, huella=huella)
            if app is None:
                if estado.get("estado") == "pausado_cuota_diaria":
                    return self._resultado_pausa_cuota(esp)
                estado.update(estado="fallido", errores=list(errores))
                # El último JSON del modelo queda en el proyecto: sin él, un fallo
                # en vivo solo deja la lista de errores y no se puede diagnosticar.
                ultimo = getattr(self, "_ultimo_json_app", None)
                if ultimo is not None:
                    try:
                        self._escribir_json_atomico(
                            os.path.join(carpeta, "composicion_fallida.json"), ultimo)
                        estado["composicion_fallida"] = "composicion_fallida.json"
                    except (OSError, TypeError, ValueError) as error:
                        print(f"[Código] no pude guardar la composición fallida: {error}")
                # Solo una contradicción del plan aprobado es cosa de la persona
                # (etapa «plan»). Lo demás es un JSON que el coder no logró reparar
                # tras sus reintentos: fallo definitivo, sin reabrir Tareas.
                etapa = "plan" if validar_coherencia_especificacion(esp) else "composicion"
                return {"ok": False, "mensaje": "No pude componer la app.",
                        "error": "; ".join(errores),
                        "datos": {"etapa": etapa, "errores": list(errores),
                                  "especificacion": ruta_especificacion,
                                  "definitivo": etapa == "composicion"}}
            nombre_npm = re.sub(r"[^a-z0-9-]+", "-", nombre.replace("_", "-")).strip("-") or "app"
            self._ensamblar_app_react(carpeta, app, nombre_npm)
            estado["composicion"] = app
            estado["mapa"] = self._mapa_app(app)
            estado["archivos"] = list(_ARCHIVOS_APP_GENERADOS)
            self._anotar_variedad_app(huella, app)
            if self._confirmar_instalacion is None:
                estado.update(estado="pendiente_confirmacion_instalacion")
                return (f"App «{app['titulo']}» preparada en {carpeta}: "
                        f"{len(app['secciones'])} pantallas. "
                        "Necesito confirmación para instalar las dependencias y compilarla.")

            def ejecutar_instalacion_confirmada():
                nonlocal app
                puede, motivo = self._presupuesto_para_build()
                if not puede:
                    estado.update(estado="pendiente_build", motivo_build=motivo)
                    self._escribir_json_atomico(estado_path, estado)
                    return f"La app quedó preparada en {carpeta}, pero pospuse la compilación: {motivo}."
                estado.update(estado="instalando_dependencias")
                self._fase_proyecto = "instalación"
                self._informar_progreso(2, 4, "Instalando dependencias aprobadas")
                self._escribir_json_atomico(estado_path, estado)
                instalacion = self._comando_npm(carpeta, "instalar", 300)
                if not instalacion["ok"]:
                    estado.update(estado="build_fallido", error_build=instalacion["error"])
                    self._escribir_json_atomico(estado_path, estado)
                    return (f"La app quedó en {carpeta}, pero npm no pudo instalar sus "
                            f"dependencias: {instalacion['error']}")

                self._fase_proyecto = "pruebas"
                self._informar_progreso(2, 4, "Probando los datos")
                prueba_datos = self._comando_npm(carpeta, "probar", 120)
                estado["pruebas_datos"] = {"ok": prueba_datos["ok"]}
                self._escribir_json_atomico(estado_path, estado)
                if not prueba_datos["ok"]:
                    estado.update(estado="pruebas_fallidas", error_build=prueba_datos["error"])
                    self._escribir_json_atomico(estado_path, estado)
                    return (f"La app quedó en {carpeta}, pero el motor de datos no pasó sus "
                            f"pruebas: {prueba_datos['error']}")

                hallazgos = []
                revision = {"revisado": False, "aprobado": None, "hallazgos": []}
                for ronda in range(3):
                    self._fase_proyecto = "compilación"
                    self._informar_progreso(3, 4, f"Construyendo la app · ronda {ronda + 1} de 3")
                    estado.update(estado="construyendo", ronda=ronda + 1)
                    self._escribir_json_atomico(estado_path, estado)
                    shutil.rmtree(os.path.join(carpeta, "dist"), ignore_errors=True)
                    compilacion = self._comando_npm(carpeta, "compilar", 240)
                    errores_build = [] if compilacion["ok"] else [
                        "falló npm run build: " + compilacion["error"]]
                    revision = self._revisar_app_compilada(esp, carpeta, errores_build)
                    self._fase_proyecto = "revisión"
                    self._informar_progreso(3, 4, f"Revisando la app · ronda {ronda + 1} de 3")
                    estado.update(estado="revisando", revision_visual=revision)
                    self._escribir_json_atomico(estado_path, estado)
                    hallazgos = revision.get("hallazgos", [])
                    if not hallazgos or ronda == 2:
                        break
                    try:
                        self._fase_proyecto = "corrección"
                        self._informar_progreso(3, 4, f"Corrigiendo la app · ronda {ronda + 1} de 3")
                        corregida, errores = self._componer_app(
                            esp, hallazgos_revision=hallazgos, huella=huella)
                        if corregida is None:
                            raise RuntimeError("el modelo no devolvió una corrección válida")
                        self._ensamblar_app_react(carpeta, corregida, nombre_npm)
                        self._anotar_variedad_app(huella, corregida)
                    except Exception as error:
                        print(f"[Código] no pude aplicar la corrección de la app: {error}")
                        if estado.get("estado") == "pausado_cuota_diaria":
                            return self._resultado_pausa_cuota(esp)["mensaje"]
                        hallazgos.append("no pude aplicar la corrección sugerida por la revisión")
                        break
                    app = corregida

                estado.update(estado="completo", pantallas=len(app["secciones"]),
                              composicion=app, mapa=self._mapa_app(app),
                              navegacion=app["navegacion"], fondo3d=app["fondo3d"],
                              revision_visual=revision,
                              pendientes=list(dict.fromkeys(hallazgos)))
                self._registrar_ultimo_proyecto(carpeta)
                self._informar_progreso(4, 4, "App lista")
                pendiente = " " + self._resumen_pendientes(hallazgos)
                if not revision.get("revisado"):
                    motivo = revision.get("motivo_sin_revisar") or "revisión visual incompleta"
                    pendiente += f" No pude completar la revisión visual: {motivo}."
                apertura = self._abrir_app_compilada(carpeta)
                estado["servidor_local"] = apertura
                self._escribir_json_atomico(estado_path, estado)
                if apertura["ok"]:
                    texto_apertura = f" La abrí en {apertura['url']}."
                else:
                    texto_apertura = (" La app está compilada, pero no pude abrirla: "
                                      f"{apertura['error']}.")
                descripcion_3d = (f"{len(app['objetos3d'])} objeto(s) 3D y fondo activo"
                                  if app["objetos3d"] else
                                  f"fondo decorativo 3D {'activo' if app['fondo3d'] else 'desactivado'}")
                return (f"App «{app['titulo']}» construida en {carpeta}: "
                        f"{len(app['secciones'])} pantallas, navegación "
                        f"{app['navegacion']} y {descripcion_3d}. "
                        f"{self._resumen_supuestos(esp)}{texto_apertura}{pendiente}")

            def instalar_y_verificar():
                # La confirmación llega después de que generar_app_react haya
                # terminado; se vuelve a enlazar el manifiesto durante este callback.
                with _CANDADO_PROYECTOS:
                    self._estado_proyecto_activo = estado
                    self._ruta_estado_proyecto_activo = estado_path
                    try:
                        return ejecutar_instalacion_confirmada()
                    finally:
                        self._estado_proyecto_activo = None
                        self._ruta_estado_proyecto_activo = None
                        self._fase_proyecto = ""
                        self._liberar_coder()

            estado.update(estado="esperando_confirmacion_instalacion")
            return self._confirmar_instalacion(instalar_y_verificar)
        finally:
            estado["actualizado"] = datetime.datetime.now().isoformat()
            self._escribir_json_atomico(estado_path, estado)
            self._liberar_coder()
            self._estado_proyecto_activo = None
            self._ruta_estado_proyecto_activo = None
            self._fase_proyecto = ""

    def tool_crear_recurso(self, ruta, tipo, contenido=""):
        return self.crear_recurso(ruta, tipo, contenido)

    def tool_leer_archivo(self, ruta):
        return self.leer_archivo(ruta)

    def tool_editar_archivo(self, ruta, contenido_nuevo):
        return self.editar_archivo(ruta, contenido_nuevo)

    def tool_aplicar_cambios(self, ruta, busca, reemplaza):
        return self.aplicar_cambios(ruta, busca, reemplaza)

    def tool_buscar_archivo(self, nombre, carpeta_base=None):
        return self.buscar_archivo(nombre, carpeta_base)

    # =================================================================
    # El agente: escribe, abre, usa y corrige hasta que funciona
    # =================================================================

    _RE_ES_WEB = re.compile(r"\b(?:p[aá]ginas?|webs?|sitio|landing|html|portafolio|portfolio|tienda|cat[aá]logo)\b", re.IGNORECASE)
    _RE_ES_PROGRAMA = re.compile(
        r"\b(?:scripts?|programas?|programita|python|consola|terminal|automati\w+|bot|renombr\w+|convert\w+|"
        r"herramienta de escritorio|\w+\.pyw?)\b", re.IGNORECASE)
    _RELLENO_NOMBRE = frozenset(
        "dark haz hazme hacer crea crear creame construye genera programa programame escribe escribeme disena monta arma desarrolla quiero necesito "
        "vamos una uno unos unas que con para por de del la el los las mi mis en y o a al me se su sus lo como pagina web sitio app aplicacion "
        "script programita codigo html python landing proyecto".split())

    @staticmethod
    def _pide_3d(texto):
        return bool(re.search(r"\b(?:3d|tridimensional|tres dimensiones)\b", texto, re.IGNORECASE)
                    and not re.search(r"\b(?:sin|nada de|no (?:quiero|quiere|lleva|use|usar)) (?:el |un )?3d\b", texto, re.IGNORECASE))

    @classmethod
    def _tipo_de_encargo(cls, texto, extension):
        """«web» o «programa»: manda lo primero que nombra la frase («una página para mi programa de radio» es una web)."""
        web, programa = cls._RE_ES_WEB.search(texto), cls._RE_ES_PROGRAMA.search(texto)
        if web and programa:
            return "web" if web.start() < programa.start() else "programa"
        if web or programa:
            return "web" if web else "programa"
        return "programa" if (extension or "").lower().lstrip(".") in ("py", "pyw", "python") else "web"

    @classmethod
    def _nombre_de_encargo(cls, texto):
        plano = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
        palabras = [p for p in re.findall(r"[a-z0-9]+", plano) if len(p) > 2 and p not in cls._RELLENO_NOMBRE]
        return "_".join(palabras[:3])[:40] or "proyecto"

    @staticmethod
    def _nombre_de_lo_hecho(tipo, archivos):
        """Cómo se llama lo que ha salido: el título de la página o el programa. Sirve para reconocer su carpeta después."""
        if tipo == "web":
            titulo = re.search(r"<title>([^<]+)", archivos.get("index.html", ""), re.IGNORECASE)
            llamado = re.split(r"\s+[-—–|·:]\s+|[|·:,]", html_lib.unescape(titulo[1]).strip())[0] if titulo else ""
        else:
            llamado = os.path.splitext(os.path.basename(agente_codigo.entrada_de_programa(archivos) or ""))[0]
        plano = unicodedata.normalize("NFKD", llamado).encode("ascii", "ignore").decode().lower()
        nombre = "_".join(re.findall(r"[a-z0-9]+", plano)[:5])[:40].strip("_")
        return "" if nombre in ("main", "app", "programa", "script", "inicio", "index", "pagina", "web") else nombre

    @staticmethod
    def _llamar_carpeta(carpeta, nombre):
        """La carpeta con ese nombre, si está libre. Si no se puede, se queda con el que tenía."""
        nueva = os.path.join(os.path.dirname(carpeta), nombre)
        if not nombre or os.path.exists(nueva):
            return carpeta
        try:
            os.rename(carpeta, nueva)
        except OSError:
            return carpeta
        return nueva

    def _mirar_capturas(self, pregunta, capturas):
        from proveedores.llm.fabrica import preguntar_sobre_imagen
        return preguntar_sobre_imagen(pregunta, agente_codigo.hoja_de_capturas(capturas), mime="image/jpeg",
                                      session=self._http, por_funcion=self._chat_provider)

    @_un_proyecto_a_la_vez
    def _trabajar_con_agente(self, encargo, carpeta, tipo="web", modo="crear", solo=()):
        """(entrega, taller). El navegador de pruebas solo existe si está Electron."""
        modelo = _ModeloDelAgente(self)
        web = tipo == "web" and modo != "explicar"
        navegador = agente_codigo.NavegadorElectron() if web and agente_codigo.NavegadorElectron.disponible() else None
        agente = agente_codigo.AgenteCodigo(
            modelo, agente_codigo.Path(carpeta), navegador=navegador,
            vision=self._mirar_capturas if navegador else None,
            memoria=agente_codigo.Memoria(agente_codigo.Path(self._ruta_paginas)),
            informar=lambda _: self._informar_progreso(min(agente.turno, agente.limites.turnos - 1), agente.limites.turnos, etapa()),
            cancelado=self._cancelado, limites=modelo.limites, solo=list(solo) or None)
        modelo.al_cambiar = lambda limites: setattr(agente, "limites", limites)
        if modo == "cambiar":
            agente.taller.diario = self._diario = self._respaldos.diario(carpeta)

        def etapa():
            if agente.lectura:
                return "Leyendo el proyecto"
            if agente.cambio:
                return "Buscando dónde tocar" if not agente.taller.originales else "Comprobando el cambio"
            if not agente.plan:
                return "Pensando la idea"
            if not agente.taller.archivos():
                return "Escribiendo el código"
            return "Puliendo los detalles" if agente.usada or agente.ensayada else "Probándolo como una persona"

        self._en_marcha = carpeta if modo == "crear" else None
        try:
            if modo == "explicar":
                return agente.explicar(encargo), agente.taller
            return agente.trabajar(encargo, tipo=tipo, cambio=modo == "cambiar"), agente.taller
        finally:
            self._en_marcha = None
            modelo.soltar()
            self._liberar_coder()

    @staticmethod
    def _no_salio(mensaje, etapa="agente"):
        """Un fallo que repetir ahora no arregla: el Núcleo lo cuenta y no reintenta el paso."""
        return {"ok": False, "mensaje": mensaje, "error": mensaje, "datos": {"etapa": etapa, "pausado": etapa == "cuota"}}

    def _motivo_de_parada(self, entrega, cosa, guardado=False):
        if entrega.motivo == "cancelado":
            return self._no_salio(f"Paré {cosa} como me pidió.")
        if entrega.motivo == "sin_modelo":
            print(f"[Código] el agente se quedó sin modelo: {entrega.resumen}")
            return self._no_salio(f"Ahora mismo no tengo un modelo libre para seguir con {cosa}. "
                                  + (f"Guardé lo que llevo: dígame más tarde «sigue con {cosa}» y continúo donde estaba." if guardado
                                     else "Pídamelo otra vez más tarde."), "cuota")
        return self._no_salio(f"No conseguí terminar {cosa} de forma que funcione, y prefiero decírselo a entregarlo roto.")

    def crear_con_agente(self, encargo, nombre, destino, tipo, a_medias=None, tarea=None):
        """Una página o un programa desde cero, en su propia carpeta. `a_medias`: la carpeta en la que se quedó sin terminar.
        `tarea`: con qué palabras se pidió, si al encargo se le ha añadido un plan o un documento."""
        encargo = "\n".join(encargo.splitlines()).strip()
        nombre = self._sanear_nombre(nombre, default="")
        sin_nombre = nombre in ("", "index", "codigo_generado", "proyecto", "web", "pagina", "script", "programa")
        if sin_nombre:
            nombre = self._nombre_de_encargo(encargo)
        if a_medias:
            sin_nombre = bool(self._manifiesto(a_medias).get("sin_nombre"))
        huella = self._huella_proyecto(encargo, nombre, None)
        carpeta = a_medias or self._carpeta_proyecto_aislada(destino, nombre, huella)
        manifiesto = os.path.join(carpeta, ".dark_project.json")
        estado = {"version": 1, "nombre_proyecto": nombre, "huella": huella, "tipo": f"agente_{tipo}",
                  "pedido": encargo[:2000], "encargo": encargo, "tarea": (tarea or encargo)[:200], "sin_nombre": sin_nombre, "estado": "en_progreso",
                  "actualizado": datetime.datetime.now().isoformat()}
        self._escribir_json_atomico(manifiesto, estado)
        self._apuntar_a_medias(carpeta)                 # ya: si D.A.R.K. se cierra a mitad, también se puede seguir
        self._estado_proyecto_activo, self._ruta_estado_proyecto_activo = estado, manifiesto
        try:
            entrega, taller = self._trabajar_con_agente(encargo, carpeta, tipo)
            if not entrega.ok:
                # «en_progreso» y «fallido» son los que se retoman si se pide lo mismo otra vez.
                estado["estado"] = "fallido" if entrega.motivo == "agotado" else "en_progreso"
                return self._motivo_de_parada(entrega, "la página" if tipo == "web" else "el programa", guardado=True)
            archivos, hecho = entrega.archivos, taller.foto()
            if sin_nombre:
                carpeta = self._llamar_carpeta(carpeta, self._nombre_de_lo_hecho(tipo, hecho))
                manifiesto = self._ruta_estado_proyecto_activo = os.path.join(carpeta, ".dark_project.json")
                estado["nombre_proyecto"] = os.path.basename(carpeta)
            como = "ábrala con doble clic en «index.html»" if tipo == "web" else ""
            if tipo != "web" and (entrada := agente_codigo.entrada_de_programa(hecho)):
                lanzador = agente_codigo.crear_lanzador(carpeta, entrada, hecho[entrada])
                como = f"se abre con doble clic en «{lanzador.name}»"
            estado.pop("encargo")
            estado.update(estado="completo", archivos=archivos, mapa=self._mapa_archivos_proyecto(carpeta, archivos),
                          turnos=entrega.turnos, avisos=entrega.avisos[:5], terminado=datetime.datetime.now().isoformat())
            self._registrar_ultimo_proyecto(carpeta, encargo)
            partes = [entrega.resumen.rstrip(), f"Está en {nombrar_lugar(carpeta)}" + (f"; {como}." if como else ".")]
            return " ".join(p for p in [*partes, *self._avisos_hablados(entrega)] if p)
        finally:
            estado["actualizado"] = datetime.datetime.now().isoformat()
            self._escribir_json_atomico(manifiesto, estado)
            self._estado_proyecto_activo = self._ruta_estado_proyecto_activo = None

    @staticmethod
    def _avisos_hablados(entrega):
        if entrega.motivo == "mejor_version":
            dichos = ["Le entrego la mejor versión que funcionaba, aunque no quedó del todo como yo quería."]
        else:
            dichos = [a for a in entrega.avisos if a != entrega.suyo][:3 if entrega.cambios else 1]
            dichos[:1] = [f"Tenga en cuenta: {a}" for a in dichos[:1]]
        return [*dichos, *([entrega.suyo if dichos else f"Tenga en cuenta: {entrega.suyo}"] if entrega.suyo else [])]

    @_un_proyecto_a_la_vez
    def cambiar_proyecto(self, pedido, lugar):
        """Un cambio en algo que ya existe, sea del coder o no. Si no sale bien, queda como estaba, también si D.A.R.K. se cierra a mitad."""
        self._diario = None
        hecho = self._cambiar_proyecto(pedido, lugar)
        if self._diario and not self._diario.cerrar() and isinstance(hecho, dict):      # algo no volvió a su sitio: el diario se queda
            hecho["mensaje"] = hecho["error"] = hecho["mensaje"].replace(" Todo quedó como estaba.", "") + " No pude dejarlo todo como estaba; lo intento otra vez en cuanto vuelva a arrancar."
        return f"{hecho} {self._lo_recuperado()}".rstrip() if isinstance(hecho, str) else hecho

    def _lo_recuperado(self):
        """Lo que se dejó como estaba al arrancar, porque la vez anterior se cerró a mitad. Se cuenta una vez."""
        carpetas, self._recuperados = self._recuperados, []
        if not carpetas:
            return ""
        return f"Por cierto: la última vez me cerré a mitad de un cambio en {self._lista([nombrar_lugar(c) for c in carpetas])}, así que lo dejé como estaba antes."

    def _cambiar_proyecto(self, pedido, lugar):
        estado = {}
        manifiesto = os.path.join(lugar.carpeta, ".dark_project.json")
        try:
            with open(manifiesto, "r", encoding="utf-8") as fuente:
                estado = json.load(fuente)
        except (OSError, ValueError):
            pass
        if estado.get("tipo") == "app_react":           # se compila: tiene su propio camino
            self._registrar_ultimo_proyecto(lugar.carpeta)
            return self.modificar_ultimo_proyecto(pedido)
        nombres = list(lugar.solo) or os.listdir(lugar.carpeta)
        web = "index.html" in nombres or bool(lugar.solo) and nombres[0].lower().endswith((".html", ".htm"))
        tipo = "web" if web and "package.json" not in nombres else "programa"
        try:
            entrega, taller = self._trabajar_con_agente(pedido, lugar.carpeta, tipo, "cambiar", lugar.solo)
        except Exception:                               # el agente ya dejó cada archivo como estaba
            traceback.print_exc()
            return self._no_salio("Tropecé con un fallo mío a mitad del cambio. Todo quedó como estaba.")
        if not entrega.ok:
            parada = self._motivo_de_parada(entrega, "el cambio")
            quedo = f"No pude devolver {self._lista(taller.resisten)} a como estaba: Windows no me deja." if taller.resisten else "Todo quedó como estaba."
            parada["mensaje"] = parada["error"] = f"{parada['mensaje']} {quedo}"
            return parada
        try:
            cambiados = {r: taller.originales[r] for r in taller.cambiados()}
            if not cambiados:                           # decir «ya está» sin haber tocado nada es mentirle
                if not entrega.resumen or _DICE_QUE_LO_HIZO.search(entrega.resumen) and not re.search(r"\bno\s+(?:hace|hac[ií]a|hizo)\s+falta\b|\bya\s+(?:estaba|era|ten[ií]a|sal[ií]a|dec[ií]a)", entrega.resumen, re.I):
                    return "No llegué a cambiar nada: lo que intenté no encajó y lo dejé como estaba. Dígame qué parte quiere cambiar y qué tiene que poner, y lo intento otra vez."
                return f"{entrega.resumen.rstrip()} No he cambiado nada."
            self._respaldos.guardar(lugar.carpeta, cambiados, pedido)
            self._diario.cerrar(guardado=True)
            self._diario = None
        except OSError as error:                        # sin copia para volver atrás no se deja ningún cambio
            print(f"[Código] no pude guardar los originales: {error}")
            taller.deshacer()
            return self._no_salio("No pude guardar una copia para poder deshacerlo, así que no dejé el cambio. Mire si queda sitio en el disco.")
        self._registrar_ultimo_proyecto(lugar.carpeta, solo=lugar.solo)
        if estado:
            estado["archivos"] = entrega.archivos
            estado["mapa"] = self._mapa_archivos_proyecto(lugar.carpeta, entrega.archivos)
            estado["actualizado"] = datetime.datetime.now().isoformat()
            self._escribir_json_atomico(manifiesto, estado)
        print(f"[Código] cambios en {lugar.carpeta}: {', '.join(entrega.cambios)}")
        return " ".join([entrega.resumen.rstrip(), *self._avisos_hablados(entrega)])

    def explicar_proyecto(self, pregunta, lugar):
        entrega, _ = self._trabajar_con_agente(pregunta, lugar.carpeta, "programa", "explicar", lugar.solo)
        return entrega.resumen if entrega.ok else self._motivo_de_parada(entrega, "la lectura")

    def deshacer_cambio(self, texto=""):
        """«Deshaz el último cambio»: el del proyecto que se nombra o, si no se nombra ninguno, el último de todos."""
        if not _CANDADO_PROYECTOS.acquire(blocking=False):
            return "Ahora mismo estoy escribiendo código. Pídamelo en cuanto termine y lo deshago."
        try:
            carpeta = None
            if self._dice_cual(texto):
                lugar = encontrar_lugar(texto, self._proyectos_conocidos())
                carpeta = lugar.carpeta
                if not carpeta:                         # nombra algo que no aparece: jamás se deshace otra cosa
                    return ("Hay varias con ese nombre: " + self._lista([nombrar_lugar(o) for o in lugar.opciones]) + ". Dígame cuál y lo deshago."
                            if lugar.opciones else "No encuentro eso que quiere deshacer. Si es lo último que cambié, dígame «deshaz el último cambio».")
            ficha, devueltos, respetados = self._respaldos.deshacer(carpeta)
        finally:
            _CANDADO_PROYECTOS.release()
        if ficha is None:
            return " ".join(filter(None, ["No tengo ningún cambio que deshacer" + (" ahí." if carpeta else "."), self._lo_recuperado()]))
        sitio = nombrar_lugar(ficha["carpeta"])
        if not devueltos:
            return f"No lo deshice: {self._lista(respetados)}, en {sitio}, cambió después de que yo lo tocara y perdería eso."
        pedido = textwrap.shorten(ficha.get("pedido") or "", 90, placeholder="…").rstrip(" .")
        hecho = f"Deshecho{f' lo de «{pedido}»' if pedido else ''}. {self._lista(devueltos)}, en {sitio}, " + ("queda" if len(devueltos) == 1 else "quedan") + " como antes."
        if respetados:
            hecho += f" No toqué {self._lista(respetados)}: alguien lo cambió después que yo."
        return hecho

    _DESHACER_SIN_NOMBRE = frozenset(
        "deshaz deshacer deshagas deshagalo revierte revertir anula vuelve volver deja dejala dejalo devuelve cambio cambios modificacion "
        "ultimo ultima anterior version estaba como antes hiciste cambiaste tocaste hicimos pagina paginas web sitio app aplicacion programa "
        "script proyecto codigo carpeta archivo juego dark por favor puedes todo eso esto".split())

    @classmethod
    def _dice_cual(cls, texto):
        """True si, además de «deshaz el último cambio de la página», se nombra de cuál."""
        plano = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
        return any(len(p) > 3 and p not in cls._DESHACER_SIN_NOMBRE for p in re.findall(r"[a-z0-9]+", plano))

    @staticmethod
    def _lista(cosas, y="y"):
        cosas = list(cosas)
        if len(cosas) > 4:
            cosas = [*cosas[:3], f"{len(cosas) - 3} más"]
        return cosas[0] if len(cosas) == 1 else ", ".join(cosas[:-1]) + f" {y} {cosas[-1]}"

    RECIENTE = 2 * 3600
    _RE_NEGATIVA = re.compile(r"(?:no|nada|ningun[ao]|d[eé]jal[oa]|olv[ií]dal[oa]|cancela\w*|da igual|mejor no)(?:[,\s]+(?:no|gracias|d[eé]jal[oa]|olv[ií]dal[oa]|nada|ya))*", re.IGNORECASE)
    _RE_AFIRMATIVA = re.compile(r"(?:s[ií]|es[eao]|correcto|exacto|claro|vale|ok|por supuesto)(?:[,\s]+(?:s[ií]|es[eao]|es[eao] mism[oa]|claro|por favor|es|la|el|misma|mismo))*", re.IGNORECASE)
    _RE_SIGUE = re.compile(r"(?:(?:s[ií]|claro|vale|ok|dale|venga|por favor|adelante|hazlo|sigue|siga|contin[uú]a|contin[uú]e|con es[eao]|t[eé]rmin[ae]l[ao]|ac[aá]b[ae]l[ao])\b[,\s]*)+", re.IGNORECASE)
    _RE_DETALLE = re.compile(r"(?:que|el|la|los|las|un|una|m[aá]s|menos|con|sin|quiero|me gustar[ií]a)\b", re.IGNORECASE)

    def _ultimo_como(self, texto, proyectos):
        """El último del que puede hablar la frase: «la página» no es el script que se hizo después."""
        web, programa = self._RE_ES_WEB.search(texto), self._RE_ES_PROGRAMA.search(texto)
        if bool(web) == bool(programa):
            return proyectos[0]

        def es_web(p):
            return any(s.lower().endswith((".html", ".htm")) for s in p["solo"]) if p.get("solo") else os.path.isfile(os.path.join(p["carpeta"], "index.html"))
        return next((p for p in proyectos if es_web(p) == bool(web)), None)

    def ubicar(self, texto, modo="cambiar", seguro=True):
        """{"ruta"} de lo que se menciona o {"decir"} si hay que preguntar; la respuesta se recoge en `elegir`.

        Sin `seguro`, la frase también puede hablar de otra cosa («la tienda», «el programa»): None si no aparece."""
        proyectos = self._proyectos_conocidos()
        lugar = encontrar_lugar(texto, proyectos)
        self._eleccion = None
        espera = {"pedido": texto, "modo": modo, "opciones": [], "ts": time.time()}
        if not lugar.carpeta and not lugar.opciones:
            ultimo = self._ultimo_como(texto, proyectos) if proyectos else None          # «ponle el fondo rojo»
            reciente = ultimo is not None and time.time() - (ultimo.get("ts") or 0) <= self.RECIENTE
            if reciente and (not lugar.buscado or lo_nombra(ultimo, lugar.buscado.split())):
                lugar = Lugar(ultimo["carpeta"], tuple(ultimo.get("solo") or ()))
            elif lugar.posible or ultimo is not None and not lugar.buscado:
                if not seguro:
                    return None
                quizas = lugar.posible or os.path.join(ultimo["carpeta"], *(ultimo.get("solo") or ())[:1])
                self._eleccion = {**espera, "opciones": [quizas]}
                return {"decir": f"¿Se refiere a {nombrar_lugar(quizas)}?"}
        if lugar.carpeta:
            return self._en_esa_ruta(espera, os.path.join(lugar.carpeta, *lugar.solo[:1]))
        if not seguro and not lugar.opciones:
            return None
        self._eleccion = {**espera, "opciones": list(lugar.opciones)}
        if lugar.opciones:
            return {"decir": f"Hay varias: {self._lista([nombrar_lugar(o) for o in lugar.opciones], 'o')}. ¿Cuál?"}
        if lugar.buscado:
            return {"decir": f"No encuentro nada que se llame «{lugar.buscado}». ¿Qué nombre tiene la carpeta?"}
        return {"decir": "¿En qué carpeta o proyecto? Con el nombre me basta."}

    def en_lo_ultimo(self, texto):
        """El cambio, en lo que se tocó hace un rato: la frase habla de una parte de una página y nadie más la ha entendido. None si no hay nada reciente."""
        proyectos = self._proyectos_conocidos()
        ultimo = self._ultimo_como(texto, proyectos) if proyectos else None
        if ultimo is None or time.time() - (ultimo.get("ts") or 0) > self.RECIENTE:
            return None
        self._eleccion = None
        return self._en_esa_ruta({"pedido": texto, "modo": "cambiar", "opciones": [], "ts": time.time()}, os.path.join(ultimo["carpeta"], *(ultimo.get("solo") or ())[:1]))

    def proyecto_dicho(self, texto, seguro=False):
        """El cambio que pide una frase que no dice claramente que habla de código, si nombra un proyecto que está en el equipo; None si no.

        `seguro`: habla de una carpeta y de lo que lleva dentro una página. Entonces, si no aparece, se pregunta."""
        ruta = proyecto_en_la_frase(texto, self._proyectos_conocidos())
        if ruta:
            self._eleccion = None
            return self._en_esa_ruta({"pedido": texto, "modo": "cambiar", "opciones": [], "ts": time.time()}, ruta)
        return self.ubicar(texto, "cambiar") if seguro else None

    def _en_esa_ruta(self, espera, ruta):
        """El pedido listo para trabajar, o la pregunta que todavía falta."""
        if not self._ruta_permitida(ruta):
            return {"decir": "Esa carpeta es del sistema y no la toco."}
        if os.path.isdir(ruta) and es_carpeta_base(ruta):
            self._eleccion = {**espera, "opciones": [], "ts": time.time()}
            return {"decir": f"En {nombrar_lugar(ruta)} hay de todo. ¿Qué carpeta o qué archivo de ahí?"}
        if espera["modo"] == "cambiar" and sin_detalle(espera["pedido"], ruta):
            self._eleccion = {**espera, "ruta": ruta, "ts": time.time()}
            return {"decir": f"¿Qué le cambio a {nombrar_lugar(ruta)}?"}
        return {"pedido": espera["pedido"], "modo": espera["modo"], "ruta": ruta, "nombre": nombrar_lugar(ruta)}

    def elegir(self, texto, es_cambio=False):
        """Lo que se contesta a la pregunta de `ubicar`, o None si la frase habla de otra cosa.

        `es_cambio`: la frase, por sí sola, pide un cambio («ponle el fondo rojo»).
        Solo vale una frase que no diga nada más que la elección: «pon la última canción» no elige la última carpeta."""
        espera, dicho = self._eleccion, " ".join((texto or "").split()).strip(" .!¡¿?")
        if not espera or not dicho or time.time() - espera["ts"] > 180:
            return None
        if self._RE_NEGATIVA.fullmatch(dicho):
            self._eleccion = None
            return {"decir": "De acuerdo, no toco nada."}
        if "ruta" in espera:                            # «¿Qué le cambio a la calculadora?»
            self._eleccion = None
            if "?" in texto or not (es_cambio or self._RE_DETALLE.match(dicho)):
                return None
            return self._en_esa_ruta({**espera, "pedido": f"{espera['pedido']}: {dicho}"}, espera["ruta"])
        ruta, opciones = None, espera["opciones"]
        if len(opciones) == 1 and (self._RE_AFIRMATIVA.fullmatch(dicho) or espera["modo"] == "seguir" and self._RE_SIGUE.fullmatch(dicho)):
            ruta = opciones[0]
        elif opciones:
            orden = {"primera": 0, "primero": 0, "segunda": 1, "segundo": 1, "tercera": 2, "tercero": 2, "cuarta": 3, "cuarto": 3, "ultima": -1, "ultimo": -1}
            palabras = unicodedata.normalize("NFKD", dicho).encode("ascii", "ignore").decode().lower().split()
            numero = next((orden[p] for p in palabras if p in orden), None)
            resto = " ".join(p for p in palabras if p not in orden)
            if numero is not None and numero < len(opciones):
                elegida = opciones[numero]
                ruta = elegida if solo_nombra(f"{resto} {os.path.basename(elegida)}", nombrar_lugar(elegida)) else None
            elif numero is None:
                posibles = [o for o in opciones if solo_nombra(dicho, nombrar_lugar(o))]
                ruta = posibles[0] if len(posibles) == 1 else None
        if ruta is None and (not opciones or len(opciones) == 1) and len(dicho.split()) <= 7:
            lugar = encontrar_lugar(f"la carpeta {dicho}", self._proyectos_conocidos())
            hallada = os.path.join(lugar.carpeta, *lugar.solo[:1]) if lugar.carpeta else ""
            ruta = hallada if hallada and solo_nombra(dicho, nombrar_lugar(hallada)) else None
        if not ruta:
            return None
        self._eleccion = None
        return self._en_esa_ruta(espera, ruta)

    _MODOS_PARECIDOS = {
        **dict.fromkeys(("editar", "modificar", "arreglar", "corregir", "anadir", "añadir", "actualizar", "mejorar"), "cambiar"),
        **dict.fromkeys(("leer", "revisar", "analizar", "resumir"), "explicar"),
    }
    _RE_PIDE_NUEVO = re.compile(r"\bnuev[oa]s?\b|\bdesde cero\b|\botr[oa] (?:p[áa]gina|web|app|aplicaci[óo]n|programa|proyecto|script|juego)\b"
                                r"|\b(?:crea|cr[ée]ame|hazme|constr[úu]yeme|escr[íi]beme|quiero|necesito) un[oa]?\b", re.IGNORECASE)

    def _ya_es_un_proyecto(self, ruta_destino, texto):
        """Sin modo, una ruta a algo que ya tiene código es para cambiarlo: crear ahí dejaría un proyecto dentro de otro."""
        ruta = self._resolver_ruta(ruta_destino)
        if self._RE_PIDE_NUEVO.search(texto):
            return False
        codigo = tuple(agente_codigo.EXTENSIONES_CODIGO)
        if os.path.isfile(ruta):
            return ruta.lower().endswith(codigo)
        if not os.path.isdir(ruta) or es_carpeta_base(ruta):
            return False
        try:
            nombres = [n.lower() for n in os.listdir(ruta)]
        except OSError:
            return False
        return ".dark_project.json" in nombres or any(n.endswith(codigo) and not n.endswith((".md", ".txt", ".json", ".csv")) for n in nombres)

    def tool_escribir_codigo(self, tarea=None, nombre_archivo="codigo_generado",
                             extension="py", ruta_destino=None,
                             contenido_md=None, descripcion=None, tema=None, modo=None):
        """Handler real de escribir_codigo.

        `modo`: crear (por defecto), seguir (lo que quedó a medias en `ruta_destino`), cambiar, explicar o deshacer. En los tres últimos `ruta_destino` es la carpeta o
        el archivo del que se habla; sin ella se busca por el nombre que diga `tarea`.
        `contenido_md` es una especificación aprobada o un documento con el contenido real de la página.
        """
        texto_tarea = pedida = (tarea or descripcion or tema or "").strip()
        if not texto_tarea:
            return "Necesito una descripción para escribir código."

        modo = self._MODOS_PARECIDOS.get(str(modo or "").strip().lower(), modo)
        if modo == "seguir" and ruta_destino:
            return self.seguir_a_medias(self._resolver_ruta(ruta_destino))
        if modo not in ("cambiar", "explicar", "deshacer") and ruta_destino and not contenido_md and self._ya_es_un_proyecto(ruta_destino, texto_tarea):
            modo = "cambiar"
        if modo == "deshacer":
            return self.deshacer_cambio(texto_tarea)
        if modo in ("cambiar", "explicar"):
            ruta = self._resolver_ruta(ruta_destino) if ruta_destino else ""
            if not ruta:
                donde = self.ubicar(texto_tarea, modo)
                if "decir" in donde:
                    return donde["decir"]
                ruta = donde["ruta"]
            if not os.path.exists(ruta):
                return "Esa carpeta ya no está en su sitio."
            if not self._ruta_permitida(ruta):
                return "Esa carpeta es del sistema y no la toco."
            lugar = Lugar(ruta) if os.path.isdir(ruta) else lugar_de_archivo(ruta)
            return (self.explicar_proyecto if modo == "explicar" else self.cambiar_proyecto)(texto_tarea, lugar)

        destino = self._resolver_ruta(
            ruta_destino or os.path.expanduser("~/Desktop")
        )
        if not self._ruta_permitida(destino):
            return "No puedo escribir código en esa ubicación (ruta protegida)."

        # Con documento -> forzar pipeline proyecto
        ruta_contenido = self._resolver_ruta(contenido_md) if contenido_md else None
        tiene_contenido = bool(ruta_contenido and os.path.isfile(ruta_contenido))

        # Dos encargos tienen kit propio: las apps con servidor, cuentas o pedidos, que se compilan, y el mundo 3D que
        # se recorre con el scroll, con sus figuras. Todo lo demás lo escribe el agente para ese encargo, sin plantilla.
        especificacion = self._es_especificacion(ruta_contenido) if tiene_contenido else None
        if especificacion is not None and especificacion.stack() == "react":
            print("[Código] tool_escribir_codigo: app de React (kit)")
            return self.generar_app_react(especificacion, ruta_contenido, destino)
        if tiene_contenido:
            with open(ruta_contenido, "r", encoding="utf-8", errors="replace") as fuente:
                material = fuente.read().strip()
        if especificacion is not None:
            if especificacion.stack() == "inmersivo" and self._pide_3d(material):
                print("[Código] tool_escribir_codigo: web 3D (kit inmersivo)")
                return self.generar_web_inmersiva(especificacion, ruta_contenido, destino)
            titulo = material.lstrip("# ").partition("\n")[0].removeprefix("Especificación:").strip()
            return self.crear_con_agente(
                f"{titulo}\n\nEl plan, acordado con la persona. Constrúyelo entero:\n{material}",
                self._nombre_de_encargo(titulo), destino, "programa" if especificacion.stack() == "python" else "web", tarea=pedida)
        if tiene_contenido:
            if agente_codigo.tokens(material) > 7000:
                # No cabe en cada petición junto al código: el camino antiguo lo reparte por secciones.
                resultado = self.generar_proyecto_completo(
                    texto_tarea, nombre_archivo or "proyecto", destino, contenido_md_path=ruta_contenido)
                if resultado:
                    return resultado
            else:
                texto_tarea += ("\n\nCONTENIDO REAL (es lo que tiene que leerse en la página, con sus datos y sin inventar otros)\n"
                                + material)
        suelto = (extension or "").lower().lstrip(".")
        if suelto in ("cs", "java", "css", "js") and not self._RE_ES_WEB.search(texto_tarea):
            # Un archivo suelto en un lenguaje que aquí no se puede ejecutar para comprobarlo.
            return self._generar_archivo_simple(texto_tarea, nombre_archivo or "codigo_generado", suelto, destino)
        return self.crear_con_agente(texto_tarea, nombre_archivo, destino, self._tipo_de_encargo(texto_tarea, extension), tarea=pedida)
