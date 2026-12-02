"""Comparação reproduzível do K-Means com DBSCAN ponderado pela taxa e HDBSCAN, nas mesmas métricas."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from sklearn.cluster import DBSCAN, HDBSCAN
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.neighbors import NearestNeighbors

from .constantes import (ANOS, ARI_MINIMO, DBSCAN_EPS_KM, DBSCAN_MIN_SAMPLES, GRUPOS_MINIMOS,
                         HDBSCAN_MIN_CLUSTER_SIZE, HDBSCAN_MIN_SAMPLES)
from .modelo import agrupar


def _completar_ruido(xy, rotulos):
    """Atribui cada ponto de ruído (-1) ao grupo do município coberto mais próximo."""
    cobertos = rotulos >= 0
    if cobertos.all() or not cobertos.any():
        return rotulos
    vizinho = NearestNeighbors(n_neighbors=1).fit(xy[cobertos]).kneighbors(xy[~cobertos])[1][:, 0]
    completos = rotulos.copy()
    completos[~cobertos] = rotulos[cobertos][vizinho]
    return completos


def _hdbscan(xy, tamanho, minimo):
    """HDBSCAN com desempate pela distância em km, para não depender da ordem dos pontos nem da CPU.

    A distância de alcançabilidade mútua tem muitos empates (o núcleo de vários pontos é o mesmo), e o scikit-learn
    os resolve pela ordem do `argsort`, que muda entre máquinas. A matriz é montada aqui com o mesmo `min_samples`
    e entregue como pré-calculada com `min_samples=1` (núcleo zero), o que preserva o algoritmo.
    """
    distancias = cdist(xy, xy)
    nucleo = np.sort(distancias, axis=1)[:, minimo - 1]
    mutua = np.maximum(distancias, np.maximum.outer(nucleo, nucleo))
    np.fill_diagonal(mutua, 0.0)
    return HDBSCAN(min_cluster_size=tamanho, min_samples=1, metric="precomputed",
                   copy=True).fit(mutua + 1e-12 * distancias).labels_


def metricas(xy, rotulos, taxa, casos):
    """Cobertura, ruído, coesão e quanto a cobertura acompanha a taxa (quartis da taxa suavizada)."""
    cobertos = rotulos >= 0
    grupos = len(set(rotulos[cobertos]))
    quartil = pd.qcut(taxa, 4, labels=False)
    linha = {"grupos": grupos, "cobertura_municipios": float(cobertos.mean()),
             "cobertura_casos": float(casos[cobertos].sum() / casos.sum()),
             "ruido_municipios": int((~cobertos).sum()),
             "cobertura_quartil_taxa_alta": float(cobertos[quartil == 3].mean()),
             "cobertura_quartil_taxa_baixa": float(cobertos[quartil == 0].mean()),
             "silhouette_cobertos": np.nan, "silhouette_todos": np.nan}
    if 2 <= grupos < cobertos.sum():
        linha["silhouette_cobertos"] = float(silhouette_score(xy[cobertos], rotulos[cobertos]))
        linha["silhouette_todos"] = float(silhouette_score(xy, _completar_ruido(xy, rotulos)))
    return linha


def _estabilidade(base, por_ano, sem_peso):
    ari = [adjusted_rand_score(base, por_ano[a]) for a in ANOS]
    return {"ari_min_anos": float(min(ari)), "ari_medio_anos": float(np.mean(ari)),
            "ari_sem_peso": float(adjusted_rand_score(base, sem_peso))}


def comparar(xy, pesos, pesos_ano, taxa, casos, rotulos_kmeans_ano):
    """Uma linha por configuração, com as mesmas métricas nos três métodos.

    A silhouette cai quando o número de grupos sobe, então a comparação é feita entre configurações com o
    mesmo número de grupos: `melhor_por_grupos` marca a de maior `silhouette_todos` entre as elegíveis.
    """
    linhas = []
    for k, por_ano in rotulos_kmeans_ano.items():
        base, _ = agrupar(xy, pesos, k)
        linhas.append({"metodo": "K-Means ponderado", "parametros": f"k={k}", "k": k, "ponderado": True,
                       **metricas(xy, base, taxa, casos),
                       **_estabilidade(base, por_ano, agrupar(xy, np.ones(len(xy)), k)[0])})
    for eps in DBSCAN_EPS_KM:
        for minimo in DBSCAN_MIN_SAMPLES:
            def ajustar(p):
                return DBSCAN(eps=eps, min_samples=minimo).fit(xy, sample_weight=p).labels_
            rotulos = ajustar(pesos)
            linhas.append({"metodo": "DBSCAN ponderado", "parametros": f"eps={eps}km, min_samples={minimo}",
                           "eps_km": eps, "min_samples": minimo, "ponderado": True,
                           **metricas(xy, rotulos, taxa, casos),
                           **_estabilidade(rotulos, {a: ajustar(pesos_ano[a]) for a in ANOS}, ajustar(None))})
    for tamanho in HDBSCAN_MIN_CLUSTER_SIZE:
        # min_samples=None equivale a min_samples=min_cluster_size; dict.fromkeys evita a configuração repetida.
        for minimo in dict.fromkeys(m or tamanho for m in HDBSCAN_MIN_SAMPLES):
            rotulos = _hdbscan(xy, tamanho, minimo)
            # Sem peso por amostra, a taxa não entra: as zonas seriam as mesmas em todos os anos.
            linhas.append({"metodo": "HDBSCAN (sem peso)",
                           "parametros": f"min_cluster_size={tamanho}, min_samples={minimo}",
                           "min_cluster_size": tamanho, "min_samples": minimo, "ponderado": False,
                           **metricas(xy, rotulos, taxa, casos),
                           "ari_min_anos": np.nan, "ari_medio_anos": np.nan, "ari_sem_peso": np.nan})
    tabela = pd.DataFrame(linhas)
    estavel = tabela["ari_min_anos"].ge(ARI_MINIMO) | tabela["metodo"].str.startswith("HDBSCAN")
    tabela["elegivel"] = estavel & tabela["grupos"].ge(GRUPOS_MINIMOS) & tabela["silhouette_todos"].notna()
    tabela["melhor_por_grupos"] = False
    for _, df in tabela[tabela["elegivel"]].groupby(["metodo", "grupos"]):
        tabela.loc[df["silhouette_todos"].idxmax(), "melhor_por_grupos"] = True
    colunas = ["metodo", "parametros", "k", "eps_km", "min_samples", "min_cluster_size", "ponderado", "grupos",
               "cobertura_municipios", "cobertura_casos", "ruido_municipios", "silhouette_cobertos",
               "silhouette_todos", "ari_min_anos", "ari_medio_anos", "ari_sem_peso",
               "cobertura_quartil_taxa_alta", "cobertura_quartil_taxa_baixa", "elegivel", "melhor_por_grupos"]
    return tabela[colunas]
