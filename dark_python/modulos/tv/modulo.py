"""
Módulo TV Bridge — conecta Dark Núcleo con un televisor (driver VIDAA por ahora).

Arquitectura:
  Núcleo → ModuloHub (ws://PC:8766) → este proceso → driver VIDAA → TV

Uso:
  # Emparejar (una sola vez; el PIN aparece en la tele)
  python -m modulos.tv.modulo pair --host 192.168.1.50

  # Arrancar el bridge (se registra como TV N en el Hub)
  python -m modulos.tv.modulo

  # Modo simulación (sin tele real; útil para probar el Hub)
  python -m modulos.tv.modulo --mock

Config: config/tv_bridge.json  (se crea al emparejar o con --host)
  Las claves planas son la tele VIDAA; las demás van en "teles_extra".
  Segunda tele LG:  python -m modulos.tv.modulo pair --driver webos --nombre cuarto
  Claves de emparejamiento de la LG: config/tv_claves.json (nunca al repo)
Token del Hub: config/modulo_token.txt  (el mismo que usa el teléfono)
"""
from __future__ import annotations

from centro.idiomas import traducir
import argparse
import asyncio
import json
import logging
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths del proyecto
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
CONFIG_DIR = BASE_DIR / "config"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)

TV_CONFIG_PATH = CONFIG_DIR / "tv_bridge.json"
HUB_TOKEN_PATH = CONFIG_DIR / "modulo_token.txt"
HUB_DEFAULT_PORT = 8766

log = logging.getLogger("modulo_tv")

TV_CAPABILITIES = [
    "power", "volume", "channel", "open_app", "search",
    "play", "media_control", "status", "ping", "source",
]

# Apps frecuentes → nombre que entiende vidaa-control / VIDAA
APP_ALIASES = {
    "dark": "dark",
    "d.a.r.k.": "dark",
    "d.a.r.k": "dark",
    "interfaz": "dark",
    "navegador": "browser",
    "browser": "browser",

    "netflix": "netflix",
    "youtube": "youtube",
    "yt": "youtube",
    "prime": "amazon",
    "prime video": "amazon",
    "amazon": "amazon",
    "amazon prime": "amazon",
    "disney": "disney",
    "disney+": "disney",
    "disney plus": "disney",
    "hbo": "hbo",
    "hbo max": "hbo",
    "max": "hbo",
    "spotify": "spotify",
    "twitch": "twitch",
    "plex": "plex",
    "vudu": "vudu",
    "apple tv": "appletv",
    "appletv": "appletv",
}


# ===========================================================================
# Config
# ===========================================================================

def _load_tv_config() -> dict:
    if TV_CONFIG_PATH.exists():
        try:
            return json.loads(TV_CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception as e:
            log.warning("No pude leer %s: %s", TV_CONFIG_PATH, e)
    return {}


def _save_tv_config(cfg: dict) -> None:
    TV_CONFIG_PATH.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8",
    )


def save_tv_mac(mac: str) -> tuple[bool, str]:
    """Guarda la MAC del TV (para WOL). Devuelve (ok, mensaje_hablable)."""
    norm = WakeOnLan.normalize_mac(mac)
    if not norm:
        return False, (
            "No reconocí una dirección MAC válida. "
            "Puede repetirla como seis pares hexadecimales."
        )
    cfg = _load_tv_config()
    cfg["mac_address"] = norm
    _save_tv_config(cfg)
    return True, f"Guardé la MAC de la tele: {norm}."


def save_tv_host(host: str) -> tuple[bool, str]:
    """Guarda la IP del TV. Devuelve (ok, mensaje_hablable)."""
    host = (host or "").strip()
    parts = host.split(".")
    if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        return False, "Esa no parece una dirección IP válida."
    cfg = _load_tv_config()
    cfg["host"] = host
    cfg["driver"] = "vidaa"
    cfg.pop("mock", None)
    _save_tv_config(cfg)
    return True, f"La tele queda en {host}."


# ===========================================================================
# Varias teles: nombres, principal, claves y rastreo
# ===========================================================================

NOMBRE_TELE_DEFECTO = "sala"
_MARCAS = {"lg": "webos", "vidaa": "vidaa", "caixun": "vidaa", "hisense": "vidaa"}
_PALABRA_TELE = r"(?:smart\s*tv|televisor|televisi[oó]n|tele|tv)"


def _norm_nombre_tele(nombre: str) -> str:
    s = re.sub(r"[^\w\s\-]", "", (nombre or "").strip().lower())
    return re.sub(r"\s+", " ", s).strip()


def _nombre_plano(cfg: dict) -> str:
    return _norm_nombre_tele(cfg.get("nombre") or "") or NOMBRE_TELE_DEFECTO


def listar_teles() -> list[dict]:
    """Las teles configuradas: la VIDAA (claves planas) y las de teles_extra."""
    cfg = _load_tv_config()
    teles = []
    if cfg.get("host") or cfg.get("mock"):
        teles.append({
            "nombre": _nombre_plano(cfg),
            "driver": "vidaa",
            "host": cfg.get("host") or "",
            "mac_address": cfg.get("mac_address") or "",
            "id": cfg.get("mac_address") or "",
        })
    for tele in cfg.get("teles_extra") or []:
        if isinstance(tele, dict) and tele.get("nombre"):
            teles.append({
                "driver": "webos", "host": "", "mac_address": "", "id": "",
                **tele,
            })
    return teles


def nombre_principal() -> str:
    teles = listar_teles()
    principal = _load_tv_config().get("principal")
    if any(t["nombre"] == principal for t in teles):
        return principal
    return teles[0]["nombre"] if teles else ""


def guardar_tele(nombre: str, **campos) -> None:
    """Crea o actualiza una tele. La VIDAA plana se escribe en sus claves de siempre."""
    cfg = _load_tv_config()
    nombre = _norm_nombre_tele(nombre)
    extras = list(cfg.get("teles_extra") or [])
    extra = next((t for t in extras if t.get("nombre") == nombre), None)
    plana = extra is None and (
        (bool(cfg.get("host")) and nombre == _nombre_plano(cfg))
        or (campos.get("driver") == "vidaa" and not cfg.get("host"))
    )
    if plana:
        campos.pop("id", None)
        cfg.update(campos)
        if nombre != _nombre_plano(cfg):
            cfg["nombre"] = nombre
    else:
        if extra is None:
            extra = {"nombre": nombre}
            extras.append(extra)
        extra.update(campos)
        cfg["teles_extra"] = extras
    _save_tv_config(cfg)


def renombrar_tele(actual: str, nuevo: str) -> tuple[bool, str]:
    actual, nuevo = _norm_nombre_tele(actual), _norm_nombre_tele(nuevo)
    nombres = [t["nombre"] for t in listar_teles()]
    if actual not in nombres:
        return False, f"No hay ninguna tele llamada {actual}."
    if not nuevo:
        return False, "No entendí el nombre nuevo."
    if nuevo != actual and nuevo in nombres:
        return False, f"Ya hay una tele llamada {nuevo}."
    principal = nombre_principal()
    cfg = _load_tv_config()
    for tele in cfg.get("teles_extra") or []:
        if tele.get("nombre") == actual:
            tele["nombre"] = nuevo
            break
    else:
        cfg["nombre"] = nuevo
    if principal == actual:
        cfg["principal"] = nuevo
    _save_tv_config(cfg)
    return True, f"La tele {actual} ahora se llama {nuevo}."


def fijar_principal(nombre: str) -> tuple[bool, str]:
    nombre = _norm_nombre_tele(nombre)
    if not any(t["nombre"] == nombre for t in listar_teles()):
        return False, f"No hay ninguna tele llamada {nombre}."
    cfg = _load_tv_config()
    cfg["principal"] = nombre
    _save_tv_config(cfg)
    return True, f"La tele {nombre} es ahora la principal."


def separar_tele(texto: str, teles: list[dict]) -> tuple[str | None, str, str | None]:
    """(nombre de la tele, frase sin el nombre, nombre desconocido).

    «apaga la tele del cuarto» → ("cuarto", "apaga la tele", None).
    Solo «tele de la/del X» cuenta como nombre desconocido.
    """
    texto = texto or ""

    def _quitar(nombre_re: str, union: str):
        patron = rf"\b({_PALABRA_TELE})\s+{union}{nombre_re}\b"
        m = re.search(patron, texto, re.IGNORECASE)
        if not m:
            return None
        return m, texto[:m.start()] + m.group(1) + texto[m.end():]

    for tele in sorted(teles, key=lambda t: -len(t["nombre"])):
        hallado = _quitar(re.escape(tele["nombre"]), r"(?:(?:de\s+la|del|de)\s+)?")
        if hallado:
            return tele["nombre"], hallado[1], None

    hallado = _quitar(
        "(" + "|".join(_MARCAS) + ")", r"(?:(?:de\s+la|del|de)\s+)?(?:marca\s+)?")
    if hallado:
        marca = hallado[0].group(2).lower()
        for tele in teles:
            if tele.get("driver") == _MARCAS[marca]:
                return tele["nombre"], hallado[1], None
        return None, hallado[1], marca

    hallado = _quitar(r"(\w+)", r"(?:de\s+la|del)\s+")
    if hallado:
        return None, hallado[1], hallado[0].group(2).lower()
    return None, texto, None


def _ruta_claves() -> Path:
    return Path(TV_CONFIG_PATH).with_name("tv_claves.json")


