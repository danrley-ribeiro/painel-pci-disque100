"""Alinhamento mensal, com cobertura explícita e sem ratear totais anuais."""

from __future__ import annotations

import hashlib

import duckdb
import numpy as np
import pandas as pd

from ..demanda_pericial.contexto import ler_dive_regional
from ..demanda_pericial.dados import montar_auxiliares, montar_insumos, montar_serie
from .constantes import PUBLICOS


def validar_mensal(mensal, cobertura, municipios, meses):
    chaves = ["cod_ibge", "ano", "mes", "grupo_etario"]
    if mensal.empty or mensal[chaves + ["casos"]].isna().any().any():
        raise ValueError("SINAN mensal vazio ou com campos ausentes")
    if mensal.duplicated(chaves).any() or not mensal["mes"].between(1, 12).all():
        raise ValueError("Chaves duplicadas ou mês inválido no SINAN")
    if (not np.isfinite(mensal["casos"]).all() or not mensal["casos"].ge(0).all()
            or mensal["casos"].mod(1).ne(0).any()):
        raise ValueError("Contagens SINAN inválidas")
    if not mensal["cod_ibge"].isin(municipios["cod_ibge"]).all():
        raise ValueError("SINAN com município fora da dimensão geo")
    if cobertura.duplicated(["ano", "grupo_etario"]).any():
        raise ValueError("Cobertura SINAN duplicada")
    esperada = pd.MultiIndex.from_product([sorted(set(meses.year)), PUBLICOS["total"]])
    presente = pd.MultiIndex.from_frame(cobertura[["ano", "grupo_etario"]])
    if not esperada.isin(presente).all() or not cobertura["referencia_temporal"].eq("mes_notificacao").all():
        raise ValueError("SINAN sem cobertura por ano/público ou referência temporal incompatível")
    if cobertura["consultado_em"].isna().any():
        raise ValueError("SINAN sem data de consulta")
    if municipios["cod_ibge"].duplicated().any() or municipios["regiao"].isna().any():
        raise ValueError("Dimensão municipal duplicada ou sem região")
    permitidos = pd.MultiIndex.from_frame(cobertura[["ano", "grupo_etario"]])
    if not pd.MultiIndex.from_frame(mensal[["ano", "grupo_etario"]]).isin(permitidos).all():
        raise ValueError("SINAN com contagens fora da cobertura declarada")


def ler(banco):
    _, auditoria, fato, regioes, meses = montar_serie(banco)
    with duckdb.connect(str(banco), read_only=True) as con:
        mensal = con.execute("SELECT * FROM tabnet_dive.notificacoes_mensais ORDER BY ALL").fetchdf()
        cobertura = con.execute("SELECT * FROM tabnet_dive.cobertura_mensal ORDER BY ALL").fetchdf()
        conferencia = con.execute("SELECT * FROM tabnet_dive.conferencia_mensal ORDER BY ALL").fetchdf()
        municipios = con.execute("SELECT cod_ibge, regiao_intermediaria AS regiao FROM geo.dim_municipios").fetchdf()
    validar_mensal(mensal, cobertura, municipios, meses)
    if (conferencia.empty or conferencia["diferenca"].ne(0).any()
            or not conferencia["total_mensal"].eq(conferencia["total_anual"]).all()):
        raise ValueError("Conferência mensal/anual ausente ou divergente")
    mensal = mensal.merge(municipios, on="cod_ibge", validate="many_to_one")
    mensal["data_mes"] = pd.to_datetime(dict(year=mensal["ano"], month=mensal["mes"], day=1))
    auxiliares = montar_auxiliares(banco, regioes, meses)
    anos_d100 = pd.Series(meses.year).value_counts()
    # Só calendários encerrados e integralmente cobertos pelo Disque 100 entram
    # na correlação/sazonalidade. O ano SINAN em curso pode estar incompleto.
    consulta_ano = pd.to_datetime(cobertura["consultado_em"], utc=True).dt.year.min()
    completos = sorted(int(a) for a, n in anos_d100.items() if n == 12 and a < consulta_ano)
    if len(completos) < 3 or completos != list(range(completos[0], completos[-1] + 1)):
        raise ValueError("Análise exige ao menos três anos completos e consecutivos em comum")
    insumos, series, saude = {}, [], {}
    indice = pd.MultiIndex.from_product([meses, regioes], names=["mes", "regiao"])
    for publico, grupos in PUBLICOS.items():
        # Preserva exatamente a DIVE anual usada pela #31, inclusive a escolha
        # histórica do alvo total (0–11 + 60+). A diferença é relatada na #53.
        grupos_31 = ("crianca", "idoso") if publico == "total" else grupos
        dive = ler_dive_regional(banco, grupos_31)
        d100, insumos[publico] = montar_insumos(publico, fato, regioes, meses, auxiliares, dive)
        contagem = mensal[mensal["grupo_etario"].isin(grupos)].groupby(["data_mes", "regiao"])["casos"].sum()
        contagem.index.names = ["mes", "regiao"]
        tabela = contagem.reindex(indice, fill_value=0).astype("int64").rename("notificacoes_sinan").reset_index()
        saude[publico] = tabela.pivot(index="mes", columns="regiao", values="notificacoes_sinan")[regioes]
        junto = d100.merge(tabela, on=["regiao", "mes"], validate="one_to_one")
        junto["publico"] = publico
        junto["ano_completo_comum"] = junto["mes"].dt.year.isin(completos)
        series.append(junto)
    serie = pd.concat(series, ignore_index=True).sort_values(["publico", "regiao", "mes"]).reset_index(drop=True)
    hashes = {}
    for nome, df in {"mensal": mensal, "cobertura": cobertura, "conferencia": conferencia,
                     "series_alinhadas": serie}.items():
        hashes[nome] = hashlib.sha256(df.to_json(orient="records", date_format="iso").encode()).hexdigest()
    for publico, entrada in insumos.items():
        h = hashlib.sha256()
        for df in [pd.DataFrame(entrada.y, index=meses, columns=regioes), entrada.diario, entrada.dive,
                   *[pd.DataFrame(v, index=meses, columns=regioes) for v in entrada.auxiliares.values()]]:
            h.update(df.to_json(orient="split", date_format="iso").encode())
        hashes[f"insumos_modelo_{publico}"] = h.hexdigest()
    # Perdas por município ignorado são explícitas, não transformadas em municípios válidos.
    site = conferencia[conferencia["escopo"].eq("site")].groupby("ano")["total_mensal"].sum()
    carregado = mensal.groupby("ano")["casos"].sum()
    perdas = (site - carregado.reindex(site.index, fill_value=0)).astype(int)
    if perdas.lt(0).any():
        raise ValueError("Mensal carregada supera o total do site")
    return serie, insumos, saude, {"auditoria_disque100": auditoria, "anos_completos_comuns": completos,
                                  "consulta_sinan": sorted(cobertura["consultado_em"].unique().tolist()),
                                  "quarentena_sinan_por_ano": {str(k): int(v) for k, v in perdas.items()},
                                  "sha256_entradas": hashes}
