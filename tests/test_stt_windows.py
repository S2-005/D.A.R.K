"""Transcriptor con el reconocedor de Windows: protocolo, fallos y (si hay reconocedor) una prueba real."""
import io
import json
import subprocess
import sys
import textwrap
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dark_python"))

from voz.fabrica_stt import crear_transcriptor_local  # noqa: E402
from voz.stt_windows import WindowsTranscriptor  # noqa: E402

FALSO = textwrap.dedent('''
    import json, sys
    print(json.dumps({"listo": True, "cultura": "es-ES"}), flush=True)
    for linea in sys.stdin:
        ruta = linea.strip()
        if ruta == "salir":
            break
        if ruta.endswith("cuelga.wav"):
            continue
        print(json.dumps({"ok": True, "texto": "abre la calculadora"}), flush=True)
''')


def wav(segundos=0.2, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * segundos))
    return buf.getvalue()


class TestProtocolo(unittest.TestCase):
    def fabricar(self, script=FALSO):
        t = WindowsTranscriptor(log=lambda *_: None, comando=[sys.executable, "-u", "-c", script])
        self.addCleanup(t.liberar)
        return t

    def test_arranca_reconoce_y_se_libera(self):
        t = self.fabricar()
        self.assertTrue(t.asegurar())
        self.assertEqual(t.cultura, "es-ES")
        r = t.transcribir_wav(wav())
        self.assertEqual((r["ok"], r["texto"]), (True, "abre la calculadora"))
        t.liberar()
        self.assertFalse(t.cargado)

    def test_un_wav_vacio_no_llama_al_reconocedor(self):
        t = self.fabricar()
        self.assertEqual(t.transcribir_wav(wav(0))["texto"], "")
        self.assertFalse(t.cargado)  # ni siquiera lo arrancó

    def test_si_no_arranca_devuelve_error_claro(self):
        t = self.fabricar('import json;print(json.dumps({"listo": False, "error": "sin reconocedor es"}))')
        r = t.transcribir_wav(wav())
        self.assertFalse(r["ok"])
        self.assertIn("sin reconocedor", r["error"])

    def test_si_el_proceso_muere_se_reinicia_en_el_turno_siguiente(self):
        t = self.fabricar()
        self.assertTrue(t.transcribir_wav(wav())["ok"])
        t._proc.kill()
        t._proc.wait()
        self.assertTrue(t.transcribir_wav(wav())["ok"])

    def test_el_lector_anterior_no_cierra_la_cola_del_proceso_nuevo(self):
        t = self.fabricar()
        procesos = [Mock(), Mock()]
        for proc in procesos:
            proc.poll.return_value = 0
            proc.stdout = io.StringIO("")
        with patch("voz.stt_windows.subprocess.Popen", side_effect=procesos), \
                patch("voz.stt_windows.threading.Thread") as hilos, \
                patch.object(t, "_esperar", return_value={"listo": True, "cultura": "es-ES"}), \
                patch.object(t, "_cerrar_sin_lock"):
            self.assertTrue(t._asegurar_sin_lock())
            objetivo_anterior = hilos.call_args_list[0].kwargs["target"]
            args_anterior = hilos.call_args_list[0].kwargs["args"]
            cola_anterior = t._lineas
            self.assertTrue(t._asegurar_sin_lock())
            cola_actual = t._lineas
            objetivo_anterior(*args_anterior)

        self.assertIs(cola_anterior.get_nowait(), None)
        self.assertTrue(cola_actual.empty())

    def test_el_archivo_temporal_se_borra(self):
        import glob
        import tempfile
        antes = set(glob.glob(tempfile.gettempdir() + "/dark-stt-*.wav"))
        self.fabricar().transcribir_wav(wav())
        self.assertEqual(set(glob.glob(tempfile.gettempdir() + "/dark-stt-*.wav")), antes)


class TestFabrica(unittest.TestCase):
    def test_pedir_windows_devuelve_el_transcriptor_de_windows(self):
        self.assertIsInstance(crear_transcriptor_local(motor="windows", log=lambda *_: None), WindowsTranscriptor)

    def test_el_alias_sapi_tambien(self):
        self.assertIsInstance(crear_transcriptor_local(motor="sapi", log=lambda *_: None), WindowsTranscriptor)


def _hay_reconocedor_es():
    if sys.platform != "win32":
        return False
    from voz.proveedores_voz import ruta_powershell
    try:
        r = subprocess.run([ruta_powershell(), "-NoProfile", "-Command",
                            "Add-Type -AssemblyName System.Speech;"
                            "[System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()"
                            "|ForEach-Object{$_.Culture.TwoLetterISOLanguageName}"],
                           capture_output=True, text=True, timeout=30)
        return "es" in r.stdout.split()
    except Exception:
        return False


@unittest.skipUnless(_hay_reconocedor_es(), "no hay reconocedor de voz de Windows en español")
class TestRealConWindows(unittest.TestCase):
    def test_carga_y_reconoce_silencio_sin_inventar_texto(self):
        t = WindowsTranscriptor(log=lambda *_: None)
        self.addCleanup(t.liberar)
        self.assertTrue(t.asegurar(), t.ultimo_error)
        r = t.transcribir_wav(wav(1.0))
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["texto"], "")


def _sin_silencio_final(wav: bytes) -> bytes:
    """Una grabación cortada justo al acabar de hablar, sin cola de silencio."""
    with wave.open(io.BytesIO(wav), "rb") as entrada:
        ajustes, pcm = entrada.getparams(), entrada.readframes(entrada.getnframes())
    fin = len(pcm) - len(pcm) % 2
    while fin and abs(int.from_bytes(pcm[fin - 2:fin], "little", signed=True)) < 500:
        fin -= 2
    salida = io.BytesIO()
    with wave.open(salida, "wb") as destino:
        destino.setparams(ajustes)
        destino.writeframes(pcm[:fin])
    return salida.getvalue()


class ReconocedorRealTest(unittest.TestCase):
    """El guion de PowerShell de verdad, con audio dicho por una voz de Windows."""

    def test_no_pierde_lo_entendido_al_acabarse_el_audio(self):
        import subprocess
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "frase.wav"
            guion = (
                "Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es-*' } | "
                "Select-Object -First 1; if ($null -eq $v) { exit 3 }; $s.SelectVoice($v.VoiceInfo.Name); "
                f"$s.SetOutputToWaveFile('{ruta}'); $s.Speak('abre la calculadora por favor'); $s.Dispose()")
            hecho = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", guion],
                                   capture_output=True, timeout=60)
            if hecho.returncode or not ruta.is_file():
                self.skipTest("este equipo no tiene voz de Windows en español")
            oido = WindowsTranscriptor(idioma="es", log=lambda *a: None)
            self.addCleanup(oido.liberar)
            resultado = oido.transcribir_wav(_sin_silencio_final(ruta.read_bytes()))
            if "No hay un reconocedor" in str(resultado.get("error", "")):
                self.skipTest("este equipo no tiene reconocedor de Windows en español")
            self.assertTrue(resultado["ok"], resultado.get("error"))
            self.assertIn("calculadora", resultado["texto"].lower())


if __name__ == "__main__":
    unittest.main()
