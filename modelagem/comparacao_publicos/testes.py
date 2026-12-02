"""Denúncia única por grupo, qui-quadrado 2×k com agregação de categorias raras, V de Cramér, resíduos e Holm."""

from __future__ import annotations

import math
from collections import Counter, defaultdict

import polars as pl
from scipy.stats import chi2_contingency

from .._compartilhado import texto_limpo
from .constantes import CRIANCAS, DIMENSOES, ESPERADO_MINIMO, GRUPOS, IDOSOS, RECORTE_PENAL, RECORTES, Z_DESTAQUE


def valor_da_denuncia(dim, valores):
    """Valor de uma dimensão na denúncia a partir das suas violações.

    A classificação sexual marca "Sim" quando ao menos uma violação da denúncia é sexual (a moda esconderia a
    violência sexual registrada junto com outras violações). As demais dimensões usam a moda, com desempate
    alfabético para ser reproduzível.
    """
    if not valores:
        return ""
    if dim == "violencia_sexual":
        return "Sim" if "Sim" in valores else "Não"
    contagem = Counter(valores)
    return sorted(contagem, key=lambda x: (-contagem[x], x))[0]


def agrupar_denuncias(registros):
    """Uma linha por denúncia e grupo, com o valor de cada dimensão no total e só nas violações com indício penal."""
    acumulado = {}
    grupos_por_denuncia = defaultdict(set)
    for linha in registros.iter_rows(named=True):
        ano = int(linha["ano"])
        denuncia = f"{ano}:{texto_limpo(linha.get('id_denuncia')) or 'sem_id:' + str(linha['id_fato'])}"
        grupo = linha["grupo_etario"]
        grupos_por_denuncia[denuncia].add(grupo)
        item = acumulado.setdefault((denuncia, grupo), {
            "id_denuncia": denuncia, "grupo_etario": grupo, "ano": ano, "cod_ibge": linha["cod_ibge"],
            "valores": {d: [] for d in DIMENSOES}, "valores_penais": {d: [] for d in DIMENSOES},
            "indicio_penal": False, "n_registros": 0})
        item["n_registros"] += 1
        penal = linha["indicio_penal"] == 1
        item["indicio_penal"] = item["indicio_penal"] or penal
        for dim in DIMENSOES:
            valor = linha.get(dim)
            if valor:
                item["valores"][dim].append(valor)
                if penal:
                    item["valores_penais"][dim].append(valor)
    denuncias = []
    for item in acumulado.values():
        registro = {k: v for k, v in item.items() if k not in ("valores", "valores_penais")}
        for dim in DIMENSOES:
            registro[dim] = valor_da_denuncia(dim, item["valores"][dim])
            registro[f"{dim}_penal"] = valor_da_denuncia(dim, item["valores_penais"][dim])
        denuncias.append(registro)
    mistas = sum(len(g) > 1 for g in grupos_por_denuncia.values())
    return denuncias, mistas


def p_holm(valores):
    """Holm step-down; valores None (teste não feito) ficam de fora do número de comparações."""
    indices = sorted((i for i, p in enumerate(valores) if p is not None and math.isfinite(p)),
                     key=lambda i: float(valores[i]))
    saida = [None] * len(valores)
    anterior, m = 0.0, len(indices)
    for pos, idx in enumerate(indices):
        anterior = max(anterior, min(1.0, (m - pos) * float(valores[idx])))
        saida[idx] = anterior
    return saida


def _agrupamentos(contagem):
    """Categorias do teste: as raras (frequência conjunta abaixo da que garante esperado mínimo) viram 'Outros'."""
    categorias = sorted(set(contagem[CRIANCAS]) | set(contagem[IDOSOS]))
    n_c, n_i = sum(contagem[CRIANCAS].values()), sum(contagem[IDOSOS].values())
    if len(categorias) < 2 or not n_c or not n_i:
        return [], set(), None
    limite = math.ceil(ESPERADO_MINIMO / (min(n_c, n_i) / (n_c + n_i)))
    raras = {c for c in categorias if contagem[CRIANCAS][c] + contagem[IDOSOS][c] < limite}
    grupos = [(c,) for c in categorias if c not in raras]
    if raras:
        grupos.append(tuple(sorted(raras)))
    return grupos, raras, limite


def _residuos(matriz, esperado, categorias, base):
    total_linha = [sum(r) for r in matriz]
    total_coluna = [matriz[0][j] + matriz[1][j] for j in range(len(categorias))]
    total = sum(total_linha)
    linhas = []
    for i, grupo in enumerate(GRUPOS):
        for j, categoria in enumerate(categorias):
            obs, exp = matriz[i][j], float(esperado[i][j])
            denom = math.sqrt(exp * (1 - total_linha[i] / total) * (1 - total_coluna[j] / total)) if total else 0
            ajustado = (obs - exp) / denom if denom > 0 else None
            linhas.append({**base, "categoria": categoria, "grupo_etario": grupo, "observado": int(obs),
                           "esperado": exp, "residuo_pearson": (obs - exp) / math.sqrt(exp) if exp > 0 else None,
                           "residuo_padronizado_ajustado": ajustado,
                           "destaque": bool(ajustado is not None and abs(ajustado) >= Z_DESTAQUE)})
    return linhas


