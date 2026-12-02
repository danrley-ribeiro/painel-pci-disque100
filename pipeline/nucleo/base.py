"""Bases DuckDB.

- `data/database/fontes/fonte_<fonte>.duckdb`: a base de cada fonte, com o esquema
  dela e o `meta` dela. Só o pipeline daquela fonte escreve ali, então cada
  dupla commita o próprio arquivo sem conflito com as outras;
- `data/database/grupo3.duckdb`: a base de trabalho, montada por
  `python -m pipeline montar` a partir das bases das fontes (ver montagem.py).

Convenções que valem para todas as fontes:
- um esquema por fonte (`geo`, `disque100`, `tabnet_dive`, `unidades`, `ibge`);
- o esquema `meta` guarda o controle de execuções e cargas, os resultados do
  portão de qualidade e o catálogo de tabelas;
- a chave de município é sempre `cod_ibge` (VARCHAR de 7 dígitos);
- toda tabela gold é gravada inteira numa transação (CREATE OR REPLACE), então
  rodar de novo não duplica nada e quem lê nunca vê uma tabela pela metade;
- toda tabela e coluna gold leva descrição (COMMENT ON), que vira o catálogo.
"""

from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

import duckdb

from pipeline.nucleo.config import carregar

DDL_META = """
CREATE SCHEMA IF NOT EXISTS meta;

CREATE TABLE IF NOT EXISTS meta.execucoes (
    id_execucao   VARCHAR PRIMARY KEY,
    fonte         VARCHAR NOT NULL,
    gatilho       VARCHAR NOT NULL,      -- manual | forcado | observacao
    inicio        TIMESTAMPTZ NOT NULL,
    fim           TIMESTAMPTZ,
    status        VARCHAR NOT NULL,      -- em_andamento | ok | sem_mudanca | falha | interrompida
    mensagem      VARCHAR,
    parametros    JSON
);

CREATE TABLE IF NOT EXISTS meta.cargas (
    id_carga            VARCHAR PRIMARY KEY,
    id_execucao         VARCHAR NOT NULL,
    fonte               VARCHAR NOT NULL,
    recurso             VARCHAR NOT NULL,    -- recurso coletado ou tabela gerada
    camada              VARCHAR NOT NULL,    -- bronze | silver | gold
    status              VARCHAR NOT NULL,    -- nova | sem_mudanca | reaproveitada | ok | bloqueada | falha
    linhas              BIGINT,
    linhas_quarentena   BIGINT,
    hash_conteudo       VARCHAR,             -- SHA-256 do arquivo bronze ou do dado gravado
    hash_entrada        VARCHAR,             -- SHA-256 combinado das entradas (linhagem)
    periodo_referencia  VARCHAR,             -- período coberto pelo dado (ex.: 2022, 2026-10)
    referencia_fonte    VARCHAR,             -- data de referência informada pela fonte
    arquivo             VARCHAR,
    inicio              TIMESTAMPTZ NOT NULL,
    fim                 TIMESTAMPTZ,
    duracao_s           DOUBLE,
    mensagem            VARCHAR,
    versao_em           TIMESTAMPTZ,         -- bronze: quando o conteúdo vigente chegou (última mudança)
    verificado_em       TIMESTAMPTZ          -- bronze: última consulta à fonte
);
-- bases criadas antes destas colunas
ALTER TABLE meta.cargas ADD COLUMN IF NOT EXISTS versao_em TIMESTAMPTZ;
ALTER TABLE meta.cargas ADD COLUMN IF NOT EXISTS verificado_em TIMESTAMPTZ;

CREATE TABLE IF NOT EXISTS meta.qualidade (
    id_execucao   VARCHAR NOT NULL,
    fonte         VARCHAR NOT NULL,
    tabela        VARCHAR NOT NULL,
    regra         VARCHAR NOT NULL,
    descricao     VARCHAR,
    severidade    VARCHAR NOT NULL,      -- bloqueia | quarentena | alerta
    avaliadas     BIGINT,
    falhas        BIGINT,
    aprovada      BOOLEAN,
    exemplos      VARCHAR,
    avaliado_em   TIMESTAMPTZ NOT NULL
);

CREATE OR REPLACE VIEW meta.v_cargas AS
SELECT fonte, recurso, camada, status, periodo_referencia AS periodo, linhas,
       fim AS data_carga, hash_conteudo AS hash_arquivo, arquivo, id_execucao
FROM meta.cargas;

CREATE TABLE IF NOT EXISTS meta.catalogo (
    esquema        VARCHAR NOT NULL,
    tabela         VARCHAR NOT NULL,
    camada         VARCHAR NOT NULL,
    fonte          VARCHAR NOT NULL,
    descricao      VARCHAR,
    chave          VARCHAR,
    linhas         BIGINT,
    colunas        JSON,
    atualizado_em  TIMESTAMPTZ NOT NULL,
    id_execucao    VARCHAR,
    PRIMARY KEY (esquema, tabela)
);
"""


