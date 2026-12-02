# Notebooks da fonte unidades (#49)

| Notebook | Assunto |
| :--- | :--- |
| `00_unidades_visao_geral_pipeline` | parâmetros, controle de cargas e frescor |
| `01_unidades_bronze_coleta` | raspagem do portal da PCI-SC |
| `02_unidades_silver_qualidade` | limpeza e regras de qualidade |
| `03_unidades_gold_pci` | tabelas finais, conferência das coordenadas e mapa |

Os `.ipynb` já estão executados. Para abrir:

```bash
python -m pipeline unidades    # gera a base, se ainda não existir
jupyter lab notebooks/unidades/
```

Para editar, mude o `.py` e regenere o `.ipynb`:

```bash
cd notebooks/unidades
jupytext --to ipynb --update 03_unidades_gold_pci.py
jupyter nbconvert --to notebook --execute --inplace 03_unidades_gold_pci.ipynb
```
