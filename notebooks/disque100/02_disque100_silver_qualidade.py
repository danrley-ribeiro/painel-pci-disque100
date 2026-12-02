# -*- coding: utf-8 -*-
# %% [markdown]
# # Disque 100 02: silver, limpeza e qualidade por período
#
# `pipeline/fontes/disque100/silver.py` padroniza as colunas entre as eras do
# esquema dos microdados, filtra SC, valida o código IBGE do município pela
# fonte geo, tipa a data de cadastro e normaliza categorias. Severidades:
#
# | Severidade | Efeito |
# | :--- | :--- |
# | `quarentena` | a linha sai do fluxo, com o motivo |
# | `bloqueia` | a carga inteira para (campo essencial ausente, sem registros de SC) |
# | `alerta` | só registra em `meta.qualidade` |

# %%
from _nb import garantir_base, sql

garantir_base()

# %% [markdown]
# ## 1. Regras com falha na última execução

# %%
sql("""SELECT tabela, regra, severidade, avaliadas, falhas
       FROM meta.qualidade
       WHERE fonte = 'disque100' AND falhas > 0
         AND id_execucao = (SELECT id_execucao FROM meta.qualidade WHERE fonte = 'disque100'
                            ORDER BY avaliado_em DESC LIMIT 1)
       ORDER BY falhas DESC LIMIT 20""")

# %% [markdown]
# ## 2. Indicadores por período
#
# Município não identificado, datas inválidas ou ausentes, relação
# vítima-suspeito ausente e arquivos sem a coluna `grupo_vulneravel`
# (2023/1, indisponibilidade do esquema e não valor vazio).

# %%
sql("SELECT * FROM disque100.qualidade_periodo ORDER BY ano, semestre")

# %% [markdown]
# ## 3. Ajustes de município
#
# Mudanças de município contra a referência legada (ex.: Balneário Piçarras).

# %%
sql("SELECT * FROM disque100.ajustes_municipios ORDER BY registros DESC")
