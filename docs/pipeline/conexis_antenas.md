# Fonte conexis_antenas (#30)

Antenas (ERBs) de telefonia móvel de SC, com operadora, tecnologia (2G a 5G) e
coordenada, a partir do **Mapa de Antenas da Conexis** (sindicato das operadoras, dados
da Anatel). A gold cruza com a fonte `geo` para responder à issue #30: quais municípios
isolados (longe da Polícia Científica) têm pouca cobertura de dados móveis.

Complementa a [`anatel_cobertura`](anatel_cobertura.md), que é a fonte usada pelos modelos: a Anatel
estima a **cobertura** (% de moradores e de área com sinal 4G/5G); esta fonte mede a **infraestrutura**
(antenas e operadoras 4G/5G em cada município, com a coordenada de cada antena).

## Rodar

```bash
python -m pipeline geo                    # antes: esta fonte lê a base da geo
python -m pipeline conexis_antenas        # atualiza (só refaz o que mudou)
python -m pipeline conexis_antenas --forcar
python -m pipeline conexis_antenas --observar   # fica rodando e atualiza sozinho
python -m pipeline conexis_antenas --frescor
```

Grava em `data/database/fontes/fonte_conexis_antenas.duckdb` (esquema `conexis_antenas`)
e exporta `data/processed/sc_antenas_movel_municipios.json` e
`data/processed/sc_municipios_isolados_poucas_antenas.csv`. A rodada leva segundos
(o ZIP de 15 MB baixa uma vez por versão).

## Automação mensal

Não é raspagem do mapa: o site publica a **relação completa das ERBs** num ZIP com uma
planilha Excel, sempre no mesmo endereço (`.../estados_mapa/ERBS.zip`), atualizada uma vez
por mês ("Atualizado em: Setembro/2026").

- O pipeline consulta toda semana (`periodicidade = "semanal"`); como a Conexis publica
  em data variável do mês, a consulta semanal pega o arquivo novo em poucos dias.
- O ZIP novo tem hash diferente: o bronze guarda a versão nova e o silver e a gold se
  refazem. Se nada mudou (`sem_mudanca`), nada é reprocessado e **nada duplica**: as
  tabelas gold são substituídas, não acrescidas.
- O link do ZIP e o mês de referência são lidos da página; se o link sumir, usa o
  endereço do `config/fontes/conexis_antenas.toml`. O mês vai para `v_frescor`.
- O nome do `.xlsx` dentro do ZIP muda a cada mês (`ERBs - Set26.xlsx`): é pego pela
  extensão. Se as abas ou colunas mudarem, a carga para com mensagem dizendo o que falta.
- Sem dependência nova: a planilha é lida com a biblioteca padrão (`planilha.py`).

## Limpeza (silver)

- Só ERBs de SC (5.039 em set/2026), conferidas contra o total de SC do resumo da
  própria planilha (a carga é bloqueada se não fechar).
- **Latitude e longitude** vêm como graus, minutos e segundos colados (`26S5303` =
  26°53'03" S) e viram **grau decimal com sinal**, S e W negativos: o mesmo padrão de
  `geo.dim_municipios` (SC fica entre lat -29,3 e -26,0 e lon -53,7 e -48,4).
- Regras: coordenada dentro do retângulo de SC, `cod_ibge` de SC com 7 dígitos, número da
  estação único.
- Nome da empresa vira nome curto (`UNIFIQUE TELECOMUNICACOES S/A` -> `UNIFIQUE`).

### As coordenadas seguem o padrão da geo?

Conferido na carga: as 5.039 ERBs caem dentro do retângulo do município declarado
(`erbs.dentro_do_municipio`, com folga de 0,02 grau), a mediana fica a 3 km da sede do
município na geo (90% a menos de 11 km, máximo 35 km, em município grande). A precisão é
de segundos (cerca de 30 m).

## Tabelas (esquema `conexis_antenas`)

| Tabela | Para quê |
| :--- | :--- |
| `cobertura_municipio` | **a principal**: 295 municípios, antenas, operadoras, tecnologias, cobertura, isolamento e situação |
| `v_isolados_baixa_cobertura` | os municípios isolados com cobertura baixa (lista da #30) |
| `erbs` | uma linha por antena (coordenada, operadora, tecnologias) |
| `erbs_operadora_municipio` | município x operadora, antenas por tecnologia |
| `conferencia_totais` | ERBs carregadas x total de SC na planilha |
| `resumo_brasil` | contexto nacional: ERBs por UF, empresa e tecnologia |

Colunas: [`docs/dados/conexis_antenas_dicionario.md`](../dados/conexis_antenas_dicionario.md).

```sql
SELECT municipio, distancia_rodoviaria_km, operadoras_dados, erbs_dados, lista_operadoras
FROM conexis_antenas.v_isolados_baixa_cobertura;
```

## Regras de negócio (`config/fontes/conexis_antenas.toml`, seção `[cobertura]`)

| Conceito | Regra | Resultado em set/2026 |
| :--- | :--- | :--- |
| Isolado | mais de 50 km pela estrada até a unidade da Polícia Científica (`geo.acessibilidade_pci`) | 66 municípios |
| Baixa cobertura | menos de 2 operadoras com 4G/5G **ou** menos de 3 antenas 4G/5G | 13 municípios |
| Isolado e baixa cobertura | os dois | 3: Leoberto Leal, Santa Rosa de Lima, Mirim Doce |

Os limites são parâmetros, não verdades: mude no TOML e a gold refaz sozinha.

## Cuidados

- **A planilha tem uma linha por operadora e estação, sem raio de alcance.** O que se mede
  é a presença de infraestrutura (operadoras e antenas 4G/5G no município), não a área
  coberta: um município pode ter antena e ter zona sem sinal. Para sinal no terreno, é
  preciso o mapa de cobertura da Anatel (polígonos), que não está nesta fonte.
- A Conexis é entidade das operadoras e compila os dados da Anatel; a fonte primária é a Anatel.
- "Operadora" inclui provedores regionais (Unifique em SC), não só as três grandes.
- 5 ERBs de SC não têm endereço; ficam na base (têm coordenada e município).
