"""Segunda tele LG webOS: driver, configuración, elección por nombre y mando.

Todo con dobles: ninguna orden sale hacia una tele real.
"""
from __future__ import annotations

import json
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DARK_PYTHON = ROOT / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

import modulos.tv.modulo as mtv  # noqa: E402
import modulos.tv.rutas as rutas  # noqa: E402
import modulos.tv.webos as webos  # noqa: E402
from herramientas.internas import ejecutor as capacidades_ej  # noqa: E402


REAL_BARRER = getattr(webos, "barrer_lg", None)
REAL_LG_EN_PUERTOS = getattr(webos, "lg_en_puertos", None)


class ClienteFalso:
    """Imita a `aiowebostv.WebOsClient` lo justo."""

    def __init__(self, falla: bool = False):
        self.falla = falla
        self.llamadas: list = []
        self.client_key = None

    def __call__(self, host, client_key=None):
        self.client_key = client_key or "clave-nueva"
        return self

    async def connect(self):
        if self.falla:
            raise OSError("apagada")
        return True

    async def disconnect(self):
        pass

    def is_connected(self):
        return True

    async def button(self, nombre):
        self.llamadas.append(("button", nombre))

    async def get_apps(self):
        return [{"id": "youtube.leanback.v4", "title": "YouTube"},
                {"id": "netflix", "title": "Netflix"}]

    async def launch_app(self, app_id):
        self.llamadas.append(("launch_app", app_id))

    async def get_inputs(self):
        return [{"id": "HDMI_1"}, {"id": "HDMI_2"}]

    async def set_input(self, entrada):
        self.llamadas.append(("set_input", entrada))


class PruebasDriverLG(unittest.TestCase):
    def driver(self, falla=False, **kw):
        cliente = ClienteFalso(falla)
        d = webos.WebOsDriver("192.0.2.10", cliente_factory=cliente, **kw)
        self.addCleanup(d.disconnect)
        return d, cliente

    def test_pulsar_envia_el_boton(self):
        d, c = self.driver()
        for tecla in ("KEY_RIGHT", "KEY_OK", "KEY_BACK"):
            self.assertTrue(d.pulsar(tecla))
        self.assertEqual([x[1] for x in c.llamadas], ["RIGHT", "ENTER", "BACK"])

    def test_abre_la_app_instalada_por_titulo(self):
        d, c = self.driver()
        self.assertEqual(d.open_app("youtube"), "Abriendo youtube.")
        self.assertEqual(c.llamadas, [("launch_app", "youtube.leanback.v4")])
        self.assertIn("No pude abrir", d.open_app("spotify"))

    def test_fuente_hdmi(self):
        d, c = self.driver()
        d.source("hdmi1")
        self.assertEqual(c.llamadas, [("set_input", "HDMI_1")])

    def test_sin_conexion_responde_error(self):
        d, _ = self.driver(falla=True)
        self.assertTrue(d.power("off").startswith("Error:"))
        self.assertFalse(d.pulsar("KEY_UP"))

    def test_sin_paquete_connect_es_falso(self):
        with patch.dict(sys.modules, {"aiowebostv": None}):
            self.assertFalse(webos.WebOsDriver("192.0.2.10").connect())

    def test_entrega_la_clave_al_emparejar(self):
        claves = []
        d, _ = self.driver(al_emparejar=claves.append)
        self.assertTrue(d.connect())
        self.assertEqual(claves, ["clave-nueva"])

    def test_respuesta_ssdp(self):
        datos = (
            "HTTP/1.1 200 OK\r\n"
            "ST: urn:lge-com:service:webos-second-screen:1\r\n"
            "USN: uuid:abc-123::urn:lge-com:service:webos-second-screen:1\r\n"
            "DLNADeviceName.lge.com: %5bLG%5d%20webOS%20TV\r\n\r\n"
        ).encode()
        self.assertEqual(
            webos.parsear_ssdp(datos, "192.0.2.10"),
            {"host": "192.0.2.10", "id": "abc-123", "nombre": "[LG] webOS TV"},
        )
        self.assertIsNone(webos.parsear_ssdp(b"HTTP/1.1 200 OK\r\n", "192.0.2.11"))


