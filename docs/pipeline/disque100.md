# Disque 100: limpeza e carga (#46)

A fonte lê os Parquets locais produzidos por `scripts/sync_disque100.py` (#45),
preserva uma cópia imutável no bronze e segue o núcleo comum da #42 para silver,
qualidade, controle de cargas e gold. A referência geográfica é a base da fonte
`geo`, que precisa estar disponível antes da execução.

Esta issue também cobre os requisitos das issues **#2 e #41**, encerradas por
duplicidade: separar a demanda pericial da social, restringir a base final a
crianças e idosos e preservar cadastro e relação vítima-suspeito.

## Execução

```bash
python -m pip install -r requirements.txt
# Se os microdados ainda não estiverem disponíveis:
python scripts/sync_disque100.py
# Se a base da fonte geo ainda não estiver disponível:
python -m pipeline geo
python -m pipeline disque100
python -m pipeline montar
```

O atalho `python scripts/ingestao/disque100.py` aceita os parâmetros da CLI
comum: `--forcar`, `--somente`, `--frescor` e `--observar`.
`python -m pipeline todas` executa geo antes de disque100 e monta a base ao final.

Os recursos por período ficam em `config/fontes/disque100.toml`. Ao incorporar
um período detectado pela #45, acrescente seu recurso com `arquivo`, `periodo`,
`ano` e `semestre`. A periodicidade `a_cada_execucao` verifica o conteúdo local em
toda execução, sem repetir downloads. Conteúdo igual não refaz silver nem gold.
Mudanças nas regras, configuração ou referências de municípios invalidam o
silver desta fonte. `--forcar` também o reconstrói.

## Saídas

| Local | Conteúdo |
| :--- | :--- |
| `data/database/fontes/fonte_disque100.duckdb` | Esquema `disque100` e controle `meta` da fonte |
| `data/database/grupo3.duckdb` | Base compartilhada, gerada por `montar` |
| `data/processed/sc_pericial_criancas_idosos.parquet` | Recorte final do funil da N2 |
| `data/processed/sc_pericial_sem_grupo.parquet` | Entrada da #33, com procedência, data, relação e motivo da separação |
| `data/processed/sc_conciliacao_disque100.json` | Funil, comparação anual, qualidade por período e mapeamento das colunas |

Tabelas gold: `registros_sc`, `fato_denuncias`, `fato_pericial_criancas_idosos`,
`fato_pericial_sem_grupo`, `funil_pericial`, `qualidade_periodo`, `conciliacao_ano`
e `ajustes_municipios`.
Todas têm descrição de tabela e colunas em `COMMENT ON` e no catálogo `meta`.
O [dicionário](../dados/disque100_dicionario.md) detalha os campos.

**Base final:** `disque100.fato_denuncias` contém somente demanda pericial de
crianças e idosos desde 2021, com município e grupo identificados. É a entrada
analítica das próximas etapas. `fato_pericial_criancas_idosos` mantém o mesmo
recorte para compatibilidade com a exportação já entregue.

**Auditoria:** `disque100.registros_sc` preserva o universo anterior aos filtros.
A demanda social é descartada da base final, mas permanece nesse histórico para
reproduzir as etapas do funil e comparar os totais anuais com o gerador legado.
Consultas anteriores que usavam `fato_denuncias` para contar todo o universo de SC
devem passar a usar `registros_sc`.

## Regras de limpeza

- `scripts/colunas_disque100.py` resolve grafias com acentos, espaços, hífens e
  sublinhados. Os campos de origem declarados em `[limpeza].campos_obrigatorios`
  são conferidos antes da classificação: UF, município, violação, cadastro,
  faixa etária, relação e grupo. Um campo removido ou renomeado bloqueia a carga,
  em vez de ser substituído silenciosamente por uma coluna nula no silver.
- O identificador exigido é `hash_par_vitima_suspeito` em 2020/1 e `hash` desde
  2020/2. Os arquivos anuais anteriores não precisam de identificador. A única
  exceção de grupo é declarada no recurso de 2023/1 com `campos_opcionais` e
  `justificativa_campos_opcionais`; outras exceções também exigem justificativa.
- Cada recurso precisa conter ao menos uma linha de SC, uma violação e uma
  data válidas, além de um identificador preenchido quando publicado nessa era.
  Perda total desses campos bloqueia a carga. Ausências individuais permanecem
  nulas, com os originais e os status preservados. O erro de esquema fica na
  execução em `meta.execucoes`; falhas de cobertura também ficam em
  `meta.qualidade`. O bloqueio ocorre antes do gold e das exportações, preservando
  a última saída válida.
- A UF é aparada, convertida em maiúsculas e filtrada para `SC`.
- Município pode ser código de sete dígitos, código seguido de nome ou nome
  normalizado. Só é aceito se existir em `geo.dim_municipios`; nomes usam
  `geo.municipios_nomes`. Não há correspondência aproximada. Não identificado
  fica `NULL`, preservando o original e o registro em `registros_sc`; o sentinela legado
  `4200000` não é tratado como município válido.
- Datas ISO e brasileiras são convertidas em `TIMESTAMP`, incluindo frações de
  segundo. Datas brasileiras são dia/mês/ano. O valor original e o status
  `ok`, `ausente` ou `invalida` são preservados. Não se inventa data para ausências.
  Ano/semestre do arquivo continuam disponíveis para reproduzir a N2.
- Categorias ficam em maiúsculas, sem acentos/pontuação e com separadores em
  espaços. Marcadores como `N/D` e `NÃO INFORMADO` viram `NULL`. A descrição livre
  da violação mantém pontuação e acentos. A relação conserva também o original.
- `relacao_suspeito`, nos arquivos antigos, é relação vítima-suspeito, não
  motivação. Esse alias incorreto foi removido da motivação.
- Os classificadores penal e de grupos existentes recebem os valores da fonte,
  antes da normalização das categorias. As flags podem se sobrepor; um registro
  sem coluna de grupo pode ter grupo inferido a partir de outros campos.
- Não se deduplica pelo hash da denúncia: várias violações podem pertencer à
  mesma denúncia. `id_fato` usa o recurso e a linha anterior ao filtro de SC.
- Em 2020/1, `hash_par_vitima_suspeito` fica em campo próprio, com
  `grain_denuncia_confiavel = 0` e `id_denuncia = NULL`. Denúncias confiáveis
  usam apenas o hash oficial preenchido, disponível desde 2020/2.

Municípios não identificados e datas inválidas geram alertas e contagens por
período. Permanecem em `registros_sc` para auditoria. Problemas de estrutura
e identificadores duplicados passam pelo portão comum. Bronze, silver e
quarentena são regeneráveis e não entram no Git.

## Funil e conciliação

A referência está em `docs/pipeline_pericial.md` e `scripts/pipeline_pericial.py`
da branch `feature/28-pipeline-pericial` (commit `0b393eb`). O recorte é cumulativo:

1. Ano do arquivo a partir de 2021.
2. Município válido na dimensão geográfica.
3. Categoria `CRIMES_INTEGRIDADE_FISICA_E_TORTURA` ou `CRIMES_SEXUAIS`.
4. `sem_grupo = 0`.
5. `is_crianca = 1 OR is_idoso = 1`.

A referência final é **198.764 registros e 68.484 denúncias distintas**.
`REDE_DE_PROTECAO_SOCIAL` e as demais categorias fora das duas periciais são
descartadas da base final. Maus-tratos continuam incluídos na categoria de
integridade física/tortura pelo classificador existente.
A separação para a #33 ocorre na etapa 3, com `sem_grupo = 1`, sem exigir
criança/idoso. Essas linhas ficam fora da base final, salvas em tabela e Parquet
próprios para posterior classificação.

### Decisão sobre crimes contra a vida (herdada da #2)

**Não incluir `CRIMES_CONTRA_A_VIDA` na base final desta carga.** A definição
operacional adotada na N2 usa integridade física/tortura e crimes sexuais.
Incluir uma terceira categoria alteraria esse recorte e exigiria revisar a
definição pericial e a referência do funil. A decisão está explícita no TOML,
com justificativa, e o pipeline bloqueia configurações que declarem uma categoria
simultaneamente pericial e excluída.

Desde 2021 há **475 registros** dessa categoria no universo de SC e **458 com
município identificado**, correspondentes ao número do comentário da issue.
Nenhum entra na base final. Essas contagens e a decisão também ficam no JSON de
conciliação em `decisao_crimes_contra_a_vida`.

### Data e relação para a #31 e o perfil do agressor (herdada da #41)

A base final preserva `data_cadastro` como `TIMESTAMP`, a relação normalizada
e os valores originais. A data permite agregação mensal para a futura série
do Prophet; a relação permite descrever o vínculo vítima-suspeito. Esta carga
prepara os dados, sem executar o modelo da #31.

```sql
SELECT date_trunc('month', data_cadastro) AS mes,
       count(*) AS registros, count(DISTINCT id_denuncia) AS denuncias
FROM disque100.fato_denuncias GROUP BY 1 ORDER BY 1;

SELECT relacao_vitima_suspeito, count(*) AS registros,
       count(DISTINCT id_denuncia) AS denuncias
FROM disque100.fato_denuncias GROUP BY 1 ORDER BY registros DESC;
```

`conciliacao_ano` compara registros, denúncias confiáveis e indícios penais com
`data/database/sc_disque100_analitico.duckdb`, gerado pelo script legado. É uma
comparação informativa: uma diferença em um ano com períodos novos é esperada.
O banco legado e as saídas já consumidas pelo painel não são sobrescritos.

O aceite usa a referência fixa de arquivos em
`config/fontes/disque100_referencia.json`, indicada em `[validacao].referencia_arquivos`.
Ela registra a cobertura de 2011 a 2026/1, os hashes dos 22 Parquets, as
contagens por arquivo e o SHA-256 do snapshot legado. Na seção
`conciliacao_arquivos` do JSON, cada arquivo recebe um estado:

- `conciliado`: período, hash e contagens históricas conferem.
- `novo`: período posterior à cobertura da referência, validado separadamente;
  isso inclui 2026/2, sem dispensar a conciliação de 2026/1.
- `ausente`, `revisado`, `divergente`, `hash_ausente`, `periodo_alterado`,
  `periodo_duplicado` ou `periodo_fora_referencia`: exige investigação e faz o
  validador retornar 1. Uma revisão de arquivo histórico não é aceita apenas
  porque preservou suas contagens.

Adicionar períodos novos não exige regenerar o legado nem alterar a referência.
Uma revisão legítima do histórico exige conferir sua origem, justificar as
diferenças e revisar explicitamente a referência em conjunto com o snapshot
legado. Não atualize automaticamente seus hashes para fazer a validação passar.
Alterações nessa referência também invalidam o cache da transformação.

```sql
SELECT * FROM disque100.funil_pericial ORDER BY ordem;
SELECT * FROM disque100.conciliacao_ano ORDER BY ano;
SELECT * FROM disque100.qualidade_periodo ORDER BY ano, semestre;
SELECT motivo_separacao, count(*) FROM disque100.fato_pericial_sem_grupo GROUP BY 1;
SELECT fonte, recurso, camada, status, linhas
FROM meta.v_cargas WHERE fonte = 'disque100';
```

Validação da carga: `python scripts/validar_disque100.py`.

O script abre a base somente para leitura, confere o recorte final, reconta as
cinco etapas do funil e compara banco, configuração e relatório. Também verifica
os campos da #41, a agregação mensal, a separação da #33 e a igualdade integral
das tabelas com os Parquets exportados. A entrada #33 é comparada nos dois
sentidos com o recorte pericial de `registros_sc`, incluindo a multiplicidade,
todos os campos e o motivo de separação recalculado. Seus IDs precisam ser
preenchidos e únicos. Comparar somente contagens ou a própria exportação não
seria suficiente para detectar um recorte incorreto.
Relações ausentes são informadas e as
diferenças para a N2 são exibidas para revisão da justificativa documentada.
Retorna `0` quando aprovado, `1` para divergências e `2` quando uma entrada
está ausente ou incompatível. Não modifica os arquivos verificados.

Para outro conjunto de arquivos, use `--banco`, `--processados` e `--config`.
Relatórios produzidos antes da seção `conciliacao_arquivos` continuam aceitos:
o validador reconta diretamente os arquivos no banco e compara os hashes do
inventário com a referência fixa. Quando a seção existe, ela também precisa
conferir integralmente com essa recontagem.

## Resultado da carga de referência

Foram preservados **699.029 registros** em `registros_sc`, de 2011 a 2026/1.
A base final `fato_denuncias` contém **198.765 registros e 68.485 denúncias**.
Os totais anuais do universo de SC de
registros, denúncias confiáveis e indícios penais conferem com a base anterior,
com diferença zero em todos os anos. As 699.029 datas de cadastro foram
interpretadas, sem ausências ou datas inválidas; 19.405 relações vítima-suspeito
estão ausentes ou usam marcadores de ausência na fonte.

Na base final, as **198.765 datas** estão preenchidas. Há **197.722 relações
vítima-suspeito preenchidas** e **1.043 ausentes**, mantidas como nulas.

| Etapa desde 2021 | Registros N2 | Atuais | Diferença | Denúncias N2 | Atuais | Diferença |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base bruta | 597.059 | 597.059 | 0 | 91.784 | 91.784 | 0 |
| Territorial | 595.263 | 595.267 | +4 | 91.489 | 91.490 | +1 |
| Pericial | 237.335 | 237.336 | +1 | 81.637 | 81.638 | +1 |
| Rotulado | 225.150 | 225.151 | +1 | 76.784 | 76.785 | +1 |
| Crianças e idosos | 198.764 | **198.765** | **+1** | 68.484 | **68.485** | **+1** |

A diferença final é **+1 registro e +1 denúncia** em relação às 68.484 denúncias
da N2. A referência `geo.municipios_nomes` resolve o nome alternativo
**Piçarras** para **Balneário Piçarras (`4212809`)**. Isso recupera quatro linhas
de 2023/2 cujo valor original é `421280 | PIÇARRAS`, antes sem município:
uma de integridade física/tortura (criança), uma de abandono/omissão, uma de
ameaça/coação e uma de proteção social. Somente a primeira chega ao fim do funil.

Também são recuperadas 12 linhas de 2020, fora do recorte da N2. `registros_sc` conserva
1.923 registros sem município identificado. `ajustes_municipios` e o JSON de
conciliação registram essas diferenças; a referência legada usa a ordem das
linhas de SC dentro de cada arquivo para formar seu `id_fato`.

Foram separados **12.185 registros periciais sem grupo**, como na N2:
1.963 de arquivo sem coluna de grupo (2023/1) e 10.222 com grupo declarado
que não pertence aos seis grupos prioritários reconhecidos pelo classificador.
A coluna de grupo ausente em 2023/1 não foi preenchida artificialmente.

`scripts/validar_disque100.py` permite repetir as verificações de aceite sobre
a base compartilhada versionada após novas cargas, sem manter uma pasta de
testes no projeto.

## Notebooks

Passo a passo da fonte em [`notebooks/disque100/`](../../notebooks/disque100/README.md).
