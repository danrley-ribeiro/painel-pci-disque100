# Dicionário de dados: esquema `tabnet_dive`

Gerado pelo pipeline; não edite à mão (as descrições ficam em `pipeline/fontes/tabnet_dive/gold.py`).

Base `data/database/grupo3.duckdb` (montada) ou `data/database/fontes/fonte_tabnet_dive.duckdb`. Município = `cod_ibge` (7 dígitos). Idade em anos; grupo etário: criança 0 a 11, adolescente 12 a 17, adulto 18 a 59, idoso 60 ou mais.

| Tabela | Tipo | Linhas | Chave | Descrição |
| :--- | :--- | ---: | :--- | :--- |
| `tabnet_dive.cobertura_mensal` | tabela | 18 | ano, grupo_etario | Anos e grupos consultados na coleta mensal; não garante a completude da publicação |
| `tabnet_dive.conferencia_mensal` | tabela | 3.710 |  | Consulta mensal x consulta anual da mesma coleta, antes da quarentena |
| `tabnet_dive.conferencia_totais` | tabela | 59 |  | Soma carregada x linha Total do TABNET, por ano e tipo; diferença > 0 = linhas em quarentena |
| `tabnet_dive.notificacoes` | tabela | 17.668 | cod_ibge, ano, tipo_violencia, grupo_etario | Notificações de violência por município de residência, ano, grupo etário e tipo |
| `tabnet_dive.notificacoes_idade` | tabela | 82.147 |  | Notificações de violência por idade simples |
| `tabnet_dive.notificacoes_mensais` | tabela | 14.976 | cod_ibge, ano, mes, grupo_etario | Notificações SINAN por município de residência, ano, mês da notificação e grupo etário |
| `tabnet_dive.recursos` | tabela | 12 |  | Recursos coletados e periodicidade de atualização |
| `tabnet_dive.v_frescor` | visão |  |  | Frescor de cada ano: última coleta, última mudança, vencimento pela periodicidade |

## `tabnet_dive.cobertura_mensal`

Anos e grupos consultados na coleta mensal; não garante a completude da publicação

Chave: `ano, grupo_etario`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `ano` | INTEGER | Ano da notificação; o ano em curso é provisório |
| `grupo_etario` | VARCHAR | crianca (0 a 11), adolescente (12 a 17) ou idoso (60 ou mais); grupos disjuntos |
| `consultado_em` | VARCHAR | Última verificação da resposta bronze usada; não prova a disponibilidade histórica |
| `bronze_sha256` | VARCHAR | SHA-256 do pacote de respostas originais |
| `referencia_temporal` | VARCHAR | mes_notificacao; nunca o mês da ocorrência |

## `tabnet_dive.conferencia_mensal`

Consulta mensal x consulta anual da mesma coleta, antes da quarentena

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município de residência; nulo na linha do site e no município ignorado |
| `municipio` | VARCHAR | Nome do município como vem no TABNET, ou 'Total' na linha do site |
| `ano` | INTEGER | Ano da notificação; o ano em curso é provisório |
| `grupo_etario` | VARCHAR | crianca (0 a 11), adolescente (12 a 17) ou idoso (60 ou mais); grupos disjuntos |
| `escopo` | VARCHAR | site (linha Total do TABNET) ou municipio; conferências alternativas, não somar |
| `total_mensal` | BIGINT | Soma dos meses da consulta do grupo, antes de tirar o município ignorado |
| `total_anual` | BIGINT | Soma por idade da consulta anual sem filtro de tipo, na mesma coleta |
| `diferenca` | BIGINT | Mensal menos anual; diferente de zero interrompe a carga |

## `tabnet_dive.conferencia_totais`

Soma carregada x linha Total do TABNET, por ano e tipo; diferença > 0 = linhas em quarentena

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `ano` | INTEGER | Ano do arquivo do TABNET (ano da notificação) |
| `tipo_violencia` | VARCHAR | Tipo de violência marcado na ficha; 'total' = todas as notificações. Os tipos se sobrepõem |
| `total_tipo_site` | BIGINT | Total mostrado pelo TABNET |
| `total_carregado` | BIGINT | Soma dos casos carregados nesta tabela |
| `diferenca` | BIGINT | Total do site menos o carregado (linhas sem município reconhecido) |

