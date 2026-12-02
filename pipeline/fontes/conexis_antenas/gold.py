"""Gold da fonte conexis_antenas: cobertura de telefonia móvel de SC, para a issue #30.

Tabelas do esquema `conexis_antenas`:

    erbs                       uma linha por antena (ERB) de SC, com a conferência da coordenada
    erbs_operadora_municipio   município x operadora: antenas por tecnologia
    cobertura_municipio        uma linha por município (295): cobertura, isolamento e situação
    conferencia_totais         ERBs carregadas x total de SC no resumo da planilha
    resumo_brasil              contexto nacional (ERBs por UF, empresa e tecnologia)
    recursos                   recursos coletados e periodicidade

Visões:
    v_isolados_baixa_cobertura   municípios a mais de 50 km da PCI por estrada e com cobertura baixa
    v_frescor                    quando cada recurso foi coletado e quando vence

Cruza com a fonte `geo` (população, área e distância rodoviária até a Polícia Científica):
a base da geo é anexada em modo leitura. Rode `python -m pipeline geo` antes.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict

from pipeline.fontes.conexis_antenas import FONTE, silver
from pipeline.nucleo import atualizacao, base
from pipeline.nucleo.bronze import sha256_texto
from pipeline.nucleo.controle import Execucao, hash_combinado, ultima_carga
from pipeline.nucleo.log import obter

log = obter("conexis_antenas.gold")

COL_ERBS = {
    "num_estacao": "Número da estação (ERB) na Anatel",
    "operadora": "Operadora (CLARO, TIM, VIVO, UNIFIQUE, ...)",
    "operadora_original": "Nome da empresa como vem na planilha",
    "endereco": "Endereço da estação",
    "uf": "Sigla da UF",
    "cod_ibge": "Código IBGE do município, 7 dígitos (chave para geo.dim_municipios)",
    "municipio": "Nome do município na planilha",
    "latitude": "Latitude em grau decimal (S negativo), mesmo padrão de geo.dim_municipios",
    "longitude": "Longitude em grau decimal (W negativo), mesmo padrão de geo.dim_municipios",
    "latitude_dms": "Latitude como veio (graus, minutos e segundos colados, ex.: 26S5303)",
    "longitude_dms": "Longitude como veio (ex.: 49W0500)",
    "tem_2g": "A estação tem 2G",
    "tem_3g": "A estação tem 3G",
    "tem_4g": "A estação tem 4G",
    "tem_5g": "A estação tem 5G",
    "total_uf_site": "Total de ERBs de SC no resumo da planilha (conferência)",
    "tecnologia_maxima": "Melhor tecnologia da estação: 5G, 4G, 3G ou 2G",
    "dentro_do_municipio": "Coordenada dentro do retângulo do município (geo.dim_municipios), com folga de 0,02 grau; falso = coordenada suspeita",
}

COL_COBERTURA = {
    "cod_ibge": COL_ERBS["cod_ibge"],
    "municipio": "Nome oficial do município (IBGE)",
    "regiao_intermediaria": "Região geográfica intermediária (IBGE 2017)",
    "populacao_2022": "População residente, Censo 2022",
    "area_km2": "Área do município em km²",
    "erbs": "Antenas no município (uma linha por operadora e estação)",
    "operadoras": "Quantas operadoras têm antena no município",
    "lista_operadoras": "Operadoras com antena no município",
    "erbs_2g": "Antenas com 2G",
    "erbs_3g": "Antenas com 3G",
    "erbs_4g": "Antenas com 4G",
    "erbs_5g": "Antenas com 5G",
    "erbs_dados": "Antenas com 4G ou 5G (as que servem para envio de laudos em campo)",
    "operadoras_dados": "Operadoras com pelo menos uma antena 4G ou 5G no município",
    "operadoras_5g": "Operadoras com pelo menos uma antena 5G no município",
    "erbs_por_100km2": "Antenas por 100 km²",
    "erbs_por_10mil_hab": "Antenas por 10 mil habitantes",
    "cobertura": "sem_dados_moveis (nenhuma antena 4G/5G), baixa (poucas operadoras ou antenas 4G/5G) ou adequada",
    "distancia_rodoviaria_km": "Distância pela estrada da sede do município até a unidade da Polícia Científica mais próxima (geo.acessibilidade_pci)",
    "pci_rodoviaria_municipio": "Município da unidade da Polícia Científica mais próxima pela estrada",
    "isolado": "Distância pela estrada até a PCI acima do limite (config: cobertura.isolado_acima_km)",
    "situacao": "isolado_e_baixa_cobertura, isolado, baixa_cobertura ou sem_alerta",
}

COL_OPERADORA = {
    "cod_ibge": COL_ERBS["cod_ibge"], "operadora": COL_ERBS["operadora"],
    "erbs": "Antenas da operadora no município", "erbs_2g": "Com 2G", "erbs_3g": "Com 3G",
    "erbs_4g": "Com 4G", "erbs_5g": "Com 5G",
}

COL_FRESCOR = {
    "recurso": "Recurso coletado (ver config/fontes/conexis_antenas.toml)",
    "descricao": "O que o recurso traz",
    "periodicidade": "Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades])",
    "ttl_horas": "Validade de uma coleta, em horas",
    "ultima_coleta": "Última vez que o site foi consultado",
    "ultima_mudanca": "Quando chegou o conteúdo vigente (última vez que ele mudou)",
    "referencia_fonte": "Mês de referência informado pelo site (Atualizado em), AAAA-MM",
    "idade_horas": "Horas desde a última coleta",
    "vence_em": "Quando a coleta vence e o recurso volta a ser consultado",
    "situacao": "em_dia, vencido, nunca_coletado ou a_cada_execucao",
    "hash_atual": "Início do SHA-256 da versão vigente no bronze",
}

SQL_V_FRESCOR = """
WITH bronze AS (
    SELECT recurso,
           max(verificado_em) AS ultima_coleta,
           arg_max(versao_em, fim) AS ultima_mudanca,
           arg_max(hash_conteudo, fim) AS hash_atual,
           arg_max(referencia_fonte, fim) FILTER (referencia_fonte IS NOT NULL) AS referencia_fonte
    FROM meta.cargas
    WHERE fonte = 'conexis_antenas' AND camada = 'bronze' AND verificado_em IS NOT NULL
    GROUP BY recurso
)
SELECT r.recurso, r.descricao, r.periodicidade, r.ttl_horas, b.ultima_coleta, b.ultima_mudanca, b.referencia_fonte,
       round(date_diff('second', b.ultima_coleta, now()) / 3600.0, 2) AS idade_horas,
       b.ultima_coleta + to_seconds(CAST(r.ttl_horas * 3600 AS BIGINT)) AS vence_em,
       CASE WHEN r.ttl_horas = 0 THEN 'a_cada_execucao'
            WHEN b.ultima_coleta IS NULL THEN 'nunca_coletado'
            WHEN date_diff('second', b.ultima_coleta, now()) / 3600.0 > r.ttl_horas THEN 'vencido'
            ELSE 'em_dia' END AS situacao,
       left(b.hash_atual, 12) AS hash_atual
