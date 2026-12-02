"""Constantes da previsão: início do histórico, origens da avaliação e grupos modelados."""

from __future__ import annotations

import pandas as pd


INICIO = pd.Timestamp("2021-01-01")


# Avaliação de 2025 em duas origens semestrais (como as publicações do Disque 100): previsões de
# janeiro a junho feitas em 12/2024 e de julho a dezembro feitas em 06/2025.
ORIGENS_AVALIACAO = (pd.Timestamp("2024-12-01"), pd.Timestamp("2025-06-01"))


MESES_AVALIACAO = pd.date_range("2025-01-01", periods=12, freq="MS")


FIM_RETROTESTE = pd.Timestamp("2025-12-01")


GRUPOS = {"total": "crianças, adolescentes e idosos", "criancas": "crianças e adolescentes", "idosos": "pessoas idosas"}
