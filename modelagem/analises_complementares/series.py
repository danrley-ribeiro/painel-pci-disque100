"""Séries temporais propostas no mesmo retroteste da #31 e a medida da imprevisibilidade da demanda.

O retroteste usa as mesmas origens móveis, o mesmo horizonte (6 meses) e a mesma ingênua (mesmo mês do ano
anterior) da #31 (`modelagem/demanda_pericial/avaliacao.py`). O conjunto, o nível por dia útil e o XGBoost são
recalculados com o código da #31, e o MAE do conjunto tem de bater com o publicado por ela.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from ..demanda_pericial.modelo import HORIZONTE, PRIMEIRA_ORIGEM, prever_origem
from .constantes import METODOS, ORDEM_SARIMA, ORDEM_SAZONAL_SARIMA, PERIODO_SAZONAL


def _ajustar(metodo, historico):
    """Previsão de `HORIZONTE` meses de um método estatístico clássico para uma região."""
    from statsmodels.tsa.forecasting.theta import ThetaModel
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    serie = pd.Series(historico, index=pd.period_range("2000-01", periods=len(historico), freq="M"))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if metodo == "sarima":
            ajuste = SARIMAX(np.log1p(serie), order=ORDEM_SARIMA, seasonal_order=ORDEM_SAZONAL_SARIMA,
                             enforce_stationarity=False, enforce_invertibility=False).fit(disp=False)
            previsto = np.expm1(ajuste.forecast(HORIZONTE).to_numpy())
        elif metodo == "ets":
            ajuste = ExponentialSmoothing(serie + 1, trend="add", damped_trend=True, seasonal="mul",
                                          seasonal_periods=PERIODO_SAZONAL, initialization_method="estimated").fit()
            previsto = ajuste.forecast(HORIZONTE).to_numpy() - 1
        elif metodo == "theta":
            previsto = ThetaModel(serie, period=PERIODO_SAZONAL).fit().forecast(HORIZONTE).to_numpy()
        else:
            raise ValueError(metodo)
    return np.clip(np.nan_to_num(previsto, nan=float(serie.iloc[-12:].mean())), 0, None)


def retroteste(insumos):
    """Previsões de todos os métodos em cada origem móvel: uma linha por método, região, origem e horizonte."""
    meses, regioes, y = insumos.meses, insumos.regioes, insumos.y
    origens = list(range(PRIMEIRA_ORIGEM, len(meses) - 1 - HORIZONTE + 1))
    linhas = []
    for t in origens:
        previsoes = dict(prever_origem(insumos, t))
        for metodo in ("sarima", "ets", "theta"):
            previsoes[metodo] = np.column_stack([_ajustar(metodo, y[:t + 1, r]) for r in range(len(regioes))])
        for metodo in METODOS:
            for h in range(1, HORIZONTE + 1):
                for r, regiao in enumerate(regioes):
                    linhas.append({"metodo": metodo, "regiao": regiao, "origem": meses[t], "horizonte": h,
                                   "mes": meses[t] + pd.DateOffset(months=h), "observado": float(y[t + h, r]),
                                   "previsto": float(previsoes[metodo][h - 1, r])})
    df = pd.DataFrame(linhas)
    df["erro_absoluto"] = (df["observado"] - df["previsto"]).abs()
    return df, origens


def resumir(df, origens, meses):
    """MAE por método (média das origens), razão à ingênua, por fase A/B/C e % de origens em que vence."""
    mae = df.groupby(["metodo", "origem"])["erro_absoluto"].mean().unstack("origem")
    fases = np.array_split(np.array([meses[t] for t in origens]), 3)
    ingenua = mae.loc["ingenua"]
    saida = {}
    for metodo in METODOS:
        m = mae.loc[metodo]
        por_fase = {nome: float(m[idx].mean() / ingenua[idx].mean()) for nome, idx in zip("ABC", fases)}
        saida[metodo] = {"rotulo": METODOS[metodo], "mae": float(m.mean()), "mae_ingenua": float(ingenua.mean()),
                         "razao": float(m.mean() / ingenua.mean()), "por_fase": por_fase,
                         "origens_em_que_vence": float((m < ingenua).mean()),
                         "vence_nas_tres_fases": all(v < 1 for v in por_fase.values())}
    return saida, {nome: [str(idx[0].date()), str(idx[-1].date())] for nome, idx in zip("ABC", fases)}


def imprevisibilidade(insumos, retro, saidas_31):
    """Por região (e o estado como soma das regiões): variação, patamar e quanto o modelo reduz do erro.

    - cv_12m: desvio-padrão / média dos últimos 12 meses observados;
    - variacao_mensal_mediana: mediana de |y_t - y_(t-1)| / y_(t-1) nos últimos 24 meses;
    - razao_patamar: média mensal do último ano completo / do primeiro;
    - erro relativo da ingênua e do conjunto no retroteste (MAE / média observada no retroteste);
    - meses de 2025 fora do intervalo de 80% da #31 e largura relativa do intervalo da previsão futura.
    """
    meses, regioes = insumos.meses, insumos.regioes
    y = pd.DataFrame(insumos.y, index=meses, columns=regioes)
    y["Santa Catarina"] = y.sum(axis=1)
    anos = y.index.year
    primeiro, ultimo = anos.min(), max(a for a in set(anos) if (anos == a).sum() == 12)
    avaliacao, previsao = saidas_31["avaliacao"], saidas_31["previsao"]
    retro_est = (retro.groupby(["metodo", "origem", "horizonte", "mes"])[["observado", "previsto"]].sum()
                 .reset_index().assign(regiao="Santa Catarina"))
    retro_tudo = pd.concat([retro, retro_est], ignore_index=True)
    retro_tudo["erro_absoluto"] = (retro_tudo["observado"] - retro_tudo["previsto"]).abs()
    linhas = []
    for regiao in list(regioes) + ["Santa Catarina"]:
        s = y[regiao]
        ult12, ult24 = s.iloc[-12:], s.iloc[-25:]
        var = (ult24.diff().abs() / ult24.shift()).replace([np.inf, -np.inf], np.nan).dropna()
        r = retro_tudo[retro_tudo["regiao"].eq(regiao)]
        media_obs = r.loc[r["metodo"].eq("ingenua"), "observado"].mean()
        mae = r.groupby("metodo")["erro_absoluto"].mean()
        if regiao == "Santa Catarina":
            a = avaliacao.groupby("mes")[["denuncias_observadas", "limite_inferior", "limite_superior"]].sum()
            p = previsao.groupby("mes")[["previsao", "limite_inferior", "limite_superior"]].sum()
        else:
            a = avaliacao[avaliacao["regiao"].eq(regiao)]
            p = previsao[previsao["regiao"].eq(regiao)]
        fora = ~a["denuncias_observadas"].between(a["limite_inferior"], a["limite_superior"])
        linhas.append({
            "regiao": regiao, "media_mensal_primeiro_ano": float(s[anos == primeiro].mean()),
            "media_mensal_ultimo_ano": float(s[anos == ultimo].mean()), "primeiro_ano": int(primeiro),
            "ultimo_ano_completo": int(ultimo),
            "razao_patamar": float(s[anos == ultimo].mean() / max(s[anos == primeiro].mean(), 1e-9)),
            "cv_12m": float(ult12.std(ddof=1) / ult12.mean()) if ult12.mean() else np.nan,
            "variacao_mensal_mediana": float(var.median()) if len(var) else np.nan,
            "erro_relativo_ingenua": float(mae["ingenua"] / media_obs),
            "erro_relativo_modelo": float(mae["conjunto"] / media_obs),
            "reducao_erro": float(1 - mae["conjunto"] / mae["ingenua"]),
            "meses_2025_fora_intervalo": int(fora.sum()), "meses_2025": int(len(a)),
            "largura_relativa_intervalo": float(((p["limite_superior"] - p["limite_inferior"]) / p["previsao"]).mean()),
        })
    return pd.DataFrame(linhas)