class ConConfigTemporal(unittest.TestCase):
    PLANA = {"host": "192.0.2.2", "driver": "vidaa", "mac_address": "aa:bb:cc:00:11:22"}

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "tv_bridge.json"
        self.ruta.write_text(json.dumps(self.PLANA), encoding="utf-8")
        for parche in (patch.object(mtv, "TV_CONFIG_PATH", self.ruta),
                       patch.object(webos, "barrer_lg", create=True,
                                    side_effect=lambda *a, **k: []),
                       patch.object(webos, "_vecinos_arp", create=True,
                                    side_effect=lambda *a, **k: {}),
                       patch.object(webos, "lg_en_puertos", create=True,
                                    side_effect=lambda *a, **k: False)):
            parche.start()
            self.addCleanup(parche.stop)

    def leer(self):
        return json.loads(self.ruta.read_text(encoding="utf-8"))

    def con_lg(self):
        mtv.guardar_tele(
            "cuarto", driver="webos", host="192.0.2.3", mac_address="", id="abc-123")


class PruebasVariasTeles(ConConfigTemporal):
    def test_config_plana_es_una_tele_sala_principal(self):
        self.assertEqual([t["nombre"] for t in mtv.listar_teles()], ["sala"])
        self.assertEqual(mtv.nombre_principal(), "sala")

    def test_anadir_lg_no_cambia_las_claves_planas(self):
        self.con_lg()
        cfg = self.leer()
        self.assertEqual({k: cfg[k] for k in self.PLANA}, self.PLANA)
        self.assertEqual([t["nombre"] for t in mtv.listar_teles()], ["sala", "cuarto"])

    def test_la_clave_no_va_en_tv_bridge(self):
        self.con_lg()
        mtv.guardar_clave("abc-123", "secreto-lg")
        self.assertNotIn("secreto-lg", self.ruta.read_text(encoding="utf-8"))
        self.assertEqual(mtv.leer_clave("abc-123"), "secreto-lg")

    def test_renombrar_y_principal(self):
        self.con_lg()
        self.assertFalse(mtv.renombrar_tele("cuarto", "sala")[0])
        self.assertTrue(mtv.fijar_principal("cuarto")[0])
        self.assertTrue(mtv.renombrar_tele("cuarto", "cocina")[0])
        self.assertEqual(mtv.nombre_principal(), "cocina")
        self.assertFalse(mtv.fijar_principal("garaje")[0])

    def test_seguimiento_caduca_a_los_dos_minutos(self):
        puente = mtv.EmbeddedTvBridge(drivers={"sala": webos.WebOsDriver("x", mock=True)})
        puente.recordar_tele("sala", ahora=1000.0)
        self.assertEqual(puente.tele_reciente(ahora=1119.0), "sala")
        self.assertIsNone(puente.tele_reciente(ahora=1121.0))

    def test_ip_caida_se_rastrea_por_id(self):
        self.con_lg()
        hallada = [{"host": "192.0.2.99", "id": "abc-123", "nombre": "LG"}]
        cliente = ClienteFalso()

        def fabrica(host, client_key=None):
            cliente.falla = host != "192.0.2.99"
            return cliente(host, client_key)

        driver = webos.WebOsDriver("192.0.2.3", cliente_factory=fabrica)
        self.addCleanup(driver.disconnect)
        driver.rastreador = lambda: mtv.rastrear_tele("cuarto")
        with patch.object(webos, "rastrear_lg", return_value=hallada):
            self.assertTrue(driver.connect())
        self.assertEqual(driver.host, "192.0.2.99")
        self.assertEqual(self.leer()["teles_extra"][0]["host"], "192.0.2.99")

    def test_candidatas_sin_coincidencia_no_se_elige(self):
        self.con_lg()
        otras = [{"host": "192.0.2.50", "id": "x"}, {"host": "192.0.2.51", "id": "y"}]
        with patch.object(webos, "rastrear_lg", return_value=otras):
            self.assertIsNone(mtv.rastrear_tele("cuarto"))


class DriverDoble:
    def __init__(self, tipo):
        self.tipo = tipo
        self.host = "192.0.2.1"
        self.mac = ""
        self.llamadas: list = []
        self.acepta = True

    def __getattr__(self, nombre):
        if nombre.startswith("__"):
            raise AttributeError(nombre)

        def _anotar(*a, **k):
            self.llamadas.append((nombre, *a))
            return f"{self.tipo}:{nombre}"
        return _anotar

    def pulsar(self, tecla):
        self.llamadas.append(("pulsar", tecla))
        return self.acepta


