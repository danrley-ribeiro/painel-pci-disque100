"""Perfil das zonas e classificação por prioridade: taxa de casos cruzada com o tempo de estrada."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .constantes import LIMITE_MINUTOS

QUADRANTES = {
    (True, True): ("Alta", "Taxa acima da estadual e acesso à PCI pior que a média"),
    (True, False): ("Média", "Taxa acima da estadual, acesso à PCI melhor que a média"),
    (False, True): ("Média", "Taxa abaixo da estadual, acesso à PCI pior que a média"),
    (False, False): ("Baixa", "Taxa abaixo da estadual e acesso à PCI melhor que a média"),
}


def referencias(municipal, casos, anos):
    """Taxa estadual (por 100 mil/ano) e tempo médio por caso do estado, no mesmo período."""
    casos = np.asarray(casos, float)
    taxa = casos.sum() / (municipal["populacao_alvo"].sum() * anos) * 1e5
    minutos = np.average(municipal["minutos"], weights=casos) if casos.sum() else float(municipal["minutos"].mean())
    return float(taxa), float(minutos)


def perfil(municipal, rotulos, casos, anos):
    """Agrega por zona. O tempo é ponderado pelos casos: é o deslocamento médio da demanda até a PCI."""
    df = municipal.assign(zona_rotulo=rotulos, _casos=np.asarray(casos, float))
    df["_casos_min"] = df["_casos"] * df["minutos"]
    df["_casos_km"] = df["_casos"] * df["km_estrada"]
    df["_acima"] = df["minutos"].gt(LIMITE_MINUTOS)
    df["_casos_acima"] = df["_casos"].where(df["_acima"], 0.0)
    grupos = df.groupby("zona_rotulo", sort=True)
    zonas = grupos.agg(
        municipios=("cod_ibge", "size"), populacao_2022=("populacao_2022", "sum"),
        populacao_alvo=("populacao_alvo", "sum"), casos=("_casos", "sum"), _casos_min=("_casos_min", "sum"),
        _casos_km=("_casos_km", "sum"), _casos_acima=("_casos_acima", "sum"),
        municipios_acima_60min=("_acima", "sum"))
    zonas["taxa_100mil"] = zonas["casos"] / (zonas["populacao_alvo"] * anos) * 1e5
    sem_casos = zonas["casos"].eq(0)
    zonas["minutos_medio_por_caso"] = (zonas["_casos_min"] / zonas["casos"].where(~sem_casos)).fillna(
        grupos["minutos"].mean())
    zonas["km_medio_por_caso"] = (zonas["_casos_km"] / zonas["casos"].where(~sem_casos)).fillna(
        grupos["km_estrada"].mean())
    zonas["pct_casos_acima_60min"] = (zonas["_casos_acima"] / zonas["casos"].where(~sem_casos) * 100).fillna(0.0)
    # Polo: o município com mais casos; dá nome à zona e serve de referência para a rota.
    zonas["polo"] = df.sort_values(["_casos", "populacao_2022"], ascending=False).groupby("zona_rotulo")["municipio"].first()
    zonas["regioes"] = grupos["regiao"].agg(lambda s: ", ".join(s.value_counts().index))
    return zonas.drop(columns=["_casos_min", "_casos_km", "_casos_acima"]).reset_index()


def classificar(zonas, taxa_estadual, minutos_estadual):
    """Matriz 2x2: taxa acima da estadual e tempo por caso acima da média estadual dão prioridade Alta."""
    zonas = zonas.copy()
    zonas["razao_taxa_estadual"] = zonas["taxa_100mil"] / taxa_estadual
    zonas["razao_tempo_estadual"] = zonas["minutos_medio_por_caso"] / minutos_estadual
    chaves = list(zip(zonas["razao_taxa_estadual"].gt(1), zonas["razao_tempo_estadual"].gt(1)))
    zonas["prioridade"] = [QUADRANTES[c][0] for c in chaves]
    zonas["quadrante"] = [QUADRANTES[c][1] for c in chaves]
    # Ordena dentro da classe; não substitui a regra da matriz.
    zonas["indice_prioridade"] = zonas["razao_taxa_estadual"] * zonas["razao_tempo_estadual"]
    return zonas


def ordenar(zonas):
    ordem = pd.Categorical(zonas["prioridade"], categories=["Alta", "Média", "Baixa"], ordered=True)
    return zonas.assign(_ordem=ordem).sort_values(["_ordem", "indice_prioridade"], ascending=[True, False]).drop(
        columns="_ordem").reset_index(drop=True)
