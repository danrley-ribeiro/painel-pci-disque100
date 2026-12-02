# Dicionário de dados: esquema `conexis_antenas`

Gerado pelo pipeline; não edite à mão (as descrições ficam em `pipeline/fontes/conexis_antenas/gold.py`).

Base `data/database/grupo3.duckdb` (montada) ou `data/database/fontes/fonte_conexis_antenas.duckdb`. Município = `cod_ibge` (7 dígitos). Latitude e longitude em grau decimal (S e W negativos). Há uma linha por operadora e estação, sem raio de alcance: mede a presença de infraestrutura (operadoras e antenas 4G/5G no município), não a área efetivamente coberta.

| Tabela | Tipo | Linhas | Chave | Descrição |
| :--- | :--- | ---: | :--- | :--- |
| `conexis_antenas.cobertura_municipio` | tabela | 295 | cod_ibge | Cobertura de telefonia móvel por município (antenas, operadoras, tecnologias) cruzada com o isolamento (distância pela estrada até a Polícia Científica) |
| `conexis_antenas.conferencia_totais` | tabela | 1 |  | ERBs de SC carregadas x total de SC no resumo da planilha |
| `conexis_antenas.erbs` | tabela | 5.039 | num_estacao | Antenas (ERBs) de telefonia móvel de SC, uma linha por operadora e estação |
| `conexis_antenas.erbs_operadora_municipio` | tabela | 1.002 | cod_ibge, operadora | Antenas por município e operadora, com a tecnologia |
| `conexis_antenas.recursos` | tabela | 1 |  | Recursos coletados e periodicidade de atualização |
| `conexis_antenas.resumo_brasil` | tabela | 43 |  | Contexto nacional: ERBs por UF, empresa e tecnologia (primeira aba da planilha) |
| `conexis_antenas.v_frescor` | visão |  |  | Frescor de cada recurso: última coleta, mudança e vencimento |
| `conexis_antenas.v_isolados_baixa_cobertura` | visão |  |  | Municípios isolados (mais de 50 km da PCI por estrada) e com cobertura de dados móveis baixa ou inexistente |

## `conexis_antenas.cobertura_municipio`

Cobertura de telefonia móvel por município (antenas, operadoras, tecnologias) cruzada com o isolamento (distância pela estrada até a Polícia Científica)

Chave: `cod_ibge`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome oficial do município (IBGE) |
| `regiao_intermediaria` | VARCHAR | Região geográfica intermediária (IBGE 2017) |
| `populacao_2022` | BIGINT | População residente, Censo 2022 |
| `area_km2` | DOUBLE | Área do município em km² |
| `erbs` | BIGINT | Antenas no município (uma linha por operadora e estação) |
| `operadoras` | BIGINT | Quantas operadoras têm antena no município |
| `lista_operadoras` | VARCHAR | Operadoras com antena no município |
| `erbs_2g` | BIGINT | Antenas com 2G |
| `erbs_3g` | BIGINT | Antenas com 3G |
| `erbs_4g` | BIGINT | Antenas com 4G |
| `erbs_5g` | BIGINT | Antenas com 5G |
| `erbs_dados` | BIGINT | Antenas com 4G ou 5G (as que servem para envio de laudos em campo) |
| `operadoras_dados` | BIGINT | Operadoras com pelo menos uma antena 4G ou 5G no município |
| `operadoras_5g` | BIGINT | Operadoras com pelo menos uma antena 5G no município |
| `erbs_por_100km2` | DOUBLE | Antenas por 100 km² |
| `erbs_por_10mil_hab` | DOUBLE | Antenas por 10 mil habitantes |
| `cobertura` | VARCHAR | sem_dados_moveis (nenhuma antena 4G/5G), baixa (poucas operadoras ou antenas 4G/5G) ou adequada |
| `distancia_rodoviaria_km` | DOUBLE | Distância pela estrada da sede do município até a unidade da Polícia Científica mais próxima (geo.acessibilidade_pci) |
| `pci_rodoviaria_municipio` | VARCHAR | Município da unidade da Polícia Científica mais próxima pela estrada |
| `isolado` | BOOLEAN | Distância pela estrada até a PCI acima do limite (config: cobertura.isolado_acima_km) |
| `situacao` | VARCHAR | isolado_e_baixa_cobertura, isolado, baixa_cobertura ou sem_alerta |

## `conexis_antenas.conferencia_totais`

ERBs de SC carregadas x total de SC no resumo da planilha

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `conferencia` | VARCHAR | O que foi conferido |
| `total_planilha` | BIGINT | Total no resumo da planilha |
| `total_carregado` | BIGINT | ERBs carregadas na tabela erbs |
| `diferenca` | BIGINT | Planilha menos carregado |

## `conexis_antenas.erbs`

Antenas (ERBs) de telefonia móvel de SC, uma linha por operadora e estação

