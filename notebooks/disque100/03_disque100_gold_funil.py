# -*- coding: utf-8 -*-
# %% [markdown]
# # Disque 100 03: gold, base pericial e funil
#
# | Tabela | Conteúdo |
# | :--- | :--- |
# | `registros_sc` | universo de SC, só para auditoria do funil |
# | `fato_denuncias` | base final: demanda pericial de crianças e idosos desde 2021 |
# | `fato_pericial_criancas_idosos` | mesma base, exportada para a #33 |
# | `fato_pericial_sem_grupo` | registros periciais sem grupo identificado (entrada da #33) |
# | `funil_pericial` | etapas do recorte, comparadas com a N2 |
# | `conciliacao_ano` | totais anuais contra a base anterior |
#
# Colunas: [`docs/dados/disque100_dicionario.md`](../../docs/dados/disque100_dicionario.md).
# Chave de município: `cod_ibge`, a mesma de `geo.dim_municipios`.

# %%
from _nb import CATEGORICA, garantir_base, sql, titulo

import plotly.express as px

garantir_base()

# %% [markdown]
# ## 1. Funil pericial
#
# Cada etapa reduz o universo até a base final; as colunas `*_n2` trazem a
# referência da N2 e `diferenca_*` a distância (esperada: 0, exceto +1 por
# Balneário Piçarras, documentado).

# %%
sql("SELECT * FROM disque100.funil_pericial ORDER BY ordem")

# %% [markdown]
# ## 2. Conferência com a N2 por ano

# %%
sql("SELECT ano, registros, diferenca_registros, denuncias, diferenca_denuncias FROM disque100.conciliacao_ano ORDER BY ano")

# %% [markdown]
# ## 3. Denúncias por ano na base final

# %%
serie = sql("""SELECT extract(year FROM data_cadastro)::INT AS ano, count(DISTINCT id_denuncia) AS denuncias
               FROM disque100.fato_denuncias GROUP BY 1 ORDER BY 1""").to_pandas()
px.bar(serie, x="ano", y="denuncias", color_discrete_sequence=[CATEGORICA[0]],
       title="Denúncias periciais de crianças e idosos em SC, por ano",
       labels={"denuncias": "denúncias", "ano": ""}).show()

# %% [markdown]
# ## 4. Entrada da #33

# %%
titulo("Registros periciais sem grupo identificado")
print(sql("SELECT count(*) AS registros FROM disque100.fato_pericial_sem_grupo"))
