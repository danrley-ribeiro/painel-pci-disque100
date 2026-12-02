"""Gold da fonte osrm: tempo e distância pela estrada até a Polícia Científica, no esquema `osrm`.

    tempo_pci             uma linha por município (295): unidade mais próxima pelo tempo, km e minutos
    matriz_tempo          município x partida (centroide, sede) x unidade: km e minutos
    matriz_municipios     município x partida (centroide, sede) x município (sede): km e minutos (#10)
    unidades              as 30 unidades usadas e o encaixe na malha
    comparacao_n2         números da N2 x números refeitos aqui
    conferencia_google    os 5 trajetos conferidos no Google Maps (valores em config/fontes/osrm.toml)
    recursos              recursos coletados e periodicidade

Visões:
    v_frescor             quando cada recurso foi coletado e quando vence

A partida oficial é o centroide do município (como na N2); a sede vem ao lado para mostrar
quanto o ponto de partida muda o resultado. Junte com `geo.dim_municipios` por `cod_ibge`.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict

import polars as pl

from pipeline.fontes.osrm import FONTE, silver
from pipeline.nucleo import atualizacao, base
from pipeline.nucleo.bronze import sha256_texto
from pipeline.nucleo.controle import Execucao, hash_combinado, ultima_carga
from pipeline.nucleo.log import obter

log = obter("osrm.gold")

COL_TEMPO = {
    "cod_ibge": "Código IBGE do município, 7 dígitos (chave para geo.dim_municipios)",
    "municipio": "Nome oficial do município (IBGE)",
    "regiao_intermediaria": "Região geográfica intermediária (IBGE 2017)",
    "populacao_2022": "População residente, Censo 2022",
    "origem_lat": "Latitude do centroide do município (ponto de partida)",
    "origem_lon": "Longitude do centroide do município (ponto de partida)",
    "acesso_origem_m": "Distância em linha reta do centroide até a via onde o OSRM começa a rota (não entra no km)",
    "pci_sigla": "Sigla da unidade da Polícia Científica mais próxima pelo tempo",
    "pci_municipio": "Município da unidade mais próxima pelo tempo",
    "km_estrada": "Distância pela estrada até a unidade mais próxima pelo tempo, em km (OSRM, carro)",
    "minutos": "Tempo de carro até a unidade mais próxima, em minutos (OSRM, sem trânsito)",
    "tempo_hhmm": "O mesmo tempo em horas e minutos (ex.: 2h01)",
    "pci_mais_perto_km_sigla": "Unidade mais próxima pela distância (pode diferir da mais rápida)",
    "km_pci_mais_perto_km": "Distância pela estrada até a unidade mais próxima pela distância, em km",
    "pci_sigla_sede": "Unidade mais próxima pelo tempo, saindo da sede do município",
    "km_estrada_sede": "Distância pela estrada saindo da sede, em km",
    "minutos_sede": "Tempo de carro saindo da sede, em minutos",
    "km_linha_reta": "Distância em linha reta do centroide até a PCI mais próxima (geo.acessibilidade_pci, método do painel)",
    "km_malha_geo": "Distância pela malha do OSM calculada na fonte geo, saindo da sede (geo.acessibilidade_pci)",
    "acima_km": "km_estrada acima do limite (config: limites.distante_km, 50 km)",
    "acima_min": "minutos acima do limite (config: limites.longe_min, 90 min)",
}

COL_MATRIZ = {
    "cod_ibge": COL_TEMPO["cod_ibge"],
    "origem": "Ponto de partida: centroide ou sede do município",
    "sigla": "Sigla da unidade da Polícia Científica",
    "km": "Distância de carro pela estrada, em km",
    "minutos": "Tempo de carro, em minutos (sem trânsito)",
    "rank_tempo": "Posição da unidade pelo tempo, para esse município e partida (1 = mais rápida)",
}

COL_MATRIZ_MUNICIPIOS = {
    "cod_origem": "Código IBGE do município de partida",
    "origem": "Ponto de partida no município de origem: centroide ou sede (como em matriz_tempo)",
    "cod_destino": "Código IBGE do município de chegada (chega na sede, onde ficaria um núcleo novo)",
    "km": COL_MATRIZ["km"],
    "minutos": COL_MATRIZ["minutos"],
}

COL_UNIDADES = {
    "sigla": "Sigla da unidade", "nome": "Nome da unidade", "municipio": "Município da unidade",
    "cod_ibge": "Código IBGE do município da unidade", "lat": "Latitude usada (geo.unidades_pci)",
    "lon": "Longitude usada", "lat_via": "Latitude do ponto na via onde o OSRM encaixou a unidade",
    "lon_via": "Longitude do ponto na via", "acesso_m": "Distância da coordenada até a via, em metros",
}

COL_N2 = {
    "indicador": "O que foi comparado",
    "n2": "Valor da análise preliminar da N2 (sem código)",
    "osrm_centroide": "Valor refeito aqui, saindo do centroide (mesma partida da N2)",
    "osrm_sede": "Valor refeito aqui, saindo da sede do município",
    "diferenca": "osrm_centroide menos n2",
    "diferenca_pct": "Diferença em % do valor da N2",
}

COL_GOOGLE = {
    "cod_ibge": COL_TEMPO["cod_ibge"], "municipio": COL_TEMPO["municipio"], "pci_sigla": COL_TEMPO["pci_sigla"],
    "osrm_km": "km pelo OSRM", "osrm_min": "minutos pelo OSRM",
    "google_km": "km pelo Google Maps (preenchido à mão em config/fontes/osrm.toml)",
    "google_min": "minutos pelo Google Maps, sem trânsito (preenchido à mão)",
    "dif_km": "osrm_km menos google_km", "dif_min": "osrm_min menos google_min",
    "dif_min_pct": "dif_min em % do tempo do Google",
    "consultado_em": "Data da consulta ao Google Maps", "observacao": "Observação de quem conferiu",
    "link_google_maps": "Link do mesmo trajeto no Google Maps (centroide até a unidade)",
}

COL_FRESCOR = {
    "recurso": "Recurso coletado (ver config/fontes/osrm.toml)",
    "descricao": "O que o recurso traz",
    "periodicidade": "Periodicidade de atualização (config/pipeline.toml [atualizacao.periodicidades])",
    "ttl_horas": "Validade de uma coleta, em horas",
    "ultima_coleta": "Última vez que o OSRM foi consultado",
    "ultima_mudanca": "Quando chegou o conteúdo vigente (última vez que ele mudou)",
    "referencia_fonte": "Data de referência informada pela fonte (o OSRM não informa)",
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
    WHERE fonte = 'osrm' AND camada = 'bronze' AND verificado_em IS NOT NULL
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
FROM osrm.recursos r
LEFT JOIN bronze b USING (recurso)
ORDER BY r.recurso
"""

