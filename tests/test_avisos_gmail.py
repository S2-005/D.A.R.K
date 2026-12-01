"""Gmail como fuente de avisos: vigilancia sobre la cuenta de Google compartida."""
import pathlib
import sys
import unittest
from types import SimpleNamespace

RAIZ = pathlib.Path(__file__).resolve().parents[1]
DARK_PYTHON = RAIZ / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from avisos.clasificador import Clasificador  # noqa: E402
from avisos.gmail import CONSULTA, VigilanteGmail, como_notificacion, remitente  # noqa: E402


def correo(de, asunto, extracto):
    return {"snippet": extracto, "payload": {"headers": [
        {"name": "From", "value": de}, {"name": "Subject", "value": asunto}]}}


class CuentaFalsa:
    """Lo que el vigilante usa de CuentaGoogle: `pedir`."""

    def __init__(self):
        self.mensajes = {}
        self.pedidos = []

    def pedir(self, metodo, url, params=None):
        self.pedidos.append((metodo, url, params))
        if url.endswith("/messages"):
            return {"messages": [{"id": i} for i in self.mensajes]}
        return self.mensajes[url.rsplit("/", 1)[1]]


class PruebaVigilante(unittest.TestCase):
    def test_lo_que_ya_estaba_no_se_avisa_y_lo_nuevo_si(self):
        cuenta = CuentaFalsa()
        cuenta.mensajes = {"viejo": correo("Temu <x@temu.com>", "Oferta", "90%")}
        entregadas = []
        v = VigilanteGmail(cuenta, entregadas.append, activo=lambda: True, log=lambda *_: None)
        self.assertEqual(v.revisar(), [])
        cuenta.mensajes["nuevo"] = correo('"Ana Torres" <ana@uni.edu>', "Examen",
                                          "Se mueve al jueves")
        nuevas = v.revisar()
        self.assertEqual(v.revisar(), [])
        self.assertEqual([n.titulo for n in nuevas], ["Ana Torres"])
        self.assertEqual(entregadas, nuevas)
        self.assertIn("Examen", nuevas[0].cuerpo)
        self.assertEqual(cuenta.pedidos[0][2]["q"], CONSULTA)
        self.assertIn("-category:promotions", CONSULTA)

    def test_sin_conector_no_arranca(self):
        v = VigilanteGmail(CuentaFalsa(), lambda n: None, activo=lambda: False,
                           log=lambda *_: None)
        self.assertFalse(v.iniciar())

    def test_remitente(self):
        self.assertEqual(remitente('"Ana" <a@b.c>'), "Ana")
        self.assertEqual(remitente("<a@b.c>"), "a@b.c")
        self.assertEqual(remitente("a@b.c"), "a@b.c")

    def test_codigo_por_correo_es_urgente(self):
        n = como_notificacion(correo("Google <no-reply@google.com>",
                                     "Código de verificación", "Tu código es 482913"))
        v = Clasificador(None)(n)
        self.assertTrue(v.urgente)
        self.assertEqual(v.frase, "Llegó un código de acceso por Gmail.")

    def test_sin_groq_un_correo_se_avisa(self):
        v = Clasificador(None)(como_notificacion(correo("Ana <a@b.c>", "Hola", "qué tal")))
        self.assertTrue(v.importante)
        self.assertEqual(v.frase, "Tiene un correo de Ana.")

# ================================================================ por voz
import base64  # noqa: E402
import email  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402
from unittest.mock import Mock, patch  # noqa: E402

import avisos.gmail as gm  # noqa: E402


def b64(texto):
    return base64.urlsafe_b64encode(texto.encode()).decode().rstrip("=")


def mensaje(id_, de, asunto, cuerpo="", fecha="Mon, 30 Nov 2026 10:12:00 -0500"):
    return {
        "id": id_, "threadId": "h" + id_, "snippet": cuerpo[:40],
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [{"name": "From", "value": de}, {"name": "Subject", "value": asunto},
                        {"name": "Date", "value": fecha},
                        {"name": "Message-ID", "value": f"<{id_}@mail>"}],
            "parts": [{"mimeType": "text/plain", "body": {"data": b64(cuerpo)}},
                      {"mimeType": "text/html", "body": {"data": b64("<p>html</p>")}}],
        },
    }


class Buzon:
    """Lo que el Núcleo usa de CuentaGoogle contra Gmail."""

    def __init__(self, *mensajes):
        self.mensajes = {m["id"]: m for m in mensajes}
        self.pedidos = []

    def pedir(self, metodo, url, params=None, json=None):
        self.pedidos.append((metodo, url, params, json))
        if url.endswith("/messages/send"):
            return {"id": "enviado"}
        if url.endswith("/messages"):
            return {"messages": [{"id": i} for i in self.mensajes]}
        return self.mensajes[url.rsplit("/", 1)[1]]


