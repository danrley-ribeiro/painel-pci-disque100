# -*- coding: utf-8 -*-
# %% [markdown]
# # Geo 05: acessibilidade às unidades da Polícia Científica
#
# Quão longe cada município está da unidade pericial mais próxima, por dois
# critérios:
#
# - **linha reta** (haversine), da sede do município até a unidade;
# - **distância rodoviária**: menor caminho pela malha do OSM (motorway a
#   secondary), somando em linha reta o trecho de acesso entre o ponto e a rede.
#
# O painel usava só a linha reta a partir do centroide e avisava que "na serra
# a estrada pode dar 1,5 vez isso". Agora dá para medir.
#
# **Isto não é tempo de deslocamento.** Não há velocidade, relevo, trânsito
# nem horário. É distância pela estrada.
#
# Também fecha a tarefa da issue #43: *conferir as coordenadas das unidades
# levantadas por Manuela e Vinicius*.

# %%
from _nb import CATEGORICA, ORDINAL_DISTANCIA, TINTA_SECUNDARIA, garantir_base, geojson_municipios, mostrar_mapa, sql, titulo

import numpy as np
import plotly.graph_objects as go
import polars as pl
import shapely

from pipeline.nucleo.config import carregar

cfg = carregar().fonte("geo")["acessibilidade"]
garantir_base(precisa_silver=True)

ac = sql("""SELECT d.nome, d.regiao_intermediaria, d.populacao_2022, a.*
            FROM geo.acessibilidade_pci a JOIN geo.dim_municipios d USING (cod_ibge)""")
FAIXAS = [cfg["faixa_proxima"], cfg["faixa_intermediaria"], cfg["faixa_distante"]]

# %% [markdown]
# ## 1. Conferência das coordenadas das unidades
#
# Para cada unidade: em que município a coordenada realmente cai (ponto no
# polígono do IBGE), a que distância fica da borda do município declarado e da
# sede dele, e a que distância da malha rodoviária.

# %%
un = sql("""SELECT sigla, municipio_declarado, cod_ibge_declarado, cod_ibge_localizado, conferencia_coordenada,
                   distancia_borda_km, distancia_sede_km, acesso_rede_km, lat, lon
            FROM geo.unidades_pci ORDER BY distancia_sede_km DESC""")
print(un.group_by("conferencia_coordenada").len())
print(un.drop("lat", "lon"))

# %% [markdown]
# **Resultado:** as 30 coordenadas caem dentro do município declarado e todas a
# menos de 1,1 km da sede municipal. Isso também mostra o **limite da
# precisão**: a coordenada é do centro da cidade, não do endereço da unidade
# (o JSON traz o endereço, mas sem geocodificação). Para distância entre
# municípios, que é o uso aqui, um erro de 1 km não muda a unidade mais
# próxima. Para mapa de rua, não serve. Geocodificar os endereços fica como
# sugestão para a dupla dona da fonte `unidades`.

# %% [markdown]
# ## 2. Linha reta x estrada

# %%
print(ac.select("distancia_linha_reta_km", "distancia_rodoviaria_km", "sinuosidade", "acesso_origem_km").describe())

# %%
fig = go.Figure()
lim = float(ac["distancia_rodoviaria_km"].max()) * 1.05
for fator, rotulo in ((1.0, "estrada = linha reta"), (1.5, "estrada = 1,5 × linha reta")):
    fig.add_trace(go.Scatter(x=[0, lim / fator], y=[0, lim], mode="lines", line=dict(color="#c3c2b7", width=1, dash="dot"),
                             hoverinfo="skip", showlegend=False))
    fig.add_annotation(x=lim / fator * 0.93, y=lim * 0.93, text=rotulo, showarrow=False,
                       font=dict(size=11, color=TINTA_SECUNDARIA), xanchor="right")
fig.add_trace(go.Scatter(
    x=ac["distancia_linha_reta_km"], y=ac["distancia_rodoviaria_km"], mode="markers", showlegend=False,
    marker=dict(size=8, color=CATEGORICA[0], opacity=0.75, line=dict(color="#fcfcfb", width=1)),
    customdata=ac.select("nome", "pci_rodoviaria_municipio", "sinuosidade").to_numpy(),
    hovertemplate="<b>%{customdata[0]}</b><br>até %{customdata[1]}<br>reta %{x:.1f} km, estrada %{y:.1f} km"
                  "<br>sinuosidade %{customdata[2]:.2f}<extra></extra>"))
fig.update_layout(title="Distância até a unidade pericial mais próxima: linha reta x estrada, por município",
                  xaxis_title="linha reta, sede -> unidade (km)", yaxis_title="pela malha rodoviária (km)", height=560)
fig.show()

# %% [markdown]
# A mediana da sinuosidade fica em torno de **1,3**: pela estrada, o
# percurso é 30 % maior que a reta. A cauda passa de 2 em vales e serras.
# A sinuosidade fica nula quando a reta tem menos de 2 km (unidade na própria
# cidade), porque aí a razão não diz nada.

