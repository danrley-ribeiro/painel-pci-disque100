# Dicionário de dados: esquema `anatel_cobertura`

Gerado pelo pipeline; não edite à mão (as descrições ficam em `pipeline/fontes/anatel_cobertura/gold.py`).

Base `data/database/grupo3.duckdb` (montada) ou `data/database/fontes/fonte_anatel_cobertura.duckdb`. Município = `cod_ibge` (7 dígitos). Percentuais de 0 a 100. Cobertura estimada pela Anatel (sistema Mosaico, modelo de propagação ITU-R P.1812) a partir das estações licenciadas; não é medição em campo. Pode haver ponto sem sinal dentro da área coberta.

| Tabela | Tipo | Linhas | Chave | Descrição |
| :--- | :--- | ---: | :--- | :--- |
| `anatel_cobertura.cobertura_municipio` | tabela | 295 | cod_ibge | Cobertura de telefonia móvel por município (4G/5G e qualquer tecnologia) cruzada com o isolamento (distância pela estrada até a Polícia Científica) |
| `anatel_cobertura.cobertura_operadora_municipio` | tabela | 18.880 | cod_ibge, tecnologia, operadora | Cobertura móvel estimada pela Anatel por município, tecnologia e operadora (% de área, moradores e domicílios) |
| `anatel_cobertura.recursos` | tabela | 1 |  | Recursos coletados e periodicidade de atualização |
| `anatel_cobertura.v_frescor` | visão |  |  | Frescor de cada recurso: última coleta, mudança e vencimento |
| `anatel_cobertura.v_isolados_baixa_cobertura` | visão |  |  | Municípios isolados (mais de 50 km da PCI pela estrada) e com cobertura 4G/5G baixa ou crítica, os críticos primeiro |

## `anatel_cobertura.cobertura_municipio`

Cobertura de telefonia móvel por município (4G/5G e qualquer tecnologia) cruzada com o isolamento (distância pela estrada até a Polícia Científica)

Chave: `cod_ibge`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome oficial do município (IBGE) |
| `regiao_intermediaria` | VARCHAR | Região geográfica intermediária (IBGE 2017) |
| `populacao_2022` | BIGINT | População residente, Censo 2022 (geo.dim_municipios) |
| `area_km2` | DOUBLE | Área do município em km² (geo.dim_municipios) |
| `periodo` | VARCHAR | Trimestre de referência da estimativa, AAAA-MM |
| `moradores_4g5g_pct` | DOUBLE | % dos moradores com sinal 4G ou 5G de alguma operadora (o que serve para envio de laudos) |
| `area_4g5g_pct` | DOUBLE | % da área com sinal 4G ou 5G de alguma operadora (alcance em zona rural, longe da sede) |
| `domicilios_4g5g_pct` | DOUBLE | % dos domicílios com sinal 4G ou 5G de alguma operadora |
| `moradores_5g_pct` | DOUBLE | % dos moradores com sinal 5G |
| `moradores_qualquer_pct` | DOUBLE | % dos moradores com sinal de qualquer tecnologia (2G a 5G): ao menos voz |
| `area_qualquer_pct` | DOUBLE | % da área com sinal de qualquer tecnologia (2G a 5G) |
| `area_sem_sinal_km2` | DOUBLE | Área sem sinal de nenhuma tecnologia, em km² |
| `moradores_sem_4g5g` | BIGINT | Moradores estimados sem sinal 4G/5G (moradores x (1 - cobertura)) |
| `operadoras_atendem` | BIGINT | Operadoras que cobrem com 4G/5G ao menos o limite de moradores do TOML (cobertura.operadora_atende_moradores_pct) |
| `melhor_operadora` | VARCHAR | Operadora com a maior cobertura 4G/5G de moradores no município |
| `melhor_operadora_moradores_pct` | DOUBLE | % dos moradores com 4G/5G da melhor operadora |
| `lista_operadoras_4g5g` | VARCHAR | Operadoras com algum sinal 4G/5G no município, da maior para a menor cobertura de moradores |
| `cobertura` | VARCHAR | critica, baixa ou adequada (limites de moradores e área com 4G/5G em config/fontes/anatel_cobertura.toml) |
| `distancia_rodoviaria_km` | DOUBLE | Distância pela estrada da sede do município até a unidade da Polícia Científica mais próxima (geo.acessibilidade_pci) |
| `pci_rodoviaria_municipio` | VARCHAR | Município da unidade da Polícia Científica mais próxima pela estrada |
| `isolado` | BOOLEAN | Distância pela estrada até a PCI acima do limite (cobertura.isolado_acima_km) |
| `situacao` | VARCHAR | isolado_e_baixa_cobertura (cobertura baixa ou crítica), isolado, baixa_cobertura ou sem_alerta |

## `anatel_cobertura.cobertura_operadora_municipio`

