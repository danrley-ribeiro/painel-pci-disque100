# -*- coding: utf-8 -*-
# %% [markdown]
# # Antenas 02: gold, cobertura e isolamento (issue #30)
#
# Responde à issue: **quais municípios isolados têm pouca cobertura de telefonia móvel**, onde
# comunicar em campo e enviar laudos pode falhar.
#
# **Cuidado:** a planilha tem uma linha por operadora e estação, **sem raio de alcance**. O
# que se mede é a presença de infraestrutura (operadoras e antenas 4G/5G no município), não
# a área coberta.
#
# Regras (`config/fontes/conexis_antenas.toml`, seção `[cobertura]`):
#
# | Conceito | Regra |
# | :--- | :--- |
# | Isolado | mais de 50 km pela estrada até a unidade da Polícia Científica mais próxima |
# | Baixa cobertura | menos de 2 operadoras com 4G/5G, ou menos de 3 antenas 4G/5G |

# %%
from _nb import CATEGORICA, garantir_base, sql, titulo

import plotly.express as px
import polars as pl

garantir_base()

# %% [markdown]
# ## 1. As tabelas

# %%
print(sql("SELECT tabela, camada, linhas, chave FROM meta.catalogo WHERE esquema = 'conexis_antenas' ORDER BY camada, tabela"))

# %%
print(sql("""
    SELECT municipio, populacao_2022 AS pop, erbs, operadoras, erbs_4g, erbs_5g, erbs_por_10mil_hab AS erbs_10mil_hab,
           cobertura, round(distancia_rodoviaria_km, 1) AS km_pci, situacao
    FROM conexis_antenas.cobertura_municipio ORDER BY erbs DESC LIMIT 8
"""))

# %% [markdown]
# ## 2. Antenas por operadora e tecnologia em SC

# %%
tec = sql("""
    SELECT operadora, count(*) AS antenas, count(*) FILTER (tem_4g) AS com_4g, count(*) FILTER (tem_5g) AS com_5g
    FROM conexis_antenas.erbs GROUP BY operadora ORDER BY antenas DESC
""")
print(tec)
px.bar(tec.to_pandas(), x="operadora", y=["com_4g", "com_5g"], barmode="group",
       color_discrete_sequence=list(CATEGORICA), title="Antenas 4G e 5G por operadora em SC"
       ).update_layout(xaxis_title=None, yaxis_title="antenas").show()

# %% [markdown]
# ## 3. Situação dos 295 municípios

# %%
sit = sql("""
    SELECT situacao, count(*) AS municipios, sum(populacao_2022) AS populacao
    FROM conexis_antenas.cobertura_municipio GROUP BY situacao ORDER BY municipios DESC
""")
print(sit)

# %% [markdown]
# ## 4. Mapa das antenas
#
# Cada ponto é uma antena (coordenada em grau decimal). Os triângulos pretos são os
# municípios **isolados e com cobertura baixa** (sede do município, pela geo).

# %%
pontos = sql("SELECT operadora, latitude, longitude FROM conexis_antenas.erbs")
isol = sql("""
    SELECT c.municipio, m.sede_lat AS latitude, m.sede_lon AS longitude
    FROM conexis_antenas.v_isolados_baixa_cobertura c JOIN geo_base.geo.dim_municipios m USING (cod_ibge)
""")
fig = px.scatter(pontos.to_pandas(), x="longitude", y="latitude", color="operadora", opacity=0.55,
                 color_discrete_sequence=list(CATEGORICA), title="Antenas de telefonia móvel em SC")
fig.update_traces(marker=dict(size=3))
fig.add_scatter(x=isol["longitude"], y=isol["latitude"], mode="markers+text", text=isol["municipio"],
                textposition="top center", name="isolado e baixa cobertura",
                marker=dict(symbol="triangle-up", size=11, color="#111111"))
fig.update_yaxes(scaleanchor="x", scaleratio=1).update_layout(height=620, xaxis_title=None, yaxis_title=None)
fig.show(renderer="png")

# %% [markdown]
# ## 5. Os municípios isolados e com baixa cobertura (a lista da issue)
#
# Saída para o painel: `data/processed/sc_municipios_isolados_poucas_antenas.csv` e
# `data/processed/sc_antenas_movel_municipios.json`.

# %%
print(sql("SELECT * EXCLUDE (regiao_intermediaria) FROM conexis_antenas.v_isolados_baixa_cobertura"))

# %% [markdown]
# ## 6. Isolados: o que se observa
#
# Dos municípios isolados (mais de 50 km da PCI pela estrada), quantos têm cobertura adequada?

# %%
print(sql("""
    SELECT cobertura, count(*) AS municipios_isolados, sum(populacao_2022) AS populacao
    FROM conexis_antenas.cobertura_municipio WHERE isolado GROUP BY cobertura ORDER BY municipios_isolados DESC
"""))
print(sql("""
    SELECT municipio, populacao_2022 AS pop, round(distancia_rodoviaria_km, 1) AS km_pci, erbs, operadoras_dados,
           erbs_dados, cobertura
    FROM conexis_antenas.cobertura_municipio WHERE isolado AND cobertura <> 'adequada'
    ORDER BY distancia_rodoviaria_km DESC
"""))
