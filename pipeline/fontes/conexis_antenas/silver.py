"""Silver da fonte conexis_antenas: da planilha das ERBs do país para as ERBs de SC.

Duas tabelas, as duas lidas do mesmo bronze (o ZIP com a planilha):

- `erbs_sc`: uma linha por ERB de SC (a planilha tem o país inteiro; só SC é mantida);
- `resumo_brasil`: o resumo da primeira aba (ERBs por UF, empresa e tecnologia), usado
  para conferir a carga e dar o contexto nacional.

Limpeza:
- latitude e longitude vêm como graus, minutos e segundos coladas (`26S5303` = 26°53'03" S)
  e viram **grau decimal com sinal** (S e W negativos), o mesmo padrão de `geo.dim_municipios`;
- o código do município já vem com 7 dígitos (IBGE), é o `cod_ibge` das outras fontes;
- `SIM` nas colunas 2G a 5G vira verdadeiro; célula vazia, falso;
- o nome da empresa vira um nome curto (`config/fontes/conexis_antenas.toml`).
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

import polars as pl

from pipeline.fontes.conexis_antenas import FONTE, RECURSO, planilha
from pipeline.nucleo import bronze, etapas, qualidade as q
from pipeline.nucleo.etapas import TabelaSilver

COLUNAS_PLANILHA = ["NumEstacao", "NomeEntidade", "EnderecoEstacao", "SiglaUf", "CodMunicipio", "NomeMunicipio",
                    "Latitude", "Longitude", "2G", "3G", "4G", "5G"]

ESQUEMA_ERBS = {
    "num_estacao": pl.Utf8, "operadora": pl.Utf8, "operadora_original": pl.Utf8, "endereco": pl.Utf8,
    "uf": pl.Utf8, "cod_ibge": pl.Utf8, "municipio": pl.Utf8, "latitude": pl.Float64, "longitude": pl.Float64,
    "latitude_dms": pl.Utf8, "longitude_dms": pl.Utf8, "tem_2g": pl.Boolean, "tem_3g": pl.Boolean,
    "tem_4g": pl.Boolean, "tem_5g": pl.Boolean, "total_uf_site": pl.Int64,
}
ESQUEMA_RESUMO = {"dimensao": pl.Utf8, "rotulo": pl.Utf8, "estacoes": pl.Int64, "mes_referencia": pl.Utf8}

RE_DMS = re.compile(r"^(\d{1,3})([NSEW])(\d{2})(\d{2})(?:[.,](\d+))?$")


class ErroLayout(ValueError):
    """A planilha mudou de formato (aba ou coluna que o parser espera não existe)."""


def dms_para_decimal(texto: Optional[str]) -> Optional[float]:
    """'26S5303' -> -26.884167 (graus, minutos e segundos colados; S e W são negativos)."""
    m = RE_DMS.match((texto or "").strip().upper())
    if not m:
        return None
    graus, hemisferio, minutos, segundos, fracao = m.groups()
    s = int(segundos) + (float("0." + fracao) if fracao else 0.0)
    if int(minutos) >= 60 or s >= 60:
        return None
    valor = int(graus) + int(minutos) / 60 + s / 3600
    return round(-valor if hemisferio in "SW" else valor, 6)


def _inteiro(texto: Optional[str]) -> Optional[int]:
    try:
        return int(float(texto))
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def _planilha(sha: str, caminho: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Lê o ZIP uma vez por versão do bronze: (todas as ERBs como dicionários, resumo)."""
    from pipeline.nucleo.config import carregar

    c = carregar().fonte(FONTE)["conexis"]
    x = planilha.abrir_xlsx_do_zip(caminho)
    textos = planilha._textos(x)
    for aba in (c["aba_dados"], c["aba_resumo"]):
        if aba not in planilha.abas(x):
            raise ErroLayout(f"aba {aba!r} não existe na planilha; abas: {list(planilha.abas(x))}")

    it = planilha.linhas(x, c["aba_dados"], textos)
    cab = next(it)
    pos = {nome: col for col, nome in cab.items()}
    faltam = [n for n in COLUNAS_PLANILHA if n not in pos]
    if faltam:
        raise ErroLayout(f"colunas que faltam na aba {c['aba_dados']!r}: {faltam}; achadas: {list(pos)}")
    erbs = [{n: r.get(pos[n]) for n in COLUNAS_PLANILHA} for r in it]

    return erbs, _resumo(planilha.linhas(x, c["aba_resumo"], textos))