SQL_MATRIZ = """
SELECT cod_ibge, origem, sigla, round(distancia_m / 1000, 1) AS km, round(duracao_s / 60, 1) AS minutos,
       CAST(rank() OVER (PARTITION BY cod_ibge, origem ORDER BY duracao_s) AS INTEGER) AS rank_tempo
FROM matriz_silver
ORDER BY cod_ibge, origem, rank_tempo
"""

SQL_MATRIZ_MUNICIPIOS = """
SELECT cod_origem, origem, cod_destino, round(distancia_m / 1000, 1) AS km, round(duracao_s / 60, 1) AS minutos
FROM matriz_municipios_silver
ORDER BY cod_origem, origem, cod_destino
"""

SQL_TEMPO = """
WITH melhor AS (
    SELECT cod_ibge, origem,
           arg_min(sigla, duracao_s) AS sigla_t, min(duracao_s) AS dur_t, arg_min(distancia_m, duracao_s) AS dist_t,
           arg_min(sigla, distancia_m) AS sigla_d, min(distancia_m) AS dist_d
    FROM matriz_silver GROUP BY cod_ibge, origem
), c AS (SELECT * FROM melhor WHERE origem = 'centroide'),
   s AS (SELECT * FROM melhor WHERE origem = 'sede'),
   o AS (SELECT * FROM origens_silver WHERE origem = 'centroide')
SELECT d.cod_ibge, d.nome AS municipio, d.regiao_intermediaria, d.populacao_2022,
       o.lat AS origem_lat, o.lon AS origem_lon, round(o.acesso_m) AS acesso_origem_m,
       c.sigla_t AS pci_sigla, u.municipio AS pci_municipio,
       round(c.dist_t / 1000, 1) AS km_estrada, round(c.dur_t / 60, 1) AS minutos,
       CAST(CAST(round(c.dur_t / 60) AS INTEGER) // 60 AS VARCHAR) || 'h'
           || lpad(CAST(CAST(round(c.dur_t / 60) AS INTEGER) % 60 AS VARCHAR), 2, '0') AS tempo_hhmm,
       c.sigla_d AS pci_mais_perto_km_sigla, round(c.dist_d / 1000, 1) AS km_pci_mais_perto_km,
       s.sigla_t AS pci_sigla_sede, round(s.dist_t / 1000, 1) AS km_estrada_sede, round(s.dur_t / 60, 1) AS minutos_sede,
       round(a.distancia_centroide_linha_reta_km, 1) AS km_linha_reta, round(a.distancia_rodoviaria_km, 1) AS km_malha_geo,
       c.dist_t / 1000 > {distante_km} AS acima_km,
       c.dur_t / 60 > {longe_min} AS acima_min
FROM geo_base.geo.dim_municipios d
LEFT JOIN c USING (cod_ibge)
LEFT JOIN s USING (cod_ibge)
LEFT JOIN o USING (cod_ibge)
LEFT JOIN unidades_silver u ON u.sigla = c.sigla_t
LEFT JOIN geo_base.geo.acessibilidade_pci a USING (cod_ibge)
ORDER BY d.cod_ibge
"""

