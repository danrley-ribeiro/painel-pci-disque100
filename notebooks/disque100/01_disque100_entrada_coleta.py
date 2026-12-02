# -*- coding: utf-8 -*-
# %% [markdown]
# # Disque 100 01: entrada e conciliação histórica
#
# A coleta (#45) é feita por `scripts/sync_disque100.py`, que baixa os
# microdados do MDHC, converte para Parquet em `data/raw/disque100/` e detecta
# semestres novos. O pipeline lê esses Parquets como recursos
# (`config/fontes/disque100.toml`) e confere cada arquivo contra
# `config/fontes/disque100_referencia.json` (hashes e totais históricos).
# Períodos novos entram sem exigir igualdade com os totais antigos; remoção,
# hash alterado ou período duplicado bloqueiam a carga.

# %%
from _nb import FONTE, RAIZ, garantir_base, sql, titulo

import json

import polars as pl

from pipeline.nucleo.config import carregar

garantir_base()
cfg = carregar().fonte(FONTE)

# %% [markdown]
# ## 1. Arquivos de entrada

# %%
linhas = []
for nome, r in cfg["recursos"].items():
    arq = RAIZ / r["arquivo"]
    linhas.append({"recurso": nome, "periodo": r["periodo"], "existe": arq.exists(),
                   "mb": round(arq.stat().st_size / 1024**2, 1) if arq.exists() else None})
pl.DataFrame(linhas)

# %% [markdown]
# ## 2. Catálogo de URLs oficiais
#
# `data/disque100_catalogo.json` guarda URLs e metadados fora do código.

# %%
catalogo = json.loads((RAIZ / "data" / "disque100_catalogo.json").read_text(encoding="utf-8"))
titulo(f"{len(catalogo)} arquivos no catálogo")
print(catalogo[0])

# %% [markdown]
# ## 3. Cargas da camada bronze registradas

# %%
sql("""SELECT recurso, status, linhas, periodo, data_carga FROM meta.v_cargas
       WHERE fonte = 'disque100' AND camada = 'bronze' ORDER BY periodo""")
