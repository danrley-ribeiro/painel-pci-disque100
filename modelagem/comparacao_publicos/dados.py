"""Entradas: violações do Disque 100 com o grupo etário e a população de cada público por município e ano."""

from __future__ import annotations

import hashlib

import duckdb
import polars as pl

from .._compartilhado import estrutura_etaria, normalizar_chave, populacao_anual, texto_limpo
from .constantes import ANOS, CRIANCAS, IDOSOS

# Grafias da relação com o suspeito que o Disque 100 alterna entre os anos.
RELACOES_CANONICAS = {"filho_a": "FILHO(A)", "avo_a": "AVÓ(Ã)", "neto_a": "NETO(A)", "tio_a": "TIO(A)",
                      "professor_a": "PROFESSOR(A)"}


def _hash(df):
    texto = df.write_csv() if isinstance(df, pl.DataFrame) else df.to_csv(index=False)
    return hashlib.sha256(texto.encode()).hexdigest()


def _classificar_sexual(valor):
    chave = normalizar_chave(texto_limpo(valor))
    if not chave:
        return None
    return "Sim" if "sexual" in chave else "Não"


def _normalizar_relacao(valor):
    texto = texto_limpo(valor)
    return RELACOES_CANONICAS.get(normalizar_chave(texto), texto)


def _classificar_cenario_binario(valor):
    chave = normalizar_chave(texto_limpo(valor))
    if not chave:
        return None
    if chave.startswith("casa") or "domicilio" in chave:
        return "Domicílio"
    if chave == "via_publica" or chave.startswith("via_publica_"):
        return "Via pública"
    return None


def _registros(con):
    """Violações de crianças/adolescentes ou de idosos (nunca dos dois na mesma linha), com as dimensões limpas."""
    registros = con.execute("""
        SELECT id_fato, ano, semestre, arquivo_origem, id_denuncia, cod_ibge, municipio_nome, is_crianca, is_idoso,
               indicio_penal,
               COALESCE(NULLIF(subgrupo_violacao, ''), NULLIF(violacao, '')) AS tipo_violacao,
               relacao_vitima_suspeito AS relacao_suspeito, cenario_violacao AS cenario,
               denuncia_emergencial AS emergencial, genero_vitima AS genero
        FROM disque100.registros_sc WHERE ano BETWEEN ? AND ? ORDER BY ano, semestre, id_fato""",
                            [ANOS[0], ANOS[-1]]).pl()
    grupo = (pl.when((pl.col("is_crianca") == 1) & (pl.col("is_idoso") != 1)).then(pl.lit(CRIANCAS))
             .when((pl.col("is_idoso") == 1) & (pl.col("is_crianca") != 1)).then(pl.lit(IDOSOS))
             .otherwise(None))
    rotulados = registros.with_columns(grupo.alias("grupo_etario"))
    cobertura = (rotulados.group_by("arquivo_origem", "ano", "semestre")
                 .agg(pl.len().alias("linhas_sc"), pl.col("grupo_etario").is_not_null().sum().alias("linhas_com_grupo_alvo"))
                 .sort("ano", "semestre", "arquivo_origem"))
    alvo = rotulados.filter(pl.col("grupo_etario").is_not_null()).with_columns(
        pl.col("municipio_nome").cast(pl.Utf8).alias("territorio"))
    alvo = alvo.with_columns([pl.col(c).map_elements(texto_limpo, return_dtype=pl.Utf8, skip_nulls=False).alias(c)
                              for c in ("tipo_violacao", "relacao_suspeito", "cenario", "emergencial", "genero")])
    alvo = alvo.with_columns(
        pl.col("relacao_suspeito").map_elements(_normalizar_relacao, return_dtype=pl.Utf8, skip_nulls=False),
        pl.col("tipo_violacao").map_elements(_classificar_sexual, return_dtype=pl.Utf8,
                                             skip_nulls=False).alias("violencia_sexual"),
        pl.col("cenario").map_elements(_classificar_cenario_binario, return_dtype=pl.Utf8,
                                       skip_nulls=False).alias("cenario_domicilio_vs_via_publica"))
    return registros, alvo, cobertura


def _denominadores(con, codigos):
    """População de cada público por município e ano: estrutura etária do Censo 2022 x população total do ano."""
    faixas = con.execute("SELECT cod_ibge, faixa_etaria, grupo_etario, populacao FROM ibge.populacao_faixa_etaria "
                         "WHERE ano = 2022 ORDER BY ALL").fetchdf()
    anual = con.execute("SELECT cod_ibge, ano, populacao FROM ibge.populacao_anual WHERE ano >= ? ORDER BY ALL",
                        [ANOS[0]]).fetchdf()
    estrutura = estrutura_etaria(faixas, codigos)
    total = populacao_anual(anual, codigos, ANOS)
    if estrutura.isna().any().any() or total.isna().any().any() or not estrutura["populacao"].gt(0).all():
        raise ValueError("População do IBGE incompleta: rode python -m pipeline ibge e python -m pipeline montar")
    saida = {}
    for codigo in codigos:
        fracao_criancas = estrutura.at[codigo, "criancas"] / estrutura.at[codigo, "populacao"]
        fracao_idosos = estrutura.at[codigo, "idosos"] / estrutura.at[codigo, "populacao"]
        for ano in ANOS:
            pop = float(total.at[codigo, ano])
            saida[(codigo, ano)] = {"populacao_total": pop, CRIANCAS: pop * fracao_criancas,
                                    IDOSOS: pop * fracao_idosos}
    return saida, faixas, anual


def ler(banco):
    """Violações dos dois públicos, cobertura por arquivo, denominadores e hashes das entradas. Não altera a base."""
    with duckdb.connect(str(banco), read_only=True) as con:
        codigos = [c for (c,) in con.execute("SELECT cod_ibge FROM geo.dim_municipios ORDER BY 1").fetchall()]
        registros, alvo, cobertura = _registros(con)
        denominadores, faixas, anual = _denominadores(con, codigos)
    if len(codigos) != 295:
        raise ValueError("geo.dim_municipios precisa ter os 295 municípios de SC")
    anos_carregados = set(registros["ano"].unique().to_list())
    if anos_carregados != set(ANOS):
        raise ValueError(f"Disque 100 sem algum dos anos {ANOS}: rode python -m pipeline disque100 e montar")
    fontes = {"sha256": {"disque100.registros_sc": _hash(registros),
                         "ibge.populacao_faixa_etaria": _hash(faixas), "ibge.populacao_anual": _hash(anual)}}
    return {"registros": alvo, "cobertura": cobertura, "denominadores": denominadores, "codigos": codigos,
            "fontes": fontes}
