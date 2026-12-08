"""Cómo se pronuncia lo que D.A.R.K. dice en voz alta.

El nombre se escribe «D.A.R.K.», pero las voces lo **deletrean** («de, a, erre, ka»). Se lee simplemente «Dark».
Tampoco se leen las fuentes ni los enlaces: nadie quiere oír deletrear una URL, y siguen en pantalla.
Este ajuste vive en un solo sitio y se aplica justo antes de sintetizar, para todas las voces (Windows, Piper, proveedores
y respaldo); lo que se escribe en pantalla no cambia.
"""
from __future__ import annotations

import re

# D.A.R.K. / D.A.R.K / D. A. R. K. / DARK / D-A-R-K, pero no palabras que solo empiezan así («darkness»).
_SEP = r"(?:\.\s*|[\-\s])?"
_NOMBRE = re.compile(rf"(?<![A-Za-z0-9])D{_SEP}A{_SEP}R{_SEP}K(\.)?(?![A-Za-z0-9])", re.IGNORECASE)

PRONUNCIACION = "Dark"


# El bloque «Fuentes:» (al empezar línea o frase): su línea y la lista que la sigue.
_BLOQUE_FUENTES = re.compile(
    r"(?:^|(?<=[.!?…]\s))[ \t]*[*_#>\- ]*(?:fuentes?|referencias|enlaces)(?:\s+consultadas?)?\s*[*_]*:[*_]*[^\n]*"
    r"(?:\n[ \t]*(?:[-*•–]|\d+[.)])[ \t][^\n]*)*", re.IGNORECASE | re.MULTILINE)
_FUENTE_PARENTESIS = re.compile(r"\s*[(\[]\s*fuentes?\s*:[^)\]]*[)\]]", re.IGNORECASE)
_ENLACE_MD = re.compile(r"\[([^\]\n]+)\]\((?:https?://|www\.)[^)\s]*\)", re.IGNORECASE)
_NOTA = re.compile(r"\s*\[\d{1,2}\]")
# Con la preposición o el guion que la presenta: «está en https://…» → «está».
_URL = re.compile(
    r"(?:\s+(?:en|a|de|desde|por|—|–|-))?\s*[(<\[]?(?:https?://|www\.)[^\s<>]*[^\s<>.,;:!?)\]](?:\([^\s)]*\))?[)>\]]?",
    re.IGNORECASE)


def sin_fuentes(texto: str) -> str:
    """El texto sin citas de fuentes ni enlaces; igual que entró si no los tiene."""
    limpio = _ENLACE_MD.sub(r"\1", _BLOQUE_FUENTES.sub("", texto))
    for patron in (_FUENTE_PARENTESIS, _NOTA, _URL):
        limpio = patron.sub("", limpio)
    if limpio == texto:
        return texto
    return re.sub(r"\n{3,}", "\n\n", limpio).strip()


def para_voz(texto: str) -> str:
    """El texto como se debe oír: sin fuentes ni enlaces y con «D.A.R.K.» leído «Dark»."""
    if not texto:
        return texto
    texto = sin_fuentes(texto)

    def cambiar(m: re.Match[str]) -> str:
        # El último punto de «D.A.R.K.» es del nombre, pero si cierra la frase hay que conservarlo.
        resto = texto[m.end():].lstrip()
        cierra = bool(m.group(1)) and (not resto or (texto[m.end():m.end() + 1].isspace() and resto[0].isupper()))
        return PRONUNCIACION + ("." if cierra else "")

    return _NOMBRE.sub(cambiar, texto)
