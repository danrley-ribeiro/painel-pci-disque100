# -*- coding: utf-8 -*-
# %% [markdown]
# # Geo 04: malha viária e transportes de SC
#
# Análise das camadas de transporte do gold:
#
# - `geo.rodovias`: 37 mil trechos do OpenStreetMap, de `motorway` a
#   `secondary`, com designação (BR/SC), jurisdição, faixas e pavimento;
# - `geo.rodovias_municipio`: extensão de cada rodovia dentro de cada município;
# - `geo.ferrovias` e `geo.transportes` (aeródromos, rodoviárias, balsas, portos);
# - `geo.indicadores_transporte`: uma linha por município, pronta para entrar
#   como variável explicativa na modelagem.
#
# **Sobre a fonte.** O OSM é colaborativo: a rede principal de SC é bem
# mapeada (99,5 % dos nós formam uma única rede conectada), mas tags opcionais
# como `surface` e `lanes` têm cobertura irregular (seção 5). Os números
# abaixo dizem o que está mapeado, não um cadastro oficial do DNIT ou da SIE.

# %%
from _nb import CATEGORICA, SEQUENCIAL_AZUL, TINTA_SECUNDARIA, garantir_base, geojson_municipios, mostrar_mapa, sql, titulo

import numpy as np
import plotly.graph_objects as go
import polars as pl
import shapely


garantir_base(precisa_silver=False)

# %% [markdown]
# ## 1. A rede em números

# %%
print(sql("""SELECT jurisdicao, round(sum(comprimento_km)) AS km, count(*) AS trechos,
                    round(100 * sum(comprimento_km) / sum(sum(comprimento_km)) OVER (), 1) AS pct_km
             FROM geo.rodovias GROUP BY 1 ORDER BY km DESC"""))
print(sql("""SELECT classe_base, round(sum(comprimento_km)) AS km,
                    round(sum(comprimento_km) FILTER (ligacao)) AS km_alcas
             FROM geo.rodovias GROUP BY 1 ORDER BY min(hierarquia)"""))

# %% [markdown]
# `sem_designacao` são vias principais sem número BR/SC: em geral avenidas
# urbanas classificadas como `primary`/`secondary` no OSM. `outra` são
# rodovias de outras UFs que entram em SC (ex.: PRC-280 na divisa com o Paraná).

# %%
rod = sql("SELECT jurisdicao, classe_base, geom_wkt FROM geo.rodovias")
geoms = shapely.simplify(shapely.from_wkt(rod["geom_wkt"].to_numpy()), 0.002)


def linhas(mascara):
    lat, lon = [], []
    for g in geoms[mascara]:
        c = shapely.get_coordinates(g)
        lat += c[:, 1].tolist() + [None]
        lon += c[:, 0].tolist() + [None]
    return lat, lon


jur = rod["jurisdicao"].to_numpy()
fig = go.Figure()
# ordem fixa: federal e estadual com as duas primeiras cores da paleta; o resto em cinza (contexto)
for nome, mascara, cor, largura in (
    ("Sem designação BR/SC", np.isin(jur, ["sem_designacao", "outra"]), "#c3c2b7", 0.8),
    ("Estaduais (SC)", jur == "estadual", CATEGORICA[1], 1.2),
    ("Federais (BR)", jur == "federal", CATEGORICA[0], 2.0),
):
    lat, lon = linhas(mascara)
    fig.add_trace(go.Scattergeo(lat=lat, lon=lon, mode="lines", name=nome, line=dict(color=cor, width=largura),
                                hoverinfo="skip"))
aer = sql("SELECT nome, iata, lat, lon FROM geo.transportes WHERE categoria = 'aerodromo' AND iata IS NOT NULL")
fig.add_trace(go.Scattergeo(lat=aer["lat"], lon=aer["lon"], mode="markers+text", name="Aeroportos (IATA)",
                            marker=dict(symbol="triangle-up", size=10, color="#0b0b0b", line=dict(color="#fcfcfb", width=1.5)),
                            text=aer["iata"], textposition="top center", textfont=dict(size=10, color=TINTA_SECUNDARIA),
                            customdata=aer["nome"], hovertemplate="%{customdata}<extra></extra>"))
fig.update_layout(title="Malha rodoviária principal de SC (OpenStreetMap) e aeroportos com código IATA")
mostrar_mapa(fig, 560)

# %% [markdown]
# ## 2. As rodovias mais extensas em SC

# %%
top = sql("""SELECT ref_principal AS rodovia, jurisdicao, round(sum(extensao_km), 1) AS km_em_sc,
                    count(DISTINCT cod_ibge) AS municipios
             FROM geo.rodovias_municipio WHERE jurisdicao IN ('federal', 'estadual')
             GROUP BY 1, 2 ORDER BY km_em_sc DESC LIMIT 15""")
