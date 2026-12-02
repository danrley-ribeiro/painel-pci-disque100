"""Apresentação das saídas da #53, sem recalcular a análise na página."""

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from streamlit_app.config import CATEGORICA
from streamlit_app.data_loader import carregar_sus_disque100
from streamlit_app.utils.formatters import formatar_numero

METODOS = {"ingenua": "Repetir o ano anterior", "sem_sinan": "Modelo sem SINAN",
           "sinan_anual": "Modelo publicado (SINAN anual)",
           "sinan_anual_harmonizado": "Controle anual com os mesmos públicos",
           "sinan_mensal_3m": "Experimento com SINAN mensal (atraso de 3 meses)"}


# Mês do SINAN com menos que esta fração da mediana mensal do próprio ano é tratado como registro incompleto
# (em dez/2024 e dez/2025 a base da DIVE traz de 17% a 26% da mediana; os demais meses ficam acima de 65%).
FRACAO_MES_INCOMPLETO = 0.5


def meses_sinan_incompletos(serie):
    """Total estadual do SINAN por mês e os meses abaixo de `FRACAO_MES_INCOMPLETO` da mediana do ano."""
    total = serie.groupby("mes")["notificacoes_sinan"].sum()
    mediana = total.groupby(total.index.year).transform("median")
    return total[total < FRACAO_MES_INCOMPLETO * mediana]


def _br(serie, decimais=2):
    """Números com vírgula, como no resto do painel."""
    return serie.map(lambda v: "—" if pd.isna(v) else formatar_numero(v, decimais))


