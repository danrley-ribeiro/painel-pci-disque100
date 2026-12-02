# Notebooks da fonte conexis_antenas (#30)

| Notebook | Assunto |
| :--- | :--- |
| `00_antenas_visao_geral_coleta` | o ZIP da Conexis, bronze, frescor e controle de cargas |
| `01_antenas_silver_coordenadas` | limpeza, conversão das coordenadas e conferência com a geo |
| `02_antenas_gold_cobertura_isolamento` | cobertura por município, isolamento e a lista da issue #30 |

Os `.ipynb` já estão executados. Para abrir:

```bash
python -m pipeline geo              # a gold lê a base da geo
python -m pipeline conexis_antenas  # gera a base, se ainda não existir
jupyter lab notebooks/conexis_antenas/
```

Para editar, mude o `.py` e regenere o `.ipynb`:

```bash
cd notebooks/conexis_antenas
jupytext --to ipynb --update 01_antenas_silver_coordenadas.py
jupyter nbconvert --to notebook --execute --inplace 01_antenas_silver_coordenadas.ipynb
```
