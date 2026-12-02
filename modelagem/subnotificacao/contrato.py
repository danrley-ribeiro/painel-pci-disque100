"""Contrato de saída do indício de subnotificação (versão 1): arquivos em `data/processed` e relatório JSON."""

from __future__ import annotations

import hashlib
import json
from importlib.metadata import version

from .constantes import (ALFA, ANOS, CREDIBILIDADE, FATOR_INDICIO, FORMULA_CANAL, FORMULA_PROPORCAO, FORMULA_PROPORCAO_CONEXIS,
                         FORMULA_REPLICACAO, FRACAO_15_A_17, PROB_INDICIO, PUBLICOS)

VERSAO_CONTRATO = 1
ARQUIVO_METRICAS = "sc_subnotificacao_metricas.json"
ARQUIVOS = {
    "municipios": "sc_subnotificacao_municipios.parquet",
    "anual": "sc_subnotificacao_anual.parquet",
    "efeitos": "sc_subnotificacao_efeitos.parquet",
    "cruzamento_zonas": "sc_subnotificacao_cruzamento_zonas.parquet",
}

REGRA = {
    "proporcao": "p = SINAN / (SINAN + Disque 100) no município e público, somando 2021 a 2025; equivale à razão "
                 "R = SINAN / Disque 100 = p / (1 - p) e não explode quando o Disque 100 é zero",
    "suavizacao": "Bayes empírico beta-binomial por público: prior Beta(alfa, beta) por máxima verossimilhança com os "
                  "295 municípios; p suavizada = (SINAN + alfa) / (SINAN + Disque 100 + alfa + beta)",
    "referencia": "média do prior, alfa / (alfa + beta): a proporção do município típico do estado",
    "indicio": f"'Saúde abaixo do esperado' se P(R < R_referência / {FATOR_INDICIO:g} | dados) >= {PROB_INDICIO:g}; "
               f"'Disque 100 abaixo do esperado' se P(R > R_referência x {FATOR_INDICIO:g} | dados) >= "
               f"{PROB_INDICIO:g}; senão 'sem indício'. R = SINAN / Disque 100. O limite de tamanho evita que "
               "desvios pequenos virem indício nos municípios grandes, onde a incerteza é mínima",
    "registro_baixo_dois_canais": f"(SINAN + Disque 100) por habitante do público suavizado por Poisson-gama; "
                                  f"marcado se P(taxa < taxa do município típico / {FATOR_INDICIO:g}) >= "
                                  f"{PROB_INDICIO:g}",
    "indicio_subnotificacao": "verdadeiro se houver indício em qualquer sentido ou registro baixo nos dois canais",
    "intervalo": f"intervalo de credibilidade de {CREDIBILIDADE:.0%} da proporção (quantis da Beta a posteriori)",
}


def gravar_parquets(saidas, destino):
    destino.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for chave, df in saidas.items():
        caminho = destino / ARQUIVOS[chave]
        df.to_parquet(caminho, index=False)
        hashes[caminho.name] = hashlib.sha256(caminho.read_bytes()).hexdigest()
    return hashes


def gravar_resumo(resumo, destino):
    (destino / ARQUIVO_METRICAS).write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def montar_resumo(*, fontes, parametros, totais, principais, colinearidade, cruzamento, referencia_34, hashes):
    return {
        "issue": 54, "origem": "feedback da banca na #34 (itens 2 e 3)", "versao_contrato": VERSAO_CONTRATO, "situacao": "gerada",
        "tipo_modelo_saida": "Indicador por Bayes empírico (beta-binomial e Poisson-gama) e regressões de associação "
                             "(binomial e binomial negativa com erro agrupado por município); não é previsão",
        "objetivo": "Apontar onde as notificações da Saúde (SINAN) e as denúncias do Disque 100 divergem, indício de "
                    "subnotificação, e testar se tempo de estrada e telefonia explicam o indício de forma diferente "
                    "em crianças e em idosos",
        "unidade": "município (295) x público; regressões em município x ano",
        "periodo": f"{ANOS[0]} a {ANOS[-1]} (anos completos nas duas fontes; 2026 fora)",
        "bases": {
            "sinan": "tabnet_dive.notificacoes, tipo_violencia = 'total' (todas as violências notificadas), município "
                     "de residência; crianças = criança (0 a 11) + adolescente (12 a 17); idosos = 60+",
            "disque100": "disque100.registros_sc: denúncias únicas com grão confiável, todas as violações, município "
                         "do fato; is_crianca / is_idoso",
            "disque100_pericial": "disque100.fato_denuncias (recorte pericial da #46), usado na replicação do IRR",
            "populacao": f"ibge.populacao_faixa_etaria (Censo 2022) x ibge.populacao_anual; crianças = 0 a 14 + "
                         f"{FRACAO_15_A_17:g} x 15 a 19; 2023 = média de 2022 e 2024",
            "tempo_estrada": "osrm.matriz_tempo, partida da sede, PCI mais rápida (mesma medida do IRR da #10)",
            "telefonia": f"anatel_cobertura.cobertura_municipio ({fontes['periodo_anatel']}): moradores com 4G/5G; "
                         "conexis_antenas.cobertura_municipio: antenas por 10 mil hab. (sensibilidade)",
            "zonas": "sc_zonas_prioritarias_municipios.parquet (#32)",
        },
        "integracoes": fontes,
        "regra_indicio": REGRA,
        "parametros_por_publico": parametros,
        "totais": totais,
        "modelos": {
            "proporcao_sinan": FORMULA_PROPORCAO, "proporcao_sinan_conexis": FORMULA_PROPORCAO_CONEXIS,
            "canal_sinan_e_canal_disque100": FORMULA_CANAL + " (offset: log da população do público)",
            "replicacao_irr": FORMULA_REPLICACAO + " (offset: log da população do público)",
            "teste_entre_publicos": "mesma fórmula com todos os termos interagidos com o público; o p da interação "
                                    "é o teste de Wald de efeitos iguais em crianças e idosos",
            "erro_padrao": "agrupado por município (5 anos por município); a replicação também com o erro do modelo",
            "alfa": ALFA,
        },
        "resultados_principais": principais,
        "referencia_irr_34": referencia_34,
        "colinearidade": colinearidade,
        "cruzamento_zonas": cruzamento,
        "ressalvas": [
            "Nenhum dos dois canais é o total de casos: os dois são piso da violência. O indício aponta divergência "
            "entre os canais, não o número de casos que faltam",
            "O SINAN registra o município de residência da vítima; o Disque 100, o município do fato",
            "O SINAN conta notificações de todas as violências atendidas na Saúde; o Disque 100, denúncias. Uma "
            "denúncia pode ter vítimas de mais de um público e conta nos dois",
            "O Disque 100 quadruplicou de 2021 a 2025 por mudança de registro; os modelos têm efeito fixo de ano e o "
            "indício usa o período somado",
            "Coeficientes são associação entre municípios, não efeito causal da distância ou da telefonia",
        ],
        "publicos": {p: v["rotulo"] for p, v in PUBLICOS.items()},
        "sha256_saidas": hashes,
        "versoes": {p: version(p) for p in ("statsmodels", "scipy", "pandas", "numpy", "duckdb", "pyarrow")},
    }
