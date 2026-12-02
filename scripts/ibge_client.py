"""Helper pras APIs de localidades e malhas do IBGE (compatibilidade).

O cliente passou para `pipeline/clientes/ibge.py` (issue #43), onde usa o
cliente HTTP comum do pipeline (User-Agent identificado, nova tentativa com
espera). Este arquivo só reexporta a classe para os scripts que fazem
`from ibge_client import IBGEClient` continuarem funcionando.
"""

import sys
from pathlib import Path

_RAIZ = str(Path(__file__).resolve().parent.parent)
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)

from pipeline.clientes.ibge import IBGEClient, rewind_para_d3  # noqa: E402

__all__ = ["IBGEClient", "rewind_para_d3"]
