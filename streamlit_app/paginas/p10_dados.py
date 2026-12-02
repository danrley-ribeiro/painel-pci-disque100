"""Dados: fontes, tabela municipal para download e hashes SHA-256 das saídas (#36)."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from streamlit_app import consultas
from streamlit_app.components import narrativa as nv
from streamlit_app.components.publico import atual
from streamlit_app.config import FONTES_OFICIAIS
from streamlit_app.data_loader import carregar_cenarios, carregar_municipal, get_root_dir

METRICAS_JSON = ["sc_previsao_pericial_metricas.json", "sc_zonas_prioritarias_metricas.json",
                 "sc_cenarios_metricas.json", "sc_comparacao_publicos_metricas.json", "sc_sus_disque100_metricas.json",
                 "sc_subnotificacao_metricas.json", "sc_complementares_metricas.json"]


def render() -> None:
    r = atual()
    nv.cabecalho("Dados", "Fontes, tabela municipal para download e reprodução.")

    st.markdown("#### Bases")
    f = consultas.fontes()
    st.dataframe(pd.DataFrame({"Fonte": f["fonte"], "O que traz": f["descricao"], "Situação": f["situacao"],
                               "Tabelas": f["tabelas"], "Linhas": f["linhas"],
                               "Última execução": pd.to_datetime(f["ultima_execucao"]).dt.strftime("%d/%m/%Y")}),
                 hide_index=True, width="stretch")
    with st.expander("Órgãos e licenças", expanded=False):
        for fonte in FONTES_OFICIAIS:
            st.markdown(f"- [{fonte['orgao']}]({fonte['link']}): {fonte['descricao']}")
        st.markdown("- Anatel (cobertura móvel), Conexis (Mapa de Antenas), DIVE/SC (TABNET) e OSRM (rotas sobre o OpenStreetMap).")

    st.markdown("#### Tabela municipal")
    mun, cen = carregar_municipal(), carregar_cenarios()
    if not mun.get("erro"):
        df = mun["municipios"].copy()
        if not cen.get("erro"):
            classe = cen["municipios"][cen["municipios"]["cenario_id"].eq(
                cen["resumo"].loc[cen["resumo"]["recomendado"].astype(bool)
                                  & cen["resumo"]["origem"].eq("sede") & cen["resumo"]["limiar"].eq(60), "cenario_id"].iloc[0])]
            classe = classe[["cod_ibge", "minutos_atual", "classe"]].assign(cod_ibge=lambda d: d["cod_ibge"].astype(str))
            df = df.merge(classe, on="cod_ibge", how="left")
        if r.cod_ibge:
            df = df[df["cod_ibge"].eq(r.cod_ibge)]
        elif r.regiao:
            df = df[df["regiao"].eq(r.regiao)]
        colunas = {"cod_ibge": "Código IBGE", "municipio": "Município", "regiao": "Região", "populacao_alvo": "Público-alvo",
                   "casos_criancas_adolescentes": "Denúncias crianças 2021–2025", "casos_idosos": "Denúncias idosos 2021–2025",
                   "minutos_atual": "Minutos até a PCI (sede)", "pci_municipio": "PCI mais próxima",
                   "zona_nome": "Zona", "prioridade_zona": "Prioridade", "moradores_4g5g_pct": "Moradores com 4G/5G (%)",
                   "erbs_dados": "Antenas 4G/5G", "casos_projetados": "Casos projetados 2026",
                   "classe": "Classe no cenário recomendado"}
        tabela = df[[c for c in colunas if c in df.columns]].rename(columns=colunas)
        busca = st.text_input("Buscar município", key="dados_busca")
        if busca:
            tabela = tabela[tabela["Município"].str.contains(busca, case=False, na=False)]
        st.dataframe(tabela, hide_index=True, width="stretch", column_config={
            c: st.column_config.NumberColumn(format="%.0f") for c in ("Público-alvo", "Minutos até a PCI (sede)",
                                                                      "Moradores com 4G/5G (%)", "Casos projetados 2026")})
        st.download_button("Baixar a tabela (CSV)", tabela.to_csv(index=False).encode("utf-8-sig"),
                           "municipios_pericia_sc.csv", "text/csv")

    st.markdown("#### Reproduzir")
    st.code("python -m venv .venv\n.venv\\Scripts\\activate        # Linux/macOS: source .venv/bin/activate\n"
            "pip install -r requirements.txt\nstreamlit run streamlit_app/app.py", language="bash")
    with st.expander("Regenerar bases e modelos do zero", expanded=False):
        st.code("python -m pipeline todas\npython -m modelagem.demanda_pericial\npython -m modelagem.grupo_vulneravel\n"
                "python -m modelagem.zonas_prioritarias\npython -m modelagem.cenarios_cobertura\n"
                "python -m modelagem.comparacao_publicos\npython -m modelagem.sus_disque100\n"
                "python -m modelagem.subnotificacao\npython -m modelagem.analises_complementares", language="bash")
    st.markdown("#### Hashes SHA-256 das saídas dos modelos")
    proc = get_root_dir() / "data" / "processed"
    linhas = []
    for nome in METRICAS_JSON:
        caminho = proc / nome
        if caminho.exists():
            for arquivo, h in json.loads(caminho.read_text(encoding="utf-8")).get("sha256_saidas", {}).items():
                linhas.append({"Arquivo": arquivo, "SHA-256": h, "Publicado por": nome})
    st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch")
    st.caption("Confira com `sha256sum data/processed/<arquivo>` (Linux) ou `Get-FileHash` (Windows).")
