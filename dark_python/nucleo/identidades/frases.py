"""
identidades/frases.py — frases fijas de D.A.R.K.

Es lo que más se le oye, así que se escribe como habla un mayordomo de confianza, no un contestador:

- Dice el resultado primero y en pocas palabras («Ahí tiene Chrome.»), sin narrar el proceso.
- «Señor» solo en una parte de las variantes, siempre separado por coma (la coma es la pausa que
  hace la voz). Además el Núcleo no lo deja salir en dos frases seguidas (trato.DosisDeTrato).
- No cierra cada respuesta con «¿algo más?»: quien atiende no lo pregunta tras cada cosa.
- Sin fórmulas serviles («con gusto», «estoy para servirle»): las mismas que la guardia le quita
  al modelo (I-SERVIL).
- Si una frase necesita datos que no se proporcionan, se usa «eso» en su lugar.
"""
import re

_PRE_ACCION = [
    "Enseguida.",
    "Voy.",
    "Un momento.",
    "Me pongo con ello.",
    "Déjeme ver.",
    "Ya mismo.",
    "Ahora mismo, señor.",
]

FRASES = {
    # --- tareas ----------------------------------------------------------
    "tareas_entrada_foco": [
        "Estoy con usted en la planificación, señor.",
        "Vamos a darle forma a su proyecto.",
        "Le acompaño a convertir su idea en un plan claro.",
    ],
    "tareas_ejecutar": [
        "Voy a ordenar lo definido y revisar qué decisión sigue pendiente.",
        "Reviso el alcance y los criterios antes de proponer el siguiente paso.",
        "Veamos qué sabemos y qué conviene decidir ahora.",
    ],
    "tareas_hueco": [
        "Falta decidir {decision}. Definirlo ahora deja el alcance más claro; posponerlo reduce decisiones de entrada. ¿Qué prefiere?",
        "Aún no definimos {decision}. Si lo fijamos ahora, el plan será más concreto; si lo dejamos abierto, puede cambiar el alcance. ¿Qué prefiere?",
        "El plan aún no define {decision}. ¿Prefiere que lo proponga como supuesto o que lo decidamos ahora?",
    ],
    "tareas_traspaso": [
        "La especificación queda aprobada. Se la paso a Coder para construirla.",
        "Con estos criterios queda definida la primera versión. Coder puede empezar.",
        "Ya está acordado el plan. Se lo entrego a Coder para la construcción.",
    ],
    "pre_accion": _PRE_ACCION,
    "comando_en_camino": _PRE_ACCION,
    "confirmar_accion": [
        "¿Seguro que desea {accion}?",
        "Antes de seguir: ¿de verdad quiere {accion}?",
        "Señor, ¿está seguro de que desea {accion}?",
    ],
    "comando_bloqueo": [
        "Eso no lo voy a hacer, señor: pondría en riesgo la seguridad de su equipo.",
        "Prefiero no hacerlo; comprometería la seguridad de su equipo.",
    ],
    "comando_bloqueado": [
        "Eso no lo voy a hacer, señor: pondría en riesgo la seguridad de su equipo.",
        "Prefiero no hacerlo; comprometería la seguridad de su equipo.",
    ],
    "pregunta_anticipacion": [
        "Si quiere, me encargo yo.",
        "¿Quiere que lo haga yo?",
        "Puedo ocuparme de eso, señor. ¿Le parece?",
    ],

    # --- música ----------------------------------------------------------
    "musica_ok": [
        "Que la disfrute.",
        "Ya está sonando.",
        "Música en marcha, señor.",
        "Aquí la tiene.",
    ],
    "musica_cambio": [
        "Siguiente canción.",
        "Ahí va otra.",
        "Cambiada, señor.",
    ],
    "musica_stop": [
        "Música detenida.",
        "Listo, en silencio.",
        "La detuve, señor.",
        "Ya no suena.",
    ],

    # --- aplicaciones ----------------------------------------------------
    "app_ok": [
        "Ya tiene {app} en pantalla.",
        "Ahí tiene {app}.",
        "Listo, señor, {app} está abierta.",
        "Abrí {app}.",
        "{app}, en pantalla.",
    ],
    "app_ok_rapido": [
        "{app}, en pantalla.",
        "Ahí tiene {app}.",
    ],
    "app_no_encontrada": [
        "No encuentro {app} en este equipo. ¿Puede que tenga otro nombre?",
        "{app} no aparece instalada, señor. ¿La busco con otro nombre?",
        "No pude abrir {app}; no la encuentro. ¿Me dice cómo se llama exactamente?",
    ],

    # --- criterio e iniciativa ------------------------------------------
    "criterio_madrugada": [
        "A esta hora puede molestar a alguien, señor. ¿Lo hago de todos modos?",
        "Es tarde y podría molestar a quien esté cerca. ¿Sigo igual?",
    ],
    "iniciativa_descanso": [
        "Lleva un buen rato frente a la pantalla; un descanso le vendría bien.",
        "Lleva un buen rato en {app}, señor. ¿Hace una pausa?",
        "Lleva bastante tiempo sin parar. ¿Qué tal un descanso corto?",
    ],
    "correccion": [
        "Tiene razón; lo corrijo.",
        "Perdón, lo corrijo ahora.",
        "Disculpe, señor. Lo corrijo.",
    ],
    "no_se": [
        "No sé dónde está ese archivo. ¿Me indica en qué carpeta buscarlo?",
        "No tengo claro dónde está, señor. ¿Me da una ubicación más concreta?",
        "No lo localizo así. ¿Recuerda en qué carpeta lo guardó?",
    ],

    # --- archivos, documentos, búsquedas --------------------------------
    "archivo_ok": [
        "Encontré {archivo}, señor; está {donde}. ¿Es ese?",
        "Lo tengo: {archivo}, está {donde}. ¿Es el que buscaba?",
        "{archivo} está {donde}. ¿Es ese el archivo?",
    ],
    "archivo_no": [
        "No encontré {archivo}. ¿Lo busco con otro nombre?",
        "{archivo} no aparece, señor. ¿Recuerda en qué carpeta estaba?",
        "No di con ese archivo. ¿Me da otro nombre o una ubicación?",
    ],
    "descarga_ok": [
        "Ya descargué {archivo}. ¿Lo ejecuto?",
        "{archivo} ya está descargado, señor. ¿Quiere que lo abra?",
        "Descarga lista: {archivo}. ¿Lo ejecuto?",
    ],
    "documento_listo": [
        "El documento sobre {tema} está listo; lo dejé {donde}.",
        "Terminé el documento sobre {tema}, señor. Está {donde}. ¿Se lo abro?",
        "Listo el documento sobre {tema}; está {donde}.",
    ],
    "busqueda_lista": [
        "Sobre {tema}: {sintesis}",
        "Esto encontré sobre {tema}: {sintesis}",
        "Señor, sobre {tema}: {sintesis}",
    ],

    # --- imágenes y fondos de pantalla ----------------------------------
    "wallpaper_tema": [
        "¿Alguna temática en especial?",
        "Claro, señor. ¿Qué temática le gustaría?",
        "¿Tiene algo en mente para el fondo?",
    ],
    "imagenes_opciones": [
        "Estas son las opciones. ¿Cuál prefiere?",
        "Encontré estas, señor. ¿Cuál le gusta?",
        "Aquí tiene algunas. ¿Cuál pongo?",
    ],
    "wallpaper_ok": [
        "Listo, nuevo fondo. ¿Qué le parece?",
        "Ya cambié su fondo de pantalla, señor.",
        "Fondo actualizado. ¿Le gusta así?",
    ],
    "wallpaper_error": [
        "No pude poner ese fondo. ¿Pruebo con otra de las opciones?",
        "Algo falló al cambiar el fondo, señor. ¿Intento con otra imagen?",
    ],
    "imagenes_no": [
        "No encontré imágenes de {tema}. ¿Busco con otras palabras?",
        "No hallé imágenes de {tema}, señor. ¿Pruebo con otra descripción?",
    ],
    "imagen_no_valida": [
        "Esa imagen no se pudo usar. ¿Elige otra de las opciones?",
        "Esa no está disponible, señor. ¿Prueba con otra?",
    ],
    "imagenes_descargadas": [
        "Descargué {exitos} de {total} imágenes; están en Descargas.",
        "Listo, señor: {exitos} de {total} imágenes en Descargas.",
    ],

    # --- control y errores ----------------------------------------------
    "detente": [
        "Me detengo. ¿Quiere cambiar algo?",
        "Dígame, señor. ¿Algo no salió bien?",
        "¿Qué pasa? ¿Me equivoqué en algo?",
    ],
    "no_entendi": [
        "No le entendí bien. ¿Me lo repite?",
        "Perdón, se me escapó lo último. ¿Me lo dice otra vez?",
        "No lo capté, señor. ¿Puede repetirlo?",
        "¿Cómo dijo?",
    ],
    "error": [
        "No pude hacerlo; algo está fallando.",
        "Algo falló y no lo logré, señor.",
        "No salió bien esta vez. Si quiere, pídamelo de nuevo.",
    ],
    "sin_ram": [
        "Ahora mismo no hay memoria suficiente para eso. ¿Lo dejamos para dentro de un rato?",
        "El equipo está corto de memoria, señor. Si cierra algún programa, lo intento.",
        "No me alcanza la memoria para eso ahora. ¿Cierra algo o lo dejamos para después?",
    ],

    # --- saludos y despedidas -------------------------------------------
    "saludo_normal": [
        "Lo escucho.", "Dígame.", "Aquí estoy.", "Adelante.", "¿Sí?",
        "Lo escucho, señor.", "Dígame, señor.",
    ],
    "saludo_regreso": [
        "Bienvenido de vuelta.",
        "Qué bueno tenerlo de vuelta, señor.",
        "Ya está aquí. ¿Seguimos?",
        "Bienvenido, señor.",
    ],
    "saludo_madrugada": [
        "Buenas noches. Aquí estoy.",
        "Sigo despierto, señor. Dígame.",
        "A estas horas también estoy. Dígame.",
    ],
    "despedida": [
        "Hasta luego, señor.",
        "Hasta pronto.",
        "Aquí estaré.",
        "Que le vaya bien. Aquí estaré cuando me necesite.",
    ],
    "despedida_tarea": [
        "Me ocupo; le aviso al terminar.",
        "Voy con eso, señor. Le aviso cuando esté.",
        "Queda en mis manos. Le cuento en cuanto lo tenga.",
        "Lo preparo y le aviso.",
    ],
    "regreso_tarea": [
        "Ya terminé lo que me pidió.",
        "Listo, señor, ya está.",
        "Terminado.",
    ],
    "comentario_espera": [
        "Anotado; termino esto y lo vemos.",
        "Lo tengo presente, señor.",
        "Queda anotado. Sigo con lo otro.",
        "Tomo nota.",
    ],
    "estilo_ok": [
        "Entendido.",
        "De acuerdo, señor; así será.",
        "Anotado.",
        "Hecho, ya lo ajusté.",
    ],

    # --- charla social ----------------------------------------------------
    "saludo_como_estas": [
        "Bien, gracias. ¿Y usted, qué tal va el día?",
        "Todo en orden por aquí, señor. ¿Y usted?",
        "Muy bien, gracias por preguntar.",
        "Tranquilo y atento. ¿Cómo está usted?",
    ],
    "saludo_gracias": [
        "De nada.",
        "No hay de qué, señor.",
        "Para eso estoy.",
        "Cuando quiera.",
    ],
    "saludo_quien_eres": [
        "Soy Dark, su asistente.",
        "Dark, señor. Vivo aquí, en su equipo.",
        "Me llamo Dark; me encargo de lo que necesite en este equipo.",
    ],
    "saludo_que_haces": [
        "Abro y cierro aplicaciones, pongo música, busco archivos, escribo documentos, busco en internet y llevo sus tareas.",
        "Me encargo de las aplicaciones, la música, los archivos, los documentos, las búsquedas y las tareas, señor.",
        "Manejo sus aplicaciones, la música, los archivos y los documentos, y también busco en internet.",
    ],
    "saludo_que_haces_ahora": [
        "Nada en particular; atento a usted.",
        "Aquí, a la espera, señor.",
        "Sin nada en curso. ¿Tiene algo en mente?",
    ],
    # Devolver el saludo en la misma clave en que llega: a «buenos días» se contesta «buenos días»,
    # no «dígame».
    "saludo_dia": [
        "Buenos días.", "Buenos días, señor.", "Muy buenos días. ¿Cómo amaneció?",
    ],
    "saludo_tarde": [
        "Buenas tardes.", "Buenas tardes, señor.", "Buenas tardes. ¿Cómo va el día?",
    ],
    "saludo_noche": [
        "Buenas noches.", "Buenas noches, señor.", "Buenas noches. ¿Qué tal el día?",
    ],

    # --- comentarios con contexto (iniciativa propia y regreso) ----------
    "com_regreso_normal": [
        "Estuvo fuera {ausencia}.", "Pasaron {ausencia} desde que se fue.",
    ],
    "com_regreso_excedio": [
        "Estuvo fuera {ausencia}, más de lo que había dicho.",
        "Pasaron {ausencia}, más de lo previsto.",
    ],
    "com_sesion_larga": [
        "Lleva {tiempo_seguido} trabajando sin parar. ¿Quiere hacer una pausa o prefiere seguir?",
        "Hace {tiempo_seguido} que trabaja sin descanso, señor. ¿Para un momento o continúa?",
        "Veo que lleva {tiempo_seguido} sin parar. ¿Prefiere descansar un poco o seguir?",
    ],
    "pausa_ok": [
        "Descanse; aquí estaré cuando vuelva.",
        "De acuerdo, señor. Descanse un momento.",
        "Aquí me quedo, atento.",
        "Como guste. Aquí estaré.",
    ],
    "com_checkin_app": [
        "Lleva {tiempo_racha} en {app_racha}. ¿Le ayudo con algo o prefiere que no lo interrumpa?",
        "Hace {tiempo_racha} que trabaja en {app_racha}, señor. ¿Necesita algo o sigue tranquilo?",
        "Veo que lleva bastante tiempo con {app_racha}. Si necesita ayuda, dígame; si no, sigo en silencio.",
    ],
    "checkin_silencio": [
        "De acuerdo, no lo interrumpo.",
        "Entendido, señor. Sigo en silencio.",
        "Como prefiera. Aquí estaré.",
    ],
    "com_pendientes": [
        "Tiene {pendientes} tareas pendientes. Cuando quiera, se las repaso.",
        "Hay {pendientes} tareas pendientes, señor. Dígame si quiere repasarlas.",
        "Tiene {pendientes} tareas pendientes; cuando guste, las revisamos.",
    ],
    "com_madrugada": [
        "Ya es de madrugada, señor. ¿Lo dejamos por hoy o sigue un rato más?",
        "Ya es muy tarde. ¿Prefiere descansar o seguir un rato más?",
        "Es de madrugada y sigue trabajando. ¿Hace una pausa?",
    ],
}

