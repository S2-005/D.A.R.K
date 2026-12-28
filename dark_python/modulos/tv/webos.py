"""
Driver LG webOS: la misma interfaz que `VidaaDriver`, sobre `aiowebostv`.

`aiowebostv` es asíncrona y el resto del módulo TV es síncrono: el driver lleva
su propio bucle asyncio en un hilo daemon y cada llamada tiene su timeout. La
librería se importa solo al conectar, así que sin ella el Núcleo arranca igual.
"""
from __future__ import annotations

import asyncio
import logging
import re
import select
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from urllib.parse import unquote

log = logging.getLogger("modulo_tv")

SERVICIO_LG = "urn:lge-com:service:webos-second-screen:1"

BOTONES = {
    "KEY_UP": "UP",
    "KEY_DOWN": "DOWN",
    "KEY_LEFT": "LEFT",
    "KEY_RIGHT": "RIGHT",
    "KEY_OK": "ENTER",
    "KEY_BACK": "BACK",
    "KEY_HOME": "HOME",
    "KEY_MENU": "MENU",
    "KEY_EXIT": "EXIT",
}

# Nombre hablado (o alias del módulo) → títulos que puede tener en la LG
_TITULOS_APP = {
    "yt": ("youtube",),
    "prime": ("prime video", "amazon prime video"),
    "amazon": ("prime video", "amazon prime video"),
    "amazon prime": ("prime video", "amazon prime video"),
    "disney": ("disney+",),
    "disney plus": ("disney+",),
    "hbo": ("hbo max", "max"),
    "hbo max": ("hbo max", "max"),
    "browser": ("web browser", "navegador web", "navegador"),
    "navegador": ("web browser", "navegador web", "navegador"),
    "appletv": ("apple tv",),
}


def _solo_letras(texto: str) -> str:
    return re.sub(r"[^a-z0-9áéíóúñ]", "", (texto or "").lower())


def _elegir_app(apps: list, nombre: str) -> str | None:
    """Id de la app instalada cuyo título casa con el nombre pedido."""
    pedido = (nombre or "").strip().lower()
    candidatos = [_solo_letras(c) for c in (pedido, *_TITULOS_APP.get(pedido, ()))]
    titulos = [(_solo_letras(a.get("title") or ""), a.get("id")) for a in apps or []]
    for candidato in candidatos:
        for titulo, app_id in titulos:
            if candidato and titulo == candidato:
                return app_id
    for candidato in candidatos:
        for titulo, app_id in titulos:
            if len(candidato) >= 4 and candidato in titulo:
                return app_id
    return None


