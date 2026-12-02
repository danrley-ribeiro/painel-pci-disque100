"""Caminhos do projeto e utilitários que as modelagens reaproveitam (colunas do Disque 100 e população-alvo)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from colunas_disque100 import ResolvedorColunas, normalizar_chave, texto_limpo  # noqa: E402

# O IBGE publica a faixa de 15 a 19 anos inteira; 3/5 dela aproxima os 15 a 17 anos (crianças e adolescentes).
FRACAO_15_A_17 = 0.6


def estrutura_etaria(faixas, codigos):
    """Por município, do Censo 2022: crianças e adolescentes (0 a 14 + 3/5 de 15 a 19), idosos (60+) e o total.

    `faixas` vem de `ibge.populacao_faixa_etaria` (ano 2022): cod_ibge, faixa_etaria, grupo_etario, populacao.
    Devolve um DataFrame indexado por cod_ibge, na ordem de `codigos`, com as colunas criancas, idosos e populacao.
    """
    criancas = faixas["populacao"].where(faixas["grupo_etario"].eq("crianca"), 0) + FRACAO_15_A_17 * faixas[
        "populacao"].where(faixas["faixa_etaria"].eq("15 a 19 anos"), 0)
    idosos = faixas["populacao"].where(faixas["grupo_etario"].eq("idoso"), 0)
    return faixas.assign(criancas=criancas, idosos=idosos).groupby("cod_ibge")[
        ["criancas", "idosos", "populacao"]].sum().reindex(codigos)


def populacao_anual(anual, codigos, anos):
    """População total por município (linhas) e ano (colunas), de `ibge.populacao_anual`.

    O IBGE não publicou estimativa para 2023: o ano fica na média de 2022 e 2024.
    """
    total = anual.pivot(index="cod_ibge", columns="ano", values="populacao").reindex(codigos)
    if 2023 not in total.columns:
        total[2023] = (total[2022] + total[2024]) / 2
    return total[list(anos)]


__all__ = ["FRACAO_15_A_17", "ROOT_DIR", "SCRIPTS_DIR", "ResolvedorColunas", "estrutura_etaria", "normalizar_chave",
           "populacao_anual", "texto_limpo"]
