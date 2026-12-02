"""Silver da fonte unidades: extrai os dados de cada página de unidade da PCI-SC.

Cada página tem o nome da unidade com a sigla (ex.: "Núcleo Regional de
Polícia Científica em Araranguá – PCI/SCRI/NRARA"), o vínculo, o responsável,
o e-mail e um bloco por serviço (IDENTIFICAÇÃO, MEDICINA LEGAL, CRIMINALÍSTICA)
com endereço, telefone, horário e um mapa do Google. A leitura é pelo texto
visível, linha a linha, para não depender das classes CSS do portal.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import polars as pl
from bs4 import BeautifulSoup

from pipeline.fontes.unidades import FONTE
from pipeline.nucleo import etapas, qualidade as q
from pipeline.nucleo.etapas import TabelaSilver

RE_COD_SC = r"^42\d{5}$"
RE_SIGLA = re.compile(r"PCI/[A-Z]+(?:/[A-Z]+)*")
RE_NOME = re.compile(r"(N[úu]cleo|Superintend[êe]ncia) Regional de Pol[íi]cia Cient[íi]fica em [^\n–(]+",
                     re.IGNORECASE)
RE_EMAIL = re.compile(r"[\w.-]+@policiacientifica\.sc\.gov\.br", re.IGNORECASE)
RE_TELEFONE = re.compile(r"\(\d{2}\)\s*\d{4,5}-?\d{4}")
RE_ENDERECO = re.compile(r"^(Rua|R\.|Avenida|Av\.|Rodovia|Rod\.|Travessa|Praça|Alameda|Estrada|Servidão|BR-|SC-)",
                         re.IGNORECASE)
RE_HORARIO = re.compile(r"(segunda|terça|quarta|quinta|sexta|sábado|domingo|plantão|24\s?h|\d{1,2}h)", re.IGNORECASE)
RE_CEP = re.compile(r"\d{5}-?\d{3}")

SERVICOS = {"IDENTIFICACAO": "identificacao", "MEDICINA LEGAL": "medicina_legal", "CRIMINALISTICA": "criminalistica"}
FIM_CONTEUDO = ("LINKS EXTERNOS", "FALE CONOSCO", "OUVIDORIA")


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def _chave(linha: str) -> str:
    return re.sub(r"[^A-Z ]", "", _sem_acento(linha).upper()).strip()


def _valor_rotulado(linhas: List[str], rotulo: str) -> Optional[str]:
    """Valor de 'Rótulo: valor', na mesma linha ou na seguinte."""
    for i, x in enumerate(linhas):
        m = re.match(rf"^{rotulo}\s*:?\s*(.*)$", x, re.IGNORECASE)
        if m:
            valor = m.group(1).strip()
            if valor:
                return valor
            return linhas[i + 1] if i + 1 < len(linhas) else None
    return None


def coordenada_do_mapa(src: str) -> Optional[Tuple[float, float]]:
    """(lat, lon) do endereço de um mapa do Google (embed `!3d<lat>!2d<lon>`, `q=` ou `ll=`)."""
    m3, m2 = re.search(r"!3d(-?\d+\.\d+)", src), re.search(r"!2d(-?\d+\.\d+)", src)
    if m3 and m2:
        return float(m3.group(1)), float(m2.group(1))
    m = re.search(r"[?&](?:q|ll|center)=(-?\d+\.\d+)(?:,|%2C)\s*(-?\d+\.\d+)", src)
    if m:
        return float(m.group(1)), float(m.group(2))
    return None


def ler_pagina(slug: str, html: str) -> Dict[str, Any]:
    """Unidade e serviços de uma página. Campo não encontrado fica vazio (None)."""
    sopa = BeautifulSoup(html, "html.parser")
    mapas = [c for c in (coordenada_do_mapa(f.get("src", "")) for f in sopa.find_all("iframe")) if c]
    for t in sopa(["script", "style", "noscript"]):
        t.decompose()
    linhas = [re.sub(r"\s+", " ", x).strip() for x in sopa.get_text("\n").split("\n")]
    linhas = [x for x in linhas if x]
    texto = "\n".join(linhas)

    nome = None
    for x in linhas:
        m = RE_NOME.search(x)
        if m:
            nome = re.split(r"\s+-\s+|\s+PCI/", m.group(0))[0].strip(" –-")
            break
    sigla = RE_SIGLA.search(texto)
    vinculo = None
    for x in linhas:
        m = re.search(r"Vinculad[oa] (?:à|a) (.+)", x, re.IGNORECASE)
        if m:
            vinculo = re.split(r"\s+(?:Perit[oa]|Superintendente|Respons[áa]vel)\b", m.group(1))[0].strip(" .")
            break
    responsavel = None
    for x in linhas:
        m = re.search(r"((?:Perit[oa][- ](?:Regional|Chefe)|Superintendente(?: Regional)?)\s+[A-ZÀ-Ú][^\n@]*)", x)
        if m:
            responsavel = RE_EMAIL.split(m.group(1))[0].strip()
            responsavel = re.sub(r"\s+\S+$", "", responsavel) if responsavel.split()[-1].islower() else responsavel
            break
    email = RE_EMAIL.search(texto)

    # blocos de serviço: do rótulo até o próximo rótulo ou até o rodapé
    servicos: List[Dict[str, Any]] = []
    atual: Optional[Dict[str, Any]] = None
    for x in linhas:
        chave = _chave(x)
        if chave in SERVICOS:
            atual = {"servico": SERVICOS[chave], "rotulo": x, "linhas": []}
            servicos.append(atual)
            continue
        if any(chave.startswith(f) for f in FIM_CONTEUDO):
            atual = None
            continue
        if atual is not None:
            atual["linhas"].append(x)

    # o rótulo do serviço também aparece fora do bloco (menu, título): fica só o bloco com conteúdo
    servicos = [s for s in servicos if any(RE_TELEFONE.search(x) or RE_ENDERECO.match(x) for x in s["linhas"])]
    vistos = set()
    servicos = [s for s in servicos if not (s["servico"] in vistos or vistos.add(s["servico"]))]

    saida_servicos = []
    for i, s in enumerate(servicos):
        ls = s["linhas"]
        telefones = list(dict.fromkeys(t for x in ls for t in RE_TELEFONE.findall(x)))
        endereco = next((x for x in ls if RE_ENDERECO.match(x)), None)
        bairro = _valor_rotulado(ls, "Bairro")
        cep_txt = _valor_rotulado(ls, "CEP")
        cep = RE_CEP.search(cep_txt).group(0) if cep_txt and RE_CEP.search(cep_txt) else None
        horario = next((x for x in ls if RE_HORARIO.search(x) and not RE_TELEFONE.search(x)
                        and not RE_ENDERECO.match(x)), None)
        coord = mapas[i] if len(mapas) == len(servicos) else (mapas[0] if mapas else None)
        saida_servicos.append({
            "slug": slug, "servico": s["servico"], "rotulo": s["rotulo"], "endereco": endereco,
            "bairro": bairro, "cep": cep,
            "telefone": telefones[0] if telefones else None,
            "telefones": ", ".join(telefones) or None, "horario": horario,
            "lat_mapa": coord[0] if coord else None, "lon_mapa": coord[1] if coord else None,
        })

    return {
        "unidade": {
            "slug": slug, "nome": nome, "sigla": sigla.group(0) if sigla else None,
            "vinculacao": vinculo, "responsavel": responsavel, "email": email.group(0).lower() if email else None,
            "lat_mapa": mapas[0][0] if mapas else None, "lon_mapa": mapas[0][1] if mapas else None,
            "mapas_na_pagina": len(mapas), "servicos_na_pagina": len(servicos),
        },
        "servicos": saida_servicos,
    }


SCHEMA_UNIDADE = {
    "slug": pl.Utf8, "nome": pl.Utf8, "sigla": pl.Utf8, "vinculacao": pl.Utf8, "responsavel": pl.Utf8,
    "email": pl.Utf8, "lat_mapa": pl.Float64, "lon_mapa": pl.Float64, "mapas_na_pagina": pl.Int32,
    "servicos_na_pagina": pl.Int32, "na_lista_do_portal": pl.Boolean, "url_oficial": pl.Utf8,
}
SCHEMA_SERVICO = {
    "slug": pl.Utf8, "servico": pl.Utf8, "rotulo": pl.Utf8, "endereco": pl.Utf8, "bairro": pl.Utf8, "cep": pl.Utf8,
    "telefone": pl.Utf8, "telefones": pl.Utf8, "horario": pl.Utf8, "lat_mapa": pl.Float64, "lon_mapa": pl.Float64,
}


def ler_portal(dados: Dict[str, Any]) -> Dict[str, pl.DataFrame]:
    unidades, servicos = [], []
    base_url = dados["url_lista"].rstrip("/")
    for slug, html in dados["paginas"].items():
        r = ler_pagina(slug, html)
        r["unidade"]["na_lista_do_portal"] = slug in dados.get("slugs_portal", [])
        r["unidade"]["url_oficial"] = f"{base_url}/{slug}/"
        unidades.append(r["unidade"])
        servicos += r["servicos"]
    return {"unidades": pl.DataFrame(unidades, schema=SCHEMA_UNIDADE),
            "servicos": pl.DataFrame(servicos, schema=SCHEMA_SERVICO)}


# =============================================================================
# Regras de qualidade
# =============================================================================

def regras(cfg: Dict[str, Any]) -> Dict[str, List[q.Regra]]:
    lim = cfg["limites"]

    def dentro_sc(df: pl.DataFrame) -> pl.Expr:
        # coordenada ausente não reprova (há a da referência); coordenada fora de SC vai para quarentena
        return (pl.col("lat_mapa").is_not_null()
                & ~(pl.col("lat_mapa").is_between(lim["lat_min"], lim["lat_max"])
                    & pl.col("lon_mapa").is_between(lim["lon_min"], lim["lon_max"])))

    def com_nome(df: pl.DataFrame) -> tuple:
        k = df.filter(pl.col("nome").is_not_null()).height
        return k >= df.height * 0.9, f"{k} de {df.height} páginas com o nome da unidade"

    return {
        "unidades": [q.colunas_obrigatorias(["slug", "nome", "sigla"]),
                     q.contagem(int(cfg["unidades"]["quantidade_minima"])), q.nao_nulo("slug"), q.unico("slug"),
                     q.Regra("coordenada_em_sc", "coordenada do mapa dentro de SC", dentro_sc),
                     q.Regra("paginas_lidas", "o layout do portal ainda é reconhecido", com_nome, "bloqueia", True)],
        "servicos": [q.nao_nulo("slug"),
                     q.Regra("slug_servico_unico", "um bloco por serviço em cada unidade",
                             lambda df: pl.struct("slug", "servico").is_duplicated(), "alerta")],
    }


# o mesmo recurso gera as duas tabelas; o cache evita ler o HTML duas vezes
_cache: Dict[str, Dict[str, pl.DataFrame]] = {}


def _tabela(nome: str):
    def ler_tabela(v, cfg):
        if v.sha256 not in _cache:
            _cache.clear()
            _cache[v.sha256] = ler_portal(v.ler_json())
        return _cache[v.sha256][nome]
    return ler_tabela


TABELAS: Dict[str, TabelaSilver] = {
    "unidades": TabelaSilver("pci_portal", _tabela("unidades")),
    "servicos": TabelaSilver("pci_portal", _tabela("servicos")),
}


def caminho(tabela: str):
    return etapas.caminho_silver(FONTE, tabela)


def ler(tabela: str) -> pl.DataFrame:
    return etapas.ler_silver(FONTE, tabela)
