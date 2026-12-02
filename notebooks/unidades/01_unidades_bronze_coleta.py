# -*- coding: utf-8 -*-
# %% [markdown]
# # Unidades 01: coleta e camada bronze
#
# A coleta lê a lista de unidades em
# <https://www.policiacientifica.sc.gov.br/unidades/> e a página de cada uma,
# com pausa entre as requisições. O bronze guarda o resultado como veio;
# reexecutar sem mudança no portal não reprocessa nada (hash). Unidade que
# saiu da lista continua sendo buscada pelo endereço conhecido e fica com
# `na_lista_do_portal = false`.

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
                   "idade_h": round(v.idade_horas, 1)})
pl.DataFrame(linhas)

# %% [markdown]
# ## 2. Amostra crua

# %%
titulo("Estrutura da resposta")
dados = bronze.ultima(FONTE, "pci_portal").ler_json()
print(type(dados).__name__, "com", len(dados), "itens")
primeiro = dados[0] if isinstance(dados, list) else next(iter(dados.items()))
print(str(primeiro)[:600])