class WebOsDriver:
    """LG webOS. Si falta la librería o la tele no responde, lo dice sin excepción."""

    tipo = "webos"
    VOLUME_STEP = 3
    CONNECT_TIMEOUT = 6.0
    ORDEN_TIMEOUT = 6.0
    WAKE_RETRIES = 2
    WAKE_DELAY_SEC = 3.0

    def __init__(self, host: str, mac_address: str | None = None, mock: bool = False,
                 client_key: str | None = None, al_emparejar=None, cliente_factory=None):
        self.host = host
        self.mac = mac_address or ""
        self.mock = mock
        self.client_key = client_key
        self.al_emparejar = al_emparejar
        # fn() -> IP nueva | None; la pone el puente para rastrear la tele
        self.rastreador = None
        self._cliente_factory = cliente_factory
        self._cliente = None
        self._connected = False
        self._loop = None
        self._lock = threading.RLock()

    # --- bucle y conexión ---------------------------------------------------

    def _correr(self, coro, timeout: float):
        with self._lock:
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                threading.Thread(
                    target=self._loop.run_forever, name="modulo-tv-lg", daemon=True,
                ).start()
        futuro = asyncio.run_coroutine_threadsafe(coro, self._loop)
        try:
            return futuro.result(timeout)
        except BaseException:
            futuro.cancel()
            raise

    def _fabrica(self):
        if self._cliente_factory is not None:
            return self._cliente_factory
        try:
            from aiowebostv import WebOsClient
        except ImportError:
            log.error("Esta instalación no incluye el componente para teles LG.")
            return None
        return WebOsClient

    def disponible(self) -> bool:
        return self.mock or self._fabrica() is not None

    @staticmethod
    async def _soltar(cliente):
        for nombre in ("disconnect", "close_client_session"):
            metodo = getattr(cliente, nombre, None)
            if metodo is not None:
                try:
                    await metodo()
                except Exception:
                    pass

    def _conectar(self, timeout: float) -> bool:
        if self.mock:
            self._connected = True
            return True
        fabrica = self._fabrica()
        if fabrica is None:
            return False
        self.disconnect()

        async def _abrir():
            # El cliente se crea dentro del bucle: la librería lo exige
            cliente = fabrica(self.host, client_key=self.client_key)
            try:
                if not await asyncio.wait_for(cliente.connect(), timeout):
                    raise ConnectionError("conexión cancelada")
            except BaseException:
                await self._soltar(cliente)
                raise
            return cliente

        try:
            self._cliente = self._correr(_abrir(), timeout + 2.0)
        except Exception as e:
            log.warning("LG %s no responde: %s", self.host, type(e).__name__)
            return False
        self._connected = True
        clave = getattr(self._cliente, "client_key", None)
        if clave and clave != self.client_key:
            self.client_key = clave
            if self.al_emparejar is not None:
                try:
                    self.al_emparejar(clave)
                except Exception as e:
                    log.warning("No pude guardar la clave de la LG: %s", e)
        return True

    def connect(self, timeout: float | None = None) -> bool:
        """Conecta; si la IP guardada no responde, rastrea y reintenta una vez."""
        timeout = timeout or self.CONNECT_TIMEOUT
        with self._lock:
            if self._conectar(timeout):
                return True
            if self.mock or self.rastreador is None or self._fabrica() is None:
                return False
            try:
                nuevo = self.rastreador()
            except Exception as e:
                log.debug("rastreo LG: %s", e)
                return False
            if not nuevo or nuevo == self.host:
                return False
            self.host = nuevo
            return self._conectar(timeout)

    def connect_with_wake(self, wake_retries: int | None = None,
                          wake_delay: float | None = None) -> bool:
        if self.connect():
            return True
        # Aquí dentro para no crear un ciclo con modulo.py
        from modulos.tv.modulo import WakeOnLan
        if not WakeOnLan.parse_mac(self.mac):
            return False
        retries = self.WAKE_RETRIES if wake_retries is None else wake_retries
        delay = self.WAKE_DELAY_SEC if wake_delay is None else wake_delay
        for _ in range(retries):
            WakeOnLan.send_to_subnet(self.mac, self.host)
            time.sleep(delay)
            if self._conectar(3.0):
                return True
        return False

    def disconnect(self):
        cliente, self._cliente = self._cliente, None
        self._connected = False
        if cliente is not None:
            try:
                self._correr(self._soltar(cliente), 3.0)
            except Exception:
                pass

    def ensure(self, wake: bool = False) -> bool:
        if self._connected:
            if self.mock:
                return True
            viva = getattr(self._cliente, "is_connected", None)
            if self._cliente is not None and (viva is None or viva()):
                return True
            self._connected = False
        return self.connect_with_wake() if wake else self.connect()

    def _orden(self, accion) -> str:
        """Asegura la sesión y corre `accion(cliente)`, que devuelve lo hablable."""
        if not self.ensure():
            return self._fail("sin conexión a la tele LG")
        if self.mock:
            return "[mock] LG"
        try:
            return self._correr(accion(self._cliente), self.ORDEN_TIMEOUT)
        except Exception as e:
            self.disconnect()
            return self._fail(str(e) or "la tele LG no respondió")

    @staticmethod
    def _fail(msg: str) -> str:
        return f"Error: {msg}"

    def mac_de_la_tele(self) -> str:
        """MAC que informó la tele al conectar, si informó alguna."""
        macs = getattr(self._cliente, "mac_addresses", None) or {}
        return macs.get("wired") or macs.get("wifi") or ""

    # --- acciones -----------------------------------------------------------

    def power(self, state: str = "toggle") -> str:
        state = (state or "toggle").lower()
        if state not in ("on", "encender", "enciende", "off", "apagar", "apaga"):
            state = "off" if self.ensure() else "on"
        if state in ("on", "encender", "enciende"):
            if self.ensure():
                # Conectada pero quizá en reposo: el paquete mágico enciende la pantalla
                from modulos.tv.modulo import WakeOnLan
                if not self.mock and WakeOnLan.parse_mac(self.mac):
                    WakeOnLan.send_to_subnet(self.mac, self.host)
                return "Listo."
            if not self.mac:
                return self._fail(
                    "la tele LG no responde y no tengo su MAC para encenderla."
                )
            if self.connect_with_wake():
                return "Listo."
            return self._fail(
                "envié la señal de encendido, pero la tele LG no despertó. "
                "Revise que tenga activado el encendido por red."
            )

        async def _apagar(c):
            await c.power_off()
            return "Listo."

        return self._orden(_apagar)

    def volume(self, params: dict) -> str:
        direccion = (params.get("direction") or params.get("state") or "").lower()
        nivel = params.get("level")
        pasos = max(1, int(params.get("steps") or 1))

        async def _volumen(c):
            if nivel is not None:
                destino = max(0, min(100, int(nivel)))
                await c.set_volume(destino)
                return f"Volumen en {destino}."
            if direccion in ("mute", "silencio", "mute_toggle"):
                await c.set_mute(not await c.get_muted())
                return "Silencio conmutado."
            actual = await c.get_volume()
            sube = direccion in ("up", "sube", "+", "mas", "más")
            if sube or direccion in ("down", "baja", "-", "menos"):
                if actual is None or actual < 0:
                    # Sonido externo (ARC): la tele no da nivel, solo pasos
                    for _ in range(pasos):
                        await (c.volume_up() if sube else c.volume_down())
                    return "Hecho."
                salto = self.VOLUME_STEP * pasos
                destino = max(0, min(100, actual + (salto if sube else -salto)))
                await c.set_volume(destino)
                return f"Volumen en {destino}."
            if actual is None:
                return "No pude leer el volumen."
            return f"El volumen está en {actual}."

        return self._orden(_volumen)

    def open_app(self, app: str) -> str:
        async def _abrir(c):
            app_id = _elegir_app(await c.get_apps(), app)
            if not app_id:
                return f"No pude abrir {app}."
            await c.launch_app(app_id)
            return f"Abriendo {app}."

        return self._orden(_abrir)

    def source(self, source: str) -> str:
        pedido = _solo_letras(source)

        async def _fuente(c):
            if pedido == "tv":
                await c.launch_app("com.webos.app.livetv")
                return "Fuente tv."
            for entrada in await c.get_inputs() or []:
                if _solo_letras(entrada.get("id") or "") == pedido:
                    await c.set_input(entrada["id"])
                    return f"Fuente {source}."
            return f"No pude cambiar a {source}."

        return self._orden(_fuente)

    def media_control(self, action: str) -> str:
        action = (action or "").lower().strip()
        if action in ("pausar", "en_pausa"):
            action = "pause"
        if action in ("despausa", "reanuda", "reanudar", "continuar", "continue",
                      "sigue", "seguir", "resume", "unpause", "play_pause"):
            action = "play"
        metodo, frase = {
            "play": ("play", "Reproduciendo."),
            "pause": ("pause", "En pausa."),
            "stop": ("stop", "Detenido."),
            "next": ("fast_forward", "Hecho."),
            "ff": ("fast_forward", "Hecho."),
            "prev": ("rewind", "Hecho."),
            "rew": ("rewind", "Hecho."),
        }.get(action, (None, None))
        if metodo is None:
            return f"No reconozco esa acción de reproducción: {action}."

        async def _media(c):
            await getattr(c, metodo)()
            return frase

        return self._orden(_media)

    def channel(self, params: dict) -> str:
        direccion = (params.get("direction") or "").lower()
        numero = str(params.get("number") or params.get("channel") or "").strip()

        async def _canal(c):
            if direccion in ("up", "siguiente", "+"):
                await c.channel_up()
            elif direccion in ("down", "anterior", "-"):
                await c.channel_down()
            elif numero.isdigit():
                for cifra in numero:
                    await c.button(cifra)
                    await asyncio.sleep(0.15)
            else:
                return "Indica el número de canal o up/down."
            return "Listo."

        return self._orden(_canal)

    def status(self, what: str = "") -> str:
        async def _estado(c):
            partes = ["encendida"]
            vol = await c.get_volume()
            if vol is not None:
                partes.append(f"volumen {vol}")
            actual = await c.get_current_app()
            titulo = next(
                (a.get("title") for a in await c.get_apps() or []
                 if a.get("id") == actual), None,
            )
            if titulo:
                partes.append(f"en {titulo}")
            return "La tele LG está " + ", ".join(partes) + "."

        return self._orden(_estado)

    def send_key(self, key: str) -> str:
        boton = BOTONES.get((key or "").upper())
        if boton is None and re.fullmatch(r"KEY_\d", key or ""):
            boton = key[-1]
        if boton is None:
            return f"No pude enviar la tecla {key}."

        async def _tecla(c):
            await c.button(boton)
            return "Listo."

        return self._orden(_tecla)

    def pulsar(self, tecla: str) -> bool:
        """True solo si la tele aceptó la tecla."""
        boton = BOTONES.get((tecla or "").upper())
        if boton is None or not self.ensure():
            return False
        if self.mock:
            return True
        try:
            self._correr(self._cliente.button(boton), self.ORDEN_TIMEOUT)
            return True
        except Exception as e:
            log.warning("LG tecla %s: %s", tecla, e)
            self.disconnect()
            return False


