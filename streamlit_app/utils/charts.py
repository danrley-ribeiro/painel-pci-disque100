"""
Tema e gráficos plotly.

Uma escala por figura, cor presa à entidade (não à posição) pra filtrar não
repintar nada, legenda só com 2+ séries, números em pt-BR.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import pandas as pd
import plotly.graph_objects as go

from streamlit_app.config import (
    CATEGORICA,
    COR_FOCO,
    COR_PCI,
    COR_RODOVIA,
    FONTE,
    GRADE,
    LINHA_BASE,
    SEQUENCIAL_AZUL,
    TINTA_DISCRETA,
    TINTA_PRIMARIA,
    TINTA_SECUNDARIA,
)

SEPARADORES_BR = {"thousands": ".", "decimal": ","}

ALTURA_PADRAO = 380
ALTURA_BAIXA = 300


def aplicar_tema(
    fig: go.Figure,
    *,
    altura: int = ALTURA_PADRAO,
    titulo_x: str = "",
    titulo_y: str = "",
    mostrar_legenda: Optional[bool] = None,
    grade_x: bool = False,
    grade_y: bool = True,
) -> go.Figure:
    """mostrar_legenda=None: decide pelo numero de series (2+ mostra)."""
    if mostrar_legenda is None:
        mostrar_legenda = len([t for t in fig.data if t.showlegend is not False]) >= 2

    fig.update_layout(
        height=altura,
        margin=dict(l=8, r=8, t=8, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONTE, size=12, color=TINTA_SECUNDARIA),
        separators=".,",
        showlegend=mostrar_legenda,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(size=11, color=TINTA_SECUNDARIA),
            title_text="",
        ),
        hoverlabel=dict(
            bgcolor="#ffffff",
            bordercolor=LINHA_BASE,
            font=dict(family=FONTE, size=12, color=TINTA_PRIMARIA),
        ),
        bargap=0.28,
        bargroupgap=0.06,
    )
    fig.update_xaxes(
        title_text=titulo_x,
        title_font=dict(size=11, color=TINTA_DISCRETA),
        tickfont=dict(size=11, color=TINTA_DISCRETA),
        showgrid=grade_x,
        gridcolor=GRADE,
        gridwidth=1,
        zeroline=False,
        linecolor=LINHA_BASE,
        showline=True,
        ticks="outside",
        ticklen=4,
        tickcolor=LINHA_BASE,
    )
    fig.update_yaxes(
        title_text=titulo_y,
        title_font=dict(size=11, color=TINTA_DISCRETA),
        tickfont=dict(size=11, color=TINTA_DISCRETA),
        showgrid=grade_y,
        gridcolor=GRADE,
        gridwidth=1,
        zeroline=False,
        linecolor=LINHA_BASE,
        showline=False,
        ticks="",
    )
    return fig


def barras_horizontais(
    df: pd.DataFrame,
    *,
    coluna_categoria: str,
    coluna_valor: str,
    rotulo_valor: str,
    cor: str = CATEGORICA[0],
    sufixo_dica: str = "",
    colunas_extra: Optional[Dict[str, str]] = None,
    altura: int = ALTURA_PADRAO,
) -> go.Figure:
    """Ranking, maior em cima."""
    dados = df.sort_values(coluna_valor, ascending=True)
    extras = colunas_extra or {}

    linhas_dica = [f"<b>%{{y}}</b>", f"{rotulo_valor}: %{{x:,.1f}}{sufixo_dica}"]
    customdata: Optional[Any] = None
    if extras:
        customdata = dados[list(extras.keys())].to_numpy()
        for i, rotulo in enumerate(extras.values()):
            linhas_dica.append(f"{rotulo}: %{{customdata[{i}]}}")

    fig = go.Figure(
        go.Bar(
            x=dados[coluna_valor],
            y=dados[coluna_categoria],
            orientation="h",
            marker=dict(color=cor, cornerradius=4),
            customdata=customdata,
            hovertemplate="<br>".join(linhas_dica) + "<extra></extra>",
            showlegend=False,
        )
    )
    return aplicar_tema(fig, altura=altura, titulo_x=rotulo_valor, grade_x=True, grade_y=False)


def barras_empilhadas(
    df: pd.DataFrame,
    *,
    coluna_categoria: str,
    series: Sequence[tuple],
    rotulo_valor: str,
    horizontal: bool = True,
    altura: int = ALTURA_PADRAO,
) -> go.Figure:
    """series = [(coluna, rotulo, cor), ...]. o vão de 2px separa os segmentos"""
    fig = go.Figure()
    for coluna, rotulo, cor in series:
        eixo = dict(y=df[coluna_categoria], x=df[coluna]) if horizontal else dict(
            x=df[coluna_categoria], y=df[coluna]
        )
        fig.add_trace(
            go.Bar(
                name=rotulo,
                orientation="h" if horizontal else "v",
                marker=dict(color=cor, line=dict(color="#fcfcfb", width=2), cornerradius=3),
                hovertemplate=f"<b>%{{{'y' if horizontal else 'x'}}}</b><br>{rotulo}: "
                              f"%{{{'x' if horizontal else 'y'}:,.0f}}<extra></extra>",
                **eixo,
            )
        )
    fig.update_layout(barmode="stack")
    return aplicar_tema(
        fig,
        altura=altura,
        titulo_x=rotulo_valor if horizontal else "",
        titulo_y="" if horizontal else rotulo_valor,
        grade_x=horizontal,
        grade_y=not horizontal,
    )


def series_temporal(
    df: pd.DataFrame,
    *,
    coluna_x: str,
    series: Sequence[tuple],
    rotulo_valor: str,
    titulo_x: str = "",
    marcar_parcial: Optional[Any] = None,
    altura: int = ALTURA_PADRAO,
) -> go.Figure:
    """
    marcar_parcial: x do periodo incompleto. Sai pontilhado e anotado pra
    ninguem ler como queda.
    """
    fig = go.Figure()
    for coluna, rotulo, cor in series:
        fig.add_trace(
            go.Scatter(
                x=df[coluna_x],
                y=df[coluna],
                name=rotulo,
                mode="lines+markers",
                line=dict(color=cor, width=2),
                marker=dict(color=cor, size=8, line=dict(color="#fcfcfb", width=2)),
                hovertemplate=f"<b>%{{x}}</b><br>{rotulo}: %{{y:,.0f}}<extra></extra>",
            )
        )

    fig.update_layout(hovermode="x unified")
    fig = aplicar_tema(fig, altura=altura, titulo_x=titulo_x, titulo_y=rotulo_valor)

    if marcar_parcial is not None and len(df):
        fig.add_vline(
            x=marcar_parcial,
            line=dict(color=TINTA_DISCRETA, width=1, dash="dot"),
        )
        fig.add_annotation(
            x=marcar_parcial,
            yref="paper",
            y=1.0,
            text="cobertura parcial",
            showarrow=False,
            font=dict(size=10, color=TINTA_DISCRETA),
            xanchor="right",
            yanchor="bottom",
        )
    return fig


def coropleto(
    df: pd.DataFrame,
    geojson: Dict[str, Any],
    *,
    coluna_id: str,
    coluna_valor: str,
    rotulo_valor: str,
    colunas_extra: Optional[Dict[str, str]] = None,
    altura: int = 520,
) -> go.Figure:
    # codarea da malha já é o código IBGE de 7 dígitos, junta direto
    extras = colunas_extra or {}
    linhas_dica = [f"<b>%{{customdata[0]}}</b>", f"{rotulo_valor}: %{{z:,.1f}}"]
    colunas_custom = [c for c in extras.keys()]
    for i, rotulo in enumerate(extras.values(), start=1):
        linhas_dica.append(f"{rotulo}: %{{customdata[{i}]}}")

    fig = go.Figure(
        go.Choropleth(
            geojson=geojson,
            featureidkey="properties.codarea",
            locations=df[coluna_id],
            z=df[coluna_valor],
            customdata=df[["municipio"] + colunas_custom].to_numpy(),
            colorscale=[[i / (len(SEQUENCIAL_AZUL) - 1), c] for i, c in enumerate(SEQUENCIAL_AZUL)],
            marker=dict(line=dict(color="#334155", width=0.4)),
            hovertemplate="<br>".join(linhas_dica) + "<extra></extra>",
            colorbar=dict(
                title=dict(text=rotulo_valor, side="right", font=dict(size=11, color=TINTA_DISCRETA)),
                thickness=12,
                len=0.85,
                tickfont=dict(size=10, color=TINTA_DISCRETA),
                outlinewidth=0,
            ),
        )
    )
    fig.update_geos(fitbounds="locations", visible=False)
    fig.update_layout(
        height=altura,
        margin=dict(l=0, r=0, t=0, b=0),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=0,
            xanchor="left",
            x=0,
            bgcolor="rgba(252,252,251,0.85)",
            bordercolor=LINHA_BASE,
            borderwidth=1,
            font=dict(size=10, color=TINTA_SECUNDARIA),
            title_text="",
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONTE, size=12, color=TINTA_SECUNDARIA),
        separators=".,",
        hoverlabel=dict(
            bgcolor="#ffffff",
            bordercolor=LINHA_BASE,
            font=dict(family=FONTE, size=12, color=TINTA_PRIMARIA),
        ),
    )
    return fig


def camada_rodovias(fig: go.Figure, eixos: Sequence[Dict[str, Any]]) -> go.Figure:
    """Tudo cinza, federal mais grossa. Cor fica só pro valor."""
    for grupo, largura, tracado in (("federal", 2.0, "solid"), ("estadual", 1.2, "solid")):
        do_grupo = [e for e in eixos if e.get("tipo") == grupo]
        for i, eixo in enumerate(do_grupo):
            coords = eixo.get("coords") or []
            if not coords:
                continue
            fig.add_trace(
                go.Scattergeo(
                    lat=[c[0] for c in coords],
                    lon=[c[1] for c in coords],
                    mode="lines",
                    line=dict(color=COR_RODOVIA, width=largura, dash=tracado),
                    opacity=0.55,
                    name="Rodovias federais" if grupo == "federal" else "Rodovias estaduais",
                    legendgroup=grupo,
                    showlegend=(i == 0),
                    hovertemplate=f"<b>{eixo.get('nome', '')}</b><br>{eixo.get('descricao', '')}"
                                  "<extra></extra>",
                )
            )
    return fig


def camada_unidades_periciais(fig: go.Figure, df_pci: pd.DataFrame) -> go.Figure:
    if df_pci.empty or "lat" not in df_pci.columns:
        return fig
    validas = df_pci[(df_pci["lat"].notna()) & (df_pci["lat"] != 0)]
    if validas.empty:
        return fig

    for tipo, simbolo, tamanho in (
        ("Superintendência Regional", "square", 11),
        ("Núcleo Regional", "diamond", 8),
    ):
        do_tipo = validas[validas["tipo"] == tipo] if "tipo" in validas.columns else validas
        if do_tipo.empty:
            continue
        fig.add_trace(
            go.Scattergeo(
                lat=do_tipo["lat"],
                lon=do_tipo["lon"],
                mode="markers",
                marker=dict(
                    color=COR_PCI,
                    size=tamanho,
                    symbol=simbolo,
                    line=dict(color="#fcfcfb", width=1.4),
                ),
                name=tipo,
                customdata=do_tipo[["municipio", "sigla"]].to_numpy()
                if "sigla" in do_tipo.columns else do_tipo[["municipio", "municipio"]].to_numpy(),
                hovertemplate="<b>%{customdata[0]}</b><br>" + tipo
                              + "<br>%{customdata[1]}<extra></extra>",
            )
        )
    return fig


def camada_focos(
    fig: go.Figure,
    df_focos: pd.DataFrame,
    *,
    coluna_valor: str,
    rotulo_valor: str,
) -> go.Figure:
    """anel vazado pra nao esconder a cor do municipio embaixo"""
    if df_focos.empty or "lat" not in df_focos.columns:
        return fig
    validas = df_focos[df_focos["lat"].notna()]
    if validas.empty:
        return fig

    fig.add_trace(
        go.Scattergeo(
            lat=validas["lat"],
            lon=validas["lng"],
            mode="markers",
            marker=dict(
                color="rgba(0,0,0,0)",
                size=17,
                symbol="circle",
                line=dict(color=COR_FOCO, width=3),
            ),
            name=f"Focos: {len(validas)} municípios de maior incidência",
            customdata=validas[["municipio", coluna_valor]].to_numpy(),
            hovertemplate="<b>%{customdata[0]}</b><br>" + rotulo_valor
                          + ": %{customdata[1]:,.1f}<extra></extra>",
        )
    )
    return fig


def cores_para(chaves: Sequence[str]) -> Dict[str, str]:
    """mesma chave, mesma cor, não importa o filtro"""
    return {chave: CATEGORICA[i % len(CATEGORICA)] for i, chave in enumerate(chaves)}
