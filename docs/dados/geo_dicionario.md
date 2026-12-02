# Dicionário de dados: esquema `geo`

Gerado pelo pipeline; não edite à mão (as descrições ficam em `pipeline/fontes/geo/gold.py`).

Base `data/database/grupo3.duckdb` (montada) ou `data/database/fontes/fonte_geo.duckdb`. Município = `cod_ibge` (7 dígitos). Coordenadas em graus (SIRGAS 2000); geometrias em WKT.

| Tabela | Tipo | Linhas | Chave | Descrição |
| :--- | :--- | ---: | :--- | :--- |
| `geo.acessibilidade_pci` | tabela | 295 | cod_ibge | Distância da sede de cada município até a unidade da PCI mais próxima, em linha reta e pela malha rodoviária |
| `geo.dim_municipios` | tabela | 295 | cod_ibge | Dimensão única de municípios de SC: hierarquia regional, população, área e pontos de referência |
| `geo.ferrovias` | tabela | 707 | osm_id | Trechos ferroviários do OpenStreetMap |
| `geo.indicadores_transporte` | tabela | 295 | cod_ibge | Indicadores de malha viária e transportes por município |
| `geo.malha_municipios` | tabela | 295 | cod_ibge | Polígonos dos municípios em WKT (SIRGAS 2000): qualidade intermediária para análise, mínima para o painel |
| `geo.municipios_nomes` | tabela | 298 | nome_normalizado | Nome normalizado -> código IBGE, com os apelidos conferidos; use para ligar fontes que só trazem o nome |
| `geo.municipios_vizinhos` | tabela | 1.570 |  | Pares de municípios de SC que fazem divisa (nos dois sentidos) |
| `geo.recursos` | tabela | 10 | recurso | Recursos coletados pela fonte geo e periodicidade de atualização |
| `geo.rodovias` | tabela | 37.416 | osm_id | Trechos de rodovia do OpenStreetMap (motorway a secondary), com designação e jurisdição |
| `geo.rodovias_municipio` | tabela | 1.143 |  | Extensão de cada rodovia dentro de cada município |
| `geo.transportes` | tabela | 376 |  | Aeródromos, rodoviárias, terminais de balsa e portos do OpenStreetMap, com o município |
| `geo.unidades_pci` | tabela | 30 | slug | Unidades da Polícia Científica (levantamento da outra dupla) com a conferência das coordenadas |
| `geo.v_frescor` | visão |  |  | Frescor de cada recurso: última coleta, última mudança, vencimento pela periodicidade |
| `geo.v_municipios` | visão |  |  | Uma linha por município: dimensão, indicadores de transporte e acessibilidade à PCI |

## `geo.acessibilidade_pci`

Distância da sede de cada município até a unidade da PCI mais próxima, em linha reta e pela malha rodoviária

Chave: `cod_ibge`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município |
| `origem_ponto` | VARCHAR | Ponto de partida da medida: sede_osm ou ponto_interno |
| `lat` | DOUBLE | Latitude do ponto de partida |
| `lon` | DOUBLE | Longitude do ponto de partida |
| `pci_linha_reta_sigla` | VARCHAR | Unidade da PCI mais próxima em linha reta, a partir da sede |
| `pci_linha_reta_municipio` | VARCHAR | Município da unidade mais próxima em linha reta |
| `distancia_linha_reta_km` | DOUBLE | Distância geodésica sede -> unidade mais próxima (km) |
| `pci_rodoviaria_sigla` | VARCHAR | Unidade da PCI mais próxima pela malha rodoviária |
| `pci_rodoviaria_municipio` | VARCHAR | Município da unidade mais próxima pela malha rodoviária |
| `distancia_rodoviaria_km` | DOUBLE | Menor caminho pela malha rodoviária do OSM, incluindo os acessos (km) |
| `acesso_origem_km` | DOUBLE | Trecho em linha reta entre a sede e o nó mais próximo da rede (km) |
| `acesso_destino_km` | DOUBLE | Trecho em linha reta entre a rede e a unidade (km) |
| `sinuosidade` | DOUBLE | distancia_rodoviaria_km / linha reta até a MESMA unidade (1 = estrada reta); nula abaixo de 2 km de reta |
| `mesma_unidade` | BOOLEAN | A unidade mais próxima é a mesma pelos dois critérios |
| `faixa_linha_reta` | VARCHAR | Faixa de distância em linha reta |
| `faixa_rodoviaria` | VARCHAR | Faixa de distância rodoviária |
| `alerta_acesso` | BOOLEAN | Acesso à rede acima do limite: a distância rodoviária pode estar subestimada |
| `centroide_lat` | DOUBLE | Latitude do centroide (método antigo, mantido para o painel) |
| `centroide_lon` | DOUBLE | Longitude do centroide (método antigo) |
| `distancia_centroide_linha_reta_km` | DOUBLE | Distância em linha reta centroide -> unidade (método antigo do painel) |
| `pci_centroide_sigla` | VARCHAR | Unidade mais próxima do centroide em linha reta (método antigo) |
| `distancia_rodoviaria_capital_km` | DOUBLE | Distância rodoviária da sede até a sede de Florianópolis (km) |

