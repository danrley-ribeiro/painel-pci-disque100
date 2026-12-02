"""Relação do indício com o tempo de estrada e a telefonia, e o teste da diferença entre crianças e idosos.

Três desfechos por município e ano (2021 a 2025), cada um ajustado separado por público e depois empilhado
(os dois públicos num só modelo, todos os termos interagidos com o público) para testar a diferença:

- proporcao_sinan: SINAN / (SINAN + Disque 100), binomial com peso = SINAN + Disque 100. Odds ratio (OR) < 1 por
  10 min = a Saúde notifica menos, em relação ao Disque 100, quanto mais longe da PCI.
- canal_sinan e canal_disque100: contagem de cada canal, binomial negativa com offset do log da população do
  público. Razão de taxas (IRR) < 1 por 10 min = o canal registra menos por habitante quanto mais longe.
- replicacao_irr: a fórmula do IRR da #10/#34 (demanda pericial) refeita em cada público.

Erro padrão agrupado por município (os cinco anos do mesmo município não são independentes); a replicação também
traz o erro do modelo, o mesmo do IRR publicado (0,978; p = 0,051). Os coeficientes são associação, não causa.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import patsy
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.stats.outliers_influence import variance_inflation_factor

from .constantes import (DIFERENCA, FORMULA_CANAL, FORMULA_PROPORCAO, FORMULA_PROPORCAO_CONEXIS, FORMULA_REPLICACAO,
                         PUBLICOS, TERMOS_TESTADOS, TERMOS_TESTADOS_CONEXIS)


def montar(painel, municipios):
    """Painel com as covariáveis transformadas. log_taxa_dive é a taxa SINAN do próprio público, como na #10."""
    dive = painel.groupby(["cod_ibge", "publico"], as_index=False).agg(sinan_total=("sinan", "sum"),
                                                                       populacao_anos=("populacao", "sum"))
    dive["log_taxa_dive"] = np.log1p(dive["sinan_total"] / dive["populacao_anos"] * 1e5)
    df = (painel.merge(municipios, on="cod_ibge", validate="many_to_one")
          .merge(dive[["cod_ibge", "publico", "log_taxa_dive"]], on=["cod_ibge", "publico"], validate="many_to_one"))
    n = df["sinan"] + df["disque100"]
    return df.assign(
        minutos_10=df["minutos"] / 10, cobertura_4g5g_10=df["moradores_4g5g_pct"] / 10,
        log_densidade=np.log(df["densidade_hab_km2"]), log_erbs_10mil=np.log1p(df["erbs_por_10mil_hab"]),
        log_pop=np.log(df["populacao"]), n_registros=n,
        grupo=pd.factorize(df["cod_ibge"])[0])


def _ajustar_binomial(df, formula, cluster=True):
    """Binomial com (SINAN, Disque 100) como sucessos e fracassos; o lado direito vem da fórmula."""
    df = df[df["n_registros"] > 0]
    x = patsy.dmatrix(formula.split("~", 1)[1], df, return_type="dataframe")
    y = df[["sinan", "disque100"]].to_numpy(float)
    modelo = sm.GLM(y, x, family=sm.families.Binomial())
    if cluster:
        return modelo.fit(cov_type="cluster", cov_kwds={"groups": df["grupo"].to_numpy()}), len(df)
    return modelo.fit(), len(df)


