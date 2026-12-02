"""Análise #53: python -m modelagem.sus_disque100."""

from __future__ import annotations

import argparse
from pathlib import Path

from .._compartilhado import ROOT_DIR
from .pipeline import executar
from .validacao import validar


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--banco", type=Path, default=ROOT_DIR / "data/database/grupo3.duckdb")
    parser.add_argument("--processados", type=Path, default=ROOT_DIR / "data/processed")
    parser.add_argument("--referencia-31", type=Path,
                        default=ROOT_DIR / "data/processed/sc_previsao_pericial_metricas.json")
    parser.add_argument("--validar", action="store_true", help="Confere as saídas existentes sem ajustar modelos nem escrever")
    args = parser.parse_args()
    for arquivo in (args.banco, args.referencia_31):
        if not arquivo.is_file():
            parser.error(f"Arquivo não encontrado: {arquivo}")
    acao = validar if args.validar else executar
    acao(args.banco, args.processados, args.referencia_31)
