"""Grafo da malha viária e distância rodoviária (menor caminho).

Monta um grafo não direcionado a partir dos trechos de rodovia do OSM: cada
vértice do traçado é um nó e cada par consecutivo é uma aresta com o
comprimento geodésico. Trechos que se cruzam compartilham o vértice (é assim
que o OSM representa um entroncamento), então a conectividade sai direto das
coordenadas.

Limitações, que valem para qualquer uso do resultado:
- a rede tem só as classes de `config/fontes/geo.toml` (até `secondary`).
  O trecho entre o ponto (sede, unidade) e a rede é somado em linha reta e
  registrado à parte como `acesso_km`;
- sentido único é ignorado (distância, não rota de navegação);
- é distância, não tempo: nada de velocidade, relevo ou trânsito.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import polars as pl
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

from pipeline.nucleo.geo import haversine_km

ESCALA = 1e6          # arredonda coordenadas a ~0,1 m para identificar vértices iguais


def projetar(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Coordenadas aproximadamente métricas (lon encolhida pelo cosseno da latitude de SC),
    para a busca do vizinho mais próximo na árvore espacial."""
    return np.column_stack([np.asarray(lon) * np.cos(np.radians(-27.5)), np.asarray(lat)])


@dataclass
class Rede:
    lat: np.ndarray            # coordenadas dos nós
    lon: np.ndarray
    grafo: "coo_matrix"        # matriz de adjacência (km), formato CSR
    componente: np.ndarray     # rótulo do componente conexo de cada nó
    principal: int             # rótulo do maior componente
    arvore: cKDTree            # índice espacial dos nós do maior componente
    nos_principais: np.ndarray
    km_total: float

    @property
    def n_nos(self) -> int:
        return len(self.lat)

    def encaixar(self, lat: np.ndarray, lon: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Nó mais próximo no maior componente e distância de acesso em linha reta (km)."""
        _, idx = self.arvore.query(projetar(lat, lon))
        nos = self.nos_principais[idx]
        return nos, haversine_km(lat, lon, self.lat[nos], self.lon[nos])

    def resumo(self) -> Dict[str, float]:
        tamanhos = np.bincount(self.componente)
        return {
            "nos": int(self.n_nos),
            "arestas": int(self.grafo.nnz // 2),
            "km_total": round(self.km_total, 1),
            "componentes": int(len(tamanhos)),
            "nos_no_maior_componente": int(tamanhos[self.principal]),
            "fracao_no_maior_componente": round(float(tamanhos[self.principal] / self.n_nos), 4),
        }


def construir(rodovias: pl.DataFrame) -> Rede:
    geoms = shapely.from_wkt(rodovias["geom_wkt"].to_numpy())
    coords, indice_linha = shapely.get_coordinates(geoms, return_index=True)
    chaves = np.round(coords * ESCALA).astype(np.int64)
    unicas, inverso = np.unique(chaves, axis=0, return_inverse=True)
    inverso = inverso.ravel()

    # arestas: pontos consecutivos do mesmo trecho
    mesmo = indice_linha[1:] == indice_linha[:-1]
    a, b = inverso[:-1][mesmo], inverso[1:][mesmo]
    km = haversine_km(coords[:-1, 1][mesmo], coords[:-1, 0][mesmo], coords[1:, 1][mesmo], coords[1:, 0][mesmo])
    valida = a != b
    a, b, km = a[valida], b[valida], km[valida]

    n = len(unicas)
    # não direcionado; entre arestas repetidas fica a menor (csr soma duplicatas, então deduplica antes)
    pares = np.column_stack([np.minimum(a, b), np.maximum(a, b)])
    ordem = np.lexsort((km, pares[:, 1], pares[:, 0]))
    pares, km = pares[ordem], km[ordem]
    primeira = np.ones(len(pares), dtype=bool)
    primeira[1:] = np.any(pares[1:] != pares[:-1], axis=1)
    pares, km = pares[primeira], km[primeira]
    linhas = np.concatenate([pares[:, 0], pares[:, 1]])
    colunas = np.concatenate([pares[:, 1], pares[:, 0]])
    grafo = coo_matrix((np.concatenate([km, km]), (linhas, colunas)), shape=(n, n)).tocsr()

    _, rotulos = connected_components(grafo, directed=False)
    principal = int(np.argmax(np.bincount(rotulos)))
    lon, lat = unicas[:, 0] / ESCALA, unicas[:, 1] / ESCALA
    nos_principais = np.flatnonzero(rotulos == principal)
    arvore = cKDTree(projetar(lat[nos_principais], lon[nos_principais]))
    rede = Rede(lat=lat, lon=lon, grafo=grafo, componente=rotulos, principal=principal, arvore=arvore,
                nos_principais=nos_principais, km_total=float(km.sum()))
    return rede


def distancias_ao_mais_proximo(
    rede: Rede,
    destinos_lat: np.ndarray, destinos_lon: np.ndarray,
    origens_lat: np.ndarray, origens_lon: np.ndarray,
) -> Dict[str, np.ndarray]:
    """Para cada origem, o destino mais próximo pela rede e a distância total.

    distância total = acesso da origem + caminho na rede + acesso do destino.
    Um nó virtual ligado a todos os destinos (com peso = acesso de cada um)
    transforma o problema em um único Dijkstra.
    """
    nos_dest, acesso_dest = rede.encaixar(destinos_lat, destinos_lon)
    nos_orig, acesso_orig = rede.encaixar(origens_lat, origens_lon)

    n = rede.n_nos
    virtual = n
    g = rede.grafo.tocoo()
    linhas = np.concatenate([g.row, np.full(len(nos_dest), virtual), nos_dest])
    colunas = np.concatenate([g.col, nos_dest, np.full(len(nos_dest), virtual)])
    # peso mínimo positivo: aresta de peso 0 some na matriz esparsa
    pesos = np.concatenate([g.data, np.maximum(acesso_dest, 1e-9), np.maximum(acesso_dest, 1e-9)])
    aumentado = coo_matrix((pesos, (linhas, colunas)), shape=(n + 1, n + 1)).tocsr()
    dist, pred = dijkstra(aumentado, directed=False, indices=virtual, return_predecessors=True)

    destino_de_no = {int(no): i for i, no in enumerate(nos_dest)}
    escolhido = np.full(len(nos_orig), -1)
    for k, no in enumerate(nos_orig):
        atual = int(no)
        # sobe a árvore de caminhos mínimos até o nó virtual; o nó anterior é o destino
        while True:
            anterior = int(pred[atual])
            if anterior < 0:
                break
            if anterior == virtual:
                escolhido[k] = destino_de_no.get(atual, -1)
                break
            atual = anterior
    return {
        "indice_destino": escolhido,
        "distancia_km": acesso_orig + dist[nos_orig],
        "acesso_origem_km": acesso_orig,
        "acesso_destino_km": np.where(escolhido >= 0, acesso_dest[np.maximum(escolhido, 0)], np.nan),
        "rede_km": dist[nos_orig] - np.where(escolhido >= 0, acesso_dest[np.maximum(escolhido, 0)], 0.0),
    }


def distancias_de_um_ponto(rede: Rede, lat: float, lon: float,
                           origens_lat: np.ndarray, origens_lon: np.ndarray) -> np.ndarray:
    """Distância rodoviária de cada origem até um ponto fixo (ex.: a capital)."""
    no, acesso = rede.encaixar(np.array([lat]), np.array([lon]))
    dist = dijkstra(rede.grafo, directed=False, indices=int(no[0]))
    nos_orig, acesso_orig = rede.encaixar(origens_lat, origens_lon)
    return acesso_orig + dist[nos_orig] + float(acesso[0])


def caminho(rede: Rede, origem: Tuple[float, float], destino: Tuple[float, float]) -> Optional[List[List[float]]]:
    """Traçado [lat, lon] do menor caminho entre dois pontos (para mapas nos notebooks)."""
    (no_o,), _ = rede.encaixar(np.array([origem[0]]), np.array([origem[1]]))
    (no_d,), _ = rede.encaixar(np.array([destino[0]]), np.array([destino[1]]))
    dist, pred = dijkstra(rede.grafo, directed=False, indices=int(no_o), return_predecessors=True)
    if not np.isfinite(dist[no_d]):
        return None
    seq, atual = [], int(no_d)
    while atual >= 0:
        seq.append([float(rede.lat[atual]), float(rede.lon[atual])])
        atual = int(pred[atual])
    return seq[::-1]
