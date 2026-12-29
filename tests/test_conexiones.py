"""Conexiones: la cuenta de Google con permisos por servicio y el registro."""
import json
import pathlib
import re
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.parse
import urllib.request
from types import SimpleNamespace

RAIZ = pathlib.Path(__file__).resolve().parents[1]
DARK_PYTHON = RAIZ / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from conexiones.google import (  # noqa: E402
    CREDENCIAL,
    CuentaGoogle,
    ErrorGoogle,
    EstadoGoogle,
    correo_del_id_token,
    leer_cliente,
)
from conexiones.registro import POR_ID, Registro, conectores_en  # noqa: E402

G = "https://www.googleapis.com/auth/"


def setUpModule():
    """Frases en español y sin tocar el idioma elegido en el equipo (la detección lo escribiría)."""
    for objetivo, valor in (("_guardado", None), ("aplicar_deteccion", False), ("_guardar", None)):
        idioma = mock.patch(f"centro.idiomas.{objetivo}", return_value=valor)
        idioma.start()
        unittest.addModuleCleanup(idioma.stop)


class ClavesFalsas:
    def __init__(self, valor=""):
        self.datos = {CREDENCIAL: valor} if valor else {}

    def leer(self, ident):
        return self.datos.get(ident, "")

    def guardar(self, ident, valor, etiqueta=""):
        self.datos[ident] = valor

    def borrar(self, ident):
        return self.datos.pop(ident, None) is not None


def respuesta(codigo=200, datos=None):
    return SimpleNamespace(status_code=codigo, json=lambda: datos or {},
                           raise_for_status=lambda: None, content=b"x")


def id_token(email):
    import base64
    carga = base64.urlsafe_b64encode(json.dumps({"email": email}).encode()).decode().rstrip("=")
    return f"cabecera.{carga}.firma"


class HttpFalso:
    def __init__(self, alcances_concedidos):
        self.posts = []
        self.alcances = alcances_concedidos

    def post(self, url, data=None, timeout=None):
        self.posts.append((url, data))
        if url.endswith("/revoke"):
            return respuesta(200)
        return respuesta(200, {"access_token": "acc", "expires_in": 3600,
                               "refresh_token": "ref", "scope": " ".join(self.alcances),
                               "id_token": id_token("yo@gmail.com")})


def navegador_que_acepta(test, urls):
    def abrir(url):
        urls.append(url)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        vuelta = (q["redirect_uri"][0] + "/?" + urllib.parse.urlencode(
            {"code": "abc", "state": q["state"][0]}))
        threading.Thread(target=lambda: urllib.request.urlopen(vuelta, timeout=5).read(),
                         daemon=True).start()
    return abrir


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = pathlib.Path(self.tmp.name)
        self.cliente = d / "google_cliente.json"
        self.cliente.write_text(json.dumps({"installed": {"client_id": "cid",
                                                          "client_secret": "sec"}}))
        self.estado = EstadoGoogle(str(d / "conexiones.json"))
        self.urls = []

    def tearDown(self):
        self.tmp.cleanup()

    def cuenta(self, http, claves=None):
        return CuentaGoogle(http=http, claves=claves or ClavesFalsas(), estado=self.estado,
                            ruta_cliente=str(self.cliente),
                            abrir_navegador=navegador_que_acepta(self, self.urls))


class PruebaCuenta(Base):
    def test_sin_cliente_se_explica(self):
        with self.assertRaises(ErrorGoogle):
            leer_cliente("no/existe.json")

    def test_autorizar_suma_permisos_y_guarda_la_cuenta(self):
        claves = ClavesFalsas()
        http = HttpFalso([G + "gmail.readonly", G + "gmail.send", "openid", "email"])
        cuenta = self.cuenta(http, claves)
        cuenta.autorizar([G + "gmail.readonly", G + "gmail.send"], limite_seg=10)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.urls[0]).query)
        self.assertEqual(q["include_granted_scopes"], ["true"])
        self.assertEqual(q["code_challenge_method"], ["S256"])
        self.assertEqual(claves.datos[CREDENCIAL], "ref")
        self.assertEqual(cuenta.estado()["cuenta"], "yo@gmail.com")
        self.assertTrue(cuenta.tiene([G + "gmail.readonly"]))
        self.assertFalse(cuenta.tiene([G + "calendar.events"]))
        # El secreto no va al archivo de estado.
        self.assertNotIn("ref", pathlib.Path(self.estado._ruta).read_text())

    def test_si_desmarca_un_permiso_se_dice(self):
        http = HttpFalso([G + "gmail.readonly"])   # faltó gmail.send
        with self.assertRaises(ErrorGoogle):
            self.cuenta(http).autorizar([G + "gmail.readonly", G + "gmail.send"], limite_seg=10)

    def test_dice_que_api_falta(self):
        from conexiones.google import motivo_403

        def respuesta(datos):
            return SimpleNamespace(json=lambda: datos)
        sin_api = {"error": {"status": "PERMISSION_DENIED", "details": [
            {"reason": "SERVICE_DISABLED", "metadata": {"service": "people.googleapis.com"}}]}}
        self.assertEqual(motivo_403(respuesta(sin_api)),
                         "La API de People, la de Contactos, no está habilitada en su proyecto "
                         "de Google Cloud. Habilítela y vuelva a intentarlo.")
        sin_permiso = {"error": {"details": [{"reason": "ACCESS_TOKEN_SCOPE_INSUFFICIENT"}]}}
        self.assertIn("vuelva a conectar", motivo_403(respuesta(sin_permiso)))
        self.assertIn("Google rechazó", motivo_403(respuesta({})))

    def test_id_token(self):
        self.assertEqual(correo_del_id_token(id_token("a@b.c")), "a@b.c")
        self.assertEqual(correo_del_id_token("basura"), "")


class PruebaRegistro(Base):
    def test_conectar_un_servicio_no_conecta_los_demas(self):
        http = HttpFalso(list(POR_ID["calendar"].alcances))
        reg = Registro(self.cuenta(http))
        cambios = []
        reg.al_cambiar(lambda s, a: cambios.append((s, a)))
        self.assertEqual(reg.estado("calendar"), "desconectado")
        reg.conectar(["calendar"])
        self.assertEqual(reg.estado("calendar"), "conectado")
        self.assertEqual(reg.estado("gmail"), "desconectado")
        self.assertEqual(cambios, [("calendar", True)])
        # La pantalla de Google pidió solo lo de Calendar (más openid/email).
        alcances = urllib.parse.parse_qs(urllib.parse.urlparse(self.urls[0]).query)["scope"][0]
        self.assertIn("calendar.events", alcances)
        self.assertNotIn("gmail", alcances)

    def test_desconectar_el_ultimo_revoca_en_google(self):
        http = HttpFalso(list(POR_ID["gmail"].alcances) + list(POR_ID["drive"].alcances))
        claves = ClavesFalsas()
        reg = Registro(self.cuenta(http, claves))
        reg.conectar(["gmail", "drive"])
        self.assertFalse(reg.desconectar(["gmail"]))
        self.assertEqual(reg.estado("gmail"), "desconectado")
        self.assertEqual(reg.estado("drive"), "conectado")
        self.assertTrue(reg.desconectar(["drive"]))
        self.assertTrue(any(u.endswith("/revoke") for u, _ in http.posts))
        self.assertNotIn(CREDENCIAL, claves.datos)

    def test_sin_cliente(self):
        cuenta = CuentaGoogle(claves=ClavesFalsas(), estado=self.estado,
                              ruta_cliente=str(pathlib.Path(self.tmp.name) / "no.json"))
        reg = Registro(cuenta)
        self.assertEqual(reg.estado("gmail"), "sin_cliente")
        self.assertIn("falta el cliente", reg.frase_estado())

    def test_frase_estado(self):
        http = HttpFalso(list(POR_ID["gmail"].alcances) + list(POR_ID["calendar"].alcances))
        reg = Registro(self.cuenta(http))
        self.assertEqual(reg.frase_estado(), "No tiene nada conectado todavía.")
        reg.conectar(["gmail", "calendar"])
        frase = reg.frase_estado()
        self.assertIn("Tiene conectados Gmail y Google Calendar con yo@gmail.com.", frase)
        self.assertIn("Sin conectar: Google Drive y Contactos de Google.", frase)


