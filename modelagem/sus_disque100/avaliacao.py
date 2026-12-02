"""Ablação pareada: mesmos alvos, origens, pesos e hiperparâmetros da #31."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from ..demanda_pericial.constantes import FIM_RETROTESTE, MESES_AVALIACAO, ORIGENS_AVALIACAO
from ..demanda_pericial.modelo import HORIZONTE, PRIMEIRA_ORIGEM, prever_origem
from .constantes import ATRASOS, BLOCO_ORIGENS, BOOTSTRAPS, SEMENTE

# Janelas da #31: o ano avaliado nas origens semestrais e o semestre seguinte ao fim do retroteste.
ANO_AVALIACAO = str(MESES_AVALIACAO[0].year)
ANO_SEGUINTE = str(FIM_RETROTESTE.year + 1)


def retroteste(insumos, mensal):
    linhas = []
    variantes = {"sem_sinan": ("sem", 3), "sinan_anual": ("anual", 3),
                 "sinan_anual_harmonizado": ("anual", 3),
                 **{f"sinan_mensal_{a}m": ("anual_mensal", a) for a in ATRASOS}}
    for publico, entrada in insumos.items():
        # Controle da mesma versão da fonte e das mesmas idades da mensal:
        # separa a informação mensal da revisão/composição da base publicada.
        anual_atual = mensal[publico].groupby(mensal[publico].index.year).sum().T
        harmonizado = replace(entrada, dive=anual_atual.reindex(entrada.regioes))
        origens = range(PRIMEIRA_ORIGEM, len(entrada.meses) - HORIZONTE)
        for t in origens:
            print(f"{publico}: origem {entrada.meses[t]:%Y-%m}", flush=True)
            previsoes = {}
            for metodo, (sinan, atraso) in variantes.items():
                dados = harmonizado if metodo == "sinan_anual_harmonizado" or sinan == "anual_mensal" else entrada
                p = prever_origem(dados, t, sinan=sinan, mensal=mensal[publico], atraso=atraso)
                previsoes[metodo] = p["conjunto"]
                if metodo == "sinan_anual":
                    previsoes["ingenua"] = p["ingenua"]
            for metodo, p in previsoes.items():
                if not np.isfinite(p).all():
                    raise ValueError(f"Previsão não finita: {publico}/{metodo}")
                for h in range(1, HORIZONTE + 1):
                    for r, regiao in enumerate(entrada.regioes):
                        linhas.append({"publico": publico, "metodo": metodo, "regiao": regiao,
                                       "origem": entrada.meses[t], "horizonte": h, "mes": entrada.meses[t + h],
                                       "observado": int(entrada.y[t + h, r]), "previsto": float(p[h - 1, r])})
    df = pd.DataFrame(linhas)
    if df.empty:
        raise ValueError("Sem origens completas para o retroteste")
    df["erro_absoluto"] = (df["observado"] - df["previsto"]).abs()
    return df.sort_values(["publico", "metodo", "regiao", "origem", "horizonte"]).reset_index(drop=True)


def janelas(df):
    return {"movel": df,
            ANO_AVALIACAO: df[df["origem"].isin(ORIGENS_AVALIACAO) & df["mes"].dt.year.eq(int(ANO_AVALIACAO))],
            ANO_SEGUINTE: df[df["origem"].eq(FIM_RETROTESTE)]}


def metricas(df):
    linhas = []
    for janela, recorte in janelas(df).items():
        if recorte.empty:
            continue
        regional = recorte.groupby(["publico", "metodo", "regiao"])["erro_absoluto"].mean().reset_index(name="mae")
        media = regional.groupby(["publico", "metodo"])["mae"].mean().reset_index().assign(regiao="Média simples regional")
        tabela = pd.concat([regional, media], ignore_index=True)
        for _, r in tabela.iterrows():
            referencia = tabela[tabela["publico"].eq(r["publico"]) & tabela["regiao"].eq(r["regiao"])].set_index("metodo")["mae"]
            linhas.append({**r.to_dict(), "janela": janela,
                           "mae_ingenua": float(referencia["ingenua"]),
                           "razao_ingenua": float(r["mae"] / referencia["ingenua"]) if referencia["ingenua"] else np.nan,
                           "ganho_vs_sem_sinan": float(referencia["sem_sinan"] - r["mae"]),
                           "ganho_vs_sinan_anual": float(referencia["sinan_anual"] - r["mae"]),
                           "ganho_vs_anual_harmonizado": float(referencia["sinan_anual_harmonizado"] - r["mae"])})
    return pd.DataFrame(linhas).sort_values(["publico", "janela", "regiao", "metodo"]).reset_index(drop=True)


def intervalos_pareados(df):
    """IC descritivo do ganho: blocos circulares de BLOCO_ORIGENS origens consecutivas.

    Mantém juntos regiões e horizontes, e preserva parte da dependência entre
    origens sobrepostas. Não transforma o período já explorado em teste independente.
    """
    saida = {}
    for publico, grupo in df.groupby("publico"):
        erros = grupo.groupby(["origem", "metodo"])["erro_absoluto"].mean().unstack("metodo")
        n = len(erros)
        rng = np.random.default_rng(SEMENTE)
        inicios = rng.integers(0, n, size=(BOOTSTRAPS, int(np.ceil(n / BLOCO_ORIGENS))))
        indices = ((inicios[:, :, None] + np.arange(BLOCO_ORIGENS)) % n).reshape(BOOTSTRAPS, -1)[:, :n]
        comparacoes = []
        for metodo in erros:
            for ref in ("sem_sinan", "sinan_anual", "sinan_anual_harmonizado", "ingenua"):
                diferenca = (erros[ref] - erros[metodo]).to_numpy()
                amostras = diferenca[indices].mean(axis=1)
                comparacoes.append({"metodo": metodo, "referencia": ref, "ganho_mae": float(diferenca.mean()),
                                    "ic95_inferior": float(np.quantile(amostras, .025)),
                                    "ic95_superior": float(np.quantile(amostras, .975))})
        saida[publico] = comparacoes
    return saida


def conferir_referencia(metricas, publicado):
    """Falha se a variante anual não reproduz o MAE publicado da #31."""
    fontes = {"total": publicado["metricas"], "criancas": publicado["grupos"]["criancas_adolescentes"],
              "idosos": publicado["grupos"]["idosos"]}
    tabela = metricas[metricas["metodo"].eq("sinan_anual") & metricas["regiao"].eq("Média simples regional")]
    diferencas = {}
    for publico, dados in fontes.items():
        for janela, valor in {"movel": dados["retroteste_movel"]["mae_modelo"],
                              ANO_AVALIACAO: dados["media_simples_regioes"]["mae_modelo"],
                              ANO_SEGUINTE: dados[f"retroteste_{ANO_SEGUINTE}"]["mae_modelo"]}.items():
            observado = tabela[tabela["publico"].eq(publico) & tabela["janela"].eq(janela)]["mae"]
            if len(observado) != 1 or not np.isclose(observado.iloc[0], valor, atol=1e-5, rtol=1e-6):
                raise ValueError(f"Referência #31 divergente: {publico}/{janela}: {observado.tolist()} != {valor}")
            diferencas[f"{publico}/{janela}"] = float(observado.iloc[0] - valor)
    return diferencas
