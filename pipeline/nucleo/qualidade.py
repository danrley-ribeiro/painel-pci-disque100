"""Portão de qualidade: o dado só passa do bronze para o silver se cumprir as regras.

Três severidades:
- `quarentena`: regra de linha. A linha que falha sai do fluxo e vai para
  `data/quarentena/<fonte>/`, com o motivo, para alguém olhar;
- `bloqueia`: regra de tabela. Se falhar, a carga inteira para (ex.: veio
  metade dos municípios, a fonte mudou de layout);
- `alerta`: só registra em `meta.qualidade` e no log.

Também bloqueia se a fração de linhas em quarentena passar do limite de
`config/pipeline.toml` ([qualidade] fracao_maxima_quarentena): muita linha
ruim de uma vez quase sempre é problema na fonte, não no dado.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union

import polars as pl

from pipeline.nucleo.config import carregar
from pipeline.nucleo.log import obter

log = obter("qualidade")

SEVERIDADES = ("quarentena", "bloqueia", "alerta")


class ErroQualidade(RuntimeError):
    """A carga foi bloqueada pelo portão de qualidade. `resultado` traz as regras avaliadas."""

    def __init__(self, mensagem: str, resultado: "ResultadoPortao") -> None:
        super().__init__(mensagem)
        self.resultado = resultado


@dataclass
class Regra:
    nome: str
    descricao: str
    # regra de linha: devolve uma expressão booleana que é True nas linhas INVÁLIDAS
    # regra de tabela: devolve (ok, detalhe)
    teste: Union[Callable[[pl.DataFrame], pl.Expr], Callable[[pl.DataFrame], tuple]]
    severidade: str = "quarentena"
    de_tabela: bool = False

    def __post_init__(self) -> None:
        if self.severidade not in SEVERIDADES:
            raise ValueError(f"severidade inválida: {self.severidade}")


# --- fábricas das regras mais comuns -----------------------------------------

def nao_nulo(coluna: str, severidade: str = "quarentena") -> Regra:
    return Regra(f"{coluna}_nao_nulo", f"{coluna} preenchido", lambda df: pl.col(coluna).is_null(), severidade)


def padrao(coluna: str, regex: str, descricao: str, severidade: str = "quarentena") -> Regra:
    return Regra(f"{coluna}_padrao", descricao,
                 lambda df: ~pl.col(coluna).cast(pl.Utf8).str.contains(regex).fill_null(False), severidade)


def intervalo(coluna: str, minimo: Optional[float], maximo: Optional[float], severidade: str = "quarentena") -> Regra:
    def teste(df: pl.DataFrame) -> pl.Expr:
        e = pl.lit(False)
        if minimo is not None:
            e = e | (pl.col(coluna) < minimo)
        if maximo is not None:
            e = e | (pl.col(coluna) > maximo)
        return e.fill_null(False)
    return Regra(f"{coluna}_intervalo", f"{coluna} entre {minimo} e {maximo}", teste, severidade)


def unico(coluna: str) -> Regra:
    return Regra(f"{coluna}_unico", f"{coluna} sem repetição",
                 lambda df: pl.col(coluna).is_duplicated(), "quarentena")


def contagem(minimo: int, maximo: Optional[int] = None, severidade: str = "bloqueia") -> Regra:
    def teste(df: pl.DataFrame) -> tuple:
        n = df.height
        ok = n >= minimo and (maximo is None or n <= maximo)
        return ok, f"{n} linhas (esperado {minimo}{'' if maximo is None else f' a {maximo}'})"
    return Regra("contagem_linhas", f"quantidade de linhas >= {minimo}", teste, severidade, de_tabela=True)


def colunas_obrigatorias(colunas: List[str]) -> Regra:
    """Detecta *schema drift*: a fonte trocou ou removeu colunas sem avisar."""
    def teste(df: pl.DataFrame) -> tuple:
        faltam = [c for c in colunas if c not in df.columns]
        return not faltam, ("faltam: " + ", ".join(faltam)) if faltam else "ok"
    return Regra("colunas_obrigatorias", "layout esperado da fonte", teste, "bloqueia", de_tabela=True)


@dataclass
class ResultadoPortao:
    tabela: str
    aprovados: pl.DataFrame
    quarentena: pl.DataFrame
    resultados: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def avaliadas(self) -> int:
        return self.aprovados.height + self.quarentena.height

    def tabela_resultados(self) -> pl.DataFrame:
        return pl.DataFrame(self.resultados) if self.resultados else pl.DataFrame()


class PortaoQualidade:
    def __init__(self, tabela: str, regras: List[Regra], fracao_maxima: Optional[float] = None) -> None:
        self.tabela = tabela
        self.regras = regras
        self.fracao_maxima = (
            fracao_maxima if fracao_maxima is not None
            else float(carregar().geral["qualidade"]["fracao_maxima_quarentena"])
        )

    def avaliar(self, df: pl.DataFrame) -> ResultadoPortao:
        resultados: List[Dict[str, Any]] = []
        bloqueios: List[str] = []
        motivos = []

        for r in self.regras:
            if r.de_tabela:
                ok, detalhe = r.teste(df)
                resultados.append({"regra": r.nome, "descricao": r.descricao, "severidade": r.severidade,
                                   "avaliadas": df.height, "falhas": 0 if ok else 1, "aprovada": bool(ok),
                                   "exemplos": detalhe})
                if not ok and r.severidade == "bloqueia":
                    bloqueios.append(f"{r.nome}: {detalhe}")
                elif not ok:
                    log.warning("%s: alerta %s (%s)", self.tabela, r.nome, detalhe)
                continue

            if df.height == 0:
                continue
            mascara = df.select(r.teste(df).alias("_falha"))["_falha"]
            falhas = int(mascara.sum())
            exemplos = ""
            if falhas:
                exemplos = str(df.filter(mascara).head(3).to_dicts())[:500]
            resultados.append({"regra": r.nome, "descricao": r.descricao, "severidade": r.severidade,
                               "avaliadas": df.height, "falhas": falhas, "aprovada": falhas == 0,
                               "exemplos": exemplos})
            if falhas and r.severidade == "quarentena":
                motivos.append(pl.when(mascara).then(pl.lit(r.nome)).otherwise(None).alias(r.nome))
            elif falhas and r.severidade == "bloqueia":
                bloqueios.append(f"{r.nome}: {falhas} linhas")
            elif falhas:
                log.warning("%s: alerta %s em %d linhas", self.tabela, r.nome, falhas)

        if motivos:
            marcado = df.with_columns(pl.concat_str(motivos, separator=";", ignore_nulls=True).alias("_motivo"))
            ruins = marcado.filter(pl.col("_motivo").str.len_chars() > 0)
            bons = marcado.filter(pl.col("_motivo").str.len_chars() == 0).drop("_motivo")
        else:
            ruins = df.clear().with_columns(pl.lit("").alias("_motivo"))
            bons = df

        fracao = ruins.height / df.height if df.height else 0.0
        if fracao > self.fracao_maxima:
            bloqueios.append(f"{ruins.height} de {df.height} linhas em quarentena ({fracao:.1%}), "
                             f"acima do limite de {self.fracao_maxima:.1%}")

        res = ResultadoPortao(self.tabela, bons, ruins, resultados)
        if bloqueios:
            res.resultados.append({"regra": "portao", "descricao": "carga liberada", "severidade": "bloqueia",
                                   "avaliadas": df.height, "falhas": len(bloqueios), "aprovada": False,
                                   "exemplos": " | ".join(bloqueios)[:500]})
            raise ErroQualidade(f"{self.tabela} bloqueada: " + " | ".join(bloqueios), res)
        return res
