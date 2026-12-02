"""Coleta da fonte conexis_antenas: a relação completa das ERBs no site da Conexis.

A página do Mapa de Antenas tem o link do ZIP ("relação completa das ERBs") e o mês
de referência ("Atualizado em: Setembro/2026"). O coletor lê a página, baixa o ZIP e
guarda no bronze o arquivo como veio; o mês de referência vai nos metadados.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional
from urllib.parse import urljoin

from pipeline.fontes.conexis_antenas import RECURSO
from pipeline.nucleo import etapas
from pipeline.nucleo.etapas import Coletor
from pipeline.nucleo.http import ClienteHttp, ErroColeta, Resposta
from pipeline.nucleo.log import obter

log = obter("conexis_antenas.coleta")

MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "março": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
         "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
RE_ZIP = re.compile(r'href="([^"]+ERBS[^"]*\.zip)"', re.I)
RE_MES = re.compile(r"Atualizado em:\s*([A-Za-zçÇãÃ]+)\s*/\s*(\d{4})")


def referencia(html: str) -> Optional[str]:
    """'Atualizado em: Setembro/2026' -> '2026-09' (None se a página mudou)."""
    m = RE_MES.search(html)
    if not m or m.group(1).lower() not in MESES:
        return None
    return f"{m.group(2)}-{MESES[m.group(1).lower()]:02d}"


def link_do_zip(html: str, base: str) -> Optional[str]:
    m = RE_ZIP.search(html)
    return urljoin(base, m.group(1)) if m else None


def _valida_zip(r: Resposta) -> Optional[str]:
    return None if r.conteudo[:2] == b"PK" else "a resposta não é um ZIP (a página pode ter mudado)"


def coletor(cfg_fonte: Dict[str, Any]) -> Coletor:
    c = cfg_fonte["conexis"]

    def buscar() -> tuple:
        http = ClienteHttp()
        pagina = http.get(c["url_pagina"]).conteudo.decode("utf-8", errors="replace")
        url = link_do_zip(pagina, c["url_pagina"])
        if url is None:
            log.warning("link do ZIP não achado na página; usando %s", c["url_zip_padrao"])
            url = c["url_zip_padrao"]
        r = http.get(url, validar=_valida_zip)
        ref = referencia(pagina)
        if ref is None:
            log.warning("mês de referência não achado na página (o texto 'Atualizado em' mudou?)")
        return r.conteudo, "zip", etapas.origem_http(r, referencia_fonte=ref, pagina=c["url_pagina"])

    return Coletor(buscar)


def coletores(cfg_fonte: Dict[str, Any]) -> Dict[str, Coletor]:
    return {RECURSO: coletor(cfg_fonte)}
