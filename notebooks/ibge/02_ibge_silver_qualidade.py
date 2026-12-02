# -*- coding: utf-8 -*-
# %% [markdown]
# # IBGE 02: silver, limpeza e portão de qualidade
#
# O silver limpa e tipa cada recurso (`pipeline/fontes/ibge/silver.py`) e só
# deixa passar o que cumpre as regras. Severidades (`pipeline/nucleo/qualidade.py`):
#
# | Severidade | Efeito |
# | :--- | :--- |
# | `quarentena` | a linha vai para `data/quarentena/ibge/` com o motivo |
# | `bloqueia` | a carga inteira para (cobertura incompleta, valor fora do intervalo) |
# | `alerta` | só registra em `meta.qualidade` |

# %%
from _nb import FONTE, garantir_base, sql, titulo

import polars as pl

from pipeline.fontes.ibge import silver

garantir_base(precisa_silver=True)

# %% [markdown]
# ## 1. Tabelas silver

# %%
titulo("Silver")
for nome in silver.TABELAS:
    df = pl.read_parquet(silver.caminho(nome))
    print(f"{nome:24s} {df.height:>7,} linhas  colunas: {', '.join(df.columns)}")

# %% [markdown]
# ## 2. Resultado das regras na última execução

# %%
sql("""SELECT tabela, regra, severidade, avaliadas, falhas, aprovada
       FROM meta.qualidade
       WHERE fonte = 'ibge'
         AND id_execucao = (SELECT id_execucao FROM meta.qualidade WHERE fonte = 'ibge'
                            ORDER BY avaliado_em DESC LIMIT 1)
       ORDER BY tabela, regra""")

# %% [markdown]
# Regra `bloqueia` reprovada interrompe a carga e mantém a última saída válida.
