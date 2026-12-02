"""Gold demográfico da fonte IBGE no esquema `ibge` do DuckDB."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict

import polars as pl

from pipeline.fontes.ibge import FONTE, silver
from pipeline.nucleo import atualizacao, base
from pipeline.nucleo.bronze import sha256_texto
from pipeline.nucleo.config import DIR_CONFIG
from pipeline.nucleo.controle import Execucao, hash_combinado, ultima_carga
from pipeline.nucleo.log import obter

log = obter("ibge.gold")
ESQUEMA = "ibge"

COL_POP_ANUAL = {
    "cod_ibge": "Código IBGE do município (7 dígitos)",
    "nome_municipio": "Nome oficial do município no IBGE",
    "nome_normalizado": "Nome em maiúsculas sem acento para junção",
    "ano": "Ano de referência da população",
    "populacao": "População residente (habitantes)",
    "origem": "Origem do dado: censo ou estimativa",
}
COL_CENSO = {
    **{chave: COL_POP_ANUAL[chave] for chave in ("cod_ibge", "nome_municipio", "nome_normalizado", "ano", "populacao")},
    "area_km2": "Área territorial em km² (SIDRA 4714, variável 6318)",
    "densidade_hab_km2": "Densidade demográfica (SIDRA 4714, variável 614)",
}
COL_FAIXA = {
    "cod_ibge": "Código IBGE do município",
    "nome_municipio": "Nome oficial do município no IBGE",
    "ano": "Ano de referência do Censo",
    "cod_faixa": "Código da faixa etária na classificação 287 do SIDRA",
    "faixa_etaria": "Descrição da faixa etária",
    "grupo_etario": "Grupo: criança, adulto, idoso ou outro",
    "idoso_65_mais": "Indica a faixa etária de 65 anos ou mais",
    "populacao": "População residente na faixa etária",
}
COL_CRIANCAS_IDOSOS = {
    "cod_ibge": "Código IBGE do município",
    "nome_municipio": "Nome oficial do município no IBGE",
    "nome_normalizado": "Nome em maiúsculas sem acento para junção",
    "ano": "Ano de referência do Censo",
    "populacao_total": "População residente total do município",
    "populacao_criancas": "População de crianças de 0 a 14 anos",
    "populacao_adultos": "População de 15 a 59 anos",
    "populacao_idosos": "População de idosos com 60 anos ou mais",
    "populacao_idosos_65_mais": "População de idosos com 65 anos ou mais",
    "pct_criancas": "Percentual de crianças sobre a população total",
    "pct_idosos": "Percentual de idosos 60+ sobre a população total",
    "pct_idosos_65_mais": "Percentual de idosos 65+ sobre a população total",
}
COL_FRESCOR = {
    "recurso": "Recurso coletado",
    "descricao": "Descrição do recurso",
    "periodicidade": "Periodicidade de atualização",
    "ttl_horas": "Validade da coleta em horas (0 = a cada execução)",
    "ultima_coleta": "Última consulta à fonte",
    "ultima_mudanca": "Quando chegou o conteúdo vigente",
    "referencia_fonte": "Último ano de referência disponível",
    "idade_horas": "Horas desde a última consulta",
    "vence_em": "Quando a coleta vence",
    "situacao": "Situação da coleta",
    "hash_atual": "Início do SHA-256 da versão vigente no bronze",
}

DESCRICOES = {
    "populacao_anual": (
        "Série anual da população dos municípios de SC (Censo e estimativas IBGE)",
        "cod_ibge, ano",
        COL_POP_ANUAL,
    ),
    "censo_2022": (
        "População residente, área e densidade demográfica do Censo 2022 (SIDRA 4714)",
        "cod_ibge",
        COL_CENSO,
    ),
    "populacao_faixa_etaria": (
        "População por município e faixa etária no Censo 2022 (SIDRA 9514)",
        "cod_ibge, ano, cod_faixa",
        COL_FAIXA,
    ),
    "populacao_criancas_idosos": (
        "População e percentual de crianças (0-14) e idosos (60+ e 65+) por município",
        "cod_ibge, ano",
        COL_CRIANCAS_IDOSOS,
    ),
}

SQL_V_POPULACAO_MUNICIPIO = """
WITH recente AS (
    SELECT cod_ibge,
           arg_max(ano, ano) AS ano_ultima_estimativa,
           arg_max(populacao, ano) AS populacao_ultima_estimativa
    FROM ibge.populacao_anual
    GROUP BY cod_ibge
)
SELECT ci.*, r.ano_ultima_estimativa, r.populacao_ultima_estimativa
FROM ibge.populacao_criancas_idosos ci
LEFT JOIN recente r USING (cod_ibge)
ORDER BY ci.cod_ibge
"""

SQL_V_FRESCOR = """
WITH bronze AS (
    SELECT recurso,
           max(verificado_em) AS ultima_coleta,
           arg_max(versao_em, fim) AS ultima_mudanca,
           arg_max(hash_conteudo, fim) AS hash_atual,
           arg_max(referencia_fonte, fim) FILTER (referencia_fonte IS NOT NULL) AS referencia_fonte
    FROM meta.cargas
    WHERE fonte = 'ibge' AND camada = 'bronze' AND verificado_em IS NOT NULL
    GROUP BY recurso
)
SELECT r.recurso, r.descricao, r.periodicidade, r.ttl_horas,
       b.ultima_coleta, b.ultima_mudanca, b.referencia_fonte,
       round(date_diff('second', b.ultima_coleta, now()) / 3600.0, 2) AS idade_horas,
       b.ultima_coleta + to_seconds(CAST(r.ttl_horas * 3600 AS BIGINT)) AS vence_em,
       CASE WHEN r.ttl_horas = 0 THEN 'a_cada_execucao'
            WHEN b.ultima_coleta IS NULL THEN 'nunca_coletado'
            WHEN date_diff('second', b.ultima_coleta, now()) / 3600.0 > r.ttl_horas THEN 'vencido'
            ELSE 'em_dia' END AS situacao,
       left(b.hash_atual, 12) AS hash_atual
