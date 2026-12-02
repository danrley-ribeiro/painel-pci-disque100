"""Leitura das saídas dos modelos (`data/processed`) com cache e validação do contrato de cada uma.

O painel não treina nem refaz modelos: se uma saída faltar ou mudar de formato, o loader devolve `erro` e a
página mostra o comando que a gera. As consultas descritivas à base comum ficam em `consultas.py`.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd
import streamlit as st


def get_root_dir() -> Path:
    atual = Path(__file__).resolve().parent
    for candidato in (atual.parent, atual, atual.parent.parent):
        if (candidato / "data").exists():
            return candidato
    return atual.parent


SUS_ARQUIVOS = {nome: f"sc_sus_disque100_{nome}.parquet"
                for nome in ("series", "erros", "sazonalidade", "correlacoes")}
SUS_METRICAS = "sc_sus_disque100_metricas.json"


def carregar_sus_disque100() -> Dict[str, Any]:
    """Lê a #53; invalida o cache quando um artefato é substituído ou removido."""
    proc = get_root_dir() / "data" / "processed"
    nomes = [*SUS_ARQUIVOS.values(), SUS_METRICAS]
    versao = tuple((proc / n).stat().st_mtime_ns if (proc / n).exists() else None for n in nomes)
    return _carregar_sus_disque100(str(proc), versao)


@st.cache_data(show_spinner=False)
def _carregar_sus_disque100(diretorio: str, versao: tuple) -> Dict[str, Any]:
    """Valida apenas os artefatos consumidos; não calcula estatísticas nem importa modelos."""
    proc = Path(diretorio)
    chaves = {"series": ["publico", "regiao", "mes"],
              "erros": ["publico", "regiao", "metodo", "janela"],
              "sazonalidade": ["publico", "regiao", "fonte", "mes_ano"],
              "correlacoes": ["publico", "regiao", "transformacao", "defasagem_meses"]}
    campos = {"series": {"denuncias_observadas", "notificacoes_sinan", "ano_completo_comum"},
              "erros": {"mae", "razao_ingenua"}, "sazonalidade": {"indice", "anos", "p25", "p75"},
              "correlacoes": {"pearson", "spearman", "n_pares", "situacao"}}
    try:
        rel = json.loads((proc / SUS_METRICAS).read_text(encoding="utf-8"))
        if rel["versao_contrato"] != 1:
            raise ValueError("Contrato SINAN x Disque 100 incompatível")
        dados = {}
        for nome, arquivo in SUS_ARQUIVOS.items():
            caminho = proc / arquivo
            if hashlib.sha256(caminho.read_bytes()).hexdigest() != rel["sha256_saidas"][arquivo]:
                raise ValueError(f"Artefato diferente do registrado nas métricas da #53: {arquivo}")
            df = pd.read_parquet(caminho)
            if df.empty or not (set(chaves[nome]) | campos[nome]).issubset(df.columns):
                raise ValueError(f"Saída SINAN vazia ou incompatível: {nome}")
            if df[chaves[nome]].isna().any().any() or df.duplicated(chaves[nome]).any():
                raise ValueError(f"Chaves ausentes ou repetidas: {nome}")
            dados[nome] = df
        dados["series"]["mes"] = pd.to_datetime(dados["series"]["mes"], errors="raise")
        if dados["series"]["mes"].isna().any():
            raise ValueError("Meses ausentes nas séries")
        if not isinstance(rel["intervalos_ganho"], dict) or not rel["anos_completos_comuns"]:
            raise ValueError("Métricas SINAN incompletas")
        return {**dados, "metricas": rel, "erro": None}
    except (OSError, ValueError, KeyError, TypeError) as erro:
        return {"erro": str(erro)}


