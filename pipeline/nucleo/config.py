"""Leitura dos parâmetros em `config/`.

Dois níveis:
- `config/pipeline.toml`: parâmetros gerais (caminhos, HTTP, atualização, qualidade);
- `config/fontes/<fonte>.toml`: parâmetros que só a fonte usa.

Variáveis de ambiente G3_<SECAO>__<CHAVE> sobrescrevem o arquivo geral, o que
permite mudar um parâmetro numa execução sem editar o TOML
(ex.: `G3_HTTP__TIMEOUT_S=300 python -m pipeline geo`).
"""

from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

RAIZ = Path(__file__).resolve().parents[2]
DIR_CONFIG = RAIZ / "config"
PREFIXO_ENV = "G3_"


def _converter(valor: str) -> Any:
    """Interpreta o texto da variável de ambiente como JSON quando der (números, listas)."""
    try:
        return json.loads(valor)
    except json.JSONDecodeError:
        return valor


def _aplicar_ambiente(dados: Dict[str, Any]) -> Dict[str, Any]:
    for nome, valor in os.environ.items():
        if not nome.startswith(PREFIXO_ENV) or "__" not in nome:
            continue
        secao, chave = nome[len(PREFIXO_ENV):].lower().split("__", 1)
        dados.setdefault(secao, {})[chave] = _converter(valor)
    return dados


def ler_toml(caminho: Path) -> Dict[str, Any]:
    with open(caminho, "rb") as f:
        return tomllib.load(f)


@dataclass(frozen=True)
class Caminhos:
    """Caminhos absolutos das camadas. Toda escrita em disco passa por aqui."""

    raiz: Path
    bronze: Path
    silver: Path
    gold: Path
    quarentena: Path
    processados: Path
    bases_fontes: Path
    base_duckdb: Path
    logs: Path

    def da_fonte(self, camada: str, fonte: str) -> Path:
        """Pasta de uma fonte numa camada, criada se não existir (ex.: data/silver/geo)."""
        pasta = getattr(self, camada) / fonte
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta


@dataclass(frozen=True)
class Config:
    geral: Dict[str, Any]
    caminhos: Caminhos
    fontes: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def fonte(self, nome: str) -> Dict[str, Any]:
        if nome not in self.fontes:
            caminho = DIR_CONFIG / "fontes" / f"{nome}.toml"
            if not caminho.exists():
                raise FileNotFoundError(f"Fonte sem configuração: {caminho}")
            self.fontes[nome] = ler_toml(caminho)
        return self.fontes[nome]

    @property
    def http(self) -> Dict[str, Any]:
        return self.geral["http"]

    @property
    def registro_fontes(self) -> Dict[str, Dict[str, Any]]:
        """Fontes declaradas em config/pipeline.toml [fontes.<nome>] (implementadas ou não)."""
        return self.geral.get("fontes", {})


@lru_cache(maxsize=1)
def carregar() -> Config:
    geral = _aplicar_ambiente(ler_toml(DIR_CONFIG / "pipeline.toml"))
    c = geral["caminhos"]
    caminhos = Caminhos(
        raiz=RAIZ,
        **{k: (RAIZ / v).resolve() for k, v in c.items()},
    )
    for p in (caminhos.bronze, caminhos.silver, caminhos.gold, caminhos.quarentena,
              caminhos.processados, caminhos.logs, caminhos.bases_fontes, caminhos.base_duckdb.parent):
        p.mkdir(parents=True, exist_ok=True)
    return Config(geral=geral, caminhos=caminhos)
