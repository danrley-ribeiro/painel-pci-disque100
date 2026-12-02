"""Leitor mínimo de .xlsx só com a biblioteca padrão (zip + XML), em fluxo.

A planilha das ERBs tem ~115 mil linhas; o leitor lê uma linha por vez, sem montar o
arquivo inteiro na memória, e dispensa uma dependência (openpyxl, calamine) só para isto.
Devolve o texto das células: a conversão de tipo é de quem usa.
"""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import BinaryIO, Dict, Iterator, List

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def _coluna(ref: str) -> int:
    n = 0
    for c in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(c) - 64
    return n


def abrir_xlsx_do_zip(caminho_zip) -> zipfile.ZipFile:
    """O ZIP da Conexis traz uma planilha .xlsx; devolve ela como ZipFile (em memória)."""
    with zipfile.ZipFile(caminho_zip) as z:
        xlsx = [i for i in z.infolist() if i.filename.lower().endswith(".xlsx")]
        if not xlsx:
            raise ValueError("o ZIP não tem nenhuma planilha .xlsx")
        return zipfile.ZipFile(io.BytesIO(z.read(xlsx[0])))


def _textos(x: zipfile.ZipFile) -> List[str]:
    if "xl/sharedStrings.xml" not in x.namelist():
        return []
    saida = []
    with x.open("xl/sharedStrings.xml") as f:
        for _, el in ET.iterparse(f):
            if el.tag == NS + "si":
                saida.append("".join(t.text or "" for t in el.iter(NS + "t")))
                el.clear()
    return saida


def abas(x: zipfile.ZipFile) -> Dict[str, str]:
    """Nome da aba -> caminho do XML dentro do xlsx."""
    wb = ET.fromstring(x.read("xl/workbook.xml"))
    rels = ET.fromstring(x.read("xl/_rels/workbook.xml.rels"))
    alvo = {r.get("Id"): r.get("Target") for r in rels.iter(NS_PKG + "Relationship")}
    saida = {}
    for s in wb.iter(NS + "sheet"):
        destino = alvo[s.get(NS_REL + "id")].lstrip("/")
        saida[s.get("name")] = destino if destino.startswith("xl/") else "xl/" + destino
    return saida


def linhas(x: zipfile.ZipFile, aba: str, textos: List[str] = None) -> Iterator[Dict[int, str]]:
    """Linhas da aba como {número da coluna (A=1): texto}. Células vazias não aparecem."""
    mapa = abas(x)
    if aba not in mapa:
        raise KeyError(f"aba {aba!r} não existe; abas: {list(mapa)}")
    textos = _textos(x) if textos is None else textos
    with x.open(mapa[aba]) as f:
        for _, el in ET.iterparse(f):
            if el.tag != NS + "row":
                continue
            reg: Dict[int, str] = {}
            for c in el.iter(NS + "c"):
                tipo = c.get("t")
                if tipo == "inlineStr":
                    valor = "".join(t.text or "" for t in c.iter(NS + "t"))
                else:
                    v = c.find(NS + "v")
                    if v is None or v.text is None:
                        continue
                    valor = textos[int(v.text)] if tipo == "s" else v.text
                reg[_coluna(c.get("r"))] = valor
            el.clear()
            yield reg
