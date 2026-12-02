"""Gold da fonte geo: o modelo analítico no esquema `geo` da base DuckDB.

Tabelas (a descrição de cada coluna vai para o catálogo via COMMENT ON):

    geo.dim_municipios           dimensão única de municípios (chave cod_ibge)
    geo.municipios_nomes         nome normalizado -> cod_ibge, com apelidos (junção por nome)
    geo.municipios_vizinhos      pares de municípios que fazem divisa
    geo.malha_municipios         polígonos (análise e painel) em WKT
    geo.rodovias                 trechos de rodovia do OSM, classificados
    geo.rodovias_municipio       extensão de cada rodovia dentro de cada município
    geo.ferrovias                trechos ferroviários do OSM
    geo.transportes              aeródromos, rodoviárias, balsas e portos, com município
    geo.unidades_pci             unidades da PCI-SC com a conferência das coordenadas
    geo.indicadores_transporte   indicadores de malha viária e transportes por município
    geo.acessibilidade_pci       distância (linha reta e rodoviária) até a PCI mais próxima
    geo.recursos                 recursos coletados e sua periodicidade de atualização

Visões:
    geo.v_municipios             dimensão + indicadores + acessibilidade, uma linha por município
    geo.v_frescor                quando cada recurso foi coletado e quando vence
"""

from __future__ import annotations

import time
from typing import Any, Dict, List

import numpy as np
import polars as pl
import shapely
from shapely import STRtree

from pipeline.fontes.geo import FONTE, rede as rede_viaria, silver
from pipeline.nucleo import atualizacao, base
from pipeline.nucleo.config import DIR_CONFIG
from pipeline.nucleo.controle import Execucao, hash_combinado, ultima_carga
from pipeline.nucleo.bronze import sha256_texto
from pipeline.nucleo.geo import comprimento_km, distancia_ponto_poligono_km, haversine_km
from pipeline.nucleo.log import obter
from pipeline.nucleo.texto import normalizar_nome

log = obter("geo.gold")
ESQUEMA = "geo"

# =============================================================================
# Descrições (viram COMMENT ON e o dicionário de dados)
# =============================================================================

COL_MUN = {
    "cod_ibge": "Código IBGE do município, 7 dígitos (chave de junção de todas as fontes)",
    "nome": "Nome oficial (IBGE)",
    "nome_normalizado": "Nome em maiúsculas, sem acento nem pontuação, para junção por nome",
    "uf_sigla": "Sigla da UF",
    "cod_mesorregiao": "Código da mesorregião (divisão de 1989, ainda usada em bases antigas)",
    "mesorregiao": "Mesorregião geográfica",
    "cod_microrregiao": "Código da microrregião",
    "microrregiao": "Microrregião geográfica",
    "cod_regiao_intermediaria": "Código da região geográfica intermediária (IBGE 2017)",
    "regiao_intermediaria": "Região geográfica intermediária (IBGE 2017); usada na previsão por região",
    "cod_regiao_imediata": "Código da região geográfica imediata (IBGE 2017)",
    "regiao_imediata": "Região geográfica imediata (IBGE 2017)",
    "populacao_2022": "População residente, Censo 2022 (SIDRA 4714, variável 93)",
    "area_km2": "Área territorial oficial em km² (API de Malhas do IBGE)",
    "densidade_hab_km2": "Densidade demográfica, Censo 2022 (SIDRA 4714, variável 614)",
    "lat": "Latitude de referência do município: a sede (OSM admin_centre); sem sede, o ponto interno",
    "lon": "Longitude de referência do município (ver lat)",
    "origem_ponto": "De onde vem lat/lon: sede_osm ou ponto_interno",
    "sede_lat": "Latitude da sede municipal (nó admin_centre da relação do município no OSM)",
    "sede_lon": "Longitude da sede municipal",
    "sede_dentro_municipio": "A sede cai dentro do polígono do município (conferência)",
    "centroide_lat": "Latitude do centroide geométrico, calculado na malha de qualidade intermediária",
    "centroide_lon": "Longitude do centroide geométrico",
    "centroide_ibge_lat": "Latitude do centroide publicado pelo IBGE",
    "centroide_ibge_lon": "Longitude do centroide publicado pelo IBGE",
    "desvio_centroide_km": "Distância entre o centroide calculado e o publicado pelo IBGE (conferência)",
    "centroide_dentro_municipio": "O centroide cai dentro do polígono (falso em municípios côncavos)",
    "ponto_interno_lat": "Latitude de um ponto garantidamente dentro do polígono",
    "ponto_interno_lon": "Longitude do ponto interno",
    "bbox_lon_min": "Retângulo envolvente: longitude mínima",
    "bbox_lon_max": "Retângulo envolvente: longitude máxima",
    "bbox_lat_min": "Retângulo envolvente: latitude mínima",
    "bbox_lat_max": "Retângulo envolvente: latitude máxima",
    "perimetro_km": "Perímetro do polígono (km)",
    "n_vizinhos": "Quantidade de municípios de SC que fazem divisa",
    "osm_relacao_id": "ID da relação do município no OpenStreetMap",
    "wikidata": "Identificador Wikidata",
}