@st.cache_data(ttl=3600, show_spinner=False)
def carregar_previsao() -> Dict[str, Any]:
    """Lê as exportações da #31; a aplicação não importa nem treina o modelo."""
    proc = get_root_dir() / "data" / "processed"
    arquivos = {
        "serie": "sc_serie_mensal_pericial.parquet",
        "avaliacao": "sc_avaliacao_previsao_pericial.parquet",
        "previsao": "sc_previsao_pericial.parquet",
        "calendario": "sc_calendario_unidades_moveis.parquet",
    }
    try:
        dados = {nome: pd.read_parquet(proc / arquivo) for nome, arquivo in arquivos.items()}
        dados["metricas"] = json.loads((proc / "sc_previsao_pericial_metricas.json").read_text(encoding="utf-8"))
        if dados["metricas"].get("versao_contrato") not in (1, 2, 3, 4, 5):
            raise ValueError("Versão do contrato de previsão incompatível")
        colunas = {
            "serie": {"regiao", "mes", "denuncias_observadas"},
            "avaliacao": {"regiao", "mes", "denuncias_observadas", "previsao", "previsao_ingenua"},
            "previsao": {"regiao", "mes", "previsao", "limite_inferior", "limite_superior", "limiar_pico", "pico"},
            "calendario": {"regiao", "mes_pico", "demanda_prevista", "limiar_pico", "mes_envio"},
        }
        if dados["metricas"]["versao_contrato"] >= 2:
            contextos = {
                "contexto_municipal": ("sc_contexto_operacional_pericial.parquet", {
                    "cod_ibge", "municipio", "regiao", "km_estrada", "minutos", "pci_municipio",
                    "periodo_anatel", "moradores_4g5g_pct", "area_4g5g_pct", "cobertura"}),
                "contexto_regional": ("sc_contexto_regional_pericial.parquet", {
                    "regiao", "populacao_censo_2022", "municipios_acima_60min_osrm",
                    "municipios_isolados_osrm_baixa_cobertura", "tempo_osrm_medio_ponderado_min"}),
                "contexto_anual": ("sc_contexto_anual_pericial.parquet", {
                    "regiao", "ano", "denuncias_periciais", "notificacoes_dive_criancas_idosos",
                    "populacao_contexto", "ano_populacao_contexto", "taxa_denuncias_100mil_pop_total",
                    "disque100_ano_completo"}),
            }
            for nome, (arquivo, obrigatorias) in contextos.items():
                dados[nome] = pd.read_parquet(proc / arquivo)
                colunas[nome] = obrigatorias
                if dados[nome].empty:
                    raise ValueError(f"Contexto sem dados: {nome}")
        for nome, obrigatorias in colunas.items():
            if not obrigatorias.issubset(dados[nome].columns):
                raise ValueError(f"Colunas ausentes na saída de {nome}")
        if any(dados[nome].empty for nome in ("serie", "avaliacao", "previsao")):
            raise ValueError("Histórico, avaliação ou previsão sem dados")
        # Alvos por grupo (contrato 4: crianças e adolescentes; contrato 5: também idosos), sufixo no arquivo.
        grupos = [("criancas", 4)] + [("idosos", 5)]
        for grupo, desde in grupos:
            if dados["metricas"]["versao_contrato"] < desde:
                continue
            saida = {}
            for nome, prefixo in (("serie", "sc_serie_mensal_pericial"), ("avaliacao", "sc_avaliacao_previsao_pericial"),
                                  ("previsao", "sc_previsao_pericial"), ("calendario", "sc_calendario_unidades_moveis")):
                saida[nome] = pd.read_parquet(proc / f"{prefixo}_{grupo}.parquet")
                if not colunas[nome].issubset(saida[nome].columns):
                    raise ValueError(f"Colunas ausentes na saída de {grupo}: {nome}")
            if any(saida[nome].empty for nome in ("serie", "avaliacao", "previsao")):
                raise ValueError(f"Saídas de {grupo} sem dados")
            dados[grupo] = saida
        medias = dados["metricas"]["metricas"]["media_simples_regioes"]
        for metrica in ("mae_modelo", "mae_ingenua"):
            if not isinstance(medias[metrica], (int, float)):
                raise ValueError("Métricas de previsão incompatíveis")
        if not isinstance(dados["metricas"]["metricas"]["por_regiao"], list):
            raise ValueError("Métricas regionais incompatíveis")
        return {**dados, "erro": None}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as erro:
        return {"erro": str(erro)}


