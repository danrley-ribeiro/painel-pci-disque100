"""Exportação da fonte anatel_cobertura: saídas para o painel (data/processed) e dicionário de dados.

- `sc_cobertura_movel_municipios.json`: cobertura e isolamento dos 295 municípios;
- `sc_municipios_isolados_baixa_cobertura.csv`: só os isolados com cobertura baixa ou crítica;
- `docs/dados/anatel_cobertura_dicionario.md`.
"""

from __future__ import annotations

import json
from typing import Any, Dict

from pipeline.fontes.anatel_cobertura import FONTE, RECURSO
from pipeline.nucleo import base, bronze, dicionario
from pipeline.nucleo.config import carregar

AVISO = ("Cobertura estimada pela Anatel (sistema Mosaico, modelo de propagação ITU-R P.1812) a partir das "
         "estações licenciadas; não é medição em campo. Pode haver ponto sem sinal dentro da área coberta.")


def exportar(cfg: Dict[str, Any]) -> Dict[str, Any]:
    c = carregar().caminhos
    ex = cfg["exportacao"]
    cob = cfg["cobertura"]
    ultima = bronze.ultima(FONTE, RECURSO)
    with base.conexao(FONTE, somente_leitura=True) as con:
        mun = con.execute("SELECT * FROM anatel_cobertura.cobertura_municipio ORDER BY cod_ibge").pl()
        lista = con.execute("SELECT * FROM anatel_cobertura.v_isolados_baixa_cobertura").pl()

    destino_json = c.processados / ex["json"]
    destino_json.parent.mkdir(parents=True, exist_ok=True)
    destino_json.write_text(json.dumps({
        "metadata": {
            "fonte": "Anatel, dados abertos de cobertura móvel (cobertura_movel.zip)",
            "url": cfg["anatel"]["url_zip"],
            "referencia": ultima.metadados.get("referencia_fonte") if ultima else None,
            "arquivo": ultima.metadados.get("arquivo_zip") if ultima else None,
            "cobertura_critica": f"menos de {cob['critica_moradores_pct']:g}% dos moradores ou menos de "
                                 f"{cob['critica_area_pct']:g}% da área com 4G/5G",
            "cobertura_baixa": f"menos de {cob['baixa_moradores_pct']:g}% dos moradores ou menos de "
                               f"{cob['baixa_area_pct']:g}% da área com 4G/5G",
            "isolado": f"mais de {cob['isolado_acima_km']:g} km pela estrada até a unidade da Polícia Científica",
            "municipios_isolados_baixa_cobertura": lista.height,
            "aviso": AVISO,
        },
        "municipios": mun.to_dicts(),
    }, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

    destino_csv = c.processados / ex["csv_lista"]
    lista.write_csv(destino_csv)

    docs = c.raiz / "docs" / "dados" / "anatel_cobertura_dicionario.md"
    dicionario.gerar(FONTE, FONTE, docs, "Percentuais de 0 a 100. " + AVISO)
    return {ex["json"]: destino_json.stat().st_size, ex["csv_lista"]: destino_csv.stat().st_size,
            "anatel_cobertura_dicionario.md": docs.stat().st_size}
