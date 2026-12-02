"""Cliente das APIs de serviço de dados do IBGE (Localidades v1, Malhas v4, SIDRA).

Evolução de `scripts/ibge_client.py`: a classe `IBGEClient` mantém a mesma
interface (os scripts antigos continuam funcionando) e passa a usar o
`ClienteHttp` do núcleo, com User-Agent identificado e nova tentativa. Os
métodos `bruto_*` devolvem a resposta crua, que a coleta grava no bronze.

Documentação: https://servicodados.ibge.gov.br/api/docs
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from pipeline.nucleo.http import ClienteHttp, Resposta

UF_SIGLA_TO_ID = {
    "RO": 11, "AC": 12, "AM": 13, "RR": 14, "PA": 15, "AP": 16, "TO": 17,
    "MA": 21, "PI": 22, "CE": 23, "RN": 24, "PB": 25, "PE": 26, "AL": 27, "SE": 28, "BA": 29,
    "MG": 31, "ES": 32, "RJ": 33, "SP": 35,
    "PR": 41, "SC": 42, "RS": 43,
    "MS": 50, "MT": 51, "GO": 52, "DF": 53,
}

FORMATO_GEOJSON = "application/vnd.geo+json"


def _json_lista(resp: Resposta) -> Optional[str]:
    """Recusa resposta 200 que não é uma lista JSON (página de erro, manutenção)."""
    try:
        dados = resp.json()
    except ValueError:
        return "não é JSON"
    if isinstance(dados, dict) and "statusCode" in dados:
        return f"erro da API: {dados.get('message')}"
    return None if isinstance(dados, list) and dados else "lista vazia"


def _geojson(resp: Resposta) -> Optional[str]:
    try:
        dados = resp.json()
    except ValueError:
        return "não é JSON"
    return None if dados.get("features") else "GeoJSON sem features"


def rewind_para_d3(geojson: Dict[str, Any]) -> Dict[str, Any]:
    """Inverte os anéis dos polígonos. O IBGE manda na ordem contrária da que o D3/Plotly esperam."""
    g = json.loads(json.dumps(geojson))
    for feat in g.get("features", []):
        geom = feat.get("geometry", {})
        coords = geom.get("coordinates", [])
        if geom.get("type") == "Polygon":
            geom["coordinates"] = [ring[::-1] for ring in coords]
        elif geom.get("type") == "MultiPolygon":
            geom["coordinates"] = [[ring[::-1] for ring in poly] for poly in coords]
    return g


def _com_id(geojson: Dict[str, Any]) -> Dict[str, Any]:
    # plotly casa o choropleth pelo feature['id']
    for f in geojson.get("features", []):
        cod = f.get("properties", {}).get("codarea")
        if cod:
            f["id"] = str(cod)
    return geojson


class IBGEClient:
    BASE_LOCALIDADES = "https://servicodados.ibge.gov.br/api/v1/localidades"
    BASE_MALHAS = "https://servicodados.ibge.gov.br/api/v4/malhas"
    BASE_SIDRA = "https://apisidra.ibge.gov.br/values"
    CACHE_DIR = Path.home() / ".cache" / "ibge_data"
    UF_SIGLA_TO_ID = UF_SIGLA_TO_ID

    def __init__(self, cache_dir: Optional[Union[str, Path]] = None, http: Optional[ClienteHttp] = None):
        self.cache_dir = Path(cache_dir) if cache_dir else self.CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.http = http or ClienteHttp()

    # --- utilidades ---------------------------------------------------------

    def _normalize_uf(self, uf: Union[int, str]) -> str:
        """'SP' -> '35'; se já for código, devolve como veio"""
        uf_str = str(uf).strip().upper()
        return str(UF_SIGLA_TO_ID.get(uf_str, uf_str))

    def _rewind_for_d3(self, geojson: Dict[str, Any]) -> Dict[str, Any]:
        return rewind_para_d3(geojson)

    def _com_cache(self, nome: str, use_cache: bool, buscar) -> Any:
        arquivo = self.cache_dir / nome
        if use_cache and arquivo.exists():
            with open(arquivo, "r", encoding="utf-8") as f:
                return json.load(f)
        dados = buscar().json()
        if use_cache:
            with open(arquivo, "w", encoding="utf-8") as f:
                json.dump(dados, f, ensure_ascii=False)
        return dados

    # --- respostas cruas (para o bronze) -----------------------------------

    def bruto_municipios(self, uf: Union[int, str], view: str = "nivelado") -> Resposta:
        return self.http.get(
            f"{self.BASE_LOCALIDADES}/estados/{self._normalize_uf(uf)}/municipios",
            params={"view": view, "orderBy": "nome"}, validar=_json_lista,
        )

    def bruto_malha_municipios(self, uf: Union[int, str], qualidade: str = "minima") -> Resposta:
        return self.http.get(
            f"{self.BASE_MALHAS}/estados/{self._normalize_uf(uf)}",
            params={"formato": FORMATO_GEOJSON, "intrarregiao": "municipio", "qualidade": qualidade},
            validar=_geojson,
        )

    def bruto_metadados_malha(self, uf: Union[int, str]) -> Resposta:
        """Centroide oficial, retângulo envolvente e área de cada município."""
        return self.http.get(
            f"{self.BASE_MALHAS}/estados/{self._normalize_uf(uf)}/metadados",
            params={"intrarregiao": "municipio"}, validar=_json_lista,
        )

    def bruto_sidra(
        self,
        tabela: int,
        variaveis: List[int],
        periodo: Union[int, str],
        uf: Union[int, str],
        classificacoes: Optional[Dict[Union[int, str], List[int]]] = None,
    ) -> Resposta:
        """Valores de uma tabela SIDRA para todos os municípios de uma UF."""
        v = ",".join(str(x) for x in variaveis)
        url = f"{self.BASE_SIDRA}/t/{tabela}/n6/in%20n3%20{self._normalize_uf(uf)}/v/{v}/p/{periodo}"
        if classificacoes:
            for cid, categorias in classificacoes.items():
                url += f"/c{cid}/{','.join(str(categoria) for categoria in categorias)}"
        return self.http.get(url, validar=_json_lista)

    def periodos_sidra(self, tabela: int) -> List[str]:
        """Lista os períodos disponíveis para uma tabela SIDRA."""
        url = f"https://servicodados.ibge.gov.br/api/v3/agregados/{tabela}/periodos"
        dados = self.http.get(url, validar=_json_lista).json()
        return sorted(str(periodo["id"]) for periodo in dados if "id" in periodo)

    # --- interface antiga (mantida para os scripts existentes) -------------

    def get_municipios(self, uf=None, view: str = "nivelado", use_cache: bool = True) -> List[Dict[str, Any]]:
        """uf aceita 'SP', 35 ou lista. view='nivelado' vem plano, bom pra DataFrame."""
        if uf:
            codigos = "|".join(self._normalize_uf(u) for u in uf) if isinstance(uf, list) else self._normalize_uf(uf)
            endpoint, nome = f"estados/{codigos}/municipios", f"municipios_uf_{codigos}_{view}.json"
        else:
            endpoint, nome = "municipios", f"municipios_todos_{view}.json"
        params = {"view": view, "orderBy": "nome"} if view else {"orderBy": "nome"}
        return self._com_cache(nome, use_cache, lambda: self.http.get(
            f"{self.BASE_LOCALIDADES}/{endpoint}", params=params, validar=_json_lista))

    def get_municipios_df(self, uf=None, engine: str = "polars") -> Any:
        data = self.get_municipios(uf=uf, view="nivelado")
        if engine.lower() == "polars":
            import polars as pl
            return pl.DataFrame(data)
        if engine.lower() == "pandas":
            import pandas as pd
            return pd.DataFrame(data)
        return data

    def get_estados(self, use_cache: bool = True) -> List[Dict[str, Any]]:
        return self._com_cache("estados.json", use_cache, lambda: self.http.get(
            f"{self.BASE_LOCALIDADES}/estados", params={"orderBy": "nome"}, validar=_json_lista))

    def get_estados_df(self, engine: str = "polars") -> Any:
        flat = [{
            "uf_id": d["id"], "uf_sigla": d["sigla"], "uf_nome": d["nome"],
            "regiao_id": d["regiao"]["id"], "regiao_sigla": d["regiao"]["sigla"], "regiao_nome": d["regiao"]["nome"],
        } for d in self.get_estados()]
        if engine.lower() == "polars":
            import polars as pl
            return pl.DataFrame(flat)
        if engine.lower() == "pandas":
            import pandas as pd
            return pd.DataFrame(flat)
        return flat

    def get_regioes(self, use_cache: bool = True) -> List[Dict[str, Any]]:
        return self._com_cache("regioes.json", use_cache, lambda: self.http.get(
            f"{self.BASE_LOCALIDADES}/regioes", params={"orderBy": "nome"}, validar=_json_lista))

    def _lista(self, endpoint: str, view: str) -> List[Dict[str, Any]]:
        params = {"view": view, "orderBy": "nome"} if view else {"orderBy": "nome"}
        return self.http.get(f"{self.BASE_LOCALIDADES}/{endpoint}", params=params, validar=_json_lista).json()

    def get_regioes_intermediarias(self, view: str = "nivelado", use_cache: bool = True) -> List[Dict[str, Any]]:
        return self._lista("regioes-intermediarias", view)

    def get_regioes_imediatas(self, view: str = "nivelado", use_cache: bool = True) -> List[Dict[str, Any]]:
        return self._lista("regioes-imediatas", view)

    def get_distritos(self, view: str = "nivelado", use_cache: bool = True) -> List[Dict[str, Any]]:
        return self._lista("distritos", view)

    def get_malha_paises_geojson(self, intrarregiao: str = "UF", qualidade: str = "minima",
                                 use_cache: bool = True) -> Dict[str, Any]:
        """Brasil dividido por intrarregiao: regiao, UF, regiao-intermediaria, regiao-imediata ou municipio."""
        dados = self._com_cache(f"malha_BR_{intrarregiao}_{qualidade}.geojson", use_cache, lambda: self.http.get(
            f"{self.BASE_MALHAS}/paises/BR",
            params={"formato": FORMATO_GEOJSON, "intrarregiao": intrarregiao, "qualidade": qualidade},
            validar=_geojson))
        return _com_id(rewind_para_d3(dados))

    def get_malha_estados_geojson(self, qualidade: str = "minima", use_cache: bool = True) -> Dict[str, Any]:
        return self.get_malha_paises_geojson(intrarregiao="UF", qualidade=qualidade, use_cache=use_cache)

    def get_malha_municipios_uf_geojson(self, uf: Union[int, str], intrarregiao: str = "municipio",
                                        qualidade: str = "minima", use_cache: bool = True) -> Dict[str, Any]:
        uf_id = self._normalize_uf(uf)
        dados = self._com_cache(f"malha_uf_{uf_id}_{intrarregiao}_{qualidade}.geojson", use_cache, lambda: self.http.get(
            f"{self.BASE_MALHAS}/estados/{uf_id}",
            params={"formato": FORMATO_GEOJSON, "intrarregiao": intrarregiao, "qualidade": qualidade},
            validar=_geojson))
        return _com_id(rewind_para_d3(dados))

    def get_malha_municipio_geojson(self, municipio_id: Union[int, str], qualidade: str = "intermediaria",
                                    use_cache: bool = True) -> Dict[str, Any]:
        """municipio_id = código de 7 dígitos"""
        return self._com_cache(f"malha_mun_{municipio_id}_{qualidade}.geojson", use_cache, lambda: self.http.get(
            f"{self.BASE_MALHAS}/municipios/{municipio_id}",
            params={"formato": FORMATO_GEOJSON, "qualidade": qualidade}, validar=_geojson))

    def get_malha_gdf(self, scope: str = "estados", uf=None, qualidade: str = "minima") -> Any:
        """scope: 'estados', 'regioes' ou 'municipios_uf' (esse precisa de uf). Requer geopandas."""
        import geopandas as gpd

        if scope == "estados":
            geojson = self.get_malha_estados_geojson(qualidade=qualidade)
        elif scope == "municipios_uf":
            if not uf:
                raise ValueError("Parâmetro 'uf' é obrigatório para scope='municipios_uf'")
            geojson = self.get_malha_municipios_uf_geojson(uf=uf, qualidade=qualidade)
        elif scope == "regioes":
            geojson = self.get_malha_paises_geojson(intrarregiao="regiao", qualidade=qualidade)
        else:
            raise ValueError(f"Scope '{scope}' não suportado.")
        return gpd.GeoDataFrame.from_features(geojson["features"], crs="EPSG:4674")  # SIRGAS 2000