COL_ACESSO = {
    "cod_ibge": "Código IBGE do município",
    "origem_ponto": "Ponto de partida da medida: sede_osm ou ponto_interno",
    "lat": "Latitude do ponto de partida",
    "lon": "Longitude do ponto de partida",
    "pci_linha_reta_sigla": "Unidade da PCI mais próxima em linha reta, a partir da sede",
    "pci_linha_reta_municipio": "Município da unidade mais próxima em linha reta",
    "distancia_linha_reta_km": "Distância geodésica sede -> unidade mais próxima (km)",
    "pci_rodoviaria_sigla": "Unidade da PCI mais próxima pela malha rodoviária",
    "pci_rodoviaria_municipio": "Município da unidade mais próxima pela malha rodoviária",
    "distancia_rodoviaria_km": "Menor caminho pela malha rodoviária do OSM, incluindo os acessos (km)",
    "acesso_origem_km": "Trecho em linha reta entre a sede e o nó mais próximo da rede (km)",
    "acesso_destino_km": "Trecho em linha reta entre a rede e a unidade (km)",
    "sinuosidade": "distancia_rodoviaria_km / linha reta até a MESMA unidade (1 = estrada reta); nula abaixo de 2 km de reta",
    "mesma_unidade": "A unidade mais próxima é a mesma pelos dois critérios",
    "faixa_linha_reta": "Faixa de distância em linha reta",
    "faixa_rodoviaria": "Faixa de distância rodoviária",
    "alerta_acesso": "Acesso à rede acima do limite: a distância rodoviária pode estar subestimada",
    "centroide_lat": "Latitude do centroide (método antigo, mantido para o painel)",
    "centroide_lon": "Longitude do centroide (método antigo)",
    "distancia_centroide_linha_reta_km": "Distância em linha reta centroide -> unidade (método antigo do painel)",
    "pci_centroide_sigla": "Unidade mais próxima do centroide em linha reta (método antigo)",
    "distancia_rodoviaria_capital_km": "Distância rodoviária da sede até a sede de Florianópolis (km)",
}

COL_IND = {
    "cod_ibge": "Código IBGE do município",
    "km_rodovias": "Extensão total de rodovias (classes coletadas) dentro do município (km)",
    "km_federal": "Extensão de rodovias federais (BR) (km)",
    "km_estadual": "Extensão de rodovias estaduais (SC) (km)",
    "km_sem_designacao": "Extensão de vias principais sem designação BR/SC, em geral urbanas (km)",
    "km_pista_dupla": "Extensão de vias expressas (motorway) e troncais (trunk) (km)",
    "densidade_viaria_km_km2": "km de rodovia por km² de área",
    "km_por_mil_hab": "km de rodovia por mil habitantes (Censo 2022)",
    "n_rodovias": "Quantidade de rodovias distintas (BR/SC) que passam pelo município",
    "rodovias": "Lista das rodovias (BR/SC) que passam pelo município, ordenada",
    "tem_rodovia_federal": "Passa ao menos uma BR pelo município",
    "dist_sede_rodovia_federal_km": "Distância em linha reta da sede ao traçado de BR mais próximo (km)",
    "km_ferrovia_operacao": "Extensão de ferrovia em operação no município (km)",
    "km_ferrovia_total": "Extensão ferroviária total, incluindo desativada e abandonada (km)",
    "n_aerodromos": "Aeródromos no município (OSM)",
    "n_aeroportos_iata": "Aeroportos com código IATA (voos regulares ou regionais) no município",
    "n_rodoviarias": "Terminais rodoviários no município (OSM)",
    "n_terminais_balsa": "Terminais de balsa no município (OSM)",
    "n_portos": "Portos e áreas portuárias no município (OSM)",
    "aeroporto_iata_proximo": "Aeroporto com código IATA mais próximo da sede",
    "dist_aeroporto_iata_km": "Distância em linha reta da sede ao aeroporto IATA mais próximo (km)",
}


COL_FRESCOR = {
    "recurso": "Recurso coletado (ver config/fontes/geo.toml)",
    "descricao": "O que o recurso traz",
    "periodicidade": "Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades])",
    "ttl_horas": "Validade de uma coleta, em horas (0 = lido a cada execução)",
    "ultima_coleta": "Última vez que a fonte foi consultada",
    "ultima_mudanca": "Quando chegou o conteúdo vigente (última vez que ele mudou)",
    "referencia_fonte": "Data de referência informada pela fonte (OSM: timestamp_osm_base)",
    "idade_horas": "Horas desde a última coleta",
    "vence_em": "Quando a coleta vence e o recurso volta a ser consultado",
    "situacao": "em_dia, vencido, nunca_coletado ou a_cada_execucao",
    "hash_atual": "Início do SHA-256 da versão vigente no bronze",
}


# =============================================================================
# Construção das tabelas
# =============================================================================

