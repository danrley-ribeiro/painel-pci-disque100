"""Execução ponta a ponta da previsão: dados, modelo por grupo, contexto e gravação das saídas."""

from __future__ import annotations

import hashlib
import json

from .avaliacao import modelar
from .constantes import GRUPOS
from .contexto import contexto_anual, ler_contexto, ler_dive_regional
from .contrato import gravar_parquets, gravar_resumo, montar_resumo
from .dados import hash_entrada, montar_auxiliares, montar_insumos, montar_serie
from .modelo import AUXILIARES


def executar(banco, destino):
    serie, auditoria, fato, regioes, meses = montar_serie(banco)
    municipal, regional, populacao, saude, fontes = ler_contexto(banco)
    auxiliares = montar_auxiliares(banco, regioes, meses)
    dive = {"total": saude.pivot(index="regiao", columns="ano", values="notificacoes_dive_criancas_idosos"),
            "criancas": ler_dive_regional(banco, ("crianca", "adolescente")),
            "idosos": ler_dive_regional(banco, ("idoso",))}
    saidas, resumos = {}, {}
    for grupo in GRUPOS:
        serie_grupo, insumos = montar_insumos(grupo, fato, regioes, meses, auxiliares, dive[grupo])
        resultado, resumos[grupo] = modelar(insumos)
        sufixo = "" if grupo == "total" else f"_{grupo}"
        saidas[f"serie{sufixo}"] = serie_grupo
        for nome, df in resultado.items():
            saidas[f"{nome}{sufixo}"] = df
    saidas["contexto_municipal"] = municipal
    saidas["contexto_regional"] = regional
    saidas["contexto_anual"] = contexto_anual(serie, populacao, saude)
    saidas["calendario"] = saidas["calendario"].merge(regional, on="regiao", validate="many_to_one")
    # Só publica depois que todos os grupos foram ajustados com sucesso.
    hashes = gravar_parquets(saidas, destino)
    resumo = montar_resumo(
        fontes=fontes, auditoria=auditoria, resumos=resumos, hashes=hashes, hash_entrada_modelo=hash_entrada(banco),
        hash_auxiliares=hashlib.sha256(b"".join(auxiliares[n].tobytes() for n in AUXILIARES)).hexdigest())
    gravar_resumo(resumo, destino)
    for grupo, r in resumos.items():
        print(grupo, json.dumps({k: round(v, 3) for k, v in r["media_simples_regioes"].items() if k.startswith("mae")}))
    return resumo
