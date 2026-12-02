# SINAN x Disque 100 no tempo (#53)

Código em [`modelagem/sus_disque100/`](../../modelagem/sus_disque100/); visão geral das modelagens em
[`modelagem/README.md`](../../modelagem/README.md).

```bash
python -m pipeline tabnet_dive               # inclui a consulta mensal (recursos mensal_<ano>)
python -m pipeline montar
python -m modelagem.sus_disque100            # depois da #31; ~25 min (retroteste pareado)
python -m modelagem.sus_disque100 --validar  # conferência só de leitura, sem ajustar modelos
```

A análise aceita `--banco`, `--processados` e `--referencia-31` (o JSON de métricas da #31, usado como
controle de reprodução). Ela não altera as previsões, o calendário, o painel nem o contrato 5 da #31.

## Objetivo e tipo de modelo

Comparar as notificações de violência da Saúde (SINAN, pelo TABNET da DIVE/SC) com as denúncias periciais do
Disque 100 por mês, região intermediária e público, e medir se o SINAN mensal melhora a previsão da #31.

- **Tipo de saída: análise de séries temporais e ablação.** Correlação com defasagem e sazonalidade entre as duas
  fontes; retroteste pareado do modelo da #31 com e sem o SINAN mensal. Não publica previsão nova.

## Bases utilizadas

| Base | Uso |
| :--- | :--- |
| `tabnet_dive.notificacoes_mensais` | SINAN por município de residência, **mês da notificação** e grupo (0 a 11, 12 a 17, 60+), sem filtro de tipo: cada ficha conta uma vez |
| `tabnet_dive.conferencia_mensal` e `cobertura_mensal` | Conferência mensal x anual da mesma coleta e anos/grupos consultados |
| `disque100.fato_denuncias` | Denúncias periciais únicas por região e mês de cadastro, pela série da #31 |
| `sc_previsao_pericial_metricas.json` | MAEs publicados pela #31, que a variante anual tem de reproduzir |

A consulta mensal faz parte da fonte `tabnet_dive` (`python -m pipeline tabnet_dive`): três consultas por ano
(uma por grupo, com filtro de idade simples) e uma anual por idade para conferência. O coletor exige a soma dos
meses igual ao total da linha, a soma dos municípios igual ao total do site e a mensal igual à anual **por
município e grupo**; qualquer divergência interrompe a carga. Ver [`docs/pipeline/tabnet_dive.md`](../pipeline/tabnet_dive.md).

## Método

**Alinhamento.**

- **Públicos:** crianças e adolescentes (0 a 17), idosos (60+) e os dois juntos. Uma denúncia com vítimas dos dois
  públicos conta nos dois, como na #31: não somar os públicos.
- **Cobertura:** os anos e públicos precisam ter sido consultados; dentro deles, célula ausente é zero. O ano SINAN
  em curso e os anos incompletos do Disque 100 ficam fora da correlação e da sazonalidade.

**Correlação e sazonalidade.**

- **Correlação:** Pearson e Spearman, em nível, primeira diferença e diferença de 12 meses, nas defasagens de −12
  a +12 meses. Positivo compara o SINAN em t ao Disque 100 em t+k. Exige 24 pares. A defasagem de maior |r| é
  descritiva, sem correção pela busca, e não escolhe os atrasos do modelo.
- **Sazonalidade:** cada mês dividido pela média mensal do próprio ano, com média e quartis entre os anos completos.
  Janeiro, julho e dezembro são só uma aproximação exploratória de férias.

**Experimento de previsão.** Reaproveita o modelo da #31 (nível por dia útil + XGBoost, pesos 0,5/0,5, mesmos
hiperparâmetros e semente), com os argumentos opcionais `sinan`, `mensal` e `atraso` de
`modelagem/demanda_pericial/modelo.py`. O padrão desses argumentos é o da #31 (SINAN anual).

| Variante | Finalidade |
| :--- | :--- |
| `sem_sinan` | Sem as colunas do SINAN no treino e na previsão |
| `sinan_anual` | A referência publicada da #31 |
| `sinan_anual_harmonizado` | Anual agregado da mesma coleta e dos mesmos públicos da mensal (controle) |
| `sinan_mensal_3m` | Experimento principal: o controle + crescimento em 12 meses, tendência em 3 meses e nível regional do SINAN mensal |
| `sinan_mensal_1m`, `_6m`, `_12m` | Sensibilidade ao atraso; nenhum é escolhido pelo menor erro |
| `ingenua` | Mesmo mês do ano anterior |