@st.cache_data(ttl=3600, show_spinner=False)
def carregar_classificacao_grupo() -> Dict[str, Any]:
    """Lê as exportações da #33 (XGBoost do grupo vulnerável); a aplicação não treina o modelo."""
    proc = get_root_dir() / "data" / "processed"
    try:
        relatorio = json.loads((proc / "sc_grupo_vulneravel_xgboost_relatorio.json").read_text(encoding="utf-8"))
        impacto = pd.read_parquet(proc / "sc_pericial_impacto_grupo_vulneravel_xgboost.parquet")
        if not {"ibge_code", "municipio_nome", "variacao_denuncias_criancas", "variacao_denuncias_idosos"}.issubset(
                impacto.columns):
            raise ValueError("Colunas ausentes no impacto municipal")
        relatorio["comparacao_modelos"]["modelos"]["base"]["metricas_completas"]["f1_macro"]
        relatorio["imputacao_2023_1"]["registros_periciais_sem_rotulo_previstos"]
        return {"relatorio": relatorio, "impacto": impacto, "erro": None}
    except (OSError, ValueError, KeyError, TypeError) as erro:
        return {"erro": str(erro)}


@st.cache_data(ttl=3600, show_spinner=False)
def carregar_zonas_prioritarias() -> Dict[str, Any]:
    """Lê as exportações da #32 (zonas prioritárias das Unidades Móveis); a aplicação não refaz o agrupamento."""
    proc = get_root_dir() / "data" / "processed"
    colunas = {
        "zonas": ("sc_zonas_prioritarias.parquet", {
            "zona", "zona_nome", "polo", "prioridade", "quadrante", "municipios", "casos", "taxa_100mil",
            "razao_taxa_estadual", "minutos_medio_por_caso", "pct_casos_acima_60min", "centro_lat", "centro_lon",
            "silhouette_media", "anos_mesma_prioridade"}),
        "municipios": ("sc_zonas_prioritarias_municipios.parquet", {
            "cod_ibge", "municipio", "regiao", "lat", "lon", "zona", "zona_nome", "prioridade_zona",
            "taxa_suavizada_100mil", "minutos", "km_estrada", "pci_municipio", "municipio_foco"}),
        "anual": ("sc_zonas_prioritarias_anual.parquet", {
            "zona", "ano", "uso", "taxa_100mil", "razao_taxa_estadual", "prioridade"}),
        "estabilidade": ("sc_zonas_prioritarias_estabilidade.parquet", {
            "ano", "ari_zonas_periodo", "concordancia_prioridade_municipal"}),
        "selecao_k": ("sc_zonas_prioritarias_selecao_k.parquet", {
            "k", "silhouette", "ari_min_anos", "ari_bootstrap", "estavel", "selecionado"}),
    }
    try:
        metricas = json.loads((proc / "sc_zonas_prioritarias_metricas.json").read_text(encoding="utf-8"))
        if metricas.get("versao_contrato") != 1:
            raise ValueError("Versão do contrato das zonas prioritárias incompatível")
        dados = {}
        for nome, (arquivo, obrigatorias) in colunas.items():
            dados[nome] = pd.read_parquet(proc / arquivo)
            if dados[nome].empty or not obrigatorias.issubset(dados[nome].columns):
                raise ValueError(f"Saída das zonas prioritárias vazia ou com colunas ausentes: {nome}")
        for metrica in ("silhouette", "ari_min_anos", "ari_bootstrap"):
            if not isinstance(metricas["metricas"][metrica], (int, float)):
                raise ValueError("Métricas das zonas prioritárias incompatíveis")
        return {**dados, "metricas": metricas, "erro": None}
    except (OSError, ValueError, KeyError, TypeError) as erro:
        return {"erro": str(erro)}


