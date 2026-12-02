# -*- coding: utf-8 -*-
# %% [markdown]
# # Geo 03: dimensão de municípios (gold)
#
# `geo.dim_municipios` é **a** tabela de municípios do projeto: uma linha por
# município de SC, chave `cod_ibge` (texto, 7 dígitos). Todas as fontes (Disque
# 100, TABNET DIVE/SC, unidades, IBGE) se cruzam por ela.
#
# Tarefas da issue #43 cobertas aqui:
#
# - [x] malha municipal de SC e centroides;
# - [x] dimensão com código IBGE, nome normalizado, região, latitude e longitude;
# - [x] região de cada município (para a previsão por região);
# - [x] carga na base DuckDB compartilhada, esquema `geo`.

# %%
from _nb import CATEGORICA, garantir_base, geojson_municipios, mostrar_mapa, sql, titulo

import json

import plotly.graph_objects as go
import polars as pl

from pipeline.fontes.geo import silver
from pipeline.nucleo.geo import haversine_km

garantir_base(precisa_silver=True)

dim = sql("SELECT * FROM geo.dim_municipios")
print(dim.shape)
print(dim.head(3))

# %% [markdown]
# ## 1. O que tem em cada linha
#
# | Grupo | Colunas |
# | :--- | :--- |
# | Identificação | `cod_ibge`, `nome`, `nome_normalizado`, `uf_sigla` |
# | Divisão regional | mesorregião e microrregião (1989), região intermediária e imediata (2017), com códigos |
# | Demografia | `populacao_2022`, `area_km2`, `densidade_hab_km2` |
# | Ponto de referência | `lat`, `lon` (sede), `sede_*`, `centroide_*`, `centroide_ibge_*`, `ponto_interno_*` |
# | Geometria | retângulo envolvente, `perimetro_km`, `n_vizinhos` |
# | Ligações externas | `osm_relacao_id`, `wikidata` |
#
# ### Qual ponto usar?
#
# Há três pontos por município, para usos diferentes:
#
# - **sede** (`lat`, `lon`): onde fica a cidade, tirado do nó `admin_centre` do
#   OSM. É o ponto certo para distância e acesso, porque a população e os
#   serviços estão na sede, não no meio geométrico do território;
# - **centroide**: centro geométrico do polígono. Serve para posicionar
#   rótulos e para comparar com o método antigo do painel;
# - **ponto interno**: garantidamente dentro do polígono, para quando o
#   centroide cai fora (municípios côncavos).

# %% [markdown]
# ## 2. Conferências
#
# **Centroide calculado × centroide publicado pelo IBGE.** A tolerância em
# `geo.toml` é de 2 km.

# %%
print(dim.select(pl.col("desvio_centroide_km").max().alias("maximo_km"),
                 pl.col("desvio_centroide_km").median().alias("mediana_km"),
                 (pl.col("desvio_centroide_km") > 2.0).sum().alias("acima_da_tolerancia")))
print(dim.sort("desvio_centroide_km", descending=True).select("nome", "desvio_centroide_km").head(5))

# %% [markdown]
# **Centroide fora do polígono.** Acontece em município com formato de
# meia-lua ou com recorte; por isso a dimensão também tem o ponto interno.

# %%
print(dim.filter(~pl.col("centroide_dentro_municipio")).select("nome", "centroide_lat", "centroide_lon",
                                                                "ponto_interno_lat", "ponto_interno_lon"))

# %% [markdown]
# **Sede dentro do município.** Todas as 295 sedes do OSM caem dentro do
# próprio polígono do IBGE e por isso foram usadas como ponto de referência
# (`origem_ponto = sede_osm`). Sem sede, ou com sede fora do polígono, a
# dimensão cairia no ponto interno.

# %%
print(dim.group_by("origem_ponto", "sede_dentro_municipio").len())
dist = dim.with_columns(pl.Series("sede_ao_centroide_km", haversine_km(
    dim["sede_lat"].to_numpy(), dim["sede_lon"].to_numpy(), dim["centroide_lat"].to_numpy(), dim["centroide_lon"].to_numpy())).round(2))
print("distância sede -> centroide (km):", dist["sede_ao_centroide_km"].describe().filter(
    pl.col("statistic").is_in(["mean", "50%", "max"])).to_dicts())
print(dist.sort("sede_ao_centroide_km", descending=True).select("nome", "area_km2", "sede_ao_centroide_km").head(5))

# %% [markdown]
# A sede fica, na mediana, a 4,5 km do centroide; em quatro municípios grandes
# passa de 20 km (Água Doce, 26,5 km). Medir a distância até a perícia a partir
# do centroide, como o painel fazia, mede a partir de um ponto onde quase
# ninguém mora.
#
# **Área.** Três áreas para conferir: a oficial atual (API de Malhas, a que
# vai para `area_km2`), a publicada com o Censo 2022 (SIDRA) e a calculada
# do polígono.

