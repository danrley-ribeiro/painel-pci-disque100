"""Classificação do grupo vulnerável com XGBoost (#33).

Treina com o Disque 100 de SC até 2024, testa em 2025 e imputa o grupo nos registros sem rótulo
(2023/1); as features municipais vêm das bases IBGE, DIVE/SC, OSRM e Anatel da base DuckDB.
"""

from .pipeline import executar

__all__ = ["executar"]