class PruebaNombres(unittest.TestCase):
    def test_servicios_por_como_se_nombran(self):
        ids = lambda t: [c.id for c in conectores_en(t)]  # noqa: E731
        self.assertEqual(ids("quiero agregar mi correo"), ["gmail"])
        self.assertEqual(ids("conecta mi agenda y mi drive"), ["calendar", "drive"])
        self.assertEqual(ids("añade mi agenda de contactos"), ["contactos"])
        self.assertEqual(ids("conecta mi cuenta de google"), [])


class PruebaVoz(unittest.TestCase):
    """El gestor elige la capacidad y pasa el servicio."""

    @classmethod
    def setUpClass(cls):
        from nucleo.intenciones.gestor import (CAP_CONECTAR_SERVICIO,
                                               CAP_DESCONECTAR_SERVICIO,
                                               CAP_ESTADO_CONEXIONES)
        cls.caps = (CAP_CONECTAR_SERVICIO, CAP_DESCONECTAR_SERVICIO, CAP_ESTADO_CONEXIONES)

    def cual(self, texto):
        for cap in self.caps:
            if any(p.search(texto) for p in cap.patrones):
                return cap.nombre
        return None

    def test_frases(self):
        casos = {
            "quiero agregar mi correo": "conectar_servicio",
            "conecta también mi calendario": "conectar_servicio",
            "desconecta mi correo": "desconectar_servicio",
            "ya no leas mi correo": "desconectar_servicio",
            "ya no leer mi correo": "desconectar_servicio",
            "deja de leer mi correo": "desconectar_servicio",
            "quiero que leer mis correos": None,   # ahora es leerlos (revisar_correo)
            "quítale el acceso a mi drive": "desconectar_servicio",
            "qué tengo conectado": "estado_conexiones",
            "manda un correo a juan": None,
            "borra el correo de juan": None,
            "abre mi calendario": None,
        }
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertEqual(self.cual(texto), esperado)

# ---------------------------------------------------------------- Calendar
from datetime import datetime, timedelta, timezone  # noqa: E402

from conexiones import calendario as cal  # noqa: E402

TZ = timezone(timedelta(hours=-5))
AHORA = datetime(2026, 11, 30, 15, 20, tzinfo=TZ)   # lunes


def item(id_, titulo, inicio, lugar=""):
    clave = "dateTime" if "T" in inicio else "date"
    return {"id": id_, "summary": titulo, "start": {clave: inicio}, "location": lugar}


class CuentaCalendario:
    def __init__(self, items=()):
        self.items = list(items)
        self.pedidos = []

    def pedir(self, metodo, url, params=None, json=None):
        self.pedidos.append((metodo, params, json))
        return {"items": self.items} if metodo == "GET" else {"id": "nuevo"}


class PruebaCalendarioHablado(unittest.TestCase):
    def test_horas(self):
        def h(hh, mm=0):
            return cal.hora_hablada(AHORA.replace(hour=hh, minute=mm))
        self.assertEqual(h(16), "a las 4 de la tarde")
        self.assertEqual(h(13, 30), "a la 1 y media de la tarde")
        self.assertEqual(h(9, 15), "a las 9 y cuarto de la mañana")
        self.assertEqual(h(21, 40), "a las 9:40 de la noche")
        self.assertEqual(h(12), "al mediodía")

    def test_dias(self):
        hoy = AHORA.date()
        self.assertEqual(cal.dia_hablado(hoy, hoy), "hoy")
        self.assertEqual(cal.dia_hablado(hoy + timedelta(days=1), hoy), "mañana")
        self.assertEqual(cal.dia_hablado(hoy + timedelta(days=3), hoy), "el jueves")
        self.assertEqual(cal.dia_hablado(hoy + timedelta(days=10), hoy),
                         "el jueves 10 de diciembre")

    def test_que_dia_pide(self):
        def etiqueta(t):
            return cal.rango_pedido(t, AHORA)[2]
        self.assertEqual(etiqueta("qué tengo hoy"), "para hoy")
        self.assertEqual(etiqueta("qué tengo mañana"), "para mañana")
        self.assertEqual(etiqueta("qué tengo esta mañana"), "para hoy")
        self.assertEqual(etiqueta("tengo algo pasado mañana"), "para pasado mañana")
        self.assertEqual(etiqueta("tengo algo el jueves"), "para el jueves")
        self.assertEqual(etiqueta("qué tengo el lunes"), "para hoy")   # hoy es lunes
        self.assertTrue(cal.rango_pedido("mi agenda de esta semana", AHORA)[3])

    def test_frase_agenda(self):
        eventos = [cal.evento_de(item("1", "Clase de física", "2026-11-30T08:00:00-05:00")),
                   cal.evento_de(item("2", "Cumpleaños de Ana", "2026-11-30")),
                   cal.evento_de(item("3", "Cena", "2026-11-30T21:00:00-05:00"))]
        self.assertEqual(cal.frase_agenda([], "para hoy"),
                         "No tiene nada en el calendario para hoy.")
        frase = cal.frase_agenda(eventos, "para hoy", hoy=AHORA.date())
        self.assertTrue(frase.startswith(
            "Para hoy tiene 3 eventos: Clase de física a las 8 de la mañana;"))
        self.assertIn("Cumpleaños de Ana todo el día", frase)
        self.assertTrue(frase.endswith("y Cena a las 9 de la noche."))

    def test_cancelados_y_sin_titulo(self):
        self.assertIsNone(cal.evento_de({"status": "cancelled",
                                         "start": {"date": "2026-12-01"}}))
        self.assertEqual(cal.evento_de({"start": {"date": "2026-12-01"}}).titulo,
                         "un evento sin título")


