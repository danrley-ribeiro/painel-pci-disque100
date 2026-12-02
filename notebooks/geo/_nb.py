"""Configuração comum dos notebooks da fonte geo.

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

from streamlit_app.config import (CATEGORICA, FONTE, GRADE, LINHA_BASE, ORDINAL_DISTANCIA,  # noqa: E402
                                  SEQUENCIAL_AZUL, SUPERFICIE, TINTA_PRIMARIA, TINTA_SECUNDARIA)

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
    hoverlabel=dict(bgcolor="#ffffff", bordercolor=LINHA_BASE, font=dict(family=FONTE)),
))
pio.templates.default = "grupo3"
pio.renderers.default = "plotly_mimetype+png"
pio.defaults.default_width = 1000
pio.defaults.default_height = 460
pio.defaults.default_scale = 2

__all__ = ["RAIZ", "garantir_base", "sql", "titulo", "CATEGORICA", "SEQUENCIAL_AZUL", "ORDINAL_DISTANCIA",
           "TINTA_SECUNDARIA", "GRADE", "mapa_base", "mostrar_mapa", "geojson_municipios"]


def sql(consulta: str, *params) -> pl.DataFrame:
    """Consulta à base da fonte geo em modo leitura (não trava o pipeline)."""
    from pipeline.nucleo import base

    with base.conexao("geo", somente_leitura=True) as con:
        return con.execute(consulta, list(params)).pl()


def garantir_base(precisa_silver: bool = False) -> None:
    """Roda o pipeline geo se faltar algo que o notebook usa.

    A base `data/database/fontes/fonte_geo.duckdb` vem no git; o silver não
    (`data/silver/` se regenera). Num clone novo, notebook que lê o silver
    dispara `python -m pipeline geo` (uns 4 minutos, coleta das fontes).
    """
    from pathlib import Path

    from pipeline.fontes.geo import pipeline as geo, silver
    from pipeline.nucleo import base

    tem_base = Path(base.caminho_base("geo")).exists()
    if tem_base:
        with base.conexao("geo", somente_leitura=True) as con:
            tem_base = con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'geo'").fetchone()[0] > 0
    tem_silver = all(silver.caminho(t).exists() for t in silver.TABELAS)
    if not tem_base or (precisa_silver and not tem_silver):
        print("gerando a base geo (python -m pipeline geo)...")
        geo.executar()


def titulo(texto: str) -> None:
    print("\n" + "=" * 78 + f"\n  {texto}\n" + "=" * 78)


def geojson_municipios(coluna: str = "geom_wkt_painel") -> dict:
    """Malha de `geo.malha_municipios` como GeoJSON para o Plotly (id = cod_ibge).

    O IBGE publica o anel externo no sentido anti-horário (padrão GeoJSON); o
    Plotly, como o D3, quer o sentido horário. Sem reorientar, o polígono pinta
    o mundo inteiro menos o município. É o mesmo ajuste de `rewind_para_d3`.
    """
    import shapely
    from shapely.geometry import mapping
    from shapely.geometry.polygon import orient

    def horario(g):
        if g.geom_type == "Polygon":
            return orient(g, sign=-1.0)
        return shapely.MultiPolygon([orient(p, sign=-1.0) for p in g.geoms])

    malha = sql(f"SELECT cod_ibge, {coluna} AS wkt FROM geo.malha_municipios")
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": r["cod_ibge"], "geometry": mapping(horario(shapely.from_wkt(r["wkt"])))}
        for r in malha.to_dicts()]}


# Mapas saem só em PNG: a versão interativa embute a malha inteira em JSON
# (~1,5 MB por mapa) e incharia o repositório a cada execução. Para explorar
# um mapa no Jupyter, troque para RENDERER_MAPA = None antes de rodar.
RENDERER_MAPA = "png"


def mapa_base(fig: go.Figure, altura: int = 540) -> go.Figure:
    """Enquadramento de SC para mapas Scattergeo/Choropleth."""
    fig.update_geos(fitbounds="locations", visible=False, projection_type="mercator",
                    bgcolor=SUPERFICIE)
    fig.update_layout(height=altura, margin=dict(l=10, r=10, t=60, b=10))
    return fig


def mostrar_mapa(fig: go.Figure, altura: int = 540) -> None:
    mapa_base(fig, altura).show(renderer=RENDERER_MAPA)
