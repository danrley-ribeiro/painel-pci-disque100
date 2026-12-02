"""Vítimas e perfil: grupos, suspeito, local, violações, crianças x idosos (#52) com o modo comparar públicos (#55),
perfis (Apriori) e denúncias sem grupo (XGBoost)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from streamlit_app import consultas
from streamlit_app.components import narrativa as nv
from streamlit_app.components.publico import Recorte, atual
from streamlit_app.config import CATEGORICA
from streamlit_app.data_loader import (carregar_classificacao_grupo, carregar_comparacao_publicos,
                                       carregar_complementares)
from streamlit_app.utils.formatters import formatar_numero


def _rotulo(texto: str) -> str:
    t = str(texto).replace("INTEGRIDADE>", "").replace("LIBERDADE>", "").replace(">", " › ")
    if t.endswith((" A", " O")):          # "FILHO A" -> "Filho(a)"
        t = t[:-2] + "(a)"
    return t.capitalize()


def _item(texto: str) -> str:
    """Item do Apriori sem o prefixo do campo ("violação=", "local=" ...)."""
    return " + ".join(_rotulo(i.split("=", 1)[-1]) for i in str(texto).split(" + "))


def _barras(df: pd.DataFrame, titulo: str, cor: str, total: int) -> go.Figure:
    d = df.sort_values("denuncias")
    fig = go.Figure(go.Bar(x=100 * d["denuncias"] / total, y=[_rotulo(v) for v in d["valor"]], orientation="h",
                           marker_color=cor, text=[f"{100 * v / total:.0f}%".replace(".", ",") for v in d["denuncias"]],
                           textposition="outside", hovertemplate="%{y}: %{x:.1f}% das denúncias<extra></extra>"))
    fig.update_layout(title=titulo, height=320, margin=dict(l=10, r=30, t=40, b=10), xaxis_title="% das denúncias periciais",
                      xaxis=dict(range=[0, 100 * d["denuncias"].max() / total * 1.25]))
    return fig


GRUPOS = {"criancas": "Crianças e adolescentes", "idosos": "Pessoas idosas"}   # rótulo do grupo nas saídas da #52
COR_GRUPO = {"criancas": CATEGORICA[0], "idosos": CATEGORICA[1]}
CATEGORIAS_LADO_A_LADO = 8


def _taxas_do_recorte(taxas: pd.DataFrame, r: Recorte) -> pd.DataFrame:
    """Denúncias por 100 mil de cada público, por ano: o estado ou a soma dos municípios do recorte."""
    if r.cod_ibge is None and r.regiao is None:
        return taxas[taxas["nivel"].eq("estado")]
    lista = consultas.municipios(r.regiao)
    codigos = {str(r.cod_ibge)} if r.cod_ibge else set(lista["cod_ibge"].astype(str))
    mun = taxas[taxas["nivel"].eq("municipio") & taxas["cod_ibge"].astype(str).isin(codigos)]
    soma = mun.groupby(["ano", "grupo_etario"], as_index=False)[["denuncias_unicas", "populacao_grupo"]].sum()
    soma["taxa_100mil"] = soma["denuncias_unicas"] / soma["populacao_grupo"] * 1e5
    return soma


def _lado_a_lado(freq: pd.DataFrame, residuos: pd.DataFrame, publico: str) -> None:
    """As categorias mais frequentes da dimensão nos dois públicos, em colunas vizinhas e na mesma ordem."""
    tabela = freq.pivot_table(index="categoria", columns="grupo_etario", values="percentual_validas", aggfunc="sum").fillna(0)
    ordem = tabela.max(axis=1).sort_values(ascending=False).head(CATEGORIAS_LADO_A_LADO).index[::-1]
    teto = float(tabela.loc[ordem].to_numpy().max()) * 1.3 or 1.0
    acima = residuos[residuos["destaque"] & residuos["residuo_padronizado_ajustado"].gt(0)]
    for coluna, (chave, grupo) in zip(st.columns(2), GRUPOS.items()):
        valores = tabela[grupo].reindex(ordem) if grupo in tabela else pd.Series(0.0, index=ordem)
        marcadas = set(acima.loc[acima["grupo_etario"].eq(grupo), "categoria"])
        fig = go.Figure(go.Bar(
            x=valores, y=[_rotulo(c) for c in ordem], orientation="h", marker_color=COR_GRUPO[chave],
            marker_opacity=[1.0 if c in marcadas else 0.4 for c in ordem],
            text=[f"{formatar_numero(v, 1)}%" for v in valores], textposition="outside",
            hovertemplate="%{y}: %{x:.1f}% das denúncias<extra></extra>"))
        fig.update_layout(title=grupo + (" · público do filtro" if publico == chave else ""), height=340,
                          margin=dict(l=10, r=30, t=40, b=10), xaxis_title="% das denúncias do público",
                          xaxis=dict(range=[0, teto]))
        coluna.plotly_chart(fig, width="stretch")
    st.caption("Barra cheia: categoria que aparece nesse público acima do esperado se os dois fossem iguais "
               "(resíduo padronizado de 1,96 ou mais). Barra clara: dentro ou abaixo do esperado.")


def _comparar(comp: dict, r: Recorte) -> None:
    """Modo comparar públicos (#55): uma dimensão por vez, os dois públicos lado a lado e o teste dela."""
    testes, sintese = comp["testes"], comp["sintese"]
    c1, c2 = st.columns([2, 3])
    recortes = list(testes["recorte"].unique())
    rotulos = testes.drop_duplicates("dimensao").sort_values("v_cramer", ascending=False).set_index("dimensao")["rotulo"]
    dimensao = c1.selectbox("Dimensão", list(rotulos.index), format_func=rotulos.get, key="vitimas_dimensao")
    recorte = c2.radio("Denúncias consideradas", recortes, horizontal=True, key="vitimas_recorte",
                       help="O recorte com indício penal fica mais perto do que chega à perícia.")
    t = testes[testes["recorte"].eq(recorte) & testes["dimensao"].eq(dimensao)].iloc[0]
    s = sintese[sintese["recorte"].eq(recorte) & sintese["dimensao"].eq(dimensao)].iloc[0]
    h = comp["hipoteses"][comp["hipoteses"]["dimensao"].eq(dimensao)].iloc[0]

    freq = comp["frequencias"]
    freq = freq[freq["recorte"].eq(recorte) & freq["dimensao"].eq(dimensao) & freq["tipo_contagem"].eq("denuncia_unica")]
    res = comp["residuos"]
    _lado_a_lado(freq, res[res["recorte"].eq(recorte) & res["dimensao"].eq(dimensao)], r.publico)

    alfa = float(comp["metricas"]["parametros"]["alfa"])
    with st.container(border=True):
        st.markdown(f"**Teste de hipótese · {t['rotulo']}**")
        st.caption(f"Hipótese nula: {h['hipotese_nula']} Alternativa: {h['hipotese_alternativa']}")
        m = st.columns(4)
        m[0].metric("Denúncias testadas", f"{formatar_numero(t['n_criancas'])} × {formatar_numero(t['n_idosos'])}",
                    help="Crianças e adolescentes × pessoas idosas, sem as denúncias com vítimas dos dois grupos.")
        m[1].metric("Qui-quadrado", formatar_numero(t["qui2"], 1), help=f"{int(t['gl'])} graus de liberdade.")
        m[2].metric("p ajustado (Holm)", "< 0,001" if t["p_holm"] < 0.001 else formatar_numero(t["p_holm"], 3),
                    help=f"Diferença sustentada quando fica abaixo de {formatar_numero(alfa, 2)}.")
        m[3].metric("V de Cramér", formatar_numero(t["v_cramer"], 2),
                    help="Tamanho da diferença, de 0 (públicos iguais) a 1. Com tantas denúncias o p sempre sai "
                         "pequeno: é o V que diz se a diferença importa.")
        st.markdown(f"**{s['situacao']}.** {s['resultado']} {s['resultado_direcional']}".strip())
        st.caption(f"Para a perícia: {s['leitura_pci']}")
        st.caption(f"Limite: {s['limitacao']}")

    conc = comp["concentracao"]
    ultimo = conc[conc["ano"].eq(conc["ano"].max())].set_index("grupo_etario")
    if all(g in ultimo.index for g in GRUPOS.values()):
        partes = [f"{formatar_numero(ultimo.loc[g, 'participacao_top_5_pct'], 0)}% das denúncias de {g.lower()} "
                  f"(Gini {formatar_numero(ultimo.loc[g, 'indice_gini'], 2)})" for g in GRUPOS.values()]
        st.caption(f"Concentração no território em {int(conc['ano'].max())}: os 5% de municípios com mais denúncias "
                   f"somam {partes[0]} e {partes[1]}.")


def _comparacao_publicos(r: Recorte) -> None:
    """Crianças x idosos (#52): efeito de cada dimensão, modo comparar públicos (#55) e taxas do recorte.

    Os testes valem para o estado; só as denúncias por 100 mil seguem a região e o município da barra lateral.
    """
    comp = carregar_comparacao_publicos()
    if comp.get("erro"):
        st.info("Comparação entre públicos ausente: rode `python -m modelagem.comparacao_publicos`.")
        return
    st.markdown("#### Crianças x idosos: no que as denúncias diferem")
    st.caption("Todas as denúncias de SC de 2021 a 2025 (não só as periciais). Os testes valem para o estado; as "
               "denúncias por 100 mil seguem a região e o município escolhidos.")
    testes = comp["testes"][comp["testes"]["recorte"].eq("Todos os registros")].sort_values("v_cramer", ascending=False)
    sintese = comp["sintese"][comp["sintese"]["recorte"].eq("Todos os registros")].set_index("dimensao")
    st.dataframe(pd.DataFrame({
        "Dimensão": testes["rotulo"].to_numpy(),
        "Tamanho da diferença (V de Cramér)": testes["v_cramer"].to_numpy(),
        "Diferença sustentada?": testes["dimensao"].map(sintese["situacao"]).to_numpy(),
        "Onde está a diferença": testes["dimensao"].map(sintese["celulas_destaque"]).to_numpy()}),
        column_config={"Tamanho da diferença (V de Cramér)": st.column_config.ProgressColumn(
            format="%.2f", min_value=0.0, max_value=1.0)}, hide_index=True, width="stretch")
    if st.toggle("Comparar públicos", key="vitimas_comparar",
                 help="Crianças e idosos lado a lado numa dimensão, com o resultado do teste de hipótese."):
        _comparar(comp, r)
    taxas = _taxas_do_recorte(comp["taxas"], r)
    fig = go.Figure()
    for chave, grupo in GRUPOS.items():
        d = taxas[taxas["grupo_etario"].eq(grupo)].sort_values("ano")
        fig.add_scatter(x=d["ano"], y=d["taxa_100mil"], name=grupo, mode="lines+markers",
                        line=dict(color=COR_GRUPO[chave], width=4 if r.publico == chave else 3))
    fig.update_layout(height=280, margin=dict(l=10, r=10, t=30, b=10),
                      title=f"Denúncias por 100 mil habitantes do público · {r.rotulo_territorio}",
                      yaxis_title="por 100 mil", legend=dict(orientation="h", y=-0.25), xaxis=dict(dtick=1))
    st.plotly_chart(fig, width="stretch")
    if r.cod_ibge:
        st.caption("Num município pequeno, poucas denúncias mudam muito a taxa de um ano para o outro.")
    sexual = sintese.loc["violencia_sexual", "resultado_direcional"] if "violencia_sexual" in sintese.index else ""
    nv.evidencia("comparacao_publicos", sexual or "as denúncias de crianças e de idosos diferem em todas as dimensões.")


def render() -> None:
    r = atual()
    nv.cabecalho("Vítimas e perfil", "Quem são as vítimas, quem é o suspeito e onde a violência acontece.")
    anual_c, anual_i = (consultas.anual("criancas", r.regiao, r.cod_ibge), consultas.anual("idosos", r.regiao, r.cod_ibge))
    completos = anual_c["semestres"].eq(2)
    soma_c = int(anual_c.loc[completos, "periciais"].sum())
    soma_i = int(anual_i.loc[anual_i["semestres"].eq(2), "periciais"].sum())
    total = max(consultas.total_periciais(r.publico, r.regiao, r.cod_ibge), 1)
    relacao = consultas.perfil(r.publico, "relacao_vitima_suspeito", 6, r.regiao, r.cod_ibge)
    local = consultas.perfil(r.publico, "cenario_violacao", 5, r.regiao, r.cod_ibge)
    casa = local[local["valor"].str.startswith("CASA")]["denuncias"].sum()

    fig = go.Figure()
    for df, nome, cor in ((anual_c, "Crianças e adolescentes", CATEGORICA[0]), (anual_i, "Pessoas idosas", CATEGORICA[1])):
        d = df[df["semestres"].eq(2)]
        fig.add_scatter(x=d["ano"], y=d["periciais"], name=nome, mode="lines+markers", line=dict(color=cor, width=3))
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), title="Denúncias periciais por ano",
                      yaxis_title="denúncias", legend=dict(orientation="h", y=-0.2), xaxis=dict(dtick=1))
    st.plotly_chart(fig, width="stretch")

    c1, c2 = st.columns(2)
    c1.plotly_chart(_barras(relacao, "Quem é o suspeito", CATEGORICA[0], total), width="stretch")
    c2.plotly_chart(_barras(local, "Onde acontece", CATEGORICA[2], total), width="stretch")
    violacao = consultas.perfil(r.publico, "violacao", 8, r.regiao, r.cod_ibge)
    st.plotly_chart(_barras(violacao, "Violações relatadas (uma denúncia pode ter várias)", CATEGORICA[6], total),
                    width="stretch")

    _comparacao_publicos(r)

    comp = carregar_complementares()
    if not comp.get("erro") and len(comp["regras"]):
        st.markdown("#### Perfis que aparecem juntos")
        alvo = {"total": "público=", "criancas": "público=criança", "idosos": "público=pessoa idosa"}[r.publico]
        regras = comp["regras"][comp["regras"]["antecedente"].str.contains(alvo, regex=False)
                                & comp["regras"]["consequente"].str.startswith("relação=")]
        regras = regras.sort_values("lift", ascending=False).head(6)
        if len(regras):
            st.dataframe(pd.DataFrame({
                "Quando a denúncia tem": regras["antecedente"].map(_item),
                "o suspeito costuma ser": regras["consequente"].map(_item),
                "Em % desses casos": 100 * regras["confianca"], "Vezes acima do esperado (lift)": regras["lift"]}),
                column_config={"Em % desses casos": st.column_config.NumberColumn(format="%.0f%%"),
                               "Vezes acima do esperado (lift)": st.column_config.NumberColumn(format="%.2f")},
                hide_index=True, width="stretch")
        nv.evidencia("apriori", "padrão familiar: filho(a) como suspeito nas denúncias de idosos.")

    st.markdown("#### Denúncias que chegaram sem o grupo da vítima")
    cls = carregar_classificacao_grupo()
    if not cls.get("erro"):
        imp = cls["relatorio"]["imputacao_2023_1"]
        a, b, c = st.columns(3)
        a.metric("Registros periciais sem grupo", formatar_numero(imp["registros_periciais_sem_rotulo_previstos"]),
                 help="Sobretudo o 1º semestre de 2023, cujo arquivo não traz a coluna de grupo vulnerável.")
        b.metric("Devolvidos a crianças e adolescentes", formatar_numero(imp["registros_periciais_previstos_crianca"]))
        c.metric("Devolvidos a pessoas idosas", formatar_numero(imp["registros_periciais_previstos_idoso"]))
        nv.evidencia("classificacao_xgboost", "devolve aos grupos as denúncias que chegaram sem o grupo da vítima.")
