"""Registro das fontes. Cada fonte é um pacote com `executar(...)` em `pipeline.py`.

Para adicionar uma fonte nova (issue #42): criar `config/fontes/<nome>.toml`,
o pacote `pipeline/fontes/<nome>/` com coleta, silver e gold seguindo o modelo
de `geo`, e registrar aqui.
"""

from __future__ import annotations

import importlib
from types import ModuleType

FONTES = {
    "geo": "pipeline.fontes.geo.pipeline",
    "ibge": "pipeline.fontes.ibge.pipeline",
    "disque100": "pipeline.fontes.disque100.pipeline",
    "unidades": "pipeline.fontes.unidades.pipeline",
    "tabnet_dive": "pipeline.fontes.tabnet_dive.pipeline",
    # as três abaixo leem a base da geo, então vêm depois dela na rodada `todas`
    "anatel_cobertura": "pipeline.fontes.anatel_cobertura.pipeline",
    "osrm": "pipeline.fontes.osrm.pipeline",
    "conexis_antenas": "pipeline.fontes.conexis_antenas.pipeline",
}


def carregar(nome: str) -> ModuleType:
    if nome not in FONTES:
        raise KeyError(f"fonte desconhecida: {nome}. Disponíveis: {', '.join(FONTES)}")
    return importlib.import_module(FONTES[nome])
