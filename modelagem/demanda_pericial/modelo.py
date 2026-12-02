"""Modelo da previsão de demanda pericial (#31): nível por dia útil + XGBoost global.

Desenho escolhido em benchmark de 21 métodos e 25 origens móveis (ver docs/modelos/previsao_pericial.md):
média simples de (1) o nível por dia útil dos últimos 180 dias, com índice sazonal do estado, e
(2) um XGBoost global (uma única estimação para todas as regiões) alimentado pelo histórico da série,
por sinais do próprio Disque 100 e pelo crescimento das notificações da DIVE.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

HORIZONTE = 6
JANELA_DIAS = 180
PRIMEIRA_ORIGEM_ML = 23          # 24 meses de histórico: exigidos pelas variáveis de crescimento
PRIMEIRA_ORIGEM = 35             # 36 meses: mínimo para o índice sazonal centrado
PESOS = {"nivel_dia_util": 0.5, "xgboost": 0.5}
PARAMETROS_XGBOOST = dict(n_estimators=120, max_depth=2, learning_rate=0.05, subsample=0.8,
                          colsample_bytree=0.8, reg_lambda=5.0, random_state=0, n_jobs=2)
AUXILIARES = ("todas", "penal", "crianca_qq", "sexual")


@dataclass
class Insumos:
    """Tudo que o modelo lê, já alinhado: `y` e os auxiliares são [meses, regiões]."""
    meses: pd.DatetimeIndex
    regioes: list
    y: np.ndarray
    diario: pd.DataFrame            # dias x regiões, mesmo alvo de `y`
    auxiliares: dict                # AUXILIARES -> [meses, regiões] (Disque 100, sem o recorte pericial)
    dive: pd.DataFrame              # regiões x ano: notificações DIVE do grupo do alvo


def mes_alvo(insumos, origem, h):
    return insumos.meses[origem] + pd.DateOffset(months=h)


def dias_uteis(inicio, fim):
    """Dias úteis (segunda a sexta) em [inicio, fim); feriados não são descontados."""
    return int(np.busday_count(pd.Timestamp(inicio).date(), pd.Timestamp(fim).date()))


def indice_sazonal(serie):
    """Índice por mês do ano: razão à média móvel centrada 2x12, sem tendência (média 1)."""
    if len(serie) < 36:
        raise ValueError("Índice sazonal exige ao menos 36 meses de histórico")
    cma = serie.rolling(12).mean().rolling(2).mean().shift(-6)
    razao = (serie / cma).dropna()
    indice = razao.groupby(razao.index.month).mean().reindex(range(1, 13))
    if indice.isna().any():
        raise ValueError("Índice sazonal sem cobertura de todos os meses")
    indice = indice / indice.mean()
    return lambda mes: float(indice.loc[mes])


def prever_ingenua(insumos, origem):
    return np.array([insumos.y[origem + h - 12] for h in range(1, HORIZONTE + 1)], dtype=float)


def prever_nivel_dia_util(insumos, origem):
    """Taxa por dia útil nos últimos 180 dias x dias úteis do mês previsto x índice sazonal."""
    fim = insumos.meses[origem] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=1)
    inicio = fim - pd.Timedelta(days=JANELA_DIAS)
    janela = insumos.diario.loc[inicio:fim - pd.Timedelta(days=1)]
    taxa = janela.sum(axis=0).to_numpy() / max(dias_uteis(inicio, fim), 1)
    uteis = np.array([dias_uteis(m, m + pd.DateOffset(months=1)) for m in insumos.meses[:origem + 1]])
    estado = pd.Series(insumos.y[:origem + 1].sum(axis=1) / uteis, index=insumos.meses[:origem + 1])
    fator = indice_sazonal(estado)
    saida = np.zeros((HORIZONTE, len(insumos.regioes)))
    for h in range(1, HORIZONTE + 1):
        alvo = mes_alvo(insumos, origem, h)
        saida[h - 1] = taxa * dias_uteis(alvo, alvo + pd.DateOffset(months=1)) * fator(alvo.month)
    return saida


def variaveis(insumos, origem, h, r, *, sinan="anual", mensal=None, atraso=3):
    """Variáveis de (origem, horizonte, região) conhecidas até a origem; devolve também o nível-base."""
    y = insumos.y[:origem + 1, r]
    estado = insumos.y[:origem + 1].sum(axis=1)
    n12, n3, n6 = y[-12:].mean(), y[-3:].mean(), y[-6:].mean()
    anterior = y[-24:-12].mean()
    alvo = mes_alvo(insumos, origem, h)
    v = {"mom3": np.log((n3 + 1) / (n12 + 1)), "mom6": np.log((n6 + 1) / (n12 + 1)),
         "cresc": np.log((n12 + 1) / (anterior + 1)),
         "sazon_reg": np.log((insumos.y[origem + h - 12, r] + 1) / (n12 + 1)),
         "sazon_est": np.log((estado[origem + h - 12] + 1) / (estado[-12:].mean() + 1)),
         "sin": np.sin(2 * np.pi * alvo.month / 12), "cos": np.cos(2 * np.pi * alvo.month / 12), "h": h}
    for nome in AUXILIARES:                                  # sinais do próprio Disque 100
        s = insumos.auxiliares[nome][:origem + 1, r]
        v[f"{nome}_cresc"] = np.log((s[-12:].mean() + 1) / (s[-24:-12].mean() + 1))
        v[f"{nome}_mom3"] = np.log((s[-3:].mean() + 1) / (s[-12:].mean() + 1))
    crianca = insumos.auxiliares["crianca_qq"][origem - 11:origem + 1, r].sum()
    v["pericial_na_crianca_qq"] = (y[-12:].sum() + 1) / (crianca + 1)
    v["crianca_na_todas"] = (crianca + 1) / (insumos.auxiliares["todas"][origem - 11:origem + 1, r].sum() + 1)
    # DIVE: só anos completos conhecidos antes da origem (ano <= ano da origem - 1)
    regiao = insumos.regioes[r]
    if sinan in ("anual", "anual_mensal"):
        anos = [a for a in insumos.dive.columns
                if a <= insumos.meses[origem].year - 1 and not np.isnan(insumos.dive.loc[regiao, a])]
        v["dive_cresc"] = (np.log(insumos.dive.loc[regiao, anos[-1]] / insumos.dive.loc[regiao, anos[-2]])
                           if len(anos) >= 2 else np.nan)
        v["dive_rel"] = (np.log(insumos.dive.loc[regiao, anos[-1]] / insumos.dive[anos[-1]].mean())
                         if anos else np.nan)
    if sinan == "anual_mensal":
        if mensal is None or atraso < 1:
            raise ValueError("SINAN mensal exige uma série e atraso de ao menos um mês")
        corte = insumos.meses[origem] - pd.DateOffset(months=atraso)
        conhecido = mensal.loc[:corte]
        s = conhecido[regiao].to_numpy(dtype=float)
        # Janelas incompletas ficam ausentes, sem inventar meses anteriores à cobertura.
        v["sinan_mom3"] = np.log((s[-3:].mean() + 1) / (s[-12:].mean() + 1)) if len(s) >= 12 else np.nan
        v["sinan_cresc"] = np.log((s[-12:].mean() + 1) / (s[-24:-12].mean() + 1)) if len(s) >= 24 else np.nan
        v["sinan_rel"] = (np.log((s[-12:].mean() + 1) / (conhecido.iloc[-12:].to_numpy().mean() + 1))
                          if len(s) >= 12 else np.nan)
    return v, np.log(n12 + 1)


def prever_xgboost(insumos, origem, *, sinan="anual", mensal=None, atraso=3):
    """Modelo global: alvo = log((y_futuro+1)/(média 12m+1)); treina só com meses já observados na origem."""
    linhas, alvos = [], []
    for o in range(PRIMEIRA_ORIGEM_ML, origem):
        for h in range(1, HORIZONTE + 1):
            if o + h > origem:
                continue
            for r in range(len(insumos.regioes)):
                v, base = variaveis(insumos, o, h, r, sinan=sinan, mensal=mensal, atraso=atraso)
                linhas.append(v)
                alvos.append(np.log(insumos.y[o + h, r] + 1) - base)
    X = pd.DataFrame(linhas)
    previsao, bases = [], []
    for h in range(1, HORIZONTE + 1):
        for r in range(len(insumos.regioes)):
            v, base = variaveis(insumos, origem, h, r, sinan=sinan, mensal=mensal, atraso=atraso)
            previsao.append(v)
            bases.append(base)
    Xp = pd.DataFrame(previsao)[X.columns]
    modelo = XGBRegressor(**PARAMETROS_XGBOOST).fit(X, np.array(alvos))
    valores = np.exp(modelo.predict(Xp) + np.array(bases)) - 1
    return np.clip(valores, 0, None).reshape(HORIZONTE, len(insumos.regioes))


def prever_origem(insumos, origem, *, sinan="anual", mensal=None, atraso=3):
    """Componentes e conjunto, [HORIZONTE, regiões], para o horizonte que começa depois da origem."""
    if sinan not in ("sem", "anual", "anual_mensal"):
        raise ValueError(f"Variante SINAN desconhecida: {sinan}")
    nivel = prever_nivel_dia_util(insumos, origem)
    xgb = prever_xgboost(insumos, origem, sinan=sinan, mensal=mensal, atraso=atraso)
    conjunto = PESOS["nivel_dia_util"] * nivel + PESOS["xgboost"] * xgb
    return {"conjunto": conjunto, "nivel_dia_util": nivel, "xgboost": xgb, "ingenua": prever_ingenua(insumos, origem)}


def limiar_movel(historico):
    """P75 dos últimos 12 meses observados: acompanha o patamar atual da demanda."""
    return float(pd.Series(historico).iloc[-12:].quantile(0.75, interpolation="linear"))


def aplicar_intervalo(df, semilargura_relativa):
    """Intervalo em torno da previsão, com semilargura relativa calibrada em erros já realizados."""
    df["limite_inferior"] = (df["previsao"] * (1 - semilargura_relativa)).clip(lower=0)
    df["limite_superior"] = df["previsao"] * (1 + semilargura_relativa)
    return df


def pico_relativo(observado, previsto):
    """Acerto dos 3 meses mais altos do ano, sem depender do patamar absoluto."""
    topo = lambda v: set(np.argsort(np.asarray(v, dtype=float), kind="stable")[-3:])
    return len(topo(observado) & topo(previsto)) / 3
