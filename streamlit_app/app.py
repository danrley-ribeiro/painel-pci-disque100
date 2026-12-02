#!/usr/bin/env python3
"""
Painel da demanda pericial de crianças, adolescentes e idosos em Santa Catarina.

    streamlit run streamlit_app/app.py

Lê a base comum (`data/database/grupo3.duckdb`) e as saídas dos modelos em `data/processed`, ambas versionadas;
não treina nada ao abrir. Para regenerar: `python -m pipeline todas` e os `python -m modelagem.<pacote>`
(ver README).
"""

from __future__ import annotations

import sys
from pathlib import Path

# só a raiz no path. com a pasta do app junto o modulo carregava duas vezes
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from streamlit_app.components import narrativa
from streamlit_app.components.publico import barra_lateral
from streamlit_app.config import CUSTOM_CSS, PAGE_CONFIG
from streamlit_app.paginas import (p01_visao_geral, p02_vitimas, p03_acesso, p04_previsibilidade, p05_previsao, p06_zonas,
                                   p07_cenarios, p08_modelos, p09_metodologia, p10_dados)

PAGINAS = [
    ("visao_geral", p01_visao_geral, "Visão geral", ":material/dashboard:"),
    ("vitimas", p02_vitimas, "Vítimas e perfil", ":material/diversity_3:"),
    ("acesso", p03_acesso, "Acesso à perícia", ":material/map:"),
    ("previsibilidade", p04_previsibilidade, "Previsibilidade", ":material/ssid_chart:"),
    ("previsao", p05_previsao, "Previsão e calendário", ":material/calendar_month:"),
    ("zonas", p06_zonas, "Zonas prioritárias", ":material/target:"),
    ("cenarios", p07_cenarios, "Cenários", ":material/local_shipping:"),
    ("modelos", p08_modelos, "Modelos e validação", ":material/verified:"),
    ("metodologia", p09_metodologia, "Metodologia", ":material/science:"),
    ("dados", p10_dados, "Dados", ":material/database:"),
]

SOBRE = ("modelos", "metodologia", "dados")


def main() -> None:
    st.set_page_config(**PAGE_CONFIG)
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    narrativa.estilo()
    secoes = {"Análise": [], "Sobre o trabalho": []}
    for chave, modulo, titulo, icone in PAGINAS:
        pagina = st.Page(modulo.render, title=titulo, icon=icone, url_path=chave, default=chave == "visao_geral")
        narrativa.PAGINAS[chave] = pagina
        secoes["Sobre o trabalho" if chave in SOBRE else "Análise"].append(pagina)
    navegacao = st.navigation(secoes)
    st.sidebar.markdown('<div class="titulo-painel" style="font-size:1.05rem">Perícia para crianças e idosos</div>'
                        '<div class="subtitulo-painel">Polícia Científica de Santa Catarina · Disque 100, 2021–2026</div>',
                        unsafe_allow_html=True)
    barra_lateral()
    navegacao.run()


if __name__ == "__main__":
    main()
