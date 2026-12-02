"""Rodada da fonte unidades: coleta -> silver -> gold -> exportação do JSON lido pela fonte geo."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pipeline.fontes.unidades import FONTE, coleta, exportar, gold, silver
from pipeline.nucleo import atualizacao, etapas


def executar(forcar: bool = False, gatilho: str = "manual", somente: Optional[List[str]] = None,
             exportar_saidas: bool = True) -> Dict[str, Any]:
    return etapas.executar_fonte(
        FONTE, coletores=coleta.coletores, tabelas=silver.TABELAS, regras=silver.regras,
        gold=gold.construir, exportar=exportar.exportar if exportar_saidas else None,
        forcar=forcar, gatilho=gatilho, somente=somente,
    )


def observar(intervalo_s: Optional[float] = None, ciclos: Optional[int] = None) -> None:
    atualizacao.observar(FONTE, executar, intervalo_s=intervalo_s, ciclos=ciclos)
