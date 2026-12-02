"""Crianças e adolescentes x pessoas idosas nas denúncias do Disque 100 (#52).

Qui-quadrado por dimensão (tipo de violação, violência sexual, relação com o suspeito, local, emergência, gênero e
município), com correção de Holm, V de Cramér e resíduos ajustados, mais as taxas por 100 mil habitantes de cada
público. Saídas em `data/processed`, lidas pela aplicação (#35).
"""

from .pipeline import executar

__all__ = ["executar"]
