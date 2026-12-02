# Previsão mensal de demanda pericial (#31)

Código em [`modelagem/demanda_pericial/`](../../modelagem/demanda_pericial/); visão geral das
duas modelagens em [`modelagem/README.md`](../../modelagem/README.md).

## Dados e método

- **Base principal: Disque 100.** `disque100.fato_denuncias` da base comum
  `data/database/grupo3.duckdb` (recorte da #46: crianças, adolescentes e idosos,
  integridade física/tortura e crimes sexuais, desde 2021, com município e grupo
  identificados) fornece o alvo mensal e o diário. `disque100.registros_sc`, o universo
  de SC sem o recorte pericial, fornece sinais auxiliares. Não modela laudos nem exames
  realizados.
- **Alvos.** (1) *Principal:* crianças, adolescentes e idosos juntos. (2) *Foco:* só
  crianças e adolescentes (`is_crianca`), em arquivos com sufixo `_criancas`. (3) *Idosos:* só
  pessoas idosas (`is_idoso`), em arquivos com sufixo `_idosos`, com a DIVE do grupo idoso (contrato 5,
  para o seletor de público do painel). Os três usam o mesmo modelo. Três denúncias têm crianças e idosos ao mesmo tempo e entram nos dois grupos.
- **Unidade:** denúncias únicas (`id_denuncia` confiável) por mês de `data_cadastro`
  e região intermediária do IBGE. Não contar linhas de violação. Três denúncias aparecem em
  duas regiões no mesmo mês e contam uma vez em cada; a soma regional supera o total estadual
  em três e não deve ser apresentada como total estadual deduplicado.
- **Tipo de modelo de saída:** **regressão de série temporal**, com contagem esperada
  contínua de denúncias por mês. A marcação de pico é uma regra derivada da previsão e de um
  limiar; não é um classificador treinado.
- **Modelo: conjunto de dois previsores com pesos iguais (0,5 e 0,5, sem otimização).**
  1. *Nível por dia útil.* Taxa de denúncias por dia útil (segunda a sexta) nos últimos 180
     dias de cada região, multiplicada pelos dias úteis do mês previsto e por um índice sazonal
     anual do estado (razão à média móvel centrada 2x12, sem tendência). Feriados não são
     descontados.
  2. *XGBoost global.* Uma única estimação para as sete regiões; o alvo é o logaritmo da razão
     entre a demanda futura e a média dos 12 meses anteriores. Treina só com meses já observados na
     origem. Variáveis: histórico da série (médias de 3, 6 e 12 meses, crescimento sobre o ano
     anterior, mesmo mês do ano anterior na região e no estado, mês do ano e horizonte), **sinais do
     Disque 100** (crescimento anual e tendência de 3 meses das denúncias de SC totais, com indício
     penal, de crianças em qualquer categoria e sexuais; proporção do recorte pericial entre as
     denúncias de crianças e das crianças entre todas) e **TabNet/DIVE** (crescimento anual e nível
     relativo das notificações do grupo, sempre do ano anterior ou anterior a ele).
- **Horizonte e origens.** Previsões de 1 a 6 meses a partir de uma origem, que é o último mês
  observado. A avaliação de 2025 usa duas origens semestrais, como as publicações do Disque 100:
  janeiro a junho saem de 12/2024 e julho a dezembro de 06/2025. A previsão futura sai de 06/2026
  (julho a dezembro de 2026).
- **Por que não o Prophet.** A demanda mudou de patamar em 2022–2024 (de cerca de 400 para 1.400
  denúncias por mês em uma região grande) e estabilizou desde então. O Prophet extrapolava o
  crescimento de 2021–2023 e errava mais que a ingênua em 2025. Ele foi testado, junto com ETS e Theta,
  e descartado (seção "Como o método foi escolhido"). A dependência foi removida do projeto.
