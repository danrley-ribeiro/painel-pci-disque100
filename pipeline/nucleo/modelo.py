"""`python -m pipeline nova-fonte <nome>`: cria o esqueleto de uma fonte no padrão.

Gera, sem sobrescrever nada que já exista:

    config/fontes/<nome>.toml
    pipeline/fontes/<nome>/__init__.py, coleta.py, silver.py, gold.py, pipeline.py
    scripts/ingestao/<nome>.py

e registra a fonte em `pipeline/fontes/__init__.py`. O esqueleto já roda de
ponta a ponta com um recurso de exemplo (um arquivo local); a dupla troca o
exemplo pelas coletas e tabelas de verdade.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List

from pipeline.nucleo.config import RAIZ, carregar

TOML = '''# =============================================================================
# Fonte {nome}: {descricao}
# =============================================================================
# Responsáveis: {responsaveis}. Issues: {issues}.

[fonte]
nome = "{nome}"
esquema = "{nome}"
descricao = "{descricao}"
# periodicidade dos recursos que não declaram a sua (nomes em config/pipeline.toml)
periodicidade_padrao = "mensal"

# -----------------------------------------------------------------------------
# Um bloco por coleta. Recurso simples não precisa de código:
#   url = "https://..."            -> GET (params = {{...}} opcional)
#   arquivo = "data/raw/x.csv"     -> arquivo local
# Coleta mais complexa (várias páginas, scraping): escreva em coleta.py.
# -----------------------------------------------------------------------------
[recursos.exemplo]
descricao = "Exemplo: troque pelo recurso real"
arquivo = "config/fontes/{nome}.toml"
periodicidade = "a_cada_execucao"
'''

COLETA = '''"""Coleta da fonte {nome}: como buscar cada recurso de `config/fontes/{nome}.toml`.

Recursos com `url` ou `arquivo` no TOML já são coletados por
`etapas.coletores_padrao`. Para os outros, acrescente um `Coletor` aqui:
uma função que devolve (bytes, extensão, origem).
"""

from __future__ import annotations

from typing import Any, Dict

from pipeline.nucleo import etapas
from pipeline.nucleo.etapas import Coletor


def coletores(cfg_fonte: Dict[str, Any]) -> Dict[str, Coletor]:
    saida = etapas.coletores_padrao(cfg_fonte)
    # exemplo de coletor próprio:
    # saida["paginas"] = Coletor(lambda: (baixar_paginas(), "json", {{"url": "..."}}))
    return saida
'''

SILVER = '''"""Silver da fonte {nome}: como ler cada recurso do bronze e as regras de qualidade.

Uma função `ler_<tabela>` por tabela (recebe a versão do bronze, devolve um
DataFrame polars) e as regras de cada tabela. Portão de qualidade, quarentena e
gravação ficam em `pipeline.nucleo.etapas`.
"""

from __future__ import annotations

from typing import Any, Dict, List

import polars as pl

from pipeline.fontes.{nome} import FONTE
from pipeline.nucleo import bronze, etapas, qualidade as q
from pipeline.nucleo.etapas import TabelaSilver


def ler_exemplo(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
    linhas = v.ler_bytes().decode("utf-8").splitlines()
    return pl.DataFrame({{"linha": list(range(1, len(linhas) + 1)), "texto": linhas}})


# tabela silver -> de qual recurso do bronze vem e como ler
TABELAS: Dict[str, TabelaSilver] = {{
    "exemplo": TabelaSilver("exemplo", ler_exemplo),
}}


def regras(cfg: Dict[str, Any]) -> Dict[str, List[q.Regra]]:
    # município sempre como cod_ibge (texto, 7 dígitos), ex.:
    # q.padrao("cod_ibge", r"^42\\d{{5}}$", "código IBGE de SC com 7 dígitos")
    return {{
        "exemplo": [q.contagem(1), q.nao_nulo("texto")],
    }}


def ler(tabela: str) -> pl.DataFrame:
    return etapas.ler_silver(FONTE, tabela)
'''

GOLD = '''"""Gold da fonte {nome}: tabelas finais no esquema `{nome}`.

