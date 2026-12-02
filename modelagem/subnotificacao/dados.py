"""Entradas por município, ano e público: SINAN (TABNET DIVE), Disque 100, população, OSRM, Anatel, Conexis e #32."""

from __future__ import annotations

import hashlib

import duckdb
import pandas as pd

from .._compartilhado import estrutura_etaria, populacao_anual
from .constantes import ANOS, PUBLICOS


def _hash(df):
    return hashlib.sha256(df.to_json(orient="split", index=False, force_ascii=False).encode()).hexdigest()


def _populacao_publico(faixas, anual, codigos):
    """População de cada público por município e ano: estrutura etária do Censo 2022 x população total do ano.

    Crianças e adolescentes = 0 a 14 + 3/5 de 15 a 19 anos (aproxima 0 a 17); idosos = 60 anos ou mais, como na
    #32 e na #10 (regra comum em `modelagem/_compartilhado.py`). 2023 não tem estimativa do IBGE e fica na média
    de 2022 e 2024.
    """
    estrutura = estrutura_etaria(faixas, codigos)
    total = populacao_anual(anual, codigos, ANOS)
    linhas = []
    for publico in PUBLICOS:
        fracao = estrutura[publico] / estrutura["populacao"]
        pop = total.mul(fracao, axis=0).reset_index().melt(
            id_vars="cod_ibge", var_name="ano", value_name="populacao")
        linhas.append(pop.assign(publico=publico))
    return estrutura, pd.concat(linhas, ignore_index=True)


def validar_cobertura_sinan(recursos, conferencia, carregado):
    """Confere que cada ano de ANOS foi de fato carregado no SINAN antes de o painel preencher ausências com zero.

    No TABNET, uma linha ausente significa zero casos naquele município, mas só dentro de um ano carregado. Um ano
    que não veio na coleta não pode virar 295 municípios com zero notificações (isso criaria falsos indícios).
    Exige, para cada ano: o recurso `notificacoes_<ano>` registrado, a linha 'total' da conferência com total
    carregado positivo e a soma das notificações carregadas igual a esse total.
    """
    faltam_recurso = [a for a in ANOS if f"notificacoes_{a}" not in set(recursos["recurso"])]
    conf = conferencia.set_index("ano")
    faltam_conferencia = [a for a in ANOS if a not in conf.index or not conf.loc[a, "total_carregado"] > 0]
    soma = carregado.set_index("ano")["casos"].reindex(list(ANOS)).fillna(0)
    divergentes = [a for a in ANOS if a in conf.index and soma[a] != conf.loc[a, "total_carregado"]]
    problemas = []
    if faltam_recurso:
        problemas.append(f"anos sem recurso coletado: {faltam_recurso}")
    if faltam_conferencia:
        problemas.append(f"anos sem total na conferência: {faltam_conferencia}")
    if divergentes:
        problemas.append("soma carregada diferente do total da conferência em "
                         + ", ".join(f"{a} ({int(soma[a])} x {int(conf.loc[a, 'total_carregado'])})" for a in divergentes))
    if problemas:
        raise ValueError("SINAN (tabnet_dive) incompleto para " f"{ANOS[0]} a {ANOS[-1]}: " + "; ".join(problemas)
                         + ". Rode python -m pipeline tabnet_dive e python -m pipeline montar")


