"""Blocos repetidos nas páginas: título, números em destaque e a linha do modelo por trás de cada resultado.

O texto de cada modelo (selo, métrica, anotação de auditoria) vem do registro único (`sc_registro_modelos.json`).
"""

from __future__ import annotations

import html
from typing import Any, Dict, Optional, Sequence, Tuple

import streamlit as st

from streamlit_app.data_loader import carregar_registro_modelos

# Páginas registradas pelo app.py (chave -> st.Page), para links entre páginas.
PAGINAS: Dict[str, Any] = {}

COR_SELO = {"sustenta a decisão": ("#0f5132", "#d1e7dd"), "pouco conclusivo": ("#664d03", "#fff3cd"),
            "descartado": ("#842029", "#f8d7da"), "referência": ("#41464b", "#e2e3e5")}

CSS = """
<style>
.pg-titulo { font-size: 1.75rem; font-weight: 750; letter-spacing: -.4px; color: #0b0b0b; line-height: 1.15; margin: 0 0 .15rem; }
.pg-sub { font-size: .95rem; color: #52514e; margin-bottom: .9rem; }
.pg-modelo { font-size: .86rem; color: #3b3a36; border-left: 3px solid #c3c2b7; padding: .15rem .6rem; margin: .2rem 0 .3rem; }
.pg-selo { display: inline-block; font-size: .72rem; font-weight: 650; padding: 1px 8px; border-radius: 10px; margin: 0 4px; }
</style>
"""


def estilo() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def cabecalho(titulo: str, subtitulo: str = "") -> None:
    st.markdown(f'<div class="pg-titulo">{html.escape(titulo)}</div>'
                + (f'<div class="pg-sub">{_md(subtitulo)}</div>' if subtitulo else ""), unsafe_allow_html=True)


def destaques(itens: Sequence[Tuple[str, str, Optional[str]]]) -> None:
    """Linha de números em destaque: (rótulo, valor, ajuda)."""
    for coluna, (rotulo, valor, ajuda) in zip(st.columns(len(itens)), itens):
        coluna.metric(rotulo, valor, help=ajuda)


def selo(nome: str, texto: Optional[str] = None) -> str:
    tinta, fundo = COR_SELO.get(nome, COR_SELO["referência"])
    return f'<span class="pg-selo" style="color:{tinta};background:{fundo}">{html.escape(texto or nome)}</span>'


# Nome simples de cada modelo nas páginas (o nome técnico fica nos detalhes e na página Modelos e validação).
NOME_SIMPLES = {
    "apriori": "Perfis que se repetem", "classificacao_xgboost": "Denúncias sem grupo da vítima",
    "efeito_distancia": "Efeito da distância", "moran_lisa": "Concentração no mapa",
    "serie_conjunto": "Previsão mensal", "localizacao": "Escolha dos locais",
    "demanda_binomial_negativa": "Demanda por município", "p_mediana": "Alternativa pelo tempo médio",
    "zonas_kmeans": "Agrupamento em zonas", "zonas_densidade": "Agrupamento alternativo",
    "comparacao_publicos": "Crianças x idosos", "indicio_subnotificacao": "Indício de subnotificação",
    "subnotificacao_distancia_publico": "Distância e telefonia no registro",
}
CONFIABILIDADE = {"sustenta a decisão": "confiável", "pouco conclusivo": "indicativo", "descartado": "descartado",
                  "referência": "referência"}


def evidencia(modelo_id: str, leitura: str = "", registro: Optional[Dict[str, Any]] = None) -> None:
    """Uma linha em linguagem simples (o que o resultado diz e quão confiável é); o técnico fica num expansor."""
    registro = registro or carregar_registro_modelos()
    m = registro["modelos"].get(modelo_id)
    if not m:
        return
    nome = NOME_SIMPLES.get(modelo_id, m["modelo"])
    rotulo = CONFIABILIDADE.get(m["selo"], m["selo"])
    st.markdown(f'<div class="pg-modelo"><b>{html.escape(nome)}</b>{selo(m["selo"], rotulo)}'
                + (f" {_md(leitura)}" if leitura else "") + "</div>", unsafe_allow_html=True)
    with st.expander("Detalhes técnicos", expanded=False):
        st.caption(f"**{m['modelo']}** ({m['tipo']}). Validação: {m['validacao']}. Métrica: {m['metrica']}. "
                   f"Referência: {m['referencia']}.")
        st.caption(("**Anotação de auditoria:** " if m["selo"] in ("pouco conclusivo", "descartado") else "")
                   + m["nota_auditoria"] + (f" Fonte: `{m['fonte']}`." if m.get("fonte") else ""))


def _md(texto: str) -> str:
    """Negrito do Markdown dentro de blocos HTML (o resto do texto é escapado)."""
    partes = html.escape(texto).split("**")
    return "".join(f"<b>{p}</b>" if i % 2 else p for i, p in enumerate(partes))
