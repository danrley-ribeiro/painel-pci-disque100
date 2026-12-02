"""Orquestra a #53: dados -> correlação e sazonalidade -> retroteste pareado -> erros -> saídas.

Não altera as saídas da previsão (#31) nem do painel.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from importlib.metadata import version

from ..demanda_pericial.modelo import HORIZONTE, PARAMETROS_XGBOOST, PESOS
from .assinaturas import codigo
from .avaliacao import conferir_referencia, intervalos_pareados, metricas, retroteste
from .constantes import ATRASO_PRINCIPAL, ATRASOS, BLOCO_ORIGENS, BOOTSTRAPS, PUBLICOS, SEMENTE
from .contrato import ARQUIVO_METRICAS, cabecalho, gravar_parquets, gravar_resumo
from .dados import ler
from .relatorio import conclusao
from .series import correlacoes, resumo_correlacoes, sazonalidade


def executar(banco, destino, referencia):
    series, insumos, saude, resumo = ler(banco)
    corr, saz = correlacoes(series), sazonalidade(series)
    retro = retroteste(insumos, saude)
    erros = metricas(retro)
    publicado = json.loads(referencia.read_text(encoding="utf-8"))
    resumo = {**cabecalho(), **resumo,
              "situacao": "experimento_retroativo_sem_promocao_automatica",
              "gerado_em": datetime.now(timezone.utc).isoformat(),
              "sha256_codigo": codigo(), "sha256_referencia_31": hashlib.sha256(referencia.read_bytes()).hexdigest(),
              "publicos": {k: list(v) for k, v in PUBLICOS.items()},
              "correlacoes": resumo_correlacoes(corr), "intervalos_ganho": intervalos_pareados(retro),
              "diferencas_mae_referencia_31": conferir_referencia(erros, publicado),
              "parametros": {"horizonte": HORIZONTE, "pesos": PESOS, "xgboost": PARAMETROS_XGBOOST,
                             "atraso_principal_meses": ATRASO_PRINCIPAL, "atrasos_sensibilidade": list(ATRASOS),
                             "bootstrap": BOOTSTRAPS, "bloco_origens": BLOCO_ORIGENS, "semente": SEMENTE},
              "versoes": {p: version(p) for p in ("xgboost", "pandas", "numpy", "duckdb", "polars")}}
    tabelas = dict(series=series, correlacoes=corr, sazonalidade=saz, retroteste=retro, erros=erros)
    resumo["conclusao"] = conclusao(resumo, tabelas)
    resumo["sha256_saidas"] = gravar_parquets(tabelas, destino)
    gravar_resumo(resumo, destino)
    print(erros[erros["regiao"].eq("Média simples regional") & erros["janela"].eq("movel")].to_string(index=False))
    print(f"Saídas em {destino}: {', '.join(resumo['sha256_saidas'])} e {ARQUIVO_METRICAS}")
    return resumo
