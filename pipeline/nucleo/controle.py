"""Controle de execuções e cargas (`meta.execucoes` e `meta.cargas`).

Cada rodada de uma fonte abre uma *execução*; cada recurso coletado e cada
tabela gerada registra uma *carga* com linhas, hash, período e duração. É por
essa tabela que se responde "de quando é este dado?" e "o que mudou desde a
última vez?", e é dela que o modo observação tira a decisão de reprocessar.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional

from pipeline.nucleo import base
from pipeline.nucleo.log import obter

log = obter("controle")


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def hash_combinado(hashes: Dict[str, str]) -> str:
    """Hash único das entradas de uma etapa; muda se qualquer entrada mudar."""
    texto = json.dumps(dict(sorted(hashes.items())), sort_keys=True)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


@dataclass
class Execucao:
    fonte: str
    gatilho: str
    id_execucao: str = field(default_factory=lambda: uuid.uuid4().hex[:16])
    inicio: datetime = field(default_factory=_agora)
    cargas: List[Dict[str, Any]] = field(default_factory=list)

    def registrar_carga(
        self,
        recurso: str,
        camada: str,
        status: str,
        *,
        linhas: Optional[int] = None,
        linhas_quarentena: Optional[int] = None,
        hash_conteudo: Optional[str] = None,
        hash_entrada: Optional[str] = None,
        periodo_referencia: Optional[str] = None,
        referencia_fonte: Optional[str] = None,
        arquivo: Optional[str] = None,
        inicio: Optional[float] = None,
        mensagem: Optional[str] = None,
        versao_em: Optional[datetime] = None,
        verificado_em: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        fim = time.time()
        carga = {
            "id_carga": uuid.uuid4().hex[:16],
            "id_execucao": self.id_execucao,
            "fonte": self.fonte,
            "recurso": recurso,
            "camada": camada,
            "status": status,
            "linhas": linhas,
            "linhas_quarentena": linhas_quarentena,
            "hash_conteudo": hash_conteudo,
            "hash_entrada": hash_entrada,
            "periodo_referencia": periodo_referencia,
            "referencia_fonte": referencia_fonte,
            "arquivo": arquivo,
            "inicio": datetime.fromtimestamp(inicio or fim, timezone.utc),
            "fim": datetime.fromtimestamp(fim, timezone.utc),
            "duracao_s": round(fim - (inicio or fim), 3),
            "mensagem": mensagem,
            "versao_em": versao_em,
            "verificado_em": verificado_em,
        }
        with base.conexao(self.fonte) as con:
            con.execute(
                "INSERT INTO meta.cargas VALUES (" + ",".join("?" * len(carga)) + ")",
                list(carga.values()),
            )
        self.cargas.append(carga)
        return carga

    def registrar_qualidade(self, tabela: str, resultados: List[Dict[str, Any]]) -> None:
        if not resultados:
            return
        with base.conexao(self.fonte) as con:
            con.executemany(
                "INSERT INTO meta.qualidade VALUES (?,?,?,?,?,?,?,?,?,?,now())",
                [[self.id_execucao, self.fonte, tabela, r["regra"], r["descricao"], r["severidade"],
                  r["avaliadas"], r["falhas"], r["aprovada"], r["exemplos"]] for r in resultados],
            )


@contextmanager
def execucao(fonte: str, gatilho: str = "manual", parametros: Optional[Dict[str, Any]] = None) -> Iterator[Execucao]:
    ex = Execucao(fonte=fonte, gatilho=gatilho)
    with base.conexao(fonte) as con:
        # a base só aceita um processo escrevendo por vez: uma execução ainda
        # "em_andamento" aqui é de um processo que morreu (Ctrl+C, queda de energia)
        presas = con.execute(
            "UPDATE meta.execucoes SET status = 'interrompida', mensagem = 'processo encerrado antes do fim' "
            "WHERE fonte = ? AND status = 'em_andamento' RETURNING id_execucao", [fonte]).fetchall()
        for (id_preso,) in presas:
            log.warning("execução %s ficou em andamento (processo encerrado); marcada como interrompida", id_preso)
        con.execute(
            "INSERT INTO meta.execucoes VALUES (?, ?, ?, ?, NULL, 'em_andamento', NULL, ?)",
            [ex.id_execucao, fonte, gatilho, ex.inicio, json.dumps(parametros or {}, ensure_ascii=False, default=str)],
        )
    log.info("execução %s da fonte %s iniciada (gatilho: %s)", ex.id_execucao, fonte, gatilho)
    status, mensagem = "ok", None
    try:
        yield ex
        # nenhuma tabela silver/gold foi refeita: as entradas não mudaram
        if ex.cargas and not any(c["camada"] != "bronze" and c["status"] == "ok" for c in ex.cargas):
            status = "sem_mudanca"
    except Exception as e:
        status, mensagem = "falha", f"{type(e).__name__}: {e}"
        raise
    finally:
        with base.conexao(fonte) as con:
            con.execute(
                "UPDATE meta.execucoes SET fim = ?, status = ?, mensagem = ? WHERE id_execucao = ?",
                [_agora(), status, mensagem, ex.id_execucao],
            )
        log.info("execução %s terminou com status %s", ex.id_execucao, status)


def ultima_carga(fonte: str, recurso: str, camada: str, status_validos=("ok", "nova", "sem_mudanca", "reaproveitada")) -> Optional[Dict[str, Any]]:
    with base.conexao(fonte) as con:
        lista = ",".join(f"'{s}'" for s in status_validos)
        r = con.execute(
            f"SELECT * FROM meta.cargas WHERE fonte=? AND recurso=? AND camada=? AND status IN ({lista}) "
            "ORDER BY fim DESC LIMIT 1",
            [fonte, recurso, camada],
        ).fetchdf()
    return None if r.empty else r.iloc[0].to_dict()
