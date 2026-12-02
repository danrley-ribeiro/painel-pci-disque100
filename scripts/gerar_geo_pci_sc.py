#!/usr/bin/env python3
"""
Gera a malha de SC e a distância de cada município até a PCI mais próxima.

Desde a issue #43 este script só chama o pipeline geo, que faz tudo em
camadas (bronze, silver, gold) e grava os mesmos arquivos de antes em
`data/processed/`:

    sc_malha_municipios.geojson
    sc_municipios_distancia_pci.json   (linha reta, como antes, e agora a distância rodoviária)
    sc_eixos_rodoviarios.json          (agora com o traçado real do OpenStreetMap)

Equivale a `python -m pipeline geo`. Os argumentos são repassados, por
exemplo `python scripts/gerar_geo_pci_sc.py --forcar`.

A distância do campo `distancia_pci_km_linha_reta` continua sendo haversine
em linha reta (centroide -> unidade). A rodoviária está em
`distancia_pci_km_rodoviaria`. Nenhuma das duas é tempo de viagem.
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pipeline.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["geo", *sys.argv[1:]]))
