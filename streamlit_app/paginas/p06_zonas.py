"""Zonas prioritárias: zonas de demanda (#32) cruzadas com o tempo até a perícia e com o indício de
subnotificação (#54)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from streamlit_app.components import ficha
from streamlit_app.components import narrativa as nv
from streamlit_app.components.mapa import camada_pci, coropletico
from streamlit_app.components.publico import ROTULO, atual
from streamlit_app.config import CATEGORICA
from streamlit_app.data_loader import (carregar_cenarios, carregar_complementares, carregar_malha_simplificada,
                                       carregar_subnotificacao, carregar_zonas_prioritarias)
from streamlit_app.utils.formatters import formatar_numero

PRIORIDADE = {"Alta": "#c0392b", "Média": "#eda100", "Baixa": "#9ec5f4"}
CASOS = {"total": ("casos_periodo", "populacao_alvo"), "criancas": ("casos_criancas_adolescentes", "populacao_criancas_adolescentes"),
         "idosos": ("casos_idosos", "populacao_idosos")}


def _indicio_nas_zonas(publico: str) -> None:
    """O indício se concentra nas zonas de prioridade alta? Teste exato de Fisher publicado pela #54."""
    sub = carregar_subnotificacao()
    if sub.get("erro"):
        return
    testes = {p: sub["metricas"]["cruzamento_zonas"][p]["qualquer_indicio"]
              for p in (("criancas", "idosos") if publico == "total" else (publico,))}
    frases = [f"{ROTULO[p].lower()}: {f['zona_alta_com_indicio']} de "
              f"{f['zona_alta_com_indicio'] + f['zona_alta_sem_indicio']} municípios das zonas de prioridade alta e "
              f"{f['outras_com_indicio']} de {f['outras_com_indicio'] + f['outras_sem_indicio']} das demais (Fisher p = "
              f"{formatar_numero(f['p_fisher'], 2)})" for p, f in testes.items()]
    concentra = all(f["p_fisher"] < 0.05 for f in testes.values())
    nv.evidencia("indicio_subnotificacao", "municípios com indício, " + "; ".join(frases) + ". "
                 + ("O indício se concentra nas zonas de prioridade alta." if concentra else
                    "O indício **não se concentra** nas zonas de prioridade alta: é um critério a mais, não o mesmo."))


