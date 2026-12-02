# -*- coding: utf-8 -*-
# %% [markdown]
# # IBGE 03: gold, população por município
#
# As tabelas finais do esquema `ibge`. Colunas e descrições:
# [`docs/dados/ibge_dicionario.md`](../../docs/dados/ibge_dicionario.md).
# Chave de município: `cod_ibge` (texto, 7 dígitos), a mesma de `geo.dim_municipios`.

# %%
from _nb import CATEGORICA, garantir_base, sql, titulo

import plotly.express as px

garantir_base()

# %% [markdown]
# ## 1. Catálogo

# %%
sql("SELECT tabela, camada, chave, linhas, descricao FROM meta.catalogo WHERE esquema = 'ibge' ORDER BY camada, tabela")

# %% [markdown]
# ## 2. Conferências
#
# O Censo 2022 tem de cobrir os 295 municípios e a soma das faixas etárias tem
# de bater com o total de cada município.

# %%
titulo("Cobertura e totais")
print(sql("SELECT count(*) AS municipios, sum(populacao) AS populacao_sc FROM ibge.censo_2022"))
print(sql("""SELECT count(*) AS municipios_divergentes FROM ibge.populacao_criancas_idosos
             WHERE populacao_criancas + populacao_adultos + populacao_idosos <> populacao_total"""))

# %% [markdown]
# ## 3. Crianças e idosos por município
#
# Percentual de idosos (60+) sobre a população; os 20 municípios com maior valor.

# %%
top = sql("""SELECT nome_municipio, pct_idosos FROM ibge.populacao_criancas_idosos
             ORDER BY pct_idosos DESC LIMIT 20""").to_pandas()
fig = px.bar(top.iloc[::-1], x="pct_idosos", y="nome_municipio", orientation="h",
             color_discrete_sequence=[CATEGORICA[0]],
             title="Municípios de SC com maior percentual de idosos (60+), Censo 2022",
             labels={"pct_idosos": "% de idosos", "nome_municipio": ""})
fig.update_layout(height=560)
fig.show()

# %% [markdown]
# ## 4. Série anual

# %%
serie = sql("SELECT ano, sum(populacao) AS populacao FROM ibge.populacao_anual GROUP BY ano ORDER BY ano").to_pandas()
px.line(serie, x="ano", y="populacao", markers=True, title="População de SC (Censo e estimativas IBGE)",
        labels={"populacao": "habitantes", "ano": ""}).show()