# ===========================================================================
# Rastreo (SSDP)
# ===========================================================================

def parsear_ssdp(datos: bytes, ip: str) -> dict | None:
    """Respuesta SSDP de una LG → {"host", "id", "nombre"}; None si no lo es."""
    cabeceras = {}
    for linea in datos.decode("utf-8", errors="ignore").splitlines()[1:]:
        clave, sep, valor = linea.partition(":")
        if sep:
            cabeceras[clave.strip().lower()] = valor.strip()
    usn = cabeceras.get("usn", "")
    if SERVICIO_LG not in f"{cabeceras.get('st', '')} {usn}":
        return None
    m = re.match(r"uuid:([^:]+)", usn)
    if not m:
        return None
    return {
        "host": ip,
        "id": m.group(1),
        "nombre": unquote(cabeceras.get("dlnadevicename.lge.com", "")) or "LG",
    }


DESTINO_SSDP = ("239.255.255.250", 1900)
RAFAGAS_SSDP = 4
PUERTOS_LG = (3000, 3001)


def _norm_mac(mac: str) -> str:
    solo = re.sub(r"[^0-9a-f]", "", (mac or "").lower())
    return ":".join(solo[i:i + 2] for i in range(0, 12, 2)) if len(solo) == 12 else ""


def _ips_locales() -> list[str]:
    """IPv4 de este equipo en todas las interfaces, sin loopback."""
    try:
        return sorted({
            info[4][0]
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
            if not info[4][0].startswith("127.")
        })
    except OSError:
        return []


