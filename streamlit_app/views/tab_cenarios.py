"""Cenários de cobertura pericial: Unidades Móveis x núcleos novos (x realocação, só referência) (#10)."""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from streamlit_app.data_loader import carregar_cenarios
from streamlit_app.utils.formatters import formatar_numero

ORIGENS = {"Sede do município (padrão)": "sede", "Centro geográfico do município": "centroide"}
CORES_CLASSE = {
    "Atendido pela rede fixa": "#cbd5e1",
    "Reforço de capacidade": "#a78bfa",
    "Unidade Móvel": "#f59e0b",
    "Núcleo novo": "#2563eb",
    "Vazio residual": "#dc2626",
}
CORES_PRIORIDADE = {"Alta": "#dc2626", "Média": "#f59e0b", "Baixa": "#16a34a"}
TIPOS_CUSTEADOS = ("nucleos", "moveis", "combinado")


def _decimal(valor: float, casas: int = 1) -> str:
    return formatar_numero(valor, casas)


def _recomendar(tabela: pd.DataFrame, custo_nucleo: float, custo_movel: float, meta: float):
    """Mesma regra da modelagem, com os custos escolhidos aqui (o painel não refaz a otimização)."""
    base = tabela[tabela["tipo"].eq("atual")].iloc[0]
    df = tabela.copy()
    custeado = df["tipo"].isin(TIPOS_CUSTEADOS)
    df["custo_anual_mi"] = (df["nucleos_novos"] * custo_nucleo + df["unidades_moveis"] * custo_movel).where(custeado)
    df["casos_retirados_ano"] = base["casos_fora_ano"] - df["casos_fora_ano"]
    df["casos_retirados_por_mi"] = (df["casos_retirados_ano"] / df["custo_anual_mi"]).where(custeado)
    candidatos = df[custeado]
    na_meta = candidatos[candidatos["casos_retirados_ano"] >= meta * base["casos_fora_ano"]]
    escolhido = (na_meta.loc[na_meta["casos_retirados_por_mi"].idxmax()] if len(na_meta)
                 else candidatos.loc[candidatos["casos_retirados_ano"].idxmax()])
    return df, base, escolhido, len(na_meta) > 0


def _frase(base, escolhido, na_meta: bool, fixos: pd.DataFrame, limiar: int, meta: float) -> str:
    reducao = (base["casos_fora_ano"] - escolhido["casos_fora_ano"]) / base["casos_fora_ano"] * 100
    texto = (f"**{escolhido['cenario']}** é o cenário recomendado: tira {reducao:.0f}% dos casos do vazio de "
             f"{limiar} min (de {formatar_numero(base['casos_fora_ano'])} para "
             f"{formatar_numero(escolhido['casos_fora_ano'])} por ano), ")
    texto += ("com o maior número de casos retirados por real entre os cenários que tiram ao menos "
              f"{meta:.0%} do vazio." if na_meta else
              f"a maior redução entre os cenários; nenhum chega a tirar {meta:.0%} do vazio.")
    if escolhido["urgentes_fora_ano"] > 0 and len(fixos):
        melhor = fixos.loc[fixos["urgentes_fora_ano"].idxmin()]
        texto += (f" Os {formatar_numero(escolhido['urgentes_fora_ano'])} casos urgentes por ano que continuam "
                  f"longe só caem com posto fixo: {melhor['cenario'].lower()} os reduz a "
                  f"{formatar_numero(melhor['urgentes_fora_ano'])}.")
    return texto


