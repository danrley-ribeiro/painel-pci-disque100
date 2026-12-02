"""Rodada da fonte anatel_cobertura: coleta -> silver -> gold -> exportação (lógica comum em `pipeline.nucleo.etapas`)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pipeline.fontes.anatel_cobertura import FONTE, coleta, exportar, gold, silver
from pipeline.nucleo import atualizacao, etapas


def executar(forcar: bool = False, gatilho: str = "manual", somente: Optional[List[str]] = None) -> Dict[str, Any]:
    return etapas.executar_fonte(
        FONTE, coletores=coleta.coletores, tabelas=silver.TABELAS, regras=silver.regras,
        gold=gold.construir, exportar=exportar.exportar, forcar=forcar, gatilho=gatilho, somente=somente,
    )


def observar(intervalo_s: Optional[float] = None, ciclos: Optional[int] = None) -> None:
    atualizacao.observar(FONTE, executar, intervalo_s=intervalo_s, ciclos=ciclos)
