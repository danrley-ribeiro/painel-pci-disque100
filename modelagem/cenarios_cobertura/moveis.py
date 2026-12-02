"""Unidades Móveis: paradas do circuito, unidade-base, capacidade e espera até a visita.

Uma parada é a sede de um município. Ela atende a demanda **agendável** dos municípios que estão além do limiar da
rede fixa, se a parada fica mais perto que a rede fixa; a urgente continua indo à rede fixa. Cada unidade sai de
uma PCI (base) e só vai a paradas a até duas horas dela, para ir e voltar no mesmo dia.
"""

from __future__ import annotations

import numpy as np

from .constantes import ATENDIMENTOS_DIA, DIAS_OPERACAO_MES, MINUTOS_BASE_MAXIMO

# Corte mínimo no vazio (minutos-caso por ano) para uma parada entrar no circuito.
GANHO_MINIMO = 1.0


def vazio(tempos, demanda, limiar):
    """Minutos-caso acima do limiar, sem o desempate pelo tempo médio (aceita uma coluna por candidato)."""
    d = demanda[:, None] if tempos.ndim == 2 else demanda
    return (d * np.maximum(tempos - limiar, 0)).sum(0)


def tempo_agendavel(fixo, municipios, paradas, limiar):
    """Tempo da demanda agendável: a parada mais próxima, só para quem está além do limiar na rede fixa."""
    if not len(paradas):
        return fixo.copy(), np.full(len(fixo), -1)
    ate_parada = municipios[:, paradas]
    melhor = ate_parada.min(1)
    usa = (fixo > limiar) & (melhor < fixo)
    return np.where(usa, melhor, fixo), np.where(usa, ate_parada.argmin(1), -1)


def escolher_paradas(fixo, municipios, agendavel, limiar, unidades, paradas_por_unidade, pci_sede):
    """Paradas escolhidas uma a uma pelo maior corte no vazio da demanda agendável, junto com a unidade que as atende.

    Cada Unidade Móvel tem uma base (a PCI mais próxima da sua primeira parada) e só aceita paradas a até
    `MINUTOS_BASE_MAXIMO` dela, com no máximo `paradas_por_unidade` paradas. A escolha para antes do teto quando
    nenhuma parada reduz mais o vazio. Devolve as paradas, a unidade de cada uma e a base de cada unidade.
    """
    paradas, unidade_parada, bases = [], [], []
    melhor = np.full(len(fixo), np.inf)
    alem = (fixo > limiar)[:, None]
    while len(paradas) < unidades * paradas_por_unidade:
        atual = float(vazio(tempo_agendavel(fixo, municipios, paradas, limiar)[0], agendavel, limiar))
        candidato = np.minimum(melhor[:, None], municipios)
        custos = vazio(np.where(alem & (candidato < fixo[:, None]), candidato, fixo[:, None]), agendavel, limiar)
        destino = np.full(municipios.shape[1], -1)
        for u, base in enumerate(bases):
            if unidade_parada.count(u) < paradas_por_unidade:
                destino[(pci_sede[:, base] <= MINUTOS_BASE_MAXIMO) & (destino < 0)] = u
        if len(bases) < unidades:
            destino[(destino < 0) & (pci_sede.min(1) <= MINUTOS_BASE_MAXIMO)] = len(bases)
        custos[destino < 0] = np.inf
        custos[paradas] = np.inf
        s = int(np.argmin(custos))
        # Parada que não tira minutos do vazio só aumentaria a espera nas outras: o circuito para aqui.
        if not np.isfinite(custos[s]) or custos[s] >= atual - GANHO_MINIMO:
            break
        if destino[s] == len(bases):
            bases.append(int(np.argmin(pci_sede[s])))
        paradas.append(s)
        unidade_parada.append(int(destino[s]))
        melhor = np.minimum(melhor, municipios[:, s])
    return paradas, unidade_parada, bases


def planejar(fixo, municipios, pci_sede, agendavel, limiar, unidades, paradas_por_unidade):
    """Paradas, unidade e base, dias de visita por parada, capacidade e espera até a visita.

    `pci_sede` é o tempo da sede de cada município até cada unidade da PCI.
    """
    paradas, unidade_parada, bases = escolher_paradas(fixo, municipios, agendavel, limiar, unidades,
                                                      paradas_por_unidade, pci_sede)
    tempos, atribuida = tempo_agendavel(fixo, municipios, paradas, limiar)
    demanda_parada = np.array([agendavel[atribuida == p].sum() for p in range(len(paradas))])
    capacidade_ano = DIAS_OPERACAO_MES * ATENDIMENTOS_DIA * 12
    planos, fracao = [], np.ones(len(paradas))
    for u, base in enumerate(bases):
        posicoes = [p for p, v in enumerate(unidade_parada) if v == u]
        demanda = demanda_parada[posicoes]
        excesso = demanda.sum() / capacidade_ano
        if excesso > 1:
            fracao[posicoes] = 1 / excesso
        for p, d, dem in zip(posicoes, _dias(demanda, DIAS_OPERACAO_MES), demanda):
            s = paradas[p]
            planos.append({"unidade_movel": u + 1, "parada": s, "posicao": p, "base": base,
                           "minutos_base": float(pci_sede[s, base]), "dias_mes": int(d),
                           "espera_media_dias": 30 / (2 * d), "agendaveis_ano": float(dem),
                           "utilizacao": float(min(excesso, 1.0))})
    # Sem capacidade para tudo, a parte não atendida volta para a rede fixa.
    atendida = (np.where(atribuida >= 0, fracao[np.maximum(atribuida, 0)], 0.0) if paradas
                else np.zeros(len(fixo)))
    return {"paradas": paradas, "tempos": tempos, "atribuida": atribuida, "fracao_atendida": atendida,
            "planos": planos, "capacidade_ano": capacidade_ano, "unidades_usadas": len(bases)}


def _dias(demanda, dias_mes):
    """Dias de visita por mês proporcionais à demanda, com pelo menos um dia por parada."""
    n = len(demanda)
    if n >= dias_mes:
        return np.ones(n, int)
    dias = np.ones(n, int)
    resto = dias_mes - n
    peso = demanda / demanda.sum() if demanda.sum() else np.full(n, 1 / n)
    extra = np.floor(peso * resto).astype(int)
    dias += extra
    for i in np.argsort(-(peso * resto - extra))[:resto - extra.sum()]:
        dias[i] += 1
    return dias