print(top)
t = top.reverse()
fig = go.Figure(go.Bar(
    x=t["km_em_sc"], y=t["rodovia"], orientation="h",
    marker=dict(color=[CATEGORICA[0] if j == "federal" else CATEGORICA[1] for j in t["jurisdicao"]],
                cornerradius=4, line=dict(width=0)),
    customdata=t.select("jurisdicao", "municipios").to_numpy(),
    hovertemplate="<b>%{y}</b> (%{customdata[0]})<br>%{x:.0f} km em SC<br>%{customdata[1]} municípios<extra></extra>",
    text=[f"{v:.0f} km" for v in t["km_em_sc"]], textposition="outside", textfont=dict(color=TINTA_SECUNDARIA)))
fig.update_layout(title="As 15 rodovias com mais extensão mapeada em SC (azul: federal, laranja: estadual)",
                  xaxis_title="km dentro de SC (pistas somadas)", yaxis_title=None, height=560, bargap=0.25, showlegend=False)
fig.show()

# %% [markdown]
# **Atenção ao ler o km.** Em rodovia duplicada o OSM desenha uma linha por
# pista, então a BR-101 (duplicada em todo o litoral) aparece com quase o dobro
# da extensão da via. Para a extensão da *rodovia*, conte uma pista; para a
# *capacidade*, as duas. A tabela guarda o traçado como está no OSM.

# %% [markdown]
# ## 3. Indicadores por município

# %%
ind = sql("""SELECT d.nome, d.regiao_intermediaria, d.populacao_2022, d.area_km2, d.densidade_hab_km2, i.*
             FROM geo.indicadores_transporte i JOIN geo.dim_municipios d USING (cod_ibge)""")
print(ind.select("km_rodovias", "km_federal", "km_estadual", "densidade_viaria_km_km2", "n_rodovias",
                 "dist_sede_rodovia_federal_km", "dist_aeroporto_iata_km").describe())

# %%
titulo("por região intermediária")
print(ind.group_by("regiao_intermediaria").agg(
    pl.len().alias("municipios"),
    pl.col("km_rodovias").sum().round(0).alias("km_rodovias"),
    (pl.col("km_rodovias").sum() / pl.col("area_km2").sum()).round(3).alias("km_por_km2"),
    (pl.col("km_rodovias").sum() / pl.col("populacao_2022").sum() * 1000).round(2).alias("km_por_mil_hab"),
    (~pl.col("tem_rodovia_federal")).sum().alias("sem_br"),
    pl.col("dist_sede_rodovia_federal_km").median().round(1).alias("mediana_dist_br_km"),
).sort("km_por_km2", descending=True))

# %%
geojson = geojson_municipios()
escala = [[i / (len(SEQUENCIAL_AZUL) - 1), c] for i, c in enumerate(SEQUENCIAL_AZUL)]
fig = go.Figure(go.Choropleth(
    geojson=geojson, locations=ind["cod_ibge"], z=ind["densidade_viaria_km_km2"].clip(upper_bound=1.0),
    colorscale=escala, marker_line_color="#fcfcfb", marker_line_width=0.5,
    colorbar=dict(title="km/km²", ticksuffix="", len=0.6),
    customdata=ind.select("nome", "densidade_viaria_km_km2", "rodovias").to_numpy(),
    hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]:.3f} km/km²<br>%{customdata[2]}<extra></extra>"))
fig.update_layout(title="Densidade da malha rodoviária principal (km de rodovia por km², escala cortada em 1)")
mostrar_mapa(fig)

# %% [markdown]
# Densidade viária e densidade demográfica andam juntas (o litoral urbano tem
# as duas altas), mas não são a mesma coisa: no Oeste há municípios pouco
# densos cortados por uma BR, com densidade viária alta para o tamanho.

# %%
x = np.log10(ind["densidade_hab_km2"].to_numpy())
y = np.log10(np.maximum(ind["densidade_viaria_km_km2"].to_numpy(), 1e-3))
print(f"correlação (log x log) entre densidade demográfica e viária: {np.corrcoef(x, y)[0, 1]:.2f}")
fig = go.Figure(go.Scatter(
    x=ind["densidade_hab_km2"], y=ind["densidade_viaria_km_km2"].clip(lower_bound=1e-3), mode="markers",
    marker=dict(size=8, color=CATEGORICA[0], opacity=0.75, line=dict(color="#fcfcfb", width=1)),
    customdata=ind.select("nome", "regiao_intermediaria").to_numpy(),
    hovertemplate="<b>%{customdata[0]}</b> (%{customdata[1]})<br>%{x:.0f} hab/km²<br>%{y:.3f} km/km²<extra></extra>"))
