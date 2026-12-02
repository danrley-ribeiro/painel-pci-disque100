# -*- coding: utf-8 -*-
# %% [markdown]
# # Unidades 00: visão geral e execução do pipeline
#
# **Issue #49** (CRISP 3, preparação): as unidades da Polícia Científica de SC
# (superintendências e núcleos), raspadas do portal oficial, com município,
# contato, serviços e coordenadas. É a base do cálculo de distância da fonte
# `geo`. Segue o padrão de ingestão da **#42** (modelo: fonte `geo`, #43):
#
# | Camada | Onde fica | O que tem |
# | :--- | :--- | :--- |
# | Bronze | `data/bronze/unidades/pci_portal/` | páginas do portal como vieram, com SHA-256 |
# | Silver | `data/silver/unidades/*.parquet` | unidades e serviços limpos e aprovados no portão de qualidade |
# | Gold | esquema `unidades` em `data/database/fontes/fonte_unidades.duckdb` | `pci_unidades` e `pci_servicos` |
# | Controle | esquema `meta` na mesma base | execuções, cargas, qualidade e catálogo |
# | Base de trabalho | `data/database/grupo3.duckdb` | todas as fontes juntas (`python -m pipeline montar`) |
#
# | Notebook | Etapa |
# | :--- | :--- |
# | `00_unidades_visao_geral_pipeline` | parâmetros, controle de cargas e frescor (este) |
# | `01_unidades_bronze_coleta` | raspagem do portal |
# | `02_unidades_silver_qualidade` | limpeza e portão de qualidade |
# | `03_unidades_gold_pci` | tabelas finais, conferência das coordenadas e mapa |

# %%
from _nb import FONTE, RAIZ, garantir_base, sql, titulo

from pipeline.nucleo.config import carregar

garantir_base()
cfg = carregar().fonte(FONTE)
print("raiz do projeto:", RAIZ.name)

# %% [markdown]
# ## 1. Parâmetros
#
# `config/fontes/unidades.toml`: URL do portal, pausa entre páginas,
# periodicidade, limites de SC e a distância que sinaliza coordenada para
# conferência.

# %%
titulo("Recursos")
for nome, r in cfg["recursos"].items():
    print(f"{nome:14s} periodicidade={r.get('periodicidade')}  {r.get('url_lista')}")
print("\nalerta de divergência de coordenada (km):", cfg["coordenadas"]["alerta_divergencia_km"])

# %% [markdown]
# ## 2. Controle de cargas e frescor

# %%
sql("""SELECT recurso, camada, status, linhas, data_carga
       FROM meta.v_cargas WHERE fonte = 'unidades' ORDER BY data_carga DESC LIMIT 10""")

# %%
sql("SELECT * FROM unidades.v_frescor")
