"""Catálogo de voces locales de Piper que D.A.R.K. ofrece (solo las que tienen licencia revisada).

Fuente de la revisión: docs/installer/M5_3_REVISION_PIPER_Y_VOCES.md. No se ofrece ninguna otra voz de Piper:
las demás tienen una cadena de datos sin documentar o dudas de derechos.

Cada voz trae una **muestra pregrabada** (`voz/muestras/<id>.wav`, con frases reales de D.A.R.K.) para que la persona
la oiga antes de descargar nada. Elegirla descarga el modelo (`.onnx`, `.onnx.json` y `MODEL_CARD`) desde Hugging Face
con huella SHA-256 fijada; se guarda en la carpeta de datos.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from utils.rutas_estado import resolver_ruta_estado

BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"

#: Frase que dicen las muestras y las voces de Windows al «Escuchar»: frases reales de D.A.R.K.
FRASE_MUESTRA = "Lo escucho, señor. Un segundo, lo reviso… Listo, señor: ya está hecho."
#: La que traen grabada las voces en inglés.
FRASE_MUESTRA_EN = "I'm listening. One second, let me check… Done: it's ready."


@dataclass(frozen=True)
class VozPiper:
    id: str
    nombre: str
    descripcion: str
    calidad: str
    ruta_repo: str
    licencia: str
    onnx: tuple[int, str]  # (bytes, sha256)
    json: tuple[int, str]
    card: tuple[int, str]
    recomendada: bool = False

    @property
    def megas(self) -> int:
        return max(1, round(self.onnx[0] / (1024 * 1024)))


CATALOGO = (
    VozPiper("es_ES-davefx-medium", "Davefx (España)", "Voz masculina serena y clara. La más natural de las tres.",
             "media", "es/es_ES/davefx/medium/es_ES-davefx-medium", "CC0 (dominio público)",
             (63221984, "d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07"),
             (6175, "7d82d069eccca0f87963bd23c33166fe1ef6d24a6b231543931bfe692397f256"),
             (418, "2d55d0d84100cde9d9ed88866c2625c89d333a45507d88aa8bae40f6de94c134"), True),
    VozPiper("es_ES-sharvard-medium", "Sharvard (España)", "Voz de calidad media con otro carácter. Usa el primer hablante.",
             "media", "es/es_ES/sharvard/medium/es_ES-sharvard-medium", "CC BY 3.0: exige atribución (queda en su MODEL_CARD)",
             (76753841, "234dc4cf0fdb53ccb76b9b2c4d7ef1330364762674c1b78c1b62d8608c528a54"),
             (6160, "c3d92a576c2fb5ac5120c9feeb6dd09e6577a564e20c75b91981ee1ceb441a90"),
             (882, "05d80690fb21967f301e69a86c61b3c2320002f941a0d7f9423c805ae653b59f")),
    VozPiper("es_ES-carlfm-x_low", "Carlfm (España)", "Ligera y rápida; suena más robótica. Para equipos modestos.",
             "baja", "es/es_ES/carlfm/x_low/es_ES-carlfm-x_low", "Dominio público",
             (28130791, "d69677323a907cd4963f42b29c20a98b5d6bfa7f3e64df339915e4650c00d125"),
             (4159, "d9bdfa9ff01eb2bc9e62e7d2593939d1e4c4d8eb7cf75f972731539d12399966"),
             (250, "a6e62a3d36c37c7702d877f784001208b952e2bf4d17c72a6b5da442fbefb4b3")),
    # Inglés: solo voces de la lista comercial de Piper sin ninguna condición en toda su cadena (28-12-2026).
    VozPiper("en_US-kristin-medium", "Kristin (inglés, EE. UU.)", "Voz femenina en inglés, natural.",
             "media", "en/en_US/kristin/medium/en_US-kristin-medium", "Dominio público",
             (63531379, "5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4"),
             (4968, "5681426d4aead22195de70531eeeeddb46493cfaffc5764b2ea3db73428b651c"),
             (479, "8c181b1d5f7d8152b914faab941fcbe6b8f0495e63e5189d6f27b8c68c8393fc")),
    VozPiper("en_US-joe-medium", "Joe (inglés, EE. UU.)", "Voz masculina en inglés, natural.",
             "media", "en/en_US/joe/medium/en_US-joe-medium", "CC0 (dominio público)",
             (63221984, "abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2"),
             (6284, "9b91a652090ffa8a49e36569afa9acc8ead2b3a22a950e8e6ca11914f3e85d56"),
             (423, "4b319248135916e8f5433ce7a9fe5271026b05cb598bab05807b22cb17fd129b")),
    VozPiper("en_GB-cori-high", "Cori (inglés, Reino Unido)", "Voz femenina británica de alta calidad; pesa casi el doble.",
             "alta", "en/en_GB/cori/high/en_GB-cori-high", "Dominio público",
             (114219352, "470b4dd634c98f8a4850d7626ffc3dfc90774628eeef6605a6dd8f88f30a5903"),
             (4963, "9e7fb5b5671612c22f3c81cbe46c1ae87b031a4632bcb509e499dad6f1e2adec"),
             (468, "136e7bd168b6c35b4a5df01a0253297e5773b5775ceae0af5160f264aa58208f")),
    # Urdu: pedidas por el titular el 28-12-2026; no están en la lista comercial de Piper.
    VozPiper("ur_PK-fasih-medium", "Fasih (urdu)", "Voz masculina en urdu.",
             "media", "ur/ur_PK/fasih/medium/ur_PK-fasih-medium", "MIT según su autor; origen de las grabaciones sin confirmar",
             (64832023, "dd90575d8729222b1a90b3fc7137118588f7e3c89c41e4b88dfc8e4194313522"),
             (3237, "05709bd87f1b619e4d359a7d731246d09686dc11c3adce23b09ea9faa4fd4a62"),
             (3739, "566fe43bd32599cb26f691f2e6e52705020e692a1b76b963f058adb1fa248151")),
    VozPiper("ur_PK-aegis_female-medium", "Aegis (urdu)", "Voz femenina en urdu.",
             "media", "ur/ur_PK/aegis_female/medium/ur_PK-aegis_female-medium", "MIT según su autor; origen de las grabaciones sin confirmar",
             (63515589, "3ec306035cfd0bbc22342fee5890450708a16dd231809522731678aa583c961f"),
             (5236, "a8385c217a7e276acf5234bf01dbd0adb007a57c32ffbcc57d2db7eac3979bb6"),
             (611, "f9f16fbcfeec2c233be21c734125d6c1ada7ac0037c6ffd7751065f566b53b6e")),
)


class ErrorDescargaVoz(RuntimeError):
    """Mensaje mostrable: la descarga no se pudo completar."""


def voz_por_id(id_: str) -> VozPiper | None:
    return next((v for v in CATALOGO if v.id == id_), None)


def carpeta_voces() -> Path:
    return Path(resolver_ruta_estado("modelos", "piper"))


def ruta_onnx(id_: str) -> Path:
    return carpeta_voces() / f"{id_}.onnx"


def ruta_muestra(id_: str) -> Path:
    return Path(__file__).resolve().parents[1] / "voz" / "muestras" / f"{id_}.wav"


def _sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def voz_instalada(id_: str) -> bool:
    voz = voz_por_id(id_)
    if voz is None:
        return False
    onnx, js = ruta_onnx(id_), Path(str(ruta_onnx(id_)) + ".json")
    return onnx.is_file() and js.is_file() and onnx.stat().st_size == voz.onnx[0] and (carpeta_voces() / f"{id_}.listo").is_file()


def descargar_voz(id_: str, progreso: Callable[[float, str], None] = lambda f, m="": None,
                  cancelado: Callable[[], bool] = lambda: False,
                  abrir: Callable[..., object] = urllib.request.urlopen,
                  desde: float = 0.0, hasta: float = 1.0) -> Path:
    """Descarga y verifica la voz. Devuelve la ruta del `.onnx`. Lanza `ErrorDescargaVoz` con un mensaje claro."""
    voz = voz_por_id(id_)
    if voz is None:
        raise ErrorDescargaVoz("Esa voz no está en el catálogo.")
    carpeta = carpeta_voces()
    carpeta.mkdir(parents=True, exist_ok=True)
    marca = carpeta / f"{id_}.listo"
    if marca.exists():
        marca.unlink()
    total = voz.onnx[0] + voz.json[0] + voz.card[0]
    hecho = 0
    pendientes = ((f"{id_}.onnx", ".onnx", voz.onnx), (f"{id_}.onnx.json", ".onnx.json", voz.json),
                  (f"{id_}.MODEL_CARD", "", voz.card))
    parciales: list[Path] = []
    try:
        for nombre, sufijo, (tamano, huella) in pendientes:
            url = BASE + (voz.ruta_repo + sufijo if sufijo else voz.ruta_repo.rsplit("/", 1)[0] + "/MODEL_CARD")
            destino = carpeta / nombre
            parcial = destino.with_name(destino.name + ".part")
            parciales.append(parcial)
            try:
                with abrir(url, timeout=60) as resp, parcial.open("wb") as out:  # type: ignore[call-arg]
                    while True:
                        if cancelado():
                            raise ErrorDescargaVoz("Se canceló la descarga.")
                        bloque = resp.read(1 << 20)
                        if not bloque:
                            break
                        out.write(bloque)
                        hecho += len(bloque)
                        progreso(desde + (hasta - desde) * min(1.0, hecho / total), f"Descargando la voz {voz.nombre}…")
            except ErrorDescargaVoz:
                raise
            except Exception:
                raise ErrorDescargaVoz("No pude descargar la voz. ¿Hay conexión a internet?") from None
            if parcial.stat().st_size != tamano or _sha256(parcial) != huella:
                raise ErrorDescargaVoz("La voz descargada no coincide con la huella esperada; la descarté.")
        for nombre, _s, _t in pendientes:
            os.replace(carpeta / (nombre + ".part"), carpeta / nombre)
        marca.write_text(id_, encoding="utf-8")
    except OSError as error:
        raise ErrorDescargaVoz(f"No pude guardar la voz: {error.strerror or 'error de disco'}.") from None
    finally:
        for p in parciales:
            try:
                p.unlink()
            except OSError:
                pass
    return ruta_onnx(id_)


def borrar_voz(id_: str) -> bool:
    if voz_por_id(id_) is None:
        return False
    for sufijo in (".onnx", ".onnx.json", ".MODEL_CARD", ".listo"):
        try:
            (carpeta_voces() / f"{id_}{sufijo}").unlink()
        except OSError:
            pass
    return not ruta_onnx(id_).exists()
