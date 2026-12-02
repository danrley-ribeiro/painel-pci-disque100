"""Orquestração da fonte geo: coleta -> silver -> gold -> exportação.

Cada etapa só refaz o que mudou:
- coleta: respeita a periodicidade de cada recurso e deduplica por hash;
- silver: refaz a tabela só se o hash do bronze de entrada mudou;
- gold: refaz só se algum silver, a configuração ou o código do gold mudou;
- exportação: acompanha o gold.

`observar()` repete o ciclo indefinidamente (lógica comum em
`pipeline.nucleo.atualizacao`). O intervalo entre ciclos é o menor tempo até
algum recurso vencer pela sua periodicidade, limitado pelo piso de
`config/pipeline.toml` ([atualizacao] intervalo_minimo_s). É uma atualização
quase em tempo real por sondagem: a fonte não avisa quando muda, então o
pipeline pergunta no ritmo que cada fonte justifica (o OSM muda todo dia; o
Censo, a cada década).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pipeline.fontes.geo import FONTE, coleta, exportar, gold, silver
from pipeline.nucleo import atualizacao, etapas


def executar(forcar: bool = False, gatilho: str = "manual", somente: Optional[List[str]] = None,
             exportar_saidas: bool = True) -> Dict[str, Any]:
    """Uma rodada completa. `somente` limita a coleta a alguns recursos (os demais usam o bronze vigente)."""
    return etapas.executar_fonte(
        FONTE, coletores=coleta.coletores, tabelas=silver.TABELAS, regras=silver.regras,
        gold=gold.construir, exportar=exportar.exportar if exportar_saidas else None,
        forcar=forcar, gatilho=gatilho, somente=somente,
    )


def segundos_ate_vencer() -> float:
    """Menor tempo (s) até algum recurso da fonte vencer."""
    return atualizacao.segundos_ate_vencer(FONTE)


def observar(intervalo_s: Optional[float] = None, ciclos: Optional[int] = None) -> None:
    """Modo observação: roda, espera o próximo vencimento (ou `intervalo_s`) e roda de novo."""
    atualizacao.observar(FONTE, executar, intervalo_s=intervalo_s, ciclos=ciclos)
