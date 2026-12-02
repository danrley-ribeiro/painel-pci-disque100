# Avaliação: modelos, conferência dos totais e limitações (CRISP 5, #34)

O registro único (`data/processed/sc_registro_modelos.json`, gerado por `python -m modelagem.analises_complementares`)
reúne **21 modelos e métodos**: 6 sustentam a decisão,
12 ficaram pouco conclusivos, 2 foram descartados e
1 é referência. A página "Modelos e validação" do painel mostra a mesma tabela, com filtro por selo.
Os números vêm dos JSONs publicados por cada modelo. Para regenerar esta tabela, rode de novo o pacote.

## Métricas dos modelos

| Página | Modelo | Proposto em | Validação | Resultado | Selo |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Vítimas e perfil | Regras de associação (Apriori) | #18 | Suporte, confiança e lift; duas regras conferidas por contagem direta | 726 regras; lift máx. 3,37 | pouco conclusivo |
| Vítimas e perfil | Qui-quadrado com Holm e V de Cramér (crianças x idosos) | #52 | Correção de Holm nos 16 testes; categorias raras agregadas para valor esperado mínimo de 5 | 8 de 8 hipóteses; maior V de Cramér 0,878 (relação vítima-suspeito) | sustenta a decisão |
| Vítimas e perfil | XGBoost multiclasse do grupo vulnerável | N2 (#18) | Treino até 2024, teste em 2025 | F1 crianças 0,88, idosos 0,85; F1 macro 0,37 | sustenta a decisão |
| Acesso à perícia | Efeito do tempo de estrada na demanda registrada | #18 (Poisson / binomial negativa) | IC 95% e teste de Wald | IRR 0,978 (IC95% 0,957 a 1,0001; p 0,051) | pouco conclusivo |
| Acesso à perícia | Razão SINAN / Disque 100 com Bayes empírico (beta-binomial) | #54 (banca na #34, item 2) | Probabilidade a posteriori >= 0,90 de a razão ficar abaixo da metade ou acima do dobro da do município típico | indício em 84 municípios (crianças) e 40 (idosos) | pouco conclusivo |
| Acesso à perícia | Tempo de estrada e telefonia na razão SINAN / Disque 100, por público | #54 (banca na #34, item 3) | IC 95% com erro agrupado por município; Wald da interação público x tempo | OR idosos 1,095 (IC95% 1,018 a 1,176); crianças 1,040 (0,968 a 1,118); interação p 0,22 | pouco conclusivo |
| Acesso à perícia | Moran global e LISA | #18 (análise espacial) | Permutação (999×), contiguidade rainha da malha do IBGE | I 0,059 (p 0,053) | pouco conclusivo |
| Previsibilidade | XGBoost global | #31 | Retroteste em 25 origens móveis, horizonte de 6 meses, 7 regiões; fases A (crescimento), B e C | razão 0,854 | pouco conclusivo |
| Previsibilidade | SARIMA (1,1,1)(0,1,1)12 | #18 (séries temporais) | Retroteste em 25 origens móveis, horizonte de 6 meses, 7 regiões; fases A (crescimento), B e C | razão 1,118 | pouco conclusivo |
| Previsibilidade | ETS amortecido (Holt-Winters) | #18 (séries temporais) | Retroteste em 25 origens móveis, horizonte de 6 meses, 7 regiões; fases A (crescimento), B e C | razão 0,845 | pouco conclusivo |
| Previsibilidade | Theta | #18 (séries temporais) | Retroteste em 25 origens móveis, horizonte de 6 meses, 7 regiões; fases A (crescimento), B e C | razão 0,747 | pouco conclusivo |
| Previsibilidade | Prophet | N2 (#18) | Benchmark da #31 (mesmo retroteste) | razão 0,833 | pouco conclusivo |
| Previsibilidade | SINAN mensal na previsão da #31 (ablação pareada) | #53 | Retroteste pareado da #31 (mesmas origens, pesos e parâmetros); IC 95% do ganho por bootstrap em blocos de 6 origens | MAE 28,435 contra 28,322 (total); IC95% do ganho inclui zero nos três públicos | descartado |
| Previsibilidade | Ingênua sazonal | #31 | Mesmo retroteste | MAE 43,5 | referência |
| Previsibilidade | Conjunto da #31 (nível por dia útil + XGBoost) | #31 | Retroteste em 25 origens móveis, horizonte de 6 meses, 7 regiões; fases A (crescimento), B e C | razão 0,648 | sustenta a decisão |
| Previsibilidade | Nível por dia útil (180 dias) | #31 | Retroteste em 25 origens móveis, horizonte de 6 meses, 7 regiões; fases A (crescimento), B e C | razão 0,710 | sustenta a decisão |
| Zonas prioritárias | DBSCAN ponderado e HDBSCAN | N2 (#18) | Grade de parâmetros comparada ao K-Means com o mesmo número de grupos | — | pouco conclusivo |
| Zonas prioritárias | K-Means espacial ponderado pela taxa | #18 (agrupamento) | Silhouette; ARI entre os anos de 2021 a 2025 e em 200 reamostragens | silhouette 0,47; ARI mín. 0,92 | sustenta a decisão |
| Cenários | p-mediana (tempo médio) | #18 | Comparação com o objetivo de excesso | — | descartado |
| Cenários | Binomial negativa com Bayes empírico | #18 (Poisson / binomial negativa) | treino 2021 a 2024, teste 2025; total estadual de 2025 dado, avalia-se a distribuição entre os 295 municípios | MAE 14,02 vs 14,04 | pouco conclusivo |
| Cenários | Otimização de localização (excesso acima do limiar) | #18 (p-mediana / cobertura) | Ótimo conferido por busca exaustiva; estabilidade dos locais entre anos | 2 Unidades Móveis recomendadas (ver cenários) | sustenta a decisão |

Métodos de cada um: [previsão](modelos/previsao_pericial.md), [grupo vulnerável](modelagem_grupo_vulneravel.md),
[zonas](modelos/zonas_prioritarias.md), [cenários](modelos/cenarios_cobertura.md),
[crianças x idosos](modelos/comparacao_publicos.md), [SINAN x Disque 100 no tempo](modelos/sus_disque100.md),
[subnotificação](modelos/subnotificacao.md) e [análises complementares](modelos/analises_complementares.md).

## Anotações de auditoria (pouco conclusivos e descartados)

- **Regras de associação (Apriori)** (pouco conclusivo): Descreve perfis (quem agride, onde), mas as regras repetem o que o próprio registro já define (ex.: idoso e filho como suspeito) e não mudam onde nem quando alocar.
- **Efeito do tempo de estrada na demanda registrada** (pouco conclusivo): Cerca de 2,2% a menos por 10 min, mas o IC 95% vai de 0,957 a 1,0001 (p = 0,051): indício de demanda reprimida pela distância, no limite da significância.
- **Moran global e LISA** (pouco conclusivo): I = 0,059 (p = 0,053); 4 municípios Alto-Alto a 5%, 0 depois da correção para múltiplos testes. Em pessoas idosas a concentração é mais clara (I = 0,133, p = 0,002), mas também sem bolsão que resista à correção; em crianças, I = 0,003.
- **Razão SINAN / Disque 100 com Bayes empírico (beta-binomial)** (pouco conclusivo): Crianças: 84 municípios com indício; idosos: 40. Os dois canais são piso e contam coisas diferentes (residência x local do fato; notificação x denúncia): o indício aponta onde olhar, não quantos casos faltam. Não há validação contra casos reais. Sem associação com as zonas de prioridade Alta (Fisher p = 0,86 em crianças e 0,49 em idosos).
- **Tempo de estrada e telefonia na razão SINAN / Disque 100, por público** (pouco conclusivo): Idosos: denúncias no Disque 100: cada 10 min a mais até a PCI vem com 3,8% menos (IRR 0,962, IC 0,930 a 0,995); notificações da Saúde não variam de forma significativa (IRR 1,005, IC 0,957 a 1,057); proporção SINAN: cada 10 min a mais até a PCI vem com 9,5% mais (OR 1,095, IC 1,018 a 1,176). Em crianças nenhum dos três efeitos é significativo (OR da proporção 1,040, IC 0,968 a 1,118). A diferença entre os públicos não se sustenta (p da interação 0,22).
- **XGBoost global** (pouco conclusivo): Sozinho fica atrás do nível por dia útil; só ajuda dentro do conjunto.
- **SARIMA (1,1,1)(0,1,1)12** (pouco conclusivo): Não vence a ingênua em todas as fases (razão por fase: A 0,70, B 1,69, C 1,22). Ordem fixa (1,1,1)(0,1,1)12 sobre log(1 + y); o histórico curto (36 a 54 meses) não comporta busca de ordem.
- **ETS amortecido (Holt-Winters)** (pouco conclusivo): Não vence a ingênua em todas as fases (razão por fase: A 0,60, B 1,12, C 0,98). Holt-Winters com tendência amortecida e sazonalidade multiplicativa.
- **Theta** (pouco conclusivo): Não vence a ingênua em todas as fases (razão por fase: A 0,53, B 0,82, C 1,07). Theta clássico com dessazonalização multiplicativa.
- **Prophet** (pouco conclusivo): Não vence a ingênua na fase estável (C); extrapolava o crescimento de 2021–2023. Número publicado em docs/modelos/previsao_pericial.md; a biblioteca saiu do projeto e não é reexecutada aqui.
- **DBSCAN ponderado e HDBSCAN** (pouco conclusivo): Com o mesmo número de grupos, nenhuma configuração supera o K-Means; muitos municípios viram ruído. Detalhe em sc_zonas_prioritarias_comparacao_metodos.parquet.
- **SINAN mensal na previsão da #31 (ablação pareada)** (descartado): Ganho de MAE do SINAN mensal sobre o anual harmonizado: crianças 0,111 (IC -0,095 a 0,328); idosos -0,022 (IC -0,143 a 0,098); total -0,114 (IC -0,697 a 0,417). Nenhum intervalo fica acima de zero: a variável ficou fora da previsão publicada, que mantém o SINAN anual.
- **p-mediana (tempo médio)** (descartado): Minimizar os minutos-caso acima do limiar (vazio pericial); o tempo médio por caso só desempata. A p-mediana (tempo médio) foi descartada: põe os núcleos no litoral denso
- **Binomial negativa com Bayes empírico** (pouco conclusivo): Empata com a participação histórica (MAE 14,02 contra 14,04); só com as variáveis erra mais (17,72). Serve para distribuir a projeção, não para prever melhor.

## Os totais conferem?

O pipeline reproduz a partir dos arquivos oficiais a contagem da N2 (`sc_conciliacao_disque100.json`):

| Etapa | Pipeline | Contagem da N2 | Diferença |
| :--- | ---: | ---: | ---: |
| Denúncias de SC desde 2021 | 91.784 | 91.784 | 0 |
| Com município identificado | 91.490 | 91.489 | 1 |
| Com indício pericial | 81.638 | 81.637 | 1 |
| Com grupo vulnerável identificado | 76.785 | 76.784 | 1 |
| De crianças. adolescentes ou idosos | 68.485 | 68.484 | 1 |

Os balanços do MDHC disponíveis no projeto (`data/raw/balancos-gerais`) vão até 2019. Por isso, para 2021 em diante,
a conferência é contra a contagem anterior e contra o total de cada arquivo semestral. Para 2011 a 2019, fora do
período do painel, a leitura dos microdados é comparada ao balanço oficial no relatório de auditoria
(`sc_relatorio_auditoria_dados.json`, `validacao_externa_mdhc`).

## Limitações

- **Subnotificação.** Crianças e idosos dependem de terceiros para denunciar; o registro é um piso da violência. O
  trabalho não estima o que não chega: usa o que chega para planejar o atendimento.
- **Mudanças no registro do Disque 100.** O volume cresceu cerca de 3,6 vezes de 2021 a 2025. Parte disso pode vir
  de divulgação e de mudanças na forma de registro, que a base não separa do aumento real. A previsão acompanha o
  patamar recente, mas não antecipa uma mudança de regra.
- **Granularidade municipal.** O município é o da denúncia, não necessariamente o da ocorrência. Dentro de um
  município grande, o tempo até a perícia varia.
- **Denúncia não é exame.** A base mede demanda notificada, não laudos realizados.
- **Classificação penal por palavras-chave.** Indica onde há indício a apurar; não é decisão jurídica e sua precisão
  não foi medida.
- **2023/1 sem a coluna de grupo vulnerável.** É compensado pela classificação da #33, com valores estimados.
- **Custos dos cenários são ordem de grandeza.** Montados com a prestação de contas 2022 da Polícia Civil de SC
  (<https://pc.sc.gov.br/?page_id=7341>) e com equipes hipotéticas; detalhe em
  [`modelos/cenarios_cobertura.md`](modelos/cenarios_cobertura.md#referências-dos-custos). O painel deixa editar.
- **Desenho da previsão escolhido olhando 2025 e 2026.** A confirmação independente exige os meses depois de 06/2026.