def _grafico_custo(df: pd.DataFrame, escolhido) -> go.Figure:
    figura = go.Figure()
    base = df[df["tipo"].eq("atual")].iloc[0]
    figura.add_hline(y=base["casos_fora_ano"], line_dash="dot", line_color="#64748b",
                     annotation_text="Hoje", annotation_position="top left")
    for tipo, nome, cor in (("nucleos", "Núcleos novos", "#2563eb"), ("moveis", "Unidades Móveis", "#f59e0b"),
                            ("combinado", "Núcleos + Unidades Móveis", "#7c3aed")):
        parte = df[df["tipo"].eq(tipo)]
        figura.add_trace(go.Scatter(x=parte["custo_anual_mi"], y=parte["casos_fora_ano"], mode="markers+text",
                                    name=nome, text=parte["cenario"], textposition="top center",
                                    marker=dict(size=11, color=cor), textfont=dict(size=10)))
    figura.add_trace(go.Scatter(x=[escolhido["custo_anual_mi"]], y=[escolhido["casos_fora_ano"]], mode="markers",
                                name="Recomendado", marker=dict(size=22, color="rgba(0,0,0,0)",
                                                                line=dict(color="#16a34a", width=3))))
    figura.update_layout(xaxis_title="Custo anual (R$ milhões, referência)", yaxis_title="Casos por ano além do limiar",
                         height=420, margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h", y=-0.2))
    return figura


def _mapa(malha: Optional[Dict[str, Any]], municipal: pd.DataFrame, locais: pd.DataFrame, unidades: pd.DataFrame,
          cor_por: str) -> go.Figure:
    figura = go.Figure()
    if malha:
        if cor_por == "Classe no cenário":
            categorias, cores, coluna = list(CORES_CLASSE), CORES_CLASSE, "classe"
        else:
            categorias, cores, coluna = list(CORES_PRIORIDADE), CORES_PRIORIDADE, "prioridade_zona"
        for categoria in categorias:
            parte = municipal[municipal[coluna].eq(categoria)]
            if parte.empty:
                continue
            figura.add_trace(go.Choroplethmap(
                geojson=malha, featureidkey="properties.codarea", locations=parte["cod_ibge"],
                z=[1] * len(parte), colorscale=[[0, cores[categoria]], [1, cores[categoria]]], showscale=False,
                marker_line_width=0.3, marker_line_color="#ffffff", marker_opacity=0.75, name=categoria,
                showlegend=True, text=parte["rotulo"], hovertemplate="%{text}<extra></extra>"))
    figura.add_trace(go.Scattermap(
        lat=unidades["lat"], lon=unidades["lon"], mode="markers", name="PCI atual (30)",
        marker=dict(size=9, color="#0f172a"), text=unidades["nome"], hovertemplate="%{text}<extra></extra>"))
    for papel, simbolo, cor in (("Núcleo novo", 16, "#2563eb"), ("Núcleo realocado", 16, "#0891b2"),
                                ("Parada de Unidade Móvel", 11, "#ea580c")):
        parte = locais[locais["papel"].eq(papel)]
        if parte.empty:
            continue
        texto = parte["municipio"] + (" (base " + parte["base_municipio"].fillna("") + ", "
                                      + parte["dias_mes"].fillna(0).astype(int).astype(str) + " dia(s)/mês)"
                                      if papel.startswith("Parada") else "")
        figura.add_trace(go.Scattermap(lat=parte["lat"], lon=parte["lon"], mode="markers", name=papel,
                                       marker=dict(size=simbolo, color=cor), text=texto,
                                       hovertemplate="%{text}<extra></extra>"))
    figura.update_layout(map=dict(style="carto-positron", center=dict(lat=-27.3, lon=-50.5), zoom=6.15),
                         height=560, margin=dict(l=0, r=0, t=0, b=0), legend=dict(orientation="h", y=-0.05))
    return figura


def render_tab_cenarios(malha: Optional[Dict[str, Any]] = None, cabecalho: bool = True) -> None:
    if cabecalho:
        st.subheader("Cenários: Unidades Móveis ou novos núcleos?")
    if cabecalho:
        st.caption("Compara a rede atual das 30 unidades da Polícia Científica com núcleos fixos novos, Unidades Móveis "
                   "e combinações, pelos casos a mais de um limiar de tempo de carro. Os três públicos juntos, todo o estado.")
    dados = carregar_cenarios()
    if dados["erro"]:
        st.warning("As saídas dos cenários estão ausentes ou incompatíveis. Gere-as com "
                   "`python -m modelagem.cenarios_cobertura`.")
        return
    metricas = dados["metricas"]
    hipoteses = metricas["hipoteses_custo"]
    resumo = dados["resumo"]

    c1, c2, c3 = st.columns(3)
    origem = ORIGENS[c1.selectbox("Ponto de partida da demanda", list(ORIGENS), key="cenarios_origem",
                                  help="A sede concentra os moradores. O centroide superestima o vazio em "
                                       "municípios de área grande (Lages fica a 61 min da PCI pelo centroide).")]
    limiares = sorted(resumo["limiar"].unique())
    limiar = c2.select_slider("Limiar do vazio (min)", limiares, value=metricas["metodo"]["limiares_min"]["padrao"],
                              key="cenarios_limiar")
    paradas_opcoes = sorted(resumo["paradas_por_unidade"].dropna().astype(int).unique())
    paradas = c3.select_slider("Máximo de paradas por Unidade Móvel", paradas_opcoes,
                               value=metricas["parametros"]["paradas_padrao"], key="cenarios_paradas",
                               help="Teto do circuito: a unidade para de acrescentar paradas quando nenhuma reduz mais o vazio. Mais paradas, menos visitas a cada uma.")
    with st.expander("Custos (ordem de grandeza com referência oficial)", expanded=False):
        st.caption(hipoteses["aviso"] + ". O cenário recomendado é refeito com os valores abaixo.")
        comp = hipoteses.get("componentes")
        if comp:
            st.caption(
                f"**Referência:** [prestação de contas 2022 da Polícia Civil de SC]({hipoteses['fonte'].split(': ')[-1]}) "
                f"(Fundo de Melhoria da Polícia Civil e Relatório de Gestão): R$ {_decimal(comp['custo_servidor_mi'] * 1e3, 0)} mil "
                f"por servidor/ano (pessoal + equipamentos), R$ {_decimal(comp['custeio_imovel_mi'] * 1e3, 0)} mil de custeio "
                f"por imóvel e R$ {_decimal(comp['manutencao_veiculo_mi'] * 1e3, 1)} mil de manutenção por veículo. "
                f"Núcleo = {comp['equipe_nucleo']} servidores + imóvel + {comp['viaturas_nucleo']} viaturas; Unidade Móvel = "
                f"{comp['equipe_movel']} servidores + veículo adaptado amortizado em 8 anos (equipes são hipóteses). Não "
                f"inclui {comp['nao_inclui']}.")
        k1, k2 = st.columns(2)
        custo_nucleo = k1.number_input("Núcleo fixo novo (R$ milhões por ano)", min_value=0.1, step=0.5,
                                       value=float(hipoteses["custo_nucleo_anual_mi"]), key="cenarios_custo_nucleo")
        custo_movel = k2.number_input("Unidade Móvel (R$ milhões por ano)", min_value=0.1, step=0.25,
                                      value=float(hipoteses["custo_movel_anual_mi"]), key="cenarios_custo_movel")

    tabela = resumo[resumo["origem"].eq(origem) & resumo["limiar"].eq(limiar)
                    & (resumo["paradas_por_unidade"].isna() | resumo["paradas_por_unidade"].eq(paradas))]
    tabela, base, escolhido, na_meta = _recomendar(tabela, custo_nucleo, custo_movel, hipoteses["meta_reducao"])
    st.success(_frase(base, escolhido, na_meta, tabela[tabela["tipo"].eq("nucleos")], limiar,
                      hipoteses["meta_reducao"]))

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(f"Casos/ano além de {limiar} min hoje", formatar_numero(base["casos_fora_ano"]),
              help=f"{_decimal(base['pct_casos_fora'])}% dos {formatar_numero(base['casos_ano'])} casos projetados.")
    k2.metric("No cenário recomendado", formatar_numero(escolhido["casos_fora_ano"]),
              delta=f"-{formatar_numero(escolhido['casos_retirados_ano'])}", delta_color="inverse")
    k3.metric("Urgentes que seguem longe", formatar_numero(escolhido["urgentes_fora_ano"]),
              help="Crimes sexuais e denúncias emergenciais: precisam de posto fixo.")
    k4.metric("Custo por caso retirado (R$ mil/ano)",
              _decimal(escolhido["custo_anual_mi"] * 1e3 / max(escolhido["casos_retirados_ano"], 1e-9)))

    exibicao = tabela.rename(columns={
        "cenario": "Cenário", "casos_fora_ano": "Casos/ano além do limiar", "pct_casos_fora": "% da demanda",
        "urgentes_fora_ano": "Urgentes além do limiar", "minutos_medio_caso": "Minutos por caso",
        "municipios_sem_atendimento": "Municípios sem atendimento", "espera_media_dias": "Espera até a visita (dias)",
        "custo_anual_mi": "Custo anual (R$ mi)", "casos_retirados_por_mi": "Casos retirados por R$ mi",
        "casos_latentes_ano": "Casos latentes/ano (sensibilidade)", "locais": "Núcleos"})
    # texto em pt-BR com "—" onde não se aplica (o st.dataframe mostraria "None")
    for coluna in ("Casos/ano além do limiar", "% da demanda", "Urgentes além do limiar", "Minutos por caso",
                   "Espera até a visita (dias)", "Custo anual (R$ mi)", "Casos retirados por R$ mi",
                   "Casos latentes/ano (sensibilidade)"):
        exibicao[coluna] = pd.to_numeric(exibicao[coluna], errors="coerce").map(
            lambda v: "—" if pd.isna(v) else _decimal(v))
    exibicao.insert(0, "Recomendado", exibicao["cenario_id"].eq(escolhido["cenario_id"]).map({True: "✔", False: ""}))
    st.dataframe(exibicao[["Recomendado", "Cenário", "Casos/ano além do limiar", "% da demanda",
                           "Urgentes além do limiar", "Minutos por caso", "Municípios sem atendimento",
                           "Espera até a visita (dias)", "Custo anual (R$ mi)", "Casos retirados por R$ mi",
                           "Casos latentes/ano (sensibilidade)", "Núcleos"]],
                 hide_index=True, width="stretch")
    st.caption("Realocação: só referência (os 30 postos são mantidos). Casos latentes: casos a mais se a taxa "
               "respondesse ao tempo como na regressão.")
    st.plotly_chart(_grafico_custo(tabela[tabela["tipo"].isin(TIPOS_CUSTEADOS + ("atual",))], escolhido),
                    width="stretch")

    st.markdown("**Mapa do cenário**")
    ids = tabela.set_index("cenario")["cenario_id"]
    m1, m2 = st.columns([2, 1])
    nome = m1.selectbox("Cenário no mapa", list(ids.index), index=list(ids.index).index(escolhido["cenario"]),
                        key=f"cenarios_mapa_{origem}_{limiar}_{paradas}")
    selecionado = ids[nome]
    cor_por = m2.radio("Colorir municípios por", ["Classe no cenário", "Prioridade da zona"],
                       key="cenarios_cor")
    municipal = dados["municipios"][dados["municipios"]["cenario_id"].eq(selecionado)].merge(
        dados["demanda"], on="cod_ibge", validate="one_to_one")
    municipal["rotulo"] = (municipal["municipio"] + "<br>" + municipal["classe"] + "<br>Hoje: "
                           + municipal["minutos_atual"].round(0).astype(int).astype(str) + " min · cenário: "
                           + municipal["minutos_efetivo"].round(0).astype(int).astype(str) + " min<br>Zona: "
                           + municipal["zona_nome"] + " (" + municipal["prioridade_zona"] + ")")
    locais = dados["locais"][dados["locais"]["cenario_id"].eq(selecionado)]
    st.plotly_chart(_mapa(malha, municipal, locais, dados["unidades"], cor_por), width="stretch")
    paradas_cenario = locais[locais["papel"].eq("Parada de Unidade Móvel")]
    if len(paradas_cenario):
        with st.expander("Circuito das Unidades Móveis", expanded=False):
            st.caption("Cada unidade sai de uma PCI (base) e só vai a paradas a até 2 h dela. Dias por mês "
                       "proporcionais à demanda agendável da parada; a espera média é metade do intervalo entre "
                       "visitas. Cobertura baixa ou crítica pede outro meio para enviar laudos.")
            st.dataframe(paradas_cenario.rename(columns={
                "unidade_movel": "Unidade", "municipio": "Parada", "regiao": "Região", "base_municipio": "Base",
                "minutos_base": "Minutos da base", "dias_mes": "Dias/mês", "espera_media_dias": "Espera (dias)",
                "agendaveis_ano": "Casos agendáveis/ano", "cobertura": "Cobertura 4G/5G"})[
                ["Unidade", "Parada", "Região", "Base", "Minutos da base", "Dias/mês", "Espera (dias)",
                 "Casos agendáveis/ano", "Cobertura 4G/5G"]],
                column_config={c: st.column_config.NumberColumn(format="%.1f") for c in (
                    "Minutos da base", "Espera (dias)", "Casos agendáveis/ano")},
                hide_index=True, width="stretch")

    with st.expander("Municípios no cenário", expanded=False):
        tabela_mun = municipal.sort_values(["classe", "minutos_atual"], ascending=[True, False]).rename(columns={
            "municipio": "Município", "regiao": "Região", "classe": "Classe", "minutos_atual": "Minutos hoje",
            "minutos_efetivo": "Minutos no cenário", "ponto_fixo": "Ponto fixo", "parada": "Parada da Unidade Móvel",
            "casos_projetados": "Casos/ano projetados", "urgentes_projetados": "Urgentes/ano",
            "zona_nome": "Zona", "prioridade_zona": "Prioridade da zona", "cobertura": "Cobertura 4G/5G"})
        colunas = ["Município", "Região", "Classe", "Minutos hoje", "Minutos no cenário", "Ponto fixo",
                   "Parada da Unidade Móvel", "Casos/ano projetados", "Urgentes/ano", "Zona",
                   "Prioridade da zona", "Cobertura 4G/5G"]
        st.dataframe(tabela_mun[colunas], column_config={c: st.column_config.NumberColumn(format="%.1f") for c in (
            "Minutos hoje", "Minutos no cenário", "Casos/ano projetados", "Urgentes/ano")},
            hide_index=True, width="stretch")
        st.download_button("Baixar municípios do cenário (CSV)",
                           tabela_mun[colunas].to_csv(index=False).encode("utf-8-sig"),
                           "cenario_municipios.csv", "text/csv")

    with st.expander("Método, modelo de demanda e bases", expanded=False):
        modelo = metricas["modelo_demanda"]
        validacao = modelo["validacao"]
        st.markdown(f"**Tipo de modelo:** {metricas['tipo_modelo_saida']}.")
        st.markdown(f"**Objetivo da otimização:** {metricas['metodo']['objetivo']}.")
        st.markdown(f"**Demanda:** {modelo['tipo']}. Projeção: {modelo['projecao']} "
                    f"({formatar_numero(modelo['total_projetado'])} casos).")
        v1, v2, v3 = st.columns(3)
        v1.metric("MAE municipal em 2025 (modelo)", _decimal(validacao["modelo"]["mae"], 2))
        v2.metric("MAE participação histórica", _decimal(validacao["participacao_media"]["mae"], 2))
        v3.metric("MAE só estrutural", _decimal(validacao["modelo_so_estrutural"]["mae"], 2))
        st.caption(f"Validação: {validacao['desenho']}. O modelo empata com a participação histórica; as variáveis "
                   "estruturais sozinhas distribuem pior. O ganho do modelo é suavizar municípios pequenos e medir "
                   "a relação com o tempo de estrada.")
        coef = dados["coeficientes"].rename(columns={"termo": "Variável", "irr": "Razão de taxas",
                                                     "irr_ic95_inf": "IC 95% inferior", "irr_ic95_sup": "IC 95% superior",
                                                     "p_valor": "p-valor"})
        st.dataframe(coef[["Variável", "Razão de taxas", "IC 95% inferior", "IC 95% superior", "p-valor"]],
                     column_config={c: st.column_config.NumberColumn(format="%.3f") for c in (
                         "Razão de taxas", "IC 95% inferior", "IC 95% superior", "p-valor")},
                     hide_index=True, width="stretch")
        st.caption("Razão de taxas: quanto a taxa de denúncias muda por unidade da variável (minutos_10 = cada "
                   "10 min a mais até a PCI).")
        st.markdown("**Features do modelo de demanda**")
        st.dataframe(pd.DataFrame([{"Feature": k, "Tipo": v["tipo"], "Base": v["base"], "Descrição": v["descricao"]}
                                   for k, v in modelo["features"].items()]), hide_index=True, width="stretch")
        st.markdown("**Bases utilizadas**")
        for finalidade, fonte in metricas["bases_avaliacao"].items():
            st.write(f"{finalidade.replace('_', ' ').capitalize()}: {fonte}")
        st.markdown("**Estabilidade dos locais entre anos** (Jaccard médio contra a escolha da demanda projetada)")
        st.dataframe(dados["estabilidade"].rename(columns={"ano": "Ano", "item": "Escolha", "locais": "Locais",
                                                           "jaccard_referencia": "Jaccard"}),
                     column_config={"Jaccard": st.column_config.NumberColumn(format="%.2f")},
                     hide_index=True, width="stretch")
        st.markdown("**Ressalvas**")
        for ressalva in metricas["ressalvas"]:
            st.write(f"- {ressalva}")
