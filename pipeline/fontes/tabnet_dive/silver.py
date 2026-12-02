"""Silver da fonte tabnet_dive (#48): do trecho `<PRE>` do TABNET para o formato longo.

Por ano, a tabela `notificacoes_<ano>` (uma linha por município, tipo de violência
e idade simples, só com casos > 0; ausência = zero) e, da consulta mensal (#53),
`mensal_<ano>` (município x mês x grupo etário), `conferencia_mensal_<ano>`
(mensal x anual da mesma coleta) e `cobertura_mensal_<ano>` (grupos consultados).
O que a limpeza faz:

- o código do município do TABNET tem 6 dígitos; o 7º (dígito verificador do
  IBGE) é calculado, para chegar ao `cod_ibge` das outras fontes;
- descarta a linha `Total` e a coluna `Total` (guardando o total do site, em
  `total_tipo_site`, para a regra que confere a soma);
- `-` e células vazias valem zero; entidades HTML (`&atilde;`) viram texto;
- linhas sem município identificável (`420000 Município ignorado - SC`, que o
  TABNET numera como município, ou "Ignorado" sem código) ficam sem `cod_ibge` e
  vão para a quarentena; o código também precisa existir em `geo.municipios`
  (regra `cod_ibge_existe`), então um código fictício como 4200002 não passa;
- a idade vira número e o grupo etário: criança até 11, adolescente 12 a 17,
  adulto 18 a 59, idoso 60 ou mais (ECA e Estatuto da Pessoa Idosa);
- na consulta mensal, a soma dos meses tem de bater com o total de cada linha, a
  soma dos municípios com a linha Total e cada município com a consulta anual
  por idade da mesma coleta; qualquer diferença interrompe a carga.
"""

from __future__ import annotations

import csv
import html
import io
import re
from typing import Any, Dict, List, Optional

import polars as pl

from pipeline.fontes.tabnet_dive import FONTE, anos, recurso, recurso_mensal
from pipeline.nucleo import bronze, etapas, qualidade as q
from pipeline.nucleo.etapas import TabelaSilver

ESQUEMA_VAZIO = {
    "cod_ibge": pl.Utf8, "municipio": pl.Utf8, "ano": pl.Int32, "tipo_violencia": pl.Utf8,
    "idade": pl.Int32, "grupo_etario": pl.Utf8, "casos": pl.Int64, "total_tipo_site": pl.Int64,
}
ESQUEMA_MENSAL = {"cod_ibge": pl.Utf8, "municipio": pl.Utf8, "ano": pl.Int32, "mes": pl.Int32,
                  "grupo_etario": pl.Utf8, "casos": pl.Int64}
ESQUEMA_CONFERENCIA_MENSAL = {"cod_ibge": pl.Utf8, "municipio": pl.Utf8, "ano": pl.Int32, "grupo_etario": pl.Utf8,
                              "escopo": pl.Utf8, "total_mensal": pl.Int64, "total_anual": pl.Int64,
                              "diferenca": pl.Int64}
ESQUEMA_COBERTURA_MENSAL = {"ano": pl.Int32, "grupo_etario": pl.Utf8, "consultado_em": pl.Utf8,
                            "bronze_sha256": pl.Utf8, "referencia_temporal": pl.Utf8}
MESES = ("Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
         "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro")
RE_MUNICIPIO = re.compile(r"^(\d{6})\s+(.+)$")
COD_UF_IGNORADO = "420000"      # "Município ignorado - SC": o TABNET dá código a quem não tem município


def digito_ibge(cod6: str) -> str:
    """Dígito verificador do código de município do IBGE (pesos 1 e 2 alternados)."""
    soma = 0
    for i, c in enumerate(cod6):
        p = int(c) * (1 if i % 2 == 0 else 2)
        soma += p // 10 + p % 10
    return str((10 - soma % 10) % 10)


