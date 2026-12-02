"""Cliente da Overpass API (consulta ao OpenStreetMap).

Os servidores públicos ficam sobrecarregados com frequência. Quando isso
acontece, a resposta pode ser um HTTP 429/504 ou, pior, um HTTP 200 com
`remark` de erro e lista vazia. O validador recusa esses casos, e o
`ClienteHttp` tenta de novo com espera e depois passa ao próximo espelho.

Dados do OpenStreetMap: © colaboradores do OpenStreetMap, licença ODbL.
"""

from __future__ import annotations

from typing import List, Optional

from pipeline.nucleo.http import ClienteHttp, Resposta


def _validar(resp: Resposta) -> Optional[str]:
    try:
        dados = resp.json()
    except ValueError:
        return "não é JSON (provável página de sobrecarga)"
    remark = str(dados.get("remark") or "")
    if "error" in remark.lower() or "timed out" in remark.lower() or "out of memory" in remark.lower():
        return f"remark do servidor: {remark[:160]}"
    if not dados.get("elements"):
        return "resposta sem elementos"
    return None


class OverpassClient:
    def __init__(self, espelhos: List[str], timeout_consulta_s: int = 240, area: str = "",
                 http: Optional[ClienteHttp] = None) -> None:
        self.espelhos = espelhos
        self.timeout_consulta_s = timeout_consulta_s
        self.area = area
        # o timeout HTTP precisa cobrir o tempo que o servidor leva para montar a resposta
        self.http = http or ClienteHttp({"timeout_s": timeout_consulta_s + 60})

    def montar(self, corpo: str) -> str:
        """Prefixa a consulta com o cabeçalho JSON e a área (`.area`)."""
        return f"[out:json][timeout:{self.timeout_consulta_s}];{self.area}->.area;{corpo}"

    def consultar(self, corpo: str) -> Resposta:
        return self.http.post(self.espelhos, data={"data": self.montar(corpo)}, validar=_validar)


# Consultas usadas pela fonte geo. `.area` é a área de SC.

def consulta_rodovias(classes: List[str]) -> str:
    regex = "|".join(classes)
    return f'way["highway"~"^({regex})$"](area.area);out tags geom;'


def consulta_ferrovias() -> str:
    return 'way["railway"~"^(rail|disused|abandoned|preserved)$"](area.area);out tags geom;'


def consulta_transportes() -> str:
    return (
        "("
        'nwr["aeroway"="aerodrome"](area.area);'
        'nwr["amenity"="bus_station"](area.area);'
        'nwr["amenity"="ferry_terminal"](area.area);'
        'nwr["harbour"="yes"](area.area);'
        'nwr["landuse"="port"](area.area);'
        'nwr["industrial"="port"](area.area);'
        ");out tags center;"
    )


def consulta_sedes() -> str:
    """Relações dos municípios (admin_level 8) com os membros e os nós de sede.

    `out body` traz os membros com o papel; é por ele que se sabe qual nó é o
    `admin_centre` (sede) e qual é só o `label` (rótulo do mapa).
    """
    return (
        'rel["boundary"="administrative"]["admin_level"="8"](area.area)->.m;'
        '.m out body;'
        '(node(r.m:"admin_centre");node(r.m:"label"););out;'
    )
