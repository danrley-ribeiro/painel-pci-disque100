"""Cruzamento dos municípios com indício de subnotificação com as zonas prioritárias da #32."""

from __future__ import annotations

import pandas as pd
from scipy.stats import fisher_exact

from .constantes import PUBLICOS


CHAVES = ["publico", "prioridade_zona", "indicio", "registro_baixo_dois_canais", "indicio_subnotificacao"]


def tabela(municipios):
    """Contagem de municípios por público, prioridade da zona e as três marcas do indício.

    `indicio` é o sentido da razão; `registro_baixo_dois_canais` é a marca de registro baixo nos dois canais, que
    pode existir com `indicio = 'sem indício'`; `indicio_subnotificacao` é a classificação final (qualquer das duas).
    Agrupar só por `indicio` esconderia os municípios marcados apenas pelo registro baixo.
    """
    t = (municipios.groupby(CHAVES, as_index=False)
         .agg(municipios=("cod_ibge", "size"), sinan=("sinan", "sum"), disque100=("disque100", "sum"))
         .sort_values(CHAVES, ignore_index=True))
    if t["municipios"].sum() != len(municipios):
        raise ValueError("Cruzamento com as zonas perdeu municípios no agrupamento")
    return t


def testes(municipios):
    """Fisher 2x2 por público: zona de prioridade Alta x indício (qualquer sentido) e x cada sentido."""
    saida = {}
    for publico in PUBLICOS:
        df = municipios[municipios["publico"].eq(publico)]
        alta = df["prioridade_zona"].eq("Alta")
        resultado = {}
        for nome, marca in (("qualquer_indicio", df["indicio_subnotificacao"]),
                            ("saude_abaixo", df["indicio"].eq("Saúde abaixo do esperado")),
                            ("disque100_abaixo", df["indicio"].eq("Disque 100 abaixo do esperado")),
                            ("registro_baixo_dois_canais", df["registro_baixo_dois_canais"])):
            t = pd.crosstab(alta, marca).reindex(index=[True, False], columns=[True, False], fill_value=0)
            razao, p = fisher_exact(t.to_numpy())
            resultado[nome] = {
                "zona_alta_com_indicio": int(t.loc[True, True]), "zona_alta_sem_indicio": int(t.loc[True, False]),
                "outras_com_indicio": int(t.loc[False, True]), "outras_sem_indicio": int(t.loc[False, False]),
                "odds_ratio": float(razao) if pd.notna(razao) and razao != float("inf") else None, "p_fisher": float(p)}
        foco = df[df["indicio_subnotificacao"] & alta].sort_values("prob_saude_abaixo", ascending=False)
        resultado["municipios_zona_alta_com_indicio"] = [
            {"municipio": r.municipio, "zona_nome": r.zona_nome, "indicio": r.indicio,
             "registro_baixo_dois_canais": bool(r.registro_baixo_dois_canais)} for r in foco.itertuples()]
        saida[publico] = resultado
    return saida
