# Cenários de cobertura pericial: Unidades Móveis x novos núcleos (#10)

Código em [`modelagem/cenarios_cobertura/`](../../modelagem/cenarios_cobertura/); visão geral das
modelagens em [`modelagem/README.md`](../../modelagem/README.md). Painel: aba **Cenários**.

```bash
python -m pipeline osrm                      # inclui osrm.matriz_municipios (tempo entre municípios)
python -m pipeline montar
python -m modelagem.cenarios_cobertura       # ~20 s; depois da #31 e da #32
```

## Pergunta e recomendação

**Vale mais criar Unidades Móveis ou novos postos fixos?** Na configuração padrão (demanda saindo da sede do
município, limiar de 60 min de carro, demanda projetada de 2026):

> **2 Unidades Móveis** são o cenário recomendado: tiram 57% dos casos do vazio (de 579 para 246 por ano). Elas
> tiram mais casos que +3 núcleos fixos (333 contra 293), com 38% do custo de referência. Os 100 casos
> urgentes por ano que ficam longe (crimes sexuais e denúncias emergenciais) só caem com posto fixo; +3 núcleos os
> reduzem a 59.

A realocação dos núcleos atuais teria o mesmo efeito que abrir núcleos novos. O núcleo de São José, coberto por
Palhoça e Florianópolis, poderia ir para Alfredo Wagner sem piorar o acesso de ninguém. Como a N2 manteve os 30
postos, ela fica só como referência.

**Tipo de modelo de saída:**
- **prescritivo** (otimização de localização de núcleos e de paradas de Unidades Móveis);
- alimentado por uma **regressão de contagem** (binomial negativa com Bayes empírico) da demanda municipal;
- a classe recomendada por município é uma **regra** (multiclasse derivada, não um classificador treinado).

## Situação atual

