"""Exportação da fonte tabnet_dive: dicionário de dados gerado do catálogo."""

from __future__ import annotations

from typing import Any, Dict

from pipeline.fontes.tabnet_dive import FONTE
from pipeline.nucleo import dicionario
from pipeline.nucleo.config import carregar


def exportar(cfg: Dict[str, Any]) -> Dict[str, Any]:
    destino = carregar().caminhos.raiz / "docs" / "dados" / "tabnet_dive_dicionario.md"
    dicionario.gerar(FONTE, FONTE, destino,
                     "Idade em anos; grupo etário: criança 0 a 11, adolescente 12 a 17, adulto 18 a 59, idoso 60 ou mais.")
    return {"tabnet_dive_dicionario.md": destino.stat().st_size}
