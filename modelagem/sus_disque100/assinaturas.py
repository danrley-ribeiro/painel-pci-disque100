"""Assinatura do código da análise e da #31 (de quem ela reaproveita o modelo).

Mudanças nos dados da fonte tabnet_dive aparecem nos hashes de entrada (`dados.ler`), não aqui.
"""

import hashlib
from pathlib import Path

from .._compartilhado import ROOT_DIR


def codigo():
    caminhos = sorted(Path(__file__).parent.glob("*.py"))
    caminhos += [ROOT_DIR / "modelagem/demanda_pericial" / n
                 for n in ("modelo.py", "dados.py", "contexto.py", "constantes.py")]
    h = hashlib.sha256()
    for caminho in caminhos:
        h.update(caminho.relative_to(ROOT_DIR).as_posix().encode())
        h.update(caminho.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()