def rastrear_lg(timeout: float = 4.0) -> list[dict]:
    """Busca teles LG por SSDP en todas las interfaces no loopback.

    Una LG contesta a veces sí y a veces no a la misma consulta, así que se
    mandan varias ráfagas repartidas por el tiempo, dejando margen al MX.
    """
    consulta = (
        "M-SEARCH * HTTP/1.1\r\n"
        f"HOST: {DESTINO_SSDP[0]}:{DESTINO_SSDP[1]}\r\n"
        'MAN: "ssdp:discover"\r\n'
        "MX: 1\r\n"
        f"ST: {SERVICIO_LG}\r\n\r\n"
    ).encode("ascii")

    sockets = []
    halladas: dict[str, dict] = {}
    try:
        for ip in _ips_locales():
            s = None
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.bind((ip, 0))
                try:
                    s.setsockopt(
                        socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
                except OSError:
                    pass
                sockets.append(s)
            except OSError as e:
                log.debug("SSDP en %s: %s", ip, e)
                if s is not None:
                    s.close()
        inicio = time.monotonic()
        fin = inicio + timeout
        enviadas = 0
        while sockets and time.monotonic() < fin:
            ahora = time.monotonic()
            while enviadas < RAFAGAS_SSDP and ahora >= inicio + enviadas * timeout / RAFAGAS_SSDP:
                for s in sockets:
                    try:
                        s.sendto(consulta, DESTINO_SSDP)
                    except OSError:
                        pass
                enviadas += 1
            proxima = (inicio + enviadas * timeout / RAFAGAS_SSDP
                       if enviadas < RAFAGAS_SSDP else fin)
            listos, _, _ = select.select(
                sockets, [], [], max(0.0, min(fin, proxima) - time.monotonic()))
            for s in listos:
                try:
                    datos, (ip, _puerto) = s.recvfrom(4096)
                except OSError:
                    continue
                tele = parsear_ssdp(datos, ip)
                if tele:
                    halladas[tele["id"]] = tele
    finally:
        for s in sockets:
            s.close()
    return list(halladas.values())


# --- Segunda vía: puertos de webOS (cuando SSDP calla) ----------------------

def _vecinos_arp() -> dict[str, str]:
    """IP → MAC de los vecinos que conoce el sistema."""
    try:
        salida = subprocess.run(
            ["arp", "-a"], capture_output=True, text=True, errors="ignore", timeout=5,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    vecinos = {}
    for ip, mac in re.findall(
            r"(\d+\.\d+\.\d+\.\d+)\s+((?:[0-9a-fA-F]{2}[-:]){5}[0-9a-fA-F]{2})", salida):
        norm = _norm_mac(mac)
        primero = int(ip.split(".")[0])
        if norm and norm != "ff:ff:ff:ff:ff:ff" and not 224 <= primero <= 255:
            vecinos[ip] = norm
    return vecinos


def _puerto_abierto(host: str, puerto: int, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, puerto), timeout=timeout):
            return True
    except OSError:
        return False


def lg_en_puertos(host: str, timeout: float = 0.4) -> bool:
    """True si el equipo tiene abierto el puerto de control de webOS (3000 o 3001)."""
    return any(_puerto_abierto(host, p, timeout) for p in PUERTOS_LG)


def _es_privada(ip: str) -> bool:
    a, b = (int(x) for x in ip.split(".")[:2])
    return a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)


