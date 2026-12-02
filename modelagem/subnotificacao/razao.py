"""Razão SINAN / Disque 100 por município e público, suavizada por Bayes empírico, e a regra do indício.

A comparação usa a proporção p = SINAN / (SINAN + Disque 100), que equivale à razão R = SINAN / Disque 100
(R = p / (1 - p)) e não explode quando o Disque 100 tem zero. Em cada público:

1. Prior Beta(alfa, beta) estimado por máxima verossimilhança beta-binomial com todos os municípios.
2. Proporção suavizada = (SINAN + alfa) / (SINAN + Disque 100 + alfa + beta): o município pequeno fica perto
   da referência, o grande fica perto do próprio dado.
3. Referência = média do prior (o município típico do estado). Indício se a probabilidade a posteriori de a
   razão do município ser menor que referência / FATOR_INDICIO (ou maior que referência x FATOR_INDICIO) passa
   de PROB_INDICIO: a divergência precisa ser grande e não só provável.

O registro somado dos dois canais por habitante do público é suavizado do mesmo jeito (Poisson-gama) para
apontar onde os dois canais registram pouco ao mesmo tempo, o que a razão sozinha não mostra.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import optimize, special, stats

from .constantes import CREDIBILIDADE, FATOR_INDICIO, PROB_INDICIO


# Limites do log dos parâmetros do prior. Sem sobredispersão entre municípios, a verossimilhança cresce sem parar
# com alfa e beta; o teto (e^14 ~ 1,2 milhão de casos equivalentes) devolve um prior praticamente fixo na média.
LIMITES_LOG = [(-10.0, 14.0), (-10.0, 14.0)]


def _proporcao(razao):
    return razao / (1 + razao)


def ajustar_beta(sucessos, falhas):
    """Alfa e beta do prior por máxima verossimilhança da beta-binomial (municípios sem registro não informam)."""
    s, f = np.asarray(sucessos, float), np.asarray(falhas, float)
    usar = (s + f) > 0
    s, f = s[usar], f[usar]

    def nll(log_ab):
        a, b = np.exp(log_ab)
        return -np.sum(special.betaln(s + a, f + b) - special.betaln(a, b))

    media = s.sum() / (s.sum() + f.sum())
    res = optimize.minimize(nll, x0=np.log([media * 10, (1 - media) * 10]), method="L-BFGS-B", bounds=LIMITES_LOG)
    if not res.success:
        raise RuntimeError(f"Prior beta não convergiu: {res.message}")
    a, b = np.exp(res.x)
    return float(a), float(b)


def ajustar_gama(casos, exposicao):
    """Forma e taxa do prior gama da taxa por habitante, por máxima verossimilhança da binomial negativa marginal."""
    y, e = np.asarray(casos, float), np.asarray(exposicao, float)

    def nll(log_ab):
        a, b = np.exp(log_ab)
        return -np.sum(special.gammaln(y + a) - special.gammaln(a) + a * np.log(b / (b + e)) + y * np.log(e / (b + e)))

    taxa = y.sum() / e.sum()
    res = optimize.minimize(nll, x0=np.log([1.0, 1.0 / taxa]), method="L-BFGS-B",
                            bounds=[LIMITES_LOG[0], (np.log(1.0 / taxa) - 15, np.log(1.0 / taxa) + 15)])
    if not res.success:
        raise RuntimeError(f"Prior gama não convergiu: {res.message}")
    a, b = np.exp(res.x)
    return float(a), float(b)


def classificar(prob_abaixo, prob_acima):
    return np.where(prob_abaixo >= PROB_INDICIO, "Saúde abaixo do esperado",
                    np.where(prob_acima >= PROB_INDICIO, "Disque 100 abaixo do esperado", "sem indício"))


def calcular(agregado):
    """Uma linha por município e público (agregado de 2021 a 2025) -> razão, suavização e indício.

    `agregado` precisa de: publico, sinan, disque100, populacao_anos (soma da população do público nos anos).
    Devolve o DataFrame com as colunas novas e os parâmetros de cada público.
    """
    saida, parametros = [], {}
    cauda = (1 - CREDIBILIDADE) / 2
    for publico, df in agregado.groupby("publico", sort=False):
        df = df.copy()
        s, d = df["sinan"].to_numpy(float), df["disque100"].to_numpy(float)
        a, b = ajustar_beta(s, d)
        referencia = a / (a + b)
        post_a, post_b = s + a, d + b
        df["razao_bruta"] = np.where(d > 0, s / np.where(d > 0, d, 1), np.nan)
        df["proporcao_sinan_bruta"] = np.where(s + d > 0, s / np.where(s + d > 0, s + d, 1), np.nan)
        df["proporcao_sinan_suavizada"] = post_a / (post_a + post_b)
        df["proporcao_ic_inf"] = stats.beta.ppf(cauda, post_a, post_b)
        df["proporcao_ic_sup"] = stats.beta.ppf(1 - cauda, post_a, post_b)
        df["razao_suavizada"] = df["proporcao_sinan_suavizada"] / (1 - df["proporcao_sinan_suavizada"])
        df["proporcao_referencia"] = referencia
        df["razao_referencia"] = referencia / (1 - referencia)
        razao_ref = referencia / (1 - referencia)
        df["prob_saude_abaixo"] = stats.beta.cdf(_proporcao(razao_ref / FATOR_INDICIO), post_a, post_b)
        df["prob_saude_acima"] = stats.beta.sf(_proporcao(razao_ref * FATOR_INDICIO), post_a, post_b)
        df["indicio"] = classificar(df["prob_saude_abaixo"].to_numpy(), df["prob_saude_acima"].to_numpy())

        # Registro somado dos dois canais por 100 mil habitantes do público e ano.
        y, e = s + d, df["populacao_anos"].to_numpy(float)
        forma, taxa = ajustar_gama(y, e)
        taxa_ref = forma / taxa
        df["taxa_registro_100mil"] = y / e * 1e5
        df["taxa_registro_suavizada_100mil"] = (y + forma) / (e + taxa) * 1e5
        df["taxa_registro_referencia_100mil"] = taxa_ref * 1e5
        df["prob_registro_baixo"] = stats.gamma.cdf(taxa_ref / FATOR_INDICIO, forma + y, scale=1 / (taxa + e))
        df["registro_baixo_dois_canais"] = df["prob_registro_baixo"] >= PROB_INDICIO
        df["taxa_sinan_100mil"] = s / e * 1e5
        df["taxa_disque100_100mil"] = d / e * 1e5

        sem_dado = (s + d) == 0
        df.loc[sem_dado, "indicio"] = "sem indício"
        df["indicio_subnotificacao"] = df["indicio"].ne("sem indício") | df["registro_baixo_dois_canais"]
        parametros[publico] = {
            "prior_beta": {"alfa": a, "beta": b, "peso_equivalente_casos": a + b},
            "limites_indicio_razao": [razao_ref / FATOR_INDICIO, razao_ref * FATOR_INDICIO],
            "proporcao_referencia": referencia, "razao_referencia": referencia / (1 - referencia),
            "proporcao_estadual_agregada": float(s.sum() / (s.sum() + d.sum())),
            "razao_estadual_agregada": float(s.sum() / d.sum()),
            "prior_gama_registro": {"forma": forma, "taxa": taxa},
            "taxa_registro_referencia_100mil": taxa_ref * 1e5,
            "municipios_sem_registro": int(sem_dado.sum()),
            "municipios_por_indicio": df["indicio"].value_counts().to_dict(),
            "municipios_registro_baixo_dois_canais": int(df["registro_baixo_dois_canais"].sum()),
            "municipios_com_indicio": int(df["indicio_subnotificacao"].sum()),
        }
        saida.append(df)
    return pd.concat(saida, ignore_index=True), parametros
