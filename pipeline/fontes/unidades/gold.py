"""Gold da fonte unidades: unidades da PCI-SC no esquema `unidades`.

Tabelas:

    unidades.pci_unidades    uma linha por unidade, com município (cod_ibge), coordenada e contato
    unidades.pci_servicos    um bloco por serviço de cada unidade (endereço, telefone, horário)
    unidades.recursos        recursos coletados e periodicidade

Visões:

    unidades.v_frescor       quando cada recurso foi coletado e quando vence

A coordenada da unidade é a do mapa da própria página; sem mapa, vale a da
referência conferida em `config/fontes/unidades.toml`. As duas ficam na tabela
para conferência.
"""

from __future__ import annotations

import math
import re
import time
from pathlib import Path
from typing import Any, Dict, Optional

import polars as pl

from pipeline.fontes.unidades import FONTE, silver
from pipeline.nucleo import atualizacao, base
from pipeline.nucleo.bronze import sha256_texto
from pipeline.nucleo.config import DIR_CONFIG
from pipeline.nucleo.controle import Execucao, hash_combinado, ultima_carga
from pipeline.nucleo.log import obter
from pipeline.nucleo.texto import normalizar_nome

log = obter("unidades.gold")
ESQUEMA = "unidades"


def _km(lat1, lon1, lat2, lon2) -> Optional[float]:
    if None in (lat1, lon1, lat2, lon2):
        return None
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(6371.0088 * 2 * math.asin(math.sqrt(a)), 3)


def _tipo(nome: Optional[str]) -> Optional[str]:
    if not nome:
        return None
    n = normalizar_nome(nome)
    if "SUPERINTENDENCIA" in n:
        return "Superintendência Regional"
    if "NUCLEO" in n:
        return "Núcleo Regional"
    return "Unidade Regional"


def _cidade_do_nome(nome: Optional[str]) -> Optional[str]:
    m = re.search(r"Cient[íi]fica em (.+)$", nome or "", re.IGNORECASE)
    return m.group(1).strip() if m else None


def _codigos_por_nome() -> Dict[str, str]:
    """Nome normalizado -> cod_ibge, da base da fonte geo (se já existir)."""
    caminho = Path(base.caminho_base("geo"))
    if not caminho.exists():
        return {}
    import duckdb

    con = duckdb.connect(str(caminho), read_only=True)
    try:
        return dict(con.execute("SELECT nome_normalizado, cod_ibge FROM geo.municipios_nomes").fetchall())
    except duckdb.Error:
        return {}
    finally:
        con.close()


def construir_unidades(cfg: Dict[str, Any], unidades: pl.DataFrame) -> pl.DataFrame:
    referencia = cfg.get("referencia", {})
    alerta_km = float(cfg["coordenadas"]["alerta_divergencia_km"])
    por_nome: Optional[Dict[str, str]] = None
    linhas = []
    for u in unidades.to_dicts():
        ref = referencia.get(u["slug"], {})
        municipio = ref.get("municipio") or _cidade_do_nome(u["nome"])
        cod = ref.get("cod_ibge")
        origem_mun = "referencia" if cod else None
        if not cod and municipio:
            por_nome = _codigos_por_nome() if por_nome is None else por_nome
            cod = por_nome.get(normalizar_nome(municipio))
            origem_mun = "nome_da_pagina" if cod else None
        if u["lat_mapa"] is not None:
            lat, lon, origem = u["lat_mapa"], u["lon_mapa"], "mapa_da_pagina"
        elif ref.get("lat") is not None:
            lat, lon, origem = float(ref["lat"]), float(ref["lon"]), "referencia"
        else:
            lat, lon, origem = None, None, None
        divergencia = _km(u["lat_mapa"], u["lon_mapa"], ref.get("lat"), ref.get("lon"))
        vinculo = u["vinculacao"]
        superintendencia = _cidade_do_nome(vinculo) if vinculo else None
        if _tipo(u["nome"]) == "Superintendência Regional":
            superintendencia = municipio
        linhas.append({
            "slug": u["slug"], "sigla": u["sigla"], "nome": u["nome"], "tipo": _tipo(u["nome"]),
            "municipio": municipio, "cod_ibge": cod, "origem_municipio": origem_mun,
            "superintendencia": superintendencia, "vinculacao": vinculo,
            "responsavel": u["responsavel"], "email": u["email"],
            "lat": lat, "lon": lon, "origem_coordenada": origem,
            "lat_mapa": u["lat_mapa"], "lon_mapa": u["lon_mapa"],
            "lat_referencia": ref.get("lat"), "lon_referencia": ref.get("lon"),
            "divergencia_referencia_km": divergencia,
            "conferir_coordenada": bool(divergencia is not None and divergencia > alerta_km) or lat is None,
            "rodovia_principal": ref.get("rodovia_principal"),
            "na_lista_do_portal": u["na_lista_do_portal"], "url_oficial": u["url_oficial"],
        })
    df = pl.DataFrame(linhas, infer_schema_length=None).sort("slug")
    for r in df.filter(pl.col("conferir_coordenada")).iter_rows(named=True):
        log.warning("conferir coordenada de %s: mapa e referência a %s km", r["slug"], r["divergencia_referencia_km"])
    sem_mun = df.filter(pl.col("cod_ibge").is_null())
    if sem_mun.height:
        log.warning("unidades sem município identificado (incluir na referência do TOML): %s",
                    ", ".join(sem_mun["slug"]))
    return df