Junte com `geo.dim_municipios` por `cod_ibge`. Toda coluna leva descrição:
ela vai para o catálogo e para o dicionário de dados.
"""

from __future__ import annotations

import time
from typing import Any, Dict

from pipeline.fontes.{nome} import FONTE, silver
from pipeline.nucleo import base
from pipeline.nucleo.controle import Execucao, hash_combinado, ultima_carga

COLUNAS_EXEMPLO = {{
    "linha": "Número da linha",
    "texto": "Conteúdo da linha",
}}


def construir(ex: Execucao, cfg: Dict[str, Any], hashes_silver: Dict[str, str], forcar: bool = False) -> Dict[str, Any]:
    t0 = time.time()
    entrada = hash_combinado(hashes_silver)
    anterior = ultima_carga(FONTE, "gold", "gold", ("ok", "sem_mudanca"))
    if not forcar and anterior and anterior["hash_entrada"] == entrada:
        ex.registrar_carga("gold", "gold", "sem_mudanca", hash_entrada=entrada, inicio=t0)
        return {{"status": "sem_mudanca", "hash_entrada": entrada}}

    exemplo = silver.ler("exemplo").drop("_bronze_sha", "_coletado_em")
    with base.conexao(FONTE) as con:
        n = base.gravar_tabela(con, FONTE, "exemplo", exemplo.to_arrow(), fonte=FONTE,
                               descricao="Tabela de exemplo: troque pelas tabelas reais",
                               colunas=COLUNAS_EXEMPLO, chave="linha", id_execucao=ex.id_execucao)
    ex.registrar_carga("gold", "gold", "ok", linhas=n, hash_entrada=entrada, inicio=t0)
    return {{"status": "ok", "hash_entrada": entrada}}
'''

PIPELINE = '''"""Rodada da fonte {nome}: coleta -> silver -> gold (lógica comum em `pipeline.nucleo.etapas`)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pipeline.fontes.{nome} import FONTE, coleta, gold, silver
from pipeline.nucleo import atualizacao, etapas


def executar(forcar: bool = False, gatilho: str = "manual", somente: Optional[List[str]] = None) -> Dict[str, Any]:
    return etapas.executar_fonte(
        FONTE, coletores=coleta.coletores, tabelas=silver.TABELAS, regras=silver.regras,
        gold=gold.construir, forcar=forcar, gatilho=gatilho, somente=somente,
    )


def observar(intervalo_s: Optional[float] = None, ciclos: Optional[int] = None) -> None:
    atualizacao.observar(FONTE, executar, intervalo_s=intervalo_s, ciclos=ciclos)
'''

INIT = '''"""Fonte {nome}: {descricao}"""

FONTE = "{nome}"
'''

SCRIPT = '''#!/usr/bin/env python3
"""Ingestão da fonte {nome} (esquema `{nome}`). Lógica em pipeline/fontes/{nome}/.

    python scripts/ingestao/{nome}.py              # atualiza
    python scripts/ingestao/{nome}.py --forcar     # refaz tudo
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from pipeline.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["{nome}", *sys.argv[1:]]))
'''


def criar(nome: str) -> List[str]:
    if not re.fullmatch(r"[a-z][a-z0-9_]*", nome):
        raise ValueError("nome da fonte: minúsculas, números e _ (ex.: tabnet_dive)")
    info = carregar().registro_fontes.get(nome, {})
    valores = {
        "nome": nome,
        "descricao": info.get("descricao", f"fonte {nome}"),
        "responsaveis": ", ".join(info.get("responsaveis", [])) or "a definir",
        "issues": ", ".join(f"#{i}" for i in info.get("issues", [])) or "a definir",
    }
    arquivos: Dict[Path, str] = {
        RAIZ / "config" / "fontes" / f"{nome}.toml": TOML,
        RAIZ / "pipeline" / "fontes" / nome / "__init__.py": INIT,
        RAIZ / "pipeline" / "fontes" / nome / "coleta.py": COLETA,
        RAIZ / "pipeline" / "fontes" / nome / "silver.py": SILVER,
        RAIZ / "pipeline" / "fontes" / nome / "gold.py": GOLD,
        RAIZ / "pipeline" / "fontes" / nome / "pipeline.py": PIPELINE,
        RAIZ / "scripts" / "ingestao" / f"{nome}.py": SCRIPT,
    }
    criados = []
    for caminho, modelo in arquivos.items():
        if caminho.exists():
            continue
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(modelo.format(**valores), encoding="utf-8")
        criados.append(str(caminho.relative_to(RAIZ)))

    registro = RAIZ / "pipeline" / "fontes" / "__init__.py"
    texto = registro.read_text(encoding="utf-8")
    linha = f'    "{nome}": "pipeline.fontes.{nome}.pipeline",\n'
    if linha not in texto:
        texto = texto.replace("FONTES = {\n", "FONTES = {\n" + linha, 1)
        registro.write_text(texto, encoding="utf-8")
        criados.append("pipeline/fontes/__init__.py (registro)")
    if nome not in carregar().registro_fontes:
        criados.append(f"ATENÇÃO: declare [fontes.{nome}] em config/pipeline.toml (descrição, responsáveis, issues)")
    return criados
