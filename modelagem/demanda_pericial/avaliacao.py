"""Retroteste em origens móveis, avaliação de 2025, previsão futura e métricas de um alvo."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .constantes import FIM_RETROTESTE, MESES_AVALIACAO, ORIGENS_AVALIACAO
from .modelo import HORIZONTE, PRIMEIRA_ORIGEM, aplicar_intervalo, limiar_movel, pico_relativo, prever_origem


def _erros_relativos(obs, prev):
    return (np.abs(obs - prev) / prev).ravel().tolist()


def modelar(insumos):
    """Retroteste em origens móveis, avaliação de 2025, previsão futura e métricas de um alvo."""
    meses, regioes, y = insumos.meses, insumos.regioes, insumos.y
    ultima = len(meses) - 1
    origens = list(range(PRIMEIRA_ORIGEM, ultima - HORIZONTE + 1))
    if not all(meses.get_loc(o) in origens for o in ORIGENS_AVALIACAO):
        raise ValueError("A carga não cobre as origens da avaliação de 2025")
    previsoes = {t: prever_origem(insumos, t) for t in origens}
    observado = {t: y[t + 1:t + HORIZONTE + 1] for t in origens}
    erros = {t: _erros_relativos(observado[t], previsoes[t]["conjunto"]) for t in origens}

    def semilargura(origem):
        # quantil 80% do erro relativo de previsões já totalmente realizadas na origem
        realizados = [e for t, lista in erros.items() if t + HORIZONTE <= origem for e in lista]
        if not realizados:
            raise ValueError("Sem erros realizados para calibrar o intervalo")
        return float(np.quantile(realizados, 0.8))

    def tabela(origem, p, q):
        linhas = []
        for h in range(1, HORIZONTE + 1):
            mes = meses[origem] + pd.DateOffset(months=h)
            for r, regiao in enumerate(regioes):
                linhas.append({"regiao": regiao, "mes": mes, "origem": meses[origem], "horizonte": h,
                               "previsao": p["conjunto"][h - 1, r], "previsao_nivel_dia_util": p["nivel_dia_util"][h - 1, r],
                               "previsao_xgboost": p["xgboost"][h - 1, r], "previsao_ingenua": p["ingenua"][h - 1, r]})
        return aplicar_intervalo(pd.DataFrame(linhas), q)

    # --- avaliação de 2025 (duas origens semestrais)
    partes, q_av = [], {}
    for origem in ORIGENS_AVALIACAO:
        t = meses.get_loc(origem)
        q_av[origem.strftime("%Y-%m")] = semilargura(t)
        partes.append(tabela(t, previsoes[t], q_av[origem.strftime("%Y-%m")]))
    avaliacao = pd.concat(partes, ignore_index=True)
    alvo_serie = pd.DataFrame(y, index=meses, columns=regioes).stack().rename("denuncias_observadas")
    alvo_serie = alvo_serie.rename_axis(["mes", "regiao"]).reset_index()
    avaliacao = avaliacao.merge(alvo_serie, on=["regiao", "mes"], validate="many_to_one")
    avaliacao["denuncias_observadas"] = avaliacao["denuncias_observadas"].astype("int64")
    avaliacao["previsao_ingenua"] = avaliacao["previsao_ingenua"].astype("int64")
    avaliacao["modelo_selecionado"] = "nivel_dia_util+xgboost"
    avaliacao["erro_absoluto_modelo"] = (avaliacao["denuncias_observadas"] - avaliacao["previsao"]).abs()
    avaliacao["erro_absoluto_ingenua"] = (avaliacao["denuncias_observadas"] - avaliacao["previsao_ingenua"]).abs()
    limiar = avaliacao.apply(lambda l: limiar_movel(y[:meses.get_loc(l["origem"]) + 1, regioes.index(l["regiao"])]), axis=1)
    avaliacao["limiar_pico"] = limiar
    avaliacao["pico_previsto"] = avaliacao["previsao"].gt(limiar)
    avaliacao["pico_observado"] = avaliacao["denuncias_observadas"].gt(limiar)
    avaliacao["pico_ingenua"] = avaliacao["previsao_ingenua"].gt(limiar)
    avaliacao = avaliacao.sort_values(["regiao", "mes"]).reset_index(drop=True)
    if len(avaliacao) != 12 * len(regioes) or not avaliacao["mes"].isin(MESES_AVALIACAO).all():
        raise ValueError("A avaliação de 2025 deve ter 12 meses por região")

    # --- métricas por região (2025) e no retroteste móvel
    fases = np.array_split(np.array(origens), 3)
    metricas = []
    for r, regiao in enumerate(regioes):
        a = avaliacao[avaliacao["regiao"].eq(regiao)]
        mov = lambda chave: float(np.mean([np.abs(observado[t][:, r] - previsoes[t][chave][:, r]).mean() for t in origens]))
        dentro = a["denuncias_observadas"].between(a["limite_inferior"], a["limite_superior"])
        mae_m, mae_i = float(a["erro_absoluto_modelo"].mean()), float(a["erro_absoluto_ingenua"].mean())
        metricas.append({
            "regiao": regiao, "meses": 12, "mae_modelo": mae_m, "mae_ingenua": mae_i, "modelo_supera_ingenua": mae_m < mae_i,
            "modelo_selecionado": "nivel_dia_util+xgboost",
            "mae_2025_nivel_dia_util": float(np.abs(a["denuncias_observadas"] - a["previsao_nivel_dia_util"]).mean()),
            "mae_2025_xgboost": float(np.abs(a["denuncias_observadas"] - a["previsao_xgboost"]).mean()),
            "cobertura_intervalo_80_2025": float(dentro.mean()),
            "pico_acerto_modelo": float(a["pico_previsto"].eq(a["pico_observado"]).mean()),
            "pico_acerto_ingenua": float(a["pico_ingenua"].eq(a["pico_observado"]).mean()),
            "pico_relativo_acerto_modelo": pico_relativo(a["denuncias_observadas"], a["previsao"]),
            "pico_relativo_acerto_ingenua": pico_relativo(a["denuncias_observadas"], a["previsao_ingenua"]),
            "mae_movel_modelo": mov("conjunto"), "mae_movel_ingenua": mov("ingenua")})
    chaves = ("mae_modelo", "mae_ingenua", "mae_2025_nivel_dia_util", "mae_2025_xgboost", "cobertura_intervalo_80_2025",
              "pico_acerto_modelo", "pico_acerto_ingenua", "pico_relativo_acerto_modelo", "pico_relativo_acerto_ingenua",
              "mae_movel_modelo", "mae_movel_ingenua")
    medias = {k: float(np.mean([m[k] for m in metricas])) for k in chaves}

    mae_origem = lambda chave: np.array([np.abs(observado[t] - previsoes[t][chave]).mean() for t in origens])
    modelo, ingenua = mae_origem("conjunto"), mae_origem("ingenua")
    por_fase = {}
    for nome, idx in zip("ABC", fases):
        pos = [origens.index(t) for t in idx]
        por_fase[nome] = {"origens": [meses[idx[0]].strftime("%Y-%m"), meses[idx[-1]].strftime("%Y-%m")],
                          "mae_modelo": float(modelo[pos].mean()), "mae_ingenua": float(ingenua[pos].mean()),
                          "razao": float(modelo[pos].mean() / ingenua[pos].mean())}
    retroteste = {
        "origens": len(origens), "primeira_origem": meses[origens[0]].strftime("%Y-%m"),
        "ultima_origem": meses[origens[-1]].strftime("%Y-%m"), "horizonte_meses": HORIZONTE,
        "mae_modelo": float(modelo.mean()), "mae_ingenua": float(ingenua.mean()),
        "mae_nivel_dia_util": float(mae_origem("nivel_dia_util").mean()), "mae_xgboost": float(mae_origem("xgboost").mean()),
        "razao_modelo_ingenua": float(modelo.mean() / ingenua.mean()),
        "origens_em_que_supera_ingenua": float((modelo < ingenua).mean()), "por_fase": por_fase}
    resumo = {"por_regiao": metricas, "media_simples_regioes": medias,
              "modelo_supera_ingenua_na_media": medias["mae_modelo"] < medias["mae_ingenua"],
              "regioes_em_que_supera_ingenua": int(sum(m["modelo_supera_ingenua"] for m in metricas)),
              "retroteste_movel": retroteste}
    if FIM_RETROTESTE in meses and meses.get_loc(FIM_RETROTESTE) in origens:
        t26 = meses.get_loc(FIM_RETROTESTE)
        p26 = tabela(t26, previsoes[t26], semilargura(t26)).merge(alvo_serie, on=["regiao", "mes"])
        dentro26 = p26["denuncias_observadas"].between(p26["limite_inferior"], p26["limite_superior"])
        resumo["retroteste_2026"] = {
            "meses": HORIZONTE, "treino_ate": FIM_RETROTESTE.date().isoformat(),
            "mae_modelo": float((p26["denuncias_observadas"] - p26["previsao"]).abs().mean()),
            "mae_ingenua": float((p26["denuncias_observadas"] - p26["previsao_ingenua"]).abs().mean()),
            "cobertura_intervalo_80": float(dentro26.mean())}

    # --- previsão futura (origem = último mês observado)
    q_futuro = semilargura(ultima)       # todos os erros já realizados na origem
    futuro = prever_origem(insumos, ultima)
    previsao = tabela(ultima, futuro, q_futuro).drop(columns=["previsao_ingenua", "origem", "horizonte"])
    previsao["modelo_selecionado"] = "nivel_dia_util+xgboost"
    previsao["limiar_pico"] = previsao["regiao"].map(lambda g: limiar_movel(y[:, regioes.index(g)]))
    previsao["pico"] = previsao["previsao"].gt(previsao["limiar_pico"])
    previsao = previsao.sort_values(["regiao", "mes"]).reset_index(drop=True)
    calendario = previsao.loc[previsao["pico"], ["regiao", "mes", "previsao", "limiar_pico"]].rename(
        columns={"mes": "mes_pico", "previsao": "demanda_prevista"}).reset_index(drop=True)
    calendario["mes_envio"] = calendario["mes_pico"] - pd.offsets.MonthBegin(1)
    resumo["proporcao_meses_pico_previstos"] = float(previsao["pico"].mean())
    resumo["semilargura_relativa_intervalo_80"] = {**{f"avaliacao_origem_{k}": v for k, v in q_av.items()},
                                                   "previsao_futura": q_futuro}
    return {"avaliacao": avaliacao, "previsao": previsao, "calendario": calendario}, resumo
