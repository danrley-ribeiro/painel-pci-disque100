# Notebooks da fonte ibge (#50)

| Notebook | Assunto |
| :--- | :--- |
| `00_ibge_visao_geral_pipeline` | parâmetros, controle de cargas e frescor |
| `01_ibge_bronze_coleta` | recursos do SIDRA e períodos coletados |
| `02_ibge_silver_qualidade` | limpeza e regras de qualidade |
| `03_ibge_gold_populacao` | tabelas finais, conferências e gráficos |

Os `.ipynb` já estão executados. Para abrir:

```bash
python -m pipeline ibge        # gera a base, se ainda não existir
jupyter lab notebooks/ibge/
```

Para editar, mude o `.py` e regenere o `.ipynb`:

```bash
cd notebooks/ibge
jupytext --to ipynb --update 03_ibge_gold_populacao.py
jupyter nbconvert --to notebook --execute --inplace 03_ibge_gold_populacao.ipynb
```
