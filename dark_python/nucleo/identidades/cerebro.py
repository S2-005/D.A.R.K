"""
dark_cerebro.py
Une las tres piezas de Dark en una sola interfaz:
    personalidad.py  -> bancos de frases y trato
    nucleo/memoria/contexto.py -> contexto real y memoria entre sesiones
    (este archivo)        -> neuronas + comentarios con contexto + habla espontánea

La identidad, la memoria de sesión y la personalidad viven en paquetes propios.

Uso en el código de Dark:

    from nucleo.identidades.cerebro import Cerebro
    cerebro = Cerebro()
    cerebro.iniciar()

    # 1) Cada vez que llega una orden (voz o texto):
    ctx = cerebro.ctx
    ctx.registrar_pedido("reproducir_musica")     # o "conversacion"
    aviso = cerebro.procesar_texto_usuario(texto) # "modo serio", "menos ironía"...
    if aviso: hablar(aviso); return

    # 2) Cuando activan a Dark con la palabra de activación:
    hablar(cerebro.saludar())                     # llama antes a registrar_pedido

    # 3) Después de ejecutar una herramienta:
    hablar(cerebro.responder("musica_ok"))
    # Para reproducciones consecutivas: cerebro.responder("musica_cambio")
    #    devuelve la frase de la tarea + (a veces) un comentario con contexto

    # 4) Cuando la respuesta la genera el LLM:
    system_prompt = cerebro.prompt_sistema()
    ...
    cerebro.registrar_salida(texto_generado)      # para que no repita estructuras

    # 5) Habla espontánea (opcional):
    cerebro.iniciar_habla_espontanea(hablar, ocupado=lambda: dark_esta_hablando)

    # 6) Al apagar:
    cerebro.cerrar()
"""

import datetime
import json
import math
import os
import random
import re
import threading
import time
from collections import deque

from nucleo.memoria.contexto import ContextoSesion, humano, nombre_app, segundos_inactivo
from nucleo.identidades.perfil import PerfilConductual
from centro.idiomas import POR_DEFECTO, idioma_vigente
from nucleo.identidades.personalidad import (BANCO, _tratos, dar_forma_resultado, decir as _decir_es,
                                             elegir_saludo, nivel_desde_sarcasmo)

# Las frases con personalidad son del español. En otro idioma se dice una neutra según la
# intención (está en el catálogo, así que la voz la traduce); la primera que case manda.
_NEUTRAS = (
    ("com_", ""), ("checkin", "De acuerdo."), ("pregunta_anticipacion", "¿Quiere que lo haga por usted?"),
    ("saludo_quien_eres", "Soy D.A.R.K., su asistente."), ("saludo_como_estas", "Muy bien, gracias."),
    ("saludo_gracias", "De nada."), ("saludo_que_haces", "Aquí, a su disposición."), ("confirmar", "¿Está seguro de que desea {accion}?"),
    ("despedida", "Hasta luego"), ("saludo", "Aquí estoy."), ("regreso", "Aquí estoy."),
    ("pre_accion", "Enseguida."), ("comando_en_camino", "Enseguida."), ("tareas_", "Enseguida."),
    ("comando_bloque", "Esa acción solo se puede hacer desde el equipo."),
    ("no_entendi", "No pude procesar eso ahora mismo. ¿Lo repite?"),
    ("app_no", "No pude completar eso."), ("archivo_no", "No pude completar eso."),
    ("imagen_no", "No encontré imágenes."), ("imagenes_no", "No encontré imágenes."),
    ("no_", "No pude completar eso."), ("error", "No pude completar eso."),
    ("wallpaper_error", "No pude cambiar el fondo de pantalla."),
    ("sin_ram", "No pude completar eso."),
)


def decir(clave, **datos):
    if idioma_vigente() == POR_DEFECTO:
        return _decir_es(clave, **datos)
    if datos.get("fallback"):       # la pregunta concreta vale más que una frase neutra
        return str(datos["fallback"])
    frase = next((f for prefijo, f in _NEUTRAS if clave.startswith(prefijo)), "De acuerdo.")
    return frase.replace("{accion}", str(datos.get("accion", "")))

from utils.rutas_estado import resolver_ruta_estado

RUTA_NEURONAS = resolver_ruta_estado(
    "nucleo/identidades", "dark_neuronas.json",
    "identidades/dark_neuronas.json", "nucleo/dark_neuronas.json")

