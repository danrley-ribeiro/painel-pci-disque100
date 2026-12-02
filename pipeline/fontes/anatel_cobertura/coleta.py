"""Coleta da fonte anatel_cobertura: o ZIP de cobertura móvel dos dados abertos da Anatel.

O ZIP (~330 MB) traz todos os trimestres, por município e por setor censitário. O
coletor baixa o ZIP, escolhe o `Cobertura_AAAA_MM_Municipios.csv` mais recente e
guarda no bronze só esse CSV, byte a byte como veio. O trimestre (AAAA-MM) vai
para os metadados como data de referência da fonte.
"""

from __future__ import annotations

import io
import re
import zipfile
from typing import Any, Dict, Optional

from pipeline.fontes.anatel_cobertura import RECURSO
from pipeline.nucleo import etapas
from pipeline.nucleo.etapas import Coletor
from pipeline.nucleo.http import ClienteHttp, ErroColeta, Resposta


def _valida_zip(r: Resposta) -> Optional[str]:
    return None if r.conteudo[:2] == b"PK" else "a resposta não é um ZIP (o endereço pode ter mudado)"


def arquivo_mais_recente(nomes, padrao: str) -> Optional[tuple]:
    """('Cobertura_2026_09_Municipios.csv', '2026-09') do trimestre mais recente, ou None."""
    re_arq = re.compile(padrao)
    achados = [(m.group(1), m.group(2), n) for n in nomes if (m := re_arq.match(n.rsplit("/", 1)[-1]))]
    if not achados:
        return None
    ano, mes, nome = max(achados)
    return nome, f"{ano}-{mes}"


def coletor(cfg_fonte: Dict[str, Any]) -> Coletor:
    c = cfg_fonte["anatel"]

    def buscar() -> tuple:
        r = ClienteHttp().get(c["url_zip"], validar=_valida_zip)
        with zipfile.ZipFile(io.BytesIO(r.conteudo)) as z:
            achado = arquivo_mais_recente(z.namelist(), c["padrao_arquivo"])
            if achado is None:
                raise ErroColeta(f"nenhum arquivo {c['padrao_arquivo']} no ZIP; arquivos: {z.namelist()[:20]}")
            nome, referencia = achado
            conteudo = z.read(nome)
        return conteudo, "csv", etapas.origem_http(r, referencia_fonte=referencia, arquivo_zip=nome,
                                                  bytes_zip=len(r.conteudo))

    return Coletor(buscar)


def coletores(cfg_fonte: Dict[str, Any]) -> Dict[str, Coletor]:
    return {RECURSO: coletor(cfg_fonte)}