SQL_N2 = """
WITH t AS (SELECT * FROM osrm.tempo_pci), v AS (
    SELECT 1 AS ordem, 'municípios a mais de {distante_km:g} km pela estrada' AS indicador, {municipios_acima_50km} AS n2,
           (SELECT count(*) FILTER (km_estrada > {distante_km}) FROM t) AS osrm_centroide,
           (SELECT count(*) FILTER (km_estrada_sede > {distante_km}) FROM t) AS osrm_sede
    UNION ALL
    SELECT 2, 'habitantes nesses municípios', {habitantes_acima_50km},
           (SELECT sum(populacao_2022) FILTER (km_estrada > {distante_km}) FROM t),
           (SELECT sum(populacao_2022) FILTER (km_estrada_sede > {distante_km}) FROM t)
    UNION ALL
    SELECT 3, 'municípios a mais de {longe_min:g} min (1h30)', {municipios_acima_90min},
           (SELECT count(*) FILTER (minutos > {longe_min}) FROM t),
           (SELECT count(*) FILTER (minutos_sede > {longe_min}) FROM t)
    UNION ALL
    SELECT 4, 'Rio do Campo: km pela estrada', {rio_do_campo_km},
           (SELECT km_estrada FROM t WHERE cod_ibge = '4214508'),
           (SELECT km_estrada_sede FROM t WHERE cod_ibge = '4214508')
    UNION ALL
    SELECT 5, 'Rio do Campo: minutos', {rio_do_campo_min},
           (SELECT minutos FROM t WHERE cod_ibge = '4214508'),
           (SELECT minutos_sede FROM t WHERE cod_ibge = '4214508')
    UNION ALL
    SELECT 6, 'mediana do tempo até a PCI (min), 295 municípios', {mediana_min},
           (SELECT median(minutos) FROM t), (SELECT median(minutos_sede) FROM t)
)
SELECT indicador, CAST(n2 AS DOUBLE) AS n2, round(CAST(osrm_centroide AS DOUBLE), 1) AS osrm_centroide,
       round(CAST(osrm_sede AS DOUBLE), 1) AS osrm_sede,
       round(osrm_centroide - n2, 1) AS diferenca, round((osrm_centroide - n2) * 100.0 / n2, 1) AS diferenca_pct
FROM v ORDER BY ordem
"""

