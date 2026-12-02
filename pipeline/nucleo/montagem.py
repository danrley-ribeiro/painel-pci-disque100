"""Monta a base de trabalho `data/database/grupo3.duckdb` a partir das bases das fontes.

Cada fonte grava só no próprio arquivo (`data/database/fontes/fonte_<fonte>.duckdb`).
A montagem copia para um arquivo único:

- o esquema de cada fonte (tabelas, visões e as descrições das colunas);
- um esquema vazio para cada fonte declarada em `config/pipeline.toml` que ainda
  não tem base (o lugar já fica reservado; descrição e responsáveis em `meta.fontes`);
- o `meta` de todas as fontes junto (execuções, cargas, qualidade, catálogo);
- `meta.fontes`: uma linha por fonte, com situação, responsáveis e data.

O arquivo é gerado ao lado e só substitui o anterior no fim, então quem estiver
lendo a base nunca pega uma versão pela metade.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import duckdb

from pipeline import fontes as registro
from pipeline.nucleo import base
from pipeline.nucleo.config import carregar
from pipeline.nucleo.log import obter

log = obter("montagem")

TABELAS_META = ("execucoes", "cargas", "qualidade", "catalogo")


def _aspas(texto: Any) -> str:
    return "'" + str(texto).replace("'", "''") + "'"


def _copiar_esquema(con: duckdb.DuckDBPyConnection, apelido: str, esquema: str) -> Dict[str, int]:
    """Copia tabelas (com comentários) e visões de um esquema da base anexada."""
    contagem: Dict[str, int] = {}
    tabelas = con.execute(
        "SELECT table_name, comment FROM duckdb_tables() WHERE database_name = ? AND schema_name = ? ORDER BY 1",
        [apelido, esquema]).fetchall()
    for tabela, comentario in tabelas:
        con.execute(f"CREATE TABLE {esquema}.{tabela} AS SELECT * FROM {apelido}.{esquema}.{tabela}")
        if comentario:
            con.execute(f"COMMENT ON TABLE {esquema}.{tabela} IS {_aspas(comentario)}")
        for coluna, com_col in con.execute(
                "SELECT column_name, comment FROM duckdb_columns() WHERE database_name = ? AND schema_name = ? "
                "AND table_name = ? AND comment IS NOT NULL", [apelido, esquema, tabela]).fetchall():
            con.execute(f'COMMENT ON COLUMN {esquema}.{tabela}."{coluna}" IS {_aspas(com_col)}')
        contagem[tabela] = con.execute(f"SELECT count(*) FROM {esquema}.{tabela}").fetchone()[0]
    # visões depois das tabelas: o SQL delas aponta para esquema.tabela, que agora existe aqui
    visoes = con.execute(
        "SELECT view_name, sql, comment FROM duckdb_views() WHERE database_name = ? AND schema_name = ? "
        "AND NOT internal ORDER BY 1", [apelido, esquema]).fetchall()
    for visao, sql, comentario in visoes:
        con.execute(sql)
        if comentario:
            con.execute(f"COMMENT ON VIEW {esquema}.{visao} IS {_aspas(comentario)}")
    return contagem


def montar() -> Dict[str, Any]:
    cfg = carregar()
    destino = cfg.caminhos.base_duckdb
    temporario = destino.with_name(destino.stem + ".montando.duckdb")
    temporario.unlink(missing_ok=True)

    resumo: List[Dict[str, Any]] = []
    con = duckdb.connect(str(temporario))
    try:
        con.execute(base.DDL_META)
        con.execute("""CREATE TABLE meta.fontes (
            fonte VARCHAR PRIMARY KEY, esquema VARCHAR, descricao VARCHAR, responsaveis VARCHAR,
            issues VARCHAR, situacao VARCHAR, arquivo VARCHAR, tabelas INTEGER, linhas BIGINT,
            ultima_execucao TIMESTAMPTZ, montado_em TIMESTAMPTZ)""")
        con.execute("COMMENT ON TABLE meta.fontes IS 'Fontes da base: situação, responsáveis e última execução'")

        declaradas = dict(cfg.registro_fontes)
        for nome in registro.FONTES:
            if nome not in declaradas:
                log.warning("fonte %s implementada mas não declarada em config/pipeline.toml [fontes]", nome)
                declaradas[nome] = {"descricao": "(não declarada em config/pipeline.toml)"}
        for nome, info in declaradas.items():
            esquema = info.get("esquema", nome)
            arquivo = Path(base.caminho_base(nome))
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {esquema}")
            situacao, contagem, ultima = "pendente", {}, None
            if arquivo.exists():
                apelido = f"origem_{nome}"
                con.execute(f"ATTACH {_aspas(arquivo.as_posix())} AS {apelido} (READ_ONLY)")
                contagem = _copiar_esquema(con, apelido, esquema)
                for t in TABELAS_META:
                    con.execute(f"INSERT INTO meta.{t} SELECT * FROM {apelido}.meta.{t}")
                ultima = con.execute(f"SELECT max(fim) FROM {apelido}.meta.execucoes").fetchone()[0]
                con.execute(f"DETACH {apelido}")
                situacao = "carregada" if contagem else "sem_tabelas"
            try:
                rel = arquivo.relative_to(cfg.caminhos.raiz).as_posix()
            except ValueError:            # base configurada fora do repositório
                rel = arquivo.as_posix()
            con.execute("INSERT INTO meta.fontes VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
                nome, esquema, info.get("descricao"), ", ".join(info.get("responsaveis", [])),
                ", ".join(f"#{i}" for i in info.get("issues", [])), situacao, rel, len(contagem),
                sum(contagem.values()), ultima, datetime.now(timezone.utc)])
            resumo.append({"fonte": nome, "situacao": situacao, "tabelas": len(contagem),
                           "linhas": sum(contagem.values())})
            log.info("montagem: %-12s %-11s %3d tabelas %9d linhas", nome, situacao, len(contagem),
                     sum(contagem.values()))
        con.execute("CHECKPOINT")
    finally:
        con.close()
    base.substituir_arquivo(temporario, destino)
    return {"arquivo": str(destino), "fontes": resumo}
