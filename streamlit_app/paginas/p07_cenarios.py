"""Cenários: Unidades Móveis ou núcleos novos (#10), com custos editáveis e o mapa do cenário."""

from __future__ import annotations

import streamlit as st

from streamlit_app.components import ficha
from streamlit_app.components import narrativa as nv
from streamlit_app.components.publico import atual
from streamlit_app.utils.formatters import formatar_numero
from streamlit_app.data_loader import carregar_cenarios, carregar_malha_simplificada
from streamlit_app.views.tab_cenarios import render_tab_cenarios


def render() -> None:
    nv.cabecalho("Cenários: Unidades Móveis × núcleos", "Casos a mais de 1 h da perícia em cada cenário, com custos editáveis.")
    cen = carregar_cenarios()
    if cen.get("erro"):
        st.warning("Cenários indisponíveis: rode `python -m modelagem.cenarios_cobertura`.")
        return
    r = atual()
    rec_id = cen["metricas"]["recomendacao"]["cenario_id"]
    antes, depois = ficha.acesso_publico(r), ficha.acesso_publico(r, rec_id)
    if antes is not None and len(antes):
        rec = cen["resumo"][cen["resumo"]["cenario_id"].eq(rec_id)].iloc[0]
        a_ = antes.loc[antes["minutos_atual"] > 60, "casos_ano"].sum()
        d_ = depois.loc[depois["minutos_efetivo"] > 60, "casos_ano"].sum()
        nv.destaques([
            ("Denúncias/ano a mais de 1 h hoje", formatar_numero(a_, 0),
             f"{r.rotulo_publico}, média de 2021 a 2025, {r.rotulo_territorio}."),
            (f"Com {rec['cenario']}", formatar_numero(d_, 0), "Mesmos municípios, tempo até o ponto de atendimento no cenário."),
            ("Redução", f"{formatar_numero(100 * (1 - d_ / a_), 0)}%" if a_ else "—", None)])
        st.caption(f"Acima: {r.rotulo_publico.lower()} em {r.rotulo_territorio}. Abaixo: a otimização, com os três "
                   "públicos juntos e todo o estado.")
    render_tab_cenarios(carregar_malha_simplificada(), cabecalho=False)
    nv.evidencia("localizacao", "escolhe sedes e paradas que mais reduzem os casos acima de 1 h.")
    nv.evidencia("demanda_binomial_negativa", "distribui a projeção de 2026 entre os municípios.")
    nv.evidencia("p_mediana", "levava os núcleos ao litoral, onde já há perícia.")
