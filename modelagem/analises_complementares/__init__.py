"""Análises complementares dos modelos propostos pela equipe (#18) e registro único dos modelos (#34).

- Séries temporais propostas (SARIMA, ETS amortecido, Theta) no mesmo retroteste da #31, contra a mesma ingênua,
  e a medida da imprevisibilidade da demanda por região e público;
- autocorrelação espacial (Moran global e LISA) da taxa municipal suavizada da #32;
- regras de associação (Apriori) entre o perfil das denúncias periciais;
- registro de todos os modelos do projeto, com a métrica de validação e um selo (sustenta a decisão, pouco
  conclusivo ou descartado), lido pela aplicação.
"""

from .pipeline import executar

__all__ = ["executar"]
