"""Silver da fonte anatel_cobertura: do CSV nacional para a cobertura dos municípios de SC.

Uma tabela, `cobertura_sc`: uma linha por município x tecnologia x operadora.

Limpeza:
- o CSV vem em UTF-8 com BOM, separado por `;` e com vírgula decimal;
- só as linhas da UF do TOML (SC) ficam;
- o código do município vira `cod_ibge` (texto, 7 dígitos), a chave das outras fontes;
- o período `09-2026` vira `2026-09`;
- os percentuais ficam como fração de 0 a 1 (como vêm); a gold passa para %.

Tecnologias: 2G, 3G, 4G, 5G e as uniões `4G5G`, `3G4G5G` e `Todas`. Operadora
`Todas` é a união das operadoras (não a soma).
"""

from __future__ import annotations

import io
from typing import Any, Dict, List

import polars as pl

from pipeline.fontes.anatel_cobertura import FONTE, RECURSO
from pipeline.nucleo import bronze, etapas, qualidade as q
from pipeline.nucleo.etapas import TabelaSilver

# coluna do CSV -> coluna da silver
COLUNAS_CSV = {
    "Código Município": "cod_ibge",
    "Município": "municipio",
    "UF": "uf",
    "Tecnologia": "tecnologia",
    "Operadora": "operadora",
    "Período": "periodo",
    "% área coberta": "frac_area",
    "% moradores cobertos": "frac_moradores",
    "% domicilios cobertos": "frac_domicilios",
    "Área (km2)": "area_km2",
    "Moradores": "moradores",
    "Domicílios": "domicilios",
}

ESQUEMA = {
    "cod_ibge": pl.Utf8, "municipio": pl.Utf8, "uf": pl.Utf8, "tecnologia": pl.Utf8, "operadora": pl.Utf8,
    "periodo": pl.Utf8, "frac_area": pl.Float64, "frac_moradores": pl.Float64, "frac_domicilios": pl.Float64,
    "area_km2": pl.Float64, "moradores": pl.Int64, "domicilios": pl.Int64,
}

TECNOLOGIAS = ["2G", "3G", "4G", "5G", "4G5G", "3G4G5G", "Todas"]


class ErroLayout(ValueError):
    """O CSV mudou de formato (coluna que o parser espera não existe)."""


def ler_cobertura(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
    conteudo = v.ler_bytes().removeprefix(b"\xef\xbb\xbf")
    df = pl.read_csv(io.BytesIO(conteudo), separator=";", infer_schema=False)
    faltam = [c for c in COLUNAS_CSV if c not in df.columns]
    if faltam:
        raise ErroLayout(f"colunas que faltam no CSV da Anatel: {faltam}; achadas: {df.columns}")
    df = df.select(list(COLUNAS_CSV)).rename(COLUNAS_CSV)
    num = lambda c: pl.col(c).str.replace(",", ".", literal=True).cast(pl.Float64, strict=False)  # noqa: E731
    return (
        df.filter(pl.col("uf").str.strip_chars().str.to_uppercase() == cfg["anatel"]["uf"])
        .with_columns(
            pl.col("cod_ibge").str.strip_chars().str.zfill(7),
            pl.col("municipio").str.strip_chars(),
            pl.col("uf").str.strip_chars().str.to_uppercase(),
            pl.col("tecnologia").str.strip_chars(),
            pl.col("operadora").str.strip_chars(),
            # '09-2026' -> '2026-09'
            pl.col("periodo").str.strip_chars().str.replace(r"^(\d{2})-(\d{4})$", "${2}-${1}"),
            num("frac_area"), num("frac_moradores"), num("frac_domicilios"), num("area_km2"),
            num("moradores").cast(pl.Int64, strict=False), num("domicilios").cast(pl.Int64, strict=False),
        )
        .select(list(ESQUEMA))
        .cast(ESQUEMA)
        .sort("cod_ibge", "tecnologia", "operadora")
    )


TABELAS: Dict[str, TabelaSilver] = {"cobertura_sc": TabelaSilver(RECURSO, ler_cobertura)}


def _municipios_completos(esperados: int) -> q.Regra:
    """Todo município de SC tem a linha 'Todas' x 'Todas' (cobertura geral)."""
    def teste(df: pl.DataFrame) -> tuple:
        n = df.filter((pl.col("tecnologia") == "Todas") & (pl.col("operadora") == "Todas"))["cod_ibge"].n_unique()
        return n == esperados, f"{n} municípios com a linha Todas x Todas, esperados {esperados}"
    return q.Regra("municipios_completos", f"{esperados} municípios de SC com cobertura geral", teste, "bloqueia",
                   de_tabela=True)


def _chave_unica() -> q.Regra:
    def teste(df: pl.DataFrame) -> tuple:
        rep = df.select("cod_ibge", "tecnologia", "operadora").is_duplicated().sum()
        return rep == 0, f"{rep} linhas repetidas em (cod_ibge, tecnologia, operadora)"
    return q.Regra("chave_unica", "uma linha por município, tecnologia e operadora", teste, "bloqueia",
                   de_tabela=True)


def _periodo_unico() -> q.Regra:
    def teste(df: pl.DataFrame) -> tuple:
        p = df["periodo"].unique().to_list()
        return len(p) == 1, f"períodos no arquivo: {p}"
    return q.Regra("periodo_unico", "um só trimestre no arquivo", teste, "bloqueia", de_tabela=True)


def regras(cfg: Dict[str, Any]) -> Dict[str, List[q.Regra]]:
    esperados = int(cfg["anatel"]["municipios_esperados"])
    return {
        "cobertura_sc": [
            q.colunas_obrigatorias(list(ESQUEMA)),
            q.contagem(esperados * len(TECNOLOGIAS)),
            _municipios_completos(esperados),
            _chave_unica(),
            _periodo_unico(),
            q.padrao("cod_ibge", r"^42\d{5}$", "código IBGE de SC com 7 dígitos"),
            q.padrao("periodo", r"^\d{4}-\d{2}$", "período AAAA-MM"),
            q.nao_nulo("tecnologia"),
            q.nao_nulo("operadora"),
            q.intervalo("frac_area", 0, 1),
            q.intervalo("frac_moradores", 0, 1),
            q.intervalo("frac_domicilios", 0, 1),
            q.nao_nulo("frac_moradores"),
            q.nao_nulo("frac_area"),
        ],
    }


def ler(tabela: str) -> pl.DataFrame:
    return etapas.ler_silver(FONTE, tabela)
