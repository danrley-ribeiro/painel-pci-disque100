"""Regressão de contagem (binomial negativa) da demanda municipal e projeção para o ano de referência.

O modelo explica a taxa de denúncias periciais por município e ano. Ele serve para duas coisas: distribuir entre
os municípios o volume regional previsto pela #31 e medir quanto a taxa cai com o tempo de estrada até a PCI
(demanda reprimida pela distância), usado como sensibilidade nos cenários.

Só com as variáveis estruturais o modelo distribui pior que a participação histórica de cada município. A
projeção combina os dois por Bayes empírico (Poisson-gama): o modelo dá a média a priori e o histórico do município
a corrige, com a forma do prior igual a 1/alpha da binomial negativa (estimada no treino, sem olhar o teste).
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy.stats import spearmanr

from .constantes import ANO_REFERENCIA, ANO_TESTE, ANOS, PESO_PRIOR_URGENTE

FORMULA = ("casos ~ C(ano) + minutos_10 + log_densidade + cobertura_4g5g_10 + pct_idosos + log_taxa_dive"
           " + C(regiao)")
FEATURES = {
    "ano": ("categórica (efeito fixo)", "disque100.fato_denuncias", "Nível de registro de cada ano (o Disque 100 "
            "cresceu 3,6 vezes de 2021 a 2025)"),
    "minutos_10": ("numérica", "osrm.matriz_tempo", "Minutos de carro até a PCI mais próxima, em dezenas"),
    "log_densidade": ("numérica", "geo.dim_municipios", "Log da densidade (hab./km², Censo 2022)"),
    "cobertura_4g5g_10": ("numérica", "anatel_cobertura.cobertura_municipio", "Moradores com 4G/5G, em dezenas de %"),
    "pct_idosos": ("numérica", "ibge.populacao_faixa_etaria", "Idosos (60+) em % da população (Censo 2022)"),
    "log_taxa_dive": ("numérica", "tabnet_dive.notificacoes", "Log de 1 + notificações de violência contra crianças "
                      "e idosos (DIVE, 2021 a 2025) por 100 mil da população-alvo e ano"),
    "regiao": ("categórica (efeito fixo)", "geo.dim_municipios", "Região intermediária do IBGE"),
    "offset": ("offset", "ibge.populacao_anual + estrutura etária", "Log da população-alvo do ano"),
}


def montar_painel(municipios, painel, minutos):
    df = painel.merge(municipios[["cod_ibge", "regiao", "densidade_hab_km2", "moradores_4g5g_pct", "pct_idosos",
                                  "notificacoes_dive", "populacao_alvo_2022"]], on="cod_ibge", validate="many_to_one")
    df = df.merge(pd.DataFrame({"cod_ibge": municipios["cod_ibge"], "minutos": minutos}), on="cod_ibge")
    return df.assign(
        minutos_10=df["minutos"] / 10, log_densidade=np.log(df["densidade_hab_km2"]),
        cobertura_4g5g_10=df["moradores_4g5g_pct"] / 10,
        log_taxa_dive=np.log1p(df["notificacoes_dive"] / (df["populacao_alvo_2022"] * len(ANOS)) * 1e5),
        log_alvo=np.log(df["populacao_alvo"]))


def ajustar(df):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return smf.negativebinomial(FORMULA, data=df, offset=df["log_alvo"]).fit(
            method="bfgs", maxiter=2000, disp=False)


def _prever(modelo, df, ano_efeito):
    """Contagem esperada usando o efeito de `ano_efeito` (o modelo não conhece anos futuros)."""
    return np.asarray(modelo.predict(df.assign(ano=ano_efeito), offset=df["log_alvo"]))


def _deviance_poisson(y, mu):
    y, mu = np.asarray(y, float), np.maximum(np.asarray(mu, float), 1e-9)
    termo = np.zeros_like(y)
    positivo = y > 0
    termo[positivo] = y[positivo] * np.log(y[positivo] / mu[positivo])
    return float(2 * np.sum(termo - (y - mu)))


def multiplicador_bayes(modelo, historico):
    """Razão observado / esperado de cada município, encolhida para 1 pelo prior gama de forma 1/alpha."""
    esperado = np.zeros(historico["cod_ibge"].nunique())
    for _, ano in historico.groupby("ano", sort=True):
        esperado += np.asarray(modelo.predict(ano, offset=ano["log_alvo"]))
    observado = historico.groupby("cod_ibge", sort=True)["casos"].sum().to_numpy()
    forma = 1 / float(modelo.params["alpha"])
    return (observado + forma) / (esperado + forma)


def validar(df):
    """Treina até 2024 e prevê a distribuição municipal de 2025, dado o total estadual observado de 2025.

    O total vem de fora (na projeção, da #31); o teste mede só a parte espacial, que é o que o modelo entrega.
    Baseline: a participação média de cada município em 2021 a 2024.
    """
    treino = df[df["ano"].lt(ANO_TESTE) & df["ano"].isin(ANOS)].sort_values(["cod_ibge", "ano"])
    teste = df[df["ano"].eq(ANO_TESTE)].sort_values("cod_ibge")
    modelo = ajustar(treino)
    total = teste["casos"].sum()
    estrutural = _prever(modelo, teste, ANO_TESTE - 1)
    bayes = estrutural * multiplicador_bayes(modelo, treino)
    participacao = treino.groupby("cod_ibge")["casos"].sum()
    base = (participacao / participacao.sum()).reindex(teste["cod_ibge"]).to_numpy()
    y = teste["casos"].to_numpy()
    resultado = {}
    for nome, p in (("modelo", bayes), ("modelo_so_estrutural", estrutural), ("participacao_media", base)):
        p = p / p.sum() * total
        resultado[nome] = {"mae": float(np.mean(np.abs(y - p))), "rmse": float(np.sqrt(np.mean((y - p) ** 2))),
                           "deviance_poisson": _deviance_poisson(y, p), "spearman": float(spearmanr(y, p)[0])}
    resultado["modelo_supera_baseline"] = resultado["modelo"]["mae"] < resultado["participacao_media"]["mae"]
    resultado["forma_prior_gama"] = 1 / float(modelo.params["alpha"])
    resultado["desenho"] = (f"treino {ANOS[0]} a {ANO_TESTE - 1}, teste {ANO_TESTE}; total estadual de {ANO_TESTE} "
                            "dado, avalia-se a distribuição entre os 295 municípios")
    return resultado


def coeficientes(modelo):
    ic = modelo.conf_int()
    linhas = [{"termo": t, "coeficiente": float(modelo.params[t]), "irr": float(np.exp(modelo.params[t])),
               "irr_ic95_inf": float(np.exp(ic.loc[t, 0])), "irr_ic95_sup": float(np.exp(ic.loc[t, 1])),
               "p_valor": float(modelo.pvalues[t])}
              for t in modelo.params.index if t != "alpha" and not t.startswith(("C(", "Intercept"))]
    return pd.DataFrame(linhas)


def suavizar_urgente(urgentes, casos):
    """Proporção urgente por município puxada para a estadual (beta-binomial com peso fixo do prior)."""
    p = urgentes.sum() / casos.sum()
    return (urgentes + PESO_PRIOR_URGENTE * p) / (casos + PESO_PRIOR_URGENTE)


def projetar(municipios, df, volume):
    """Ajusta em 2021 a 2025, projeta o ano de referência e reparte o volume regional da #31 pelos municípios."""
    historico = df[df["ano"].isin(ANOS)].sort_values(["cod_ibge", "ano"])
    modelo = ajustar(historico)
    ref = df[df["ano"].eq(ANO_REFERENCIA)].sort_values("cod_ibge").reset_index(drop=True)
    mu = _prever(modelo, ref, ANOS[-1]) * multiplicador_bayes(modelo, historico)
    ref = ref.assign(esperado=mu)
    ref["casos_projetados"] = ref["esperado"] / ref.groupby("regiao")["esperado"].transform("sum") * ref[
        "regiao"].map(volume.set_index("regiao")["casos_previstos"])
    soma = historico.groupby("cod_ibge")[["casos", "urgentes"]].sum().reindex(municipios["cod_ibge"])
    proporcao = suavizar_urgente(soma["urgentes"], soma["casos"]).to_numpy()
    projetada = pd.DataFrame({
        "cod_ibge": municipios["cod_ibge"], "municipio": municipios["municipio"], "regiao": municipios["regiao"],
        "casos_media_2021_2025": soma["casos"].to_numpy() / len(ANOS),
        "urgentes_media_2021_2025": soma["urgentes"].to_numpy() / len(ANOS),
        "proporcao_urgente": proporcao,
        "casos_projetados": ref.set_index("cod_ibge").loc[municipios["cod_ibge"], "casos_projetados"].to_numpy()})
    projetada["urgentes_projetados"] = projetada["casos_projetados"] * proporcao
    projetada["agendaveis_projetados"] = projetada["casos_projetados"] - projetada["urgentes_projetados"]
    return modelo, projetada