def _leer_claves() -> dict:
    try:
        return json.loads(_ruta_claves().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as e:
        log.warning("No pude leer las claves de la tele: %s", e)
        return {}


def leer_clave(tele_id: str) -> str | None:
    return _leer_claves().get(tele_id)


def guardar_clave(tele_id: str, clave: str) -> None:
    claves = _leer_claves()
    claves[tele_id] = clave
    _ruta_claves().write_text(json.dumps(claves, indent=2), encoding="utf-8")


def _rastrear_vidaa(timeout: float) -> list[dict]:
    """Teles VIDAA de la red. `discover_all` contesta cualquier aparato (router,
    LG, impresora…): solo cuenta el que `probe_ip` confirma como VIDAA y que no
    es una webOS."""
    try:
        from vidaa import discover_all
        from vidaa.discovery import probe_ip
        from modulos.tv.webos import lg_en_puertos
        vistas = discover_all(timeout=timeout) or {}
    except Exception as e:
        log.debug("rastreo VIDAA: %s", e)
        return []

    def _confirmar(item):
        ip, dispositivo = item
        if "webos" in (getattr(dispositivo, "server", None) or "").lower():
            return None
        try:
            if lg_en_puertos(ip):
                return None
            sonda = probe_ip(ip, timeout=1.5)
        except Exception as e:
            log.debug("sondeo VIDAA %s: %s", ip, e)
            return None
        if not sonda:
            return None
        mac = getattr(sonda, "mac", None) or getattr(dispositivo, "mac", None) or ""
        return {"host": ip, "id": mac}

    if not vistas:
        return []
    with ThreadPoolExecutor(max_workers=min(8, len(vistas))) as pool:
        return [c for c in pool.map(_confirmar, vistas.items()) if c]


def _claves(tele: dict) -> set[str]:
    """Todo lo que identifica a una tele: uuid, MAC… (las MAC, normalizadas)."""
    claves = set()
    for campo in ("id", "mac", "mac_address"):
        valor = (tele.get(campo) or "").strip().lower()
        if valor:
            claves.add(WakeOnLan.normalize_mac(valor) or valor)
    return claves


def _elegir_candidata(tele: dict, candidatas: list[dict]) -> dict | None:
    """La candidata que es esta tele. Si no se puede distinguir, ninguna."""
    propias = _claves(tele)
    if propias:
        for c in candidatas:
            if propias & _claves(c):
                return c
    # Sin identificador con qué comparar, solo vale si no hay otra
    if len(candidatas) == 1 and (not propias or not _claves(candidatas[0])):
        return candidatas[0]
    return None


def rastrear_tele(nombre: str, timeout: float = 2.5) -> str | None:
    """Busca la tele en la red; guarda y devuelve su IP nueva, o None."""
    teles = listar_teles()
    tele = next((t for t in teles if t["nombre"] == nombre), None)
    if tele is None:
        return None
    if tele["driver"] == "webos":
        from modulos.tv.webos import buscar_lg
        # En marcha no se barre toda la red: SSDP y los vecinos ARP
        candidatas = buscar_lg(timeout, completo=False)
    else:
        ajenas = {t["host"] for t in teles if t["driver"] != "vidaa"}
        candidatas = [c for c in _rastrear_vidaa(timeout) if c["host"] not in ajenas]
    hallada = _elegir_candidata(tele, candidatas)
    if hallada is None or hallada["host"] == tele["host"]:
        return None
    campos = {"host": hallada["host"]}
    if hallada.get("mac") and not tele.get("mac_address"):
        campos["mac_address"] = hallada["mac"]
    guardar_tele(nombre, **campos)
    log.info("La tele %s ahora está en %s", nombre, hallada["host"])
    return hallada["host"]


def buscar_teles(timeout: float = 3.0) -> str:
    """Rastrea la red, actualiza las IP y devuelve lo que se encontró."""
    from modulos.tv.webos import buscar_lg
    lg = buscar_lg(timeout)
    teles = listar_teles()
    ajenas = {c["host"] for c in lg}
    vidaa = [c for c in _rastrear_vidaa(timeout) if c["host"] not in ajenas]
    partes = []
    for tele in teles:
        hallada = _elegir_candidata(tele, lg if tele["driver"] == "webos" else vidaa)
        if hallada is None:
            partes.append(f"no encontré la tele {tele['nombre']}")
            continue
        if hallada["host"] != tele["host"]:
            guardar_tele(tele["nombre"], host=hallada["host"])
        partes.append(f"la tele {tele['nombre']} está en {hallada['host']}")
    conocidas = set().union(*(_claves(t) for t in teles)) if teles else set()
    nuevas = [c["host"] for c in lg if not _claves(c) & conocidas]
    if nuevas:
        partes.append("hay una LG sin conectar; diga conecta la tele")
    if not partes:
        return "No encontré ninguna tele en la red."
    frase = "; ".join(partes)
    return frase[0].upper() + frase[1:] + "."


def tv_config_status() -> str:
    """Resumen hablable de la config TV actual."""
    cfg = _load_tv_config()
    host = cfg.get("host") or "sin IP"
    mac = cfg.get("mac_address") or "sin MAC"
    return f"La tele está en {host} y su MAC es {mac}."


# ===========================================================================
# Control TV por voz natural (volumen, pausa, canales, HDMI)
# ===========================================================================

def parse_tv_control_voice(texto: str) -> dict | None:
    """Frases naturales de control del televisor. None si no aplica.

    Ejemplos:
      «sube el volumen» / «baja un poco el volumen de la tele»
      «pon el volumen en 20» / «volumen a 15»
      «silencia la tele» / «quita el silencio»
      «pausa» / «ponlo en pausa» / «quita la pausa» / «sigue reproduciendo»
      «cambia al canal 7» / «siguiente canal» / «canal anterior»
      «pon el hdmi 1» / «cambia a hdmi 2»

    Importante: «reproduce X» / «pon canción» NO es control de tele
    (eso es música del Núcleo). Play/pausa de media en TV exige ancla
    tele/tv o pausa explícita, no el verbo reproduce solo.
    """
    import re

    # Rutas enseñables (prioridad: grabación / ejecutar ruta)
    try:
        from modulos.tv.rutas import try_parse as _ruta_parse
        r = _ruta_parse(texto)
        if r is not None:
            return r
    except Exception:
        pass

    t = re.sub(r"\s+", " ", (texto or "").strip().lower())
    if not t:
        return None

    # Música del PC: no capturar como control de tele
    if re.search(
        r"\b(?:canci[oó]n|canciones|m[uú]sica|music|spotify|youtube\s+music|"
        r"en\s+bucle|playlist)\b",
        t,
    ):
        return None
    # «reproduce/pon TITLE» sin mencionar la tele → música, no TV
    if re.search(r"\b(?:reproduce|reproducir|pon|poner)\b", t) and not re.search(
        r"\b(?:tele|tv|televisor|televisi[oó]n|hdmi|canal|volumen|pausa)\b", t,
    ):
        return None

    # Ancla estricta: tele / volumen / canal / hdmi / pausa (no «reproduce» suelto)
    ancla = bool(re.search(
        r"\b(?:tele|tv|televisor|televisi[oó]n|volumen|canal|canales|hdmi|"
        r"pausa|pausar|silencio|silencia|silenciar|mute|"
        r"despausa|reanuda|reanudar)\b",
        t,
    ))
    if not ancla:
        return None

    # No pisar Netflix (lo maneja netflix_tv)
    if re.search(r"\bnetflix\b", t) and not re.search(
        r"\b(?:volumen|silencio|silencia|hdmi|canal)\b", t,
    ):
        return None

    # --- Volumen ---
    if re.search(
        r"\b(?:volumen|silencio|silencia|silenciar|mute|"
        r"m[aá]s\s+alto|m[aá]s\s+bajo)\b", t,
    ) or (
        re.search(r"\b(?:sube|baja|aumenta|reduce)\b", t)
        and re.search(r"\b(?:volumen|tele|tv|sonido)\b", t)
    ):
        if re.search(
            r"\b(?:quita\s+el\s+silencio|saca\s+el\s+silencio|"
            r"desilencia|con\s+sonido|reactiva\s+el\s+sonido)\b", t,
        ):
            return {"action": "volume", "params": {"direction": "mute"}}  # toggle
        if re.search(
            r"\b(?:silencia|silenciar|silencio|mute|en\s+silencio|sin\s+sonido)\b",
            t,
        ):
            return {"action": "volume", "params": {"direction": "mute"}}

        m = re.search(
            r"\bvolumen\s+(?:en|a|al|de|en\s+el)?\s*(\d{1,3})\b"
            r"|\b(?:pon(?:lo|ga)?|deja(?:lo)?|ajusta)\s+(?:el\s+)?volumen\s+"
            r"(?:en|a|al)?\s*(\d{1,3})\b"
            r"|\b(?:en|a|al)\s+(\d{1,3})\b",
            t,
        )
        if m:
            level = next(g for g in m.groups() if g is not None)
            return {"action": "volume", "params": {"level": int(level)}}

        if re.search(
            r"\b(?:sube|subir|aumenta|m[aá]s\s+alto|m[aá]s\s+volumen|"
            r"subele|s[uú]bele)\b", t,
        ):
            steps = 1
            if re.search(r"\b(?:mucho|bastante)\b", t):
                steps = 3
            elif re.search(r"\b(?:un\s+poco|poco)\b", t):
                steps = 1
            return {"action": "volume", "params": {"direction": "up", "steps": steps}}

        if re.search(
            r"\b(?:baja|bajar|reduce|m[aá]s\s+bajo|menos\s+volumen|"
            r"bajale|b[aá]jale)\b", t,
        ):
            steps = 1
            if re.search(r"\b(?:mucho|bastante)\b", t):
                steps = 3
            return {"action": "volume", "params": {"direction": "down", "steps": steps}}

        # Solo «el volumen» / «qué volumen» → consulta
        if re.search(r"\b(?:qu[eé]\s+volumen|cu[aá]nto\s+volumen|el\s+volumen)\b", t):
            return {"action": "volume", "params": {}}

    # --- Pausa / play ---
    if re.search(
        r"\b(?:"
        r"pausa(?:r)?|"
        r"pon(?:lo|la|ga)?\s+(?:en\s+)?pausa|"
        r"en\s+pausa|"
        r"pause"
        r")\b",
        t,
    ) and not re.search(r"\b(?:quita|saca|saque|quite)\s+la\s+pausa\b", t):
        return {"action": "media_control", "params": {"action": "pause"}}

    if re.search(
        r"\b(?:"
        r"quita(?:le)?\s+la\s+pausa|"
        r"saca(?:le)?\s+la\s+pausa|"
        r"despausa|"
        r"reanuda(?:r)?|"
        r"contin[uú]a(?:r)?\s+(?:reproduciendo|viendo)|"
        r"sigue\s+(?:reproduciendo|viendo)|"
        r"(?:reproduce|play)\s+(?:en\s+)?(?:la\s+)?(?:tele|tv)|"
        r"(?:la\s+)?(?:tele|tv)\s+(?:reproduce|play)"
        r")\b",
        t,
    ):
        # Evitar choque con «continúa Dark» (Netflix) si hay título de serie
        if re.search(r"\bcontin[uú]a\b", t) and not re.search(
            r"\b(?:pausa|reproduc|play|viendo\s*$)\b", t,
        ):
            resto = re.sub(
                r"\b(?:contin[uú]a|continuar|reanuda|reanudar|sigue)\s+", "", t,
            ).strip()
            if resto and not re.search(
                r"\b(?:reproduciendo|viendo|la\s+tele|el\s+tv|pausa)\b", resto,
            ):
                return None
        return {"action": "media_control", "params": {"action": "play"}}

    if re.search(r"\b(?:det[eé]n|detener|para|stop)\b", t) and re.search(
        r"\b(?:tele|tv|reproducci[oó]n|video|v[ií]deo)\b", t,
    ):
        return {"action": "media_control", "params": {"action": "stop"}}

    # --- Canales ---
    if re.search(r"\bcanal(?:es)?\b", t):
        if re.search(r"\b(?:siguiente|pr[oó]ximo|arriba|sube)\b", t):
            return {"action": "channel", "params": {"direction": "up"}}
        if re.search(r"\b(?:anterior|previo|abajo|baja)\b", t):
            return {"action": "channel", "params": {"direction": "down"}}
        m = re.search(
            r"\b(?:canal|al\s+canal|pon\s+el\s+canal|cambia\s+al\s+canal|"
            r"pon\s+canal)\s*(\d{1,4})\b",
            t,
        )
        if m:
            return {"action": "channel", "params": {"number": m.group(1)}}

    # --- HDMI / fuente ---
    m = re.search(
        r"\b(?:hdmi|entrada)\s*(\d)\b"
        r"|\b(?:pon|cambia\s+a|cambia\s+al|pasa\s+a)\s+(?:el\s+)?hdmi\s*(\d)\b",
        t,
    )
    if m:
        n = m.group(1) or m.group(2)
        return {"action": "source", "params": {"source": f"hdmi{n}"}}

    if re.search(r"\b(?:sintonizador|anten[ae]|tdt|canales\s+en\s+abierto)\b", t):
        return {"action": "source", "params": {"source": "tv"}}

    # --- Energía ---
    if re.search(
        r"\b(?:apaga|apagar|apagues)\s+(?:mi\s+|la\s+)?(?:tele|tv|televisor)\b"
        r"|\b(?:tele|tv|televisor)\s+apagad[ao]\b",
        t,
    ):
        return {"action": "power", "params": {"state": "off"}}
    if re.search(
        r"\b(?:enciende|encender|prende|prender|activa|activar)\s+"
        r"(?:mi\s+|la\s+)?(?:tele|tv|televisor)\b"
        r"|\b(?:tele|tv|televisor)\s+encendid[ao]\b",
        t,
    ):
        return {"action": "power", "params": {"state": "on"}}

    return None



def _lan_ip() -> str:
    """IP local hacia la LAN (para armar la URL de la UI en la tele)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.3)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def url_interfaz_tv() -> str:
    """URL de la página /tv servida por el overlay del Núcleo."""
    cfg = _load_tv_config()
    if cfg.get("ui_url"):
        return str(cfg["ui_url"]).strip()
    port = int(cfg.get("ui_port") or 8767)
    return f"http://{_lan_ip()}:{port}/tv"


# Acciones que merecen traer la UI D.A.R.K. al frente en la tele
# (volumen queda fuera: es un ajuste rápido sin robar la pantalla)
_ACCIONES_CON_UI = frozenset({
    "open_app", "source", "channel", "power", "media_control",
})


def instrucciones_instalar_ui_tv() -> str:
    """Texto hablable: instalar UI en Caixun/VIDAA (sin hisense://debug)."""
    url = url_interfaz_tv()
    base = url.rsplit("/tv", 1)[0]
    install = base + "/install"
    return (
        "En televisiones Caixun el atajo hisense debug suele no existir. "
        "Abra el navegador de la tele y entre a "
        f"{install} "
        "Pulse instalar app Dark. "
        "Si no puede instalar, abra "
        f"{url} "
        "y déjela a mano cuando quiera la interfaz. "
        "Cuando el tile exista, diga: la app de la interfaz en la tele se llama Dark."
    )


def guardar_ui_app_tv(nombre: str) -> tuple[bool, str]:
    """Guarda el nombre del tile de la UI en la tele."""
    nombre = (nombre or "").strip()
    if not nombre:
        return False, "Indique el nombre de la app instalada en la tele."
    cfg = _load_tv_config()
    cfg["ui_app"] = nombre
    # Asegura URL actual del PC
    cfg.setdefault("ui_url", url_interfaz_tv())
    _save_tv_config(cfg)
    return True, f"La interfaz de la tele usará la app {nombre}."


def presentar_interfaz_tv(driver, overlay=None, motivo: str = "") -> str:
    """Pone la interfaz D.A.R.K. al frente en la tele antes de operar.

    Flujo:
      1) Señal TV + estado acting (overlay /tv recibe progreso y TTS)
      2) Lanza el tile de UI (preferido) o candidatos (dark / browser)
      3) Espera breve para que se vea; luego el caller sigue con la orden

    Config en tv_bridge.json:
      "ui_app": "Dark"              # nombre exacto del tile instalado
      "ui_url": "http://IP:8767/tv" # referencia (instalación one-shot)
      "ui_present_delay": 1.5
    """
    cfg = _load_tv_config()
    label = (motivo or "En la tele").strip()
    url = url_interfaz_tv()
    # Persistir URL resuelta para instalación / diagnóstico
    if cfg.get("ui_url") != url:
        try:
            cfg["ui_url"] = url
            _save_tv_config(cfg)
        except Exception:
            pass

    if overlay is not None:
        try:
            if hasattr(overlay, "iniciar_senal_tv"):
                overlay.iniciar_senal_tv(motivo=label)
            elif hasattr(overlay, "progress"):
                overlay.progress(1, 2, label)
            else:
                overlay.set("acting", text=label)
        except Exception:
            pass

    if driver is None:
        return "sin driver"

    preferida = (cfg.get("ui_app") or "").strip()
    # Orden: tile configurado → nombres habituales del sideload → navegador
    candidatos = []
    for c in (preferida, "Dark", "dark", "D.A.R.K.", "browser", "Browser"):
        if c and c not in candidatos:
            candidatos.append(c)

    delay = float(cfg.get("ui_present_delay") or 1.5)
    msg = ""
    ok_app = None
    for app in candidatos:
        try:
            msg = driver.open_app(app)
            # open_app devuelve texto; si dice "No pude" probar siguiente
            bajo = (msg or "").lower()
            if "no pude" in bajo or "sin conexión" in bajo or "fail" in bajo:
                log.info("presentar_interfaz_tv: fallo con %s → %s", app, msg)
                continue
            ok_app = app
            log.info("presentar_interfaz_tv: abierta %s (%s)", app, msg)
            break
        except Exception as e:
            log.debug("presentar_interfaz_tv open_app(%s): %s", app, e)
            msg = str(e)

    if ok_app and ok_app != preferida:
        try:
            cfg = _load_tv_config()
            cfg["ui_app"] = ok_app
            _save_tv_config(cfg)
        except Exception:
            pass

    try:
        time.sleep(max(0.4, min(delay, 4.0)))
    except Exception:
        pass

    if not ok_app:
        log.warning(
            "presentar_interfaz_tv: no se abrió ninguna app UI. "
            "Instale el tile (hisense://debug → %s). %s",
            url, msg,
        )
    return msg or (f"UI {ok_app}" if ok_app else "UI no disponible")


def ejecutar_tv_control(driver, accion: dict, overlay=None) -> str:
    """Ejecuta una acción de parse_tv_control_voice sobre el driver.

    Si la orden es de pantalla (app, fuente, canal, energía, media),
    intenta mostrar antes la interfaz D.A.R.K. en la tele.
    """
    a = accion.get("action")
    params = accion.get("params") or {}

    es_lg = getattr(driver, "tipo", None) == "webos"
    if isinstance(a, str) and a.startswith("ruta_"):
        if es_lg:
            return "Eso por ahora es solo de la otra tele."
        try:
            from modulos.tv.rutas import ejecutar as _ruta_ejecutar
            return _ruta_ejecutar(driver, accion)
        except Exception as e:
            return f"No pude ejecutar la ruta: {e}"

    if a in _ACCIONES_CON_UI and not es_lg:
        motivo = {
            "open_app": "Abriendo aplicación",
            "source": "Cambiando fuente",
            "channel": "Cambiando canal",
            "power": "Energía del televisor",
            "media_control": "Control de reproducción",
        }.get(a, "Operando en la tele")
        try:
            presentar_interfaz_tv(driver, overlay=overlay, motivo=motivo)
        except Exception as e:
            log.debug("UI tele: %s", e)

    if a == "volume":
        if overlay is not None:
            try:
                if hasattr(overlay, "iniciar_senal_tv"):
                    overlay.iniciar_senal_tv(motivo="Ajustando volumen")
                else:
                    overlay.set("acting", text="Ajustando volumen")
            except Exception:
                pass
        return driver.volume(params)
    if a == "media_control":
        return driver.media_control(params.get("action") or "pause")
    if a == "channel":
        return driver.channel(params)
    if a == "source":
        return driver.source(params.get("source") or "")
    if a == "power":
        return driver.power(params.get("state") or "toggle")
    if a == "open_app":
        return driver.open_app(params.get("app") or params.get("name") or "")
    return "No reconocí esa orden para la tele."



def _hub_token() -> str:
    if HUB_TOKEN_PATH.exists():
        t = HUB_TOKEN_PATH.read_text(encoding="utf-8").strip()
        if t:
            return t
    raise SystemExit(
        f"No hay token del Hub en {HUB_TOKEN_PATH}.\n"
        "Arranca primero el Núcleo (o modulo_server.py) para generarlo."
    )


def _local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def _device_key() -> str:
    """Huella estable de este bridge (por host+mac del TV o hostname)."""
    cfg = _load_tv_config()
    seed = cfg.get("mac_address") or cfg.get("host") or socket.gethostname()
    import hashlib
    return hashlib.sha256(f"dark-tv-bridge:{seed}".encode()).hexdigest()


# ===========================================================================
# Wake-on-LAN (magic packet)
# ===========================================================================

class WakeOnLan:
    """Envía magic packet para despertar el TV en standby profundo.

    Requiere:
      - MAC del televisor (la de la interfaz que usa en standby: WiFi o Ethernet)
      - WOL / Network Standby / Quick Start activado en la tele
      - Preferible Ethernet: muchas Hisense en WiFi no despiertan de standby profundo

    Estrategia:
      - Puertos 9 y 7 (ambos usados por hardware distinto)
      - Broadcast de subred + broadcast global + unicast a la IP del TV
      - Varios reenvíos; Windows a veces pierde el primero
    """

    PORTS = (9, 7)

    @staticmethod
    def parse_mac(raw: str) -> bytes | None:
        hex_only = "".join(c for c in (raw or "").lower() if c in "0123456789abcdef")
        if len(hex_only) != 12:
            return None
        return bytes(int(hex_only[i : i + 2], 16) for i in range(0, 12, 2))

    @staticmethod
    def normalize_mac(raw: str) -> str | None:
        b = WakeOnLan.parse_mac(raw)
        if not b:
            return None
        return ":".join(f"{x:02x}" for x in b)

    @staticmethod
    def _packet(mac_bytes: bytes) -> bytes:
        return b"\xff" * 6 + mac_bytes * 16

    @staticmethod
    def send(
        mac: str,
        target_host: str = "255.255.255.255",
        repeats: int = 3,
    ) -> bool:
        mac_bytes = WakeOnLan.parse_mac(mac)
        if not mac_bytes:
            log.warning("WOL: MAC inválida: %s", mac)
            return False
        packet = WakeOnLan._packet(mac_bytes)
        ok_any = False
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                # En algunos Windows ayuda no reutilizar el puerto
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                except OSError:
                    pass
                for port in WakeOnLan.PORTS:
                    for _ in range(max(1, repeats)):
                        try:
                            sock.sendto(packet, (target_host, port))
                            ok_any = True
                        except OSError as e:
                            log.debug("WOL sendto %s:%s → %s", target_host, port, e)
            if ok_any:
                log.info("WOL enviado a %s vía %s (puertos %s ×%s)",
                         mac, target_host, WakeOnLan.PORTS, repeats)
            return ok_any
        except OSError as e:
            log.error("WOL falló (%s): %s", target_host, e)
            return False

    @staticmethod
    def send_to_subnet(mac: str, host_ip: str) -> bool:
        """Broadcast de subred + global + unicast a la IP del TV."""
        targets: list[str] = []
        parts = (host_ip or "").strip().split(".")
        if len(parts) == 4 and all(p.isdigit() for p in parts):
            targets.append(f"{parts[0]}.{parts[1]}.{parts[2]}.255")
            # Unicast: algunas NIC aceptan el magic packet dirigido a la IP
            targets.append(host_ip.strip())
        targets.append("255.255.255.255")
        # dedupe preservando orden
        seen = set()
        uniq = []
        for h in targets:
            if h and h not in seen:
                seen.add(h)
                uniq.append(h)
        ok = False
        for host in uniq:
            if WakeOnLan.send(mac, host, repeats=3):
                ok = True
        return ok

    @staticmethod
    def diagnose(mac: str, host_ip: str) -> str:
        """Texto corto para voz/log: qué se intentó y límites conocidos."""
        norm = WakeOnLan.normalize_mac(mac) or mac
        ok = WakeOnLan.send_to_subnet(norm, host_ip)
        lines = [
            f"WOL a {norm} (TV {host_ip or '?'}): "
            f"{'paquetes enviados' if ok else 'no pude enviar paquetes'}.",
            "Si la tele no enciende: compruebe Network Standby/WOL en la tele;",
            "en WiFi muchas Hisense no despiertan de standby profundo (mejor Ethernet).",
            "La MAC debe ser la de la misma interfaz (WiFi o cable) que usa apagada.",
        ]
        return " ".join(lines)



class VidaaDriver:
    """Wrapper sobre vidaa-control. Si falla el import o la conexión, degrada con mensajes claros."""

    tipo = "vidaa"

    # Paso al decir volume up/down (este firmware solo respeta set absoluto)
    VOLUME_STEP = 3
    VOLUME_MIN = 0
    VOLUME_MAX = 100

    # WOL desactivado: en esta tele el magic packet no despierta (MQTT code 5).
    # Se mantiene el código y el CLI `wake` por si se retoma más adelante.
    WOL_ENABLED = False
    WOL_RETRIES = 6
    WOL_DELAY_SEC = 5.0
    CONNECT_TIMEOUT = 8.0

    def __init__(self, host: str, mac_address: str | None = None, mock: bool = False):
        self.host = host
        self.mac = WakeOnLan.normalize_mac(mac_address or "") or (mac_address or "")
        self.mock = mock
        self._tv = None
        self._connected = False
        # Último nivel conocido (up/down se basan en set_volume(nivel ± paso))
        self._vol_level: int | None = None
        # fn() -> IP nueva | None; la pone el puente para rastrear la tele
        self.rastreador = None
        self._lock = threading.RLock()

    def connect(self, timeout: float | None = None) -> bool:
        """Conecta; si la IP guardada no responde, rastrea y reintenta una vez."""
        with self._lock:
            if self._conectar(timeout):
                return True
            if self.mock or self.rastreador is None:
                return False
            try:
                nuevo = self.rastreador()
            except Exception as e:
                log.debug("rastreo VIDAA: %s", e)
                return False
            if not nuevo or nuevo == self.host:
                return False
            self.host = nuevo
            return self._conectar(timeout)

    def _conectar(self, timeout: float | None = None) -> bool:
        if self.mock:
            self._connected = True
            log.info("[mock] driver VIDAA listo (host=%s)", self.host)
            return True
        try:
            from vidaa import VidaaTV
        except ImportError:
            log.error("Esta instalación no incluye el componente para teles VIDAA.")
            return False

        mac = WakeOnLan.normalize_mac(self.mac or "") or None
        if mac and mac.lower().replace(":", "") in ("aabbccddeeff", "000000000000"):
            log.warning("MAC placeholder ignorada: %s", mac)
            mac = None

        timeout = timeout or self.CONNECT_TIMEOUT

        def _try_connect(label: str, **kwargs) -> bool:
            try:
                if self._tv is not None:
                    try:
                        self._tv.disconnect()
                    except Exception:
                        pass
                log.info("Intento conexión (%s) host=%s kwargs=%s",
                         label, self.host,
                         {k: v for k, v in kwargs.items() if k != "host"})
                self._tv = VidaaTV(**kwargs)
                # Igual que cmd_pair: auto_auth si existe
                try:
                    import inspect
                    sig = inspect.signature(self._tv.connect)
                    ckw = {}
                    if "timeout" in sig.parameters:
                        ckw["timeout"] = timeout
                    if "auto_auth" in sig.parameters:
                        ckw["auto_auth"] = True
                    ok = bool(self._tv.connect(**ckw)) if ckw else bool(self._tv.connect())
                except TypeError:
                    try:
                        ok = bool(self._tv.connect(auto_auth=True))
                    except TypeError:
                        ok = bool(self._tv.connect())
                if ok:
                    log.info("Conectado (%s) a %s", label, self.host)
                return ok
            except Exception as e:
                log.warning("Intento %s falló: %s", label, e)
                return False

        # En esta tele (protocol 2140 legacy) pasar mac_address al constructor
        # provoca MQTT code 5; sin MAC conecta y el token funciona.
        # La MAC se sigue guardando solo para WOL (ahora desactivado).
        attempts = []
        attempts.append(("sin-mac", {"host": self.host, "use_dynamic_auth": True}))
        if mac:
            attempts.append(("con-mac", {"host": self.host, "mac_address": mac,
                                         "use_dynamic_auth": True}))
        # 3) Auth estático / legacy si la lib lo expone (protocol 2140)
        try:
            from vidaa import AuthMethod  # type: ignore
            for name, method in (
                ("static", getattr(AuthMethod, "STATIC", None)),
                ("legacy", getattr(AuthMethod, "LEGACY", None)),
            ):
                if method is None:
                    continue
                kw = {"host": self.host, "use_dynamic_auth": False}
                # nombres de parámetro según versión
                for key in ("auth_method", "auth_mode"):
                    attempts.append((f"{name}-{key}", {**kw, key: method}))
        except Exception:
            pass

        seen = set()
        for label, kw in attempts:
            key = (label, tuple(sorted((k, str(v)) for k, v in kw.items())))
            if key in seen:
                continue
            seen.add(key)
            if _try_connect(label, **kw):
                self._connected = True
                try:
                    v = self._tv.get_volume()
                    if v is not None:
                        self._vol_level = int(v)
                        log.info("Volumen actual del TV: %s", self._vol_level)
                except Exception:
                    pass
                return True

        self._connected = False
        log.warning(
            "No se pudo autenticar/conectar con el TV en %s. "
            "Con la tele encendida, diga «conecta la tele».",
            self.host,
        )
        return False

    def connect_with_wake(
        self,
        wake_retries: int | None = None,
        wake_delay: float | None = None,
    ) -> bool:
        """Conecta al TV. WOL opcional (desactivado por defecto en esta tele).

        Si WOL_ENABLED es False solo intenta MQTT una vez y falla rápido
        cuando la tele está apagada o sin emparejar.
        """
        if self.mock:
            return self.connect()
        if self.connect():
            return True

        if not self.WOL_ENABLED:
            log.info(
                "TV no responde en %s (WOL desactivado; enciéndala a mano).",
                self.host,
            )
            return False

        mac = self.mac
        if not mac or not WakeOnLan.parse_mac(mac):
            log.warning(
                "connect_with_wake: sin MAC válida; no puedo despertar la tele."
            )
            return False

        retries = wake_retries if wake_retries is not None else self.WOL_RETRIES
        delay = wake_delay if wake_delay is not None else self.WOL_DELAY_SEC
        log.info("TV no responde en %s; WOL a %s y reintento…", self.host, mac)

        for i in range(1, retries + 1):
            WakeOnLan.send_to_subnet(mac, self.host)
            time.sleep(delay)
            if self.connect():
                log.info("Reconectado tras WOL (intento %s)", i)
                return True
            log.debug("WOL intento %s/%s: aún sin respuesta", i, retries)

        log.warning(
            "TV no despertó tras WOL (%s). Revisa Network Standby / Ethernet.",
            mac,
        )
        return False

    def disconnect(self):
        if self.mock:
            self._connected = False
            return
        if self._tv:
            try:
                self._tv.disconnect()
            except Exception:
                pass
        self._connected = False

    def ensure(self, wake: bool = False) -> bool:
        """Asegura sesión MQTT. Si está caida, reconecta (sin WOL si está desactivado)."""
        if self._connected and self._tv is not None:
            alive = True
            try:
                # Preferir flag interno del cliente vidaa
                if hasattr(self._tv, "_connected"):
                    alive = bool(self._tv._connected)
                elif hasattr(self._tv, "connected"):
                    alive = bool(self._tv.connected)
            except Exception:
                alive = False
            if alive:
                return True
            self._connected = False
        if wake:
            return self.connect_with_wake()
        return self.connect()

    # --- acciones genéricas -------------------------------------------------

    def power(self, state: str = "toggle") -> str:
        state = (state or "toggle").lower()
        if self.mock:
            if not self.ensure():
                return self._fail("sin conexión al TV")
            return f"[mock] power → {state}"

        try:
            if state in ("on", "encender", "enciende"):
                # Sin WOL efectivo no se puede sacar la tele del apagado total.
                # Solo intentamos power_on si ya hay MQTT (standby con red).
                if not self.ensure(wake=False):
                    if not self.WOL_ENABLED:
                        return (
                            "No puedo encender la tele por red en este equipo. "
                            "Enciéndala con el mando; una vez prendida sí la controlo."
                        )
                    if not self.ensure(wake=True):
                        return self._fail(
                            "no pude despertar la tele por red. Enciéndala a mano."
                        )
                try:
                    ok = self._tv.power_on()
                    if ok:
                        return "Listo."
                except Exception as e:
                    log.debug("power_on: %s", e)
                return (
                    "Hay red con la tele, pero no confirmo imagen. "
                    "Si sigue apagada, use el mando."
                )
            if state in ("off", "apagar", "apaga"):
                if not self.ensure(wake=False):
                    return self._fail("sin conexión al TV")
                ok = self._tv.power_off()
                return "Listo." if ok else "El TV no respondió al comando de energía."
            # toggle
            if not self.ensure(wake=True):
                return self._fail("sin conexión al TV")
            ok = self._tv.power()
            return "Listo." if ok else "El TV no respondió al comando de energía."
        except Exception as e:
            return self._fail(str(e))

    def _read_volume(self) -> int | None:
        """Lee volumen del TV si se puede; si no, usa el último nivel recordado."""
        if self.mock:
            return self._vol_level if self._vol_level is not None else 20
        try:
            v = self._tv.get_volume()
            if v is not None:
                self._vol_level = int(v)
                return self._vol_level
        except Exception:
            pass
        return self._vol_level

    def _set_volume_abs(self, level: int) -> bool:
        level = max(self.VOLUME_MIN, min(self.VOLUME_MAX, int(level)))
        if self.mock:
            self._vol_level = level
            return True
        try:
            ok = bool(self._tv.set_volume(level))
            if ok:
                self._vol_level = level
            return ok
        except Exception:
            return False

    def volume(self, params: dict) -> str:
        """Control de volumen.

        En este Caixun/VIDAA legacy las teclas up/down no mueven la barra;
        set_volume(nivel) sí. Por eso up/down se implementan como
        nivel_actual ± VOLUME_STEP (o steps * STEP) con set absoluto.
        """
        if not self.ensure(wake=True):
            return self._fail("sin conexión al TV")
        if self.mock:
            # seguir la misma lógica también en mock
            pass
        try:
            direction = (params.get("direction") or params.get("state") or "").lower()
            level = params.get("level")
            steps = int(params.get("steps") or 1)
            step_size = int(params.get("step_size") or self.VOLUME_STEP)

            if level is not None:
                target = max(self.VOLUME_MIN, min(self.VOLUME_MAX, int(level)))
                if self._set_volume_abs(target):
                    return f"Volumen en {target}."
                return "No pude cambiar el volumen."

            if direction in ("up", "sube", "+", "mas", "más"):
                current = self._read_volume()
                if current is None:
                    # sin referencia: ancla en un valor medio-bajo y sube
                    current = 10
                target = min(self.VOLUME_MAX, current + step_size * max(1, steps))
                if self._set_volume_abs(target):
                    return f"Volumen en {target}."
                return "No pude subir el volumen."

            if direction in ("down", "baja", "-", "menos"):
                current = self._read_volume()
                if current is None:
                    current = 20
                target = max(self.VOLUME_MIN, current - step_size * max(1, steps))
                if self._set_volume_abs(target):
                    return f"Volumen en {target}."
                return "No pude bajar el volumen."

            if direction in ("mute", "silencio", "mute_toggle"):
                if self.mock:
                    return "[mock] mute"
                ok = False
                try:
                    ok = bool(self._tv.mute())
                except Exception:
                    pass
                if not ok:
                    try:
                        ok = bool(self._tv.send_key("KEY_MUTE"))
                    except Exception:
                        pass
                return "Silencio conmutado." if ok else "No pude silenciar."

            # Consulta
            vol = self._read_volume()
            if vol is not None:
                return f"El volumen está en {vol}."
            return "No pude leer el volumen."
        except Exception as e:
            return self._fail(str(e))

    def open_app(self, app: str) -> str:
        if not self.ensure(wake=True):
            return self._fail("sin conexión al TV")
        key = (app or "").strip().lower()
        target = APP_ALIASES.get(key, key)
        if self.mock:
            return f"[mock] open_app → {target}"
        try:
            ok = self._tv.launch_app(target)
            return f"Abriendo {app}." if ok else f"No pude abrir {app}."
        except Exception as e:
            return self._fail(str(e))

    def source(self, source: str) -> str:
        if not self.ensure(wake=True):
            return self._fail("sin conexión al TV")
        if self.mock:
            return f"[mock] source → {source}"
        try:
            ok = self._tv.set_source(source)
            return f"Fuente {source}." if ok else f"No pude cambiar a {source}."
        except Exception as e:
            return self._fail(str(e))

    def media_control(self, action: str) -> str:
        if not self.ensure(wake=True):
            return self._fail("sin conexión al TV")
        action = (action or "").lower().strip()
        # Alias naturales → acción canónica
        if action in (
            "despausa", "reanuda", "reanudar", "continuar", "continue",
            "sigue", "seguir", "resume", "unpause",
        ):
            action = "play"
        if action in ("pausar", "en_pausa"):
            action = "pause"
        if self.mock:
            return f"[mock] media → {action}"
        try:
            fn = {
                "play": self._tv.play,
                "pause": self._tv.pause,
                "stop": self._tv.stop,
                "play_pause": self._tv.play,
            }.get(action)
            if not fn:
                key_map = {
                    "next": "KEY_FAST_FORWARD",
                    "prev": "KEY_REWIND",
                    "ff": "KEY_FAST_FORWARD",
                    "rew": "KEY_REWIND",
                }
                key = key_map.get(action)
                if key:
                    ok = self._tv.send_key(key)
                    return "Hecho." if ok else "La tele no respondió."
                # Fallback: tecla play/pause del mando
                if action in ("play", "pause"):
                    ok = self._tv.send_key("KEY_PAUSE" if action == "pause" else "KEY_PLAY")
                    if action == "play" and not ok:
                        ok = self._tv.send_key("KEY_PLAY")
                    return "Hecho." if ok else "La tele no respondió."
                return f"No reconozco esa acción de reproducción: {action}."
            ok = bool(fn())
            if not ok and action in ("play", "pause"):
                # Algunos firmwares solo respetan la tecla
                key = "KEY_PAUSE" if action == "pause" else "KEY_PLAY"
                ok = bool(self._tv.send_key(key))
            if action == "pause":
                return "En pausa." if ok else "No pude pausar."
            if action == "play":
                return "Reproduciendo." if ok else "No pude reanudar."
            if action == "stop":
                return "Detenido." if ok else "No pude detener."
            return "Hecho." if ok else "La tele no respondió."
        except Exception as e:
            return self._fail(str(e))

    def channel(self, params: dict) -> str:
        if not self.ensure(wake=True):
            return self._fail("sin conexión al TV")
        direction = (params.get("direction") or "").lower()
        if self.mock:
            return f"[mock] channel → {direction or params}"
        try:
            if direction in ("up", "siguiente", "+"):
                ok = self._tv.send_key("KEY_CHANNEL_UP")
            elif direction in ("down", "anterior", "-"):
                ok = self._tv.send_key("KEY_CHANNEL_DOWN")
            else:
                # número de canal
                num = str(params.get("number") or params.get("channel") or "").strip()
                if not num.isdigit():
                    return "Indica el número de canal o up/down."
                ok = True
                for d in num:
                    ok = self._tv.send_key(f"KEY_{d}") and ok
                    time.sleep(0.15)
            return "Listo." if ok else "No pude cambiar de canal."
        except Exception as e:
            return self._fail(str(e))

    def status(self, what: str = "") -> str:
        if not self.ensure():
            return self._fail("sin conexión al TV")
        what = (what or "").lower()
        if self.mock:
            return f"[mock] status({what or 'general'}): encendido, volumen 20"
        try:
            parts = []
            if what in ("", "power", "state", "general"):
                on = self._tv.is_on()
                parts.append("encendido" if on else "apagado")
            if what in ("", "volume", "volumen", "general"):
                vol = self._tv.get_volume()
                if vol is not None:
                    parts.append(f"volumen {vol}")
            if what in ("", "source", "fuente", "general"):
                st = self._tv.get_state()
                if st:
                    src = st.get("source") or st.get("statetype")
                    if src:
                        parts.append(f"fuente {src}")
            return ", ".join(parts).capitalize() + "." if parts else "Sin datos del TV."
        except Exception as e:
            return self._fail(str(e))

    def send_key(self, key: str) -> str:
        if not self.ensure(wake=True):
            return self._fail("sin conexión al TV")
        if self.mock:
            return f"[mock] key → {key}"
        try:
            ok = self._tv.send_key(key)
            return "Listo." if ok else f"No pude enviar la tecla {key}."
        except Exception as e:
            return self._fail(str(e))

    def pulsar(self, tecla: str) -> bool:
        """True solo si la tele aceptó la tecla."""
        tecla = (tecla or "").upper()
        if tecla not in (
            "KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT", "KEY_OK",
            "KEY_BACK", "KEY_HOME", "KEY_MENU", "KEY_EXIT",
        ) or not self.ensure():
            return False
        if self.mock:
            return True
        try:
            if self._tv.send_key(tecla):
                return True
            # Hay pantallas que solo atienden ENTER
            return tecla == "KEY_OK" and bool(self._tv.send_key("KEY_ENTER"))
        except Exception as e:
            log.warning("tecla %s: %s", tecla, e)
            return False

    @staticmethod
    def _fail(msg: str) -> str:
        return f"Error: {msg}"


# ===========================================================================
# Cliente del Hub (WebSocket)
# ===========================================================================

class TvBridge:
    """Se registra en ModuloHub como module_type=tv y ejecuta órdenes."""

    def __init__(self, hub_url: str, token: str, driver: VidaaDriver,
                 module_id: str | None = None):
        self.hub_url = hub_url
        self.token = token
        self.driver = driver
        self.module_id = module_id
        self._name = "TV ?"
        self._stop = asyncio.Event()

    async def run(self):
        import websockets
        from websockets.exceptions import ConnectionClosed

        backoff = 1
        while not self._stop.is_set():
            try:
                log.info("Conectando al Hub en %s …", self.hub_url)
                async with websockets.connect(
                    self.hub_url, ping_interval=20, ping_timeout=20,
                ) as ws:
                    await self._hello(ws)
                    backoff = 1
                    async for raw in ws:
                        try:
                            msg = json.loads(raw)
                        except ValueError:
                            continue
                        mtype = msg.get("type")
                        if mtype == "command":
                            await self._handle_command(ws, msg)
                        elif mtype == "error":
                            log.error("Hub rechazó: %s", msg.get("reason"))
                            return
            except ConnectionClosed as e:
                log.warning("Conexión con Hub cerrada (%s); reintento en %ss", e, backoff)
            except OSError as e:
                log.warning("No pude conectar al Hub (%s); reintento en %ss", e, backoff)
            except Exception:
                log.exception("Error inesperado; reintento en %ss", backoff)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=backoff)
            except asyncio.TimeoutError:
                pass
            backoff = min(backoff * 2, 30)

    def stop(self):
        self._stop.set()

    async def _hello(self, ws):
        cfg = _load_tv_config()
        payload = {
            "type": "hello",
            "token": self.token,
            "module_id": self.module_id or cfg.get("module_id"),
            "device_key": _device_key(),
            "device": f"VIDAA TV ({self.driver.host})",
            "module_type": "tv",
            "capabilities": TV_CAPABILITIES,
        }
        await ws.send(json.dumps(payload, ensure_ascii=False))
        raw = await asyncio.wait_for(ws.recv(), timeout=10)
        msg = json.loads(raw)
        if msg.get("type") != "welcome":
            raise RuntimeError(f"Handshake fallido: {msg}")
        self.module_id = msg.get("module_id")
        self._name = msg.get("name") or "TV"
        # persistir module_id
        cfg = _load_tv_config()
        cfg["module_id"] = self.module_id
        _save_tv_config(cfg)
        log.info(
            "Registrado como %s [%s] id=%s…",
            self._name, msg.get("module_type"), (self.module_id or "")[:8],
        )

    async def _handle_command(self, ws, msg):
        cmd_id = msg.get("id")
        action = (msg.get("action") or "").strip().lower()
        params = msg.get("params") or {}
        log.info("Orden: %s %s", action, params)
        try:
            text = await asyncio.get_event_loop().run_in_executor(
                None, self._dispatch, action, params,
            )
            reply = {"type": "result", "id": cmd_id, "ok": True, "text": text}
        except Exception as e:
            log.exception("Fallo ejecutando %s", action)
            reply = {
                "type": "result", "id": cmd_id,
                "ok": False, "error": f"{type(e).__name__}: {e}",
            }
        await ws.send(json.dumps(reply, ensure_ascii=False))

    def _dispatch(self, action: str, params: dict) -> str:
        if action == "ping":
            return "pong"
        if action == "power":
            return self.driver.power(params.get("state") or params.get("power") or "toggle")
        if action == "volume":
            return self.driver.volume(params)
        if action == "open_app":
            return self.driver.open_app(params.get("app") or params.get("name") or "")
        if action == "source":
            return self.driver.source(params.get("source") or params.get("input") or "")
        if action == "media_control":
            return self.driver.media_control(params.get("action") or params.get("media") or "")
        if action == "play":
            # play puede ser media o búsqueda de título
            title = params.get("title") or params.get("query") or params.get("text")
            if title:
                # por ahora: abrir YouTube no es búsqueda real; se deja para fase posterior
                return self.driver.open_app("youtube") + f" (búsqueda de '{title}' pendiente)"
            return self.driver.media_control("play")
        if action == "channel":
            return self.driver.channel(params)
        if action == "status":
            return self.driver.status(params.get("what") or "")
        if action == "key" or action == "send_key":
            return self.driver.send_key(params.get("key") or "")
        if action == "search":
            q = params.get("query") or params.get("text") or ""
            return f"Búsqueda de '{q}' aún no implementada en VIDAA (próxima iteración)."
        return f"Acción no soportada en el Módulo TV: {action}"


# ===========================================================================
# Conectar una tele conversando (sin comandos)
# ===========================================================================

_RE_PEDIR_CONEXION = re.compile(
    r"(?:(?:quiero|puedes|podrias|necesito)\s+)?"
    r"(?:conecta(?:r|me)?|empareja(?:r)?|configura(?:r)?|anade|anadir|agrega(?:r)?|vincula(?:r)?)"
    r"\s+(?:(?:con|a)\s+)?(?:(?:la|una|mi|otra|el|un|otro)\s+)?(?:nuev[ao]\s+)?"
    r"(?:tele|tv|televisor|television|smart\s*tv)"
    r"(?:\s+(?:nuev[ao]|lg|vidaa|(?:del|de\s+la)\s+\w+))?"
)
_RE_CANCELAR = re.compile(
    r"(?:cancela(?:r|lo)?|olvidalo|dejalo)(?:\s+(?:la\s+)?(?:conexion|tele|busqueda|todo))?"
)
_RE_REINTENTAR = re.compile(
    r"(?:intenta(?:lo)?\s+(?:de\s+nuevo|otra\s+vez)|vuelve\s+a\s+(?:intentarlo|buscar)"
    r"|reintenta(?:lo)?|busca\s+(?:de\s+nuevo|otra\s+vez))"
)
_CIFRAS = {
    "cero": "0", "uno": "1", "dos": "2", "tres": "3", "cuatro": "4",
    "cinco": "5", "seis": "6", "siete": "7", "ocho": "8", "nueve": "9",
}
_ORDINALES = {
    "primera": 1, "primero": 1, "uno": 1, "una": 1, "segunda": 2, "segundo": 2,
    "dos": 2, "tercera": 3, "tercero": 3, "tres": 3, "cuarta": 4, "cuatro": 4,
}
_MARCA_DE = {"webos": "LG", "vidaa": "VIDAA"}


def _llano(texto: str) -> str:
    """Minúsculas, sin tildes, sin «Dark», «por favor» ni puntuación final."""
    t = (texto or "").lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))
    t = re.sub(r"^\W*(?:oye\s+)?dark\b[,\s]*|[,\s]*\bpor favor\b", "", t)
    return t.strip(" .,;!¡?¿")


