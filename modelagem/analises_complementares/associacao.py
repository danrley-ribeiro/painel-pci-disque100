"""Regras de associação (Apriori, Agrawal e Srikant, 1994) entre o perfil das denúncias periciais.

Cada denúncia é uma transação; os itens são o público (criança ou adolescente, pessoa idosa), a relação com o
suspeito, o local, o gênero da vítima, as violações relatadas e denúncia emergencial. As medidas
são suporte (fração das denúncias com o conjunto), confiança (P(consequente | antecedente)) e lift (confiança /
suporte do consequente; 1 = independência).
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

from .constantes import CONFIANCA_MINIMA, LIFT_MINIMO, SUPORTE_MINIMO, TAMANHO_MAXIMO


def matriz(longo):
    """Denúncias x itens (booleano), só com os itens que passam do suporte mínimo."""
    tabela = pd.crosstab(longo["id_denuncia"], longo["item"]).gt(0)
    return tabela.loc[:, tabela.mean() >= SUPORTE_MINIMO]


def frequentes(X):
    """Conjuntos frequentes até `TAMANHO_MAXIMO`, por níveis (só estende conjuntos já frequentes)."""
    itens = list(X.columns)
    valores = X.to_numpy()
    suporte = {(i,): float(valores[:, k].mean()) for k, i in enumerate(itens)}
    nivel = [c for c in suporte]
    posicao = {i: k for k, i in enumerate(itens)}
    for tamanho in range(2, TAMANHO_MAXIMO + 1):
        candidatos = set()
        for a, b in combinations(nivel, 2):
            uniao = tuple(sorted(set(a) | set(b)))
            if len(uniao) == tamanho and all(tuple(s) in suporte for s in combinations(uniao, tamanho - 1)):
                candidatos.add(uniao)
        nivel = []
        for c in sorted(candidatos):
            s = float(valores[:, [posicao[i] for i in c]].all(axis=1).mean())
            if s >= SUPORTE_MINIMO:
                suporte[c] = s
                nivel.append(c)
        if not nivel:
            break
    return suporte


def regras(suporte):
    """Regras A -> B com confiança e lift mínimos; o consequente tem um item (leitura mais direta)."""
    linhas = []
    for conjunto, s in suporte.items():
        if len(conjunto) < 2:
            continue
        for consequente in conjunto:
            antecedente = tuple(i for i in conjunto if i != consequente)
            confianca = s / suporte[antecedente]
            lift = confianca / suporte[(consequente,)]
            if confianca >= CONFIANCA_MINIMA and lift >= LIFT_MINIMO:
                linhas.append({"antecedente": " + ".join(antecedente), "consequente": consequente,
                               "itens": len(conjunto), "suporte": s, "confianca": confianca, "lift": lift,
                               "suporte_antecedente": suporte[antecedente],
                               "suporte_consequente": suporte[(consequente,)]})
    df = pd.DataFrame(linhas)
    if df.empty:
        return df
    return df.sort_values(["lift", "suporte"], ascending=False).reset_index(drop=True)


def analisar(longo, denuncias):
    X = matriz(longo)
    if len(X) != denuncias:
        # toda denúncia pericial tem o item de público; se faltar alguma, o suporte sairia inflado
        raise ValueError(f"{len(X)} transações para {denuncias} denúncias periciais")
    suporte = frequentes(X)
    df = regras(suporte)
    itens = pd.DataFrame({"item": X.columns, "suporte": X.mean().to_numpy(), "denuncias": X.sum().to_numpy()})
    resumo = {"transacoes": int(len(X)), "denuncias_periciais": int(denuncias), "itens_frequentes": int(X.shape[1]),
              "conjuntos_frequentes": len(suporte), "regras": int(len(df)),
              "regras_com_publico_no_antecedente": int(df["antecedente"].str.contains("público=").sum()) if len(df) else 0,
              "lift_maximo": float(df["lift"].max()) if len(df) else None}
    return df, itens.sort_values("suporte", ascending=False).reset_index(drop=True), resumo


def conferir(longo, antecedente, consequente):
    """Suporte e confiança de uma regra contados direto nas transações (para auditoria)."""
    por = longo.groupby("id_denuncia")["item"].apply(set)
    a = por.apply(lambda s: set(antecedente) <= s)
    ab = por.apply(lambda s: set(antecedente) | {consequente} <= s)
    return float(ab.mean()), float(ab.sum() / a.sum()) if a.sum() else np.nan
