"""Contrato de saída da comparação SINAN x Disque 100 no tempo (versão 1): arquivos em `data/processed` e JSON."""

from __future__ import annotations

import hashlib
import json

VERSAO_CONTRATO = 1
ARQUIVO_METRICAS = "sc_sus_disque100_metricas.json"
ARQUIVOS = {
    "series": "sc_sus_disque100_series.parquet",
    "correlacoes": "sc_sus_disque100_correlacoes.parquet",
    "sazonalidade": "sc_sus_disque100_sazonalidade.parquet",
    "retroteste": "sc_sus_disque100_retroteste.parquet",
    "erros": "sc_sus_disque100_erros.parquet",
}


def gravar_parquets(tabelas, destino):
    """Grava cada saída em Parquet e devolve o SHA-256 de cada arquivo."""
    destino.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for chave, df in tabelas.items():
        caminho = destino / ARQUIVOS[chave]
        df.to_parquet(caminho, index=False)
        hashes[caminho.name] = hashlib.sha256(caminho.read_bytes()).hexdigest()
    return hashes


def gravar_resumo(resumo, destino):
    (destino / ARQUIVO_METRICAS).write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def ler_resumo(destino):
    return json.loads((destino / ARQUIVO_METRICAS).read_text(encoding="utf-8"))


def cabecalho():
    """Campos fixos do JSON: o que a análise é, o que responde e de onde vêm os dados."""
    return {
        "issue": 53, "versao_contrato": VERSAO_CONTRATO,
        "tipo_modelo_saida": "Análise de séries temporais (correlação com defasagem e sazonalidade) e ablação "
                             "pareada do modelo da #31 com e sem o SINAN mensal; não publica previsão nova",
        "objetivo": "Comparar as notificações de violência da Saúde (SINAN/DIVE) com as denúncias periciais do "
                    "Disque 100 por mês, região e público, e medir se o SINAN mensal melhora a previsão da #31",
        "unidade": "região intermediária x mês x público (crianças e adolescentes, idosos e total)",
        "bases_avaliacao": {
            "sinan": "tabnet_dive.notificacoes_mensais (mês da notificação, município de residência, grupo etário)",
            "disque100": "disque100.fato_denuncias (recorte pericial da #46), pela série mensal da #31",
            "referencia_31": "sc_previsao_pericial_metricas.json: a variante anual tem de reproduzir os MAEs publicados",
        },
    }
