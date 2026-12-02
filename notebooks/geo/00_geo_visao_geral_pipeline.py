# -*- coding: utf-8 -*-
# %% [markdown]
# # Geo 00: visão geral e execução do pipeline
#
# **Issue #43** (CRISP 3, preparação): ter uma única tabela de municípios com
# localização, para todas as fontes se cruzarem pela mesma chave, mais a malha
# viária e de transportes de SC e a acessibilidade às unidades da Polícia
# Científica (PCI-SC).
#
# Este é o primeiro conjunto de dados feito no padrão comum de ingestão que a
# **issue #42** vai formalizar para as outras fontes. O padrão segue a
# arquitetura medalhão:
#
# | Camada | Onde fica | O que tem |
# | :--- | :--- | :--- |
# | Bronze | `data/bronze/geo/<recurso>/` | resposta da fonte exatamente como veio, uma versão por coleta, com SHA-256 e metadados de origem |
# | Silver | `data/silver/geo/*.parquet` | dado limpo, tipado e aprovado no portão de qualidade (o reprovado vai para `data/quarentena/geo/`) |
# | Gold | esquema `geo` em `data/database/fontes/fonte_geo.duckdb` | modelo analítico, com descrição de cada coluna no catálogo |
# | Controle | esquema `meta` na mesma base | execuções, cargas (linhas, hash, período, duração), resultados de qualidade, catálogo |
# | Base de trabalho | `data/database/grupo3.duckdb` | todas as fontes juntas (`python -m pipeline montar`) |
#
# Os notebooks desta pasta seguem as etapas do pipeline:
#
# | Notebook | Etapa |
# | :--- | :--- |
# | `00_geo_visao_geral_pipeline` | parâmetros, execução, controle de cargas e frescor (este) |
# | `01_geo_bronze_coleta` | fontes, coleta responsável, idempotência e periodicidade |
# | `02_geo_silver_qualidade` | limpeza, tipagem, portão de qualidade, quarentena |
# | `03_geo_gold_municipios` | dimensão de municípios, conferências e chave de junção |
# | `04_geo_malha_viaria_transportes` | análise da malha rodoviária, ferrovias e terminais |
# | `05_geo_acessibilidade_pci` | distância em linha reta e rodoviária até a PCI; conferência das unidades |
#
# Cada notebook roda sozinho: lê o que o pipeline já gravou e, se a base não
# existir, roda o pipeline antes.

# %%
from _nb import RAIZ, sql, titulo

import json
import tomllib

from pipeline.nucleo.config import carregar

cfg_geral = carregar().geral
cfg_geo = carregar().fonte("geo")
print("raiz do projeto:", RAIZ.name)

# %% [markdown]
# ## 1. Parâmetros
#
# Nada de número mágico no código: tudo que muda o resultado está em dois TOML.
#
# - `config/pipeline.toml`: geral (caminhos das camadas, HTTP, atualização, qualidade);
# - `config/fontes/geo.toml`: só desta fonte (recursos e periodicidade, consultas OSM,
#   faixas de distância, limites de SC, apelidos de municípios).
#
# Qualquer chave do geral pode ser trocada numa execução por variável de
# ambiente `G3_<SECAO>__<CHAVE>` (ex.: `G3_HTTP__TIMEOUT_S=300`).

# %%
titulo("config/pipeline.toml")
for secao in ("caminhos", "http", "atualizacao", "qualidade"):
    print(f"[{secao}]", json.dumps(cfg_geral[secao], ensure_ascii=False))

titulo("config/pipeline.toml: periodicidades disponíveis para todas as fontes (nome = horas)")
from pipeline.nucleo import atualizacao
print(atualizacao.periodicidades())

titulo("config/fontes/geo.toml: periodicidade de cada recurso")
import polars as pl
print(pl.DataFrame(atualizacao.tabela_recursos(cfg_geo)).with_columns((pl.col("ttl_horas") / 24).round(1).alias("dias")))

titulo("regras de negócio")
for secao in ("acessibilidade", "centroides", "limites", "exportacao"):
    print(f"[{secao}]", json.dumps(cfg_geo[secao], ensure_ascii=False))

# %% [markdown]
# ## 2. Executar o pipeline
#
# A mesma chamada que `python -m pipeline geo` faz. Cada etapa só refaz o que
# mudou: a coleta respeita a periodicidade e compara hashes, o silver só reprocessa a
# tabela cujo bronze mudou e o gold só é refeito se algum silver, a
# configuração ou o próprio código do gold mudou.
#
# Linha de comando equivalente:
#
# ```bash
# python -m pipeline geo                 # rodada incremental
# python -m pipeline geo --forcar        # ignora periodicidade e hashes
# python -m pipeline geo --observar      # atualização contínua (ver seção 5)
# python -m pipeline geo --frescor       # situação de cada recurso
# python scripts/ingestao/geo.py         # mesmo comando, pelo script de ingestão
# ```

# %%
from pipeline.fontes.geo import pipeline as geo

