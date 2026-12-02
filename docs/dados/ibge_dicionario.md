# Dicionário de dados: esquema `ibge`

Gerado pelo pipeline; não edite à mão (as descrições ficam em `pipeline/fontes/ibge/gold.py`).

Base `data/database/grupo3.duckdb` (montada) ou `data/database/fontes/fonte_ibge.duckdb`. Município = `cod_ibge` (7 dígitos). População em habitantes; faixas etárias do SIDRA 9514.

| Tabela | Tipo | Linhas | Chave | Descrição |
| :--- | :--- | ---: | :--- | :--- |
| `ibge.censo_2022` | tabela | 295 | cod_ibge | População residente, área e densidade demográfica do Censo 2022 (SIDRA 4714) |
| `ibge.populacao_anual` | tabela | 6.767 | cod_ibge, ano | Série anual da população dos municípios de SC (Censo e estimativas IBGE) |
| `ibge.populacao_criancas_idosos` | tabela | 295 | cod_ibge, ano | População e percentual de crianças (0-14) e idosos (60+ e 65+) por município |
| `ibge.populacao_faixa_etaria` | tabela | 6.195 | cod_ibge, ano, cod_faixa | População por município e faixa etária no Censo 2022 (SIDRA 9514) |
| `ibge.recursos` | tabela | 3 | recurso | Recursos coletados pela fonte IBGE e periodicidade de atualização |
| `ibge.v_frescor` | visão |  |  | Frescor de cada recurso: última coleta, última mudança e vencimento |
| `ibge.v_populacao_municipio` | visão |  |  | Resumo demográfico por município: Censo 2022, última estimativa e crianças/idosos |

## `ibge.censo_2022`

População residente, área e densidade demográfica do Censo 2022 (SIDRA 4714)

Chave: `cod_ibge`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município (7 dígitos) |
| `nome_municipio` | VARCHAR | Nome oficial do município no IBGE |
| `nome_normalizado` | VARCHAR | Nome em maiúsculas sem acento para junção |
| `ano` | BIGINT | Ano de referência da população |
| `populacao` | BIGINT | População residente (habitantes) |
| `area_km2` | DOUBLE | Área territorial em km² (SIDRA 4714, variável 6318) |
| `densidade_hab_km2` | DOUBLE | Densidade demográfica (SIDRA 4714, variável 614) |

## `ibge.populacao_anual`

Série anual da população dos municípios de SC (Censo e estimativas IBGE)

Chave: `cod_ibge, ano`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município (7 dígitos) |
| `nome_municipio` | VARCHAR | Nome oficial do município no IBGE |
| `nome_normalizado` | VARCHAR | Nome em maiúsculas sem acento para junção |
| `ano` | BIGINT | Ano de referência da população |
| `populacao` | BIGINT | População residente (habitantes) |
| `origem` | VARCHAR | Origem do dado: censo ou estimativa |

## `ibge.populacao_criancas_idosos`

População e percentual de crianças (0-14) e idosos (60+ e 65+) por município

Chave: `cod_ibge, ano`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município |
| `nome_municipio` | VARCHAR | Nome oficial do município no IBGE |
| `nome_normalizado` | VARCHAR | Nome em maiúsculas sem acento para junção |
| `ano` | BIGINT | Ano de referência do Censo |
| `populacao_total` | BIGINT | População residente total do município |
| `populacao_criancas` | BIGINT | População de crianças de 0 a 14 anos |
| `populacao_adultos` | BIGINT | População de 15 a 59 anos |
| `populacao_idosos` | BIGINT | População de idosos com 60 anos ou mais |
| `populacao_idosos_65_mais` | BIGINT | População de idosos com 65 anos ou mais |
| `pct_criancas` | DOUBLE | Percentual de crianças sobre a população total |
| `pct_idosos` | DOUBLE | Percentual de idosos 60+ sobre a população total |
| `pct_idosos_65_mais` | DOUBLE | Percentual de idosos 65+ sobre a população total |

## `ibge.populacao_faixa_etaria`

População por município e faixa etária no Censo 2022 (SIDRA 9514)

Chave: `cod_ibge, ano, cod_faixa`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município |
| `nome_municipio` | VARCHAR | Nome oficial do município no IBGE |
| `ano` | BIGINT | Ano de referência do Censo |
| `cod_faixa` | BIGINT | Código da faixa etária na classificação 287 do SIDRA |
| `faixa_etaria` | VARCHAR | Descrição da faixa etária |
| `grupo_etario` | VARCHAR | Grupo: criança, adulto, idoso ou outro |
| `idoso_65_mais` | BOOLEAN | Indica a faixa etária de 65 anos ou mais |
| `populacao` | BIGINT | População residente na faixa etária |

## `ibge.recursos`

Recursos coletados pela fonte IBGE e periodicidade de atualização

Chave: `recurso`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Nome do recurso |
| `descricao` | VARCHAR | Descrição |
| `periodicidade` | VARCHAR | Periodicidade de atualização |
| `ttl_horas` | DOUBLE | Validade da coleta em horas (0 = a cada execução) |

## `ibge.v_frescor`

Frescor de cada recurso: última coleta, última mudança e vencimento

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Recurso coletado |
| `descricao` | VARCHAR | Descrição do recurso |
| `periodicidade` | VARCHAR | Periodicidade de atualização |
| `ttl_horas` | DOUBLE | Validade da coleta em horas (0 = a cada execução) |
| `ultima_coleta` | TIMESTAMP WITH TIME ZONE | Última consulta à fonte |
| `ultima_mudanca` | TIMESTAMP WITH TIME ZONE | Quando chegou o conteúdo vigente |
| `referencia_fonte` | VARCHAR | Último ano de referência disponível |
| `idade_horas` | DOUBLE | Horas desde a última consulta |
| `vence_em` | TIMESTAMP WITH TIME ZONE | Quando a coleta vence |
| `situacao` | VARCHAR | Situação da coleta |
| `hash_atual` | VARCHAR | Início do SHA-256 da versão vigente no bronze |

## `ibge.v_populacao_municipio`

Resumo demográfico por município: Censo 2022, última estimativa e crianças/idosos

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município |
| `nome_municipio` | VARCHAR | Nome oficial do município no IBGE |
| `nome_normalizado` | VARCHAR | Nome em maiúsculas sem acento para junção |
| `ano` | BIGINT | Ano de referência do Censo |
| `populacao_total` | BIGINT | População residente total do município |
| `populacao_criancas` | BIGINT | População de crianças de 0 a 14 anos |
| `populacao_adultos` | BIGINT | População de 15 a 59 anos |
| `populacao_idosos` | BIGINT | População de idosos com 60 anos ou mais |
| `populacao_idosos_65_mais` | BIGINT | População de idosos com 65 anos ou mais |
| `pct_criancas` | DOUBLE | Percentual de crianças sobre a população total |
| `pct_idosos` | DOUBLE | Percentual de idosos 60+ sobre a população total |
| `pct_idosos_65_mais` | DOUBLE | Percentual de idosos 65+ sobre a população total |
| `ano_ultima_estimativa` | BIGINT |  |
| `populacao_ultima_estimativa` | BIGINT |  |
