"""Linha de comando: `python -m modelagem.grupo_vulneravel`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .._compartilhado import ROOT_DIR
from .pipeline import executar


def construir_parser() -> argparse.ArgumentParser:
    """Argumentos da linha de comando, com os caminhos padrão do projeto."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=ROOT_DIR / "data" / "raw" / "disque100",
    )
    parser.add_argument(
        "--fato",
        type=Path,
        default=ROOT_DIR / "data" / "processed" / "sc_fato_denuncias.parquet",
    )
    parser.add_argument(
        "--saida",
        type=Path,
        default=ROOT_DIR / "data" / "processed",
    )
    parser.add_argument(
        "--banco",
        type=Path,
        default=ROOT_DIR / "data" / "database" / "grupo3.duckdb",
        help="Base DuckDB montada com IBGE, DIVE, OSRM e Anatel para o enriquecimento",
    )
    return parser


def main() -> None:
    args = construir_parser().parse_args()
    relatorio = executar(args.raw_dir, args.fato, args.saida, args.banco)
    print(json.dumps(relatorio, ensure_ascii=False, indent=2))
