"""Gold da fonte anatel_cobertura: cobertura de telefonia móvel de SC cruzada com o isolamento.

Tabelas do esquema `anatel_cobertura`:

    cobertura_operadora_municipio   município x tecnologia x operadora: % de área, moradores e domicílios cobertos
    cobertura_municipio             uma linha por município (295): cobertura 4G/5G, isolamento e situação
    recursos                        recursos coletados e periodicidade

Visões:
    v_isolados_baixa_cobertura   municípios a mais de 50 km da PCI pela estrada e com cobertura baixa ou crítica
    v_frescor                    quando cada recurso foi coletado e quando vence

Cruza com a fonte `geo` (população, área e distância rodoviária até a Polícia Científica):
a base da geo é anexada em modo leitura. Rode `python -m pipeline geo` antes.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict

import polars as pl

from pipeline.fontes.anatel_cobertura import FONTE, silver
from pipeline.nucleo import atualizacao, base
from pipeline.nucleo.bronze import sha256_texto
from pipeline.nucleo.controle import Execucao, hash_combinado, ultima_carga
from pipeline.nucleo.log import obter

log = obter("anatel_cobertura.gold")

COL_OPERADORA = {
    "cod_ibge": "Código IBGE do município, 7 dígitos (chave para geo.dim_municipios)",
    "municipio": "Nome do município como vem na Anatel",
    "periodo": "Trimestre de referência da estimativa, AAAA-MM",
    "tecnologia": "2G, 3G, 4G, 5G ou as uniões 4G5G, 3G4G5G e Todas",
    "operadora": "Operadora (CLARO, TIM, VIVO, UNIFIQUE, ...); Todas = união das operadoras, não a soma",
    "area_coberta_pct": "% da área do município coberta (estimativa da Anatel)",
    "moradores_cobertos_pct": "% dos moradores cobertos (setores censitários do Censo 2022)",
    "domicilios_cobertos_pct": "% dos domicílios cobertos",
    "area_km2": "Área do município em km² (Anatel)",
    "moradores": "Moradores do município usados pela Anatel (Censo 2022)",
    "domicilios": "Domicílios do município usados pela Anatel",
}

COL_MUNICIPIO = {
    "cod_ibge": COL_OPERADORA["cod_ibge"],
    "municipio": "Nome oficial do município (IBGE)",
    "regiao_intermediaria": "Região geográfica intermediária (IBGE 2017)",
    "populacao_2022": "População residente, Censo 2022 (geo.dim_municipios)",
    "area_km2": "Área do município em km² (geo.dim_municipios)",
    "periodo": COL_OPERADORA["periodo"],
    "moradores_4g5g_pct": "% dos moradores com sinal 4G ou 5G de alguma operadora (o que serve para envio de laudos)",
    "area_4g5g_pct": "% da área com sinal 4G ou 5G de alguma operadora (alcance em zona rural, longe da sede)",
    "domicilios_4g5g_pct": "% dos domicílios com sinal 4G ou 5G de alguma operadora",
    "moradores_5g_pct": "% dos moradores com sinal 5G",
    "moradores_qualquer_pct": "% dos moradores com sinal de qualquer tecnologia (2G a 5G): ao menos voz",
    "area_qualquer_pct": "% da área com sinal de qualquer tecnologia (2G a 5G)",
    "area_sem_sinal_km2": "Área sem sinal de nenhuma tecnologia, em km²",
    "moradores_sem_4g5g": "Moradores estimados sem sinal 4G/5G (moradores x (1 - cobertura))",
    "operadoras_atendem": "Operadoras que cobrem com 4G/5G ao menos o limite de moradores do TOML (cobertura.operadora_atende_moradores_pct)",
    "melhor_operadora": "Operadora com a maior cobertura 4G/5G de moradores no município",
    "melhor_operadora_moradores_pct": "% dos moradores com 4G/5G da melhor operadora",
    "lista_operadoras_4g5g": "Operadoras com algum sinal 4G/5G no município, da maior para a menor cobertura de moradores",
    "cobertura": "critica, baixa ou adequada (limites de moradores e área com 4G/5G em config/fontes/anatel_cobertura.toml)",
    "distancia_rodoviaria_km": "Distância pela estrada da sede do município até a unidade da Polícia Científica mais próxima (geo.acessibilidade_pci)",
    "pci_rodoviaria_municipio": "Município da unidade da Polícia Científica mais próxima pela estrada",
    "isolado": "Distância pela estrada até a PCI acima do limite (cobertura.isolado_acima_km)",
    "situacao": "isolado_e_baixa_cobertura (cobertura baixa ou crítica), isolado, baixa_cobertura ou sem_alerta",
}

COL_FRESCOR = {
    "recurso": "Recurso coletado (ver config/fontes/anatel_cobertura.toml)",
    "descricao": "O que o recurso traz",
    "periodicidade": "Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades])",
    "ttl_horas": "Validade de uma coleta, em horas",
    "ultima_coleta": "Última vez que a Anatel foi consultada",
    "ultima_mudanca": "Quando chegou o conteúdo vigente (última vez que ele mudou)",
    "referencia_fonte": "Trimestre do arquivo municipal mais recente no ZIP, AAAA-MM",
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
    WHERE fonte = 'anatel_cobertura' AND camada = 'bronze' AND verificado_em IS NOT NULL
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
FROM anatel_cobertura.recursos r
LEFT JOIN bronze b USING (recurso)
ORDER BY r.recurso
"""

