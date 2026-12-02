"""Silver da fonte osrm: do JSON das consultas para tabelas.

Três tabelas, lidas do mesmo bronze:

- `matriz`: uma linha por município x ponto de partida (centroide, sede) x unidade da PCI,
  com o tempo (s) e a distância (m) de carro;
- `origens`: os pontos de partida e onde o OSRM os encaixou na malha (`acesso_m` = distância
  em linha reta do ponto até a via mais próxima, trecho que o OSRM não conta);
- `unidades`: as 30 unidades usadas como chegada, com o mesmo encaixe.

E uma do bronze `matriz_municipios`:

- `matriz_municipios`: uma linha por par de municípios x ponto de partida (centroide, sede da origem),
  até a sede do destino, com o tempo (s) e a distância (m) de carro.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Dict, List

import polars as pl

from pipeline.fontes.osrm import FONTE, RECURSO, RECURSO_MUNICIPIOS
from pipeline.nucleo import bronze, etapas, qualidade as q
from pipeline.nucleo.etapas import TabelaSilver

ESQUEMA_MATRIZ = {"cod_ibge": pl.Utf8, "origem": pl.Utf8, "sigla": pl.Utf8,
                  "duracao_s": pl.Float64, "distancia_m": pl.Float64}
ESQUEMA_ORIGENS = {"cod_ibge": pl.Utf8, "origem": pl.Utf8, "lat": pl.Float64, "lon": pl.Float64,
                   "lat_via": pl.Float64, "lon_via": pl.Float64, "via": pl.Utf8, "acesso_m": pl.Float64}
ESQUEMA_UNIDADES = {"sigla": pl.Utf8, "nome": pl.Utf8, "municipio": pl.Utf8, "cod_ibge": pl.Utf8,
                    "lat": pl.Float64, "lon": pl.Float64, "lat_via": pl.Float64, "lon_via": pl.Float64,
                    "acesso_m": pl.Float64}
ESQUEMA_MATRIZ_MUNICIPIOS = {"cod_origem": pl.Utf8, "origem": pl.Utf8, "cod_destino": pl.Utf8,
                             "duracao_s": pl.Float64, "distancia_m": pl.Float64}


@lru_cache(maxsize=1)
def _json(sha: str, caminho: str) -> Dict[str, Any]:
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def _dados(v: bronze.VersaoBronze) -> Dict[str, Any]:
    return _json(v.sha256, str(v.caminho))


def ler_matriz(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
    d = _dados(v)
    siglas = [u["sigla"] for u in d["unidades"]]
    linhas = []
    for c in d["consultas"]:
        for i, origem in enumerate(c["origens"]):
            for j, sigla in enumerate(siglas):
                linhas.append({"cod_ibge": c["cod_ibge"], "origem": origem, "sigla": sigla,
                               "duracao_s": c["durations"][i][j], "distancia_m": c["distances"][i][j]})
    return pl.DataFrame(linhas, schema=ESQUEMA_MATRIZ)


def ler_origens(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
    d = _dados(v)
    municipios = {m["cod_ibge"]: m for m in d["municipios"]}
    linhas = []
    for c in d["consultas"]:
        m = municipios[c["cod_ibge"]]
        for origem, w in zip(c["origens"], c["sources"]):
            linhas.append({"cod_ibge": c["cod_ibge"], "origem": origem,
                           "lat": m[f"{origem}_lat"], "lon": m[f"{origem}_lon"],
                           "lat_via": w["location"][1], "lon_via": w["location"][0],
                           "via": w.get("name") or None, "acesso_m": w.get("distance")})
    return pl.DataFrame(linhas, schema=ESQUEMA_ORIGENS)


def ler_unidades(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
    d = _dados(v)
    # o encaixe da unidade na malha é o mesmo em todas as consultas: vale o da primeira
    encaixe = d["consultas"][0]["destinations"] if d["consultas"] else [{}] * len(d["unidades"])
    linhas = [{**{k: u[k] for k in ("sigla", "nome", "municipio", "cod_ibge", "lat", "lon")},
               "lat_via": w.get("location", [None, None])[1], "lon_via": w.get("location", [None, None])[0],
               "acesso_m": w.get("distance")} for u, w in zip(d["unidades"], encaixe)]
    return pl.DataFrame(linhas, schema=ESQUEMA_UNIDADES)


def ler_matriz_municipios(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
    linhas = []
    for c in _dados(v)["consultas"]:
        for i, origem in enumerate(c["origens"]):
            for j, destino in enumerate(c["destinos"]):
                linhas.append({"cod_origem": origem, "origem": c["origem"], "cod_destino": destino,
                               "duracao_s": c["durations"][i][j], "distancia_m": c["distances"][i][j]})
    return pl.DataFrame(linhas, schema=ESQUEMA_MATRIZ_MUNICIPIOS)


TABELAS: Dict[str, TabelaSilver] = {
    "matriz": TabelaSilver(RECURSO, ler_matriz),
    "origens": TabelaSilver(RECURSO, ler_origens),
    "unidades": TabelaSilver(RECURSO, ler_unidades),
    "matriz_municipios": TabelaSilver(RECURSO_MUNICIPIOS, ler_matriz_municipios),
}


def _matriz_completa() -> q.Regra:
    """Todo município tem as duas partidas para todas as unidades."""
    def teste(df: pl.DataFrame) -> tuple:
        mun, uni = df["cod_ibge"].n_unique(), df["sigla"].n_unique()
        esperado = mun * 2 * uni
        return df.height == esperado, f"{df.height} linhas, esperado {mun} municípios x 2 partidas x {uni} unidades"
    return q.Regra("matriz_completa", "município x partida x unidade completo", teste, "bloqueia", de_tabela=True)


def _pares_completos() -> q.Regra:
    """Todo par origem x destino aparece uma vez por ponto de partida (a diagonal vai até a própria sede)."""
    def teste(df: pl.DataFrame) -> tuple:
        n, partidas = df["cod_origem"].n_unique(), df["origem"].n_unique()
        pares = df.select(pl.struct("cod_origem", "origem", "cod_destino").n_unique()).item()
        ok = pares == df.height == n * n * partidas
        return ok, f"{df.height} linhas, {pares} pares distintos, esperado {n} x {n} x {partidas} partidas"
    return q.Regra("pares_completos", "origem x partida x destino completo", teste, "bloqueia", de_tabela=True)


def regras(cfg: Dict[str, Any]) -> Dict[str, List[q.Regra]]:
    return {
        "matriz": [
            q.colunas_obrigatorias(list(ESQUEMA_MATRIZ)),
            q.contagem(295 * 2 * 30),
            _matriz_completa(),
            q.padrao("cod_ibge", r"^42\d{5}$", "código IBGE de SC com 7 dígitos"),
            # sem rota (ponto ilhado na malha) vem nulo: vai para a quarentena
            q.nao_nulo("duracao_s"),
            q.nao_nulo("distancia_m"),
            q.intervalo("duracao_s", 0, 24 * 3600),
            q.intervalo("distancia_m", 0, 2_000_000),
        ],
        "origens": [q.contagem(295 * 2), q.nao_nulo("lat_via"), q.intervalo("acesso_m", 0, 20_000, "alerta")],
        "unidades": [q.contagem(30), q.unico("sigla"), q.intervalo("acesso_m", 0, 2_000, "alerta")],
        "matriz_municipios": [
            q.colunas_obrigatorias(list(ESQUEMA_MATRIZ_MUNICIPIOS)),
            q.contagem(295 * 295 * 2),
            _pares_completos(),
            q.padrao("cod_origem", r"^42\d{5}$", "código IBGE de SC com 7 dígitos"),
            q.padrao("cod_destino", r"^42\d{5}$", "código IBGE de SC com 7 dígitos"),
            q.nao_nulo("duracao_s"),
            q.nao_nulo("distancia_m"),
            q.intervalo("duracao_s", 0, 24 * 3600),
            q.intervalo("distancia_m", 0, 2_000_000),
        ],
    }


def ler(tabela: str) -> pl.DataFrame:
    return etapas.ler_silver(FONTE, tabela)
