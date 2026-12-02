"""Constantes da comparação entre crianças/adolescentes e pessoas idosas: período, grupos, dimensões e hipóteses."""

from __future__ import annotations

# Anos completos do Disque 100 (2026 tem só o 1º semestre).
ANOS = (2021, 2022, 2023, 2024, 2025)

CRIANCAS = "Crianças e adolescentes"
IDOSOS = "Pessoas idosas"
GRUPOS = (CRIANCAS, IDOSOS)

# Recortes: todas as denúncias e só as com indício penal (proxy de interesse pericial).
TODOS = "Todos os registros"
RECORTE_PENAL = "Recorte com indício penal (proxy PCI)"
RECORTES = (TODOS, RECORTE_PENAL)

# Dimensão -> rótulo. A ordem é a das tabelas publicadas.
DIMENSOES = {
    "tipo_violacao": "Tipo de violação",
    "violencia_sexual": "Classificação sexual da violação",
    "relacao_suspeito": "Relação vítima-suspeito",
    "cenario": "Local/cenário da violação",
    "cenario_domicilio_vs_via_publica": "Domicílio versus via pública",
    "emergencial": "Caráter emergencial",
    "genero": "Gênero da vítima",
    "territorio": "Município do fato",
}

# Valor esperado mínimo por célula: categorias com frequência conjunta abaixo do necessário são agregadas.
ESPERADO_MINIMO = 5
ALFA = 0.05
# |resíduo padronizado ajustado| a partir do qual a célula é destacada (exploratório).
Z_DESTAQUE = 1.96
# Quantas células destacadas entram no texto da síntese.
MAXIMO_DESTAQUES = 6

HIPOTESES = [
    {"dimensao": "tipo_violacao",
     "hipotese_nula": "A distribuição dos tipos de violação é igual entre os grupos.",
     "hipotese_alternativa": "A distribuição dos tipos de violação difere entre os grupos.",
     "direcao_previa": "Verificar se violências sexuais pesam mais entre crianças/adolescentes."},
    {"dimensao": "violencia_sexual",
     "hipotese_nula": "A proporção de denúncias com classificação sexual é igual entre os grupos.",
     "hipotese_alternativa": "A proporção de denúncias com classificação sexual difere entre os grupos.",
     "direcao_previa": "Maior proporção entre crianças e adolescentes."},
    {"dimensao": "relacao_suspeito",
     "hipotese_nula": "A distribuição da relação com o suspeito é igual entre os grupos.",
     "hipotese_alternativa": "A distribuição da relação com o suspeito difere entre os grupos.",
     "direcao_previa": "Verificar se filhos/familiares/cuidadores aparecem mais entre pessoas idosas."},
    {"dimensao": "cenario",
     "hipotese_nula": "A distribuição do local/cenário é igual entre os grupos.",
     "hipotese_alternativa": "A distribuição do local/cenário difere entre os grupos.",
     "direcao_previa": "Verificar diferenças entre domicílio e via pública e concentração territorial."},
    {"dimensao": "cenario_domicilio_vs_via_publica",
     "hipotese_nula": "A proporção de domicílio e via pública é igual entre os grupos.",
     "hipotese_alternativa": "A proporção de domicílio e via pública difere entre os grupos.",
     "direcao_previa": "Verificar domicílio relativamente mais frequente em denúncias de idosos e via pública em denúncias de crianças."},
    {"dimensao": "emergencial",
     "hipotese_nula": "A proporção de denúncias emergenciais é igual entre os grupos.",
     "hipotese_alternativa": "A proporção de denúncias emergenciais difere entre os grupos.",
     "direcao_previa": "Diferença sem direção definida antes da análise."},
    {"dimensao": "genero",
     "hipotese_nula": "A distribuição de gênero registrado é igual entre os grupos.",
     "hipotese_alternativa": "A distribuição de gênero registrado difere entre os grupos.",
     "direcao_previa": "Diferença sem direção definida antes da análise."},
    {"dimensao": "territorio",
     "hipotese_nula": "A distribuição municipal das denúncias é igual entre os grupos.",
     "hipotese_alternativa": "A distribuição municipal das denúncias difere entre os grupos.",
     "direcao_previa": "Verificar se denúncias envolvendo pessoas idosas se concentram em menos municípios."},
]

# Leitura para a Polícia Científica de cada dimensão (sempre exploratória).
IMPLICACOES = {
    "tipo_violacao": "Pode orientar a preparação de fluxos e competências por tipo de ocorrência; os registros não confirmam crime nem perícia realizada.",
    "relacao_suspeito": "Pode apoiar coleta contextual e planejamento de escuta; relação registrada não identifica autoria nem deve ser usada isoladamente para suspeição.",
    "cenario": "Pode informar protocolos de atendimento e logística conforme o local registrado; não prova onde ou como o fato ocorreu.",
    "emergencial": "Pode ajudar a revisar triagem e articulação de resposta; o campo é classificação da denúncia, não validação de urgência pela PCI.",
    "genero": "Pode subsidiar atendimento sensível às vítimas e revisar lacunas de registro; não justifica presumir perfil individual.",
    "territorio": "Pode orientar discussão de cobertura territorial e visualização no painel; denúncias registradas não equivalem a prevalência nem demanda pericial.",
}
IMPLICACAO_PADRAO = "Usar como sinal para investigação de processo, com as limitações descritas no relatório."
