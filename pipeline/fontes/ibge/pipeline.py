"""Orquestração da fonte IBGE: coleta -> silver -> gold."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pipeline.fontes.ibge import FONTE, coleta, exportar, gold, silver
from pipeline.nucleo import atualizacao, etapas


def executar(
    forcar: bool = False,
    gatilho: str = "manual",
    somente: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Executa uma rodada completa da fonte IBGE."""
    return etapas.executar_fonte(
        FONTE,
        coletores=coleta.coletores,
        tabelas=silver.TABELAS,
        regras=silver.regras,
        gold=gold.construir,
        exportar=exportar.exportar,
        forcar=forcar,
        gatilho=gatilho,
        somente=somente,
    )


def segundos_ate_vencer() -> float:
    return atualizacao.segundos_ate_vencer(FONTE)


def observar(intervalo_s: Optional[float] = None, ciclos: Optional[int] = None) -> None:
    atualizacao.observar(FONTE, executar, intervalo_s=intervalo_s, ciclos=ciclos)
