"""Coleta da fonte osrm: matriz de tempo e distância de carro pela API `table` do OSRM.

Os pontos vêm da base da fonte `geo` (lida em modo leitura):
- partida: centroide de cada município (`geo.dim_municipios.centroide_lat/lon`) e, para
  comparar, a sede (`sede_lat/lon`);
- chegada: as 30 unidades da Polícia Científica (`geo.unidades_pci`).

Uma consulta por município (2 partidas x 30 chegadas), com pausa entre consultas
(política do servidor público: 1 por segundo). O bronze é um JSON só, com os pontos
usados e a resposta de cada consulta. Os `hint` do OSRM saem antes de gravar: mudam a
cada atualização do servidor e não são dado, então o hash só muda quando muda tempo,
distância ou ponto.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from pipeline.fontes.osrm import RECURSO, RECURSO_MUNICIPIOS
from pipeline.nucleo import base, etapas
from pipeline.nucleo.etapas import Coletor
from pipeline.nucleo.http import ClienteHttp, Resposta
from pipeline.nucleo.log import obter

log = obter("osrm.coleta")

ORIGENS = ("centroide", "sede")


def _valida(r: Resposta) -> Optional[str]:
    try:
        codigo = r.json().get("code")
    except ValueError:
        return "a resposta não é JSON"
    return None if codigo == "Ok" else f"OSRM respondeu code={codigo}"


def pontos() -> Dict[str, List[Dict[str, Any]]]:
    """Municípios (centroide e sede) e unidades da PCI, da base da geo."""
    if not Path(base.caminho_base("geo")).exists():
        raise RuntimeError("a base da fonte geo não existe: rode `python -m pipeline geo` antes desta fonte")
    with base.conexao("geo", somente_leitura=True) as con:
        municipios = con.execute(
            "SELECT cod_ibge, nome, centroide_lat, centroide_lon, sede_lat, sede_lon "
            "FROM geo.dim_municipios ORDER BY cod_ibge").pl().to_dicts()
        unidades = con.execute(
            "SELECT sigla, nome, municipio_declarado AS municipio, cod_ibge_declarado AS cod_ibge, lat, lon "
            "FROM geo.unidades_pci ORDER BY sigla").pl().to_dicts()
    return {"municipios": municipios, "unidades": unidades}


def _sem_hint(lugares: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{k: v for k, v in w.items() if k != "hint"} for w in lugares]


def coletor(cfg_fonte: Dict[str, Any]) -> Coletor:
    c = cfg_fonte["osrm"]

    def buscar() -> tuple:
        p = pontos()
        http = ClienteHttp()
        url = f"{c['url_base'].rstrip('/')}/table/v1/{c['perfil']}/"
        destinos = ";".join(f"{u['lon']:.6f},{u['lat']:.6f}" for u in p["unidades"])
        n = len(p["unidades"])
        params = {"sources": "0;1", "destinations": ";".join(str(i) for i in range(2, n + 2)),
                  "annotations": "duration,distance"}
        consultas = []
        for i, m in enumerate(p["municipios"], 1):
            origens = f"{m['centroide_lon']:.6f},{m['centroide_lat']:.6f};{m['sede_lon']:.6f},{m['sede_lat']:.6f}"
            r = http.get(url + origens + ";" + destinos, params=params, validar=_valida).json()
            consultas.append({"cod_ibge": m["cod_ibge"], "origens": list(ORIGENS),
                              "durations": r["durations"], "distances": r["distances"],
                              "sources": _sem_hint(r["sources"]), "destinations": _sem_hint(r["destinations"])})
            if i % 50 == 0:
                log.info("osrm: %d/%d municípios consultados", i, len(p["municipios"]))
            time.sleep(float(c["pausa_s"]))
        conteudo = json.dumps({"servidor": c["url_base"], "perfil": c["perfil"], **p, "consultas": consultas},
                              ensure_ascii=False, sort_keys=True).encode("utf-8")
        return conteudo, "json", {"url": url, "consultas": len(consultas), "unidades": n}

    return Coletor(buscar)


def coletor_municipios(cfg_fonte: Dict[str, Any]) -> Coletor:
    """Partida no centroide e na sede (como na matriz_tempo) x chegada na sede (onde ficaria um núcleo).

    Em blocos de origens x destinos, um bloco por consulta e por ponto de partida.
    """
    c = cfg_fonte["osrm"]

    def buscar() -> tuple:
        municipios = pontos()["municipios"]
        http = ClienteHttp()
        url = f"{c['url_base'].rstrip('/')}/table/v1/{c['perfil']}/"
        bloco = int(c["bloco_municipios"])
        fatias = [municipios[i:i + bloco] for i in range(0, len(municipios), bloco)]
        consultas = []
        for partida in ORIGENS:
            for origens in fatias:
                for destinos in fatias:
                    lugares = origens + destinos
                    coordenadas = ";".join([f"{m[partida + '_lon']:.6f},{m[partida + '_lat']:.6f}" for m in origens]
                                           + [f"{m['sede_lon']:.6f},{m['sede_lat']:.6f}" for m in destinos])
                    params = {"sources": ";".join(str(i) for i in range(len(origens))),
                              "destinations": ";".join(str(i) for i in range(len(origens), len(lugares))),
                              "annotations": "duration,distance"}
                    r = http.get(url + coordenadas, params=params, validar=_valida).json()
                    consultas.append({"origem": partida, "origens": [m["cod_ibge"] for m in origens],
                                      "destinos": [m["cod_ibge"] for m in destinos],
                                      "durations": r["durations"], "distances": r["distances"]})
                    time.sleep(float(c["pausa_s"]))
                log.info("osrm: %d/%d blocos consultados", len(consultas), len(ORIGENS) * len(fatias) ** 2)
        conteudo = json.dumps({"servidor": c["url_base"], "perfil": c["perfil"], "municipios": municipios,
                               "consultas": consultas}, ensure_ascii=False, sort_keys=True).encode("utf-8")
        return conteudo, "json", {"url": url, "consultas": len(consultas), "municipios": len(municipios)}

    return Coletor(buscar)


def coletores(cfg_fonte: Dict[str, Any]) -> Dict[str, Coletor]:
    return {RECURSO: coletor(cfg_fonte), RECURSO_MUNICIPIOS: coletor_municipios(cfg_fonte)}
