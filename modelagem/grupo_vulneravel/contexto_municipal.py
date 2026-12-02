"""Contexto municipal (IBGE, DIVE/SC, OSRM e Anatel) lido da base DuckDB e unido por código IBGE."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Optional

import duckdb
import polars as pl

from .._compartilhado import normalizar_chave
from .constantes import FEATURES_MUNICIPAIS


def resolver_codigo_municipio(
    valor: Any, nomes: Dict[str, str], codigos: set
) -> Optional[str]:
    """Resolve um município (código de 7 dígitos ou nome) para o cod_ibge de SC.

    Espelha a resolução de pipeline/fontes/disque100/silver.py, usando a
    referência geográfica comum (geo.municipios_nomes e geo.dim_municipios).
    """
    texto = str(valor or "").strip()
    match = re.match(r"^(\d{7})(?:\s*[|/-]|\.0$|$)", texto)
    if match:
        codigo = match.group(1)
    else:
        texto = re.sub(r"\s*\(SC\)\s*", " ", texto, flags=re.I)
        texto = re.sub(r"^\d+\s*[|/-]\s*", "", texto).strip()
        codigo = nomes.get(normalizar_chave(texto))
    return codigo if codigo in codigos else None


def carregar_contexto_municipal(caminho_banco: Path) -> Optional[Dict[str, Any]]:
    """Lê a base DuckDB montada e prepara as features municipais por cod_ibge.

    Devolve None (sem enriquecimento) quando a base não existe; nesse caso o
    modelo usa apenas as features do próprio registro.
    """
    if not caminho_banco.is_file():
        return None
    with duckdb.connect(str(caminho_banco), read_only=True) as con:
        nomes = {
            normalizar_chave(n): c
            for n, c in con.execute(
                "SELECT nome_normalizado, cod_ibge FROM geo.municipios_nomes"
            ).fetchall()
        }
        codigos = {c for (c,) in con.execute(
            "SELECT cod_ibge FROM geo.dim_municipios"
        ).fetchall()}
        ibge = con.execute(
            "SELECT cod_ibge, pct_criancas AS ibge_pct_criancas, "
            "pct_idosos AS ibge_pct_idosos, populacao_total "
            "FROM ibge.populacao_criancas_idosos"
        ).pl()
        osrm = con.execute(
            "SELECT cod_ibge, min(minutos) AS osrm_minutos_pci "
            "FROM osrm.tempo_pci GROUP BY cod_ibge"
        ).pl()
        anatel = con.execute(
            "SELECT cod_ibge, max(moradores_4g5g_pct) AS anatel_cobertura_4g5g_pct "
            "FROM anatel_cobertura.cobertura_municipio GROUP BY cod_ibge"
        ).pl()
        tabnet = con.execute(
            "SELECT cod_ibge, ano, "
            "sum(CASE WHEN grupo_etario IN ('crianca','adolescente') "
            "    THEN casos ELSE 0 END) AS _casos_crianca, "
            "sum(CASE WHEN grupo_etario = 'idoso' THEN casos ELSE 0 END) "
            "    AS _casos_idoso "
            "FROM tabnet_dive.notificacoes WHERE tipo_violencia = 'total' "
            "GROUP BY cod_ibge, ano"
        ).pl()
    return {
        "nomes": nomes,
        "codigos": codigos,
        "ibge": ibge,
        "osrm": osrm,
        "anatel": anatel,
        "tabnet": tabnet,
    }


def adicionar_features_municipais(
    df: pl.DataFrame, contexto: Dict[str, Any]
) -> pl.DataFrame:
    """Anexa as features municipais ao frame, unindo pelo cod_ibge do registro.

    A taxa da DIVE usa apenas os anos de notificação <= ano do registro, para
    não vazar o contexto futuro (em especial 2025) no treino. Municípios sem
    correspondência ou sem dado ficam com NaN em cada feature.
    """
    if "_cod_ibge" not in df.columns or "_ano" not in df.columns:
        raise ValueError("Frame sem _cod_ibge/_ano para features municipais")
    df = df.with_columns(pl.col("_cod_ibge").alias("cod_ibge"))
    df = df.join(
        contexto["ibge"].select("cod_ibge", "ibge_pct_criancas", "ibge_pct_idosos"),
        on="cod_ibge", how="left",
    )
    df = df.join(contexto["osrm"], on="cod_ibge", how="left")
    df = df.join(contexto["anatel"], on="cod_ibge", how="left")

    populacao = contexto["ibge"].select("cod_ibge", "populacao_total")
    pares = df.select("cod_ibge", "_ano").drop_nulls("cod_ibge").unique()
    taxas = (
        pares.join(contexto["tabnet"], on="cod_ibge", how="inner")
        .filter(pl.col("ano") <= pl.col("_ano"))
        .group_by("cod_ibge", "_ano")
        .agg(
            pl.col("_casos_crianca").mean().alias("_media_crianca"),
            pl.col("_casos_idoso").mean().alias("_media_idoso"),
        )
        .join(populacao, on="cod_ibge", how="left")
        .with_columns(
            pl.when(pl.col("populacao_total") > 0)
            .then(pl.col("_media_crianca") / pl.col("populacao_total") * 1000)
            .otherwise(None)
            .alias("tabnet_taxa_crianca"),
            pl.when(pl.col("populacao_total") > 0)
            .then(pl.col("_media_idoso") / pl.col("populacao_total") * 1000)
            .otherwise(None)
            .alias("tabnet_taxa_idoso"),
        )
        .select("cod_ibge", "_ano", "tabnet_taxa_crianca", "tabnet_taxa_idoso")
    )
    df = df.join(taxas, on=["cod_ibge", "_ano"], how="left")
    df = df.with_columns([pl.col(c).cast(pl.Float64) for c in FEATURES_MUNICIPAIS])
    return df.drop("cod_ibge")