def barrer_lg(timeout: float = 6.0, completo: bool = True) -> list[dict]:
    """Teles con el puerto de webOS abierto: vecinos ARP y, si no basta, el /24."""
    propias = set(_ips_locales())
    vecinos = _vecinos_arp()

    def _buscar(hosts: list[str]) -> list[str]:
        if not hosts:
            return []
        with ThreadPoolExecutor(max_workers=min(64, len(hosts))) as pool:
            hecho = pool.map(lambda h: (h, lg_en_puertos(h)), hosts, timeout=timeout)
            try:
                return [h for h, abierto in hecho if abierto]
            except TimeoutError:
                return []

    hosts = _buscar([ip for ip in vecinos if ip not in propias])
    if not hosts and completo:
        vistos = set(propias)
        for ip in sorted(propias):
            if not _es_privada(ip):
                continue
            red = ip.rsplit(".", 1)[0]
            hosts += _buscar([f"{red}.{n}" for n in range(1, 255)
                              if f"{red}.{n}" not in vistos])
            vistos.update(f"{red}.{n}" for n in range(1, 255))
    return [{"host": h, "id": vecinos.get(h) or h, "mac": vecinos.get(h, ""),
             "nombre": "LG"} for h in hosts]


def buscar_lg(timeout: float = 4.0, completo: bool = True) -> list[dict]:
    """Teles LG: SSDP primero y, si calla, el barrido de puertos. Con `mac` si se sabe."""
    halladas = rastrear_lg(timeout) or barrer_lg(max(timeout * 2, 6.0), completo)
    vecinos = _vecinos_arp() if any(not t.get("mac") for t in halladas) else {}
    return [{**t, "mac": t.get("mac") or vecinos.get(t["host"], "")} for t in halladas]
