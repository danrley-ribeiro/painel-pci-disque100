# -*- coding: utf-8 -*-
# %% [markdown]
# # TABNET DIVE/SC 02: gold e primeira análise
#
# Tabelas do esquema `tabnet_dive` (dicionário em `docs/dados/tabnet_dive_dicionario.md`)
# e algumas perguntas que a base já responde. **Notificação de saúde, não denúncia**:
# veja `docs/pipeline/tabnet_dive.md` para a diferença em relação ao Disque 100.

# %%
from _nb import CATEGORICA, garantir_base, sql, titulo

import plotly.express as px
import polars as pl

garantir_base()

# %% [markdown]
# ## 1. As tabelas

# %%
print(sql("SELECT tabela, camada, linhas, chave FROM meta.catalogo WHERE esquema = 'tabnet_dive' ORDER BY camada, tabela"))

# %%
print(sql("SELECT * FROM tabnet_dive.notificacoes WHERE tipo_violencia = 'total' ORDER BY casos DESC LIMIT 8"))

# %% [markdown]
# ## 2. Notificações por ano e grupo etário
#
# 2026 está incompleto (dados até a última atualização da DIVE).

# %%
por_ano = sql("""
    SELECT ano, grupo_etario, sum(casos) AS casos FROM tabnet_dive.notificacoes
    WHERE tipo_violencia = 'total' GROUP BY ALL ORDER BY ano
""")
ordem = ["crianca", "adolescente", "adulto", "idoso", "ignorado"]
px.bar(por_ano.to_pandas(), x="ano", y="casos", color="grupo_etario", category_orders={"grupo_etario": ordem},
       color_discrete_sequence=list(CATEGORICA), title="Notificações de violência em SC por ano e grupo etário"
       ).update_layout(xaxis=dict(dtick=1), xaxis_title=None, yaxis_title="notificações").show()

# %% [markdown]
# ## 3. Tipo de violência contra crianças e adolescentes
#
# Os tipos se sobrepõem (uma ficha pode marcar mais de um), então não se somam.

# %%
tipos = sql("""
    SELECT tipo_violencia, sum(casos) AS casos FROM tabnet_dive.notificacoes
    WHERE grupo_etario IN ('crianca', 'adolescente') AND tipo_violencia <> 'total' GROUP BY ALL ORDER BY casos
""")
px.bar(tipos.to_pandas(), x="casos", y="tipo_violencia", orientation="h",
       color_discrete_sequence=[CATEGORICA[0]], title="Crianças e adolescentes: notificações por tipo (2021 até hoje)"
       ).update_layout(xaxis_title="notificações", yaxis_title=None).show()

# %% [markdown]
# ## 4. Notificações de idosos por 10 mil habitantes
#
# Junta com `geo.dim_municipios` (população do Censo 2022). É taxa sobre a população
# total, não sobre os idosos (a população por faixa etária vem da fonte `ibge`).
# Municípios pequenos oscilam muito: ficam só os com 5 mil habitantes ou mais.

# %%
print(sql("""
    SELECT d.nome AS municipio, d.populacao_2022 AS populacao, sum(n.casos) AS casos,
           round(sum(n.casos) * 10000.0 / d.populacao_2022, 1) AS por_10_mil_hab
    FROM tabnet_dive.notificacoes n JOIN dim_municipios d USING (cod_ibge)
    WHERE n.tipo_violencia = 'total' AND n.grupo_etario = 'idoso' AND d.populacao_2022 >= 5000
    GROUP BY d.nome, d.populacao_2022 ORDER BY por_10_mil_hab DESC LIMIT 12
"""))

# %% [markdown]
# ## 5. Crianças e adolescentes: municípios com mais notificações
#
# Números absolutos acompanham o tamanho do município.

# %%
print(sql("""
    SELECT d.nome AS municipio, d.populacao_2022 AS populacao, sum(n.casos) AS casos
    FROM tabnet_dive.notificacoes n JOIN dim_municipios d USING (cod_ibge)
    WHERE n.tipo_violencia = 'total' AND n.grupo_etario IN ('crianca', 'adolescente')
    GROUP BY ALL ORDER BY casos DESC LIMIT 10
"""))
