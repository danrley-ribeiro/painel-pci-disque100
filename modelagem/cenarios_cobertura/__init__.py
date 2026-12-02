"""Cenários de cobertura pericial: Unidades Móveis x núcleos novos (x realocação, só como referência) (#10).

Compara a rede atual das 30 unidades da PCI com +1 a +3 núcleos fixos, 1 a 3 Unidades Móveis e combinações, pelo
vazio pericial (casos além de 60 min de carro) na demanda projetada de crianças, adolescentes e idosos. A demanda
municipal vem de uma regressão binomial negativa com Bayes empírico, calibrada no volume regional da #31; o tempo,
do OSRM. Saídas em `data/processed`, lidas pela aba Cenários do painel.
"""

from .pipeline import executar

__all__ = ["executar"]