SQL_GOOGLE = """
SELECT t.cod_ibge, t.municipio, t.pci_sigla, t.km_estrada AS osrm_km, t.minutos AS osrm_min,
       g.google_km, g.google_min,
       round(t.km_estrada - g.google_km, 1) AS dif_km, round(t.minutos - g.google_min, 1) AS dif_min,
       round((t.minutos - g.google_min) * 100.0 / g.google_min, 1) AS dif_min_pct,
       g.consultado_em, g.observacao,
       'https://www.google.com/maps/dir/?api=1&travelmode=driving&origin=' || t.origem_lat || ',' || t.origem_lon
           || '&destination=' || u.lat || ',' || u.lon AS link_google_maps
FROM google_conferencia g
JOIN osrm.tempo_pci t USING (cod_ibge)
LEFT JOIN unidades_silver u ON u.sigla = t.pci_sigla
ORDER BY g.ordem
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


def _conferencia(cfg: Dict[str, Any]) -> pl.DataFrame:
    """Os trajetos do TOML; google_km/google_min ficam nulos até alguém conferir."""
    return pl.DataFrame([{"ordem": i, "cod_ibge": str(t["cod_ibge"]), "google_km": t.get("google_km"),
                          "google_min": t.get("google_min"), "consultado_em": t.get("consultado_em"),
                          "observacao": t.get("observacao")} for i, t in enumerate(cfg.get("conferencia", []))],
                        schema={"ordem": pl.Int64, "cod_ibge": pl.Utf8, "google_km": pl.Float64,
                                "google_min": pl.Float64, "consultado_em": pl.Utf8, "observacao": pl.Utf8})


def construir(ex: Execucao, cfg: Dict[str, Any], hashes_silver: Dict[str, str], forcar: bool = False) -> Dict[str, Any]:
    t0 = time.time()
    entrada = hash_combinado({**hashes_silver, "_codigo": _hash_codigo(), "_geo": _hash_geo(),
                              "_cfg": str([cfg["limites"], cfg["n2"], cfg.get("conferencia", [])])})
    anterior = ultima_carga(FONTE, "gold", "gold", ("ok", "sem_mudanca"))
    if not forcar and anterior and anterior["hash_entrada"] == entrada:
        ex.registrar_carga("gold", "gold", "sem_mudanca", hash_entrada=entrada, inicio=t0)
        return {"status": "sem_mudanca", "hash_entrada": entrada}

    lim, n2 = cfg["limites"], cfg["n2"]
    recursos = pl.DataFrame(atualizacao.tabela_recursos(cfg), infer_schema_length=None)
    contagens: Dict[str, int] = {}
    with base.conexao(FONTE) as con:
        _anexar_geo(con)
        for t in ("matriz", "origens", "unidades", "matriz_municipios"):
            con.register(f"{t}_silver", silver.ler(t).drop("_bronze_sha", "_coletado_em").to_arrow())
        con.register("google_conferencia", _conferencia(cfg).to_arrow())
        grava = lambda nome, dados, desc, cols, chave=None: contagens.__setitem__(  # noqa: E731
            nome, base.gravar_tabela(con, FONTE, nome, dados, fonte=FONTE, descricao=desc, colunas=cols,
                                     chave=chave, id_execucao=ex.id_execucao))
        grava("matriz_tempo", SQL_MATRIZ, "Tempo e distância de carro de cada município (centroide e sede) até cada "
              "unidade da Polícia Científica (OSRM)", COL_MATRIZ, "cod_ibge, origem, sigla")
        grava("matriz_municipios", SQL_MATRIZ_MUNICIPIOS, "Tempo e distância de carro de cada município (centroide "
              "e sede) até a sede de cada um dos 295 municípios (OSRM), para simular núcleos novos", COL_MATRIZ_MUNICIPIOS,
              "cod_origem, origem, cod_destino")
        grava("unidades", "SELECT * FROM unidades_silver ORDER BY sigla",
              "Unidades da Polícia Científica usadas como chegada e o encaixe na malha do OSRM", COL_UNIDADES, "sigla")
        grava("tempo_pci", SQL_TEMPO.format(distante_km=float(lim["distante_km"]), longe_min=float(lim["longe_min"])),
              "Tempo e distância pela estrada do centroide de cada município até a unidade da Polícia Científica "
              "mais próxima pelo tempo (OSRM, carro, sem trânsito)", COL_TEMPO, "cod_ibge")
        grava("comparacao_n2", SQL_N2.format(distante_km=float(lim["distante_km"]), longe_min=float(lim["longe_min"]),
                                             **n2),
              "Números da análise preliminar da N2 comparados com os refeitos em código", COL_N2)
        grava("conferencia_google", SQL_GOOGLE, "Trajetos conferidos no Google Maps (valores do Google em "
              "config/fontes/osrm.toml)", COL_GOOGLE, "cod_ibge")
        grava("recursos", recursos.to_arrow(), "Recursos coletados e periodicidade de atualização",
              {"recurso": "Recurso", "descricao": "O que traz", "periodicidade": "Periodicidade", "ttl_horas": "Validade (h)"})
        base.criar_visao(con, FONTE, "v_frescor", SQL_V_FRESCOR, fonte=FONTE, id_execucao=ex.id_execucao,
                         colunas=COL_FRESCOR, descricao="Frescor de cada recurso: última coleta, mudança e vencimento")
    for nome, n in contagens.items():
        log.info("gold %s.%-20s %6d linhas", FONTE, nome, n)
    ex.registrar_carga("gold", "gold", "ok", linhas=sum(contagens.values()), hash_entrada=entrada, inicio=t0,
                       mensagem=", ".join(f"{k}={v}" for k, v in contagens.items()))
    return {"status": "ok", "hash_entrada": entrada, "contagens": contagens}
