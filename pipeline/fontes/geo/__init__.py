"""Fonte GEO (issue #43): municípios, malha territorial, malha viária e transportes de SC.

Etapas, cada uma num módulo:

    coleta.py    fontes externas  -> bronze   (data/bronze/geo/<recurso>/)
    silver.py    bronze           -> silver   (data/silver/geo/*.parquet), com portão de qualidade
    rede.py      grafo da malha viária e menor caminho (usado pelo gold)
    gold.py      silver           -> gold     (esquema `geo` em data/database/fontes/fonte_geo.duckdb)
    exportar.py  gold             -> arquivos do painel (data/processed/)
    pipeline.py  orquestra tudo, decide o que reprocessar e roda o modo observação
"""

FONTE = "geo"