def grupo_etario(idade: Optional[int]) -> str:
    if idade is None:
        return "ignorado"
    if idade <= 11:
        return "crianca"
    if idade <= 17:
        return "adolescente"
    if idade <= 59:
        return "adulto"
    return "idoso"


def idade_do_rotulo(rotulo: str) -> Optional[int]:
    """'menor de 01 ano' -> 0, '07 anos' -> 7, '80 anos e mais' -> 80, 'em branco' -> None."""
    r = rotulo.strip().lower()
    if r.startswith("menor"):
        return 0
    m = re.match(r"(\d+)", r)
    return int(m.group(1)) if m else None


def _inteiro(celula: str) -> int:
    c = celula.strip().strip('"')
    return 0 if c in ("", "-") else int(c.replace(".", ""))


def ler_consulta(pre: str, tipo: str, ano: int) -> List[Dict[str, Any]]:
    """Uma consulta (município x idade) em linhas longas, com o total do site em cada uma."""
    linhas = [html.unescape(l) for l in pre.splitlines() if l.strip() and l.strip() != "&"]
    leitor = list(csv.reader(linhas, delimiter=";"))
    if not leitor:
        return []
    cabecalho = leitor[0][1:-1]
    idades = [idade_do_rotulo(c) for c in cabecalho]
    corpo, total_site = [], 0
    for linha in leitor[1:]:
        if linha[0].strip().lower() == "total":
            total_site = _inteiro(linha[-1])
        else:
            corpo.append(linha)
    saida = []
    for linha in corpo:
        m = RE_MUNICIPIO.match(linha[0].strip())
        cod = (m.group(1) + digito_ibge(m.group(1))) if m and m.group(1) != COD_UF_IGNORADO else None
        nome = (m.group(2) if m else linha[0]).strip()
        for idade, celula in zip(idades, linha[1:-1]):
            casos = _inteiro(celula)
            if casos:
                saida.append({"cod_ibge": cod, "municipio": nome, "ano": ano, "tipo_violencia": tipo,
                              "idade": idade, "grupo_etario": grupo_etario(idade), "casos": casos,
                              "total_tipo_site": total_site})
    # tipo sem nenhum caso: guarda o total (zero) numa linha só para a conferência
    return saida or [{"cod_ibge": None, "municipio": "", "ano": ano, "tipo_violencia": tipo, "idade": None,
                      "grupo_etario": "ignorado", "casos": 0, "total_tipo_site": total_site}]


