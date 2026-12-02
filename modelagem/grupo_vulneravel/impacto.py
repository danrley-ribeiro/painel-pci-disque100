"""Impacto da imputação na demanda pericial por município."""

from __future__ import annotations

import polars as pl

from .constantes import CATEGORIAS_PERICIAIS, IBGE_NAO_IDENTIFICADO


def calcular_impacto_municipal(
    fato: pl.DataFrame,
    predicoes: pl.DataFrame,
) -> pl.DataFrame:
    """Compara flags atuais com a classe imputada nos registros periciais."""
    colunas_fato = {
        "id_fato", "ano", "ibge_code", "municipio_nome", "categoria_penal",
        "id_denuncia", "grain_denuncia_confiavel", "sem_grupo",
        "is_crianca", "is_idoso",
    }
    faltantes = sorted(colunas_fato - set(fato.columns))
    if faltantes:
        raise ValueError(f"Fato sem colunas necessarias para medir demanda: {faltantes}")
    if "id_fato" not in predicoes.columns or "grupo_vulneravel_predito" not in predicoes.columns:
        raise ValueError("Predicoes precisam conter id_fato e grupo_vulneravel_predito")

    pericial = fato.filter(
        (pl.col("ano") >= 2021)
        & pl.col("categoria_penal").is_in(CATEGORIAS_PERICIAIS)
        & (pl.col("ibge_code").cast(pl.Utf8) != IBGE_NAO_IDENTIFICADO)
    )
    if pericial.is_empty():
        raise ValueError("A base nao contem registros periciais territorializados desde 2021")

    base_registros = pericial.group_by(["ibge_code", "municipio_nome"]).agg(
        pl.len().alias("registros_periciais"),
        pl.col("is_crianca").sum().alias("registros_criancas_antes"),
        pl.col("is_idoso").sum().alias("registros_idosos_antes"),
    )
    denuncias_antes = (
        pericial.filter(
            (pl.col("grain_denuncia_confiavel") == 1)
            & pl.col("id_denuncia").is_not_null()
        )
        .group_by(["ibge_code", "municipio_nome", "id_denuncia"])
        .agg(
            pl.col("is_crianca").max().alias("_crianca"),
            pl.col("is_idoso").max().alias("_idoso"),
        )
        .group_by(["ibge_code", "municipio_nome"])
        .agg(
            pl.col("_crianca").sum().alias("denuncias_criancas_antes"),
            pl.col("_idoso").sum().alias("denuncias_idosos_antes"),
        )
    )
    base_municipal = base_registros.join(
        denuncias_antes,
        on=["ibge_code", "municipio_nome"],
        how="left",
    ).with_columns(
        pl.col("denuncias_criancas_antes").fill_null(0),
        pl.col("denuncias_idosos_antes").fill_null(0),
    )

    linhas_imputadas = pericial.join(
        predicoes.select("id_fato", "grupo_vulneravel_predito"),
        on="id_fato",
        how="left",
    ).with_columns(
        (
            (pl.col("is_crianca") == 1)
            | (
                (pl.col("grupo_vulneravel_predito") == "CRIANCAS_E_ADOLESCENTES")
                & (pl.col("is_idoso") != 1).fill_null(True)
            )
        )
        .cast(pl.Int64)
        .alias("_crianca_apos"),
        (
            (pl.col("is_idoso") == 1)
            | (
                (pl.col("grupo_vulneravel_predito") == "PESSOAS_IDOSAS")
                & (pl.col("is_crianca") != 1).fill_null(True)
            )
        )
        .cast(pl.Int64)
        .alias("_idoso_apos"),
    )
    linhas_modeladas = linhas_imputadas.filter(
        pl.col("grupo_vulneravel_predito").is_not_null()
    )
    if linhas_modeladas.is_empty():
        raise ValueError("Nenhuma predicao corresponde ao recorte pericial")

    alteracoes = linhas_modeladas.group_by(["ibge_code", "municipio_nome"]).agg(
        pl.len().alias("registros_modelados"),
        pl.col("id_fato").filter(pl.col("sem_grupo") == 1).n_unique()
        .alias("registros_sem_grupo_heuristico"),
        (
            pl.col("_crianca_apos").sum() - pl.col("is_crianca").sum()
        ).alias("variacao_criancas"),
        (
            pl.col("_idoso_apos").sum() - pl.col("is_idoso").sum()
        ).alias("variacao_idosos"),
    )
    denuncias_depois = (
        linhas_imputadas.filter(
            (pl.col("grain_denuncia_confiavel") == 1)
            & pl.col("id_denuncia").is_not_null()
        )
        .group_by(["ibge_code", "municipio_nome", "id_denuncia"])
        .agg(
            pl.col("_crianca_apos").max().alias("_crianca"),
            pl.col("_idoso_apos").max().alias("_idoso"),
        )
        .group_by(["ibge_code", "municipio_nome"])
        .agg(
            pl.col("_crianca").sum().alias("denuncias_criancas_apos_imputacao"),
            pl.col("_idoso").sum().alias("denuncias_idosos_apos_imputacao"),
        )
    )
    saida = base_municipal.join(
        alteracoes,
        on=["ibge_code", "municipio_nome"],
        how="left",
    ).join(
        denuncias_depois,
        on=["ibge_code", "municipio_nome"],
        how="left",
    ).with_columns(
        pl.col("registros_modelados").fill_null(0),
        pl.col("registros_sem_grupo_heuristico").fill_null(0),
        pl.col("variacao_criancas").fill_null(0),
        pl.col("variacao_idosos").fill_null(0),
        pl.col("denuncias_criancas_apos_imputacao").fill_null(0),
        pl.col("denuncias_idosos_apos_imputacao").fill_null(0),
    ).with_columns(
        (pl.col("registros_criancas_antes") + pl.col("variacao_criancas"))
        .alias("registros_criancas_apos_imputacao"),
        (pl.col("registros_idosos_antes") + pl.col("variacao_idosos"))
        .alias("registros_idosos_apos_imputacao"),
        (pl.col("denuncias_criancas_apos_imputacao") - pl.col("denuncias_criancas_antes"))
        .alias("variacao_denuncias_criancas"),
        (pl.col("denuncias_idosos_apos_imputacao") - pl.col("denuncias_idosos_antes"))
        .alias("variacao_denuncias_idosos"),
    ).with_columns(
        pl.when(pl.col("registros_criancas_antes") > 0)
        .then(100 * pl.col("variacao_criancas") / pl.col("registros_criancas_antes"))
        .otherwise(None)
        .round(2)
        .alias("variacao_criancas_pct"),
        pl.when(pl.col("registros_idosos_antes") > 0)
        .then(100 * pl.col("variacao_idosos") / pl.col("registros_idosos_antes"))
        .otherwise(None)
        .round(2)
        .alias("variacao_idosos_pct"),
        pl.when(pl.col("denuncias_criancas_antes") > 0)
        .then(100 * pl.col("variacao_denuncias_criancas") / pl.col("denuncias_criancas_antes"))
        .otherwise(None)
        .round(2)
        .alias("variacao_denuncias_criancas_pct"),
        pl.when(pl.col("denuncias_idosos_antes") > 0)
        .then(100 * pl.col("variacao_denuncias_idosos") / pl.col("denuncias_idosos_antes"))
        .otherwise(None)
        .round(2)
        .alias("variacao_denuncias_idosos_pct"),
    ).sort("ibge_code")
    return saida
