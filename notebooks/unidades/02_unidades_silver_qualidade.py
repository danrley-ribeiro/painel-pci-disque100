# -*- coding: utf-8 -*-
# %% [markdown]
# # Unidades 02: silver, limpeza e portão de qualidade
#
# `pipeline/fontes/unidades/silver.py` extrai de cada página nome, sigla, tipo,
# contato e serviços (identificação, medicina legal, criminalística) com
# expressões regulares, e só deixa passar o que cumpre as regras:
#
# | Severidade | Efeito |
# | :--- | :--- |
# | `quarentena` | a linha vai para `data/quarentena/unidades/` com o motivo |
# | `bloqueia` | a carga inteira para (portal mudou de layout, unidades demais ou de menos) |
# | `alerta` | só registra em `meta.qualidade` |

# %%
from _nb import FONTE, garantir_base, sql, titulo

import polars as pl

from pipeline.fontes.unidades import silver

garantir_base(precisa_silver=True)

# %% [markdown]
# ## 1. Tabelas silver

# %%
titulo("Silver")
for nome in silver.TABELAS:
    df = pl.read_parquet(silver.caminho(nome))
    print(f"{nome:12s} {df.height:>4} linhas  colunas: {', '.join(df.columns)}")

# %% [markdown]
# ## 2. Resultado das regras na última execução

# %%
sql("""SELECT tabela, regra, severidade, avaliadas, falhas, aprovada
       FROM meta.qualidade
       WHERE fonte = 'unidades'
         AND id_execucao = (SELECT id_execucao FROM meta.qualidade WHERE fonte = 'unidades'
                            ORDER BY avaliado_em DESC LIMIT 1)
       ORDER BY tabela, regra""")
