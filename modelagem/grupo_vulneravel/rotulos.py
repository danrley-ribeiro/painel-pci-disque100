"""Normalização dos rótulos de grupo vulnerável e dos valores das variáveis."""

from __future__ import annotations

from typing import Any, Optional

from .._compartilhado import normalizar_chave, texto_limpo
from .constantes import CLASSE_MULHER_NAO_TREINADA, ROTULO_AUSENTE, ROTULO_PARA_CLASSE


def normalizar_rotulo(valor: Any) -> Optional[str]:
    """Mapeia rotulos historicos para as classes comparaveis com 2025."""
    limpo = texto_limpo(valor)
    if not limpo:
        return None
    return ROTULO_PARA_CLASSE.get(normalizar_chave(limpo))


def normalizar_rotulo_teste(valor: Any) -> Optional[str]:
    """Mantem no teste a classe de 2025 que nao existia no periodo de treino."""
    classe = normalizar_rotulo(valor)
    if classe is not None:
        return classe
    if normalizar_chave(texto_limpo(valor)) == "violencia_contra_a_mulher":
        return CLASSE_MULHER_NAO_TREINADA
    return None


def valor_feature(valor: Any) -> str:
    return texto_limpo(valor) or ROTULO_AUSENTE