def _faixa(cfg: Dict[str, Any], km: pl.Expr) -> pl.Expr:
    a = cfg["acessibilidade"]
    return (pl.when(km.is_null()).then(None)
            .when(km < a["faixa_proxima_km"]).then(pl.lit(a["faixa_proxima"]))
            .when(km <= a["faixa_intermediaria_km"]).then(pl.lit(a["faixa_intermediaria"]))
            .otherwise(pl.lit(a["faixa_distante"])))


def _poligonos(malha: pl.DataFrame):
    geoms = shapely.from_wkt(malha["geom_wkt"].to_numpy())
    return geoms, STRtree(geoms), malha["cod_ibge"].to_list()


def municipio_do_ponto(lat: np.ndarray, lon: np.ndarray, geoms, arvore: STRtree, codigos: List[str]) -> List[Any]:
    pontos = shapely.points(lon, lat)
    pares = arvore.query(pontos, predicate="within")
    saida: List[Any] = [None] * len(pontos)
    for i_ponto, i_poly in zip(*pares):
        saida[i_ponto] = codigos[i_poly]
    return saida


def construir_dim(cfg: Dict[str, Any], s: Dict[str, pl.DataFrame]) -> Dict[str, pl.DataFrame]:
    mun, meta, censo, sedes, malha = s["municipios"], s["malha_metadados"], s["censo_2022"], s["sedes"], s["malha_analise"]
    geoms, arvore, codigos = _poligonos(malha)
    cent = shapely.centroid(geoms)
    interno = shapely.point_on_surface(geoms)
    calc = pl.DataFrame({
        "cod_ibge": codigos,
        "centroide_lat": shapely.get_y(cent), "centroide_lon": shapely.get_x(cent),
        "ponto_interno_lat": shapely.get_y(interno), "ponto_interno_lon": shapely.get_x(interno),
        "centroide_dentro_municipio": shapely.within(cent, geoms),
        "perimetro_km": malha["perimetro_km"],
    })

    # vizinhança: polígonos que se tocam ou se sobrepõem na borda
    pares = arvore.query(geoms, predicate="intersects")
    viz = []
    for i, j in zip(*pares):
        if i < j:
            fronteira = shapely.intersection(geoms[i].boundary, geoms[j].boundary)
            km = comprimento_km(fronteira)
            if km > 0.05:   # descarta encostos de um ponto só
                viz.append((codigos[i], codigos[j], round(km, 3)))
    vizinhos = pl.DataFrame(viz, schema=["cod_ibge", "cod_ibge_vizinho", "fronteira_km"], orient="row")
    vizinhos = pl.concat([vizinhos, vizinhos.select(pl.col("cod_ibge_vizinho").alias("cod_ibge"),
                                                    pl.col("cod_ibge").alias("cod_ibge_vizinho"), "fronteira_km")])
    n_viz = vizinhos.group_by("cod_ibge").len("n_vizinhos")

    sedes_ok = sedes.select("cod_ibge", "sede_lat", "sede_lon", "osm_relacao_id", "wikidata")
    sede_dentro = municipio_do_ponto(sedes_ok["sede_lat"].to_numpy(), sedes_ok["sede_lon"].to_numpy(), geoms, arvore, codigos)
    sedes_ok = sedes_ok.with_columns(pl.Series("_mun_da_sede", sede_dentro, dtype=pl.Utf8))

    dim = (
        mun.drop([c for c in mun.columns if c.startswith("_")] + ["cod_uf"])
        .join(censo.select("cod_ibge", pl.col("populacao").alias("populacao_2022"), "densidade_hab_km2"),
              on="cod_ibge", how="left")
        .join(meta.select("cod_ibge", pl.col("area_km2_ibge").alias("area_km2"), "centroide_ibge_lat",
                          "centroide_ibge_lon", "bbox_lon_min", "bbox_lon_max", "bbox_lat_min", "bbox_lat_max"),
              on="cod_ibge", how="left")
        .join(calc, on="cod_ibge", how="left")
        .join(sedes_ok, on="cod_ibge", how="left")
        .join(n_viz, on="cod_ibge", how="left")
        .with_columns(
            (pl.col("_mun_da_sede") == pl.col("cod_ibge")).fill_null(False).alias("sede_dentro_municipio"),
            pl.col("n_vizinhos").fill_null(0).cast(pl.Int32),
        )
        .with_columns(
            pl.when(pl.col("sede_lat").is_not_null() & pl.col("sede_dentro_municipio"))
            .then(pl.lit("sede_osm")).otherwise(pl.lit("ponto_interno")).alias("origem_ponto"),
        )
        .with_columns(
            pl.when(pl.col("origem_ponto") == "sede_osm").then("sede_lat").otherwise("ponto_interno_lat").alias("lat"),
            pl.when(pl.col("origem_ponto") == "sede_osm").then("sede_lon").otherwise("ponto_interno_lon").alias("lon"),
        )
    )
    dim = dim.with_columns(
        pl.Series("desvio_centroide_km", haversine_km(dim["centroide_lat"].to_numpy(), dim["centroide_lon"].to_numpy(),
                                                       dim["centroide_ibge_lat"].to_numpy(),
                                                       dim["centroide_ibge_lon"].to_numpy())).round(3),
    ).drop("_mun_da_sede").sort("cod_ibge")
    dim = dim.select([c for c in COL_MUN if c in dim.columns])

    # nomes para junção: oficial + apelidos conferidos
    nomes = [{"nome_normalizado": r["nome_normalizado"], "cod_ibge": r["cod_ibge"], "nome_original": r["nome"],
              "origem": "oficial_ibge"} for r in dim.select("nome_normalizado", "cod_ibge", "nome").to_dicts()]
    for cod, apelidos in (cfg["municipios"].get("apelidos") or {}).items():
        for a in apelidos:
            nomes.append({"nome_normalizado": normalizar_nome(a), "cod_ibge": str(cod), "nome_original": a,
                          "origem": "apelido"})
    nomes_df = pl.DataFrame(nomes).unique("nome_normalizado", keep="first").sort("nome_normalizado")

    malha_out = (malha.select("cod_ibge", pl.col("geom_wkt").alias("geom_wkt"), "vertices", "area_calculada_km2")
                 .join(s["malha_minima"].select("cod_ibge", pl.col("geom_wkt").alias("geom_wkt_painel")), on="cod_ibge"))
    return {"dim_municipios": dim, "municipios_nomes": nomes_df, "municipios_vizinhos": vizinhos.sort("cod_ibge", "cod_ibge_vizinho"),
            "malha_municipios": malha_out.sort("cod_ibge")}


