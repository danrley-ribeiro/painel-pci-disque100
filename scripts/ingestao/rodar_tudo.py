#!/usr/bin/env python3
"""Roda a ingestão de todas as fontes e monta a base de trabalho `data/database/grupo3.duckdb`.

    python scripts/ingestao/rodar_tudo.py              # atualiza o que venceu e monta
    python scripts/ingestao/rodar_tudo.py --do-zero    # apaga bases e silver e gera tudo de novo
    python scripts/ingestao/rodar_tudo.py --forcar     # também coleta tudo de novo nas fontes

Equivale a `python -m pipeline todas`.
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pipeline.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["todas", *sys.argv[1:]]))