def ler_ano(ano: int):
    def ler(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
        pacote = v.ler_json()
        linhas = [l for tipo, pre in pacote["consultas"].items() for l in ler_consulta(pre, tipo, ano)]
        return pl.DataFrame(linhas, schema=ESQUEMA_VAZIO) if linhas else pl.DataFrame(schema=ESQUEMA_VAZIO)
    return ler


def _contagem(celula: str) -> int:
    n = _inteiro(celula)
    if n < 0:
        raise ValueError("notificações negativas no TABNET")
    return n


def _municipio(rotulo: str) -> tuple:
    m = RE_MUNICIPIO.match(rotulo.strip())
    cod = (m.group(1) + digito_ibge(m.group(1))) if m and m.group(1) != COD_UF_IGNORADO else None
    return cod, (m.group(2) if m else rotulo).strip()


def _ler_mensal_grupo(pre: str, grupo: str, ano: int) -> tuple:
    """Uma consulta município x mês de um grupo: linhas com casos, total por município e a linha Total."""
    linhas = [l for l in csv.reader(io.StringIO(html.unescape(pre)), delimiter=";") if len(l) > 1]
    dados, totais, total_site = [], {}, 0
    if not linhas:
        return dados, totais, total_site
    cabecalho = linhas[0]
    if cabecalho[-1] != "Total" or len(set(cabecalho)) != len(cabecalho):
        raise ValueError("cabeçalho mensal inválido")
    if any(m not in MESES for m in cabecalho[1:-1]):
        raise ValueError("mês desconhecido ou ignorado no TABNET; revisar antes de carregar")
    viu_total = False
    for linha in linhas[1:]:
        if len(linha) != len(cabecalho):
            raise ValueError("quantidade de células diferente do cabeçalho mensal")
        valores, total = [_contagem(v) for v in linha[1:-1]], _contagem(linha[-1])
        if sum(valores) != total:
            raise ValueError(f"soma dos meses difere do total: {linha[0]}")
        if linha[0].strip() == "Total":
            if viu_total:
                raise ValueError("linha Total duplicada")
            total_site, viu_total = total, True
            continue
        cod, nome = _municipio(linha[0])
        if (cod, nome) in totais:
            raise ValueError("município duplicado na consulta mensal")
        totais[(cod, nome)] = total
        dados += [{"cod_ibge": cod, "municipio": nome, "ano": ano, "mes": MESES.index(mes) + 1,
                   "grupo_etario": grupo, "casos": v} for mes, v in zip(cabecalho[1:-1], valores) if v]
    if not viu_total or sum(totais.values()) != total_site:
        raise ValueError("soma municipal difere da linha Total do TABNET")
    return dados, totais, total_site


def limpar_mensal(pacote: Dict[str, Any], grupos: List[str]) -> tuple:
    """(mensal, conferência) do pacote; confere todos os municípios, inclusive os ignorados, antes da quarentena."""
    ano = int(pacote["ano"])
    if not pacote.get("disponivel", True):
        return pl.DataFrame(schema=ESQUEMA_MENSAL), pl.DataFrame(schema=ESQUEMA_CONFERENCIA_MENSAL)
    esperados: Dict[tuple, int] = {}
    for linha in ler_consulta(pacote["anual_conferencia"], "total", ano):
        if linha["grupo_etario"] in grupos:
            chave = (linha["cod_ibge"], linha["municipio"], linha["grupo_etario"])
            esperados[chave] = esperados.get(chave, 0) + linha["casos"]
    dados, conferencia = [], []
    for grupo in grupos:
        linhas, totais, total_site = _ler_mensal_grupo(pacote["consultas"][grupo], grupo, ano)
        dados += linhas
        chaves = set(totais) | {(c, n) for c, n, g in esperados if g == grupo}
        for cod, nome in sorted(chaves, key=str):
            mensal, anual = totais.get((cod, nome), 0), esperados.get((cod, nome, grupo), 0)
            if mensal != anual:
                raise ValueError(f"mensal e anual divergem em {ano}/{grupo}/{nome}: {mensal} != {anual}")
            conferencia.append({"cod_ibge": cod, "municipio": nome, "ano": ano, "grupo_etario": grupo,
                                "escopo": "municipio", "total_mensal": mensal, "total_anual": anual, "diferenca": 0})
        anual = sum(v for (_, _, g), v in esperados.items() if g == grupo)
        if total_site != anual:
            raise ValueError(f"total estadual mensal x anual divergente: {ano}/{grupo}")
        conferencia.append({"cod_ibge": None, "municipio": "Total", "ano": ano, "grupo_etario": grupo,
                            "escopo": "site", "total_mensal": total_site, "total_anual": anual, "diferenca": 0})
    return pl.DataFrame(dados, schema=ESQUEMA_MENSAL), pl.DataFrame(conferencia, schema=ESQUEMA_CONFERENCIA_MENSAL)


def _ler_mensal(indice: int):
    def ler(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
        return limpar_mensal(v.ler_json(), cfg["tabnet"]["grupos_mensais"])[indice]
    return ler


def _ler_cobertura_mensal(v: bronze.VersaoBronze, cfg: Dict[str, Any]) -> pl.DataFrame:
    """Grupos efetivamente consultados no ano; um ano não publicado não entra (não vira zero)."""
    pacote = v.ler_json()
    if not pacote.get("disponivel", True):
        return pl.DataFrame(schema=ESQUEMA_COBERTURA_MENSAL)
    grupos = list(pacote["consultas"])
    return pl.DataFrame({"ano": [int(pacote["ano"])] * len(grupos), "grupo_etario": grupos,
                         "consultado_em": [v.ultima_verificacao.isoformat()] * len(grupos),
                         "bronze_sha256": [v.sha256] * len(grupos),
                         "referencia_temporal": [pacote["referencia_temporal"]] * len(grupos)},
                        schema=ESQUEMA_COBERTURA_MENSAL)


def tabelas(lista_anos: Optional[List[int]] = None) -> Dict[str, TabelaSilver]:
    """Tabela silver -> de qual recurso do bronze vem e como ler; refeitas a cada rodada."""
    saida = {}
    for ano in (lista_anos or anos()):
        saida[recurso(ano)] = TabelaSilver(recurso(ano), ler_ano(ano))
        saida[recurso_mensal(ano)] = TabelaSilver(recurso_mensal(ano), _ler_mensal(0))
        saida[f"conferencia_{recurso_mensal(ano)}"] = TabelaSilver(recurso_mensal(ano), _ler_mensal(1))
        saida[f"cobertura_{recurso_mensal(ano)}"] = TabelaSilver(recurso_mensal(ano), _ler_cobertura_mensal)
    return saida


def municipios_oficiais() -> List[str]:
    """Códigos de município de SC da relação oficial (silver do geo, vinda do IBGE)."""
    try:
        return etapas.ler_silver("geo", "municipios")["cod_ibge"].to_list()
    except FileNotFoundError as e:
        raise FileNotFoundError("falta a relação oficial de municípios: rode `python -m pipeline geo` antes") from e


def _municipio_existe(oficiais: List[str]) -> q.Regra:
    return q.Regra("cod_ibge_existe", "código IBGE existe na relação oficial de municípios (geo.municipios)",
                   lambda df: pl.col("cod_ibge").is_not_null() & ~pl.col("cod_ibge").is_in(oficiais),
                   "quarentena")


def _conferir_totais() -> q.Regra:
    """A soma dos municípios tem de bater com a linha Total que o site mostra, por tipo."""
    def teste(df: pl.DataFrame) -> tuple:
        if df.is_empty():
            return True, "sem dados"
        d = (df.group_by("tipo_violencia")
             .agg(pl.col("casos").sum().alias("soma"), pl.col("total_tipo_site").first().alias("site"))
             .filter(pl.col("soma") != pl.col("site")))
        return d.is_empty(), "tudo confere" if d.is_empty() else f"divergem do site: {d.to_dicts()}"
    return q.Regra("soma_igual_total_site", "soma dos municípios = Total do TABNET", teste,
                   "bloqueia", de_tabela=True)


def regras(cfg: Dict[str, Any], lista_anos: Optional[List[int]] = None) -> Dict[str, List[q.Regra]]:
    lista = lista_anos or anos()
    hoje = lista[-1]
    oficiais = municipios_oficiais()
    comuns = [
        q.colunas_obrigatorias(list(ESQUEMA_VAZIO)),
        q.padrao("cod_ibge", r"^42\d{5}$", "código IBGE de SC com 7 dígitos"),
        _municipio_existe(oficiais),
        q.intervalo("casos", 0, None),
        _conferir_totais(),
    ]
    mensais = [
        q.colunas_obrigatorias(list(ESQUEMA_MENSAL)),
        q.padrao("cod_ibge", r"^42\d{5}$", "código IBGE de SC com 7 dígitos"),
        _municipio_existe(oficiais),
        q.intervalo("mes", 1, 12, "bloqueia"),
        q.intervalo("casos", 1, None),
    ]
    # o ano corrente pode estar sem arquivo publicado (virada de ano); os demais, não
    saida = {}
    for ano in lista:
        minimo = 0 if ano == hoje else 1
        saida[recurso(ano)] = comuns + [q.contagem(minimo)]
        saida[recurso_mensal(ano)] = mensais + [q.contagem(minimo)]
    return saida


def ler(tabela: str) -> pl.DataFrame:
    return etapas.ler_silver(FONTE, tabela)