fig.update_xaxes(type="log", title="habitantes por km² (escala log)")
fig.update_yaxes(type="log", title="km de rodovia por km² (escala log)")
fig.update_layout(title="Densidade viária x densidade demográfica, por município", showlegend=False)
fig.show()

# %% [markdown]
# ## 4. Municípios fora dos eixos federais
#
# Quantos municípios não são cortados por nenhuma BR e quão longe a sede fica
# do traçado federal mais próximo. É uma medida simples de isolamento em
# relação aos corredores principais.

# %%
sem_br = ind.filter(~pl.col("tem_rodovia_federal"))
print(f"{sem_br.height} de {ind.height} municípios sem BR no território "
      f"({sem_br['populacao_2022'].sum():,} habitantes)")
print(ind.sort("dist_sede_rodovia_federal_km", descending=True)
      .select("nome", "regiao_intermediaria", "populacao_2022", "dist_sede_rodovia_federal_km", "rodovias").head(10))

# %% [markdown]
# ## 5. Completude das tags do OSM
#
# Antes de usar `pavimentada`, `faixas` ou `velocidade_max_kmh` como variável,
# ver quanto da rede tem a informação. Pesado pela extensão:

# %%
print(sql("""SELECT jurisdicao,
                    round(100 * sum(comprimento_km) FILTER (pavimento IS NOT NULL) / sum(comprimento_km), 1) AS pct_com_pavimento,
                    round(100 * sum(comprimento_km) FILTER (pavimentada) / sum(comprimento_km) FILTER (pavimento IS NOT NULL), 1) AS pct_pavimentada_se_informado,
                    round(100 * sum(comprimento_km) FILTER (faixas IS NOT NULL) / sum(comprimento_km), 1) AS pct_com_faixas,
                    round(100 * sum(comprimento_km) FILTER (velocidade_max_kmh IS NOT NULL) / sum(comprimento_km), 1) AS pct_com_velocidade
             FROM geo.rodovias GROUP BY 1 ORDER BY 1"""))

# %% [markdown]
# ## 6. Ferrovias

# %%
print(sql("""SELECT situacao, round(sum(comprimento_km)) AS km, count(*) AS trechos FROM geo.ferrovias
             GROUP BY 1 ORDER BY km DESC"""))
print(sql("""SELECT coalesce(operador, '(sem operador)') AS operador, round(sum(comprimento_km)) AS km
             FROM geo.ferrovias WHERE situacao = 'em_operacao' GROUP BY 1 ORDER BY km DESC LIMIT 6"""))
print(sql("""SELECT d.nome, round(i.km_ferrovia_operacao, 1) AS km
             FROM geo.indicadores_transporte i JOIN geo.dim_municipios d USING (cod_ibge)
             WHERE i.km_ferrovia_operacao > 0 ORDER BY km DESC LIMIT 8"""))
print("municípios com ferrovia em operação:",
      sql("SELECT count(*) n FROM geo.indicadores_transporte WHERE km_ferrovia_operacao > 0")["n"][0])

# %% [markdown]
# ## 7. Terminais: aeroportos, rodoviárias, balsas e portos

# %%
print(sql("""SELECT categoria, count(*) AS total, count(cod_ibge) AS com_municipio, count(DISTINCT cod_ibge) AS municipios
             FROM geo.transportes GROUP BY 1 ORDER BY total DESC"""))
print(sql("""SELECT t.iata, t.icao, t.nome, d.nome AS municipio
             FROM geo.transportes t LEFT JOIN geo.dim_municipios d USING (cod_ibge)
             WHERE t.categoria = 'aerodromo' AND t.iata IS NOT NULL ORDER BY t.iata"""))

# %%
cobertura = ind.select(
    (pl.col("n_rodoviarias") > 0).sum().alias("municipios_com_rodoviaria"),
    pl.col("populacao_2022").filter(pl.col("dist_aeroporto_iata_km") <= 50).sum().alias("pop_ate_50km_aeroporto"),
    pl.col("populacao_2022").sum().alias("pop_total"),
)
print(cobertura.with_columns((pl.col("pop_ate_50km_aeroporto") / pl.col("pop_total") * 100).round(1)
                             .alias("pct_pop_ate_50km_de_aeroporto")))

# %% [markdown]
# Terminais rodoviários e de balsa dependem muito de quem mapeou a região:
# ausência no OSM não prova ausência no mundo. Para modelagem, prefira os
# indicadores de rodovia (rede bem mapeada) e use os de terminais com cautela.