class PruebaCrearEvento(unittest.TestCase):
    def test_interpreta_y_pregunta(self):
        nuevo = cal.interpretar_evento(
            '{"titulo": "Dentista", "dia": "jueves", "hora": "16:00", "duracion_min": 30, '
            '"lugar": ""}', AHORA)
        self.assertEqual(nuevo.fin - nuevo.inicio, timedelta(minutes=30))
        self.assertEqual(nuevo.inicio.tzinfo, TZ)
        self.assertEqual(nuevo.pregunta(AHORA.date()),
                         "¿Agendo «Dentista» el jueves a las 4 de la tarde?")
        self.assertEqual(nuevo.hecho(AHORA.date()),
                         "Listo, señor. «Dentista» quedó en su calendario el jueves "
                         "a las 4 de la tarde.")

    def test_todo_el_dia(self):
        nuevo = cal.interpretar_evento('{"titulo": "Viaje", "dia": "mañana", "hora": ""}', AHORA)
        self.assertTrue(nuevo.todo_el_dia)
        cuenta = CuentaCalendario()
        cal.crear(cuenta, nuevo)
        cuerpo = cuenta.pedidos[0][2]
        self.assertEqual(cuerpo["start"], {"date": "2026-12-01"})
        self.assertEqual(cuerpo["end"], {"date": "2026-12-02"})

    def test_errores_que_se_dicen(self):
        casos = {
            "basura": "No entendí el evento",
            '{"titulo": "", "dia": "", "hora": ""}': "¿Qué evento agendo y para cuándo?",
            '{"titulo": "Evento", "dia": ""}': "¿Qué evento agendo y para cuándo?",
            '{"titulo": "Dentista", "dia": ""}': "¿Para cuándo agendo «Dentista»?",
            '{"titulo": "Dentista", "dia": "hoy", "hora": "10:00"}':
                "Hoy a las 10 de la mañana ya pasó. ¿Para cuándo lo agendo?",
        }
        for respuesta, esperado in casos.items():
            with self.subTest(respuesta=respuesta):
                with self.assertRaises(cal.ErrorEvento) as ctx:
                    cal.interpretar_evento(respuesta, AHORA)
                self.assertIn(esperado, str(ctx.exception))

    def test_sin_nombre_pregunta_el_nombre_y_guarda_la_fecha(self):
        for titulo in ("", "Evento", "algo"):
            with self.subTest(titulo=titulo):
                with self.assertRaises(cal.FaltaDato) as ctx:
                    cal.interpretar_evento(
                        '{"titulo": "%s", "dia": "jueves", "hora": "14:30"}' % titulo, AHORA)
                self.assertEqual(ctx.exception.falta, "nombre")
                self.assertEqual(str(ctx.exception),
                                 "¿Cómo llamo al evento del jueves a las 2 y media de la tarde?")
                self.assertEqual(ctx.exception.evento.inicio.hour, 14)

    def test_respuesta_de_nombre(self):
        self.assertEqual(cal.respuesta_de_nombre("reunión con el profe"), "Reunión con el profe")
        self.assertEqual(cal.respuesta_de_nombre("llámalo Entrega del proyecto."),
                         "Entrega del proyecto")
        self.assertEqual(cal.respuesta_de_nombre("se llama dentista"), "Dentista")
        self.assertEqual(cal.respuesta_de_nombre("sin nombre"), "")
        self.assertIsNone(cal.respuesta_de_nombre("olvídalo"))

    def test_entender_con_el_modelo(self):
        class Prov:
            def complete(self, solicitud, timeout=None):
                self.solicitud = solicitud
                return SimpleNamespace(
                    content='{"titulo": "Dentista", "dia": "jueves", "hora": "16:00"}')
        prov = Prov()
        nuevo = cal.entender_evento(prov, "agéndame el dentista el jueves a las 4", AHORA)
        self.assertEqual(nuevo.titulo, "Dentista")
        self.assertIn("lunes 30 de noviembre de 2026, 15:20",
                      prov.solicitud.messages[0]["content"])

    def test_sin_modelo(self):
        class Caido:
            def complete(self, *a, **k):
                raise RuntimeError("sin red")
        with self.assertRaises(cal.ErrorEvento):
            cal.entender_evento(Caido(), "agéndame algo", AHORA)


class PruebaVigilanteCalendario(unittest.TestCase):
    def test_avisa_una_vez_lo_que_empieza_pronto(self):
        cuenta = CuentaCalendario([
            item("a", "Dentista", "2026-11-30T15:30:00-05:00", "Calle 10"),
            item("b", "Viaje", "2026-11-30"),
        ])
        dichos = []
        v = cal.VigilanteCalendario(cuenta, lambda t, c, i: dichos.append((t, c)),
                                    activo=lambda: True, reloj=lambda: AHORA,
                                    log=lambda *_: None)
        v.revisar()
        v.revisar()
        self.assertEqual(len(dichos), 1)
        self.assertEqual(dichos[0][0], "En 10 minutos tiene Dentista, en Calle 10.")
        self.assertTrue(dichos[0][1].startswith("evento:a:"))

    def test_sin_conector_no_arranca(self):
        v = cal.VigilanteCalendario(CuentaCalendario(), lambda *a: None,
                                    activo=lambda: False, log=lambda *_: None)
        self.assertFalse(v.iniciar())


