"""Métricas de cada cenário, escolha do cenário recomendado e classe recomendada por município (regra)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .constantes import LIMIAR_REFORCO_MIN, QUANTIL_CARGA_REFORCO

# Meta para a recomendação: tirar do vazio ao menos metade dos casos de hoje.
META_REDUCAO = 0.5
CLASSES = ("Atendido pela rede fixa", "Reforço de capacidade", "Unidade Móvel", "Núcleo novo", "Vazio residual")


def tempo_efetivo(fixo, agendavel_tempo, fracao, urgente, agendavel):
    """Tempo médio por caso de cada município: a urgente vai à rede fixa; a agendável, à parada quando atendida."""
    total = urgente + agendavel
    minutos = urgente * fixo + agendavel * ((1 - fracao) * fixo + fracao * agendavel_tempo)
    return np.divide(minutos, total, out=fixo.astype(float).copy(), where=total > 0)


def avaliar(*, fixo, atribuicao, agendavel_tempo, fracao, urgente, agendavel, alvo, limiar, atual, beta_minuto):
    """Métricas de um cenário. `atual` é o tempo efetivo de hoje (para a demanda latente)."""
    total = urgente + agendavel
    fora_agendavel = agendavel * ((1 - fracao) * (fixo > limiar) + fracao * (agendavel_tempo > limiar))
    fora_urgente = urgente * (fixo > limiar)
    efetivo = tempo_efetivo(fixo, agendavel_tempo, fracao, urgente, agendavel)
    sem_atendimento = (fixo > limiar) & ((fracao == 0) | (agendavel_tempo > limiar))
    carga = pd.Series(urgente + agendavel * (1 - fracao)).groupby(atribuicao).sum()
    return {
        "casos_ano": float(total.sum()),
        "casos_fora_ano": float(fora_urgente.sum() + fora_agendavel.sum()),
        "urgentes_fora_ano": float(fora_urgente.sum()),
        "agendaveis_fora_ano": float(fora_agendavel.sum()),
        "pct_casos_fora": float((fora_urgente.sum() + fora_agendavel.sum()) / total.sum() * 100),
        "minutos_medio_caso": float((total * efetivo).sum() / total.sum()),
        "minutos_caso_acima_limiar": float((total * np.maximum(efetivo - limiar, 0)).sum()),
        "municipios_fora_rede_fixa": int((fixo > limiar).sum()),
        "municipios_sem_atendimento": int(sem_atendimento.sum()),
        "populacao_alvo_fora_rede_fixa": float(alvo[fixo > limiar].sum()),
        "populacao_alvo_sem_atendimento": float(alvo[sem_atendimento].sum()),
        "carga_maxima_unidade_fixa": float(carga.max()),
        "carga_mediana_unidade_fixa": float(carga.median()),
        # Associação estimada na regressão (não é efeito causal): casos a mais se o acesso melhorar.
        "casos_latentes_ano": float((total * (np.exp(beta_minuto * (efetivo - atual)) - 1)).sum()),
    }


def custo(nucleos, moveis, custo_nucleo, custo_movel):
    return nucleos * custo_nucleo + moveis * custo_movel


def escolher(resumo, custo_nucleo, custo_movel):
    """Cenário recomendado: o de mais casos tirados do vazio por real entre os que atingem a meta de redução.

    A realocação fica de fora (é só a referência); sem cenário na meta, vale o de maior redução.
    """
    base = resumo[resumo["tipo"].eq("atual")].iloc[0]
    df = resumo[resumo["tipo"].isin(["nucleos", "moveis", "combinado"])].copy()
    df["custo_anual_mi"] = custo(df["nucleos_novos"], df["unidades_moveis"], custo_nucleo, custo_movel)
    df["casos_retirados_ano"] = base["casos_fora_ano"] - df["casos_fora_ano"]
    df["casos_retirados_por_mi"] = df["casos_retirados_ano"] / df["custo_anual_mi"]
    df["atinge_meta"] = df["casos_retirados_ano"] >= META_REDUCAO * base["casos_fora_ano"]
    na_meta = df[df["atinge_meta"]]
    escolhido = na_meta.loc[na_meta["casos_retirados_por_mi"].idxmax()] if len(na_meta) else df.loc[
        df["casos_retirados_ano"].idxmax()]
    return escolhido, df


def frase(escolhido, base, melhor_urgente, limiar):
    reducao = (base["casos_fora_ano"] - escolhido["casos_fora_ano"]) / base["casos_fora_ano"] * 100
    texto = (f"{escolhido['cenario']} é o cenário recomendado: tira {reducao:.0f}% dos casos do vazio de "
             f"{limiar} min (de {base['casos_fora_ano']:.0f} para {escolhido['casos_fora_ano']:.0f} por ano), ")
    texto += ("com o maior número de casos retirados por real entre os cenários que tiram ao menos "
              f"{META_REDUCAO:.0%} do vazio." if escolhido["atinge_meta"] else
              f"a maior redução entre os cenários; nenhum chega a tirar {META_REDUCAO:.0%} do vazio.")
    if escolhido["urgentes_fora_ano"] > 0 and melhor_urgente is not None:
        texto += (f" Os {escolhido['urgentes_fora_ano']:.0f} casos urgentes por ano que continuam longe só caem com "
                  f"posto fixo: {melhor_urgente['cenario'].lower()} os reduz a "
                  f"{melhor_urgente['urgentes_fora_ano']:.0f}.")
    return texto


def classificar(*, atual, fixo, agendavel_tempo, fracao, carga_unidade, atribuicao_atual, limiar):
    """Classe recomendada por município, a partir do cenário recomendado (regra, não classificador treinado)."""
    corte = np.quantile(carga_unidade, QUANTIL_CARGA_REFORCO)
    carga_alta = carga_unidade[atribuicao_atual] >= corte
    classes = np.full(len(atual), CLASSES[0], dtype=object)
    classes[(atual <= LIMIAR_REFORCO_MIN) & carga_alta] = CLASSES[1]
    longe = atual > limiar
    classes[longe & (fracao > 0) & (agendavel_tempo <= limiar)] = CLASSES[2]
    classes[longe & (fixo <= limiar)] = CLASSES[3]
    classes[longe & (fixo > limiar) & ~((fracao > 0) & (agendavel_tempo <= limiar))] = CLASSES[4]
    return classes
