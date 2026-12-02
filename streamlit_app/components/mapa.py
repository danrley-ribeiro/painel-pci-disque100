"""Mapa coroplético comum das páginas (Plotly + carto-positron), com camadas de pontos ligáveis.

A malha vem simplificada e em cache (`carregar_malha_simplificada`); cada página só passa a tabela municipal
já agregada. Escala contínua (`coluna` numérica) ou categórica (`cores` com a ordem das categorias).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

import pandas as pd
import plotly.graph_objects as go

from streamlit_app.config import SEQUENCIAL_AZUL

CENTRO = dict(lat=-27.3, lon=-50.5)
ZOOM = 6.15


def _escala(cores: Sequence[str]) -> List[List]:
    n = len(cores) - 1
    return [[i / n, c] for i, c in enumerate(cores)]


def coropletico(df: pd.DataFrame, malha: Dict, coluna: str, *, rotulo: str, hover: pd.Series,
                cores: Optional[Dict[str, str]] = None, escala: Sequence[str] = SEQUENCIAL_AZUL,
                faixa: Optional[Sequence[float]] = None, altura: int = 560,
                pontos: Optional[List[Dict]] = None) -> go.Figure:
    """`df` com `cod_ibge`; `hover` alinhado a `df` (texto do município); `pontos`: camadas extras.

    Cada camada de `pontos` é um dict com lat, lon, texto, nome, cor, tamanho e (opcional) simbolo.
    """
    fig = go.Figure()
    if cores:
        for categoria, cor in cores.items():
            parte = df[df[coluna].eq(categoria)]
            if parte.empty:
                continue
            fig.add_trace(go.Choroplethmap(
                geojson=malha, featureidkey="properties.codarea", locations=parte["cod_ibge"], z=[1] * len(parte),
                colorscale=[[0, cor], [1, cor]], showscale=False, marker_line_width=0.3, marker_line_color="#ffffff",
                marker_opacity=0.82, name=categoria, showlegend=True, text=hover.loc[parte.index],
                hovertemplate="%{text}<extra></extra>"))
    else:
        valores = df[coluna]
        lim = faixa or (float(valores.quantile(0.02)), float(valores.quantile(0.98)))
        fig.add_trace(go.Choroplethmap(
            geojson=malha, featureidkey="properties.codarea", locations=df["cod_ibge"], z=valores,
            zmin=lim[0], zmax=lim[1], colorscale=_escala(escala), marker_line_width=0.3, marker_line_color="#ffffff",
            marker_opacity=0.85, text=hover, hovertemplate="%{text}<extra></extra>",
            colorbar=dict(title=dict(text=rotulo, side="right"), thickness=12, len=0.75, x=0.99)))
    for camada in pontos or []:
        fig.add_trace(go.Scattermap(
            lat=camada["lat"], lon=camada["lon"], mode="markers", name=camada["nome"], text=camada["texto"],
            marker=dict(size=camada.get("tamanho", 9), color=camada.get("cor", "#0b0b0b"),
                        symbol=camada.get("simbolo", "circle")),
            hovertemplate="%{text}<extra></extra>"))
    fig.update_layout(map=dict(style="carto-positron", center=CENTRO, zoom=ZOOM), height=altura,
                      margin=dict(l=0, r=0, t=0, b=0), uirevision="mapa",
                      legend=dict(orientation="h", y=-0.02, yanchor="top", x=0, bgcolor="rgba(255,255,255,0.85)"))
    return fig


def camada_pci(unidades: pd.DataFrame) -> Dict:
    return {"lat": unidades["lat"], "lon": unidades["lon"], "texto": unidades["nome"], "nome": "Polícia Científica (30)",
            "cor": "#0b0b0b", "tamanho": 8}
