"""Previsão e calendário: horizonte publicado por região e público, com intervalo, e meses de pico."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from streamlit_app.components import narrativa as nv
from streamlit_app.components.publico import atual, regional
from streamlit_app.config import CATEGORICA
from streamlit_app.data_loader import carregar_previsao
from streamlit_app.utils.calendario import orientacoes
from streamlit_app.utils.formatters import descrever_retroteste, formatar_numero

CHAVE_METRICAS = {"criancas": "criancas_adolescentes", "idosos": "idosos"}


def _grupo(dados, publico):
    if publico == "total":
        return dados, dados["metricas"]["metricas"]
    return dados[publico], dados["metricas"]["grupos"][CHAVE_METRICAS[publico]]


def render() -> None:
    r, legenda = regional(atual())
    nv.cabecalho("Previsão e calendário", "Previsão publicada, erro histórico e orientações mensais para planejar o atendimento.")
    dados = carregar_previsao()
    if dados.get("erro") or (r.publico != "total" and r.publico not in dados):
        st.warning("Previsão indisponível: rode `python -m modelagem.demanda_pericial`.")
        return
    g, metricas = _grupo(dados, r.publico)
    regiao = r.regiao or "Santa Catarina"
    rotulo = "Santa Catarina" if r.regiao is None else f"Região de {r.regiao}"
    st.caption(legenda)
    serie, prev = g["serie"].copy(), g["previsao"].copy()
    serie["mes"], prev["mes"] = pd.to_datetime(serie["mes"]), pd.to_datetime(prev["mes"])
    if regiao == "Santa Catarina":
        s = serie.groupby("mes", as_index=False)["denuncias_observadas"].sum()
        p = prev.groupby("mes", as_index=False)[["previsao", "limite_inferior", "limite_superior"]].sum()
    else:
        s = serie[serie["regiao"].eq(regiao)]
        p = prev[prev["regiao"].eq(regiao)]
    if s.empty or p.empty:
        st.info("Histórico ou previsão indisponível para este recorte.")
        return
    origem, inicio, fim = serie["mes"].max(), p["mes"].min(), p["mes"].max()
    st.caption(f"Base observada até {origem:%m/%Y}; horizonte publicado: {inicio:%m/%Y} a {fim:%m/%Y}.")
    hoje = pd.Timestamp.now(tz="America/Sao_Paulo").tz_localize(None).to_period("M").to_timestamp()
    if inicio < hoje:
        st.info("Este é o cenário publicado com a base indicada acima e contém meses passados. "
                "As orientações descrevem aquele planejamento; confirme dados atualizados antes de decidir um envio hoje.")
    cal = g["calendario"].copy()
    cal["mes_pico"] = pd.to_datetime(cal["mes_pico"])
    cal["mes_envio"] = pd.to_datetime(cal["mes_envio"])
    vis = cal if r.regiao is None else cal[cal["regiao"].eq(r.regiao)]
    if r.regiao is None:
        st.caption("Gráfico: soma das sete regiões, que pode repetir denúncias entre territórios. "
                   "A faixa é a soma dos limites regionais; não é um intervalo estadual de 80% validado.")

    fig = go.Figure()
    fig.add_scatter(x=s["mes"], y=s["denuncias_observadas"], name="Observado", line=dict(color=CATEGORICA[0]))
    fig.add_scatter(x=list(p["mes"]) + list(p["mes"][::-1]), y=list(p["limite_superior"]) + list(p["limite_inferior"][::-1]),
                    fill="toself", fillcolor="rgba(235,104,52,0.15)", line=dict(width=0), mode="lines",
                    name="Faixa regional de 80%" if r.regiao else "Soma das faixas regionais",
                    hoverinfo="skip")
    fig.add_scatter(x=p["mes"], y=p["previsao"], name="Previsão", line=dict(color=CATEGORICA[1], width=3))
    if regiao != "Santa Catarina" and len(p):
        fig.add_hline(y=float(p["limiar_pico"].iloc[0]), line_dash="dot", line_color="#52514e",
                      annotation_text="patamar de pico (P75 dos últimos 12 meses)", annotation_position="top left")
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h", y=-0.15),
                      yaxis_title="denúncias por mês", title=f"{rotulo}: histórico e previsão de {inicio:%m/%Y} a {fim:%m/%Y}")
    st.plotly_chart(fig, width="stretch")

    por_regiao = pd.DataFrame(metricas["por_regiao"])
    if r.regiao:
        selecionada = por_regiao[por_regiao["regiao"].eq(r.regiao)]
        if selecionada.empty:
            st.info("Erro histórico indisponível para esta região.")
        else:
            erro = selecionada.iloc[0]
            mae, ingenua = erro["mae_movel_modelo"], erro["mae_movel_ingenua"]
            st.markdown(f"**Quanto a previsão erra na {rotulo}?** No teste histórico, ela ficou, em média, "
                        f"**{formatar_numero(mae, 1)} denúncias por mês** distante do observado. "
                        f"Repetir o mesmo mês do ano anterior errou {formatar_numero(ingenua, 1)}.")
            m = st.columns(3)
            m[0].metric("Erro médio mensal no teste", formatar_numero(mae, 1),
                        delta=f"{formatar_numero(mae - ingenua, 1)} vs. ano anterior", delta_color="inverse")
            m[1].metric("Erro em 2025", formatar_numero(erro["mae_modelo"], 1))
            m[2].metric("Meses de 2025 dentro da faixa", f"{formatar_numero(100 * erro['cobertura_intervalo_80_2025'], 0)}%")
            if mae >= ingenua:
                st.info("Neste recorte, o modelo não superou repetir o ano anterior no teste móvel. "
                        "Use o calendário como indicação e revise o reforço antes de mobilizar recursos.")
    else:
        retro = metricas["retroteste_movel"]
        st.markdown("**Quanto a previsão erra?** Em média entre as sete regiões, ficou "
                    f"**{formatar_numero(retro['mae_modelo'], 1)} denúncias por mês e região** distante do observado. "
                    f"Repetir o ano anterior errou {formatar_numero(retro['mae_ingenua'], 1)}. "
                    "Esse número não é o erro do total estadual.")
        st.dataframe(pd.DataFrame({
            "Região": por_regiao["regiao"],
            "Erro mensal do modelo": por_regiao["mae_movel_modelo"].map(lambda v: formatar_numero(v, 1)),
            "Erro pelo ano anterior": por_regiao["mae_movel_ingenua"].map(lambda v: formatar_numero(v, 1))}),
            hide_index=True, width="stretch")
    st.caption(f"Erro absoluto médio em {descrever_retroteste(metricas.get('retroteste_movel'))}. "
               "É uma média histórica de erros, não uma margem garantida para cada mês futuro.")
    st.caption("O SINAN mensal testado na #53 não trouxe ganho consistente e ficou fora da previsão publicada; "
               "o modelo atual preserva o SINAN anual. A comparação está na página Previsibilidade.")

    st.markdown("#### Calendário das Unidades Móveis")
    if vis.empty:
        st.caption("Nenhum mês previsto acima do patamar de pico neste recorte. As orientações mensais aparecem abaixo.")
    else:
        tabela = vis.pivot_table(index="regiao", columns=vis["mes_pico"].dt.strftime("%m/%Y"), values="demanda_prevista",
                                 aggfunc="sum")
        fig = go.Figure(go.Heatmap(z=tabela.values, x=tabela.columns, y=tabela.index, colorscale="Oranges",
                                   hovertemplate="%{y}, %{x}: %{z:.0f} denúncias previstas<extra></extra>",
                                   colorbar=dict(title="previstas")))
        fig.update_layout(height=80 + 40 * len(tabela), margin=dict(l=10, r=10, t=30, b=10),
                          title="Meses de pico previstos (célula vazia = sem pico)")
        st.plotly_chart(fig, width="stretch")
        st.dataframe(vis.sort_values(["mes_pico", "regiao"]).assign(
            mes_pico=lambda d: d["mes_pico"].dt.strftime("%m/%Y"), mes_envio=lambda d: d["mes_envio"].dt.strftime("%m/%Y"))[
            ["regiao", "mes_envio", "mes_pico", "demanda_prevista", "limiar_pico"]].rename(columns={
                "regiao": "Região", "mes_envio": "Enviar em", "mes_pico": "Pico previsto em",
                "demanda_prevista": "Denúncias previstas", "limiar_pico": "Patamar de pico"}),
            column_config={c: st.column_config.NumberColumn(format="%.0f") for c in ("Denúncias previstas", "Patamar de pico")},
            hide_index=True, width="stretch")
        st.caption("Pico: previsão acima do percentil 75 dos últimos 12 meses da própria região. O envio é planejado um "
                   "mês antes. A base mede denúncias, não exames realizados.")
    st.markdown("#### O que fazer em cada mês")
    acoes = orientacoes(prev, cal, r.regiao)
    acoes["Mês"] = acoes["Mês"].dt.strftime("%m/%Y")
    st.dataframe(acoes, column_config={"Denúncias previstas": st.column_config.NumberColumn(format="%.0f"),
                                     "Orientação no cenário": st.column_config.TextColumn(width="large")},
                 hide_index=True, width="stretch")
    st.caption("O envio preventivo segue o calendário publicado: um mês antes do pico. Inclui envios anteriores "
               "ao início da previsão; nessas linhas não há demanda prevista disponível. Meses sem pico pedem "
               "acompanhamento, sem pressupor ausência de violência. Confirme equipe e disponibilidade: o calendário "
               "é indicativo, não otimiza frota ou rotas e mede denúncias, não exames.")