class ConDosTeles(ConConfigTemporal):
    def setUp(self):
        super().setUp()
        self.con_lg()
        self.sala = DriverDoble("vidaa")
        self.cuarto = DriverDoble("webos")
        self.puente = mtv.EmbeddedTvBridge(
            drivers={"sala": self.sala, "cuarto": self.cuarto}, principal="sala")
        self.ejecutor = capacidades_ej.EjecutorHerramientas.__new__(
            capacidades_ej.EjecutorHerramientas)
        self.ejecutor.overlay = None
        self.ejecutor._s = capacidades_ej.Servicios(tv_bridge=lambda: self.puente)
        for parche in (patch.object(mtv, "presentar_interfaz_tv"),
                       patch.object(rutas.time, "sleep")):
            parche.start()
            self.addCleanup(parche.stop)

    def turno(self, frase):
        """Las compuertas en el orden de `handle_command`."""
        for nombre in ("config_tv", "destino_ui", "mando_tv",
                       "netflix_tv", "control_tv"):
            metodo = getattr(self.ejecutor, f"_manejar_{nombre}")
            respuesta = metodo(frase)
            if respuesta is not None:
                return respuesta
        return None


class PruebasElegirTele(ConDosTeles):
    def test_separar_tele(self):
        teles = self.puente.teles()
        for frase, esperado in (
            ("apaga la tele del cuarto", ("cuarto", "apaga la tele", None)),
            ("apaga la tele LG", ("cuarto", "apaga la tele", None)),
            ("apaga la tele de la cocina", (None, "apaga la tele", "cocina")),
            ("apaga la tele", (None, "apaga la tele", None)),
        ):
            with self.subTest(frase=frase):
                self.assertEqual(mtv.separar_tele(frase, teles), esperado)

    def test_con_nombre_solo_actua_en_esa(self):
        self.turno("sube el volumen de la tele del cuarto")
        self.assertEqual([x[0] for x in self.cuarto.llamadas], ["volume"])
        self.assertEqual(self.sala.llamadas, [])

    def test_sin_nombre_va_a_la_principal(self):
        self.turno("sube el volumen de la tele")
        self.assertEqual([x[0] for x in self.sala.llamadas], ["volume"])
        self.assertEqual(self.cuarto.llamadas, [])

    def test_nombre_desconocido_no_actua(self):
        for frase in ("apaga la tele de la cocina", "enciende la tele de la cocina"):
            with self.subTest(frase=frase):
                respuesta = self.turno(frase)
                self.assertIn("sala", respuesta)
                self.assertIn("cuarto", respuesta)
                self.assertEqual(self.sala.llamadas + self.cuarto.llamadas, [])

    def test_encender_la_lg_no_toca_la_vidaa(self):
        self.turno("enciende la tele del cuarto")
        self.assertEqual(self.cuarto.llamadas, [("power", "on")])
        self.assertEqual(self.sala.llamadas, [])

    def test_abrir_apps_en_la_lg(self):
        self.turno("abre youtube en la tele del cuarto")
        self.turno("abre netflix en la tele del cuarto")
        self.assertEqual(
            self.cuarto.llamadas, [("open_app", "youtube"), ("open_app", "netflix")])

    def test_lo_que_solo_tiene_la_vidaa(self):
        for frase in ("continúa la serie en la tele del cuarto",
                      "pasa a la tele del cuarto"):
            with self.subTest(frase=frase):
                self.assertIn("otra tele", self.turno(frase))
                self.assertEqual(self.cuarto.llamadas, [])

    def test_lo_no_resuelto_para_la_lg_no_sigue_al_hub(self):
        self.assertIn("no lo puedo", self.turno("graba lo de la tele del cuarto"))
        self.turno("cómo está la tele del cuarto")
        self.turno("pausa netflix en la tele del cuarto")
        self.assertEqual(
            self.cuarto.llamadas, [("status",), ("media_control", "pause")])

    def test_renombrar_y_principal_por_voz(self):
        self.turno("la tele del cuarto ahora se llama cocina")
        self.turno("la tele de la cocina es la principal")
        self.assertEqual(self.puente.principal, "cocina")
        self.assertEqual(mtv.nombre_principal(), "cocina")


