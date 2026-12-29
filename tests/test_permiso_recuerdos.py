"""Ningún recuerdo guardado sale a la nube sin un «sí» de la persona."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
for ruta in (RAIZ / "dark_python", RAIZ / "tests"):
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))

from centro.preferencias import Preferencias
from proveedores.llm import cadena
from proveedores.llm.contrato import MARCA_PRIVADA, ChatRequest
from proveedores.llm.llamacpp import LlamaCppProvider
from proveedores.llm.ollama import OllamaChatProvider
from proveedores.llm.remoto import RemotoChatProvider
from test_consolidacion_historial import Base

RECUERDO = "- La persona se llama Ana."


def solicitud():
    return ChatRequest(model="m", messages=[
        {"role": "system", "content": "SISTEMA"},
        {"role": "system", "content": RECUERDO, MARCA_PRIVADA: True},
        {"role": "user", "content": "como me llamo"},
    ])


class Respuesta:
    status_code = 200
    headers = {}

    def json(self):
        return {"choices": [{"message": {"content": "ok"}}], "message": {"content": "ok"},
                "content": [{"type": "text", "text": "ok"}]}

    def raise_for_status(self):
        pass

    def iter_lines(self, *args, **kwargs):
        return iter(())

    def close(self):
        pass


class Sesion:
    def __init__(self):
        self.cuerpos = []

    def post(self, url, **kwargs):
        self.cuerpos.append(kwargs.get("json"))
        return Respuesta()


class ConPreferencias(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.prefs = Preferencias(Path(carpeta.name) / "preferences.json")
        anterior = cadena.preferencias_actuales()
        self.addCleanup(cadena.fijar_preferencias, anterior)
        cadena.fijar_preferencias(self.prefs)

    def enviar_a_la_nube(self, formato=None):
        sesion = Sesion()
        proveedor = {"name": "prueba-permiso", "base_url": "https://nube.invalid/v1", "api_key": "x",
                     "model": "m"}
        if formato:
            proveedor["formato"] = formato
        RemotoChatProvider(session=sesion, fijo=proveedor, log=lambda *a: None).complete(solicitud())
        return sesion.cuerpos[-1]


class PruebaEnvioALaNube(ConPreferencias):
    def assertSinRecuerdo(self, cuerpo):
        self.assertNotIn("se llama Ana", str(cuerpo))
        self.assertNotIn(MARCA_PRIVADA, str(cuerpo))
        self.assertIn("como me llamo", str(cuerpo))

    def test_sin_contestar_no_sale(self):
        self.assertSinRecuerdo(self.enviar_a_la_nube())

    def test_solo_local_no_sale(self):
        self.prefs.establecer("ajustes.memoriaNube", "solo_local")
        self.assertSinRecuerdo(self.enviar_a_la_nube())

    def test_formato_anthropic_tampoco_lo_envia(self):
        self.assertSinRecuerdo(self.enviar_a_la_nube("anthropic"))

    def test_sin_preferencias_no_sale(self):
        cadena.fijar_preferencias(None)
        self.assertSinRecuerdo(self.enviar_a_la_nube())

    def test_aceptado_sale_sin_la_marca(self):
        self.prefs.establecer("ajustes.memoriaNube", "aceptada")
        cuerpo = self.enviar_a_la_nube()
        self.assertIn(RECUERDO, [m["content"] for m in cuerpo["messages"]])
        self.assertNotIn(MARCA_PRIVADA, str(cuerpo))


class PruebaMotorLocal(ConPreferencias):
    """El local recibe el recuerdo siempre, también cuando cubre a una nube que falló."""

    def test_ollama_y_llamacpp_lo_reciben_sin_la_marca(self):
        for clase in (OllamaChatProvider, LlamaCppProvider):
            sesion = Sesion()
            peticion = solicitud()
            clase(session=sesion).complete(peticion)
            cuerpo = sesion.cuerpos[-1]
            self.assertIn(RECUERDO, [m["content"] for m in cuerpo["messages"]], clase.__name__)
            self.assertNotIn(MARCA_PRIVADA, str(cuerpo), clase.__name__)
            # La solicitud original conserva la marca: puede reintentarse en la nube.
            self.assertTrue(peticion.messages[1][MARCA_PRIVADA])


class PruebaEspecialistaMarcaLosRecuerdos(Base):
    def test_el_bloque_de_recuerdos_va_marcado(self):
        self.esp._recuerdos_cb = lambda texto: RECUERDO
        proveedor = self.esp._chat_provider
        vistas = []

        def espiar(original):
            def llamada(peticion, *args, **kwargs):
                vistas.append(peticion)
                return original(peticion, *args, **kwargs)
            return llamada

        with mock.patch.object(proveedor, "stream", espiar(proveedor.stream)), \
                mock.patch.object(proveedor, "complete", espiar(proveedor.complete)):
            self.esp.procesar_turno("hoy avance bastante con el robot")

        con_recuerdo = [p for p in vistas if any(RECUERDO in m["content"] for m in p.messages)]
        marcados = [m for m in con_recuerdo[0].messages if m.get(MARCA_PRIVADA)]
        self.assertEqual(len(marcados), 1)
        self.assertIn(RECUERDO, marcados[0]["content"])


class PruebaExtraccion(ConPreferencias):
    def setUp(self):
        super().setUp()
        from nucleo.dark_nucleo import DarkNucleo

        self.nucleo = DarkNucleo.__new__(DarkNucleo)
        self.nucleo._preferencias = self.prefs
        self.local = object()
        self.chat = type("Conmutado", (), {"respaldo": self.local})()

    def test_sin_permiso_extrae_solo_el_motor_local(self):
        self.assertIs(self.nucleo._proveedor_de_extraccion(self.chat), self.local)

    def test_con_permiso_extrae_el_del_chat(self):
        self.prefs.establecer("ajustes.memoriaNube", "aceptada")
        self.assertIs(self.nucleo._proveedor_de_extraccion(self.chat), self.chat)

    def test_un_proveedor_que_ya_es_local_se_queda(self):
        solo = object()
        self.assertIs(self.nucleo._proveedor_de_extraccion(solo), solo)


class PruebaPasoDelPrimerArranque(ConPreferencias):
    def setUp(self):
        super().setUp()
        from centro.director import DirectorCentro
        from centro.primer_arranque import EstadoPrimerArranque

        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        # Alguien que ya había hecho el recorrido antes de que existiera este paso.
        archivo = Path(carpeta.name) / "firstrun.json"
        archivo.write_text(json.dumps({
            "schemaVersion": 1, "wizardVersion": "2", "completadoEn": "x",
            "pasos": {p: "hecho" for p in ("bienvenida", "equipo", "ruta", "prueba", "resumen")}}),
            encoding="utf-8")
        self.estado = EstadoPrimerArranque(archivo)
        self.director = DirectorCentro(self.prefs, self.estado, capacidades=lambda: None)

    def test_se_ofrece_a_quien_ya_tenia_dark(self):
        self.assertTrue(self.director.debe_ofrecer_primer_arranque())
        pa = self.director.abrir_primer_arranque()["primerArranque"]
        self.assertEqual(pa["paso"], "recuerdos")
        self.assertEqual(pa["recuerdos"], {"eleccion": ""})

    def test_siguiente_exige_elegir(self):
        self.director.abrir_primer_arranque()
        self.assertFalse(self.director.operar("paso", {"accion": "siguiente"})["ok"])

    def test_cada_eleccion_deja_su_preferencia(self):
        self.director.abrir_primer_arranque()
        for eleccion, nube, activa in (("aceptada", "aceptada", True), ("apagada", "solo_local", False),
                                       ("solo_local", "solo_local", True)):
            self.assertTrue(self.director.operar("recuerdos_elegir", {"eleccion": eleccion})["ok"])
            self.assertEqual(self.prefs.obtener("ajustes.memoriaNube"), nube)
            self.assertIs(self.prefs.obtener("ajustes.memoriaActiva"), activa)
            self.assertEqual(self.director.datos()["primerArranque"]["recuerdos"], {"eleccion": eleccion})
        self.assertTrue(self.director.operar("paso", {"accion": "siguiente"})["ok"])
        self.assertEqual(self.estado.estado_de("recuerdos"), "hecho")

    def test_omitir_no_da_permiso(self):
        self.director.abrir_primer_arranque()
        self.director.operar("paso", {"accion": "omitir"})
        self.assertEqual(self.prefs.obtener("ajustes.memoriaNube"), "")
        self.assertEqual(self.estado.estado_de("recuerdos"), "omitido")

    def test_una_eleccion_inventada_no_cambia_nada(self):
        self.director.abrir_primer_arranque()
        self.assertFalse(self.director.operar("recuerdos_elegir", {"eleccion": "si"})["ok"])
        self.assertEqual(self.prefs.obtener("ajustes.memoriaNube"), "")


class PruebaInterruptorDelCentro(ConPreferencias):
    def test_da_y_quita_el_permiso(self):
        from centro.memoria import SeccionMemoria

        seccion = SeccionMemoria(self.prefs)
        seccion.operar("memoria_nube", {"activa": True})
        self.assertEqual(self.prefs.obtener("ajustes.memoriaNube"), "aceptada")
        seccion.operar("memoria_nube", {"activa": False})
        self.assertEqual(self.prefs.obtener("ajustes.memoriaNube"), "solo_local")


if __name__ == "__main__":
    unittest.main()
