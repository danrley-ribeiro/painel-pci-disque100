"""Coleta da fonte tabnet_dive (#47): consultas ao TABNET da DIVE/SC.

Dois recursos por ano (arquivo violAA.dbf), cada um com as consultas do ano num
JSON só e o trecho `<PRE>` de cada resposta como veio:

- `notificacoes_<ano>`: município x idade, uma consulta por tipo de violência;
- `mensal_<ano>` (#53): município x mês da notificação, uma consulta por grupo
  etário (filtro de idades simples), mais a consulta anual sem filtro de tipo
  para conferir os totais.

O ano novo entra sozinho: os recursos são criados de `ano_inicial` até o ano
corrente, e um ano que a DIVE ainda não publicou vira um recurso vazio
(`disponivel = false`).
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
from typing import Any, Dict, List, Optional

from pipeline.fontes.tabnet_dive import FONTE, anos, recurso, recurso_mensal
from pipeline.fontes.tabnet_dive.silver import grupo_etario, idade_do_rotulo
from pipeline.nucleo import etapas
from pipeline.nucleo.etapas import Coletor
from pipeline.nucleo.http import ClienteHttp, ErroColeta, Resposta
from pipeline.nucleo.log import obter

log = obter("tabnet_dive.coleta")

SEM_REGISTRO = "Nenhum registro selecionado"
COD_SIM = re.compile(r"</b>\s*Sim\s*<br", re.I)


def _texto(resp: Resposta) -> str:
    return resp.conteudo.decode("latin-1")


def _opcoes(pagina: str, campo: str) -> List[tuple]:
    m = re.search(r'<SELECT NAME="%s"[^>]*>(.*?)</SELECT>' % re.escape(campo), pagina, re.S | re.I)
    if not m:
        return []
    return [(v, html.unescape(t).strip())
            for v, t in re.findall(r'<OPTION[^>]*VALUE="([^"]*)"[^>]*>([^<\n]*)', m.group(1), re.I)]


class Tabnet:
    """Cliente do TABNET: lê o formulário uma vez e faz as consultas."""

    def __init__(self, tab: Dict[str, Any], http: Optional[ClienteHttp] = None) -> None:
        self.tab = tab
        self.http = http or ClienteHttp()
        self._formulario: Optional[str] = None

    @property
    def formulario(self) -> str:
        if self._formulario is None:
            r = self.http.get(self.tab["url_formulario"],
                              validar=lambda r: None if "<SELECT" in _texto(r).upper() else "formulário sem campos")
            self._formulario = _texto(r)
        return self._formulario

    def arquivo_do_ano(self, ano: int) -> Optional[str]:
        """Nome do arquivo do ano, ou None se a DIVE ainda não publicou."""
        for valor, rotulo in _opcoes(self.formulario, "Arquivos"):
            if rotulo == str(ano):
                return valor
        return None

    def codigo_sim(self, campo: str) -> str:
        for valor, rotulo in _opcoes(self.formulario, "S" + campo):
            if rotulo == self.tab["rotulo_sim"]:
                return valor
        raise ErroColeta(f"campo {campo!r} sem a opção {self.tab['rotulo_sim']!r}: o formulário do TABNET mudou")

    def consultar(self, arquivo: str, campo_filtro: str, *, coluna: Optional[str] = None,
                  idades: Optional[List[str]] = None) -> tuple:
        """Uma consulta; devolve (trecho <PRE> como veio, resposta)."""
        t = self.tab
        pares = [("Linha", t["linha"]), ("Coluna", coluna or t["coluna"]), ("Incremento", t["incremento"]),
                 ("Arquivos", arquivo)]
        if idades is not None:
            if not idades:
                raise ErroColeta("Consulta etária sem idades selecionadas")
            pares += [(t["campo_idade"], idade) for idade in idades]
        if campo_filtro:
            pares.append(("S" + campo_filtro, self.codigo_sim(campo_filtro)))
        pares += [("formato", "prn"), ("mostre", "Mostra")]
        corpo = urllib.parse.urlencode(pares, encoding="latin-1").encode("ascii")

        def validar(r: Resposta) -> Optional[str]:
            texto = _texto(r)
            if SEM_REGISTRO in texto:
                return None      # tipo sem nenhum caso no ano: resultado vazio, não erro
            if "<PRE>" not in texto.upper():
                return "resposta sem tabela: " + re.sub(r"<[^>]+>", " ", texto)[-200:].strip()
            if campo_filtro and not COD_SIM.search(texto):
                return f"filtro {campo_filtro} não ficou em '{t['rotulo_sim']}'"
            return None

        r = self.http.post(t["url_consulta"], data=corpo, validar=validar,
                           headers={"Content-Type": "application/x-www-form-urlencoded"})
        texto = _texto(r)
        m = re.search(r"<PRE>(.*?)</PRE>", texto, re.S | re.I)
        return (m.group(1).strip() if m else ""), r


def coletar_ano(tabnet: Tabnet, ano: int) -> tuple:
    tab = tabnet.tab
    arquivo = tabnet.arquivo_do_ano(ano)
    origem: Dict[str, Any] = {"url": tab["url_consulta"], "ano": ano, "arquivo": arquivo}
    if arquivo is None:
        log.warning("%s: arquivo de %d ainda não publicado no TABNET", FONTE, ano)
        pacote = {"ano": ano, "arquivo": None, "disponivel": False, "consultas": {}}
    else:
        consultas = {}
        for tipo, campo in tab["tipos"].items():
            consultas[tipo], _ = tabnet.consultar(arquivo, campo)
            time.sleep(float(tab.get("pausa_s", 0)))
        pacote = {"ano": ano, "arquivo": arquivo, "disponivel": True, "consultas": consultas}
        origem["consultas"] = len(consultas)
    return json.dumps(pacote, ensure_ascii=False, indent=1).encode("utf-8"), "json", origem


def coletar_mensal(tabnet: Tabnet, ano: int) -> tuple:
    """Município x mês da notificação por grupo etário, mais a consulta anual que confere os totais."""
    tab = tabnet.tab
    arquivo = tabnet.arquivo_do_ano(ano)
    origem: Dict[str, Any] = {"url": tab["url_consulta"], "ano": ano, "arquivo": arquivo}
    if arquivo is None:
        log.warning("%s: arquivo de %d ainda não publicado no TABNET (consulta mensal)", FONTE, ano)
        pacote = {"ano": ano, "arquivo": None, "disponivel": False, "consultas": {}, "anual_conferencia": ""}
        return json.dumps(pacote, ensure_ascii=False, sort_keys=True).encode("utf-8"), "json", origem
    coluna = next((v for v, _ in _opcoes(tabnet.formulario, "Coluna") if v.startswith(tab["coluna_mensal"])), None)
    if coluna is None:
        raise ErroColeta(f"TABNET sem a dimensão {tab['coluna_mensal']!r}: o formulário mudou")
    catalogo = _opcoes(tabnet.formulario, tab["campo_idade"])
    consultas = {}
    for grupo in tab["grupos_mensais"]:
        idades = [v for v, rotulo in catalogo if grupo_etario(idade_do_rotulo(rotulo)) == grupo]
        if len(idades) != tab["idades_por_grupo"][grupo]:
            raise ErroColeta(f"catálogo etário do TABNET mudou para {grupo}: {len(idades)} idades, esperadas "
                             f"{tab['idades_por_grupo'][grupo]}; revisar antes de coletar")
        consultas[grupo], _ = tabnet.consultar(arquivo, "", coluna=coluna, idades=idades)
        time.sleep(float(tab.get("pausa_s", 0)))
    anual, _ = tabnet.consultar(arquivo, "")
    pacote = {"ano": ano, "arquivo": arquivo, "disponivel": True, "referencia_temporal": "mes_notificacao",
              "consultas": consultas, "anual_conferencia": anual}
    origem.update(coluna=coluna, grupos=list(tab["grupos_mensais"]), consultas=len(consultas) + 1)
    return json.dumps(pacote, ensure_ascii=False, sort_keys=True).encode("utf-8"), "json", origem


def completar_recursos(cfg_fonte: Dict[str, Any], lista: Optional[List[int]] = None) -> None:
    """Cria no config os dois recursos de cada ano (o ano corrente vence mais cedo)."""
    tab = cfg_fonte["tabnet"]
    lista = lista or anos()
    recursos = cfg_fonte.setdefault("recursos", {})
    for ano in lista:
        periodicidade = (tab["periodicidade_ano_corrente"] if ano == lista[-1]
                         else tab["periodicidade_anos_anteriores"])
        recursos[recurso(ano)] = {
            "descricao": f"Notificações de violência de {ano} por município de residência e idade (TABNET)",
            "periodicidade": periodicidade,
        }
        recursos[recurso_mensal(ano)] = {
            "descricao": f"Notificações de {ano} por município de residência, mês da notificação e grupo etário (TABNET)",
            "periodicidade": periodicidade,
        }


def coletores(cfg_fonte: Dict[str, Any], lista: Optional[List[int]] = None) -> Dict[str, Coletor]:
    lista = lista or anos()
    completar_recursos(cfg_fonte, lista)
    tabnet = Tabnet(cfg_fonte["tabnet"])
    saida = {recurso(ano): Coletor(lambda ano=ano: coletar_ano(tabnet, ano), periodo=str(ano)) for ano in lista}
    saida.update({recurso_mensal(ano): Coletor(lambda ano=ano: coletar_mensal(tabnet, ano), periodo=str(ano))
                  for ano in lista})
    return saida
