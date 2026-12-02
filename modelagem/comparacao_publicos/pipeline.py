"""Orquestra: dados -> denúncias por grupo -> testes -> taxas e concentração -> síntese -> saídas."""

from __future__ import annotations

import pandas as pd

from .constantes import HIPOTESES
from .contrato import gravar_parquets, gravar_resumo, montar_resumo
from .dados import ler
from .sintese import sintetizar
from .taxas import concentracao_territorial, contar_denuncias
from .testes import agrupar_denuncias, testar_dimensoes


def executar(banco, destino):
    d = ler(banco)
    denuncias, mistas = agrupar_denuncias(d["registros"])
    testes, residuos, frequencias = testar_dimensoes(denuncias, d["registros"])
    taxas = contar_denuncias(d["registros"], d["denominadores"], d["codigos"])
    concentracao = concentracao_territorial(taxas, d["codigos"])
    sintese = sintetizar(testes, residuos, frequencias, concentracao)

    saidas = {"testes": pd.DataFrame(testes), "residuos": pd.DataFrame(residuos),
              "frequencias": pd.DataFrame(frequencias), "taxas": taxas, "concentracao": concentracao,
              "hipoteses": pd.DataFrame(HIPOTESES), "sintese": pd.DataFrame(sintese)}
    hashes = gravar_parquets(saidas, destino)
    estado = taxas[taxas["nivel"].eq("estado")]
    resumo = montar_resumo(
        fontes=d["fontes"], cobertura=d["cobertura"].to_dicts(), n_registros=d["registros"].height,
        n_denuncias=len(denuncias), n_mistas=mistas, testes=testes,
        taxas_estado=estado[["ano", "grupo_etario", "denuncias_unicas", "populacao_grupo", "taxa_100mil",
                             "taxa_indicio_penal_100mil"]].to_dict(orient="records"),
        concentracao=concentracao.to_dict(orient="records"), sintese=sintese, hashes=hashes)
    gravar_resumo(resumo, destino)
    for s in sintese:
        print(f"{s['recorte'][:20]:20} {s['dimensao']:34} {s['situacao']:15} {s['resultado_direcional'][:80]}")
    print(f"Saídas em {destino}: {', '.join(hashes)} e sc_comparacao_publicos_metricas.json")
    return resumo
