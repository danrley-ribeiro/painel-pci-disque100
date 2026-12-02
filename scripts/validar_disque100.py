#!/usr/bin/env python3
"""Confere a carga do Disque 100 (#46), sem modificar bases ou exportações.

    python scripts/validar_disque100.py
    python scripts/validar_disque100.py --banco caminho/grupo3.duckdb

Retorno: 0 quando aprovado, 1 para divergências e 2 para entrada ausente/inválida.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pipeline.fontes.disque100.conciliacao import carregar_referencia, conciliar_arquivos


def validar(con, cfg, processados):
    resultados = []

    def conferir(condicao, descricao):
        resultados.append(bool(condicao))
        print(f"[{'OK' if condicao else 'FALHA'}] {descricao}")

    def contar(sql, parametros=None):
        return con.execute(sql, parametros or []).fetchone()[0]

    relatorio = json.loads((processados / "sc_conciliacao_disque100.json").read_text(encoding="utf-8"))
    ano = int(cfg["funil"]["ano_inicial"])
    categorias = cfg["funil"]["categorias_periciais"]
    permitidas = ("CRIMES_INTEGRIDADE_FISICA_E_TORTURA", "CRIMES_SEXUAIS")
    conferir(set(categorias) == set(permitidas), "Categorias periciais: integridade física/tortura e crimes sexuais")
    total = contar("SELECT count(*) FROM disque100.fato_denuncias")
    invalidos = contar("""SELECT count(*) FROM disque100.fato_denuncias WHERE
        ano IS NULL OR ano < ? OR cod_ibge IS NULL OR
        NOT coalesce(regexp_full_match(cod_ibge, '42[0-9]{5}'), false) OR
        sem_grupo IS DISTINCT FROM 0 OR NOT (coalesce(is_crianca=1,false) OR coalesce(is_idoso=1,false)) OR
        categoria_penal IS NULL OR categoria_penal NOT IN (?,?)""", [ano, *permitidas])
    conferir(total > 0 and invalidos == 0,
             f"Base final: {total:,} registros; {invalidos:,} fora do recorte pericial de crianças e idosos")
    conferir(contar("SELECT count(*)-count(DISTINCT id_fato) FROM disque100.fato_denuncias") == 0
             and contar("SELECT count(*) FROM disque100.fato_denuncias WHERE id_fato IS NULL") == 0,
             "Identificadores de registro preenchidos e únicos")

    filtros = {
        "base_bruta": f"ano >= {ano}",
        "territorial": f"ano >= {ano} AND cod_ibge IS NOT NULL",
    }
    # Parâmetros de categorias vêm do TOML, escapados como literais SQL.
    cats = ",".join("'" + c.replace("'", "''") + "'" for c in categorias)
    filtros["pericial"] = filtros["territorial"] + f" AND categoria_penal IN ({cats})"
    filtros["rotulado"] = filtros["pericial"] + " AND sem_grupo=0"
    filtros["criancas_idosos"] = filtros["rotulado"] + " AND (is_crianca=1 OR is_idoso=1)"
    salvo = {r["etapa"]: r for r in relatorio["funil_pericial"]}
    tabela_funil = con.execute("SELECT * FROM disque100.funil_pericial ORDER BY ordem")
    nomes = [c[0] for c in tabela_funil.description]
    linhas = {r["etapa"]: r for r in (dict(zip(nomes, l)) for l in tabela_funil.fetchall())}
    conferir(set(linhas) == set(filtros) == set(salvo), "Cinco etapas do funil presentes no banco e no relatório")
    for etapa, filtro in filtros.items():
        registros, denuncias = con.execute(
            "SELECT count(*),count(DISTINCT CASE WHEN grain_denuncia_confiavel=1 THEN id_denuncia END) "
            f"FROM disque100.registros_sc WHERE {filtro}").fetchone()
        referencia = cfg["referencia_n2"][etapa]
        referencia_denuncias = cfg["referencia_n2"][f"denuncias_{etapa}"]
        esperado = {"registros": registros, "denuncias": denuncias, "registros_n2": referencia,
                    "denuncias_n2": referencia_denuncias, "diferenca_registros": registros-referencia,
                    "diferenca_denuncias": denuncias-referencia_denuncias}
        conferir(all(linhas.get(etapa, {}).get(c) == v == salvo.get(etapa, {}).get(c)
                     for c, v in esperado.items()), f"Funil {etapa}: banco e JSON conferem com a recontagem")
        if registros != referencia or denuncias != referencia_denuncias:
            print(f"  N2: {referencia:,} registros / {referencia_denuncias:,} denúncias; "
                  f"atual: {registros:,} / {denuncias:,}. "
                  "Diferença registrada; consultar docs/pipeline/disque100.md.")

    filtro_final = filtros["criancas_idosos"]
    conferir(contar(f"""SELECT count(*) FROM (
        (SELECT * FROM disque100.fato_denuncias EXCEPT ALL
         SELECT * FROM disque100.registros_sc WHERE {filtro_final}) UNION ALL
        (SELECT * FROM disque100.registros_sc WHERE {filtro_final} EXCEPT ALL
         SELECT * FROM disque100.fato_denuncias))""") == 0,
        "Base final corresponde integralmente ao último filtro do universo de SC")

    colunas = dict((r[0], r[1]) for r in con.execute("DESCRIBE disque100.fato_denuncias").fetchall())
    conferir(colunas.get("data_cadastro") == "TIMESTAMP" and
             colunas.get("relacao_vitima_suspeito") == "VARCHAR" and
             "data_cadastro_original" in colunas and "relacao_vitima_suspeito_original" in colunas,
             "Data de cadastro e relação vítima-suspeito preservadas com seus campos originais (#41)")
    datas_nulas = contar("SELECT count(*) FROM disque100.fato_denuncias WHERE data_cadastro IS NULL")
    conferir(datas_nulas == 0, f"Datas de cadastro: {datas_nulas:,} ausentes na base final")
    conferir(contar("""SELECT coalesce(sum(n),0) FROM (SELECT date_trunc('month',data_cadastro) mes,
        count(*) n FROM disque100.fato_denuncias GROUP BY 1)""") == total,
        "Agregação mensal preserva o total de registros (#31)")
    conferir(contar("""SELECT count(*) FROM disque100.fato_denuncias
        WHERE relacao_vitima_suspeito IS NOT NULL AND relacao_vitima_suspeito_original IS NULL""") == 0,
        "Relações normalizadas mantêm o valor de origem")
    print(f"  Relações ausentes na fonte: {contar('SELECT count(*) FROM disque100.fato_denuncias WHERE relacao_vitima_suspeito IS NULL'):,}")

    sem_grupo = contar("SELECT count(*) FROM disque100.fato_pericial_sem_grupo")
    conferir(sem_grupo == contar(f"SELECT count(*) FROM disque100.registros_sc WHERE {filtros['pericial']} AND sem_grupo=1")
             and sem_grupo == relatorio["registros_sem_grupo_periciais"]
             and contar("SELECT count(*) FROM disque100.fato_pericial_sem_grupo WHERE sem_grupo IS DISTINCT FROM 1") == 0
             and contar("SELECT count(*) FROM disque100.fato_denuncias JOIN disque100.fato_pericial_sem_grupo USING(id_fato)") == 0,
             f"Entrada #33: {sem_grupo:,} registros sem grupo, separados da base final")
    conferir(contar("""SELECT count(*)-count(DISTINCT id_fato) FROM disque100.fato_pericial_sem_grupo""") == 0
             and contar("SELECT count(*) FROM disque100.fato_pericial_sem_grupo WHERE id_fato IS NULL") == 0,
             "Entrada #33: identificadores preenchidos e únicos")
    esperado_sem_grupo = (
        "SELECT *, CASE WHEN NOT grupo_vulneravel_coluna_presente THEN 'coluna_grupo_ausente' "
        "WHEN grupo_vulneravel IS NULL THEN 'grupo_nao_informado' ELSE 'grupo_nao_classificado' END AS motivo_separacao "
        f"FROM disque100.registros_sc WHERE {filtros['pericial']} AND sem_grupo=1")
    conferir(contar(f"""SELECT count(*) FROM (
        (SELECT * FROM disque100.fato_pericial_sem_grupo EXCEPT ALL {esperado_sem_grupo}) UNION ALL
        ({esperado_sem_grupo} EXCEPT ALL SELECT * FROM disque100.fato_pericial_sem_grupo))""") == 0,
        "Entrada #33 corresponde integralmente ao recorte pericial sem grupo e ao motivo de separação")

    for tabela, nome in (("fato_denuncias", "sc_pericial_criancas_idosos.parquet"),
                        ("fato_pericial_sem_grupo", "sc_pericial_sem_grupo.parquet")):
        arquivo = str(processados / nome)
        conferir(contar(f"""SELECT count(*) FROM (
            (SELECT * FROM disque100.{tabela} EXCEPT ALL SELECT * FROM read_parquet(?)) UNION ALL
            (SELECT * FROM read_parquet(?) EXCEPT ALL SELECT * FROM disque100.{tabela}))""", [arquivo, arquivo]) == 0,
            f"Exportação {nome} idêntica à tabela, incluindo multiplicidade das linhas")

    decisao = relatorio["decisao_crimes_contra_a_vida"]
    vida = contar("SELECT count(*) FROM disque100.registros_sc WHERE ano>=? AND categoria_penal='CRIMES_CONTRA_A_VIDA'", [ano])
    vida_municipio = contar("""SELECT count(*) FROM disque100.registros_sc
        WHERE ano>=? AND cod_ibge IS NOT NULL AND categoria_penal='CRIMES_CONTRA_A_VIDA'""", [ano])
    conferir(decisao["incluidos"] is False and bool(decisao["justificativa"])
             and decisao["registros_sc_desde_2021"] == vida
             and decisao["registros_com_municipio_desde_2021"] == vida_municipio
             and contar("""SELECT count(*) FROM disque100.fato_denuncias
                 WHERE categoria_penal IN ('CRIMES_CONTRA_A_VIDA','REDE_DE_PROTECAO_SOCIAL')""") == 0,
             f"Crimes contra a vida excluídos: {vida:,} no universo / {vida_municipio:,} com município; decisão documentada")
    referencia = carregar_referencia(cfg, RAIZ)
    conciliacao = conciliar_arquivos(con, cfg, relatorio["inventario"], referencia)
    conferir(relatorio["hash_base_anterior"] == referencia["sha256_base_anterior"],
             "Snapshot legado corresponde à referência histórica configurada")
    problemas = [r for r in conciliacao if r["status"] not in ("conciliado", "novo")]
    conferir(not problemas, "Arquivos históricos conciliados; períodos novos separados da referência")
    for r in conciliacao:
        if r["status"] != "conciliado":
            print(f"  {r['arquivo_origem']}: {r['status']} ({r['registros']:,} registros)")
    # Relatórios anteriores não tinham esta seção; a recontagem acima também os valida.
    if "conciliacao_arquivos" in relatorio:
        conferir(relatorio["conciliacao_arquivos"] == conciliacao,
                 "Conciliação por arquivo do JSON confere com a recontagem e os hashes de referência")
    falhas = resultados.count(False)
    print(f"\n{len(resultados)-falhas}/{len(resultados)} verificações aprovadas; {falhas} falhas.")
    return 1 if falhas else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--banco", type=Path, default=RAIZ / "data/database/grupo3.duckdb")
    parser.add_argument("--processados", type=Path, default=RAIZ / "data/processed")
    parser.add_argument("--config", type=Path, default=RAIZ / "config/fontes/disque100.toml")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if not args.banco.is_file():
            raise FileNotFoundError(f"Base não encontrada: {args.banco}. Execute python -m pipeline montar.")
        cfg = tomllib.loads(args.config.read_text(encoding="utf-8"))
        with duckdb.connect(str(args.banco), read_only=True) as con:
            return validar(con, cfg, args.processados)
    except (OSError, ValueError, KeyError, duckdb.Error) as erro:
        print(f"[ERRO] Não foi possível concluir a validação: {erro}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
