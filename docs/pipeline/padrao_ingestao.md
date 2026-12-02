# Padrão de ingestão (#42)

Como toda fonte entra na base do grupo. A fonte `geo` (#43) é o exemplo pronto.
O Disque 100 (#46) e o IBGE (#50) também seguem este padrão; veja [Disque 100](disque100.md) e [IBGE](ibge.md).

## Comandos

```bash
python -m pipeline <fonte>              # atualiza uma fonte (só refaz o que mudou)
python -m pipeline <fonte> --forcar     # refaz tudo agora
python -m pipeline <fonte> --observar   # fica rodando e atualiza sozinho
python -m pipeline <fonte> --frescor    # quando cada recurso foi coletado e quando vence

python -m pipeline todas                # roda todas as fontes e monta a base de trabalho
python -m pipeline todas --do-zero      # apaga bases e silver e gera tudo de novo
python -m pipeline montar               # só junta as bases das fontes
python -m pipeline fontes               # lista as fontes e a situação de cada uma
python -m pipeline nova-fonte <nome>    # cria o esqueleto de uma fonte nova
```

`--forcar` consulta a fonte mesmo quando a coleta ainda está dentro da
periodicidade. Coletores incrementais também devem atualizar períodos ausentes
ou incompletos, substituindo os registros antigos daquele período para não
duplicá-los.

`python scripts/ingestao/rodar_tudo.py` é o mesmo que `todas`.

## Onde ficam as bases

| Arquivo | O que é |
| :--- | :--- |
| `data/database/fontes/fonte_<fonte>.duckdb` | base de cada fonte. **Só a dupla dona altera e commita.** |
| `data/database/grupo3.duckdb` | base de trabalho: todas as fontes juntas. Gerada por `montar`. |

Os dois vão para o git. Cada fonte tem um arquivo próprio para que duas
duplas nunca editem o mesmo binário (o git não consegue juntar `.duckdb`).
Depois de puxar o trabalho das outras duplas, rode `python -m pipeline montar`.

## Esquemas e chave

| Esquema | Fonte | Dupla | Issues |
| :--- | :--- | :--- | :--- |
| `geo` | municípios, malha, transportes, acesso à PCI | Jiliard e Danrley | #43 |
| `disque100` | denúncias do Disque 100 | Davi e Matheus | #45, #46 |
| `tabnet_dive` | notificações de violência (TABNET DIVE/SC) | Olavo e Iago | #47, #48 |
| `unidades` | unidades da Polícia Científica e Civil | Manuela e Vinicius | #49 |
| `ibge` | população do IBGE | Manuela e Vinicius | #50 |
| `anatel_cobertura` | cobertura de telefonia móvel (Anatel) | Iago e Olavo | CRISP 3 |
| `osrm` | tempo e distância pela estrada até a PCI (OSRM) | Iago e Olavo | CRISP 3 |
| `conexis_antenas` | antenas (ERBs) de telefonia móvel por município (Conexis) | Iago e Olavo | CRISP 3 |
| `meta` | controle de cargas de todas as fontes | — | #42 |

O esquema de cada fonte já existe (vazio) na base de trabalho. A lista fica em
`config/pipeline.toml`, seção `[fontes]`.

**Chave de município:** sempre `cod_ibge`, texto com 7 dígitos. Junte com
`geo.dim_municipios`; se a fonte só tiver o nome, use `geo.municipios_nomes`.

## Criar a sua fonte

```bash
python -m pipeline nova-fonte tabnet_dive
python -m pipeline tabnet_dive          # o esqueleto já roda com um recurso de exemplo
```

Isso cria `config/fontes/tabnet_dive.toml`, `pipeline/fontes/tabnet_dive/` e
`scripts/ingestao/tabnet_dive.py`. Depois:

1. **TOML:** um `[recursos.<nome>]` por coleta. Download simples não precisa de
   código: `url = "https://..."` ou `arquivo = "data/raw/..."`.
2. **`coleta.py`:** só para coleta complexa (várias páginas, scraping).
3. **`silver.py`:** uma função que lê cada recurso e devolve uma tabela, e as
   regras de qualidade de cada uma.
4. **`gold.py`:** as tabelas finais, com descrição de cada coluna e `cod_ibge`.
5. **`exportar.py`:** chama `pipeline.nucleo.dicionario.gerar(...)` e grava
   `docs/dados/<fonte>_dicionario.md` a partir do catálogo (veja `ibge/exportar.py`).
6. **Notebooks e docs:** `notebooks/<fonte>/` (00 visão geral, 01 bronze, 02 silver,
   03 gold, com `_nb.py` e `README.md`) e `docs/pipeline/<fonte>.md`.

Retry, troca de servidor, deduplicação por hash, periodicidade, quarentena,
registro de cargas e gravação no DuckDB já vêm prontos em `pipeline/nucleo/`.

## Periodicidade

Os nomes valem para todas as fontes (`config/pipeline.toml`):
`a_cada_execucao`, `horaria`, `diaria`, `semanal`, `quinzenal`, `mensal`,
`trimestral`, `semestral`, `anual`.

| Quero | Faço |
| :--- | :--- |
| mudar um recurso | `periodicidade = "diaria"` no recurso, em `config/fontes/<fonte>.toml` |
| mudar a fonte toda | `periodicidade_padrao = "mensal"` em `[fonte]` |
| criar uma nova | `bimestral = 1440` em `[atualizacao.periodicidades]` |
| prazo fora da lista | `ttl_horas = 12` no recurso |

O prazo conta da última consulta à fonte. Nome errado dá erro no início.

## Controle de cargas

`meta.v_cargas`: uma linha por carga, com fonte, recurso, período, linhas,
data da carga e hash do arquivo. `meta.fontes`: situação de cada fonte na base
de trabalho.

```sql
SELECT fonte, recurso, periodo, linhas, data_carga, hash_arquivo
FROM meta.v_cargas WHERE camada = 'bronze' ORDER BY data_carga DESC;
```

Status de carga: `nova`, `sem_mudanca`, `reaproveitada` (dentro do prazo),
`falha`, `ok`, `bloqueada` (reprovada na qualidade). Status de execução: `ok`,
`sem_mudanca`, `falha`, `interrompida`.

## Regras

- Um esquema por fonte; nada solto no esquema `main`.
- Nada fixo no código: URL, limite e periodicidade ficam no TOML.
- Toda tabela gold com descrição nas colunas (vira o dicionário em `docs/dados/`).
- Só código, config, notebooks, docs, `data/processed/` e as bases `.duckdb`
  vão para o git. Bronze e silver se regeneram.
