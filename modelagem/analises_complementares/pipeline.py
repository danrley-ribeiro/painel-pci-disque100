"""Execução ponta a ponta: séries por público, imprevisibilidade, Moran/LISA, Apriori e registro dos modelos."""

from __future__ import annotations

import pandas as pd

from . import associacao, espacial, registro, series
from .constantes import PERMUTACOES, PUBLICOS
from .contrato import ARQUIVO_METRICAS, ARQUIVO_REGISTRO, gravar_json, gravar_parquets, montar_resumo
from .dados import insumos_series, malha, municipios_zonas, saidas_previsao, transacoes

TOLERANCIA_MAE = 1e-6


def executar(banco, destino):
    insumos = insumos_series(banco)
    previsao = saidas_previsao(destino)
    retros, imprev, resumo_series, fases = [], [], {}, None
    for publico in PUBLICOS:
        retro, origens = series.retroteste(insumos[publico])
        resumo_series[publico], fases = series.resumir(retro, origens, insumos[publico].meses)
        publicado = previsao[publico]["metricas"]["retroteste_movel"]["mae_modelo"]
        if abs(resumo_series[publico]["conjunto"]["mae"] - publicado) > TOLERANCIA_MAE:
            raise ValueError(f"{publico}: MAE do conjunto ({resumo_series[publico]['conjunto']['mae']:.4f}) difere do "
                             f"publicado pela #31 ({publicado:.4f}); rode python -m modelagem.demanda_pericial antes")
        retros.append(retro.assign(publico=publico))
        imprev.append(series.imprevisibilidade(insumos[publico], retro, previsao[publico]).assign(publico=publico))
        print(publico, {m: round(r["razao"], 3) for m, r in resumo_series[publico].items()})

    lisa, globais, ilhas = espacial.analisar(municipios_zonas(destino), malha(destino))
    print("moran", {p: (round(g["moran_i"], 3), g["p_valor"], g["alto_alto_apos_fdr"]) for p, g in globais.items()})

    longo, n_denuncias, hash_transacoes = transacoes(banco)
    regras, itens, resumo_assoc = associacao.analisar(longo, n_denuncias)
    if len(regras):
        conferidas = []
        for _, r in regras.head(2).iterrows():
            s, c = associacao.conferir(longo, r["antecedente"].split(" + "), r["consequente"])
            if abs(s - r["suporte"]) > 1e-9 or abs(c - r["confianca"]) > 1e-9:
                raise ValueError(f"Regra não confere na contagem direta: {r['antecedente']} -> {r['consequente']}")
            conferidas.append({"antecedente": r["antecedente"], "consequente": r["consequente"], "suporte": s, "confianca": c})
        resumo_assoc["conferencia_contagem_direta"] = conferidas
    print("apriori", resumo_assoc["regras"], "regras")

    saidas = {"retroteste": pd.concat(retros, ignore_index=True), "imprevisibilidade": pd.concat(imprev, ignore_index=True),
              "lisa": lisa, "regras": regras, "itens": itens}
    hashes = gravar_parquets(saidas, destino)
    resumo = montar_resumo(series=resumo_series, fases=fases, espacial=globais, ilhas=ilhas, associacao=resumo_assoc,
                           hashes=hashes, hash_transacoes=hash_transacoes)
    gravar_json(resumo, destino, ARQUIVO_METRICAS)
    modelos = registro.montar(destino, resumo_series, {**globais, "permutacoes": PERMUTACOES}, resumo_assoc)
    gravar_json({"versao_contrato": 1, "modelos": modelos}, destino, ARQUIVO_REGISTRO)
    return resumo
