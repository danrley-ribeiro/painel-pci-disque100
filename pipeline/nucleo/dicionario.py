"""Dicionário de dados de uma fonte, gerado do catálogo (`meta.catalogo`).

Toda fonte chama `gerar(FONTE, ESQUEMA, destino, nota=...)` no seu `exportar`,
então `docs/dados/<fonte>_dicionario.md` nunca fica desatualizado em relação à
base. As descrições vêm do gold (`pipeline/fontes/<fonte>/gold.py`).
"""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.nucleo import base


def milhar(valor: float) -> str:
    """1234567 -> '1.234.567' (separador de milhar brasileiro, sem casas decimais)."""
    return f"{valor:,.0f}".replace(",", ".")


def gerar(fonte: str, esquema: str, destino: Path, nota: str = "") -> int:
    """Grava o dicionário do `esquema` em `destino` e devolve o número de tabelas."""
    with base.conexao(fonte, somente_leitura=True) as con:
        cat = con.execute(
            "SELECT * FROM meta.catalogo WHERE esquema = ? ORDER BY camada, tabela", [esquema]
        ).fetchall()
        cols = [d[0] for d in con.description]
    registros = [dict(zip(cols, r)) for r in cat]
    linhas = [
        f"# Dicionário de dados: esquema `{esquema}`",
        "",
        f"Gerado pelo pipeline; não edite à mão (as descrições ficam em `pipeline/fontes/{fonte}/gold.py`).",
        "",
        f"Base `data/database/grupo3.duckdb` (montada) ou `data/database/fontes/fonte_{fonte}.duckdb`. "
        "Município = `cod_ibge` (7 dígitos)." + (f" {nota}" if nota else ""),
        "",
        "| Tabela | Tipo | Linhas | Chave | Descrição |",
        "| :--- | :--- | ---: | :--- | :--- |",
    ]
    for r in registros:
        tipo = "visão" if r["camada"] == "gold_visao" else "tabela"
        n = "" if r["linhas"] is None else milhar(r["linhas"])
        linhas.append(f"| `{esquema}.{r['tabela']}` | {tipo} | {n} | {r['chave'] or ''} | {r['descricao']} |")
    for r in registros:
        linhas += ["", f"## `{esquema}.{r['tabela']}`", "", r["descricao"] or "", ""]
        if r["chave"]:
            linhas += [f"Chave: `{r['chave']}`.", ""]
        linhas += ["| Coluna | Tipo | Descrição |", "| :--- | :--- | :--- |"]
        for c in json.loads(r["colunas"] or "[]"):
            linhas.append(f"| `{c['coluna']}` | {c['tipo']} | {c['descricao']} |")
    destino.parent.mkdir(parents=True, exist_ok=True)
    # LF em qualquer sistema: o dicionário versionado não muda só por ter sido gerado no Windows.
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8", newline="\n")
    return len(registros)
