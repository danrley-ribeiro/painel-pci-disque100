"""Configuração comum dos notebooks da fonte tabnet_dive.

- coloca a raiz do repositório no sys.path (os notebooks importam `pipeline`);
- tema do Plotly com a paleta do painel (`streamlit_app/config.py`), gráficos
  também em PNG para quem abre o notebook no GitLab;
- `sql()`: consulta à base da fonte em modo leitura, com a tabela
  `dim_municipios` da base `geo` anexada (a junção por `cod_ibge` funciona sem
  montar a base de trabalho).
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

from streamlit_app.config import (CATEGORICA, FONTE, GRADE, LINHA_BASE, SUPERFICIE,  # noqa: E402
                                  TINTA_PRIMARIA, TINTA_SECUNDARIA)

pl.Config.set_tbl_rows(15)
pl.Config.set_tbl_width_chars(160)
pl.Config.set_fmt_str_lengths(60)

pio.templates["grupo3"] = go.layout.Template(layout=dict(
    font=dict(family=FONTE, size=13, color=TINTA_PRIMARIA),
    paper_bgcolor=SUPERFICIE, plot_bgcolor=SUPERFICIE,
    colorway=list(CATEGORICA),
    xaxis=dict(gridcolor=GRADE, linecolor=LINHA_BASE, zeroline=False, ticks=""),
    yaxis=dict(gridcolor=GRADE, linecolor=LINHA_BASE, zeroline=False, ticks=""),
    title=dict(font=dict(size=16, color=TINTA_PRIMARIA), x=0, xanchor="left"),
    legend=dict(orientation="h", y=-0.15, font=dict(color=TINTA_SECUNDARIA)),
    margin=dict(l=60, r=20, t=60, b=50),
))
pio.templates.default = "grupo3"
pio.renderers.default = "plotly_mimetype+png"
pio.defaults.default_width = 1000
pio.defaults.default_height = 440
pio.defaults.default_scale = 2

__all__ = ["RAIZ", "garantir_base", "sql", "titulo", "CATEGORICA", "TINTA_SECUNDARIA"]


def garantir_base(precisa_silver: bool = False) -> None:
    """Roda o pipeline se faltar algo que o notebook usa (num clone novo o silver e o bronze não vêm no git)."""
    from pipeline.fontes.tabnet_dive import FONTE, pipeline as tabnet, silver
    from pipeline.nucleo import base, etapas

    tem_base = Path(base.caminho_base(FONTE)).exists()
    tem_silver = all(etapas.caminho_silver(FONTE, t).exists() for t in silver.tabelas())
    if not tem_base or (precisa_silver and not tem_silver):
        print("gerando a base (python -m pipeline tabnet_dive)...")
        tabnet.executar()


def sql(consulta: str, *params) -> pl.DataFrame:
    """Consulta à base tabnet_dive (modo leitura), com `dim_municipios` da base geo, se existir."""
    from pipeline.nucleo import base

    with base.conexao("tabnet_dive", somente_leitura=True) as con:
        geo = Path(base.caminho_base("geo"))
        if geo.exists():
            con.execute(f"ATTACH '{geo.as_posix()}' AS geo_base (READ_ONLY)")
            con.execute("CREATE TEMP VIEW dim_municipios AS SELECT * FROM geo_base.geo.dim_municipios")
        return con.execute(consulta, list(params)).pl()


def titulo(texto: str) -> None:
    print("\n" + "=" * 78 + f"\n  {texto}\n" + "=" * 78)
