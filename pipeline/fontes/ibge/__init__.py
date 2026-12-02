"""Fonte IBGE: população do Censo 2022, estimativas anuais e faixas etárias.

Etapas:
    coleta.py    APIs IBGE/SIDRA -> bronze, buscando somente períodos novos
    silver.py    bronze -> silver, com regras de qualidade
    gold.py      silver -> esquema `ibge` na base DuckDB da fonte
    exportar.py  dicionário de dados em docs/dados/ibge_dicionario.md
    pipeline.py  orquestra coleta, transformação e atualização
"""

FONTE = "ibge"
ESQUEMA = "ibge"
