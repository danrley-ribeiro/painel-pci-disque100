#!/usr/bin/env python3
"""Ingestão da fonte conexis_antenas (esquema `conexis_antenas`). Lógica em pipeline/fontes/conexis_antenas/.

    python scripts/ingestao/conexis_antenas.py              # atualiza
    python scripts/ingestao/conexis_antenas.py --forcar     # refaz tudo
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pipeline.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["conexis_antenas", *sys.argv[1:]]))
