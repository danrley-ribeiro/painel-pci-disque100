"""Periodicidade de atualização: quando cada recurso de cada fonte volta a ser coletado.

Vale para todas as fontes. As periodicidades têm nome e ficam no
`config/pipeline.toml`, em `[atualizacao.periodicidades]` (nome = horas). Para
criar uma nova (ex.: `quinzenal = 360`), basta acrescentar uma linha lá; ela
passa a valer em qualquer fonte.

Cada recurso, no TOML da fonte, escolhe a sua. A ordem de precedência é:

1. `ttl_horas = <número>` no recurso (exceção pontual, em horas);
2. `periodicidade = "<nome>"` no recurso;
3. `periodicidade_padrao = "<nome>"` em `[fonte]` do TOML da fonte;
4. `periodicidade_padrao` em `[atualizacao]` do `config/pipeline.toml`.

`0` horas (`a_cada_execucao`) quer dizer: coleta em toda execução.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional

from pipeline.nucleo import bronze
from pipeline.nucleo.config import carregar
from pipeline.nucleo.log import obter

log = obter("atualizacao")


def periodicidades() -> Dict[str, float]:
    return {k: float(v) for k, v in carregar().geral["atualizacao"]["periodicidades"].items()}


def _por_nome(nome: str, onde: str) -> float:
    tabela = periodicidades()
    if nome not in tabela:
        raise ValueError(f"periodicidade '{nome}' ({onde}) não existe. Opções em config/pipeline.toml "
                         f"[atualizacao.periodicidades]: {', '.join(tabela)}")
    return tabela[nome]


def periodicidade(cfg_fonte: Dict[str, Any], recurso: str) -> str:
    """Nome da periodicidade efetiva do recurso ('personalizada' se veio de ttl_horas)."""
    r = cfg_fonte["recursos"][recurso]
    if "ttl_horas" in r:
        return "personalizada"
    return (r.get("periodicidade") or cfg_fonte.get("fonte", {}).get("periodicidade_padrao")
            or carregar().geral["atualizacao"]["periodicidade_padrao"])


def ttl_horas(cfg_fonte: Dict[str, Any], recurso: str) -> float:
    """Validade de uma coleta do recurso, em horas."""
    r = cfg_fonte["recursos"][recurso]
    if "ttl_horas" in r:
        return float(r["ttl_horas"])
    return _por_nome(periodicidade(cfg_fonte, recurso), f"recurso {recurso}")


def tabela_recursos(cfg_fonte: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Recursos da fonte com a periodicidade resolvida (vai para <fonte>.recursos na base)."""
    return [{"recurso": nome, "descricao": p.get("descricao"), "periodicidade": periodicidade(cfg_fonte, nome),
             "ttl_horas": ttl_horas(cfg_fonte, nome)} for nome, p in cfg_fonte["recursos"].items()]


def validar(cfg_fonte: Dict[str, Any]) -> None:
    """Falha cedo se algum recurso apontar para uma periodicidade inexistente."""
    for nome in cfg_fonte["recursos"]:
        ttl_horas(cfg_fonte, nome)


def segundos_ate_vencer(fonte: str) -> float:
    """Menor tempo (s) até algum recurso da fonte vencer."""
    cfg = carregar().fonte(fonte)
    restantes = []
    for recurso in cfg["recursos"]:
        ttl = ttl_horas(cfg, recurso)
        if ttl <= 0:
            continue
        v = bronze.ultima(fonte, recurso)
        restantes.append(0.0 if v is None else max(0.0, (ttl - v.idade_horas) * 3600))
    return min(restantes) if restantes else float(carregar().geral["atualizacao"]["intervalo_padrao_s"])


def observar(fonte: str, executar: Callable[..., Any], intervalo_s: Optional[float] = None,
             ciclos: Optional[int] = None) -> None:
    """Modo observação: roda, espera o próximo vencimento (ou `intervalo_s`) e roda de novo."""
    piso = float(carregar().geral["atualizacao"]["intervalo_minimo_s"])
    n = 0
    while ciclos is None or n < ciclos:
        n += 1
        try:
            executar(gatilho="observacao")
        except Exception as e:  # o observador não pode morrer por uma falha de fonte
            log.exception("%s: ciclo %d falhou: %s", fonte, n, e)
        if ciclos is not None and n >= ciclos:
            break
        espera = max(piso, intervalo_s if intervalo_s else segundos_ate_vencer(fonte))
        log.info("%s: próximo ciclo em %.0f s (%.1f h)", fonte, espera, espera / 3600)
        time.sleep(espera)