SQL_OPERADORA = """
SELECT cod_ibge, municipio, periodo, tecnologia, operadora,
       round(frac_area * 100, 2) AS area_coberta_pct,
       round(frac_moradores * 100, 2) AS moradores_cobertos_pct,
       round(frac_domicilios * 100, 2) AS domicilios_cobertos_pct,
       round(area_km2, 3) AS area_km2, moradores, domicilios
FROM cobertura_silver
ORDER BY cod_ibge, tecnologia, operadora
"""

SQL_MUNICIPIO = """
WITH geral AS (
    SELECT cod_ibge, any_value(periodo) AS periodo, any_value(moradores) AS moradores,
           any_value(area_km2) AS area_anatel_km2,
           max(frac_moradores) FILTER (tecnologia = '4G5G') AS m45,
           max(frac_area) FILTER (tecnologia = '4G5G') AS a45,
           max(frac_domicilios) FILTER (tecnologia = '4G5G') AS d45,
           max(frac_moradores) FILTER (tecnologia = '5G') AS m5,
           max(frac_moradores) FILTER (tecnologia = 'Todas') AS mq,
           max(frac_area) FILTER (tecnologia = 'Todas') AS aq
    FROM cobertura_silver WHERE operadora = 'Todas' GROUP BY cod_ibge
), ops AS (
    SELECT cod_ibge,
           count(*) FILTER (frac_moradores * 100 >= {operadora_atende}) AS operadoras_atendem,
           arg_max(operadora, frac_moradores) AS melhor_operadora,
           round(max(frac_moradores) * 100, 2) AS melhor_operadora_moradores_pct,
           string_agg(operadora, ', ' ORDER BY frac_moradores DESC) FILTER (frac_moradores > 0) AS lista_operadoras_4g5g
    FROM cobertura_silver WHERE tecnologia = '4G5G' AND operadora <> 'Todas' GROUP BY cod_ibge
), m AS (
    SELECT d.cod_ibge, d.nome AS municipio, d.regiao_intermediaria, d.populacao_2022, d.area_km2, g.periodo,
           round(g.m45 * 100, 2) AS moradores_4g5g_pct,
           round(g.a45 * 100, 2) AS area_4g5g_pct,
           round(g.d45 * 100, 2) AS domicilios_4g5g_pct,
           round(g.m5 * 100, 2) AS moradores_5g_pct,
           round(g.mq * 100, 2) AS moradores_qualquer_pct,
           round(g.aq * 100, 2) AS area_qualquer_pct,
           round(g.area_anatel_km2 * (1 - g.aq), 1) AS area_sem_sinal_km2,
           CAST(round(g.moradores * (1 - g.m45)) AS BIGINT) AS moradores_sem_4g5g,
           coalesce(o.operadoras_atendem, 0) AS operadoras_atendem,
           o.melhor_operadora, o.melhor_operadora_moradores_pct, o.lista_operadoras_4g5g,
           CASE WHEN g.m45 * 100 < {critica_moradores} OR g.a45 * 100 < {critica_area} THEN 'critica'
                WHEN g.m45 * 100 < {baixa_moradores} OR g.a45 * 100 < {baixa_area} THEN 'baixa'
                ELSE 'adequada' END AS cobertura,
           a.distancia_rodoviaria_km, a.pci_rodoviaria_municipio,
           coalesce(a.distancia_rodoviaria_km > {isolado_km}, false) AS isolado
    FROM geo_base.geo.dim_municipios d
    LEFT JOIN geral g USING (cod_ibge)
    LEFT JOIN ops o USING (cod_ibge)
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
       cobertura, moradores_4g5g_pct, area_4g5g_pct, moradores_qualquer_pct, area_qualquer_pct, moradores_sem_4g5g,
       operadoras_atendem, melhor_operadora, melhor_operadora_moradores_pct, lista_operadoras_4g5g, periodo
FROM anatel_cobertura.cobertura_municipio WHERE situacao = 'isolado_e_baixa_cobertura'
ORDER BY cobertura = 'critica' DESC, area_4g5g_pct, moradores_4g5g_pct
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

    cobertura = silver.ler("cobertura_sc").drop("_bronze_sha", "_coletado_em")
    recursos = pl.DataFrame(atualizacao.tabela_recursos(cfg), infer_schema_length=None)
    contagens: Dict[str, int] = {}
    with base.conexao(FONTE) as con:
        _anexar_geo(con)
        con.register("cobertura_silver", cobertura.to_arrow())
        grava = lambda nome, dados, desc, cols, chave=None: contagens.__setitem__(  # noqa: E731
            nome, base.gravar_tabela(con, FONTE, nome, dados, fonte=FONTE, descricao=desc, colunas=cols,
                                     chave=chave, id_execucao=ex.id_execucao))
        grava("cobertura_operadora_municipio", SQL_OPERADORA,
              "Cobertura móvel estimada pela Anatel por município, tecnologia e operadora (% de área, moradores e domicílios)",
              COL_OPERADORA, "cod_ibge, tecnologia, operadora")
        grava("cobertura_municipio", SQL_MUNICIPIO.format(
            operadora_atende=float(cob["operadora_atende_moradores_pct"]),
            critica_moradores=float(cob["critica_moradores_pct"]), critica_area=float(cob["critica_area_pct"]),
            baixa_moradores=float(cob["baixa_moradores_pct"]), baixa_area=float(cob["baixa_area_pct"]),
            isolado_km=float(cob["isolado_acima_km"])),
            "Cobertura de telefonia móvel por município (4G/5G e qualquer tecnologia) cruzada com o isolamento "
            "(distância pela estrada até a Polícia Científica)", COL_MUNICIPIO, "cod_ibge")
        grava("recursos", recursos.to_arrow(), "Recursos coletados e periodicidade de atualização",
              {"recurso": "Recurso", "descricao": "O que traz", "periodicidade": "Periodicidade", "ttl_horas": "Validade (h)"})
        base.criar_visao(con, FONTE, "v_isolados_baixa_cobertura", SQL_ISOLADOS, fonte=FONTE, id_execucao=ex.id_execucao,
                         colunas=COL_MUNICIPIO, descricao="Municípios isolados (mais de 50 km da PCI pela estrada) e "
                         "com cobertura 4G/5G baixa ou crítica, os críticos primeiro")
        base.criar_visao(con, FONTE, "v_frescor", SQL_V_FRESCOR, fonte=FONTE, id_execucao=ex.id_execucao,
                         colunas=COL_FRESCOR, descricao="Frescor de cada recurso: última coleta, mudança e vencimento")
    for nome, n in contagens.items():
        log.info("gold %s.%-30s %6d linhas", FONTE, nome, n)
    ex.registrar_carga("gold", "gold", "ok", linhas=sum(contagens.values()), hash_entrada=entrada, inicio=t0,
                       mensagem=", ".join(f"{k}={v}" for k, v in contagens.items()))
    return {"status": "ok", "hash_entrada": entrada, "contagens": contagens}
