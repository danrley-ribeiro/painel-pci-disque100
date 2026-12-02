"""Normalização de texto usada nas chaves de junção entre fontes."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_SUFIXO_UF = re.compile(r"\(\s*[A-Z]{2}\s*\)\s*$", re.IGNORECASE)
_NAO_ALFANUM = re.compile(r"[^A-Z0-9]+")


def sem_acento(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normalizar_nome(valor: Any) -> str:
    """Nome de município como chave de junção: maiúsculo, sem acento nem pontuação.

    "Herval d'Oeste" -> "HERVAL D OESTE"; "Picarras   (SC)" -> "PICARRAS".
    O sufixo "(UF)" aparece no Disque 100 a partir de 2020.
    """
    if valor is None:
        return ""
    texto = _SUFIXO_UF.sub("", str(valor))
    return _NAO_ALFANUM.sub(" ", sem_acento(texto).upper()).strip()


def slug(valor: Any) -> str:
    """"Joaçaba - Herval d'Oeste" -> "joacaba_herval_d_oeste" (nomes de coluna e arquivo)."""
    return normalizar_nome(valor).lower().replace(" ", "_")
