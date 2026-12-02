"""Exportação da fonte conexis_antenas: saídas para o painel (data/processed) e dicionário de dados.

- `sc_antenas_movel_municipios.json`: antenas e isolamento dos 295 municípios;
- `sc_municipios_isolados_poucas_antenas.csv`: só os isolados com poucas antenas 4G/5G (issue #30);
- `docs/dados/conexis_antenas_dicionario.md`.
"""

from __future__ import annotations

import json
from typing import Any, Dict

from pipeline.fontes.conexis_antenas import FONTE, RECURSO
from pipeline.nucleo import base, bronze, dicionario
from pipeline.nucleo.config import carregar

AVISO = ("Há uma linha por operadora e estação, sem raio de alcance: mede a presença de infraestrutura "
         "(operadoras e antenas 4G/5G no município), não a área efetivamente coberta.")


def exportar(cfg: Dict[str, Any]) -> Dict[str, Any]:
    c = carregar().caminhos
    ex = cfg["exportacao"]
    cob = cfg["cobertura"]
    ultima = bronze.ultima(FONTE, RECURSO)
    with base.conexao(FONTE, somente_leitura=True) as con:
        mun = con.execute("SELECT * FROM conexis_antenas.cobertura_municipio ORDER BY cod_ibge").pl()
        lista = con.execute("SELECT * FROM conexis_antenas.v_isolados_baixa_cobertura").pl()
        erbs_total = con.execute("SELECT count(*) FROM conexis_antenas.erbs").fetchone()[0]

    destino_json = c.processados / ex["json"]
    destino_json.parent.mkdir(parents=True, exist_ok=True)
    destino_json.write_text(json.dumps({
        "metadata": {
            "fonte": "Conexis, Mapa de Antenas (dados da Anatel)",
            "referencia": ultima.metadados.get("referencia_fonte") if ultima else None,
            "erbs_sc": erbs_total,
            "baixa_cobertura": f"menos de {cob['min_operadoras_dados']} operadoras com 4G/5G ou menos de "
                               f"{cob['min_erbs_dados']} antenas 4G/5G",
            "isolado": f"mais de {cob['isolado_acima_km']:g} km pela estrada até a unidade da Polícia Científica",
            "aviso": AVISO,
        },
        "municipios": mun.to_dicts(),
    }, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

    destino_csv = c.processados / ex["csv_lista"]
    lista.write_csv(destino_csv)

    docs = c.raiz / "docs" / "dados" / "conexis_antenas_dicionario.md"
    dicionario.gerar(FONTE, FONTE, docs, "Latitude e longitude em grau decimal (S e W negativos). " + AVISO)
    return {ex["json"]: destino_json.stat().st_size, ex["csv_lista"]: destino_csv.stat().st_size,
            "conexis_antenas_dicionario.md": docs.stat().st_size}
