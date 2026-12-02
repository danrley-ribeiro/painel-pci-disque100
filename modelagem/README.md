# Modelagem

Código das modelagens da fase 4 do CRISP-DM. Cada uma é um pacote Python com módulos separados por
responsabilidade, executado com `python -m` a partir da raiz do repositório. Todas leem a base comum
`data/database/grupo3.duckdb` (montada por `python -m pipeline montar`), tendo o **Disque 100 como base principal**.

| Pacote | Issue | O que faz | Comando |
| :--- | :---: | :--- | :--- |
| [`demanda_pericial`](demanda_pericial/) | #31 | Prevê a demanda pericial mensal por região (crianças, adolescentes e idosos; e o foco em crianças e adolescentes) e gera o calendário de picos | `python -m modelagem.demanda_pericial` |
| [`grupo_vulneravel`](grupo_vulneravel/) | #33 | Classifica o grupo vulnerável dos registros sem rótulo (XGBoost) e mede o impacto na demanda municipal | `python -m modelagem.grupo_vulneravel` |
| [`zonas_prioritarias`](zonas_prioritarias/) | #32 | Agrupa os municípios em zonas (K-Means do centroide ponderado pela taxa), mede silhouette e estabilidade entre anos e classifica a prioridade cruzando com o tempo de estrada | `python -m modelagem.zonas_prioritarias` |
| [`cenarios_cobertura`](cenarios_cobertura/) | #10 | Compara a rede atual com núcleos novos, Unidades Móveis e combinações (realocação só como referência) pelo vazio de 60 min, com a demanda projetada por uma binomial negativa com Bayes empírico | `python -m modelagem.cenarios_cobertura` |
| [`comparacao_publicos`](comparacao_publicos/) | #52 | Compara as denúncias de crianças e adolescentes com as de pessoas idosas por dimensão (qui-quadrado com Holm, V de Cramér e resíduos) e calcula as taxas por 100 mil de cada público | `python -m modelagem.comparacao_publicos` |
| [`sus_disque100`](sus_disque100/) | #53 | Compara as séries mensais do SINAN e do Disque 100 por região e público (correlação defasada e sazonalidade) e testa o SINAN mensal no retroteste pareado da #31 | `python -m modelagem.sus_disque100` |
| [`subnotificacao`](subnotificacao/) | #54 | Compara SINAN e Disque 100 por município e público (razão suavizada por Bayes empírico), relaciona a divergência com o tempo de estrada e a telefonia, testa a diferença entre crianças e idosos e cruza com as zonas da #32 | `python -m modelagem.subnotificacao` |
| [`analises_complementares`](analises_complementares/) | #34 | Testa as séries propostas pela equipe (SARIMA, ETS, Theta) no mesmo retroteste da #31, mede a imprevisibilidade da demanda, roda Moran/LISA e Apriori e monta o registro único dos modelos com o selo de cada um | `python -m modelagem.analises_complementares` |

Documentação de método, bases, métricas e contrato de saída:
[`docs/modelos/previsao_pericial.md`](../docs/modelos/previsao_pericial.md),
[`docs/modelagem_grupo_vulneravel.md`](../docs/modelagem_grupo_vulneravel.md),
[`docs/modelos/zonas_prioritarias.md`](../docs/modelos/zonas_prioritarias.md),
[`docs/modelos/cenarios_cobertura.md`](../docs/modelos/cenarios_cobertura.md),
[`docs/modelos/comparacao_publicos.md`](../docs/modelos/comparacao_publicos.md),
[`docs/modelos/sus_disque100.md`](../docs/modelos/sus_disque100.md),
[`docs/modelos/subnotificacao.md`](../docs/modelos/subnotificacao.md) e
[`docs/modelos/analises_complementares.md`](../docs/modelos/analises_complementares.md); avaliação de todos em
[`docs/avaliacao.md`](../docs/avaliacao.md).

## Estrutura

