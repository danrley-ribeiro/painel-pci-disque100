# -*- coding: utf-8 -*-
# %% [markdown]
# # Geo 01: coleta e camada bronze
#
# O bronze guarda **a resposta da fonte exatamente como veio**, sem nenhuma
# transformação. Se uma regra de limpeza estiver errada, dá para refazer o
# silver a partir do bronze sem chamar a fonte de novo, e dá para provar de
# onde veio cada número.
#
# ## Fontes da fonte geo
#
# | Recurso | Origem | O que traz |
# | :--- | :--- | :--- |
# | `ibge_municipios` | IBGE, API de Localidades v1 | 295 municípios com meso/microrregião e regiões intermediária/imediata |
# | `ibge_malha_minima` | IBGE, API de Malhas v4 | polígonos, qualidade mínima (mapa do painel) |
# | `ibge_malha_analise` | IBGE, API de Malhas v4 | polígonos, qualidade intermediária (cálculos) |
# | `ibge_malha_metadados` | IBGE, API de Malhas v4 | centroide oficial, retângulo envolvente e área de cada município |
# | `ibge_censo_2022` | IBGE, SIDRA tabela 4714 | população, área e densidade do Censo 2022 |
# | `osm_sedes` | OpenStreetMap, Overpass | nó da sede (`admin_centre`) de cada município |
# | `osm_rodovias` | OpenStreetMap, Overpass | rodovias motorway, trunk, primary e secondary (com alças) |
# | `osm_ferrovias` | OpenStreetMap, Overpass | ferrovias em operação, desativadas, abandonadas e preservadas |
# | `osm_transportes` | OpenStreetMap, Overpass | aeródromos, rodoviárias, terminais de balsa e portos |
# | `pci_unidades` | arquivo da dupla Manuela e Vinicius | as 30 unidades da PCI-SC (só lido e conferido aqui) |

# %%
from _nb import RAIZ, garantir_base, sql, titulo

import polars as pl

from pipeline.fontes.geo import FONTE, coleta
from pipeline.nucleo import bronze
from pipeline.nucleo.config import carregar

cfg = carregar().fonte("geo")
garantir_base(precisa_silver=True)                  # clone novo: bronze e silver não vêm no git

# %% [markdown]
# ## 1. O que está no bronze
#
# Cada versão é um arquivo imutável `<data-hora UTC>_<sha12>.<ext>` com um
# `.meta.json` ao lado (URL, parâmetros, status HTTP, tentativas e, para o OSM,
# a data da base usada pelo servidor). São mantidas as últimas versões de cada
# recurso; as antigas continuam registradas em `meta.cargas`.

# %%
linhas = []
for recurso in cfg["recursos"]:
    vs = bronze.versoes(FONTE, recurso)
    v = vs[-1]
    linhas.append({"recurso": recurso, "versoes": len(vs), "kb": round(v.bytes / 1024),
                   "sha12": v.sha256[:12], "coletado_em": v.coletado_em.strftime("%Y-%m-%d %H:%M"),
                   "idade_h": round(v.idade_horas, 1), "referencia_fonte": v.metadados.get("referencia_fonte"),
                   "url": (v.metadados.get("url") or v.metadados.get("arquivo") or "")[:70]})
print(pl.DataFrame(linhas))

# %% [markdown]
# Uma amostra crua de cada tipo de resposta, para ver o formato antes da limpeza.

# %%
titulo("IBGE Localidades (1º município)")
print(bronze.ultima(FONTE, "ibge_municipios").ler_json()[0])

titulo("IBGE Malhas, metadados (1º município)")
print(bronze.ultima(FONTE, "ibge_malha_metadados").ler_json()[0])

titulo("SIDRA 4714 (cabeçalho e 1ª linha: uma linha por município x variável)")
sidra = bronze.ultima(FONTE, "ibge_censo_2022").ler_json()
print(sidra[0]); print(sidra[1])

titulo("Overpass, rodovias (1º trecho, só as tags)")
rod = bronze.ultima(FONTE, "osm_rodovias").ler_json()
print("osm3s:", rod["osm3s"])
print(rod["elements"][0]["tags"], "|", len(rod["elements"][0]["geometry"]), "vértices")

