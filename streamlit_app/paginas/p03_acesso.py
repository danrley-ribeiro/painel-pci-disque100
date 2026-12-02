"""Acesso à perícia: tempo de estrada até a PCI, taxa, bolsões (LISA), efeito da distância, telefonia e indício de
subnotificação (#54)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from streamlit_app.components import ficha
from streamlit_app.components import narrativa as nv
from streamlit_app.components.mapa import camada_pci, coropletico
from streamlit_app.components.publico import atual
from streamlit_app.components.sus_disque100 import meses_sinan_incompletos
from streamlit_app.data_loader import (carregar_cenarios, carregar_complementares, carregar_malha_simplificada,
                                       carregar_municipal, carregar_registro_modelos, carregar_subnotificacao,
                                       carregar_sus_disque100)
from streamlit_app.utils.formatters import formatar_numero

FAIXAS = {"Até 45 min": "#cde2fb", "45 a 60 min": "#86b6ef", "60 a 90 min": "#2a78d6", "Acima de 90 min": "#0d366b"}
LISA = {"Alto-Alto": "#c0392b", "Baixo-Baixo": "#2a78d6", "Alto-Baixo": "#f0a39a", "Baixo-Alto": "#9ec5f4",
        "Não significativo": "#e7e6e1"}
COBERTURA = {"critica": "#c0392b", "baixa": "#eda100", "adequada": "#cfe8da"}
INDICIO = "Indício de subnotificação"
CAMADAS = ["Tempo até a perícia", "Taxa de denúncias", "Bolsões de taxa (LISA)", "Cobertura 4G/5G", INDICIO]
CASOS = {"total": ("casos_periodo", "populacao_alvo"), "criancas": ("casos_criancas_adolescentes", "populacao_criancas_adolescentes"),
         "idosos": ("casos_idosos", "populacao_idosos")}


def _faixa(minutos: pd.Series) -> pd.Series:
    return pd.cut(minutos, [-1, 45, 60, 90, 1e9], labels=list(FAIXAS)).astype(str)


def _pct(razao: float) -> str:
    """Variação percentual de uma razão (OR ou IRR), sem sinal: 1,095 -> "9,5%"."""
    return f"{formatar_numero(abs(razao - 1) * 100, 1)}%"


def _indicio_subnotificacao(df: pd.DataFrame, publico: str, rotulo_publico: str) -> None:
    """Contagem do indício no recorte, as duas linhas de modelo da #54 e as ressalvas."""
    sub = carregar_subnotificacao()
    st.markdown("#### Onde a Saúde e o Disque 100 divergem")
    if sub.get("erro") or "classe_indicio" not in df:
        st.info("Indício de subnotificação ausente: rode `python -m modelagem.subnotificacao`.")
        return
    cores = ficha.cores_indicio(publico)
    contagem = df["classe_indicio"].fillna(ficha.SEM_INDICIO).value_counts().reindex(list(cores)).fillna(0).astype(int)
    t1, t2 = st.columns([2, 3])
    t1.dataframe(pd.DataFrame({"Situação": contagem.index, "Municípios": contagem.to_numpy()}), hide_index=True,
                 width="stretch")
    com = int(df["tem_indicio"].fillna(False).sum())
    with t2:
        st.caption("Notificações da Saúde (SINAN, município de residência) e denúncias do Disque 100 (município do "
                   f"fato), somadas de {ficha.periodo_indicio()}. Há indício quando a razão entre os dois fica abaixo "
                   "da metade ou acima do dobro da do município típico, ou quando os dois canais registram pouco para "
                   "a população do público.")
        nv.evidencia("indicio_subnotificacao", f"**{formatar_numero(com)} de {formatar_numero(len(df))} municípios** "
                     f"deste recorte têm indício para {rotulo_publico.lower()}: aponta onde olhar, não quantos casos faltam.")
    res = carregar_registro_modelos()["modelos"].get("subnotificacao_distancia_publico", {}).get("resultado")
    if res:
        sustenta = "se sustenta" if res["p_interacao"] < 0.05 else "não se sustenta"
        nv.evidencia("subnotificacao_distancia_publico",
                     f"nos idosos, cada 10 min a mais até a perícia vem com {_pct(res['or_idosos'])} a mais de registros "
                     f"na Saúde em relação ao Disque 100; em crianças a diferença é de {_pct(res['or_criancas'])} e não se "
                     f"separa de zero. A diferença entre os públicos {sustenta}.")
    with st.expander("Como ler o indício", expanded=False):
        for texto in sub["metricas"]["ressalvas"]:
            st.caption(f"- {texto}.")
        sus = carregar_sus_disque100()
        if not sus.get("erro"):
            serie = sus["series"]
            incompletos = meses_sinan_incompletos(serie[serie["publico"].eq(publico) & serie["ano_completo_comum"]])
            if len(incompletos):
                meses = " e ".join(f"{m:%m/%Y}" for m in incompletos.index)
                st.caption(f"- O SINAN veio incompleto da DIVE em {meses}; como o indício soma os anos inteiros, as "
                           "notificações desses anos entram abaixo do real.")


