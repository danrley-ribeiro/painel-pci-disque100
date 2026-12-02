"""Fonte UNIDADES (issue #49): unidades da Polícia Científica de SC.

    coleta.py    portal da PCI-SC -> bronze   (data/bronze/unidades/pci_portal/)
    silver.py    bronze           -> silver   (data/silver/unidades/*.parquet), com portão de qualidade
    gold.py      silver           -> gold     (esquema `unidades` em data/database/fontes/fonte_unidades.duckdb)
    exportar.py  gold             -> data/processed/unidades_policia_cientifica_sc.json (lido pela fonte geo)
    pipeline.py  orquestra tudo e roda o modo observação
"""

FONTE = "unidades"
