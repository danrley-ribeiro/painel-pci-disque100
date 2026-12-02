"""Execução ponta a ponta: treino, avaliação, imputação, impacto municipal e relatório."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

import polars as pl
from sklearn.pipeline import Pipeline

from .constantes import ARQUIVO_SEM_ROTULO, CATEGORIAS_PERICIAIS, CLASSES, FEATURES_MUNICIPAIS, FEATURES_MUNICIPAIS_DOC, IBGE_NAO_IDENTIFICADO
from .contexto_municipal import adicionar_features_municipais, carregar_contexto_municipal
from .impacto import calcular_impacto_municipal
from .leitura import carregar_teste, carregar_treino, ler_arquivo
from .modelo import treinar_e_avaliar


def executar(
    diretorio_raw: Path,
    caminho_fato: Path,
    diretorio_saida: Path,
    caminho_banco: Optional[Path] = None,
) -> Dict[str, Any]:
    contexto = carregar_contexto_municipal(caminho_banco) if caminho_banco else None
    treino, resumo_treino = carregar_treino(diretorio_raw, contexto)
    teste, resumo_teste = carregar_teste(diretorio_raw, contexto)
    classes_completas = resumo_teste["classes_completas"]

    # Modelo base (só Disque 100) e, quando há base DuckDB, o enriquecido com
    # features municipais. O principal é o de maior F1 macro nas 7 classes
    # treináveis; empate mantém o base, mais simples.
    modelo_base, aval_base = treinar_e_avaliar(treino, teste, classes_completas)
    avaliacoes: Dict[str, Dict[str, Any]] = {"base": aval_base}
    modelos: Dict[str, Pipeline] = {"base": modelo_base}
    if contexto is not None:
        modelo_enr, aval_enr = treinar_e_avaliar(
            treino, teste, classes_completas, FEATURES_MUNICIPAIS
        )
        avaliacoes["enriquecido"] = aval_enr
        modelos["enriquecido"] = modelo_enr
        f1_base = aval_base["metricas_classes_treinaveis"]["f1_macro"]
        f1_enr = aval_enr["metricas_classes_treinaveis"]["f1_macro"]
        principal = "enriquecido" if f1_enr > f1_base else "base"
    else:
        principal = "base"

    modelo = modelos[principal]
    aval_principal = avaliacoes[principal]
    features_principal = aval_principal["features"]
    resumo_teste["metricas_completas"] = aval_principal["metricas_completas"]
    resumo_teste["metricas_classes_treinaveis"] = aval_principal["metricas_classes_treinaveis"]

    comparacao_modelos = {
        "modelo_principal": principal,
        "metrica_decisao": "f1_macro das 7 classes treináveis no teste de 2025",
        "modelos": avaliacoes,
        "features_municipais": (
            {nome: FEATURES_MUNICIPAIS_DOC[nome] for nome in FEATURES_MUNICIPAIS}
            if contexto is not None
            else "indisponível: base DuckDB não encontrada; usado apenas o modelo base"
        ),
    }

    caminho_sem_rotulo = diretorio_raw / ARQUIVO_SEM_ROTULO
    sem_rotulo = ler_arquivo(
        caminho_sem_rotulo,
        exigir_rotulo=False,
        incluir_id_fato=True,
        contexto=contexto,
    )
    if "_id_fato" not in sem_rotulo.columns:
        raise ValueError(f"{ARQUIVO_SEM_ROTULO}: nao foi possivel gerar os ids dos registros")
    if contexto is not None:
        sem_rotulo = adicionar_features_municipais(sem_rotulo, contexto)
    x_sem_rotulo = sem_rotulo.select(features_principal).to_pandas()
    probabilidade = modelo.predict_proba(x_sem_rotulo)
    classes_previstas = modelo.predict(x_sem_rotulo).astype(int)
    predicoes_brutas = pl.DataFrame({
        "id_fato": sem_rotulo["_id_fato"].to_list(),
        "grupo_vulneravel_predito": [CLASSES[i] for i in classes_previstas],
        "confianca": probabilidade.max(axis=1).astype(float).tolist(),
    })

    if not caminho_fato.is_file():
        raise FileNotFoundError(
            f"Fato do Disque 100 nao encontrado: {caminho_fato}. "
            "Rode scripts/gerar_banco_duckdb_sc.py primeiro."
        )
    fato = pl.read_parquet(caminho_fato)
    colunas_fato = [
        "id_fato", "ano", "semestre", "arquivo_origem", "id_denuncia",
        "grain_denuncia_confiavel", "ibge_code", "municipio_nome",
        "categoria_penal", "sem_grupo",
        "is_crianca", "is_idoso",
    ]
    faltantes = sorted(set(colunas_fato) - set(fato.columns))
    if faltantes:
        raise ValueError(f"{caminho_fato.name}: colunas ausentes: {faltantes}")
    fato = fato.select(colunas_fato)
    if fato["id_fato"].n_unique() != fato.height:
        raise ValueError(f"{caminho_fato.name}: id_fato nao e unico")

    predicoes = fato.filter(
        pl.col("arquivo_origem") == ARQUIVO_SEM_ROTULO
    ).join(predicoes_brutas, on="id_fato", how="inner").rename({
        "sem_grupo": "sem_grupo_heuristico",
    })
    if predicoes.height != predicoes_brutas.height:
        raise ValueError(
            "Os ids previstos nao correspondem integralmente ao fato; "
            "verifique se a base foi gerada com os mesmos microdados."
        )

    diretorio_saida.mkdir(parents=True, exist_ok=True)
    caminho_predicoes = diretorio_saida / "sc_grupo_vulneravel_xgboost_predicoes.parquet"
    caminho_predicoes_periciais = diretorio_saida / "sc_pericial_sem_rotulo_xgboost.parquet"
    caminho_impacto = diretorio_saida / "sc_pericial_impacto_grupo_vulneravel_xgboost.parquet"
    caminho_relatorio = diretorio_saida / "sc_grupo_vulneravel_xgboost_relatorio.json"

    predicoes.write_parquet(caminho_predicoes, compression="zstd")
    periciais = predicoes.filter(
        pl.col("categoria_penal").is_in(CATEGORIAS_PERICIAIS)
        & (pl.col("ibge_code").cast(pl.Utf8) != IBGE_NAO_IDENTIFICADO)
    )
    periciais.write_parquet(caminho_predicoes_periciais, compression="zstd")
    impacto = calcular_impacto_municipal(fato, predicoes)
    impacto.write_parquet(caminho_impacto, compression="zstd")

    variacao_criancas = int(impacto["variacao_criancas"].sum())
    variacao_idosos = int(impacto["variacao_idosos"].sum())
    total_criancas_antes = int(impacto["registros_criancas_antes"].sum())
    total_idosos_antes = int(impacto["registros_idosos_antes"].sum())
    total_denuncias_criancas_antes = int(impacto["denuncias_criancas_antes"].sum())
    total_denuncias_idosos_antes = int(impacto["denuncias_idosos_antes"].sum())
    municipios_com_predicoes = impacto.filter(
        pl.col("registros_modelados") > 0
    ).height
    municipios_com_mudanca = impacto.filter(
        (pl.col("variacao_criancas") != 0)
        | (pl.col("variacao_idosos") != 0)
        | (pl.col("variacao_denuncias_criancas") != 0)
        | (pl.col("variacao_denuncias_idosos") != 0)
    ).height
    resumo_impacto = {
        "registros_sem_rotulo_previstos_sc": predicoes.height,
        "registros_periciais_sem_rotulo_previstos": periciais.height,
        "registros_periciais_sem_grupo_heuristico": int(
            periciais.filter(pl.col("sem_grupo_heuristico") == 1).height
        ),
        "registros_periciais_previstos_crianca": int(
            periciais.filter(
                pl.col("grupo_vulneravel_predito") == "CRIANCAS_E_ADOLESCENTES"
            ).height
        ),
        "registros_periciais_previstos_idoso": int(
            periciais.filter(
                pl.col("grupo_vulneravel_predito") == "PESSOAS_IDOSAS"
            ).height
        ),
        "municipios_com_predicoes": municipios_com_predicoes,
        "municipios_com_mudanca_na_demanda": municipios_com_mudanca,
        "variacao_total_criancas": variacao_criancas,
        "variacao_total_idosos": variacao_idosos,
        "variacao_total_denuncias_criancas": int(
            impacto["variacao_denuncias_criancas"].sum()
        ),
        "variacao_total_denuncias_idosos": int(
            impacto["variacao_denuncias_idosos"].sum()
        ),
        "variacao_total_criancas_pct": (
            round(100 * variacao_criancas / total_criancas_antes, 2)
            if total_criancas_antes else None
        ),
        "variacao_total_idosos_pct": (
            round(100 * variacao_idosos / total_idosos_antes, 2)
            if total_idosos_antes else None
        ),
        "variacao_total_denuncias_criancas_pct": (
            round(
                100 * int(impacto["variacao_denuncias_criancas"].sum())
                / total_denuncias_criancas_antes,
                2,
            )
            if total_denuncias_criancas_antes else None
        ),
        "variacao_total_denuncias_idosos_pct": (
            round(
                100 * int(impacto["variacao_denuncias_idosos"].sum())
                / total_denuncias_idosos_antes,
                2,
            )
            if total_denuncias_idosos_antes else None
        ),
    }
    relatorio = {
        "metodo": "XGBoost multiclasse; treino SC ate 2024; teste SC em 2025",
        "modelo_principal": principal,
        "features": features_principal,
        "classes": list(CLASSES),
        "comparacao_modelos": comparacao_modelos,
        "treino": resumo_treino,
        "teste": resumo_teste,
        "imputacao_2023_1": {
            **resumo_impacto,
            "filtro_pericial": list(CATEGORIAS_PERICIAIS),
            "classe_mulher": (
                "incluida na avaliacao completa como classe nao treinada, "
                "com F1 zero; mantida fora do treino ate 2024"
            ),
        },
        "arquivos_gerados": {
            "predicoes": caminho_predicoes.name,
            "predicoes_periciais": caminho_predicoes_periciais.name,
            "impacto_municipal": caminho_impacto.name,
        },
    }
    caminho_relatorio.write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return relatorio
