# -*- coding: utf-8 -*-
# %% [markdown]
# # IBGE 00: visão geral e execução do pipeline
#
# **Issue #50** (CRISP 3, preparação): população dos 295 municípios de SC
# (Censo 2022, estimativas anuais e faixas etárias), para servir de
# denominador das taxas por habitante. Segue o padrão de ingestão da **#42**
# (modelo: fonte `geo`, #43), em camadas:
#
# | Camada | Onde fica | O que tem |
# | :--- | :--- | :--- |
# | Bronze | `data/bronze/ibge/<recurso>/` | resposta do SIDRA como veio, uma versão por coleta, com SHA-256 |
# | Silver | `data/silver/ibge/*.parquet` | dado limpo, tipado e aprovado no portão de qualidade |
# | Gold | esquema `ibge` em `data/database/fontes/fonte_ibge.duckdb` | modelo analítico, com descrição de cada coluna |
# | Controle | esquema `meta` na mesma base | execuções, cargas, qualidade e catálogo |
# | Base de trabalho | `data/database/grupo3.duckdb` | todas as fontes juntas (`python -m pipeline montar`) |
#
# | Notebook | Etapa |
# | :--- | :--- |
# | `00_ibge_visao_geral_pipeline` | parâmetros, controle de cargas e frescor (este) |
# | `01_ibge_bronze_coleta` | recursos do SIDRA e períodos coletados |
# | `02_ibge_silver_qualidade` | limpeza e portão de qualidade |
# | `03_ibge_gold_populacao` | tabelas finais e conferências |

# %%
from _nb import FONTE, RAIZ, garantir_base, sql, titulo

from pipeline.nucleo.config import carregar

garantir_base()
cfg = carregar().fonte(FONTE)
print("raiz do projeto:", RAIZ.name)

# %% [markdown]
# ## 1. Parâmetros
#
# Tudo que muda o resultado está em TOML: `config/pipeline.toml` (geral) e
# `config/fontes/ibge.toml` (tabelas SIDRA, variáveis, períodos, cobertura).

# %%
titulo("Recursos")
for nome, r in cfg["recursos"].items():
    print(f"{nome:24s} SIDRA {r['tabela']}  periodicidade={r.get('periodicidade')}  período={r['periodo']}")
print("\nmunicípios esperados:", cfg["municipios"]["quantidade_esperada"],
      "| ano de início completo:", cfg["municipios"]["ano_inicio_completo"])

# %% [markdown]
# ## 2. Controle de cargas e frescor

# %%
sql("""SELECT recurso, camada, status, linhas, periodo, data_carga
       FROM meta.v_cargas WHERE fonte = 'ibge' ORDER BY data_carga DESC LIMIT 12""")

# %%
sql("SELECT * FROM ibge.v_frescor")
