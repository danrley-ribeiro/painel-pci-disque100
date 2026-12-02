"""Indício de subnotificação: SINAN x Disque 100 por município e público (#54; feedback da banca na #34, itens 2 e 3).

Compara as notificações de violência da Saúde (SINAN, TABNET DIVE) com as denúncias do Disque 100 em cada
município, suaviza a razão por Bayes empírico para os municípios pequenos, relaciona a razão com o tempo de estrada
até a PCI (OSRM) e a telefonia (Anatel/Conexis), testa se o efeito difere entre crianças e idosos e cruza o
indício com as zonas prioritárias da #32. Saídas em `data/processed`.
"""

from .pipeline import executar

__all__ = ["executar"]
