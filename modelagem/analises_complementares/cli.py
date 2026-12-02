"""Linha de comando: `python -m modelagem.analises_complementares` (depois da #31, #32, #33, #10, #52, #53 e #54)."""

from __future__ import annotations

import argparse
from pathlib import Path

from .._compartilhado import ROOT_DIR
from .pipeline import executar


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--banco", type=Path, default=ROOT_DIR / "data/database/grupo3.duckdb")
    parser.add_argument("--processados", type=Path, default=ROOT_DIR / "data/processed")
    args = parser.parse_args()
    if not args.banco.is_file():
        parser.error(f"Base não encontrada: {args.banco}")
    executar(args.banco, args.processados)