class PruebasMando(ConDosTeles):
    def test_parse_mando(self):
        for frase, esperado in (
            ("derecha", [("KEY_RIGHT", 1)]),
            ("3 veces abajo", [("KEY_DOWN", 3)]),
            ("abajo tres veces", [("KEY_DOWN", 3)]),
            ("4 veces a la derecha", [("KEY_RIGHT", 4)]),
            ("derecha, derecha, abajo, aceptar",
             [("KEY_RIGHT", 1), ("KEY_RIGHT", 1), ("KEY_DOWN", 1), ("KEY_OK", 1)]),
            ("3 abajo y 2 a la derecha", [("KEY_DOWN", 3), ("KEY_RIGHT", 2)]),
            ("40 veces abajo", [("KEY_DOWN", 15)]),
            ("Dark, muévete hacia arriba en la tele.", [("KEY_UP", 1)]),
            ("mueve baja", [("KEY_DOWN", 1)]),
            ("baja", None),
            ("sube", None),
            ("derecha de la foto", None),
            ("abajo, pizza", None),
        ):
            with self.subTest(frase=frase):
                self.assertEqual(rutas.parse_mando(frase), esperado)

    def test_sin_contexto_no_se_captura(self):
        self.assertIsNone(self.ejecutor._manejar_mando_tv("derecha"))
        self.assertEqual(self.sala.llamadas + self.cuarto.llamadas, [])

    def test_seguimiento_va_a_la_ultima_tele(self):
        self.turno("sube el volumen de la tele del cuarto")
        self.cuarto.llamadas.clear()
        self.assertEqual(self.ejecutor._manejar_mando_tv("derecha"), "")
        self.assertEqual(self.cuarto.llamadas, [("pulsar", "KEY_RIGHT")])
        self.assertEqual(self.sala.llamadas, [])

    def test_con_tele_nombrada_sin_contexto(self):
        respuesta = self.turno("muévete a la derecha en la tele del cuarto")
        self.assertEqual(respuesta, "")
        self.assertEqual(self.cuarto.llamadas, [("pulsar", "KEY_RIGHT")])

    def test_fallo_se_dice_y_corta_la_cadena(self):
        self.cuarto.acepta = False
        respuesta = self.turno("3 veces abajo en la tele del cuarto")
        self.assertIn("no respondió", respuesta)
        self.assertEqual(len(self.cuarto.llamadas), 1)

    def test_grabando_una_ruta_no_es_mando(self):
        self.puente.recordar_tele("sala")
        with patch.object(rutas, "sesion_activa", return_value=True):
            self.assertIsNone(self.ejecutor._manejar_mando_tv("abajo"))


class VidaaFalsa:
    """`vidaa.VidaaTV` sin red: solo acepta el PIN 1145."""

    def __init__(self, host, **kw):
        self.pines = []

    def connect(self, auto_auth=False):
        return False

    def start_pairing(self):
        return True

    def authenticate(self, pin):
        return pin == "1145"

    def disconnect(self):
        pass


class LgDoble:
    tipo = "webos"
    host = "192.0.2.3"
    acepta = True

    def __init__(self, host, client_key=None, **kw):
        self.client_key = "clave-lg"

    def disponible(self):
        return True

    def connect(self, timeout=None):
        return self.acepta

    def disconnect(self):
        pass

    def mac_de_la_tele(self):
        return "aa:bb:cc:dd:ee:01"