FROM conexis_antenas.recursos r
LEFT JOIN bronze b USING (recurso)
ORDER BY r.recurso
"""

SQL_ERBS = """
SELECT e.num_estacao, e.operadora, e.operadora_original, e.endereco, e.uf, e.cod_ibge, e.municipio,
       e.latitude, e.longitude, e.latitude_dms, e.longitude_dms, e.tem_2g, e.tem_3g, e.tem_4g, e.tem_5g,
       e.total_uf_site,
       CASE WHEN e.tem_5g THEN '5G' WHEN e.tem_4g THEN '4G' WHEN e.tem_3g THEN '3G' WHEN e.tem_2g THEN '2G' END
           AS tecnologia_maxima,
       coalesce(e.longitude BETWEEN d.bbox_lon_min - 0.02 AND d.bbox_lon_max + 0.02
                AND e.latitude BETWEEN d.bbox_lat_min - 0.02 AND d.bbox_lat_max + 0.02, false) AS dentro_do_municipio
FROM erbs_silver e LEFT JOIN geo_base.geo.dim_municipios d USING (cod_ibge)
ORDER BY e.cod_ibge, e.operadora, e.num_estacao
"""

SQL_OPERADORA = """
SELECT cod_ibge, operadora, count(*) AS erbs, count(*) FILTER (tem_2g) AS erbs_2g, count(*) FILTER (tem_3g) AS erbs_3g,
       count(*) FILTER (tem_4g) AS erbs_4g, count(*) FILTER (tem_5g) AS erbs_5g
