# Dicionário de dados: esquema `osrm`

Gerado pelo pipeline; não edite à mão (as descrições ficam em `pipeline/fontes/osrm/gold.py`).

Base `data/database/grupo3.duckdb` (montada) ou `data/database/fontes/fonte_osrm.duckdb`. Município = `cod_ibge` (7 dígitos). Tempo de carro do OSRM (malha do OpenStreetMap, velocidades padrão por tipo de via, sem trânsito), do centroide do município até a unidade da Polícia Científica mais próxima pelo tempo. As coordenadas das unidades são do centro da cidade, não do endereço.

| Tabela | Tipo | Linhas | Chave | Descrição |
| :--- | :--- | ---: | :--- | :--- |
| `osrm.comparacao_n2` | tabela | 6 |  | Números da análise preliminar da N2 comparados com os refeitos em código |
| `osrm.conferencia_google` | tabela | 5 | cod_ibge | Trajetos conferidos no Google Maps (valores do Google em config/fontes/osrm.toml) |
| `osrm.matriz_municipios` | tabela | 174.050 | cod_origem, origem, cod_destino | Tempo e distância de carro de cada município (centroide e sede) até a sede de cada um dos 295 municípios (OSRM), para simular núcleos novos |
| `osrm.matriz_tempo` | tabela | 17.700 | cod_ibge, origem, sigla | Tempo e distância de carro de cada município (centroide e sede) até cada unidade da Polícia Científica (OSRM) |
| `osrm.recursos` | tabela | 2 |  | Recursos coletados e periodicidade de atualização |
| `osrm.tempo_pci` | tabela | 295 | cod_ibge | Tempo e distância pela estrada do centroide de cada município até a unidade da Polícia Científica mais próxima pelo tempo (OSRM, carro, sem trânsito) |
| `osrm.unidades` | tabela | 30 | sigla | Unidades da Polícia Científica usadas como chegada e o encaixe na malha do OSRM |
| `osrm.v_frescor` | visão |  |  | Frescor de cada recurso: última coleta, mudança e vencimento |

## `osrm.comparacao_n2`

Números da análise preliminar da N2 comparados com os refeitos em código

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `indicador` | VARCHAR | O que foi comparado |
| `n2` | DOUBLE | Valor da análise preliminar da N2 (sem código) |
| `osrm_centroide` | DOUBLE | Valor refeito aqui, saindo do centroide (mesma partida da N2) |
| `osrm_sede` | DOUBLE | Valor refeito aqui, saindo da sede do município |
| `diferenca` | DOUBLE | osrm_centroide menos n2 |
| `diferenca_pct` | DOUBLE | Diferença em % do valor da N2 |

## `osrm.conferencia_google`

Trajetos conferidos no Google Maps (valores do Google em config/fontes/osrm.toml)

Chave: `cod_ibge`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome oficial do município (IBGE) |
| `pci_sigla` | VARCHAR | Sigla da unidade da Polícia Científica mais próxima pelo tempo |
| `osrm_km` | DOUBLE | km pelo OSRM |
| `osrm_min` | DOUBLE | minutos pelo OSRM |
| `google_km` | DOUBLE | km pelo Google Maps (preenchido à mão em config/fontes/osrm.toml) |
| `google_min` | DOUBLE | minutos pelo Google Maps, sem trânsito (preenchido à mão) |
| `dif_km` | DOUBLE | osrm_km menos google_km |
| `dif_min` | DOUBLE | osrm_min menos google_min |
| `dif_min_pct` | DOUBLE | dif_min em % do tempo do Google |
| `consultado_em` | VARCHAR | Data da consulta ao Google Maps |
| `observacao` | VARCHAR | Observação de quem conferiu |
| `link_google_maps` | VARCHAR | Link do mesmo trajeto no Google Maps (centroide até a unidade) |

## `osrm.matriz_municipios`

Tempo e distância de carro de cada município (centroide e sede) até a sede de cada um dos 295 municípios (OSRM), para simular núcleos novos

