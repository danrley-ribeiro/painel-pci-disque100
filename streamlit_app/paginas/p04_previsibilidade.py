"""Previsibilidade: variação da demanda e os métodos de série temporal no mesmo retroteste."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from streamlit_app.components import narrativa as nv
from streamlit_app.components.publico import atual, regional
from streamlit_app.components.sus_disque100 import comparacao_temporal
from streamlit_app.data_loader import carregar_complementares, carregar_previsao, carregar_registro_modelos
from streamlit_app.utils.formatters import descrever_retroteste, formatar_numero

ORDEM = ["conjunto", "nivel_dia_util", "theta", "xgboost", "ets", "sarima", "prophet", "ingenua"]
CURTO = {"conjunto": "Conjunto escolhido", "nivel_dia_util": "Nível por dia útil", "theta": "Theta", "xgboost": "XGBoost",
         "ets": "ETS amortecido", "sarima": "SARIMA", "prophet": "Prophet", "ingenua": "Ingênua (ano anterior)"}
COR_SELO = {"sustenta a decisão": "#1baf7a", "pouco conclusivo": "#eda100", "referência": "#898781", "descartado": "#e34948"}


def render() -> None:
    r, legenda = regional(atual())
    nv.cabecalho("Previsibilidade da demanda", "Quanto a demanda varia e quanto cada método de série temporal consegue antecipar.")
    st.caption(legenda)
    previsao = carregar_previsao()
    retroteste = descrever_retroteste(None if previsao.get("erro") else previsao["metricas"]["metricas"]["retroteste_movel"])
    comparacao_temporal(r, retroteste)
    comp, reg = carregar_complementares(), carregar_registro_modelos()
    if comp.get("erro"):
        st.warning("Rode `python -m modelagem.analises_complementares` para gerar as séries comparadas.")
        return
    imp = comp["imprevisibilidade"]
    regiao = r.regiao or "Santa Catarina"
    linhas_recorte = imp[imp["publico"].eq(r.publico) & imp["regiao"].eq(regiao)]
    if linhas_recorte.empty:
        st.info("Indicadores de variação indisponíveis para este recorte.")
        return
    linha = linhas_recorte.iloc[0]
    metodos = comp["metricas"]["series"]["metodos"][r.publico]

    k = st.columns(4)
    k[0].metric("Crescimento do patamar", f"{formatar_numero(linha['razao_patamar'], 1)}×",
                help=f"Média mensal de {linha['ultimo_ano_completo']} sobre a de {linha['primeiro_ano']}.")
    k[1].metric("Oscilação nos últimos 12 meses", f"{formatar_numero(100 * linha['cv_12m'], 0)}%",
                help="Coeficiente de variação: desvio-padrão sobre a média mensal.")
    k[2].metric("Erro planejando pelo ano anterior", f"{formatar_numero(100 * linha['erro_relativo_ingenua'], 0)}%",
                help=f"Erro absoluto médio da previsão ingênua sobre a média observada, {retroteste}.")
    k[3].metric("Erro com o modelo", f"{formatar_numero(100 * linha['erro_relativo_modelo'], 0)}%",
                delta=f"{formatar_numero(100 * linha['reducao_erro'], 0)}% de redução", delta_color="normal")

    st.markdown("#### Métodos de série temporal no mesmo teste")
    st.caption(f"Comparação média das sete regiões para o público escolhido. Cada método foi testado em {retroteste}, só com o que já se sabia. "
               "Fases: A (crescimento), B (transição), C (estável).")
    linhas = []
    for m in ORDEM:
        if m == "prophet":
            info = reg["modelos"].get("serie_prophet")
            if info and r.publico == "total":
                linhas.append({"metodo": m, "razao": info["resultado"]["razao"], "A": float("nan"), "B": float("nan"), "C": float("nan"),
                               "selo": info["selo"]})
            continue
        dado = metodos[m]
        info = reg["modelos"].get(f"serie_{m}", {})
        linhas.append({"metodo": m, "razao": dado["razao"], **dado["por_fase"], "selo": info.get("selo", "referência")})
    tab = pd.DataFrame(linhas)
    c1, c2 = st.columns([3, 2])
    fig = go.Figure(go.Bar(x=tab["razao"], y=tab["metodo"].map(CURTO), orientation="h",
                           marker_color=tab["selo"].map(COR_SELO),
                           text=[formatar_numero(v, 2) for v in tab["razao"]], textposition="outside",
                           hovertemplate="%{y}: razão %{x:.2f}<extra></extra>"))
    fig.add_vline(x=1, line_dash="dash", line_color="#52514e")
    fig.update_layout(height=360, margin=dict(l=10, r=30, t=30, b=10), yaxis=dict(autorange="reversed"),
                      xaxis_title="erro do método / erro da ingênua", title="Erro relativo no retroteste")
    c1.plotly_chart(fig, width="stretch")
    with c2:
        fase = lambda col: tab[col].map(lambda v: "—" if pd.isna(v) else formatar_numero(v, 2))  # noqa: E731
        st.dataframe(pd.DataFrame({"Método": tab["metodo"].map(CURTO), "A": fase("A"), "B": fase("B"), "C": fase("C"),
                                   "Confiabilidade": tab["selo"].map(nv.CONFIABILIDADE)}),
                     hide_index=True, width="stretch")
        st.caption("Abaixo de 1 = erra menos que repetir o ano anterior. Verde: confiável; amarelo: indicativo (perde "
                   "em alguma fase). O Prophet vem do teste publicado da previsão.")
    nv.evidencia("serie_conjunto", "erra menos que planejar pelo ano anterior nas três fases.")
    with st.expander("Detalhes técnicos dos métodos", expanded=False):
        for m in ("serie_sarima", "serie_ets", "serie_theta", "serie_prophet", "serie_xgboost"):
            info = reg["modelos"].get(m)
            if info:
                st.markdown(f"**{info['modelo']}** {nv.selo(info['selo'])}", unsafe_allow_html=True)
                st.caption(info["nota_auditoria"])

    st.markdown("#### Por região")
    tabela = imp[imp["publico"].eq(r.publico)].copy()
    st.dataframe(pd.DataFrame({
        "Região": tabela["regiao"], "Crescimento do patamar (×)": tabela["razao_patamar"],
        "Oscilação 12 meses (%)": 100 * tabela["cv_12m"], "Erro pelo ano anterior (%)": 100 * tabela["erro_relativo_ingenua"],
        "Erro do modelo (%)": 100 * tabela["erro_relativo_modelo"], "Erro reduzido (%)": 100 * tabela["reducao_erro"],
        "Meses de 2025 fora do intervalo": tabela["meses_2025_fora_intervalo"].astype(str) + " de " + tabela["meses_2025"].astype(str),
        "Largura do intervalo (%)": 100 * tabela["largura_relativa_intervalo"]}),
        column_config={c: st.column_config.NumberColumn(format="%.1f") for c in (
            "Crescimento do patamar (×)", "Oscilação 12 meses (%)", "Erro pelo ano anterior (%)", "Erro do modelo (%)",
            "Erro reduzido (%)", "Largura do intervalo (%)")}, hide_index=True, width="stretch")
    st.caption("Uma mudança no registro do Disque 100 pode mudar o patamar sem aviso. Na linha Santa Catarina, "
               "os indicadores usam a soma regional; ela pode repetir denúncias entre regiões, e a faixa somada "
               "não tem cobertura estadual de 80% validada.")