FROM conexis_antenas.erbs GROUP BY cod_ibge, operadora ORDER BY cod_ibge, operadora
"""

SQL_COBERTURA = """
WITH e AS (
    SELECT cod_ibge, count(*) AS erbs, count(DISTINCT operadora) AS operadoras,
           array_to_string(list_sort(list_distinct(list(operadora))), ', ') AS lista_operadoras,
           count(*) FILTER (tem_2g) AS erbs_2g, count(*) FILTER (tem_3g) AS erbs_3g,
           count(*) FILTER (tem_4g) AS erbs_4g, count(*) FILTER (tem_5g) AS erbs_5g,
           count(*) FILTER (tem_4g OR tem_5g) AS erbs_dados,
           count(DISTINCT operadora) FILTER (tem_4g OR tem_5g) AS operadoras_dados,
           count(DISTINCT operadora) FILTER (tem_5g) AS operadoras_5g
    FROM conexis_antenas.erbs GROUP BY cod_ibge
), m AS (
    SELECT d.cod_ibge, d.nome AS municipio, d.regiao_intermediaria, d.populacao_2022, d.area_km2,
           coalesce(e.erbs, 0) AS erbs, coalesce(e.operadoras, 0) AS operadoras, e.lista_operadoras,
           coalesce(e.erbs_2g, 0) AS erbs_2g, coalesce(e.erbs_3g, 0) AS erbs_3g,
           coalesce(e.erbs_4g, 0) AS erbs_4g, coalesce(e.erbs_5g, 0) AS erbs_5g,
           coalesce(e.erbs_dados, 0) AS erbs_dados, coalesce(e.operadoras_dados, 0) AS operadoras_dados,
           coalesce(e.operadoras_5g, 0) AS operadoras_5g,
           round(coalesce(e.erbs, 0) * 100.0 / d.area_km2, 2) AS erbs_por_100km2,
           round(coalesce(e.erbs, 0) * 10000.0 / d.populacao_2022, 2) AS erbs_por_10mil_hab,
           CASE WHEN coalesce(e.erbs_dados, 0) = 0 THEN 'sem_dados_moveis'
                WHEN e.operadoras_dados < {min_operadoras} OR e.erbs_dados < {min_erbs} THEN 'baixa'
                ELSE 'adequada' END AS cobertura,
           a.distancia_rodoviaria_km, a.pci_rodoviaria_municipio,
           coalesce(a.distancia_rodoviaria_km > {isolado_km}, false) AS isolado
    FROM geo_base.geo.dim_municipios d
    LEFT JOIN e USING (cod_ibge)
    LEFT JOIN geo_base.geo.acessibilidade_pci a USING (cod_ibge)
)
SELECT *, CASE WHEN isolado AND cobertura <> 'adequada' THEN 'isolado_e_baixa_cobertura'
               WHEN isolado THEN 'isolado'
               WHEN cobertura <> 'adequada' THEN 'baixa_cobertura'
               ELSE 'sem_alerta' END AS situacao
FROM m ORDER BY cod_ibge
"""

SQL_ISOLADOS = """
SELECT cod_ibge, municipio, regiao_intermediaria, populacao_2022, distancia_rodoviaria_km, pci_rodoviaria_municipio,
       erbs, operadoras, operadoras_dados, erbs_dados, cobertura, lista_operadoras
FROM conexis_antenas.cobertura_municipio WHERE situacao = 'isolado_e_baixa_cobertura'
ORDER BY distancia_rodoviaria_km DESC
"""

SQL_CONFERENCIA = """
SELECT 'erbs_sc' AS conferencia, (SELECT first(total_uf_site) FROM erbs_silver) AS total_planilha,
       (SELECT count(*) FROM conexis_antenas.erbs) AS total_carregado,
       (SELECT first(total_uf_site) FROM erbs_silver) - (SELECT count(*) FROM conexis_antenas.erbs) AS diferenca
