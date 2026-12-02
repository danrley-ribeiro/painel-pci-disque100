# Perícia para crianças e idosos em Santa Catarina

Painel, pipelines de dados e modelos sobre a demanda pericial de **crianças, adolescentes e idosos** em SC, a partir
das denúncias do Disque 100 (2021 a 06/2026). Cruza o Disque 100 com IBGE, DIVE, Anatel, Conexis, OSRM e a rede da
Polícia Científica (PCI-SC) para responder onde, quando e com que meio atender: os 30 postos ficam e a resposta vem
pelas Unidades Móveis.

## Rodar o painel

Requer Python 3.11 ou superior. Na raiz do repositório:

```bash
python -m venv .venv
.venv\Scripts\activate                # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app/app.py     # abre em http://localhost:8501
```

O painel abre sem rodar pipeline nem modelo: ele só lê a base comum (`data/database/grupo3.duckdb`) e as saídas dos
modelos (`data/processed`), que já vêm no repositório. O que cada página mostra e de onde sai cada número:
[`docs/painel.md`](docs/painel.md).

**Git LFS.** Neste repositório público o `grupo3.duckdb` (123 MB) é versionado com Git LFS, pois o GitHub recusa
arquivos acima de 100 MB. Instale o [Git LFS](https://git-lfs.com) antes de clonar (ou rode `git lfs pull` depois);
sem ele o arquivo chega como um ponteiro de texto e o painel não abre. O Streamlit Community Cloud baixa o arquivo
LFS sozinho no deploy. Os microdados brutos (`data/raw`) e as bases de cada fonte (`data/database/fontes`) não vêm
neste repositório: os pipelines descritos abaixo os regeneram.

**Zip da entrega.** O zip do código leva só o que o painel lê (o `grupo3.duckdb` e `data/processed`), cerca de 61 MB,
e abre com os mesmos quatro comandos. Os microdados brutos (`data/raw`) e as bases de cada fonte
(`data/database/fontes`) ficam de fora; sem nenhuma base o código tem cerca de 27 MB. No repositório as bases
continuam versionadas, para ninguém precisar baixar nada antes de trabalhar.

## Baixar e remontar tudo do zero

Só é preciso para atualizar os dados ou conferir a reprodução. Os comandos baixam as fontes, montam as bases e
refazem as saídas dos modelos:

```bash
python scripts/sync_disque100.py          # baixa os microdados do Disque 100 (MDHC) para data/raw/disque100
python scripts/gerar_banco_duckdb_sc.py   # base analítica da N1/N2, usada na conciliação do Disque 100
python -m pipeline todas                  # coleta as outras fontes e monta data/database (grupo3.duckdb)

python -m modelagem.demanda_pericial          # previsão por região e público (#31)
python -m modelagem.grupo_vulneravel          # grupo vulnerável dos registros sem rótulo (#33)
python -m modelagem.zonas_prioritarias        # zonas de demanda (#32)
python -m modelagem.cenarios_cobertura        # Unidades Móveis x núcleos novos (#10)
python -m modelagem.comparacao_publicos       # crianças x idosos (#52)
python -m modelagem.sus_disque100             # SINAN x Disque 100 no tempo (#53)
python -m modelagem.subnotificacao            # indício de subnotificação (#54)
python -m modelagem.analises_complementares   # séries propostas, Moran/LISA, Apriori e registro dos modelos (#34)
```

A ordem importa: cada passo lê o que o anterior gravou. Num teste a partir do código sem as bases, com ambiente
novo, o download do Disque 100 levou cerca de 20 minutos, o pipeline das fontes outros 20 e os modelos 10. Os hashes
SHA-256 das saídas ficam nos JSONs de métricas de cada modelo e na página "Dados" do painel.
Uma fonte por vez e o estado de cada uma:

```bash
python -m pipeline fontes            # lista as fontes
python -m pipeline todas --frescor   # o que está vencido, sem coletar
python -m pipeline tabnet_dive       # uma fonte: geo, ibge, unidades, disque100, tabnet_dive, anatel_cobertura, osrm, conexis_antenas
python -m pipeline montar            # junta as bases das fontes no grupo3.duckdb
```

`--forcar` refaz ignorando hashes; `--do-zero` (com `todas`) apaga bases e silver antes. Padrão das fontes:
[`docs/pipeline/padrao_ingestao.md`](docs/pipeline/padrao_ingestao.md).

## Onde está cada coisa

```text
├── streamlit_app/   Painel: app.py, paginas/ (uma por página), components/, consultas e data_loader
├── pipeline/        Ingestão em camadas (python -m pipeline): nucleo/, clientes/ e fontes/ (uma pasta por fonte)
├── modelagem/       Um pacote por modelo (python -m modelagem.<pacote>)
├── config/          pipeline.toml e um TOML por fonte (recursos, periodicidade, URLs)
├── scripts/         Download do Disque 100 e scripts da N1/N2
├── data/
│   ├── raw/         Microdados brutos do Disque 100 e balanços do MDHC
│   ├── processed/   Saídas dos modelos, malha municipal e auditoria (o que o painel lê)
│   └── database/    grupo3.duckdb (base comum) e fontes/ (uma base por fonte)
├── notebooks/       Notebooks por fonte, com saídas gravadas
└── docs/            Pipelines, dicionários de dados, modelos, avaliação e painel
```

Método e resultados de cada modelo: [`docs/modelos/`](docs/modelos/) e
[grupo vulnerável](docs/modelagem_grupo_vulneravel.md). Avaliação de todos, com os que ficaram pouco conclusivos:
[`docs/avaliacao.md`](docs/avaliacao.md). Estrutura do código dos modelos: [`modelagem/README.md`](modelagem/README.md).

## Como ler os números

- Cada linha dos microdados é uma combinação de violação, vítima e suspeito, não uma denúncia. O painel conta
  **denúncias únicas**, de 2021 em diante, quando cada denúncia passa a ter identificador.
- **Pericial** é a denúncia com indício de crime contra a integridade física (inclui maus-tratos e tortura) ou crime
  sexual; o resto é demanda da rede de proteção social.
- 2026 tem só o primeiro semestre.
- Crianças e idosos dependem de terceiros para denunciar: o registro é um piso da violência (subnotificação). O
  trabalho não estima o que não chega; usa o que chega para planejar o atendimento.

As limitações estão em [`docs/avaliacao.md`](docs/avaliacao.md) e na página "Modelos e validação" do painel.

## Fontes

MDHC (microdados e balanços do Disque 100), IBGE (Censo 2022, malhas e localidades), DIVE/SC (TABNET), Anatel
(cobertura móvel), Conexis (antenas), OSRM (tempo de estrada) e Polícia Científica de SC (30 unidades).

Grupo 03, Ciência de Dados, UFSC.