class PruebaNucleoCalendario(unittest.TestCase):
    def nucleo(self, estado="conectado", items=()):
        from unittest.mock import Mock

        from nucleo.dark_nucleo import DarkNucleo
        from nucleo.pendientes import Buzon

        n = DarkNucleo.__new__(DarkNucleo)
        n._conexiones = SimpleNamespace(estado=lambda s: estado,
                                        cuenta=CuentaCalendario(items))
        n.confirmaciones = Mock()
        n.confirmaciones.solicitar.side_effect = lambda **k: k["pregunta"]
        n._buzon, n._buzon_lock = Buzon(), threading.Lock()
        n._centinela_hablando, n._centinela_dijo_en = False, 0.0
        n._modo_bloqueado = False
        n._habla_pendiente, n._habla_activa = threading.Event(), threading.Event()
        n.overlay, n.speak = Mock(), Mock()
        return n

    def test_sin_conectar_ofrece_conectarlo(self):
        n = self.nucleo("desconectado")
        self.assertEqual(n._decir_agenda("qué tengo hoy"),
                         "Su calendario no está conectado. ¿Lo conecto?")
        self.assertEqual(n.confirmaciones.solicitar.call_args.kwargs["accion"],
                         "conectar_servicio")

    def test_agenda_vacia(self):
        self.assertIn("No tiene nada en el calendario para mañana",
                      self.nucleo()._decir_agenda("qué tengo mañana"))

    def test_crear_pide_confirmacion_con_el_evento(self):
        from unittest.mock import patch
        n = self.nucleo()
        inicio = cal.ahora_local() + timedelta(days=3)
        nuevo = cal.EventoNuevo("Dentista", inicio, inicio + timedelta(hours=1))
        with patch.object(cal, "entender_evento", return_value=nuevo), \
                patch("proveedores.llm.remoto.RemotoChatProvider"):
            pregunta = n._pedir_crear_evento("agéndame el dentista el jueves")
        self.assertTrue(pregunta.startswith("¿Agendo «Dentista»"))
        crear = n.confirmaciones.solicitar.call_args.kwargs["ejecutar"]
        self.assertTrue(crear().startswith("Listo, señor. «Dentista» quedó en su calendario"))
        self.assertEqual(n._conexiones.cuenta.pedidos[-1][0], "POST")

    def test_pregunta_el_nombre_y_la_siguiente_frase_lo_completa(self):
        from unittest.mock import patch
        n = self.nucleo()
        inicio = cal.ahora_local() + timedelta(days=3)
        falta = cal.FaltaDato("¿Cómo llamo al evento del jueves a las 2 y media de la tarde?",
                              "nombre", evento=cal.EventoNuevo("", inicio, inicio + timedelta(hours=1)))
        with patch.object(cal, "entender_evento", side_effect=falta), \
                patch("proveedores.llm.remoto.RemotoChatProvider"):
            pregunta = n._pedir_crear_evento("agéndame un evento para el jueves a las 2:30")
        self.assertEqual(pregunta, "¿Cómo llamo al evento del jueves a las 2 y media de la tarde?")
        n.confirmaciones.solicitar.assert_not_called()
        self.assertTrue(n._responder_evento_en_curso("reunión con el profe"))
        self.assertTrue(n.speak.call_args[0][0].startswith("¿Agendo «Reunión con el profe»"))
        # Ya respondida, la siguiente frase es una orden normal.
        self.assertFalse(n._responder_evento_en_curso("qué hora es"))

    def test_falta_la_fecha_y_la_respuesta_completa_la_orden(self):
        from unittest.mock import patch
        n = self.nucleo()
        inicio = cal.ahora_local() + timedelta(days=3)
        nuevo = cal.EventoNuevo("Dentista", inicio, inicio + timedelta(hours=1))
        frases = []

        def entender(prov, frase, **_):
            frases.append(frase)
            if len(frases) == 1:
                raise cal.FaltaDato("¿Para cuándo agendo «Dentista»?", "fecha", titulo="Dentista")
            return nuevo
        with patch.object(cal, "entender_evento", side_effect=entender), \
                patch("proveedores.llm.remoto.RemotoChatProvider"):
            self.assertEqual(n._pedir_crear_evento("agéndame el dentista"),
                             "¿Para cuándo agendo «Dentista»?")
            self.assertTrue(n._responder_evento_en_curso("el jueves a las 4"))
        self.assertEqual(frases[1], "agéndame el dentista. el jueves a las 4")
        self.assertTrue(n.speak.call_args[0][0].startswith("¿Agendo «Dentista»"))

    def test_cancelar_o_tardar_no_agenda(self):
        n = self.nucleo()
        inicio = cal.ahora_local() + timedelta(days=1)
        evento = cal.EventoNuevo("", inicio, inicio + timedelta(hours=1))
        n._evento_en_curso = {"falta": "nombre", "evento": evento, "frase": "x",
                              "ts": time.time()}
        self.assertTrue(n._responder_evento_en_curso("olvídalo"))
        n.speak.assert_called_once_with("De acuerdo, no lo agendo.")
        n._evento_en_curso = {"falta": "nombre", "evento": evento, "frase": "x",
                              "ts": time.time() - 600}
        self.assertFalse(n._responder_evento_en_curso("reunión"))
        n.confirmaciones.solicitar.assert_not_called()

    def test_desde_el_movil_no_crea(self):
        self.assertEqual(self.nucleo()._pedir_crear_evento("agéndame algo", desde_modulo=True),
                         "Eso solo se puede hacer desde el equipo.")

    def test_el_aviso_de_un_evento_es_urgente(self):
        from unittest.mock import patch
        n = self.nucleo()
        with patch("threading.Thread"):
            n._avisar_evento("En 10 minutos tiene Dentista.", "evento:a", "a")
        n.speak.assert_called_once_with("En 10 minutos tiene Dentista.")

    def test_que_hay_en_la_agenda_no_es_del_centinela(self):
        n = self.nucleo()
        self.assertFalse(n._responder_avisos("qué hay en mi agenda"))
        self.assertFalse(n._responder_avisos("qué hay mañana"))
        self.assertTrue(n._responder_avisos("¿Qué hay, señor?"))

class PruebaFechasLocales(unittest.TestCase):
    """La fecha exacta la calcula el código, no el modelo."""

    def inicio(self, dia="", hora="", en_minutos=0):
        return cal.resolver_inicio(dia, hora, en_minutos, AHORA)

    def test_relativas(self):
        self.assertEqual(self.inicio("mañana"), (datetime(2026, 12, 1, tzinfo=TZ), True))
        self.assertEqual(self.inicio("pasado mañana", "09:00")[0],
                         datetime(2026, 12, 2, 9, tzinfo=TZ))
        self.assertEqual(self.inicio("jueves", "14:30")[0],
                         datetime(2026, 12, 3, 14, 30, tzinfo=TZ))
        self.assertEqual(self.inicio(en_minutos=300)[0],
                         datetime(2026, 11, 30, 20, 20, tzinfo=TZ))

    def test_el_mismo_dia_de_la_semana_es_hoy_o_el_siguiente(self):
        self.assertEqual(self.inicio("lunes", "18:00")[0].date(), AHORA.date())
        self.assertEqual(self.inicio("lunes", "09:00")[0].date(),
                         AHORA.date() + timedelta(days=7))
        self.assertEqual(self.inicio("lunes")[0].date(), AHORA.date() + timedelta(days=7))

    def test_solo_la_hora(self):
        self.assertEqual(self.inicio(hora="18:00")[0].date(), AHORA.date())
        self.assertEqual(self.inicio(hora="10:00")[0].date(), AHORA.date() + timedelta(days=1))

    def test_un_anio_equivocado_no_cae_en_el_pasado(self):
        self.assertEqual(self.inicio("2025-12-15")[0].date().isoformat(), "2026-12-15")
        self.assertEqual(self.inicio("2026-01-10")[0].date().isoformat(), "2027-01-10")

    def test_sin_fecha(self):
        self.assertEqual(self.inicio(), (None, False))

    def test_hora_ilegible(self):
        with self.assertRaises(cal.ErrorEvento):
            self.inicio("mañana", "a las cuatro")