ANA = mensaje("1", '"Ana Torres" <ana@uni.edu>', "Examen",
              "Hola, el examen se mueve al jueves.\n\n--\nAna")
UNI = mensaje("2", "Universidad <info@uni.edu>", "Matrícula", "Abre la matrícula el lunes.")


class PruebaCorreoPorVoz(unittest.TestCase):
    def test_buscar_y_leer(self):
        cuenta = Buzon(ANA, UNI)
        correos = gm.buscar(cuenta, "in:inbox")
        self.assertEqual([c.remitente for c in correos], ["Ana Torres", "Universidad"])
        self.assertEqual(correos[0].message_id, "<1@mail>")
        leido = gm.leer(cuenta, "1")
        self.assertEqual(leido.cuerpo, "Hola, el examen se mueve al jueves.")

    def test_limpia_citas_y_html(self):
        texto = "Perfecto.\n\nEl lun, 30 nov 2026 a las 10:00, Samuel <s@x.com> escribió:\n> hola"
        self.assertEqual(gm.limpiar_cuerpo(texto), "Perfecto.")
        self.assertEqual(gm.limpiar_cuerpo("", "<p>Hola&nbsp;<b>Ana</b></p>"), "Hola Ana")

    def test_frase_lista(self):
        ahora = datetime(2026, 11, 30, 20, 0, tzinfo=timezone(timedelta(hours=-5)))
        correos = gm.buscar(Buzon(ANA, UNI), "x")
        frase = gm.frase_lista(correos, "nada", ahora)
        self.assertTrue(frase.startswith("Tiene 2 correos. 1, de Ana Torres, «Examen», hoy a las 10:12;"))
        self.assertTrue(frase.endswith("¿Cuál le leo?"))
        self.assertEqual(gm.frase_lista([], "No tiene correos nuevos."), "No tiene correos nuevos.")

    def test_lectura_corta_tal_cual(self):
        correo = gm.leer(Buzon(ANA), "1")
        self.assertEqual(gm.frase_lectura(correo),
                         "Ana Torres le escribe sobre «Examen». Dice: Hola, el examen se mueve al jueves.")

    def test_lectura_larga_resumida(self):
        correo = gm.leer(Buzon(mensaje("3", "Ana <a@b.c>", "Proyecto", "palabra " * 200)), "3")
        prov = Mock()
        prov.complete.return_value = SimpleNamespace(content="Ana pide el informe antes del viernes.")
        self.assertEqual(gm.frase_lectura(correo, prov),
                         "Ana le escribe sobre «Proyecto». En resumen: Ana pide el informe antes del viernes.")

    def test_elegir_de_la_lista(self):
        correos = gm.buscar(Buzon(ANA, UNI), "x")
        self.assertEqual(gm.elegido_de("léeme el segundo", correos).remitente, "Universidad")
        self.assertEqual(gm.elegido_de("el de ana", correos).remitente, "Ana Torres")
        self.assertIsNone(gm.elegido_de("qué hora es", correos))

    def test_general_no_gasta_el_modelo(self):
        prov = Mock()
        q, general = gm.consulta_de("tengo correos nuevos", prov)
        self.assertTrue(general)
        self.assertIn("is:unread", q)
        prov.complete.assert_not_called()
        self.assertEqual(gm.consulta_de("busca el correo de la universidad")[0], "from:(universidad)")
        self.assertEqual(gm.consulta_de("Ana me mandó un correo", prov), ("from:(Ana)", False))
        self.assertEqual(gm.consulta_de("me escribió Pedro", prov)[0], "from:(Pedro)")
        self.assertTrue(gm.consulta_de("alguien me mandó un correo", prov)[1])

    def test_la_conversacion_con_alguien(self):
        frase = "busca mi ultimo correo con Andres Buritica y dime de que trataba"
        self.assertEqual(gm.consulta_de(frase),
                         ('from:"Andres Buritica" OR to:"Andres Buritica"', False))
        self.assertEqual(gm.consulta_de("dark dime de que fue mi ultimo correo con andres buritica")[0],
                         'from:"andres buritica" OR to:"andres buritica"')
        self.assertEqual(gm.consulta_de("qué me escribió Andrés en su último correo")[0],
                         "from:(Andrés)")
        for frase in ("dime de que fue mi ultimo correo", "de qué se trataba", "qué decía",
                      "resúmeme el correo de Ana", "dime de qué trataba"):
            self.assertTrue(gm.pide_resumen(frase), frase)
        self.assertFalse(gm.pide_resumen("léeme el correo de Ana"))
        # «de qué trataba» no es un remitente.
        self.assertEqual(gm.consulta_de("de qué trataba el correo de la universidad")[0],
                         "from:(universidad)")

    def test_un_correo_enviado_por_el_usuario(self):
        enviado = mensaje("4", "Samuel <s@x.com>", "Informe", "Te envío el informe del proyecto.")
        enviado["labelIds"] = ["SENT"]
        enviado["payload"]["headers"].append({"name": "To", "value": "Andrés <a@b.c>"})
        correo = gm.leer(Buzon(enviado), "4")
        self.assertTrue(correo.enviado)
        self.assertEqual(gm.frase_lectura(correo),
                         "Usted le escribió a Andrés sobre «Informe». Dice: Te envío el informe del proyecto.")

    def test_si_pide_de_que_trata_se_resume_aunque_no_sea_largo(self):
        correo = gm.leer(Buzon(mensaje("5", "Ana <a@b.c>", "Viaje", "texto " * 40)), "5")
        prov = Mock()
        prov.complete.return_value = SimpleNamespace(content="Propone viajar en enero.")
        self.assertIn("Dice:", gm.frase_lectura(correo, prov))
        self.assertIn("En resumen: Propone viajar en enero.", gm.frase_lectura(correo, prov, resumir=True))

    def test_enviar_en_el_mismo_hilo(self):
        cuenta = Buzon(ANA)
        correo = gm.leer(cuenta, "1")
        gm.enviar_respuesta(cuenta, correo, "Hola Ana, perfecto, ahí estaré.")
        _, _, _, cuerpo = cuenta.pedidos[-1]
        self.assertEqual(cuerpo["threadId"], "h1")
        raw = base64.urlsafe_b64decode(cuerpo["raw"] + "=" * (-len(cuerpo["raw"]) % 4))
        m = email.message_from_bytes(raw)
        self.assertEqual((m["To"], m["Subject"], m["In-Reply-To"]), ("ana@uni.edu", "Re: Examen", "<1@mail>"))
        self.assertIn("ahí estaré", m.get_payload(decode=True).decode())


