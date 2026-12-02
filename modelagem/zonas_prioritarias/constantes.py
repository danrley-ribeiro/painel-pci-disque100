"""Constantes do agrupamento: período, candidatos de K, critérios de estabilidade e de prioridade."""

from __future__ import annotations


# Anos completos do Disque 100 que formam as zonas e a avaliação de estabilidade. O ano seguinte
# (2026, só o 1º semestre nesta carga) fica de fora e serve de conferência fora do período.
ANOS = (2021, 2022, 2023, 2024, 2025)


K_CANDIDATOS = tuple(range(3, 13))


# K escolhido: o maior K cujas zonas se mantêm entre anos e na reamostragem (ARI >= 0,80).
ARI_MINIMO = 0.80


SEMENTE = 42
N_INIT = 20
# Com 50 reamostragens o ARI de bootstrap de K=6 oscilava entre 0,80 e 0,84 conforme a semente.
N_BOOTSTRAP = 200


# O IBGE agrupa 15 a 19 anos; 3/5 da faixa aproxima 15 a 17 (o Disque 100 conta adolescentes até 17). A mesma
# constante vale para todas as modelagens e fica em modelagem/_compartilhado.py.
from .._compartilhado import FRACAO_15_A_17  # noqa: E402,F401


# Corte de acesso já usado na #31 (acima_60min_osrm).
LIMITE_MINUTOS = 60


PRIORIDADES = ("Alta", "Média", "Baixa")


# Comparação com os métodos de densidade (comparacao.py). `min_samples` do DBSCAN é soma de pesos
# (taxa / média), isto é, "municípios de taxa média" dentro do raio.
DBSCAN_EPS_KM = tuple(range(10, 55, 5))
DBSCAN_MIN_SAMPLES = (2, 3, 4, 5, 6, 8, 10, 12, 15)
HDBSCAN_MIN_CLUSTER_SIZE = (5, 10, 15, 20, 30)
HDBSCAN_MIN_SAMPLES = (None, 3, 5)
GRUPOS_MINIMOS = 3