class PruebaRecordatorios(unittest.TestCase):
    def test_solo_el_dia_suena_a_las_9(self):
        r = cal.interpretar_evento('{"titulo": "Pagar la luz", "dia": "mañana", "hora": ""}',
                                   AHORA, recordatorio=True)
        self.assertEqual((r.inicio.date().isoformat(), r.inicio.hour), ("2026-12-01", 9))
        self.assertFalse(r.todo_el_dia)
        self.assertTrue(r.recordatorio)
        self.assertEqual(r.fin - r.inicio, timedelta(minutes=cal.RECORDATORIO_MIN))
        self.assertEqual(r.hecho(AHORA.date()),
                         "Listo, señor. Le recordaré pagar la luz mañana a las 9 de la mañana.")

    def test_dentro_de_5_horas(self):
        r = cal.interpretar_evento('{"titulo": "Llamar a mamá", "en_minutos": 300}',
                                   AHORA, recordatorio=True)
        self.assertEqual(r.inicio, datetime(2026, 11, 30, 20, 20, tzinfo=TZ))

    def test_lo_que_falta_se_pregunta_como_recordatorio(self):
        casos = {
            '{"titulo": "", "dia": ""}': ("todo", "¿Qué le recuerdo y cuándo?"),
            '{"titulo": "Llamar a mamá", "dia": ""}': ("fecha", "¿Cuándo le recuerdo llamar a mamá?"),
            '{"titulo": "", "dia": "mañana", "hora": "08:00"}':
                ("nombre", "¿Qué le recuerdo mañana a las 8 de la mañana?"),
            '{"titulo": "Llamar", "dia": "hoy", "hora": "10:00"}':
                ("fecha", "Hoy a las 10 de la mañana ya pasó. ¿Cuándo se lo recuerdo?"),
        }
        for respuesta, (falta, mensaje) in casos.items():
            with self.subTest(respuesta=respuesta):
                with self.assertRaises(cal.FaltaDato) as ctx:
                    cal.interpretar_evento(respuesta, AHORA, recordatorio=True)
                self.assertEqual((ctx.exception.falta, str(ctx.exception)), (falta, mensaje))

    def test_en_el_calendario_lleva_la_marca_y_el_aviso_del_movil(self):
        r = cal.interpretar_evento('{"titulo": "Llamar a mamá", "en_minutos": 60}',
                                   AHORA, recordatorio=True)
        cuenta = CuentaCalendario()
        cal.crear(cuenta, r)
        cuerpo = cuenta.pedidos[0][2]
        self.assertEqual(cuerpo["extendedProperties"], {"private": {"dark": "recordatorio"}})
        self.assertEqual(cuerpo["reminders"]["overrides"], [{"method": "popup", "minutes": 0}])

    def test_el_vigilante_lo_dice_a_su_hora_no_antes(self):
        def recordatorio(inicio):
            i = item("r", "Llamar a mamá", inicio)
            i["extendedProperties"] = {"private": {"dark": "recordatorio"}}
            return i
        cuenta = CuentaCalendario([recordatorio("2026-11-30T15:25:00-05:00")])
        dichos = []
        reloj = [AHORA]
        v = cal.VigilanteCalendario(cuenta, lambda t, c, i: dichos.append(t), activo=lambda: True,
                                    reloj=lambda: reloj[0], log=lambda *_: None)
        v.revisar()
        self.assertEqual(dichos, [])                     # faltan 5 minutos
        reloj[0] = AHORA + timedelta(minutes=5)
        v.revisar()
        v.revisar()
        self.assertEqual(dichos, ["Le recuerdo: llamar a mamá."])

    def test_el_nucleo_lo_crea_sin_preguntar(self):
        from unittest.mock import patch
        n = PruebaNucleoCalendario.nucleo(PruebaNucleoCalendario())
        inicio = cal.ahora_local() + timedelta(hours=5)
        r = cal.EventoNuevo("Llamar a mamá", inicio, inicio + timedelta(minutes=15),
                            recordatorio=True)
        with patch.object(cal, "entender_evento", return_value=r) as entender, \
                patch("proveedores.llm.remoto.RemotoChatProvider"):
            dicho = n._pedir_crear_evento("recuérdame llamar a mamá en 5 horas",
                                          recordatorio=True)
        self.assertTrue(entender.call_args.kwargs["recordatorio"])
        self.assertTrue(dicho.startswith("Listo, señor. Le recordaré llamar a mamá"))
        n.confirmaciones.solicitar.assert_not_called()
        self.assertEqual(n._conexiones.cuenta.pedidos[-1][0], "POST")

    def test_se_lo_dice_de_usted(self):
        def hecho(titulo):
            r = cal.EventoNuevo(titulo, AHORA + timedelta(hours=3),
                                AHORA + timedelta(hours=3, minutes=15), recordatorio=True)
            return r.hecho(AHORA.date())
        self.assertEqual(hecho("Acostarme a dormir"),
                         "Listo, señor. Le recordaré acostarse a dormir hoy a las 6:20 de la tarde.")
        self.assertIn("Le recordaré llamar a su mamá", hecho("Llamar a mi mamá"))
        self.assertIn("Le recordaré que tiene que estudiar física", hecho("Tengo que estudiar física"))
        self.assertIn("Le recordaré confirmar la cita", hecho("Confirmar la cita"))
        aviso = cal.frase_recordatorio(cal.Evento("r", "Ponerme la crema", AHORA, recordatorio=True))
        self.assertEqual(aviso, "Le recuerdo: ponerse la crema.")

    def test_frases(self):
        from nucleo.intenciones.gestor import _RE_CREAR_RECORDATORIO as re_r
        for texto, esperado in {
            "recuérdame llamar a mamá dentro de 5 horas": True,
            "recuérdame pagar la luz": True,
            "avísame en 20 minutos que saque la ropa": True,
            "ponme un recordatorio para mañana": True,
            "avísame si me escribe Ana": False,
            "recuérdame la tarea de física": False,
        }.items():
            with self.subTest(texto=texto):
                self.assertEqual(bool(re_r.search(texto)), esperado)

# ---------------------------------------------------------------- Contactos
from conexiones import contactos as ct  # noqa: E402


def persona(nombre, correos=(), telefonos=()):
    return {"person": {"names": [{"displayName": nombre}],
                       "emailAddresses": [{"value": c} for c in correos],
                       "phoneNumbers": [{"value": n} for n in telefonos]}}


class CuentaPeople:
    """Lo que la agenda usa de CuentaGoogle: `pedir` contra la People API."""

    def __init__(self, guardados=(), otros=()):
        self.datos = {"people:searchContacts": list(guardados), "otherContacts:search": list(otros)}
        self.pedidos = []

    def pedir(self, metodo, url, params=None, json=None):
        ruta = url.rsplit("/", 1)[1]
        self.pedidos.append((ruta, params["query"]))
        if not params["query"]:
            return {}
        q = ct._plano(params["query"])
        return {"results": [r for r in self.datos[ruta]
                            if any(q in ct._plano(x) for x in
                                   [r["person"]["names"][0]["displayName"],
                                    *[c["value"] for c in r["person"].get("emailAddresses", [])]])]}


class PruebaContactos(unittest.TestCase):
    def test_busca_guardados_y_otros_y_calienta_una_vez(self):
        cuenta = CuentaPeople([persona("Mamá", ["mama@x.com"], ["+57 300 123 4567"])],
                              [persona("Andrés Buriticá", ["aburitica@uni.edu"])])
        agenda = ct.Agenda(cuenta)
        self.assertEqual(agenda.correo_de("mamá"), ("Mamá", "mama@x.com"))
        self.assertEqual(agenda.correo_de("Andrés Buriticá"), ("Andrés Buriticá", "aburitica@uni.edu"))
        calentamientos = [p for p in cuenta.pedidos if p[1] == ""]
        self.assertEqual(len(calentamientos), 2)          # una vez por fuente

    def test_sin_tildes_y_solo_si_coincide(self):
        andres = ct.Contacto("Andrés Buriticá", ["aburitica@uni.edu"])
        self.assertTrue(ct.coincide("andres buritica", andres))
        self.assertFalse(ct.coincide("andres lopez", andres))
        cuenta = CuentaPeople([persona("Andrés López", ["al@x.com"])])
        self.assertIsNone(ct.Agenda(cuenta).correo_de("Andres Buritica"))

    def test_frases(self):
        mama = ct.Contacto("Mamá", ["mama@x.com"], ["+57 300 123 4567"])
        self.assertEqual(ct.frase_contacto([mama], "mamá", "correo"), "Mamá: su correo es mama@x.com.")
        self.assertEqual(ct.frase_contacto([mama], "mamá", "telefono"),
                         "Mamá: su número es más 57 30 01 23 45 67.")
        self.assertEqual(ct.frase_contacto([], "Zacarías", "todo"), "No encontré a Zacarías en sus contactos.")
        self.assertEqual(ct.frase_contacto([ct.Contacto("Ana")], "Ana", "telefono"),
                         "Ana: no tiene número guardado.")
        self.assertEqual(ct.que_pide("dame el número de Ana"), "telefono")
        self.assertEqual(ct.que_pide("cuál es el correo de Ana"), "correo")

    def test_al_escribir_un_correo_los_contactos_van_primero(self):
        import avisos.gmail as gm
        agenda = ct.Agenda(CuentaPeople([persona("Mamá", ["mama@x.com"])]))
        self.assertEqual(gm.direccion_de(CuentaCalendario(), "mamá", agenda=agenda),
                         ("Mamá", "mama@x.com"))

    def test_el_nucleo_responde_y_ofrece_conectar(self):
        from unittest.mock import Mock

        from nucleo.dark_nucleo import DarkNucleo

        n = DarkNucleo.__new__(DarkNucleo)
        n.confirmaciones = Mock()
        n.confirmaciones.solicitar.side_effect = lambda **k: k["pregunta"]
        n._conexiones = SimpleNamespace(estado=lambda s: "desconectado", activo=lambda s: False,
                                        cuenta=None)
        self.assertEqual(n._consultar_contacto("cuál es el correo de mi mamá"),
                         "Sus contactos no están conectados. ¿Los conecto?")
        cuenta = CuentaPeople([persona("Mamá", ["mama@x.com"], ["3001234567"])])
        n._conexiones = SimpleNamespace(estado=lambda s: "conectado", activo=lambda s: True,
                                        cuenta=cuenta)
        self.assertEqual(n._consultar_contacto("dame el número de mi mamá?"),
                         "Mamá: su número es 30 01 23 45 67.")