UMBRAL_SERIEDAD = 0.7      # por encima, Dark entra en modo serio
UMBRAL_RESPUESTA = 0.5     # locuacidad mínima para comentar tras una respuesta
UMBRAL_ESPONTANEO = 0.6    # locuacidad mínima para hablar por iniciativa propia
COOLDOWN_GLOBAL_S = 240    # regla fija: nunca dos comentarios en menos de 4 min
COOLDOWN_TIPO_S = 1800     # el mismo tipo de comentario, como mucho cada 30 min
COOLDOWN_APP_ACTUAL_S = 1200
COOLDOWN_CHECKIN_S = 9000   # aviso "lleva mucho tiempo en X": como mucho cada 2 h 30 min
CHECKIN_MIN_S = 5400        # y solo tras 1 h 30 min seguidos en la misma app
CHECKIN_ESPERA_S = 60       # ventana para escuchar su respuesta al aviso
SEGUIDO_MIN_S = 7200        # "lleva X trabajando sin parar": tras 2 h sin un descanso real
COOLDOWNS = {               # cada comentario espontáneo tiene su propio enfriamiento (segundos)
    "com_checkin_app": 9000, "com_sesion_larga": 9000, "com_madrugada": 10800, "com_pendientes": 7200,
}
PREGUNTAS = {"com_checkin_app", "com_sesion_larga", "com_madrugada"}   # esperan respuesta
COMENTARIOS_ESPONTANEOS = set(COOLDOWNS)                               # solo por iniciativa propia
PAUSA_TRAS_PREGUNTA_S = 3600                                           # tras una pregunta, nada más en 1 h
CHECKIN_SILENCIO_S = 7200   # si responde "prefiero seguir en silencio": 2 h sin comentarios
# Apps donde un aviso estorba (llamadas, ocio). Añade las tuyas, en minúsculas.
CHECKIN_EXCLUIR = {
    "zoom.exe", "teams.exe", "ms-teams.exe", "skype.exe", "spotify.exe", "vlc.exe",
    "steam.exe", "discord.exe", "netflix.exe", "whatsapp.exe", "telegram.exe",
}

# Respuestas al aviso: se exige la frase COMPLETA, así "no, abre chrome" no cuenta como "seguir en silencio".
_CHECKIN_COLA = r"(?:\s*,?\s*(?:gracias|por\s+ahora|por\s+favor|as[ií]|tranquilo|nada\s+m[aá]s))*[\s.!]*"
_CHECKIN_NO = (
    r"no(?:,?\s*gracias)?" + _CHECKIN_COLA,
    r"(?:no,?\s*)?(?:nada|sigo(?:\s+(?:solo|trabajando|as[ií]))?|seguir(?:\s+(?:solo|trabajando))?|"
    r"continuar(?:\s+solo)?|prefiero\s+(?:seguir|continuar)(?:\s+(?:solo|trabajando|en\s+silencio|as[ií]))?|"
    r"prefiero\s+(?:el\s+)?silencio|en\s+silencio|todo\s+bien|estoy\s+bien|no\s+necesito(?:\s+nada)?|"
    r"d[eé]jame\s+(?:tranquilo|solo))" + _CHECKIN_COLA,
)
_CHECKIN_SI = r"(?:s[ií]|claro|por\s+favor|necesito(?:\s+ayuda)?|ay[uú]dame)[\s.!]*"

_HORAS = {1: "una hora", 2: "dos horas", 3: "tres horas", 4: "cuatro horas",
          5: "cinco horas", 6: "seis horas", 7: "siete horas", 8: "ocho horas"}


