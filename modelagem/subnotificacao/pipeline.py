"""Orquestra: dados -> razão suavizada e indício -> modelos por público -> cruzamento com as zonas -> saídas."""

from __future__ import annotations

import json

from . import contrato, cruzamento, dados, modelo, razao
from .constantes import ALFA, PUBLICOS


def _principais(efeitos):
    """Resumo legível dos efeitos com erro agrupado: estimativa, IC 95% e p por análise, público e termo."""
    e = efeitos[efeitos["erro_padrao"].eq("cluster_municipio")]
    saida = {}
    for (analise, termo), g in e.groupby(["analise", "termo"], sort=False):
        saida.setdefault(analise, {})[termo] = {
            r["publico"]: {"medida": r["medida"], "estimativa": r["estimativa"],
                           "ic95": [r["ic95_inf"], r["ic95_sup"]], "p_valor": r["p_valor"],
                           "significativo": bool(r["p_valor"] < ALFA)} for _, r in g.iterrows()}
    return saida


def _referencia_34(processados):
    """IRR publicado na #10/#34 (todos os públicos juntos), para comparar com a replicação por público."""
    caminho = processados / "sc_cenarios_metricas.json"
    if not caminho.is_file():
        return None
    coef = json.loads(caminho.read_text(encoding="utf-8"))["modelo_demanda"]["coeficientes"]
    t = next(c for c in coef if c["termo"] == "minutos_10")
    return {"irr": t["irr"], "ic95": [t["irr_ic95_inf"], t["irr_ic95_sup"]], "p_valor": t["p_valor"],
            "fonte": "sc_cenarios_metricas.json (modelo_demanda, termo minutos_10)"}


def executar(banco, processados):
    d = dados.ler(banco, processados)
    painel, municipios = d["painel"], d["municipios"]

    agregado = painel.groupby(["cod_ibge", "publico"], as_index=False, sort=False).agg(
        sinan=("sinan", "sum"), disque100=("disque100", "sum"), disque100_pericial=("disque100_pericial", "sum"),
        populacao_anos=("populacao", "sum"))
    indicio, parametros = razao.calcular(agregado)
    por_municipio = (indicio.merge(municipios[["cod_ibge", "municipio", "regiao", "populacao_2022", "minutos",
                                               "moradores_4g5g_pct", "cobertura_4g5g", "erbs_por_10mil_hab"]],
                                   on="cod_ibge", validate="many_to_one")
                     .merge(d["zonas"], on="cod_ibge", validate="many_to_one"))
    ordem = ["cod_ibge", "municipio", "regiao", "publico"]
    por_municipio = por_municipio[ordem + [c for c in por_municipio.columns if c not in ordem]].sort_values(
        ["publico", "cod_ibge"], ignore_index=True)

    df = modelo.montar(painel, municipios)
    efeitos = modelo.ajustar_todos(df)
    anual = painel.merge(municipios[["cod_ibge", "municipio", "regiao"]], on="cod_ibge").sort_values(
        ["publico", "cod_ibge", "ano"], ignore_index=True)

    totais = {p: {"sinan": int(g["sinan"].sum()), "disque100": int(g["disque100"].sum()),
                  "disque100_pericial": int(g["disque100_pericial"].sum()),
                  "por_ano": g.groupby("ano")[["sinan", "disque100"]].sum().astype(int).to_dict(orient="index")}
              for p, g in painel.groupby("publico")}
    saidas = {"municipios": por_municipio, "anual": anual, "efeitos": efeitos,
              "cruzamento_zonas": cruzamento.tabela(por_municipio)}
    hashes = contrato.gravar_parquets(saidas, processados)
    resumo = contrato.montar_resumo(
        fontes=d["fontes"], parametros=parametros, totais=totais, principais=_principais(efeitos),
        colinearidade=modelo.colinearidade(df), cruzamento=cruzamento.testes(por_municipio),
        referencia_34=_referencia_34(processados), hashes=hashes)
    contrato.gravar_resumo(resumo, processados)

    for publico in PUBLICOS:
        p = parametros[publico]
        print(f"{publico}: referência SINAN/Disque 100 = {p['razao_referencia']:.3f}; "
              f"indício em {p['municipios_com_indicio']} municípios {p['municipios_por_indicio']}")
    print(f"Saídas em {processados}: {', '.join(contrato.ARQUIVOS.values())}, {contrato.ARQUIVO_METRICAS}")
    return resumo
