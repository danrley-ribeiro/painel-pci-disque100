# Fonte tabnet_dive (#47, #48, #53)

Notificações de violência doméstica, sexual e outras do TABNET da DIVE/SC
(base SINAN), de 2021 até o ano corrente, por município de residência em SC.

## Rodar

```bash
python -m pipeline tabnet_dive            # atualiza (só o que venceu)
python -m pipeline tabnet_dive --forcar   # baixa tudo de novo
python -m pipeline tabnet_dive --observar # fica rodando e atualiza sozinho
python -m pipeline montar                 # leva para a base de trabalho grupo3.duckdb
```

Grava em `data/database/fontes/fonte_tabnet_dive.duckdb`, esquema `tabnet_dive`.
A coleta inteira leva cerca de 1,5 minuto (14 consultas por ano, com pausa de 1 s).

## Automação

- Dois recursos por ano, criados de `ano_inicial` (2021) até o ano corrente:
  `notificacoes_<ano>` (município x idade, por tipo) e `mensal_<ano>` (município x
  mês da notificação, por grupo etário, #53). **O ano novo entra sozinho**, sem
  editar nada.
- O ano corrente é consultado todo dia; os anteriores, todo mês (recebem
  notificações tardias). Mudar em `config/fontes/tabnet_dive.toml`.
- Se a DIVE ainda não publicou o arquivo do ano (virada de ano), o recurso fica
  vazio e a rodada segue; quando o arquivo aparecer, é coletado.
- Rodar de novo não duplica: conteúdo igual (mesmo hash) vira `sem_mudanca` e as
  camadas seguintes não são refeitas. A tabela gold é substituída, não acrescida.
- O bruto (trecho `<PRE>` de cada resposta) fica em `data/bronze/tabnet_dive/`,
  padrão comum às fontes.

## Como a consulta é feita

POST em `/cgi-bin/tabnet?sinan/def/violencia.def`, o mesmo do formulário:
linha `Município_Resid_SC`, coluna `Idade_Detalhada`, frequência, um arquivo
`violAA.dbf` por ano e, para cada tipo de violência, o filtro "Sim". O código de
"Sim" é lido do formulário a cada rodada (não é fixo: o 1 é "Ignorado/branco").
Se o formulário mudar, a coleta para com erro claro.

A consulta mensal (`mensal_<ano>`) usa a coluna de mês da notificação
(`coluna_mensal` no TOML) e, em vez do filtro de tipo, um filtro de idades
simples por grupo (`campo_idade`): uma consulta para cada grupo de
`grupos_mensais` (criança 0 a 11, adolescente 12 a 17, idoso 60+) e mais a
consulta anual sem filtro, para conferir. Se o catálogo de idades do TABNET
mudar (número diferente de `idades_por_grupo`), a coleta para.

## Limpeza (silver)

- Código do município do TABNET tem 6 dígitos; o dígito verificador do IBGE é
  calculado, dando o `cod_ibge` de 7 dígitos (os 295 casam com `geo.dim_municipios`).
- Linha e coluna `Total` saem; o total do site fica guardado só para conferência.
- `-` e células vazias valem zero. Entidades HTML (`&atilde;`) viram texto.
  Só ficam as células com casos > 0.
- Município não identificável vai para a quarentena: a categoria `420000 Município ignorado - SC`
  (que o TABNET numera como município), "Ignorado" sem código e qualquer código que não esteja em
  `geo.municipios` (regra `cod_ibge_existe`; exige `python -m pipeline geo` antes). Os casos
  desses registros aparecem como `diferenca` em `conferencia_totais`.
- Os anos da rodada são definidos uma vez por rodada (coleta, regras e gold usam o mesmo
  conjunto), então no `--observar` o ano novo entra na virada sem reiniciar.
- Grupo etário pela idade simples: **criança 0 a 11** (menos de 12 anos
  incompletos), **adolescente 12 a 17**, adulto 18 a 59, **idoso 60 ou mais**.
  A faixa pronta do TABNET (15 a 19) mistura adolescente e adulto, por isso não é usada.
- Regra que bloqueia a carga: a soma dos municípios tem de ser igual à linha
  Total que o TABNET mostra, por ano e tipo.

## Tabelas (esquema `tabnet_dive`)

| Tabela | Para quê |
| :--- | :--- |
| `notificacoes` | município x ano x grupo etário x tipo de violência (a principal) |
| `notificacoes_idade` | o mesmo, por idade simples |
| `conferencia_totais` | soma carregada x Total do site, por ano e tipo |
| `notificacoes_mensais` | município x ano x **mês da notificação** x grupo etário, sem filtro de tipo (#53) |
| `conferencia_mensal` | consulta mensal x anual da mesma coleta, por município e no total do site (antes da quarentena) |
| `cobertura_mensal` | anos e grupos consultados na coleta mensal, com a data da consulta |
| `recursos` | recursos coletados (`notificacoes_<ano>` e `mensal_<ano>`) e periodicidade |

Na consulta mensal, a soma dos meses tem de bater com o total de cada linha, a
soma dos municípios com a linha Total e cada município com a consulta anual por
idade; qualquer diferença interrompe a carga. Um ano ainda não publicado não
entra em `cobertura_mensal`, para não virar zero. Uso: a comparação SINAN x
Disque 100 no tempo, em [`../modelos/sus_disque100.md`](../modelos/sus_disque100.md).

```sql
SELECT d.nome, n.ano, sum(n.casos) AS casos
FROM tabnet_dive.notificacoes n JOIN geo.dim_municipios d USING (cod_ibge)
WHERE n.tipo_violencia = 'total' AND n.grupo_etario IN ('crianca', 'adolescente')
GROUP BY ALL ORDER BY casos DESC;
```

Tipos: `total` (todas as notificações), `fisica`, `psicologica`, `tortura`,
`sexual`, `trafico_seres_humanos`, `financeira`, `negligencia_abandono`,
`trabalho_infantil`, `intervencao_legal`. **Os tipos se sobrepõem** (uma ficha
pode marcar mais de um): para contar notificações use `total`, nunca a soma dos tipos.
"Outra violência" não tem filtro no TABNET, então só entra em `total`.

## Diferenças em relação ao Disque 100

| | TABNET DIVE/SC (SINAN) | Disque 100 |
| :--- | :--- | :--- |
| O que é | notificação **de saúde**: profissional atende a vítima e preenche a ficha | **denúncia**: qualquer pessoa liga ou registra, em geral sem atendimento |
| Quem registra | unidade de saúde, hospital, CRAS/CREAS | cidadão, vítima ou terceiro |
| Unidade de contagem | uma ficha por vítima atendida | uma denúncia pode ter várias violações e vítimas |
| Tipos | campos de marcação, que se sobrepõem | violações classificadas pelo serviço |
| Município | de residência da vítima (usado aqui) | local da violação |
| Idade | idade simples, inclusive em branco | faixa etária informada na denúncia |
| Tipos de caso | vê os casos graves que chegaram ao serviço de saúde | vê também o que nunca chegou a atendimento |
| Defasagem | o ano corrente está incompleto | também incompleto |

Por isso os números não se somam nem se comparam diretamente: servem como duas
medidas diferentes do mesmo problema (atendimento x denúncia).

## Cuidados

- 2026 está incompleto (dados até a última atualização da DIVE).
- Município de residência pode diferir do de ocorrência e do de notificação.
- Pouco caso em município pequeno: cuidado com taxas (use `ibge` para população).
