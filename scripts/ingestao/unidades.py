#!/usr/bin/env python3
"""Ingestão da fonte unidades (esquema `unidades`). Lógica em pipeline/fontes/unidades/.

    python scripts/ingestao/unidades.py              # atualiza (só reprocessa se o portal mudou)
    python scripts/ingestao/unidades.py --forcar     # refaz tudo
    python scripts/ingestao/unidades.py --frescor    # situação de cada recurso
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pipeline.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["unidades", *sys.argv[1:]]))
