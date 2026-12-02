"""Silver da fonte IBGE: limpeza, tipagem e validação dos dados SIDRA."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import polars as pl

from pipeline.fontes.ibge import FONTE
from pipeline.nucleo import bronze, etapas, qualidade as q
from pipeline.nucleo.controle import Execucao
from pipeline.nucleo.etapas import TabelaSilver
from pipeline.nucleo.texto import normalizar_nome

RE_COD_SC = r"^42\d{5}$"


def _numero(valor: Any, traco_como_zero: bool = False) -> Optional[float]:
    texto = str(valor or "").strip()
    if traco_como_zero and texto == "-":
        return 0.0
    try:
        return float(texto.replace(",", "."))
    except (TypeError, ValueError):
        return None


def _limpar_nome_sidra(nome_sidra: str) -> str:
    nome = str(nome_sidra or "").strip()
    return nome[:-5].strip() if nome.endswith(" - SC") else nome


def _mapa_dimensoes(cabecalho: Dict[str, Any]) -> Dict[str, str]:
    mapa: Dict[str, str] = {}
    for chave, valor in cabecalho.items():
        if not (chave.startswith("D") and chave.endswith("C")):
            continue
        rotulo = str(valor).lower()
        if "munic" in rotulo:
            mapa["mun_cod"] = chave
            mapa["mun_nome"] = chave[:-1] + "N"
        elif "vari" in rotulo:
            mapa["var_cod"] = chave
        elif "ano" in rotulo or "per" in rotulo:
            mapa["ano_cod"] = chave
        elif "idade" in rotulo and "forma" not in rotulo:
            mapa["idade_cod"] = chave
            mapa["idade_nome"] = chave[:-1] + "N"
    return mapa


def ler_censo_populacao(dados: List[Dict[str, Any]]) -> pl.DataFrame:
    dim = _mapa_dimensoes(dados[0])
    c_mun, n_mun = dim["mun_cod"], dim["mun_nome"]
    c_var, c_ano = dim["var_cod"], dim["ano_cod"]
    nomes_variaveis = {"93": "populacao", "6318": "area_km2", "614": "densidade_hab_km2"}
    linhas: Dict[tuple, Dict[str, Any]] = {}

    for registro in dados[1:]:
        if registro.get("NC") != "6":
            continue
        cod_ibge = str(registro[c_mun])
        ano = int(registro[c_ano])
        nome = _limpar_nome_sidra(registro[n_mun])
        linha = linhas.setdefault((cod_ibge, ano), {
            "cod_ibge": cod_ibge,
            "nome_municipio": nome,
            "nome_normalizado": normalizar_nome(nome),
            "ano": ano,
            "populacao": None,
            "area_km2": None,
            "densidade_hab_km2": None,
        })
        variavel = nomes_variaveis.get(str(registro[c_var]))
        if variavel:
            linha[variavel] = _numero(registro["V"])

    return pl.DataFrame(list(linhas.values()), infer_schema_length=None).with_columns(
        pl.col("populacao").cast(pl.Int64)
    ).sort(["cod_ibge", "ano"])


def ler_estimativas(dados: List[Dict[str, Any]]) -> pl.DataFrame:
    dim = _mapa_dimensoes(dados[0])
    c_mun, n_mun, c_ano = dim["mun_cod"], dim["mun_nome"], dim["ano_cod"]
    linhas: Dict[tuple, Dict[str, Any]] = {}

    for registro in dados[1:]:
        if registro.get("NC") != "6":
            continue
        populacao = _numero(registro["V"])
        if populacao is None:
            continue
        cod_ibge = str(registro[c_mun])
        ano = int(registro[c_ano])
        nome = _limpar_nome_sidra(registro[n_mun])
        linhas[(cod_ibge, ano)] = {
            "cod_ibge": cod_ibge,
            "nome_municipio": nome,
            "nome_normalizado": normalizar_nome(nome),
            "ano": ano,
            "populacao": int(populacao),
        }
    return pl.DataFrame(list(linhas.values()), infer_schema_length=None).sort(["cod_ibge", "ano"])


def ler_faixa_etaria(dados: List[Dict[str, Any]], cfg: Dict[str, Any]) -> pl.DataFrame:
    dim = _mapa_dimensoes(dados[0])
    c_mun, n_mun, c_ano = dim["mun_cod"], dim["mun_nome"], dim["ano_cod"]
    c_idade, n_idade = dim["idade_cod"], dim["idade_nome"]
    faixas = cfg["faixas_etarias"]
    criancas = {int(valor) for valor in faixas["criancas"]}
    adultos = {int(valor) for valor in faixas["adultos"]}
    idosos_60 = {int(valor) for valor in faixas["idosos_60_mais"]}
    idosos_65 = {int(valor) for valor in faixas["idosos_65_mais"]}
    total = int(faixas["total"])
    linhas: Dict[tuple, Dict[str, Any]] = {}

    for registro in dados[1:]:
        if registro.get("NC") != "6":
            continue
        cod_ibge = str(registro[c_mun])
        ano = int(registro[c_ano])
        cod_faixa = int(registro[c_idade])
        nome = _limpar_nome_sidra(registro[n_mun])
        if cod_faixa == total:
            grupo = "total"
        elif cod_faixa in criancas:
            grupo = "crianca"
        elif cod_faixa in adultos:
            grupo = "adulto"
        elif cod_faixa in idosos_60:
            grupo = "idoso"
        else:
            grupo = "outro"
        populacao = _numero(registro["V"], traco_como_zero=True)
        linhas[(cod_ibge, ano, cod_faixa)] = {
            "cod_ibge": cod_ibge,
            "nome_municipio": nome,
            "nome_normalizado": normalizar_nome(nome),
            "ano": ano,
            "cod_faixa": cod_faixa,
            "faixa_etaria": str(registro[n_idade]).strip(),
            "grupo_etario": grupo,
            "idoso_65_mais": cod_faixa in idosos_65,
            "populacao": int(populacao) if populacao is not None else None,
        }
    return pl.DataFrame(list(linhas.values()), infer_schema_length=None).sort(
        ["cod_ibge", "ano", "cod_faixa"]
    )


def _cobertura_por_ano(
    df: pl.DataFrame,
    municipios_esperados: int,
    municipios_historicos: int,
    ano_inicio_completo: int,
) -> tuple:
    if df.is_empty():
        return False, "sem linhas"
    cobertura = df.group_by("ano").agg(pl.col("cod_ibge").n_unique().alias("municipios"))
    problemas = [
        f"{linha['ano']}: {linha['municipios']} (esperado "
        f"{municipios_historicos if linha['ano'] < ano_inicio_completo else municipios_esperados})"
        for linha in cobertura.to_dicts()
        if linha["municipios"] != (
            municipios_historicos if linha["ano"] < ano_inicio_completo else municipios_esperados
        )
    ]
    detalhe = ", ".join(problemas)
    return not problemas, detalhe or f"{cobertura.height} períodos com cobertura municipal completa"


def _cobertura_faixas(df: pl.DataFrame, municipios_esperados: int, faixas_esperadas: int) -> tuple:
    if df.is_empty():
        return False, "sem linhas"
    cobertura = df.group_by("ano").agg(
        pl.col("cod_ibge").n_unique().alias("municipios"),
        pl.struct("cod_ibge", "cod_faixa").n_unique().alias("combinacoes"),
    )
    incompletos = cobertura.filter(
        (pl.col("municipios") != municipios_esperados)
        | (pl.col("combinacoes") != municipios_esperados * faixas_esperadas)
    )
    detalhe = ", ".join(
        f"{r['ano']}: {r['municipios']} municípios / {r['combinacoes']} combinações"
        for r in incompletos.to_dicts()
    )
    return incompletos.is_empty(), detalhe or f"{cobertura.height} período(s) completos"


def regras(cfg: Dict[str, Any]) -> Dict[str, List[q.Regra]]:
    municipios = int(cfg["municipios"]["quantidade_esperada"])
    municipios_historicos = int(cfg["municipios"]["quantidade_esperada_ate_2011"])
    ano_inicio_completo = int(cfg["municipios"]["ano_inicio_completo"])
    faixas = len(cfg["recursos"]["censo_faixa_etaria"]["classificacoes"]["287"])
    base = [
        q.nao_nulo("cod_ibge"),
        q.padrao("cod_ibge", RE_COD_SC, "código IBGE de SC com 7 dígitos"),
        q.nao_nulo("ano"),
        q.nao_nulo("populacao"),
    ]
    cobertura_ano = q.Regra(
        "cobertura_municipal_anual",
        f"{municipios} municípios em cada ano",
        lambda df: _cobertura_por_ano(
            df, municipios, municipios_historicos, ano_inicio_completo
        ),
        "bloqueia",
        de_tabela=True,
    )
    return {
        "censo_populacao": [
            q.contagem(municipios, municipios),
            *base,
            q.intervalo("populacao", 1, None),
            q.Regra(
                "chave_unica", "par (cod_ibge, ano) único",
                lambda df: pl.struct("cod_ibge", "ano").is_duplicated(),
            ),
        ],
        "estimativas_populacao": [
            q.contagem(municipios, None),
            *base,
            q.intervalo("populacao", 1, None),
            cobertura_ano,
            q.Regra(
                "chave_unica", "par (cod_ibge, ano) único",
                lambda df: pl.struct("cod_ibge", "ano").is_duplicated(),
            ),
        ],
        "censo_faixa_etaria": [
            q.contagem(municipios * faixas, municipios * faixas),
            *base,
            q.Regra(
                "populacao_etaria_valida",
                "todas as faixas etárias têm valor numérico",
                lambda df: pl.col("populacao").is_null(),
                "bloqueia",
            ),
            q.intervalo("populacao", 0, None, severidade="bloqueia"),
            q.Regra(
                "cobertura_faixas",
                f"{municipios} municípios com {faixas} faixas em cada ano",
                lambda df: _cobertura_faixas(df, municipios, faixas),
                "bloqueia",
                de_tabela=True,
            ),
            q.Regra(
                "chave_unica", "tripla (cod_ibge, ano, cod_faixa) única",
                lambda df: pl.struct("cod_ibge", "ano", "cod_faixa").is_duplicated(),
            ),
        ],
    }


TABELAS: Dict[str, TabelaSilver] = {
    "censo_populacao": TabelaSilver(
        "censo_populacao", lambda versao, cfg: ler_censo_populacao(versao.ler_json())
    ),
    "estimativas_populacao": TabelaSilver(
        "estimativas_populacao", lambda versao, cfg: ler_estimativas(versao.ler_json())
    ),
    "censo_faixa_etaria": TabelaSilver(
        "censo_faixa_etaria", lambda versao, cfg: ler_faixa_etaria(versao.ler_json(), cfg)
    ),
}


def caminho(tabela: str):
    return etapas.caminho_silver(FONTE, tabela)


def ler(tabela: str) -> pl.DataFrame:
    """Lê uma tabela silver já gravada."""
    return etapas.ler_silver(FONTE, tabela)


def transformar(
    ex: Execucao,
    cfg: Dict[str, Any],
    versoes: Dict[str, bronze.VersaoBronze],
    forcar: bool = False,
) -> Dict[str, Dict[str, Any]]:
    """Gera as tabelas silver cujos dados bronze mudaram."""
    return etapas.transformar(ex, FONTE, cfg, versoes, TABELAS, regras(cfg), forcar=forcar)
