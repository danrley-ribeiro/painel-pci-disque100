#!/usr/bin/env python3
"""Ingestão da fonte anatel_cobertura (esquema `anatel_cobertura`). Lógica em pipeline/fontes/anatel_cobertura/.

    python scripts/ingestao/anatel_cobertura.py              # atualiza
    python scripts/ingestao/anatel_cobertura.py --forcar     # refaz tudo
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pipeline.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["anatel_cobertura", *sys.argv[1:]]))
