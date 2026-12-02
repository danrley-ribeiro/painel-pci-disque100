"""Constantes das análises complementares: públicos, métodos de série, vizinhança, Apriori e selos."""

from __future__ import annotations


# Públicos do painel: o alvo principal da #31 (crianças, adolescentes e idosos) e os dois grupos.
PUBLICOS = {"total": "Crianças, adolescentes e idosos", "criancas": "Crianças e adolescentes", "idosos": "Pessoas idosas"}


# Séries propostas que não estavam no código da #31. SARIMA sobre log(1 + y), ordem fixa e simples
# (o histórico tem de 36 a 54 meses por origem: não comporta busca de ordem sem sobreajuste).
ORDEM_SARIMA = (1, 1, 1)
ORDEM_SAZONAL_SARIMA = (0, 1, 1, 12)
PERIODO_SAZONAL = 12


# Rótulos dos métodos, na ordem de exibição. Os três primeiros são os da #31 (conferidos com o JSON dela).
METODOS = {
    "conjunto": "Conjunto da #31 (nível por dia útil + XGBoost)",
    "nivel_dia_util": "Nível por dia útil (180 dias)",
    "xgboost": "XGBoost global",
    "sarima": "SARIMA (1,1,1)(0,1,1)12",
    "ets": "ETS amortecido (Holt-Winters)",
    "theta": "Theta",
    "ingenua": "Ingênua: mesmo mês do ano anterior",
}


# Prophet (proposto na N2): testado no benchmark da #31 e retirado do projeto. A biblioteca não é mais
# dependência; o número vem do documento da #31 e a página indica essa origem.
PROPHET_PUBLICADO = {"razao_mae_ingenua_alvo_principal": 0.833, "fonte": "docs/modelos/previsao_pericial.md",
                     "leitura": "não vence a ingênua na fase estável (C); extrapolava o crescimento de 2021–2023"}


# Moran e LISA: permutações com semente fixa e corte de significância.
PERMUTACOES = 999
SEMENTE = 20261030
ALFA = 0.05


# Apriori sobre as denúncias periciais (uma transação por denúncia).
CAMPOS_APRIORI = {
    "relacao_vitima_suspeito": "relação",
    "cenario_violacao": "local",
    "genero_vitima": "gênero da vítima",
    "violacao": "violação",
}
SUPORTE_MINIMO = 0.03
CONFIANCA_MINIMA = 0.5
LIFT_MINIMO = 1.2
TAMANHO_MAXIMO = 3


SELOS = ("sustenta a decisão", "pouco conclusivo", "descartado", "referência")