AUTOCONTENIDAS = frozenset(FRASES)

RESULTADO = {
    "musica_ok", "musica_cambio", "musica_stop", "app_ok", "archivo_ok", "descarga_ok",
    "documento_listo", "busqueda_lista", "regreso_tarea",
}

#: Cierre ocasional tras un resultado (ver personalidad.dar_forma_b: no tras cada cosa).
CIERRES = [
    "¿Algo más?", "¿Necesita algo más, señor?", "¿Desea algo más?",
]

RETOMAR = [
    "Retomando el tema: {hilo}.", "Volvamos a lo que hablábamos: {hilo}.",
    "Sigo con lo anterior: {hilo}.",
]

_CACHEAR = {
    "pre_accion", "comando_en_camino", "musica_ok", "musica_cambio", "musica_stop",
    "correccion", "detente", "no_entendi", "error", "estilo_ok", "regreso_tarea",
    "wallpaper_tema", "imagenes_opciones", "wallpaper_ok", "wallpaper_error", "imagen_no_valida",
    "comentario_espera", "despedida_tarea", "despedida", "saludo_normal", "saludo_regreso",
    "saludo_madrugada", "saludo_dia", "saludo_tarde", "saludo_noche", "saludo_como_estas",
    "saludo_gracias", "saludo_que_haces_ahora", "checkin_silencio", "pausa_ok",
}


