"""Saídas do gold da fonte IBGE: dicionário de dados em `docs/dados/`."""

from __future__ import annotations

from typing import Any, Dict

from pipeline.fontes.ibge import FONTE, ESQUEMA
from pipeline.nucleo.config import carregar
from pipeline.nucleo.dicionario import gerar
from pipeline.nucleo.log import obter

log = obter("ibge.exportar")


def exportar(cfg: Dict[str, Any]) -> Dict[str, Any]:
    destino = carregar().caminhos.raiz / "docs" / "dados" / "ibge_dicionario.md"
    n = gerar(FONTE, ESQUEMA, destino, nota="População em habitantes; faixas etárias do SIDRA 9514.")
    log.info("dicionário: %s tabelas em %s", n, destino.name)
    return {"ibge_dicionario.md": n}