def enviado_a(id_, para, asunto="Clase", cuerpo="Hola"):
    m = mensaje(id_, "Samuel Pérez <samuel@x.com>", asunto, cuerpo)
    m["labelIds"] = ["SENT"]
    m["payload"]["headers"].append({"name": "To", "value": para})
    return m


class PruebaCorreoNuevo(unittest.TestCase):
    def test_la_direccion_sale_de_sus_correos(self):
        recibido = mensaje("7", '"Andrés Buriticá" <aburitica@uni.edu>', "Notas")
        self.assertEqual(gm.direccion_de(Buzon(recibido), "Andres Buritica"),
                         ("Andrés Buriticá", "aburitica@uni.edu"))
        enviado = enviado_a("8", "Andrés Buriticá <andres.b@uni.edu>")
        self.assertEqual(gm.direccion_de(Buzon(enviado), "andres buritica"),
                         ("Andrés Buriticá", "andres.b@uni.edu"))

    def test_no_adivina_una_direccion(self):
        otro = mensaje("9", "Andrés López <al@x.com>", "Hola")
        self.assertIsNone(gm.direccion_de(Buzon(otro), "Andres Buritica"))
        self.assertIsNone(gm.direccion_de(Buzon(), "Andres Buritica"))
        self.assertEqual(gm.direccion_de(Buzon(), "ana@x.com"), ("ana@x.com", "ana@x.com"))

    def test_variantes_de_tilde_en_la_busqueda(self):
        q = gm.con_variantes('from:"Andres Buritica" OR to:"Andres Buritica"')
        self.assertIn("from:(andres OR ándres OR andrés)", q)
        self.assertIn("buriticá", q)
        self.assertEqual(gm.con_variantes("from:ana@x.com in:inbox"), "from:ana@x.com in:inbox")
        self.assertEqual(gm.con_nombre_real("Estimado Andres, gracias. andres", "Andrés Buriticá"),
                         "Estimado Andrés, gracias. andrés")

    def test_direccion_dictada_o_escrita(self):
        self.assertEqual(gm.direccion_hablada("escríbele a ana punto perez arroba gmail punto com que sí"),
                         "escríbele a ana.perez@gmail.com que sí")
        self.assertEqual(gm.direccion_en("dale las gracias a Example@Gmail.com por todo"),
                         "example@gmail.com")
        self.assertEqual(gm.direccion_en("juan guion bajo p arroba uni punto edu punto co"),
                         "juan_p@uni.edu.co")
        self.assertEqual(gm.direccion_en("dale las gracias a Pedro"), "")

    def test_con_direccion_usa_su_nombre_si_se_conocen(self):
        conocido = mensaje("7", '"Andrés Buriticá" <aburitica@uni.edu>', "Notas")
        self.assertEqual(gm.direccion_de(Buzon(conocido), "aburitica@uni.edu"),
                         ("Andrés Buriticá", "aburitica@uni.edu"))
        self.assertEqual(gm.direccion_de(Buzon(), "nuevo@x.com"), ("nuevo@x.com", "nuevo@x.com"))

    def test_firma_con_su_nombre(self):
        self.assertEqual(gm.nombre_usuario(Buzon(enviado_a("8", "a@b.c"))), "Samuel Pérez")

    def test_redactar_y_enviar(self):
        prov = Mock()
        prov.complete.return_value = SimpleNamespace(content=(
            '{"para": "Andres Buritica", "asunto": "Gracias por las clases", '
            '"cuerpo": "Hola Andrés,\\n\\nGracias por este año.\\n\\nUn abrazo,\\nSamuel Pérez"}'))
        borrador = gm.redactar_nuevo(prov, "redáctale un correo a Andres Buritica agradeciéndole",
                                     "Samuel Pérez")
        self.assertEqual(borrador["asunto"], "Gracias por las clases")
        self.assertIn("Samuel Pérez", prov.complete.call_args.args[0].messages[0]["content"])
        cuenta = Buzon()
        gm.enviar_nuevo(cuenta, "aburitica@uni.edu", borrador["asunto"], borrador["cuerpo"])
        raw = cuenta.pedidos[-1][3]["raw"]
        m = email.message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        self.assertEqual((m["To"], m["Subject"]), ("aburitica@uni.edu", "Gracias por las clases"))
        self.assertNotIn("threadId", cuenta.pedidos[-1][3])


