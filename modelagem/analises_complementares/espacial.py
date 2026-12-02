"""Autocorrelação espacial da taxa municipal: Moran global e LISA (Anselin, 1995), por permutação.

A taxa é a de casos por 100 mil da população-alvo por ano, suavizada por Bayes empírico (a mesma função da
#32), para que municípios pequenos não dominem por oscilação. Vizinhos: contiguidade rainha (fronteira ou
vértice em comum) da malha do IBGE, com pesos padronizados por linha.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from shapely.geometry import shape
from shapely.strtree import STRtree

from ..zonas_prioritarias.constantes import ANOS
from ..zonas_prioritarias.modelo import taxa_suavizada
from .constantes import ALFA, PERMUTACOES, SEMENTE

CASOS = {"total": ("casos_periodo", "populacao_alvo"),
         "criancas": ("casos_criancas_adolescentes", "populacao_criancas_adolescentes"),
         "idosos": ("casos_idosos", "populacao_idosos")}


def vizinhanca(malha, codigos):
    """Lista de vizinhos (índices em `codigos`) por contiguidade rainha; ilhas ficam sem vizinho."""
    geometrias = {f["properties"]["codarea"]: shape(f["geometry"]).buffer(0) for f in malha["features"]}
    faltam = set(codigos) - set(geometrias)
    if faltam:
        raise ValueError(f"Municípios sem geometria na malha: {sorted(faltam)[:5]}")
    formas = [geometrias[c] for c in codigos]
    arvore = STRtree(formas)
    vizinhos = []
    for i, g in enumerate(formas):
        candidatos = arvore.query(g, predicate="intersects")
        vizinhos.append(sorted(int(j) for j in candidatos if j != i))
    return vizinhos


def _defasagem(z, vizinhos):
    return np.array([z[v].mean() if v else 0.0 for v in vizinhos])


def moran_global(z, vizinhos, rng):
    """I de Moran com pesos por linha e pseudo-p unilateral (autocorrelação positiva)."""
    n = len(z)
    s0 = sum(1 for v in vizinhos if v)
    i_obs = (n / s0) * float(z @ _defasagem(z, vizinhos)) / float(z @ z)
    perm = np.empty(PERMUTACOES)
    for k in range(PERMUTACOES):
        zp = rng.permutation(z)
        perm[k] = (n / s0) * float(zp @ _defasagem(zp, vizinhos)) / float(zp @ zp)
    p = (np.sum(perm >= i_obs) + 1) / (PERMUTACOES + 1)
    return {"moran_i": i_obs, "esperado": -1 / (n - 1), "p_valor": float(p),
            "z_permutacao": float((i_obs - perm.mean()) / perm.std(ddof=1))}


def lisa(z, vizinhos, rng):
    """I local e pseudo-p por permutação condicional (o valor do município fica fixo)."""
    n = len(z)
    lag = _defasagem(z, vizinhos)
    local = z * lag
    p = np.ones(n)
    for i, v in enumerate(vizinhos):
        if not v:
            continue
        outros = np.delete(z, i)
        amostras = np.array([rng.choice(outros, size=len(v), replace=False).mean() for _ in range(PERMUTACOES)])
        perm = z[i] * amostras
        maiores = int(np.sum(perm >= local[i]))     # pseudo-p dobrado, como no esda
        p[i] = (min(maiores, PERMUTACOES - maiores) + 1) / (PERMUTACOES + 1)
    return local, lag, p


def benjamini_hochberg(p, alfa=ALFA):
    """Significativo após o controle da taxa de falsas descobertas."""
    ordem = np.argsort(p)
    limite = alfa * np.arange(1, len(p) + 1) / len(p)
    abaixo = np.nonzero(p[ordem] <= limite)[0]
    sig = np.zeros(len(p), bool)
    if len(abaixo):
        sig[ordem[:abaixo.max() + 1]] = True
    return sig


def analisar(municipios, malha):
    """Moran global e LISA da taxa suavizada para cada público; uma linha por município e público."""
    municipios = municipios.sort_values("cod_ibge").reset_index(drop=True)
    vizinhos = vizinhanca(malha, municipios["cod_ibge"].astype(str).tolist())
    anos = len(ANOS)
    tabelas, globais = [], {}
    for publico, (casos, populacao) in CASOS.items():
        rng = np.random.default_rng(SEMENTE)
        taxa = taxa_suavizada(municipios[casos], municipios[populacao] * anos)
        z = (taxa - taxa.mean()) / taxa.std(ddof=0)
        globais[publico] = moran_global(z, vizinhos, rng)
        local, lag, p = lisa(z, vizinhos, rng)
        sig = p < ALFA
        fdr = benjamini_hochberg(p)
        quadrante = np.select([(z > 0) & (lag > 0), (z < 0) & (lag < 0), (z > 0) & (lag < 0), (z < 0) & (lag > 0)],
                              ["Alto-Alto", "Baixo-Baixo", "Alto-Baixo", "Baixo-Alto"], "Sem vizinhos")
        tabelas.append(pd.DataFrame({
            "publico": publico, "cod_ibge": municipios["cod_ibge"].astype(str), "municipio": municipios["municipio"],
            "regiao": municipios["regiao"], "taxa_suavizada_100mil": taxa, "z": z, "defasagem_espacial": lag,
            "i_local": local, "p_valor": p, "significativo": sig, "significativo_fdr": fdr,
            "quadrante": quadrante, "classe_lisa": np.where(sig, quadrante, "Não significativo"),
            "vizinhos": [len(v) for v in vizinhos], "zona_nome": municipios["zona_nome"],
            "prioridade_zona": municipios["prioridade_zona"], "minutos": municipios["minutos"]}))
        globais[publico].update({"municipios_significativos": int(sig.sum()),
                                 "significativos_apos_fdr": int(fdr.sum()),
                                 "alto_alto": int(((quadrante == "Alto-Alto") & sig).sum()),
                                 "alto_alto_apos_fdr": int(((quadrante == "Alto-Alto") & fdr).sum())})
    return pd.concat(tabelas, ignore_index=True), globais, sum(1 for v in vizinhos if not v)