class CuentaPeopleEscribible(CuentaPeople):
    def __init__(self, *a, permiso=True, **k):
        super().__init__(*a, **k)
        self.permiso = permiso
        self.creados = []

    def tiene(self, alcances):
        return self.permiso

    def pedir(self, metodo, url, params=None, json=None):
        if metodo == "POST":
            self.creados.append(json)
            return {"resourceName": "people/c1"}
        return super().pedir(metodo, url, params=params, json=json)


def modelo(respuesta):
    prov = SimpleNamespace()
    prov.complete = lambda solicitud, timeout=None: SimpleNamespace(content=respuesta)
    return prov


class PruebaGuardarContacto(unittest.TestCase):
    def test_entender(self):
        c = ct.entender_contacto(modelo('{"nombre": "Pedro Gómez", "telefonos": ["300 123 4567"], '
                                        '"correos": []}'), "guarda a Pedro Gómez, su número es 300 123 4567")
        self.assertEqual((c.nombre, c.telefonos), ("Pedro Gómez", ["3001234567"]))
        # El correo dicho manda sobre el que copie el modelo.
        c = ct.entender_contacto(modelo('{"nombre": "Ana", "telefonos": [], "correos": ["an@uni.edu"]}'),
                                 "agrega a Ana con el correo ana arroba uni punto edu")
        self.assertEqual(c.correos, ["ana@uni.edu"])

    def test_un_numero_dictado_por_trozos_es_uno(self):
        c = ct.entender_contacto(modelo('{"nombre": "Pedro", "telefonos": ["301", "234", "56", "78"]}'),
                                 "guarda a Pedro, trescientos uno, doscientos treinta y cuatro…")
        self.assertEqual(c.telefonos, ["3012345678"])

    def test_lo_que_falta_se_pregunta(self):
        with self.assertRaises(ct.FaltaDatoContacto) as e:
            ct.entender_contacto(modelo('{"nombre": "Pedro", "telefonos": [], "correos": []}'), "guarda a Pedro")
        self.assertEqual(str(e.exception), "¿Qué número o correo le guardo a Pedro?")
        with self.assertRaises(ct.FaltaDatoContacto) as e:
            ct.entender_contacto(modelo('{"nombre": "", "telefonos": ["3001234567"]}'), "guarda 3001234567")
        self.assertEqual(e.exception.falta, "nombre")

    def test_crear_y_duplicados(self):
        cuenta = CuentaPeopleEscribible()
        nuevo = ct.Contacto("Pedro", ["p@x.com"], ["+573001234567"])
        ct.crear(cuenta, nuevo)
        self.assertEqual(cuenta.creados[0], {"names": [{"unstructuredName": "Pedro"}],
                                             "phoneNumbers": [{"value": "+573001234567"}],
                                             "emailAddresses": [{"value": "p@x.com"}]})
        self.assertTrue(ct.ya_guardado([ct.Contacto("pedro", [], ["300 123 4567"])], nuevo))
        self.assertFalse(ct.ya_guardado([ct.Contacto("Pedro López", [], ["3001234567"])], nuevo))
        self.assertEqual(ct.frase_guardar(ct.Contacto("Juan", [], ["3001234567"])),
                         "¿Guardo a Juan con el número 30 01 23 45 67?")

    def nucleo(self, cuenta):
        from unittest.mock import Mock

        from nucleo.confirmacion import AlmacenConfirmacion
        from nucleo.dark_nucleo import DarkNucleo

        n = DarkNucleo.__new__(DarkNucleo)
        n.confirmaciones = AlmacenConfirmacion()
        n._conexiones = SimpleNamespace(estado=lambda s: "conectado", activo=lambda s: True,
                                        cuenta=cuenta)
        n.speak = Mock()
        return n

    def test_sin_permiso_lo_pide_primero(self):
        n = self.nucleo(CuentaPeopleEscribible(permiso=False))
        self.assertEqual(n._guardar_contacto("guarda a Juan 3001234567"),
                         "Para guardar contactos necesito un permiso más en su cuenta de Google. ¿Se lo pido?")

    def test_confirma_y_guarda(self):
        from unittest.mock import patch
        cuenta = CuentaPeopleEscribible()
        n = self.nucleo(cuenta)
        juan = ct.Contacto("Juan", [], ["3001234567"])
        with patch.object(ct, "entender_contacto", return_value=juan), \
                patch("proveedores.llm.remoto.RemotoChatProvider"):
            pregunta = n._guardar_contacto("guarda este número 3001234567 como Juan")
        self.assertEqual(pregunta, "¿Guardo a Juan con el número 30 01 23 45 67?")
        self.assertEqual(cuenta.creados, [])
        self.assertEqual(n.confirmaciones.resolver("sí").mensaje,
                         "Listo, señor. Guardé a Juan en sus contactos.")
        self.assertEqual(len(cuenta.creados), 1)

    def test_falta_un_dato_y_la_siguiente_frase_lo_completa(self):
        from unittest.mock import patch
        n = self.nucleo(CuentaPeopleEscribible())
        frases = []

        def entender(prov, frase):
            frases.append(frase)
            if len(frases) == 1:
                raise ct.FaltaDatoContacto("¿Qué número o correo le guardo a Pedro?", "dato")
            return ct.Contacto("Pedro", [], ["3001234567"])
        with patch.object(ct, "entender_contacto", side_effect=entender), \
                patch("proveedores.llm.remoto.RemotoChatProvider"):
            self.assertEqual(n._guardar_contacto("guarda a Pedro"), "¿Qué número o correo le guardo a Pedro?")
            self.assertTrue(n._responder_contacto_en_curso("es el 300 123 4567"))
        self.assertEqual(frases[1], "guarda a Pedro. es el 300 123 4567")
        self.assertEqual(n.speak.call_args[0][0], "¿Guardo a Pedro con el número 30 01 23 45 67?")

    def test_solo_el_nombre_completa_sin_volver_a_preguntar(self):
        from unittest.mock import patch
        cuenta = CuentaPeopleEscribible()
        n = self.nucleo(cuenta)
        sin_nombre = ct.FaltaDatoContacto("¿Con qué nombre lo guardo?", "nombre",
                                          ct.Contacto("", [], ["3001234567"]))
        with patch.object(ct, "entender_contacto", side_effect=sin_nombre) as entender, \
                patch("proveedores.llm.remoto.RemotoChatProvider"):
            self.assertEqual(n._guardar_contacto("guarda el número 3001234567"),
                             "¿Con qué nombre lo guardo?")
            self.assertTrue(n._responder_contacto_en_curso("Guárdalo como Pedro"))
        self.assertEqual(entender.call_count, 1)          # la respuesta no vuelve al modelo
        self.assertEqual(n.speak.call_args[0][0], "¿Guardo a Pedro con el número 30 01 23 45 67?")
        self.assertEqual(n.confirmaciones.resolver("sí").mensaje,
                         "Listo, señor. Guardé a Pedro en sus contactos.")
        self.assertEqual(cuenta.creados[0]["names"], [{"unstructuredName": "Pedro"}])

    def test_solo_el_numero_completa_sin_modelo(self):
        from unittest.mock import patch
        n = self.nucleo(CuentaPeopleEscribible())
        sin_dato = ct.FaltaDatoContacto("¿Qué número o correo le guardo a Luis?", "dato",
                                        ct.Contacto("Luis"))
        with patch.object(ct, "entender_contacto", side_effect=sin_dato) as entender, \
                patch("proveedores.llm.remoto.RemotoChatProvider"):
            n._guardar_contacto("crea un contacto nuevo para mi primo Luis")
            self.assertTrue(n._responder_contacto_en_curso("su correo es luis arroba x punto com"))
        self.assertEqual(entender.call_count, 1)
        self.assertEqual(n.speak.call_args[0][0], "¿Guardo a Luis con el correo luis@x.com?")

    def test_nombre_de_respuesta(self):
        for dicho, nombre in (("Pedro", "Pedro"), ("guárdalo como Pedro Gómez", "Pedro Gómez"),
                              ("se llama María de la Cruz", "María de la Cruz"), ("ponle mamá", "Mamá")):
            self.assertEqual(ct.nombre_de_respuesta(dicho), nombre)

    def test_corregir_el_numero_antes_del_si(self):
        from unittest.mock import patch
        cuenta = CuentaPeopleEscribible()
        n = self.nucleo(cuenta)
        respuestas = [ct.Contacto("Juan", [], ["3001234567"]), ct.Contacto("Juan", [], ["3011234567"])]
        with patch.object(ct, "entender_contacto", side_effect=respuestas), \
                patch("proveedores.llm.remoto.RemotoChatProvider"):
            n._guardar_contacto("guarda a Juan 3001234567")
            self.assertFalse(n._responder_contacto_en_curso("sí"))      # eso es para la confirmación
            self.assertTrue(n._responder_contacto_en_curso("no, el número es 301 123 4567"))
        self.assertEqual(n.speak.call_args[0][0], "¿Guardo a Juan con el número 30 11 23 45 67?")
        self.assertEqual(n.confirmaciones.resolver("sí").mensaje,
                         "Listo, señor. Guardé a Juan en sus contactos.")
        self.assertEqual(cuenta.creados[0]["phoneNumbers"], [{"value": "3011234567"}])