## `geo.dim_municipios`

Dimensão única de municípios de SC: hierarquia regional, população, área e pontos de referência

Chave: `cod_ibge`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave de junção de todas as fontes) |
| `nome` | VARCHAR | Nome oficial (IBGE) |
| `nome_normalizado` | VARCHAR | Nome em maiúsculas, sem acento nem pontuação, para junção por nome |
| `uf_sigla` | VARCHAR | Sigla da UF |
| `cod_mesorregiao` | BIGINT | Código da mesorregião (divisão de 1989, ainda usada em bases antigas) |
| `mesorregiao` | VARCHAR | Mesorregião geográfica |
| `cod_microrregiao` | BIGINT | Código da microrregião |
| `microrregiao` | VARCHAR | Microrregião geográfica |
| `cod_regiao_intermediaria` | BIGINT | Código da região geográfica intermediária (IBGE 2017) |
| `regiao_intermediaria` | VARCHAR | Região geográfica intermediária (IBGE 2017); usada na previsão por região |
| `cod_regiao_imediata` | BIGINT | Código da região geográfica imediata (IBGE 2017) |
| `regiao_imediata` | VARCHAR | Região geográfica imediata (IBGE 2017) |
| `populacao_2022` | BIGINT | População residente, Censo 2022 (SIDRA 4714, variável 93) |
| `area_km2` | DOUBLE | Área territorial oficial em km² (API de Malhas do IBGE) |
| `densidade_hab_km2` | DOUBLE | Densidade demográfica, Censo 2022 (SIDRA 4714, variável 614) |
| `lat` | DOUBLE | Latitude de referência do município: a sede (OSM admin_centre); sem sede, o ponto interno |
| `lon` | DOUBLE | Longitude de referência do município (ver lat) |
| `origem_ponto` | VARCHAR | De onde vem lat/lon: sede_osm ou ponto_interno |
| `sede_lat` | DOUBLE | Latitude da sede municipal (nó admin_centre da relação do município no OSM) |
| `sede_lon` | DOUBLE | Longitude da sede municipal |
| `sede_dentro_municipio` | BOOLEAN | A sede cai dentro do polígono do município (conferência) |
| `centroide_lat` | DOUBLE | Latitude do centroide geométrico, calculado na malha de qualidade intermediária |
| `centroide_lon` | DOUBLE | Longitude do centroide geométrico |
| `centroide_ibge_lat` | DOUBLE | Latitude do centroide publicado pelo IBGE |
| `centroide_ibge_lon` | DOUBLE | Longitude do centroide publicado pelo IBGE |
| `desvio_centroide_km` | DOUBLE | Distância entre o centroide calculado e o publicado pelo IBGE (conferência) |
| `centroide_dentro_municipio` | BOOLEAN | O centroide cai dentro do polígono (falso em municípios côncavos) |
| `ponto_interno_lat` | DOUBLE | Latitude de um ponto garantidamente dentro do polígono |
| `ponto_interno_lon` | DOUBLE | Longitude do ponto interno |
| `bbox_lon_min` | DOUBLE | Retângulo envolvente: longitude mínima |
| `bbox_lon_max` | DOUBLE | Retângulo envolvente: longitude máxima |
| `bbox_lat_min` | DOUBLE | Retângulo envolvente: latitude mínima |
| `bbox_lat_max` | DOUBLE | Retângulo envolvente: latitude máxima |
| `perimetro_km` | DOUBLE | Perímetro do polígono (km) |
| `n_vizinhos` | INTEGER | Quantidade de municípios de SC que fazem divisa |
| `osm_relacao_id` | BIGINT | ID da relação do município no OpenStreetMap |
| `wikidata` | VARCHAR | Identificador Wikidata |