def _por_municipio(linhas: pl.DataFrame, geoms_poly, arvore: STRtree, codigos: List[str]) -> pl.DataFrame:
    """Corta cada linha pelos polígonos e mede a extensão dentro de cada município."""
    geoms = shapely.from_wkt(linhas["geom_wkt"].to_numpy())
    i_lin, i_pol = arvore.query(geoms, predicate="intersects")
    partes = shapely.intersection(geoms[i_lin], geoms_poly[i_pol])
    km = np.array([comprimento_km(p) for p in partes])
    return pl.DataFrame({"_linha": i_lin, "cod_ibge": [codigos[j] for j in i_pol], "km": km}).filter(pl.col("km") > 0)


def construir_transportes(cfg: Dict[str, Any], s: Dict[str, pl.DataFrame], dim: pl.DataFrame) -> Dict[str, pl.DataFrame]:
    geoms_poly, arvore, codigos = _poligonos(s["malha_analise"])
    rod = s["rodovias"].drop([c for c in s["rodovias"].columns if c.startswith("_")])
    fer = s["ferrovias"].drop([c for c in s["ferrovias"].columns if c.startswith("_")])

    rm = _por_municipio(rod, geoms_poly, arvore, codigos)
    rm = rm.join(rod.with_row_index("_linha").select(pl.col("_linha").cast(pl.Int64), "ref_principal", "refs",
                                                     "classe_base", "jurisdicao"),
                 on=pl.col("_linha").cast(pl.Int64), how="left")
    rodovias_municipio = (rm.group_by("cod_ibge", "ref_principal", "jurisdicao", "classe_base")
                          .agg(pl.col("km").sum().round(3).alias("extensao_km"), pl.len().alias("trechos"))
                          .sort("cod_ibge", "extensao_km", descending=[False, True]))

    fm = _por_municipio(fer, geoms_poly, arvore, codigos)
    fm = fm.join(fer.with_row_index("_linha").select(pl.col("_linha").cast(pl.Int64), "situacao"),
                 on=pl.col("_linha").cast(pl.Int64), how="left")

    tr = s["transportes"].drop([c for c in s["transportes"].columns if c.startswith("_")])
    tr = tr.with_columns(pl.Series("cod_ibge", municipio_do_ponto(tr["lat"].to_numpy(), tr["lon"].to_numpy(),
                                                                  geoms_poly, arvore, codigos), dtype=pl.Utf8))

    # indicadores por município
    km_jur = rm.group_by("cod_ibge").agg(
        pl.col("km").sum().alias("km_rodovias"),
        pl.col("km").filter(pl.col("jurisdicao") == "federal").sum().alias("km_federal"),
        pl.col("km").filter(pl.col("jurisdicao") == "estadual").sum().alias("km_estadual"),
        pl.col("km").filter(pl.col("jurisdicao") == "sem_designacao").sum().alias("km_sem_designacao"),
        pl.col("km").filter(pl.col("classe_base").is_in(["motorway", "trunk"])).sum().alias("km_pista_dupla"),
    )
    nomes_rod = (rm.explode("refs").filter(pl.col("refs").str.contains(r"^(BR|SC)-"))
                 .group_by("cod_ibge").agg(pl.col("refs").unique().sort().alias("rodovias")))
    km_fer = fm.group_by("cod_ibge").agg(
        pl.col("km").filter(pl.col("situacao") == "em_operacao").sum().alias("km_ferrovia_operacao"),
        pl.col("km").sum().alias("km_ferrovia_total"),
    )
    cont = tr.filter(pl.col("cod_ibge").is_not_null()).group_by("cod_ibge").agg(
        (pl.col("categoria") == "aerodromo").sum().alias("n_aerodromos"),
        ((pl.col("categoria") == "aerodromo") & pl.col("iata").is_not_null()).sum().alias("n_aeroportos_iata"),
        (pl.col("categoria") == "rodoviaria").sum().alias("n_rodoviarias"),
        (pl.col("categoria") == "terminal_balsa").sum().alias("n_terminais_balsa"),
        (pl.col("categoria") == "porto").sum().alias("n_portos"),
    )

    # distância da sede à BR mais próxima e ao aeroporto IATA mais próximo
    br = shapely.from_wkt(rod.filter(pl.col("jurisdicao") == "federal")["geom_wkt"].to_numpy())
    arv_br = STRtree(br)
    pts = shapely.points(dim["lon"].to_numpy(), dim["lat"].to_numpy())
    idx_br = arv_br.nearest(pts)
    dist_br = []
    for p, k in zip(pts, idx_br):
        q = shapely.shortest_line(p, br[k])
        (x1, y1), (x2, y2) = q.coords
        dist_br.append(haversine_km(y1, x1, y2, x2))
    aer = tr.filter((pl.col("categoria") == "aerodromo") & pl.col("iata").is_not_null())
    d_aer = haversine_km(dim["lat"].to_numpy()[:, None], dim["lon"].to_numpy()[:, None],
                         aer["lat"].to_numpy()[None, :], aer["lon"].to_numpy()[None, :])
    i_aer = d_aer.argmin(axis=1)

    ind = (dim.select("cod_ibge", "area_km2", "populacao_2022")
           .join(km_jur, on="cod_ibge", how="left").join(nomes_rod, on="cod_ibge", how="left")
           .join(km_fer, on="cod_ibge", how="left").join(cont, on="cod_ibge", how="left")
           .with_columns(
               pl.Series("dist_sede_rodovia_federal_km", np.round(dist_br, 3)),
               pl.Series("aeroporto_iata_proximo", aer["iata"].to_numpy()[i_aer]),
               pl.Series("dist_aeroporto_iata_km", np.round(d_aer[np.arange(len(i_aer)), i_aer], 3)),
           ))
    zeros = ["km_rodovias", "km_federal", "km_estadual", "km_sem_designacao", "km_pista_dupla",
             "km_ferrovia_operacao", "km_ferrovia_total", "n_aerodromos", "n_aeroportos_iata",
             "n_rodoviarias", "n_terminais_balsa", "n_portos"]
    ind = ind.with_columns([pl.col(c).fill_null(0) for c in zeros]).with_columns(
        [pl.col(c).round(3) for c in zeros if c.startswith("km")]
    ).with_columns(
        (pl.col("km_rodovias") / pl.col("area_km2")).round(4).alias("densidade_viaria_km_km2"),
        (pl.col("km_rodovias") / (pl.col("populacao_2022") / 1000)).round(4).alias("km_por_mil_hab"),
        pl.col("rodovias").fill_null([]).list.len().cast(pl.Int32).alias("n_rodovias"),
        (pl.col("km_federal") > 0).alias("tem_rodovia_federal"),
        pl.col("rodovias").fill_null([]).list.join(", ").alias("rodovias"),
    )
    ind = ind.select([c for c in COL_IND if c in ind.columns]).sort("cod_ibge")

    return {"rodovias": rod, "rodovias_municipio": rodovias_municipio, "ferrovias": fer,
            "transportes": tr, "indicadores_transporte": ind}


