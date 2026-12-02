"""Previsão mensal de demanda pericial por região intermediária (#31).

Alvo: denúncias únicas periciais de crianças, adolescentes e idosos (e, em separado, de crianças e
adolescentes). Modelo: média de um nível por dia útil e de um XGBoost global alimentado pelo Disque 100
e pela DIVE. Saídas em `data/processed`, lidas pela aba Previsão do painel.
"""

from .pipeline import executar

__all__ = ["executar"]
