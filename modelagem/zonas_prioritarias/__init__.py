"""Zonas prioritárias de demanda de crianças, adolescentes e idosos para as Unidades Móveis (#32).

Agrupamento K-Means do centroide dos municípios, ponderado pela taxa de casos do Disque 100, com K escolhido
por silhouette e estabilidade entre anos. A prioridade de cada zona cruza a taxa com o tempo de estrada
até a PCI (OSRM). Saídas em `data/processed`, lidas pela aplicação (#35).
"""

from .pipeline import executar

__all__ = ["executar"]
