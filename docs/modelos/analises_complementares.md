# Análises complementares: modelos propostos pela equipe e registro dos modelos (#34)

`python -m modelagem.analises_complementares`, depois da #31, #32, #33, #10, #52, #53 e #54.

Na N2 (#18) a equipe propôs Poisson/binomial negativa, K-Means, Moran/LISA, SARIMA, p-mediana e Apriori, e depois
Prophet, DBSCAN/HDBSCAN e XGBoost. Parte já estava no código (#31, #32, #33, #10). Este pacote:

- testa os que faltavam (SARIMA, ETS, Theta, Moran/LISA, Apriori) no mesmo desenho de avaliação do projeto;
- mede a **imprevisibilidade** da demanda;
- monta o **registro único dos modelos** (`sc_registro_modelos.json`), com a métrica e um selo para cada modelo;
- marca os pouco conclusivos com uma **anotação de auditoria**.

O resultado entra como veio: o que é fraco aparece como fraco.

## Selos

| Selo | Quando |
| :--- | :--- |
| sustenta a decisão | vence a referência na validação e o resultado entra numa recomendação do painel |
| pouco conclusivo | foi usado ou testado, mas a validação não separa o resultado do acaso ou da referência |
| descartado | testado e trocado por outro, com o motivo registrado |
| referência | base de comparação (não é modelo de decisão) |

## Séries temporais propostas (SARIMA, ETS, Theta, Prophet)

**Tipo de modelo de saída:** regressão de série temporal (contagem mensal esperada por região).

**Desenho:** o mesmo retroteste da #31:
- 25 origens móveis (12/2023 a 12/2025), horizonte de 6 meses, 7 regiões intermediárias;
- ingênua = mesmo mês do ano anterior;
- três fases: A (crescimento), B (transição) e C (estável).

O conjunto, o nível por dia útil e o XGBoost são recalculados com o código da #31. O pacote **para com erro** se o MAE
do conjunto não bater com o publicado pela #31 (tolerância de 1e-6), e bateu nos três públicos.

| Método | Implementação |
| :--- | :--- |
| SARIMA | `statsmodels` SARIMAX (1,1,1)(0,1,1)12 sobre log(1 + y). Ordem fixa: o histórico de 36 a 54 meses por origem não comporta busca de ordem |
| ETS amortecido | Holt-Winters com tendência aditiva amortecida e sazonalidade multiplicativa |
| Theta | Theta clássico com dessazonalização multiplicativa (período 12) |
| Prophet | Não reexecutado (a biblioteca saiu do projeto). Usa o número publicado no benchmark da #31: razão 0,833 no alvo principal, sem vencer a ingênua na fase C |

**Bases:**
- `disque100.fato_denuncias`: série mensal e diária por público;
- `disque100.registros_sc`: sinais do XGBoost;
- `tabnet_dive.notificacoes`: DIVE do grupo etário.

**Razão do MAE ao da ingênua** (menor é melhor):

| Método | Crianças, adolescentes e idosos (A / B / C) | Crianças e adolescentes | Pessoas idosas | Selo |
| :--- | ---: | ---: | ---: | :--- |
| Conjunto da #31 | 0,648 (0,41 / 0,87 / 0,82) | 0,647 | 0,756 | sustenta |
| Nível por dia útil | 0,710 (0,58 / 0,82 / 0,82) | 0,713 | 0,743 | sustenta |
| Theta | 0,747 (0,53 / 0,82 / 1,07) | 0,726 | 0,780 | pouco conclusivo |
| ETS amortecido | 0,845 (0,60 / 1,12 / 0,98) | 0,843 | 0,955 | pouco conclusivo |
| XGBoost sozinho | 0,854 (0,59 / 1,20 / 0,93) | 0,768 | 0,876 | pouco conclusivo |
| SARIMA | 1,118 (0,70 / 1,69 / 1,22) | 1,052 | 1,843 | pouco conclusivo |
| Prophet (publicado) | 0,833 | n/d | n/d | pouco conclusivo |

**Leitura:**
- Só os métodos de nível recente vencem a ingênua nas três fases.
- SARIMA, ETS, Theta e Prophet acertam o crescimento (fase A) mas perdem na transição ou na estabilidade: extrapolam
  uma tendência que parou.
- O SARIMA é o pior nas pessoas idosas, a série mais curta e ruidosa.

## Imprevisibilidade

`sc_complementares_imprevisibilidade.parquet`, por público e região (e o estado como soma das regiões):

- **razao_patamar:** média mensal do último ano completo / do primeiro (2025 / 2021);
- **cv_12m:** desvio-padrão / média dos últimos 12 meses;
- **variacao_mensal_mediana:** mediana de |y_t − y_t−1| / y_t−1 nos últimos 24 meses;
- **erro relativo** da ingênua e do conjunto no retroteste (MAE / média observada) e a redução do erro;
- meses de 2025 fora do intervalo de 80% da #31 e a largura relativa do intervalo da previsão futura.

No estado, o intervalo é a soma dos limites regionais: é uma aproximação, não um intervalo de 80% da soma.

| Santa Catarina | Patamar 2025/2021 | Oscilação 12 m | Erro pela ingênua | Erro do modelo | Redução |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Crianças, adolescentes e idosos | 3,7× | 10% | 15% | 7% | 51% |
| Crianças e adolescentes | 4,2× | 9% | 15% | 7% | 56% |
| Pessoas idosas | 3,0× | 14% | 17% | 12% | 26% |

## Moran global e LISA

**Tipo:** estatística de autocorrelação espacial (global e local).

- **Variável:** taxa de denúncias periciais por 100 mil do público por ano, 2021 a 2025, suavizada por Bayes empírico
  (a mesma função da #32). A base é `sc_zonas_prioritarias_municipios.parquet`.
- **Vizinhança:** contiguidade rainha da malha do IBGE (`sc_malha_municipios.geojson`), com pesos padronizados por
  linha. Nenhum município fica sem vizinho.
- **Inferência:** 999 permutações com semente fixa. No LISA, a permutação é condicional e o pseudo-p é dobrado (como
  no `esda`). A correção para múltiplos testes é Benjamini-Hochberg.

| Público | I | p | LISA a 5% (Alto-Alto) | Após FDR (Alto-Alto) | Selo |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Crianças, adolescentes e idosos | 0,059 | 0,053 | 39 (4) | 6 (0) | pouco conclusivo |
| Crianças e adolescentes | 0,003 | 0,350 | 40 (3) | 0 (0) | pouco conclusivo |
| Pessoas idosas | 0,133 | 0,002 | 49 (9) | 0 (0) | pouco conclusivo |

**Leitura:**
- A taxa quase não forma bolsões vizinhos.
- Em pessoas idosas a concentração global é significativa, mas nenhum bolsão Alto-Alto resiste à correção.
- A demanda alta está espalhada, o que favorece uma resposta que se desloca (Unidade Móvel) em vez de um posto a mais
  num ponto só.

## Apriori

**Tipo:** regras de associação (descritivo).

**Transações:** uma por denúncia pericial (68.485). Os itens são:
- o público (criança ou adolescente, pessoa idosa);
- a relação com o suspeito, o local e o gênero da vítima;
- as violações relatadas;
- se a denúncia é emergencial.

A categoria penal ficou de fora porque é derivada da própria violação e gerava regras tautológicas.

**Bases:** `disque100.fato_denuncias` (público) e `disque100.registros_sc` (os demais campos).

**Parâmetros:** suporte mínimo de 3%, confiança mínima de 50%, lift mínimo de 1,2, até 3 itens. As duas regras de
maior lift são conferidas por contagem direta nas transações.

**Resultado:** 726 regras, com lift máximo de 3,37. Exemplo: pessoa idosa + abandono → suspeito é filho(a), em 79% dos
casos, 3,4 vezes o esperado.

**Selo: pouco conclusivo.** As regras descrevem o perfil (violência doméstica, filho como suspeito contra o idoso),
mas repetem o que o registro já define e não mudam onde nem quando alocar.

## Registro dos modelos

`sc_registro_modelos.json` reúne 21 modelos e métodos. Cada um tem:
- a proposta de origem e a página do painel;
- a pergunta que responde, o tipo de modelo de saída e a validação;
- a métrica e a referência;
- o resultado, o selo, a anotação de auditoria e o arquivo de origem do número.

Os números vêm dos JSONs que cada pacote publica: nada é digitado. A tabela consolidada está em
[`docs/avaliacao.md`](../avaliacao.md).

## Contrato (versão 1)

| Arquivo | Conteúdo |
| :--- | :--- |
| `sc_complementares_retroteste_series.parquet` | método × público × região × origem × horizonte: observado e previsto |
| `sc_complementares_imprevisibilidade.parquet` | indicadores de imprevisibilidade por público e região |
| `sc_complementares_lisa.parquet` | LISA por público e município: taxa, I local, p, classe, FDR |
| `sc_complementares_regras.parquet` e `sc_complementares_itens.parquet` | regras e itens frequentes do Apriori |
| `sc_complementares_metricas.json` | métricas, parâmetros, bases, hashes SHA-256 e versões |
| `sc_registro_modelos.json` | registro único dos modelos, lido pelo painel |
