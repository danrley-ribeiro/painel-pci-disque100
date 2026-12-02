"""Consultas do painel à base comum (`data/database/grupo3.duckdb`), em modo leitura e com cache.

O painel não ajusta modelos: lê a base para os números descritivos (2021 em diante, quando o Disque 100 traz o
identificador da denúncia) e as saídas dos modelos em `data/processed` (ver `data_loader.py`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

import pandas as pd
import streamlit as st

from streamlit_app.config import PRIMEIRO_ANO_COM_IDENTIFICADOR

BANCO = Path(__file__).resolve().parent.parent / "data" / "database" / "grupo3.duckdb"

# Filtro SQL de cada público sobre `disque100.fato_denuncias` / `registros_sc`.
FILTRO_PUBLICO: Dict[str, str] = {
    "total": "(is_crianca = 1 OR is_idoso = 1)",
    "criancas": "is_crianca = 1",
    "idosos": "is_idoso = 1",
}


def _onde(publico: str, regiao: Optional[str] = None, cod_ibge: Optional[str] = None, prefixo: str = "") -> str:
    """Condição SQL do recorte: público, e opcionalmente região intermediária ou município."""
    partes = [FILTRO_PUBLICO[publico].replace("is_", prefixo + "is_")]
    if cod_ibge:
        if not str(cod_ibge).isdigit():
            raise ValueError(f"Código IBGE inválido: {cod_ibge}")
        partes.append(f"{prefixo}cod_ibge = '{cod_ibge}'")
    elif regiao:
        partes.append(f"{prefixo}regiao_intermediaria = '{regiao.replace(chr(39), chr(39) * 2)}'")
    return " AND ".join(partes)


def _versao() -> float:
    """Muda o cache quando a base é remontada."""
    return BANCO.stat().st_mtime if BANCO.exists() else 0.0


@st.cache_data(ttl=3600, show_spinner=False)
def _sql(consulta: str, versao: float) -> pd.DataFrame:
    import duckdb

    with duckdb.connect(str(BANCO), read_only=True) as con:
        return con.execute(consulta).fetchdf()


def sql(consulta: str) -> pd.DataFrame:
    if not BANCO.exists():
        raise FileNotFoundError(f"Base comum não encontrada: {BANCO}")
    return _sql(consulta, _versao())


def anual(publico: str, regiao: Optional[str] = None, cod_ibge: Optional[str] = None) -> pd.DataFrame:
    """Por ano: denúncias do público (todas), as periciais (recorte da #46) e os semestres cobertos."""
    f = _onde(publico, regiao, cod_ibge)
    return sql(f"""
        WITH anos AS (
            SELECT ano, count(DISTINCT semestre) AS semestres FROM disque100.registros_sc
            WHERE ano >= {PRIMEIRO_ANO_COM_IDENTIFICADOR} GROUP BY 1),
        todas AS (
            SELECT ano, count(DISTINCT id_denuncia) AS denuncias FROM disque100.registros_sc
            WHERE grain_denuncia_confiavel = 1 AND ano >= {PRIMEIRO_ANO_COM_IDENTIFICADOR} AND {f} GROUP BY 1),
        pericial AS (
            SELECT ano, count(DISTINCT id_denuncia) AS periciais,
                   count(DISTINCT id_denuncia) FILTER (categoria_penal = 'CRIMES_SEXUAIS') AS sexuais
            FROM disque100.fato_denuncias WHERE ano >= {PRIMEIRO_ANO_COM_IDENTIFICADOR} AND {f} GROUP BY 1)
        SELECT a.ano, a.semestres, greatest(coalesce(t.denuncias, 0), coalesce(p.periciais, 0)) AS denuncias,
               coalesce(p.periciais, 0) AS periciais, coalesce(p.sexuais, 0) AS sexuais
        FROM anos a LEFT JOIN todas t USING (ano) LEFT JOIN pericial p USING (ano) ORDER BY 1""")


def dive_anual(regiao: Optional[str] = None, cod_ibge: Optional[str] = None) -> pd.DataFrame:
    """Notificações de violência da saúde (DIVE/SC) por ano e grupo etário, para comparar com o Disque 100."""
    filtro = ""
    if cod_ibge and str(cod_ibge).isdigit():
        filtro = f"AND n.cod_ibge = '{cod_ibge}'"
    elif regiao:
        filtro = f"AND m.regiao_intermediaria = '{regiao.replace(chr(39), chr(39) * 2)}'"
    return sql(f"""SELECT n.ano, n.grupo_etario, sum(n.casos) AS notificacoes FROM tabnet_dive.notificacoes n
                   JOIN geo.dim_municipios m USING (cod_ibge)
                   WHERE n.tipo_violencia = 'total' AND n.grupo_etario IN ('crianca', 'adolescente', 'idoso') {filtro}
                   GROUP BY 1, 2 ORDER BY 1, 2""")


def municipios(regiao: Optional[str] = None) -> pd.DataFrame:
    """Municípios de SC (ou de uma região intermediária), por nome, com a região de cada um."""
    filtro = f"WHERE regiao_intermediaria = '{regiao.replace(chr(39), chr(39) * 2)}'" if regiao else ""
    return sql(f"SELECT cod_ibge, nome, regiao_intermediaria FROM geo.dim_municipios {filtro} ORDER BY nome")


def perfil(publico: str, campo: str, limite: int = 8, regiao: Optional[str] = None,
           cod_ibge: Optional[str] = None) -> pd.DataFrame:
    """Denúncias periciais por valor de um campo do registro (relação, local, violação)."""
    f = _onde(publico, regiao, cod_ibge)
    return sql(f"""
        SELECT r.{campo} AS valor, count(DISTINCT r.id_denuncia) AS denuncias
        FROM disque100.registros_sc r
        JOIN (SELECT DISTINCT id_denuncia FROM disque100.fato_denuncias WHERE {f}) d USING (id_denuncia)
        WHERE r.{campo} IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT {int(limite)}""")


def total_periciais(publico: str, regiao: Optional[str] = None, cod_ibge: Optional[str] = None) -> int:
    f = _onde(publico, regiao, cod_ibge)
    return int(sql(f"SELECT count(DISTINCT id_denuncia) AS n FROM disque100.fato_denuncias WHERE {f}")["n"].iloc[0])


def mensal_estado(publico: str, regiao: Optional[str] = None, cod_ibge: Optional[str] = None) -> pd.DataFrame:
    f = _onde(publico, regiao, cod_ibge)
    return sql(f"""SELECT date_trunc('month', CAST(data_cadastro AS DATE)) AS mes, count(DISTINCT id_denuncia) AS denuncias
                   FROM disque100.fato_denuncias WHERE {f} GROUP BY 1 ORDER BY 1""")


def municipal(publico: str) -> pd.DataFrame:
    """Denúncias periciais do público por município e ano (2021 em diante)."""
    f = FILTRO_PUBLICO[publico]
    return sql(f"""SELECT cod_ibge, ano, count(DISTINCT id_denuncia) AS denuncias
                   FROM disque100.fato_denuncias WHERE {f} GROUP BY 1, 2""")


def fontes() -> pd.DataFrame:
    return sql("SELECT fonte, descricao, responsaveis, issues, situacao, tabelas, linhas, ultima_execucao FROM meta.fontes ORDER BY fonte")
