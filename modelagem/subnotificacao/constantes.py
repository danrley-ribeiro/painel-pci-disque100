"""Constantes do indício de subnotificação: período, públicos, regra do indício e especificações dos modelos."""

from __future__ import annotations

from .._compartilhado import FRACAO_15_A_17  # noqa: F401  (mesma população-alvo da #32 e da #10)

# Anos completos nas duas fontes. 2026 fica de fora: o Disque 100 tem só o 1º semestre e o SINAN ainda recebe
# notificações atrasadas do ano corrente.
ANOS = (2021, 2022, 2023, 2024, 2025)

# Público -> grupos etários do SINAN (TABNET DIVE: criança 0 a 11, adolescente 12 a 17, idoso 60+) e a coluna do
# Disque 100 que marca o público na denúncia.
PUBLICOS = {
    "criancas": {"sinan": ("crianca", "adolescente"), "disque100": "is_crianca",
                 "rotulo": "Crianças e adolescentes (0 a 17)"},
    "idosos": {"sinan": ("idoso",), "disque100": "is_idoso", "rotulo": "Pessoas idosas (60+)"},
}

# Regra do indício: probabilidade a posteriori mínima de o município estar além do limite indicado.
PROB_INDICIO = 0.90
# Tamanho mínimo da divergência: razão menor que a metade (ou maior que o dobro) da do município típico; taxa de
# registro menor que a metade da típica. Sem esse limite, nos municípios grandes qualquer desvio pequeno vira
# "certeza" (com 0,90 de probabilidade e sem limite, 264 dos 295 municípios tinham indício em crianças).
FATOR_INDICIO = 2.0
# Intervalo de credibilidade publicado para a proporção suavizada.
CREDIBILIDADE = 0.90

ALFA = 0.05

# Chave da comparação entre públicos no JSON (razão do efeito nos idosos pelo efeito nas crianças); lida também
# pelo registro de modelos (modelagem/analises_complementares/registro.py).
DIFERENCA = "idosos ÷ crianças"

# Covariáveis comuns. minutos_10: minutos da sede até a PCI mais rápida (OSRM, a mesma medida do IRR da #10);
# cobertura_4g5g_10: moradores com 4G/5G (Anatel) em dezenas de %; log_densidade: hab./km² (Censo 2022).
COVARIAVEIS = "minutos_10 + cobertura_4g5g_10 + log_densidade"
# Sensibilidade da telefonia com as antenas da Conexis no lugar da cobertura da Anatel.
COVARIAVEIS_CONEXIS = "minutos_10 + log_erbs_10mil + log_densidade"

# Proporção SINAN / (SINAN + Disque 100), por município e ano (binomial com erro agrupado por município). Só o lado
# direito: a resposta são as contagens (SINAN, Disque 100) como sucessos e fracassos, em modelo._ajustar_binomial.
FORMULA_PROPORCAO = f"~ C(ano) + {COVARIAVEIS} + C(regiao)"
FORMULA_PROPORCAO_CONEXIS = f"~ C(ano) + {COVARIAVEIS_CONEXIS} + C(regiao)"
# Contagem de cada canal com offset da população do público (binomial negativa).
FORMULA_CANAL = f"casos ~ C(ano) + {COVARIAVEIS} + C(regiao)"
# Replicação do IRR da #10/#34 por público: mesma fórmula de modelagem/cenarios_cobertura/demanda.py, com a demanda
# pericial e a taxa DIVE do próprio público.
FORMULA_REPLICACAO = ("casos ~ C(ano) + minutos_10 + log_densidade + cobertura_4g5g_10 + pct_idosos + log_taxa_dive"
                      " + C(regiao)")

# Termos cujo efeito é comparado entre crianças e idosos.
TERMOS_TESTADOS = ("minutos_10", "cobertura_4g5g_10")
TERMOS_TESTADOS_CONEXIS = ("minutos_10", "log_erbs_10mil")
