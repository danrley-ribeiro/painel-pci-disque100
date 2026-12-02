"""Gold da fonte tabnet_dive: notificações de violência no esquema `tabnet_dive`.

    tabnet_dive.notificacoes         município x ano x grupo etário x tipo de violência
    tabnet_dive.notificacoes_idade   o mesmo, por idade simples
    tabnet_dive.conferencia_totais   soma carregada x Total do site, por ano e tipo
    tabnet_dive.notificacoes_mensais município x ano x mês da notificação x grupo etário (#53)
    tabnet_dive.conferencia_mensal   mensal x anual da mesma coleta, antes da quarentena (#53)
    tabnet_dive.cobertura_mensal     anos e grupos consultados na coleta mensal (#53)
    tabnet_dive.recursos             recursos coletados e periodicidade de cada um
    tabnet_dive.v_frescor            quando cada ano foi coletado e quando vence (`--frescor`)

Junte com `geo.dim_municipios` por `cod_ibge`. Uma notificação pode ter mais de
um tipo de violência: some `tipo_violencia = 'total'` para contar notificações.
"""

from __future__ import annotations

import time
from typing import Any, Dict

import polars as pl

from pathlib import Path

from pipeline.fontes.tabnet_dive import FONTE, silver
from pipeline.nucleo import atualizacao, base
from pipeline.nucleo.bronze import sha256_texto
from pipeline.nucleo.controle import Execucao, hash_combinado, ultima_carga

COLUNAS = {
    "cod_ibge": "Código IBGE do município de residência, 7 dígitos (chave para geo.dim_municipios)",
    "municipio": "Nome do município como vem no TABNET",
    "ano": "Ano do arquivo do TABNET (ano da notificação)",
    "tipo_violencia": "Tipo de violência marcado na ficha; 'total' = todas as notificações. Os tipos se sobrepõem",
    "grupo_etario": "crianca (0 a 11), adolescente (12 a 17), adulto (18 a 59), idoso (60 ou mais) ou ignorado",
    "idade": "Idade simples em anos; 80 = 80 anos ou mais; nula se em branco",
    "casos": "Notificações de violência (SINAN). Linhas sem caso não existem: ausência = zero",
}

COLUNAS_MENSAIS = {
    "cod_ibge": "Código IBGE do município de residência, 7 dígitos (chave para geo.dim_municipios)",
    "municipio": "Nome do município como vem no TABNET",
    "ano": "Ano da notificação; o ano em curso é provisório",
    "mes": "Mês da notificação, 1 a 12; não é o mês da ocorrência",
    "grupo_etario": "crianca (0 a 11), adolescente (12 a 17) ou idoso (60 ou mais); grupos disjuntos",
    "casos": "Notificações SINAN sem filtro de tipo. Linhas sem caso não existem: ausência = zero. "
             "Não somar com denúncias do Disque 100",
}
COLUNAS_CONFERENCIA_MENSAL = {
    "cod_ibge": "Código IBGE do município de residência; nulo na linha do site e no município ignorado",
    "municipio": "Nome do município como vem no TABNET, ou 'Total' na linha do site",
    "ano": COLUNAS_MENSAIS["ano"],
    "grupo_etario": COLUNAS_MENSAIS["grupo_etario"],
    "escopo": "site (linha Total do TABNET) ou municipio; conferências alternativas, não somar",
    "total_mensal": "Soma dos meses da consulta do grupo, antes de tirar o município ignorado",
    "total_anual": "Soma por idade da consulta anual sem filtro de tipo, na mesma coleta",
    "diferenca": "Mensal menos anual; diferente de zero interrompe a carga",
}
COLUNAS_COBERTURA_MENSAL = {
    "ano": COLUNAS_MENSAIS["ano"],
    "grupo_etario": COLUNAS_MENSAIS["grupo_etario"],
    "consultado_em": "Última verificação da resposta bronze usada; não prova a disponibilidade histórica",
    "bronze_sha256": "SHA-256 do pacote de respostas originais",
    "referencia_temporal": "mes_notificacao; nunca o mês da ocorrência",
}