def ler(banco, processados):
    """Painel município x ano x público e atributos municipais, na ordem de `geo.dim_municipios`. Não altera a base."""
    # Período como parâmetro da consulta (ANOS é contínuo): nenhum valor entra no texto do SQL.
    anos = [ANOS[0], ANOS[-1]]
    with duckdb.connect(str(banco), read_only=True) as con:
        q = lambda sql, params=None: con.execute(sql, params).fetchdf()  # noqa: E731
        municipios = q("""SELECT d.cod_ibge, d.nome AS municipio, d.regiao_intermediaria AS regiao, d.populacao_2022,
                d.densidade_hab_km2, a.moradores_4g5g_pct, a.cobertura AS cobertura_4g5g, a.periodo AS periodo_anatel,
                c.erbs_por_10mil_hab
            FROM geo.dim_municipios d
            JOIN anatel_cobertura.cobertura_municipio a USING (cod_ibge)
            JOIN conexis_antenas.cobertura_municipio c USING (cod_ibge) ORDER BY 1""")
        minutos = q("""SELECT cod_ibge, min(minutos) AS minutos FROM osrm.matriz_tempo WHERE origem = 'sede'
            GROUP BY 1 ORDER BY 1""")
        faixas = q("SELECT cod_ibge, faixa_etaria, grupo_etario, populacao FROM ibge.populacao_faixa_etaria "
                   "WHERE ano = 2022 ORDER BY ALL")
        anual = q("SELECT cod_ibge, ano, populacao FROM ibge.populacao_anual WHERE ano >= ? ORDER BY ALL", [ANOS[0]])
        disque100 = q("""SELECT cod_ibge, ano,
                count(DISTINCT id_denuncia) FILTER (is_crianca = 1) AS criancas,
                count(DISTINCT id_denuncia) FILTER (is_idoso = 1) AS idosos
            FROM disque100.registros_sc
            WHERE grain_denuncia_confiavel = 1 AND cod_ibge IS NOT NULL AND ano BETWEEN ? AND ?
            GROUP BY 1, 2 ORDER BY 1, 2""", anos)
        pericial = q("""SELECT cod_ibge, ano,
                count(DISTINCT id_denuncia) FILTER (is_crianca = 1) AS criancas,
                count(DISTINCT id_denuncia) FILTER (is_idoso = 1) AS idosos
            FROM disque100.fato_denuncias WHERE cod_ibge IS NOT NULL AND ano BETWEEN ? AND ?
            GROUP BY 1, 2 ORDER BY 1, 2""", anos)
        sinan = q("""SELECT cod_ibge, ano,
                sum(casos) FILTER (grupo_etario IN ('crianca', 'adolescente')) AS criancas,
                sum(casos) FILTER (grupo_etario = 'idoso') AS idosos
            FROM tabnet_dive.notificacoes WHERE tipo_violencia = 'total' AND ano BETWEEN ? AND ?
            GROUP BY 1, 2 ORDER BY 1, 2""", anos)
        conferencia_sinan = q("""SELECT ano, total_tipo_site, total_carregado, diferenca
            FROM tabnet_dive.conferencia_totais WHERE tipo_violencia = 'total' AND ano BETWEEN ? AND ?
            ORDER BY 1""", anos)
        recursos_sinan = q("SELECT recurso FROM tabnet_dive.recursos ORDER BY 1")
        carregado_sinan = q("""SELECT ano, sum(casos) AS casos FROM tabnet_dive.notificacoes
            WHERE tipo_violencia = 'total' AND ano BETWEEN ? AND ? GROUP BY 1 ORDER BY 1""", anos)
        semestres = q("""SELECT ano, count(DISTINCT semestre) AS semestres FROM disque100.registros_sc
            WHERE ano BETWEEN ? AND ? GROUP BY 1 ORDER BY 1""", anos)

    codigos = municipios["cod_ibge"].tolist()
    if len(codigos) != 295 or municipios.isna().any().any():
        raise ValueError("Dimensão municipal incompleta (Anatel ou Conexis sem algum município)")
    if set(minutos["cod_ibge"]) != set(codigos) or not minutos["minutos"].ge(0).all():
        raise ValueError("OSRM sem algum município ou com tempo negativo")
    if not semestres["semestres"].eq(2).all() or len(semestres) != len(ANOS):
        raise ValueError(f"Os anos {ANOS} precisam estar completos no Disque 100")
    validar_cobertura_sinan(recursos_sinan, conferencia_sinan, carregado_sinan)
    for nome, df in (("Disque 100", disque100), ("Disque 100 pericial", pericial), ("SINAN", sinan)):
        if not set(df["cod_ibge"]).issubset(codigos):
            raise ValueError(f"{nome}: município fora da dimensão")
        # Mesmo cuidado nos outros canais: o zero do painel só vale dentro de um ano com registros carregados.
        vazios = sorted(set(ANOS) - set(df.loc[df[["criancas", "idosos"]].sum(axis=1).gt(0), "ano"]))
        if vazios:
            raise ValueError(f"{nome}: nenhum registro carregado em {vazios}; o painel não preenche ano ausente com zero")

    estrutura, populacao = _populacao_publico(faixas, anual, codigos)
    municipios = municipios.merge(minutos, on="cod_ibge", validate="one_to_one")
    municipios["pct_idosos"] = (estrutura["idosos"] / estrutura["populacao"] * 100).to_numpy()

    grade = pd.MultiIndex.from_product([codigos, list(ANOS)], names=["cod_ibge", "ano"])

    def longo(df, nome):
        return (df.set_index(["cod_ibge", "ano"]).reindex(grade).fillna(0).astype(int).reset_index()
                .melt(id_vars=["cod_ibge", "ano"], var_name="publico", value_name=nome))

    painel = (longo(sinan, "sinan").merge(longo(disque100, "disque100"), on=["cod_ibge", "ano", "publico"])
              .merge(longo(pericial, "disque100_pericial"), on=["cod_ibge", "ano", "publico"])
              .merge(populacao, on=["cod_ibge", "ano", "publico"], validate="one_to_one"))
    if painel["populacao"].isna().any() or not painel["populacao"].gt(0).all():
        raise ValueError("População do público ausente ou não positiva")
    if painel["disque100_pericial"].gt(painel["disque100"]).any():
        raise ValueError("Disque 100 pericial maior que o total no mesmo município, ano e público")

    zonas = pd.read_parquet(processados / "sc_zonas_prioritarias_municipios.parquet")[
        ["cod_ibge", "zona", "zona_nome", "prioridade_zona", "municipio_foco", "acima_60min_osrm"]]
    if set(zonas["cod_ibge"]) != set(codigos):
        raise ValueError("Saída da #32 sem algum município: rode python -m modelagem.zonas_prioritarias")

    fontes = {
        "sha256": {"geo.dim_municipios+anatel+conexis": _hash(municipios), "osrm.matriz_tempo(sede)": _hash(minutos),
                   "ibge.populacao_faixa_etaria": _hash(faixas), "ibge.populacao_anual": _hash(anual),
                   "disque100.registros_sc": _hash(disque100), "disque100.fato_denuncias": _hash(pericial),
                   "tabnet_dive.notificacoes": _hash(sinan), "sc_zonas_prioritarias_municipios.parquet": _hash(zonas)},
        "periodo_anatel": str(municipios["periodo_anatel"].iloc[0]),
        "conferencia_sinan": conferencia_sinan.to_dict(orient="records"),
    }
    return {"municipios": municipios, "painel": painel, "zonas": zonas, "fontes": fontes}