"""


def _hash_codigo() -> str:
    """Mudou o código do gold, refaz mesmo com as mesmas entradas."""
    return sha256_texto(Path(__file__))


def _hash_geo() -> str:
    """Hash da última gold da geo, lida em modo leitura (a base da geo é da outra dupla: não se altera)."""
    arquivo = Path(base.caminho_base("geo"))
    if not arquivo.exists():
        return "sem-geo"
    with base.conexao("geo", somente_leitura=True) as con:
        r = con.execute("SELECT hash_entrada FROM meta.cargas WHERE fonte='geo' AND recurso='gold' AND camada='gold' "
                        "AND status IN ('ok','sem_mudanca') ORDER BY fim DESC LIMIT 1").fetchone()
    return (r[0] if r else None) or "sem-geo"


def _anexar_geo(con) -> None:
    geo = Path(base.caminho_base("geo"))
    if not geo.exists():
        raise RuntimeError("a base da fonte geo não existe: rode `python -m pipeline geo` antes desta fonte")
    con.execute(f"ATTACH '{geo.as_posix()}' AS geo_base (READ_ONLY)")
    tabelas = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables "
                                         "WHERE table_catalog = 'geo_base' AND table_schema = 'geo'").fetchall()}
    faltam = {"dim_municipios", "acessibilidade_pci"} - tabelas
    if faltam:
        raise RuntimeError(f"a base da geo não tem {sorted(faltam)}: rode `python -m pipeline geo`")


def construir(ex: Execucao, cfg: Dict[str, Any], hashes_silver: Dict[str, str], forcar: bool = False) -> Dict[str, Any]:
    t0 = time.time()
    cob = cfg["cobertura"]
    entrada = hash_combinado({**hashes_silver, "_codigo": _hash_codigo(), "_cobertura": str(sorted(cob.items())),
                              "_geo": _hash_geo()})
    anterior = ultima_carga(FONTE, "gold", "gold", ("ok", "sem_mudanca"))
    if not forcar and anterior and anterior["hash_entrada"] == entrada:
        ex.registrar_carga("gold", "gold", "sem_mudanca", hash_entrada=entrada, inicio=t0)
        return {"status": "sem_mudanca", "hash_entrada": entrada}

    erbs = silver.ler("erbs_sc").drop("_bronze_sha", "_coletado_em")
    resumo = silver.ler("resumo_brasil").drop("_bronze_sha", "_coletado_em")
    contagens: Dict[str, int] = {}
    with base.conexao(FONTE) as con:
        _anexar_geo(con)
        con.register("erbs_silver", erbs.to_arrow())
        grava = lambda nome, dados, desc, cols, chave=None: contagens.__setitem__(  # noqa: E731
            nome, base.gravar_tabela(con, FONTE, nome, dados, fonte=FONTE, descricao=desc, colunas=cols,
                                     chave=chave, id_execucao=ex.id_execucao))
        grava("erbs", SQL_ERBS, "Antenas (ERBs) de telefonia móvel de SC, uma linha por operadora e estação",
              COL_ERBS, "num_estacao")
        grava("erbs_operadora_municipio", SQL_OPERADORA, "Antenas por município e operadora, com a tecnologia",
              COL_OPERADORA, "cod_ibge, operadora")
        grava("cobertura_municipio", SQL_COBERTURA.format(
            min_operadoras=int(cob["min_operadoras_dados"]), min_erbs=int(cob["min_erbs_dados"]),
            isolado_km=float(cob["isolado_acima_km"])),
            "Cobertura de telefonia móvel por município (antenas, operadoras, tecnologias) cruzada com o isolamento "
            "(distância pela estrada até a Polícia Científica)", COL_COBERTURA, "cod_ibge")
        grava("conferencia_totais", SQL_CONFERENCIA, "ERBs de SC carregadas x total de SC no resumo da planilha",
              {"conferencia": "O que foi conferido", "total_planilha": "Total no resumo da planilha",
               "total_carregado": "ERBs carregadas na tabela erbs", "diferenca": "Planilha menos carregado"})
        con.register("resumo_silver", resumo.to_arrow())
        grava("resumo_brasil", "SELECT * FROM resumo_silver", "Contexto nacional: ERBs por UF, empresa e tecnologia "
              "(primeira aba da planilha)", {"dimensao": "uf, empresa ou tecnologia", "rotulo": "Valor da dimensão (ou Total)",
                                              "estacoes": "ERBs", "mes_referencia": "Mês de referência da planilha"})
        grava("recursos", _recursos(cfg), "Recursos coletados e periodicidade de atualização",
              {"recurso": "Recurso", "descricao": "O que traz", "periodicidade": "Periodicidade", "ttl_horas": "Validade (h)"})
        base.criar_visao(con, FONTE, "v_isolados_baixa_cobertura", SQL_ISOLADOS, fonte=FONTE, id_execucao=ex.id_execucao,
                         colunas=COL_COBERTURA, descricao="Municípios isolados (mais de 50 km da PCI por estrada) e "
                         "com cobertura de dados móveis baixa ou inexistente")
        base.criar_visao(con, FONTE, "v_frescor", SQL_V_FRESCOR, fonte=FONTE, id_execucao=ex.id_execucao,
                         colunas=COL_FRESCOR, descricao="Frescor de cada recurso: última coleta, mudança e vencimento")
    for nome, n in contagens.items():
        log.info("gold %s.%-26s %6d linhas", FONTE, nome, n)
    ex.registrar_carga("gold", "gold", "ok", linhas=sum(contagens.values()), hash_entrada=entrada, inicio=t0,
                       mensagem=", ".join(f"{k}={v}" for k, v in contagens.items()))
    return {"status": "ok", "hash_entrada": entrada, "contagens": contagens}


def _recursos(cfg: Dict[str, Any]):
    import polars as pl

    return pl.DataFrame(atualizacao.tabela_recursos(cfg), infer_schema_length=None).to_arrow()
