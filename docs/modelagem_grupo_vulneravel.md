# Classificação do grupo vulnerável com XGBoost

O pacote [`modelagem/grupo_vulneravel/`](../modelagem/grupo_vulneravel/) treina um
classificador multiclasse para registros de Santa Catarina usando as features
do próprio registro (faixa etária, relação vítima-suspeito e tipo de violação) e
features de contexto municipal vindas das outras fontes do projeto. As grafias
de coluna do Disque 100 são resolvidas por `scripts/colunas_disque100.py`, reaproveitado
via `modelagem/_compartilhado.py`. Visão geral das modelagens em
[`modelagem/README.md`](../modelagem/README.md).

## Organização do código

| Módulo (`modelagem/grupo_vulneravel/`) | Responsabilidade |
| :--- | :--- |
| `constantes.py` | Features, classes, mapeamento de rótulos e parâmetros fixos |
| `rotulos.py` | Normalização dos rótulos de grupo vulnerável e dos valores das features |
| `contexto_municipal.py` | Lê IBGE, DIVE/SC, OSRM e Anatel da base DuckDB e une por código IBGE |
| `leitura.py` | Lê os microdados do Disque 100 e monta treino (até 2024) e teste (2025) |
| `modelo.py` | Pipeline XGBoost, treino e métricas (acurácia e F1 por classe) |
| `impacto.py` | Impacto da imputação na demanda pericial por município |
| `pipeline.py` | Execução ponta a ponta e relatório JSON |
| `cli.py` | Linha de comando (`python -m modelagem.grupo_vulneravel`) |

## Tipo de modelo

- **Tarefa:** classificação supervisionada multiclasse (não é regressão). O
  alvo é o grupo vulnerável do registro, em uma taxonomia de sete classes
  treináveis.
- **Algoritmo:** XGBoost (`XGBClassifier`, `multi:softprob`) com pesos
  balanceados por classe. As features categóricas do registro entram em
  one-hot; as features municipais são numéricas e passam direto, com valores
  ausentes tratados como `NaN` (valor faltante nativo do XGBoost).
- **Saída:** para cada registro, o **grupo vulnerável previsto** e a
  **confiança** associada (a maior probabilidade `predict_proba` entre as
  classes). A classe originalmente prevista é preservada nos arquivos de
  previsão para auditoria.
- **Observação sobre a classe "violência contra a mulher":** ela não aparece
  nos rótulos do treino até 2024, então o modelo nunca a prevê. Ela permanece
  na avaliação completa de 2025 com F1 zero e também afeta os falsos positivos
  das demais classes; não é uma falha do modelo, e sim um limite dos rótulos
  históricos.

## Bases utilizadas