COL_FRESCOR = {
    "recurso": "Recurso coletado (notificacoes_<ano> ou mensal_<ano>)",
    "descricao": "O que o recurso traz",
    "periodicidade": "Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades])",
    "ttl_horas": "Validade de uma coleta, em horas",
    "ultima_coleta": "Última vez que o TABNET foi consultado",
    "ultima_mudanca": "Quando chegou o conteúdo vigente (última vez que ele mudou)",
    "referencia_fonte": "Data de referência informada pela fonte (o TABNET não informa)",
    "idade_horas": "Horas desde a última coleta",
    "vence_em": "Quando a coleta vence e o ano volta a ser consultado",
    "situacao": "em_dia, vencido, nunca_coletado ou a_cada_execucao",
    "hash_atual": "Início do SHA-256 da versão vigente no bronze",
}

SQL_V_FRESCOR = """
WITH bronze AS (
    SELECT recurso,
           max(verificado_em) AS ultima_coleta,
           arg_max(versao_em, fim) AS ultima_mudanca,
           arg_max(hash_conteudo, fim) AS hash_atual,
           arg_max(referencia_fonte, fim) FILTER (referencia_fonte IS NOT NULL) AS referencia_fonte
    FROM meta.cargas
    WHERE fonte = 'tabnet_dive' AND camada = 'bronze' AND verificado_em IS NOT NULL
    GROUP BY recurso
)
SELECT r.recurso, r.descricao, r.periodicidade, r.ttl_horas, b.ultima_coleta, b.ultima_mudanca, b.referencia_fonte,
       round(date_diff('second', b.ultima_coleta, now()) / 3600.0, 2) AS idade_horas,
       b.ultima_coleta + to_seconds(CAST(r.ttl_horas * 3600 AS BIGINT)) AS vence_em,
       CASE WHEN r.ttl_horas = 0 THEN 'a_cada_execucao'
            WHEN b.ultima_coleta IS NULL THEN 'nunca_coletado'
            WHEN date_diff('second', b.ultima_coleta, now()) / 3600.0 > r.ttl_horas THEN 'vencido'
            ELSE 'em_dia' END AS situacao,
       left(b.hash_atual, 12) AS hash_atual
FROM tabnet_dive.recursos r
LEFT JOIN bronze b USING (recurso)
ORDER BY r.recurso
"""


def _hash_codigo() -> str:
    """Mudou o código do gold, refaz mesmo com as mesmas entradas."""
    return sha256_texto(Path(__file__))


