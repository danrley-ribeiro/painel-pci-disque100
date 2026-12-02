"""Coesão (silhouette) e estabilidade (ARI) entre anos e na reamostragem; escolha de K."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score

from .constantes import ARI_MINIMO, N_BOOTSTRAP, SEMENTE
from .modelo import agrupar, silhouette


def ari_bootstrap(xy, pesos, k, referencia, n=N_BOOTSTRAP):
    """Reamostra municípios com reposição, reajusta e classifica todos; ARI médio contra a referência."""
    rng = np.random.default_rng(SEMENTE)
    valores = []
    for _ in range(n):
        i = rng.choice(len(xy), len(xy))
        modelo = KMeans(n_clusters=k, n_init=5, random_state=SEMENTE).fit(xy[i], sample_weight=pesos[i])
        valores.append(adjusted_rand_score(referencia, modelo.predict(xy)))
    return float(np.mean(valores))


def avaliar_k(xy, pesos, pesos_ano, ks):
    """Para cada K: silhouette do período e ARI das zonas de cada ano contra as do período."""
    linhas, rotulos_ano = [], {}
    anos = sorted(pesos_ano)
    for k in ks:
        base, _ = agrupar(xy, pesos, k)
        _, sil, sil_p = silhouette(xy, base, pesos)
        por_ano = {a: agrupar(xy, pesos_ano[a], k)[0] for a in anos}
        ari = [adjusted_rand_score(base, por_ano[a]) for a in anos]
        consecutivos = [adjusted_rand_score(por_ano[a], por_ano[b]) for a, b in zip(anos, anos[1:])]
        linhas.append({"k": k, "silhouette": sil, "silhouette_ponderada": sil_p,
                       "ari_min_anos": float(min(ari)), "ari_medio_anos": float(np.mean(ari)),
                       "ari_anos_consecutivos": float(np.mean(consecutivos)),
                       "ari_bootstrap": ari_bootstrap(xy, pesos, k, base)})
        rotulos_ano[k] = por_ano
    tabela = pd.DataFrame(linhas)
    tabela["estavel"] = tabela["ari_min_anos"].ge(ARI_MINIMO) & tabela["ari_bootstrap"].ge(ARI_MINIMO)
    return tabela, rotulos_ano


def escolher_k(tabela):
    """Maior K estável (zonas mais finas que ainda se repetem); sem K estável, a maior silhouette."""
    estaveis = tabela[tabela["estavel"]]
    if estaveis.empty:
        return int(tabela.loc[tabela["silhouette"].idxmax(), "k"]), "maior silhouette (nenhum K estável)"
    return int(estaveis["k"].max()), f"maior K com ARI mínimo entre anos e ARI de bootstrap >= {ARI_MINIMO}"
