# Fonte osrm: tempo de estrada até a Polícia Científica (CRISP 3)

Calcula, para os 295 municípios, o **tempo e a distância de carro** até a unidade da
Polícia Científica (PCI) mais próxima, com o OSRM. Refaz em código a análise de tempo
de estrada da N2, que foi preliminar e não tinha código versionado. Antes desta fonte,
o repositório só tinha a distância em linha reta (haversine) e a distância pela malha
da fonte `geo`, sem tempo.

## Rodar

```bash
python -m pipeline geo        # antes: os pontos vêm da base da geo
python -m pipeline osrm       # ~6 min na primeira vez (295 consultas, 1 por segundo)
python -m pipeline osrm --frescor
python -m pipeline montar     # leva o esquema para data/database/grupo3.duckdb
```

Grava em `data/database/fontes/fonte_osrm.duckdb` (esquema `osrm`) e exporta
`data/processed/sc_municipios_tempo_pci.json` e `.csv`.

## Método

- **Partida:** centroide do município (`geo.dim_municipios.centroide_lat/lon`), como na N2.
  A sede municipal também é consultada e fica nas colunas `*_sede`, para mostrar o quanto o
  ponto de partida muda o resultado.
- **Chegada:** as 30 unidades da PCI (`geo.unidades_pci`: 9 superintendências e 21 núcleos).
- **Cálculo:** API `table` do OSRM, perfil carro, servidor público `router.project-osrm.org`
  (malha do OpenStreetMap). Uma consulta por município: 2 partidas x 30 unidades.
- **Unidade mais próxima:** a de **menor tempo**. Em 18 municípios ela não é a de menor
  distância; a de menor distância fica em `pci_mais_perto_km_sigla`.
- O OSRM encaixa cada ponto na via mais próxima. Esse trecho em linha reta não entra no km
  (`acesso_origem_m`: mediana de 170 m, máximo de 3,5 km em Laguna, onde o centroide
  fica longe de qualquer via mapeada).
- O tempo é sem trânsito, com as velocidades padrão do OSRM por tipo de via.

## Tabelas (esquema `osrm`)

| Tabela | Para quê |
| :--- | :--- |
| `tempo_pci` | **a principal**: 295 municípios, unidade mais próxima, km e minutos (centroide e sede) |
| `matriz_tempo` | município x partida x unidade (17.700 linhas), com a posição de cada unidade |
| `comparacao_n2` | números da N2 x números refeitos aqui |
| `conferencia_google` | os 5 trajetos para conferir no Google Maps, com o link de cada um |
| `unidades` | as 30 unidades usadas e o encaixe na malha |
| `recursos`, `v_frescor` | periodicidade e frescor da coleta |

Colunas: [`docs/dados/osrm_dicionario.md`](../dados/osrm_dicionario.md).

```sql
SELECT municipio, pci_municipio, km_estrada, minutos, tempo_hhmm
FROM osrm.tempo_pci ORDER BY minutos DESC;
```

## Comparação com a N2

Coleta de 24/10/2026. Partida do centroide, como na N2.

| Indicador | N2 | Refeito (centroide) | Diferença | Saindo da sede |
| :--- | ---: | ---: | ---: | ---: |
| Municípios a mais de 50 km pela estrada | 76 | 79 | +3 (+3,9%) | 61 |
| Habitantes nesses municípios | 598.222 | 634.908 | +36.686 (+6,1%) | 447.348 |
| Municípios a mais de 1h30 | 10 | 11 | +1 | 4 |
| Rio do Campo: km | 96 | 95,7 | −0,3 | 89,5 |
| Rio do Campo: tempo | 2h01 | 2h01 (121,2 min) | +0,2 min | 1h41 |
| Mediana do tempo até a PCI | 45 min | 45,6 min | +0,6 min | 36,4 min |

**Leitura.** O caso de referência (Rio do Campo) e a mediana batem com a N2 dentro do
arredondamento, o que indica que a N2 usou o mesmo método (OSRM, saindo do centroide).
As diferenças nas contagens vêm de municípios colados nos limites:

- **50 km:** Petrolândia (50,1 km), Timbó Grande (50,4 km) e São João do Sul (51,2 km)
  passam do corte por pouco, e São Martinho, Dona Emma e Presidente Nereu ficam entre 49 e
  50 km, logo abaixo. Basta a malha do
  OpenStreetMap mudar algumas centenas de metros (vias novas ou corrigidas desde a N2) para
  um município trocar de lado. A diferença de habitantes acompanha os três municípios a mais.