## `geo.ferrovias`

Trechos ferroviários do OpenStreetMap

Chave: `osm_id`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `osm_id` | BIGINT | ID do way no OSM |
| `situacao` | VARCHAR | em_operacao, desativada, abandonada ou preservada |
| `uso` | VARCHAR | main, industrial, tourism, freight |
| `servico` | VARCHAR | Ramal, pátio etc. |
| `nome` | VARCHAR | Nome |
| `operador` | VARCHAR | Operadora |
| `bitola_mm` | BIGINT | Bitola (mm) |
| `comprimento_km` | DOUBLE | Extensão (km) |
| `geom_wkt` | VARCHAR | Traçado em WKT |

## `geo.indicadores_transporte`

Indicadores de malha viária e transportes por município

Chave: `cod_ibge`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município |
| `km_rodovias` | DOUBLE | Extensão total de rodovias (classes coletadas) dentro do município (km) |
| `km_federal` | DOUBLE | Extensão de rodovias federais (BR) (km) |
| `km_estadual` | DOUBLE | Extensão de rodovias estaduais (SC) (km) |
| `km_sem_designacao` | DOUBLE | Extensão de vias principais sem designação BR/SC, em geral urbanas (km) |
| `km_pista_dupla` | DOUBLE | Extensão de vias expressas (motorway) e troncais (trunk) (km) |
| `densidade_viaria_km_km2` | DOUBLE | km de rodovia por km² de área |
| `km_por_mil_hab` | DOUBLE | km de rodovia por mil habitantes (Censo 2022) |
| `n_rodovias` | INTEGER | Quantidade de rodovias distintas (BR/SC) que passam pelo município |
| `rodovias` | VARCHAR | Lista das rodovias (BR/SC) que passam pelo município, ordenada |
| `tem_rodovia_federal` | BOOLEAN | Passa ao menos uma BR pelo município |
| `dist_sede_rodovia_federal_km` | DOUBLE | Distância em linha reta da sede ao traçado de BR mais próximo (km) |
| `km_ferrovia_operacao` | DOUBLE | Extensão de ferrovia em operação no município (km) |
| `km_ferrovia_total` | DOUBLE | Extensão ferroviária total, incluindo desativada e abandonada (km) |
| `n_aerodromos` | UINTEGER | Aeródromos no município (OSM) |
| `n_aeroportos_iata` | UINTEGER | Aeroportos com código IATA (voos regulares ou regionais) no município |
| `n_rodoviarias` | UINTEGER | Terminais rodoviários no município (OSM) |
| `n_terminais_balsa` | UINTEGER | Terminais de balsa no município (OSM) |
| `n_portos` | UINTEGER | Portos e áreas portuárias no município (OSM) |
| `aeroporto_iata_proximo` | VARCHAR | Aeroporto com código IATA mais próximo da sede |
| `dist_aeroporto_iata_km` | DOUBLE | Distância em linha reta da sede ao aeroporto IATA mais próximo (km) |

## `geo.malha_municipios`

Polígonos dos municípios em WKT (SIRGAS 2000): qualidade intermediária para análise, mínima para o painel

Chave: `cod_ibge`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE |
| `geom_wkt` | VARCHAR | Polígono, qualidade intermediária |
| `vertices` | BIGINT | Vértices do polígono |
| `area_calculada_km2` | DOUBLE | Área calculada do polígono (conferência; a oficial está em dim_municipios) |
| `geom_wkt_painel` | VARCHAR | Polígono, qualidade mínima (mapa do painel) |

## `geo.municipios_nomes`

Nome normalizado -> código IBGE, com os apelidos conferidos; use para ligar fontes que só trazem o nome

Chave: `nome_normalizado`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `nome_normalizado` | VARCHAR | Nome normalizado (ver pipeline.nucleo.texto.normalizar_nome) |
| `cod_ibge` | VARCHAR | Código IBGE |
| `nome_original` | VARCHAR | Grafia como aparece na fonte |
| `origem` | VARCHAR | oficial_ibge ou apelido |

## `geo.municipios_vizinhos`

Pares de municípios de SC que fazem divisa (nos dois sentidos)

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Município |
| `cod_ibge_vizinho` | VARCHAR | Município vizinho |
| `fronteira_km` | DOUBLE | Extensão da divisa (km) |