# %%
mal = sql("SELECT cod_ibge, area_calculada_km2 FROM geo.malha_municipios")
cen = silver.ler("censo_2022").select("cod_ibge", "area_km2_censo")
conf = dim.select("cod_ibge", "nome", "area_km2", "populacao_2022").join(mal, on="cod_ibge").join(cen, on="cod_ibge")
conf = conf.with_columns(((pl.col("area_calculada_km2") / pl.col("area_km2") - 1) * 100).round(2).alias("dif_calc_pct"),
                         ((pl.col("area_km2_censo") / pl.col("area_km2") - 1) * 100).round(2).alias("dif_censo_pct"))
print(conf.select(pl.col("dif_calc_pct").abs().max().alias("max_dif_area_calculada_pct"),
                  pl.col("dif_censo_pct").abs().max().alias("max_dif_area_censo_pct"),
                  pl.col("populacao_2022").sum().alias("populacao_sc_2022")))
print(conf.filter(pl.col("dif_censo_pct").abs() > 1).select("nome", "area_km2", "area_km2_censo", "dif_censo_pct"))

# %% [markdown]
# Só dois municípios divergem mais de 1 % entre a área do Censo e a atual:
# Treze Tílias (+5,1 %) e Cordilheira Alta (−2,0 %). A área do Censo é a da
# época da coleta; a da malha, a vigente, depois de atualizações de divisa.
# Por isso `densidade_hab_km2` (do Censo) não é exatamente
# `populacao_2022 / area_km2` nesses dois. A área calculada do polígono fica a
# até 4 % da oficial (Bombinhas, município pequeno e recortado, onde a
# simplificação da malha pesa mais), o que confirma a geometria.

# %% [markdown]
# ## 3. Divisão regional
#
# A previsão por região usa a **região geográfica intermediária** (IBGE 2017):
# 7 regiões em SC. A imediata (24 regiões) serve para um recorte mais fino.

# %%
reg = (dim.group_by("cod_regiao_intermediaria", "regiao_intermediaria")
       .agg(pl.len().alias("municipios"), pl.col("regiao_imediata").n_unique().alias("regioes_imediatas"),
            pl.col("populacao_2022").sum().alias("populacao"), pl.col("area_km2").sum().round(0).alias("area_km2"))
       .sort("populacao", descending=True))
print(reg)

# %%
geojson = geojson_municipios()

# 7 regiões -> 7 cores categóricas, na ordem fixa da paleta do painel (sem ciclar)
ordem = reg["regiao_intermediaria"].to_list()
cor_regiao = {nome: CATEGORICA[i] for i, nome in enumerate(ordem)}
fig = go.Figure()
for nome in ordem:
    sub = dim.filter(pl.col("regiao_intermediaria") == nome)
    fig.add_trace(go.Choropleth(
        geojson=geojson, locations=sub["cod_ibge"], z=[1] * sub.height, showscale=False,
        colorscale=[[0, cor_regiao[nome]], [1, cor_regiao[nome]]], marker_line_color="#fcfcfb", marker_line_width=0.6,
        name=nome, showlegend=True, customdata=sub.select("nome", "regiao_imediata").to_numpy(),
        hovertemplate="<b>%{customdata[0]}</b><br>Região imediata: %{customdata[1]}<extra>" + nome + "</extra>"))
fig.add_trace(go.Scattergeo(lat=dim["lat"], lon=dim["lon"], mode="markers", name="Sede municipal",
                            marker=dict(size=3, color="#0b0b0b"), text=dim["nome"], hovertemplate="%{text}<extra>sede</extra>"))
fig.update_layout(title="Regiões geográficas intermediárias de SC e sedes municipais")
mostrar_mapa(fig)

# %% [markdown]
# ## 4. Vizinhança
#
# `geo.municipios_vizinhos` lista os pares que fazem divisa, com a extensão
# da fronteira. Serve para modelos espaciais (efeito de vizinhança, suavização
# de taxas em município pequeno) e para conferir se uma concentração de casos
# é local ou regional.

# %%
viz = sql("""SELECT d.nome, d.n_vizinhos FROM geo.dim_municipios d ORDER BY n_vizinhos DESC LIMIT 5""")
print(viz)
print(sql("""SELECT a.nome AS municipio, b.nome AS vizinho, v.fronteira_km
             FROM geo.municipios_vizinhos v
             JOIN geo.dim_municipios a ON a.cod_ibge = v.cod_ibge
             JOIN geo.dim_municipios b ON b.cod_ibge = v.cod_ibge_vizinho
             WHERE a.nome = 'Florianópolis' ORDER BY fronteira_km DESC"""))