- **1h30:** o 11º é Leoberto Leal, com 1h30 cravada (90,5 min). Com o corte em 91 min, o
  resultado volta a ser 10, como na N2.

**O ponto de partida pesa mais que a malha.** Saindo da sede em vez do centroide, são 61
municípios a mais de 50 km (−18) e 4 além de 1h30. O centroide pode cair em área rural,
longe da cidade, enquanto a perícia sai da unidade, que fica na cidade. Para o painel,
vale deixar claro qual dos dois pontos está sendo usado.

Comparação com as outras medidas do repositório: a distância pela malha da fonte `geo`
(que sai da sede) dá 65 municípios a mais de 50 km, próxima dos 61 do OSRM saindo da sede.

## Conferência no Google Maps

Cinco trajetos conferidos à mão no Google Maps em 24/10/2026, com o mesmo ponto de
partida (centroide) e de chegada (unidade) do OSRM. Os valores do Google ficam em
`config/fontes/osrm.toml` (`[[conferencia]]`) e as diferenças, na tabela
`osrm.conferencia_google`, que também tem o link de cada trajeto.

| Município | Unidade | OSRM | Google | Diferença (OSRM − Google) | Caminho |
| :--- | :--- | ---: | ---: | ---: | :--- |
| Rio do Campo | Rio do Sul | 95,7 km, 2h01 | 100,0 km, 1h41 | −4,3 km, **+20 min (+20%)** | Google pela BR-470; OSRM corta por estradas vicinais e pela SC-114 |
| Santa Terezinha | Mafra | 85,0 km, 1h42 | 85,1 km, 1h51 | −0,1 km, −9 min (−8%) | Google pela Rod. Pref. Teófilo Tavares |
| Alfredo Wagner | Rio do Sul | 86,1 km, 1h28 | 86,6 km, 1h37 | −0,5 km, −9 min (−9%) | mesmo caminho (SC-350) |
| Urubici | São Joaquim | 62,9 km, 1h08 | 63,0 km, 1h10 | −0,1 km, −2 min (−3%) | mesmo caminho (SC-110) |
| Navegantes | Itajaí | 16,3 km, 0h24 | 21,5 km, 0h30 | −5,2 km, −6 min (−21%) | OSRM atravessa o rio de **balsa**; Google contorna pela ponte da BR-101 |

**Leitura.**

- **Quando os dois fazem o mesmo caminho, a distância bate** (diferença de até 0,5 km) e o
  OSRM é de 2 a 9 minutos mais rápido. Nos trajetos de serra (Santa Terezinha e Alfredo
  Wagner), a diferença é de cerca de 9 min, ou 8% a 9%. O OSRM usa velocidade padrão por
  tipo de via e não desconta curvas e subidas, então **tende a subestimar o tempo na serra**.
  Municípios logo abaixo de 1h30 no OSRM (Passos Maia, Santa Rosa de Lima e Alfredo Wagner,
  com 1h28) podem passar de 1h30 na prática.
- **Rio do Campo, a referência da N2, está superestimado.** O OSRM escolhe um atalho por
  estradas vicinais (4 km mais curto e 20 min mais lento que a BR-470), e o Google vai pela
  BR-470 em 1h41. Os 2h01 da N2 vêm desse mesmo atalho. Rio do Campo continua acima de 1h30,
  então a contagem de municípios além de 1h30 não muda.
- **Balsa:** o OSRM usa travessias de balsa sem contar espera nem horário de funcionamento.
  Em Navegantes, isso dá um trajeto 5 km mais curto que o real pela ponte. Para a perícia,
  o trajeto pela ponte é o mais realista.

Para refazer a conferência em outra data: abrir os links (`SELECT municipio, link_google_maps
FROM osrm.conferencia_google`), anotar km e tempo da primeira rota do Google, atualizar
`google_km`, `google_min` e `consultado_em` no TOML e rodar `python -m pipeline osrm`.
A gold refaz a conferência sem consultar o OSRM de novo.

## Cuidados

- Tempo sem trânsito, chuva ou serra fechada: é o melhor caso, não o tempo real da viatura.
- As coordenadas das unidades são do centro da cidade, não do endereço (ver `geo.md`).
- O servidor público do OSRM é de demonstração (política de 1 consulta por segundo). Para
  uso pesado, suba um OSRM próprio e troque `url_base` no TOML.
- A malha do servidor acompanha o OpenStreetMap: rodar de novo em outro mês pode mudar
  alguns municípios de faixa, como explicado na comparação com a N2.
