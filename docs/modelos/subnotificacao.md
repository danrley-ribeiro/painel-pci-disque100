# Indício de subnotificação: SINAN x Disque 100 (#54)

Código em [`modelagem/subnotificacao/`](../../modelagem/subnotificacao/); visão geral das modelagens em
[`modelagem/README.md`](../../modelagem/README.md).

```bash
python -m modelagem.subnotificacao   # depois de python -m pipeline montar e da #32 (zonas); ~10 s
```

## Objetivo e tipo de modelo

Issue #54, aberta a partir do feedback da banca na #34 (itens 2 e 3).

1. Em que municípios as notificações de violência da Saúde (SINAN) e as denúncias do Disque 100 divergem tanto que
   uma das duas portas de entrada provavelmente está deixando casos de fora?
2. A distância até a Polícia Científica (PCI) e a telefonia explicam essa divergência? O efeito é diferente em
   crianças e em idosos? (O IRR do tempo de estrada da #34 deu 0,978 com p = 0,051 com os públicos juntos.)
3. Os municípios com indício coincidem com as zonas prioritárias da #32?

**Tipo de saída:** indicador por município calculado por Bayes empírico, mais regressões de associação. Não é
previsão e não estima quantos casos faltam.

## Bases utilizadas

| Base comum | Papel | Recorte |
| --- | --- | --- |
| `tabnet_dive.notificacoes` | **SINAN.** Notificações de violência, `tipo_violencia = 'total'`, município de **residência** | Crianças = criança (0 a 11) + adolescente (12 a 17); idosos = 60+ |
| `disque100.registros_sc` | **Disque 100.** Denúncias únicas com grão confiável, todas as violações, município **do fato** | `is_crianca`, `is_idoso` |
| `disque100.fato_denuncias` | Disque 100 pericial (recorte da #46), só na replicação do IRR | idem |
| `ibge.populacao_faixa_etaria` + `ibge.populacao_anual` | População de cada público por ano (Censo 2022 x estimativa do ano; 2023 = média de 2022 e 2024) | 0 a 14 + 3/5 de 15 a 19; 60+ |
| `osrm.matriz_tempo` | Minutos da sede até a PCI mais rápida (a mesma medida do IRR da #10/#34) | 30 unidades |
| `anatel_cobertura.cobertura_municipio` | Moradores com 4G/5G (%) | 2026-09 |
| `conexis_antenas.cobertura_municipio` | Antenas por 10 mil habitantes (sensibilidade da telefonia) | |
| `sc_zonas_prioritarias_municipios.parquet` | Zona e prioridade da #32 | |

Período: **2021 a 2025**, os anos completos nas duas fontes. 2026 fica de fora: o Disque 100 tem só o 1º semestre
e o SINAN ainda recebe notificações atrasadas. Antes de montar o painel, `dados.ler` confere que cada ano foi de
fato carregado: no SINAN, o recurso do ano, o total da conferência e a soma das notificações precisam bater; no
Disque 100, cada ano precisa ter registros. Só então a ausência de linha vira zero casos, porque um ano que não veio
na coleta criaria falsos indícios.

| Público | SINAN 2021–2025 | Disque 100 2021–2025 | Razão estadual (soma) |
| --- | ---: | ---: | ---: |
| Crianças e adolescentes | 41.764 | 41.209 | 1,01 |
| Pessoas idosas | 5.461 | 24.505 | 0,22 |

## Método: regra do indício

Para cada município e público, somando 2021 a 2025:

1. **Proporção** p = SINAN / (SINAN + Disque 100). Ela equivale à razão R = SINAN / Disque 100 = p / (1 − p) e não
   explode quando o Disque 100 tem zero.
2. **Suavização (Bayes empírico beta-binomial).** Prior Beta(α, β) estimado por máxima verossimilhança com os 295
   municípios, separado por público. Proporção suavizada = (SINAN + α) / (SINAN + Disque 100 + α + β). O município
   pequeno fica perto da referência e o grande fica perto do próprio dado.
   - Crianças: α = 2,30 e β = 2,98 (peso de cerca de 5 registros); razão de referência 0,77.
   - Idosos: α = 1,98 e β = 7,33 (peso de cerca de 9 registros); razão de referência 0,27.
3. **Referência** = média do prior, α / (α + β): a razão do município típico. Ela não é a soma do estado, que é
   dominada pelos municípios grandes.
4. **Indício**, com a Beta a posteriori de cada município:
   - **Saúde abaixo do esperado:** P(R < referência / 2 | dados) ≥ 0,90. A Saúde notifica menos da metade do
     esperado para o volume de denúncias.
   - **Disque 100 abaixo do esperado:** P(R > referência × 2 | dados) ≥ 0,90. Chegam menos da metade das denúncias
     esperadas para o volume de notificações.
   - **Registro baixo nos dois canais:** (SINAN + Disque 100) por habitante do público, suavizado por Poisson-gama;
     P(taxa < taxa típica / 2) ≥ 0,90. A razão sozinha não mostra quando os dois canais registram pouco.
   - `indicio_subnotificacao` é verdadeiro em qualquer um dos três casos.
5. **Intervalo:** credibilidade de 90% da proporção (quantis 5% e 95% da Beta a posteriori).

Por que existe o limite de tamanho (metade ou dobro)? Sem ele, nos municípios grandes qualquer desvio pequeno vira
"certeza": com 0,90 de probabilidade e sem o limite, 264 dos 295 municípios tinham indício em crianças.

### Resultado

| Público | Saúde abaixo | Disque 100 abaixo | Registro baixo nos dois | Total com indício |
| --- | ---: | ---: | ---: | ---: |
| Crianças e adolescentes | 31 | 34 | 20 | 84 |
| Pessoas idosas | 22 | 9 | 9 | 40 |

As colunas não somam o total: um município pode ter indício na razão e registro baixo nos dois canais ao mesmo
tempo (em crianças, 31 + 34 + 20 = 85 marcações em 84 municípios).

Os casos mais claros entre os municípios grandes:
- **Idosos, Saúde abaixo do esperado:** Blumenau (212 notificações para 1.929 denúncias), Lages (67 para 993),
  Concórdia, Camboriú e Rio Negrinho.
- **Crianças, Disque 100 abaixo do esperado:** Joinville, Itajaí, Criciúma e Gaspar, onde a Saúde notifica 2 a 4
  vezes o volume de denúncias.

## Método: tempo de estrada, telefonia e público

Modelos em painel município × ano (2021 a 2025), com efeito fixo de ano (o Disque 100 quadruplicou no período) e de
região intermediária, mais as covariáveis `minutos_10` (dezenas de minutos até a PCI), `cobertura_4g5g_10` (dezenas
de % de moradores com 4G/5G) e `log_densidade`.

- **proporcao_sinan:** binomial com (SINAN, Disque 100) como sucessos e fracassos. OR > 1 por 10 min = quanto mais
  longe, maior a parte da Saúde, ou seja, o Disque 100 perde espaço.
- **canal_sinan / canal_disque100:** binomial negativa de cada canal, com offset do log da população do público.
- **replicacao_irr:** a fórmula do IRR da #10/#34 adaptada por público. Na #10 a taxa DIVE soma crianças e
  idosos sem adolescentes e divide pela população-alvo de 2022 × 5; aqui ela é a do próprio público, com
  adolescentes, dividida pela soma da população do público nos anos.
- **Diferença entre públicos:** os dois públicos num só modelo, com todos os termos interagidos com o público. O
  p da interação é o teste de Wald de efeitos iguais. Na binomial negativa empilhada os dois públicos dividem
  o mesmo parâmetro de dispersão, então o teste não equivale exatamente a comparar os dois ajustes separados.
- **Erro padrão agrupado por município**, porque os cinco anos do mesmo município não são independentes. A
  replicação também traz o erro do modelo, o mesmo do número publicado.

### Efeito de 10 minutos a mais até a PCI (IC 95%, erro agrupado)

| Desfecho | Crianças | Idosos | Idosos ÷ crianças (p da interação) |
| --- | --- | --- | --- |
| Proporção SINAN (OR) | 1,040 (0,968 a 1,118; p 0,28) | **1,095 (1,018 a 1,176; p 0,014)** | 1,052 (0,969 a 1,142; p 0,22) |
| Proporção SINAN, telefonia pela Conexis (OR) | 1,053 (0,980 a 1,133; p 0,16) | **1,110 (1,037 a 1,188; p 0,003)** | 1,054 (0,973 a 1,141; p 0,20) |
| SINAN por habitante (IRR) | 0,999 (0,944 a 1,057; p 0,98) | 1,005 (0,957 a 1,057; p 0,83) | 1,004 (p 0,90) |
| Disque 100 por habitante (IRR) | 0,987 (0,939 a 1,038; p 0,62) | **0,962 (0,930 a 0,995; p 0,024)** | 0,974 (0,924 a 1,027; p 0,33) |
| Replicação do IRR pericial, erro do modelo | 0,977 (0,950 a 1,004; p 0,094) | **0,967 (0,943 a 0,993; p 0,012)** | 0,990 (p 0,60) |
| Replicação do IRR pericial, erro agrupado | 0,977 (0,935 a 1,020; p 0,29) | **0,967 (0,936 a 0,9996; p 0,047)** | 0,990 (p 0,65) |

A cobertura 4G/5G não tem efeito significativo em nenhum desfecho (OR por 10 pontos percentuais: 0,86 em crianças e
0,86 em idosos, p > 0,1). A antena por habitante (Conexis) também não. O tempo e a cobertura têm correlação de
Spearman de −0,48 e VIF abaixo de 2,4: entram juntos sem problema.

### Leitura

- **Idosos:** cada 10 min a mais até a PCI vem com cerca de 4% menos denúncias no Disque 100 por idoso. As
  notificações da Saúde não caem com a distância, então a parte da Saúde sobe. É esta porta que separa o efeito
  que, com os públicos juntos, ficou em p = 0,051: ele vem dos idosos e do Disque 100.
- **Crianças:** nenhum desfecho varia com a distância.
- **Diferença formal entre os públicos:** não se sustenta (p da interação de 0,20 a 0,65). Os idosos têm efeito
  significativo e as crianças não, mas os intervalos se sobrepõem. A afirmação defensável é "o efeito aparece nos
  idosos", não "o efeito é maior nos idosos".
- **Telefonia:** não explica a divergência depois de controlar distância, densidade, região e ano.

## Cruzamento com as zonas prioritárias (#32)

Teste exato de Fisher, zona de prioridade Alta contra as demais:

| Público | Alta com indício | Outras com indício | OR | p |
| --- | --- | --- | ---: | ---: |
| Crianças | 13 de 48 | 71 de 247 | 0,92 | 0,86 |
| Idosos | 8 de 48 | 32 de 247 | 1,34 | 0,49 |

O indício **não se concentra** nas zonas Alta. Ele é outra camada de informação, não a mesma demanda vista de outro
jeito. Na zona de Lages, a de prioridade Alta, a Saúde notifica abaixo do esperado em vários municípios nos dois
públicos (Bocaina do Sul, Bom Retiro e Alfredo Wagner; em idosos, também Lages e Ponte Alta). Uma Unidade Móvel
nessa zona deve contar com a rede de saúde local como porta de entrada mais fraca.

## Contrato de saída — versão 1

Arquivos em `data/processed`:

| Arquivo | Conteúdo |
| --- | --- |
| `sc_subnotificacao_municipios.parquet` | Uma linha por município e público: contagens, razão bruta e suavizada, IC 90%, probabilidades, indício, taxas, tempo, telefonia, zona e prioridade |
| `sc_subnotificacao_anual.parquet` | Painel município × ano × público (SINAN, Disque 100 total e pericial, população) |
| `sc_subnotificacao_efeitos.parquet` | Uma linha por análise, público, termo e tipo de erro: OR/IRR, IC 95%, p, n e fórmula |
| `sc_subnotificacao_cruzamento_zonas.parquet` | Municípios por público, prioridade da zona, sentido do indício (`indicio`), registro baixo nos dois canais e classificação final (`indicio_subnotificacao`); os municípios marcados só pelo registro baixo aparecem com `indicio = 'sem indício'` e `registro_baixo_dois_canais = True` |
| `sc_subnotificacao_metricas.json` | Regra, parâmetros do prior, totais, resultados principais, colinearidade, Fisher, hashes das entradas e saídas |

As duas entradas do registro de modelos (`indicio_subnotificacao` e `subnotificacao_distancia_publico`) leem
este JSON.

## Limitações

- Nenhum dos dois canais é o total de casos: os dois são piso da violência. O indício mostra onde os canais
  divergem, não quantos casos faltam.
- O SINAN registra o município de residência; o Disque 100, o município do fato. Em municípios pequenos vizinhos de
  um polo, parte da divergência pode ser só deslocamento.
- O SINAN conta notificações de qualquer violência atendida na Saúde; o Disque 100, denúncias. Uma denúncia com
  vítimas dos dois públicos conta nos dois.
- Os coeficientes são associação entre municípios, não efeito causal.
- O SINAN de dezembro de 2024 e de 2025 veio incompleto da DIVE (ver [`sus_disque100.md`](sus_disque100.md)) e o
  indício soma os anos inteiros. Conferência de sensibilidade, fora das saídas publicadas: refazendo a regra sem
  dezembro em todos os anos e nas duas fontes (`tabnet_dive.notificacoes_mensais` e o mês de cadastro do Disque
  100), a classificação fica igual em 280 dos 295 municípios para crianças e em 289 para idosos, e nenhum
  município troca de sentido; só casos na fronteira da regra entram ou saem (84 para 83 municípios com indício em
  crianças, 40 para 34 em idosos).
- A SSP/SC não publica ocorrências por município e idade da vítima, então não entrou como terceiro canal (ver
  abaixo).

## Fontes buscadas e não usadas: SSP/SC

A SSP/SC seria um terceiro canal ao lado do SINAN e do Disque 100, mas nenhuma base aberta traz ocorrências por
município **e** por idade da vítima (0 a 17; 60 ou mais). Busca feita em 20/11/2026 por Iago e Olavo; por isso a
fonte não entrou no pipeline.

| Onde | Endereço | O que tem | Serve? |
| --- | --- | --- | --- |
| SSP/SC, "Segurança em Números" | https://ssp.sc.gov.br/segurancaemnumeros/ | Boletim Mensal de Indicadores (PDF, 2023 a 2026) e Indicadores de Violência Doméstica (PDF em 2023 e 2024; XLSX por semestre em 2025 e 2026) | Não (ver abaixo) |
| Boletim Mensal de Indicadores | ex.: https://ssp.sc.gov.br/wp-content/uploads/2025/12/11-novembro.pdf | PDF com gráficos e tabelas de indicadores gerais (homicídios, comparação com a média de 4 anos). Sem idade da vítima | Não |
| Violência doméstica, 1º sem. 2025 | https://ssp.sc.gov.br/wp-content/uploads/2025/07/VIOLENCIA-DOMESTICA-SC-1o-SEMESTRE.xlsx | **Planilha por município (295) × mês × fato comunicado**: ameaça, lesão corporal leve, injúria, vias de fato, difamação, calúnia, estupro, lesão grave/gravíssima, injúria real. Violência doméstica (Lei Maria da Penha), **sem idade da vítima**; não tem estupro de vulnerável nem maus-tratos | Não: público errado e sem idade |
| Violência doméstica, 1º sem. 2026 | https://ssp.sc.gov.br/wp-content/uploads/2026/10/VIOLENCIA-DOMESTICA-SC-1°-SEMESTRE.xlsx | Mesmo formato | Não |
| Procedimentos instaurados/remetidos (PC) | https://ssp.sc.gov.br/wp-content/uploads/2025/07/Instaurados-1o-Semestre-2025.xlsx | Total estadual por tipo de procedimento e fato (inclui estupro de vulnerável). **Sem município e sem idade** | Não |
| SSP/SC, Transparência | https://ssp.sc.gov.br/transparencia/ | Só dados financeiros (FESP) e relatório da Ouvidoria | Não |
| Portal de dados abertos de SC (CKAN) | https://dados.sc.gov.br/api/3/action/package_search?q=seguranca | A API não respondeu (conexão interrompida, duas tentativas). A equipe também tentou à mão em https://dados.sc.gov.br/dataset?q=seguran%C3%A7a, sem sucesso | Não encontrado |
| MJSP, Sinesp (dados abertos) | https://www.gov.br/mj/pt-br/acesso-a-informacao/dados-abertos/ocorrencias-criminais-sinesp | A página descreve a base publicada por **UF**; o detalhe por município aparece só no SinespJC Web. Não menciona idade da vítima. O conjunto em https://dados.mj.gov.br/dataset/sistema-nacional-de-estatisticas-de-seguranca-publica não foi aberto | Não, pelo que a página descreve |
| Anuário Brasileiro de Segurança Pública (FBSP) | — | Taxas de estupro por município (citadas na imprensa), sem corte por idade e sem série de idosos | Não |

**Próximo passo: pedido pela Lei de Acesso à Informação.** Os boletins de ocorrência do sistema da SSP/SC (SISP) registram a vítima, e a GEAC/DINE/SSP/SC já fornece
recortes sob pedido (por exemplo, ao Observatório da Violência contra a Mulher da ALESC). O caminho é o pedido de acesso à informação, que exige o login
pessoal de um dos responsáveis no e-SIC de SC. Texto sugerido:

> Com base na Lei nº 12.527/2011, solicito à Secretaria de Estado da Segurança Pública de Santa Catarina
> (Gerência de Estatística e Análise Criminal), em formato aberto (CSV ou XLSX), o número de boletins de ocorrência
> registrados de 2021 a 2025, por **município do fato**, **ano** e **faixa etária da vítima** (0 a 11, 12 a 17,
> 18 a 59 e 60 anos ou mais), para os fatos: estupro de vulnerável (art. 217-A do CP), estupro (art. 213),
> maus-tratos (art. 136), lesão corporal (art. 129), abandono de incapaz (art. 133) e os crimes do Estatuto da Pessoa
> Idosa (Lei nº 10.741/2003, arts. 96 a 108). Os dados serão usados em trabalho acadêmico da UFSC, sem identificação
> de pessoas.

Se a resposta vier, a fonte entra como `pipeline/fontes/ssp_sc/` com `config/fontes/ssp_sc.toml`, seguindo o
[padrão de ingestão](../pipeline/padrao_ingestao.md), e o pacote de subnotificação ganha o terceiro canal.
