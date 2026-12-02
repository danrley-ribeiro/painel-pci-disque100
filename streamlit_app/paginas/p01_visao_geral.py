"""Visão geral: volume de denúncias periciais e os principais resultados da análise."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from streamlit_app import consultas
from streamlit_app.components import ficha
from streamlit_app.components import narrativa as nv
from streamlit_app.components.publico import atual
from streamlit_app.config import CATEGORICA
from streamlit_app.data_loader import (carregar_cenarios, carregar_complementares, carregar_previsao,
                                       carregar_zonas_prioritarias)
from streamlit_app.utils.formatters import formatar_numero


def render() -> None:
    r = atual()
    nv.cabecalho("Visão geral", "Denúncias com indício de crime que pede perícia, envolvendo crianças, adolescentes e idosos em SC.")
    ficha.render(r)
    anual = consultas.anual(r.publico, r.regiao, r.cod_ibge)
    completos = anual[anual["semestres"].eq(2)]
    inicio, fim = completos.iloc[0], completos.iloc[-1]

    cen = carregar_cenarios()
    k = st.columns(4)
    k[0].metric(f"Denúncias periciais {int(inicio['ano'])}–{int(fim['ano'])}", formatar_numero(completos["periciais"].sum()),
                help="Denúncias únicas com indício de crime contra a integridade física (inclui maus-tratos e tortura) "
                     "ou crime sexual: o recorte que gera exame pericial.")
    k[1].metric("Com indício pericial",
                f"{formatar_numero(100 * completos['periciais'].sum() / completos['denuncias'].sum(), 0)}%",
                help="Uma denúncia com várias violações entra se ao menos uma pede perícia. As demais ficam com a rede "
                     "de proteção social (CRAS, CREAS, Conselho Tutelar).")
    acesso = ficha.acesso_publico(r)
    if acesso is not None and len(acesso):
        longe = acesso[acesso["minutos_atual"] > 60]
        k[2].metric("Denúncias/ano a mais de 1 h", formatar_numero(longe["casos_ano"].sum(), 0),
                    help=f"Média de 2021 a 2025 de {r.rotulo_publico.lower()} em municípios a mais de 1 h de carro da "
                         "unidade da Polícia Científica mais próxima (OSRM, a partir da sede).")
        k[3].metric("Municípios a mais de 1 h", formatar_numero(len(longe)),
                    help=f"{formatar_numero(longe['pop'].sum())} pessoas do público moram neles.")
    base = None
    if not cen.get("erro"):
        base = cen["resumo"][cen["resumo"]["cenario_id"].eq("sede|60|-|atual|n0|m0|r0")].iloc[0]

    fig = go.Figure()
    rot = anual["ano"].astype(int).astype(str).where(anual["semestres"].eq(2), anual["ano"].astype(int).astype(str) + " (1º sem.)")
    fig.add_bar(x=rot, y=anual["denuncias"] - anual["periciais"], name="Sem indício pericial (rede de proteção)",
                marker_color="#c9c7bd")
    fig.add_bar(x=rot, y=anual["periciais"], name="Com indício pericial", marker_color=CATEGORICA[0])
    fig.update_layout(barmode="stack", height=340, margin=dict(l=10, r=10, t=30, b=10), yaxis_title="denúncias",
                      title=f"Denúncias de {r.rotulo_publico.lower()} por ano · {r.rotulo_territorio}", legend=dict(orientation="h", y=-0.15),
                      xaxis=dict(type="category"))
    st.plotly_chart(fig, width="stretch")

    st.markdown("#### O que a análise indica")
    prev, zonas, comp = carregar_previsao(), carregar_zonas_prioritarias(), carregar_complementares()
    itens = []
    if not cen.get("erro"):
        rec = cen["resumo"][cen["resumo"]["cenario_id"].eq(cen["metricas"]["recomendacao"]["cenario_id"])].iloc[0]
        motivo = cen["metricas"]["recomendacao"]["frase"].split(": ", 1)[-1]
        st.success(f"**Cenário recomendado: {rec['cenario']}.** {motivo[:1].upper()}{motivo[1:]}",
                   icon=":material/local_shipping:")
        rec_acesso = ficha.acesso_publico(r, rec["cenario_id"])
        if rec_acesso is not None and acesso is not None and len(acesso):
            antes = acesso.loc[acesso["minutos_atual"] > 60, "casos_ano"].sum()
            depois = rec_acesso.loc[rec_acesso["minutos_efetivo"] > 60, "casos_ano"].sum()
            itens.append(("A mais de 1 h com o cenário", formatar_numero(depois, 0),
                          f"Denúncias/ano de {r.rotulo_publico.lower()} (média 2021–2025); hoje: {formatar_numero(antes, 0)}."))
    if not comp.get("erro"):
        imp = comp["imprevisibilidade"]
        sc = imp[imp["publico"].eq(r.publico) & imp["regiao"].eq("Santa Catarina")].iloc[0]
        itens.append(("Erro mensal da previsão", f"{formatar_numero(100 * sc['erro_relativo_modelo'], 0)}%",
                      f"Planejando pelo ano anterior: {formatar_numero(100 * sc['erro_relativo_ingenua'], 0)}%."))
    if not prev.get("erro"):
        cal = (prev if r.publico == "total" else prev.get(r.publico, prev))["calendario"]
        if len(cal):
            mes = pd.to_datetime(cal["mes_pico"]).min()
            itens.append(("Próximo pico previsto", f"{mes:%m/%Y}",
                          ", ".join(sorted(cal.loc[pd.to_datetime(cal["mes_pico"]).eq(mes), "regiao"]))))
    if not zonas.get("erro"):
        alta = zonas["zonas"][zonas["zonas"]["prioridade"].eq("Alta")]["zona_nome"]
        if len(alta):
            itens.append(("Zona de prioridade alta", alta.iloc[0].split(" ")[-1], ", ".join(alta)))
    if itens:
        nv.destaques(itens)

    c1, c2 = st.columns(2)
    with c1:
        mensal = consultas.mensal_estado(r.publico, r.regiao, r.cod_ibge)
        fig1 = go.Figure(go.Scatter(x=pd.to_datetime(mensal["mes"]), y=mensal["denuncias"], line=dict(color=CATEGORICA[0])))
        fig1.update_layout(height=280, margin=dict(l=10, r=10, t=30, b=10), title="Denúncias periciais por mês")
        st.plotly_chart(fig1, width="stretch")
    with c2:
        dive = consultas.dive_anual(r.regiao, r.cod_ibge)
        grupos = {"total": ("crianca", "adolescente", "idoso"), "criancas": ("crianca", "adolescente"), "idosos": ("idoso",)}[r.publico]
        saude = dive[dive["grupo_etario"].isin(grupos)].groupby("ano")["notificacoes"].sum()
        d100 = anual.set_index("ano")["periciais"]
        anos = [a for a in saude.index if a in d100.index and anual.set_index("ano").loc[a, "semestres"] == 2]
        if anos:
            fig2 = go.Figure()
            fig2.add_scatter(x=anos, y=saude.loc[anos], name="Notificações da saúde (DIVE)", mode="lines+markers",
                             line_color=CATEGORICA[1])
            fig2.add_scatter(x=anos, y=d100.loc[anos], name="Denúncias periciais (Disque 100)", mode="lines+markers",
                             line_color=CATEGORICA[0])
            fig2.update_layout(height=280, margin=dict(l=10, r=10, t=30, b=10), title="Disque 100 × notificações da saúde",
                               legend=dict(orientation="h", y=-0.2))
            st.plotly_chart(fig2, width="stretch")
    st.caption("Os 30 postos da Polícia Científica são mantidos; o painel indica onde e quando reforçar o atendimento com "
               "Unidades Móveis e escalas itinerantes.")