def es_peticion_conexion(texto: str) -> bool:
    return bool(_RE_PEDIR_CONEXION.fullmatch(_llano(texto)))


def _leer_ip(llano: str) -> str | None:
    t = re.sub(r"\s*(?:\bpunto\b|\.)\s*", ".", llano)
    m = re.fullmatch(
        r"(?:(?:la\s+)?(?:ip|direccion)(?:\s+ip)?\s+(?:es\s+)?|es\s+(?:la\s+)?|en\s+)?"
        r"(\d{1,3}(?:\.\d{1,3}){3})", t,
    )
    if m and all(int(p) <= 255 for p in m.group(1).split(".")):
        return m.group(1)
    return None


def _leer_pin(llano: str) -> str:
    """«el código es uno uno 4 5» → «1145»; «» si no son solo cifras."""
    t = re.sub(r"^(?:(?:el|mi)\s+)?(?:(?:pin|codigo|numero)\s+)?(?:es\s+)?", "", llano)
    partes = [_CIFRAS.get(p, p) for p in re.split(r"[\s,.\-]+", t) if p and p != "y"]
    return "".join(partes) if partes and all(p.isdigit() for p in partes) else ""


def _sondear_vidaa(host: str) -> bool:
    try:
        from vidaa.discovery import probe_ip
        return bool(probe_ip(host, timeout=2.0))
    except Exception as e:
        log.debug("sondeo VIDAA: %s", e)
        return False


