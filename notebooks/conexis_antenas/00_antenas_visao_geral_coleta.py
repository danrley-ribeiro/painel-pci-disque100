# -*- coding: utf-8 -*-
# %% [markdown]
# # Antenas 00: visão geral e coleta (bronze)
#
# Antenas (ERBs) de telefonia móvel de SC a partir do **Mapa de Antenas da Conexis**
# (dados da Anatel). Issue #30: avaliar a viabilidade de comunicação e de envio de laudos
# nas áreas isoladas.
#
# ```
# ZIP com planilha Excel  ->  bronze (o ZIP como veio)  ->  silver (só SC, Parquet)  ->  gold (DuckDB)
# ```
#
# - **Não é raspagem do mapa**: a página publica a relação completa das ERBs num ZIP, no
#   mesmo endereço, atualizada uma vez por mês.
# - O pipeline consulta toda semana; conteúdo igual (mesmo hash) vira `sem_mudanca`.

# %%
from _nb import garantir_base, sql, titulo

import polars as pl

from pipeline.fontes.conexis_antenas import FONTE, RECURSO
from pipeline.nucleo import bronze
from pipeline.nucleo.config import carregar

cfg = carregar().fonte(FONTE)
garantir_base(precisa_silver=True)

# %% [markdown]
# ## 1. Parâmetros (`config/fontes/conexis_antenas.toml`)

# %%
c = cfg["conexis"]
print("página:", c["url_pagina"])
print("ZIP (padrão, se o link não for achado na página):", c["url_zip_padrao"])
print("abas:", c["aba_dados"], "|", c["aba_resumo"])
print("periodicidade:", cfg["recursos"][RECURSO]["periodicidade"])

# %% [markdown]
# ## 2. O que está no bronze
#
# O ZIP **como veio** (imutável), com a URL, o status HTTP e o mês de referência lido da
# página ("Atualizado em: Setembro/2026" vira `2026-09`).

# %%
v = bronze.ultima(FONTE, RECURSO)
print(pl.DataFrame([{"recurso": RECURSO, "mb": round(v.bytes / 1e6, 1), "sha12": v.sha256[:12],
                     "coletado_em": v.coletado_em.strftime("%Y-%m-%d %H:%M"),
                     "referencia_fonte": v.metadados.get("referencia_fonte"),
                     "url": v.metadados.get("url")}]))

# %% [markdown]
# ## 3. Dentro do ZIP
#
# Uma planilha `.xlsx` (o nome muda todo mês, por isso é achada pela extensão) com duas
# abas: o **resumo** (ERBs por UF, empresa e tecnologia) e os **dados** (uma linha por
# operadora e estação do país inteiro). A leitura usa só a biblioteca padrão.

# %%
from pipeline.fontes.conexis_antenas import planilha

x = planilha.abrir_xlsx_do_zip(v.caminho)
print("abas:", list(planilha.abas(x)))
it = planilha.linhas(x, c["aba_dados"])
cabecalho = next(it)
print("colunas:", list(cabecalho.values()))
for _ in range(3):
    print(dict(zip(cabecalho.values(), list(next(it).values()))))

# %% [markdown]
# Repare na latitude e na longitude: `12S5437` é graus, minutos e segundos colados (12°54'37" S).
# A silver converte para grau decimal com sinal (veja o notebook 01).

# %% [markdown]
# ## 4. Frescor e controle de cargas
#
# Mesma visão do `python -m pipeline conexis_antenas --frescor`.

# %%
print(sql("SELECT recurso, periodicidade, ttl_horas, ultima_coleta, referencia_fonte, vence_em, situacao "
          "FROM conexis_antenas.v_frescor"))

# %%
print(sql("""
    SELECT recurso, camada, status, linhas, left(hash_conteudo, 12) AS hash, inicio
    FROM meta.cargas WHERE fonte = 'conexis_antenas' ORDER BY inicio DESC LIMIT 10
"""))
