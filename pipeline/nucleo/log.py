"""Log único do pipeline: terminal e arquivo em `data/logs/pipeline.log`."""

from __future__ import annotations

import logging
import sys
from typing import Any

_CONFIGURADO = False


def obter(nome: str = "pipeline") -> logging.Logger:
    global _CONFIGURADO
    if not _CONFIGURADO:
        from pipeline.nucleo.config import carregar

        fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s | %(message)s", "%Y-%m-%d %H:%M:%S")
        raiz = logging.getLogger("pipeline")
        raiz.setLevel(logging.INFO)
        terminal = logging.StreamHandler(sys.stdout)
        terminal.setFormatter(fmt)
        arquivo = logging.FileHandler(carregar().caminhos.logs / "pipeline.log", encoding="utf-8")
        arquivo.setFormatter(fmt)
        raiz.addHandler(terminal)
        raiz.addHandler(arquivo)
        raiz.propagate = False
        _CONFIGURADO = True
    return logging.getLogger(nome if nome.startswith("pipeline") else f"pipeline.{nome}")


def resumo(log: logging.Logger, etapa: str, **metricas: Any) -> None:
    """Uma linha por etapa com as métricas da rodada, como um pipeline de produção registra."""
    partes = ", ".join(f"{k}={v}" for k, v in metricas.items())
    log.info("[%s] %s", etapa, partes)
