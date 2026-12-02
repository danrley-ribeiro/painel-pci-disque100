"""Features por município: casos do Disque 100, população-alvo do IBGE, centroide e tempo de estrada."""

from __future__ import annotations

import hashlib

import duckdb
import pandas as pd

from .constantes import ANOS, FRACAO_15_A_17


def _hash(df):
    return hashlib.sha256(df.to_json(orient="split", index=False, force_ascii=False).encode()).hexdigest()


def ler_features(banco):
    """Uma linha por município, com casos por ano em `casos` (longo). Não altera a base."""
    with duckdb.connect(str(banco), read_only=True) as con:
        municipios = con.execute("""SELECT cod_ibge, nome AS municipio, regiao_intermediaria AS regiao,
            centroide_lat AS lat, centroide_lon AS lon, populacao_2022 FROM geo.dim_municipios ORDER BY 1""").fetchdf()
        faixas = con.execute("""SELECT cod_ibge, ano, faixa_etaria, grupo_etario, populacao
            FROM ibge.populacao_faixa_etaria ORDER BY ALL""").fetchdf()
        osrm = con.execute("""SELECT cod_ibge, km_estrada, minutos, pci_sigla, pci_municipio
            FROM osrm.tempo_pci ORDER BY 1""").fetchdf()
        anatel = con.execute("""SELECT cod_ibge, cobertura AS cobertura_4g5g, periodo AS periodo_anatel
            FROM anatel_cobertura.cobertura_municipio ORDER BY 1""").fetchdf()
        casos = con.execute("""SELECT cod_ibge, ano, count(DISTINCT id_denuncia) AS casos,
                count(DISTINCT CASE WHEN is_crianca = 1 THEN id_denuncia END) AS casos_criancas,
                count(DISTINCT CASE WHEN is_idoso = 1 THEN id_denuncia END) AS casos_idosos
            FROM disque100.fato_denuncias GROUP BY 1, 2 ORDER BY 1, 2""").fetchdf()
        semestres = con.execute("""SELECT ano, count(DISTINCT semestre) AS semestres
            FROM disque100.registros_sc GROUP BY 1 ORDER BY 1""").fetchdf()
        recorte = con.execute("""SELECT count(*) FROM disque100.fato_denuncias
            WHERE grain_denuncia_confiavel <> 1 OR sem_grupo <> 0 OR (is_crianca = 0 AND is_idoso = 0)
               OR id_denuncia IS NULL OR cod_ibge IS NULL""").fetchone()[0]
    codigos = set(municipios["cod_ibge"])
    if municipios["cod_ibge"].duplicated().any() or municipios[["lat", "lon", "regiao"]].isna().any().any():
        raise ValueError("Dimensão municipal com código duplicado ou sem centroide/região")
    if recorte:
        raise ValueError("disque100.fato_denuncias fora do recorte pericial da #46")
    if not set(casos["cod_ibge"]).issubset(codigos):
        raise ValueError("Casos em município fora da dimensão")
    completos = set(semestres.loc[semestres["semestres"].eq(2), "ano"])
    if not set(ANOS).issubset(completos):
        raise ValueError(f"Os anos {ANOS} precisam estar completos na carga")
    faixas = faixas[faixas["ano"].eq(faixas["ano"].max())]
    pop = faixas.assign(
        criancas=faixas["populacao"].where(faixas["grupo_etario"].eq("crianca"), 0)
        + FRACAO_15_A_17 * faixas["populacao"].where(faixas["faixa_etaria"].eq("15 a 19 anos"), 0),
        idosos=faixas["populacao"].where(faixas["grupo_etario"].eq("idoso"), 0),
    ).groupby("cod_ibge", as_index=False)[["criancas", "idosos"]].sum().rename(columns={
        "criancas": "populacao_criancas_adolescentes", "idosos": "populacao_idosos"})
    pop["populacao_alvo"] = pop["populacao_criancas_adolescentes"] + pop["populacao_idosos"]
    for nome, df in (("IBGE", pop), ("OSRM", osrm), ("Anatel", anatel)):
        if df["cod_ibge"].duplicated().any() or set(df["cod_ibge"]) != codigos:
            raise ValueError(f"{nome}: municípios ausentes, desconhecidos ou duplicados")
    municipal = (municipios.merge(pop, on="cod_ibge", validate="one_to_one")
                 .merge(osrm, on="cod_ibge", validate="one_to_one")
                 .merge(anatel, on="cod_ibge", validate="one_to_one"))
    if municipal.isna().any().any() or not municipal["populacao_alvo"].gt(0).all():
        raise ValueError("Features municipais incompletas ou com população-alvo não positiva")
    if not municipal["minutos"].ge(0).all():
        raise ValueError("Tempo OSRM negativo")
    # Exposição de cada ano em anos-pessoa: 2026 tem só um semestre e vale 0,5.
    semestres = semestres[semestres["ano"].ge(ANOS[0])]
    exposicao = dict(zip(semestres["ano"].astype(int), semestres["semestres"] / 2))
    fontes = {
        "sha256": {"geo.dim_municipios": _hash(municipios), "ibge.populacao_faixa_etaria": _hash(faixas),
                   "osrm.tempo_pci": _hash(osrm), "anatel_cobertura.cobertura_municipio": _hash(anatel),
                   "disque100.fato_denuncias": _hash(casos)},
        "ano_populacao": int(faixas["ano"].max()),
        "periodo_anatel": municipal["periodo_anatel"].iloc[0],
        "exposicao_anos": {int(a): float(e) for a, e in exposicao.items()},
    }
    return municipal, casos, exposicao, fontes


def matriz_casos(municipal, casos, coluna="casos"):
    """Casos por município (linhas, na ordem de `municipal`) e ano (colunas), com zero onde não houve."""
    return casos.pivot(index="cod_ibge", columns="ano", values=coluna).reindex(municipal["cod_ibge"]).fillna(0)
