# Perícia para crianças e idosos em Santa Catarina: documentação

Grupo 03 (Ciência de Dados, UFSC). Painel, pipelines e modelos sobre a demanda pericial de crianças, adolescentes e
idosos em SC (Disque 100, 2021 a 06/2026). Como rodar: [`../README.md`](../README.md).

- Painel, página a página: [`painel.md`](painel.md)
- Apresentação e demo da N3: [`apresentacao_n3.md`](apresentacao_n3.md)
- Avaliação de todos os modelos, conferência dos totais e limitações: [`avaliacao.md`](avaliacao.md)
- Modelos: [`modelos/`](modelos/) (previsão, zonas, cenários, crianças x idosos, SINAN x Disque 100 no tempo,
  subnotificação e análises complementares) e
  [`modelagem_grupo_vulneravel.md`](modelagem_grupo_vulneravel.md)

## Onde ficam as bases

| Pasta | Conteúdo |
| :--- | :--- |
| `data/raw/` | Microdados originais do Disque 100 e balanços do MDHC (até 2019) |
| `data/processed/` | Saídas dos modelos, malha dos municípios, unidades da PCI-SC, cobertura móvel e relatórios de auditoria, lidos pelo painel |
| `data/database/` | Base comum `grupo3.duckdb` e uma base por fonte em `fontes/` (a `sc_disque100_analitico.duckdb` é da N1/N2) |

## Onde ficam os códigos

| Pasta | Conteúdo |
| :--- | :--- |
| `streamlit_app/` | Painel. `app.py` é o ponto de entrada; cada página fica em `paginas/` |
| `notebooks/` | Notebooks do pipeline por fonte (`notebooks/geo/`, `notebooks/ibge/`, `notebooks/unidades/`, `notebooks/disque100/`) |
| `pipeline/` | Pipeline de dados em camadas; `config/` tem os parâmetros |

## Pipeline de dados (N3)

As bases da N3 são geradas pelo pipeline. Cada fonte grava em
`data/database/fontes/fonte_<fonte>.duckdb` e a base de trabalho com todas
juntas é `data/database/grupo3.duckdb`.

```bash
python -m pipeline todas     # atualiza todas as fontes e monta a base de trabalho
python -m pipeline montar    # só junta as bases (depois de um git pull)
```

- Como funciona e como adicionar fontes: `docs/pipeline/padrao_ingestao.md`
- Fontes: `docs/pipeline/geo.md`, `docs/pipeline/ibge.md`, `docs/pipeline/unidades.md`, `docs/pipeline/disque100.md`, `docs/pipeline/tabnet_dive.md`, `docs/pipeline/anatel_cobertura.md`, `docs/pipeline/osrm.md`, `docs/pipeline/conexis_antenas.md`
- Colunas: `docs/dados/geo_dicionario.md`, `ibge_dicionario.md`, `unidades_dicionario.md`, `disque100_dicionario.md`, `tabnet_dive_dicionario.md`, `anatel_cobertura_dicionario.md`, `osrm_dicionario.md`, `conexis_antenas_dicionario.md`
- Análises: `notebooks/geo/`, `notebooks/ibge/`, `notebooks/unidades/`, `notebooks/disque100/`

## Cuidados ao ler os números

- Cada linha dos dados é um registro de violação, não uma denúncia. Use sempre
  **denúncias únicas**.
- Denúncia não é crime confirmado.
- 2026 tem só o primeiro semestre.
