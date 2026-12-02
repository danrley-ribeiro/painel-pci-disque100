# Zonas prioritárias para as Unidades Móveis (#32)

Código em [`modelagem/zonas_prioritarias/`](../../modelagem/zonas_prioritarias/); visão geral das
modelagens em [`modelagem/README.md`](../../modelagem/README.md).

```bash
python -m modelagem.zonas_prioritarias   # depois de python -m pipeline montar; ~40 s
```

## Objetivo e tipo de modelo

Identificar as zonas de maior demanda pericial de crianças, adolescentes e idosos e cruzá-las com o tempo de estrada
até a Polícia Científica, para orientar as rotas das Unidades Móveis.

- **Tipo de modelo de saída: agrupamento (clusterização não supervisionada).** K-Means espacial sobre o centroide dos
  municípios, ponderado pela taxa de casos. Cada município recebe uma zona. Não há rótulo verdadeiro nem previsão.
- **A prioridade da zona (Alta, Média, Baixa) é uma regra derivada** da taxa e do tempo de estrada. Não é um
  classificador treinado.

## Bases utilizadas

| Base comum | Papel | Referência |
| --- | --- | --- |
| `disque100.fato_denuncias` (#41/#46) | **Base principal.** Casos: denúncias únicas periciais por município e ano (recorte da #46) | 2021 a 2025 (zonas); 1º sem. 2026 (conferência) |
| `geo.dim_municipios` (#44) | Centroide do polígono municipal (coordenada do agrupamento), regiões intermediárias, população 2022 | 295 municípios |
| `ibge.populacao_faixa_etaria` (#50) | Denominador da taxa: população-alvo | Censo 2022 |
| `osrm.tempo_pci` (#29) | Tempo de estrada: minutos e km do centroide até a PCI mais rápida | Retrato atual |
| `anatel_cobertura.cobertura_municipio` (#30) | Só contexto no arquivo municipal (classe de cobertura 4G/5G); não entra no modelo | 2026-09 |

A base não tem coordenada da ocorrência. Toda a geografia é a do município: centroide para o agrupamento e tempo do
centroide até a PCI.

## Método

1. **Features por município.**
   - *Casos:* denúncias únicas (`id_denuncia`) por município e ano, somando crianças/adolescentes e idosos.
   - *População-alvo:* 0 a 14 anos + 3/5 da faixa de 15 a 19 anos (aproxima os 0 a 17 anos do `is_crianca`) +
     60 anos ou mais, todos do Censo 2022.
   - *Taxa:* casos por 100 mil da população-alvo por ano, suavizada por **Bayes empírico global** (Marshall, 1991).
     Municípios pequenos ficam com taxas extremas por acaso (a taxa bruta vai de 17 a 2.801; a suavizada, de 73 a
     2.077), e a suavização puxa essas taxas para a média estadual na proporção da incerteza.
   - *Tempo de estrada* (minutos e km OSRM) e *população* (total e alvo).
2. **Agrupamento.** Os centroides são projetados em km (equirretangular no centro de SC). O K-Means usa
   `sample_weight = taxa suavizada / média`, então o centro de cada zona é puxado para os municípios de taxa alta.
   Configuração: `n_init=20`, semente 42.
3. **Escolha de K** (3 a 12): o **maior K estável**, isto é, aquele cujo ARI mínimo entre as zonas de cada ano e as do
   período e cujo ARI médio no bootstrap de municípios (200 reamostragens) ficam ambos ≥ 0,80. A ideia é ter as
   zonas mais finas que ainda se repetem.
4. **Prioridade:** matriz 2×2 por zona.
   - *Taxa:* taxa da zona comparada à estadual.
   - *Acesso:* **tempo médio por caso** até a PCI (minutos ponderados pelos casos, ou seja, o deslocamento médio da
     demanda) comparado ao do estado.
   - *Alta:* as duas acima. *Média:* só uma. *Baixa:* nenhuma.
   - `indice_prioridade` (razão da taxa × razão do tempo) só ordena dentro da classe.
5. **Município foco:** taxa suavizada acima da estadual **e** mais de 60 min até a PCI (o mesmo corte da #31). É o
   recorte fino para montar a rota dentro da zona.

## Comparação com DBSCAN e HDBSCAN

A issue cita DBSCAN/HDBSCAN. A comparação é reproduzível: ela roda no mesmo comando
(`modelagem/zonas_prioritarias/comparacao.py`), e cada configuração vira uma linha de
`data/processed/sc_zonas_prioritarias_comparacao_metodos.parquet`.

### Grade e métricas

| Método | Configurações | Parâmetros |
| --- | ---: | --- |
| K-Means ponderado | 10 | K de 3 a 12; `sample_weight` = taxa suavizada / média |
| DBSCAN ponderado | 81 | `eps` de 10 a 50 km (passo 5) × `min_samples` em {2, 3, 4, 5, 6, 8, 10, 12, 15}; mesmo `sample_weight` |
| HDBSCAN | 14 | `min_cluster_size` em {5, 10, 15, 20, 30} × `min_samples` em {3, 5, igual a `min_cluster_size`}; sem peso |

No DBSCAN ponderado, `min_samples` é uma **soma de pesos**: um município é núcleo quando a soma de taxa / média dos
municípios a até `eps` km (incluindo ele) chega a `min_samples`. O HDBSCAN do scikit-learn não aceita peso por amostra,
então a taxa não entra nele. Os empates da distância de alcançabilidade mútua são desempatados pela distância em
km, para que o resultado não dependa da ordem dos municípios nem da máquina.

Métricas calculadas em todas as configurações:

- **Cobertura e ruído:** `cobertura_municipios`, `cobertura_casos` e `ruido_municipios`.
- **Coesão:**
  - `silhouette_cobertos` ignora o ruído, o que favorece quem descarta pontos difíceis;
  - `silhouette_todos` atribui cada ponto de ruído ao grupo do vizinho coberto mais próximo e serve para comparar
    os métodos em pé de igualdade.
- **Estabilidade:** `ari_min_anos` e `ari_medio_anos`, com as zonas refeitas usando a taxa de cada ano. Não se
  aplica ao HDBSCAN: sem peso, as zonas dele são iguais em todos os anos.
- **Efeito do peso:**
  - `ari_sem_peso` compara o resultado com o do mesmo método sem peso;
  - `cobertura_quartil_taxa_alta` e `cobertura_quartil_taxa_baixa` mostram se os grupos alcançam mais os municípios
    de taxa alta (quartil superior da taxa suavizada) do que os de taxa baixa.

São elegíveis as configurações com pelo menos 3 grupos e ARI mínimo entre anos ≥ 0,80. Como a silhouette cai quando
o número de grupos aumenta, a comparação é feita **com o mesmo número de grupos**.

### Resultado

Melhor configuração elegível de cada método por número de grupos (`melhor_por_grupos`):

| Grupos | Método | Parâmetros | `silhouette_todos` | Silhouette só cobertos | Municípios cobertos | Casos cobertos | ARI mín. anos | Cobertura taxa alta / baixa |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | K-Means | k=3 | **0,506** | 0,506 | 100% | 100% | 0,93 | 100% / 100% |
| 3 | HDBSCAN | mcs=30, ms=3 | 0,505 | 0,571 | 88% | 90% | — | 87% / 93% |
| 3 | DBSCAN | eps=25 km, ms=5 | 0,221 | 0,244 | 87% | 82% | 0,93 | 89% / 91% |
| 4 | K-Means | k=4 | **0,512** | 0,512 | 100% | 100% | 0,95 | 100% / 100% |
| 4 | HDBSCAN | mcs=15, ms=5 | 0,486 | 0,600 | 70% | 59% | — | 62% / 84% |
| 5 | K-Means | k=5 (escolhido) | **0,469** | 0,469 | 100% | 100% | 0,92 | 100% / 100% |
| 5 | HDBSCAN | mcs=10, ms=5 | 0,460 | 0,584 | 63% | 53% | — | 55% / 77% |
| 6 | K-Means | k=6 | **0,453** | 0,453 | 100% | 100% | 0,82 | 100% / 100% |
| 6 | HDBSCAN | mcs=5, ms=5 | 0,400 | 0,554 | 62% | 53% | — | 55% / 76% |
| 8 | DBSCAN | eps=20 km, ms=2 | 0,132 | 0,197 | 89% | 91% | 0,99 | 92% / 91% |

Leitura:

- **K-Means.** Com o mesmo número de grupos, tem `silhouette_todos` igual ou maior que a dos dois métodos de
  densidade (empata com o HDBSCAN em 3 grupos) e é o único que cobre todos os municípios e casos. Zonas de rota
  precisam incluir todo município.
- **DBSCAN ponderado.**
  - Das 81 configurações, 10 não formam grupo, 31 formam um só e apenas 3 são elegíveis. Nenhuma passa de 0,25 de
    silhouette.
  - O resultado salta com `eps`: com `min_samples=5`, 15, 20 e 25 km dão 11, 8 e 3 grupos.
  - O peso **muda** o resultado (`ari_sem_peso` mediano de 0,66 nas 40 configurações com 2 ou mais grupos), mas
    **não leva os grupos para as áreas de taxa alta**. A diferença de cobertura entre o quartil de taxa alta e o de
    taxa baixa tem mediana de −0,007, e a cobertura do quartil alto supera a do baixo em só 16 das 40.
  - A densidade é dominada pelo número de municípios por área.
- **HDBSCAN.**
  - A silhouette só dos cobertos é a mais alta da tabela, mas vem de descartar de 10% a 47% dos casos como ruído.
  - Em **todas** as 14 configurações, o ruído atinge mais os municípios de taxa alta do que os de taxa baixa. Para
    zonas de prioridade, isso é o contrário do desejado.
  - Sem peso, o HDBSCAN não atende ao "ponderado pela taxa" da tarefa.
- **Ressalva.** O peso também muda pouco o K-Means: o ARI entre K-Means ponderado e sem peso é de 0,88 com K=5. As
  fronteiras das zonas são, sobretudo, geográficas. A taxa pesa principalmente depois, na classificação de
  prioridade (taxa × tempo de estrada), que é igual para qualquer método de agrupamento.

**Conclusão:** K-Means ponderado no lugar de DBSCAN/HDBSCAN. A troca do método anunciado no título da issue precisa
ser aceita e registrada na própria issue.

## Resultados

Referências estaduais (2021 a 2025): **409 casos por 100 mil/ano** e **26,3 min** por caso até a PCI.

| Zona | Prioridade | Municípios | Taxa / estadual | Min. por caso | Casos > 60 min | Municípios foco | Anos na mesma classe (de 5) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 – Lages (Serra e Alto Vale do Itajaí) | **Alta** | 48 | 1,05 | 52,2 | 55% | 6 | 4 |
| 2 – Concórdia (Meio-Oeste e Planalto Norte) | Média | 55 | 0,88 | 30,9 | 10% | 1 | 5 |
| 3 – Chapecó (Oeste) | Média | 78 | 0,69 | 35,4 | 20% | 3 | 5 |
| 4 – Florianópolis (litoral, Vale do Itajaí e Norte) | Média | 62 | 1,09 | 20,4 | 2% | 2 | 5 |
| 5 – Criciúma (Sul) | Baixa | 52 | 0,95 | 25,4 | 7% | 3 | 3 |

Os 15 municípios foco são:

- Zona 1: Alfredo Wagner, Bom Retiro, Campo Belo do Sul, Imbuia, Lages e Mirim Doce.
- Zona 2: Ponte Serrada.
- Zona 3: Itá, Jardinópolis e Riqueza.
- Zona 4: Angelina e Apiúna.
- Zona 5: Imaruí, São Bonifácio e Timbé do Sul.

Leitura:

- **Zona 1.** A prioridade Alta vem sobretudo do **acesso**: o tempo por caso é cerca de 2× o estadual em todos os anos
  (1,90 a 2,08). A taxa oscila em torno da estadual (0,94 a 1,11) e caiu abaixo dela em 2023 e no 1º semestre de 2026,
  quando a zona passa a Média.
- **Zona 4.** Tem taxa acima da estadual em todos os anos (1,08 a 1,13) e concentra 59% dos casos, mas está perto das
  PCIs. A
  demanda ali é de capacidade das unidades fixas, não de Unidade Móvel.
- **Zonas 2 e 3.** Têm taxa abaixo da estadual e acesso pior. Ficam como vazio de acesso com demanda menor.
- **Zona 5.** Está perto dos dois limiares e muda de classe com facilidade (3 de 5 anos em Baixa; Alta no 1º semestre
  de 2026).

## Coesão e estabilidade

| Métrica | Valor |
| --- | --- |
| K escolhido | **5** |
| Silhouette (km), média simples / ponderada | **0,469** / 0,458 |
| Maior silhouette entre os candidatos | 0,512 (K = 4) |
| ARI das zonas de cada ano contra as do período: mínimo / médio | 0,923 / 0,971 |
| ARI entre anos consecutivos (médio) | 0,963 |
| ARI médio no bootstrap de municípios (200) | 0,872 |
| Concordância da prioridade municipal, zonas refeitas a cada ano (média de 2021 a 2025) | 85% |
| Correlação de Spearman da taxa municipal entre anos (média dos pares) | 0,38 |

- **Silhouette.** 0,47 é estrutura *fraca* na escala de Kaufman e Rousseeuw (0,26 a 0,50). É o esperado num
  território contínuo, em que municípios vizinhos de zonas diferentes ficam perto um do outro. As zonas são
  **partições operacionais**, não grupos naturalmente separados.
- **K = 6 ficou no limite.** O ARI de bootstrap foi 0,797, e com 50 reamostragens oscilava entre 0,80 e 0,84
  conforme a semente. K = 5 é melhor que K = 6 nos dois critérios. A partir de K = 7 a estabilidade cai
  (ARI mínimo 0,61).
- **Robustez ao K.** A zona Alta (Lages) aparece em todo K de 5 a 8, com Jaccard dos municípios Alta ≥ 0,74 em relação
  a K = 5 (coluna `jaccard_alta_k_escolhido` de `sc_zonas_prioritarias_selecao_k.parquet`). Com K = 3 ou 4 as zonas
  ficam grandes demais e a zona Alta passa a ser Sul + Serra (região de Criciúma e parte de Lages).
- **Por que K = 5 e não K = 4.** K = 4 também é estável e tem números melhores (silhouette 0,512 contra 0,469; ARI de
  bootstrap 0,935 contra 0,872). Mas os municípios Alta quase não se repetem entre os dois (Jaccard 0,07; com K = 3,
  0,09). A escolha de K = 5 segue a regra do maior K estável: zonas menores servem melhor para montar rotas, e a
  zona Alta de K = 5 se mantém até K = 8. Logo, **quais municípios são Alta depende dessa escolha**: com 4 zonas a
  prioridade iria para o Sul + Serra.
- **Variação entre anos.** As fronteiras das zonas se mantêm (ARI alto) porque a geografia domina. A taxa municipal,
  porém, varia muito de um ano para o outro (Spearman 0,38). A prioridade deve ser lida **por zona e com vários anos**,
  e não município a município num ano só.
- **Conferência fora do período (1º semestre de 2026, exposição 0,5).** Três das cinco zonas mantêm a classe. A
  zona 1 fica com razão de taxa 0,996, logo abaixo do limiar, e passa a Média. A zona 5 sobe a Alta. As duas estão
  perto do limiar.

## Contrato de saída para a #35 — versão 1

Diretório: `data/processed`. Lidos por `carregar_zonas_prioritarias()` em
[`streamlit_app/data_loader.py`](../../streamlit_app/data_loader.py), que valida a versão do contrato e as colunas.

| Arquivo | Chave | Conteúdo |
| --- | --- | --- |
| `sc_zonas_prioritarias.parquet` | `zona` | Uma linha por zona (1 = mais prioritária): `zona_nome`, `polo`, `prioridade`, `quadrante`, `indice_prioridade`, municípios, população total e alvo, casos, `taxa_100mil`, `razao_taxa_estadual`, `minutos_medio_por_caso`, `km_medio_por_caso`, `razao_tempo_estadual`, `pct_casos_acima_60min`, `municipios_acima_60min`, `municipios_foco`, `regioes`, `centro_lat`/`centro_lon` (centro ponderado do K-Means), `silhouette_media`, `anos_mesma_prioridade`, `anos_taxa_acima_estadual`, `razao_taxa_conferencia`, `prioridade_conferencia` |
| `sc_zonas_prioritarias_municipios.parquet` | `cod_ibge` | 295 municípios: centroide (`lat`, `lon`), população por grupo, casos (total, crianças/adolescentes, idosos, conferência), taxa bruta e suavizada, `peso_agrupamento`, minutos/km OSRM e PCI, `cobertura_4g5g`, `zona`, `zona_nome`, `prioridade_zona`, `silhouette`, `acima_60min_osrm`, `taxa_acima_estadual`, `municipio_foco` |
| `sc_zonas_prioritarias_anual.parquet` | `zona`, `ano` | Mesmas zonas, ano a ano (2021 a 2026): casos, taxa, razões, `prioridade` do ano, `prioridade_periodo`, `uso` (`periodo` ou `conferencia`), `ano_completo` |
| `sc_zonas_prioritarias_estabilidade.parquet` | `ano` | Zonas refeitas com a taxa de cada ano: `ari_zonas_periodo`, `ari_ano_anterior`, `silhouette_ano`, `concordancia_prioridade_municipal`, `municipios_alta_ano` |
| `sc_zonas_prioritarias_selecao_k.parquet` | `k` | Silhouette (simples e ponderada), ARIs, `estavel`, `selecionado`, `municipios_alta`, `jaccard_alta_k_escolhido` |
| `sc_zonas_prioritarias_comparacao_metodos.parquet` | `metodo`, `parametros` | Uma linha por configuração de K-Means, DBSCAN e HDBSCAN: grupos, cobertura, ruído, silhouettes, ARIs, efeito do peso, `elegivel`, `melhor_por_grupos` |
| `sc_zonas_prioritarias_metricas.json` | — | `tipo_modelo_saida`, `bases_avaliacao`, método, parâmetros, métricas, `comparacao_metodos` (grade, regra e melhores por número de grupos), referências estaduais, conferência, SHA-256 das entradas e das saídas, versões |

`situacao = gerada` indica geração concluída, não aprovação operacional das rotas.

```python
from pathlib import Path
import json
import pandas as pd

proc = Path("data/processed")
zonas = pd.read_parquet(proc / "sc_zonas_prioritarias.parquet")
municipios = pd.read_parquet(proc / "sc_zonas_prioritarias_municipios.parquet")
metricas = json.loads((proc / "sc_zonas_prioritarias_metricas.json").read_text(encoding="utf-8"))
```

## Limitações

- O centroide representa o município inteiro. Em municípios grandes ele pode ficar longe da sede: Lages aparece a
  61,5 min da PCI, embora tenha unidade na cidade. O tempo OSRM não é a rota da Unidade Móvel nem o deslocamento de
  cada morador.
- Casos são somados por município. Uma denúncia com vítimas em dois municípios conta nos dois, e as razões usam a
  mesma soma no estado.
- O denominador é fixo no Censo 2022 e a faixa de 15 a 17 anos é aproximada. Denúncia registrada não equivale a
  violação confirmada nem a exame pericial.
- As zonas não dimensionam veículos, equipes ou frequência de visita. Para *quando* enviar, use o calendário da #31.