## `geo.recursos`

Recursos coletados pela fonte geo e periodicidade de atualização

Chave: `recurso`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Nome do recurso |
| `descricao` | VARCHAR | O que é |
| `periodicidade` | VARCHAR | Nome da periodicidade (ou personalizada, se veio de ttl_horas) |
| `ttl_horas` | DOUBLE | Validade da coleta (h); 0 = a cada execução |

## `geo.rodovias`

Trechos de rodovia do OpenStreetMap (motorway a secondary), com designação e jurisdição

Chave: `osm_id`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `osm_id` | BIGINT | ID do way no OSM |
| `classe` | VARCHAR | Classe OSM (highway) |
| `classe_base` | VARCHAR | Classe sem o sufixo _link |
| `hierarquia` | BIGINT | 1 motorway, 2 trunk, 3 primary, 4 secondary |
| `ligacao` | BOOLEAN | Alça ou acesso (_link) |
| `refs` | VARCHAR[] | Designações do trecho (ex.: BR-101, SC-401) |
| `ref_principal` | VARCHAR | Primeira designação |
| `jurisdicao` | VARCHAR | federal (BR), estadual (SC), outra ou sem_designacao |
| `nome` | VARCHAR | Nome da via |
| `pavimento` | VARCHAR | Superfície (tag surface) |
| `pavimentada` | BOOLEAN | Superfície pavimentada |
| `faixas` | BIGINT | Faixas |
| `velocidade_max_kmh` | BIGINT | Velocidade máxima sinalizada |
| `sentido_unico` | BOOLEAN | Mão única |
| `operador` | VARCHAR | Concessionária ou órgão |
| `pontos` | BIGINT | Vértices |
| `comprimento_km` | DOUBLE | Extensão geodésica (km) |
| `geom_wkt` | VARCHAR | Traçado em WKT |

## `geo.rodovias_municipio`

Extensão de cada rodovia dentro de cada município

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Município |
| `ref_principal` | VARCHAR | Designação |
| `jurisdicao` | VARCHAR | Jurisdição |
| `classe_base` | VARCHAR | Classe OSM |
| `extensao_km` | DOUBLE | Extensão dentro do município (km) |
| `trechos` | UINTEGER | Trechos OSM |

## `geo.transportes`

Aeródromos, rodoviárias, terminais de balsa e portos do OpenStreetMap, com o município

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `osm_tipo` | VARCHAR | node, way ou relation |
| `osm_id` | BIGINT | ID no OSM |
| `categoria` | VARCHAR | aerodromo, rodoviaria, terminal_balsa ou porto |
| `nome` | VARCHAR | Nome |
| `iata` | VARCHAR | Código IATA |
| `icao` | VARCHAR | Código ICAO |
| `tipo_aerodromo` | VARCHAR | public, private, military... |
| `operador` | VARCHAR | Operador |
| `lat` | DOUBLE | Latitude |
| `lon` | DOUBLE | Longitude |
| `cod_ibge` | VARCHAR | Município onde está |

## `geo.unidades_pci`

Unidades da Polícia Científica (levantamento da outra dupla) com a conferência das coordenadas

Chave: `slug`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `sigla` | VARCHAR | Sigla da unidade |
| `slug` | VARCHAR | Identificador no portal |
| `nome` | VARCHAR | Nome |
| `tipo` | VARCHAR | Superintendência ou Núcleo |
| `municipio_declarado` | VARCHAR | Município informado no levantamento |
| `cod_ibge_declarado` | VARCHAR | Código IBGE informado |
| `lat` | DOUBLE | Latitude |
| `lon` | DOUBLE | Longitude |
| `rodovia_principal` | VARCHAR | Rodovia de acesso informada |
| `url_oficial` | VARCHAR | Página da unidade |
| `cod_ibge_localizado` | VARCHAR | Município onde a coordenada realmente cai |
| `distancia_borda_km` | DOUBLE | Distância até o polígono do município declarado (0 = dentro) |
| `distancia_sede_km` | DOUBLE | Distância até a sede do município declarado |
| `acesso_rede_km` | DOUBLE | Distância até o nó mais próximo da malha rodoviária |
| `conferencia_coordenada` | VARCHAR | ok, na_divisa, municipio_divergente ou fora_de_sc |

## `geo.v_frescor`