def construir_acessibilidade(cfg: Dict[str, Any], s: Dict[str, pl.DataFrame], dim: pl.DataFrame,
                             rede: rede_viaria.Rede) -> Dict[str, pl.DataFrame]:
    a = cfg["acessibilidade"]
    geoms_poly, arvore, codigos = _poligonos(s["malha_analise"])
    pci = s["pci_unidades"].drop([c for c in s["pci_unidades"].columns if c.startswith("_")])
    plat, plon = pci["lat"].to_numpy(), pci["lon"].to_numpy()

    # --- conferência das coordenadas das unidades -------------------------------
    localizado = municipio_do_ponto(plat, plon, geoms_poly, arvore, codigos)
    geom_por_cod = dict(zip(codigos, geoms_poly))
    sede = dim.select("cod_ibge", "lat", "lon")
    sede_d = {r["cod_ibge"]: (r["lat"], r["lon"]) for r in sede.to_dicts()}
    borda, ate_sede = [], []
    for la, lo, cod in zip(plat, plon, pci["cod_ibge_declarado"].to_list()):
        g = geom_por_cod.get(cod)
        if g is None:
            borda.append(None)
            ate_sede.append(None)
            continue
        borda.append(round(distancia_ponto_poligono_km(la, lo, g), 3))
        sl, so = sede_d[cod]
        ate_sede.append(round(haversine_km(la, lo, sl, so), 3))
    nos, acesso = rede.encaixar(plat, plon)
    unidades = pci.with_columns(
        pl.Series("cod_ibge_localizado", localizado, dtype=pl.Utf8),
        pl.Series("distancia_borda_km", borda, dtype=pl.Float64),
        pl.Series("distancia_sede_km", ate_sede, dtype=pl.Float64),
        pl.Series("acesso_rede_km", np.round(acesso, 3)),
    ).with_columns(
        pl.when(pl.col("cod_ibge_localizado").is_null()).then(pl.lit("fora_de_sc"))
        .when(pl.col("cod_ibge_localizado") == pl.col("cod_ibge_declarado")).then(pl.lit("ok"))
        .when(pl.col("distancia_borda_km") <= a["folga_unidade_km"]).then(pl.lit("na_divisa"))
        .otherwise(pl.lit("municipio_divergente")).alias("conferencia_coordenada")
    )

    # --- distâncias ----------------------------------------------------------
    lat, lon = dim["lat"].to_numpy(), dim["lon"].to_numpy()
    d_reta = haversine_km(lat[:, None], lon[:, None], plat[None, :], plon[None, :])
    i_reta = d_reta.argmin(axis=1)
    r = rede_viaria.distancias_ao_mais_proximo(rede, plat, plon, lat, lon)
    i_rod = r["indice_destino"]
    reta_mesma = d_reta[np.arange(len(lat)), np.maximum(i_rod, 0)]

    clat, clon = dim["centroide_lat"].to_numpy(), dim["centroide_lon"].to_numpy()
    d_cent = haversine_km(clat[:, None], clon[:, None], plat[None, :], plon[None, :])
    i_cent = d_cent.argmin(axis=1)

    floripa = dim.filter(pl.col("cod_ibge") == "4205407").row(0, named=True)
    d_cap = rede_viaria.distancias_de_um_ponto(rede, floripa["lat"], floripa["lon"], lat, lon)

    sig, mun_pci = pci["sigla"].to_numpy(), pci["municipio_declarado"].to_numpy()
    ac = pl.DataFrame({
        "cod_ibge": dim["cod_ibge"], "origem_ponto": dim["origem_ponto"], "lat": lat, "lon": lon,
        "pci_linha_reta_sigla": sig[i_reta], "pci_linha_reta_municipio": mun_pci[i_reta],
        "distancia_linha_reta_km": np.round(d_reta[np.arange(len(lat)), i_reta], 3),
        "pci_rodoviaria_sigla": np.where(i_rod >= 0, sig[np.maximum(i_rod, 0)], None),
        "pci_rodoviaria_municipio": np.where(i_rod >= 0, mun_pci[np.maximum(i_rod, 0)], None),
        "distancia_rodoviaria_km": np.round(r["distancia_km"], 3),
        "acesso_origem_km": np.round(r["acesso_origem_km"], 3),
        "acesso_destino_km": np.round(r["acesso_destino_km"], 3),
        "sinuosidade": np.where(reta_mesma >= a["sinuosidade_reta_minima_km"],
                                np.round(r["distancia_km"] / np.maximum(reta_mesma, 1e-6), 3), np.nan),
        "mesma_unidade": i_rod == i_reta,
        "centroide_lat": clat, "centroide_lon": clon,
        "distancia_centroide_linha_reta_km": np.round(d_cent[np.arange(len(lat)), i_cent], 3),
        "pci_centroide_sigla": sig[i_cent],
        "distancia_rodoviaria_capital_km": np.round(d_cap, 3),
    }).with_columns(
        pl.col("sinuosidade").fill_nan(None),
        _faixa(cfg, pl.col("distancia_linha_reta_km")).alias("faixa_linha_reta"),
        _faixa(cfg, pl.col("distancia_rodoviaria_km")).alias("faixa_rodoviaria"),
        (pl.col("acesso_origem_km") > a["alerta_acesso_km"]).alias("alerta_acesso"),
    )
    ac = ac.select([c for c in COL_ACESSO if c in ac.columns])
    return {"unidades_pci": unidades, "acessibilidade_pci": ac}