class PruebaNucleoCorreo(unittest.TestCase):
    def nucleo(self, cuenta, estado="conectado"):
        from nucleo.dark_nucleo import DarkNucleo

        n = DarkNucleo.__new__(DarkNucleo)
        n._conexiones = SimpleNamespace(estado=lambda s: estado, cuenta=cuenta)
        n.confirmaciones = Mock()
        n.confirmaciones.solicitar.side_effect = lambda **k: k["pregunta"]
        n.speak = Mock()
        return n

    def test_sin_conectar_ofrece_conectarlo(self):
        n = self.nucleo(Buzon(), "desconectado")
        self.assertEqual(n._revisar_correo("tengo correos nuevos"),
                         "Su correo no está conectado. ¿Lo conecto?")

    def test_lista_y_luego_elige(self):
        n = self.nucleo(Buzon(ANA, UNI))
        with patch("proveedores.llm.remoto.RemotoChatProvider"):
            self.assertTrue(n._revisar_correo("tengo correos nuevos").startswith("Tiene 2 correos."))
            self.assertFalse(n._responder_seleccion_correo("abre youtube"))
            self.assertTrue(n._responder_seleccion_correo("léeme el segundo"))
        self.assertTrue(n.speak.call_args[0][0].startswith("Universidad le escribe sobre «Matrícula»."))

    def test_responder_lee_la_respuesta_y_la_envia_con_un_si(self):
        cuenta = Buzon(ANA, UNI)
        n = self.nucleo(cuenta)
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "redactar_respuesta", return_value="Hola Ana, sí voy. Saludos."):
            pregunta = n._responder_correo("contéstale a Ana que sí voy")
        self.assertEqual(pregunta, "Le respondería a Ana Torres: «Hola Ana, sí voy. Saludos.». ¿Lo envío?")
        self.assertFalse(any(u.endswith("/send") for _, u, _, _ in cuenta.pedidos))
        enviar = n.confirmaciones.solicitar.call_args.kwargs["ejecutar"]
        self.assertEqual(enviar(), "Enviado, señor. Le respondí a Ana Torres.")
        self.assertTrue(cuenta.pedidos[-1][1].endswith("/messages/send"))

    def test_buscar_a_alguien_no_usa_la_lista_anterior(self):
        n = self.nucleo(Buzon(ANA, UNI))
        with patch("proveedores.llm.remoto.RemotoChatProvider"):
            n._revisar_correo("tengo correos nuevos")
            with patch.object(gm, "buscar", wraps=gm.buscar) as buscar:
                n._leer_correo("busca mi ultimo correo con Universidad y dime de que trataba")
        self.assertEqual(buscar.call_args.args[1], 'from:"Universidad" OR to:"Universidad"')

    def test_correo_nuevo_se_lee_antes_de_enviar(self):
        cuenta = Buzon(mensaje("7", '"Andrés Buriticá" <aburitica@uni.edu>', "Notas"))
        n = self.nucleo(cuenta)
        n._firma_correo = "Samuel"
        borrador = {"para": "Andres Buritica", "asunto": "Gracias por las clases",
                    "cuerpo": "Hola Andrés,\n\nGracias por este año.\n\nSamuel"}
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "redactar_nuevo", return_value=borrador):
            pregunta = n._redactar_correo("redáctale un correo a Andres Buritica agradeciéndole")
        self.assertEqual(pregunta, "Le escribiría por correo a Andrés Buriticá, con asunto «Gracias por las "
                                   "clases»: «Hola Andrés, Gracias por este año. Samuel». ¿Lo envío?")
        self.assertFalse(any(u.endswith("/send") for _, u, _, _ in cuenta.pedidos))
        enviar = n.confirmaciones.solicitar.call_args.kwargs["ejecutar"]
        self.assertEqual(enviar(), "Enviado, señor. Le escribí a Andrés Buriticá.")
        self.assertTrue(cuenta.pedidos[-1][1].endswith("/messages/send"))

    def nucleo_con_borrador(self, cuenta):
        """Un Núcleo con confirmaciones de verdad y un borrador ya leído."""
        from nucleo.confirmacion import AlmacenConfirmacion

        n = self.nucleo(cuenta)
        n.confirmaciones = AlmacenConfirmacion()
        n._firma_correo = "Samuel"
        borrador = {"para": "Andres Buritica", "asunto": "Gracias por las clases",
                    "cuerpo": "Hola Andrés, gracias por las clases y por el libro. Samuel"}
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "redactar_nuevo", return_value=borrador):
            n._redactar_correo("redáctale un correo a Andres Buritica agradeciéndole")
        return n

    def test_quitar_algo_corrige_el_borrador_y_lo_vuelve_a_leer(self):
        cuenta = Buzon(mensaje("7", '"Andrés Buriticá" <aburitica@uni.edu>', "Notas"))
        n = self.nucleo_con_borrador(cuenta)
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "editar_borrador",
                             return_value=("Gracias por las clases",
                                           "Hola Andrés, gracias por las clases. Samuel")) as editar:
            self.assertTrue(n._responder_edicion_correo("quita la parte del libro"))
        self.assertEqual(editar.call_args.args[3], "quita la parte del libro")
        dicho = n.speak.call_args[0][0]
        self.assertEqual(dicho, "Así queda, con asunto «Gracias por las clases»: "
                                "«Hola Andrés, gracias por las clases. Samuel». ¿Lo envío?")
        self.assertNotIn("sustituida", dicho)
        # «Envíalo» manda el borrador corregido.
        resultado = n.confirmaciones.resolver("envíalo")
        self.assertEqual(resultado.mensaje, "Enviado, señor. Le escribí a Andrés Buriticá.")
        raw = cuenta.pedidos[-1][3]["raw"]
        m = email.message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        self.assertNotIn("libro", m.get_payload(decode=True).decode())
        self.assertFalse(n._responder_edicion_correo("sí"))       # ya no hay borrador

    def test_un_si_tardio_envia_el_borrador(self):
        cuenta = Buzon(mensaje("7", '"Andrés Buriticá" <aburitica@uni.edu>', "Notas"))
        n = self.nucleo_con_borrador(cuenta)
        n.confirmaciones.resolver("neutro")       # la confirmación caducó
        self.assertFalse(n._responder_edicion_correo("qué hora es"))
        self.assertTrue(n._responder_edicion_correo("sí, envíalo"))
        n.speak.assert_called_with("Enviado, señor. Le escribí a Andrés Buriticá.")

    def test_un_no_descarta_el_borrador(self):
        n = self.nucleo_con_borrador(Buzon(mensaje("7", '"Andrés Buriticá" <a@uni.edu>', "N")))
        self.assertEqual(n.confirmaciones.resolver("no").mensaje, "No lo envío.")
        self.assertFalse(n._responder_edicion_correo("quita el saludo"))

    def test_pedir_un_correo_no_es_una_orden_de_estilo(self):
        from nucleo.dark_nucleo import DarkNucleo

        frase = ("Escribe un mensaje a juanfelipetorresa@gmail.com,como dark explica que eres "
                 "en el correo, no hables como yo, habla como dark")
        self.assertTrue(DarkNucleo._es_orden_de_capacidad(frase))
        for estilo in ("cállate", "modo serio", "habla menos", "menos ironía", "no hables"):
            self.assertFalse(DarkNucleo._es_orden_de_capacidad(estilo), estilo)

    def test_no_hables_como_yo_no_silencia(self):
        import re as _re
        from nucleo.identidades import cerebro

        fuente = open(cerebro.__file__, encoding="utf-8").read()
        patron = _re.search(r'r"no hables\\b\(\?!.*?\)\)"', fuente)
        self.assertIsNotNone(patron, "el patrón de silencio debe excluir «no hables como…»")

    def test_un_correo_con_la_voz_de_dark(self):
        prov = Mock()
        prov.complete.return_value = SimpleNamespace(
            content='{"para": "a@b.c", "asunto": "Hola", "cuerpo": "Soy D.A.R.K."}')
        gm.redactar_nuevo(prov, "escribe a a@b.c, habla como dark", "Samuel")
        pedido = prov.complete.call_args.args[0].messages[1]["content"]
        self.assertIn("D.A.R.K., asistente de Samuel", pedido)
        self.assertNotIn("{usuario}", pedido)
        # Sin pedirlo, escribe el usuario.
        gm.redactar_nuevo(prov, "escríbele a a@b.c que llego tarde", "Samuel")
        self.assertNotIn("D.A.R.K.", prov.complete.call_args.args[0].messages[1]["content"])

    def test_cuando_habla_dark(self):
        for t in ("escríbele a x@y.com explicándole quién eres, qué haces y que es una prueba",
                  "no, yo no, tu, habla como, como dark, no hables por mi", "preséntate",
                  "escribe a Ana de tu parte"):
            self.assertTrue(gm.pide_voz_dark(t), t)
        for t in ("escríbele a Ana que llego tarde", "dale las gracias a Pedro"):
            self.assertFalse(gm.pide_voz_dark(t), t)

    def test_pedir_la_voz_de_dark_reescribe_el_borrador(self):
        cuenta = Buzon(mensaje("7", '"Andrés Buriticá" <aburitica@uni.edu>', "Notas"))
        n = self.nucleo_con_borrador(cuenta)
        nuevo = {"para": "x", "asunto": "Hola de D.A.R.K.", "cuerpo": "Soy D.A.R.K., asistente de Samuel."}
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "redactar_nuevo", return_value=nuevo) as redactar, \
                patch.object(gm, "editar_borrador") as editar:
            self.assertTrue(n._responder_edicion_correo("no, yo no, tú, habla como Dark"))
        editar.assert_not_called()
        self.assertTrue(redactar.call_args.kwargs["voz_dark"])
        self.assertIn("redáctale un correo a Andres Buritica", redactar.call_args.args[1])
        self.assertIn("Soy D.A.R.K.", n.speak.call_args[0][0])
        self.assertEqual(n._borrador_correo["direccion"], "aburitica@uni.edu")

    def test_que_es_una_correccion(self):
        for t in ("quita la parte del libro", "cámbiale el asunto a Gracias", "hazlo más corto",
                  "no digas que llegué tarde", "agrega que nos vemos el lunes", "más formal"):
            self.assertTrue(gm.es_correccion_de_borrador(t), t)
        for t in ("hazlo", "sí", "no", "envíalo", "qué hora es"):
            self.assertFalse(gm.es_correccion_de_borrador(t), t)
        # «No, pero…» corrige; «no» que descarta, no.
        for t in ("No, pero no digas que vive en mi computador", "no, pero sin la firma",
                  "no, más corto", "No, quita lo del libro", "no, ponle otro asunto"):
            self.assertTrue(gm.es_correccion_de_borrador(t), t)
        for t in ("no lo envíes", "no, déjalo", "no, mejor no", "no gracias", "No.",
                  "no, cancela", "no, olvídalo", "no por ahora"):
            self.assertFalse(gm.es_correccion_de_borrador(t), t)

    def test_no_pero_corrige_en_vez_de_descartar(self):
        cuenta = Buzon(mensaje("7", '"Andrés Buriticá" <aburitica@uni.edu>', "Notas"))
        n = self.nucleo_con_borrador(cuenta)
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "editar_borrador",
                             return_value=("Gracias por las clases", "Hola Andrés, gracias. Samuel")):
            self.assertTrue(n._responder_edicion_correo("No, pero no digas lo del libro"))
        self.assertTrue(n.speak.call_args[0][0].startswith("Así queda"))
        self.assertTrue(n.confirmaciones.hay_pendiente())       # sigue esperando el «sí»
        # Un «no» a secas no es para el borrador: lo resuelve la confirmación.
        self.assertFalse(n._responder_edicion_correo("no"))

    def test_la_direccion_dicha_manda_sobre_la_del_modelo(self):
        n = self.nucleo(Buzon())
        n._firma_correo = ""
        mal_copiada = {"para": "trodleje@gmail.com", "asunto": "Hola", "cuerpo": "Hola."}
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "redactar_nuevo", return_value=mal_copiada):
            n._redactar_correo("escríbele a trodeleje@gmail.com que llego tarde")
        argumentos = n.confirmaciones.solicitar.call_args.kwargs["argumentos"]
        self.assertEqual(argumentos["para"], "trodeleje@gmail.com")

    def test_correo_nuevo_a_alguien_desconocido(self):
        n = self.nucleo(Buzon())
        n._firma_correo = ""
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "redactar_nuevo", return_value={
                    "para": "Andres Buritica", "asunto": "x", "cuerpo": "y"}):
            self.assertEqual(n._redactar_correo("escríbele un correo a Andres Buritica"),
                             "No encontré a Andres Buritica entre sus correos. Si me dice su "
                             "dirección, se lo escribo.")
        n.confirmaciones.solicitar.assert_not_called()
        # La siguiente frase, con la dirección dictada, completa el correo.
        self.assertFalse(n._responder_direccion_correo("qué hora es"))
        self.assertTrue(n._responder_direccion_correo("es andres punto b arroba uni punto edu"))
        self.assertEqual(n.confirmaciones.solicitar.call_args.kwargs["argumentos"]["para"],
                         "andres.b@uni.edu")
        self.assertTrue(n.speak.call_args[0][0].startswith("Le escribiría por correo a Andres Buritica"))
        self.assertFalse(n._responder_direccion_correo("andres@uni.edu"))   # ya se usó

    def test_responder_sin_saber_a_quien(self):
        n = self.nucleo(Buzon())
        with patch("proveedores.llm.remoto.RemotoChatProvider"):
            self.assertEqual(n._responder_correo("contéstale que sí"),
                             "¿A qué correo respondo? Dígame de quién es.")

    def test_desde_el_movil_no_envia(self):
        self.assertEqual(self.nucleo(Buzon())._responder_correo("contéstale que sí", desde_modulo=True),
                         "Eso solo se puede hacer desde el equipo.")