def con_senor(frase):
    """Añade «señor» solo a mensajes de herramientas que no lo incluyen."""
    if re.search(r"señor", frase, re.IGNORECASE):
        return frase
    frase = frase.rstrip()
    m = re.search(r"[.!?…]+$", frase)
    if m:
        return frase[:m.start()] + ", señor" + m.group(0)
    return frase + ", señor"


def frases_cacheables():
    """Frases sin datos variables, listas para pre-sintetizar."""
    out = []
    for clave in sorted(_CACHEAR):
        for frase in FRASES.get(clave, []):
            if "{" not in frase:
                out.append(frase)
    out.extend(CIERRES)
    vistos, unicas = set(), []
    for frase in out:
        if frase not in vistos:
            vistos.add(frase)
            unicas.append(frase)
    return unicas


_BASES_CARPETA = {
    "desktop": ("el escritorio", "del escritorio"),
    "escritorio": ("el escritorio", "del escritorio"),
    "documents": ("documentos", "de documentos"),
    "documentos": ("documentos", "de documentos"),
    "downloads": ("descargas", "de descargas"),
    "descargas": ("descargas", "de descargas"),
    "pictures": ("imágenes", "de imágenes"),
    "imágenes": ("imágenes", "de imágenes"),
    "imagenes": ("imágenes", "de imágenes"),
    "music": ("música", "de música"),
    "música": ("música", "de música"),
    "musica": ("música", "de música"),
    "videos": ("videos", "de videos"),
    "vídeos": ("videos", "de videos"),
}


def donde_esta(ruta):
    """Describe la ubicación sin revelar la ruta completa."""
    partes = [parte for parte in re.split(r"[\\/]", str(ruta or "")) if parte]
    carpetas = partes[:-1]
    if not carpetas:
        return "en su equipo"
    for indice, parte in enumerate(carpetas):
        base = _BASES_CARPETA.get(parte.lower())
        if base:
            subcarpetas = carpetas[indice + 1:]
            return (
                f"en {base[0]}" if not subcarpetas
                else f"en la carpeta {subcarpetas[-1]} {base[1]}"
            )
    ultima = carpetas[-1]
    if ultima.endswith(":"):
        return f"en el disco {ultima[:-1]}"
    return f"en la carpeta {ultima}"


if __name__ == "__main__":
    print(
        len(FRASES), "claves |", sum(len(frases) for frases in FRASES.values()),
        "frases |", len(frases_cacheables()), "para caché de audio",
    )