# %%
titulo("maior sinuosidade (reta >= 2 km)")
print(ac.sort("sinuosidade", descending=True, nulls_last=True)
      .select("nome", "pci_rodoviaria_municipio", "distancia_linha_reta_km", "distancia_rodoviaria_km", "sinuosidade").head(10))

# %% [markdown]
# **Navegantes** é o caso extremo, e é real: a sede fica a 2,3 km da unidade de
# Itajaí em linha reta, do outro lado do rio Itajaí-Açu. Pela estrada são cerca
# de 24 km, contornando o estuário até uma ponte. Na prática, a travessia
# se faz de balsa, que a rede rodoviária não modela.

# %%
from pipeline.fontes.geo import rede as rede_viaria, silver

rede = rede_viaria.construir(silver.ler("rodovias"))
nav = ac.filter(pl.col("nome") == "Navegantes").row(0, named=True)
unid = un.filter(pl.col("sigla") == nav["pci_rodoviaria_sigla"]).row(0, named=True)
rota = rede_viaria.caminho(rede, (nav["lat"], nav["lon"]), (unid["lat"], unid["lon"]))
fig = go.Figure()
# contorno dos dois municípios, para dar o contexto do rio entre eles
contexto = sql("""SELECT m.cod_ibge, d.nome, m.geom_wkt FROM geo.malha_municipios m JOIN geo.dim_municipios d USING (cod_ibge)
                  WHERE d.nome IN ('Navegantes', 'Itajaí')""")
for r in contexto.to_dicts():
    g = shapely.from_wkt(r["geom_wkt"])
    for parte in getattr(g, "geoms", [g]):
        x, y = parte.exterior.xy
        fig.add_trace(go.Scattergeo(lat=list(y), lon=list(x), mode="lines", fill="toself", fillcolor="rgba(195,194,183,0.18)",
                                    line=dict(color="#c3c2b7", width=1), hoverinfo="skip", showlegend=False))
    c = g.representative_point()
    fig.add_trace(go.Scattergeo(lat=[c.y], lon=[c.x], mode="text", text=[r["nome"]], showlegend=False, hoverinfo="skip",
                                textfont=dict(size=12, color=TINTA_SECUNDARIA)))
fig.add_trace(go.Scattergeo(lat=[p[0] for p in rota], lon=[p[1] for p in rota], mode="lines", name="pela estrada",
                            line=dict(color=CATEGORICA[0], width=3)))
fig.add_trace(go.Scattergeo(lat=[nav["lat"], unid["lat"]], lon=[nav["lon"], unid["lon"]], mode="lines", name="linha reta",
                            line=dict(color=CATEGORICA[1], width=2, dash="dash")))
fig.add_trace(go.Scattergeo(lat=[nav["lat"], unid["lat"]], lon=[nav["lon"], unid["lon"]], mode="markers+text",
                            text=["Sede de Navegantes", "PCI Itajaí"], textposition=["top left", "bottom right"],
                            marker=dict(size=10, color="#0b0b0b"), showlegend=False, hoverinfo="skip"))
fig.update_geos(fitbounds="locations", visible=False)
km = lambda v: f"{v:.1f}".replace(".", ",")
fig.update_layout(title=f"Navegantes -> PCI Itajaí: {km(nav['distancia_linha_reta_km'])} km em linha reta, "
                        f"{km(nav['distancia_rodoviaria_km'])} km pela estrada", height=560)
fig.show()

# %% [markdown]
# ## 3. Faixas de distância: o que muda com a estrada
#
# Mesmas faixas do painel (até 25 km, 25 a 50 km, acima de 50 km).

# %%
cruz = ac.group_by("faixa_linha_reta", "faixa_rodoviaria").len().pivot(on="faixa_rodoviaria", index="faixa_linha_reta",
                                                                          values="len").fill_null(0)
print(cruz.select("faixa_linha_reta", *[f for f in FAIXAS if f in cruz.columns]))

# %%
resumo = []
for criterio, col in (("Linha reta", "faixa_linha_reta"), ("Pela estrada", "faixa_rodoviaria")):
    for f in FAIXAS:
        sub = ac.filter(pl.col(col) == f)
        resumo.append({"criterio": criterio, "faixa": f, "municipios": sub.height, "populacao": int(sub["populacao_2022"].sum())})
resumo = pl.DataFrame(resumo)
print(resumo)

fig = go.Figure()
for i, criterio in enumerate(("Linha reta", "Pela estrada")):
    s = resumo.filter(pl.col("criterio") == criterio)
    fig.add_trace(go.Bar(x=[f.replace(" da unidade pericial", "") for f in s["faixa"]], y=s["municipios"], name=criterio,
                         marker=dict(color=CATEGORICA[i], cornerradius=4), text=s["municipios"], textposition="outside",
                         textfont=dict(color=TINTA_SECUNDARIA),
                         customdata=s["populacao"], hovertemplate=f"<b>{criterio}</b><br>%{{x}}: %{{y}} municípios"
                                                                  "<br>%{customdata:,} habitantes<extra></extra>"))
fig.update_layout(title="Municípios por faixa de distância até a unidade pericial mais próxima",
                  yaxis_title="municípios", barmode="group", bargap=0.3, bargroupgap=0.08)
