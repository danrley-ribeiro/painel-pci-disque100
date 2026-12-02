#!/usr/bin/env python3
"""Ingestão da fonte IBGE na base DuckDB compartilhada (esquema `ibge`).

    python scripts/ingestao/ibge.py             # rodada incremental
    python scripts/ingestao/ibge.py --forcar    # refaz todas as camadas
    python scripts/ingestao/ibge.py --observar  # atualização contínua
    python scripts/ingestao/ibge.py --frescor   # situação de cada recurso
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pipeline.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["ibge", *sys.argv[1:]]))
