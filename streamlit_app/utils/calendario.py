"""Orientações de apresentação derivadas exclusivamente da previsão e do calendário publicados."""

import pandas as pd


def orientacoes(previsao, calendario, regiao=None):
    """Inclui cada mês previsto e envios anteriores ao horizonte, sem inventar capacidade de frota."""
    prev = previsao.copy()
    cal = calendario.copy()
    if regiao:
        prev = prev[prev["regiao"].eq(regiao)]
        cal = cal[cal["regiao"].eq(regiao)]
    if prev.empty:
        return pd.DataFrame(columns=["Região", "Mês", "Denúncias previstas", "Pico previsto", "Orientação no cenário"])
    prev["mes"] = pd.to_datetime(prev["mes"])
    cal["mes_envio"] = pd.to_datetime(cal["mes_envio"])
    cal["mes_pico"] = pd.to_datetime(cal["mes_pico"])
    linhas = []
    for territorio, df in prev.groupby("regiao", sort=True):
        envios = cal[cal["regiao"].eq(territorio)]
        meses = sorted(set(df["mes"]) | set(envios["mes_envio"]))
        for mes in meses:
            previsao_mes = df[df["mes"].eq(mes)]
            envio = envios[envios["mes_envio"].eq(mes)]
            pico = bool(previsao_mes["pico"].iloc[0]) if len(previsao_mes) else None
            acoes = []
            if not envio.empty:
                destino = ", ".join(sorted(envio["mes_pico"].dt.strftime("%m/%Y").unique()))
                acoes.append(f"Envio preventivo para {destino}.")
            if pico:
                acoes.append("Priorizar pico atual." if acoes else "Priorizar capacidade no pico previsto.")
            if not acoes:
                acoes.append("Manter acompanhamento e revisar reforço.")
            linhas.append({"Região": territorio, "Mês": mes,
                           "Denúncias previstas": float(previsao_mes["previsao"].iloc[0]) if len(previsao_mes) else None,
                           "Pico previsto": "Sim" if pico else ("Não" if pico is False else "Fora do horizonte"),
                           "Orientação no cenário": " ".join(acoes)})
    return pd.DataFrame(linhas).sort_values(["Mês", "Região"]).reset_index(drop=True)