fig.show()

# %% [markdown]
# Pela linha reta, só 11 municípios (98 mil habitantes) ficam a mais de 50 km
# de uma unidade. Pela estrada, são 65 (468 mil habitantes), quase seis vezes
# mais. Nenhum município melhora de faixa: a estrada só empurra para cima. A
# faixa "acima de 50 km" do painel subestima bastante o isolamento pericial.

# %%
ordem = {f: i for i, f in enumerate(FAIXAS)}
geojson = geojson_municipios()
fig = go.Figure()
for f, cor in zip(FAIXAS, ORDINAL_DISTANCIA):
    sub = ac.filter(pl.col("faixa_rodoviaria") == f)
    fig.add_trace(go.Choropleth(geojson=geojson, locations=sub["cod_ibge"], z=[ordem[f]] * sub.height, showscale=False,
                                colorscale=[[0, cor], [1, cor]], marker_line_color="#fcfcfb", marker_line_width=0.5,
                                name=f, showlegend=True,
                                customdata=sub.select("nome", "distancia_rodoviaria_km", "pci_rodoviaria_municipio").to_numpy(),
                                hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]:.0f} km pela estrada até "
                                              "%{customdata[2]}<extra></extra>"))
fig.add_trace(go.Scattergeo(lat=un["lat"], lon=un["lon"], mode="markers", name="Unidade da PCI",
                            marker=dict(symbol="diamond", size=9, color="#0b0b0b", line=dict(color="#fcfcfb", width=1.5)),
                            text=un["municipio_declarado"], hovertemplate="PCI %{text}<extra></extra>"))
fig.update_layout(title="Distância rodoviária da sede até a unidade pericial mais próxima")
mostrar_mapa(fig)

# %% [markdown]
# ## 4. Quando a unidade mais próxima muda
#
# Em alguns municípios, a unidade mais próxima em linha reta não é a mais
# próxima pela estrada. Para a gestão, isso diz para onde o perito de fato vai.

# %%
muda = ac.filter(~pl.col("mesma_unidade"))
print(f"{muda.height} municípios ({muda['populacao_2022'].sum():,} hab.) trocam de unidade mais próxima")
print(muda.select("nome", "pci_linha_reta_municipio", "distancia_linha_reta_km", "pci_rodoviaria_municipio",
                  "distancia_rodoviaria_km").sort("distancia_rodoviaria_km", descending=True))

# %% [markdown]
# ## 5. Por região intermediária

# %%
reg = ac.group_by("regiao_intermediaria").agg(
    pl.len().alias("municipios"),
    pl.col("distancia_linha_reta_km").median().round(1).alias("mediana_reta_km"),
    pl.col("distancia_rodoviaria_km").median().round(1).alias("mediana_estrada_km"),
    pl.col("sinuosidade").median().round(2).alias("sinuosidade_mediana"),
    (pl.col("populacao_2022").filter(pl.col("distancia_rodoviaria_km") > cfg["faixa_intermediaria_km"]).sum()
     / pl.col("populacao_2022").sum() * 100).round(1).alias("pct_pop_acima_50km_estrada"),
).sort("mediana_estrada_km", descending=True)
print(reg)

# %% [markdown]
# ## 6. Método antigo do painel, para comparação
#
# O painel media do **centroide** em linha reta. Entre o centroide e a sede há
# até dezenas de km nos municípios grandes, então os dois métodos discordam
# mesmo em linha reta.

# %%
print(ac.select(
    (pl.col("distancia_centroide_linha_reta_km") - pl.col("distancia_linha_reta_km")).abs().median().round(1).alias("mediana_dif_km"),
    (pl.col("distancia_centroide_linha_reta_km") - pl.col("distancia_linha_reta_km")).abs().max().round(1).alias("max_dif_km"),
    (pl.col("pci_centroide_sigla") != pl.col("pci_linha_reta_sigla")).sum().alias("unidade_diferente"),
))

# %% [markdown]
# ## 7. Limitações
#
# - **Rede até `secondary`.** Estradas `tertiary` e vicinais ficam de fora.
#   Onde a sede só se liga à rede por uma delas, o trecho entra em linha reta
#   (`acesso_origem_km`) e a distância pode sair subestimada; os casos acima de
#   5 km estão marcados em `alerta_acesso`. Para incluir `tertiary`, basta
#   acrescentá-la em `[recursos.osm_rodovias] classes` no `geo.toml`; a coleta
#   fica bem maior.
# - **Sem balsas.** A travessia por balsa (Navegantes–Itajaí, São Francisco do
#   Sul, rio Uruguai) não está na rede, então a distância pela estrada é um
#   teto nesses casos.
# - **Rede só de SC.** Rotas que passariam pelo Paraná ou pelo Rio Grande do
#   Sul não são consideradas.
# - **Coordenadas das unidades no centro da cidade** (seção 1).
# - **Não é tempo.** Velocidade, relevo e trânsito estão fora do modelo.

# %%
print(ac.filter(pl.col("alerta_acesso")).select("nome", "acesso_origem_km", "distancia_rodoviaria_km"))
