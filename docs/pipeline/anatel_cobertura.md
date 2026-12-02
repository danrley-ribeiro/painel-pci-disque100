# Fonte anatel_cobertura (CRISP 3)

Cobertura de telefonia móvel de cada município de SC, por operadora e por tecnologia
(2G a 5G), a partir dos **dados abertos da Anatel**. A gold cruza essa cobertura com a
fonte `geo` para responder à sugestão da banca: nos municípios isolados (longe da
Polícia Científica), a equipe consegue se comunicar em campo e enviar laudos?

## Rodar

```bash
python -m pipeline geo                     # antes: esta fonte lê a base da geo
python -m pipeline anatel_cobertura        # atualiza (só refaz o que mudou)
python -m pipeline anatel_cobertura --forcar
python -m pipeline anatel_cobertura --frescor
python -m pipeline montar                  # leva o esquema para data/database/grupo3.duckdb
```

Grava em `data/database/fontes/fonte_anatel_cobertura.duckdb` (esquema `anatel_cobertura`)
e exporta para o painel:

- `data/processed/sc_cobertura_movel_municipios.json`: os 295 municípios;
- `data/processed/sc_municipios_isolados_baixa_cobertura.csv`: a lista da issue.

## De onde vem o dado

A Anatel publica `cobertura_movel.zip` (~330 MB) em
`https://www.anatel.gov.br/dadosabertos/paineis_de_dados/infraestrutura/cobertura_movel.zip`
(é a base do painel "Cobertura Móvel" da Anatel). O ZIP traz todos os trimestres desde
2021, por município e por setor censitário. Para cada município, tecnologia e operadora,
o arquivo informa o **% da área, dos moradores e dos domicílios cobertos**.

- A cobertura é **estimada** pelo sistema Mosaico, a partir das estações licenciadas e
  do modelo de propagação ITU-R P.1812. Não é medição em campo.
- Moradores e domicílios vêm dos setores censitários do Censo 2022.
- Tecnologias: `2G`, `3G`, `4G`, `5G` e as uniões `4G5G`, `3G4G5G` e `Todas`.
  A operadora `Todas` é a união das operadoras (área coberta por pelo menos uma), não a soma.

## Automação

- O coletor baixa o ZIP, escolhe o `Cobertura_AAAA_MM_Municipios.csv` mais recente e
  guarda **só esse CSV** no bronze (~35 MB), sem alteração. O trimestre vai para
  `v_frescor` (`referencia_fonte`).
- Periodicidade mensal: a Anatel atualiza por trimestre, então o trimestre novo entra
  poucas semanas depois de publicado. Se o CSV não mudou (`sem_mudanca`), nada é
  reprocessado e nada duplica: as tabelas gold são substituídas, não acrescidas.
- Se as colunas do CSV mudarem, a carga para dizendo quais faltam.

## Limpeza (silver)

- Só as linhas de SC; `cod_ibge` com 7 dígitos; período `09-2026` vira `2026-09`.
- Regras que bloqueiam a carga: os 295 municípios presentes com a linha `Todas x Todas`,
  uma linha por (município, tecnologia, operadora) e um só trimestre no arquivo.
- Percentuais entre 0 e 1 na silver (como vêm); a gold mostra de 0 a 100.

## Tabelas (esquema `anatel_cobertura`)

| Tabela | Para quê |
| :--- | :--- |
| `cobertura_municipio` | **a principal**: 295 municípios, cobertura 4G/5G e geral, operadoras, isolamento e situação |
| `v_isolados_baixa_cobertura` | os municípios isolados com cobertura baixa ou crítica (lista da issue) |
| `cobertura_operadora_municipio` | município x tecnologia x operadora, como vem da Anatel |
| `recursos`, `v_frescor` | periodicidade e frescor da coleta |

Colunas: [`docs/dados/anatel_cobertura_dicionario.md`](../dados/anatel_cobertura_dicionario.md).

```sql
SELECT municipio, distancia_rodoviaria_km, cobertura, moradores_4g5g_pct, area_4g5g_pct, melhor_operadora
FROM anatel_cobertura.v_isolados_baixa_cobertura;
```

## Regras de negócio (`config/fontes/anatel_cobertura.toml`, seção `[cobertura]`)

O envio de laudos precisa de dados móveis, então a referência é **4G/5G somando todas
as operadoras**. Conta tanto o % de moradores (sede e núcleos urbanos) quanto o % de
área (o local do fato pode ser zona rural, longe da sede).

| Conceito | Regra | Resultado em 2026/09 |
| :--- | :--- | :--- |
| Isolado | mais de 50 km pela estrada até a unidade da Polícia Científica (`geo.acessibilidade_pci`) | 66 municípios |
| Cobertura crítica | menos de 50% dos moradores **ou** menos de 20% da área com 4G/5G | 27 municípios |
| Cobertura baixa | menos de 75% dos moradores **ou** menos de 33% da área com 4G/5G (quartil inferior de SC) | 72 municípios |
| Isolado e cobertura baixa ou crítica | os dois | **33 municípios** (12 críticos) |

Os limites são parâmetros, não verdades: mude no TOML e a gold refaz sozinha.

Os 12 críticos e isolados: Passos Maia, Santa Cecília, Mirim Doce, Angelina, Anita
Garibaldi, Anitápolis, Cerro Negro, Alfredo Wagner, São Bonifácio, Leoberto Leal, Major
Gercino e Santa Terezinha. Em vários deles nenhuma operadora sozinha cobre metade dos
moradores com 4G/5G (`operadoras_atendem = 0`).

## Cuidados

- É estimativa por modelo de propagação: pode haver ponto sem sinal dentro da área
  coberta (vale de serra, mata) e sinal fora dela.
- "% de área" inclui mata e serra desabitadas; por isso a classificação olha moradores e área juntos.
- Operadoras incluem provedores regionais (Unifique em SC), não só as três grandes.