def caminho_base(fonte: Optional[str] = None) -> str:
    """Arquivo da fonte (`fontes/fonte_<fonte>.duckdb`) ou, sem fonte, a base de trabalho montada."""
    c = carregar().caminhos
    if fonte is None:
        return str(c.base_duckdb)
    c.bases_fontes.mkdir(parents=True, exist_ok=True)
    # prefixo "fonte_": um arquivo geo.duckdb viraria o catálogo "geo" e colidiria com o esquema geo
    return str(c.bases_fontes / f"fonte_{fonte}.duckdb")


def _tentar_arquivo(acao):
    # No Windows o git status do editor pode abrir o binário por instantes,
    # impedindo uma nova conexão mesmo após a conexão anterior ser fechada.
    for tentativa in range(10):
        try:
            return acao()
        except (duckdb.IOException, PermissionError) as erro:
            bloqueado = (isinstance(erro, PermissionError) and getattr(erro, "winerror", None) in (5, 32, 33))
            bloqueado = bloqueado or any(t in str(erro).lower() for t in (
                "already open", "being used", "sendo usado", "lock on file"))
            if sys.platform != "win32" or not bloqueado or tentativa == 9:
                raise
            time.sleep(min(0.1 * 2 ** tentativa, 1.0))


def substituir_arquivo(origem, destino):
    """Substituição atômica, tolerando a leitura transitória do Git no Windows."""
    return _tentar_arquivo(lambda: os.replace(origem, destino))


def conectar(fonte: Optional[str] = None, somente_leitura: bool = False) -> duckdb.DuckDBPyConnection:
    con = _tentar_arquivo(lambda: duckdb.connect(caminho_base(fonte), read_only=somente_leitura))
    if not somente_leitura:
        con.execute(DDL_META)
    return con


@contextmanager
def conexao(fonte: Optional[str] = None, somente_leitura: bool = False) -> Iterator[duckdb.DuckDBPyConnection]:
    """Conexão com a base da fonte; `fonte=None` abre a base de trabalho (grupo3.duckdb)."""
    con = conectar(fonte, somente_leitura)
    try:
        yield con
    finally:
        con.close()


def compactar(fonte: str) -> int:
    """Regrava a base da fonte num arquivo novo e enxuto; devolve o tamanho em bytes.

    O DuckDB não devolve ao disco o espaço das tabelas substituídas; como o
    arquivo vai para o git, ele é compactado sempre que o gold é refeito.
    Descrições, visões e o meta são preservados (COPY FROM DATABASE).
    """
    import os
    from pathlib import Path

    origem = Path(caminho_base(fonte))
    temporario = origem.with_name(origem.stem + ".compactando.duckdb")
    temporario.unlink(missing_ok=True)
    con = duckdb.connect()
    try:
        con.execute(f"ATTACH {_aspas(origem.as_posix())} AS origem (READ_ONLY)")
        con.execute(f"ATTACH {_aspas(temporario.as_posix())} AS destino")
        con.execute("COPY FROM DATABASE origem TO destino")
    finally:
        con.close()
    substituir_arquivo(temporario, origem)
    return origem.stat().st_size


