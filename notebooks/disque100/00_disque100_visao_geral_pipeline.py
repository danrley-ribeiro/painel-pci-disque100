# -*- coding: utf-8 -*-
# %% [markdown]
# # Disque 100 00: visão geral e execução do pipeline
#
# **Issues #45 e #46** (CRISP 3, preparação): extração dos microdados do
# Disque 100 (2011 a 2026/1) e limpeza e carga no DuckDB, no padrão de
# ingestão da **#42** (modelo: fonte `geo`, #43).
#
# | Etapa | Onde | O que tem |
# | :--- | :--- | :--- |
# | Entrada (#45) | `data/raw/disque100/*.parquet` | microdados brutos por ano/semestre, sincronizados por `scripts/sync_disque100.py` |
# | Silver | `data/silver/disque100/` | registros de SC limpos, com `cod_ibge` validado pela fonte geo |
# | Gold | esquema `disque100` em `data/database/fontes/fonte_disque100.duckdb` | base pericial, universo de SC e funil |
# | Controle | esquema `meta` na mesma base | execuções, cargas, qualidade e catálogo |
# | Base de trabalho | `data/database/grupo3.duckdb` | todas as fontes juntas (`python -m pipeline montar`) |
#
# | Notebook | Etapa |
# | :--- | :--- |
# | `00_disque100_visao_geral_pipeline` | parâmetros e controle de cargas (este) |
# | `01_disque100_entrada_coleta` | arquivos de entrada e conciliação histórica |
# | `02_disque100_silver_qualidade` | limpeza e qualidade por período |
# | `03_disque100_gold_funil` | base pericial, funil e conferência com a N2 |

# %%
from _nb import FONTE, RAIZ, garantir_base, sql, titulo

from pipeline.nucleo.config import carregar

garantir_base()
cfg = carregar().fonte(FONTE)
print("raiz do projeto:", RAIZ.name)

# %% [markdown]
# ## 1. Parâmetros
#
# `config/fontes/disque100.toml`: UF, campos obrigatórios, recorte do funil
# (ano inicial, categorias periciais e excluídas), referência da N2 e um
# recurso por arquivo de entrada.

# %%
titulo("Recorte e funil")
print("UF:", cfg["limpeza"]["uf"], "| ano inicial:", cfg["funil"]["ano_inicial"])
print("categorias periciais:", cfg["funil"]["categorias_periciais"])
print("categorias excluídas:", cfg["funil"]["categorias_excluidas"])
print("recursos de entrada:", len(cfg["recursos"]))

# %% [markdown]
# ## 2. Controle de cargas

# %%
sql("""SELECT camada, status, count(*) AS cargas, sum(linhas) AS linhas
       FROM meta.v_cargas WHERE fonte = 'disque100' GROUP BY ALL ORDER BY camada, status""")

# %%
sql("SELECT tabela, camada, linhas, descricao FROM meta.catalogo WHERE esquema = 'disque100' ORDER BY camada, tabela")