| Indicador (2026 projetado, partida na sede) | Valor |
| --- | ---: |
| Casos por ano (crianças, adolescentes e idosos, recorte da #46) | 18.631 |
| Casos a mais de 60 min de uma PCI | 579 (3,1%) |
| Desses, urgentes | 100 |
| Municípios a mais de 60 min | 48 |
| População-alvo nesses municípios | 131 mil |
| Tempo médio por caso | 16,0 min |

Partindo do **centroide**, como na N2 e na #29, o vazio seria de 77 municípios e 1.769 casos por ano. O centroide
superestima o vazio em municípios de área grande. Lages, por exemplo, fica a 61 min da PCI pelo centroide e a 2 min
pela sede, onde mora a maior parte da população. A sede é o padrão aqui, e o centroide fica como sensibilidade.

Outras leituras da base:
- **Demanda reprimida pela distância:** a taxa de denúncias cai 2,2% a cada 10 min a mais até a PCI (IC 95% de
  −4,3% a 0,0%; p = 0,05).
- **Cobertura móvel:** acompanha a distância. A cobertura 4G/5G dos moradores cai de 94% (até 30 min) para 60%
  (acima de 90 min).
- **Carga desigual:** Joinville (1.975 casos/ano), Blumenau (1.832) e Florianópolis (1.498) recebem 3 a 5 vezes a
  carga mediana de uma unidade (423). Ali o problema é capacidade, não distância.
- **Crescimento:** a demanda cresceu de 4,8 mil (2021) para 17,6 mil (2025). O volume de 2026 vem da previsão
  regional da #31.

## Bases utilizadas

| Base | Papel |
| --- | --- |
| `disque100.fato_denuncias` | **Base principal**: casos por município e ano; parte urgente (`CRIMES_SEXUAIS` ou `denuncia_emergencial`) |
| `osrm.matriz_tempo` | Tempo de cada município (sede e centroide) até as 30 unidades da PCI |
| `osrm.matriz_municipios` (novo) | Tempo de cada município (sede e centroide) até a sede de cada município: onde ficaria um núcleo ou parada |
| `unidades.pci_unidades`, `osrm.unidades` | Localização e tipo das unidades (9 Superintendências, 21 Núcleos Regionais) |
| `ibge.populacao_faixa_etaria`, `ibge.populacao_anual` | População-alvo por ano (estrutura etária de 2022 aplicada à população do ano) |
| `anatel_cobertura.cobertura_municipio` | Feature do modelo de demanda e alerta de envio de laudos nas paradas |
| `tabnet_dive.notificacoes` | Feature do modelo: violência contra crianças e idosos notificada na saúde |
| `geo.dim_municipios` | Sede, centroide, densidade, região intermediária |
| Saídas da #31 | Volume regional de 2026 (meses observados + meses previstos) |
| Saídas da #32 | Zona e prioridade de cada município, para leitura no mapa |

### Tempo entre municípios (`osrm.matriz_municipios`)

Novo recurso da fonte `osrm`: 295 × 295 pares, partindo da sede e do centroide e chegando na sede (174.050 linhas,
72 consultas à API `table` do OSRM público). Conferências:
- **Contra a `matriz_tempo`:** o tempo até a sede da cidade de cada PCI difere do tempo até a própria PCI em −3,7 a
  +3,6 min (p5 a p95).
- **Ao vivo:** três trajetos até os núcleos novos, consultados na API `route` com código independente, deram os
  mesmos minutos e km da base (Bom Retiro → Alfredo Wagner: 24,2 min; Vitor Meireles → Salete: 46,8 min;
  Saudades → Cunha Porã: 43,9 min).

## Modelo de demanda

**Regressão binomial negativa (NB2)** num painel município × ano (2021 a 2025), com offset log da população-alvo:

| Feature | Tipo | Base | Razão de taxas (IC 95%) |
| --- | --- | --- | ---: |
| ano | categórica (efeito fixo) | Disque 100 | — |
| minutos até a PCI (dezenas) | numérica | `osrm.matriz_tempo` | 0,978 (0,957 a 1,000) |
| log da densidade | numérica | `geo.dim_municipios` | 0,976 (0,921 a 1,035) |
| moradores com 4G/5G (dezenas de %) | numérica | Anatel | 1,006 (0,964 a 1,050) |
| % de idosos | numérica | IBGE | 1,007 (0,994 a 1,021) |
| log da taxa DIVE (crianças e idosos) | numérica | `tabnet_dive.notificacoes` | 1,085 (1,037 a 1,135) |
| região intermediária | categórica (efeito fixo) | `geo.dim_municipios` | — |

**Validação** (treino 2021 a 2024, teste 2025): com o total estadual de 2025 dado, mede-se só a distribuição entre
os 295 municípios.

| Modelo | MAE municipal | Deviance de Poisson | Spearman |
| --- | ---: | ---: | ---: |
| Binomial negativa + Bayes empírico (usado) | 14,02 | 2.708 | 0,85 |
| Participação histórica de cada município (baseline) | 14,04 | 3.021 | 0,84 |
| Binomial negativa só com as features | 17,72 | 3.735 | 0,81 |

- **Variáveis estruturais sozinhas distribuem pior que o histórico.** A persistência municipal domina. Por isso a
  projeção combina os dois por Bayes empírico (Poisson-gama): o modelo dá a média *a priori* e o histórico do
  município a corrige. A forma do prior é 1/α = 2,34, estimada no treino, sem olhar o teste.
- **Resultado da combinação:** empata com o baseline no MAE e tem deviance menor. O ganho é suavizar municípios
  pequenos e estimar a relação com o tempo de estrada.
- **Projeção de 2026:** participação municipal do modelo × volume regional da #31. A proporção urgente de cada
  município é encolhida para a estadual (13,1%), com peso de 20 casos.

## Método dos cenários

**Objetivo.** Minimizar os **minutos-caso acima do limiar** (o vazio). O tempo médio por caso só desempata. A
p-mediana (minimizar o tempo médio) foi testada e descartada: ela põe os núcleos no litoral denso (Araquari,
Blumenau), onde quase todos já estão a menos de uma hora, e não tira ninguém do vazio.

**Rede fixa.**
- **+1 a +3 núcleos** em qualquer sede: guloso com troca de vértices (Teitz–Bart), conferido por busca exaustiva.
  - Com 1 e 2 núcleos a busca cobre todas as sedes, então o ótimo é exato.
  - Com 3, os dois primeiros núcleos vêm das 40 melhores sedes isoladas. Na configuração padrão, a busca exaustiva
    completa (todas as triplas) confirmou o mesmo ótimo.
- **Realocação (referência):** mover 1 a 3 Núcleos Regionais para qualquer sede, uma mudança por vez. As
  Superintendências ficam.

**Unidades Móveis.**
- **Paradas:** cada parada fica na sede de um município. Ela atende a **demanda agendável** dos municípios que estão
  além do limiar na rede fixa, quando a parada fica mais perto. A urgente continua indo à rede fixa.
- **Base:** cada unidade sai de uma PCI (a mais próxima da sua primeira parada) e só aceita paradas a até **2 h**
  dela, para ir e voltar no mesmo dia.
- **Escolha das paradas:** uma a uma, pelo maior corte no vazio. O circuito para quando nenhuma parada reduz mais o
  vazio; o número de paradas no painel (5, 10 ou 20) é só o teto.
- **Operação (hipótese):** 20 dias por mês, 8 atendimentos por dia (1.920 por ano), dias divididos entre as paradas
  pela demanda. A espera média é metade do intervalo entre visitas.

**Métricas por cenário:**
- casos fora do limiar, separados em urgentes e agendáveis;
- tempo médio por caso;
- municípios e população-alvo sem atendimento;
- carga máxima de uma unidade fixa;
- espera média até a visita;
- casos latentes (quantos casos a mais apareceriam se a taxa respondesse ao tempo como na regressão; é
  associação, não efeito causal);
- custo e casos retirados por R$ milhão.

**Recomendação.** Vence o cenário com mais casos retirados por R$ milhão entre os que tiram ao menos 50% do vazio.
Se nenhum chega a 50%, vence o de maior redução. Os custos são **ordem de grandeza** montada com dados oficiais (veja "Referências dos custos" abaixo):
R$ 1,90 mi/ano por núcleo e R$ 1,08 mi/ano por Unidade Móvel. O painel refaz a escolha com os valores do usuário.

**Classe por município (regra), no cenário escolhido:**

| Classe | Regra |
| --- | --- |
| Atendido pela rede fixa | até o limiar de uma PCI |
| Reforço de capacidade | até 30 min de uma PCI no quartil superior de carga |
| Núcleo novo | além do limiar hoje, alcançado por um núcleo do cenário |
| Unidade Móvel | além do limiar hoje, alcançado por uma parada do cenário |
| Vazio residual | continua além do limiar |

## Resultados (partida na sede, limiar de 60 min, teto de 10 paradas)

| Cenário | Casos/ano além de 60 min | Urgentes além | Municípios sem atendimento | Espera (dias) | Custo (R$ mi/ano) | Casos retirados por R$ mi |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Atual (30 unidades) | 579 | 100 | 48 | — | — | — |
| +1 núcleo (Alfredo Wagner) | 457 | 82 | 42 | — | 1,90 | 64 |
| +2 núcleos (+ Salete) | 395 | 74 | 37 | — | 3,80 | 48 |
| +3 núcleos (+ Cunha Porã) | 287 | 59 | 21 | — | 5,70 | 51 |
| Realocar 1 a 3 núcleos (referência) | 457 / 395 / 287 | 82 / 74 / 59 | 42 / 37 / 21 | — | — | — |
| 1 Unidade Móvel | 386 | 100 | 34 | 2,8 | 1,08 | 179 |
| **2 Unidades Móveis** | **246** | 100 | **11** | 2,8 | 2,16 | **154** |
| 3 Unidades Móveis | 195 | 100 | 10 | 2,6 | 3,24 | 119 |
| +1 núcleo e 1 Unidade Móvel | 368 | 82 | 34 | 2,4 | 2,98 | 71 |
| +1 núcleo e 2 Unidades Móveis | 229 | 82 | 11 | 2,6 | 4,06 | 86 |
| +2 núcleos e 1 Unidade Móvel | 256 | 74 | 14 | 2,8 | 4,88 | 66 |

O circuito recomendado tem 9 paradas:
- **Unidade 1**, base Rio do Sul (Serra e Alto Vale): Alfredo Wagner, Salete, Ponte Alta do Norte, Ascurra e
  Bocaina do Sul.
- **Unidade 2**, base São Miguel do Oeste (Extremo Oeste): Cunha Porã, Iporã do Oeste, Dionísio Cerqueira e
  Jardinópolis.

Alfredo Wagner tem cobertura móvel **crítica**, e Ponte Alta do Norte e Bocaina do Sul, **baixa**: o envio de
laudos nessas paradas precisa de outro meio.

Classes no cenário recomendado: 218 municípios atendidos pela rede fixa, 37 pela Unidade Móvel, 29 de reforço de
capacidade (perto de Joinville, Blumenau, Florianópolis e Itajaí) e 11 em vazio residual.

Leitura:
- **As Unidades Móveis ganham em alcance, não só em custo.** Duas tiram mais casos que três núcleos, porque o vazio
  está espalhado em municípios pequenos e cada parada atende vários vizinhos. Elas deixariam de ser a melhor opção
  por real só se cada uma custasse mais de cerca de 1,7 vez um núcleo.
- **As móveis ficam ociosas.** A utilização é de 10% da capacidade suposta: uma equipe menor ou uma escala
  itinerante das PCIs de base daria o mesmo alcance.
- **O núcleo fixo é para a urgência.** Nenhuma combinação de móveis reduz os 100 casos urgentes. Se a prioridade for
  crime sexual recente, o primeiro núcleo (Alfredo Wagner) é o que mais reduz esse resíduo, de 100 para 82.


## Referências dos custos

Não há orçamento publicado por unidade da Polícia Científica. Os custos de referência usam a **prestação de contas de
2022 da Polícia Civil de SC** como ordem de grandeza. Ela é publicada no portal da instituição
(<https://pc.sc.gov.br/?page_id=7341>), com os demonstrativos do SIGEF e o relatório de gestão, e é o órgão de
segurança pública do estado com despesa e quadro de pessoal abertos.

| Item | Valor 2022 | Documento |
| :--- | ---: | :--- |
| Pessoal e encargos (ação 0949) | R$ 803.736.550,64 | Programa de Trabalho do FUMPC (UG 160084), Anexo 6 da Lei 4.320/64 |
| Equipamentos e materiais (ação 1005) | R$ 64.166.046,03 | idem |
| Administração e manutenção dos serviços gerais (ação 0002) | R$ 48.265.418,29 | idem |
| Manutenção de veículos (ação 0262) | R$ 10.656.236,90 | idem |
| Total empenhado do fundo | R$ 945.767.221,98 | idem |
| Servidores efetivos ativos | 3.427 (média de jan. a mai.) | Relatório de Gestão 2022 da PCSC (UG 16005), item 4.1 |
| Imóveis ocupados | 405 | idem, item 6.1 |
| Frota | 1.965 veículos | idem, item 6.3 |
| Delegacias de Proteção à Mulher, à Criança, ao Adolescente e ao Idoso | 32 | idem, item 1.1 |

**Derivação** (`modelagem/cenarios_cobertura/constantes.py`):

- **Por servidor:** (pessoal + equipamentos) / servidores ativos = R$ 0,253 mi/ano.
- **Custeio por imóvel:** R$ 0,119 mi/ano. **Manutenção por veículo:** R$ 0,005 mi/ano.
- **Núcleo:** 7 servidores (2 peritos criminais, 1 médico-legista, 2 auxiliares, 1 técnico, 1 administrativo), mais
  um imóvel e 2 viaturas = **R$ 1,90 mi/ano**.
- **Unidade Móvel:** 4 servidores (peritos ou legista, auxiliar e motorista), mais a manutenção e a amortização de um
  veículo adaptado de R$ 0,5 mi em 8 anos = **R$ 1,08 mi/ano**.

**Ressalvas:**
- As equipes e o veículo são hipóteses do grupo.
- Não entram combustível, diárias, insumos de laboratório nem obra do imóvel; os valores são um piso.
- A remuneração da Polícia Científica pode diferir da Polícia Civil.
- O resultado não depende do valor exato: a recomendação só muda se a Unidade Móvel custar mais de 1,7 vez o núcleo.

## Sensibilidade

| Partida | Limiar | Casos além do limiar hoje | Recomendado | Casos além no recomendado |
| --- | ---: | ---: | --- | ---: |
| Sede | 45 min | 1.840 | 3 Unidades Móveis | 914 |
| Sede | **60 min** | **579** | **2 Unidades Móveis** | **246** |
| Sede | 90 min | 63 | 1 Unidade Móvel | 10 |
| Centroide | 45 min | 3.736 | 3 Unidades Móveis | 2.845 (nenhum chega a 50%) |
| Centroide | 60 min | 1.769 | 3 Unidades Móveis | 1.164 (nenhum chega a 50%) |
| Centroide | 90 min | 116 | 1 Unidade Móvel | 26 |

- **Configurações e custos de referência:** as Unidades Móveis vencem em todas as configurações.
- **Custos:** com o núcleo a R$ 1,90 mi/ano, as móveis continuam vencendo até R$ 3,24 mi/ano por unidade
  (1,7 vez o núcleo). A partir de R$ 3,25 mi, +3 núcleos passa a ser o recomendado na configuração padrão. Com as
  hipóteses anteriores do grupo (R$ 4,0 e R$ 1,5 mi) a recomendação era a mesma.
- **Teto de paradas:** a 60 min, 5, 10 ou 20 dá o mesmo resultado, porque o circuito para antes do teto.

**Estabilidade.** O mesmo método foi refeito com a demanda de cada ano (2021 a 2025), e os locais foram comparados
com os da demanda projetada (Jaccard médio):

| Escolha | Jaccard médio |
| --- | ---: |
| +1 núcleo | 0,60 |
| +2 núcleos | 0,47 |
| +3 núcleos | 0,70 |
| Paradas de 1 Unidade Móvel | 0,76 |

Alfredo Wagner e Salete aparecem entre os 3 núcleos em todos os anos. O 3º núcleo alterna entre Cunha Porã,
Pinhalzinho e Mondaí, todos no Oeste.

## Contrato de saída — versão 1

Diretório: `data/processed`. Lidos por `carregar_cenarios()` em `streamlit_app/data_loader.py`.

| Arquivo | Chave | Conteúdo |
| --- | --- | --- |
| `sc_cenarios_resumo.parquet` | `cenario_id` | Um cenário por linha, para cada partida × limiar (× teto de paradas nos cenários com móveis): tipo, nome, núcleos, móveis, métricas, custo de referência, `recomendado` |
| `sc_cenarios_locais.parquet` | `cenario_id`, `cod_ibge`, `papel` | Núcleos novos, realocados (com a unidade retirada) e paradas (unidade, base, minutos da base, dias/mês, espera, demanda), com lat/lon da sede e cobertura |
| `sc_cenarios_municipios.parquet` | `cenario_id`, `cod_ibge` | Minutos hoje, na rede fixa, da agendável e efetivo; ponto fixo, parada, fração atendida pela móvel, `classe` |
| `sc_cenarios_demanda.parquet` | `cod_ibge` | Média 2021 a 2025, projeção de 2026 (total, urgente, agendável), população-alvo, cobertura, zona da #32 |
| `sc_cenarios_estabilidade.parquet` | `ano`, `item` | Locais escolhidos com a demanda de cada ano e Jaccard contra a referência |
| `sc_cenarios_unidades.parquet` | `sigla` | As 30 unidades com a carga atual projetada |
| `sc_cenarios_coeficientes_demanda.parquet` | `termo` | Coeficientes da binomial negativa (razão de taxas, IC 95%, p-valor) |
| `sc_cenarios_metricas.json` | — | `tipo_modelo_saida`, `bases_avaliacao`, modelo de demanda (features, validação), método, hipóteses de custo, recomendação, SHA-256 das entradas e saídas, versões |

`cenario_id` = `origem|limiar|teto de paradas ou -|tipo|n<núcleos>|m<móveis>|r<realocados>`.

## Limitações

- Denúncia registrada não é exame realizado; a demanda é a notificada no Disque 100.
- O tempo é de carro, sem trânsito, da sede (ou do centroide) até a sede candidata. Não é a rota de cada morador
  nem considera transporte público.
- O núcleo novo e a parada ficam na sede do município. Não há estudo de imóvel, equipe ou equipamento.
- A Unidade Móvel não substitui o atendimento urgente.
- Custos, capacidade e 2 h até a base são hipóteses, ajustáveis no código ou no painel. A ordem dos cenários pode
  mudar com outros valores.
- A relação entre tempo de estrada e taxa é associação (p = 0,05). Os casos latentes são sensibilidade, não previsão.
- A realocação e o 3º núcleo de cada combinação usam busca gulosa; a busca exaustiva completa foi feita só na
  configuração padrão.