Chave: `num_estacao`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `num_estacao` | VARCHAR | Número da estação (ERB) na Anatel |
| `operadora` | VARCHAR | Operadora (CLARO, TIM, VIVO, UNIFIQUE, ...) |
| `operadora_original` | VARCHAR | Nome da empresa como vem na planilha |
| `endereco` | VARCHAR | Endereço da estação |
| `uf` | VARCHAR | Sigla da UF |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome do município na planilha |
| `latitude` | DOUBLE | Latitude em grau decimal (S negativo), mesmo padrão de geo.dim_municipios |
| `longitude` | DOUBLE | Longitude em grau decimal (W negativo), mesmo padrão de geo.dim_municipios |
| `latitude_dms` | VARCHAR | Latitude como veio (graus, minutos e segundos colados, ex.: 26S5303) |
| `longitude_dms` | VARCHAR | Longitude como veio (ex.: 49W0500) |
| `tem_2g` | BOOLEAN | A estação tem 2G |
| `tem_3g` | BOOLEAN | A estação tem 3G |
| `tem_4g` | BOOLEAN | A estação tem 4G |
| `tem_5g` | BOOLEAN | A estação tem 5G |
| `total_uf_site` | BIGINT | Total de ERBs de SC no resumo da planilha (conferência) |
| `tecnologia_maxima` | VARCHAR | Melhor tecnologia da estação: 5G, 4G, 3G ou 2G |
| `dentro_do_municipio` | BOOLEAN | Coordenada dentro do retângulo do município (geo.dim_municipios), com folga de 0,02 grau; falso = coordenada suspeita |

## `conexis_antenas.erbs_operadora_municipio`

Antenas por município e operadora, com a tecnologia

Chave: `cod_ibge, operadora`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave para geo.dim_municipios) |
| `operadora` | VARCHAR | Operadora (CLARO, TIM, VIVO, UNIFIQUE, ...) |
| `erbs` | BIGINT | Antenas da operadora no município |
| `erbs_2g` | BIGINT | Com 2G |
| `erbs_3g` | BIGINT | Com 3G |
| `erbs_4g` | BIGINT | Com 4G |
| `erbs_5g` | BIGINT | Com 5G |

## `conexis_antenas.recursos`

Recursos coletados e periodicidade de atualização

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Recurso |
| `descricao` | VARCHAR | O que traz |
| `periodicidade` | VARCHAR | Periodicidade |
| `ttl_horas` | DOUBLE | Validade (h) |

## `conexis_antenas.resumo_brasil`

Contexto nacional: ERBs por UF, empresa e tecnologia (primeira aba da planilha)

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `dimensao` | VARCHAR | uf, empresa ou tecnologia |
| `rotulo` | VARCHAR | Valor da dimensão (ou Total) |
| `estacoes` | BIGINT | ERBs |
| `mes_referencia` | VARCHAR | Mês de referência da planilha |

## `conexis_antenas.v_frescor`

Frescor de cada recurso: última coleta, mudança e vencimento

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Recurso coletado (ver config/fontes/conexis_antenas.toml) |
| `descricao` | VARCHAR | O que o recurso traz |
| `periodicidade` | VARCHAR | Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades]) |
| `ttl_horas` | DOUBLE | Validade de uma coleta, em horas |
| `ultima_coleta` | TIMESTAMP WITH TIME ZONE | Última vez que o site foi consultado |
| `ultima_mudanca` | TIMESTAMP WITH TIME ZONE | Quando chegou o conteúdo vigente (última vez que ele mudou) |
| `referencia_fonte` | VARCHAR | Mês de referência informado pelo site (Atualizado em), AAAA-MM |
| `idade_horas` | DOUBLE | Horas desde a última coleta |
| `vence_em` | TIMESTAMP WITH TIME ZONE | Quando a coleta vence e o recurso volta a ser consultado |
| `situacao` | VARCHAR | em_dia, vencido, nunca_coletado ou a_cada_execucao |
| `hash_atual` | VARCHAR | Início do SHA-256 da versão vigente no bronze |

## `conexis_antenas.v_isolados_baixa_cobertura`

Municípios isolados (mais de 50 km da PCI por estrada) e com cobertura de dados móveis baixa ou inexistente

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome oficial do município (IBGE) |
| `regiao_intermediaria` | VARCHAR | Região geográfica intermediária (IBGE 2017) |
| `populacao_2022` | BIGINT | População residente, Censo 2022 |
| `distancia_rodoviaria_km` | DOUBLE | Distância pela estrada da sede do município até a unidade da Polícia Científica mais próxima (geo.acessibilidade_pci) |
| `pci_rodoviaria_municipio` | VARCHAR | Município da unidade da Polícia Científica mais próxima pela estrada |
| `erbs` | BIGINT | Antenas no município (uma linha por operadora e estação) |
| `operadoras` | BIGINT | Quantas operadoras têm antena no município |
| `operadoras_dados` | BIGINT | Operadoras com pelo menos uma antena 4G ou 5G no município |
| `erbs_dados` | BIGINT | Antenas com 4G ou 5G (as que servem para envio de laudos em campo) |
| `cobertura` | VARCHAR | sem_dados_moveis (nenhuma antena 4G/5G), baixa (poucas operadoras ou antenas 4G/5G) ou adequada |
| `lista_operadoras` | VARCHAR | Operadoras com antena no município |
