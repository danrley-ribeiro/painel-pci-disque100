# Notebooks da fonte geo (#43)

| Notebook | Assunto |
| :--- | :--- |
| `00_geo_visao_geral_pipeline` | como o pipeline roda, parâmetros e atualização |
| `01_geo_bronze_coleta` | coleta das fontes |
| `02_geo_silver_qualidade` | limpeza e regras de qualidade |
| `03_geo_gold_municipios` | a tabela de municípios e as conferências |
| `04_geo_malha_viaria_transportes` | rodovias, ferrovias e terminais |
| `05_geo_acessibilidade_pci` | distância até a Polícia Científica |

Os `.ipynb` já estão executados. Para abrir:

```bash
python -m pipeline geo        # gera a base, se ainda não existir
jupyter lab notebooks/geo/
```

Para editar, mude o `.py` e regenere o `.ipynb`:

```bash
cd notebooks/geo
jupytext --to ipynb --update 03_geo_gold_municipios.py
jupyter nbconvert --to notebook --execute --inplace 03_geo_gold_municipios.ipynb
```
