"""Correlogramas exploratórios e sazonalidade com o mesmo conjunto de anos."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .constantes import DEFASAGENS, MINIMO_PARES


def correlacoes(series):
    linhas = []
    completo = series[series["ano_completo_comum"]]
    for (publico, regiao), df in completo.groupby(["publico", "regiao"]):
        par = df.set_index("mes")[["notificacoes_sinan", "denuncias_observadas"]].sort_index()
        if not par.index.equals(pd.date_range(par.index.min(), par.index.max(), freq="MS")):
            raise ValueError("Meses ausentes: correlação não pode tratar posições como meses consecutivos")
        for transformacao, valores in {"nivel": par, "diferenca_1m": par.diff(),
                                       "diferenca_12m": par.diff(12)}.items():
            for lag in DEFASAGENS:
                # Positivo: SINAN em t comparado ao Disque 100 em t + lag.
                x = valores["notificacoes_sinan"]
                y = valores["denuncias_observadas"].shift(-lag)
                pares = pd.concat([x, y], axis=1).dropna()
                valido = len(pares) >= MINIMO_PARES and pares.nunique().gt(1).all()
                linhas.append({"publico": publico, "regiao": regiao, "transformacao": transformacao,
                               "defasagem_meses": lag, "n_pares": len(pares),
                               "pearson": float(pares.iloc[:, 0].corr(pares.iloc[:, 1])) if valido else np.nan,
                               "spearman": float(pares.iloc[:, 0].rank().corr(pares.iloc[:, 1].rank())) if valido else np.nan,
                               "situacao": "exploratoria" if valido else "amostra_insuficiente_ou_constante"})
    return pd.DataFrame(linhas)


def sazonalidade(series):
    """Cada ano tem peso igual; normalizar dentro do ano reduz o efeito do crescimento."""
    df = series[series["ano_completo_comum"]].copy()
    df["ano"], df["mes_ano"] = df["mes"].dt.year, df["mes"].dt.month
    longo = df.melt(id_vars=["publico", "regiao", "ano", "mes_ano"],
                    value_vars=["denuncias_observadas", "notificacoes_sinan"], var_name="fonte", value_name="contagem")
    media = longo.groupby(["publico", "regiao", "ano", "fonte"])["contagem"].transform("mean")
    longo["indice"] = longo["contagem"] / media.replace(0, np.nan)
    saida = longo.groupby(["publico", "regiao", "fonte", "mes_ano"])["indice"].agg(
        indice="mean", anos="count", p25=lambda s: s.quantile(.25), p75=lambda s: s.quantile(.75)).reset_index()
    saida["jan_jul_dez"] = saida["mes_ano"].isin([1, 7, 12])
    return saida


def resumo_correlacoes(df):
    saida = []
    for (publico, regiao), grupo in df.groupby(["publico", "regiao"]):
        nivel = grupo[grupo["transformacao"].eq("nivel") & grupo["defasagem_meses"].eq(0)].iloc[0]
        ajustado = grupo[grupo["transformacao"].eq("diferenca_12m")].dropna(subset=["pearson"])
        if ajustado.empty:
            raise ValueError(f"Sem pares suficientes para {publico}/{regiao}")
        # Desempate favorece defasagem menor; não é seleção de variável preditiva.
        ajustado = ajustado.assign(absoluto=ajustado["pearson"].abs(), lag_abs=ajustado["defasagem_meses"].abs())
        melhor = ajustado.sort_values(["absoluto", "lag_abs", "defasagem_meses"], ascending=[False, True, True]).iloc[0]
        zero = ajustado[ajustado["defasagem_meses"].eq(0)].iloc[0]
        saida.append({"publico": publico, "regiao": regiao, "pearson_nivel_sem_defasagem": float(nivel["pearson"]),
                      "pearson_diferenca12_sem_defasagem": float(zero["pearson"]),
                      "defasagem_exploratoria_meses": int(melhor["defasagem_meses"]),
                      "pearson_diferenca12_na_defasagem": float(melhor["pearson"]),
                      "spearman_diferenca12_na_defasagem": float(melhor["spearman"]), "n_pares": int(melhor["n_pares"])})
    return saida
