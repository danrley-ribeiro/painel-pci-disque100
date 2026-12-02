"""Resultado de cada hipótese e a leitura para a PCI, com todas as frases tiradas dos números calculados."""

from __future__ import annotations

from collections import Counter

from .constantes import (ALFA, ANOS, CRIANCAS, GRUPOS, HIPOTESES, IDOSOS, IMPLICACAO_PADRAO, IMPLICACOES,
                         MAXIMO_DESTAQUES, TODOS, Z_DESTAQUE)


def dec(valor, casas):
    """Número no formato brasileiro (vírgula decimal)."""
    return f"{float(valor):.{casas}f}".replace(".", ",")


def pct(valor, casas=1):
    return dec(valor, casas) + "%"


def p_texto(p):
    return "<0,001" if p < 0.001 else dec(p, 3)


def direcao_concentracao(concentracao):
    """Em quantos anos a concentração municipal foi maior entre idosos, por indicador (Gini, HHI, top 5)."""
    indicadores = {"Gini": "indice_gini", "HHI": "indice_hhi", "top 5": "participacao_top_5_pct"}
    por_ano = {(r["ano"], r["grupo_etario"]): r for r in concentracao.to_dict(orient="records")}
    contagens = {}
    for nome, coluna in indicadores.items():
        comparaveis = [a for a in ANOS if por_ano.get((a, IDOSOS), {}).get(coluna) is not None
                       and por_ano.get((a, CRIANCAS), {}).get(coluna) is not None]
        maiores = sum(float(por_ano[(a, IDOSOS)][coluna]) > float(por_ano[(a, CRIANCAS)][coluna]) for a in comparaveis)
        contagens[nome] = (maiores, len(comparaveis))
    validos = [(m, t) for m, t in contagens.values() if t]
    if not validos:
        return "Sem denúncias suficientes para comparar a concentração municipal."
    partes = "; ".join(f"{nome} maior entre idosos em {m}/{t} anos" for nome, (m, t) in contagens.items())
    if all(m == t for m, t in validos):
        return f"A concentração municipal é consistentemente maior entre idosos: {partes}."
    if all(m == 0 for m, _ in validos):
        return f"A concentração municipal é consistentemente maior entre crianças e adolescentes: {partes}."
    return f"A direção da concentração municipal não é consistente entre anos e indicadores: {partes}."


def _direcional(dim, recorte, frequencias, concentracao):
    if dim == "territorio":
        if recorte == TODOS:
            return direcao_concentracao(concentracao)
        return "A concentração (top 5, Gini, HHI) foi calculada para todas as denúncias, não para o recorte penal."
    if dim not in ("violencia_sexual", "cenario_domicilio_vs_via_publica"):
        return ""
    por_grupo = {g: Counter() for g in GRUPOS}
    for f in frequencias:
        if f["recorte"] == recorte and f["dimensao"] == dim and f["tipo_contagem"] == "denuncia_unica":
            por_grupo[f["grupo_etario"]][f["categoria"]] += int(f["quantidade"])
    totais = {g: sum(por_grupo[g].values()) for g in GRUPOS}
    parte = lambda g, cat: 100 * por_grupo[g].get(cat, 0) / totais[g] if totais[g] else 0.0  # noqa: E731
    if dim == "violencia_sexual":
        maior, menor = (CRIANCAS, IDOSOS) if parte(CRIANCAS, "Sim") >= parte(IDOSOS, "Sim") else (IDOSOS, CRIANCAS)
        return (f"Maior participação da classificação sexual entre {maior.lower()}: {pct(parte(maior, 'Sim'), 2)} "
                f"contra {pct(parte(menor, 'Sim'), 2)} entre {menor.lower()}; conta as denúncias com ao menos uma "
                "violação de natureza sexual.")
    return (f"Entre as denúncias classificadas como domicílio ou via pública, domicílio: "
            f"{pct(parte(CRIANCAS, 'Domicílio'))} crianças e {pct(parte(IDOSOS, 'Domicílio'))} idosos; "
            f"via pública: {pct(parte(CRIANCAS, 'Via pública'))} crianças e {pct(parte(IDOSOS, 'Via pública'))} idosos.")


def sintetizar(testes, residuos, frequencias, concentracao):
    """Uma linha por teste: situação da hipótese, resultado, células de destaque e leitura para a PCI."""
    nulas = {h["dimensao"]: h["hipotese_nula"] for h in HIPOTESES}
    saida = []
    for t in testes:
        dim, recorte, p, v = t["dimensao"], t["recorte"], t.get("p_holm"), t.get("v_cramer")
        if p is None:
            situacao, resultado = "Não testável", "Não houve dados válidos suficientes para avaliar a hipótese."
        elif p < ALFA:
            situacao = "Sustentada"
            resultado = (f"A distribuição difere entre os grupos após ajuste de Holm (p ajustado = {p_texto(p)}; "
                         f"V de Cramér = {dec(v, 3)}).")
        else:
            situacao = "Não sustentada"
            resultado = (f"Não há evidência suficiente de diferença após ajuste de Holm (p ajustado = {p_texto(p)}; "
                         f"V de Cramér = {dec(v, 3)}).")
        if dim == "emergencial" and p is not None:
            resultado += (f" Cobertura do campo: {pct(t['pct_valido_criancas'] or 0)} das denúncias de crianças e "
                          f"{pct(t['pct_valido_idosos'] or 0)} das de idosos.")
        destaques = sorted((r for r in residuos if r["dimensao"] == dim and r["recorte"] == recorte
                            and r["residuo_padronizado_ajustado"] is not None
                            and abs(r["residuo_padronizado_ajustado"]) >= Z_DESTAQUE),
                           key=lambda r: abs(r["residuo_padronizado_ajustado"]), reverse=True)
        celulas = "; ".join(f"{r['grupo_etario']}: {r['categoria']} (z = {dec(r['residuo_padronizado_ajustado'], 2)})"
                            for r in destaques[:MAXIMO_DESTAQUES]) or f"Nenhuma célula ultrapassou |z| = {dec(Z_DESTAQUE, 2)}."
        saida.append({"recorte": recorte, "dimensao": dim, "hipotese_nula": nulas[dim], "situacao": situacao,
                      "resultado": resultado, "resultado_direcional": _direcional(dim, recorte, frequencias, concentracao),
                      "p_holm": p, "v_cramer": v, "celulas_destaque": celulas,
                      "leitura_pci": IMPLICACOES.get(dim, IMPLICACAO_PADRAO),
                      "limitacao": "Associação observacional em denúncias registradas; não demonstra causalidade "
                                   "nem prevalência real."})
    return saida
