# -*- coding: utf-8 -*-
# %% [markdown]
# # TABNET DIVE/SC 00: visão geral e coleta (bronze)
#
# Notificações de violência doméstica, sexual e outras do **TABNET da DIVE/SC**
# (base SINAN), de 2021 até o ano corrente, por município de residência em SC.
# Issues #47 (coleta) e #48 (limpeza e carga).
#
# ```
# TABNET (POST)  ->  bronze (JSON por ano)  ->  silver (Parquet por ano)  ->  gold (DuckDB)
# ```
#
# - **Um recurso por ano** (`notificacoes_<ano>`): o ano novo entra sozinho.
# - **Dez consultas por ano**, uma por tipo de violência (e uma sem filtro, o `total`).
# - Rodar de novo não duplica: conteúdo igual (mesmo hash) vira `sem_mudanca`.

# %%
from _nb import garantir_base, sql, titulo

import polars as pl

from pipeline.fontes.tabnet_dive import FONTE, anos, coleta
from pipeline.nucleo import bronze
from pipeline.nucleo.config import carregar

cfg = carregar().fonte(FONTE)
garantir_base(precisa_silver=True)
coleta.completar_recursos(cfg)          # cria o recurso de cada ano (o pipeline faz o mesmo ao coletar)

# %% [markdown]
# ## 1. Parâmetros da consulta (`config/fontes/tabnet_dive.toml`)

# %%
tab = cfg["tabnet"]
print("anos:", anos())
print("linha:", tab["linha"], "| coluna:", tab["coluna"], "| incremento:", tab["incremento"])
print("tipos:", list(tab["tipos"]))
print("periodicidade: ano corrente =", tab["periodicidade_ano_corrente"],
      "| anos anteriores =", tab["periodicidade_anos_anteriores"])

# %% [markdown]
# ## 2. O que está no bronze
#
# Cada versão é um JSON imutável com o trecho `<PRE>` de cada consulta **como o
# TABNET devolveu** (latin1 decodificado, entidades HTML e tudo). Se uma regra de
# limpeza estiver errada, o silver se refaz daqui sem chamar o TABNET de novo.

# %%
linhas = []
for recurso in cfg["recursos"]:
    v = bronze.ultima(FONTE, recurso)
    pacote = v.ler_json()
    linhas.append({"recurso": recurso, "arquivo": pacote["arquivo"], "disponivel": pacote["disponivel"],
                   "consultas": len(pacote["consultas"]), "kb": round(v.bytes / 1024),
                   "sha12": v.sha256[:12], "coletado_em": v.coletado_em.strftime("%Y-%m-%d %H:%M")})
print(pl.DataFrame(linhas))

# %% [markdown]
# Amostra crua: as primeiras e as últimas linhas da consulta `total` de 2024, antes
# de qualquer limpeza. Repare no código de município com **6 dígitos**, nas entidades
# (`&aacute;`) e na linha `Total`.

# %%
pre = bronze.ultima(FONTE, "notificacoes_2024").ler_json()["consultas"]["total"]
linhas_pre = pre.splitlines()
print("\n".join(l[:150] + (" ..." if len(l) > 150 else "") for l in linhas_pre[:3]))
print("...")
print("\n".join(l[:150] for l in linhas_pre[-3:]))

# %% [markdown]
# ## 3. Como a consulta é feita
#
# POST em `/cgi-bin/tabnet?sinan/def/violencia.def` (o mesmo do formulário do site):
# linha, coluna, incremento, arquivo `violAA.dbf` e, para filtrar por tipo, o campo
# `S<campo>` com o código da opção **"Sim"**. Esse código **não é fixo** (o `1` é
# "Ignorado/branco"): `Tabnet.codigo_sim` lê do formulário a cada rodada, e a
# resposta é recusada se o cabeçalho não confirmar o filtro "Sim".

# %%
print(pl.DataFrame({"tipo": list(tab["tipos"]), "campo_tabnet": list(tab["tipos"].values())}))

# %% [markdown]
# ## 4. Frescor: quando cada ano foi coletado e quando vence
#
# Mesma visão do `python -m pipeline tabnet_dive --frescor`.

# %%
print(sql("SELECT recurso, periodicidade, ttl_horas, ultima_coleta, vence_em, situacao, hash_atual "
          "FROM tabnet_dive.v_frescor"))

# %% [markdown]
# ## 5. Controle de cargas
#
# Cada coleta fica registrada em `meta.cargas` (status `nova`, `sem_mudanca`,
# `reaproveitada` ou `falha`).

# %%
print(sql("""
    SELECT recurso, camada, status, linhas, left(hash_conteudo, 12) AS hash, inicio
    FROM meta.cargas WHERE fonte = 'tabnet_dive' AND camada = 'bronze'
    ORDER BY inicio DESC LIMIT 12
"""))
