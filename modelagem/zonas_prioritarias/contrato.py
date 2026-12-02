"""Contrato de saída das zonas prioritárias (versão 1): arquivos em `data/processed` e relatório JSON."""

from __future__ import annotations

import hashlib
import json
from importlib.metadata import version

from .constantes import (ANOS, ARI_MINIMO, DBSCAN_EPS_KM, DBSCAN_MIN_SAMPLES, FRACAO_15_A_17, GRUPOS_MINIMOS,
                         HDBSCAN_MIN_CLUSTER_SIZE, HDBSCAN_MIN_SAMPLES, K_CANDIDATOS, LIMITE_MINUTOS, N_BOOTSTRAP,
                         N_INIT, SEMENTE)

VERSAO_CONTRATO = 1
ARQUIVO_METRICAS = "sc_zonas_prioritarias_metricas.json"
ARQUIVOS = {
    "zonas": "sc_zonas_prioritarias.parquet",
    "municipios": "sc_zonas_prioritarias_municipios.parquet",
    "anual": "sc_zonas_prioritarias_anual.parquet",
    "estabilidade": "sc_zonas_prioritarias_estabilidade.parquet",
    "selecao_k": "sc_zonas_prioritarias_selecao_k.parquet",
    "comparacao_metodos": "sc_zonas_prioritarias_comparacao_metodos.parquet",
}


def gravar_parquets(saidas, destino):
    """Grava cada saída em Parquet e devolve o SHA-256 de cada arquivo."""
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


def montar_resumo(*, fontes, k, criterio_k, metricas, referencias, conferencia, selecao, comparacao, configuracoes,
                  zonas, hashes):
    """Relatório JSON: tipo de modelo, bases, parâmetros, escolha de K, coesão, estabilidade e hashes."""
    return {
        "issue": 32, "versao_contrato": VERSAO_CONTRATO, "situacao": "gerada",
        "tipo_modelo_saida": "Agrupamento (clusterização não supervisionada): K-Means espacial sobre o centroide dos municípios, ponderado pela taxa de casos; a prioridade da zona é uma regra derivada (taxa x tempo de estrada), não um classificador treinado",
        "objetivo": "Zonas prioritárias de demanda de crianças, adolescentes e idosos para orientar as rotas das Unidades Móveis",
        "unidade": "municipio (295); denúncias únicas periciais por município e ano",
        "bases_avaliacao": {
            "base_principal": "disque100.fato_denuncias (recorte pericial da #46: crianças, adolescentes e idosos; integridade física/tortura e crimes sexuais): casos por município e ano",
            "coordenadas": "geo.dim_municipios (centroide do polígono municipal; a base não tem coordenada da ocorrência) e regiões intermediárias",
            "populacao": f"ibge.populacao_faixa_etaria ({fontes['ano_populacao']}): 0 a 14 anos + {FRACAO_15_A_17:g} x 15 a 19 anos (aproxima 0 a 17) + 60 anos ou mais; populacao_2022 da geo.dim_municipios para o total",
            "tempo_estrada": "osrm.tempo_pci: minutos e km do centroide até a PCI mais rápida",
            "contexto_sem_efeito_no_modelo": f"anatel_cobertura.cobertura_municipio ({fontes['periodo_anatel']}): classe de cobertura 4G/5G no arquivo municipal",
            "testadas_e_descartadas": "DBSCAN ponderado pela taxa e HDBSCAN; grade completa e métricas em sc_zonas_prioritarias_comparacao_metodos.parquet e em comparacao_metodos"},
        "integracoes": fontes,
        "periodo": {"zonas": f"{ANOS[0]} a {ANOS[-1]} (anos completos)",
                    "conferencia_fora_do_periodo": conferencia.get("ano"),
                    "exposicao": "população-alvo x anos (Censo 2022 fixo); 2026 vale 0,5 por ter só o 1º semestre"},
        "metodo": {
            "features": "taxa de casos por 100 mil da população-alvo por ano (Bayes empírico global de Marshall), minutos e km OSRM até a PCI, população total e população-alvo",
            "agrupamento": "K-Means sobre os centroides projetados em km (equirretangular), sample_weight = taxa suavizada / média",
            "coesao": "silhouette em km (média simples e ponderada pelo peso do agrupamento)",
            "estabilidade": "ARI das zonas refeitas com a taxa de cada ano contra as do período; ARI entre anos consecutivos; ARI médio em bootstrap de municípios; concordância da prioridade municipal",
            "prioridade": "Matriz 2x2 por zona: Alta se a taxa supera a estadual e o tempo médio por caso supera o estadual; Média se só um dos dois; Baixa se nenhum. indice_prioridade = razão da taxa x razão do tempo, só para ordenar",
            "municipio_foco": f"taxa suavizada acima da estadual e mais de {LIMITE_MINUTOS} min até a PCI",
            "ressalvas": [
                "Casos somados por município: uma denúncia com vítimas em dois municípios conta nos dois; as razões usam a mesma soma no estado",
                "Denúncia registrada não equivale a violação confirmada nem a laudo",
                "O tempo do centroide até a PCI não é a rota da Unidade Móvel nem o deslocamento de cada morador",
                "A taxa municipal anual varia muito entre anos; a prioridade deve ser lida no nível da zona"]},
        "parametros": {"k_candidatos": list(K_CANDIDATOS), "k_escolhido": k, "criterio_k": criterio_k,
                       "ari_minimo": ARI_MINIMO, "n_init": N_INIT, "semente": SEMENTE, "n_bootstrap": N_BOOTSTRAP,
                       "limite_minutos": LIMITE_MINUTOS, "fracao_15_a_17": FRACAO_15_A_17},
        "referencias_estaduais": referencias,
        "metricas": metricas,
        "conferencia": conferencia,
        "selecao_k": selecao,
        "comparacao_metodos": {
            "arquivo": ARQUIVOS["comparacao_metodos"], "configuracoes": configuracoes,
            "grade": {"dbscan_eps_km": list(DBSCAN_EPS_KM), "dbscan_min_samples": list(DBSCAN_MIN_SAMPLES),
                      "hdbscan_min_cluster_size": list(HDBSCAN_MIN_CLUSTER_SIZE),
                      "hdbscan_min_samples": [m for m in HDBSCAN_MIN_SAMPLES if m is not None] + ["= min_cluster_size"]},
            "regra": f"Elegível: ao menos {GRUPOS_MINIMOS} grupos e ARI mínimo entre anos >= {ARI_MINIMO} (não se aplica ao HDBSCAN, que não usa a taxa). Como a silhouette cai com o número de grupos, os métodos são comparados com o mesmo número de grupos: melhor_por_grupos marca a maior silhouette_todos de cada método em cada número de grupos",
            "silhouette_todos": "silhouette com todos os municípios, cada ponto de ruído atribuído ao grupo do vizinho coberto mais próximo; silhouette_cobertos ignora o ruído e favorece métodos que descartam pontos",
            "efeito_do_peso": "ari_sem_peso compara o agrupamento ponderado com o mesmo método sem peso; cobertura_quartil_taxa_alta/baixa mostram se a cobertura acompanha a taxa",
            "dbscan_min_samples": "soma de pesos (taxa / média) no raio eps, incluindo o próprio município",
            "melhores_por_grupos": comparacao},
        "zonas": zonas,
        "sha256_saidas": hashes,
        "versoes": {p: version(p) for p in ("scikit-learn", "pandas", "numpy", "duckdb", "pyarrow")},
    }