def _teles_nuevas(timeout: float = 4.0) -> list[dict]:
    """Teles que hay en la red y todavía no están configuradas."""
    from modulos.tv.webos import buscar_lg
    lg = buscar_lg(timeout)
    ajenas = {c["host"] for c in lg}
    halladas = [{"driver": "webos", **c} for c in lg]
    halladas += [{"driver": "vidaa", "nombre": "", **c}
                 for c in _rastrear_vidaa(timeout) if c["host"] not in ajenas]
    configuradas = listar_teles()
    hosts = {t["host"] for t in configuradas}
    conocidas = set().union(*(_claves(t) for t in configuradas)) if configuradas else set()
    return [c for c in halladas
            if c["host"] not in hosts and not _claves(c) & conocidas]


class AsistenteConexion:
    """La conversación de «conecta la tele».

    `atender(texto)` devuelve lo que hay que contestar, o None si la frase no es
    para él. Las esperas (rastreo, autorización) corren en `hilo` y se cuentan
    con `hablar`, así que no retienen el turno.
    """

    CADUCA_SEG = 180.0
    ESPERA_LG_SEG = 125.0

    def __init__(self, hablar, puente, arrancar=None, reloj=time.monotonic):
        self._hablar = hablar
        self._puente = puente
        self._arrancar = arrancar
        self._reloj = reloj
        self._lock = threading.RLock()
        self._version = 0
        self.hilo: threading.Thread | None = None
        self._reiniciar()

    # --- estado -------------------------------------------------------------

    def _reiniciar(self):
        tv = getattr(self, "_tv", None)
        if tv is not None:
            try:
                tv.disconnect()
            except Exception:
                pass
        self._version += 1
        self.paso = None
        self._vence = 0.0
        self._candidatas: list = []
        self._elegida = None
        self._datos: dict = {}
        self._tv = None

    def _pasar(self, paso: str):
        self.paso = paso
        self._vence = self._reloj() + self.CADUCA_SEG

    def _lanzar(self, paso: str, tarea, *args):
        self._pasar(paso)
        version = self._version

        def _correr():
            try:
                tarea(version, *args)
            except Exception:
                log.exception("Conectando la tele")
                with self._lock:
                    if version == self._version:
                        self._reiniciar()
                        self._hablar("No pude conectar la tele. Inténtelo más tarde.")

        self.hilo = threading.Thread(target=_correr, name="modulo-tv-asistente", daemon=True)
        self.hilo.start()

    def _avisar(self, version: int, paso: str | None, mensaje: str) -> bool:
        """Desde el hilo: cambia de paso y habla, si el flujo sigue siendo este."""
        with self._lock:
            if version != self._version:
                return False
            if paso is None:
                self._reiniciar()
            else:
                self._pasar(paso)
        self._hablar(mensaje)
        return True

    # --- turnos -------------------------------------------------------------

    def atender(self, texto: str) -> str | None:
        with self._lock:
            if self.paso and self._reloj() > self._vence:
                self._reiniciar()
            llano = _llano(texto)
            if self.paso is None:
                if not _RE_PEDIR_CONEXION.fullmatch(llano):
                    return None
                return self._buscar()
            if _RE_CANCELAR.fullmatch(llano):
                self._reiniciar()
                return "Cancelado. No conecté ninguna tele."
            if self.paso == "nombre":
                return self._poner_nombre(texto)
            if self.paso == "pin":
                return self._recibir_pin(llano)
            if _RE_PEDIR_CONEXION.fullmatch(llano):
                if self.paso in ("buscando", "autorizando"):
                    return "Sigo en ello. Si quiere dejarlo, diga cancela."
                return self._buscar()
            if self.paso in ("sin_hallazgos", "eligiendo"):
                if _RE_REINTENTAR.fullmatch(llano):
                    if self._elegida is not None:
                        return self._autorizar(self._elegida)
                    return self._buscar()
                ip = _leer_ip(llano)
                if ip:
                    self._lanzar("autorizando", self._tarea_por_ip, ip)
                    return f"Pruebo en {ip}."
            if self.paso == "eligiendo":
                elegida = self._elegir(llano)
                if elegida is not None:
                    return self._autorizar(elegida)
            return None

    def _buscar(self) -> str:
        self._reiniciar()
        self._lanzar("buscando", self._tarea_buscar)
        return "Voy a buscar televisores en la red. Tarda unos segundos."

    def _tarea_buscar(self, version: int):
        nuevas = _teles_nuevas()
        with self._lock:
            if version != self._version:
                return
            if len(nuevas) == 1:
                self._autorizar(nuevas[0], anunciar=True)
                return
            self._candidatas = nuevas
        if nuevas:
            lista = "; ".join(
                f"la {i}, {self._describir(c)}" for i, c in enumerate(nuevas, 1))
            self._avisar(version, "eligiendo",
                         f"Encontré {len(nuevas)} teles: {lista}. ¿Cuál conecto?")
            return
        ya = f" {traducir('y')} ".join(t["nombre"] for t in listar_teles())
        inicio = f"Solo encontré las que ya tiene: {ya}." if ya else "No encontré ninguna tele."
        self._avisar(
            version, "sin_hallazgos",
            f"{inicio} Compruebe que la tele esté encendida y en la misma red que este "
            "equipo. Luego diga inténtalo de nuevo, o dícteme su dirección IP.")

    @staticmethod
    def _describir(candidata: dict) -> str:
        nombre = candidata.get("nombre") or "televisor"
        return f"{_MARCA_DE[candidata['driver']]} «{nombre}» en {candidata['host']}"

    def _elegir(self, llano: str) -> dict | None:
        t = re.sub(r"^(?:(?:conecta|la|el|numero)\s+)+", "", llano)
        num = int(t) if t.isdigit() else _ORDINALES.get(t)
        if num is not None:
            return self._candidatas[num - 1] if 0 < num <= len(self._candidatas) else None
        casan = [c for c in self._candidatas
                 if t in (_MARCA_DE[c["driver"]].lower(), _llano(c.get("nombre") or ""),
                          c["host"])]
        return casan[0] if len(casan) == 1 else None

    def _tarea_por_ip(self, version: int, ip: str):
        if any(t["host"] == ip for t in listar_teles()):
            self._avisar(version, None, "Esa tele ya está conectada.")
            return
        from modulos.tv.webos import lg_en_puertos
        if lg_en_puertos(ip):
            driver = "webos"
        elif _sondear_vidaa(ip):
            driver = "vidaa"
        else:
            self._avisar(
                version, "sin_hallazgos",
                f"No encontré ninguna tele en {ip}. Compruebe que esté encendida y en "
                "la misma red, y dígame la dirección otra vez o diga cancela.")
            return
        candidata = {"driver": driver, "host": ip, "id": "", "nombre": ""}
        with self._lock:
            if version == self._version:
                self._autorizar(candidata, anunciar=True)

    # --- autorización -------------------------------------------------------

    def _autorizar(self, candidata: dict, anunciar: bool = False) -> str:
        self._elegida = candidata
        if candidata["driver"] == "webos":
            tarea = self._tarea_lg
            mensaje = ("Encontré una tele LG. Acepte el aviso que va a aparecer en "
                       "su pantalla; le espero unos dos minutos.")
        else:
            tarea = self._tarea_vidaa
            mensaje = "Encontré una tele VIDAA. Un momento mientras le pido el código."
        if anunciar:
            self._hablar(mensaje)
        self._lanzar("autorizando", tarea, candidata)
        return mensaje

    def _fallo_de_autorizacion(self, version: int):
        self._avisar(
            version, "sin_hallazgos",
            "No se completó la autorización. Compruebe que la tele siga encendida y "
            "diga inténtalo de nuevo, o diga cancela.")

    def _tarea_lg(self, version: int, candidata: dict):
        from modulos.tv.webos import WebOsDriver
        host = candidata["host"]
        driver = WebOsDriver(host, client_key=leer_clave(candidata.get("id") or ""))
        if not driver.disponible():
            self._avisar(version, None,
                         "Esta instalación no incluye el componente para teles LG.")
            return
        if not driver.connect(timeout=self.ESPERA_LG_SEG):
            self._fallo_de_autorizacion(version)
            return
        mac = _mac_por_arp(host) or driver.mac_de_la_tele()
        clave = driver.client_key
        driver.disconnect()
        with self._lock:
            if version != self._version:
                return
            self._datos = {"driver": "webos", "host": host, "mac": mac, "clave": clave,
                           "id": candidata.get("id") or mac or host}
        self._pedir_nombre(version)

    def _tarea_vidaa(self, version: int, candidata: dict):
        try:
            from vidaa import VidaaTV
        except ImportError:
            self._avisar(version, None,
                         "Esta instalación no incluye el componente para teles VIDAA.")
            return
        host = candidata["host"]
        tv = VidaaTV(host=host, use_dynamic_auth=True)
        try:
            autorizada = bool(tv.connect(auto_auth=True))
        except Exception as e:
            log.debug("sesión VIDAA previa: %s", e)
            autorizada = False
        if not autorizada:
            try:
                tv.connect(auto_auth=False)
            except Exception as e:
                log.debug("conexión VIDAA: %s", e)
            # Hay firmwares que muestran el código aunque esto devuelva False
            tv.start_pairing()
        with self._lock:
            if version != self._version:
                tv.disconnect()
                return
            self._tv = tv
        if autorizada:
            self._vidaa_autorizada(version, host)
        else:
            self._avisar(version, "pin",
                         "Mire la tele: aparece un código de cuatro cifras. Dígamelo.")

    def _recibir_pin(self, llano: str) -> str:
        pin = _leer_pin(llano)
        if len(pin) != 4:
            return ("Necesito las cuatro cifras del código que aparece en la tele. "
                    "Si no aparece, diga cancela.")
        self._lanzar("autorizando", self._tarea_pin, pin)
        return "Compruebo el código."

    def _tarea_pin(self, version: int, pin: str):
        tv = self._tv
        if tv is None:
            return
        if not tv.authenticate(pin):
            tv.start_pairing()
            self._avisar(version, "pin",
                         "Ese código no funcionó. Dígame el que aparece ahora, o diga cancela.")
            return
        self._vidaa_autorizada(version, self._elegida["host"])

    def _vidaa_autorizada(self, version: int, host: str):
        mac = _mac_por_arp(host)
        with self._lock:
            if version != self._version:
                return
            tv, self._tv = self._tv, None
            self._datos = {"driver": "vidaa", "host": host, "mac": mac}
        try:
            tv.disconnect()
        except Exception:
            pass
        self._pedir_nombre(version)

    # --- nombre y alta ------------------------------------------------------

    def _pedir_nombre(self, version: int):
        self._avisar(version, "nombre", "Autorizada. ¿Cómo quiere llamar a esta tele?")

    def _poner_nombre(self, texto: str) -> str:
        nombre = _norm_nombre_tele(texto)
        nombre = re.sub(r"^(?:dark\s+)?(?:(?:ll[aá]mala|ponle(?:\s+de\s+nombre)?|se\s+llama|"
                        r"que\s+se\s+llame)\s+)?", "", nombre)
        nombre = re.sub(r"^(?:(?:la\s+)?(?:tele|tv|televisor)\s+)?(?:(?:de\s+la|del|de)\s+)?"
                        r"(?:(?:la|el)\s+)?", "", nombre)
        if _RE_PEDIR_CONEXION.fullmatch(_llano(texto)) or not nombre or len(nombre.split()) > 3:
            return "Dígame un nombre corto para esta tele, por ejemplo cuarto. O diga cancela."
        if any(t["nombre"] == nombre for t in listar_teles()):
            return f"Ya hay una tele llamada {nombre}. Dígame otro nombre."
        datos = self._datos
        self._reiniciar()
        return self._dar_de_alta(nombre, datos)

    def _dar_de_alta(self, nombre: str, datos: dict) -> str:
        # La principal de ahora se fija: añadir una tele no debe cambiarla
        principal = nombre_principal()
        if principal:
            fijar_principal(principal)
        campos = {"driver": datos["driver"], "host": datos["host"], "mac_address": datos["mac"]}
        if datos["driver"] == "webos":
            campos["id"] = datos["id"]
            guardar_clave(datos["id"], datos["clave"])
        else:
            campos["id"] = datos["mac"]
        guardar_tele(nombre, **campos)
        cfg = _load_tv_config()
        if cfg.pop("mock", None) is not None:
            _save_tv_config(cfg)

        puente = self._puente()
        if puente is None and self._arrancar is not None:
            self._arrancar()
            puente = self._puente()
        elif puente is not None:
            puente.incorporar(nombre)
        if puente is None:
            return f"Guardé la tele {nombre}. Estará disponible cuando reinicie D.A.R.K."
        puente.recordar_tele(nombre)
        return (f"Listo, la tele {nombre} está conectada. "
                f"Puede decir: sube el volumen de la tele {nombre}.")


