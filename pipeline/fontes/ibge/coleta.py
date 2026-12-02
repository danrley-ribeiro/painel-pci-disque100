"""Coleta da fonte IBGE, com busca incremental por período no SIDRA."""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional

from pipeline.clientes.ibge import IBGEClient
from pipeline.fontes.ibge import FONTE
from pipeline.nucleo import bronze, etapas
from pipeline.nucleo.config import carregar
from pipeline.nucleo.controle import Execucao
from pipeline.nucleo.etapas import Coletor, origem_http
from pipeline.nucleo.log import obter

log = obter("ibge.coleta")


def _coluna_ano(cabecalho: Dict[str, Any]) -> str:
    for chave, rotulo in cabecalho.items():
        if chave.startswith("D") and chave.endswith("C") and (
            "ano" in str(rotulo).lower() or "per" in str(rotulo).lower()
        ):
            return chave
    raise ValueError("cabeçalho SIDRA não contém a dimensão de ano/período")


def _anos_no_bronze(dados: Any) -> List[str]:
    if not isinstance(dados, list) or len(dados) < 2:
        return []
    coluna = _coluna_ano(dados[0])
    return sorted({
        str(linha[coluna])
        for linha in dados[1:]
        if linha.get("NC") == "6" and linha.get(coluna)
    })


def _dimensao(cabecalho: Dict[str, Any], trecho: str) -> Optional[str]:
    return next(
        (
            chave for chave, rotulo in cabecalho.items()
            if chave.startswith("D") and chave.endswith("C")
            and trecho in str(rotulo).lower()
        ),
        None,
    )


def _periodos_completos(
    dados: Any,
    cfg_recurso: Dict[str, Any],
    cfg_municipios: Dict[str, Any],
) -> set:
    if not isinstance(dados, list) or len(dados) < 2:
        return set()

    cabecalho = dados[0]
    coluna_ano = _coluna_ano(cabecalho)
    coluna_municipio = _dimensao(cabecalho, "munic")
    coluna_variavel = _dimensao(cabecalho, "vari")
    coluna_idade = next(
        (
            chave for chave, rotulo in cabecalho.items()
            if chave.startswith("D") and chave.endswith("C")
            and "idade" in str(rotulo).lower()
            and "forma" not in str(rotulo).lower()
        ),
        None,
    )
    if coluna_municipio is None:
        raise ValueError("cabeçalho SIDRA não contém a dimensão de município")

    classificacoes_idade = cfg_recurso.get("classificacoes", {}).get("287")
    if classificacoes_idade:
        coluna_classe = coluna_idade
        classes_esperadas = {str(codigo) for codigo in classificacoes_idade}
        permite_traco = True
    elif coluna_variavel:
        coluna_classe = coluna_variavel
        classes_esperadas = {str(codigo) for codigo in cfg_recurso["variaveis"]}
        permite_traco = False
    else:
        coluna_classe = None
        classes_esperadas = {""}
        permite_traco = False

    por_ano: Dict[str, List[Dict[str, Any]]] = {}
    for linha in dados[1:]:
        if linha.get("NC") != "6":
            continue
        ano = str(linha.get(coluna_ano, ""))
        por_ano.setdefault(ano, []).append(linha)

    completos = set()
    for ano, linhas in por_ano.items():
        try:
            esperado_municipios = int(
                cfg_municipios["quantidade_esperada_ate_2011"]
                if int(ano) < int(cfg_municipios["ano_inicio_completo"])
                else cfg_municipios["quantidade_esperada"]
            )
        except ValueError:
            continue

        chaves = []
        for linha in linhas:
            municipio = str(linha.get(coluna_municipio, ""))
            classe = str(linha.get(coluna_classe, "")) if coluna_classe else ""
            valor = str(linha.get("V", "")).strip()
            try:
                numero = float(valor.replace(",", "."))
                valor_valido = math.isfinite(numero) and (numero >= 0 if permite_traco else numero > 0)
            except ValueError:
                valor_valido = permite_traco and valor == "-"
            if valor_valido:
                chaves.append((municipio, classe))

        esperado_linhas = esperado_municipios * len(classes_esperadas)
        classes_por_municipio: Dict[str, set] = {}
        for municipio, classe in chaves:
            classes_por_municipio.setdefault(municipio, set()).add(classe)
        if (
            len(chaves) == esperado_linhas
            and len(set(chaves)) == esperado_linhas
            and len(classes_por_municipio) == esperado_municipios
            and all(classes == classes_esperadas for classes in classes_por_municipio.values())
        ):
            completos.add(ano)
    return completos


def _combinar_periodos(
    anteriores: List[Dict[str, Any]],
    novos: List[Dict[str, Any]],
    coluna_ano: str,
    periodos_substituidos: List[str],
) -> List[Dict[str, Any]]:
    if anteriores and novos and anteriores[0] != novos[0]:
        raise ValueError("o cabeçalho SIDRA mudou entre períodos; não é seguro combinar as respostas")
    substituidos = set(periodos_substituidos)
    retidos = [
        linha for linha in anteriores[1:]
        if str(linha.get(coluna_ano, "")) not in substituidos
    ]
    return [anteriores[0] if anteriores else novos[0], *retidos, *novos[1:]]