```text
modelagem/
├── README.md
├── __init__.py
├── _compartilhado.py           # ROOT_DIR, colunas do Disque 100 (scripts/colunas_disque100.py) e população-alvo do IBGE
├── demanda_pericial/           # #31
│   ├── constantes.py           # início do histórico, origens da avaliação de 2025, grupos modelados
│   ├── dados.py                # série mensal validada, série diária, sinais auxiliares do Disque 100, insumos
│   ├── contexto.py             # IBGE, DIVE, OSRM e Anatel: contexto operacional/anual e DIVE por grupo etário
│   ├── modelo.py               # nível por dia útil, XGBoost global, conjunto, limiar de pico e intervalo
│   ├── avaliacao.py            # retroteste em origens móveis, avaliação de 2025, previsão futura, métricas
│   ├── contrato.py             # nomes dos arquivos, relatório JSON e gravação das saídas
│   ├── pipeline.py             # orquestra: dados -> modelo por grupo -> contexto -> saídas
│   ├── cli.py                  # argumentos (--banco, --processados)
│   └── __main__.py
├── grupo_vulneravel/           # #33
│   ├── constantes.py           # features, classes, mapeamento de rótulos
│   ├── rotulos.py              # normalização de rótulos e valores
│   ├── contexto_municipal.py   # features municipais (IBGE, DIVE, OSRM, Anatel) unidas por cod_ibge
│   ├── leitura.py              # microdados do Disque 100: treino (até 2024) e teste (2025)
│   ├── modelo.py               # pipeline XGBoost, treino e métricas
│   ├── impacto.py              # impacto da imputação por município
│   ├── pipeline.py             # execução ponta a ponta e relatório
│   ├── cli.py                  # argumentos (--raw-dir, --fato, --saida, --banco)
│   └── __main__.py
├── zonas_prioritarias/         # #32
│   ├── constantes.py           # anos, candidatos de K, corte de estabilidade (ARI) e de acesso (60 min)
│   ├── dados.py                # casos do Disque 100, população-alvo do IBGE, centroide, OSRM e Anatel por município
│   ├── modelo.py               # taxa por Bayes empírico, projeção em km, K-Means ponderado e silhouette
│   ├── avaliacao.py            # ARI entre anos e em bootstrap, escolha de K
│   ├── comparacao.py           # grade de DBSCAN ponderado e HDBSCAN contra o K-Means, nas mesmas métricas
│   ├── prioridade.py           # perfil da zona (tempo ponderado pelos casos) e matriz taxa x acesso
│   ├── contrato.py             # nomes dos arquivos, relatório JSON e gravação das saídas
│   ├── pipeline.py             # orquestra: features -> K -> zonas -> prioridade -> estabilidade -> saídas
│   ├── cli.py                  # argumentos (--banco, --processados)
│   └── __main__.py
├── cenarios_cobertura/         # #10
│   ├── constantes.py           # partidas, limiares, teto de núcleos e paradas, hipóteses de operação e custo
│   ├── dados.py                # demanda do Disque 100, população-alvo, matrizes OSRM, cobertura, DIVE e saídas da #31/#32
│   ├── demanda.py              # binomial negativa com Bayes empírico, validação em 2025 e projeção de 2026
│   ├── localizacao.py          # rede fixa: núcleos novos (guloso + troca + busca exaustiva) e realocação
│   ├── moveis.py               # paradas das Unidades Móveis, base a até 2 h, capacidade e espera
│   ├── recomendacao.py         # métricas do cenário, escolha do recomendado e classe por município
│   ├── contrato.py             # nomes dos arquivos, relatório JSON e gravação das saídas
│   ├── pipeline.py             # orquestra: demanda -> cenários por partida x limiar -> estabilidade -> saídas
│   ├── cli.py                  # argumentos (--banco, --processados)
│   └── __main__.py
├── comparacao_publicos/        # #52
│   ├── constantes.py           # anos, grupos, dimensões, hipóteses e leitura para a PCI
│   ├── dados.py                # violações do Disque 100 com o grupo etário e população de cada público
│   ├── testes.py               # denúncia única por grupo, qui-quadrado 2×k, V de Cramér, resíduos e Holm
│   ├── taxas.py                # taxas por 100 mil (municípios e estado) e concentração municipal
│   ├── sintese.py              # situação de cada hipótese e frases tiradas dos números
│   ├── contrato.py             # nomes dos arquivos, relatório JSON e gravação das saídas
│   ├── pipeline.py             # orquestra: dados -> testes -> taxas -> síntese -> saídas
│   ├── cli.py                  # argumentos (--banco, --processados)
│   └── __main__.py
├── sus_disque100/              # #53
│   ├── constantes.py           # públicos, defasagens, atrasos, bootstrap e rótulos
│   ├── dados.py                # séries mensais SINAN e Disque 100 alinhadas e insumos da #31
│   ├── series.py               # correlação com defasagem e sazonalidade
│   ├── avaliacao.py            # retroteste pareado com e sem SINAN, erros por janela e IC por bootstrap
│   ├── relatorio.py            # conclusão em texto gerada das métricas
│   ├── assinaturas.py          # hash do código da análise e da #31
│   ├── validacao.py            # conferência só de leitura das saídas (--validar)
│   ├── contrato.py             # nomes dos arquivos e relatório JSON
│   ├── pipeline.py             # orquestra: dados -> séries -> retroteste -> saídas
│   ├── cli.py                  # argumentos (--banco, --processados, --referencia-31, --validar)
│   └── __main__.py
├── subnotificacao/             # #54
│   ├── constantes.py           # período, públicos, regra do indício (0,90 e fator 2), fórmulas
│   ├── dados.py                # SINAN, Disque 100 (total e pericial), população por público, OSRM, Anatel, Conexis, #32
│   ├── razao.py                # razão SINAN / Disque 100, Bayes empírico beta-binomial e Poisson-gama, indício
│   ├── modelo.py               # binomial e binomial negativa por público, interação público x tempo, colinearidade
│   ├── cruzamento.py           # indício x prioridade das zonas (Fisher)
│   ├── contrato.py             # arquivos de saída, regra documentada e relatório JSON
│   ├── pipeline.py             # orquestra: dados -> razão -> modelos -> cruzamento -> saídas
│   ├── cli.py
│   └── __main__.py
└── analises_complementares/    # #34
    ├── constantes.py           # públicos, ordem do SARIMA, permutações, cortes do Apriori, selos
    ├── dados.py                # insumos da #31 por público, saídas da #31 e da #32, malha e perfil das denúncias
    ├── series.py               # SARIMA, ETS e Theta no retroteste da #31 e a medida da imprevisibilidade
    ├── espacial.py             # Moran global e LISA por permutação, com correção FDR
    ├── associacao.py           # Apriori (conjuntos frequentes, regras, conferência por contagem direta)
    ├── registro.py             # registro único dos modelos, lido pelo painel
    ├── contrato.py             # nomes dos arquivos e relatório JSON
    ├── pipeline.py             # orquestra e confere o MAE do conjunto contra o publicado pela #31
    ├── cli.py
    └── __main__.py
```

