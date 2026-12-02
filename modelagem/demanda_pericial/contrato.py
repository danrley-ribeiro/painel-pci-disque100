"""Contrato de saída da previsão (versão 5): arquivos em `data/processed` e relatório JSON."""

from __future__ import annotations

import hashlib
import json
from importlib.metadata import version

from .modelo import HORIZONTE, JANELA_DIAS, PARAMETROS_XGBOOST, PESOS

VERSAO_CONTRATO = 5
ARQUIVO_METRICAS = "sc_previsao_pericial_metricas.json"
ARQUIVOS = {
    "serie": "sc_serie_mensal_pericial.parquet",
    "avaliacao": "sc_avaliacao_previsao_pericial.parquet",
    "previsao": "sc_previsao_pericial.parquet",
    "calendario": "sc_calendario_unidades_moveis.parquet",
    "contexto_municipal": "sc_contexto_operacional_pericial.parquet",
    "contexto_regional": "sc_contexto_regional_pericial.parquet",
    "contexto_anual": "sc_contexto_anual_pericial.parquet",
    "serie_criancas": "sc_serie_mensal_pericial_criancas.parquet",
    "avaliacao_criancas": "sc_avaliacao_previsao_pericial_criancas.parquet",
    "previsao_criancas": "sc_previsao_pericial_criancas.parquet",
    "calendario_criancas": "sc_calendario_unidades_moveis_criancas.parquet",
    "serie_idosos": "sc_serie_mensal_pericial_idosos.parquet",
    "avaliacao_idosos": "sc_avaliacao_previsao_pericial_idosos.parquet",
    "previsao_idosos": "sc_previsao_pericial_idosos.parquet",
    "calendario_idosos": "sc_calendario_unidades_moveis_idosos.parquet",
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


def montar_resumo(*, fontes, auditoria, resumos, hashes, hash_entrada_modelo, hash_auxiliares):
    """Relatório JSON: método, bases, seleção, parâmetros, métricas dos dois alvos e hashes."""
    return {
        "issue": 31, "versao_contrato": VERSAO_CONTRATO, "situacao": "gerada",
        "tipo_modelo_saida": "Regressão de série temporal (conjunto de nível por dia útil e XGBoost global): contagem esperada contínua de denúncias/mês; pico booleano derivado de limiar móvel",
        "alvo_principal": "denúncias únicas periciais de crianças, adolescentes e idosos, por região e mês de cadastro",
        "alvo_foco": "mesma série restrita a crianças e adolescentes (is_crianca), em arquivos com sufixo _criancas",
        "alvo_idosos": "mesma série restrita a pessoas idosas (is_idoso), em arquivos com sufixo _idosos; DIVE do grupo idoso",
        "bases_avaliacao": {
            "base_principal": "disque100.fato_denuncias (alvo, diário e mensal) e disque100.registros_sc (sinais auxiliares do universo de SC)",
            "regioes": "geo.dim_municipios (sete regiões intermediárias do IBGE)",
            "variaveis_do_modelo": {
                "disque100": "crescimento e tendência de 3 meses das denúncias de SC (todas, com indício penal, de crianças em qualquer categoria e sexuais), proporção do recorte pericial entre as denúncias de crianças e das crianças entre todas",
                "tabnet_dive.notificacoes": "crescimento anual e nível relativo das notificações do grupo (ano anterior; ano corrente nunca usado)",
                "serie": "médias de 3, 6 e 12 meses, crescimento sobre o ano anterior, mesmo mês do ano anterior (região e estado), mês do ano e horizonte"},
            "baseline": "A mesma série Disque 100, mês correspondente do ano anterior",
            "testadas_e_descartadas": ["ibge.populacao_anual (piorou o XGBoost no alvo de crianças)",
                                       "osrm.tempo_pci e anatel_cobertura (retratos estáticos; só identificam a região)",
                                       "Prophet, ETS e Theta (ver docs/modelos/previsao_pericial.md)"],
            "fontes_apenas_contextuais": ["ibge.censo_2022", "ibge.populacao_anual", "tabnet_dive.notificacoes", "osrm.tempo_pci", "anatel_cobertura.cobertura_municipio"]},
        "integracoes": fontes,
        "fonte_tabela": "disque100.fato_denuncias", "unidade": "denuncias_unicas_por_mes_regiao",
        "tipo_regiao": "intermediaria_ibge", "auditoria": auditoria,
        "sha256_entrada_modelo": hash_entrada_modelo, "sha256_sinais_auxiliares_disque100": hash_auxiliares,
        "sha256_populacao_avaliacao": fontes["sha256"]["ibge.populacao_anual"],
        "avaliacao": "2025-01 a 2025-12, em duas origens semestrais (12/2024 e 06/2025), horizonte de 6 meses",
        "selecao": {
            "metodo": "Benchmark de 21 métodos em 25 origens móveis (12/2023 a 12/2025; horizonte de 6 meses; três fases) sobre os dois alvos",
            "conjunto": "Média simples (0,5 e 0,5, sem otimização) do nível por dia útil (janela de 180 dias, índice sazonal anual do estado) e de um XGBoost global",
            "periodicidade": "Sazonalidade anual, semestral, trimestral ou nenhuma deram o mesmo resultado (±0,01); a janela do nível pesa mais",
            "ressalva": "O desenho foi escolhido olhando 2025 e 2026; a confirmação independente exige os meses seguintes a 06/2026",
            "limite": "Dias úteis: segunda a sexta, sem desconto de feriados"},
        "parametros": {"modelo": "Conjunto: nível por dia útil + XGBoost global", "horizonte_meses": HORIZONTE, "antecedencia_meses": 1,
            "pesos_conjunto": PESOS, "janela_dias_nivel": JANELA_DIAS, "xgboost": PARAMETROS_XGBOOST,
            "quantil_pico": 0.75, "periodo_limiar": "últimos 12 meses observados antes da origem da previsão (limiar móvel)",
            "comparacao_pico": "previsao > limiar_pico", "intervalo": "Previsão x (1 +- q); q = quantil 80% do erro relativo absoluto do conjunto já realizado na origem",
            "previsoes_negativas": "truncadas em zero; sem arredondamento"},
        "metricas": resumos["total"], "grupos": {"criancas_adolescentes": resumos["criancas"], "idosos": resumos["idosos"]},
        "sha256_saidas": hashes,
        "versoes": {p: version(p) for p in ("xgboost", "pandas", "numpy", "duckdb", "pyarrow")},
    }
