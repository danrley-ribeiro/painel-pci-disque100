"""Rodada da fonte tabnet_dive: coleta -> silver -> gold (lógica comum em `pipeline.nucleo.etapas`)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pipeline.fontes.tabnet_dive import FONTE, anos, coleta, exportar, gold, silver
from pipeline.nucleo import atualizacao, etapas


def executar(forcar: bool = False, gatilho: str = "manual", somente: Optional[List[str]] = None) -> Dict[str, Any]:
    # os anos são definidos uma vez por rodada: coleta, regras e gold usam o mesmo conjunto,
    # e no `--observar` o ano novo entra na virada sem reiniciar
    lista = anos()
    return etapas.executar_fonte(
        FONTE, coletores=lambda cfg: coleta.coletores(cfg, lista), tabelas=silver.tabelas(lista),
        regras=lambda cfg: silver.regras(cfg, lista),
        gold=gold.construir, exportar=exportar.exportar, forcar=forcar, gatilho=gatilho, somente=somente,
    )


def observar(intervalo_s: Optional[float] = None, ciclos: Optional[int] = None) -> None:
    atualizacao.observar(FONTE, executar, intervalo_s=intervalo_s, ciclos=ciclos)