# ---------------------------------------------------------------- Drive
from conexiones import drive as dr  # noqa: E402

DOC = "application/vnd.google-apps.document"
SLIDES = "application/vnd.google-apps.presentation"


def archivo(id_, nombre, tipo=DOC, texto=""):
    return {"id": id_, "name": nombre, "mimeType": tipo, "webViewLink": f"https://drive/{id_}",
            "modifiedTime": "2026-11-30T10:00:00Z", "_texto": texto}


class CuentaDrive:
    def __init__(self, *archivos):
        self.archivos = list(archivos)
        self.consultas = []

    def pedir(self, metodo, url, como_texto=False, params=None, json=None):
        if url.endswith("/export") or (params or {}).get("alt") == "media":
            id_ = url.split("/files/")[1].split("/")[0]
            return next(a["_texto"] for a in self.archivos if a["id"] == id_)
        q = params["q"]
        self.consultas.append(q)
        campo = "fullText" if "fullText" in q else "name"
        grupos = re.findall(r"\(([^()]*)\)", q)
        def cumple(a):
            donde = dr._plano(a["name"] if campo == "name" else a["name"] + " " + a["_texto"])
            return all(any(dr._plano(v) in donde for v in re.findall(r"'([^']*)'", g)) for g in grupos)
        return {"files": [a for a in self.archivos if cumple(a)]}


class PruebaDrive(unittest.TestCase):
    def test_terminos(self):
        self.assertEqual(dr.terminos("abre mi presentación del proyecto final"),
                         (["proyecto", "final"], SLIDES))
        self.assertEqual(dr.terminos("de qué trata mi informe de física")[0], ["informe", "física"])

    def test_busca_sin_tildes_y_prefiere_el_tipo(self):
        cuenta = CuentaDrive(archivo("1", "Proyecto final (notas)"),
                             archivo("2", "Proyecto final", SLIDES))
        encontrados = dr.buscar(cuenta, "abre mi presentación del proyecto final")
        self.assertEqual([a.id for a in encontrados], ["2", "1"])
        self.assertIn("física", dr._consulta(["fisica"], "name"))

    def test_si_el_nombre_no_esta_busca_el_contenido_y_quita_genericos(self):
        cuenta = CuentaDrive(archivo("3", "Laboratorio de física"))
        self.assertEqual(dr.buscar(cuenta, "ábreme el informe de física")[0].nombre,
                         "Laboratorio de física")
        cuenta = CuentaDrive(archivo("4", "Acta 12", texto="reunión de presupuesto"))
        self.assertEqual(dr.buscar(cuenta, "busca presupuesto en drive")[0].id, "4")

    def test_frase_abrir(self):
        a = [dr._archivo_de(archivo("1", "Tesis")), dr._archivo_de(archivo("2", "Tesis v2"))]
        self.assertEqual(dr.frase_abrir(a, "abre la tesis"), "Abriendo «Tesis». También encontré «Tesis v2».")
        self.assertEqual(dr.frase_abrir([], "abre la tesis de química"), "No encontré «tesis química» en su Drive.")

    def nucleo(self, cuenta):
        from unittest.mock import Mock

        from nucleo.dark_nucleo import DarkNucleo

        n = DarkNucleo.__new__(DarkNucleo)
        n.confirmaciones = Mock()
        n.confirmaciones.solicitar.side_effect = lambda **k: k["pregunta"]
        n._conexiones = SimpleNamespace(estado=lambda s: "conectado", activo=lambda s: True,
                                        cuenta=cuenta)
        return n

    def test_abrir_abre_el_navegador(self):
        from unittest.mock import patch
        n = self.nucleo(CuentaDrive(archivo("1", "Tesis")))
        with patch("webbrowser.open", return_value=True) as abrir:
            self.assertEqual(n._abrir_drive("abre la tesis"), "Abriendo «Tesis».")
        abrir.assert_called_once_with("https://drive/1")

    def test_resumir_y_luego_ese_documento(self):
        from unittest.mock import patch
        n = self.nucleo(CuentaDrive(archivo("1", "Acta de reunión", texto="Se aprobó el presupuesto.")))
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(dr, "resumir", return_value="Se aprobó el presupuesto.") as resumir:
            self.assertEqual(n._resumir_drive("resúmeme el acta de la reunión"),
                             "«Acta de reunión»: Se aprobó el presupuesto.")
            n._resumir_drive("resúmeme ese documento")
        self.assertEqual(resumir.call_args.args[1].nombre, "Acta de reunión")

    def test_un_pdf_se_abre_pero_no_se_lee(self):
        n = self.nucleo(CuentaDrive(archivo("9", "Factura", "application/pdf")))
        from unittest.mock import patch
        with patch("proveedores.llm.remoto.RemotoChatProvider"):
            self.assertEqual(n._resumir_drive("resúmeme la factura en drive"),
                             "«Factura» es un PDF; todavía no puedo leer ese tipo de archivo, pero puedo abrirlo.")

    def test_sin_conectar_lo_ofrece(self):
        n = self.nucleo(CuentaDrive())
        n._conexiones = SimpleNamespace(estado=lambda s: "desconectado", activo=lambda s: False, cuenta=None)
        self.assertEqual(n._abrir_drive("abre la tesis"), "Su Drive no está conectado. ¿Lo conecto?")

