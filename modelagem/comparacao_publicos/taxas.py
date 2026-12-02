"""Taxas de denúncias por 100 mil habitantes do público (municípios e estado) e concentração municipal."""

from __future__ import annotations

import pandas as pd
import polars as pl

from .constantes import ANOS, GRUPOS


def contar_denuncias(registros, denominadores, codigos):
    """Denúncias únicas por município, ano e público, com a taxa por 100 mil; mais uma linha estadual por ano.

    Uma denúncia com vítimas em dois municípios conta nos dois. A linha estadual soma as denúncias municipais e usa
    a população de TODOS os municípios (inclusive os sem denúncia no ano), para o denominador não crescer com o
    número de municípios que registram.
    """
    # Sem identificador oficial, a violação conta sozinha (como em testes.agrupar_denuncias).
    sem_id = pl.col("id_denuncia").is_null() | (pl.col("id_denuncia").str.strip_chars() == "")
    chave = pl.when(sem_id).then(pl.lit("sem_id:") + pl.col("id_fato").cast(pl.Utf8)).otherwise(
        pl.col("id_denuncia").str.strip_chars())
    contagem = (registros.filter(pl.col("cod_ibge").is_in(codigos))
                .with_columns(chave.alias("_den"))
                .group_by("ano", "cod_ibge", "municipio_nome", "grupo_etario")
                .agg(pl.col("_den").n_unique().alias("denuncias_unicas"),
                     pl.col("_den").filter(pl.col("indicio_penal") == 1).n_unique().alias("denuncias_indicio_penal"))
                .sort("ano", "cod_ibge", "grupo_etario").to_pandas())
    contagem["populacao_grupo"] = [denominadores[(c, a)][g] for c, a, g in
                                   zip(contagem["cod_ibge"], contagem["ano"], contagem["grupo_etario"])]
    contagem["populacao_total"] = [denominadores[(c, a)]["populacao_total"]
                                   for c, a in zip(contagem["cod_ibge"], contagem["ano"])]
    contagem["nivel"] = "municipio"
    estado = []
    for ano in ANOS:
        pops = [denominadores[(c, ano)] for c in codigos]
        for grupo in GRUPOS:
            linhas = contagem[contagem["ano"].eq(ano) & contagem["grupo_etario"].eq(grupo)]
            estado.append({"ano": ano, "cod_ibge": None, "municipio_nome": "Santa Catarina", "grupo_etario": grupo,
                           "denuncias_unicas": int(linhas["denuncias_unicas"].sum()),
                           "denuncias_indicio_penal": int(linhas["denuncias_indicio_penal"].sum()),
                           "populacao_grupo": sum(p[grupo] for p in pops),
                           "populacao_total": sum(p["populacao_total"] for p in pops), "nivel": "estado"})
    taxas = pd.concat([contagem, pd.DataFrame(estado)], ignore_index=True)
    taxas["taxa_100mil"] = 1e5 * taxas["denuncias_unicas"] / taxas["populacao_grupo"]
    taxas["taxa_indicio_penal_100mil"] = 1e5 * taxas["denuncias_indicio_penal"] / taxas["populacao_grupo"]
    colunas = ["nivel", "ano", "cod_ibge", "municipio_nome", "grupo_etario", "denuncias_unicas",
               "denuncias_indicio_penal", "populacao_grupo", "taxa_100mil", "taxa_indicio_penal_100mil",
               "populacao_total"]
    return taxas[colunas]


def concentracao_territorial(taxas, codigos):
    """Concentração municipal das denúncias (top 5, Gini, HHI), contando os municípios sem denúncia como zero."""
    municipal = taxas[taxas["nivel"].eq("municipio")]
    linhas = []
    for ano in ANOS:
        for grupo in GRUPOS:
            por_codigo = municipal[municipal["ano"].eq(ano) & municipal["grupo_etario"].eq(grupo)].set_index(
                "cod_ibge")["denuncias_unicas"]
            valores = sorted(int(por_codigo.get(c, 0)) for c in codigos)
            total, n = sum(valores), len(valores)
            gini = (2 * sum((i + 1) * v for i, v in enumerate(valores)) / (n * total) - (n + 1) / n) if total else None
            linhas.append({"ano": ano, "grupo_etario": grupo, "municipios_com_denuncia": sum(v > 0 for v in valores),
                           "municipios_sem_denuncia": sum(v == 0 for v in valores), "denuncias_unicas": total,
                           "participacao_top_5_pct": 100 * sum(valores[-5:]) / total if total else None,
                           "indice_gini": gini,
                           "indice_hhi": sum((v / total) ** 2 for v in valores) if total else None})
    return pd.DataFrame(linhas)
