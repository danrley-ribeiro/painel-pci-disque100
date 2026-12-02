#!/usr/bin/env python3
"""Atalho para python -m pipeline disque100 (#46)."""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pipeline.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main(["disque100", *sys.argv[1:]]))
