"""Fonte tabnet_dive: notificações de violência (TABNET DIVE/SC)"""

from __future__ import annotations

from datetime import datetime
from typing import List
from zoneinfo import ZoneInfo

FONTE = "tabnet_dive"


def anos() -> List[int]:
    """Anos coletados: de `ano_inicial` (TOML) até o ano corrente."""
    from pipeline.nucleo.config import carregar

    cfg = carregar()
    hoje = datetime.now(ZoneInfo(cfg.geral["projeto"]["fuso"])).year
    return list(range(int(cfg.fonte(FONTE)["tabnet"]["ano_inicial"]), hoje + 1))


def recurso(ano: int) -> str:
    return f"notificacoes_{ano}"


def recurso_mensal(ano: int) -> str:
    return f"mensal_{ano}"
