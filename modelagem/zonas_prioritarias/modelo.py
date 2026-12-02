"""Taxa suavizada, projeção dos centroides e K-Means espacial ponderado pela taxa."""

from __future__ import annotations

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_samples

from .constantes import N_INIT, SEMENTE

KM_POR_GRAU_LAT = 110.57
KM_POR_GRAU_LON_EQUADOR = 111.32


def projetar_km(lat, lon, lat0=None, lon0=None):
    """Equirretangular em km em torno do centro do estado; erro desprezível na extensão de SC."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    lat0 = lat.mean() if lat0 is None else lat0
    lon0 = lon.mean() if lon0 is None else lon0
    x = (lon - lon0) * KM_POR_GRAU_LON_EQUADOR * np.cos(np.deg2rad(lat0))
    y = (lat - lat0) * KM_POR_GRAU_LAT
    return np.column_stack([x, y]), (lat0, lon0)


def desprojetar(xy, lat0, lon0):
    lat = xy[:, 1] / KM_POR_GRAU_LAT + lat0
    lon = xy[:, 0] / (KM_POR_GRAU_LON_EQUADOR * np.cos(np.deg2rad(lat0))) + lon0
    return lat, lon


def taxa_suavizada(casos, exposicao):
    """Bayes empírico global (Marshall, 1991): puxa a taxa de municípios pequenos para a média estadual.

    `exposicao` é população-alvo x anos. Devolve casos por 100 mil por ano.
    """
    casos, exposicao = np.asarray(casos, float), np.asarray(exposicao, float)
    media = casos.sum() / exposicao.sum()
    bruta = casos / exposicao
    variancia = np.sum(exposicao * (bruta - media) ** 2) / exposicao.sum()
    a = max(variancia - media / exposicao.mean(), 0.0)
    peso = a / (a + media / exposicao)
    return (peso * bruta + (1 - peso) * media) * 1e5


def agrupar(xy, pesos, k):
    modelo = KMeans(n_clusters=k, n_init=N_INIT, random_state=SEMENTE).fit(xy, sample_weight=pesos)
    return modelo.labels_, modelo.cluster_centers_


def silhouette(xy, rotulos, pesos):
    """Silhouette por município, média simples e média ponderada pelo mesmo peso do agrupamento."""
    amostras = silhouette_samples(xy, rotulos)
    return amostras, float(amostras.mean()), float(np.average(amostras, weights=pesos))
