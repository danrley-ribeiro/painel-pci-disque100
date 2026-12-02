"""Exportação da fonte osrm: tabela para o painel (data/processed) e dicionário de dados.

- `sc_municipios_tempo_pci.json`: os 295 municípios, com a comparação com a N2;
- `sc_municipios_tempo_pci.csv`: a mesma tabela em CSV;
- `docs/dados/osrm_dicionario.md`.
"""

from __future__ import annotations

import json
from typing import Any, Dict

from pipeline.fontes.osrm import FONTE, RECURSO
from pipeline.nucleo import base, bronze, dicionario
from pipeline.nucleo.config import carregar

AVISO = ("Tempo de carro do OSRM (malha do OpenStreetMap, velocidades padrão por tipo de via, sem trânsito), "
         "do centroide do município até a unidade da Polícia Científica mais próxima pelo tempo. As coordenadas "
         "das unidades são do centro da cidade, não do endereço.")


def exportar(cfg: Dict[str, Any]) -> Dict[str, Any]:
    c = carregar().caminhos
    ex = cfg["exportacao"]
    ultima = bronze.ultima(FONTE, RECURSO)
    with base.conexao(FONTE, somente_leitura=True) as con:
        tempo = con.execute("SELECT * FROM osrm.tempo_pci ORDER BY cod_ibge").pl()
        n2 = con.execute("SELECT * FROM osrm.comparacao_n2").pl()

    destino_json = c.processados / ex["json"]
    destino_json.parent.mkdir(parents=True, exist_ok=True)
    destino_json.write_text(json.dumps({
        "metadata": {
            "metodo": "osrm_table_driving",
            "servidor": cfg["osrm"]["url_base"],
            "coletado_em": ultima.coletado_em.isoformat() if ultima else None,
            "partida": "centroide do município (geo.dim_municipios); a sede vem nas colunas *_sede",
            "chegada": "unidade da Polícia Científica mais próxima pelo tempo (geo.unidades_pci, 30 unidades)",
            "aviso": AVISO,
            "comparacao_n2": n2.to_dicts(),
        },
        "municipios": tempo.to_dicts(),
    }, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

    destino_csv = c.processados / ex["csv"]
    tempo.write_csv(destino_csv)

    docs = c.raiz / "docs" / "dados" / "osrm_dicionario.md"
    dicionario.gerar(FONTE, FONTE, docs, AVISO)
    return {ex["json"]: destino_json.stat().st_size, ex["csv"]: destino_csv.stat().st_size,
            "osrm_dicionario.md": docs.stat().st_size}
