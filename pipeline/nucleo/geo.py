"""Funções geométricas comuns.

Coordenadas sempre em graus decimais, SIRGAS 2000 (EPSG:4674), que para
estas escalas coincide com o WGS 84 do OpenStreetMap. Pares em ordem
(longitude, latitude), como no GeoJSON, salvo quando o nome diz `lat, lon`.

Distâncias e comprimentos são geodésicos (haversine, esfera de raio médio
6.371 km): erro abaixo de 0,5 % em SC, suficiente para comparar municípios.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, Sequence, Tuple

import numpy as np
from shapely.geometry import LineString, MultiLineString, Point, shape
from shapely.geometry.base import BaseGeometry

RAIO_TERRA_KM = 6371.0088


def haversine_km(lat1: Any, lon1: Any, lat2: Any, lon2: Any) -> Any:
    """Distância em linha reta (km). Aceita escalares ou arrays numpy (broadcast)."""
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(v, dtype=float)) for v in (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    d = 2 * RAIO_TERRA_KM * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    return float(d) if np.ndim(d) == 0 else d


def comprimento_km(geom: BaseGeometry) -> float:
    """Comprimento geodésico de uma linha ou multilinha em lon/lat."""
    if geom.is_empty:
        return 0.0
    partes: Iterable[LineString]
    if isinstance(geom, LineString):
        partes = [geom]
    elif isinstance(geom, MultiLineString):
        partes = geom.geoms
    elif hasattr(geom, "geoms"):
        partes = [g for g in geom.geoms if isinstance(g, (LineString, MultiLineString))]
        return sum(comprimento_km(g) for g in partes)
    else:
        return 0.0
    total = 0.0
    for linha in partes:
        c = np.asarray(linha.coords)
        if len(c) < 2:
            continue
        total += float(np.sum(haversine_km(c[:-1, 1], c[:-1, 0], c[1:, 1], c[1:, 0])))
    return total


def area_km2(geom: BaseGeometry) -> float:
    """Área aproximada em km² por projeção equivalente local (cilíndrica de Lambert).

    Serve para conferência; a área oficial vem do IBGE.
    """
    if geom.is_empty:
        return 0.0
    lat0 = math.radians(geom.centroid.y)
    kx = RAIO_TERRA_KM * math.cos(lat0) * math.pi / 180.0
    ky = RAIO_TERRA_KM * math.pi / 180.0
    from shapely import affinity

    return float(affinity.scale(geom, xfact=kx, yfact=ky, origin=(0, 0)).area)


def geometria(feature_ou_geojson: Dict[str, Any]) -> BaseGeometry:
    g = feature_ou_geojson.get("geometry", feature_ou_geojson)
    geom = shape(g)
    return geom if geom.is_valid else geom.buffer(0)


def centroide(geom: BaseGeometry) -> Tuple[float, float]:
    """(lat, lon) do centroide geométrico. Pode cair fora de polígonos côncavos."""
    c = geom.centroid
    return c.y, c.x


def ponto_interno(geom: BaseGeometry) -> Tuple[float, float]:
    """(lat, lon) de um ponto garantidamente dentro do polígono."""
    p = geom.representative_point()
    return p.y, p.x


def distancia_ponto_poligono_km(lat: float, lon: float, geom: BaseGeometry) -> float:
    """0 se o ponto está dentro; senão a distância até a borda mais próxima (km)."""
    p = Point(lon, lat)
    if geom.covers(p):
        return 0.0
    from shapely.ops import nearest_points

    _, q = nearest_points(p, geom)
    return haversine_km(lat, lon, q.y, q.x)


def mais_proximo(lat: float, lon: float, lats: np.ndarray, lons: np.ndarray) -> Tuple[int, float]:
    """Índice e distância (km) do ponto mais próximo num conjunto de pontos."""
    d = haversine_km(lat, lon, lats, lons)
    i = int(np.argmin(d))
    return i, float(d[i])


def coords_latlon(geom: BaseGeometry, casas: int = 5) -> Sequence[Sequence[Sequence[float]]]:
    """Linhas como listas de [lat, lon] (formato que o painel usa para rodovias)."""
    linhas = [geom] if isinstance(geom, LineString) else list(getattr(geom, "geoms", []))
    return [[[round(y, casas), round(x, casas)] for x, y in ln.coords] for ln in linhas if not ln.is_empty]
