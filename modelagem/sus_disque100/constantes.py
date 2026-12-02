"""Decisões fixadas antes do experimento; não selecionar atrasos pelo menor erro."""

PUBLICOS = {"total": ("crianca", "adolescente", "idoso"),
            "criancas": ("crianca", "adolescente"), "idosos": ("idoso",)}
ROTULOS = {"total": "Crianças, adolescentes e idosos", "criancas": "Crianças e adolescentes (0–17)",
           "idosos": "Pessoas idosas (60+)"}
DEFASAGENS = range(-12, 13)
MINIMO_PARES = 24
ATRASO_PRINCIPAL = 3
ATRASOS = (1, 3, 6, 12)
SEMENTE = 53
BOOTSTRAPS = 2000
BLOCO_ORIGENS = 6  # origens consecutivas por bloco da bootstrap circular
ROTULOS_METODO = {"ingenua": "Ingênua sazonal", "sem_sinan": "Sem SINAN", "sinan_anual": "SINAN anual publicado",
                  "sinan_anual_harmonizado": "SINAN anual harmonizado",
                  **{f"sinan_mensal_{a}m": f"SINAN mensal, atraso de {a} {'mês' if a == 1 else 'meses'}"
                     for a in ATRASOS}}

