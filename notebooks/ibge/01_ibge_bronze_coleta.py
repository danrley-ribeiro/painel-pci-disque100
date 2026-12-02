# -*- coding: utf-8 -*-
# %% [markdown]
# # IBGE 01: coleta e camada bronze
#
# O bronze guarda **a resposta do SIDRA exatamente como veio**. Reexecutar sem
# mudança na fonte não baixa nem grava nada de novo (idempotência por hash), e
# a coleta incremental só busca anos que ainda não estão no bronze.
#
# | Recurso | Tabela SIDRA | Conteúdo |
# | :--- | :--- | :--- |
# | `censo_populacao` | 4714 | população, área e densidade (Censo 2022) |
# | `estimativas_populacao` | 6579 | estimativas anuais da população |
# | `censo_faixa_etaria` | 9514 | população por faixa etária (Censo 2022) |

# %%
from _nb import FONTE, garantir_base, titulo

import polars as pl

from pipeline.nucleo import bronze
from pipeline.nucleo.config import carregar

garantir_base(precisa_silver=True)
cfg = carregar().fonte(FONTE)

# %% [markdown]
# ## 1. O que está no bronze

# %%
linhas = []
for recurso in cfg["recursos"]:
    vs = bronze.versoes(FONTE, recurso)
    v = vs[-1]
    linhas.append({"recurso": recurso, "versoes": len(vs), "kb": round(v.bytes / 1024),
                   "sha12": v.sha256[:12], "coletado_em": v.coletado_em.strftime("%Y-%m-%d %H:%M"),
                   "anos_no_bronze": ", ".join(map(str, v.metadados.get("anos_no_bronze", [])))[:40],
                   "referencia_fonte": v.metadados.get("referencia_fonte")})
pl.DataFrame(linhas)

# %% [markdown]
# ## 2. Amostra crua
#
# A primeira linha do SIDRA é o cabeçalho com o nome das colunas (`V`, `D1C`...).

# %%
titulo("Censo 2022: cabeçalho e 1º município")
dados = bronze.ultima(FONTE, "censo_populacao").ler_json()
print(dados[0])
print(dados[1])
