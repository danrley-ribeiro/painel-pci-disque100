"""Silver da fonte geo: lê o bronze, limpa, tipa, valida e grava Parquet.

Uma função `ler_<recurso>` por recurso (parse puro, sem efeito colateral) e uma
lista de regras por tabela. O resto (portão de qualidade, quarentena, gravação
em `data/silver/geo/<tabela>.parquet`, registro da carga) é comum a todas as
fontes e fica em `pipeline.nucleo.etapas.transformar`.

Geometrias ficam em WKT (texto), legível por shapely, DuckDB spatial, QGIS e
GeoPandas, sem depender de extensão.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

import polars as pl
import shapely
from shapely.geometry import LineString

from pipeline.fontes.geo import FONTE
from pipeline.nucleo import bronze, etapas, qualidade as q
from pipeline.nucleo.controle import Execucao
from pipeline.nucleo.etapas import TabelaSilver
from pipeline.nucleo.geo import area_km2, comprimento_km, geometria
from pipeline.nucleo.texto import normalizar_nome

RE_COD_SC = r"^42\d{5}$"

# hierarquia viária do OSM (1 = mais alta)
HIERARQUIA = {"motorway": 1, "trunk": 2, "primary": 3, "secondary": 4}
PAVIMENTADO = {"asphalt", "paved", "concrete", "concrete:plates", "paving_stones", "sett", "chipseal"}
SITUACAO_FERROVIA = {"rail": "em_operacao", "disused": "desativada", "abandoned": "abandonada",
                     "preserved": "preservada"}


# =============================================================================
# Parsers: bronze -> DataFrame
# =============================================================================

def ler_municipios(dados: List[Dict[str, Any]]) -> pl.DataFrame:
    return pl.DataFrame([{
        "cod_ibge": str(r["municipio-id"]),
        "nome": r["municipio-nome"],
        "nome_normalizado": normalizar_nome(r["municipio-nome"]),
        "uf_sigla": r["UF-sigla"],
        "cod_uf": int(r["UF-id"]),
        "cod_mesorregiao": int(r["mesorregiao-id"]),
        "mesorregiao": r["mesorregiao-nome"],
        "cod_microrregiao": int(r["microrregiao-id"]),
        "microrregiao": r["microrregiao-nome"],
        "cod_regiao_intermediaria": int(r["regiao-intermediaria-id"]),
        "regiao_intermediaria": r["regiao-intermediaria-nome"],
        "cod_regiao_imediata": int(r["regiao-imediata-id"]),
        "regiao_imediata": r["regiao-imediata-nome"],
    } for r in dados], infer_schema_length=None)


def ler_malha(geojson: Dict[str, Any]) -> pl.DataFrame:
    linhas = []
    for f in geojson["features"]:
        bruta = shapely.geometry.shape(f["geometry"])
        geom = geometria(f)
        linhas.append({
            "cod_ibge": str(f["properties"]["codarea"]),
            "geom_wkt": geom.wkt,
            "geometria_valida_na_fonte": bool(bruta.is_valid),
            "partes": len(getattr(geom, "geoms", [geom])),
            "vertices": int(shapely.get_num_coordinates(geom)),
            "area_calculada_km2": round(area_km2(geom), 3),
            "perimetro_km": round(comprimento_km(geom.boundary), 3),
        })
    return pl.DataFrame(linhas, infer_schema_length=None)


def ler_metadados_malha(dados: List[Dict[str, Any]]) -> pl.DataFrame:
    linhas = []
    for r in dados:
        lim = r.get("regiao-limitrofe") or [{}, {}]
        linhas.append({
            "cod_ibge": str(r["id"]),
            "nome_ibge": r.get("nome"),
            "centroide_ibge_lat": float(r["centroide"]["latitude"]),
            "centroide_ibge_lon": float(r["centroide"]["longitude"]),
            "bbox_lon_min": float(lim[0].get("longitude")) if lim[0] else None,
            "bbox_lat_max": float(lim[0].get("latitude")) if lim[0] else None,
            "bbox_lon_max": float(lim[1].get("longitude")) if lim[1] else None,
            "bbox_lat_min": float(lim[1].get("latitude")) if lim[1] else None,
            "area_km2_ibge": float(r["area"]["dimensao"]),
        })
    return pl.DataFrame(linhas, infer_schema_length=None)


def _numero(valor: Any) -> Optional[float]:
    """SIDRA usa '-', '...', 'X' para ausente/sigiloso."""
    try:
        return float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        return None


def ler_censo(dados: List[Dict[str, Any]], periodo: str) -> pl.DataFrame:
    corpo = [r for r in dados[1:] if r.get("NC") == "6"]      # a 1a linha é o cabeçalho
    por_mun: Dict[str, Dict[str, Any]] = {}
    nomes = {"93": "populacao", "6318": "area_km2_censo", "614": "densidade_hab_km2"}
    for r in corpo:
        d = por_mun.setdefault(r["D1C"], {"cod_ibge": r["D1C"], "nome_sidra": r["D1N"], "ano_censo": int(periodo)})
        if r["D2C"] in nomes:
            d[nomes[r["D2C"]]] = _numero(r["V"])
    df = pl.DataFrame(list(por_mun.values()), infer_schema_length=None)
    return df.with_columns(pl.col("populacao").cast(pl.Int64))


def ler_sedes(dados: Dict[str, Any]) -> pl.DataFrame:
    nos = {e["id"]: e for e in dados["elements"] if e["type"] == "node"}
    linhas = []
    for rel in (e for e in dados["elements"] if e["type"] == "relation"):
        tags = rel.get("tags", {})
        papeis = {m["role"]: m["ref"] for m in rel.get("members", []) if m["type"] == "node"}
        origem = "admin_centre" if "admin_centre" in papeis else ("label" if "label" in papeis else None)
        no = nos.get(papeis.get(origem)) if origem else None
        linhas.append({
            "cod_ibge": str(tags.get("IBGE:GEOCODIGO", "")).strip() or None,
            "nome_osm": tags.get("name"),
            "osm_relacao_id": int(rel["id"]),
            "osm_no_id": int(no["id"]) if no else None,
            "sede_nome": (no or {}).get("tags", {}).get("name"),
            "sede_lugar": (no or {}).get("tags", {}).get("place"),
            "sede_lat": float(no["lat"]) if no else None,
            "sede_lon": float(no["lon"]) if no else None,
            "sede_origem": origem,
            "wikidata": tags.get("wikidata"),
        })
    return pl.DataFrame(linhas, infer_schema_length=None)


def _refs(tags: Dict[str, Any]) -> List[str]:
    brutos = re.split(r"[;,/]", str(tags.get("ref") or ""))
    return [re.sub(r"\s+", "", r).upper() for r in brutos if r.strip()]


def jurisdicao(refs: List[str]) -> str:
    """Pela designação: BR- é federal, SC- é estadual; sem designação é via urbana ou municipal."""
    if any(r.startswith("BR") for r in refs):
        return "federal"
    if any(r.startswith("SC") for r in refs):
        return "estadual"
    if refs:
        return "outra"          # ex.: PRC-280, rodovia de outra UF que entra em SC
    return "sem_designacao"


def _inteiro(valor: Any) -> Optional[int]:
    m = re.match(r"^\s*(\d+)", str(valor or ""))
    return int(m.group(1)) if m else None


def _linha(e: Dict[str, Any]) -> LineString:
    return LineString([(p["lon"], p["lat"]) for p in e.get("geometry", [])])


def ler_rodovias(dados: Dict[str, Any]) -> pl.DataFrame:
    linhas = []
    for e in dados["elements"]:
        if e["type"] != "way" or len(e.get("geometry", [])) < 2:
            continue
        t = e.get("tags", {})
        classe = t.get("highway", "")
        base = classe.replace("_link", "")
        refs = _refs(t)
        geom = _linha(e)
        linhas.append({
            "osm_id": int(e["id"]),
            "classe": classe,
            "classe_base": base,
            "hierarquia": HIERARQUIA.get(base),
            "ligacao": classe.endswith("_link"),
            "refs": refs,
            "ref_principal": refs[0] if refs else None,
            "jurisdicao": jurisdicao(refs),
            "nome": t.get("name"),
            "pavimento": t.get("surface"),
            "pavimentada": (t.get("surface") in PAVIMENTADO) if t.get("surface") else None,
            "faixas": _inteiro(t.get("lanes")),
            "velocidade_max_kmh": _inteiro(t.get("maxspeed")),
            "sentido_unico": t.get("oneway") in ("yes", "1", "true"),
            "operador": t.get("operator"),
            "pontos": len(e["geometry"]),
            "comprimento_km": round(comprimento_km(geom), 4),
            "geom_wkt": geom.wkt,
        })
    return pl.DataFrame(linhas, infer_schema_length=None, schema_overrides={"refs": pl.List(pl.Utf8)})


def ler_ferrovias(dados: Dict[str, Any]) -> pl.DataFrame:
    linhas = []
    for e in dados["elements"]:
        if e["type"] != "way" or len(e.get("geometry", [])) < 2:
            continue
        t = e.get("tags", {})
        geom = _linha(e)
        linhas.append({
            "osm_id": int(e["id"]),
            "situacao": SITUACAO_FERROVIA.get(t.get("railway"), t.get("railway")),
            "uso": t.get("usage"),
            "servico": t.get("service"),
            "nome": t.get("name"),
            "operador": t.get("operator"),
            "bitola_mm": _inteiro(t.get("gauge")),
            "comprimento_km": round(comprimento_km(geom), 4),
            "geom_wkt": geom.wkt,
        })
    return pl.DataFrame(linhas, infer_schema_length=None)


def _categoria_transporte(t: Dict[str, Any]) -> Optional[str]:
    if t.get("aeroway") == "aerodrome":
        return "aerodromo"
    if t.get("amenity") == "bus_station":
        return "rodoviaria"
    if t.get("amenity") == "ferry_terminal":
        return "terminal_balsa"
    if t.get("harbour") == "yes" or t.get("landuse") == "port" or t.get("industrial") == "port":
        return "porto"
    return None


def ler_transportes(dados: Dict[str, Any]) -> pl.DataFrame:
    linhas = []
    for e in dados["elements"]:
        t = e.get("tags", {})
        ponto = e if "lat" in e else e.get("center", {})
        linhas.append({
            "osm_tipo": e["type"],
            "osm_id": int(e["id"]),
            "categoria": _categoria_transporte(t),
            "nome": t.get("name"),
            "iata": t.get("iata"),
            "icao": t.get("icao"),
            "tipo_aerodromo": t.get("aerodrome:type") or t.get("aerodrome"),
            "operador": t.get("operator"),
            "lat": ponto.get("lat"),
            "lon": ponto.get("lon"),
        })
    return pl.DataFrame(linhas, infer_schema_length=None, schema_overrides={"lat": pl.Float64, "lon": pl.Float64})


_RE_SIGLA_PCI = re.compile(r"PCI/[A-Z/]+")


def ler_pci(dados: List[Dict[str, Any]]) -> pl.DataFrame:
    linhas = []
    for u in dados:
        nome = str(u.get("nome_unidade") or "").strip()
        m = _RE_SIGLA_PCI.search(nome)
        if "Superintend" in nome:
            tipo = "Superintendência Regional"
        elif "Núcleo" in nome or "Nucleo" in nome:
            tipo = "Núcleo Regional"
        else:
            tipo = "Unidade Regional"
        linhas.append({
            "sigla": m.group(0) if m else None,
            "slug": u.get("slug"),
            "nome": nome,
            "tipo": tipo,
            "municipio_declarado": u.get("municipio"),
            "cod_ibge_declarado": str(u.get("ibge_code") or "").strip() or None,
            "lat": float(u["latitude"]) if u.get("latitude") is not None else None,
            "lon": float(u["longitude"]) if u.get("longitude") is not None else None,
            "rodovia_principal": u.get("rodovia_principal"),
            "url_oficial": u.get("url_oficial"),
        })
    return pl.DataFrame(linhas, infer_schema_length=None)


# =============================================================================
# Regras de qualidade por tabela
# =============================================================================

def regras(cfg: Dict[str, Any]) -> Dict[str, List[q.Regra]]:
    n = int(cfg["municipios"]["quantidade_esperada"])
    lim = cfg["limites"]

    def dentro_sc(lat: str, lon: str) -> q.Regra:
        return q.Regra(
            f"{lat}_{lon}_em_sc", "coordenada dentro do retângulo de SC",
            lambda df: ~(pl.col(lat).is_between(lim["lat_min"], lim["lat_max"])
                         & pl.col(lon).is_between(lim["lon_min"], lim["lon_max"])).fill_null(False),
        )

    def extensao_minima(df: pl.DataFrame) -> tuple:
        km = float(df["comprimento_km"].sum()) if df.height else 0.0
        return km >= lim["km_minimo_rodovias"], f"{km:,.0f} km coletados"

    mun = [q.contagem(n, n), q.nao_nulo("cod_ibge"), q.padrao("cod_ibge", RE_COD_SC, "código IBGE de SC com 7 dígitos"),
           q.unico("cod_ibge")]
    return {
        "municipios": [q.colunas_obrigatorias(["cod_ibge", "nome", "regiao_intermediaria", "regiao_imediata"]),
                       *mun, q.unico("nome_normalizado"), q.nao_nulo("nome")],
        "malha_minima": [*mun, q.Regra("geom_vazia", "geometria preenchida",
                                       lambda df: pl.col("vertices") < 4)],
        "malha_analise": [*mun, q.Regra("geom_vazia", "geometria preenchida",
                                        lambda df: pl.col("vertices") < 4)],
        "malha_metadados": [*mun, dentro_sc("centroide_ibge_lat", "centroide_ibge_lon"),
                            q.intervalo("area_km2_ibge", 0.1, None)],
        "censo_2022": [*mun, q.nao_nulo("populacao"), q.intervalo("populacao", 1, None),
                       q.intervalo("area_km2_censo", 0.1, None)],
        "sedes": [q.contagem(n - 5, None), q.nao_nulo("cod_ibge"),
                  q.padrao("cod_ibge", RE_COD_SC, "código IBGE de SC com 7 dígitos"), q.unico("cod_ibge"),
                  q.nao_nulo("sede_lat"), dentro_sc("sede_lat", "sede_lon")],
        "rodovias": [q.colunas_obrigatorias(["osm_id", "classe", "refs", "geom_wkt"]), q.unico("osm_id"),
                     q.Regra("extensao_minima", "rede completa (não truncada)", extensao_minima, "bloqueia", True),
                     q.Regra("comprimento_positivo", "trecho com extensão", lambda df: pl.col("comprimento_km") <= 0)],
        "ferrovias": [q.unico("osm_id"),
                      q.Regra("comprimento_positivo", "trecho com extensão", lambda df: pl.col("comprimento_km") <= 0)],
        "transportes": [q.nao_nulo("categoria"), q.nao_nulo("lat"), dentro_sc("lat", "lon"),
                        q.Regra("osm_unico", "elemento sem repetição",
                                lambda df: pl.struct("osm_tipo", "osm_id").is_duplicated())],
        "pci_unidades": [q.contagem(1, None), q.nao_nulo("lat"), dentro_sc("lat", "lon"),
                         q.padrao("cod_ibge_declarado", RE_COD_SC, "código IBGE de SC com 7 dígitos"),
                         q.unico("slug")],
    }


# tabela silver -> de qual recurso do bronze vem e como ler
TABELAS: Dict[str, TabelaSilver] = {
    "municipios": TabelaSilver("ibge_municipios", lambda v, cfg: ler_municipios(v.ler_json())),
    "malha_minima": TabelaSilver("ibge_malha_minima", lambda v, cfg: ler_malha(v.ler_json())),
    "malha_analise": TabelaSilver("ibge_malha_analise", lambda v, cfg: ler_malha(v.ler_json())),
    "malha_metadados": TabelaSilver("ibge_malha_metadados", lambda v, cfg: ler_metadados_malha(v.ler_json())),
    "censo_2022": TabelaSilver("ibge_censo_2022", lambda v, cfg: ler_censo(v.ler_json(), str(cfg["recursos"]["ibge_censo_2022"]["periodo"]))),
    "sedes": TabelaSilver("osm_sedes", lambda v, cfg: ler_sedes(v.ler_json()).filter(pl.col("cod_ibge").str.starts_with("42"))),
    "rodovias": TabelaSilver("osm_rodovias", lambda v, cfg: ler_rodovias(v.ler_json())),
    "ferrovias": TabelaSilver("osm_ferrovias", lambda v, cfg: ler_ferrovias(v.ler_json())),
    "transportes": TabelaSilver("osm_transportes", lambda v, cfg: ler_transportes(v.ler_json())),
    "pci_unidades": TabelaSilver("pci_unidades", lambda v, cfg: ler_pci(v.ler_json())),
}


def caminho(tabela: str):
    return etapas.caminho_silver(FONTE, tabela)


def ler(tabela: str) -> pl.DataFrame:
    """Lê uma tabela silver já gravada (usado pelo gold e pelos notebooks)."""
    return etapas.ler_silver(FONTE, tabela)


def transformar(ex: Execucao, cfg: Dict[str, Any], versoes: Dict[str, bronze.VersaoBronze],
                forcar: bool = False) -> Dict[str, Dict[str, Any]]:
    """Gera cada tabela silver cujo bronze mudou (lógica comum em `pipeline.nucleo.etapas`)."""
    return etapas.transformar(ex, FONTE, cfg, versoes, TABELAS, regras(cfg), forcar=forcar)