# ===========================================================================
# Arranque embebido (desde el Núcleo)
# ===========================================================================

class EmbeddedTvBridge:
    """Controlador de las teles cuando el módulo corre dentro del proceso del Núcleo.

    Guarda un driver por tele. El registro en el Hub (`bridge`) es siempre el de
    la VIDAA; sin VIDAA no hay registro.
    """

    SEGUIMIENTO_SEG = 120.0
    PAUSA_RASTREO_SEG = 30.0

    def __init__(self, bridge: TvBridge | None = None, driver: VidaaDriver | None = None,
                 thread: threading.Thread | None = None, loop=None,
                 drivers: dict | None = None, principal: str | None = None):
        self.bridge = bridge
        self._drivers = dict(drivers or {NOMBRE_TELE_DEFECTO: driver})
        self._principal = (
            principal if principal in self._drivers else next(iter(self._drivers))
        )
        self._thread = thread
        self._loop = loop
        self._reciente: tuple[str, float] | None = None
        self._ultimo_rastreo: dict = {}
        # (url, token) del Hub; None si no hay Hub donde registrarse
        self.hub: tuple | None = None

    def registrar_en_hub(self, driver) -> None:
        """Registra la VIDAA en el Hub, en un hilo propio."""
        if self.hub is None or self.bridge is not None:
            return
        url, token = self.hub
        try:
            token = token or _hub_token()
        except SystemExit as e:
            log.warning("Módulo TV: %s", e)
            return
        bridge = TvBridge(
            hub_url=url, token=token, driver=driver,
            module_id=_load_tv_config().get("module_id"),
        )
        loop = asyncio.new_event_loop()

        def _run():
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(bridge.run())
            except Exception:
                log.exception("Módulo TV: el bridge se detuvo")
            finally:
                try:
                    driver.disconnect()
                except Exception:
                    pass
                try:
                    loop.close()
                except Exception:
                    pass

        self.bridge, self._loop = bridge, loop
        self._thread = threading.Thread(target=_run, name="modulo-tv", daemon=True)
        self._thread.start()

    def activar(self, driver, mock: bool = False) -> None:
        """Pone en marcha un driver: rastreo y conexión sin bloquear."""
        if not mock:
            driver.rastreador = lambda: self.rastrear(driver)
        threading.Thread(
            target=_conectar_de_fondo, args=(driver,),
            name="modulo-tv-conexion", daemon=True,
        ).start()

    def incorporar(self, nombre: str) -> None:
        """Añade en caliente una tele recién guardada en la configuración."""
        tele = next((t for t in listar_teles() if t["nombre"] == nombre), None)
        if tele is None:
            return
        driver = _crear_driver(tele, False)
        self._drivers[nombre] = driver
        principal = nombre_principal()
        if principal in self._drivers:
            self._principal = principal
        self.activar(driver)
        if driver.tipo == "vidaa":
            self.registrar_en_hub(driver)

    # --- teles --------------------------------------------------------------

    def teles(self) -> list[dict]:
        return [{"nombre": n, "driver": getattr(d, "tipo", "vidaa"),
                 "host": getattr(d, "host", "")}
                for n, d in self._drivers.items()]

    @property
    def principal(self) -> str:
        return self._principal

    @property
    def driver(self):
        return self._drivers[self._principal]

    def tipo_de(self, nombre: str) -> str:
        return getattr(self._drivers.get(nombre), "tipo", "vidaa")

    def driver_de(self, nombre: str | None = None):
        return self._drivers.get(nombre or self._principal)

    def _vidaa(self):
        return next(
            (d for d in self._drivers.values()
             if getattr(d, "tipo", "vidaa") == "vidaa"), None,
        )

    def recordar_tele(self, nombre: str, ahora: float | None = None) -> None:
        self._reciente = (nombre, time.monotonic() if ahora is None else ahora)

    def tele_reciente(self, ahora: float | None = None) -> str | None:
        """La tele de la última orden, si fue hace menos de 2 minutos."""
        if self._reciente is None:
            return None
        nombre, cuando = self._reciente
        ahora = time.monotonic() if ahora is None else ahora
        if ahora - cuando > self.SEGUIMIENTO_SEG or nombre not in self._drivers:
            return None
        return nombre

    def olvidar_tele(self) -> None:
        self._reciente = None

    def renombrar(self, actual: str, nuevo: str) -> str:
        ok, msg = renombrar_tele(actual, nuevo)
        if ok:
            nuevo = _norm_nombre_tele(nuevo)
            self._drivers = {(nuevo if n == actual else n): d
                             for n, d in self._drivers.items()}
            if self._principal == actual:
                self._principal = nuevo
            if self._reciente and self._reciente[0] == actual:
                self._reciente = (nuevo, self._reciente[1])
        return msg

    def fijar_principal(self, nombre: str) -> str:
        ok, msg = fijar_principal(nombre)
        if ok:
            self._principal = _norm_nombre_tele(nombre)
        return msg

    def rastrear(self, driver) -> str | None:
        """IP nueva de la tele de este driver; como mucho una vez cada 30 s."""
        nombre = next((n for n, d in self._drivers.items() if d is driver), None)
        ahora = time.monotonic()
        antes = self._ultimo_rastreo.get(id(driver))
        if nombre is None or (antes is not None and ahora - antes < self.PAUSA_RASTREO_SEG):
            return None
        self._ultimo_rastreo[id(driver)] = ahora
        return rastrear_tele(nombre)

    def buscar(self) -> str:
        msg = buscar_teles()
        hosts = {t["nombre"]: t["host"] for t in listar_teles()}
        for nombre, driver in self._drivers.items():
            host = hosts.get(nombre)
            if host and host != driver.host:
                driver.disconnect()
                driver.host = host
        return msg

    # --- configuración en vivo ----------------------------------------------

    def apply_mac(self, mac: str, nombre: str | None = None) -> str:
        """Actualiza MAC en config + driver en vivo. Mensaje hablable."""
        driver = self.driver_de(nombre) if nombre else self._vidaa()
        if getattr(driver, "tipo", None) == "webos":
            norm = WakeOnLan.normalize_mac(mac)
            if not norm:
                return "No reconocí una dirección MAC válida."
            guardar_tele(nombre, mac_address=norm)
            driver.mac = norm
            return f"Guardé la MAC de la tele {nombre}: {norm}."
        ok, msg = save_tv_mac(mac)
        if ok and driver is not None:
            driver.mac = WakeOnLan.normalize_mac(mac) or mac
        return msg

    def apply_host(self, host: str, nombre: str | None = None) -> str:
        """Actualiza host en config + driver en vivo. Mensaje hablable."""
        driver = self.driver_de(nombre) if nombre else self._vidaa()
        if getattr(driver, "tipo", None) == "webos":
            guardar_tele(nombre, host=host.strip())
            ok, msg = True, f"La tele {nombre} queda en {host}."
        else:
            ok, msg = save_tv_host(host)
        if ok and driver is not None:
            driver.host = host.strip()
            # Forzar reconexión en el próximo comando
            try:
                driver.disconnect()
            except Exception:
                pass
        return msg

    def wake_now(self) -> str:
        """Intento de despertar la VIDAA. Mensaje hablable (honesto si no hay WOL)."""
        driver = self._vidaa() or self.driver
        if not getattr(driver, "WOL_ENABLED", False):
            # Sin WOL: solo comprobar si ya responde MQTT
            if driver.ensure(wake=False):
                try:
                    driver.power("on")
                except Exception:
                    pass
                return (
                    "La tele ya tiene red; si no hay imagen, enciéndala con el mando. "
                    "Por red no puedo sacarla del apagado total."
                )
            return (
                "No puedo encender la tele por red en este equipo. "
                "Enciéndala con el mando; apagar y el resto de mandos sí."
            )
        if driver.connect_with_wake():
            return "Tele despertada."
        mac = driver.mac or "(sin MAC)"
        return (
            f"No pude despertar la tele (MAC {mac}). "
            "Enciéndala con el mando."
        )

    def stop(self):
        try:
            if self.bridge is not None:
                self.bridge.stop()
        except Exception:
            pass
        for driver in self._drivers.values():
            try:
                driver.disconnect()
            except Exception:
                pass
        if self._loop and self._loop.is_running():
            try:
                self._loop.call_soon_threadsafe(lambda: None)
            except Exception:
                pass


