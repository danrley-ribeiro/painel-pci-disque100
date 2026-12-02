# -*- coding: utf-8 -*-
# %% [markdown]
# # Geo 02: silver, limpeza e portão de qualidade
#
# O silver lê o bronze, **limpa e tipa** cada recurso e só deixa passar o que
# cumpre as regras de qualidade. A lógica está em `pipeline/fontes/geo/silver.py`:
# uma função `ler_<recurso>` por recurso (parse puro, testável) e uma lista de
# regras por tabela.
#
# Severidades do portão (`pipeline/nucleo/qualidade.py`):
#
# | Severidade | Tipo | Efeito |
# | :--- | :--- | :--- |
# | `quarentena` | regra de linha | a linha sai do fluxo e vai para `data/quarentena/geo/` com o motivo |
# | `bloqueia` | regra de tabela | a carga inteira para (layout mudou, veio metade dos municípios) |
# | `alerta` | qualquer | só registra em `meta.qualidade` |
#
# E uma trava geral: se mais de 2 % das linhas caírem em quarentena, a carga
# também é bloqueada. Muita linha ruim de uma vez quase sempre é problema na
# fonte, não no dado.

# %%
from _nb import garantir_base, sql, titulo

import polars as pl

from pipeline.fontes.geo import FONTE, silver
from pipeline.nucleo import bronze, qualidade as q
from pipeline.nucleo.config import carregar

cfg = carregar().fonte("geo")
garantir_base(precisa_silver=True)

# %% [markdown]
# ## 1. Antes e depois: do JSON cru à tabela tipada
#
# **Municípios (IBGE Localidades).** O JSON vem com chaves hifenizadas e
# códigos numéricos. No silver o código vira texto de 7 dígitos (`cod_ibge`, a
# chave de junção de todo o projeto: texto para não perder zero à esquerda nem
# virar float numa planilha) e ganha o `nome_normalizado`, usado para ligar
# fontes que só trazem o nome.

# %%
bruto = bronze.ultima(FONTE, "ibge_municipios").ler_json()
titulo("bronze"); print({k: bruto[100][k] for k in ("municipio-id", "municipio-nome", "regiao-imediata-nome")})
titulo("silver"); print(silver.ler("municipios").filter(pl.col("cod_ibge") == str(bruto[100]["municipio-id"])).row(0, named=True))

# %% [markdown]
# **Censo (SIDRA).** O SIDRA devolve uma linha por município × variável, com o
# valor em texto e marcadores como `-` e `...` para ausente. O silver pivota
# para uma linha por município e converte para número.

# %%
print(silver.ler("censo_2022").head(5))

# %% [markdown]
# **Rodovias (OSM).** As tags do OSM são texto livre: `ref` com várias
# designações (`BR-101;BR-282`), `maxspeed` como `80 km/h`, `lanes` como
# texto. O silver separa as designações, deriva a **jurisdição** (BR- federal,
# SC- estadual, sem designação, outra UF) e mede a extensão geodésica de cada
# trecho.

# %%
r = silver.ler("rodovias")
exemplo = r.filter(pl.col("refs").list.len() > 1).head(1)
osm_id = exemplo["osm_id"][0]
tags = next(e["tags"] for e in bronze.ultima(FONTE, "osm_rodovias").ler_json()["elements"] if e["id"] == osm_id)
titulo("bronze (tags)"); print({k: tags.get(k) for k in ("highway", "ref", "lanes", "maxspeed", "surface", "oneway")})
titulo("silver"); print(exemplo.drop("geom_wkt").row(0, named=True))

# %% [markdown]
# ## 2. Resultado do portão de qualidade na última carga de cada tabela

# %%
print(sql("""
    WITH ultima AS (
        SELECT tabela, max(avaliado_em) AS quando FROM meta.qualidade WHERE fonte = 'geo' GROUP BY tabela
    )
    SELECT q.tabela, q.regra, q.severidade, q.avaliadas, q.falhas, q.aprovada, left(q.exemplos, 60) AS detalhe
    FROM meta.qualidade q JOIN ultima u ON q.tabela = u.tabela AND q.avaliado_em = u.quando
    ORDER BY q.tabela, q.regra"""))