# %% [markdown]
# ## 5. Chave de junção por nome e apelidos
#
# Fontes que trazem só o nome do município se ligam pela tabela
# `geo.municipios_nomes` (nome normalizado → `cod_ibge`). Além dos 295 nomes
# oficiais, entram os **apelidos conferidos** em `geo.toml`.
#
# Como os apelidos foram levantados: todos os nomes de município de SC nos
# microdados do Disque 100 (2011 a 2026) passaram pela normalização e foram
# comparados com a lista oficial. Sobraram três grafias que são municípios de
# SC (o resto eram valores como "DENUNCIANTE NÃO SOUBE INFORMAR" ou
# municípios de outras UFs). A conferência roda de novo abaixo.

# %%
print(sql("SELECT * FROM geo.municipios_nomes WHERE origem = 'apelido'"))

# %%
import glob
import duckdb

from pipeline.nucleo.config import RAIZ
from pipeline.nucleo.texto import normalizar_nome

nomes = set(sql("SELECT nome_normalizado FROM geo.municipios_nomes")["nome_normalizado"])
con = duckdb.connect()
contagem = {}
import sys
sys.path.insert(0, str(RAIZ / "scripts"))
from disque100_arquivos import listar_microdados
for arq in listar_microdados(RAIZ):
    colunas = [c[0] for c in con.execute(f"DESCRIBE SELECT * FROM '{arq}'").fetchall()]
    for c in colunas:
        if "municipio" in c.lower() and "cod" not in c.lower():
            uf = [u for u in colunas if u.lower() == c.lower().replace("municipio", "uf")]
            filtro = (f"upper(CAST(\"{uf[0]}\" AS VARCHAR)) IN ('SC', 'SANTA CATARINA')" if uf
                      else f"CAST(\"{c}\" AS VARCHAR) ILIKE '%(SC)%'")
            for nome, n in con.execute(f"SELECT \"{c}\", count(*) FROM '{arq}' WHERE {filtro} GROUP BY 1").fetchall():
                if nome is not None:
                    chave = normalizar_nome(nome)
                    contagem[chave] = contagem.get(chave, 0) + n
casados = sum(n for k, n in contagem.items() if k in nomes)
total = sum(contagem.values())
if total == 0:
    raise ValueError("Nenhum registro municipal de SC encontrado nos microdados")
print(f"registros do Disque 100 em SC com nome de município: {total:,}")
print(f"casados com geo.municipios_nomes: {casados:,} ({casados / total:.3%})")
sobra = sorted(((n, k) for k, n in contagem.items() if k not in nomes), reverse=True)[:12]
print("maiores sobras (não são municípios de SC):", sobra)

# %% [markdown]
# **99,3 %** dos registros com nome de município se ligam à dimensão. Das
# cerca de 1.650 sobras, 1.454 são "DENUNCIANTE NÃO SOUBE INFORMAR"; o resto
# são municípios de outras UFs registrados com UF = SC e valores vazios. Tratar isso é trabalho da issue #44 (conferência de todas as
# fontes contra a dimensão), não desta.

# %% [markdown]
# ## 6. Paridade com o método antigo
#
# O painel lia `sc_dim_municipios.parquet` (gerado por `gerar_banco_duckdb_sc.py`)
# e `sc_municipios_distancia_pci.json`. A nova dimensão tem os mesmos 295
# códigos e as mesmas regiões.

# %%
antiga = pl.read_parquet(RAIZ / "data" / "processed" / "sc_dim_municipios.parquet")
comp = antiga.join(dim.select("cod_ibge", "nome", "regiao_intermediaria", "regiao_imediata", "populacao_2022"),
                   left_on="ibge_code", right_on="cod_ibge", how="full", coalesce=False)
print("códigos só na antiga:", comp.filter(pl.col("cod_ibge").is_null()).height,
      "| só na nova:", comp.filter(pl.col("ibge_code").is_null()).height)
print("região intermediária diferente:", comp.filter(pl.col("regiao_intermediaria") != pl.col("regiao_intermediaria_right")).height,
      "| população diferente:", comp.filter(pl.col("populacao_censo_2022") != pl.col("populacao_2022")).height)

# %% [markdown]
# ## 7. Como as outras fontes usam a dimensão
#
# ```sql
# -- fonte com código IBGE (7 dígitos; o TABNET às vezes traz 6, sem o dígito verificador)
# SELECT d.regiao_intermediaria, sum(f.casos) AS casos, sum(f.casos) * 1e5 / sum(d.populacao_2022) AS taxa
# FROM tabnet_dive.casos f JOIN geo.dim_municipios d ON d.cod_ibge = f.cod_ibge
# GROUP BY 1;
#
# -- fonte com o código de 6 dígitos
# ... JOIN geo.dim_municipios d ON left(d.cod_ibge, 6) = f.cod_ibge6
#
# -- fonte que só tem o nome
# ... JOIN geo.municipios_nomes n ON n.nome_normalizado = <nome normalizado da fonte>
#     JOIN geo.dim_municipios d USING (cod_ibge)
# ```
#
# Em Python, o nome se normaliza com `pipeline.nucleo.texto.normalizar_nome`,
# a mesma função que gerou a tabela.