def _resumo(linhas) -> List[Dict[str, Any]]:
    """Primeira aba: três blocos lado a lado (UF, empresa, tecnologia), cada um com rótulo e contagem."""
    blocos = {"uf": ("UF", 2, 3), "empresa": ("Empresa", 5, 6), "tecnologia": ("Tecnologia", 8, 9)}
    mes, saida, achou_cabecalho = None, [], False
    for r in linhas:
        if not achou_cabecalho and r.get(2, "").startswith("M"):
            mes = r.get(3)
        if r.get(2) == "UF":
            achou_cabecalho = True
            continue
        if not achou_cabecalho:
            continue
        for dim, (_, c_rot, c_val) in blocos.items():
            if c_rot in r and c_val in r and _inteiro(r[c_val]) is not None:
                saida.append({"dimensao": dim, "rotulo": r[c_rot].strip(), "estacoes": _inteiro(r[c_val]),
                              "mes_referencia": mes})
    if not any(l["dimensao"] == "uf" for l in saida):
        raise ErroLayout("resumo por UF não encontrado na primeira aba")
    return saida


def ler_erbs(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
    c = cfg["conexis"]
    erbs, resumo = _planilha(v.sha256, str(v.caminho))
    total_uf = next((l["estacoes"] for l in resumo if l["dimensao"] == "uf" and l["rotulo"] == c["uf"]), None)
    nomes = c.get("operadoras", {})
    linhas = []
    for r in erbs:
        if (r["SiglaUf"] or "").strip().upper() != c["uf"]:
            continue
        original = (r["NomeEntidade"] or "").strip()
        linhas.append({
            "num_estacao": (r["NumEstacao"] or "").strip(),
            "operadora": nomes.get(original, original),
            "operadora_original": original,
            "endereco": (r["EnderecoEstacao"] or "").strip() or None,
            "uf": r["SiglaUf"].strip().upper(),
            "cod_ibge": (r["CodMunicipio"] or "").strip(),
            "municipio": (r["NomeMunicipio"] or "").strip(),
            "latitude": dms_para_decimal(r["Latitude"]),
            "longitude": dms_para_decimal(r["Longitude"]),
            "latitude_dms": r["Latitude"],
            "longitude_dms": r["Longitude"],
            "tem_2g": (r["2G"] or "").strip().upper() == "SIM",
            "tem_3g": (r["3G"] or "").strip().upper() == "SIM",
            "tem_4g": (r["4G"] or "").strip().upper() == "SIM",
            "tem_5g": (r["5G"] or "").strip().upper() == "SIM",
            "total_uf_site": total_uf,
        })
    return pl.DataFrame(linhas, schema=ESQUEMA_ERBS)


def ler_resumo(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
    _, resumo = _planilha(v.sha256, str(v.caminho))
    return pl.DataFrame(resumo, schema=ESQUEMA_RESUMO)


TABELAS: Dict[str, TabelaSilver] = {
    "erbs_sc": TabelaSilver(RECURSO, ler_erbs),
    "resumo_brasil": TabelaSilver(RECURSO, ler_resumo),
}


def _linhas_igual_total_site() -> q.Regra:
    """O número de ERBs de SC lidas tem de ser o que o resumo da própria planilha informa para SC."""
    def teste(df: pl.DataFrame) -> tuple:
        site = df["total_uf_site"].drop_nulls().unique().to_list()
        ok = len(site) == 1 and df.height == site[0]
        return ok, f"{df.height} ERBs lidas, resumo da planilha: {site}"
    return q.Regra("linhas_igual_resumo", "ERBs de SC lidas = total de SC no resumo", teste, "bloqueia",
                   de_tabela=True)


def _resumo_fecha() -> q.Regra:
    """Em cada dimensão, a soma das linhas tem de ser o 'Total' do resumo."""
    def teste(df: pl.DataFrame) -> tuple:
        ruins = []
        for dim in ("uf", "empresa"):
            d = df.filter(pl.col("dimensao") == dim)
            total = d.filter(pl.col("rotulo") == "Total")["estacoes"].to_list()
            soma = d.filter(pl.col("rotulo") != "Total")["estacoes"].sum()
            if len(total) != 1 or total[0] != soma:
                ruins.append(f"{dim}: soma {soma}, total {total}")
        return not ruins, "; ".join(ruins) or "fecha"
    return q.Regra("resumo_fecha", "soma por UF e por empresa = Total", teste, "bloqueia", de_tabela=True)


def regras(cfg: Dict[str, Any]) -> Dict[str, List[q.Regra]]:
    c, lim = cfg["conexis"], cfg["limites"]
    return {
        "erbs_sc": [
            q.colunas_obrigatorias(list(ESQUEMA_ERBS)),
            q.contagem(int(c["erbs_sc_minimo"]), int(c["erbs_sc_maximo"])),
            _linhas_igual_total_site(),
            q.padrao("cod_ibge", r"^42\d{5}$", "código IBGE de SC com 7 dígitos"),
            q.nao_nulo("num_estacao"),
            q.unico("num_estacao"),
            q.nao_nulo("latitude"),
            q.nao_nulo("longitude"),
            q.intervalo("latitude", lim["lat_min"], lim["lat_max"]),
            q.intervalo("longitude", lim["lon_min"], lim["lon_max"]),
        ],
        "resumo_brasil": [q.contagem(10), _resumo_fecha()],
    }


def ler(tabela: str) -> pl.DataFrame:
    return etapas.ler_silver(FONTE, tabela)