def render() -> None:
    r = atual()
    nv.cabecalho("Zonas prioritárias", "Zonas de demanda e prioridade por taxa × tempo até a perícia.")
    ficha.render(atual())
    z, cen, comp = carregar_zonas_prioritarias(), carregar_cenarios(), carregar_complementares()
    malha = carregar_malha_simplificada()
    if z.get("erro") or not malha:
        st.warning("Zonas indisponíveis: rode `python -m modelagem.zonas_prioritarias`.")
        return
    zonas, mun = z["zonas"].copy(), z["municipios"].copy()
    mun["cod_ibge"] = mun["cod_ibge"].astype(str)
    alta = zonas[zonas["prioridade"].eq("Alta")]
    m = z["metricas"]["metricas"]
    nv.destaques([("Zonas", formatar_numero(len(zonas)), None),
                  ("Prioridade alta", ", ".join(alta["zona_nome"].str.replace(r"^Zona \d+\s*\S\s*", "", regex=True)) or "—",
                   "Taxa acima da média do estado e tempo até a perícia acima da média."),
                  ("Estabilidade entre anos (ARI mín.)", formatar_numero(m["ari_min_anos"], 2), "1 = mesmas zonas em todos os anos."),
                  ("Municípios foco", formatar_numero(int(mun["municipio_foco"].sum())), "Taxa acima da média e a mais de 1 h da PCI.")])

    c1, c2 = st.columns([3, 1])
    cor = c2.radio("Colorir por", ["Prioridade da zona", "Zona"], key="zonas_cor")
    marcar_foco = c2.checkbox("Municípios foco", value=True, key="zonas_foco",
                              help="Taxa acima da média e a mais de 1 h da PCI.")
    marcar_lisa = c2.checkbox("Bolsões Alto-Alto (LISA)", value=False, key="zonas_lisa")
    indicio = ficha.indicio(r.publico)
    marcar_indicio = indicio is not None and c2.checkbox(
        "Indício de subnotificação", value=False, key="zonas_indicio",
        help="Saúde (SINAN) e Disque 100 em proporções muito diferentes da do município típico, ou registro baixo "
             "nos dois canais. Aponta onde olhar, não quantos casos faltam.")
    mostrar_pci = c2.checkbox("Unidades da Polícia Científica", value=True, key="zonas_pci")
    if r.regiao:
        mun = mun[mun["regiao"].eq(r.regiao)]
    mun = mun.reset_index(drop=True)
    hover = (mun["municipio"] + "<br>" + mun["zona_nome"] + " · prioridade " + mun["prioridade_zona"] + "<br>Taxa suavizada: "
             + mun["taxa_suavizada_100mil"].round(0).astype(int).astype(str) + " por 100 mil · "
             + mun["minutos"].round(0).astype(int).astype(str) + " min até a PCI")
    if indicio is not None:
        mun = mun.merge(indicio, on="cod_ibge", how="left")
        hover = hover + "<br>" + mun["texto_indicio"].fillna("")
    pontos = []
    if ficha.destaque(r.cod_ibge):
        pontos.append(ficha.destaque(r.cod_ibge))
    if mostrar_pci and not cen.get("erro"):
        pontos.append(camada_pci(cen["unidades"]))
    if marcar_foco:
        f = mun[mun["municipio_foco"]]
        pontos.append({"lat": f["lat"], "lon": f["lon"], "texto": f["municipio"], "nome": "Município foco",
                       "cor": "#4a3aa7", "tamanho": 7})
    if marcar_lisa and not comp.get("erro"):
        l = comp["lisa"][comp["lisa"]["publico"].eq(r.publico) & comp["lisa"]["classe_lisa"].eq("Alto-Alto")]
        l = l.merge(mun[["cod_ibge", "lat", "lon"]], on="cod_ibge")
        pontos.append({"lat": l["lat"], "lon": l["lon"], "texto": l["municipio"], "nome": "Alto-Alto (p < 0,05)",
                       "cor": "#6b0f1a", "tamanho": 10})
    if marcar_indicio:
        s = mun[mun["tem_indicio"].fillna(False).astype(bool)]
        pontos.append({"lat": s["lat"], "lon": s["lon"], "texto": s["municipio"] + "<br>" + s["texto_indicio"],
                       "nome": "Indício de subnotificação", "cor": "#0b7a75", "tamanho": 8})
    if cor == "Prioridade da zona":
        fig = coropletico(mun, malha, "prioridade_zona", rotulo="", hover=hover, cores=PRIORIDADE, pontos=pontos)
    else:
        nomes = sorted(mun["zona_nome"].unique())
        fig = coropletico(mun, malha, "zona_nome", rotulo="", hover=hover,
                          cores={n: CATEGORICA[i % len(CATEGORICA)] for i, n in enumerate(nomes)}, pontos=pontos)
    c1.plotly_chart(fig, width="stretch", config={"scrollZoom": True})

    # Denúncias e taxa de cada zona para o público escolhido (as zonas e a prioridade são as da #32, fixas).
    todos = z["municipios"]
    casos_col, pop_col = CASOS[r.publico]
    por_zona = todos.groupby("zona_nome").agg(casos_pub=(casos_col, "sum"), pop_pub=(pop_col, "sum"))
    por_zona["taxa_pub"] = por_zona["casos_pub"] / (por_zona["pop_pub"] * 5) * 1e5
    taxa_estado = por_zona["casos_pub"].sum() / (por_zona["pop_pub"].sum() * 5) * 1e5
    por_zona["razao_pub"] = por_zona["taxa_pub"] / taxa_estado
    zonas = zonas.drop(columns=["casos", "taxa_100mil", "razao_taxa_estadual", "populacao_alvo"]).merge(
        por_zona.rename(columns={"casos_pub": "casos", "taxa_pub": "taxa_100mil", "razao_pub": "razao_taxa_estadual",
                                 "pop_pub": "populacao_alvo"}), left_on="zona_nome", right_index=True)
    colunas = ["zona_nome", "prioridade", "municipios", "populacao_alvo", "casos", "taxa_100mil", "razao_taxa_estadual",
               "minutos_medio_por_caso", "pct_casos_acima_60min", "anos_mesma_prioridade", "municipios_foco"]
    if indicio is not None:
        com = todos.assign(cod_ibge=todos["cod_ibge"].astype(str)).merge(indicio, on="cod_ibge", how="left")
        zonas["municipios_indicio"] = zonas["zona_nome"].map(
            com.groupby("zona_nome")["tem_indicio"].sum()).fillna(0).astype(int)
        colunas.append("municipios_indicio")
    st.markdown(f"#### As zonas · {r.rotulo_publico.lower()}")
    st.caption("A prioridade de cada zona foi definida com os três públicos juntos; denúncias e taxa abaixo são do "
               "público escolhido.")
    st.dataframe(zonas.sort_values("indice_prioridade", ascending=False)[colunas].rename(columns={
            "zona_nome": "Zona", "prioridade": "Prioridade", "municipios": "Municípios", "populacao_alvo": "População do público",
            "casos": "Denúncias 2021–2025", "taxa_100mil": "Taxa por 100 mil/ano", "razao_taxa_estadual": "Taxa / estado",
            "minutos_medio_por_caso": "Minutos por caso", "pct_casos_acima_60min": "% a mais de 1 h",
            "anos_mesma_prioridade": "Anos com a mesma prioridade", "municipios_foco": "Municípios foco",
            "municipios_indicio": "Municípios com indício de subnotificação"}),
        column_config={c: st.column_config.NumberColumn(format="%.1f") for c in (
            "Taxa por 100 mil/ano", "Taxa / estado", "Minutos por caso", "% a mais de 1 h")} |
        {"População do público": st.column_config.NumberColumn(format="%d")}, hide_index=True, width="stretch")

    fig = go.Figure()
    for p, c in PRIORIDADE.items():
        d = zonas[zonas["prioridade"].eq(p)]
        fig.add_scatter(x=d["razao_tempo_estadual"], y=d["razao_taxa_estadual"], mode="markers+text", name=p,
                        text=d["zona_nome"].str.replace(r"^Zona \d+\s*\S\s*", "", regex=True), textposition="top center",
                        marker=dict(size=10 + d["casos"] / d["casos"].max() * 30 if len(d) else 10, color=c))
    fig.add_hline(y=1, line_dash="dot", line_color="#898781")
    fig.add_vline(x=1, line_dash="dot", line_color="#898781")
    fig.update_layout(height=360, margin=dict(l=10, r=10, t=30, b=10), xaxis_title="tempo até a perícia / média do estado",
                      yaxis_title="taxa de denúncias / média do estado", title=f"Taxa de {r.rotulo_publico.lower()} × tempo até a perícia (tamanho = denúncias)")
    st.plotly_chart(fig, width="stretch")

    nv.evidencia("zonas_kmeans", "zonas que se repetem em todos os anos de 2021 a 2025.")
    nv.evidencia("zonas_densidade", "deixam muitos municípios sem zona.")
    _indicio_nas_zonas(r.publico)
    with st.expander("Como o número de zonas foi escolhido", expanded=False):
        sk = z["selecao_k"]
        fig = go.Figure()
        fig.add_scatter(x=sk["k"], y=sk["silhouette"], name="Silhouette", mode="lines+markers")
        fig.add_scatter(x=sk["k"], y=sk["ari_min_anos"], name="ARI mínimo entre anos", mode="lines+markers")
        fig.add_scatter(x=sk["k"], y=sk["ari_bootstrap"], name="ARI em reamostragem", mode="lines+markers")
        fig.add_hline(y=0.8, line_dash="dot", annotation_text="estabilidade mínima (0,80)")
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), xaxis_title="número de zonas (K)",
                          legend=dict(orientation="h", y=-0.25))
        st.plotly_chart(fig, width="stretch")
        st.caption("Escolhido o maior K que continua estável entre anos e na reamostragem; mais zonas dão rotas mais "
                   "finas, até o ponto em que deixam de se repetir.")