def _crear_driver(tele: dict, mock: bool):
    if tele["driver"] == "webos":
        from modulos.tv.webos import WebOsDriver
        tele_id = tele.get("id") or tele["nombre"]
        return WebOsDriver(
            tele.get("host") or "mock-tv",
            mac_address=tele.get("mac_address"),
            mock=mock,
            client_key=leer_clave(tele_id),
            al_emparejar=lambda clave: guardar_clave(tele_id, clave),
        )
    return VidaaDriver(
        host=tele.get("host") or "mock-tv",
        mac_address=tele.get("mac_address") or "",
        mock=mock,
    )


def _conectar_de_fondo(driver) -> None:
    try:
        if driver.tipo == "vidaa" and driver.mac and not driver.mock:
            driver.connect_with_wake(wake_retries=2, wake_delay=2.0)
        else:
            driver.connect()
    except Exception as e:
        log.warning("Módulo TV: no se pudo conectar al hardware (%s); se reintentará", e)


def start_embedded(hub_host: str = "127.0.0.1", hub_port: int = HUB_DEFAULT_PORT,
                   token: str | None = None, mock: bool | None = None,
                   registrar_hub: bool = True):
    """Arranca el Módulo TV en segundo plano y devuelve EmbeddedTvBridge o None.

    - Sin ninguna tele configurada (y sin mock forzado) no arranca
      (el Núcleo sigue normal; el TV se puede emparejar después).
    - mock=True fuerza el driver simulado aunque no haya TV.
    - mock=None: usa mock solo si config dice "mock": true.
    """
    cfg = _load_tv_config()
    if mock is None:
        mock = bool(cfg.get("mock"))
    mock = bool(mock)

    teles = listar_teles()
    if mock and not any(t["driver"] == "vidaa" for t in teles):
        teles.insert(0, {"nombre": NOMBRE_TELE_DEFECTO, "driver": "vidaa"})
    if not teles:
        log.info(
            "Módulo TV sin ninguna tele. Se puede conectar diciendo «conecta la tele».")
        return None

    drivers = {t["nombre"]: _crear_driver(t, mock) for t in teles}
    vidaa = next((d for d in drivers.values() if d.tipo == "vidaa"), None)

    puente = EmbeddedTvBridge(drivers=drivers, principal=nombre_principal())
    if registrar_hub:
        puente.hub = (f"ws://{hub_host}:{hub_port}", token)
    # No bloqueamos el arranque del Núcleo si una tele está apagada.
    for driver in drivers.values():
        puente.activar(driver, mock)
    if vidaa is not None:
        puente.registrar_en_hub(vidaa)
    log.info(
        "Módulo TV arrancado en segundo plano → %s",
        ", ".join(f"{t['nombre']} ({t['driver']})" for t in puente.teles()),
    )
    return puente