- **Métrica:** MAE em denúncias/mês, por região, e média simples dos MAEs regionais. Baseline: a
  previsão ingênua, o observado do mesmo mês do ano anterior.
- **Intervalo de 80%:** previsão x (1 ± q), com q o quantil 80% do erro relativo absoluto do conjunto
  já realizado na origem (somente previsões com horizonte inteiramente observado).
- **Pico:** previsão estritamente acima do P75 (interpolação linear) dos **12 últimos meses
  observados** da região antes da origem (limiar móvel). O limiar fixo em 2021–2024 usado antes
  marcava todos os 42 meses futuros como pico, porque a demanda mais que triplicou desde então.
- **Calendário indicativo:** envio no mês anterior ao pico. Não aloca veículos, capacidade, rotas
  ou equipes. Inclui indicadores regionais de estrada/telefonia como contexto operacional, sem
  alterar os meses de pico ou criar pontuação de prioridade.

### Bases utilizadas

| Base comum | Papel | Referência |
| --- | --- | --- |
| `disque100.fato_denuncias` (#41/#46) | **Alvo** mensal e diário; baseline | 2021 a 06/2026 |
| `disque100.registros_sc` (#41/#46) | **Variáveis** do XGBoost (sinais do universo de SC) e cobertura | 2021 a 06/2026 |
| `tabnet_dive.notificacoes` | **Variáveis** do XGBoost: crescimento e nível relativo regionais | Crianças e adolescentes (alvo foco) ou crianças e idosos (alvo principal); `tipo_violencia='total'` |
| `geo.dim_municipios` (#44) | Chaves municipais e sete regiões intermediárias | 295 municípios |
| `ibge.populacao_anual` e `ibge.censo_2022` | Testadas como variável (descartadas); denominadores do contexto anual e ponderação | Ano de referência explícito |
| `osrm.tempo_pci` (#29) | Contexto do calendário (não entra no modelo) | Retrato da base atual, com hash no JSON |
| `anatel_cobertura.cobertura_municipio` (#30) | Contexto do calendário (não entra no modelo) | 2026-09 nesta carga |

OSRM e Anatel são retratos atuais, sem variação no tempo: só identificariam a região e não explicam
diferenças mês a mês. A população anual piorou o XGBoost no alvo de crianças. A DIVE tem granularidade
anual; só anos completos anteriores à origem são usados. Os tipos de violência da DIVE se sobrepõem, então a agregação usa
apenas `total`. A taxa de denúncias por 100 mil do contexto anual usa a **população total** da região e
não estima incidência entre crianças e idosos.

## Como o método foi escolhido

Benchmark em **25 origens móveis** (12/2023 a 12/2025), horizonte de 6 meses, sete regiões, sobre os dois
alvos. O resultado é a razão do MAE ao da ingênua (menor é melhor; 1 = igual). As fases são A (crescimento),
B (transição) e C (estável).

**Janela e período sazonal (nível recente, alvo principal).** A janela pesa mais que a sazonalidade.

| Sazonalidade | 2m | 3m | 4m | 6m | 9m | 12m | 18m |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| anual (12) | 0,812 | 0,773 | 0,751 | 0,734 | 0,755 | 0,791 | 0,901 |
| semestral (6) | 0,801 | 0,751 | 0,732 | 0,727 | 0,759 | 0,791 | 0,905 |
| trimestral (3) | 0,808 | 0,757 | 0,739 | 0,735 | 0,766 | 0,799 | 0,913 |
| trimestre do ano (4) | 0,853 | 0,809 | 0,786 | 0,767 | 0,783 | 0,814 | 0,915 |
| semestre do ano (2) | 0,863 | 0,819 | 0,797 | 0,775 | 0,784 | 0,813 | 0,913 |
| nenhuma | 0,809 | 0,759 | 0,741 | 0,738 | 0,769 | 0,801 | 0,915 |

Sazonalidade anual, semestral, trimestral ou nenhuma ficam dentro de ±0,01; usar o trimestre ou o
semestre do ano como bloco piora. O nível por dia útil com 180 dias e índice anual foi o melhor método
individual de calendário (0,710 no principal; 0,713 em crianças e adolescentes), contra 0,727 do melhor
nível mensal. O dia da semana importa: segunda-feira concentra ~8,1 mil denúncias de crianças e adolescentes
no período e sábado e domingo ~3,4 mil.

**Métodos individuais (alvo principal):** nível sazonal de 6 meses 0,734; Theta 0,747; ETS amortecido
0,844; Prophet 0,833; XGBoost só com o histórico 0,908. Prophet, Theta e ETS não vencem a ingênua na fase estável (C); só os métodos de nível recente vencem nas três fases, com margem pequena na C (0,95 no nível de 6 meses).

**Efeito das bases no XGBoost** (sozinho / combinado ao nível de 6 meses):

| Variáveis do XGBoost | Principal | Crianças e adolescentes |
| --- | ---: | ---: |
| só histórico | 0,908 / 0,693 | 0,821 / 0,675 |
| + Disque 100 inteiro | 0,875 / 0,678 | 0,778 / 0,660 |
| + DIVE | 0,852 / 0,672 | 0,787 / 0,666 |
| + Disque 100 + DIVE | 0,854 / **0,669** | **0,768** / **0,659** |
| + população IBGE | 0,887 / 0,691 | 0,840 / 0,677 |
| + todas as bases | 0,842 / 0,664 | 0,799 / 0,665 |

O Disque 100 como fonte de variáveis é o maior ganho, em ambos os alvos. A DIVE soma pouco por cima dele e
a população não ajuda. O crescimento da DIVE no ano anterior tem correlação **negativa** com o do
Disque 100 (−0,18 em 2023, −0,07 em 2024 e −0,71 em 2025); o XGBoost aproveita esse sinal de regressão à média.

**Conjunto escolhido** (nível por dia útil + XGBoost com Disque 100 e DIVE), comparado ao conjunto anterior
(Prophet + nível 12m + ingênua):

| Alvo | Conjunto | MAE | Razão | Fase A | Fase B | Fase C |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Principal | anterior | 32,3 | 0,742 | 0,64 | 0,77 | 0,85 |
| Principal | **escolhido** | **28,2** | **0,648** | 0,41 | 0,80 | 0,84 |
| Crianças e adolescentes | anterior | 23,4 | 0,753 | 0,67 | 0,71 | 0,89 |
| Crianças e adolescentes | **escolhido** | **20,1** | **0,647** | 0,47 | 0,69 | 0,82 |

O ganho sobre a ingênua é firme nos dois alvos (IC95% por bootstrap em blocos de origens: principal 4,2 a 27,6
denúncias/mês). Sobre o conjunto anterior, é firme só em crianças e adolescentes (0,4 a 6,4); no principal o
intervalo vai de −0,8 a 10,2 e inclui zero. Na validação cruzada por fase (escolher em duas fases e testar na
terceira), a razão média fora da amostra foi 0,728 (principal) e 0,666 (crianças e adolescentes), contra 0,758
e 0,760 do conjunto anterior, que não passou por essa seleção.

## Resultado de referência

Carga da #46: janeiro/2021 a junho/2026, sete regiões, 462 observações mensais por alvo, 84 previsões de
avaliação e 42 previsões futuras (julho a dezembro/2026). São 68.485 denúncias estaduais distintas
(soma regional 68.488), 42.790 de crianças e adolescentes e 25.722 de idosos.

**Retroteste móvel, produzido pelo próprio pipeline** (25 origens, horizonte de 6 meses):

| Alvo | MAE modelo | MAE ingênua | Razão | Origens em que vence | Fases A / B / C |
| --- | ---: | ---: | ---: | ---: | --- |
| Principal | 28,18 | 43,51 | 0,648 | 88% | 0,41 / 0,87 / 0,82 |
| Crianças e adolescentes | 20,06 | 31,01 | 0,647 | 100% | 0,47 / 0,75 / 0,82 |
| Pessoas idosas | 16,77 | 22,17 | 0,756 | 92% | 0,58 / 0,95 / 0,80 |

No alvo de pessoas idosas o modelo vence a ingênua no retroteste, mas em 2025 a vantagem é pequena (MAE 20,0 contra
20,4; 5 de 7 regiões). É a série mais curta e ruidosa dos três alvos. A comparação com SARIMA, ETS e Theta no mesmo
retroteste está em [`analises_complementares.md`](analises_complementares.md).

As fases do pipeline dividem as origens em três blocos consecutivos (9, 8 e 8 origens), por isso diferem um
pouco da tabela do benchmark. O ganho é maior no crescimento (fase A) e fica entre 13% e 25% nas fases estáveis.

**Avaliação de 2025** (duas origens semestrais; média simples das regiões, MAE em denúncias/mês):

| Região | Modelo | Nível dia útil | XGBoost | Ingênua |
| --- | ---: | ---: | ---: | ---: |
| Blumenau | 41,37 | 34,75 | 60,82 | 51,58 |
| Caçador | 11,57 | 10,83 | 13,41 | 16,25 |
| Chapecó | 55,74 | 45,55 | 69,47 | 43,25 |
| Criciúma | 22,47 | 25,07 | 27,55 | 31,00 |
| Florianópolis | 38,73 | 47,04 | 39,02 | 48,75 |
| Joinville | 50,70 | 40,33 | 63,47 | 44,58 |
| Lages | 17,33 | 14,85 | 23,18 | 16,42 |
| **Média simples** | **33,99** | **31,20** | **42,42** | **35,98** |

No alvo principal, o conjunto supera a ingênua na média (33,99 contra 35,98) e em 4 das 7 regiões (perde em
Chapecó, Joinville e Lages). Nessa janela de dois semestres o nível por dia útil sozinho (31,20) foi melhor que o
conjunto: o XGBoost pesa mais no período de crescimento do que no estável. O conjunto foi mantido porque é o melhor
nas 25 origens (28,18 contra 30,89 do nível sozinho e 37,14 do XGBoost sozinho). Em crianças e adolescentes: modelo
21,06, nível 20,23, XGBoost 25,33 e ingênua 25,69; supera a ingênua em 6 das 7 regiões.

**Segundo teste fora da amostra** (treino até 12/2025, seis meses de 2026): principal 28,24 contra 36,05 da
ingênua; crianças e adolescentes 22,57 contra 26,67.

**Intervalo de 80%:** cobertura de 72,6% (principal) e 83,3% (crianças e adolescentes) em 2025, e 85,7% nos dois
alvos em 2026. No principal em 2025 o intervalo ficou abaixo do nominal. Semilargura relativa q: 0,24 (principal)
e 0,30 (crianças e adolescentes).

**Calendário:** o limiar móvel marca 9 dos 42 meses futuros do alvo principal (21%; Blumenau 3, Caçador 2, Criciúma 2
e Lages 2) e 12 dos 42 de crianças e adolescentes (29%; Blumenau, Criciúma, Joinville e Lages com 3 cada). O
acerto mês a mês de pico em 2025 foi de 50% (principal; ingênua 62%) e 61% (crianças e adolescentes; ingênua 61%).
O acerto dos três meses mais altos do ano foi de 24% (principal; ingênua 38%) e 33% (crianças e adolescentes;
ingênua 24%). O modelo melhora o **nível** previsto, mas a **época** dos picos dentro do ano continua pouco
previsível; o calendário deve ser lido como indicativo.

**Contexto operacional:** 295 municípios e sete regiões: 79 municípios a mais de 50 km, 77 a mais de 60 minutos e 11 a
mais de 90 minutos. Há 99 municípios com cobertura baixa/crítica; 40 também ficam a mais de 50 km por OSRM, somando
291.073 moradores pelo Censo 2022. O total de 40 usa OSRM e, portanto, difere dos 33 da lista original da #30, que usa
outra distância.

### Limitações

- **Desenho escolhido olhando 2025 e 2026.** A comparação de métodos usou as três fases do benchmark; para limitar o
  sobreajuste não houve otimização de pesos nem de hiperparâmetros e a validação cruzada por fase foi aplicada. A
  confirmação independente exige os meses seguintes a 06/2026.
- **Ganho concentrado no crescimento.** Nas fases estáveis a margem sobre a ingênua é de 13% a 25%, e na avaliação de
  2025 do alvo principal o conjunto perde para a ingênua em 3 regiões.
- **Dias úteis:** segunda a sexta, sem desconto de feriados.
- **Base retrospectiva:** não guarda as versões publicadas em cada data histórica de corte. A base mede demanda
  notificada, não necessidade pericial confirmada, e a mudança de patamar de 2022–2024 pode refletir, em parte,
  mudanças no registro.
- **Limiar móvel:** pressupõe que o patamar recente é a demanda normal; se ela voltar a crescer rápido, vários meses
  podem ultrapassar o limiar de novo (`proporcao_meses_pico_previstos` no JSON permite monitorar; a aba avisa quando todos
  os meses de uma região viram pico). Não equivale a otimização de frota nem à identificação de máximos locais.

## Execução e atualização

Requer o ambiente com `requirements.txt` instalado (o Prophet não é mais necessário). A aplicação lê os
Parquets sem ajustar modelos.

```bash
python -m pipeline disque100
python -m pipeline geo
python -m pipeline ibge
python -m pipeline tabnet_dive
python -m pipeline osrm
python -m pipeline anatel_cobertura
python -m pipeline montar
python -m modelagem.demanda_pericial
```

O gerador aceita `--banco caminho/grupo3.duckdb` e `--processados caminho/saida`. Lê o banco em modo
somente leitura e substitui apenas suas quinze exportações (sete do contrato principal e quatro de cada alvo por grupo). Todas as fontes acima devem estar na base comum; a geração falha se faltar alguma, sem
produzir dados simulados. Leva cerca de 25 segundos. Após atualizar fontes, regenere as saídas.

`prever_origem`, `prever_xgboost` e `variaveis` (em `modelo.py`) aceitam três argumentos opcionais, usados só pelo
experimento da #53 ([`sus_disque100.md`](sus_disque100.md)): `sinan` (`"anual"`, o padrão publicado; `"sem"`, sem
as colunas da DIVE; ou `"anual_mensal"`, que acrescenta crescimento, tendência e nível regional do SINAN mensal),
`mensal` (a série mensal por região) e `atraso` (meses entre o fim da série conhecida e a origem). Com o padrão, as
saídas da #31 não mudam.

## Cobertura e controles

Os semestres presentes em `disque100.registros_sc` delimitam a cobertura da carga; a implementação exige continuidade
desde 2021 e cobertura de todo 2025. Considera os arquivos semestrais publicados como períodos completos e aplica
também o limite do último mês civil encerrado em America/Sao_Paulo. Não infere completude a partir do dia da última
denúncia nem estende zeros até a data atual.

A dimensão `geo.dim_municipios` define todas as regiões. Meses sem denúncias recebem zero apenas dentro da cobertura
confirmada. Semestre ausente, data fora da cobertura, denúncia em mais de um mês, região/identificador/data ausente
ou recorte incompatível bloqueiam a geração para revisão. Não há fallback silencioso para a base legada nem imputação
de região.

**Sem vazamento temporal.** Cada previsão usa somente dados anteriores à sua origem: o treino do XGBoost, o índice
sazonal, o nível, as variáveis do Disque 100, a DIVE (anos até o anterior ao da origem) e o limiar. O intervalo usa só
erros já realizados. Os testes alteram os dados posteriores à origem em todas as fontes (série, diário, sinais do
Disque 100 e DIVE) e verificam que a avaliação de 2025 não muda, enquanto a previsão futura muda. Um teste de mutação
confirmou que um vazamento injetado de propósito faz esses testes falharem.

As previsões são contagens esperadas contínuas, truncadas em zero, sem arredondamento antes do MAE. Versões efetivas
ficam no JSON.

## Contrato de saída para a #35 — versão 5

Diretório: `data/processed`. Datas são timestamps sem fuso no primeiro dia do mês. `regiao` é texto com o nome da
região intermediária. Chaves são únicas. Contagens observadas e baseline são inteiros; previsões, limites e erros são
reais; `pico` é booleano. Arquivos ordenados por região e mês.

| Arquivo | Chave | Demais colunas |
| --- | --- | --- |
| `sc_serie_mensal_pericial.parquet` | `regiao`, `mes` | `denuncias_observadas` |
| `sc_avaliacao_previsao_pericial.parquet` | `regiao`, `mes` | `origem`, `horizonte`, `denuncias_observadas`, `previsao`, `limite_inferior`, `limite_superior`, `previsao_nivel_dia_util`, `previsao_xgboost`, `previsao_ingenua`, `erro_absoluto_modelo`, `erro_absoluto_ingenua`, `modelo_selecionado`, `limiar_pico`, `pico_previsto`, `pico_observado`, `pico_ingenua` |
| `sc_previsao_pericial.parquet` | `regiao`, `mes` | `previsao`, `limite_inferior`, `limite_superior`, `previsao_nivel_dia_util`, `previsao_xgboost`, `modelo_selecionado`, `limiar_pico`, `pico` |
| `sc_calendario_unidades_moveis.parquet` | `regiao`, `mes_pico` | `demanda_prevista`, `limiar_pico`, `mes_envio` e as colunas do contexto regional |
| `sc_serie_mensal_pericial_criancas.parquet`, `sc_avaliacao_previsao_pericial_criancas.parquet`, `sc_previsao_pericial_criancas.parquet`, `sc_calendario_unidades_moveis_criancas.parquet` | iguais aos quatro acima | mesmo esquema, para o alvo de crianças e adolescentes (o calendário sem o contexto regional) |
| `sc_serie_mensal_pericial_idosos.parquet`, `sc_avaliacao_previsao_pericial_idosos.parquet`, `sc_previsao_pericial_idosos.parquet`, `sc_calendario_unidades_moveis_idosos.parquet` | iguais aos quatro acima | mesmo esquema, para o alvo de pessoas idosas |
| `sc_contexto_operacional_pericial.parquet` | `cod_ibge` | Município, região, população Censo 2022, km e minutos OSRM, PCI, referência e percentuais Anatel, flags de acesso/cobertura |
| `sc_contexto_regional_pericial.parquet` | `regiao` | Quantidade de municípios, população, municípios acima de 50 km/60 min/90 min, baixa cobertura, interseção isolamento/cobertura, tempo médio ponderado, área 4G/5G média e período Anatel |
| `sc_contexto_anual_pericial.parquet` | `regiao`, `ano` | Denúncias, meses cobertos, notificações DIVE, população e ano de referência, taxa por 100 mil da população total e flag de ano completo |

Mudança em relação à versão 4: entram os quatro arquivos do alvo de pessoas idosas e `grupos.idosos` no JSON; os
demais arquivos não mudam. Mudanças da versão 4 em relação à versão 3: as colunas de componentes passam a ser `previsao_nivel_dia_util` e
`previsao_xgboost` (saem `previsao_prophet*`, `populacao_defasada` e `ano_populacao_regressor`); a avaliação ganha
`origem` e `horizonte`; entram os quatro arquivos do alvo de crianças e adolescentes; `limiar_pico` é móvel. As colunas
exigidas pelo painel (`previsao`, `previsao_ingenua`, limites, `limiar_pico`, `pico`) foram preservadas. O carregador lê
as versões 1 a 4; a partir da 2 exige os três contextos e, na 4, o alvo de crianças e adolescentes.

O JSON `sc_previsao_pericial_metricas.json` traz, para os dois alvos (`metricas` e `grupos.criancas_adolescentes`): MAEs
regionais e médios, retroteste móvel (por fase), segundo teste de 2026, cobertura dos intervalos, acerto de picos, largura
dos intervalos, além de método, bases, seleção, parâmetros, versões, SHA-256 das saídas e dos campos de entrada do
modelo, referências temporais e a auditoria da série. O campo `situacao = gerada` indica geração concluída; não indica
superioridade do modelo nem aprovação operacional do calendário.

O calendário contém somente picos; se não houver, o Parquet mantém as mesmas colunas e tipos, com zero linhas. Meses
consecutivos de pico permanecem em linhas separadas. O envio pode coincidir com o último mês observado: trata-se de um
mês de planejamento relativo ao pico, sem afirmar que o envio foi ou será executado.

A flag de isolamento do planejamento é recalculada com **`km_estrada > 50` do OSRM** e cruzada com as classes
`baixa`/`critica` da Anatel. Ela não reaproveita a flag `isolado` original da #30, que usa distâncias da malha `geo`.
Tempo médio regional é ponderado pela população municipal do Censo 2022; cobertura de área regional é média municipal
sem ponderação. Os percentuais de cobertura estimados pela Anatel não são medições de sinal em campo. O tempo do
centroide até a PCI não representa uma rota de Unidades Móveis nem o deslocamento de cada morador.

Exemplo de leitura usado pelo carregamento da aplicação:

```python
from pathlib import Path
import json
import pandas as pd

proc = Path("data/processed")
historico = pd.read_parquet(proc / "sc_serie_mensal_pericial.parquet")
previsao = pd.read_parquet(proc / "sc_previsao_pericial.parquet")
calendario = pd.read_parquet(proc / "sc_calendario_unidades_moveis.parquet")
previsao_criancas = pd.read_parquet(proc / "sc_previsao_pericial_criancas.parquet")
metricas = json.loads((proc / "sc_previsao_pericial_metricas.json").read_text(encoding="utf-8"))
```

## Aba Previsão no Streamlit

Execute `streamlit run streamlit_app/app.py` e abra a aba **Previsão**. Ela usa `carregar_previsao()` em
`streamlit_app/data_loader.py`, que lê e armazena as exportações em cache por até uma hora. Após regenerar arquivos
durante uma sessão ativa, reinicie o Streamlit ou limpe o cache no menu da aplicação.

A aba tem um seletor de grupo (crianças, adolescentes e idosos, ou crianças e adolescentes) e apresenta os MAEs médios de
2025, a razão do retroteste móvel e o segundo teste, e avisa quando o modelo não supera a ingênua. O seletor de região
controla o histórico, os seis meses previstos, o intervalo de 80%, o limiar de pico, o calendário e a comparação de 2025. O
download CSV contém o calendário completo das sete regiões do grupo escolhido. Quando não há picos, a aba exibe essa
informação; arquivos ausentes ou incompatíveis mostram o comando de geração, sem treinar o modelo na aplicação.

Os filtros gerais de período, grupo, natureza, população e unidade das demais abas não alteram o recorte da previsão. A
própria aba explicita seu recorte fixo e sua seleção. As datas previstas são relativas ao fim da base, não à data de
acesso ao painel. O calendário é indicativo e apresenta o contexto de estrada e telefonia em métricas e tabela municipal,
além de exportá-lo no CSV. O contexto anual apresenta população, taxa de denúncias e DIVE, com download separado. Os
retratos atuais de acesso/cobertura não reconstituem as condições dos meses históricos ou dos meses previstos que já
passaram na data de consulta.
