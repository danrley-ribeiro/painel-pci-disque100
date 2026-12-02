# -*- coding: utf-8 -*-
# %% [markdown]
# # Antenas 01: silver, limpeza e coordenadas
#
# O silver lê o ZIP do bronze, fica só com SC e entrega duas tabelas: `erbs_sc` (uma linha
# por antena) e `resumo_brasil` (a primeira aba da planilha, para conferir). Código em
# `pipeline/fontes/conexis_antenas/silver.py`.

# %%
from _nb import garantir_base, sql, titulo

import polars as pl

from pipeline.fontes.conexis_antenas import silver

garantir_base(precisa_silver=True)

# %% [markdown]
# ## 1. Latitude e longitude: de graus-minutos-segundos para grau decimal
#
# A planilha traz `26S5303` (26°53'03" S). A silver converte para **grau decimal com
# sinal** (S e W negativos), o padrão de `geo.dim_municipios`.

# %%
for t in ["26S5303", "49W0500", "12S5437", "38W2725", "26S6000", "lixo"]:
    print(f"{t:10} -> {silver.dms_para_decimal(t)}")

# %% [markdown]
# ## 2. As coordenadas seguem o padrão da geo?
#
# Três conferências: (a) faixa e sinal contra `geo.dim_municipios`; (b) cada antena dentro
# do retângulo do seu município; (c) distância até a sede do município (na geo).

# %%
print(sql("""
    SELECT 'geo.dim_municipios (lat, lon)' AS base, min(lat) AS lat_min, max(lat) AS lat_max,
           min(lon) AS lon_min, max(lon) AS lon_max FROM geo_base.geo.dim_municipios
    UNION ALL
    SELECT 'conexis_antenas.erbs', min(latitude), max(latitude), min(longitude), max(longitude) FROM conexis_antenas.erbs
"""))

# %%
print(sql("SELECT dentro_do_municipio, count(*) AS erbs FROM conexis_antenas.erbs GROUP BY 1"))

# %%
distancia = sql("""
    WITH d AS (
        SELECT e.municipio,
               2 * 6371.0088 * asin(sqrt(pow(sin(radians(e.latitude - m.sede_lat) / 2), 2)
                 + cos(radians(m.sede_lat)) * cos(radians(e.latitude))
                 * pow(sin(radians(e.longitude - m.sede_lon) / 2), 2))) AS km
        FROM conexis_antenas.erbs e JOIN geo_base.geo.dim_municipios m USING (cod_ibge))
    SELECT round(quantile_cont(km, 0.5), 1) AS mediana_km, round(quantile_cont(km, 0.9), 1) AS p90_km,
           round(quantile_cont(km, 0.99), 1) AS p99_km, round(max(km), 1) AS max_km FROM d
""")
print(distancia)

# %% [markdown]
# As antenas ficam em torno da sede (mediana de poucos km), como esperado, e nenhuma cai
# fora do município. Se uma coordenada viesse com sinal trocado ou com latitude e longitude
# invertidas, cairia fora do retângulo de SC e iria para a **quarentena**.

# %% [markdown]
# ## 3. Portão de qualidade
#
# | Regra | Severidade |
# | :--- | :--- |
# | layout esperado (colunas da planilha) | bloqueia |
# | de 2.000 a 20.000 ERBs de SC | bloqueia |
# | **ERBs de SC lidas = total de SC no resumo da planilha** | bloqueia |
# | `cod_ibge` de SC com 7 dígitos, número da estação preenchido e único | quarentena |
# | latitude e longitude dentro do retângulo de SC | quarentena |
# | no resumo: soma por UF e por empresa = Total | bloqueia |

# %%
print(sql("""
    SELECT recurso AS tabela, status, linhas, linhas_quarentena, left(hash_conteudo, 12) AS hash
    FROM meta.cargas WHERE fonte = 'conexis_antenas' AND camada = 'silver'
    QUALIFY row_number() OVER (PARTITION BY recurso ORDER BY inicio DESC) = 1
"""))
print(sql("SELECT * FROM conexis_antenas.conferencia_totais"))

# %% [markdown]
# ## 4. Contexto nacional (resumo da planilha)

# %%
resumo = sql("SELECT dimensao, rotulo, estacoes FROM conexis_antenas.resumo_brasil WHERE dimensao <> 'uf' ORDER BY dimensao, estacoes DESC")
print(resumo)
print(sql("SELECT rotulo AS uf, estacoes FROM conexis_antenas.resumo_brasil WHERE dimensao = 'uf' AND rotulo IN ('SC', 'PR', 'RS', 'Total')"))