FROM ibge.recursos r
LEFT JOIN bronze b USING (recurso)
ORDER BY r.recurso
"""


def _recursos(cfg: Dict[str, Any]) -> pl.DataFrame:
    return pl.DataFrame(atualizacao.tabela_recursos(cfg))


def _construir_tabelas(silver_data: Dict[str, pl.DataFrame]) -> Dict[str, pl.DataFrame]:
    colunas_base = ["cod_ibge", "nome_municipio", "nome_normalizado", "ano", "populacao"]
    censo = silver_data["censo_populacao"]
    estimativas = silver_data["estimativas_populacao"]
    faixas = silver_data["censo_faixa_etaria"]
    chaves = ["cod_ibge", "ano"]
    totais = faixas.filter(pl.col("grupo_etario") == "total").select([
        "cod_ibge", "nome_municipio", "nome_normalizado", "ano",
        pl.col("populacao").alias("populacao_total"),
    ])
    cobertura_faixas = faixas.group_by(chaves).agg(
        pl.len().alias("linhas"),
        pl.col("cod_faixa").n_unique().alias("classes"),
    )
    classes_esperadas = faixas["cod_faixa"].n_unique()
    pares_totais = totais.select(chaves).unique()
    pares_faixas = cobertura_faixas.select(chaves)
    municipios_sem_faixas = pares_totais.join(pares_faixas, on=chaves, how="anti")
    municipios_sem_total = pares_faixas.join(pares_totais, on=chaves, how="anti")
    combinacoes_incompletas = cobertura_faixas.filter(
        (pl.col("linhas") != classes_esperadas)
        | (pl.col("classes") != classes_esperadas)
    )
    if not (
        municipios_sem_faixas.is_empty()
        and municipios_sem_total.is_empty()
        and combinacoes_incompletas.is_empty()
    ):
        raise ValueError(
            "cobertura das faixas etárias não corresponde aos totais municipais: "
            f"sem_faixas={municipios_sem_faixas.head(3).to_dicts()}, "
            f"sem_total={municipios_sem_total.head(3).to_dicts()}, "
            f"combinacoes_incompletas={combinacoes_incompletas.head(3).to_dicts()}"
        )

    anos_censo = censo["ano"].unique().to_list()
    populacao_anual = pl.concat([
        censo.select(colunas_base).with_columns(pl.lit("censo").alias("origem")),
        estimativas.filter(~pl.col("ano").is_in(anos_censo))
        .select(colunas_base)
        .with_columns(pl.lit("estimativa").alias("origem")),
    ]).sort(["cod_ibge", "ano"])

    censo_2022 = censo.select([
        "cod_ibge", "nome_municipio", "nome_normalizado", "ano",
        "populacao", "area_km2", "densidade_hab_km2",
    ]).sort("cod_ibge")

    faixas_detalhe = (
        faixas.filter(pl.col("grupo_etario") != "total")
        .select([
            "cod_ibge", "nome_municipio", "ano", "cod_faixa",
            "faixa_etaria", "grupo_etario", "idoso_65_mais", "populacao",
        ])
        .sort(["cod_ibge", "ano", "cod_faixa"])
    )
    agregado = faixas_detalhe.group_by(["cod_ibge", "ano"]).agg([
        pl.col("populacao").filter(pl.col("grupo_etario") == "crianca").sum().alias("populacao_criancas"),
        pl.col("populacao").filter(pl.col("grupo_etario") == "adulto").sum().alias("populacao_adultos"),
        pl.col("populacao").filter(pl.col("grupo_etario") == "idoso").sum().alias("populacao_idosos"),
        pl.col("populacao").filter(pl.col("idoso_65_mais")).sum().alias("populacao_idosos_65_mais"),
    ])
    criancas_idosos = (
        totais.join(agregado, on=["cod_ibge", "ano"], how="left")
        .with_columns([
            (pl.col("populacao_criancas") * 100.0 / pl.col("populacao_total")).round(2).alias("pct_criancas"),
            (pl.col("populacao_idosos") * 100.0 / pl.col("populacao_total")).round(2).alias("pct_idosos"),
            (pl.col("populacao_idosos_65_mais") * 100.0 / pl.col("populacao_total"))
            .round(2).alias("pct_idosos_65_mais"),
        ])
        .sort(["cod_ibge", "ano"])
    )
    somas = (
        faixas.group_by(["cod_ibge", "ano"])
        .agg(pl.col("populacao").filter(pl.col("grupo_etario") != "total").sum().alias("soma_faixas"))
        .join(totais.select(["cod_ibge", "ano", "populacao_total"]), on=["cod_ibge", "ano"])
        .filter(pl.col("soma_faixas") != pl.col("populacao_total"))
    )
    if not somas.is_empty():
        raise ValueError(
            "faixas etárias não fecham com o total municipal: "
            f"{somas.head(3).to_dicts()}"
        )
    grupos = criancas_idosos.select(
        "cod_ibge", "ano", "populacao_total", "populacao_criancas",
        "populacao_adultos", "populacao_idosos",
    ).with_columns(
        (
            pl.col("populacao_criancas")
            + pl.col("populacao_adultos")
            + pl.col("populacao_idosos")
        ).alias("soma_grupos")
    ).filter(pl.col("soma_grupos") != pl.col("populacao_total"))
    if not grupos.is_empty():
        raise ValueError(
            "grupos etários não fecham com o total municipal: "
            f"{grupos.head(3).to_dicts()}"
        )
    return {
        "populacao_anual": populacao_anual,
        "censo_2022": censo_2022,
        "populacao_faixa_etaria": faixas_detalhe,
        "populacao_criancas_idosos": criancas_idosos,
    }


def construir(
    ex: Execucao,
    cfg: Dict[str, Any],
    hashes_silver: Dict[str, str],
    forcar: bool = False,
) -> Dict[str, Any]:
    """Refaz o gold se alguma tabela silver ou a configuração mudou."""
    inicio = time.time()
    hash_config = sha256_texto(DIR_CONFIG / "fontes" / "ibge.toml")
    entrada = hash_combinado({
        **hashes_silver,
        "_config": hash_config,
        "_codigo": _hash_codigo(),
    })
    anterior = ultima_carga(FONTE, "gold", "gold", ("ok", "sem_mudanca"))
    with base.conexao(FONTE) as con:
        existe = con.execute(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_schema='ibge' AND table_name='populacao_anual'"
        ).fetchone()[0]
    if not forcar and anterior and anterior["hash_entrada"] == entrada and existe:
        ex.registrar_carga("gold", "gold", "sem_mudanca", hash_entrada=entrada, inicio=inicio)
        log.info("gold: entradas iguais à última carga, nada a refazer")
        return {"status": "sem_mudanca", "hash_entrada": entrada}

    tabelas = _construir_tabelas({nome: silver.ler(nome) for nome in silver.TABELAS})
    contagens: Dict[str, int] = {}
    with base.conexao(FONTE) as con:
        for nome, df in tabelas.items():
            descricao, chave, colunas = DESCRICOES[nome]
            contagens[nome] = base.gravar_tabela(
                con, ESQUEMA, nome, df.to_arrow(), fonte=FONTE,
                descricao=descricao, colunas=colunas, chave=chave, id_execucao=ex.id_execucao,
            )
        base.gravar_tabela(
            con, ESQUEMA, "recursos", _recursos(cfg).to_arrow(), fonte=FONTE,
            descricao="Recursos coletados pela fonte IBGE e periodicidade de atualização",
            chave="recurso",
            colunas={
                "recurso": "Nome do recurso",
                "descricao": "Descrição",
                "periodicidade": "Periodicidade de atualização",
                "ttl_horas": "Validade da coleta em horas (0 = a cada execução)",
            },
            id_execucao=ex.id_execucao,
        )
        base.criar_visao(
            con, ESQUEMA, "v_populacao_municipio", SQL_V_POPULACAO_MUNICIPIO,
            fonte=FONTE, id_execucao=ex.id_execucao, colunas=COL_CRIANCAS_IDOSOS,
            descricao="Resumo demográfico por município: Censo 2022, última estimativa e crianças/idosos",
        )
        base.criar_visao(
            con, ESQUEMA, "v_frescor", SQL_V_FRESCOR, fonte=FONTE,
            id_execucao=ex.id_execucao, colunas=COL_FRESCOR,
            descricao="Frescor de cada recurso: última coleta, última mudança e vencimento",
        )

    for nome, quantidade in contagens.items():
        log.info("gold ibge.%-24s %7d linhas", nome, quantidade)
    ex.registrar_carga(
        "gold", "gold", "ok", linhas=sum(contagens.values()),
        hash_entrada=entrada, inicio=inicio,
        mensagem=", ".join(f"{nome}={quantidade}" for nome, quantidade in contagens.items()),
    )
    return {"status": "ok", "hash_entrada": entrada, "contagens": contagens, "tabelas": tabelas}


def _hash_codigo() -> str:
    pasta = Path(__file__).parent
    return hash_combinado({
        arquivo.name: sha256_texto(arquivo)
        for arquivo in sorted(pasta.glob("*.py"))
        if arquivo.name == "gold.py"
    })