class PruebasConectarConversando(ConConfigTemporal):
    LG = {"host": "192.0.2.3", "id": "abc-123", "nombre": "LG del cuarto"}

    def setUp(self):
        super().setUp()
        self.dicho: list = []
        self.lg: list = []
        self.vidaa: list = []
        self.puente = None
        self.ahora = 0.0
        modulo_vidaa = type(sys)("vidaa")
        modulo_vidaa.VidaaTV = VidaaFalsa
        for parche in (
            patch.object(webos, "rastrear_lg", lambda timeout=4.0: self.lg),
            patch.object(mtv, "_rastrear_vidaa", lambda timeout: self.vidaa),
            patch.object(mtv, "_mac_por_arp", lambda host: ""),
            patch.object(webos, "WebOsDriver", LgDoble),
            patch.object(mtv, "_conectar_de_fondo", lambda d: None),
            patch.dict(sys.modules, {"vidaa": modulo_vidaa}),
        ):
            parche.start()
            self.addCleanup(parche.stop)
        self.asistente = mtv.AsistenteConexion(
            hablar=self.dicho.append, puente=lambda: self.puente,
            arrancar=self.arrancar, reloj=lambda: self.ahora)

    def arrancar(self):
        self.puente = mtv.EmbeddedTvBridge(
            drivers={"sala": DriverDoble("vidaa")}, principal="sala")
        self.puente.incorporar(mtv.listar_teles()[-1]["nombre"])

    def decir(self, frase):
        respuesta = self.asistente.atender(frase)
        hilo = None
        while self.asistente.hilo is not hilo:
            hilo = self.asistente.hilo
            hilo.join(5)
        return respuesta

    def test_disparadores(self):
        for frase in ("conecta la tele", "Dark, conecta una tele nueva.",
                      "empareja la tele", "configura la tele", "añade una tele",
                      "conectar mi televisor", "agrega otra tele, por favor"):
            with self.subTest(frase=frase):
                self.assertTrue(mtv.es_peticion_conexion(frase))
        for frase in ("apaga la tele", "cómo está configurada mi tele",
                      "conecta el bluetooth"):
            with self.subTest(frase=frase):
                self.assertFalse(mtv.es_peticion_conexion(frase))

    def test_lg_de_principio_a_fin_sin_reiniciar(self):
        self.puente = mtv.EmbeddedTvBridge(
            drivers={"sala": DriverDoble("vidaa")}, principal="sala")
        self.lg = [self.LG]
        self.assertIn("buscar", self.decir("conecta la tele"))
        self.assertIn("Acepte el aviso", self.dicho[0])
        self.assertIn("llamar", self.dicho[-1])
        self.assertIn("Ya hay", self.decir("sala"))
        self.assertIn("conectada", self.decir("llámala la tele del cuarto"))
        self.assertEqual([t["nombre"] for t in self.puente.teles()], ["sala", "cuarto"])
        self.assertEqual(self.puente.principal, "sala")
        self.assertEqual(mtv.leer_clave("abc-123"), "clave-lg")
        self.assertIsNone(self.asistente.atender("qué hora es"))

    def test_primera_tele_arranca_el_puente(self):
        self.ruta.write_text("{}", encoding="utf-8")
        self.lg = [self.LG]
        self.decir("conecta la tele")
        self.decir("cuarto")
        self.assertIsNotNone(self.puente)
        self.assertEqual(mtv.nombre_principal(), "cuarto")

    def test_vidaa_pin_dictado(self):
        self.ruta.write_text("{}", encoding="utf-8")
        self.vidaa = [{"host": "192.0.2.7", "id": ""}]
        self.decir("empareja la tele")
        self.assertIn("código", self.dicho[-1])
        self.assertIn("cuatro cifras", self.decir("no lo veo"))
        self.decir("dos dos dos dos")
        self.assertIn("no funcionó", self.dicho[-1])
        self.decir("uno uno 4 5")
        self.assertIn("llamar", self.dicho[-1])
        self.assertIn("conectada", self.decir("sala"))
        self.assertEqual(self.leer()["host"], "192.0.2.7")

    def test_sin_hallazgos_reintento_e_ip(self):
        self.decir("conecta la tele")
        self.assertIn("misma red", self.dicho[-1])
        self.assertIsNone(self.asistente.atender("sube el volumen"))
        self.lg = [self.LG]
        self.decir("inténtalo de nuevo")
        self.assertEqual(self.asistente.paso, "nombre")
        self.decir("cancela")
        self.lg = []
        self.decir("conecta la tele")
        with patch.object(mtv, "_sondear_vidaa", lambda host: False), \
                patch.object(webos, "lg_en_puertos", lambda host, timeout=0.4: True):
            self.decir("192 punto 0 punto 2 punto 9")
        self.assertEqual(self.asistente.paso, "nombre")

    def test_ya_configuradas_no_son_nuevas_y_varias_se_preguntan(self):
        self.vidaa = [{"host": "192.0.2.2", "id": ""}]
        self.decir("conecta la tele")
        self.assertIn("ya tiene", self.dicho[-1])
        self.lg = [self.LG, {"host": "192.0.2.4", "id": "otra", "nombre": "cocina"}]
        self.decir("conecta la tele")
        self.assertIn("¿Cuál", self.dicho[-1])
        self.assertIsNone(self.asistente.atender("abre youtube"))
        self.decir("la segunda")
        self.assertEqual(self.asistente.paso, "nombre")

    def test_cancelar_y_caducar_no_guardan(self):
        self.lg = [self.LG]
        self.decir("conecta la tele")
        self.assertIn("Cancelado", self.decir("cancela"))
        self.decir("conecta la tele")
        self.ahora = 10_000.0
        self.assertIsNone(self.asistente.atender("cuarto"))
        self.assertNotIn("teles_extra", self.leer())

    def test_la_compuerta_la_entrega_al_asistente(self):
        ejecutor = capacidades_ej.EjecutorHerramientas.__new__(
            capacidades_ej.EjecutorHerramientas)
        ejecutor.overlay = None
        ejecutor._s = capacidades_ej.Servicios(hablar=self.dicho.append)
        self.assertIn("buscar", ejecutor._manejar_config_tv("conecta la tele"))
        ejecutor._asistente_tv.hilo.join(5)