# ===========================================================================
# CLI: discover / pair / run
# ===========================================================================

def cmd_discover(args):
    """Busca TVs VIDAA y LG en la red local (SSDP + UDP)."""
    from modulos.tv.webos import rastrear_lg
    lg = rastrear_lg(float(args.timeout or 5.0))
    print(f"Teles LG: {len(lg)}")
    for tele in lg:
        print(f"  {tele['host']}  {tele['nombre']}  (id {tele['id']})")
    try:
        from vidaa import discover_all
        from vidaa.discovery import probe_ip
    except ImportError:
        sys.exit("Instala vidaa-control: pip install vidaa-control")

    timeout = float(args.timeout or 5.0)
    interface = args.interface or None
    print(f"Buscando TVs VIDAA en la red (timeout {timeout:.0f}s)…")
    if interface:
        print(f"  Interfaz: {interface}")

    found = {}
    try:
        found = discover_all(timeout=timeout, interface=interface) or {}
    except Exception as e:
        print(f"Discovery falló: {e}")

    # Sonda opcional a una IP concreta
    if args.host:
        print(f"Sondeando {args.host}…")
        try:
            probed = probe_ip(args.host, timeout=min(timeout, 3.0))
            if probed:
                found[probed.ip] = probed
                print(f"  Responde: {probed.ip}")
            else:
                print(f"  Sin respuesta en {args.host}")
        except Exception as e:
            print(f"  Error sondeando: {e}")

    if not found:
        print("\nNo se encontró ningún TV VIDAA.")
        print("Comprueba que:")
        print("  • El televisor está encendido y en la misma red Wi‑Fi/LAN")
        print("  • El firewall no bloquea SSDP/UDP")
        print("  • Prueba: python -m modulos.tv.modulo discover --host IP_CANDIDATA")
        return

    print(f"\nEncontrados: {len(found)}\n")
    rows = sorted(found.items(), key=lambda kv: kv[0])
    for i, (ip, dev) in enumerate(rows, 1):
        name = getattr(dev, "name", None) or "?"
        model = getattr(dev, "model", None) or "?"
        mac = getattr(dev, "mac", None) or "?"
        port = getattr(dev, "port", None) or "?"
        method = getattr(dev, "discovery_method", None) or getattr(dev, "source", None) or "?"
        print(f"  [{i}] {ip}")
        print(f"      nombre : {name}")
        print(f"      modelo : {model}")
        print(f"      MAC    : {mac}")
        print(f"      puerto : {port}")
        print(f"      vía    : {method}")
        print()

    # Atajo: emparejar el primero o el elegido
    if args.pair:
        choice = args.pair
        if choice is True or str(choice).lower() in ("1", "yes", "y", "true"):
            idx = 1
        else:
            try:
                idx = int(choice)
            except ValueError:
                idx = 1
        if idx < 1 or idx > len(rows):
            print(f"Índice {idx} fuera de rango.")
            return
        ip, dev = rows[idx - 1]
        mac_dev = getattr(dev, "mac", None) or ""
        print(f"Emparejando con {ip} …")
        from types import SimpleNamespace
        cmd_pair(SimpleNamespace(host=ip, mac=mac_dev, pin=None, force=False))


def _mac_por_arp(host: str) -> str:
    """MAC de la tabla ARP del sistema (la de la interfaz con la que se habló)."""
    try:
        salida = subprocess.run(
            ["arp", "-a", host], capture_output=True, text=True,
            errors="ignore", timeout=5,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    m = re.search(r"(?:[0-9a-fA-F]{2}[-:]){5}[0-9a-fA-F]{2}", salida)
    return (WakeOnLan.normalize_mac(m.group(0)) or "") if m else ""


def _emparejar_lg(args):
    """Empareja una LG webOS: se acepta el aviso en la pantalla de la tele."""
    from modulos.tv.webos import WebOsDriver, rastrear_lg

    candidatas = rastrear_lg()
    host = args.host
    if not host:
        if not candidatas:
            sys.exit("No encontré ninguna LG. Enciéndala o indique --host IP.")
        if len(candidatas) > 1:
            lista = "\n".join(f"  {c['host']}  {c['nombre']}" for c in candidatas)
            sys.exit(f"Hay varias LG; indique --host:\n{lista}")
        host = candidatas[0]["host"]
    tele_id = next((c["id"] for c in candidatas if c["host"] == host), "")

    teles = listar_teles()
    misma = next(
        (t for t in teles if t["driver"] == "webos"
         and (t.get("id") == tele_id if tele_id else t.get("host") == host)), None,
    )
    nombre = (_norm_nombre_tele(args.nombre)
              or (misma["nombre"] if misma else "lg"))
    if any(t["nombre"] == nombre and t != misma for t in teles):
        sys.exit(f"Ya hay otra tele llamada {nombre}; elija otro --nombre.")

    driver = WebOsDriver(
        host, client_key=leer_clave(tele_id or (misma or {}).get("id") or ""))
    print(f"Conectando a {host}… Acepte el aviso en la pantalla de la tele.")
    if not driver.connect(timeout=135):
        sys.exit("No se pudo emparejar (¿encendida?, ¿aceptó el aviso?).")
    mac = _mac_por_arp(host) or driver.mac_de_la_tele()
    tele_id = tele_id or mac or host
    if misma and misma["nombre"] != nombre:
        renombrar_tele(misma["nombre"], nombre)
    guardar_clave(tele_id, driver.client_key)
    guardar_tele(nombre, driver="webos", host=host, mac_address=mac, id=tele_id)
    driver.disconnect()
    print(f"Emparejada como «{nombre}» en {host} (MAC {mac or 'desconocida'}).")


def cmd_pair(args):
    """Empareja con el TV (PIN en pantalla).

    Uso:
      python -m modulos.tv.modulo pair --host 192.168.1.62
      python -m modulos.tv.modulo pair --host 192.168.1.62 --pin 1145
      python -m modulos.tv.modulo pair --host 192.168.1.62 --force
      python -m modulos.tv.modulo pair --driver webos --nombre cuarto
    """
    if getattr(args, "driver", "vidaa") == "webos":
        _emparejar_lg(args)
        return
    nombre = _norm_nombre_tele(getattr(args, "nombre", "") or "")
    if nombre and any(t["nombre"] == nombre and t["driver"] != "vidaa"
                      for t in listar_teles()):
        sys.exit(f"Ya hay otra tele llamada {nombre}; elija otro --nombre.")
    host = args.host
    mac = getattr(args, "mac", "") or ""
    pin_arg = (getattr(args, "pin", None) or "").strip()
    force = bool(getattr(args, "force", False))
    if not host:
        sys.exit("Indica --host IP_DEL_TV")
    try:
        from vidaa import VidaaTV
    except ImportError:
        sys.exit("Instala vidaa-control: pip install vidaa-control")

    print(f"Conectando a {host}…")
    tv = VidaaTV(host=host, mac_address=mac or None, use_dynamic_auth=True)

    if force:
        try:
            tv.clear_saved_token()
            print("Token anterior borrado (--force).")
        except Exception as e:
            print(f"No pude borrar token: {e}")

    # 1) Si ya hay sesión y no forzamos, úsala
    if not force and not pin_arg:
        try:
            if tv.connect(auto_auth=True):
                print("Ya había sesión válida (token guardado).")
                cfg = _load_tv_config()
                cfg["host"] = host
                if mac:
                    cfg["mac_address"] = mac
                cfg["driver"] = "vidaa"
                if nombre:
                    cfg["nombre"] = nombre
                _save_tv_config(cfg)
                print(f"Config guardada en {TV_CONFIG_PATH}")
                try:
                    tv.disconnect()
                except Exception:
                    pass
                return
        except Exception as e:
            print(f"Sesión previa no válida ({e}); vamos a emparejar.")

    # 2) Conexión base sin auto-auth para poder emparejar
    try:
        tv.connect(auto_auth=False)
    except Exception as e:
        print(f"Aviso connect(auto_auth=False): {e}")

    print("Iniciando emparejamiento… Mira la tele: debería aparecer un PIN.")
    if not tv.start_pairing():
        # Algunas firmwares muestran PIN igual; seguimos si el usuario ya tiene el código
        print("start_pairing() devolvió False; si ves el PIN en la tele, introdúcelo igual.")

    pin = pin_arg
    if not pin:
        try:
            pin = input("PIN que muestra la tele: ").strip()
        except EOFError:
            sys.exit(
                "No hay terminal interactiva para pedir el PIN.\n"
                "Vuelve a ejecutar con:  python -m modulos.tv.modulo pair --host "
                f"{host} --pin TU_PIN"
            )
    if not pin:
        sys.exit("PIN vacío.")

    print(f"Enviando PIN ({pin})…")
    if not tv.authenticate(pin):
        sys.exit("PIN incorrecto o timeout. Genera uno nuevo en la tele y reintenta.")

    print("Emparejado correctamente.")
    cfg = _load_tv_config()
    cfg["host"] = host
    if mac:
        norm = WakeOnLan.normalize_mac(mac)
        cfg["mac_address"] = norm or mac
        print(f"MAC para WOL: {cfg['mac_address']}")
    elif not cfg.get("mac_address"):
        print(
            "Aviso: no hay MAC guardada. Para poder encender la tele en standby profundo:\n"
            "  python -m modulos.tv.modulo set-mac AA:BB:CC:DD:EE:FF\n"
            "  (la encuentras en Ajustes → Red → Información de red del TV)"
        )
    cfg["driver"] = "vidaa"
    if nombre:
        cfg["nombre"] = nombre
    cfg.pop("mock", None)
    _save_tv_config(cfg)
    print(f"Config guardada en {TV_CONFIG_PATH}")
    try:
        tv.disconnect()
    except Exception:
        pass


def cmd_run(args):
    cfg = _load_tv_config()
    host = args.host or cfg.get("host")
    mac = args.mac or cfg.get("mac_address") or ""
    mock = bool(args.mock)

    if not host and not mock:
        sys.exit(
            "No hay host del TV configurado.\n"
            "  python -m modulos.tv.modulo pair --host IP\n"
            "  o bien: python -m modulos.tv.modulo --host IP\n"
            "  o modo prueba: python -m modulos.tv.modulo --mock"
        )

    if host and not mock:
        cfg["host"] = host
        if mac:
            norm = WakeOnLan.normalize_mac(mac)
            cfg["mac_address"] = norm or mac
        cfg["driver"] = "vidaa"
        _save_tv_config(cfg)

    hub_host = args.hub_host or "127.0.0.1"
    hub_port = args.hub_port or HUB_DEFAULT_PORT
    hub_url = f"ws://{hub_host}:{hub_port}"

    token = args.token or _hub_token()
    driver = VidaaDriver(host=host or "mock-tv", mac_address=mac, mock=mock)
    # Arranque: intentar con WOL si está apagada (no bloquea el Hub si falla)
    if not mock:
        if not driver.connect_with_wake():
            log.warning(
                "No hay sesión con el TV. Puedes emparejar o guardar MAC:\n"
                "  python -m modulos.tv.modulo pair --host %s --mac AA:BB:…\n"
                "  python -m modulos.tv.modulo set-mac AA:BB:CC:DD:EE:FF\n"
                "  python -m modulos.tv.modulo wake",
                host,
            )

    bridge = TvBridge(hub_url=hub_url, token=token, driver=driver,
                      module_id=cfg.get("module_id"))

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def _shutdown(*_):
        log.info("Deteniendo bridge…")
        bridge.stop()
        driver.disconnect()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _shutdown)
        except NotImplementedError:
            signal.signal(sig, lambda *_: _shutdown())

    try:
        loop.run_until_complete(bridge.run())
    finally:
        driver.disconnect()
        loop.close()