class CuentaSubida:
    """Drive de subida simulado: crea la carpeta y recibe archivos."""

    def __init__(self, permiso=True, estado=None):
        self.permiso = permiso
        self.almacen = estado
        self.pedidos = []

    def tiene(self, alcances):
        return self.permiso

    def pedir(self, metodo, url, params=None, json=None, data=None, cabeceras=None,
              como_respuesta=False, **_):
        self.pedidos.append((metodo, url, params, json, data, cabeceras))
        if como_respuesta:
            return SimpleNamespace(headers={"Location": "https://subida/123"})
        if url == "https://subida/123":
            return {"id": "f1", "name": "foto.jpg", "mimeType": "image/jpeg",
                    "webViewLink": "https://drive/f1", "modifiedTime": "2026-12-01T10:00:00Z"}
        if json and json.get("mimeType", "").endswith("folder"):
            return {"id": "carpeta1"}
        return {}


class PruebaSubirDrive(Base):
    def setUp(self):
        super().setUp()
        self.foto = pathlib.Path(self.tmp.name) / "foto de Ana 2024.jpg"
        self.foto.write_bytes(b"\xff\xd8" + b"0" * 2048)

    def test_rutas_y_tamanos(self):
        self.assertEqual(dr.rutas_en(r"sube a drive los archivos C:\a\informe final.pdf y C:\b\notas.txt"),
                         [r"C:\a\informe final.pdf", r"C:\b\notas.txt"])
        self.assertEqual(dr.tamano_legible(2_400_000), "2,3 MB")
        self.assertEqual(dr.tamano_legible(2048), "2 KB")

    def test_la_carpeta_se_crea_una_vez_y_se_recuerda(self):
        cuenta = CuentaSubida(estado=self.estado)
        self.assertEqual(dr.carpeta_propia(cuenta, self.estado), "carpeta1")
        self.assertEqual(dr.carpeta_propia(cuenta, self.estado), "carpeta1")
        creaciones = [p for p in cuenta.pedidos if p[3] and p[3].get("name") == dr.CARPETA]
        self.assertEqual(len(creaciones), 1)
        # Guardar el estado de la cuenta no borra la carpeta recordada.
        self.estado.guardar(activos=["drive"])
        self.assertEqual(self.estado.leer_extra("carpeta_drive"), "carpeta1")

    def test_subida_reanudable(self):
        cuenta = CuentaSubida()
        subido = dr.subir(cuenta, str(self.foto), "carpeta1")
        inicio, envio = cuenta.pedidos[0], cuenta.pedidos[1]
        self.assertEqual(inicio[2], {"uploadType": "resumable"})
        self.assertEqual(inicio[3], {"name": "foto de Ana 2024.jpg", "parents": ["carpeta1"]})
        self.assertEqual(inicio[5]["X-Upload-Content-Type"], "image/jpeg")
        self.assertEqual((envio[0], envio[1], len(envio[4])), ("PUT", "https://subida/123", 2050))
        self.assertEqual(subido.nombre, "foto.jpg")

    def nucleo(self, cuenta):
        from unittest.mock import Mock

        from nucleo.confirmacion import AlmacenConfirmacion
        from nucleo.dark_nucleo import DarkNucleo

        n = DarkNucleo.__new__(DarkNucleo)
        n.confirmaciones = AlmacenConfirmacion()
        n._conexiones = SimpleNamespace(estado=lambda s: "conectado", activo=lambda s: True,
                                        cuenta=cuenta)
        n.speak = Mock()
        return n

    def test_confirma_y_sube_a_su_carpeta(self):
        from unittest.mock import patch
        cuenta = CuentaSubida(estado=self.estado)
        n = self.nucleo(cuenta)
        pregunta = n._subir_drive(f"súbelo a Drive el archivo {self.foto}")
        self.assertEqual(pregunta, "¿Subo «foto de Ana 2024.jpg» (2 KB) a su Drive, en la carpeta D.A.R.K.?")
        # Antes del «sí» solo se mira el espacio libre: nada se crea ni se sube.
        self.assertEqual([p[0] for p in cuenta.pedidos], ["GET"])

        class HiloInmediato:
            def __init__(self, target, **_):
                self.target = target

            def start(self):
                self.target()
        with patch("threading.Thread", HiloInmediato):
            self.assertEqual(n.confirmaciones.resolver("sí").mensaje, "Subiendo a su Drive.")
        n.speak.assert_called_with("Listo, señor. «foto.jpg» ya está en su Drive, en la carpeta D.A.R.K.")

    def test_lo_que_falta_o_no_existe(self):
        n = self.nucleo(CuentaSubida())
        self.assertIn("Arrástrelo al menú de archivos", n._subir_drive("sube esta foto a la nube"))
        self.assertEqual(n._subir_drive(r"sube a drive C:\no\existe\nada.jpg"),
                         "No encuentro el archivo «nada.jpg» en el equipo.")

    def test_sin_espacio_lo_dice_antes_de_preguntar(self):
        cuenta = CuentaSubida()
        cuenta.pedir_original = cuenta.pedir

        def pedir(metodo, url, **k):
            if url.endswith("/about"):
                return {"storageQuota": {"limit": str(15 * 1024 ** 3), "usage": str(15 * 1024 ** 3)}}
            return cuenta.pedir_original(metodo, url, **k)
        cuenta.pedir = pedir
        n = self.nucleo(cuenta)
        dicho = n._subir_drive(f"súbelo a Drive el archivo {self.foto}")
        self.assertEqual(dicho, "Su almacenamiento de Google está lleno: le quedan cero bytes de 15 GB, "
                                "y el archivo ocupa 2 KB. Libere espacio en Drive, Gmail o Fotos y "
                                "vuelva a intentarlo.")
        self.assertFalse(n.confirmaciones.hay_pendiente())

    def test_el_rechazo_por_espacio_se_dice_claro(self):
        from conexiones.google import motivo_403
        lleno = {"error": {"code": 403, "errors": [{"reason": "storageQuotaExceeded"}]}}
        self.assertIn("almacenamiento de Google está lleno", motivo_403(SimpleNamespace(json=lambda: lleno)))

    def test_el_nombre_conserva_sus_mayusculas(self):
        n = self.nucleo(CuentaSubida())
        pregunta = n._subir_drive(f"súbelo a drive el archivo {str(self.foto).lower()}")
        self.assertIn("«foto de Ana 2024.jpg»", pregunta)

    def test_sin_permiso_lo_pide(self):
        n = self.nucleo(CuentaSubida(permiso=False))
        self.assertEqual(n._subir_drive(f"súbelo a Drive el archivo {self.foto}"),
                         "Para subir archivos a su Drive necesito un permiso más en su cuenta de "
                         "Google. ¿Se lo pido?")



if __name__ == "__main__":
    unittest.main()
