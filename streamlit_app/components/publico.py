"""Filtros globais do painel, guardados entre as páginas: público e região.

Os demais controles (limiar, cenário, camadas do mapa) ficam nas páginas que os usam.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import List, Optional

import streamlit as st

PUBLICOS = {"Crianças, adolescentes e idosos": "total", "Crianças e adolescentes": "criancas", "Pessoas idosas": "idosos"}
ROTULO = {v: k for k, v in PUBLICOS.items()}
# Regiões geográficas intermediárias do IBGE em SC (geo.dim_municipios)
REGIOES = ["Blumenau", "Caçador", "Chapecó", "Criciúma", "Florianópolis", "Joinville", "Lages"]
ESTADO = "Santa Catarina"


TODOS = "Todos os municípios"


@dataclass
class Recorte:
    publico: str
    regiao: Optional[str]
    cod_ibge: Optional[str] = None
    municipio: Optional[str] = None

    @property
    def rotulo_publico(self) -> str:
        return ROTULO[self.publico]

    @property
    def rotulo_territorio(self) -> str:
        if self.municipio:
            return self.municipio
        return ESTADO if self.regiao is None else f"Região de {self.regiao}"


def barra_lateral(regioes: Optional[List[str]] = None) -> Recorte:
    regioes = regioes or REGIOES
    st.sidebar.markdown("**Recorte**")
    publico = st.sidebar.radio("Público", list(PUBLICOS), key="g_publico",
                               help="Os grupos se sobrepõem: uma denúncia com vítima criança e idosa conta nos dois.")
    regiao = st.sidebar.selectbox("Região intermediária (7 em SC)", [ESTADO] + regioes, key="g_regiao",
                                  help="Regiões geográficas intermediárias do IBGE (2017): Blumenau, Caçador, Chapecó, "
                                       "Criciúma, Florianópolis, Joinville e Lages.")
    from streamlit_app import consultas

    lista = consultas.municipios(None if regiao == ESTADO else regiao)
    nomes = [TODOS] + lista["nome"].tolist()
    if st.session_state.get("g_municipio") not in nomes:
        st.session_state["g_municipio"] = TODOS
    municipio = st.sidebar.selectbox("Município", nomes, key="g_municipio",
                                     help="Digite para buscar. Mostra a ficha do município e o destaca nos mapas.")
    st.sidebar.caption("Período: 2021 a 06/2026 (2026 só com o 1º semestre).")
    cod = None if municipio == TODOS else str(lista.loc[lista["nome"].eq(municipio), "cod_ibge"].iloc[0])
    return Recorte(PUBLICOS[publico], None if regiao == ESTADO else regiao, cod, None if cod is None else municipio)


def regional(r: Recorte) -> tuple[Recorte, str]:
    """Recorte e legenda das páginas que só têm resultado por região intermediária.

    Com um município escolhido e o estado inteiro na região, usa a região do município.
    """
    if r.regiao is None and r.cod_ibge:
        from streamlit_app import consultas

        lista = consultas.municipios()
        achado = lista.loc[lista["cod_ibge"].astype(str).eq(r.cod_ibge), "regiao_intermediaria"]
        if len(achado):
            r = replace(r, regiao=str(achado.iloc[0]))
    territorio = ESTADO if r.regiao is None else f"Região de {r.regiao}"
    if r.municipio:
        territorio += f" (onde fica {r.municipio})"
    return r, (f"Público: {r.rotulo_publico} · {territorio}. Estes resultados existem só por região intermediária do "
               "IBGE; cada uma leva o nome da cidade-polo. Não há série por município.")


def atual() -> Recorte:
    """O recorte já escolhido na barra lateral (as páginas chamam depois do app.py)."""
    publico = PUBLICOS.get(st.session_state.get("g_publico", list(PUBLICOS)[0]), "total")
    regiao = st.session_state.get("g_regiao", ESTADO)
    regiao = None if regiao == ESTADO else regiao
    municipio = st.session_state.get("g_municipio", TODOS)
    cod = None
    if municipio and municipio != TODOS:
        from streamlit_app import consultas

        lista = consultas.municipios(regiao)
        achado = lista.loc[lista["nome"].eq(municipio), "cod_ibge"]
        cod = str(achado.iloc[0]) if len(achado) else None
    return Recorte(publico, regiao, cod, municipio if cod else None)