O desenho é o da #31: origens móveis, horizonte de 6 meses, sete regiões e três públicos, mais as janelas da
avaliação de 2025 (origens semestrais) e do 1º semestre de 2026. As janelas se sobrepõem. Em cada origem, as
variáveis mensais só leem meses até `origem − atraso` e as anuais só anos anteriores ao da origem.

A métrica é o MAE por região e a média simples regional. O ganho é a diferença pareada de MAE (positivo =
melhora), com IC 95% por bootstrap de 2.000 reamostragens (semente 53) em blocos circulares de 6 origens.

## Resultados

Anos completos em comum: 2021 a 2025. A variante anual reproduz os nove MAEs publicados da #31 (três públicos ×
três janelas).

**SINAN mensal (atraso de 3 meses) contra o anual harmonizado, retroteste móvel:**

| Público | MAE anual harmonizado | MAE mensal 3m | Ganho (IC 95%) |
| :--- | ---: | ---: | :--- |
| Crianças e adolescentes | 20,063 | 19,952 | +0,111 (−0,095 a +0,328) |
| Pessoas idosas | 16,768 | 16,790 | −0,022 (−0,143 a +0,098) |
| Total | 28,322 | 28,435 | −0,114 (−0,697 a +0,417) |

Os três intervalos incluem zero: **o SINAN mensal não trouxe ganho consistente** e fica fora da previsão publicada,
que mantém o SINAN anual. A decisão não muda olhando o melhor atraso depois do teste.

As defasagens de maior correlação variam por região e público (de −11 a +12 meses), sem um padrão em que uma fonte
antecipe a outra. Na sazonalidade, as notificações e denúncias de crianças caem em janeiro, julho e dezembro nas
sete regiões (índice médio de 0,77 a 0,95 nesses meses, contra 1,02 a 1,08 nos demais), o que é compatível com as
férias escolares; entre os idosos essa queda não aparece de forma regular.

As tabelas completas, com todas as regiões, ficam no texto `conclusao` de `sc_sus_disque100_metricas.json`.

## Contrato de saída — versão 1

Arquivos em `data/processed`:

| Arquivo | Conteúdo e chave |
| :--- | :--- |
| `sc_sus_disque100_series.parquet` | público, região, mês; denúncias, notificações e se o ano é completo nas duas fontes |
| `sc_sus_disque100_correlacoes.parquet` | público, região, transformação, defasagem; Pearson, Spearman, pares e situação |
| `sc_sus_disque100_sazonalidade.parquet` | público, região, fonte, mês do ano; índice, quartis e anos válidos |
| `sc_sus_disque100_retroteste.parquet` | público, método, região, origem, horizonte; mês-alvo, observado, previsto e erro |
| `sc_sus_disque100_erros.parquet` | público, método, região, janela; MAE, razão à ingênua e ganhos contra os controles |
| `sc_sus_disque100_metricas.json` | tipo de análise, bases, parâmetros, ICs dos ganhos, conferência da #31, conclusão em texto, versões e SHA-256 |

`--validar` refaz as séries, correlações e métricas a partir das saídas, confere os nove MAEs da #31 e os hashes
das entradas, do código e dos Parquets. Ele não consulta a rede: a data da coleta fica registrada em
`tabnet_dive.cobertura_mensal`.

## Limitações

- O SINAN conta fichas de saúde por residência e mês da notificação; o Disque 100, denúncias periciais por local
  da violação e mês de cadastro. As fontes não são somáveis e os casos não são vinculados.
- O SINAN considera todas as notificações dos públicos; o alvo do Disque 100 tem recorte pericial.
- A coleta é retrospectiva: os dados atuais podem trazer revisões que não existiam em cada origem. Os atrasos são
  cenários, não a latência real de publicação.
- A #31 já explorou o mesmo período; os intervalos são exploratórios, não um teste independente.
- A soma regional pode contar a mesma denúncia em mais de uma região.
- O SINAN de dezembro de 2024 e de 2025 veio incompleto da DIVE (230 e 216 notificações no total, contra 588 a 879
  nos dezembros de 2021 a 2023). Os dois anos seguem como completos na análise, então a queda de dezembro no índice
  sazonal e no experimento com o SINAN mensal é em parte falta de registro, não só férias. O painel avisa quando
  um mês fica abaixo da metade da mediana mensal do ano.
