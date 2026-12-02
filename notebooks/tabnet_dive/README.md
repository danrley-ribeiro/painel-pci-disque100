# Notebooks da fonte tabnet_dive (#47, #48)

| Notebook | Assunto |
| :--- | :--- |
| `00_tabnet_visao_geral_coleta` | consulta ao TABNET, bronze, frescor e controle de cargas |
| `01_tabnet_silver_limpeza` | limpeza, grupos etários, portão de qualidade e conferência com o site |
| `02_tabnet_gold_analise` | tabelas do esquema `tabnet_dive` e primeira análise |

Os `.ipynb` já estão executados. Para abrir:

```bash
python -m pipeline tabnet_dive     # gera a base, se ainda não existir
jupyter lab notebooks/tabnet_dive/
```

Para editar, mude o `.py` e regenere o `.ipynb`:

```bash
cd notebooks/tabnet_dive
jupytext --to ipynb --update 01_tabnet_silver_limpeza.py
jupyter nbconvert --to notebook --execute --inplace 01_tabnet_silver_limpeza.ipynb
```