## `tabnet_dive.notificacoes`

Notificações de violência por município de residência, ano, grupo etário e tipo

Chave: `cod_ibge, ano, tipo_violencia, grupo_etario`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município de residência, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome do município como vem no TABNET |
| `ano` | INTEGER | Ano do arquivo do TABNET (ano da notificação) |
| `tipo_violencia` | VARCHAR | Tipo de violência marcado na ficha; 'total' = todas as notificações. Os tipos se sobrepõem |
| `grupo_etario` | VARCHAR | crianca (0 a 11), adolescente (12 a 17), adulto (18 a 59), idoso (60 ou mais) ou ignorado |
| `casos` | BIGINT | Notificações de violência (SINAN). Linhas sem caso não existem: ausência = zero |

## `tabnet_dive.notificacoes_idade`

Notificações de violência por idade simples

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município de residência, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome do município como vem no TABNET |
| `ano` | INTEGER | Ano do arquivo do TABNET (ano da notificação) |
| `tipo_violencia` | VARCHAR | Tipo de violência marcado na ficha; 'total' = todas as notificações. Os tipos se sobrepõem |
| `grupo_etario` | VARCHAR | crianca (0 a 11), adolescente (12 a 17), adulto (18 a 59), idoso (60 ou mais) ou ignorado |
| `idade` | INTEGER | Idade simples em anos; 80 = 80 anos ou mais; nula se em branco |
| `casos` | BIGINT | Notificações de violência (SINAN). Linhas sem caso não existem: ausência = zero |

## `tabnet_dive.notificacoes_mensais`

Notificações SINAN por município de residência, ano, mês da notificação e grupo etário

Chave: `cod_ibge, ano, mes, grupo_etario`.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `cod_ibge` | VARCHAR | Código IBGE do município de residência, 7 dígitos (chave para geo.dim_municipios) |
| `municipio` | VARCHAR | Nome do município como vem no TABNET |
| `ano` | INTEGER | Ano da notificação; o ano em curso é provisório |
| `mes` | INTEGER | Mês da notificação, 1 a 12; não é o mês da ocorrência |
| `grupo_etario` | VARCHAR | crianca (0 a 11), adolescente (12 a 17) ou idoso (60 ou mais); grupos disjuntos |
| `casos` | BIGINT | Notificações SINAN sem filtro de tipo. Linhas sem caso não existem: ausência = zero. Não somar com denúncias do Disque 100 |

## `tabnet_dive.recursos`

Recursos coletados e periodicidade de atualização

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Recurso coletado (notificacoes_<ano> ou mensal_<ano>) |
| `descricao` | VARCHAR | O que o recurso traz |
| `periodicidade` | VARCHAR | Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades]) |
| `ttl_horas` | DOUBLE | Validade de uma coleta, em horas |

## `tabnet_dive.v_frescor`

Frescor de cada ano: última coleta, última mudança, vencimento pela periodicidade

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `recurso` | VARCHAR | Recurso coletado (notificacoes_<ano> ou mensal_<ano>) |
| `descricao` | VARCHAR | O que o recurso traz |
| `periodicidade` | VARCHAR | Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades]) |
| `ttl_horas` | DOUBLE | Validade de uma coleta, em horas |
| `ultima_coleta` | TIMESTAMP WITH TIME ZONE | Última vez que o TABNET foi consultado |
| `ultima_mudanca` | TIMESTAMP WITH TIME ZONE | Quando chegou o conteúdo vigente (última vez que ele mudou) |
| `referencia_fonte` | VARCHAR | Data de referência informada pela fonte (o TABNET não informa) |
| `idade_horas` | DOUBLE | Horas desde a última coleta |
| `vence_em` | TIMESTAMP WITH TIME ZONE | Quando a coleta vence e o ano volta a ser consultado |
| `situacao` | VARCHAR | em_dia, vencido, nunca_coletado ou a_cada_execucao |
| `hash_atual` | VARCHAR | Início do SHA-256 da versão vigente no bronze |