resultado = geo.executar()
print("execução:", resultado["id_execucao"], "| gold:", resultado["gold"]["status"])

# %% [markdown]
# ## 3. Controle de execuções e cargas
#
# `meta.execucoes` tem uma linha por rodada; `meta.cargas`, uma linha por
# recurso coletado ou tabela gerada. Os status:
#
# | Camada | Status | Significado |
# | :--- | :--- | :--- |
# | bronze | `nova` | coletou e o conteúdo mudou |
# | bronze | `sem_mudanca` | coletou, mas é idêntico à versão anterior (mesmo hash) |
# | bronze | `reaproveitada` | não coletou: a versão vigente ainda está dentro da periodicidade |
# | bronze | `falha` | a fonte falhou; seguiu com a versão anterior, se havia |
# | silver/gold | `ok` | tabela refeita |
# | silver/gold | `sem_mudanca` | entradas iguais às da última carga: nada a refazer |
# | silver | `bloqueada` | o portão de qualidade barrou a carga |

# %%
titulo("últimas execuções")
print(sql("""SELECT id_execucao, gatilho, status, inicio, round(date_diff('millisecond', inicio, fim) / 1000.0, 1) AS duracao_s
             FROM meta.execucoes WHERE fonte = 'geo' ORDER BY inicio DESC LIMIT 8"""))

titulo("cargas da execução mais recente")
print(sql("""SELECT camada, recurso, status, linhas, linhas_quarentena, left(hash_conteudo, 12) AS hash,
                    round(duracao_s, 2) AS duracao_s, mensagem
             FROM meta.cargas WHERE id_execucao = ? ORDER BY inicio""", resultado["id_execucao"]))

# %% [markdown]
# Histórico completo de uma tabela: quando foi refeita, com que entrada e
# quantas linhas. É a pergunta "de quando é este dado?" respondida pela base.

# %%
print(sql("""SELECT fim AS quando, status, linhas, left(hash_entrada, 12) AS entrada, left(hash_conteudo, 12) AS saida
             FROM meta.cargas WHERE fonte = 'geo' AND camada = 'silver' AND recurso = 'rodovias'
             ORDER BY fim DESC LIMIT 6"""))

# %% [markdown]
# ## 4. Catálogo
#
# Toda tabela gold é gravada com descrição (COMMENT ON TABLE/COLUMN) e
# registrada em `meta.catalogo`. O dicionário de dados em
# `docs/dados/geo_dicionario.md` é gerado daqui, então não desatualiza.

# %%
print(sql("""SELECT esquema || '.' || tabela AS tabela, camada, linhas, chave, descricao
             FROM meta.catalogo WHERE fonte = 'geo' ORDER BY camada, tabela"""))

# %% [markdown]
# ## 5. Atualização contínua (frescor)
#
# A atualização "em tempo real" aqui é por **sondagem com frescor por
# recurso**: nenhuma dessas fontes avisa quando muda (não há webhook nem fila),
# então o pipeline pergunta no ritmo que cada uma justifica. O OSM é editado
# todo dia (periodicidade semanal); a malha do IBGE muda uma vez por ano
# (trimestral); o Censo, uma vez por década (semestral, só para conferir correções).
#
# `python -m pipeline geo --observar` fica rodando: a cada ciclo coleta só o
# que venceu, deduplica pelo hash e, se nada mudou, não toca no gold. O
# intervalo entre ciclos é o menor tempo até algum recurso vencer, com piso de
# `[atualizacao] intervalo_minimo_s`.
#
# **Mudar a periodicidade** (vale para todas as fontes, inclusive as da #42):
#
# - de um recurso: trocar `periodicidade = "semanal"` por outro nome em
#   `config/fontes/<fonte>.toml`;
# - de todos os recursos de uma fonte que não declaram a sua:
#   `periodicidade_padrao` em `[fonte]`;
# - criar uma periodicidade nova: uma linha em `config/pipeline.toml`,
#   `[atualizacao.periodicidades]` (ex.: `bimestral = 1440`), e usar o nome;
# - exceção pontual, fora da lista: `ttl_horas = 12` no recurso.
#
# Nome inexistente é recusado logo no início da execução, com a lista de opções.
#
# A visão `geo.v_frescor` mostra a situação de cada recurso:

# %%
print(sql("""SELECT recurso, periodicidade, ttl_horas, ultima_coleta, ultima_mudanca, idade_horas, vence_em, situacao, referencia_fonte
             FROM geo.v_frescor"""))
print(f"próximo vencimento em {geo.segundos_ate_vencer() / 3600:.1f} h")

# %% [markdown]
# Demonstração de um ciclo do observador (`ciclos=1`): nada venceu, então
# tudo é reaproveitado e a execução termina como `sem_mudanca`, sem refazer
# silver nem gold.

# %%
geo.observar(ciclos=1)
print(sql("SELECT gatilho, status FROM meta.execucoes WHERE fonte = 'geo' ORDER BY inicio DESC LIMIT 1"))