# ================================================================ adjuntos de Drive
from conexiones import drive as dr  # noqa: E402

DOC = "application/vnd.google-apps.document"


class BuzonConDrive(Buzon):
    """Gmail y Drive en la misma cuenta simulada."""

    def __init__(self, *mensajes, archivos=()):
        super().__init__(*mensajes)
        self.archivos = {a["id"]: a for a in archivos}

    def pedir(self, metodo, url, params=None, json=None, como_bytes=False, como_texto=False,
              data=None, cabeceras=None):
        if "/drive/" in url:
            if url.endswith("/export") or (params or {}).get("alt") == "media":
                return self.archivos[url.split("/files/")[1].split("/")[0]]["_datos"]
            return {"files": [a for a in self.archivos.values()
                              if any(dr._plano(p) in dr._plano(a["name"])
                                     for p in __import__("re").findall(r"'([^']*)'", params["q"]))]}
        if "/upload/" in url:
            self.pedidos.append((metodo, url, params, {"crudo": data, "cabeceras": cabeceras}))
            return {"id": "enviado"}
        return super().pedir(metodo, url, params=params, json=json)


def en_drive(id_, nombre, tipo=DOC, datos=b"%PDF-1.4 informe"):
    return {"id": id_, "name": nombre, "mimeType": tipo, "webViewLink": "",
            "modifiedTime": "2026-11-30T10:00:00Z", "_datos": datos}