@st.cache_data(ttl=3600, show_spinner=False)
def carregar_cenarios() -> Dict[str, Any]:
    """Lê as exportações da #10 (cenários de cobertura pericial); a aplicação não refaz a otimização."""
    proc = get_root_dir() / "data" / "processed"
    colunas = {
        "resumo": ("sc_cenarios_resumo.parquet", {
            "cenario_id", "origem", "limiar", "paradas_por_unidade", "tipo", "cenario", "nucleos_novos",
            "unidades_moveis", "casos_ano", "casos_fora_ano", "urgentes_fora_ano", "pct_casos_fora",
            "minutos_medio_caso", "municipios_sem_atendimento", "populacao_alvo_sem_atendimento",
            "espera_media_dias", "casos_latentes_ano", "locais", "recomendado"}),
        "locais": ("sc_cenarios_locais.parquet", {
            "cenario_id", "papel", "cod_ibge", "municipio", "lat", "lon", "cobertura"}),
        "municipios": ("sc_cenarios_municipios.parquet", {
            "cenario_id", "cod_ibge", "minutos_atual", "minutos_rede_fixa", "ponto_fixo", "minutos_agendavel",
            "parada", "minutos_efetivo", "classe"}),
        "demanda": ("sc_cenarios_demanda.parquet", {
            "cod_ibge", "municipio", "regiao", "casos_projetados", "urgentes_projetados", "agendaveis_projetados",
            "prioridade_zona", "zona_nome", "cobertura"}),
        "estabilidade": ("sc_cenarios_estabilidade.parquet", {"ano", "item", "locais", "jaccard_referencia"}),
        "unidades": ("sc_cenarios_unidades.parquet", {"sigla", "nome", "tipo", "municipio", "lat", "lon",
                                                      "carga_atual_ano"}),
        "coeficientes": ("sc_cenarios_coeficientes_demanda.parquet", {"termo", "irr", "irr_ic95_inf",
                                                                      "irr_ic95_sup", "p_valor"}),
    }
    try:
        metricas = json.loads((proc / "sc_cenarios_metricas.json").read_text(encoding="utf-8"))
        if metricas.get("versao_contrato") != 1:
            raise ValueError("Versão do contrato dos cenários incompatível")
        dados = {}
        for nome, (arquivo, obrigatorias) in colunas.items():
            dados[nome] = pd.read_parquet(proc / arquivo)
            if dados[nome].empty or not obrigatorias.issubset(dados[nome].columns):
                raise ValueError(f"Saída dos cenários vazia ou com colunas ausentes: {nome}")
        for chave in ("custo_nucleo_anual_mi", "custo_movel_anual_mi", "meta_reducao"):
            if not isinstance(metricas["hipoteses_custo"][chave], (int, float)):
                raise ValueError("Hipóteses de custo dos cenários incompatíveis")
        return {**dados, "metricas": metricas, "erro": None}
    except (OSError, ValueError, KeyError, TypeError) as erro:
        return {"erro": str(erro)}


def _ler_json(caminho: Path) -> Optional[Any]:
    if not caminho.exists():
        return None
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