# %% [markdown]
# Linhas por tabela silver e quantas foram para a quarentena:

# %%
print(sql("""SELECT recurso AS tabela, arg_max(linhas, fim) AS linhas, arg_max(linhas_quarentena, fim) AS quarentena,
                    arg_max(fim, fim) AS gerada_em
             FROM meta.cargas WHERE fonte = 'geo' AND camada = 'silver' AND status = 'ok'
             GROUP BY recurso ORDER BY recurso"""))

# %% [markdown]
# ## 3. O portão em ação, com defeitos simulados
#
# Os dados reais de hoje passaram limpos. Para ver o portão funcionando,
# estragamos cópias dos dados do jeito que fontes reais estragam.
#
# **a) Coordenada com sinal trocado e código inválido** (linhas vão para a
# quarentena, o resto passa):

# %%
regras = silver.regras(cfg)
pci = silver.ler("pci_unidades").drop("_bronze_sha", "_coletado_em")
ruim = pci.with_columns(
    pl.when(pl.col("slug") == "lages").then(-pl.col("lat")).otherwise(pl.col("lat")).alias("lat"),
    pl.when(pl.col("slug") == "mafra").then(pl.lit("42101")).otherwise(pl.col("cod_ibge_declarado")).alias("cod_ibge_declarado"),
)
res = q.PortaoQualidade("pci_unidades (simulado)", regras["pci_unidades"], fracao_maxima=0.1).avaliar(ruim)
print(f"aprovadas: {res.aprovados.height}, quarentena: {res.quarentena.height}")
print(res.quarentena.select("slug", "lat", "cod_ibge_declarado", "_motivo"))

# %% [markdown]
# **b) Resposta truncada**: o Overpass às vezes devolve só parte da rede, com
# status 200. A regra de extensão mínima bloqueia a carga em vez de deixar
# metade das rodovias seguir para o gold.

# %%
try:
    q.PortaoQualidade("rodovias (simulado)", regras["rodovias"]).avaliar(r.head(2000))
except q.ErroQualidade as e:
    print("BLOQUEADA:", e)

# %% [markdown]
# **c) Schema drift**: a fonte renomeou uma coluna sem avisar.

# %%
mun = silver.ler("municipios").rename({"regiao_imediata": "regiao_geografica_imediata"})
try:
    q.PortaoQualidade("municipios (simulado)", regras["municipios"]).avaliar(mun)
except q.ErroQualidade as e:
    print("BLOQUEADA:", e)

# %% [markdown]
# **d) Lista incompleta de municípios**: a contagem esperada (295) está em
# `geo.toml`. Qualquer número diferente para a carga.

# %%
try:
    q.PortaoQualidade("municipios (simulado)", regras["municipios"]).avaliar(silver.ler("municipios").head(290))
except q.ErroQualidade as e:
    print("BLOQUEADA:", e)

# %% [markdown]
# ## 4. Perfil das tabelas silver
#
# Nulos por coluna nas tabelas maiores (tags opcionais do OSM têm muitos
# nulos; isso é esperado e não reprova a carga).

# %%
for t in ("rodovias", "transportes"):
    df = silver.ler(t).drop("geom_wkt", strict=False)
    titulo(f"{t}: {df.height} linhas")
    nulos = df.null_count().transpose(include_header=True, header_name="coluna", column_names=["nulos"])
    print(nulos.with_columns((pl.col("nulos") / df.height * 100).round(1).alias("pct")).filter(pl.col("nulos") > 0))

# %%
titulo("rodovias: extensão por classe e jurisdição (km)")
print(r.pivot(on="jurisdicao", index="classe_base", values="comprimento_km", aggregate_function="sum")
      .with_columns(pl.exclude("classe_base").round(0)).sort("classe_base"))