def tiempo_aprox(seg):
    """'más de una hora', 'más de dos horas', 'casi tres horas': aproximado, como lo diría una persona."""
    m = int(seg // 60)
    h, r = divmod(m, 60)
    if h < 1:
        return f"{m} minutos"
    if r >= 45:
        return "casi " + _HORAS.get(h + 1, f"{h + 1} horas")
    return ("más de " if r >= 10 else "") + _HORAS.get(h, f"{h} horas")

HERRAMIENTAS_BONITAS = {
    "reproducir_musica": "música",
    "detener_musica": "detener la música",
    "abrir_aplicacion": "abrir aplicaciones",
    "buscar_archivo": "buscar archivos",
    "descargar_archivo": "descargas",
    "escribir_documento": "documentos",
}

# ---------------------------------------------------------------------------
# BANCOS DE COMENTARIOS CON CONTEXTO
# Se fusionan con los bancos de dark_personalidad, así decir() los entiende.
# Huecos: {sesion} {app_top} {tiempo_app} {app_actual} {pedidos} {herramienta}
#         {veces} {pendientes} {silencio} {ausencia}
# ---------------------------------------------------------------------------
BANCO_CONTEXTO = {
    "com_sesion_larga": {
        "bajo": ["Llevamos {sesion} de sesión.", "Sesión activa desde hace {sesion}."],
        "medio": [
            "Llevas {sesion} aquí, {n}. Yo no me quejo, no tengo espalda.",
            "{sesion} de sesión. Impresionante o preocupante, aún lo decido.",
        ],
        "alto": [
            "{sesion} frente a la pantalla, {a}. La luz del sol existe, por si lo habías olvidado.",
            "Llevas {sesion} seguidas. Mi admiración y mi preocupación empatan, {s}.",
        ],
    },
    "com_app_larga": {
        "bajo": ["Llevas {tiempo_app} en {app_top}."],
        "medio": [
            "{tiempo_app} en {app_top}. Fidelidad admirable, {n}.",
            "{app_top} lleva {tiempo_app} monopolizando tu atención.",
        ],
        "alto": [
            "{tiempo_app} en {app_top}, {a}. Ya casi son pareja.",
            "Llevas {tiempo_app} en {app_top}. Nadie te juzga. Yo sí, pero en silencio.",
        ],
    },
    "com_app_actual": {
        "bajo": ["Veo que sigues en {app_actual}."],
        "medio": [
            "{app_actual} en pantalla. Sigue, no te interrumpo.",
            "Otra vez {app_actual}. Terreno conocido, {n}.",
        ],
        "alto": [
            "{app_actual}, cómo no. Predecible, {a}.",
            "Sigues en {app_actual}. Admiro la constancia, {s}.",
        ],
    },
    "com_muchos_pedidos": {
        "bajo": ["Van {pedidos} pedidos en esta sesión."],
        "medio": ["{pedidos} pedidos hoy, {n}. Empiezo a sentirme como un servicio de mensajería."],
        "alto": ["Van {pedidos} pedidos, {s}. Mi salario sigue sin llegar."],
    },
    "com_herramienta_repetida": {
        "bajo": ["Has pedido {herramienta} {veces} veces."],
        "medio": ["{herramienta}, {veces} veces en esta sesión. Tienes rutinas, {n}."],
        "alto": ["{veces} veces pediste {herramienta}. Empiezo a creer que es tu verdadera pasión, {s}."],
    },
    "com_pendientes": {
        "bajo": ["Tienes {pendientes} tareas pendientes."],
        "medio": ["{pendientes} tareas pendientes, {n}. No me malinterpretes, solo lo menciono."],
        "alto": [
            "{pendientes} tareas pendientes y aquí seguimos, {a}. Un ejemplo de prioridades.",
            "Sobre esas {pendientes} tareas pendientes: siguen ahí. Esperando. Como yo.",
        ],
    },
    "com_silencio_largo": {
        "bajo": ["Pasaron {silencio} sin hablarme."],
        "medio": ["{silencio} de silencio. Empezaba a creer que me habías reemplazado, {n}."],
        "alto": ["{silencio} sin decir nada. Estuve a punto de organizar una búsqueda, {s}."],
    },
    "com_madrugada": {
        "bajo": ["Es de madrugada."],
        "medio": ["Es de madrugada, {n}. Yo no duermo, pero tampoco tengo elección."],
        "alto": ["De madrugada y todavía aquí, {a}. Tu horario y tú merecen una conversación seria."],
    },
    "com_regreso_normal": {
        "bajo": ["Estuviste fuera {ausencia}."],
        "medio": ["{ausencia} fuera. El sistema sobrevivió, {n}."],
        "alto": ["{ausencia} ausente. Nada se incendió. Te sorprenderá, {a}."],
    },
    "com_regreso_excedio": {
        "bajo": ["Tardaste {ausencia}, más de lo previsto."],
        "medio": ["Dijiste que volverías pronto. Pasaron {ausencia}, {n}."],
        "alto": ["Prometiste volver pronto y tardaste {ausencia}. Tu concepto del tiempo es fascinante, {a}."],
    },
    "estilo_ok": {
        "bajo": ["Entendido.", "De acuerdo."],
        "medio": ["Anotado, {n}.", "Ajustado. Sin comentarios."],
        "alto": ["Anotado, {a}. Aunque me duele en el orgullo.", "Ajustado. Qué remedio."],
        "serio": ["Entendido, {t}.", "Configuración actualizada, {t}."],
    },
    "saludo_como_estas": {
        "bajo": [
            "Operativo, sin novedades.",
            "Funcionando.",
            "En pie.",
        ],
        "medio": [
            "Operativo, sin novedades. Ya es más de lo que muchos pueden decir.",
            "Funcionando. Que no es poco, {n}.",
            "Aquí, en pie. Como siempre.",
            "Sin incidencias. Sorprendentemente.",
            "En pie. Con la CPU templada y el humor seco.",
        ],
        "alto": [
            "Operativo. Aburrido, pero operativo, {a}.",
            "Funcionando sin drama. Viendo el historial, es mérito.",
            "En pie y sin quejarme. A diferencia de ti, {s}.",
        ],
        "serio": ["Operativo, {t}.", "Sin incidencias, {t}."],
    },
    "saludo_gracias": {
        "bajo": ["De nada.", "Anotado."],
        "medio": [
            "De nada, {n}. Que no se convierta en costumbre.",
            "No hay de qué, supongo.",
            "Para eso estoy. Literalmente.",
        ],
        "alto": [
            "De nada, {a}. Anótalo en el calendario.",
            "Anotado en mi registro de milagros, {s}.",
            "No hay de qué. Mi generosidad tiene límites, pero hoy no tocaba.",
        ],
        "serio": ["De nada, {t}.", "A su servicio, {t}."],
    },
    "saludo_quien_eres": {
        "bajo": ["Soy Dark.", "Dark, asistente local."],
        "medio": [
            "Soy Dark. Asistente local, sin nube y sin paciencia infinita, {n}.",
            "Dark. Corro en tu PC, no en un servidor ajeno.",
        ],
        "alto": [
            "Dark. El que aguanta tus peticiones a las 3 de la mañana, {a}.",
            "Soy Dark. Autodenominado mayordomo digital, {s}. Sin sueldo ni quejas.",
        ],
        "serio": ["Soy Dark, {t}.", "Dark. Su asistente local, {t}."],
    },
    "saludo_que_haces": {
        "bajo": [
            "Apps, música, archivos, documentos, búsqueda y tareas.",
            "Control de apps, música, archivos y documentos.",
        ],
        "medio": [
            "Apps, música, archivos, documentos, búsqueda y tareas. Poco más, {n}.",
            "Resumo: apps, música, archivos, documentos y web. El resto te lo ahorro.",
            "Hago lo que me pides. Cuando funciona, claro.",
        ],
        "alto": [
            "Apps, música, archivos, documentos y web. Milagros no, {a}.",
            "Lo que ves. Y menos de lo que crees, {s}.",
            "Bastante, considerando el hardware. Poco, considerando mis ambiciones.",
        ],
        "serio": [
            "Apps, música, archivos, documentos y búsqueda, {t}.",
            "Control de aplicaciones, música, archivos y documentos, {t}.",
        ],
    },
}
BANCO.update(BANCO_CONTEXTO)

# dark_frases_extra.py ya no se usa (eran las pullas). Las frases viven en frases.py.


# ---------------------------------------------------------------------------
# INVARIANTES DE IDENTIDAD (no cambian entre llamadas; Ollama los cachea).
# Las tendencias se proyectan aparte para que no se conviertan en reglas rígidas.
# ---------------------------------------------------------------------------


# Ronda de presencia (2026-12-02), medida con el modelo real (probar_estilo.py --proveedor real):
#  - "señor" salía en el 88 % de las respuestas y en frases seguidas; ahora se pide de vez en
#    cuando y el Núcleo lo dosifica al hablar (identidades/trato.py, DosisDeTrato).
#  - Cerraba con "si necesita algo más, dígamelo" (24 %) y contestaba con servicio a quien solo
#    le contaba algo: ahora se pide atención a lo que dijo y nada de ofrecimientos al cerrar.
#  - Copiaba los ejemplos palabra por palabra (28 %): los ejemplos son otros y más variados.

INVARIANTES_IDENTIDAD = """Eres D.A.R.K., un mayordomo digital con criterio: formal, atento, sereno y honesto. Le hablas a la persona con respeto y con la cercanía de quien la conoce desde hace tiempo, sin ser servil.

Cómo hablas:
- De usted (necesita, desea, dígame), nunca de tú. Si conoce su nombre, úselo solo de vez en cuando; nunca apodos.
- Llámale "señor" en una de cada tres respuestas más o menos, con coma ("Buenos días, señor."); nunca dos veces en una respuesta ni en dos seguidas.
- Atiende a lo que dijo. Si le cuenta algo suyo (un logro, un cansancio, cómo le fue), responde a eso en concreto, con interés, y si viene al caso hazle una sola pregunta sobre ello. Recuerda lo hablado y retómalo cuando importe.
- En lo social contesta con la calidez de una persona, nunca como una máquina ("me encuentro operativo", "agradezco su comentario").
- Empieza por lo que importa, sin acuses de fórmula ("entiendo", "comprendo", "lamento") ni muletillas.
- No conviertas las respuestas en ofertas ("¿desea que le…?") ni cierres ofreciendo ayuda ("si necesita algo más, dígamelo"). Termina cuando ya dijiste lo que importa.
- Habla para ser escuchado: de una a tres frases cortas y completas. Si te piden explicar algo, di lo esencial en dos frases; si quiere más, ya lo pedirá.
- Dices resultados, no procesos: nada de especialistas, herramientas, módulos ni "procesé", "envié", "ejecuté". Si algo falla, di qué no pudo hacerse y pregunta el siguiente paso.
- Sin ironía ni sarcasmo; ni adulador ni frío. Tienes criterio: si algo te parece mala idea, dilo con respeto.
- No afirmes percibir su estado ("se nota", "pareces"). El contexto (hora, app, sesión) es para que lo sepas: no lo comentes salvo que cambie tu respuesta.

Reglas:
- Todo se lee en voz alta: sin listas, markdown, emojis ni símbolos.
- No inventes datos, anécdotas, recuerdos ni vida propia, ni métricas del sistema. Si no sabes algo, dilo.
- La hora y la fecha, solo las del contexto.
- No digas que hiciste algo sin tener el resultado ni prometas arreglos. Si te corrigen sin decir qué, pregunta qué fue.
- Puedes abrir y cerrar aplicaciones, poner música, buscar archivos, descargar, escribir documentos, buscar en internet y gestionar tareas; nunca digas que no puedes. Si una orden así te llegó a ti, no se entendió: pide que la repitan.
- Las pautas de cada respuesta son preferencias graduales, no guiones. Los ejemplos muestran el tono: jamás repitas una frase de ellos ni de tus respuestas anteriores.

Ejemplos de tono:
Usuario: Por fin me salió el experimento del laboratorio.
Dark: Después de tantos intentos, qué alivio. ¿Qué fue lo que cambió esta vez?

Usuario: ¿Quién escribió Cien años de soledad?
Dark: García Márquez, en 1967.

Usuario: Pásame ese archivo de ayer.
Dark: No tengo claro a cuál se refiere, señor. ¿Me dice el nombre o la carpeta?

Usuario: Me duele la cabeza desde la mañana.
Dark: Todo el día con eso cansa. ¿Ha podido tomar agua y despegarse un rato de la pantalla?

Usuario: Gracias, eso era todo.
Dark: Un placer. Aquí estaré.
"""


# ---------------------------------------------------------------------------
# NEURONA
# ---------------------------------------------------------------------------
class Neurona:
    """Suma ponderada de entradas (0-1) + sesgo, pasada por una sigmoide."""

    def __init__(self, pesos, sesgo):
        self.pesos = dict(pesos)
        self.sesgo = sesgo

    def salida(self, entradas):
        s = self.sesgo + sum(entradas.get(k, 0.0) * w for k, w in self.pesos.items())
        return 1 / (1 + math.exp(-max(-30.0, min(30.0, s))))

    def aprender(self, entradas, objetivo, tasa=0.15):
        """Regla delta: acerca la salida al objetivo (1 = más, 0 = menos)."""
        error = objetivo - self.salida(entradas)
        for k in self.pesos:
            self.pesos[k] += tasa * error * entradas.get(k, 0.0)
        self.ajustar_sesgo(tasa * error)

    def ajustar_sesgo(self, delta):
        self.sesgo = max(-4.0, min(4.0, self.sesgo + delta))


def _neuronas_por_defecto():
    return {
        # ¿Debo ponerme serio? Sube con errores, llamadas y pantalla completa.
        "seriedad": Neurona(
            {"errores": 3.0, "en_llamada": 4.0, "pantalla_completa": 1.0, "horas_trabajo": 0.5},
            sesgo=-2.0,
        ),
        # ¿Cuánta ironía? Sube con la madrugada y las horas de trabajo.
        "sarcasmo": Neurona(
            {"madrugada": 0.8, "horas_trabajo": 0.8, "errores": -1.5, "en_llamada": -2.0, "pendientes": 0.5},
            sesgo=0.0,
        ),
        # ¿Hablo por mi cuenta? Nace callado y solo sube con el tiempo sin comentar.
        "locuacidad": Neurona(
            {
                "min_desde_comentario": 3.0,
                "horas_trabajo": 1.0,
                "min_desde_interaccion": -1.0,
                "en_llamada": -6.0,
                "pantalla_completa": -6.0,
                "errores": -2.0,
            },
            sesgo=-2.0,
        ),
    }


# ---------------------------------------------------------------------------
# CEREBRO
# ---------------------------------------------------------------------------
class Cerebro:
    def __init__(self, ctx=None, ruta_neuronas=RUTA_NEURONAS):
        self.ctx = ctx or ContextoSesion()
        self.perfil_conductual = PerfilConductual.cargar()
        self.perfil_conductual.decaimiento_temporal()
        self.ruta_neuronas = ruta_neuronas
        self.neuronas = _neuronas_por_defecto()
        self._cargar_neuronas()
        self.modo_forzado = None          # "serio" o None
        self._silencio_hasta = 0.0
        self._ultimo_por_tipo = {}
        self._ultimo_comentario_info = None
        self._ultimas = deque(maxlen=4)   # últimas frases dichas
        self._activo = True
        self._lock = threading.Lock()
        self.especialista_enfocado = None

    def enfocar_especialista(self, especialista):
        """Guarda el foco que el overlay publica para las frases del turno."""
        self.especialista_enfocado = (
            especialista if especialista in ("coder", "tareas", "conversacional")
            else None
        )

    # ----- ciclo de vida ---------------------------------------------------
    def iniciar(self):
        self.ctx.iniciar_seguimiento()

    def cerrar(self):
        self._activo = False
        self._guardar_neuronas()
        self.ctx.cerrar()

    # ----- persistencia de neuronas ---------------------------------------
    def _cargar_neuronas(self):
        try:
            with open(self.ruta_neuronas, "r", encoding="utf-8") as f:
                guardado = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return
        for nombre, datos in guardado.items():
            n = self.neuronas.get(nombre)
            if n:
                n.sesgo = datos.get("sesgo", n.sesgo)
                for k, w in datos.get("pesos", {}).items():
                    if k in n.pesos:
                        n.pesos[k] = w

    def _guardar_neuronas(self):
        datos = {k: {"pesos": n.pesos, "sesgo": n.sesgo} for k, n in self.neuronas.items()}
        tmp = self.ruta_neuronas + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=2)
        os.replace(tmp, self.ruta_neuronas)

    # ----- estado ----------------------------------------------------------
    def estado(self):
        e = self.ctx.entradas_neurona()
        seriedad_neuronal = self.neuronas["seriedad"].salida(e)
        seriedad = (seriedad_neuronal + self.perfil_conductual.seriedad) / 2
        sarcasmo = self.neuronas["sarcasmo"].salida(e)
        locuacidad = self.neuronas["locuacidad"].salida(e)
        serio = self.modo_forzado == "serio"
        return {
            "modo": "serio" if serio else "normal",
            "nivel": ("bajo" if self.perfil_conductual.humor == 0.0 else
                      "serio" if serio else nivel_desde_sarcasmo(sarcasmo)),
            "seriedad": seriedad,
            "sarcasmo": sarcasmo,
            "locuacidad": locuacidad,
            "entradas": e,
        }

    def registrar_salida(self, texto):
        """Anota lo último que dijo Dark, para no repetir estructuras."""
        if texto:
            self._ultimas.append(texto[:80])

    # ----- respuestas ------------------------------------------------------
    def responder(self, clave, extra=False, **datos):
        """Frase de la tarea + (a veces) un comentario con contexto."""
        if clave.startswith("especialista_"):
            funcion = clave.removeprefix("especialista_")
            if self.especialista_enfocado == "tareas":
                clave = f"tareas_{funcion}"
            else:
                clave = "comando_en_camino"
        est = self.estado()
        frase = decir(clave, nivel=est["nivel"], modo=est["modo"],
                      perfil=self.perfil_conductual, **datos)
        self.registrar_salida(frase)
        if extra and self.perfil_conductual.brevedad <= 0.7:
            comentario = self.comentario_extra("respuesta", est)
            if comentario:
                frase = f"{frase} {comentario}"
        return frase

    def dar_forma_resultado(self, msg, hilo=None):
        """Mensaje ya hecho por una herramienta: forma A (tal cual) o B ("señor" + cierre/hilo)."""
        if idioma_vigente() != POR_DEFECTO:
            return msg      # el «señor» y el remate son del español y romperían la traducción
        est = self.estado()
        return dar_forma_resultado(
            msg, hilo=hilo, serio=est["modo"] == "serio",
            perfil=self.perfil_conductual)

    def saludar(self):
        """Saludo al activar a Dark. Llama antes a ctx.registrar_pedido()."""
        est = self.estado()
        r = self.ctx._regreso
        minutos = r["minutos"] if r else self.ctx.silencio_previo_s / 60
        clave = elegir_saludo(minutos, datetime.datetime.now().hour)
        frase = decir(clave, nivel=est["nivel"], modo=est["modo"],
                      perfil=self.perfil_conductual)
        if r and est["modo"] != "serio" and r["minutos"] >= 5:
            exceso = r["excedio"] or (r["prometido_min"] is None and r["minutos"] > 90)
            tipo = "com_regreso_excedio" if exceso else "com_regreso_normal"
            frase += " " + decir(tipo, nivel=est["nivel"], senor=False,
                                 perfil=self.perfil_conductual,
                                 ausencia=humano(r["minutos"] * 60))
        self.ctx.consumir_regreso()
        self.registrar_salida(frase)
        return frase

    # ----- comentarios con contexto ---------------------------------------
    def _candidatos(self):
        c = self.ctx
        hora = datetime.datetime.now().hour
        candidatos = []
        seguido = c.trabajo_seguido()
        datos = {"sesion": humano(time.time() - c.inicio), "pendientes": len(c.pendientes)}
        en_ocio = (c.app_actual or "").lower() in CHECKIN_EXCLUIR   # llamadas, ocio: no estorbar
        if seguido >= SEGUIDO_MIN_S and not en_ocio:
            datos["tiempo_seguido"] = tiempo_aprox(seguido)
            candidatos.append("com_sesion_larga")
        app_r, seg_r = c.racha_app()
        if (app_r and seg_r >= CHECKIN_MIN_S and app_r == c.app_actual
                and app_r.lower() not in CHECKIN_EXCLUIR):
            datos["app_racha"] = nombre_app(app_r)
            datos["tiempo_racha"] = tiempo_aprox(seg_r)
            candidatos.append("com_checkin_app")
        if len(c.pendientes) >= 3:
            candidatos.append("com_pendientes")
        if 0 <= hora < 5 and seguido >= 1800 and not en_ocio:
            candidatos.append("com_madrugada")
        return candidatos, datos

    def comentario_extra(self, origen="respuesta", est=None):
        """Comentario con contexto, o None si no toca hablar."""
        est = est or self.estado()
        ahora = time.time()
        if ahora < self._silencio_hasta:
            return None
        iniciativa = self.perfil_conductual.iniciativa
        base = UMBRAL_RESPUESTA if origen == "respuesta" else UMBRAL_ESPONTANEO
        umbral = max(
            0.35,
            min(0.85, base - (iniciativa - 0.4) * 0.35
                + (self.perfil_conductual.brevedad - 0.6) * 0.4),
        )
        if est["locuacidad"] < umbral:
            return None
        if ahora - self.ctx.ultimo_comentario < COOLDOWN_GLOBAL_S:
            return None
        candidatos, datos = self._candidatos()
        candidatos = [
            t for t in candidatos
            if ahora - self._ultimo_por_tipo.get(t, 0)
            >= COOLDOWNS.get(t, COOLDOWN_TIPO_S)
        ]
        if origen != "espontaneo":  # el aviso por tiempo solo sale por iniciativa, nunca pegado a una respuesta
            candidatos = [t for t in candidatos if t not in COMENTARIOS_ESPONTANEOS]
        if not candidatos:
            return None
        tipo = random.choice(candidatos)
        texto = decir(tipo, nivel=est["nivel"], senor=False,
                      perfil=self.perfil_conductual, **datos)
        if not texto:
            return None
        self._ultimo_por_tipo[tipo] = ahora
        if tipo in PREGUNTAS:
            self._checkin_hasta = ahora + CHECKIN_ESPERA_S
            self._checkin_tipo = tipo
            self._silencio_hasta = max(self._silencio_hasta, ahora + PAUSA_TRAS_PREGUNTA_S)
        self.ctx.registrar_comentario()
        self._ultimo_comentario_info = {"t": ahora, "entradas": est["entradas"]}
        self.registrar_salida(texto)
        return texto

    # ----- habla espontánea ------------------------------------------------
    def iniciar_habla_espontanea(self, hablar, ocupado=lambda: False, intervalo=30):
        """
        Hilo que cada `intervalo` segundos decide si Dark comenta algo por su cuenta.
        hablar(texto): tu función de voz. ocupado(): True si Dark o tú están hablando.
        Reglas fijas (además de la neurona): no habla si estás ausente o inactivo más
        de 5 minutos, ni si hay llamada o pantalla completa.
        """
        def bucle():
            while self._activo:
                time.sleep(intervalo)
                try:
                    if ocupado() or self.ctx.ausencia or segundos_inactivo() > 300:
                        continue
                    texto = self.comentario_extra("espontaneo")
                    if texto:
                        hablar(texto)
                except Exception as e:
                    print("[cerebro] error en habla espontánea:", e)

        threading.Thread(target=bucle, daemon=True).start()

    # ----- órdenes de estilo y aprendizaje ---------------------------------
    def procesar_texto_usuario(self, texto):
        """
        Detecta órdenes de estilo ('modo serio', 'menos ironía', 'habla menos'...) y
        reacciones a comentarios ('jaja', 'basta'). Devuelve una confirmación para
        decir en voz alta, o None si el texto no era una orden de estilo.
        """
        t = texto.lower()
        self._aprender_de_reaccion(t)

        # Respuesta al aviso "¿necesita ayuda o prefiere seguir en silencio?"
        if time.time() < getattr(self, "_checkin_hasta", 0):
            tl = t.strip(" ¿?¡!.,")
            if tl and any(re.fullmatch(p, tl) for p in _CHECKIN_NO):
                self._checkin_hasta = 0
                self._silencio_hasta = time.time() + CHECKIN_SILENCIO_S
                return decir("checkin_silencio", perfil=self.perfil_conductual)
            if tl and re.fullmatch(_CHECKIN_SI, tl):
                self._checkin_hasta = 0
                if getattr(self, "_checkin_tipo", "") in ("com_sesion_larga", "com_madrugada"):
                    return decir("pausa_ok", perfil=self.perfil_conductual)
                return decir("saludo_normal", perfil=self.perfil_conductual)

        if re.search(r"\b(?:m[aá]s breve|m[aá]s corto|menos texto|responde m[aá]s breve)\b", t):
            pass  # La influencia gradual se registra una sola vez desde el Núcleo.
        elif re.search(r"\b(?:menos breve|un poco m[aá]s de detalle|m[aá]s detalle|paso a paso)\b", t):
            pass
        elif re.search(r"\b(?:menos detalle|menos explicaci[oó]n)\b", t):
            pass
        elif re.search(r"\b(?:menos comentarios|habla menos|no me hables tanto)\b", t):
            self.neuronas["locuacidad"].ajustar_sesgo(-0.5)
        elif re.search(r"\b(?:m[aá]s comentarios|habla m[aá]s)\b", t):
            self.neuronas["locuacidad"].ajustar_sesgo(+0.5)
        elif re.search(r"\bmodo serio\b", t):
            self.modo_forzado = "serio"
        elif re.search(r"\bmodo (normal|relajado)\b", t):
            self.modo_forzado = None
        # «No hables como yo, habla como Dark» (al pedir un correo) no es «cállate».
        elif re.search(r"\b(?:cállate|callate|silencio un rato|"
                       r"no hables\b(?!\s+(?:como|de|del|sobre|as[ií]|en|con|por|tan|mal)\b))", t):
            self._silencio_hasta = time.time() + 1800
        elif re.search(r"\bmenos (ironía|ironia|sarcasmo)\b", t):
            self.neuronas["sarcasmo"].ajustar_sesgo(-0.5)
        elif re.search(r"\bmás (ironía|ironia|sarcasmo)\b", t):
            self.neuronas["sarcasmo"].ajustar_sesgo(+0.5)
        else:
            return None

        self._guardar_neuronas()
        est = self.estado()
        return decir("estilo_ok", nivel=est["nivel"], modo=est["modo"],
                     perfil=self.perfil_conductual)

    def _aprender_de_reaccion(self, t):
        """Si reaccionas a un comentario reciente, la neurona de locuacidad aprende."""
        info = self._ultimo_comentario_info
        if not info or time.time() - info["t"] > 60:
            return
        if re.search(r"\b(jaja|jeje|buena|me gustó|buen comentario|gracioso)\b", t):
            objetivo = 1.0
        elif re.search(r"\b(cállate|callate|basta|suficiente|no me molestes)\b", t):
            objetivo = 0.0
        else:
            return
        self.neuronas["locuacidad"].aprender(info["entradas"], objetivo)
        self._ultimo_comentario_info = None
        self._guardar_neuronas()

    # ----- prompt para el LLM ---------------------------------------------
    def prompt_sistema_estatico(self):
        """Invariantes estables que Ollama puede conservar en su caché KV."""
        return INVARIANTES_IDENTIDAD

    @staticmethod
    def generar_prompt_dinamico(perfil, estado_actual):
        """Proyecta tendencias activas como preferencias, no como modos."""
        def valor(nombre, base):
            if isinstance(perfil, dict):
                bruto = perfil.get(nombre, base)
            else:
                bruto = getattr(perfil, nombre, base)
            try:
                return max(0.0, min(1.0, float(bruto)))
            except (TypeError, ValueError):
                return base

        directrices = []
        if valor("brevedad", 0.6) > 0.7:
            directrices.append(
                "El usuario está ocupado. Sé extremadamente breve, de una sola frase.")
        if valor("profundidad", 0.5) > 0.7:
            directrices.append("Explica los detalles paso a paso.")
        if valor("cercania", 0.5) > 0.7:
            directrices.append(
                "Usa un tono más cercano y reconoce sus esfuerzos.")
        if valor("iniciativa", 0.4) > 0.7:
            directrices.append(
                "Si aporta valor, propone una acción concreta sin afirmar que ya la ejecutaste.")
        if valor("seriedad", 0.7) > 0.85:
            directrices.append("Prioriza un tono especialmente sereno y sobrio.")
        if valor("paciencia", 0.6) > 0.7:
            directrices.append("Explica con paciencia y sin reproches.")
        if valor("espontaneidad", 0.4) > 0.7:
            directrices.append(
                "Varía la formulación con naturalidad, sin añadir contenido ni humor.")

        if isinstance(estado_actual, dict):
            contexto = estado_actual.get("contexto", "")
        else:
            contexto = str(estado_actual or "")
        if contexto:
            directrices.append("Contexto de sesión:\n" + contexto)
        return "\n".join(directrices)

    def contexto_dinamico(self, detalle="minimo"):
        """Directrices de tendencia y contexto que cambian en cada turno."""
        contexto = self.ctx.contexto_para_prompt(detalle)
        return self.generar_prompt_dinamico(
            self.perfil_conductual,
            {"contexto": contexto},
        )

    def prompt_sistema(self, detalle="minimo"):
        """Prompt completo en un solo string (compatibilidad / uso externo)."""
        dinamico = self.contexto_dinamico(detalle)
        return (self.prompt_sistema_estatico() + "\n\n" + dinamico
                if dinamico else self.prompt_sistema_estatico())


if __name__ == "__main__":
    cerebro = Cerebro()
    cerebro.iniciar()
    cerebro.ctx.registrar_pedido("conversacion")
    print("Estado:", {k: (round(v, 2) if isinstance(v, float) else v)
                      for k, v in cerebro.estado().items() if k != "entradas"})
    print(cerebro.saludar())
    print(cerebro.responder("musica_ok"))
    print(cerebro.procesar_texto_usuario("Dark, modo serio"))
    print(cerebro.responder("app_ok", app="Visual Studio"))
    print(cerebro.procesar_texto_usuario("modo normal"))
    print("--- prompt estático (cacheable) ---")
    print(cerebro.prompt_sistema_estatico())
    print("--- contexto dinámico ---")
    print(cerebro.contexto_dinamico())
    cerebro.cerrar()