@st.cache_data(ttl=3600, show_spinner=False)
def carregar_complementares() -> Dict[str, Any]:
    """Saídas de `modelagem.analises_complementares`: séries propostas, imprevisibilidade, LISA e Apriori."""
    proc = get_root_dir() / "data" / "processed"
    colunas = {
        "retroteste": ("sc_complementares_retroteste_series.parquet",
                       {"metodo", "publico", "regiao", "origem", "horizonte", "mes", "observado", "previsto"}),
        "imprevisibilidade": ("sc_complementares_imprevisibilidade.parquet",
                              {"publico", "regiao", "cv_12m", "razao_patamar", "erro_relativo_ingenua",
                               "erro_relativo_modelo", "reducao_erro", "meses_2025_fora_intervalo"}),
        "lisa": ("sc_complementares_lisa.parquet",
                 {"publico", "cod_ibge", "taxa_suavizada_100mil", "p_valor", "classe_lisa", "significativo_fdr"}),
        "regras": ("sc_complementares_regras.parquet", {"antecedente", "consequente", "suporte", "confianca", "lift"}),
        "itens": ("sc_complementares_itens.parquet", {"item", "suporte", "denuncias"}),
    }
    try:
        metricas = json.loads((proc / "sc_complementares_metricas.json").read_text(encoding="utf-8"))
        if metricas.get("versao_contrato") != 1:
            raise ValueError("Versão do contrato das análises complementares incompatível")
        dados = {}
        for nome, (arquivo, obrigatorias) in colunas.items():
            dados[nome] = pd.read_parquet(proc / arquivo)
            if not obrigatorias.issubset(dados[nome].columns):
                raise ValueError(f"Saída complementar com colunas ausentes: {nome}")
        dados["lisa"]["cod_ibge"] = dados["lisa"]["cod_ibge"].astype(str)
        return {**dados, "metricas": metricas, "erro": None}
    except (OSError, ValueError, KeyError, TypeError) as erro:
        return {"erro": str(erro)}


def _ler_conferido(proc: Path, arquivo: str, registrados: Dict[str, str]) -> pd.DataFrame:
    """Lê um Parquet só se o conteúdo for o registrado em `sha256_saidas` das métricas que o acompanham."""
    caminho = proc / arquivo
    if hashlib.sha256(caminho.read_bytes()).hexdigest() != registrados[arquivo]:
        raise ValueError(f"Artefato diferente do registrado nas métricas: {arquivo}")
    return pd.read_parquet(caminho)


@st.cache_data(ttl=3600, show_spinner=False)
def carregar_comparacao_publicos() -> Dict[str, Any]:
    """Saídas de `modelagem.comparacao_publicos` (#52): testes, resíduos e frequências por dimensão, hipóteses,
    taxas por 100 mil e concentração de cada público."""
    proc = get_root_dir() / "data" / "processed"
    colunas = {
        "testes": ("sc_comparacao_publicos_testes.parquet",
                   {"recorte", "dimensao", "rotulo", "n_criancas", "n_idosos", "qui2", "gl", "p_holm", "v_cramer"}),
        "taxas": ("sc_comparacao_publicos_taxas.parquet",
                  {"nivel", "ano", "cod_ibge", "grupo_etario", "denuncias_unicas", "populacao_grupo", "taxa_100mil"}),
        "sintese": ("sc_comparacao_publicos_sintese.parquet",
                    {"recorte", "dimensao", "situacao", "resultado", "resultado_direcional", "celulas_destaque",
                     "leitura_pci", "limitacao"}),
        "residuos": ("sc_comparacao_publicos_residuos.parquet",
                     {"recorte", "dimensao", "categoria", "grupo_etario", "residuo_padronizado_ajustado", "destaque"}),
        "frequencias": ("sc_comparacao_publicos_frequencias.parquet",
                        {"recorte", "dimensao", "categoria", "grupo_etario", "tipo_contagem", "quantidade",
                         "percentual_validas"}),
        "hipoteses": ("sc_comparacao_publicos_hipoteses.parquet",
                      {"dimensao", "hipotese_nula", "hipotese_alternativa"}),
        "concentracao": ("sc_comparacao_publicos_concentracao.parquet",
                         {"ano", "grupo_etario", "participacao_top_5_pct", "indice_gini"}),
    }
    try:
        metricas = json.loads((proc / "sc_comparacao_publicos_metricas.json").read_text(encoding="utf-8"))
        if metricas.get("versao_contrato") != 1:
            raise ValueError("Versão do contrato da comparação entre públicos incompatível")
        dados = {}
        for nome, (arquivo, obrigatorias) in colunas.items():
            dados[nome] = _ler_conferido(proc, arquivo, metricas["sha256_saidas"])
            if dados[nome].empty or not obrigatorias.issubset(dados[nome].columns):
                raise ValueError(f"Saída da comparação entre públicos vazia ou com colunas ausentes: {nome}")
        return {**dados, "metricas": metricas, "erro": None}
    except (OSError, ValueError, KeyError, TypeError) as erro:
        return {"erro": str(erro)}


