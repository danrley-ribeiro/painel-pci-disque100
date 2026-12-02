"""Contrato de saída da comparação de cenários (versão 1): arquivos em `data/processed` e relatório JSON."""

from __future__ import annotations

import hashlib
import json
from importlib.metadata import version

from .constantes import (AMORTIZACAO_VEICULO_MOVEL_MI, ANO_REFERENCIA, ANO_TESTE, ANOS, ATENDIMENTOS_DIA,
                         CATEGORIA_URGENTE, CUSTEIO_IMOVEL_MI, CUSTO_MOVEL_ANUAL_MI, CUSTO_NUCLEO_ANUAL_MI,
                         CUSTO_SERVIDOR_MI, DIAS_OPERACAO_MES, EQUIPE_MOVEL, EQUIPE_NUCLEO, FONTE_CUSTOS,
                         FRACAO_15_A_17, K_MAXIMO, LIMIAR_PADRAO, LIMIAR_REFORCO_MIN, LIMIARES,
                         MANUTENCAO_VEICULO_MI, ORIGEM_PADRAO, ORIGENS, PARADAS, PARADAS_PADRAO, PESO_PRIOR_URGENTE,
                         QUANTIL_CARGA_REFORCO, VIATURAS_NUCLEO)
from .demanda import FEATURES, FORMULA
from .recomendacao import CLASSES, META_REDUCAO

VERSAO_CONTRATO = 1
ARQUIVO_METRICAS = "sc_cenarios_metricas.json"
ARQUIVOS = {
    "resumo": "sc_cenarios_resumo.parquet",
    "locais": "sc_cenarios_locais.parquet",
    "municipios": "sc_cenarios_municipios.parquet",
    "demanda": "sc_cenarios_demanda.parquet",
    "estabilidade": "sc_cenarios_estabilidade.parquet",
    "unidades": "sc_cenarios_unidades.parquet",
    "coeficientes": "sc_cenarios_coeficientes_demanda.parquet",
}


def gravar_parquets(saidas, destino):
    """Grava cada saída em Parquet e devolve o SHA-256 de cada arquivo."""
    destino.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for chave, df in saidas.items():
        caminho = destino / ARQUIVOS[chave]
        df.to_parquet(caminho, index=False)
        hashes[caminho.name] = hashlib.sha256(caminho.read_bytes()).hexdigest()
    return hashes


