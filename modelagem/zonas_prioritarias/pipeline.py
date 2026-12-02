"""Execução ponta a ponta: features, escolha de K, zonas, prioridade, estabilidade e gravação."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.metrics import adjusted_rand_score

from .avaliacao import avaliar_k, escolher_k
from .comparacao import comparar
from .constantes import ANOS, K_CANDIDATOS, LIMITE_MINUTOS
from .contrato import gravar_parquets, gravar_resumo, montar_resumo
from .dados import ler_features, matriz_casos
from .modelo import agrupar, desprojetar, projetar_km, silhouette, taxa_suavizada
from .prioridade import classificar, ordenar, perfil, referencias


def _pesos(casos, exposicao):
    taxa = taxa_suavizada(casos, exposicao)
    return taxa, taxa / taxa.mean()


def _prioridade_municipal(municipal, rotulos, casos, anos):
    zonas = classificar(perfil(municipal, rotulos, casos, anos), *referencias(municipal, casos, anos))
    return pd.Series(rotulos).map(zonas.set_index("zona_rotulo")["prioridade"]).to_numpy()


def executar(banco, destino):
    municipal, casos, exposicao, fontes = ler_features(banco)
    matriz = matriz_casos(municipal, casos)
    alvo = municipal["populacao_alvo"].to_numpy(float)
    xy, (lat0, lon0) = projetar_km(municipal["lat"], municipal["lon"])

    casos_periodo = matriz[list(ANOS)].sum(axis=1).to_numpy()
    taxa, pesos = _pesos(casos_periodo, alvo * len(ANOS))
    pesos_ano = {a: _pesos(matriz[a].to_numpy(), alvo * exposicao[a])[1] for a in ANOS}

    selecao, rotulos_ano = avaliar_k(xy, pesos, pesos_ano, K_CANDIDATOS)
    k, criterio_k = escolher_k(selecao)
    selecao["selecionado"] = selecao["k"].eq(k)
    rotulos, centros = agrupar(xy, pesos, k)
    # Robustez ao K: os municípios de prioridade Alta mudam se o número de zonas mudar?
    alta = {kk: set(municipal["cod_ibge"][_prioridade_municipal(
        municipal, agrupar(xy, pesos, kk)[0], casos_periodo, len(ANOS)) == "Alta"]) for kk in K_CANDIDATOS}
    selecao["municipios_alta"] = selecao["k"].map({kk: len(s) for kk, s in alta.items()})
    selecao["jaccard_alta_k_escolhido"] = selecao["k"].map(
        {kk: len(s & alta[k]) / len(s | alta[k]) if s | alta[k] else 1.0 for kk, s in alta.items()})
    amostras, sil, sil_p = silhouette(xy, rotulos, pesos)

    taxa_estadual, minutos_estadual = referencias(municipal, casos_periodo, len(ANOS))
    zonas = ordenar(classificar(perfil(municipal, rotulos, casos_periodo, len(ANOS)), taxa_estadual, minutos_estadual))
    zonas.insert(0, "zona", np.arange(1, k + 1))
    zonas["zona_nome"] = "Zona " + zonas["zona"].astype(str) + " – " + zonas["polo"]
    mapa = dict(zip(zonas["zona_rotulo"], zonas["zona"]))
    zona = pd.Series(rotulos).map(mapa).to_numpy()
    centro_lat, centro_lon = desprojetar(centros, lat0, lon0)
    zonas["centro_lat"] = zonas["zona_rotulo"].map(dict(enumerate(centro_lat)))
    zonas["centro_lon"] = zonas["zona_rotulo"].map(dict(enumerate(centro_lon)))
    zonas["silhouette_media"] = zonas["zona"].map(pd.Series(amostras).groupby(zona).mean())

    # Mesma zona, ano a ano: a prioridade se repete com os casos de cada ano?
    anos_dados = sorted(a for a in matriz.columns if a >= ANOS[0])
    anual = []
    for a in anos_dados:
        perfil_ano = classificar(perfil(municipal, rotulos, matriz[a].to_numpy(), exposicao[a]),
                                 *referencias(municipal, matriz[a].to_numpy(), exposicao[a]))
        perfil_ano["ano"] = int(a)
        perfil_ano["ano_completo"] = exposicao[a] == 1
        perfil_ano["uso"] = "periodo" if a in ANOS else "conferencia"
        anual.append(perfil_ano)
    anual = pd.concat(anual, ignore_index=True)
    anual["zona"] = anual["zona_rotulo"].map(mapa)
    anual = anual.merge(zonas[["zona", "zona_nome", "prioridade"]].rename(columns={"prioridade": "prioridade_periodo"}),
                        on="zona", validate="many_to_one")
    anual = anual[["zona", "zona_nome", "ano", "ano_completo", "uso", "casos", "taxa_100mil", "razao_taxa_estadual",
                   "minutos_medio_por_caso", "razao_tempo_estadual", "pct_casos_acima_60min", "prioridade",
                   "prioridade_periodo"]].sort_values(["zona", "ano"]).reset_index(drop=True)
    no_periodo = anual[anual["uso"].eq("periodo")]
    zonas["anos_mesma_prioridade"] = zonas["zona"].map(
        no_periodo.assign(igual=no_periodo["prioridade"].eq(no_periodo["prioridade_periodo"])).groupby("zona")["igual"].sum())
    zonas["anos_taxa_acima_estadual"] = zonas["zona"].map(
        no_periodo.assign(acima=no_periodo["razao_taxa_estadual"].gt(1)).groupby("zona")["acima"].sum())
    conferencia_df = anual[anual["uso"].eq("conferencia")]
    conferencia = {}
    if not conferencia_df.empty:
        ano_conf = int(conferencia_df["ano"].max())
        conf = conferencia_df[conferencia_df["ano"].eq(ano_conf)].set_index("zona")
        zonas["razao_taxa_conferencia"] = zonas["zona"].map(conf["razao_taxa_estadual"])
        zonas["prioridade_conferencia"] = zonas["zona"].map(conf["prioridade"])
        conferencia = {"ano": ano_conf, "exposicao_anos": exposicao[ano_conf],
                       "zonas_mesma_prioridade": int(zonas["prioridade_conferencia"].eq(zonas["prioridade"]).sum()),
                       "zonas_alta_mantidas": int((zonas["prioridade"].eq("Alta") & zonas["prioridade_conferencia"].eq("Alta")).sum()),
                       "zonas_alta": int(zonas["prioridade"].eq("Alta").sum())}

    # Zonas refeitas com a taxa de cada ano: as fronteiras e a prioridade municipal se mantêm?
    prioridade_mun = pd.Series(zona).map(zonas.set_index("zona")["prioridade"]).to_numpy()
    estabilidade = []
    for a in ANOS:
        rot_a = rotulos_ano[k][a]
        prio_a = _prioridade_municipal(municipal, rot_a, matriz[a].to_numpy(), exposicao[a])
        estabilidade.append({"ano": int(a), "k": k, "ari_zonas_periodo": float(adjusted_rand_score(rotulos, rot_a)),
                             "silhouette_ano": silhouette(xy, rot_a, pesos_ano[a])[1],
                             "concordancia_prioridade_municipal": float(np.mean(prio_a == prioridade_mun)),
                             "municipios_alta_ano": int((prio_a == "Alta").sum())})
    estabilidade = pd.DataFrame(estabilidade)
    estabilidade["ari_ano_anterior"] = [np.nan] + [
        float(adjusted_rand_score(rotulos_ano[k][a], rotulos_ano[k][b])) for a, b in zip(ANOS, ANOS[1:])]

    matriz_c = matriz_casos(municipal, casos, "casos_criancas")[list(ANOS)].sum(axis=1).to_numpy()
    matriz_i = matriz_casos(municipal, casos, "casos_idosos")[list(ANOS)].sum(axis=1).to_numpy()
    municipios = municipal.assign(
        zona=zona, casos_periodo=casos_periodo.astype(int), casos_criancas_adolescentes=matriz_c.astype(int),
        casos_idosos=matriz_i.astype(int), taxa_bruta_100mil=casos_periodo / (alvo * len(ANOS)) * 1e5,
        taxa_suavizada_100mil=taxa, peso_agrupamento=pesos, silhouette=amostras)
    if conferencia:
        municipios["casos_conferencia"] = matriz[conferencia["ano"]].to_numpy().astype(int)
    municipios = municipios.merge(zonas[["zona", "zona_nome", "prioridade"]].rename(columns={"prioridade": "prioridade_zona"}),
                                  on="zona", validate="many_to_one")
    municipios["acima_60min_osrm"] = municipios["minutos"].gt(LIMITE_MINUTOS)
    municipios["taxa_acima_estadual"] = municipios["taxa_suavizada_100mil"].gt(taxa_estadual)
    municipios["municipio_foco"] = municipios["acima_60min_osrm"] & municipios["taxa_acima_estadual"]
    municipios = municipios.drop(columns="periodo_anatel").sort_values(["zona", "cod_ibge"]).reset_index(drop=True)
    zonas["municipios_foco"] = zonas["zona"].map(municipios.groupby("zona")["municipio_foco"].sum())
    zonas = zonas.drop(columns="zona_rotulo")
    zonas = zonas[["zona", "zona_nome", "polo", "prioridade", "quadrante", "indice_prioridade"]
                  + [c for c in zonas.columns if c not in {"zona", "zona_nome", "polo", "prioridade", "quadrante", "indice_prioridade"}]]

    if municipios["cod_ibge"].duplicated().any() or len(municipios) != len(municipal):
        raise ValueError("Cada município deve estar em exatamente uma zona")
    if int(zonas["casos"].sum()) != int(casos_periodo.sum()):
        raise ValueError("A soma dos casos das zonas difere da soma municipal")

    comparacao = comparar(xy, pesos, pesos_ano, taxa, casos_periodo, rotulos_ano)
    saidas = {"zonas": zonas, "municipios": municipios, "anual": anual, "estabilidade": estabilidade,
              "selecao_k": selecao, "comparacao_metodos": comparacao}
    hashes = gravar_parquets(saidas, destino)
    escolhido = selecao[selecao["selecionado"]].iloc[0]
    metricas = {
        "k": k, "silhouette": sil, "silhouette_ponderada": sil_p,
        "ari_min_anos": float(escolhido["ari_min_anos"]), "ari_medio_anos": float(escolhido["ari_medio_anos"]),
        "ari_anos_consecutivos": float(escolhido["ari_anos_consecutivos"]), "ari_bootstrap": float(escolhido["ari_bootstrap"]),
        "concordancia_prioridade_municipal_media": float(estabilidade["concordancia_prioridade_municipal"].mean()),
        "k_maior_silhouette": int(selecao.loc[selecao["silhouette"].idxmax(), "k"]),
        "silhouette_maxima": float(selecao["silhouette"].max()),
        "correlacao_spearman_taxa_municipal_entre_anos": float(
            pd.DataFrame({a: _pesos(matriz[a].to_numpy(), alvo * exposicao[a])[0] for a in ANOS})
            .corr(method="spearman").to_numpy()[np.triu_indices(len(ANOS), 1)].mean()),
        "leitura_silhouette": "0,26 a 0,50: estrutura fraca; 0,51 a 0,70: razoável (Kaufman e Rousseeuw)",
    }
    refs = {"taxa_100mil_ano": taxa_estadual, "minutos_medio_por_caso": minutos_estadual,
            "casos_periodo": int(casos_periodo.sum()), "populacao_alvo": int(round(alvo.sum()))}
    resumo_zonas = json.loads(zonas[["zona", "zona_nome", "prioridade", "municipios", "casos", "razao_taxa_estadual",
                                     "minutos_medio_por_caso", "anos_mesma_prioridade"]].to_json(orient="records", force_ascii=False))
    resumo = montar_resumo(fontes=fontes, k=k, criterio_k=criterio_k, metricas=metricas, referencias=refs,
                           conferencia=conferencia, selecao=json.loads(selecao.to_json(orient="records")),
                           comparacao=json.loads(comparacao[comparacao["melhor_por_grupos"]].to_json(orient="records", force_ascii=False)),
                           configuracoes=comparacao["metodo"].value_counts().to_dict(),
                           zonas=resumo_zonas, hashes=hashes)
    gravar_resumo(resumo, destino)
    print(json.dumps({c: (round(v, 3) if isinstance(v, float) else v) for c, v in metricas.items()
                      if not isinstance(v, str)}, ensure_ascii=False))
    print(zonas[["zona_nome", "prioridade", "municipios", "razao_taxa_estadual", "minutos_medio_por_caso",
                 "anos_mesma_prioridade"]].round(2).to_string(index=False))
    return resumo