Cobertura móvel estimada pela Anatel por município, tecnologia e operadora (% de área, moradores e domicílios)

Chave: `cod_ibge, tecnologia, operadora`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome do município como vem na Anatel |
| `periodo` | VARCHAR | Trimestre de referência da estimativa, AAAA-MM |
| `tecnologia` | VARCHAR | 2G, 3G, 4G, 5G ou as uniões 4G5G, 3G4G5G e Todas |
| `operadora` | VARCHAR | Operadora (CLARO, TIM, VIVO, UNIFIQUE, ...); Todas = união das operadoras, não a soma |
| `area_coberta_pct` | DOUBLE | % da área do município coberta (estimativa da Anatel) |
| `moradores_cobertos_pct` | DOUBLE | % dos moradores cobertos (setores censitários do Censo 2022) |
| `domicilios_cobertos_pct` | DOUBLE | % dos domicílios cobertos |
| `area_km2` | DOUBLE | Área do município em km² (Anatel) |
| `moradores` | BIGINT | Moradores do município usados pela Anatel (Censo 2022) |
| `domicilios` | BIGINT | Domicílios do município usados pela Anatel |

## `anatel_cobertura.recursos`

Recursos coletados e periodicidade de atualização

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Recurso |
| `descricao` | VARCHAR | O que traz |
| `periodicidade` | VARCHAR | Periodicidade |
| `ttl_horas` | DOUBLE | Validade (h) |

## `anatel_cobertura.v_frescor`

Frescor de cada recurso: última coleta, mudança e vencimento

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Recurso coletado (ver config/fontes/anatel_cobertura.toml) |
| `descricao` | VARCHAR | O que o recurso traz |
| `periodicidade` | VARCHAR | Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades]) |
| `ttl_horas` | DOUBLE | Validade de uma coleta, em horas |
| `ultima_coleta` | TIMESTAMP WITH TIME ZONE | Última vez que a Anatel foi consultada |
| `ultima_mudanca` | TIMESTAMP WITH TIME ZONE | Quando chegou o conteúdo vigente (última vez que ele mudou) |
| `referencia_fonte` | VARCHAR | Trimestre do arquivo municipal mais recente no ZIP, AAAA-MM |
| `idade_horas` | DOUBLE | Horas desde a última coleta |
| `vence_em` | TIMESTAMP WITH TIME ZONE | Quando a coleta vence e o recurso volta a ser consultado |
| `situacao` | VARCHAR | em_dia, vencido, nunca_coletado ou a_cada_execucao |
| `hash_atual` | VARCHAR | Início do SHA-256 da versão vigente no bronze |

## `anatel_cobertura.v_isolados_baixa_cobertura`

Municípios isolados (mais de 50 km da PCI pela estrada) e com cobertura 4G/5G baixa ou crítica, os críticos primeiro

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome oficial do município (IBGE) |
| `regiao_intermediaria` | VARCHAR | Região geográfica intermediária (IBGE 2017) |
| `populacao_2022` | BIGINT | População residente, Censo 2022 (geo.dim_municipios) |
| `distancia_rodoviaria_km` | DOUBLE | Distância pela estrada da sede do município até a unidade da Polícia Científica mais próxima (geo.acessibilidade_pci) |
| `pci_rodoviaria_municipio` | VARCHAR | Município da unidade da Polícia Científica mais próxima pela estrada |
| `cobertura` | VARCHAR | critica, baixa ou adequada (limites de moradores e área com 4G/5G em config/fontes/anatel_cobertura.toml) |
| `moradores_4g5g_pct` | DOUBLE | % dos moradores com sinal 4G ou 5G de alguma operadora (o que serve para envio de laudos) |
| `area_4g5g_pct` | DOUBLE | % da área com sinal 4G ou 5G de alguma operadora (alcance em zona rural, longe da sede) |
| `moradores_qualquer_pct` | DOUBLE | % dos moradores com sinal de qualquer tecnologia (2G a 5G): ao menos voz |
| `area_qualquer_pct` | DOUBLE | % da área com sinal de qualquer tecnologia (2G a 5G) |
| `moradores_sem_4g5g` | BIGINT | Moradores estimados sem sinal 4G/5G (moradores x (1 - cobertura)) |
| `operadoras_atendem` | BIGINT | Operadoras que cobrem com 4G/5G ao menos o limite de moradores do TOML (cobertura.operadora_atende_moradores_pct) |
| `melhor_operadora` | VARCHAR | Operadora com a maior cobertura 4G/5G de moradores no município |
| `melhor_operadora_moradores_pct` | DOUBLE | % dos moradores com 4G/5G da melhor operadora |
| `lista_operadoras_4g5g` | VARCHAR | Operadoras com algum sinal 4G/5G no município, da maior para a menor cobertura de moradores |
| `periodo` | VARCHAR | Trimestre de referência da estimativa, AAAA-MM |