@st.cache_data(ttl=3600, show_spinner=False)
def carregar_subnotificacao() -> Dict[str, Any]:
    """Saídas de `modelagem.subnotificacao` (#54): indício por município e público (SINAN x Disque 100), cruzamento
    com as zonas e efeitos do tempo de estrada e da telefonia."""
    proc = get_root_dir() / "data" / "processed"
    colunas = {
        "municipios": ("sc_subnotificacao_municipios.parquet",
                       {"cod_ibge", "municipio", "regiao", "publico", "sinan", "disque100", "razao_suavizada",
                        "razao_referencia", "indicio", "registro_baixo_dois_canais", "indicio_subnotificacao"}),
        "cruzamento_zonas": ("sc_subnotificacao_cruzamento_zonas.parquet",
                             {"publico", "prioridade_zona", "indicio", "registro_baixo_dois_canais",
                              "indicio_subnotificacao", "municipios"}),
        "efeitos": ("sc_subnotificacao_efeitos.parquet",
                    {"analise", "publico", "termo", "estimativa", "ic95_inf", "ic95_sup", "p_valor"}),
    }
    try:
        metricas = json.loads((proc / "sc_subnotificacao_metricas.json").read_text(encoding="utf-8"))
        if metricas.get("versao_contrato") != 1:
            raise ValueError("Versão do contrato do indício de subnotificação incompatível")
        dados = {}
        for nome, (arquivo, obrigatorias) in colunas.items():
            dados[nome] = _ler_conferido(proc, arquivo, metricas["sha256_saidas"])
            if dados[nome].empty or not obrigatorias.issubset(dados[nome].columns):
                raise ValueError(f"Saída do indício de subnotificação vazia ou com colunas ausentes: {nome}")
        mun = dados["municipios"]
        mun["cod_ibge"] = mun["cod_ibge"].astype(str)
        if mun.duplicated(["cod_ibge", "publico"]).any() or set(mun["publico"]) != set(metricas["publicos"]):
            raise ValueError("Indício de subnotificação com município repetido ou público fora do contrato")
        if not mun.groupby("publico")["cod_ibge"].nunique().eq(295).all():
            raise ValueError("Indício de subnotificação sem os 295 municípios em cada público")
        if not isinstance(metricas["ressalvas"], list) or not isinstance(metricas["cruzamento_zonas"], dict):
            raise ValueError("Métricas do indício de subnotificação incompletas")
        return {**dados, "metricas": metricas, "erro": None}
    except (OSError, ValueError, KeyError, TypeError) as erro:
        return {"erro": str(erro)}


@st.cache_data(ttl=3600, show_spinner=False)
def carregar_registro_modelos() -> Dict[str, Any]:
    """Registro único dos modelos (selo, métrica, nota de auditoria), gerado pelas análises complementares."""
    caminho = get_root_dir() / "data" / "processed" / "sc_registro_modelos.json"
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        modelos = dados["modelos"]
        if not modelos or not all({"id", "modelo", "selo", "nota_auditoria"} <= set(m) for m in modelos):
            raise ValueError("Registro de modelos incompleto")
        return {"modelos": {m["id"]: m for m in modelos}, "lista": modelos, "erro": None}
    except (OSError, ValueError, KeyError, TypeError) as erro:
        return {"erro": str(erro), "modelos": {}, "lista": []}


