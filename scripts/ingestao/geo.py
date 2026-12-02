#!/usr/bin/env python3
"""Ingestão da fonte geo na base DuckDB compartilhada (esquema `geo`).

Script de entrada no padrão de `scripts/ingestao/<fonte>.py` (um por fonte,
issue #42). Toda a lógica está em `pipeline/fontes/geo/`; aqui só a chamada.

    python scripts/ingestao/geo.py                 # uma rodada incremental
    python scripts/ingestao/geo.py --forcar        # refaz tudo
    python scripts/ingestao/geo.py --observar      # atualização contínua (TTL de cada recurso)
    python scripts/ingestao/geo.py --frescor       # situação de cada recurso
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pipeline.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["geo", *sys.argv[1:]]))