def cmd_set_mac(args):
    """Guarda o muestra la MAC del TV para Wake-on-LAN."""
    cfg = _load_tv_config()
    if not args.mac:
        current = cfg.get("mac_address") or "(ninguna)"
        host = cfg.get("host") or "(sin host)"
        print(f"MAC actual: {current}")
        print(f"Host TV:    {host}")
        print("Uso: python -m modulos.tv.modulo set-mac AA:BB:CC:DD:EE:FF")
        return
    norm = WakeOnLan.normalize_mac(args.mac)
    if not norm:
        sys.exit(f"MAC inválida: {args.mac!r}. Formato: AA:BB:CC:DD:EE:FF")
    cfg["mac_address"] = norm
    _save_tv_config(cfg)
    print(f"MAC guardada: {norm}")
    print(f"  → {TV_CONFIG_PATH}")


def cmd_wake(args):
    """Envía magic packet WOL (y opcionalmente espera a que responda el MQTT)."""
    cfg = _load_tv_config()
    mac = args.mac or cfg.get("mac_address") or ""
    host = args.host or cfg.get("host") or ""
    if not mac or not WakeOnLan.parse_mac(mac):
        sys.exit(
            "No hay MAC válida.\n"
            "  python -m modulos.tv.modulo set-mac AA:BB:CC:DD:EE:FF\n"
            "  o: python -m modulos.tv.modulo wake --mac AA:BB:CC:DD:EE:FF"
        )
    norm = WakeOnLan.normalize_mac(mac) or mac
    print(f"Enviando WOL a {norm}" + (f" (subred de {host})" if host else "") + "…")
    ok = WakeOnLan.send_to_subnet(norm, host) if host else WakeOnLan.send(norm)
    if not ok:
        sys.exit("No se pudo enviar el magic packet.")
    print("Magic packet enviado.")

    if args.wait and host:
        print(f"Esperando respuesta MQTT en {host}…")
        driver = VidaaDriver(host=host, mac_address=norm, mock=False)
        if driver.connect_with_wake(wake_retries=args.retries, wake_delay=args.delay):
            print("TV despierta y conectada.")
            try:
                driver.disconnect()
            except Exception:
                pass
        else:
            sys.exit(
                "La tele no respondió tras WOL.\n"
                "Revisa: WOL/Network Standby activo, Ethernet preferible, MAC correcta."
            )



def cmd_action(args):
    """Prueba una acción puntual contra el TV (sin hub)."""
    cfg = _load_tv_config()
    host = args.host or cfg.get("host")
    mac = args.mac or cfg.get("mac_address") or ""
    if not host:
        sys.exit("Indica --host IP o empareja antes (pair --host IP)")
    driver = VidaaDriver(host=host, mac_address=mac, mock=False)
    print(f"Conectando a {host}…")
    if not driver.connect():
        sys.exit("No se pudo conectar al TV (¿encendida? ¿token/pair?).")
    action = (args.action or "").lower()
    try:
        if action == "volume":
            level = args.value
            if level is None:
                sys.exit("Uso: … volume --value 12")
            msg = driver.volume({"level": int(level)})
        elif action in ("volume-up", "vol-up"):
            msg = driver.volume({"direction": "up", "steps": 1})
        elif action in ("volume-down", "vol-down"):
            msg = driver.volume({"direction": "down", "steps": 1})
        elif action in ("open", "app"):
            app = args.value or "netflix"
            msg = driver.open_app(str(app))
        elif action in ("status", "ping"):
            msg = driver.status() if hasattr(driver, "status") else "conectado"
        else:
            sys.exit(f"Acción desconocida: {action}. Usa volume|volume-up|open|status")
        print(msg)
    finally:
        try:
            driver.disconnect()
        except Exception:
            pass


def main(argv=None):
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [TV] %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    parser = argparse.ArgumentParser(description="Módulo TV Bridge (VIDAA)")
    sub = parser.add_subparsers(dest="cmd")

    p_disc = sub.add_parser("discover", help="Buscar TVs en la red local")
    p_disc.add_argument("--timeout", type=float, default=5.0, help="Segundos de escaneo")
    p_disc.add_argument("--interface", default="", help="IP de la interfaz a usar")
    p_disc.add_argument("--host", default="", help="Sondear una IP concreta además del escaneo")
    p_disc.add_argument(
        "--pair", nargs="?", const=True, default=False,
        help="Emparejar tras descubrir (opcional: índice, ej. --pair 1)",
    )
    p_disc.set_defaults(func=cmd_discover)

    p_pair = sub.add_parser("pair", help="Emparejar con el TV (PIN o aviso en pantalla)")
    p_pair.add_argument("--driver", choices=("vidaa", "webos"), default="vidaa",
                        help="vidaa (por defecto) o webos (LG)")
    p_pair.add_argument("--nombre", default="", help="Nombre con el que se llamará a la tele")
    p_pair.add_argument("--host", default="", help="IP del televisor (LG: opcional)")
    p_pair.add_argument("--mac", default="", help="MAC (para Wake-on-LAN)")
    p_pair.add_argument("--pin", default="", help="PIN de 4 dígitos (si no, se pide por teclado)")
    p_pair.add_argument("--force", action="store_true", help="Borrar token y forzar nuevo emparejamiento")
    p_pair.set_defaults(func=cmd_pair)

    p_mac = sub.add_parser("set-mac", help="Guardar/mostrar MAC del TV para WOL")
    p_mac.add_argument("mac", nargs="?", default="", help="MAC AA:BB:CC:DD:EE:FF")
    p_mac.set_defaults(func=cmd_set_mac)

    p_wake = sub.add_parser("wake", help="Enviar Wake-on-LAN al TV")
    p_wake.add_argument("--mac", default="", help="MAC (si no, la de config)")
    p_wake.add_argument("--host", default="", help="IP del TV (para broadcast de subred)")
    p_wake.add_argument("--wait", action="store_true", help="Esperar a que MQTT responda")
    p_wake.add_argument("--retries", type=int, default=3, help="Reintentos de conexión tras WOL")
    p_wake.add_argument("--delay", type=float, default=2.5, help="Segundos entre reintentos")
    p_wake.set_defaults(func=cmd_wake)

    # run es el default
    parser.add_argument("--host", default="", help="IP del TV")
    parser.add_argument("--mac", default="", help="MAC del TV")
    parser.add_argument("--hub-host", default="127.0.0.1", help="Host del ModuloHub")
    parser.add_argument("--hub-port", type=int, default=HUB_DEFAULT_PORT)
    parser.add_argument("--token", default="", help="Token del Hub (si no, lee config/)")
    parser.add_argument("--mock", action="store_true", help="Simular TV (sin hardware)")
    parser.set_defaults(func=cmd_run)

    p_act = sub.add_parser(
        "do",
        help="Probar una acción puntual (volume, open, status) sin el hub",
    )
    p_act.add_argument(
        "action",
        help="volume | volume-up | volume-down | open | status",
    )
    p_act.add_argument(
        "value",
        nargs="?",
        default=None,
        help="Nivel de volumen o nombre de app (netflix, …)",
    )
    p_act.add_argument("--host", default="", help="IP del TV")
    p_act.add_argument("--mac", default="", help="MAC del TV")

    args = parser.parse_args(argv)
    if args.cmd == "discover":
        cmd_discover(args)
    elif args.cmd == "pair":
        cmd_pair(args)
    elif args.cmd == "set-mac":
        cmd_set_mac(args)
    elif args.cmd == "wake":
        cmd_wake(args)
    elif args.cmd == "do":
        cmd_action(args)
    else:
        cmd_run(args)



def pair_tv(host: str | None = None) -> bool:
    """Empareja con el TV (PIN en pantalla). Necesario si MQTT devuelve code 5."""
    cfg = _load_tv_config()
    host = host or cfg.get("host") or "192.168.1.62"
    mac = WakeOnLan.normalize_mac(cfg.get("mac_address") or "") or None
    try:
        from vidaa import VidaaTV
    except ImportError:
        log.error("pip install vidaa-control")
        return False
    kwargs = {"host": host, "mac_address": mac, "use_dynamic_auth": True}
    try:
        import inspect
        sig = inspect.signature(VidaaTV.__init__)
        if "auto_detect_protocol" in sig.parameters:
            kwargs["auto_detect_protocol"] = False
    except Exception:
        pass
    print(f"Emparejando con {host} (mac={mac or 'auto'})…")
    print("Mira la tele: debe aparecer un código PIN. Si la lib lo pide en consola, introdúcelo.")
    tv = VidaaTV(**kwargs)
    # Algunas versiones exponen pair(); otras conectan y disparan pairing
    if hasattr(tv, "pair"):
        ok = bool(tv.pair())
    else:
        ok = bool(tv.connect(timeout=60))
    print("OK" if ok else "Falló el emparejamiento")
    return ok


if __name__ == "__main__":
    main()
