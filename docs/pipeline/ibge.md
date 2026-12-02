# Fonte IBGE (#50)

População dos 295 municípios de SC: Censo 2022, estimativas anuais e faixas
etárias (crianças e idosos). Serve de denominador das taxas por habitante.

## Rodar

```bash
python -m pipeline ibge            # só busca períodos novos
python -m pipeline ibge --forcar   # consulta de novo todos os períodos configurados
python -m pipeline montar          # leva o esquema `ibge` para grupo3.duckdb
```

Grava em `data/database/fontes/fonte_ibge.duckdb`. Sem mudança na fonte, a
segunda execução termina em `sem_mudanca`, sem baixar dados.

## Tabelas (esquema `ibge`)

| Tabela | Para quê |
| :--- | :--- |
| `censo_2022` | população, área e densidade de cada município no Censo 2022 |
| `populacao_anual` | série anual da população (Censo e estimativas) por município |
| `populacao_faixa_etaria` | população por município e faixa etária (21 faixas) no Censo 2022 |
| `populacao_criancas_idosos` | crianças (0 a 14) e idosos (60+ e 65+), com percentuais |
| `recursos` | recursos coletados e periodicidade |

Colunas: [`docs/dados/ibge_dicionario.md`](../dados/ibge_dicionario.md).

```sql
SELECT p.nome_municipio, p.populacao, c.pct_idosos
FROM ibge.censo_2022 p
JOIN ibge.populacao_criancas_idosos c USING (cod_ibge)
ORDER BY c.pct_idosos DESC LIMIT 5;
```

## Recursos (SIDRA)

| Recurso | Tabela SIDRA | Período |
| :--- | :--- | :--- |
| `censo_populacao` | 4714 | 2022 |
| `estimativas_populacao` | 6579 | todos os anos disponíveis |
| `censo_faixa_etaria` | 9514 | 2022 |

Parâmetros, variáveis e periodicidade ficam em `config/fontes/ibge.toml`.

## Regras de qualidade

- Cobertura exata: 295 municípios (293 nos anos até 2011, sem Pescaria Brava e
  Balneário Rincão).
- Valor nulo ou inválido bloqueia a carga; a soma das faixas etárias tem de
  bater com o total do município.
- Um ano novo só entra se vier completo; ano incompleto é tentado de novo na
  execução seguinte, substituindo os registros daquele período.

## Notebooks

Passo a passo em [`notebooks/ibge/`](../../notebooks/ibge/README.md).