| Base | Esquema/arquivo | Papel no modelo | Papel na avaliação |
| :--- | :--- | :--- | :--- |
| **Disque 100 (microdados de SC)** | `data/raw/disque100/disque100-*.parquet` | Rótulos e features do registro (faixa etária, relação vítima-suspeito, violação); registros sem rótulo para imputação | Rótulos de 2025 que formam o conjunto de teste |
| **IBGE — população por faixa etária (#50)** | `ibge.populacao_criancas_idosos` | Percentual de crianças (0 a 14) e de pessoas idosas (60+) do município, por `cod_ibge` | Entra como feature no modelo avaliado |
| **TABNET DIVE/SC (#47, #48)** | `tabnet_dive.notificacoes` | Taxa de notificações de violência contra crianças/adolescentes e contra idosos por 1.000 habitantes, usando só anos ≤ ano do registro | Entra como feature; o corte temporal evita vazar 2025 no treino |
| **OSRM (#29)** | `osrm.tempo_pci` | Tempo de estrada do município até a unidade da Polícia Científica de referência (minutos) | Entra como feature de acesso territorial |
| **Anatel — cobertura móvel (#30)** | `anatel_cobertura.cobertura_municipio` | Percentual de moradores do município com cobertura 4G/5G | Entra como feature de contexto |
| **Referência geográfica (geo)** | `geo.municipios_nomes`, `geo.dim_municipios` | Resolve o município do registro para o `cod_ibge` que une todas as features municipais | — |

As features municipais são unidas pelo código IBGE do município do registro. O
código é resolvido com a mesma lógica de `pipeline/fontes/disque100/silver.py`
(aceita código de 7 dígitos ou nome). Cerca de 99,7% dos registros de SC
resolvem para um município; os demais, e os municípios sem dado em alguma fonte,
ficam com `NaN` na feature correspondente.

Sobre as faixas do IBGE: a tabela agregada traz crianças de **0 a 14 anos** (não
0 a 17). Usamos essa coluna por ser a disponível no Censo 2022; ela é um
indicador estrutural da presença de crianças no município, não a definição exata
do grupo "crianças e adolescentes" do Disque 100.

## Execução

Depois de instalar as dependências de `requirements.txt`, gerar
`data/processed/sc_fato_denuncias.parquet` e montar a base
`data/database/grupo3.duckdb` (com IBGE, DIVE, OSRM e Anatel), execute:

```bash
python -m modelagem.grupo_vulneravel
```

O comando sem argumentos lê os microdados em `data/raw/disque100`, a base comum
em `data/database/grupo3.duckdb` e o fato em `data/processed`. É possível
informar caminhos alternativos com `--raw-dir`, `--fato`, `--saida` e `--banco`.
Sem a base DuckDB, o script roda apenas o modelo base (só Disque 100).

## Treino, teste e taxonomia

- O treino usa somente registros de SC rotulados até 2024 (376.072 linhas de 18
  arquivos).
- Rótulos históricos que representam os mesmos grupos são normalizados para uma
  taxonomia comum de sete classes. Rótulos sem correspondência semântica nessa
  taxonomia são contabilizados e não entram no treino.
- O teste usa os dois semestres de 2025 (171.598 registros rotulados). A classe
  "violência contra a mulher" representa 12.410 registros (7,23%) e não aparece
  no treino até 2024; ela permanece na avaliação completa com F1 zero.
- O relatório publica métricas completas para os oito rótulos do teste e, como
  análise complementar, métricas restritas às sete classes observadas no treino.
- O XGBoost recebe pesos balanceados por classe; valores ausentes nas features
  categóricas são mantidos como categoria explícita e, nas features municipais,
  como `NaN`.

## Modelo base x enriquecido

Treinamos e avaliamos dois modelos com o mesmo protocolo: o **base**, só com as
features do registro, e o **enriquecido**, que acrescenta as seis features
municipais. O modelo principal é o de maior F1 macro nas sete classes treináveis
no teste de 2025; o enriquecido venceu e foi adotado. A comparação completa fica
em `sc_grupo_vulneravel_xgboost_relatorio.json` (`comparacao_modelos`).

| Métrica (teste de 2025) | Base | Enriquecido |
| :--- | ---: | ---: |
| Acurácia — 8 classes | 0,6292 | **0,6701** |
| F1 macro — 8 classes | 0,3565 | **0,3688** |
| F1 ponderado — 8 classes | 0,6107 | **0,6350** |
| Acurácia — 7 classes treináveis | 0,6783 | **0,7223** |
| F1 macro — 7 classes treináveis | 0,4290 | **0,4463** |
| F1 ponderado — 7 classes treináveis | 0,6701 | **0,6987** |

F1 por classe na avaliação completa (oito rótulos de 2025):

| Classe | Suporte | F1 base | F1 enriquecido |
| :--- | ---: | ---: | ---: |
| Crianças e adolescentes | 72.542 | 0,8381 | 0,8786 |
| Pessoas idosas | 39.498 | 0,8438 | 0,8464 |
| Pessoas com deficiência | 27.564 | 0,0891 | 0,1257 |
| Cidadão, família ou comunidade | 14.495 | 0,4613 | 0,4686 |
| Restrição de liberdade | 2.751 | 0,5079 | 0,4973 |
| População LGBTQIA+ | 1.517 | 0,0669 | 0,0966 |
| Situação de rua | 821 | 0,0447 | 0,0373 |
| Violência contra a mulher (ausente no treino) | 12.410 | 0,0000 | 0,0000 |

O enriquecimento melhora as métricas gerais e, em especial, os dois grupos
priorizados pela análise — o maior ganho é em crianças e adolescentes
(0,8381 → 0,8786). O desempenho continua baixo para pessoas com deficiência,
população LGBTQIA+ e situação de rua; as previsões dessas classes não devem ser
tratadas como estimativas confiáveis de demanda.

## Imputação e impacto

As previsões são feitas para os registros catarinenses do primeiro semestre de
2023, cujo arquivo não tem a coluna de grupo vulnerável, com o modelo principal
(enriquecido). Elas são relacionadas ao fato por `id_fato`, sem sobrescrever os
microdados nem os indicadores heurísticos existentes. O recorte pericial usa as
categorias de crimes sexuais e de integridade física/tortura e exclui municípios
sem código IBGE.

O modelo classificou 49.097 registros sem rótulo em SC, incluindo 19.723 do
recorte pericial (1.963 deles sem grupo reconhecido pelas regras heurísticas). O
cálculo mantém as flags de crianças e idosos já identificadas por idade: uma
previsão etária só acrescenta o grupo se não contradiz uma faixa etária já
conhecida (criança não vira idosa nem o contrário); previsões de deficiência,
população LGBTQIA+ e outros grupos continuam podendo coexistir com crianças e
idosos.

No recorte pericial, após respeitar as idades conhecidas, a variação estimada
foi de **+320 registros de crianças (+0,25%)** e **+391 de idosos (+0,54%)**. Em
denúncias únicas, as variações foram **+129 para crianças (+0,30%)** e **+140
para idosos (+0,54%)**. Houve previsões em 236 municípios e mudança nos
indicadores em 62.

Os arquivos gerados em `data/processed/` são:

- `sc_grupo_vulneravel_xgboost_predicoes.parquet`: previsões e confiança para
  todos os registros sem rótulo de SC;
- `sc_pericial_sem_rotulo_xgboost.parquet`: previsões do recorte pericial;
- `sc_pericial_impacto_grupo_vulneravel_xgboost.parquet`: contagens antes/depois
  por registro e por denúncia única, com variação municipal estimada para
  crianças e pessoas idosas;
- `sc_grupo_vulneravel_xgboost_relatorio.json`: protocolo, comparação base x
  enriquecido, métricas, exclusões e resumo do impacto.

As previsões são imputações estatísticas para análise, não rótulos observados
nem confirmação de ocorrência ou de crime.

## No painel

A aba **Classificação (XGBoost)** do Streamlit (`streamlit_app/views/tab_classificacao.py`) lê o relatório JSON e o
impacto municipal gerados por `python -m modelagem.grupo_vulneravel`. Ela mostra F1 macro, acurácia, F1 por classe
(base x enriquecido) e os municípios com mais denúncias adicionadas pela classificação.