def _aspas(texto: str) -> str:
    return "'" + str(texto).replace("'", "''") + "'"


def gravar_tabela(
    con: duckdb.DuckDBPyConnection,
    esquema: str,
    tabela: str,
    dados: Any,
    *,
    fonte: str,
    descricao: str,
    colunas: Optional[Dict[str, str]] = None,
    chave: Optional[str] = None,
    id_execucao: Optional[str] = None,
) -> int:
    """Grava (substitui) uma tabela gold e registra no catálogo, tudo numa transação.

    `dados` é qualquer coisa que o DuckDB lê direto: DataFrame pandas/polars,
    tabela Arrow ou o texto de uma consulta SQL.
    """
    colunas = colunas or {}
    nome = f"{esquema}.{tabela}"
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {esquema}")
    con.execute("BEGIN TRANSACTION")
    try:
        if isinstance(dados, str):
            con.execute(f"CREATE OR REPLACE TABLE {nome} AS {dados}")
        else:
            con.register("_dados_gravacao", dados)
            con.execute(f"CREATE OR REPLACE TABLE {nome} AS SELECT * FROM _dados_gravacao")
            con.unregister("_dados_gravacao")
        if chave:
            # garante a unicidade da chave antes de liberar a tabela
            dup = con.execute(
                f"SELECT {chave}, count(*) n FROM {nome} GROUP BY ALL HAVING count(*) > 1 LIMIT 5"
            ).fetchall()
            if dup:
                raise ValueError(f"{nome}: chave {chave} duplicada, ex.: {dup}")
        con.execute(f"COMMENT ON TABLE {nome} IS {_aspas(descricao)}")
        existentes = [r[0] for r in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema=? AND table_name=? "
            "ORDER BY ordinal_position", [esquema, tabela]).fetchall()]
        for col in existentes:
            if col in colunas:
                con.execute(f'COMMENT ON COLUMN {nome}."{col}" IS {_aspas(colunas[col])}')
        linhas = con.execute(f"SELECT count(*) FROM {nome}").fetchone()[0]
        tipos = con.execute(
            "SELECT column_name, data_type FROM information_schema.columns WHERE table_schema=? AND table_name=? "
            "ORDER BY ordinal_position", [esquema, tabela]).fetchall()
        meta_colunas = [{"coluna": c, "tipo": t, "descricao": colunas.get(c, "")} for c, t in tipos]
        con.execute(
            "INSERT OR REPLACE INTO meta.catalogo VALUES (?, ?, 'gold', ?, ?, ?, ?, ?, now(), ?)",
            [esquema, tabela, fonte, descricao, chave, linhas, json.dumps(meta_colunas, ensure_ascii=False), id_execucao],
        )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return int(linhas)


def criar_visao(con: duckdb.DuckDBPyConnection, esquema: str, visao: str, sql: str, *,
                fonte: str, descricao: str, colunas: Optional[Dict[str, str]] = None,
                id_execucao: Optional[str] = None) -> None:
    nome = f"{esquema}.{visao}"
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {esquema}")
    con.execute(f"CREATE OR REPLACE VIEW {nome} AS {sql}")
    con.execute(f"COMMENT ON VIEW {nome} IS {_aspas(descricao)}")
    tipos = con.execute(f"DESCRIBE {nome}").fetchall()
    colunas = colunas or {}
    meta_colunas = [{"coluna": r[0], "tipo": r[1], "descricao": colunas.get(r[0], "")} for r in tipos]
    con.execute(
        "INSERT OR REPLACE INTO meta.catalogo VALUES (?, ?, 'gold_visao', ?, ?, NULL, NULL, ?, now(), ?)",
        [esquema, visao, fonte, descricao, json.dumps(meta_colunas, ensure_ascii=False), id_execucao],
    )