Chave: `cod_origem, origem, cod_destino`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_origem` | VARCHAR | Código IBGE do município de partida |
| `origem` | VARCHAR | Ponto de partida no município de origem: centroide ou sede (como em matriz_tempo) |
| `cod_destino` | VARCHAR | Código IBGE do município de chegada (chega na sede, onde ficaria um núcleo novo) |
| `km` | DOUBLE | Distância de carro pela estrada, em km |
| `minutos` | DOUBLE | Tempo de carro, em minutos (sem trânsito) |

## `osrm.matriz_tempo`

Tempo e distância de carro de cada município (centroide e sede) até cada unidade da Polícia Científica (OSRM)

Chave: `cod_ibge, origem, sigla`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave para geo.dim_municipios) |
| `origem` | VARCHAR | Ponto de partida: centroide ou sede do município |
| `sigla` | VARCHAR | Sigla da unidade da Polícia Científica |
| `km` | DOUBLE | Distância de carro pela estrada, em km |
| `minutos` | DOUBLE | Tempo de carro, em minutos (sem trânsito) |
| `rank_tempo` | INTEGER | Posição da unidade pelo tempo, para esse município e partida (1 = mais rápida) |

## `osrm.recursos`

Recursos coletados e periodicidade de atualização

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Recurso |
| `descricao` | VARCHAR | O que traz |
| `periodicidade` | VARCHAR | Periodicidade |
| `ttl_horas` | DOUBLE | Validade (h) |

## `osrm.tempo_pci`

Tempo e distância pela estrada do centroide de cada município até a unidade da Polícia Científica mais próxima pelo tempo (OSRM, carro, sem trânsito)

Chave: `cod_ibge`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome oficial do município (IBGE) |
| `regiao_intermediaria` | VARCHAR | Região geográfica intermediária (IBGE 2017) |
| `populacao_2022` | BIGINT | População residente, Censo 2022 |
| `origem_lat` | DOUBLE | Latitude do centroide do município (ponto de partida) |
| `origem_lon` | DOUBLE | Longitude do centroide do município (ponto de partida) |
| `acesso_origem_m` | DOUBLE | Distância em linha reta do centroide até a via onde o OSRM começa a rota (não entra no km) |
| `pci_sigla` | VARCHAR | Sigla da unidade da Polícia Científica mais próxima pelo tempo |
| `pci_municipio` | VARCHAR | Município da unidade mais próxima pelo tempo |
| `km_estrada` | DOUBLE | Distância pela estrada até a unidade mais próxima pelo tempo, em km (OSRM, carro) |
| `minutos` | DOUBLE | Tempo de carro até a unidade mais próxima, em minutos (OSRM, sem trânsito) |
| `tempo_hhmm` | VARCHAR | O mesmo tempo em horas e minutos (ex.: 2h01) |
| `pci_mais_perto_km_sigla` | VARCHAR | Unidade mais próxima pela distância (pode diferir da mais rápida) |
| `km_pci_mais_perto_km` | DOUBLE | Distância pela estrada até a unidade mais próxima pela distância, em km |
| `pci_sigla_sede` | VARCHAR | Unidade mais próxima pelo tempo, saindo da sede do município |
| `km_estrada_sede` | DOUBLE | Distância pela estrada saindo da sede, em km |
| `minutos_sede` | DOUBLE | Tempo de carro saindo da sede, em minutos |
| `km_linha_reta` | DOUBLE | Distância em linha reta do centroide até a PCI mais próxima (geo.acessibilidade_pci, método do painel) |
| `km_malha_geo` | DOUBLE | Distância pela malha do OSM calculada na fonte geo, saindo da sede (geo.acessibilidade_pci) |
| `acima_km` | BOOLEAN | km_estrada acima do limite (config: limites.distante_km, 50 km) |
| `acima_min` | BOOLEAN | minutos acima do limite (config: limites.longe_min, 90 min) |

## `osrm.unidades`

Unidades da Polícia Científica usadas como chegada e o encaixe na malha do OSRM

Chave: `sigla`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `sigla` | VARCHAR | Sigla da unidade |
| `nome` | VARCHAR | Nome da unidade |
| `municipio` | VARCHAR | Município da unidade |
| `cod_ibge` | VARCHAR | Código IBGE do município da unidade |
| `lat` | DOUBLE | Latitude usada (geo.unidades_pci) |
| `lon` | DOUBLE | Longitude usada |
| `lat_via` | DOUBLE | Latitude do ponto na via onde o OSRM encaixou a unidade |
| `lon_via` | DOUBLE | Longitude do ponto na via |
| `acesso_m` | DOUBLE | Distância da coordenada até a via, em metros |

## `osrm.v_frescor`

Frescor de cada recurso: última coleta, mudança e vencimento

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Recurso coletado (ver config/fontes/osrm.toml) |
| `descricao` | VARCHAR | O que o recurso traz |
| `periodicidade` | VARCHAR | Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades]) |
| `ttl_horas` | DOUBLE | Validade de uma coleta, em horas |
| `ultima_coleta` | TIMESTAMP WITH TIME ZONE | Última vez que o OSRM foi consultado |
| `ultima_mudanca` | TIMESTAMP WITH TIME ZONE | Quando chegou o conteúdo vigente (última vez que ele mudou) |
| `referencia_fonte` | VARCHAR | Data de referência informada pela fonte (o OSRM não informa) |
| `idade_horas` | DOUBLE | Horas desde a última coleta |
| `vence_em` | TIMESTAMP WITH TIME ZONE | Quando a coleta vence e o recurso volta a ser consultado |
| `situacao` | VARCHAR | em_dia, vencido, nunca_coletado ou a_cada_execucao |
| `hash_atual` | VARCHAR | Início do SHA-256 da versão vigente no bronze |
