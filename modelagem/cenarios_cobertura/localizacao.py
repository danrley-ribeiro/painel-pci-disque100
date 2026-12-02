"""Rede fixa: tempo até o ponto de atendimento mais próximo, núcleos novos e realocação (referência).

`pci` é a matriz município x unidade atual (osrm.matriz_tempo) e `municipios` a matriz município x sede de cada
município (osrm.matriz_municipios), onde ficaria um núcleo novo. O objetivo é o vazio pericial: a soma, ponderada
pela demanda, dos minutos acima do limiar. O tempo médio por caso só desempata. Minimizar o tempo médio (p-mediana)
levaria os núcleos para o litoral denso, onde quase todos já estão a menos de uma hora.
"""

from __future__ import annotations

from itertools import combinations

import numpy as np

DESEMPATE = 1e-6
# Com 3 núcleos, os dois primeiros saem destas sedes (as de menor vazio isoladas); o terceiro, de todas.
CANDIDATOS_EXAUSTIVA = 40


def rede(pci, municipios, ativas, novos):
    """Tempo até o ponto fixo mais próximo e o índice dele (colunas: unidades ativas, depois os núcleos novos)."""
    colunas = np.column_stack([pci[:, ativas], municipios[:, list(novos)]]) if len(novos) else pci[:, ativas]
    return colunas.min(1), colunas.argmin(1)


def objetivo(tempos, demanda, limiar):
    """Vazio (minutos-caso acima do limiar) mais o tempo médio como desempate; aceita uma coluna por candidato."""
    d = demanda[:, None] if tempos.ndim == 2 else demanda
    return (d * np.maximum(tempos - limiar, 0)).sum(0) + DESEMPATE * (d * tempos).sum(0)


def _melhor_acrescimo(base, municipios, demanda, limiar, proibidos=()):
    custos = objetivo(np.minimum(base[:, None], municipios), demanda, limiar)
    custos[list(proibidos)] = np.inf
    return int(np.argmin(custos)), float(custos.min())


def novos_nucleos(base, municipios, demanda, limiar, k):
    """Guloso com troca de vértices (Teitz–Bart), conferido por busca exaustiva; fica a melhor das duas.

    Com 1 e 2 núcleos a busca exaustiva cobre todas as sedes (ótimo exato). Com 3, os dois primeiros núcleos saem
    das `CANDIDATOS_EXAUSTIVA` sedes de menor vazio isoladas e o terceiro de todas. Devolve as soluções para 1..k.
    """
    solucoes, escolhidos = [], []
    for n in range(1, k + 1):
        tempos = base if not escolhidos else np.minimum(base, municipios[:, escolhidos].min(1))
        i, _ = _melhor_acrescimo(tempos, municipios, demanda, limiar, escolhidos)
        escolhidos = _trocar(base, municipios, demanda, limiar, escolhidos + [i])
        exata = _exaustiva(base, municipios, demanda, limiar, n, escolhidos)
        if _custo(base, municipios, demanda, limiar, exata) < _custo(base, municipios, demanda, limiar,
                                                                     escolhidos) - 1e-9:
            escolhidos = exata
        solucoes.append(list(escolhidos))
    return solucoes


def _custo(base, municipios, demanda, limiar, lista):
    return float(objetivo(np.minimum(base, municipios[:, lista].min(1)), demanda, limiar))


def _exaustiva(base, municipios, demanda, limiar, n, escolhidos, candidatos=CANDIDATOS_EXAUSTIVA):
    """Busca exaustiva: em todas as sedes até 2 núcleos; com 3, nas melhores sedes isoladas e nas já escolhidas."""
    if n == 1:
        return [_melhor_acrescimo(base, municipios, demanda, limiar)[0]]
    if n == 2:
        melhor = (np.inf, None)
        for i in range(municipios.shape[1]):
            j, valor = _melhor_acrescimo(np.minimum(base, municipios[:, i]), municipios, demanda, limiar, [i])
            if valor < melhor[0] - 1e-9:
                melhor = (valor, [i, j])
        return melhor[1]
    isolados = objetivo(np.minimum(base[:, None], municipios), demanda, limiar)
    lista = list(dict.fromkeys(list(np.argsort(isolados)[:candidatos]) + list(escolhidos)))
    melhor = (np.inf, None)
    for combo in combinations(lista, n - 1):
        tempos = np.minimum(base, municipios[:, list(combo)].min(1))
        j, valor = _melhor_acrescimo(tempos, municipios, demanda, limiar, combo)
        if valor < melhor[0] - 1e-9:
            melhor = (valor, [int(c) for c in combo] + [j])
    return melhor[1]


def _trocar(base, municipios, demanda, limiar, escolhidos):
    def custo(lista):
        return float(objetivo(np.minimum(base, municipios[:, lista].min(1)), demanda, limiar))
    atual = custo(escolhidos)
    melhorou = True
    while melhorou and len(escolhidos) > 1:
        melhorou = False
        for posicao in range(len(escolhidos)):
            resto = escolhidos[:posicao] + escolhidos[posicao + 1:]
            i, valor = _melhor_acrescimo(np.minimum(base, municipios[:, resto].min(1)), municipios, demanda, limiar,
                                         resto)
            if valor < atual - 1e-9:
                escolhidos, atual, melhorou = resto[:posicao] + [i] + resto[posicao:], valor, True
    return escolhidos


def realocar(pci, municipios, demanda, limiar, moveis, k):
    """Move até k unidades de `moveis` (índices de coluna) para qualquer sede, uma por vez (guloso).

    Devolve, para 1..k mudanças, a lista de pares (unidade retirada, sede de destino).
    """
    ativas = np.ones(pci.shape[1], bool)
    novos, pares, solucoes = [], [], []
    for _ in range(k):
        melhor = None
        for j in moveis:
            if not ativas[j]:
                continue
            teste = ativas.copy()
            teste[j] = False
            base, _ = rede(pci, municipios, teste, novos)
            i, valor = _melhor_acrescimo(base, municipios, demanda, limiar, novos)
            if melhor is None or valor < melhor[0] - 1e-9:
                melhor = (valor, j, i)
        _, j, i = melhor
        ativas[j] = False
        novos.append(i)
        pares.append((j, i))
        solucoes.append(list(pares))
    return solucoes
