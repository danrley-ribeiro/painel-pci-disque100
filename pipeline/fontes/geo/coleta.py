"""Coleta da fonte geo: como buscar cada recurso de `config/fontes/geo.toml`.

Só o "como buscar" é desta fonte. Periodicidade, deduplicação por hash e
falha de fonte são tratadas em `pipeline.nucleo.etapas.coletar`.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Dict, Optional

from pipeline.clientes.ibge import IBGEClient
from pipeline.clientes.overpass import (OverpassClient, consulta_ferrovias, consulta_rodovias,
                                        consulta_sedes, consulta_transportes)
from pipeline.fontes.geo import FONTE
from pipeline.nucleo import bronze, etapas
from pipeline.nucleo.config import carregar
from pipeline.nucleo.controle import Execucao
from pipeline.nucleo.etapas import Coletor, origem_http
from pipeline.nucleo.http import Resposta


def _referencia_osm(conteudo: bytes) -> Optional[str]:
    """Data da base do OSM usada pelo servidor (`osm3s.timestamp_osm_base`)."""
    try:
        return json.loads(conteudo).get("osm3s", {}).get("timestamp_osm_base")
    except ValueError:
        return None


def _parte_estavel_osm(conteudo: bytes) -> bytes:
    """Só os elementos: o cabeçalho `osm3s` muda a cada consulta mesmo sem edição no mapa."""
    return json.dumps(json.loads(conteudo)["elements"], sort_keys=True, ensure_ascii=False).encode("utf-8")


def coletores(cfg_fonte: Dict[str, Any]) -> Dict[str, Coletor]:
    geral = carregar().geral
    uf = geral["projeto"]["uf_sigla"]
    rec = cfg_fonte["recursos"]
    ibge = IBGEClient()
    ov_cfg = cfg_fonte["overpass"]
    osm = OverpassClient(ov_cfg["espelhos"], int(ov_cfg["timeout_consulta_s"]), ov_cfg["area"])

    def http(resp_fn: Callable[[], Resposta], **extra: Any) -> Callable[[], tuple]:
        def f() -> tuple:
            r = resp_fn()
            return r.conteudo, "json", origem_http(r, **extra)
        return f

    def overpass(consulta: str) -> Callable[[], tuple]:
        def f() -> tuple:
            r = osm.consultar(consulta)
            return r.conteudo, "json", origem_http(r, consulta=osm.montar(consulta),
                                                    referencia_fonte=_referencia_osm(r.conteudo),
                                                    _hash_de=_parte_estavel_osm(r.conteudo))
        return f

    def arquivo_local() -> tuple:
        caminho = carregar().caminhos.raiz / rec["pci_unidades"]["arquivo"]
        return caminho.read_bytes(), "json", {"arquivo": rec["pci_unidades"]["arquivo"]}

    censo = rec["ibge_censo_2022"]
    return {
        "ibge_municipios": Coletor(http(lambda: ibge.bruto_municipios(uf))),
        "ibge_malha_minima": Coletor(http(lambda: ibge.bruto_malha_municipios(uf, rec["ibge_malha_minima"]["qualidade"]),
                                          qualidade=rec["ibge_malha_minima"]["qualidade"])),
        "ibge_malha_analise": Coletor(http(lambda: ibge.bruto_malha_municipios(uf, rec["ibge_malha_analise"]["qualidade"]),
                                           qualidade=rec["ibge_malha_analise"]["qualidade"])),
        "ibge_malha_metadados": Coletor(http(lambda: ibge.bruto_metadados_malha(uf))),
        "ibge_censo_2022": Coletor(http(lambda: ibge.bruto_sidra(censo["tabela"], censo["variaveis"], censo["periodo"], uf),
                                        tabela=censo["tabela"], variaveis=censo["variaveis"]),
                                   periodo=str(censo["periodo"])),
        "osm_sedes": Coletor(overpass(consulta_sedes())),
        "osm_rodovias": Coletor(overpass(consulta_rodovias(rec["osm_rodovias"]["classes"]))),
        "osm_ferrovias": Coletor(overpass(consulta_ferrovias())),
        "osm_transportes": Coletor(overpass(consulta_transportes())),
        "pci_unidades": Coletor(arquivo_local),
    }


def coletar(ex: Execucao, cfg_fonte: Dict[str, Any], forcar: bool = False,
            somente: Optional[list] = None) -> Dict[str, bronze.VersaoBronze]:
    """Garante uma versão no bronze para cada recurso (lógica comum em `pipeline.nucleo.etapas`)."""
    return etapas.coletar(ex, FONTE, cfg_fonte, coletores(cfg_fonte), forcar=forcar, somente=somente)
