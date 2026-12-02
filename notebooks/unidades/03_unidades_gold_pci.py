# -*- coding: utf-8 -*-
# %% [markdown]
# # Unidades 03: gold, unidades e serviços da PCI-SC
#
# | Tabela | Conteúdo |
# | :--- | :--- |
# | `unidades.pci_unidades` | uma linha por unidade (chave `slug`), com `cod_ibge`, coordenada e contato |
# | `unidades.pci_servicos` | endereço, telefone, horário e ponto do mapa de cada serviço |
#
# Colunas: [`docs/dados/unidades_dicionario.md`](../../docs/dados/unidades_dicionario.md).
# A chave de município é `cod_ibge` (texto, 7 dígitos), a mesma de `geo.dim_municipios`.

# %%
from _nb import CATEGORICA, garantir_base, sql, titulo

import plotly.express as px

garantir_base()

# %% [markdown]
# ## 1. Catálogo

# %%
sql("SELECT tabela, camada, chave, linhas, descricao FROM meta.catalogo WHERE esquema = 'unidades' ORDER BY camada, tabela")

# %% [markdown]
# ## 2. Conferências
#
# Toda unidade precisa de município (`cod_ibge`) e coordenada dentro de SC.

# %%
titulo("Cobertura")
print(sql("""SELECT count(*) AS unidades,
                    count(cod_ibge) AS com_municipio,
                    count(lat) AS com_coordenada,
                    count(*) FILTER (WHERE conferir_coordenada) AS a_conferir
             FROM unidades.pci_unidades"""))

# %%
sql("SELECT tipo, count(*) AS unidades FROM unidades.pci_unidades GROUP BY tipo ORDER BY unidades DESC")

# %% [markdown]
# ## 3. Divergência entre mapa do portal e referência
#
# Quando a coordenada do mapa e a da referência ficam mais longe que o
# parâmetro `alerta_divergencia_km`, a unidade é sinalizada.

# %%
sql("""SELECT sigla, municipio, divergencia_referencia_km, origem_coordenada
       FROM unidades.pci_unidades WHERE divergencia_referencia_km IS NOT NULL
       ORDER BY divergencia_referencia_km DESC LIMIT 10""")

# %% [markdown]
# ## 4. Localização das unidades

# %%
pontos = sql("SELECT sigla, nome, tipo, lat, lon FROM unidades.pci_unidades WHERE lat IS NOT NULL").to_pandas()
fig = px.scatter(pontos, x="lon", y="lat", color="tipo", hover_name="sigla",
                 color_discrete_sequence=list(CATEGORICA), title="Unidades da PCI-SC",
                 labels={"lon": "longitude", "lat": "latitude"})
fig.update_yaxes(scaleanchor="x")
fig.show()