def testar_dimensoes(denuncias, registros):
    """Testes, resíduos e frequências por recorte e dimensão; p-valores ajustados por Holm no fim."""
    testes, residuos, frequencias = [], [], []
    for recorte in RECORTES:
        penal = recorte == RECORTE_PENAL
        subset = [d for d in denuncias if d["indicio_penal"]] if penal else list(denuncias)
        # Denúncia com vítimas dos dois grupos sai dos testes para as amostras serem independentes.
        grupos_por_id = defaultdict(set)
        for d in subset:
            grupos_por_id[d["id_denuncia"]].add(d["grupo_etario"])
        mistas = {i for i, g in grupos_por_id.items() if len(g) > 1}
        subset = [d for d in subset if d["id_denuncia"] not in mistas]
        total_por_grupo = {g: sum(d["grupo_etario"] == g for d in subset) for g in GRUPOS}
        violacoes = registros.filter(pl.col("indicio_penal") == 1) if penal else registros
        for dim, rotulo in DIMENSOES.items():
            coluna = f"{dim}_penal" if penal else dim
            contagem = {g: Counter() for g in GRUPOS}
            sem_valor = {g: 0 for g in GRUPOS}
            for d in subset:
                if d[coluna]:
                    contagem[d["grupo_etario"]][d[coluna]] += 1
                else:
                    sem_valor[d["grupo_etario"]] += 1
            for grupo in GRUPOS:
                validas = sum(contagem[grupo].values())
                for categoria, n in contagem[grupo].items():
                    frequencias.append({"recorte": recorte, "dimensao": dim, "categoria": categoria,
                                        "grupo_etario": grupo, "tipo_contagem": "denuncia_unica",
                                        "quantidade": n, "percentual_validas": 100 * n / validas if validas else None})
            for row in violacoes.group_by("grupo_etario", dim).agg(pl.len().alias("n")).iter_rows(named=True):
                frequencias.append({"recorte": recorte, "dimensao": dim, "categoria": row[dim] or "Não informado",
                                    "grupo_etario": row["grupo_etario"], "tipo_contagem": "registro_de_violacao",
                                    "quantidade": row["n"], "percentual_validas": None})

            n_c, n_i = sum(contagem[CRIANCAS].values()), sum(contagem[IDOSOS].values())
            agrupamentos, raras, limite = _agrupamentos(contagem)
            teste = {"recorte": recorte, "dimensao": dim, "rotulo": rotulo, "n_criancas": n_c, "n_idosos": n_i,
                     "n_total_criancas": total_por_grupo[CRIANCAS], "n_total_idosos": total_por_grupo[IDOSOS],
                     "pct_valido_criancas": 100 * n_c / total_por_grupo[CRIANCAS] if total_por_grupo[CRIANCAS] else None,
                     "pct_valido_idosos": 100 * n_i / total_por_grupo[IDOSOS] if total_por_grupo[IDOSOS] else None,
                     "n_sem_valor_criancas": sem_valor[CRIANCAS], "n_sem_valor_idosos": sem_valor[IDOSOS],
                     "n_mistas_excluidas": len(mistas),
                     "categorias_originais": len(set(contagem[CRIANCAS]) | set(contagem[IDOSOS])),
                     "categorias_raras_agregadas": len(raras), "categorias_teste": len(agrupamentos),
                     "limite_agregacao": limite, "qui2": None, "gl": None, "p_valor": None, "v_cramer": None,
                     "min_esperado": None}
            # Com menos de duas categorias depois da agregação não há tabela 2×k (o V de Cramér dividiria por zero).
            if len(agrupamentos) < 2:
                testes.append({**teste, "observacao": "Dados válidos insuficientes para teste 2×k."})
                continue
            categorias = [g[0] if len(g) == 1 else "Outros (categorias raras)" for g in agrupamentos]
            matriz = [[sum(contagem[g][c] for c in grupo_cat) for grupo_cat in agrupamentos] for g in GRUPOS]
            qui2, p, gl, esperado = chi2_contingency(matriz, correction=False)
            n = sum(map(sum, matriz))
            testes.append({**teste, "qui2": float(qui2), "gl": int(gl), "p_valor": float(p),
                           "v_cramer": math.sqrt(qui2 / (n * min(len(GRUPOS) - 1, len(categorias) - 1))),
                           "min_esperado": float(esperado.min()),
                           "observacao": "Categorias raras agrupadas no teste; as frequências completas estão na "
                                         "tabela descritiva."})
            residuos += _residuos(matriz, esperado, categorias, {"recorte": recorte, "dimensao": dim})
    for item, ajustado in zip(testes, p_holm([t["p_valor"] for t in testes])):
        item["p_holm"] = ajustado
    frequencias.sort(key=lambda r: (r["recorte"], r["dimensao"], r["tipo_contagem"], r["grupo_etario"],
                                    str(r["categoria"])))
    return testes, residuos, frequencias