# =============================================================================
# Gravação
# =============================================================================

DESCRICOES = {
    "dim_municipios": ("Dimensão única de municípios de SC: hierarquia regional, população, área e pontos de referência", "cod_ibge", COL_MUN),
    "municipios_nomes": ("Nome normalizado -> código IBGE, com os apelidos conferidos; use para ligar fontes que só trazem o nome", "nome_normalizado",
                         {"nome_normalizado": "Nome normalizado (ver pipeline.nucleo.texto.normalizar_nome)", "cod_ibge": "Código IBGE",
                          "nome_original": "Grafia como aparece na fonte", "origem": "oficial_ibge ou apelido"}),
    "municipios_vizinhos": ("Pares de municípios de SC que fazem divisa (nos dois sentidos)", None,
                            {"cod_ibge": "Município", "cod_ibge_vizinho": "Município vizinho", "fronteira_km": "Extensão da divisa (km)"}),
    "malha_municipios": ("Polígonos dos municípios em WKT (SIRGAS 2000): qualidade intermediária para análise, mínima para o painel", "cod_ibge",
                         {"cod_ibge": "Código IBGE", "geom_wkt": "Polígono, qualidade intermediária", "vertices": "Vértices do polígono",
                          "area_calculada_km2": "Área calculada do polígono (conferência; a oficial está em dim_municipios)",
                          "geom_wkt_painel": "Polígono, qualidade mínima (mapa do painel)"}),
    "rodovias": ("Trechos de rodovia do OpenStreetMap (motorway a secondary), com designação e jurisdição", "osm_id",
                 {"osm_id": "ID do way no OSM", "classe": "Classe OSM (highway)", "classe_base": "Classe sem o sufixo _link",
                  "hierarquia": "1 motorway, 2 trunk, 3 primary, 4 secondary", "ligacao": "Alça ou acesso (_link)",
                  "refs": "Designações do trecho (ex.: BR-101, SC-401)", "ref_principal": "Primeira designação",
                  "jurisdicao": "federal (BR), estadual (SC), outra ou sem_designacao", "nome": "Nome da via",
                  "pavimento": "Superfície (tag surface)", "pavimentada": "Superfície pavimentada", "faixas": "Faixas",
                  "velocidade_max_kmh": "Velocidade máxima sinalizada", "sentido_unico": "Mão única",
                  "operador": "Concessionária ou órgão", "pontos": "Vértices", "comprimento_km": "Extensão geodésica (km)",
                  "geom_wkt": "Traçado em WKT"}),
    "rodovias_municipio": ("Extensão de cada rodovia dentro de cada município", None,
                           {"cod_ibge": "Município", "ref_principal": "Designação", "jurisdicao": "Jurisdição",
                            "classe_base": "Classe OSM", "extensao_km": "Extensão dentro do município (km)", "trechos": "Trechos OSM"}),
    "ferrovias": ("Trechos ferroviários do OpenStreetMap", "osm_id",
                  {"osm_id": "ID do way no OSM", "situacao": "em_operacao, desativada, abandonada ou preservada",
                   "uso": "main, industrial, tourism, freight", "servico": "Ramal, pátio etc.", "nome": "Nome",
                   "operador": "Operadora", "bitola_mm": "Bitola (mm)", "comprimento_km": "Extensão (km)", "geom_wkt": "Traçado em WKT"}),
    "transportes": ("Aeródromos, rodoviárias, terminais de balsa e portos do OpenStreetMap, com o município", None,
                    {"osm_tipo": "node, way ou relation", "osm_id": "ID no OSM", "categoria": "aerodromo, rodoviaria, terminal_balsa ou porto",
                     "nome": "Nome", "iata": "Código IATA", "icao": "Código ICAO", "tipo_aerodromo": "public, private, military...",
                     "operador": "Operador", "lat": "Latitude", "lon": "Longitude", "cod_ibge": "Município onde está"}),
    "unidades_pci": ("Unidades da Polícia Científica (levantamento da outra dupla) com a conferência das coordenadas", "slug",
                     {"sigla": "Sigla da unidade", "slug": "Identificador no portal", "nome": "Nome", "tipo": "Superintendência ou Núcleo",
                      "municipio_declarado": "Município informado no levantamento", "cod_ibge_declarado": "Código IBGE informado",
                      "lat": "Latitude", "lon": "Longitude", "rodovia_principal": "Rodovia de acesso informada", "url_oficial": "Página da unidade",
                      "cod_ibge_localizado": "Município onde a coordenada realmente cai",
                      "distancia_borda_km": "Distância até o polígono do município declarado (0 = dentro)",
                      "distancia_sede_km": "Distância até a sede do município declarado",
                      "acesso_rede_km": "Distância até o nó mais próximo da malha rodoviária",
                      "conferencia_coordenada": "ok, na_divisa, municipio_divergente ou fora_de_sc"}),
    "indicadores_transporte": ("Indicadores de malha viária e transportes por município", "cod_ibge", COL_IND),
    "acessibilidade_pci": ("Distância da sede de cada município até a unidade da PCI mais próxima, em linha reta e pela malha rodoviária", "cod_ibge", COL_ACESSO),
}