Frescor de cada recurso: última coleta, última mudança, vencimento pela periodicidade

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Recurso coletado (ver config/fontes/geo.toml) |
| `descricao` | VARCHAR | O que o recurso traz |
| `periodicidade` | VARCHAR | Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades]) |
| `ttl_horas` | DOUBLE | Validade de uma coleta, em horas (0 = lido a cada execução) |
| `ultima_coleta` | TIMESTAMP WITH TIME ZONE | Última vez que a fonte foi consultada |
| `ultima_mudanca` | TIMESTAMP WITH TIME ZONE | Quando chegou o conteúdo vigente (última vez que ele mudou) |
| `referencia_fonte` | VARCHAR | Data de referência informada pela fonte (OSM: timestamp_osm_base) |
| `idade_horas` | DOUBLE | Horas desde a última coleta |
| `vence_em` | TIMESTAMP WITH TIME ZONE | Quando a coleta vence e o recurso volta a ser consultado |
| `situacao` | VARCHAR | em_dia, vencido, nunca_coletado ou a_cada_execucao |
| `hash_atual` | VARCHAR | Início do SHA-256 da versão vigente no bronze |

## `geo.v_municipios`

Uma linha por município: dimensão, indicadores de transporte e acessibilidade à PCI

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave de junção de todas as fontes) |
| `nome` | VARCHAR | Nome oficial (IBGE) |
| `nome_normalizado` | VARCHAR | Nome em maiúsculas, sem acento nem pontuação, para junção por nome |
| `uf_sigla` | VARCHAR | Sigla da UF |
| `cod_mesorregiao` | BIGINT | Código da mesorregião (divisão de 1989, ainda usada em bases antigas) |
| `mesorregiao` | VARCHAR | Mesorregião geográfica |
| `cod_microrregiao` | BIGINT | Código da microrregião |
| `microrregiao` | VARCHAR | Microrregião geográfica |
| `cod_regiao_intermediaria` | BIGINT | Código da região geográfica intermediária (IBGE 2017) |
| `regiao_intermediaria` | VARCHAR | Região geográfica intermediária (IBGE 2017); usada na previsão por região |
| `cod_regiao_imediata` | BIGINT | Código da região geográfica imediata (IBGE 2017) |
| `regiao_imediata` | VARCHAR | Região geográfica imediata (IBGE 2017) |
| `populacao_2022` | BIGINT | População residente, Censo 2022 (SIDRA 4714, variável 93) |
| `area_km2` | DOUBLE | Área territorial oficial em km² (API de Malhas do IBGE) |
| `densidade_hab_km2` | DOUBLE | Densidade demográfica, Censo 2022 (SIDRA 4714, variável 614) |
| `lat` | DOUBLE | Latitude de referência do município: a sede (OSM admin_centre); sem sede, o ponto interno |
| `lon` | DOUBLE | Longitude de referência do município (ver lat) |
| `origem_ponto` | VARCHAR | De onde vem lat/lon: sede_osm ou ponto_interno |
| `sede_lat` | DOUBLE | Latitude da sede municipal (nó admin_centre da relação do município no OSM) |
| `sede_lon` | DOUBLE | Longitude da sede municipal |
| `sede_dentro_municipio` | BOOLEAN | A sede cai dentro do polígono do município (conferência) |
| `centroide_lat` | DOUBLE | Latitude do centroide geométrico, calculado na malha de qualidade intermediária |
| `centroide_lon` | DOUBLE | Longitude do centroide geométrico |
| `centroide_ibge_lat` | DOUBLE | Latitude do centroide publicado pelo IBGE |
| `centroide_ibge_lon` | DOUBLE | Longitude do centroide publicado pelo IBGE |
| `desvio_centroide_km` | DOUBLE | Distância entre o centroide calculado e o publicado pelo IBGE (conferência) |
| `centroide_dentro_municipio` | BOOLEAN | O centroide cai dentro do polígono (falso em municípios côncavos) |
| `ponto_interno_lat` | DOUBLE | Latitude de um ponto garantidamente dentro do polígono |
| `ponto_interno_lon` | DOUBLE | Longitude do ponto interno |
| `bbox_lon_min` | DOUBLE | Retângulo envolvente: longitude mínima |
| `bbox_lon_max` | DOUBLE | Retângulo envolvente: longitude máxima |
| `bbox_lat_min` | DOUBLE | Retângulo envolvente: latitude mínima |
| `bbox_lat_max` | DOUBLE | Retângulo envolvente: latitude máxima |
| `perimetro_km` | DOUBLE | Perímetro do polígono (km) |
| `n_vizinhos` | INTEGER | Quantidade de municípios de SC que fazem divisa |
| `osm_relacao_id` | BIGINT | ID da relação do município no OpenStreetMap |
| `wikidata` | VARCHAR | Identificador Wikidata |
| `km_rodovias` | DOUBLE | Extensão total de rodovias (classes coletadas) dentro do município (km) |
| `km_federal` | DOUBLE | Extensão de rodovias federais (BR) (km) |
| `km_estadual` | DOUBLE | Extensão de rodovias estaduais (SC) (km) |
| `km_sem_designacao` | DOUBLE | Extensão de vias principais sem designação BR/SC, em geral urbanas (km) |
| `km_pista_dupla` | DOUBLE | Extensão de vias expressas (motorway) e troncais (trunk) (km) |
| `densidade_viaria_km_km2` | DOUBLE | km de rodovia por km² de área |
| `km_por_mil_hab` | DOUBLE | km de rodovia por mil habitantes (Censo 2022) |
| `n_rodovias` | INTEGER | Quantidade de rodovias distintas (BR/SC) que passam pelo município |
| `rodovias` | VARCHAR | Lista das rodovias (BR/SC) que passam pelo município, ordenada |
| `tem_rodovia_federal` | BOOLEAN | Passa ao menos uma BR pelo município |
| `dist_sede_rodovia_federal_km` | DOUBLE | Distância em linha reta da sede ao traçado de BR mais próximo (km) |
| `km_ferrovia_operacao` | DOUBLE | Extensão de ferrovia em operação no município (km) |
| `km_ferrovia_total` | DOUBLE | Extensão ferroviária total, incluindo desativada e abandonada (km) |
| `n_aerodromos` | UINTEGER | Aeródromos no município (OSM) |
| `n_aeroportos_iata` | UINTEGER | Aeroportos com código IATA (voos regulares ou regionais) no município |
| `n_rodoviarias` | UINTEGER | Terminais rodoviários no município (OSM) |
| `n_terminais_balsa` | UINTEGER | Terminais de balsa no município (OSM) |
| `n_portos` | UINTEGER | Portos e áreas portuárias no município (OSM) |
| `aeroporto_iata_proximo` | VARCHAR | Aeroporto com código IATA mais próximo da sede |
| `dist_aeroporto_iata_km` | DOUBLE | Distância em linha reta da sede ao aeroporto IATA mais próximo (km) |
| `pci_linha_reta_sigla` | VARCHAR | Unidade da PCI mais próxima em linha reta, a partir da sede |
| `pci_linha_reta_municipio` | VARCHAR | Município da unidade mais próxima em linha reta |
| `distancia_linha_reta_km` | DOUBLE | Distância geodésica sede -> unidade mais próxima (km) |
| `pci_rodoviaria_sigla` | VARCHAR | Unidade da PCI mais próxima pela malha rodoviária |
| `pci_rodoviaria_municipio` | VARCHAR | Município da unidade mais próxima pela malha rodoviária |
| `distancia_rodoviaria_km` | DOUBLE | Menor caminho pela malha rodoviária do OSM, incluindo os acessos (km) |
| `acesso_origem_km` | DOUBLE | Trecho em linha reta entre a sede e o nó mais próximo da rede (km) |
| `acesso_destino_km` | DOUBLE | Trecho em linha reta entre a rede e a unidade (km) |
| `sinuosidade` | DOUBLE | distancia_rodoviaria_km / linha reta até a MESMA unidade (1 = estrada reta); nula abaixo de 2 km de reta |
| `mesma_unidade` | BOOLEAN | A unidade mais próxima é a mesma pelos dois critérios |
| `faixa_linha_reta` | VARCHAR | Faixa de distância em linha reta |
| `faixa_rodoviaria` | VARCHAR | Faixa de distância rodoviária |
| `alerta_acesso` | BOOLEAN | Acesso à rede acima do limite: a distância rodoviária pode estar subestimada |
| `distancia_centroide_linha_reta_km` | DOUBLE | Distância em linha reta centroide -> unidade (método antigo do painel) |
| `pci_centroide_sigla` | VARCHAR | Unidade mais próxima do centroide em linha reta (método antigo) |
| `distancia_rodoviaria_capital_km` | DOUBLE | Distância rodoviária da sede até a sede de Florianópolis (km) |
