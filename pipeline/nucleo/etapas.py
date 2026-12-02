"""Etapas comuns a todas as fontes: coleta (bronze), silver e a rodada completa.

Uma fonte só precisa dizer:
- **o que coletar**: um `Coletor` por recurso. Recurso simples nem precisa de
  código: com `url = "..."` (GET) ou `arquivo = "..."` (arquivo local) no TOML,
  `coletores_padrao` monta o coletor sozinho;
- **como limpar**: um parser por tabela silver (`TabelaSilver`) e as regras de
  qualidade de cada uma;
- **como montar o gold**: uma função que recebe a execução, a configuração e os
  hashes do silver e grava as tabelas finais (ver `geo/gold.py`).

`executar_fonte` faz o resto: periodicidade, deduplicação por hash, portão de
qualidade, quarentena, registro em `meta.cargas` e reprocessamento só do que mudou.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import polars as pl

from pipeline.nucleo import atualizacao, base, bronze, qualidade as q
from pipeline.nucleo.config import carregar
from pipeline.nucleo.controle import Execucao, execucao, ultima_carga
from pipeline.nucleo.http import ClienteHttp, ErroColeta, Resposta
from pipeline.nucleo.log import obter, resumo

log = obter("etapas")


# =============================================================================
# Coleta -> bronze
# =============================================================================

@dataclass
class Coletor:
    """Como buscar um recurso: função que devolve (bytes, extensão, origem).

    Se `origem` tiver a chave `_hash_de`, esses bytes identificam o conteúdo
    no lugar da resposta inteira (ver `bronze.gravar`).
    """

    buscar: Callable[[], tuple]
    periodo: Optional[str] = None
    buscar_forcado: Optional[Callable[[], tuple]] = None


def origem_http(resp: Resposta, **extra: Any) -> Dict[str, Any]:
    return {"url": resp.url, "status": resp.status, "tipo": resp.tipo, "tentativas": resp.tentativas, **extra}


def coletor_http(url: str, params: Optional[Dict[str, Any]] = None, extensao: str = "json",
                 http: Optional[ClienteHttp] = None, periodo: Optional[str] = None) -> Coletor:
    """GET simples, com o retry e o User-Agent do núcleo."""
    def buscar() -> tuple:
        r = (http or ClienteHttp()).get(url, params=params or {})
        return r.conteudo, extensao, origem_http(r, params=params or {})
    return Coletor(buscar, periodo)


def coletor_arquivo(caminho: str, periodo: Optional[str] = None) -> Coletor:
    """Arquivo local (caminho relativo à raiz do repositório)."""
    def buscar() -> tuple:
        p = carregar().caminhos.raiz / caminho
        return p.read_bytes(), p.suffix.lstrip(".") or "bin", {"arquivo": caminho}
    return Coletor(buscar, periodo)


def coletores_padrao(cfg_fonte: Dict[str, Any]) -> Dict[str, Coletor]:
    """Coletores dos recursos declarados só no TOML, com `url` ou `arquivo`."""
    saida: Dict[str, Coletor] = {}
    for nome, r in cfg_fonte.get("recursos", {}).items():
        periodo = str(r["periodo"]) if "periodo" in r else None
        if "url" in r:
            saida[nome] = coletor_http(r["url"], r.get("params"), r.get("extensao", "json"), periodo=periodo)
        elif "arquivo" in r:
            saida[nome] = coletor_arquivo(r["arquivo"], periodo)
    return saida


def coletar(ex: Execucao, fonte: str, cfg_fonte: Dict[str, Any], coletores: Dict[str, Coletor],
            forcar: bool = False, somente: Optional[List[str]] = None) -> Dict[str, bronze.VersaoBronze]:
    """Garante uma versão no bronze para cada recurso e devolve a versão vigente de cada um.

    1. dentro da periodicidade do recurso: reaproveita (não chama a fonte);
    2. senão coleta; conteúdo igual ao anterior (mesmo hash) vira `sem_mudanca`;
    3. se a fonte falhar e houver versão anterior, segue com ela e registra a
       falha; sem versão anterior, a execução para.
    """
    resultado: Dict[str, bronze.VersaoBronze] = {}
    for recurso, coletor in coletores.items():
        if somente and recurso not in somente:
            v = bronze.ultima(fonte, recurso)
            if v:
                resultado[recurso] = v
            continue
        ttl = atualizacao.ttl_horas(cfg_fonte, recurso)
        anterior = bronze.ultima(fonte, recurso)
        t0 = time.time()

        if anterior and not forcar and ttl > 0 and anterior.idade_horas < ttl:
            ex.registrar_carga(recurso, "bronze", "reaproveitada", hash_conteudo=anterior.sha256,
                               arquivo=anterior.caminho.name, periodo_referencia=coletor.periodo,
                               referencia_fonte=anterior.metadados.get("referencia_fonte"), inicio=t0,
                               mensagem=f"consultada há {anterior.idade_horas:.1f} h, periodicidade "
                                       f"{atualizacao.periodicidade(cfg_fonte, recurso)} ({ttl:.0f} h)",
                               versao_em=anterior.coletado_em, verificado_em=anterior.ultima_verificacao)
            resultado[recurso] = anterior
            continue

        try:
            buscar = coletor.buscar_forcado if forcar and coletor.buscar_forcado else coletor.buscar
            conteudo, ext, origem = buscar()
        except (ErroColeta, OSError) as e:
            if anterior is None:
                ex.registrar_carga(recurso, "bronze", "falha", inicio=t0, mensagem=str(e)[:1000])
                raise
            log.error("%s: coleta falhou, seguindo com a versão de %s (%s)", recurso,
                      anterior.coletado_em.isoformat(), e)
            ex.registrar_carga(recurso, "bronze", "falha", hash_conteudo=anterior.sha256,
                               arquivo=anterior.caminho.name, inicio=t0,
                               mensagem=f"usando versão anterior; erro: {str(e)[:800]}",
                               versao_em=anterior.coletado_em, verificado_em=anterior.ultima_verificacao)
            resultado[recurso] = anterior
            continue

        hash_de = origem.pop("_hash_de", None)
        versao = bronze.gravar(fonte, recurso, conteudo, ext, origem, hash_de=hash_de)
        status = "nova" if versao.nova else "sem_mudanca"
        ex.registrar_carga(recurso, "bronze", status, hash_conteudo=versao.sha256, arquivo=versao.caminho.name,
                           periodo_referencia=coletor.periodo, referencia_fonte=origem.get("referencia_fonte"),
                           inicio=t0, mensagem=f"{versao.bytes / 1024:.0f} KB",
                           versao_em=versao.coletado_em, verificado_em=versao.ultima_verificacao)
        log.info("%s %-22s %-12s %8.0f KB  sha=%s", fonte, recurso, status, versao.bytes / 1024, versao.sha256[:12])
        resultado[recurso] = versao
    return resultado


# =============================================================================
# Bronze -> silver
# =============================================================================

@dataclass
class TabelaSilver:
    """Uma tabela silver: de qual recurso vem e como ler o bronze dele."""

    recurso: str
    ler: Callable[[bronze.VersaoBronze, Dict[str, Any]], pl.DataFrame]


def caminho_silver(fonte: str, tabela: str) -> Path:
    return carregar().caminhos.da_fonte("silver", fonte) / f"{tabela}.parquet"


def ler_silver(fonte: str, tabela: str) -> pl.DataFrame:
    return pl.read_parquet(caminho_silver(fonte, tabela))


def transformar(ex: Execucao, fonte: str, cfg: Dict[str, Any], versoes: Dict[str, bronze.VersaoBronze],
                tabelas: Dict[str, TabelaSilver], regras: Dict[str, List[q.Regra]],
                forcar: bool = False) -> Dict[str, Dict[str, Any]]:
    """Gera cada tabela silver cujo bronze mudou. Devolve {tabela: {hash, status}}."""
    saida: Dict[str, Dict[str, Any]] = {}
    for tabela, spec in tabelas.items():
        v = versoes[spec.recurso]
        destino = caminho_silver(fonte, tabela)
        anterior = ultima_carga(fonte, tabela, "silver", ("ok", "sem_mudanca"))
        t0 = time.time()
        if not forcar and anterior and anterior["hash_entrada"] == v.sha256 and destino.exists():
            ex.registrar_carga(tabela, "silver", "sem_mudanca", linhas=int(anterior["linhas"] or 0),
                               hash_conteudo=anterior["hash_conteudo"], hash_entrada=v.sha256,
                               arquivo=destino.name, inicio=t0)
            saida[tabela] = {"hash": anterior["hash_conteudo"], "status": "sem_mudanca"}
            continue

        df = spec.ler(v, cfg)
        portao = q.PortaoQualidade(f"{fonte}.silver.{tabela}", regras.get(tabela, []))
        try:
            res = portao.avaliar(df)
        except q.ErroQualidade as e:
            ex.registrar_qualidade(tabela, e.resultado.resultados)
            ex.registrar_carga(tabela, "silver", "bloqueada", linhas=df.height, hash_entrada=v.sha256,
                               inicio=t0, mensagem=str(e)[:1000])
            raise
        ex.registrar_qualidade(tabela, res.resultados)

        if res.quarentena.height:
            pasta_q = carregar().caminhos.da_fonte("quarentena", fonte)
            res.quarentena.write_parquet(pasta_q / f"{tabela}_{ex.id_execucao}.parquet")
            log.warning("%s.%s: %d linhas em quarentena", fonte, tabela, res.quarentena.height)

        aprovados = res.aprovados.with_columns(
            pl.lit(v.sha256[:16]).alias("_bronze_sha"),
            pl.lit(v.coletado_em.isoformat()).alias("_coletado_em"),
        )
        temporario = destino.with_suffix(".parquet.parcial")
        aprovados.write_parquet(temporario, compression="zstd")
        temporario.replace(destino)
        digest = bronze.sha256_arquivo(destino)
        ex.registrar_carga(tabela, "silver", "ok", linhas=aprovados.height,
                           linhas_quarentena=res.quarentena.height, hash_conteudo=digest,
                           hash_entrada=v.sha256, arquivo=destino.name,
                           referencia_fonte=v.metadados.get("referencia_fonte"), inicio=t0)
        log.info("%s silver %-16s %6d linhas (%d em quarentena)", fonte, tabela, aprovados.height,
                 res.quarentena.height)
        saida[tabela] = {"hash": digest, "status": "ok"}
    return saida


# =============================================================================
# Rodada completa de uma fonte
# =============================================================================

def executar_fonte(
    fonte: str,
    *,
    coletores: Callable[[Dict[str, Any]], Dict[str, Coletor]],
    tabelas: Dict[str, TabelaSilver],
    regras: Callable[[Dict[str, Any]], Dict[str, List[q.Regra]]],
    gold: Callable[[Execucao, Dict[str, Any], Dict[str, str], bool], Dict[str, Any]],
    exportar: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
    forcar: bool = False,
    gatilho: str = "manual",
    somente: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """coleta -> silver -> gold -> exportação, cada etapa só refazendo o que mudou.

    `gold(ex, cfg, hashes_silver, forcar)` devolve um dicionário com `status`
    ('ok' ou 'sem_mudanca') e `hash_entrada`.
    """
    cfg = carregar().fonte(fonte)
    atualizacao.validar(cfg)
    with execucao(fonte, "forcado" if forcar else gatilho, {"forcar": forcar, "somente": somente}) as ex:
        versoes = coletar(ex, fonte, cfg, coletores(cfg), forcar=forcar, somente=somente)
        hashes = {t: r["hash"] for t, r in transformar(ex, fonte, cfg, versoes, tabelas, regras(cfg),
                                                         forcar=forcar).items()}
        res_gold = gold(ex, cfg, hashes, forcar)
        saidas: Dict[str, Any] = {}
        if exportar is not None:
            # a exportação tem carga própria: se falhou numa rodada, a próxima refaz mesmo com o gold igual
            ultima_exp = ultima_carga(fonte, "exportacao", "gold", ("ok",))
            if (res_gold["status"] == "ok" or ultima_exp is None
                    or ultima_exp["hash_entrada"] != res_gold["hash_entrada"]):
                t0 = time.time()
                saidas = exportar(cfg)
                ex.registrar_carga("exportacao", "gold", "ok", hash_entrada=res_gold["hash_entrada"],
                                   inicio=t0, mensagem=", ".join(k for k in saidas))
        por_status: Dict[str, int] = {}
        for c in ex.cargas:
            chave = f"{c['camada']}_{c['status']}"
            por_status[chave] = por_status.get(chave, 0) + 1
        resumo(log, fonte, execucao=ex.id_execucao, gold=res_gold["status"], **por_status)
        resultado = {"id_execucao": ex.id_execucao, "gold": res_gold, "saidas": saidas, "cargas": ex.cargas}
    if res_gold["status"] == "ok":
        # fora da execução: a compactação precisa da base fechada
        log.info("%s: base compactada (%.1f MB)", fonte, base.compactar(fonte) / 1e6)
    return resultado