COL_UNIDADES = {
    "slug": "Identificador da unidade no portal (chave)",
    "sigla": "Sigla oficial (ex.: PCI/SCRI/NRARA)",
    "nome": "Nome da unidade como aparece no portal",
    "tipo": "Superintendência Regional ou Núcleo Regional",
    "municipio": "Município da unidade",
    "cod_ibge": "Código IBGE do município da unidade (junção com geo.dim_municipios)",
    "origem_municipio": "referencia (conferido no TOML) ou nome_da_pagina (unidade nova, conferir)",
    "superintendencia": "Município da Superintendência Regional à qual a unidade responde",
    "vinculacao": "Texto do vínculo como aparece no portal",
    "responsavel": "Perito regional ou superintendente responsável",
    "email": "E-mail da unidade",
    "lat": "Latitude usada no projeto",
    "lon": "Longitude usada no projeto",
    "origem_coordenada": "mapa_da_pagina (do portal) ou referencia (TOML, quando a página não tem mapa)",
    "lat_mapa": "Latitude do mapa da página", "lon_mapa": "Longitude do mapa da página",
    "lat_referencia": "Latitude da referência do TOML", "lon_referencia": "Longitude da referência do TOML",
    "divergencia_referencia_km": "Distância entre a coordenada do mapa e a da referência (km)",
    "conferir_coordenada": "Divergência acima do limite do TOML ou unidade sem coordenada",
    "rodovia_principal": "Rodovia de acesso (referência da dupla)",
    "na_lista_do_portal": "A unidade aparece na lista de unidades do portal",
    "url_oficial": "Página da unidade no portal da PCI-SC",
}

COL_SERVICOS = {
    "slug": "Unidade (junção com pci_unidades)",
    "servico": "identificacao, medicina_legal ou criminalistica",
    "rotulo": "Nome do bloco como aparece no portal",
    "endereco": "Endereço do serviço", "bairro": "Bairro", "cep": "CEP",
    "telefone": "Primeiro telefone do bloco", "telefones": "Todos os telefones do bloco",
    "horario": "Horário de atendimento",
    "lat_mapa": "Latitude do mapa do bloco", "lon_mapa": "Longitude do mapa do bloco",
}

COL_RECURSOS = {"recurso": "Nome do recurso", "descricao": "O que é",
                "periodicidade": "Nome da periodicidade (ou personalizada, se veio de ttl_horas)",
                "ttl_horas": "Validade da coleta (h); 0 = a cada execução"}

