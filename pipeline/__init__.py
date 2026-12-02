"""Pipeline de dados do Grupo 3 (INE5687, UFSC).

Organização em camadas (arquitetura medalhão), igual para todas as fontes:

    fonte  ->  bronze (bruto, imutável)  ->  silver (limpo, validado)  ->  gold (DuckDB)

- `pipeline.nucleo`   peças comuns: configuração, HTTP, bronze, base DuckDB,
                      controle de cargas, portão de qualidade, geometria, texto.
- `pipeline.clientes` clientes das APIs externas (IBGE, Overpass/OSM).
- `pipeline.fontes`   uma subpasta por fonte, cada uma com coleta, silver e gold.

Para rodar uma fonte: `python -m pipeline geo` (ver `python -m pipeline --help`).
"""

__version__ = "0.1.0"