def _recursos(cfg: Dict[str, Any]) -> pl.DataFrame:
    return pl.DataFrame(atualizacao.tabela_recursos(cfg))


SQL_V_MUNICIPIOS = """
SELECT d.*, i.* EXCLUDE (cod_ibge), a.* EXCLUDE (cod_ibge, origem_ponto, lat, lon, centroide_lat, centroide_lon)
FROM geo.dim_municipios d
LEFT JOIN geo.indicadores_transporte i USING (cod_ibge)
LEFT JOIN geo.acessibilidade_pci a USING (cod_ibge)
"""

SQL_V_FRESCOR = """
WITH bronze AS (
    SELECT recurso,
           max(verificado_em) AS ultima_coleta,
           arg_max(versao_em, fim) AS ultima_mudanca,
           arg_max(hash_conteudo, fim) AS hash_atual,
           arg_max(referencia_fonte, fim) FILTER (referencia_fonte IS NOT NULL) AS referencia_fonte
    FROM meta.cargas
    WHERE fonte = 'geo' AND camada = 'bronze' AND verificado_em IS NOT NULL
    GROUP BY recurso
)
SELECT r.recurso, r.descricao, r.periodicidade, r.ttl_horas, b.ultima_coleta, b.ultima_mudanca, b.referencia_fonte,
       round(date_diff('second', b.ultima_coleta, now()) / 3600.0, 2) AS idade_horas,
       b.ultima_coleta + to_seconds(CAST(r.ttl_horas * 3600 AS BIGINT)) AS vence_em,
       CASE WHEN r.ttl_horas = 0 THEN 'a_cada_execucao'
            WHEN b.ultima_coleta IS NULL THEN 'nunca_coletado'
            WHEN date_diff('second', b.ultima_coleta, now()) / 3600.0 > r.ttl_horas THEN 'vencido'
            ELSE 'em_dia' END AS situacao,
       left(b.hash_atual, 12) AS hash_atual
FROM geo.recursos r
LEFT JOIN bronze b USING (recurso)
ORDER BY r.recurso
"""