@st.cache_resource(show_spinner=False)
def carregar_malha_simplificada(tolerancia: float = 0.004) -> Optional[Dict[str, Any]]:
    """Malha municipal com a geometria reduzida (cerca de 400 m), lida uma vez por sessão do servidor.

    O mapa coroplético fica leve no navegador sem mudar a leitura (a simplificação preserva a topologia).
    """
    caminho = get_root_dir() / "data" / "processed" / "sc_malha_municipios.geojson"
    malha = _ler_json(caminho)
    if not malha:
        return None
    try:
        from shapely.geometry import mapping, shape
    except ImportError:
        return malha
    feicoes = []
    for f in malha["features"]:
        g = shape(f["geometry"]).simplify(tolerancia, preserve_topology=True)
        feicoes.append({"type": "Feature", "id": f["properties"]["codarea"], "properties": f["properties"],
                        "geometry": mapping(g)})
    return {"type": "FeatureCollection", "features": feicoes}


@st.cache_data(ttl=3600, show_spinner=False)
def carregar_municipal() -> Dict[str, Any]:
    """Uma linha por município com tudo que os mapas usam: acesso, telefonia, zona, demanda e classes.

    Junta as saídas publicadas (#29 OSRM, #30 Anatel e antenas, #32 zonas, #10 demanda projetada).
    """
    proc = get_root_dir() / "data" / "processed"
    try:
        z = pd.read_parquet(proc / "sc_zonas_prioritarias_municipios.parquet")
        base = z[["cod_ibge", "municipio", "regiao", "lat", "lon", "populacao_2022", "populacao_criancas_adolescentes",
                  "populacao_idosos", "populacao_alvo", "km_estrada", "minutos", "pci_municipio", "zona", "zona_nome",
                  "prioridade_zona", "casos_periodo", "casos_criancas_adolescentes", "casos_idosos",
                  "taxa_suavizada_100mil", "municipio_foco"]].copy()
        base["cod_ibge"] = base["cod_ibge"].astype(str)
        anatel = json.loads((proc / "sc_cobertura_movel_municipios.json").read_text(encoding="utf-8"))
        a = pd.DataFrame(anatel["municipios"])
        cols_a = [c for c in ("cod_ibge", "moradores_4g5g_pct", "area_4g5g_pct", "cobertura") if c in a.columns]
        a = a[cols_a].rename(columns={"cobertura": "cobertura_anatel"})
        a["cod_ibge"] = a["cod_ibge"].astype(str)
        antenas = json.loads((proc / "sc_antenas_movel_municipios.json").read_text(encoding="utf-8"))
        b = pd.DataFrame(antenas["municipios"])[["cod_ibge", "erbs", "erbs_dados", "operadoras_dados", "cobertura",
                                                "lista_operadoras"]].rename(columns={"cobertura": "antenas_classe"})
        b["cod_ibge"] = b["cod_ibge"].astype(str)
        d = pd.read_parquet(proc / "sc_cenarios_demanda.parquet")[["cod_ibge", "casos_projetados", "urgentes_projetados",
                                                                 "agendaveis_projetados"]]
        d["cod_ibge"] = d["cod_ibge"].astype(str)
        df = base.merge(a, on="cod_ibge", how="left").merge(b, on="cod_ibge", how="left").merge(d, on="cod_ibge", how="left")
        if len(df) != 295:
            raise ValueError(f"Tabela municipal com {len(df)} linhas (esperado 295)")
        return {"municipios": df, "referencia_anatel": anatel.get("metadata", {}).get("referencia"),
                "referencia_antenas": antenas.get("metadata", {}).get("referencia"), "erro": None}
    except (OSError, ValueError, KeyError, TypeError) as erro:
        return {"erro": str(erro)}
