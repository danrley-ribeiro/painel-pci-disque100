# Fonte geo (#43)

Municípios, malha territorial, malha viária, transportes e distância até a
Polícia Científica (PCI) em SC.

## Rodar

```bash
python -m pipeline geo
```

Grava em `data/database/fontes/fonte_geo.duckdb`; `python -m pipeline montar`
leva para a base de trabalho `grupo3.duckdb`. A primeira vez leva uns 4 minutos (espera do OpenStreetMap); depois, segundos.
Os scripts antigos (`scripts/gerar_geo_pci_sc.py`) continuam funcionando.

## Tabelas (esquema `geo`)

| Tabela | Para quê |
| :--- | :--- |
| `dim_municipios` | **a tabela de municípios**: código, nome, regiões, população, área, sede |
| `municipios_nomes` | achar o código pelo nome (inclui grafias antigas: Lajes, Piçarras) |
| `municipios_vizinhos` | quem faz divisa com quem |
| `acessibilidade_pci` | distância até a PCI mais próxima, em linha reta e pela estrada |
| `indicadores_transporte` | km de rodovia, BRs e SCs, aeroporto mais próximo, por município |
| `rodovias`, `ferrovias`, `transportes` | as camadas do OpenStreetMap |
| `unidades_pci` | as 30 unidades, com a conferência das coordenadas |
| `v_municipios` | tudo junto, uma linha por município |

Colunas: [`docs/dados/geo_dicionario.md`](../dados/geo_dicionario.md).

Exemplo:

```sql
SELECT d.nome, d.regiao_intermediaria, a.distancia_rodoviaria_km
FROM geo.dim_municipios d JOIN geo.acessibilidade_pci a USING (cod_ibge);
```

## Fontes e periodicidade

| Fonte | Atualiza |
| :--- | :--- |
| IBGE: municípios e regiões | mensal |
| IBGE: malha e área | trimestral |
| IBGE: Censo 2022 | semestral |
| OpenStreetMap: sedes, rodovias, terminais | semanal |
| OpenStreetMap: ferrovias | mensal |
| Unidades da PCI (arquivo da outra dupla) | toda execução |

Para mudar, edite `config/fontes/geo.toml` (ver `padrao_ingestao.md`).
OpenStreetMap: © colaboradores do OpenStreetMap, licença ODbL.

## Resultados

- Pela estrada, **65 municípios (468 mil habitantes)** ficam a mais de 50 km
  da PCI; em linha reta eram 11.
- A estrada é, em média, 30 % mais longa que a linha reta. Pior caso:
  Navegantes, 2,3 km em reta até a PCI de Itajaí e 24,5 km pela estrada (rio no meio).
- As 30 unidades da PCI estão no município certo, mas as coordenadas são do
  centro da cidade, não do endereço.

## Cuidados

- É distância, não tempo de viagem.
- A rede vai até estradas `secondary`, só de SC e sem balsas: a distância pela
  estrada pode passar do real. Casos com acesso à rede acima de 5 km estão
  marcados em `alerta_acesso`.
- O painel continua mostrando a linha reta a partir do centroide (método
  antigo); a distância pela estrada está no mesmo JSON, pronta para usar.
