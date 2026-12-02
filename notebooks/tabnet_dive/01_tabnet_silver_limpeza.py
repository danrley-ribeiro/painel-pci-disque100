# -*- coding: utf-8 -*-
# %% [markdown]
# # TABNET DIVE/SC 01: silver, limpeza e portão de qualidade
#
# O silver lê o bronze, limpa e converte para o **formato longo**:
# `cod_ibge, município, ano, tipo de violência, idade, grupo etário, casos`.
# Código em `pipeline/fontes/tabnet_dive/silver.py`.

# %%
from _nb import garantir_base, sql, titulo

import polars as pl

from pipeline.fontes.tabnet_dive import FONTE, silver
from pipeline.nucleo import bronze

garantir_base(precisa_silver=True)

# %% [markdown]
# ## 1. Código do município: de 6 para 7 dígitos
#
# O TABNET traz `"420540 Florianópolis"`, sem o dígito verificador do IBGE. O
# dígito se calcula (pesos 1 e 2 alternados, somando os algarismos de cada produto)
# e dá o `cod_ibge` das outras fontes.

# %%
for c6 in ["420540", "421280", "422000", "420010"]:
    print(c6, "->", c6 + silver.digito_ibge(c6))

# %% [markdown]
# ## 2. Passo a passo com uma consulta real
#
# `Total` da linha e da coluna saem; `-` e vazio viram zero; entidades HTML viram
# texto; idade vira número; a célula só vira linha se tiver casos.

# %%
pre = bronze.ultima(FONTE, "notificacoes_2024").ler_json()["consultas"]["sexual"]
amostra = pl.DataFrame(silver.ler_consulta(pre, "sexual", 2024), schema=silver.ESQUEMA_VAZIO)
print(amostra.filter(pl.col("municipio") == "Florianópolis").head(8))
print("linhas:", amostra.height, "| total do site:", amostra["total_tipo_site"][0], "| soma:", amostra["casos"].sum())

# %% [markdown]
# ## 3. Grupo etário
#
# | Grupo | Idades | Base |
# | :--- | :--- | :--- |
# | `crianca` | 0 a 11 anos (menos de 12 incompletos) | ECA |
# | `adolescente` | 12 a 17 anos | ECA |
# | `adulto` | 18 a 59 anos | |
# | `idoso` | 60 anos ou mais | Estatuto da Pessoa Idosa |
# | `ignorado` | idade em branco | |
#
# A faixa pronta do TABNET (15 a 19 anos) mistura adolescente e adulto, por isso a
# coleta usa a **idade simples** e o grupo é calculado aqui.

# %%
idades = [0, 7, 11, 12, 17, 18, 59, 60, 80, None]
print(pl.DataFrame({"idade": idades, "grupo_etario": [silver.grupo_etario(i) for i in idades]}))

# %% [markdown]
# ## 4. Tabelas silver e o resultado do portão de qualidade
#
# Regras (`silver.regras`):
#
# | Regra | Severidade |
# | :--- | :--- |
# | layout esperado (colunas) | bloqueia |
# | `cod_ibge` com 7 dígitos de SC | quarentena (município não identificado, inclusive `420000 Município ignorado - SC`) |
# | `cod_ibge` existe em `geo.municipios` | quarentena (código fictício ou inexistente) |
# | `casos` >= 0 | quarentena |
# | **soma dos municípios = Total do TABNET**, por tipo | bloqueia |
# | linhas mínimas (o ano corrente pode estar vazio na virada) | bloqueia |

# %%
print(sql("""
    SELECT recurso AS tabela, status, linhas, linhas_quarentena, left(hash_conteudo, 12) AS hash
    FROM meta.cargas WHERE fonte = 'tabnet_dive' AND camada = 'silver'
    QUALIFY row_number() OVER (PARTITION BY recurso ORDER BY inicio DESC) = 1
    ORDER BY recurso
"""))

# %% [markdown]
# ## 5. Conferência com o site
#
# Para cada ano e tipo, a soma carregada tem de ser igual à linha `Total` que o
# TABNET mostra. `diferenca > 0` seria linha em quarentena (município não reconhecido).

# %%
conf = sql("SELECT * FROM tabnet_dive.conferencia_totais")
print(conf.filter(pl.col("tipo_violencia") == "total"))
print("diferença máxima em todos os anos e tipos:", conf["diferenca"].abs().max())

# %% [markdown]
# ## 6. Cobertura dos municípios
#
# Os 295 municípios de SC devem aparecer e todos devem casar com `geo.dim_municipios`.

# %%
print(sql("""
    SELECT count(DISTINCT n.cod_ibge) AS municipios_com_notificacao,
           count(DISTINCT n.cod_ibge) FILTER (WHERE d.cod_ibge IS NULL) AS sem_par_na_geo,
           (SELECT count(*) FROM dim_municipios) AS municipios_em_sc
    FROM tabnet_dive.notificacoes n LEFT JOIN dim_municipios d USING (cod_ibge)
"""))
