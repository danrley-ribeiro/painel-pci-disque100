"""Coleta da fonte unidades: lista de unidades e página de cada unidade da PCI-SC.

O bronze guarda o HTML de todas as páginas numa única versão (JSON), junto com
a lista de unidades encontrada. Unidade nova no portal entra sozinha; unidade
da referência que saiu do portal continua sendo buscada pelo endereço conhecido.

As páginas trazem partes que mudam a cada acesso (tokens, scripts), então a
comparação com a versão anterior usa só o texto visível e os mapas
(`_hash_de`): o pipeline só reprocessa quando o conteúdo da unidade mudou.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup

from pipeline.nucleo.etapas import Coletor
from pipeline.nucleo.http import ClienteHttp, ErroColeta, Resposta
from pipeline.nucleo.log import obter

log = obter("unidades.coleta")


def _pagina_pci(resp: Resposta) -> Optional[str]:
    """Recusa resposta 200 que não é a página do portal (manutenção, bloqueio)."""
    texto = resp.conteudo.decode("utf-8", errors="replace")
    return None if "Científica" in texto or "Cientifica" in texto else "não parece página da PCI-SC"


def slugs_da_lista(html: str, url_lista: str) -> List[str]:
    """Slugs dos links `/unidades/<slug>/` da página de listagem."""
    padrao = re.compile(re.escape(url_lista.rstrip("/")) + r"/([a-z0-9-]+)/?$")
    relativo = re.compile(r"^/unidades/([a-z0-9-]+)/?$")
    achados = []
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        href = a["href"].split("?")[0].split("#")[0]
        m = padrao.match(href) or relativo.match(href)
        if m and m.group(1) not in achados:
            achados.append(m.group(1))
    return achados


def parte_estavel(html: str) -> Dict[str, Any]:
    """Texto visível e endereços dos mapas: o que importa para dizer se a unidade mudou."""
    sopa = BeautifulSoup(html, "html.parser")
    mapas = [f.get("src", "") for f in sopa.find_all("iframe") if "map" in f.get("src", "")]
    for t in sopa(["script", "style", "noscript"]):
        t.decompose()
    texto = re.sub(r"\s+", " ", sopa.get_text(" ")).strip()
    return {"texto": texto, "mapas": mapas}


def coletar_portal(http: ClienteHttp, cfg: Dict[str, Any], referencia: Dict[str, Any]) -> tuple:
    url_lista = cfg["url_lista"]
    pausa = float(cfg.get("pausa_s", 0.5))
    lista = http.get(url_lista, validar=_pagina_pci)
    do_portal = slugs_da_lista(lista.conteudo.decode("utf-8", errors="replace"), url_lista)
    log.info("pci_portal: %d unidades na lista do portal", len(do_portal))
    so_referencia = [s for s in referencia if s not in do_portal]
    if so_referencia:
        log.warning("pci_portal: unidades da referência fora da lista do portal: %s", ", ".join(so_referencia))

    paginas: Dict[str, str] = {}
    falhas: Dict[str, str] = {}
    for slug in do_portal + so_referencia:
        url = f"{url_lista.rstrip('/')}/{slug}/"
        try:
            paginas[slug] = http.get(url, validar=_pagina_pci).conteudo.decode("utf-8", errors="replace")
        except ErroColeta as e:  # uma página fora do ar não derruba as outras
            falhas[slug] = str(e)[:300]
            log.warning("pci_portal: %s falhou (%s)", slug, falhas[slug])
        time.sleep(pausa)
    if not paginas:
        raise ErroColeta(f"nenhuma página de unidade baixada: {falhas}")

    conteudo = {"url_lista": url_lista, "slugs_portal": do_portal, "paginas": dict(sorted(paginas.items())),
                "falhas": falhas}
    corpo = json.dumps(conteudo, ensure_ascii=False).encode("utf-8")
    estavel = json.dumps({s: parte_estavel(h) for s, h in sorted(paginas.items())},
                         ensure_ascii=False, sort_keys=True).encode("utf-8")
    origem = {"url": url_lista, "paginas": len(paginas), "falhas": sorted(falhas), "_hash_de": estavel}
    return corpo, "json", origem


def coletores(cfg_fonte: Dict[str, Any]) -> Dict[str, Coletor]:
    rec = cfg_fonte["recursos"]["pci_portal"]
    parametros = {"user_agent": rec["user_agent"]} if rec.get("user_agent") else None
    http = ClienteHttp(parametros)
    referencia = cfg_fonte.get("referencia", {})
    return {"pci_portal": Coletor(lambda: coletar_portal(http, rec, referencia))}