def adjuntos_enviados(pedido):
    if "crudo" in (pedido[3] or {}):
        crudo = pedido[3]["crudo"]
    else:
        raw = pedido[3]["raw"]
        crudo = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    m = email.message_from_bytes(crudo)
    return [(p.get_filename(), p.get_content_type()) for p in m.walk() if p.get_filename()]


class PruebaAdjuntos(unittest.TestCase):
    def test_un_doc_viaja_como_pdf_y_una_carpeta_no(self):
        cuenta = BuzonConDrive(archivos=[en_drive("d1", "Informe de física")])
        datos, nombre, tipo = dr.para_adjuntar(cuenta, dr._archivo_de(cuenta.archivos["d1"]))
        self.assertEqual((nombre, tipo), ("Informe de física.pdf", "application/pdf"))
        carpeta = dr.Archivo("c", "Fotos", "application/vnd.google-apps.folder", "")
        with self.assertRaises(dr.NoAdjuntable):
            dr.para_adjuntar(cuenta, carpeta)

    def test_demasiado_grande(self):
        grande = en_drive("g", "Video", "video/mp4", datos=b"0" * (dr.MAX_ADJUNTO + 1))
        cuenta = BuzonConDrive(archivos=[grande])
        with self.assertRaises(dr.NoAdjuntable) as e:
            dr.para_adjuntar(cuenta, dr._archivo_de(grande))
        self.assertIn("pesa demasiado", str(e.exception))

    def test_un_correo_grande_va_por_la_subida(self):
        cuenta = BuzonConDrive()
        gm.enviar_nuevo(cuenta, "a@b.c", "Hola", "Va adjunto.",
                        [(b"x" * (gm.MAX_EN_JSON + 10), "grande.bin", "application/octet-stream")])
        metodo, url, params, cuerpo = cuenta.pedidos[-1]
        self.assertIn("/upload/", url)
        self.assertEqual(cuerpo["cabeceras"], {"Content-Type": "message/rfc822"})
        self.assertEqual(adjuntos_enviados(cuenta.pedidos[-1]), [("grande.bin", "application/octet-stream")])

    def test_que_es_pedir_un_adjunto(self):
        self.assertTrue(gm.pide_adjunto("adjúntale el acta de la reunión"))
        self.assertTrue(gm.pide_adjunto("agrégale el informe de física"))
        self.assertFalse(gm.pide_adjunto("agrega que nos vemos el lunes"))
        self.assertTrue(gm.pide_quitar_adjunto("quítale el adjunto"))
        self.assertFalse(gm.pide_adjunto("quítale el archivo"))

    def nucleo(self, cuenta):
        from nucleo.confirmacion import AlmacenConfirmacion
        from nucleo.dark_nucleo import DarkNucleo

        n = DarkNucleo.__new__(DarkNucleo)
        n.confirmaciones = AlmacenConfirmacion()
        n._conexiones = SimpleNamespace(estado=lambda s: "conectado", activo=lambda s: False,
                                        cuenta=cuenta)
        n.speak = Mock()
        n._firma_correo = "Samuel"
        return n

    def test_mandarle_un_informe_lo_adjunta(self):
        cuenta = BuzonConDrive(mensaje("7", '"Andrés Buriticá" <aburitica@uni.edu>', "Notas"),
                               archivos=[en_drive("d1", "Informe de física")])
        n = self.nucleo(cuenta)
        borrador = {"para": "Andres Buritica", "asunto": "Informe de física",
                    "cuerpo": "Hola Andrés, te envío adjunto el informe. Samuel", "adjunto": "informe de física"}
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "redactar_nuevo", return_value=borrador):
            pregunta = n._redactar_correo("envíale el informe de física a Andrés Buriticá")
        self.assertEqual(pregunta, "Le escribiría por correo a Andrés Buriticá, con asunto «Informe de física» "
                                   "y «Informe de física» adjunto: «Hola Andrés, te envío adjunto el informe. "
                                   "Samuel». ¿Lo envío?")
        self.assertEqual(n.confirmaciones.resolver("sí").mensaje, "Enviado, señor. Le escribí a Andrés Buriticá.")
        self.assertEqual(adjuntos_enviados(cuenta.pedidos[-1]), [("Informe de física.pdf", "application/pdf")])

    def test_adjuntar_y_quitar_desde_el_borrador(self):
        cuenta = BuzonConDrive(mensaje("7", '"Andrés Buriticá" <aburitica@uni.edu>', "Notas"),
                               archivos=[en_drive("a1", "Acta de la reunión")])
        n = self.nucleo(cuenta)
        borrador = {"para": "Andres Buritica", "asunto": "Hola", "cuerpo": "Hola Andrés. Samuel"}
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "redactar_nuevo", return_value=borrador):
            n._redactar_correo("escríbele a Andrés Buriticá")
        self.assertTrue(n._responder_edicion_correo("adjúntale el acta de la reunión"))
        self.assertIn("y «Acta de la reunión» adjunto", n.speak.call_args[0][0])
        self.assertNotIn("sustituida", n.speak.call_args[0][0])
        self.assertTrue(n._responder_edicion_correo("quítale el adjunto"))
        self.assertNotIn("adjunto", n.speak.call_args[0][0])

    def test_si_el_archivo_no_esta_lo_dice(self):
        cuenta = BuzonConDrive(mensaje("7", '"Andrés Buriticá" <aburitica@uni.edu>', "Notas"))
        n = self.nucleo(cuenta)
        borrador = {"para": "Andres Buritica", "asunto": "x", "cuerpo": "y", "adjunto": "tesis de química"}
        with patch("proveedores.llm.remoto.RemotoChatProvider"), \
                patch.object(gm, "redactar_nuevo", return_value=borrador):
            self.assertEqual(n._redactar_correo("envíale la tesis de química a Andrés"),
                             "No encontré «tesis química» en su Drive.")



if __name__ == "__main__":
    unittest.main()
