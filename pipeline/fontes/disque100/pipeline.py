"""Ingestão do Disque 100 pelo núcleo compartilhado (#42, #46)."""

from pipeline.fontes.disque100 import FONTE, coleta, gold, silver
from pipeline.nucleo import atualizacao, etapas
from pipeline.nucleo.config import carregar
from pipeline.nucleo.controle import ultima_carga


def executar(forcar=False, gatilho="manual", somente=None):
    cfg = carregar().fonte(FONTE)
    anterior = ultima_carga(FONTE, "transformacao", "gold", ("ok",))
    mudou = anterior is None or anterior["hash_entrada"] != gold.assinatura()
    # O núcleo compara bronze->silver pelo hash do recurso. Uma mudança das
    # regras ou do cadastro geo também exige reconstruir o silver desta fonte.
    return etapas.executar_fonte(
        FONTE, coletores=coleta.coletores, tabelas=silver.tabelas(cfg), regras=silver.regras,
        gold=gold.construir, exportar=gold.exportar, forcar=forcar or mudou,
        gatilho=gatilho, somente=somente)


def observar(intervalo_s=None, ciclos=None):
    atualizacao.observar(FONTE, executar, intervalo_s=intervalo_s, ciclos=ciclos)


def segundos_ate_vencer():
    return atualizacao.segundos_ate_vencer(FONTE)
