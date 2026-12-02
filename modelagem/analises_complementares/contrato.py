"""Contrato de saída das análises complementares (versão 1): arquivos em `data/processed` e relatórios JSON."""

from __future__ import annotations

import hashlib
import json
from importlib.metadata import version

from .constantes import (ALFA, CONFIANCA_MINIMA, LIFT_MINIMO, ORDEM_SARIMA, ORDEM_SAZONAL_SARIMA, PERMUTACOES,
                         PUBLICOS, SEMENTE, SUPORTE_MINIMO, TAMANHO_MAXIMO)

VERSAO_CONTRATO = 1
ARQUIVO_METRICAS = "sc_complementares_metricas.json"
ARQUIVO_REGISTRO = "sc_registro_modelos.json"
ARQUIVOS = {
    "retroteste": "sc_complementares_retroteste_series.parquet",
    "imprevisibilidade": "sc_complementares_imprevisibilidade.parquet",
    "lisa": "sc_complementares_lisa.parquet",
    "regras": "sc_complementares_regras.parquet",
    "itens": "sc_complementares_itens.parquet",
}


def gravar_parquets(saidas, destino):
    destino.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for chave, df in saidas.items():
        caminho = destino / ARQUIVOS[chave]
        df.to_parquet(caminho, index=False)
        hashes[caminho.name] = hashlib.sha256(caminho.read_bytes()).hexdigest()
    return hashes


def gravar_json(dados, destino, nome):
    (destino / nome).write_text(json.dumps(dados, ensure_ascii=False, indent=2, allow_nan=False, default=float) + "\n",
                                encoding="utf-8")


def montar_resumo(*, series, fases, espacial, ilhas, associacao, hashes, hash_transacoes):
    return {
        "issue": 34, "versao_contrato": VERSAO_CONTRATO, "situacao": "gerada",
        "objetivo": "Testar os modelos propostos pela equipe (#18) que ainda não tinham código, no mesmo desenho de "
                    "avaliação dos modelos do projeto, e medir a imprevisibilidade da demanda",
        "publicos": PUBLICOS,
        "series": {
            "tipo_modelo_saida": "Regressão de série temporal: contagem mensal esperada por região",
            "desenho": "Mesmo retroteste da #31: origens móveis, horizonte de 6 meses, ingênua = mesmo mês do ano anterior",
            "fases": fases, "sarima": {"ordem": ORDEM_SARIMA, "ordem_sazonal": ORDEM_SAZONAL_SARIMA, "transformacao": "log(1 + y)"},
            "metodos": series,
            "base": "disque100.fato_denuncias (série mensal e diária), disque100.registros_sc (sinais), tabnet_dive.notificacoes"},
        "espacial": {
            "tipo_modelo_saida": "Estatística de autocorrelação espacial (global e local)",
            "variavel": "taxa de casos por 100 mil da população-alvo por ano, 2021 a 2025, suavizada por Bayes empírico",
            "vizinhanca": "contiguidade rainha da malha do IBGE, pesos padronizados por linha",
            "permutacoes": PERMUTACOES, "semente": SEMENTE, "alfa": ALFA, "municipios_sem_vizinho": ilhas,
            "correcao_multiplos_testes": "Benjamini-Hochberg (FDR)", "por_publico": espacial,
            "base": "sc_zonas_prioritarias_municipios.parquet (#32) e sc_malha_municipios.geojson"},
        "associacao": {
            "tipo_modelo_saida": "Regras de associação (descritivo)", "suporte_minimo": SUPORTE_MINIMO,
            "confianca_minima": CONFIANCA_MINIMA, "lift_minimo": LIFT_MINIMO, "tamanho_maximo": TAMANHO_MAXIMO,
            "resumo": associacao, "sha256_transacoes": hash_transacoes,
            "base": "disque100.fato_denuncias (público) e disque100.registros_sc (relação, local, gênero, violação, emergencial)"},
        "sha256_saidas": hashes,
        "versoes": {p: version(p) for p in ("statsmodels", "xgboost", "pandas", "numpy", "shapely")},
    }