def construir(ex: Execucao, cfg: Dict[str, Any], hashes_silver: Dict[str, str], forcar: bool = False) -> Dict[str, Any]:
    """Refaz o gold se alguma tabela silver ou a configuração mudou."""
    t0 = time.time()
    cfg_hash = sha256_texto(DIR_CONFIG / "fontes" / "geo.toml")
    entrada = hash_combinado({**hashes_silver, "_config": cfg_hash, "_codigo": _hash_codigo()})
    anterior = ultima_carga(FONTE, "gold", "gold", ("ok", "sem_mudanca"))
    with base.conexao(FONTE) as con:
        existe = con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='geo' "
                             "AND table_name='dim_municipios'").fetchone()[0]
    if not forcar and anterior and anterior["hash_entrada"] == entrada and existe:
        ex.registrar_carga("gold", "gold", "sem_mudanca", hash_entrada=entrada, inicio=t0)
        log.info("gold: entradas iguais à última carga, nada a refazer")
        return {"status": "sem_mudanca", "hash_entrada": entrada}

    s = {t: silver.ler(t) for t in silver.TABELAS}
    tabelas = construir_dim(cfg, s)
    dim = tabelas["dim_municipios"]
    tabelas.update(construir_transportes(cfg, s, dim))
    rede = rede_viaria.construir(tabelas["rodovias"])
    log.info("rede viária: %s", rede.resumo())
    tabelas.update(construir_acessibilidade(cfg, s, dim, rede))

    contagens = {}
    with base.conexao(FONTE) as con:
        for nome, df in tabelas.items():
            descricao, chave, colunas = DESCRICOES[nome]
            contagens[nome] = base.gravar_tabela(con, ESQUEMA, nome, df.to_arrow(), fonte=FONTE, descricao=descricao,
                                                 colunas=colunas, chave=chave, id_execucao=ex.id_execucao)
        base.gravar_tabela(con, ESQUEMA, "recursos", _recursos(cfg).to_arrow(), fonte=FONTE,
                           descricao="Recursos coletados pela fonte geo e periodicidade de atualização", chave="recurso",
                           colunas={"recurso": "Nome do recurso", "descricao": "O que é",
                                    "periodicidade": "Nome da periodicidade (ou personalizada, se veio de ttl_horas)",
                                    "ttl_horas": "Validade da coleta (h); 0 = a cada execução"},
                           id_execucao=ex.id_execucao)
        base.criar_visao(con, ESQUEMA, "v_municipios", SQL_V_MUNICIPIOS, fonte=FONTE, id_execucao=ex.id_execucao,
                         colunas={**COL_ACESSO, **COL_IND, **COL_MUN},
                         descricao="Uma linha por município: dimensão, indicadores de transporte e acessibilidade à PCI")
        base.criar_visao(con, ESQUEMA, "v_frescor", SQL_V_FRESCOR, fonte=FONTE, id_execucao=ex.id_execucao,
                         colunas=COL_FRESCOR,
                         descricao="Frescor de cada recurso: última coleta, última mudança, vencimento pela periodicidade")
    for nome, n in contagens.items():
        log.info("gold geo.%-24s %7d linhas", nome, n)
    ex.registrar_carga("gold", "gold", "ok", linhas=sum(contagens.values()), hash_entrada=entrada, inicio=t0,
                       mensagem=", ".join(f"{k}={v}" for k, v in contagens.items()))
    return {"status": "ok", "hash_entrada": entrada, "contagens": contagens, "rede": rede.resumo(), "tabelas": tabelas}


def _hash_codigo() -> str:
    """Mudou o código do gold ou da rede, refaz mesmo com as mesmas entradas."""
    from pathlib import Path

    pasta = Path(__file__).parent
    return hash_combinado({p.name: sha256_texto(p) for p in sorted(pasta.glob("*.py"))
                           if p.name in ("gold.py", "rede.py")})