As dependências vão em uma só direção, sem ciclos de importação: `constantes` e `modelo` são folhas, `dados`,
`leitura` e `avaliacao` usam essas folhas, `pipeline` é o único que junta as etapas e `cli` só trata argumentos.

## Saídas

Ficam em `data/processed`, sem alterar os dados de origem:

- **#31:** quinze Parquets (alvo principal, `_criancas` e `_idosos`, mais o contexto) e
  `sc_previsao_pericial_metricas.json` (contrato 5), lidos pelas páginas de imprevisibilidade e de previsão do painel.
- **#33:** `sc_grupo_vulneravel_xgboost_predicoes.parquet`, `sc_pericial_sem_rotulo_xgboost.parquet`,
  `sc_pericial_impacto_grupo_vulneravel_xgboost.parquet` e `sc_grupo_vulneravel_xgboost_relatorio.json`.
- **#32:** `sc_zonas_prioritarias*.parquet` (zonas, municípios, anual, estabilidade, seleção de K, comparação de métodos) e
  `sc_zonas_prioritarias_metricas.json`, lidos por `carregar_zonas_prioritarias()` do painel.
- **#10:** `sc_cenarios_*.parquet` (resumo, locais, municípios, demanda, estabilidade, unidades, coeficientes) e
  `sc_cenarios_metricas.json`, lidos pela página A decisão do painel.
- **#52:** `sc_comparacao_publicos_*.parquet` (testes, resíduos, frequências, taxas, concentração, hipóteses,
  síntese) e `sc_comparacao_publicos_metricas.json`, lidos pela página Vítimas e perfil do painel.
- **#53:** `sc_sus_disque100_*.parquet` (séries, correlações, sazonalidade, retroteste, erros) e
  `sc_sus_disque100_metricas.json`; `python -m modelagem.sus_disque100 --validar` confere as saídas sem refazer.
- **#54:** `sc_subnotificacao_*.parquet` (municípios, anual, efeitos, cruzamento com as zonas) e
  `sc_subnotificacao_metricas.json`.
- **#34:** `sc_complementares_*.parquet` (retroteste das séries, imprevisibilidade, LISA, regras, itens),
  `sc_complementares_metricas.json` e `sc_registro_modelos.json` (o registro com o selo de cada modelo). Roda por
  último: o registro lê os JSONs de todos os outros pacotes.

## Dependências

`xgboost`, `scikit-learn`, `polars`, `pandas`, `numpy` e `duckdb` (ver `requirements.txt`). O Prophet deixou de
ser necessário.