def gravar_resumo(resumo, destino):
    (destino / ARQUIVO_METRICAS).write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def montar_resumo(*, fontes, validacao, coeficientes, alpha, frases, recomendado, tabela_padrao, estabilidade,
                  total_projetado, hashes):
    """Relatório JSON: tipo de modelo, bases, features, validação, parâmetros, recomendação e hashes."""
    return {
        "issue": 10, "versao_contrato": VERSAO_CONTRATO, "situacao": "gerada",
        "tipo_modelo_saida": ("Prescritivo: otimização de localização (núcleos novos e paradas de Unidades Móveis "
                              "que minimizam os minutos-caso acima do limiar de acesso), alimentada por uma regressão "
                              "de contagem (binomial negativa com Bayes empírico) da demanda municipal. A classe "
                              "recomendada por município é uma regra derivada, não um classificador treinado"),
        "pergunta": "Unidades Móveis ou novos núcleos fixos: qual opção reduz mais o vazio pericial, e a que custo?",
        "unidade": "município (295); denúncias únicas periciais por ano (recorte da #46)",
        "bases_avaliacao": {
            "base_principal": "disque100.fato_denuncias: casos por município e ano, com a parte urgente "
                              f"({CATEGORIA_URGENTE} ou denúncia emergencial)",
            "tempo_estrada": "osrm.matriz_tempo (município até as 30 unidades) e osrm.matriz_municipios (município "
                             "até a sede de cada município, onde ficaria um núcleo ou uma parada), partida na sede "
                             "e no centroide",
            "unidades_pci": "unidades.pci_unidades e osrm.unidades: localização e tipo (Superintendência ou Núcleo)",
            "populacao": f"ibge.populacao_faixa_etaria (estrutura de 2022: 0 a 14 + {FRACAO_15_A_17:g} x 15 a 19 + "
                         "60 ou mais) aplicada a ibge.populacao_anual (2023 = média de 2022 e 2024)",
            "cobertura_movel": f"anatel_cobertura.cobertura_municipio ({fontes['periodo_anatel']}): variável do "
                               "modelo de demanda e alerta de envio de laudos nas paradas",
            "saude": "tabnet_dive.notificacoes: violência contra crianças e idosos (2021 a 2025), variável do modelo",
            "volume_futuro": f"#31 (sc_serie_mensal_pericial e sc_previsao_pericial): {ANO_REFERENCIA} = meses "
                             "observados + meses previstos, por região",
            "zonas": "#32 (sc_zonas_prioritarias_municipios): zona e prioridade, para leitura no mapa"},
        "integracoes": fontes,
        "modelo_demanda": {
            "tipo": "Regressão de contagem: binomial negativa (NB2) com offset log da população-alvo, combinada "
                    "com o histórico municipal por Bayes empírico (Poisson-gama)",
            "formula": FORMULA, "alpha": alpha,
            "features": {k: {"tipo": v[0], "base": v[1], "descricao": v[2]} for k, v in FEATURES.items()},
            "validacao": validacao, "coeficientes": coeficientes,
            "projecao": f"{ANO_REFERENCIA}: participação municipal do modelo x volume regional da #31",
            "total_projetado": total_projetado,
            "proporcao_urgente": f"por município, encolhida para a estadual com peso de {PESO_PRIOR_URGENTE} casos"},
        "metodo": {
            "objetivo": "Minimizar os minutos-caso acima do limiar (vazio pericial); o tempo médio por caso só "
                        "desempata. A p-mediana (tempo médio) foi descartada: põe os núcleos no litoral denso",
            "nucleos_novos": f"1 a {K_MAXIMO}, em qualquer sede, guloso com troca de vértices (Teitz-Bart)",
            "realocacao": f"Referência: mover 1 a {K_MAXIMO} Núcleos Regionais (as Superintendências ficam). A N2 "
                          "manteve os 30 postos; o cenário só mede o teto teórico",
            "unidades_moveis": f"1 a {K_MAXIMO} unidades, com {list(PARADAS)} paradas cada. A parada atende a "
                               "demanda agendável dos municípios além do limiar na rede fixa; a urgente segue para a "
                               "rede fixa. Base: a PCI com menor soma de tempos até as paradas",
            "operacao_movel": {"dias_operacao_mes": DIAS_OPERACAO_MES, "atendimentos_dia": ATENDIMENTOS_DIA,
                               "capacidade_ano": DIAS_OPERACAO_MES * ATENDIMENTOS_DIA * 12,
                               "espera": "30 / (2 x dias de visita por mês), média ponderada pela demanda"},
            "origens": {"padrao": ORIGEM_PADRAO, "todas": list(ORIGENS),
                        "motivo": "A sede concentra os moradores; o centroide (N2, #29) superestima o vazio em "
                                  "municípios grandes"},
            "limiares_min": {"padrao": LIMIAR_PADRAO, "sensibilidade": list(LIMIARES)},
            "casos_latentes": "Sensibilidade: casos a mais por ano se a taxa responder ao tempo como na regressão "
                              "(associação, não efeito causal)",
            "classes_municipio": {"classes": list(CLASSES),
                                  "regra": f"Reforço de capacidade: até {LIMIAR_REFORCO_MIN} min de uma PCI no "
                                           f"quantil {QUANTIL_CARGA_REFORCO:g} de carga; além do limiar: Núcleo "
                                           "novo se um núcleo do cenário o alcança, Unidade Móvel se uma parada o "
                                           "alcança, senão Vazio residual"}},
        "hipoteses_custo": {"custo_nucleo_anual_mi": CUSTO_NUCLEO_ANUAL_MI,
                            "custo_movel_anual_mi": CUSTO_MOVEL_ANUAL_MI,
                            "aviso": "Ordem de grandeza, não orçamento: custo por servidor, custeio por imóvel e "
                                     "manutenção por veículo da prestação de contas 2022 da Polícia Civil de SC, "
                                     "vezes a equipe hipotética de cada unidade; ajustável no painel",
                            "fonte": FONTE_CUSTOS,
                            "componentes": {"custo_servidor_mi": CUSTO_SERVIDOR_MI, "custeio_imovel_mi": CUSTEIO_IMOVEL_MI,
                                            "manutencao_veiculo_mi": MANUTENCAO_VEICULO_MI,
                                            "equipe_nucleo": EQUIPE_NUCLEO, "viaturas_nucleo": VIATURAS_NUCLEO,
                                            "equipe_movel": EQUIPE_MOVEL,
                                            "amortizacao_veiculo_movel_mi": AMORTIZACAO_VEICULO_MOVEL_MI,
                                            "nao_inclui": "combustível, diárias, insumos de laboratório e obra do imóvel"},
                            "meta_reducao": META_REDUCAO,
                            "regra": "Recomendado: maior número de casos retirados do vazio por R$ milhão entre os "
                                     "cenários que tiram ao menos a meta; sem nenhum na meta, o de maior redução"},
        "parametros": {"anos": list(ANOS), "ano_teste": ANO_TESTE, "ano_referencia": ANO_REFERENCIA,
                       "k_maximo": K_MAXIMO, "paradas_padrao": PARADAS_PADRAO},
        "recomendacao": {"frase": frases[f"{ORIGEM_PADRAO}|{LIMIAR_PADRAO}"], "por_configuracao": frases,
                         "cenario": recomendado["cenario"], "cenario_id": recomendado["cenario_id"]},
        "tabela_padrao": tabela_padrao,
        "estabilidade_jaccard_medio": estabilidade,
        "ressalvas": [
            "Denúncia registrada não é exame realizado; a demanda é a notificada no Disque 100",
            "O tempo é de carro, sem trânsito, da sede (ou do centroide) até o ponto; não é a rota de cada morador",
            "Núcleo novo e parada ficam na sede do município candidato; não há estudo de imóvel ou equipe",
            "A Unidade Móvel não substitui o atendimento urgente (crimes sexuais, flagrante, risco de morte)",
            "Custos são ordem de grandeza a partir da Polícia Civil, com equipes hipotéticas; a ordem dos cenários pode mudar com outros valores"],
        "sha256_saidas": hashes,
        "versoes": {p: version(p) for p in ("statsmodels", "scikit-learn", "pandas", "numpy", "duckdb", "pyarrow")},
    }
