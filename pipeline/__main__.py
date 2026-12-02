"""Linha de comando do pipeline.

    python -m pipeline geo                     # atualiza uma fonte (só refaz o que mudou)
    python -m pipeline geo --forcar            # ignora periodicidade e hashes, refaz tudo
    python -m pipeline geo --somente osm_rodovias osm_ferrovias
    python -m pipeline geo --observar          # fica rodando; ciclo = próximo vencimento
    python -m pipeline geo --observar 900      # ... ou a cada 900 s (piso em config/pipeline.toml)
    python -m pipeline geo --frescor           # quando cada recurso foi coletado e quando vence

    python -m pipeline todas                   # roda todas as fontes e monta a base de trabalho
    python -m pipeline todas --do-zero         # apaga bases e silver e gera tudo de novo
    python -m pipeline montar                  # só junta as bases das fontes em grupo3.duckdb
    python -m pipeline fontes                  # lista as fontes e a situação de cada uma
    python -m pipeline nova-fonte tabnet_dive  # cria o esqueleto de uma fonte no padrão
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from pipeline import fontes

COMANDOS = ("todas", "montar", "fontes", "nova-fonte")


def _listar() -> int:
    from pipeline.nucleo import base
    from pipeline.nucleo.config import carregar

    for nome, info in carregar().registro_fontes.items():
        implementada = "implementada" if nome in fontes.FONTES else "pendente"
        arquivo = Path(base.caminho_base(nome))
        tamanho = f"{arquivo.stat().st_size / 1e6:.1f} MB" if arquivo.exists() else "sem base"
        print(f"{nome:12} {implementada:12} {tamanho:9} {', '.join(info.get('responsaveis', [])):20} "
              f"{info.get('descricao', '')}")
    return 0


def _montar() -> int:
    from pipeline.nucleo import montagem

    res = montagem.montar()
    print(f"base de trabalho: {res['arquivo']}")
    for f in res["fontes"]:
        print(f"  {f['fonte']:12} {f['situacao']:11} {f['tabelas']:3} tabelas {f['linhas']:>9} linhas")
    return 0


# Mesmo cálculo das visões <fonte>.v_frescor, para a fonte que não criou a visão:
# lê só meta.cargas e a periodicidade do TOML.
SQL_FRESCOR = """
WITH bronze AS (
    SELECT recurso,
           max(verificado_em) AS ultima_coleta,
           arg_max(versao_em, fim) AS ultima_mudanca,
           arg_max(hash_conteudo, fim) AS hash_atual,
           arg_max(referencia_fonte, fim) FILTER (referencia_fonte IS NOT NULL) AS referencia_fonte
    FROM meta.cargas
    WHERE fonte = ? AND camada = 'bronze' AND verificado_em IS NOT NULL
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
FROM recursos_toml r
LEFT JOIN bronze b USING (recurso)
ORDER BY r.recurso
"""


def _frescor(fonte: str) -> int:
    import polars as pl

    from pipeline.nucleo import atualizacao, base
    from pipeline.nucleo.config import carregar

    with base.conexao(fonte, somente_leitura=True) as con:
        tem_visao = con.execute("SELECT count(*) FROM duckdb_views() WHERE schema_name = ? AND view_name = 'v_frescor'",
                                [fonte]).fetchone()[0]
        if tem_visao:
            print(con.execute(f"SELECT * FROM {fonte}.v_frescor").pl())
            return 0
        recursos = pl.DataFrame(atualizacao.tabela_recursos(carregar().fonte(fonte)), infer_schema_length=None)
        con.register("recursos_toml", recursos.to_arrow())
        print(con.execute(SQL_FRESCOR, [fonte]).pl())
    return 0


def _do_zero() -> None:
    """Apaga as bases DuckDB, o silver, o gold em Parquet e a quarentena. O bronze fica (é o dado bruto)."""
    from pipeline.nucleo.config import carregar

    c = carregar().caminhos
    for arq in [c.base_duckdb, *c.bases_fontes.glob("*.duckdb*")]:
        arq.unlink(missing_ok=True)
    for pasta in (c.silver, c.gold, c.quarentena):
        shutil.rmtree(pasta, ignore_errors=True)
        pasta.mkdir(parents=True, exist_ok=True)


def _todas(forcar: bool, do_zero: bool) -> int:
    if do_zero:
        _do_zero()
    falhas = []
    for nome in fontes.FONTES:
        try:
            fontes.carregar(nome).executar(forcar=forcar)
        except Exception as e:  # uma fonte quebrada não impede as outras de atualizar
            falhas.append(f"{nome}: {type(e).__name__}: {e}")
    _montar()
    for f in falhas:
        print("FALHOU", f)
    return 1 if falhas else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipeline", description="Pipeline de dados do Grupo 3")
    p.add_argument("alvo", choices=sorted(fontes.FONTES) + list(COMANDOS),
                   help="fonte a executar, ou um comando: " + ", ".join(COMANDOS))
    p.add_argument("nome", nargs="?", help="com nova-fonte: nome da fonte")
    p.add_argument("--forcar", action="store_true", help="ignora periodicidade e hashes e refaz todas as camadas")
    p.add_argument("--do-zero", action="store_true", help="com todas: apaga bases e silver antes (o bronze fica)")
    p.add_argument("--somente", nargs="+", metavar="RECURSO", help="coleta só estes recursos")
    p.add_argument("--observar", nargs="?", const=0, type=float, metavar="SEGUNDOS",
                   help="modo observação: repete o ciclo (sem valor: espera o próximo recurso vencer)")
    p.add_argument("--ciclos", type=int, help="com --observar, para depois de N ciclos")
    p.add_argument("--frescor", action="store_true", help="mostra o frescor dos recursos e sai")
    a = p.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if a.alvo == "fontes":
        return _listar()
    if a.alvo == "montar":
        return _montar()
    if a.alvo == "todas":
        if a.frescor:  # só consulta: sem isto a opção era ignorada e a rodada inteira começava a coletar
            for fonte in fontes.FONTES:
                print(f"\n{fonte}")
                _frescor(fonte)
            return 0
        return _todas(a.forcar, a.do_zero)
    if a.alvo == "nova-fonte":
        if not a.nome:
            p.error("informe o nome: python -m pipeline nova-fonte <nome>")
        from pipeline.nucleo import modelo

        for linha in modelo.criar(a.nome):
            print(linha)
        return 0

    mod = fontes.carregar(a.alvo)
    if a.frescor:
        return _frescor(a.alvo)
    if a.observar is not None:
        mod.observar(intervalo_s=a.observar or None, ciclos=a.ciclos)
        return 0
    mod.executar(forcar=a.forcar, somente=a.somente)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