def render() -> None:
    r = atual()
    nv.cabecalho("Acesso à perícia", "Tempo de carro até a unidade da Polícia Científica, taxa de denúncias e cobertura de celular.")
    ficha.render(atual())
    mun, cen, comp = carregar_municipal(), carregar_cenarios(), carregar_complementares()
    malha = carregar_malha_simplificada()
    if mun.get("erro") or cen.get("erro") or not malha:
        st.warning("Saídas ausentes: rode os modelos (README, seção Regenerar tudo).")
        return
    df = mun["municipios"].copy()
    atual_sede = cen["municipios"][cen["municipios"]["cenario_id"].eq("sede|60|-|atual|n0|m0|r0")][["cod_ibge", "minutos_atual"]]
    atual_sede["cod_ibge"] = atual_sede["cod_ibge"].astype(str)
    df = df.merge(atual_sede, on="cod_ibge", how="left")
    df["faixa"] = _faixa(df["minutos_atual"])
    casos, pop = CASOS[r.publico]
    df["taxa_anual_100mil"] = df[casos] / (df[pop] * 5) * 1e5
    if r.regiao:
        df = df[df["regiao"].eq(r.regiao)]
    if not comp.get("erro"):
        lisa = comp["lisa"][comp["lisa"]["publico"].eq(r.publico)][["cod_ibge", "classe_lisa", "p_valor"]]
        df = df.merge(lisa, on="cod_ibge", how="left")
    indicio = ficha.indicio(r.publico)
    if indicio is not None:
        df = df.merge(indicio, on="cod_ibge", how="left")

    longe = df[df["minutos_atual"] > 60]
    pop_longe = longe[pop].sum()
    fracos = df[(df["minutos_atual"] > 60) & df["cobertura_anatel"].isin(["critica", "baixa"])]
    nv.destaques([("Municípios a mais de 1 h", formatar_numero(len(longe)), "Tempo de carro da sede até a PCI mais próxima."),
                  (f"{r.rotulo_publico} neles", formatar_numero(pop_longe), "População do público, Censo 2022."),
                  ("Tempo mediano até a PCI", f"{formatar_numero(df['minutos_atual'].median(), 0)} min", None),
                  ("A mais de 1 h e com sinal fraco", formatar_numero(len(fracos)), "Cobertura 4G/5G crítica ou baixa (Anatel).")])

    c1, c2 = st.columns([3, 1])
    camada = c2.radio("Colorir municípios por", CAMADAS, key="vazio_camada")
    mostrar_pci = c2.checkbox("Unidades da Polícia Científica", value=True, key="vazio_pci")
    df = df.reset_index(drop=True)
    hover = (df["municipio"] + "<br>" + df["minutos_atual"].round(0).astype("Int64").astype(str) + " min até a PCI de "
             + df["pci_municipio"].fillna("") + "<br>Taxa: " + df["taxa_anual_100mil"].round(0).astype("Int64").astype(str)
             + " denúncias periciais por 100 mil/ano<br>4G/5G: " + df["moradores_4g5g_pct"].round(0).astype("Int64").astype(str)
             + "% dos moradores · " + df["erbs_dados"].fillna(0).astype(int).astype(str) + " antenas 4G/5G")
    if indicio is not None:
        hover = hover + "<br>" + df["texto_indicio"].fillna("")
    pontos = [camada_pci(cen["unidades"])] if mostrar_pci else []
    if ficha.destaque(r.cod_ibge):
        pontos.append(ficha.destaque(r.cod_ibge))
    if camada == "Tempo até a perícia":
        fig = coropletico(df, malha, "faixa", rotulo="", hover=hover, cores=FAIXAS, pontos=pontos)
        c2.caption("Tempo de carro, sem trânsito, da sede do município até a unidade mais próxima (OSRM).")
    elif camada == "Taxa de denúncias":
        fig = coropletico(df, malha, "taxa_anual_100mil", rotulo="por 100 mil/ano", hover=hover, pontos=pontos)
        c2.caption(f"Denúncias periciais de {r.rotulo_publico.lower()} por 100 mil do mesmo público, média de 2021 a 2025.")
    elif camada == "Bolsões de taxa (LISA)":
        df["classe_lisa"] = df["classe_lisa"].fillna("Não significativo")
        fig = coropletico(df, malha, "classe_lisa", rotulo="", hover=hover, cores=LISA, pontos=pontos)
        c2.caption("Alto-Alto: município de taxa alta cercado de vizinhos de taxa alta (p < 0,05, sem correção). "
                   "Veja a anotação de auditoria abaixo.")
    elif camada == INDICIO and indicio is not None:
        df["classe_indicio"] = df["classe_indicio"].fillna(ficha.SEM_INDICIO)
        fig = coropletico(df, malha, "classe_indicio", rotulo="", hover=hover, cores=ficha.cores_indicio(r.publico),
                          pontos=pontos)
        c2.caption("Municípios em que a Saúde (SINAN) e o Disque 100 registram a violência em proporções muito "
                   "diferentes da do município típico, ou em que os dois registram pouco. É indício de onde olhar, "
                   "não o número de casos que faltam."
                   + (" Com os dois públicos juntos, a cor diz em qual deles há indício." if r.publico == "total" else ""))
    else:
        df["cobertura_anatel"] = df["cobertura_anatel"].fillna("adequada")
        fig = coropletico(df, malha, "cobertura_anatel", rotulo="", hover=hover, cores=COBERTURA, pontos=pontos)
        if camada == INDICIO:
            c2.caption("Indício de subnotificação ausente (rode `python -m modelagem.subnotificacao`); o mapa mostra "
                       "a cobertura 4G/5G.")
        c2.caption(f"Classe de cobertura 4G/5G da Anatel ({mun['referencia_anatel']}): crítica ou baixa dificulta "
                   "o envio de laudos e a comunicação em campo.")
    c1.plotly_chart(fig, width="stretch", config={"scrollZoom": True})

    st.markdown("#### A distância muda o que chega?")
    resumo = df.groupby("faixa", observed=True).agg(municipios=("cod_ibge", "count"), casos=(casos, "sum"),
                                                    pop=(pop, "sum")).reindex(list(FAIXAS)).dropna()
    resumo["taxa"] = resumo["casos"] / (resumo["pop"] * 5) * 1e5
    t1, t2 = st.columns([2, 3])
    t1.dataframe(pd.DataFrame({"Faixa": resumo.index, "Municípios": resumo["municipios"].astype(int),
                               "Público-alvo": resumo["pop"].round(0),
                               "Denúncias por 100 mil/ano": resumo["taxa"]}),
                 column_config={"Denúncias por 100 mil/ano": st.column_config.NumberColumn(format="%.0f"),
                                "Público-alvo": st.column_config.NumberColumn(format="%d")},
                 hide_index=True, width="stretch")
    with t2:
        nv.evidencia("efeito_distancia", "cerca de **2% menos denúncias** por habitante a cada 10 min a mais até a perícia.")
    nv.evidencia("moran_lisa", "a taxa alta está espalhada, sem bolsões vizinhos claros.")

    _indicio_subnotificacao(df, r.publico, r.rotulo_publico)

    st.markdown("#### Isolados e com sinal fraco")
    isolados = df[(df["minutos_atual"] > 60) & (df["cobertura_anatel"].isin(["critica", "baixa"])
                                                 | df["antenas_classe"].isin(["baixa", "sem_dados_moveis"]))]
    if isolados.empty:
        st.caption("Nenhum município a mais de 1 h com cobertura baixa neste recorte.")
    else:
        st.dataframe(pd.DataFrame({
            "Município": isolados["municipio"], "Região": isolados["regiao"], "Minutos até a PCI": isolados["minutos_atual"],
            "Moradores com 4G/5G (%)": isolados["moradores_4g5g_pct"], "Classe Anatel": isolados["cobertura_anatel"],
            "Antenas 4G/5G": isolados["erbs_dados"], "Operadoras": isolados["lista_operadoras"]}).sort_values(
                "Minutos até a PCI", ascending=False),
            column_config={"Minutos até a PCI": st.column_config.NumberColumn(format="%.0f"),
                           "Moradores com 4G/5G (%)": st.column_config.NumberColumn(format="%.0f")},
            hide_index=True, width="stretch")
        st.caption(f"Anatel: cobertura estimada por propagação ({mun['referencia_anatel']}). Conexis: antenas instaladas "
                   f"({mun['referencia_antenas']}). Nesses municípios a Unidade Móvel precisa de outro meio para enviar laudos.")