SQL_V_FRESCOR = """
WITH bronze AS (
    SELECT recurso,
           max(verificado_em) AS ultima_coleta,
           arg_max(versao_em, fim) AS ultima_mudanca,
           arg_max(hash_conteudo, fim) AS hash_atual
    FROM meta.cargas
    WHERE fonte = 'unidades' AND camada = 'bronze' AND verificado_em IS NOT NULL
    GROUP BY recurso
)
SELECT r.recurso, r.descricao, r.periodicidade, r.ttl_horas, b.ultima_coleta, b.ultima_mudanca,
       round(date_diff('second', b.ultima_coleta, now()) / 3600.0, 2) AS idade_horas,
       b.ultima_coleta + to_seconds(CAST(r.ttl_horas * 3600 AS BIGINT)) AS vence_em,
       CASE WHEN r.ttl_horas = 0 THEN 'a_cada_execucao'
            WHEN b.ultima_coleta IS NULL THEN 'nunca_coletado'
            WHEN date_diff('second', b.ultima_coleta, now()) / 3600.0 > r.ttl_horas THEN 'vencido'
            ELSE 'em_dia' END AS situacao,
       left(b.hash_atual, 12) AS hash_atual
FROM unidades.recursos r
LEFT JOIN bronze b USING (recurso)
ORDER BY r.recurso
"""


def construir(ex: Execucao, cfg: Dict[str, Any], hashes_silver: Dict[str, str], forcar: bool = False) -> Dict[str, Any]:
    t0 = time.time()
    entrada = hash_combinado({**hashes_silver, "_config": sha256_texto(DIR_CONFIG / "fontes" / "unidades.toml"),
                              "_codigo": sha256_texto(Path(__file__))})
    anterior = ultima_carga(FONTE, "gold", "gold", ("ok", "sem_mudanca"))
    with base.conexao(FONTE) as con:
        existe = con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='unidades' "
                             "AND table_name='pci_unidades'").fetchone()[0]
    if not forcar and anterior and anterior["hash_entrada"] == entrada and existe:
        ex.registrar_carga("gold", "gold", "sem_mudanca", hash_entrada=entrada, inicio=t0)
        log.info("gold: entradas iguais à última carga, nada a refazer")
        return {"status": "sem_mudanca", "hash_entrada": entrada}

    unidades = construir_unidades(cfg, silver.ler("unidades").drop("_bronze_sha", "_coletado_em"))
    servicos = silver.ler("servicos").drop("_bronze_sha", "_coletado_em").sort("slug", "servico")

    with base.conexao(FONTE) as con:
        n_u = base.gravar_tabela(con, ESQUEMA, "pci_unidades", unidades.to_arrow(), fonte=FONTE,
                                 descricao="Unidades da Polícia Científica de SC, com município, coordenada e contato",
                                 colunas=COL_UNIDADES, chave="slug", id_execucao=ex.id_execucao)
        n_s = base.gravar_tabela(con, ESQUEMA, "pci_servicos", servicos.to_arrow(), fonte=FONTE,
                                 descricao="Serviços de cada unidade da PCI-SC: endereço, telefone e horário",
                                 colunas=COL_SERVICOS, id_execucao=ex.id_execucao)
        base.gravar_tabela(con, ESQUEMA, "recursos", pl.DataFrame(atualizacao.tabela_recursos(cfg)).to_arrow(),
                           fonte=FONTE, descricao="Recursos coletados pela fonte unidades e periodicidade",
                           chave="recurso", colunas=COL_RECURSOS, id_execucao=ex.id_execucao)
        base.criar_visao(con, ESQUEMA, "v_frescor", SQL_V_FRESCOR, fonte=FONTE, id_execucao=ex.id_execucao,
                         descricao="Frescor de cada recurso: última coleta, última mudança, vencimento pela periodicidade")
    log.info("gold unidades.pci_unidades %d linhas, unidades.pci_servicos %d linhas", n_u, n_s)
    ex.registrar_carga("gold", "gold", "ok", linhas=n_u + n_s, hash_entrada=entrada, inicio=t0,
                       mensagem=f"pci_unidades={n_u}, pci_servicos={n_s}")
    return {"status": "ok", "hash_entrada": entrada}
