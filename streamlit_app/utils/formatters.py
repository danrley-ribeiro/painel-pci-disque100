"""formatação BR e métricas derivadas"""

from __future__ import annotations

from typing import Optional

import pandas as pd

from streamlit_app.config import (
    FAIXA_DISTANTE,
    FAIXA_INTERMEDIARIA,
    FAIXA_INTERMEDIARIA_KM,
    FAIXA_PROXIMA,
    FAIXA_PROXIMA_KM,
)

# falta de dado nunca vira zero nem valor "plausível"
SEM_DADO = "não informado"


def formatar_numero(valor: Optional[float], decimais: int = 0) -> str:
    """
    Só o número, nunca o texto em volta.

    >>> formatar_numero(1234567)
    '1.234.567'
    >>> formatar_numero(1234.56, 2)
    '1.234,56'
    >>> formatar_numero(-42)
    '-42'
    >>> formatar_numero(None)
    'não informado'
    """
    if valor is None or pd.isna(valor):
        return SEM_DADO
    if decimais == 0:
        return f"{int(round(valor)):,}".replace(",", "\x00").replace("\x00", ".")
    texto = f"{valor:,.{decimais}f}"
    inteiro, _, decimal = texto.rpartition(".")
    return f"{inteiro.replace(',', '.')},{decimal}"


def descrever_retroteste(retro: Optional[dict]) -> str:
    """Origens e horizonte do retroteste móvel da #31 (`retroteste_movel`), ex.: "25 origens de 12/2023 a 12/2025,
    prevendo 6 meses à frente". Sem as métricas, devolve só a descrição genérica."""
    if not retro:
        return "várias origens móveis"
    mes = lambda t: f"{t[5:7]}/{t[:4]}"  # noqa: E731
    return (f"{retro['origens']} origens de {mes(retro['primeira_origem'])} a {mes(retro['ultima_origem'])}, "
            f"prevendo {retro['horizonte_meses']} meses à frente")


def formatar_taxa(valor: Optional[float], decimais: int = 1) -> str:
    # alias, mas deixa claro nos chamadores que e taxa
    return formatar_numero(valor, decimais)


def formatar_percentual(valor: Optional[float], decimais: int = 1) -> str:
    if valor is None or pd.isna(valor):
        return SEM_DADO
    return f"{formatar_numero(valor, decimais)}%"


def formatar_km(valor: Optional[float]) -> str:
    if valor is None or pd.isna(valor):
        return SEM_DADO
    return f"{formatar_numero(valor, 1)} km"


def classificar_faixa_distancia(dist_km: Optional[float]) -> str:
    if dist_km is None or pd.isna(dist_km):
        return SEM_DADO
    if dist_km < FAIXA_PROXIMA_KM:
        return FAIXA_PROXIMA
    if dist_km <= FAIXA_INTERMEDIARIA_KM:
        return FAIXA_INTERMEDIARIA
    return FAIXA_DISTANTE


def preparar_metricas(
    df: pd.DataFrame,
    *,
    coluna_total: str,
    coluna_penal: str,
    fator_pop: int,
    semestres: int,
    natureza: str,
) -> pd.DataFrame:
    """
    Taxa anualizada pelos semestres que o recorte cobre de fato (2026 tem um só).
    Sem população no Censo a taxa fica NaN.
    """
    out = df.copy()

    out["valor_total"] = out[coluna_total].fillna(0)
    out["valor_penal"] = out[coluna_penal].fillna(0)
    out["valor_social"] = out["valor_total"] - out["valor_penal"]

    pop = out["populacao_censo_2022"]
    pop_valida = pop.where(pop > 0)
    anos = max(semestres, 1) / 2.0

    for origem, destino in (
        ("valor_total", "taxa_total"),
        ("valor_penal", "taxa_penal"),
        ("valor_social", "taxa_social"),
    ):
        out[destino] = (out[origem] / pop_valida / anos) * fator_pop

    total_seguro = out["valor_total"].where(out["valor_total"] > 0)
    out["pct_penal"] = (out["valor_penal"] / total_seguro) * 100.0

    if natureza == "penal":
        out["valor_exibicao"] = out["valor_penal"]
        out["taxa_exibicao"] = out["taxa_penal"]
    elif natureza == "social":
        out["valor_exibicao"] = out["valor_social"]
        out["taxa_exibicao"] = out["taxa_social"]
    else:
        out["valor_exibicao"] = out["valor_total"]
        out["taxa_exibicao"] = out["taxa_total"]

    return out
