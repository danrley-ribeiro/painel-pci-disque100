"""Configuração comum dos notebooks da fonte disque100.

- coloca a raiz do repositório no sys.path (os notebooks importam `pipeline`);
- tema do Plotly com a mesma paleta do painel (`streamlit_app/config.py`);
- renderer `plotly_mimetype+png`: interativo no Jupyter e PNG para quem abre
  o notebook no GitLab ou fora do Jupyter;
- atalhos `sql()` (consulta à base DuckDB em modo leitura) e `titulo()`.
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import plotly.graph_objects as go  # noqa: E402
import plotly.io as pio  # noqa: E402
import polars as pl  # noqa: E402

from streamlit_app.config import (CATEGORICA, FONTE as FONTE_TIPO, GRADE, LINHA_BASE,  # noqa: E402
                                  SEQUENCIAL_AZUL, SUPERFICIE, TINTA_PRIMARIA, TINTA_SECUNDARIA)

pl.Config.set_tbl_rows(15)
pl.Config.set_tbl_width_chars(160)
pl.Config.set_fmt_str_lengths(60)

pio.templates["grupo3"] = go.layout.Template(layout=dict(
    font=dict(family=FONTE_TIPO, size=13, color=TINTA_PRIMARIA),
    paper_bgcolor=SUPERFICIE, plot_bgcolor=SUPERFICIE,
    colorway=list(CATEGORICA),
    xaxis=dict(gridcolor=GRADE, linecolor=LINHA_BASE, zeroline=False, ticks=""),
    yaxis=dict(gridcolor=GRADE, linecolor=LINHA_BASE, zeroline=False, ticks=""),
    title=dict(font=dict(size=16, color=TINTA_PRIMARIA), x=0, xanchor="left"),
    legend=dict(orientation="h", y=-0.15, font=dict(color=TINTA_SECUNDARIA)),
    margin=dict(l=60, r=20, t=60, b=50),
    hoverlabel=dict(bgcolor="#ffffff", bordercolor=LINHA_BASE, font=dict(family=FONTE_TIPO)),
))
pio.templates.default = "grupo3"
pio.renderers.default = "plotly_mimetype+png"
pio.defaults.default_width = 1000
pio.defaults.default_height = 460
pio.defaults.default_scale = 2

__all__ = ["RAIZ", "FONTE", "garantir_base", "sql", "titulo", "CATEGORICA", "SEQUENCIAL_AZUL", "TINTA_SECUNDARIA", "GRADE"]

FONTE = "disque100"


def sql(consulta: str, *params) -> pl.DataFrame:
    """Consulta à base da fonte disque100 em modo leitura (não trava o pipeline)."""
    from pipeline.nucleo import base

    with base.conexao("disque100", somente_leitura=True) as con:
        return con.execute(consulta, list(params)).pl()


def garantir_base(precisa_silver: bool = False) -> None:
    """Roda o pipeline disque100 se faltar algo que o notebook usa.

    A base `data/database/fontes/fonte_disque100.duckdb` vem no git; o silver não
    (`data/silver/` se regenera). Num clone novo, notebook que lê o silver
    dispara `python -m pipeline disque100` (alguns minutos, converte os microdados).
    """
    from pathlib import Path

    from pipeline.fontes.disque100 import pipeline as fonte_pipeline
    from pipeline.nucleo import base

    tem_base = Path(base.caminho_base(FONTE)).exists()
    if tem_base:
        with base.conexao(FONTE, somente_leitura=True) as con:
            tem_base = con.execute(
                "SELECT count(*) FROM information_schema.tables WHERE table_schema = ?", [FONTE]).fetchone()[0] > 0
    if not tem_base:
        print("gerando a base disque100 (python -m pipeline disque100)...")
        fonte_pipeline.executar()


def titulo(texto: str) -> None:
    print("\n" + "=" * 78 + f"\n  {texto}\n" + "=" * 78)
