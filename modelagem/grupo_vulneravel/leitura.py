"""Leitura dos microdados do Disque 100 e montagem dos conjuntos de treino (até 2024) e teste (2025)."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import polars as pl

from .._compartilhado import ResolvedorColunas
from .constantes import CLASSES, CLASSE_MULHER_NAO_TREINADA, FEATURES
from .contexto_municipal import adicionar_features_municipais, resolver_codigo_municipio
from .rotulos import normalizar_rotulo, normalizar_rotulo_teste, valor_feature


def ano_semestre(caminho: Path) -> Tuple[int, int]:
    match = re.search(r"20\d{2}", caminho.name)
    if not match:
        raise ValueError(f"Nao foi possivel identificar o ano em {caminho.name}")
    semestre = 1 if "primeiro-semestre" in caminho.name else (
        2 if "segundo-semestre" in caminho.name else 0
    )
    return int(match.group()), semestre


def coluna_obrigatoria(resolvedor: ResolvedorColunas, canonico: str, caminho: Path) -> str:
    coluna = resolvedor.coluna(canonico)
    if coluna is None:
        raise ValueError(f"{caminho.name}: coluna obrigatoria ausente: {canonico}")
    return coluna


def ler_arquivo(
    caminho: Path,
    *,
    exigir_rotulo: bool,
    incluir_id_fato: bool = False,
    contexto: Optional[Dict[str, Any]] = None,
) -> pl.DataFrame:
    """Le um arquivo, padroniza as features e filtra Santa Catarina.

    Com `contexto`, resolve o código IBGE do município (`_cod_ibge`) e o ano do
    arquivo (`_ano`), chaves usadas para anexar as features municipais.
    """
    if not caminho.is_file():
        raise FileNotFoundError(f"Arquivo de microdados nao encontrado: {caminho}")

    lazy = pl.scan_parquet(caminho)
    resolvedor = ResolvedorColunas(lazy.collect_schema().names())
    col_uf = coluna_obrigatoria(resolvedor, "uf", caminho)
    colunas_features = {
        nome: coluna_obrigatoria(resolvedor, nome, caminho)
        for nome in FEATURES
    }
    col_grupo = resolvedor.coluna("grupo_vulneravel")
    if exigir_rotulo and col_grupo is None:
        raise ValueError(f"{caminho.name}: coluna de grupo vulneravel ausente")
    col_municipio = resolvedor.coluna("municipio") if contexto is not None else None
    if contexto is not None and col_municipio is None:
        raise ValueError(f"{caminho.name}: coluna de municipio ausente")

    selecionadas = [
        pl.col(colunas_features[nome]).cast(pl.Utf8, strict=False).alias(nome)
        for nome in FEATURES
    ]
    if col_grupo is not None:
        selecionadas.append(pl.col(col_grupo).cast(pl.Utf8, strict=False).alias("_rotulo_original"))
    if col_municipio is not None:
        selecionadas.append(pl.col(col_municipio).cast(pl.Utf8, strict=False).alias("_municipio_raw"))
    if incluir_id_fato:
        lazy = lazy.filter(
            pl.col(col_uf).cast(pl.Utf8).str.to_uppercase().str.strip_chars() == "SC"
        ).with_row_index("_indice_sc")
        selecionadas.append(pl.col("_indice_sc"))
    else:
        lazy = lazy.filter(
            pl.col(col_uf).cast(pl.Utf8).str.to_uppercase().str.strip_chars() == "SC"
        )

    bruto = lazy.select(selecionadas).collect()
    dados: Dict[str, Any] = {
        nome: [valor_feature(v) for v in bruto[nome].to_list()]
        for nome in FEATURES
    }
    if col_grupo is not None:
        originais = bruto["_rotulo_original"].to_list()
        dados["_rotulo_original"] = originais
        dados["_classe"] = [normalizar_rotulo(v) for v in originais]
    if incluir_id_fato:
        ano, semestre = ano_semestre(caminho)
        dados["_id_fato"] = [
            f"{ano}_{semestre}_{int(indice) + 1}"
            for indice in bruto["_indice_sc"].to_list()
        ]
    if contexto is not None:
        nomes, codigos = contexto["nomes"], contexto["codigos"]
        dados["_cod_ibge"] = [
            resolver_codigo_municipio(v, nomes, codigos)
            for v in bruto["_municipio_raw"].to_list()
        ]
        ano, _ = ano_semestre(caminho)
        dados["_ano"] = [ano] * len(dados["_cod_ibge"])
    return pl.DataFrame(dados)


def carregar_treino(
    diretorio_raw: Path, contexto: Optional[Dict[str, Any]] = None
) -> Tuple[pl.DataFrame, Dict[str, Any]]:
    """Carrega rótulos SC de anos ate 2024 e contabiliza classes excluidas."""
    partes: List[pl.DataFrame] = []
    arquivos: List[str] = []
    excluidos: Counter[str] = Counter()
    total_sc = 0
    sem_coluna_rotulo = 0
    colunas_mantidas = list(FEATURES) + ["_classe"]
    if contexto is not None:
        colunas_mantidas += ["_cod_ibge", "_ano"]

    for caminho in sorted(diretorio_raw.glob("disque100-*.parquet")):
        ano, _ = ano_semestre(caminho)
        if ano > 2024:
            continue
        resolvedor = ResolvedorColunas(pl.scan_parquet(caminho).collect_schema().names())
        if resolvedor.coluna("grupo_vulneravel") is None:
            sem_coluna_rotulo += ler_arquivo(
                caminho, exigir_rotulo=False
            ).height
            continue

        dados = ler_arquivo(caminho, exigir_rotulo=True, contexto=contexto)
        total_sc += dados.height
        manter = dados.filter(pl.col("_classe").is_in(CLASSES))
        if manter.height:
            partes.append(manter.select(colunas_mantidas))
            arquivos.append(caminho.name)
        fora_taxonomia = dados.filter(
            pl.col("_classe").is_null() | ~pl.col("_classe").is_in(CLASSES)
        )
        for rotulo, contagem in fora_taxonomia.group_by("_rotulo_original").len().iter_rows():
            excluidos[str(rotulo or "(vazio)")] += int(contagem)

    if not partes:
        raise ValueError(f"Nenhum dado rotulado compativel encontrado em {diretorio_raw}")
    treino = pl.concat(partes, how="vertical")
    ausentes = sorted(set(CLASSES) - set(treino["_classe"].unique().to_list()))
    if ausentes:
        raise ValueError(f"Classes sem amostras para treino em SC: {ausentes}")
    if contexto is not None:
        treino = adicionar_features_municipais(treino, contexto)

    return treino, {
        "arquivos": sorted(set(arquivos)),
        "linhas_sc_com_coluna_rotulo": total_sc,
        "linhas_treinamento": treino.height,
        "linhas_sc_sem_coluna_rotulo": sem_coluna_rotulo,
        "rotulos_excluidos": dict(sorted(excluidos.items())),
        "periodo_maximo_treino": 2024,
        "classes": list(CLASSES),
    }


def carregar_teste(
    diretorio_raw: Path, contexto: Optional[Dict[str, Any]] = None
) -> Tuple[pl.DataFrame, Dict[str, Any]]:
    arquivos = sorted(diretorio_raw.glob("disque100-*-semestre-2025.parquet"))
    if not arquivos:
        raise FileNotFoundError(f"Nao foram encontrados arquivos de teste de 2025 em {diretorio_raw}")

    partes = [ler_arquivo(caminho, exigir_rotulo=True, contexto=contexto) for caminho in arquivos]
    teste = pl.concat(partes, how="vertical")
    teste = teste.with_columns(
        pl.Series(
            "_classe_avaliacao",
            [normalizar_rotulo_teste(v) for v in teste["_rotulo_original"].to_list()],
            dtype=pl.Utf8,
        )
    )
    rotulos_sem_classe = Counter(
        str(original or "(vazio)")
        for original, classe in teste.select("_rotulo_original", "_classe_avaliacao").iter_rows()
        if classe is None
    )
    avaliaveis = teste.filter(pl.col("_classe_avaliacao").is_not_null())
    classes_avaliacao = CLASSES + (CLASSE_MULHER_NAO_TREINADA,)

    colunas_teste = list(FEATURES) + ["_classe", "_classe_avaliacao"]
    if contexto is not None:
        colunas_teste += ["_cod_ibge", "_ano"]
    avaliaveis = avaliaveis.select(colunas_teste)
    if contexto is not None:
        avaliaveis = adicionar_features_municipais(avaliaveis, contexto)

    return avaliaveis, {
        "arquivos": [caminho.name for caminho in arquivos],
        "linhas_sc_teste": teste.height,
        "linhas_rotuladas_avaliadas": avaliaveis.height,
        "linhas_classes_conhecidas_no_treino": int(
            avaliaveis.filter(pl.col("_classe").is_in(CLASSES)).height
        ),
        "linhas_classe_ausente_do_treino": int(
            avaliaveis.filter(pl.col("_classe_avaliacao") == CLASSE_MULHER_NAO_TREINADA).height
        ),
        "rotulos_sem_correspondencia_na_avaliacao": dict(sorted(rotulos_sem_classe.items())),
        "classes_completas": list(classes_avaliacao),
    }