class DispositivoFalso:
    def __init__(self, mac=None, server=None):
        self.mac, self.server = mac, server


class PruebasDeteccionRobusta(ConConfigTemporal):
    def vidaa_falsa(self, halladas, confirmadas):
        """`vidaa.discover_all` ve `halladas`; `probe_ip` solo confirma `confirmadas`."""
        paquete = type(sys)("vidaa")
        paquete.discover_all = lambda timeout=5.0, **kw: halladas
        sonda = type(sys)("vidaa.discovery")
        sonda.probe_ip = lambda ip, port=38400, timeout=3.0: confirmadas.get(ip)
        paquete.discovery = sonda
        parche = patch.dict(sys.modules, {"vidaa": paquete, "vidaa.discovery": sonda})
        parche.start()
        self.addCleanup(parche.stop)

    def test_lo_que_contesta_a_discover_all_no_es_vidaa_sin_confirmar(self):
        self.vidaa_falsa(
            {"192.0.2.50": DispositivoFalso(),
             "192.0.2.51": DispositivoFalso(mac="aa:bb:cc:00:00:51"),
             "192.0.2.52": DispositivoFalso(server="WebOS/1.5 UPnP/1.0"),
             "192.0.2.53": DispositivoFalso()},
            {"192.0.2.51": DispositivoFalso(mac="aa:bb:cc:00:00:51"),
             "192.0.2.52": DispositivoFalso(mac="aa:bb:cc:00:00:52"),
             "192.0.2.53": DispositivoFalso(mac="aa:bb:cc:00:00:53")},
        )
        with patch.object(webos, "lg_en_puertos",
                          lambda host, timeout=0.4: host == "192.0.2.53"):
            self.assertEqual(
                [c["host"] for c in mtv._rastrear_vidaa(1.0)], ["192.0.2.51"])

    def test_ip_de_una_lg_no_va_por_la_vidaa(self):
        asistente = mtv.AsistenteConexion(hablar=lambda m: None, puente=lambda: None)
        elegidas = []
        asistente._autorizar = lambda c, anunciar=False: elegidas.append(c)
        asistente._pasar("autorizando")
        with patch.object(webos, "lg_en_puertos", lambda host, timeout=0.4: True), \
                patch.object(mtv, "_sondear_vidaa",
                             side_effect=AssertionError("no es VIDAA")):
            asistente._tarea_por_ip(asistente._version, "192.0.2.9")
        self.assertEqual([c["driver"] for c in elegidas], ["webos"])

    def test_ip_sin_tele_no_se_da_por_buena(self):
        dicho = []
        asistente = mtv.AsistenteConexion(hablar=dicho.append, puente=lambda: None)
        asistente._pasar("autorizando")
        with patch.object(webos, "lg_en_puertos", lambda host, timeout=0.4: False), \
                patch.object(mtv, "_sondear_vidaa", lambda host: False):
            asistente._tarea_por_ip(asistente._version, "192.0.2.9")
        self.assertIn("No encontré", dicho[-1])
        self.assertEqual(asistente.paso, "sin_hallazgos")

    def test_ssdp_reintenta_en_varias_rafagas(self):
        """Una tele que solo contesta a la 3.ª consulta aparece igual."""
        tele = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        tele.bind(("127.0.0.1", 0))
        tele.settimeout(0.2)
        consultas = []
        parar = threading.Event()
        respuesta = (
            "HTTP/1.1 200 OK\r\nST: urn:lge-com:service:webos-second-screen:1\r\n"
            "USN: uuid:abc-123::urn:lge-com:service:webos-second-screen:1\r\n\r\n"
        ).encode()

        def _tele():
            while not parar.is_set():
                try:
                    _, origen = tele.recvfrom(2048)
                except OSError:
                    continue
                consultas.append(origen)
                if len(consultas) == 3:
                    tele.sendto(respuesta, origen)

        hilo = threading.Thread(target=_tele, daemon=True)
        hilo.start()
        self.addCleanup(hilo.join, 2)
        self.addCleanup(tele.close)
        self.addCleanup(parar.set)
        with patch.object(webos, "_ips_locales", lambda: ["127.0.0.1"]), \
                patch.object(webos, "DESTINO_SSDP", tele.getsockname()):
            halladas = webos.rastrear_lg(timeout=2.0)
        self.assertEqual([t["id"] for t in halladas], ["abc-123"])
        self.assertGreaterEqual(len(consultas), 3)

    def test_barrido_de_vecinos_arp(self):
        abiertos = {("192.0.2.9", 3001)}
        with patch.object(webos, "_vecinos_arp",
                          lambda: {"192.0.2.9": "aa:bb:cc:00:00:09",
                                   "192.0.2.10": "aa:bb:cc:00:00:10"}), \
                patch.object(webos, "_ips_locales", lambda: []), \
                patch.object(webos, "lg_en_puertos", REAL_LG_EN_PUERTOS), \
                patch.object(webos, "_puerto_abierto",
                             lambda host, puerto, timeout=0.4: (host, puerto) in abiertos):
            halladas = REAL_BARRER(2.0)
        self.assertEqual(halladas, [{
            "host": "192.0.2.9", "id": "aa:bb:cc:00:00:09",
            "mac": "aa:bb:cc:00:00:09", "nombre": "LG"}])

    def test_barrido_del_24_cuando_no_hay_vecinos(self):
        with patch.object(webos, "_vecinos_arp", lambda: {}), \
                patch.object(webos, "_ips_locales", lambda: ["192.168.77.5"]), \
                patch.object(webos, "lg_en_puertos", REAL_LG_EN_PUERTOS), \
                patch.object(webos, "_puerto_abierto",
                             lambda host, puerto, timeout=0.4:
                             host in ("192.168.77.37", "192.168.77.5") and puerto == 3000):
            halladas = REAL_BARRER(5.0)
        self.assertEqual([(t["host"], t["id"]) for t in halladas],
                         [("192.168.77.37", "192.168.77.37")])

    def test_ip_cambiada_actualiza_la_tele_conocida_por_mac(self):
        mtv.guardar_tele("cuarto", driver="webos", host="192.0.2.3",
                         mac_address="aa:bb:cc:00:00:01", id="uuid-de-ssdp")
        barrido = [{"host": "192.0.2.77", "id": "aa:bb:cc:00:00:01",
                    "mac": "aa:bb:cc:00:00:01", "nombre": "LG"}]
        with patch.object(webos, "rastrear_lg", lambda timeout=4.0: []), \
                patch.object(webos, "barrer_lg", lambda *a, **k: barrido):
            self.assertEqual(mtv.rastrear_tele("cuarto"), "192.0.2.77")
        self.assertEqual([t["host"] for t in self.leer()["teles_extra"]], ["192.0.2.77"])

    def test_no_se_ofrece_dos_veces_el_mismo_aparato(self):
        mtv.guardar_tele("cuarto", driver="webos", host="192.0.2.3",
                         mac_address="aa:bb:cc:00:00:01", id="uuid-de-ssdp")
        barrido = [
            {"host": "192.0.2.77", "id": "aa:bb:cc:00:00:01",
             "mac": "aa:bb:cc:00:00:01", "nombre": "LG"},
            {"host": "192.0.2.88", "id": "aa:bb:cc:00:00:88",
             "mac": "aa:bb:cc:00:00:88", "nombre": "LG"},
        ]
        with patch.object(webos, "rastrear_lg", lambda timeout=4.0: []), \
                patch.object(webos, "barrer_lg", lambda *a, **k: barrido), \
                patch.object(mtv, "_rastrear_vidaa",
                             lambda t: [{"host": "192.0.2.88", "id": ""}]):
            nuevas = mtv._teles_nuevas()
        self.assertEqual([(c["host"], c["driver"]) for c in nuevas],
                         [("192.0.2.88", "webos")])


if __name__ == "__main__":
    unittest.main()