def comparacao_temporal(recorte, retroteste):
    """`retroteste`: texto das origens e do horizonte, o mesmo teste da #31."""
    st.markdown("#### SINAN e Disque 100 no tempo")
    dados = carregar_sus_disque100()
    if dados.get("erro"):
        st.warning("Comparação SINAN indisponível. Gere as saídas com `python -m modelagem.sus_disque100`.")
        with st.expander("Detalhes da indisponibilidade"):
            st.caption(dados["erro"])
        return
    serie = dados["series"]
    serie = serie[serie["publico"].eq(recorte.publico) & serie["ano_completo_comum"]].copy()
    incompletos = meses_sinan_incompletos(serie)
    if recorte.regiao:
        serie = serie[serie["regiao"].eq(recorte.regiao)]
    if serie.empty:
        st.info("Sem anos completos em comum para este recorte.")
        return
    regioes = sorted(serie["regiao"].unique())
    fig = make_subplots(rows=(len(regioes) + 1) // 2 if len(regioes) > 1 else 1,
                        cols=2 if len(regioes) > 1 else 1, subplot_titles=[f"Região de {x}" for x in regioes],
                        vertical_spacing=.09 if len(regioes) > 1 else .1)
    for i, regiao in enumerate(regioes):
        df = serie[serie["regiao"].eq(regiao)].sort_values("mes")
        for col, nome, cor in (("denuncias_observadas", "Denúncias periciais — Disque 100", CATEGORICA[0]),
                                ("notificacoes_sinan", "Notificações — SINAN", CATEGORICA[1])):
            fig.add_trace(go.Scatter(x=df["mes"], y=df[col], name=nome, legendgroup=col, showlegend=i == 0,
                                    line=dict(color=cor), hovertemplate="%{x|%m/%Y}: %{y:.0f}<extra>%{fullData.name}</extra>"),
                          row=i // 2 + 1 if len(regioes) > 1 else 1, col=i % 2 + 1 if len(regioes) > 1 else 1)
    fig.update_layout(height=850 if len(regioes) > 1 else 350, margin=dict(t=35, b=65, l=15, r=15),
                      legend=dict(orientation="h", y=-.08))
    fig.update_yaxes(title_text="Registros/mês", rangemode="tozero")
    st.plotly_chart(fig, width="stretch")
    st.caption(f"{recorte.rotulo_publico} · anos completos em comum: "
               f"{serie['mes'].dt.year.min()}–{serie['mes'].dt.year.max()}. "
               "SINAN: mês da notificação e município de residência; Disque 100: mês de cadastro e local da violação. "
               "São registros diferentes: os volumes não são somáveis nem representam casos vinculados.")
    if not recorte.regiao:
        st.caption("Santa Catarina: comparação das sete regiões, sem somá-las como total estadual deduplicado.")
    if len(incompletos):
        meses = " e ".join(f"{m:%m/%Y}" for m in incompletos.index)
        valores = " e ".join(formatar_numero(v) for v in incompletos)
        st.info(f"O SINAN de {meses} veio incompleto da DIVE: {valores} notificações no estado, menos da metade "
                "da mediana mensal do ano. A queda no fim dessas séries é falta de registro na base, não queda de "
                "casos, e também pesa no índice sazonal de dezembro e no experimento com o SINAN mensal.")

    st.markdown("**A Saúde melhorou a previsão?**")
    st.write("No experimento principal da #53, o SINAN mensal não trouxe melhora consistente entre os públicos. "
             "A previsão e o calendário continuam usando o modelo publicado, que já inclui SINAN anual.")
    met = dados["erros"]
    met = met[met["publico"].eq(recorte.publico) & met["janela"].eq("movel")
              & met["regiao"].eq(recorte.regiao or "Média simples regional") & met["metodo"].isin(METODOS)]
    if met.empty:
        st.info("Métricas do experimento indisponíveis para este recorte.")
    else:
        st.dataframe(pd.DataFrame({"Método": met["metodo"].map(METODOS),
                                   "Erro médio (denúncias/mês)": _br(met["mae"]),
                                   "Erro / erro do ano anterior": _br(met["razao_ingenua"])}),
                     hide_index=True, width="stretch")
    st.caption(f"Teste em {retroteste}. "
               + (f"Valores de {recorte.regiao}." if recorte.regiao else "Valores médios por região, não erro de um total estadual.")
               + " Erro menor é melhor; razão abaixo de 1 supera repetir o mesmo mês do ano anterior.")
    with st.expander("Relação temporal, sazonalidade e limites do experimento"):
        corr = dados["correlacoes"]
        corr = corr[corr["publico"].eq(recorte.publico) & corr["transformacao"].eq("diferenca_12m")
                    & corr["defasagem_meses"].eq(0) & corr["regiao"].isin(regioes)]
        st.dataframe(pd.DataFrame({"Região": corr["regiao"], "Pearson": _br(corr["pearson"]),
                                   "Spearman": _br(corr["spearman"]), "Meses comparados": corr["n_pares"]}),
                     hide_index=True, width="stretch")
        st.caption("Relação entre mudanças frente ao mesmo mês do ano anterior, sem defasagem. "
                   "Correlação não demonstra causalidade nem garante que uma fonte antecipe a outra.")
        saz = dados["sazonalidade"]
        saz = saz[saz["publico"].eq(recorte.publico) & saz["regiao"].isin(regioes)]
        st.dataframe(pd.DataFrame({"Região": saz["regiao"],
                                   "Fonte": saz["fonte"].map({"notificacoes_sinan": "SINAN",
                                                              "denuncias_observadas": "Disque 100"}),
                                   "Mês": saz["mes_ano"], "Índice sazonal": _br(saz["indice"]), "Anos": saz["anos"]}),
                     hide_index=True, width="stretch")
        st.caption("Índice sazonal: mês dividido pela média do próprio ano, depois média entre anos completos; "
                   "1 representa o nível médio. Diferenças em férias não comprovam efeito do calendário escolar.")
        ics = dados["metricas"]["intervalos_ganho"].get(recorte.publico, [])
        ic = next((v for v in ics if v["metodo"] == "sinan_mensal_3m"
                   and v["referencia"] == "sinan_anual_harmonizado"), None)
        if ic:
            st.caption("Ganho médio regional da mensal contra o controle anual harmonizado: "
                       f"{formatar_numero(ic['ganho_mae'], 2)} denúncia/mês; intervalo de 95%: "
                       f"[{formatar_numero(ic['ic95_inferior'], 2)}; {formatar_numero(ic['ic95_superior'], 2)}]. "
                       "Essa incerteza se refere à média regional do público, não a uma região isolada.")
        st.caption("O atraso mensal de três meses é uma hipótese. A fonte não fornece versões históricas para "
                   "reconstituir a disponibilidade real em cada previsão. O controle anual harmonizado usa a mesma "
                   "coleta e as mesmas idades da mensal; o anual publicado preserva a referência da #31. "
                   "O teste é retrospectivo e não autoriza escolher a variante de menor erro automaticamente.")