# %% [markdown]
# ## 2. Coleta responsável
#
# O `ClienteHttp` (`pipeline/nucleo/http.py`) é o mesmo para todas as fontes:
#
# - **User-Agent identificado** com nome do projeto e URL do repositório. As
#   APIs públicas pedem isso; um `python-requests/x.y` genérico é o primeiro a
#   ser bloqueado;
# - **nova tentativa só para falha temporária** (408, 429, 5xx, timeout), com
#   espera exponencial (5 s, 10 s, 20 s... até 120 s) e respeito ao `Retry-After`;
# - **espelhos**: o Overpass público vive sobrecarregado. Esgotadas as
#   tentativas num servidor, o cliente passa ao próximo da lista em `geo.toml`;
# - **validação do conteúdo**: um HTTP 200 nem sempre é dado. O Overpass
#   sobrecarregado responde 200 com `remark: runtime error` e lista vazia; o
#   IBGE responde 200 com `{"statusCode": 400}`. O validador de cada cliente
#   recusa essas respostas, que então contam como falha e não chegam ao bronze.
#
# As tentativas que falharam ficam no log (`data/logs/pipeline.log`):

# %%
log = (RAIZ / "data" / "logs" / "pipeline.log").read_text(encoding="utf-8").splitlines()
avisos = [l for l in log if "pipeline.http" in l]
print(f"{len(avisos)} avisos de nova tentativa no log; os últimos:")
print("\n".join(avisos[-6:]) or "(nenhum)")

# %% [markdown]
# ## 3. Idempotência: coletar de novo não duplica
#
# Gravar o mesmo conteúdo duas vezes devolve a versão existente (`nova=False`).
# Abaixo, o recurso local `pci_unidades` (periodicidade `a_cada_execucao`) passa
# pela gravação duas vezes.

# %%
caminho = RAIZ / cfg["recursos"]["pci_unidades"]["arquivo"]
v1 = bronze.gravar(FONTE, "pci_unidades", caminho.read_bytes(), "json", {"arquivo": str(caminho.name)})
v2 = bronze.gravar(FONTE, "pci_unidades", caminho.read_bytes(), "json", {"arquivo": str(caminho.name)})
print("1ª gravação nova?", v1.nova, "| 2ª gravação nova?", v2.nova, "| mesmo arquivo?", v1.caminho == v2.caminho)
print("versões guardadas:", len(bronze.versoes(FONTE, "pci_unidades")))

# %% [markdown]
# ## 4. Periodicidade: quando a fonte é consultada
#
# Uma versão dentro da periodicidade do recurso é **reaproveitada**: a
# fonte nem é chamada. Rodando a coleta agora, tudo fica `reaproveitada`, menos
# o arquivo local (`a_cada_execucao`), que é relido e dá `sem_mudanca`.

# %%
from pipeline.nucleo.controle import execucao

with execucao(FONTE, "manual", {"notebook": "01"}) as ex:
    coleta.coletar(ex, cfg)
print(pl.DataFrame([{k: c[k] for k in ("recurso", "status", "mensagem")} for c in ex.cargas]))

# %% [markdown]
# Histórico de coletas por recurso, tirado de `meta.cargas`: quantas vezes a
# fonte foi chamada, quantas vezes o conteúdo mudou, quantas falhou.

# %%
print(sql("""SELECT recurso,
                    count(*) FILTER (status IN ('nova', 'sem_mudanca')) AS coletas,
                    count(*) FILTER (status = 'nova') AS mudancas,
                    count(*) FILTER (status = 'reaproveitada') AS reaproveitadas,
                    count(*) FILTER (status = 'falha') AS falhas,
                    max(fim) FILTER (status = 'nova') AS ultima_mudanca
             FROM meta.cargas WHERE fonte = 'geo' AND camada = 'bronze'
             GROUP BY recurso ORDER BY recurso"""))

# %% [markdown]
# ## 5. Consulta Overpass usada
#
# Fica registrada no `.meta.json` de cada versão, para reproduzir à mão em
# <https://overpass-turbo.eu>.

# %%
for r in ("osm_rodovias", "osm_sedes", "osm_transportes"):
    print(f"{r}:\n  {bronze.ultima(FONTE, r).metadados.get('consulta')}\n")