def construir(ex: Execucao, cfg: Dict[str, Any], hashes_silver: Dict[str, str], forcar: bool = False) -> Dict[str, Any]:
    t0 = time.time()
    entrada = hash_combinado({**hashes_silver, "_codigo": _hash_codigo()})
    anterior = ultima_carga(FONTE, "gold", "gold", ("ok", "sem_mudanca"))
    if not forcar and anterior and anterior["hash_entrada"] == entrada:
        ex.registrar_carga("gold", "gold", "sem_mudanca", hash_entrada=entrada, inicio=t0)
        return {"status": "sem_mudanca", "hash_entrada": entrada}

    def juntar(prefixo, esquema):
        quadros = [silver.ler(t).select(list(esquema)) for t in hashes_silver if t.startswith(prefixo)]
        return pl.concat(quadros) if quadros else pl.DataFrame(schema=esquema)

    quadros = [silver.ler(t) for t in hashes_silver if t.startswith("notificacoes_")]
    todos = pl.concat(quadros) if quadros else pl.DataFrame(schema=silver.ESQUEMA_VAZIO)
    com_caso = todos.filter(pl.col("casos") > 0)
    por_idade = com_caso.select("cod_ibge", "municipio", "ano", "tipo_violencia", "grupo_etario", "idade", "casos")
    por_grupo = (por_idade.group_by("cod_ibge", "municipio", "ano", "tipo_violencia", "grupo_etario")
                 .agg(pl.col("casos").sum()).sort("ano", "cod_ibge", "tipo_violencia", "grupo_etario"))
    conferencia = (todos.group_by("ano", "tipo_violencia")
                   .agg(pl.col("total_tipo_site").first(), pl.col("casos").sum().alias("total_carregado"))
                   .with_columns((pl.col("total_tipo_site") - pl.col("total_carregado")).alias("diferenca"))
                   .sort("ano", "tipo_violencia"))
    recursos = pl.DataFrame(atualizacao.tabela_recursos(cfg), infer_schema_length=None)
    mensal = juntar("mensal_", silver.ESQUEMA_MENSAL).sort("ano", "mes", "cod_ibge", "grupo_etario")
    conferencia_mensal = juntar("conferencia_mensal_", silver.ESQUEMA_CONFERENCIA_MENSAL).sort(
        "ano", "grupo_etario", "escopo", "cod_ibge", nulls_last=True)
    cobertura_mensal = juntar("cobertura_mensal_", silver.ESQUEMA_COBERTURA_MENSAL).sort("ano", "grupo_etario")

    with base.conexao(FONTE) as con:
        n = base.gravar_tabela(con, FONTE, "notificacoes", por_grupo.to_arrow(), fonte=FONTE,
                               descricao="Notificações de violência por município de residência, ano, grupo etário e tipo",
                               colunas=COLUNAS, chave="cod_ibge, ano, tipo_violencia, grupo_etario",
                               id_execucao=ex.id_execucao)
        base.gravar_tabela(con, FONTE, "notificacoes_idade", por_idade.sort("ano", "cod_ibge").to_arrow(),
                           fonte=FONTE, descricao="Notificações de violência por idade simples",
                           colunas=COLUNAS, id_execucao=ex.id_execucao)
        base.gravar_tabela(con, FONTE, "conferencia_totais", conferencia.to_arrow(), fonte=FONTE,
                           descricao="Soma carregada x linha Total do TABNET, por ano e tipo; diferença > 0 = linhas em quarentena",
                           colunas={"ano": COLUNAS["ano"], "tipo_violencia": COLUNAS["tipo_violencia"],
                                    "total_tipo_site": "Total mostrado pelo TABNET",
                                    "total_carregado": "Soma dos casos carregados nesta tabela",
                                    "diferenca": "Total do site menos o carregado (linhas sem município reconhecido)"},
                           id_execucao=ex.id_execucao)
        base.gravar_tabela(con, FONTE, "notificacoes_mensais", mensal.to_arrow(), fonte=FONTE,
                           descricao="Notificações SINAN por município de residência, ano, mês da notificação e grupo etário",
                           colunas=COLUNAS_MENSAIS, chave="cod_ibge, ano, mes, grupo_etario",
                           id_execucao=ex.id_execucao)
        base.gravar_tabela(con, FONTE, "conferencia_mensal", conferencia_mensal.to_arrow(), fonte=FONTE,
                           descricao="Consulta mensal x consulta anual da mesma coleta, antes da quarentena",
                           colunas=COLUNAS_CONFERENCIA_MENSAL, id_execucao=ex.id_execucao)
        base.gravar_tabela(con, FONTE, "cobertura_mensal", cobertura_mensal.to_arrow(), fonte=FONTE,
                           descricao="Anos e grupos consultados na coleta mensal; não garante a completude da publicação",
                           colunas=COLUNAS_COBERTURA_MENSAL, chave="ano, grupo_etario", id_execucao=ex.id_execucao)
        base.gravar_tabela(con, FONTE, "recursos", recursos.to_arrow(), fonte=FONTE,
                           descricao="Recursos coletados e periodicidade de atualização",
                           colunas={"recurso": "Recurso coletado (notificacoes_<ano> ou mensal_<ano>)",
                                    "descricao": "O que o recurso traz",
                                    "periodicidade": "Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades])",
                                    "ttl_horas": "Validade de uma coleta, em horas"},
                           id_execucao=ex.id_execucao)
        base.criar_visao(con, FONTE, "v_frescor", SQL_V_FRESCOR, fonte=FONTE, id_execucao=ex.id_execucao,
                         colunas=COL_FRESCOR,
                         descricao="Frescor de cada ano: última coleta, última mudança, vencimento pela periodicidade")
    ex.registrar_carga("gold", "gold", "ok", linhas=n, hash_entrada=entrada, inicio=t0)
    return {"status": "ok", "hash_entrada": entrada}