def _ajustar_nb(df, formula, cluster=True):
    kw = {"cov_type": "cluster", "cov_kwds": {"groups": df["grupo"].to_numpy()}} if cluster else {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = smf.negativebinomial(formula, data=df, offset=df["log_pop"]).fit(
            method="bfgs", maxiter=5000, disp=False, **kw)
    if not res.mle_retvals.get("converged", True):
        raise RuntimeError(f"Binomial negativa não convergiu: {formula}")
    return res, len(df)


def _linha(res, termo, contraste=None, **campos):
    """Efeito exponenciado de um termo (ou de uma combinação linear) com IC 95% e p de Wald."""
    if contraste is None:
        contraste = np.zeros(len(res.params))
        contraste[list(res.params.index).index(termo)] = 1
    t = res.t_test(contraste)
    coef, ep = float(np.squeeze(t.effect)), float(np.squeeze(t.sd))
    ic = np.squeeze(t.conf_int(alpha=0.05))
    return {**campos, "termo": termo, "coeficiente": coef, "erro_padrao_coef": ep, "estimativa": float(np.exp(coef)),
            "ic95_inf": float(np.exp(ic[0])), "ic95_sup": float(np.exp(ic[1])), "p_valor": float(np.squeeze(t.pvalue))}


def _empilhada(formula):
    """Mesma fórmula com todos os termos interagidos com o público (crianças é a referência)."""
    y, x = formula.split("~")
    return f"{y.strip()} ~ C(publico, Treatment('criancas')) * ({x.strip()})".lstrip()


def _interacao(res, termo):
    nome = f"C(publico, Treatment('criancas'))[T.idosos]:{termo}"
    if nome not in res.params.index:
        raise KeyError(nome)
    return nome


def _analise(df, *, analise, desfecho, formula, termos, medida, ajustar, erros=("cluster_municipio",)):
    linhas = []
    for erro in erros:
        cluster = erro == "cluster_municipio"
        for publico in PUBLICOS:
            res, n = ajustar(df[df["publico"].eq(publico)], formula, cluster=cluster)
            for termo in termos:
                linhas.append(_linha(res, termo, analise=analise, desfecho=desfecho, publico=publico, medida=medida,
                                     erro_padrao=erro, n_obs=n, formula=formula))
        res, n = ajustar(df, _empilhada(formula), cluster=cluster)
        for termo in termos:
            # Razão entre o efeito nos idosos e nas crianças; p = teste de Wald da interação (H0: efeitos iguais).
            linhas.append(_linha(res, _interacao(res, termo), analise=analise, desfecho=desfecho, publico=DIFERENCA,
                                 medida=f"razão de {medida}", erro_padrao=erro, n_obs=n,
                                 formula=_empilhada(formula)) | {"termo": termo})
    return linhas


def ajustar_todos(df):
    """Todas as análises numa tabela longa (uma linha por análise, público, termo e tipo de erro)."""
    linhas = []
    linhas += _analise(df, analise="proporcao_sinan", desfecho="SINAN / (SINAN + Disque 100)",
                       formula=FORMULA_PROPORCAO, termos=TERMOS_TESTADOS, medida="OR", ajustar=_ajustar_binomial)
    linhas += _analise(df, analise="proporcao_sinan_conexis", desfecho="SINAN / (SINAN + Disque 100)",
                       formula=FORMULA_PROPORCAO_CONEXIS, termos=TERMOS_TESTADOS_CONEXIS, medida="OR",
                       ajustar=_ajustar_binomial)
    for canal, rotulo in (("sinan", "notificações SINAN"), ("disque100", "denúncias Disque 100")):
        linhas += _analise(df.assign(casos=df[canal]), analise=f"canal_{canal}",
                           desfecho=f"{rotulo} por habitante do público", formula=FORMULA_CANAL,
                           termos=TERMOS_TESTADOS, medida="IRR", ajustar=_ajustar_nb)
    linhas += _analise(df.assign(casos=df["disque100_pericial"]), analise="replicacao_irr",
                       desfecho="denúncias periciais do Disque 100 por habitante do público (fórmula da #10)",
                       formula=FORMULA_REPLICACAO, termos=("minutos_10",), medida="IRR", ajustar=_ajustar_nb,
                       erros=("modelo", "cluster_municipio"))
    return pd.DataFrame(linhas)


def colinearidade(df):
    """Correlação entre tempo de estrada e telefonia e o VIF das covariáveis contínuas (um registro por município)."""
    m = df.drop_duplicates("cod_ibge")[["minutos_10", "cobertura_4g5g_10", "log_erbs_10mil", "log_densidade"]]
    x = sm.add_constant(m[["minutos_10", "cobertura_4g5g_10", "log_densidade"]])
    return {
        "correlacao_spearman": m.corr(method="spearman").round(3).to_dict(),
        "vif": {c: float(variance_inflation_factor(x.to_numpy(), i)) for i, c in enumerate(x.columns) if c != "const"},
    }