def _periodos_configurados(cfg_recurso: Dict[str, Any], ibge: IBGEClient, tabela: int) -> List[str]:
    periodo = str(cfg_recurso.get("periodo", "all"))
    if periodo == "all":
        return ibge.periodos_sidra(tabela)
    return [parte.strip() for parte in periodo.split(",") if parte.strip()]


def _coletor_sidra_incremental(
    ibge: IBGEClient,
    nome_recurso: str,
    cfg_recurso: Dict[str, Any],
    uf: str,
    cfg_municipios: Dict[str, Any],
) -> Coletor:
    tabela = int(cfg_recurso["tabela"])
    variaveis = [int(valor) for valor in cfg_recurso["variaveis"]]
    classificacoes = cfg_recurso.get("classificacoes")

    def baixar(periodos: List[str]) -> tuple:
        consulta = ",".join(periodos) if periodos else str(cfg_recurso.get("periodo", "all"))
        resposta = ibge.bruto_sidra(
            tabela, variaveis, consulta, uf, classificacoes=classificacoes,
        )
        return resposta, resposta.json()

    def buscar_incremental() -> tuple:
        periodos_remotos = _periodos_configurados(cfg_recurso, ibge, tabela)
        anterior = bronze.ultima(FONTE, nome_recurso)
        dados_anteriores = anterior.ler_json() if anterior else None
        periodos_locais = _anos_no_bronze(dados_anteriores)

        if dados_anteriores and periodos_remotos:
            completos = _periodos_completos(dados_anteriores, cfg_recurso, cfg_municipios)
            periodos_busca = [p for p in periodos_remotos if p not in completos]
            if not periodos_busca:
                log.info(
                    "%s: todos os %d período(s) remotos já estão completos no bronze",
                    nome_recurso, len(periodos_remotos),
                )
                origem_anterior = dict(anterior.metadados.get("origem", {}))
                origem_anterior.update(anos_novos=[], anos_no_bronze=periodos_locais)
                return anterior.caminho.read_bytes(), "json", origem_anterior

            log.info(
                "%s: buscando %d período(s) novo(s) ou incompleto(s): %s",
                nome_recurso, len(periodos_busca), ", ".join(periodos_busca),
            )
            resposta, novos = baixar(periodos_busca)
            combinado = _combinar_periodos(
                dados_anteriores, novos, _coluna_ano(dados_anteriores[0]), periodos_busca,
            )
            conteudo = json.dumps(combinado, ensure_ascii=False).encode("utf-8")
            periodos_combinados = sorted(set(periodos_locais) | set(periodos_busca))
            return conteudo, "json", origem_http(
                resposta,
                tabela=tabela,
                variaveis=variaveis,
                anos_novos=periodos_busca,
                anos_no_bronze=periodos_combinados,
                referencia_fonte=periodos_combinados[-1],
            )

        resposta, dados = baixar(periodos_remotos)
        periodos_baixados = _anos_no_bronze(dados)
        return resposta.conteudo, "json", origem_http(
            resposta,
            tabela=tabela,
            variaveis=variaveis,
            anos_novos=periodos_baixados,
            anos_no_bronze=periodos_baixados,
            referencia_fonte=periodos_baixados[-1] if periodos_baixados else None,
        )

    def buscar_forcado() -> tuple:
        periodos = _periodos_configurados(cfg_recurso, ibge, tabela)
        log.info("%s: atualizando todos os períodos configurados", nome_recurso)
        resposta, dados = baixar(periodos)
        periodos_baixados = _anos_no_bronze(dados)
        return resposta.conteudo, "json", origem_http(
            resposta,
            tabela=tabela,
            variaveis=variaveis,
            anos_novos=periodos_baixados,
            anos_no_bronze=periodos_baixados,
            referencia_fonte=periodos_baixados[-1] if periodos_baixados else None,
        )

    return Coletor(
        buscar_incremental,
        periodo=str(cfg_recurso.get("periodo", "all")),
        buscar_forcado=buscar_forcado,
    )


def coletores(cfg_fonte: Dict[str, Any]) -> Dict[str, Coletor]:
    uf = carregar().geral["projeto"]["uf_sigla"]
    cliente = IBGEClient()
    return {
        nome: _coletor_sidra_incremental(
            cliente, nome, recurso, uf, cfg_fonte["municipios"],
        )
        for nome, recurso in cfg_fonte["recursos"].items()
    }


def coletar(
    ex: Execucao,
    cfg_fonte: Dict[str, Any],
    forcar: bool = False,
    somente: Optional[List[str]] = None,
) -> Dict[str, bronze.VersaoBronze]:
    """Garante uma versão no bronze para cada recurso selecionado."""
    return etapas.coletar(ex, FONTE, cfg_fonte, coletores(cfg_fonte), forcar=forcar, somente=somente)
