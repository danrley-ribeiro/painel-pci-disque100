"""Constantes da comparação de cenários: período, limiares de acesso, grade de cenários e hipóteses de operação."""

from __future__ import annotations

from .._compartilhado import FRACAO_15_A_17  # noqa: F401  (mesma população-alvo da #32)

# Anos completos do Disque 100 usados no modelo de demanda; 2026 tem só o 1º semestre.
ANOS = (2021, 2022, 2023, 2024, 2025)
ANO_TESTE = 2025
# Ano de referência dos cenários: 1º semestre observado + 2º semestre previsto pela #31.
ANO_REFERENCIA = 2026


# Ponto de partida da demanda. A sede concentra a maior parte dos moradores; o centroide (usado na N2 e na #29)
# superestima o vazio em municípios de área grande (Lages: 61 min do centroide, 2 min da sede).
ORIGENS = ("sede", "centroide")
ORIGEM_PADRAO = "sede"

# Limiar do vazio pericial em minutos de carro. 60 min é o corte da #31 e da #32; 45 e 90 são a sensibilidade.
LIMIARES = (45, 60, 90)
LIMIAR_PADRAO = 60

K_MAXIMO = 3

# Teto de paradas de cada Unidade Móvel no circuito mensal (valores pré-calculados para o painel). O circuito
# para antes quando nenhuma parada a mais reduz o vazio.
PARADAS = (5, 10, 20)
PARADAS_PADRAO = 10


# Hipóteses de operação da Unidade Móvel. Não há dado oficial: valores de referência, ajustáveis no painel.
DIAS_OPERACAO_MES = 20
# Parada a até 2 h da base (uma PCI): a equipe vai e volta no mesmo dia.
MINUTOS_BASE_MAXIMO = 120
ATENDIMENTOS_DIA = 8
# Custo anual (R$ milhões), montado com a prestação de contas de 2022 da Polícia Civil de SC (Fundo de Melhoria da
# Polícia Civil, UG 160084; https://pc.sc.gov.br/?page_id=7341). É a fonte oficial de segurança pública do estado
# com despesa e quadro abertos; a Polícia Científica não publica o equivalente. Serve de ordem de grandeza.
FONTE_CUSTOS = "Prestação de contas 2022 da Polícia Civil de SC (FUMPC, UG 160084): https://pc.sc.gov.br/?page_id=7341"
PESSOAL_2022 = 803_736_550.64          # ação 0949, administração de pessoal e encargos sociais (empenhado)
EQUIPAMENTOS_2022 = 64_166_046.03      # ação 1005, equipamentos e materiais
CUSTEIO_2022 = 48_265_418.29           # ação 0002, administração e manutenção dos serviços gerais
MANUTENCAO_VEICULOS_2022 = 10_656_236.90  # ação 0262
SERVIDORES_ATIVOS_2022 = 3_427         # efetivos, média de janeiro a maio de 2022 (relatório de gestão)
IMOVEIS_2022 = 405
VEICULOS_2022 = 1_965
CUSTO_SERVIDOR_MI = (PESSOAL_2022 + EQUIPAMENTOS_2022) / SERVIDORES_ATIVOS_2022 / 1e6   # ~R$ 0,253 mi/ano
CUSTEIO_IMOVEL_MI = CUSTEIO_2022 / IMOVEIS_2022 / 1e6                                     # ~R$ 0,119 mi/ano
MANUTENCAO_VEICULO_MI = MANUTENCAO_VEICULOS_2022 / VEICULOS_2022 / 1e6                   # ~R$ 0,005 mi/ano
# Hipóteses do grupo (sem dado oficial): equipe e veículos de cada unidade e amortização do veículo adaptado.
EQUIPE_NUCLEO = 7        # 2 peritos criminais, 1 médico-legista, 2 auxiliares, 1 técnico e 1 administrativo
VIATURAS_NUCLEO = 2
EQUIPE_MOVEL = 4         # perito, médico-legista ou perito, auxiliar e motorista
AMORTIZACAO_VEICULO_MOVEL_MI = 0.5 / 8   # veículo adaptado de R$ 0,5 mi em 8 anos
CUSTO_NUCLEO_ANUAL_MI = round(EQUIPE_NUCLEO * CUSTO_SERVIDOR_MI + CUSTEIO_IMOVEL_MI
                              + VIATURAS_NUCLEO * MANUTENCAO_VEICULO_MI, 2)
CUSTO_MOVEL_ANUAL_MI = round(EQUIPE_MOVEL * CUSTO_SERVIDOR_MI + MANUTENCAO_VEICULO_MI + AMORTIZACAO_VEICULO_MOVEL_MI, 2)


# Demanda urgente: crimes sexuais (vestígios se perdem em horas) ou denúncia emergencial (risco de morte,
# flagrante, sangramento). Só um posto fixo atende; a Unidade Móvel atende a demanda agendável.
CATEGORIA_URGENTE = "CRIMES_SEXUAIS"
# Peso do prior estadual na proporção urgente de cada município (equivale a 20 casos): evita 0% ou 100% por acaso.
PESO_PRIOR_URGENTE = 20

# Faixas da recomendação municipal.
LIMIAR_REFORCO_MIN = 30           # perto da PCI: o problema é capacidade, não acesso
QUANTIL_CARGA_REFORCO = 0.75      # PCI no quartil superior de carga
URGENTES_NUCLEO_ANO = 1.0         # casos urgentes por ano no município que pedem posto fixo

SEMENTE = 42
