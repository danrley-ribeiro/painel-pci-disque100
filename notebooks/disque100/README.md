# Notebooks da fonte disque100 (#45, #46)

| Notebook | Assunto |
| :--- | :--- |
| `00_disque100_visao_geral_pipeline` | parâmetros, controle de cargas e catálogo |
| `01_disque100_entrada_coleta` | arquivos de entrada e catálogo de URLs |
| `02_disque100_silver_qualidade` | limpeza, qualidade por período e ajustes de município |
| `03_disque100_gold_funil` | base pericial, funil e conferência com a N2 |

Os `.ipynb` já estão executados. Para abrir:

```bash
python -m pipeline disque100   # gera a base, se ainda não existir
jupyter lab notebooks/disque100/
```

Para editar, mude o `.py` e regenere o `.ipynb`:

```bash
cd notebooks/disque100
jupytext --to ipynb --update 03_disque100_gold_funil.py
jupyter nbconvert --to notebook --execute --inplace 03_disque100_gold_funil.ipynb
```
