"""Métricas, construção do pipeline XGBoost e treino/avaliação."""

from __future__ import annotations

import os
from typing import Any, Dict, Sequence, Tuple

import numpy as np
import polars as pl
from sklearn.compose import ColumnTransformer
from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

from .constantes import CLASSES, FEATURES


def calcular_metricas(
    y_real: Sequence[str],
    y_previsto: Sequence[str],
    classes: Sequence[str] = CLASSES,
) -> Dict[str, Any]:
    """Calcula acuracia e F1 por classe, inclusive para classes sem previsoes."""
    if not y_real:
        raise ValueError("Nao ha registros elegiveis para calcular metricas")
    if len(y_real) != len(y_previsto):
        raise ValueError("y_real e y_previsto precisam ter o mesmo tamanho")

    classes = tuple(classes)
    codigos = {classe: i for i, classe in enumerate(classes)}
    desconhecidos = sorted((set(y_real) | set(y_previsto)) - set(classes))
    if desconhecidos:
        raise ValueError(f"Classes fora da taxonomia nas metricas: {desconhecidos}")
    y_real_cod = [codigos[c] for c in y_real]
    y_previsto_cod = [codigos[c] for c in y_previsto]
    precisao, revocacao, f1, suporte = precision_recall_fscore_support(
        y_real_cod,
        y_previsto_cod,
        labels=list(range(len(classes))),
        zero_division=0,
    )
    por_classe = {
        classe: {
            "precisao": round(float(precisao[i]), 6),
            "revocacao": round(float(revocacao[i]), 6),
            "f1": round(float(f1[i]), 6),
            "suporte": int(suporte[i]),
        }
        for i, classe in enumerate(classes)
    }
    return {
        "acuracia": round(float(accuracy_score(y_real_cod, y_previsto_cod)), 6),
        "f1_macro": round(float(f1_score(
            y_real_cod, y_previsto_cod, labels=list(range(len(classes))),
            average="macro", zero_division=0,
        )), 6),
        "f1_ponderado": round(float(f1_score(
            y_real_cod, y_previsto_cod, labels=list(range(len(classes))),
            average="weighted", zero_division=0,
        )), 6),
        "por_classe": por_classe,
    }


def criar_modelo(features_numericas: Sequence[str] = ()) -> Pipeline:
    """Pipeline do XGBoost; com `features_numericas`, estas passam direto.

    As features do registro são codificadas em one-hot (esparso); as features
    municipais passam sem transformação e seus NaN chegam ao XGBoost como valor
    faltante (`missing=np.nan`, padrão do XGBClassifier).
    """
    modelo = XGBClassifier(
        objective="multi:softprob",
        num_class=len(CLASSES),
        eval_metric="mlogloss",
        tree_method="hist",
        n_estimators=160,
        max_depth=7,
        learning_rate=0.08,
        subsample=0.85,
        colsample_bytree=0.85,
        reg_lambda=1.0,
        n_jobs=max(1, min(8, os.cpu_count() or 1)),
        random_state=42,
    )
    categorias = OneHotEncoder(
        handle_unknown="ignore",
        min_frequency=2,
        dtype=np.float32,
    )
    if features_numericas:
        preparo: Any = ColumnTransformer([
            ("categorias", categorias, list(FEATURES)),
            ("numericas", "passthrough", list(features_numericas)),
        ])
    else:
        preparo = categorias
    return Pipeline([("preparo", preparo), ("xgboost", modelo)])


def treinar_e_avaliar(
    treino: pl.DataFrame,
    teste: pl.DataFrame,
    classes_completas: Sequence[str],
    features_numericas: Sequence[str] = (),
) -> Tuple[Pipeline, Dict[str, Any]]:
    """Treina o pipeline (até 2024) e avalia no teste de 2025."""
    indices = {classe: i for i, classe in enumerate(CLASSES)}
    colunas = list(FEATURES) + list(features_numericas)
    x_treino = treino.select(colunas).to_pandas()
    y_treino = np.asarray([indices[c] for c in treino["_classe"].to_list()], dtype=np.int32)
    x_teste = teste.select(colunas).to_pandas()

    modelo = criar_modelo(features_numericas)
    pesos = compute_sample_weight(class_weight="balanced", y=y_treino)
    modelo.fit(x_treino, y_treino, xgboost__sample_weight=pesos)
    previstas = [CLASSES[i] for i in modelo.predict(x_teste).astype(int)]

    metricas_completas = calcular_metricas(
        teste["_classe_avaliacao"].to_list(), previstas, classes=classes_completas,
    )
    indices_treinaveis = [
        i for i, classe in enumerate(teste["_classe"].to_list()) if classe in CLASSES
    ]
    metricas_treinaveis = calcular_metricas(
        [teste["_classe"][i] for i in indices_treinaveis],
        [previstas[i] for i in indices_treinaveis],
    )
    return modelo, {
        "features": colunas,
        "metricas_completas": metricas_completas,
        "metricas_classes_treinaveis": metricas_treinaveis,
    }
